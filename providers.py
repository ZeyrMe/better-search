from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

DEFAULT_ENDPOINTS: dict[str, str] = {
    "duckduckgo": "https://html.duckduckgo.com/html/?q={query}",
    "bing": "https://www.bing.com/search?q={query}",
    "tavily": "https://api.tavily.com/search",
    "exa": "https://api.exa.ai/search",
    "brave": "https://api.search.brave.com/res/v1/web/search?q={query}",
    "bocha": "https://api.bocha.cn/v1/web-search",
    "serper": "https://google.serper.dev/search",
    "jina": "https://s.jina.ai/{query}",
    "firecrawl": "https://api.firecrawl.dev/v2/search",
    "zhipu": "https://open.bigmodel.cn/api/paas/v4/web_search",
    "metaso": "https://metaso.cn/api/v1/search",
    "perplexity": "https://api.perplexity.ai/search",
    "serpapi": "https://serpapi.com/search.json",
    "kagi": "https://api.kagi.com/api/v1/search",
    "you": "https://ydc-index.io/v1/search",
    "linkup": "https://api.linkup.so/v1/search",
    "anysearch": "https://api.anysearch.com/v1/search",
    "ollama": "https://ollama.com/api/web_search",
    "deepseek": "https://api.deepseek.com/v1/tools/search",
    "parallel": "https://api.parallel.ai/v1/search",
    "querit": "https://api.querit.ai/v1/search",
}

API_KEY_KINDS: tuple[str, ...] = (
    "tavily",
    "exa",
    "brave",
    "bocha",
    "serper",
    "jina",
    "firecrawl",
    "zhipu",
    "metaso",
    "perplexity",
    "serpapi",
    "kagi",
    "you",
    "linkup",
    "anysearch",
    "ollama",
    "deepseek",
    "parallel",
    "querit",
    "json",
    "json_engine",
    "xpath",
)

READER_CAPABLE_KINDS: tuple[str, ...] = (
    "firecrawl",
    "tavily",
    "exa",
    "anysearch",
    "deepseek",
    "jina",
)

_AUTH_HEADER: dict[str, tuple[str, str]] = {
    "brave": ("X-Subscription-Token", "{key}"),
    "exa": ("x-api-key", "{key}"),
    "serper": ("X-API-KEY", "{key}"),
    "you": ("X-API-Key", "{key}"),
    "parallel": ("x-api-key", "{key}"),
}

_BEARER_KINDS: frozenset[str] = frozenset(
    {
        "tavily",
        "bocha",
        "jina",
        "firecrawl",
        "zhipu",
        "metaso",
        "perplexity",
        "kagi",
        "linkup",
        "anysearch",
        "ollama",
        "deepseek",
        "querit",
    }
)


@dataclass(frozen=True)
class ReaderSpec:
    kind: str
    url_prefix: str = ""
    api_key: str = ""
    endpoint: str = ""


def _resolve_action_url(base_endpoint: str, default_base: str, suffix: str) -> str:
    base = (base_endpoint or default_base).rstrip("/")
    for tail in ("/search", "/scrape", "/extract", "/contents", "/fetch"):
        if base.endswith(tail):
            base = base[: -len(tail)]
            break
    return f"{base}{suffix}"


def build_search_request(
    source: Any,
    url: str,
    query: str,
    *,
    max_results: int,
    lang: str = "",
    region: str = "",
    time_range: str = "",
) -> tuple[str, dict[str, str], dict[str, Any] | None]:
    """Build (url, headers, json_payload) for a SearchSource."""
    kind = source.kind
    params: dict[str, str] = {}

    if kind == "bing":
        params = {k: v for k, v in {"setlang": lang, "cc": region}.items() if v}
    elif kind == "duckduckgo" and region and lang:
        params["kl"] = region.lower() + "-" + lang.lower().split("-")[0]
    elif kind == "brave":
        params = {
            k: v
            for k, v in {
                "search_lang": lang,
                "country": region,
                "freshness": {"day": "pd", "week": "pw", "month": "pm"}.get(time_range, ""),
            }.items()
            if v
        }
    elif kind == "searxng":
        if urlsplit(url).path in ("", "/"):
            url = url.rstrip("/") + "/search"
        params = {
            k: v
            for k, v in {
                "language": lang,
                "time_range": {"day": "day", "week": "week", "month": "month"}.get(time_range, ""),
                "format": "json",
                "q": query,
                "categories": ",".join(getattr(source, "categories", ())),
                "engines": ",".join(getattr(source, "engines", ())),
            }.items()
            if v
        }
    elif kind == "serpapi":
        params = {
            "q": query,
            "num": str(max_results),
            "output": "json",
        }
        if source.api_key:
            params["api_key"] = source.api_key
        if lang:
            params["hl"] = lang
        if region:
            params["gl"] = region

    if params:
        url = str(httpx.URL(url).copy_merge_params(params))

    headers: dict[str, str] = {row.name: row.value for row in getattr(source, "headers", ())}
    if source.api_key:
        if kind in _AUTH_HEADER:
            h_name, h_tpl = _AUTH_HEADER[kind]
            headers[h_name] = h_tpl.format(key=source.api_key)
        elif kind in _BEARER_KINDS:
            headers["Authorization"] = f"Bearer {source.api_key}"
    if kind == "jina":
        headers["Accept"] = "application/json"

    payload: dict[str, Any] | None = None
    if kind == "bocha":
        payload = {
            "query": query,
            "count": max_results,
            "summary": True,
            "freshness": {"day": "oneDay", "week": "oneWeek", "month": "oneMonth"}.get(time_range, "noLimit"),
        }
    elif kind == "serper":
        payload = {"q": query, "num": max_results}
        if lang:
            payload["hl"] = lang
        if region:
            payload["gl"] = region
    elif kind == "exa":
        payload = {"query": query, "numResults": max_results}
    elif kind == "tavily":
        payload = {"query": query, "max_results": max_results}
        if time_range:
            payload["time_range"] = time_range
    elif kind == "firecrawl":
        payload = {"query": query[:500], "limit": max_results, "sources": ["web"]}
    elif kind == "zhipu":
        payload = {"search_query": query, "count": max_results}
        if time_range:
            recency = {"day": "oneDay", "week": "oneWeek", "month": "oneMonth"}.get(time_range)
            if recency:
                payload["search_recency_filter"] = recency
    elif kind == "metaso":
        payload = {"query": query, "size": max_results, "scope": "webpage", "includeSummary": True}
    elif kind == "perplexity":
        payload = {"query": query, "max_results": max_results}
    elif kind == "kagi":
        payload = {"query": query}
    elif kind == "you":
        payload = {"query": query, "count": max_results}
        if time_range:
            payload["freshness"] = time_range
    elif kind == "linkup":
        payload = {"query": query, "depth": "standard", "outputType": "searchResults"}
    elif kind == "anysearch":
        payload = {"query": query, "max_results": min(10, max_results)}
    elif kind == "ollama":
        payload = {"query": query}
    elif kind == "deepseek":
        payload = {"query": query[:128], "count": max_results, "need_content": False}
    elif kind == "parallel":
        payload = {
            "objective": query,
            "search_queries": [query],
            "advanced_settings": {"max_results": max_results},
        }
    elif kind == "querit":
        payload = {"query": query, "count": max_results}

    return url, headers, payload


def extract_json_items(payload: Any) -> list[dict[str, Any]]:
    """Normalize heterogeneous JSON search responses into a flat list of item dicts."""
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if not isinstance(payload, dict):
        return []

    if isinstance(payload.get("organic_results"), list):
        return [row for row in payload["organic_results"] if isinstance(row, dict)]
    if isinstance(payload.get("search_result"), list):
        return [row for row in payload["search_result"] if isinstance(row, dict)]
    if isinstance(payload.get("webpages"), list):
        return [row for row in payload["webpages"] if isinstance(row, dict)]

    results = payload.get("results")
    if isinstance(results, list):
        return [row for row in results if isinstance(row, dict)]
    if isinstance(results, dict):
        merged: list[dict[str, Any]] = []
        for branch in ("web", "news"):
            if isinstance(results.get(branch), list):
                merged.extend(row for row in results[branch] if isinstance(row, dict))
        if merged:
            return merged

    if isinstance(payload.get("organic"), list):
        return [row for row in payload["organic"] if isinstance(row, dict)]
    if isinstance(payload.get("web"), dict) and isinstance(payload["web"].get("results"), list):
        return [row for row in payload["web"]["results"] if isinstance(row, dict)]

    data = payload.get("data")
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        for key in ("web", "results"):
            if isinstance(data.get(key), list):
                return [row for row in data[key] if isinstance(row, dict)]
        web_pages = data.get("webPages")
        if isinstance(web_pages, dict) and isinstance(web_pages.get("value"), list):
            return [row for row in web_pages["value"] if isinstance(row, dict)]
    return []


def format_json_row(row: dict[str, Any], source_name: str) -> dict[str, str]:
    snippets = row.get("snippets")
    snippet_text = (
        " ".join(str(s) for s in snippets if s)
        if isinstance(snippets, list)
        else row.get("snippet")
        or row.get("summary")
        or row.get("description")
        or row.get("content")
        or row.get("text")
        or ""
    )
    return {
        "title": str(row.get("title") or row.get("name") or ""),
        "url": str(row.get("url") or row.get("link") or ""),
        "snippet": str(snippet_text),
        "source": source_name,
        "published_at": str(
            row.get("publishedDate")
            or row.get("published_at")
            or row.get("publish_date")
            or row.get("date")
            or row.get("page_age")
            or ""
        ),
    }


def auto_readers_from_backends(backends: list[Any]) -> list[ReaderSpec]:
    """Build fallback reader specs from enabled search backends that also support content extraction."""
    specs: list[ReaderSpec] = []
    for backend in backends:
        enabled = (
            backend.get("enabled", True) if isinstance(backend, dict) else getattr(backend, "enabled", True)
        )
        if not enabled:
            continue
        kind = str(
            backend.get("kind", "") if isinstance(backend, dict) else getattr(backend, "kind", "") or ""
        )
        raw_key = backend.get("api_key", "") if isinstance(backend, dict) else getattr(backend, "api_key", "")
        api_key = str(raw_key or "").strip()
        if kind not in READER_CAPABLE_KINDS or not api_key:
            continue
        raw_endpoint = (
            backend.get("endpoint", "") if isinstance(backend, dict) else getattr(backend, "endpoint", "")
        )
        endpoint = str(raw_endpoint or "").strip()
        if kind == "jina":
            specs.append(ReaderSpec(kind="jina_prefix", url_prefix="https://r.jina.ai/", api_key=api_key))
        else:
            specs.append(ReaderSpec(kind=kind, api_key=api_key, endpoint=endpoint))
    return specs


def build_reader_request(reader: Any, target_url: str) -> tuple[str, dict[str, str], dict[str, Any] | None]:
    """Return (request_url, headers, payload) for a configured or auto-reused reader."""
    kind = getattr(reader, "kind", "jina_prefix") or "jina_prefix"
    api_key = str(getattr(reader, "api_key", "") or "").strip()
    endpoint = str(getattr(reader, "endpoint", "") or "").strip()
    url_prefix = str(getattr(reader, "url_prefix", "") or "").strip()

    if kind == "jina_prefix" or (
        url_prefix and kind not in ("firecrawl", "tavily", "exa", "anysearch", "deepseek")
    ):
        prefix = url_prefix or "https://r.jina.ai/"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        return prefix.rstrip("/") + "/" + target_url, headers, None

    if kind == "firecrawl":
        url = _resolve_action_url(endpoint, "https://api.firecrawl.dev/v2/scrape", "/scrape")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        return url, headers, {"url": target_url, "formats": ["markdown"]}

    if kind == "tavily":
        url = _resolve_action_url(endpoint, "https://api.tavily.com/extract", "/extract")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        return url, headers, {"urls": [target_url]}

    if kind == "exa":
        url = _resolve_action_url(endpoint, "https://api.exa.ai/contents", "/contents")
        headers = {"x-api-key": api_key} if api_key else {}
        return url, headers, {"urls": [target_url], "text": True}

    if kind == "anysearch":
        url = _resolve_action_url(endpoint, "https://api.anysearch.com/v1/extract", "/extract")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        return url, headers, {"url": target_url}

    if kind == "deepseek":
        url = _resolve_action_url(endpoint, "https://api.deepseek.com/v1/tools/fetch", "/fetch")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        return url, headers, {"url": target_url}

    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    return url_prefix.rstrip("/") + "/" + target_url, headers, None


def parse_reader_json(kind: str, body: bytes) -> tuple[str, str] | None:
    """Extract (title, text) from JSON-based reader API responses."""
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    if kind == "firecrawl":
        item = data.get("data") if isinstance(data.get("data"), dict) else {}
        meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        text = str(item.get("markdown") or item.get("content") or "")
        return str(meta.get("title") or ""), text

    if kind in ("tavily", "exa"):
        rows = data.get("results") if isinstance(data.get("results"), list) else []
        if rows and isinstance(rows[0], dict):
            row = rows[0]
            return str(row.get("title") or ""), str(
                row.get("raw_content") or row.get("text") or row.get("content") or ""
            )
        return None

    if kind == "anysearch":
        item = data.get("data") if isinstance(data.get("data"), dict) else {}
        return str(item.get("title") or ""), str(item.get("content") or "")

    if kind == "deepseek":
        return str(data.get("title") or ""), str(data.get("content") or "")

    return None
