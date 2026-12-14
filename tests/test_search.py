from unittest.mock import AsyncMock

import pytest
from conftest import module


@pytest.fixture
def plugin():
    instance = module.Plugin()
    instance.set_plugin_config({"plugin": {"config_version": "0.1.0"}})
    return instance


def test_clean_text_removes_script_and_navigation():
    assert (
        module.clean_text("<nav>menu</nav><main>Hello <b>world</b></main><script>x()</script>")
        == "Hello world"
    )


async def test_scoped_peer_must_pass_before_fetch_even_when_cached(plugin):
    plugin.config.scope.mode = "whitelist"
    plugin.config.scope.groups = ["allowed"]
    plugin.config.scope.exclude = ["user:excluded"]
    plugin.fetch = AsyncMock(return_value={"success": True, "text": "正文"})
    url = "https://docs.example/item"
    for group, user in [("outside", "someone"), ("allowed", "excluded"), ("", "")]:
        scope = dict(platform="qq", group_id=group, user_id=user, stream_id="s")
        assert (await plugin.api_can_fetch(**scope))["data"] == {"value": False}
        assert not (await plugin.api_fetch(url, **scope))["success"]
    plugin.fetch.assert_not_awaited()
    scope = dict(platform="qq", group_id="allowed", user_id="reader", stream_id="s")
    assert (await plugin.api_can_fetch(**scope))["data"] == {"value": True}
    assert (await plugin.api_fetch(url, **scope))["success"]
    assert (await plugin.api_fetch(url))["success"]
    plugin.config.enabled = False
    assert (await plugin.api_can_fetch(**scope))["data"] == {"value": False}


@pytest.mark.asyncio
async def test_json_source_fallback_and_cache(plugin, monkeypatch):
    from test_better_search.config_models import SearchSource

    plugin.config.sources = [SearchSource(name="local", kind="json", endpoint="https://x.test?q={query}")]
    calls = []

    async def fake_request(url, *, headers=None, payload=None, trusted_target=False):
        calls.append(url)
        return b'{"results":[{"title":"A","url":"https://example.com/a"}]}', "utf-8", "application/json"

    monkeypatch.setattr(plugin, "request", fake_request)
    first = await plugin.search("hello")
    second = await plugin.search("hello")
    assert first["results"][0]["title"] == "A"
    assert second == first
    assert len(calls) == 1


def test_configured_backend_keeps_free_fallback_sources(plugin):
    from test_better_search.config_models import SearchSource

    plugin.config.sources = [SearchSource(name="paid", kind="json", endpoint="https://paid.example/search")]
    assert [source.name for source in plugin.sources()] == ["paid", "duckduckgo", "bing"]


def test_json_engine_accepts_searxng_style_jsonpath(plugin):
    from test_better_search.config_models import SearchSource

    source = SearchSource(
        name="engine",
        kind="json_engine",
        endpoint="https://search.example/?q={query}",
        results_query="$.results[*]",
        url_query="link",
        title_query="title",
        content_query="snippet",
    )
    rows = plugin.parse_json_results(
        '{"results":[{"link":"https://example.com/a","title":"A","snippet":"B"}]}', source
    )
    assert rows == [
        {"url": "https://example.com/a", "title": "A", "snippet": "B", "source": "engine", "published_at": ""}
    ]


@pytest.mark.asyncio
async def test_fetch_rejects_non_http(plugin):
    result = await plugin.fetch("file:///etc/passwd")
    assert not result["success"]


def test_canonical_url_drops_tracking_query():
    assert (
        module.canonical_url("https://Example.com/a?utm_source=x&keep=1#fragment")
        == "https://Example.com/a?keep=1"
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://127.0.0.1/",
        "http://10.2.3.4/",
        "http://172.16.1.1/",
        "http://192.168.1.1/",
        "http://169.254.169.254/",
        "http://[::1]/",
        "http://[fe80::1]/",
        "http://[fc00::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://224.0.0.1/",
        "http://router.local/",
        "http://localhost./",
        "http://user:pass@example.com/",
        "http://intranet/",
    ],
)
def test_canonical_url_rejects_non_public_destinations(url):
    with pytest.raises(ValueError):
        module.canonical_url(url)


@pytest.mark.asyncio
async def test_dns_private_address_is_rejected_before_connection(plugin, monkeypatch):
    import socket

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.1", 80))],
    )
    response = await plugin.fetch("http://public.example/")
    assert not response["success"]
    assert "非公网" in response["error"]


@pytest.mark.asyncio
async def test_public_dns_is_pinned_and_redirect_to_private_is_rejected(plugin, monkeypatch):
    import socket

    import httpx

    calls = []
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 443))],
    )

    def handler(request):
        calls.append(request)
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    plugin.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        result = await plugin.fetch("https://public.example/")
    finally:
        await plugin.on_unload()
    assert not result["success"]
    assert len(calls) == 1
    assert calls[0].url.host == "93.184.215.14"
    assert calls[0].headers["host"] == "public.example"
    assert calls[0].extensions["sni_hostname"] == "public.example"


@pytest.mark.asyncio
async def test_public_fetch_rejects_https_downgrade(plugin, monkeypatch):
    import socket

    import httpx

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 443))],
    )
    calls = []

    def redirect(request):
        calls.append(request)
        return httpx.Response(302, headers={"location": "http://public.example/plain"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(redirect)) as client:
        plugin.client = client
        with pytest.raises(ValueError, match="HTTPS"):
            await plugin.request("https://public.example/")
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_every_redirect_resolves_and_validates_dns(plugin, monkeypatch):
    import socket

    import httpx

    seen = []

    def resolve(host, *args, **kwargs):
        seen.append(host)
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("93.184.215.14" if host == "public.example" else "10.0.0.1", 443),
            )
        ]

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    plugin.client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(302, headers={"location": "https://rebind.example/"})
        )
    )
    try:
        result = await plugin.fetch("https://public.example/")
    finally:
        await plugin.on_unload()
    assert not result["success"]
    assert seen == ["public.example", "rebind.example"]


@pytest.mark.asyncio
async def test_endpoint_redirect_uses_public_transport_without_reusing_headers_or_cookies(monkeypatch):
    import socket

    import httpx
    from test_better_search import network

    requests = []

    def destination(request):
        requests.append(request)
        return httpx.Response(200, content=b"feed", headers={"etag": "destination"})

    def redirect(request):
        return httpx.Response(301, headers={"location": "https://cdn.example/feed", "set-cookie": "a=b"})

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *args, **kwargs: [(socket.AF_INET, 1, 6, "", ("93.184.215.14", 443))]
    )
    monkeypatch.setattr(
        network,
        "public_client",
        lambda *_: (httpx.AsyncClient(transport=httpx.MockTransport(destination)), None),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(redirect)) as client:
        _, body, metadata = await network.read_endpoint(
            client,
            "http://feed.example/feed",
            budget=1,
            max_bytes=100,
            headers={"If-None-Match": "origin"},
            public_redirects=network.NetworkConfig(),
        )
        assert body == b"feed" and "etag" not in metadata
        with pytest.raises(network.NetworkFailure, match="redirect_denied"):
            await network.read_endpoint(
                client,
                "http://feed.example/feed",
                budget=1,
                max_bytes=100,
                headers={"X-Token": "example"},
                public_redirects=network.NetworkConfig(),
            )
    assert len(requests) == 1
    assert requests[0].url.host == "93.184.215.14" and requests[0].headers["host"] == "cdn.example"
    assert "cookie" not in requests[0].headers and "if-none-match" not in requests[0].headers


@pytest.mark.asyncio
async def test_tavily_adapter_uses_json_post(plugin, monkeypatch):
    from test_better_search.config_models import SearchSource

    plugin.config.sources = [
        SearchSource(
            name="tavily", kind="tavily", endpoint="https://api.tavily.com/search", api_key="instance-key"
        )
    ]
    calls = []

    async def request(url, *, headers=None, payload=None, trusted_target=False):
        calls.append((headers, payload))
        return (
            b'{"results":[{"title":"A","url":"https://example.com/a","content":"summary"}]}',
            "utf-8",
            "application/json",
        )

    monkeypatch.setattr(plugin, "request", request)
    result = await plugin.search("hello")
    assert result["available"]
    assert calls == [({"Authorization": "Bearer instance-key"}, {"query": "hello", "max_results": 5})]
    assert result["results"][0]["snippet"] == "summary"


@pytest.mark.asyncio
@pytest.mark.parametrize("location", ["http://public.example/search", "https://other.example/search"])
async def test_api_credentials_do_not_follow_scheme_or_origin_changes(plugin, monkeypatch, location):
    import socket

    import httpx

    calls = []
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 443))],
    )

    def handler(request):
        calls.append(request)
        return httpx.Response(307, headers={"location": location})

    plugin.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        with pytest.raises(ValueError, match="凭据"):
            await plugin.request("https://public.example/search", payload={"api_key": "instance-key"})
    finally:
        await plugin.on_unload()
    assert len(calls) == 1
    assert calls[0].headers["connection"] == "close"


def test_legacy_domain_and_header_config_survives_sdk_normalization():
    plugin = module.Plugin()
    plugin.set_plugin_config(
        {
            "plugin": {"config_version": "0.1.0"},
            "scope_domains": {"wiki": ["wiki.example"]},
            "sources": [{"name": "test", "headers": {"X-Test": "opaque"}}],
        }
    )
    stored = plugin.get_plugin_config_data()
    assert "scope_domains" not in stored
    assert stored["domain_routes"] == [{"scope": "wiki", "domains": ["wiki.example"]}]
    assert stored["sources"][0]["headers"] == [{"name": "X-Test", "value": "opaque"}]
    plugin.set_plugin_config(stored)
    assert plugin.config.scope_domains["wiki"] == ["wiki.example"]


def test_search_source_auto_names_and_depends_on_metadata():
    from test_better_search.config_models import Config, SearchSource

    cfg = Config(
        backends=[
            SearchSource(kind="tavily", api_key="k1"),
            SearchSource(kind="tavily", api_key="k2"),
            SearchSource(kind="firecrawl", api_key="k3"),
        ]
    )
    assert [row.name for row in cfg.backends] == ["tavily", "tavily_2", "firecrawl"]
    assert SearchSource.model_fields["categories"].json_schema_extra["depends_on"] == "kind"
    assert SearchSource.model_fields["results_query"].json_schema_extra["depends_on"] == "kind"
    assert SearchSource.model_fields["api_key"].json_schema_extra["depends_on"] == "kind"


@pytest.mark.parametrize(
    ("kind", "response_json", "expected_title", "expected_snippet"),
    [
        (
            "firecrawl",
            '{"success":true,"data":{"web":[{"title":"FC","url":"https://fc.example/1","description":"desc"}]}}',
            "FC",
            "desc",
        ),
        (
            "zhipu",
            '{"search_result":[{"title":"ZP","link":"https://zp.example/1","content":"zhipu body"}]}',
            "ZP",
            "zhipu body",
        ),
        (
            "metaso",
            '{"webpages":[{"title":"MS","link":"https://ms.example/1","snippet":"metaso body"}]}',
            "MS",
            "metaso body",
        ),
        (
            "perplexity",
            '{"results":[{"title":"PPX","url":"https://ppx.example/1","text":"ppx body","date":"2026-12-01"}]}',
            "PPX",
            "ppx body",
        ),
        (
            "serpapi",
            '{"organic_results":[{"title":"SA","link":"https://sa.example/1","snippet":"serp body"}]}',
            "SA",
            "serp body",
        ),
        (
            "you",
            '{"results":{"web":[{"title":"YOU","url":"https://you.example/1","snippets":["you snippet"]}]}}',
            "YOU",
            "you snippet",
        ),
        (
            "kagi",
            '{"data":[{"title":"KG","url":"https://kg.example/1","snippet":"kagi body"}]}',
            "KG",
            "kagi body",
        ),
        (
            "linkup",
            '{"results":[{"name":"LU","url":"https://lu.example/1","content":"linkup body"}]}',
            "LU",
            "linkup body",
        ),
        (
            "anysearch",
            '{"code":0,"data":{"results":[{"title":"AS","url":"https://as.example/1","snippet":"any body"}]}}',
            "AS",
            "any body",
        ),
        (
            "ollama",
            '{"results":[{"title":"OL","url":"https://ol.example/1","content":"ollama body"}]}',
            "OL",
            "ollama body",
        ),
        (
            "deepseek",
            '{"results":[{"title":"DS","url":"https://ds.example/1","snippet":"ds body"}]}',
            "DS",
            "ds body",
        ),
    ],
)
@pytest.mark.asyncio
async def test_new_search_providers_request_and_parse(
    plugin, monkeypatch, kind, response_json, expected_title, expected_snippet
):
    from test_better_search.config_models import SimpleBackend

    plugin.config.backends = [SimpleBackend(kind=kind, api_key="test-key")]
    captured = []

    async def fake_request(url, *, headers=None, payload=None, trusted_target=False):
        captured.append((url, headers, payload, trusted_target))
        return response_json.encode(), "utf-8", "application/json"

    monkeypatch.setattr(plugin, "request", fake_request)
    res = await plugin.search("hello world", exclude_host=True)
    assert res["available"] is True
    assert res["results"][0]["title"] == expected_title
    assert res["results"][0]["snippet"] == expected_snippet
    assert captured[0][3] is True


@pytest.mark.asyncio
async def test_fetch_auto_reuses_search_backend_key_for_reader_fallback(plugin, monkeypatch):
    from test_better_search.config_models import SimpleBackend

    plugin.config.backends = [SimpleBackend(kind="firecrawl", api_key="fc-secret")]
    plugin.config.fetch_chain = ["local", "reader"]

    async def fake_pinned_url(url):
        return url

    async def fake_request(url, *, headers=None, payload=None, trusted_target=False):
        if "api.firecrawl.dev" in url:
            assert headers.get("Authorization") == "Bearer fc-secret"
            assert payload == {"url": "https://blocked.example/post", "formats": ["markdown"]}
            return (
                b'{"success":true,"data":{"markdown":"Recovered article body","metadata":{"title":"Recovered"}}}',
                "utf-8",
                "application/json",
            )
        return b"<html><body></body></html>", "utf-8", "text/html"

    monkeypatch.setattr(module, "pinned_url", fake_pinned_url)
    monkeypatch.setattr(plugin, "request", fake_request)

    page = await plugin.fetch("https://blocked.example/post")
    assert page["success"] is True
    assert page["title"] == "Recovered"
    assert page["text"] == "Recovered article body"
    assert page["source"] == "reader"


def test_simple_backend_hides_advanced_fields_and_routes_custom_sources():
    from test_better_search.config_models import Config, SearchSource, SimpleBackend

    visible = [
        name
        for name, info in SimpleBackend.model_fields.items()
        if not (info.json_schema_extra or {}).get("hidden")
    ]
    assert visible == ["enabled", "kind", "api_key", "endpoint", "name"]

    cfg = Config(
        backends=[
            SimpleBackend(kind="bocha", api_key="b-key"),
            SearchSource(kind="json_engine", endpoint="https://x.test", results_query="$.items"),
        ]
    )
    assert [row.name for row in cfg.backends] == ["bocha"]
    assert [row.name for row in cfg.custom_sources] == ["json_engine"]


@pytest.mark.asyncio
async def test_passive_peek_ignores_urls_inside_reply_quote(plugin, monkeypatch):
    fetched = []

    async def fake_fetch(url, *args, **kwargs):
        fetched.append(url)
        return {"success": True, "text": "body"}

    monkeypatch.setattr(plugin, "fetch", fake_fetch)
    plugin.config.passive_peek.enabled = True
    await plugin.peek(
        {
            "session_id": "s",
            "processed_plain_text": "[回复了张三的消息: [图片] https://quoted.example/old] 哈哈哈确实",
        },
        "s",
    )
    assert fetched == []
