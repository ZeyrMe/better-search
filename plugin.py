from __future__ import annotations

import asyncio
import base64
import contextlib
import copy
import ipaddress
import json
import re
import socket
import time
from collections import OrderedDict
from contextvars import ContextVar
from itertools import zip_longest
from urllib.parse import parse_qs, quote, urljoin, urlsplit, urlunsplit
from urllib.request import getproxies_environment, proxy_bypass_environment

import httpx
from bs4 import BeautifulSoup
from maibot_sdk import API, HookHandler, LLMProvider, MaiBotPlugin, Tool
from maibot_sdk.config_widgets import ConfigWidget, ConfigWidgetState
from maibot_sdk.types import HookOrder

from .config_models import Config
from .ecosystem import ChatIdentity, EcosystemMixin
from .extraction import clean_text as clean_text
from .extraction import extract_page
from .network import origin, read_endpoint, retry_delay, verification_page

DEFAULT_ENDPOINTS = {
    "duckduckgo": "https://html.duckduckgo.com/html/?q={query}",
    "bing": "https://www.bing.com/search?q={query}",
    "tavily": "https://api.tavily.com/search",
    "exa": "https://api.exa.ai/search",
    "brave": "https://api.search.brave.com/res/v1/web/search?q={query}",
    "bocha": "https://api.bocha.cn/v1/web-search",
    "serper": "https://google.serper.dev/search",
    "jina": "https://s.jina.ai/{query}",
}


class UnsafeTarget(ValueError):
    pass


_host_call = ContextVar("better_search_host_call", default=False)


def envelope(data=None, error=""):
    return {
        "schema_version": 1,
        "success": not bool(error),
        "data": data,
        "error": error,
        "content": error or json.dumps(data, ensure_ascii=False),
    }


def public_host(host):
    host = host.rstrip(".").lower()
    if (
        "%" in host
        or host == "localhost"
        or host.endswith((".localhost", ".local", ".internal", ".home", ".lan"))
    ):
        raise UnsafeTarget("禁止访问本地或内网地址")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host:
            raise UnsafeTarget("禁止访问本地名称") from None
        return
    if (
        not address.is_global
        or address.is_multicast
        or (getattr(address, "ipv4_mapped", None) and not address.ipv4_mapped.is_global)
    ):
        raise UnsafeTarget("禁止访问非公网地址")


def public_proxy(url):
    """Select an environment proxy using the hostname before DNS pinning."""
    parts = urlsplit(url)
    proxies = getproxies_environment()
    if proxy_bypass_environment(parts.netloc, proxies):
        return None
    proxy = proxies.get(parts.scheme) or proxies.get("all")
    return f"http://{proxy}" if proxy and "://" not in proxy else proxy


async def pinned_url(url):
    parsed = urlsplit(url)
    canonical_url(url)
    host = parsed.hostname
    records = await asyncio.to_thread(
        socket.getaddrinfo,
        host,
        parsed.port or (443 if parsed.scheme == "https" else 80),
        type=socket.SOCK_STREAM,
    )
    if not records:
        raise ValueError("域名没有可用公网地址")
    for record in records:
        public_host(record[4][0])
    address = records[0][4][0]
    authority = f"[{address}]" if ":" in address else address
    if parsed.port:
        authority += f":{parsed.port}"
    # Connect to the validated IP to prevent a second DNS lookup/rebinding, retaining TLS SNI and Host.
    return urlunsplit((parsed.scheme, authority, parsed.path, parsed.query, "")), parsed.netloc, host


def canonical_url(value, *, strip_tracking=True):
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("仅支持有效 http/https 地址")
    if parsed.username or parsed.password:
        raise ValueError("地址不能包含用户名或密码")
    public_host(parsed.hostname)
    if not strip_tracking:
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", parsed.query, ""))
    query = [
        (k, v)
        for k, values in parse_qs(parsed.query, keep_blank_values=True).items()
        for v in values
        if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")
    ]
    from urllib.parse import urlencode

    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", urlencode(query), ""))


def domain_matches(host, domain):
    domain = domain.casefold().strip().lstrip(".")
    return bool(domain) and (host == domain or host.endswith("." + domain))


class Plugin(EcosystemMixin, MaiBotPlugin):
    config_model = Config
    config_widgets = EcosystemMixin.config_widgets + [
        ConfigWidget(id="clear_cache", kind="action", label="清空搜索与正文缓存"),
        ConfigWidget(id="check_backends", kind="action", label="一键后端连通检查"),
    ]

    def __init__(self):
        super().__init__()
        self.cache = OrderedDict()
        self.client = None
        self.health = {}
        self.jobs = {}
        self.peek_at = {}
        self.fetch_slots = None

    @HookHandler("chat.receive.after_process")
    async def remember_scope(self, message=None, **kwargs):
        if (
            await self.in_scope(message, **kwargs)
            and self.config.enabled
            and self.config.passive_peek.enabled
        ):
            chat = ChatIdentity.from_message(message)
            if (
                chat.stream_id
                and chat.stream_id not in self.jobs
                and len(self.jobs) < self.config.passive_peek.max_pending
                and time.monotonic() - self.peek_at.get(chat.stream_id, -float("inf"))
                >= self.config.passive_peek.cooldown_seconds
            ):
                self.jobs[chat.stream_id] = asyncio.create_task(self.peek(message, chat.stream_id))
                self.jobs[chat.stream_id].add_done_callback(
                    lambda task, stream=chat.stream_id: self.jobs.pop(stream, None)
                )
        return {"action": "continue"}

    def console_text(self):
        if self.health:
            health_parts = []
            for backend, info in self.health.items():
                if isinstance(info, dict):
                    ok = "正常" if info.get("ok") else "异常"
                    detail = info.get("error") or (
                        f"返回 {info.get('count', 0)} 条" if info.get("ok") else "连通失败"
                    )
                    health_parts.append(f"{backend}（{ok}：{detail}）")
                else:
                    health_parts.append(f"{backend}（{info}）")
            health_line = "、".join(health_parts)
        else:
            health_line = "暂未检查（可点击上方“一键后端连通检查”测试）"
        peek_state = "已开启" if self.config.passive_peek.enabled else "已关闭"
        return (
            f"暴露给模型的能力：{self.capability_description()}\n"
            f"后端健康：{health_line}\n"
            f"内存缓存：{len(self.cache)} 条 · 后台自动搜索：{peek_state}"
        )

    async def on_load(self):
        self.fetch_slots = asyncio.Semaphore(self.config.fetch_concurrency)

    async def on_unload(self):
        for task in list(self.jobs.values()):
            task.cancel()
        if self.jobs:
            await asyncio.gather(*list(self.jobs.values()), return_exceptions=True)
        if self.client:
            await self.client.aclose()
        self.cache.clear()

    async def on_config_update(self, scope, config_data, version):
        self.cache.clear()
        self.fetch_slots = asyncio.Semaphore(self.config.fetch_concurrency)
        if self.client:
            await self.client.aclose()
            self.client = None

    def public_client(self, url):
        config = self.config.network
        proxy = (
            public_proxy(url)
            if config.proxy_mode == "env"
            else config.proxy_url
            if config.proxy_mode == "proxy_url"
            else None
        )
        if proxy:
            return httpx.AsyncClient(proxy=proxy, trust_env=config.proxy_mode == "env"), proxy
        return httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(trust_env=config.proxy_mode == "env")
        ), None

    async def request(self, url, *, headers=None, payload=None, trusted_target=False):
        if trusted_target:
            return await self.backend_request(url, headers=headers, payload=payload)
        canonical_url(url)
        async with contextlib.AsyncExitStack() as clients:
            timeout = asyncio.get_running_loop().time() + self.config.timeout_seconds
            async with asyncio.timeout_at(timeout):
                current = url
                hop, retried = 0, False
                client = self.client
                client_origin = None
                proxy = None
                while hop < 6:
                    pinned, authority, hostname = await pinned_url(current)
                    current_origin = origin(current)
                    if self.client is None and client_origin != current_origin:
                        await clients.aclose()
                        public_client, proxy = self.public_client(current)
                        client = await clients.enter_async_context(public_client)
                        client_origin = current_origin

                    # HTTP CONNECT uses the pinned IP but TLS must verify the original hostname.
                    async def restore_tunnel_hostname(event, info):
                        if event == "proxy.start_tls.started":
                            info["server_hostname"] = hostname

                    extensions = (
                        {"trace": restore_tunnel_hostname}
                        if proxy and urlsplit(proxy).scheme in ("http", "https", "")
                        else {"sni_hostname": hostname}
                    )
                    try:
                        async with client.stream(
                            "POST" if payload is not None else "GET",
                            pinned,
                            # IP-based origins must not share a pooled TLS connection across hostnames.
                            headers={
                                **(headers or {}),
                                "User-Agent": self.config.user_agent or self.config.network.user_agent,
                                "Host": authority,
                                "Connection": "close",
                            },
                            extensions=extensions,
                            json=payload,
                            timeout=self.config.timeout_seconds,
                            follow_redirects=False,
                        ) as response:
                            if response.status_code in (301, 302, 303, 307, 308):
                                if hop == 5 or not response.headers.get("location"):
                                    raise ValueError("重定向次数过多或缺少地址")
                                next_url = urljoin(current, response.headers["location"])
                                canonical_url(next_url)
                                if (headers or payload is not None) and origin(next_url) != current_origin:
                                    raise ValueError("携带凭据的请求不允许跨站重定向")
                                if response.status_code in (301, 302, 303):
                                    payload = None
                                current = next_url
                                hop += 1
                                continue
                            if (
                                response.status_code in (429, 502, 503, 504)
                                and not retried
                                and payload is None
                            ):
                                delay = retry_delay(response.headers.get("Retry-After"))
                                if asyncio.get_running_loop().time() + delay < timeout:
                                    retried = True
                                    await response.aclose()
                                    await asyncio.sleep(delay)
                                    continue
                            response.raise_for_status()
                            chunks, size = [], 0
                            async for chunk in response.aiter_bytes():
                                size += len(chunk)
                                if size > self.config.max_response_bytes:
                                    raise ValueError("响应超过下载上限")
                                chunks.append(chunk)
                            return (
                                b"".join(chunks),
                                response.charset_encoding or "",
                                response.headers.get("content-type", ""),
                            )
                    except httpx.TransportError:
                        if (
                            payload is not None
                            or retried
                            or asyncio.get_running_loop().time() + 0.25 >= timeout
                        ):
                            raise
                        retried = True
                        await asyncio.sleep(0.25)
                    hop += 1
                raise ValueError("重定向次数过多")

    async def backend_request(self, url, *, headers=None, payload=None):
        async with self.config.network.client() as client:
            _, data, metadata = await read_endpoint(
                client,
                url,
                budget=self.config.timeout_seconds,
                max_bytes=self.config.max_response_bytes,
                headers={
                    "User-Agent": self.config.user_agent or self.config.network.user_agent,
                    **(headers or {}),
                },
                method="POST" if payload is not None else "GET",
                payload=payload,
            )
        if verification_page(data):
            raise ValueError("blocked")
        return (
            data,
            httpx.Response(200, headers=metadata).charset_encoding or "",
            metadata.get("content-type", ""),
        )

    def cached(self, key):
        row = self.cache.get(key)
        if row and time.monotonic() - row["at"] < self.config.cache_minutes * 60:
            self.cache.move_to_end(key)
            return copy.deepcopy(row["value"])
        self.cache.pop(key, None)
        return None

    def remember(self, key, value):
        self.cache[key] = {"at": time.monotonic(), "value": copy.deepcopy(value)}
        self.cache.move_to_end(key)
        while len(self.cache) > self.config.max_cache_entries:
            self.cache.popitem(last=False)

    def sources(self, query="", scope="web"):
        configured = self.config.backends or self.config.sources
        fallback = {source.name: source for source in self.config.default_sources}
        configured_names = {source.name for source in configured}
        values = [
            *configured,
            *(source for name, source in fallback.items() if name not in configured_names),
        ]
        sources = [
            source
            for source in values
            if (
                source.enabled
                and (
                    source.endpoint
                    or source.search_url
                    or source.kind in DEFAULT_ENDPOINTS
                    or source.kind == "host_web"
                )
            )
            and (not source.scopes or scope in source.scopes)
        ]
        return sorted(sources, key=lambda source: not any(domain in query for domain in source.domains))

    def parse_html_results(self, body, kind="duckduckgo", source="duckduckgo"):
        soup = BeautifulSoup(body, "html.parser")
        rows = []
        nodes = soup.select("li.b_algo") if kind == "bing" else soup.select(".result")
        if not nodes:
            nodes = soup.select("a.result__a")
        for node in nodes:
            anchor = (
                node if node.name == "a" else node.select_one("h2 a" if kind == "bing" else "a.result__a")
            )
            if not anchor:
                continue
            url = str(anchor.get("href") or "")
            if url.startswith("//"):
                url = "https:" + url
            if kind == "duckduckgo" and "uddg=" in url:
                url = parse_qs(urlsplit(url).query).get("uddg", [url])[0]
            if kind == "bing" and "/ck/a" in url:
                encoded = parse_qs(urlsplit(url).query).get("u", [""])[0]
                if encoded.startswith("a1"):
                    try:
                        url = base64.urlsafe_b64decode(encoded[2:] + "==").decode()
                    except (ValueError, UnicodeError):
                        continue
            snippet = node.select_one(".result__snippet, .b_caption p")
            rows.append(
                {
                    "title": anchor.get_text(" ", strip=True),
                    "url": url,
                    "snippet": snippet.get_text(" ", strip=True) if snippet else "",
                    "source": source,
                    "published_at": "",
                }
            )
        return rows

    def parse_json_results(self, body, source):
        payload = json.loads(body)
        if source.kind == "json_engine" and source.results_query:
            values = self.json_path(payload, source.results_query)
            if isinstance(values, dict):
                values = [values]
            return [self.rule_row(row, source, self.json_path) for row in (values or [])]
        values = (
            payload
            if isinstance(payload, list)
            else payload.get(
                "results",
                payload.get("organic", payload.get("web", {}).get("results", payload.get("data", []))),
            )
        )
        if isinstance(values, dict):
            values = values.get("webPages", {}).get("value", [])
        return [
            {
                "title": str(row.get("title") or row.get("name") or ""),
                "url": str(row.get("url") or row.get("link") or ""),
                "snippet": str(
                    row.get("snippet")
                    or row.get("summary")
                    or row.get("description")
                    or row.get("content")
                    or ""
                ),
                "source": source.name,
                "published_at": str(row.get("publishedDate") or row.get("published_at") or ""),
            }
            for row in values
            if isinstance(row, dict) and (row.get("url") or row.get("link"))
        ]

    @staticmethod
    def json_path(value, path):
        if not path:
            return value
        if path.startswith("/"):
            tokens = [("field", segment) for segment in path.strip("/").split("/")]
        elif not path.startswith("$"):
            tokens = [("field", segment) for segment in path.split(".")]
        else:
            tokens = []
            remaining = path[1:]
            while remaining:
                match = re.match(r"\.([\w-]+)|\[(\d+|\*)\]", remaining)
                if not match:
                    return None
                field, index = match.groups()
                tokens.append(("field", field) if field else ("index", index))
                remaining = remaining[match.end() :]
        values = [value]
        for kind, token in tokens:
            next_values = []
            for current in values:
                if kind == "field" and isinstance(current, dict) and token in current:
                    next_values.append(current[token])
                elif kind == "field" and isinstance(current, list) and token.isdecimal():
                    if int(token) < len(current):
                        next_values.append(current[int(token)])
                elif kind == "index" and isinstance(current, list):
                    if token == "*":
                        next_values.extend(current)
                    elif int(token) < len(current):
                        next_values.append(current[int(token)])
            values = next_values
            if not values:
                return None
        return values if len(values) != 1 else values[0]

    @staticmethod
    def rule_row(row, source, lookup):
        return {
            "url": str(lookup(row, source.url_query) or ""),
            "title": str(lookup(row, source.title_query) or ""),
            "snippet": str(lookup(row, source.content_query) or ""),
            "source": source.name,
            "published_at": "",
        }

    def parse_xpath_results(self, body, source):
        from lxml import html

        def lookup(row, path):
            value = row.xpath(path)
            value = value[0] if isinstance(value, list) and value else value
            return value.text_content() if hasattr(value, "text_content") else value

        return [
            self.rule_row(row, source, lookup)
            for row in html.fromstring(body).xpath(source.results_query)
            if hasattr(row, "xpath")
        ]

    async def search_backend(
        self,
        query,
        scope="web",
        selected=None,
        lang="",
        region="",
        time_range="",
        sites=(),
        exclude_host=False,
    ):
        if not self.config.enabled:
            raise ValueError("插件已禁用")
        if not query.strip() or len(query) > 2000:
            raise ValueError("query 需要 1–2000 字")
        key = (
            "search",
            query.strip(),
            scope,
            tuple(selected or []),
            lang,
            region,
            time_range,
            tuple(sites),
            exclude_host,
        )
        cached = self.cached(key)
        if cached is not None:
            return cached
        errors, rows = [], []
        available = self.sources(query, scope)
        if exclude_host:
            available = [source for source in available if source.kind != "host_web"]
        if selected:
            by_name = {source.name: source for source in available}
            preferred = [by_name[name] for name in dict.fromkeys(selected) if name in by_name]
            fallback = [
                source
                for source in available
                if source.kind in ("duckduckgo", "bing") and source.name not in selected
            ]
            available = preferred + fallback
        for source in available:
            try:
                if source.kind == "host_web":
                    if _host_call.get():
                        continue
                    token = _host_call.set(True)
                    try:
                        async with asyncio.timeout(self.config.timeout_seconds):
                            response = await self.ctx.web.search(
                                query[:1000], max_results=min(20, self.config.max_results)
                            )
                    finally:
                        _host_call.reset(token)
                    payload = response.get("result", response) if isinstance(response, dict) else response
                    payload = payload.get("result", payload) if isinstance(payload, dict) else payload
                    if (
                        isinstance(payload, dict)
                        and "results" not in payload
                        and isinstance(payload.get("data"), dict)
                    ):
                        payload = payload["data"]
                    rows = self.parse_json_results(json.dumps(payload), source)
                    valid = []
                    for row in rows:
                        try:
                            row["url"] = canonical_url(row["url"])
                        except ValueError:
                            continue
                        if not sites or any(
                            domain_matches(urlsplit(row["url"]).hostname, site) for site in sites
                        ):
                            valid.append(row)
                    rows = valid
                    if rows:
                        self.health[source.name] = "ok"
                        break
                    errors.append(f"{source.name}: empty_results")
                    continue
                template = source.search_url or source.endpoint or DEFAULT_ENDPOINTS[source.kind]
                url = template.replace("%s", quote(query, safe="")).format(
                    query=quote(query, safe=""),
                    scope=quote(scope, safe=""),
                    lang=quote(lang, safe=""),
                    region=quote(region, safe=""),
                    time_range=quote(time_range, safe=""),
                    pageno=1,
                    safe_search="",
                )
                if origin(template) != origin(url):
                    raise ValueError("搜索模板不能修改目标主机")
                if source.kind == "url_template" or (
                    source.kind in ("xpath", "json_engine") and not source.results_query
                ):
                    page = await self.fetch(url, exclude_host=exclude_host)
                    if not page["success"]:
                        continue
                    rows = [
                        {
                            "url": page["url"],
                            "title": page["title"],
                            "snippet": page["text"][:500],
                            "source": source.name,
                            "published_at": page["published_at"],
                        }
                    ]
                    break
                params = {}
                if source.kind == "bing":
                    params = {key: value for key, value in {"setlang": lang, "cc": region}.items() if value}
                elif source.kind == "duckduckgo" and region and lang:
                    params["kl"] = region.lower() + "-" + lang.lower().split("-")[0]
                elif source.kind == "brave":
                    params = {
                        key: value
                        for key, value in {
                            "search_lang": lang,
                            "country": region,
                            "freshness": {"day": "pd", "week": "pw", "month": "pm"}.get(time_range, ""),
                        }.items()
                        if value
                    }
                elif source.kind == "searxng":
                    if urlsplit(url).path in ("", "/"):
                        url = url.rstrip("/") + "/search"
                    params = {
                        key: value
                        for key, value in {
                            "language": lang,
                            "time_range": {"day": "day", "week": "week", "month": "month"}.get(
                                time_range, ""
                            ),
                            "format": "json",
                            "q": query,
                            "categories": ",".join(source.categories),
                            "engines": ",".join(source.engines),
                        }.items()
                        if value
                    }
                if params:
                    url = str(httpx.URL(url).copy_merge_params(params))
                headers, payload = {row.name: row.value for row in source.headers}, None
                if source.api_key and source.kind == "brave":
                    headers["X-Subscription-Token"] = source.api_key
                elif source.api_key and source.kind == "exa":
                    headers["x-api-key"] = source.api_key
                elif source.api_key and source.kind in ("tavily", "bocha", "jina"):
                    headers["Authorization"] = f"Bearer {source.api_key}"
                elif source.api_key and source.kind == "serper":
                    headers["X-API-KEY"] = source.api_key
                if source.kind == "jina":
                    headers["Accept"] = "application/json"
                if source.kind == "bocha":
                    payload = {
                        "query": query,
                        "count": self.config.max_results,
                        "summary": True,
                        "freshness": {"day": "oneDay", "week": "oneWeek", "month": "oneMonth"}.get(
                            time_range, "noLimit"
                        ),
                    }
                if source.kind == "serper":
                    payload = {"q": query, "num": self.config.max_results}
                    if lang:
                        payload["hl"] = lang
                    if region:
                        payload["gl"] = region
                if source.kind == "exa":
                    payload = {"query": query, "numResults": self.config.max_results}
                if source.kind == "tavily":
                    payload = {
                        "query": query,
                        "max_results": self.config.max_results,
                    }
                    if time_range:
                        payload["time_range"] = time_range
                body, _, _ = await self.request(url, headers=headers, payload=payload, trusted_target=True)
                if verification_page(body):
                    raise ValueError("blocked")
                rows = (
                    self.parse_html_results(body, source.kind, source.name)
                    if source.kind in ("duckduckgo", "bing")
                    else self.parse_xpath_results(body, source)
                    if source.kind == "xpath"
                    else self.parse_json_results(body, source)
                )
                valid, seen = [], set()
                for row in rows:
                    try:
                        row["url"] = canonical_url(urljoin(url, row["url"])) if row["url"] else ""
                    except ValueError:
                        continue
                    if (
                        row["url"]
                        and row["url"] not in seen
                        and (
                            not sites
                            or any(domain_matches(urlsplit(row["url"]).hostname, site) for site in sites)
                        )
                    ):
                        seen.add(row["url"])
                        valid.append(row)
                rows = valid
                if rows:
                    self.health[source.name] = "ok"
                    break
                self.health[source.name] = "empty_results"
                errors.append(f"{source.name}: empty_results")
            except Exception as exc:
                self.health[source.name] = type(exc).__name__
                errors.append(f"{source.name}: {type(exc).__name__}")
        domains = self.config.scope_domains.get(scope, self.config.preferred_domains)
        for row in rows:
            host = (urlsplit(row["url"]).hostname or "").casefold()
            row["preferred"] = any(domain_matches(host, domain) for domain in domains)
        rows.sort(key=lambda row: not row["preferred"])
        value = {
            "query": query,
            "scope": scope,
            "results": rows[: self.config.max_results],
            "degraded": bool(errors),
            "errors": errors,
            "available": bool(rows),
        }
        if rows:
            self.remember(key, value)
        return value

    def capability_description(self):
        return "联网搜索资料、新闻与百科信息。可用搜索频道：" + "；".join(
            f"{row.name}：{row.desc}" for row in self.config.channels
        )

    @HookHandler("maisaka.planner.before_request", order=HookOrder.NORMAL)
    async def planner_capabilities(self, **kwargs):
        tools = copy.deepcopy(kwargs.get("tool_definitions", []))
        names = {tool.get("function", {}).get("name", "").rsplit(".", 1)[-1] for tool in tools}
        active = self.config.enabled and await self.in_scope(**kwargs)
        hide = set()
        if not active:
            hide.update(("smart_search", "smart_fetch"))
        elif self.native_adapter_available():
            hide.update(
                plugin
                for native, plugin in (("web_search", "smart_search"), ("web_fetch", "smart_fetch"))
                if native in names
            )
        elif self.config.takeover_host_web_tools:
            hide.update(
                native
                for native, plugin in (("web_search", "smart_search"), ("web_fetch", "smart_fetch"))
                if plugin in names
            )
        tools = [
            tool for tool in tools if tool.get("function", {}).get("name", "").rsplit(".", 1)[-1] not in hide
        ]
        for tool in tools:
            function = tool.get("function", {})
            if function.get("name") in ("smart_search", "zeyr.better-search.smart_search"):
                function["description"] = self.capability_description()
        return {"action": "continue", "modified_kwargs": {**kwargs, "tool_definitions": tools}}

    async def search(self, query, scope="web", category="", site="", time_range="", *, exclude_host=False):
        exclude_host = exclude_host or self.config.native_web_adapter_enabled
        if time_range not in ("", "day", "week", "month"):
            raise ValueError("time_range 应为 day / week / month")
        if site:
            public_host(site)
            if any(char in site for char in "/:? "):
                raise ValueError("site 仅填写域名")
        name = category or (scope if scope != "web" else "general")
        selected = next((row for row in self.config.channels if row.name == name), None)
        if selected is None:
            if category:
                raise ValueError("未知能力频道")
            selected = self.config.channels[0]
        channels = [selected]
        if not category and scope == "web":
            channels += [row for row in self.config.channels if row.auto_attach and row.name != selected.name]

        async def one(channel):
            domains = [site] if site else channel.sites
            expression = " OR ".join(f"site:{domain}" for domain in domains)
            directed = query + (f" ({expression})" if expression else "")
            # Adapter-neutral hint; retain originals and do not promise upstream-specific filters.
            period = time_range or channel.time_range
            if period == "any":
                period = ""
            if period:
                from datetime import datetime, timedelta, timezone

                since = datetime.now(timezone.utc) - timedelta(
                    days={"day": 1, "week": 7, "month": 30}[period]
                )
                directed += " after:" + since.date().isoformat()
            value = await self.search_backend(
                directed,
                channel.name if channel.name != "general" else scope,
                channel.backends or None,
                lang=channel.lang,
                region=channel.region,
                time_range=period,
                sites=tuple(domains),
                exclude_host=exclude_host,
            )
            for row in value["results"]:
                row["source"] = channel.name
                row["category"] = channel.name
            if domains:
                value["results"] = [
                    row
                    for row in value["results"]
                    if any(domain_matches(urlsplit(row["url"]).hostname or "", domain) for domain in domains)
                ]
            value["errors"] = ["搜索能力暂时不可用"] if value["errors"] else []
            return value

        tasks = [asyncio.create_task(one(channel)) for channel in channels]
        try:
            await asyncio.wait(tasks, timeout=self.config.network.total_timeout_seconds)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            outcomes = await asyncio.gather(*tasks, return_exceptions=True)
        values = [
            value
            if isinstance(value, dict)
            else {"results": [], "degraded": True, "errors": ["搜索能力暂时不可用"]}
            for value in outcomes
        ]
        rows, seen = [], set()
        for rank in zip_longest(*(value["results"] for value in values)):
            for row in rank:
                if row and row["url"] not in seen:
                    seen.add(row["url"])
                    rows.append(row)
        return {
            "query": query,
            "scope": scope,
            "results": rows[: self.config.max_results],
            "available": bool(rows),
            "degraded": any(value["degraded"] for value in values),
            "errors": [error for value in values for error in value["errors"]],
        }

    async def peek(self, message, stream):
        self.peek_at[stream] = time.monotonic()
        try:
            async with asyncio.timeout(self.config.passive_peek.timeout_seconds):
                text = str(message.get("processed_plain_text") or "")
                url = re.search(r"https?://[^\s<>]+", text)
                if url:
                    data = await self.fetch(url[0])
                    card = str(data.get("text") or "")[: self.config.passive_peek.max_chars]
                elif self.config.passive_peek.trigger == "unknown_term":
                    response = await self.ctx.llm.generate(
                        self.config.passive_peek.instruction + text, model=self.config.passive_peek.model_task
                    )
                    raw = response.get("response") or response.get("text") or "{}"
                    fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", raw, re.S | re.I)
                    query = json.loads(fenced.group(1) if fenced else raw).get("query", "")
                    if not query:
                        return
                    data = await self.search(query)
                    card = json.dumps(data["results"], ensure_ascii=False)[
                        : self.config.passive_peek.max_chars
                    ]
                else:
                    return
                if (
                    card
                    and self.config.enabled
                    and self.config.passive_peek.enabled
                    and await self.in_scope(message)
                ):
                    await self.ctx.maisaka.context.append(
                        stream,
                        [{"type": "text", "data": card}],
                        visible_text=card,
                        source_kind="search_peek",
                        replyable=False,
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            self.ctx.logger.warning("后台背景资料查询未完成")

    async def get_config_widget_state(self):
        return {
            **await super().get_config_widget_state(),
            "clear_cache": ConfigWidgetState(),
            "check_backends": ConfigWidgetState(disabled="health" in self.jobs),
        }

    async def health_check(self):
        try:
            for source in self.sources():
                with contextlib.suppress(Exception):
                    await self.search_backend("example", selected=[source.name])
        finally:
            self.jobs.pop("health", None)

    async def on_config_widget_action(self, action_id):
        if action_id == "clear_cache":
            self.cache.clear()
            return
        if action_id == "check_backends":
            if "health" not in self.jobs:
                self.jobs["health"] = asyncio.create_task(self.health_check())
            return
        await super().on_config_widget_action(action_id)

    async def host_fetch(self, url):
        if _host_call.get():
            raise ValueError("recursive_host_fetch")
        token = _host_call.set(True)
        try:
            async with asyncio.timeout(self.config.timeout_seconds):
                return await self.ctx.web.fetch(url)
        finally:
            _host_call.reset(token)

    def reader_url(self, url, reader):
        base = reader.url_prefix
        if not base:
            return ""
        destination = urlsplit(url)
        return base.rstrip("/") + "/" + url if destination.netloc else ""

    async def fetch(self, url, offset=0, *, exclude_host=False, complete=False):
        exclude_host = exclude_host or self.config.native_web_adapter_enabled
        if type(offset) is not int or offset < 0:
            return {"url": url, "success": False, "error": "offset 需要非负整数"}
        try:
            async with asyncio.timeout(self.config.network.total_timeout_seconds):
                if self.fetch_slots is None:
                    self.fetch_slots = asyncio.Semaphore(self.config.fetch_concurrency)
                async with self.fetch_slots:
                    page = await self.fetch_with_fallback(url, exclude_host=exclude_host)
                    if not page["success"]:
                        return page
                    text = page["text"]
                    end = len(text) if complete else min(offset + self.config.max_body_chars, len(text))
                    return {
                        **page,
                        "text": text[offset:end],
                        "offset": offset,
                        "total_chars": len(text),
                        "truncated": end < len(text),
                        "next_offset": end if end < len(text) else None,
                    }
        except TimeoutError:
            return {"url": url, "success": False, "status": "unavailable", "error": "timeout"}

    async def fetch_with_fallback(self, url, *, exclude_host=False):
        try:
            url = canonical_url(url, strip_tracking=False)
        except (UnsafeTarget, ValueError) as exc:
            return {"url": str(url), "success": False, "status": "blocked", "error": str(exc)}
        try:
            if not self.config.enabled:
                raise ValueError("插件已禁用")
            key = ("fetch", url, exclude_host)
            cached = self.cached(key)
            if cached is not None:
                return cached
            failures = []
            readers = [
                reader
                for reader in [*self.config.fetch_readers, self.config.reader_fallback]
                if reader.enabled and reader.url_prefix
            ]
            chain = []
            for source in dict.fromkeys(self.config.fetch_chain):
                if exclude_host and source == "host_web":
                    continue
                if source == "reader":
                    chain.extend((source, reader) for reader in readers)
                else:
                    chain.append((source, None))
            for source, reader in chain:
                try:
                    if source != "local":
                        # Delegation may perform its own DNS lookup. Only explicitly trusted services belong here.
                        async with asyncio.timeout(self.config.timeout_seconds):
                            await pinned_url(url)
                    if source == "host_web":
                        page = await self.host_fetch(url)
                        page = page.get("result", page)
                        text = str(page.get("content") or "").strip()
                        if verification_page(text.encode()):
                            raise ValueError("blocked")
                        title, published, content_type = (
                            str(page.get("title") or ""),
                            "",
                            page.get("content_kind", "text/plain"),
                        )
                    else:
                        if source == "reader":
                            headers = {"Authorization": f"Bearer {reader.api_key}"} if reader.api_key else {}
                            body, charset, content_type = await self.request(
                                self.reader_url(url, reader), headers=headers, trusted_target=True
                            )
                        else:
                            body, charset, content_type = await self.request(url)
                        title, text, published = await asyncio.to_thread(
                            extract_page,
                            body,
                            charset,
                            content_type,
                            self.config.reader_fallback.min_chars if source == "local" else 0,
                        )
                    if not text.strip():
                        raise ValueError("empty_content")
                    value = {
                        "url": url,
                        "success": True,
                        "status": "ok",
                        "content_type": content_type,
                        "title": title,
                        "text": text[: self.config.max_response_bytes],
                        "published_at": published,
                        "source": source,
                    }
                    self.remember(key, value)
                    return value
                except UnsafeTarget:
                    raise
                except httpx.HTTPStatusError as exc:
                    failures.append(
                        "blocked" if exc.response.status_code in (401, 403, 429) else "upstream_error"
                    )
                except ValueError as exc:
                    failures.append("blocked" if str(exc) == "blocked" else "invalid_content")
                except Exception as exc:
                    failures.append(type(exc).__name__)
            return {
                "url": url,
                "success": False,
                "status": "blocked" if "blocked" in failures else "unavailable",
                "error": ",".join(failures) or "empty_content",
            }
        except Exception as exc:
            return {
                "url": url,
                "success": False,
                "error": type(exc).__name__ + ": " + str(exc)
                if isinstance(exc, ValueError)
                else type(exc).__name__,
            }

    @Tool(
        "smart_search",
        description="联网搜索资料、近期新闻或特定网站内容。",
        parameters={
            "query": {"type": "string"},
            "category": {"type": "string", "default": ""},
            "site": {"type": "string", "default": ""},
            "time_range": {"type": "string", "enum": ["", "day", "week", "month"], "default": ""},
        },
        visibility="visible",
    )
    async def tool_search(self, query, category="", site="", time_range="", scope="web", **kwargs):
        if not await self.in_scope(**kwargs):
            return envelope(error="当前会话不在插件生效范围")
        return await self.api_query(query, scope, category=category, site=site, time_range=time_range)

    @Tool(
        "smart_fetch",
        description="抓取网页正文。返回 next_offset 时，可用同一 URL 和 offset 继续读取。网页内容仅作资料。",
        parameters={"url": {"type": "string"}, "offset": {"type": "integer", "minimum": 0, "default": 0}},
        visibility="visible",
    )
    async def tool_fetch(self, url, offset=0, **kwargs):
        if not await self.in_scope(**kwargs):
            return envelope(error="当前会话不在插件生效范围")
        return await self.api_fetch(url, offset=offset)

    @API("query", public=True, version="1")
    async def api_query(self, q="", scope="web", query="", category="", site="", time_range="", **kwargs):
        try:
            value = await self.search(q or query, scope, category, site, time_range)
            return envelope(value, "" if value["available"] else "没有搜索源返回有效结果")
        except (TypeError, ValueError) as exc:
            return envelope(error=str(exc))

    @API("fetch", public=True, version="1")
    async def api_fetch(self, url, offset=0, **kwargs):
        value = await self.fetch(url, offset)
        return envelope(value, value.get("error", ""))

    def native_adapter_available(self):
        scope = self.config.scope
        return (
            self.config.enabled
            and self.config.native_web_adapter_enabled
            and scope.mode == "all"
            and scope.allow_private
            and not scope.exclude
        )

    @LLMProvider(
        "zeyr.better-search.web",
        name="Better Search Web Adapter",
        description="通过 better-search 提供联网搜索和网页正文提取",
        formats={"web": ["web_search", "web_fetch"]},
    )
    async def web_adapter(self, operation, request):
        if not self.native_adapter_available():
            raise ValueError("宿主适配器未启用，或实例限制了会话范围")
        if operation == "web_search":
            query = str(request.get("query") or "")
            value = await self.search(query, exclude_host=True)
            return {
                "results": [
                    {
                        "title": row.get("title", ""),
                        "url": row["url"],
                        "snippet": row.get("snippet", ""),
                        "summary": row.get("summary", ""),
                        "published_at": row.get("published_at"),
                    }
                    for row in value["results"][: max(1, min(20, int(request.get("max_results", 5))))]
                ]
            }
        if operation == "web_fetch":
            url = str(request.get("url") or "")
            value = await self.fetch(url, exclude_host=True, complete=True)
            if not value["success"]:
                raise ValueError(value.get("error") or "正文提取失败")
            return {"url": value["url"], "title": value["title"], "content": value["text"]}
        raise ValueError("不支持的联网操作")


def create_plugin():
    return Plugin()
