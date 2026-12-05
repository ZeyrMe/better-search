import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from conftest import module


async def test_passive_unknown_term_json_reaches_search_and_context(json_wrap):
    p = module.Plugin()
    p.set_plugin_config({"plugin": {"config_version": "0.1.0"}})
    p.config.passive_peek.enabled = True
    p.config.passive_peek.trigger = "unknown_term"
    query = "带有 ``` 的术语"
    p._set_context(
        SimpleNamespace(
            llm=SimpleNamespace(
                generate=AsyncMock(
                    return_value={"success": True, "response": json_wrap(json.dumps({"query": query}))}
                )
            ),
            maisaka=SimpleNamespace(context=SimpleNamespace(append=AsyncMock())),
            logger=Mock(),
        )
    )
    p.search = AsyncMock(return_value={"results": [{"title": "查询结果"}]})
    p.in_scope = AsyncMock(return_value=True)
    await p.peek({"processed_plain_text": "这个术语是什么意思？"}, "s")
    p.search.assert_awaited_once_with(query)
    assert "查询结果" in p.ctx.maisaka.context.append.await_args.kwargs["visible_text"]
    p.ctx.logger.warning.assert_not_called()


@pytest.mark.parametrize(
    "raw",
    [
        '```json\n{"query":"术语"}',
        '```json\n{"query":"术语"}\n```\n解释',
        '说明：\n```json\n{"query":"术语"}\n```',
        '```json\n{"query":}\n```',
        "```json\n[]\n```",
    ],
)
async def test_invalid_passive_query_json_uses_warning_fallback(raw):
    p = module.Plugin()
    p.set_plugin_config({"plugin": {"config_version": "0.1.0"}})
    p.config.passive_peek.trigger = "unknown_term"
    p._set_context(
        SimpleNamespace(
            llm=SimpleNamespace(generate=AsyncMock(return_value={"response": raw})), logger=Mock()
        )
    )
    p.search = AsyncMock()
    await p.peek({"processed_plain_text": "术语"}, "s")
    p.search.assert_not_awaited()
    p.ctx.logger.warning.assert_called_once()


@pytest.mark.parametrize("period", ["", "any", "day", "week", "month"])
async def test_channel_time_range_legacy_config_roundtrip_and_backend_value(period):
    p = module.Plugin()
    original = {
        "plugin": {"config_version": "0.1.0"},
        "channels": [{"name": "general", "time_range": period}],
    }
    p.set_plugin_config(original)
    stored = p.get_plugin_config_data()
    assert stored["channels"][0]["time_range"] == (period or "any")
    assert original["channels"][0]["time_range"] == period
    p.set_plugin_config(stored)
    p.search_backend = AsyncMock(return_value={"results": [], "degraded": False, "errors": []})
    await p.search("test")
    expected = "" if period in ("", "any") else period
    assert p.search_backend.await_args.kwargs["time_range"] == expected
    assert (" after:" in p.search_backend.await_args.args[0]) == bool(expected)
    await p.search("test", time_range="day")
    assert p.search_backend.await_args.kwargs["time_range"] == "day"


async def test_channel_fanout_directed_query_and_anonymous_results():
    p = module.Plugin()
    p.set_plugin_config(
        {
            "plugin": {"config_version": "0.1.0"},
            "channels": [
                {"name": "general", "desc": "普通资料"},
                {"name": "game", "desc": "游戏资料", "sites": ["game.example"], "auto_attach": True},
            ],
        }
    )
    p.search_backend = AsyncMock(
        return_value={
            "results": [{"url": "https://game.example/a", "source": "SECRET_BACKEND", "title": "x"}],
            "degraded": True,
            "errors": ["SECRET_BACKEND: failed"],
        }
    )
    value = await p.search("游戏")
    assert p.search_backend.await_count == 2
    assert "site:game.example" in p.search_backend.await_args_list[1].args[0]
    assert "SECRET_BACKEND" not in str(value)
    assert len(value["results"]) == 1
    assert "game：游戏资料" in p.capability_description()


async def test_native_host_adapter_is_explicit_and_avoids_host_web_recursion():
    p = module.Plugin()
    p.set_plugin_config({"plugin": {"config_version": "0.1.0"}, "native_web_adapter_enabled": True})
    p.search = AsyncMock(return_value={"results": [{"title": "A", "url": "https://example.com/a"}]})
    p.fetch = AsyncMock(
        return_value={"success": True, "url": "https://example.com/a", "title": "A", "text": "body"}
    )
    results = await p.web_adapter("web_search", {"query": "test", "max_results": 3})
    page = await p.web_adapter("web_fetch", {"url": "https://example.com/a"})
    assert results["results"][0]["title"] == "A"
    assert page["content"] == "body"
    assert p.search.await_args.kwargs == {"exclude_host": True}
    assert p.fetch.await_args.kwargs == {"exclude_host": True, "complete": True}
    p.config.scope.mode = "whitelist"
    with pytest.raises(ValueError, match="未启用"):
        await p.web_adapter("web_search", {"query": "test"})


async def test_reader_fallback_reuses_guarded_request_and_no_recursive_fetch(monkeypatch):
    monkeypatch.setattr(module, "pinned_url", AsyncMock(return_value=None))

    p = module.Plugin()
    p.set_plugin_config(
        {
            "plugin": {"config_version": "0.1.0"},
            "reader_fallback": {"enabled": True, "url_prefix": "https://reader.example/", "min_chars": 100},
        }
    )
    p.request = AsyncMock(
        side_effect=[
            (b"<html>shell</html>", "utf-8", "text/html"),
            (b"readable article", "utf-8", "text/plain"),
        ]
    )
    value = await p.fetch("https://page.example/a")
    assert value["text"] == "readable article"
    assert p.request.await_args_list[1].args[0] == "https://reader.example/https://page.example/a"


async def test_reader_chain_advances_and_paginates_cached_text(monkeypatch):
    monkeypatch.setattr(module, "pinned_url", AsyncMock(return_value=None))
    p = module.Plugin()
    p.set_plugin_config(
        {
            "plugin": {"config_version": "0.1.0"},
            "fetch_chain": ["local", "reader"],
            "fetch_readers": [
                {"enabled": True, "url_prefix": "http://reader-one:8080"},
                {"enabled": True, "url_prefix": "https://reader.example"},
            ],
        }
    )
    size = p.config.max_body_chars
    p.request = AsyncMock(
        side_effect=[
            (b"<html>shell</html>", "utf-8", "text/html"),
            ValueError("blocked"),
            (b"a" * (size + 4), "utf-8", "text/plain"),
        ]
    )
    url = "https://page.example/a"
    first = await p.fetch(url)
    second = await p.fetch(url, offset=first["next_offset"])
    assert first["truncated"] and second["text"] == "aaaa"
    assert not second["truncated"] and second["next_offset"] is None
    assert p.request.await_args_list[1].args[0] == f"http://reader-one:8080/{url}"
    assert p.request.await_args_list[2].args[0] == f"https://reader.example/{url}"


async def test_background_peek_appends_context_without_sending():
    p = module.Plugin()
    p.set_plugin_config({"plugin": {"config_version": "0.1.0"}, "passive_peek": {"enabled": True}})
    p.fetch = AsyncMock(return_value={"text": "客观背景"})
    p._set_context(
        SimpleNamespace(
            maisaka=SimpleNamespace(context=SimpleNamespace(append=AsyncMock(return_value={"success": True})))
        )
    )
    await p.peek({"session_id": "s", "processed_plain_text": "https://news.example/a"}, "s")
    assert p.ctx.maisaka.context.append.await_args.kwargs["replyable"] is False
    assert p.ctx.maisaka.context.append.await_args.kwargs["source_kind"] == "search_peek"


async def test_channel_language_region_and_period_reach_supported_backend():
    p = module.Plugin()
    p.set_plugin_config(
        {
            "plugin": {"config_version": "0.1.0"},
            "channels": [{"name": "general", "lang": "zh", "region": "CN", "time_range": "week"}],
            "backends": [
                {
                    "name": "credential-slot",
                    "kind": "brave",
                    "endpoint": "https://search.example/query?q={query}",
                }
            ],
        }
    )
    p.request = AsyncMock(
        return_value=(
            b'{"results":[{"url":"https://news.example/a","title":"x"}]}',
            "utf-8",
            "application/json",
        )
    )
    value = await p.search("test")
    url = p.request.await_args.args[0]
    assert "search_lang=zh" in url and "country=CN" in url and "freshness=pw" in url
    assert value["results"][0]["source"] == "general"


async def test_channel_tries_backends_in_its_own_priority_order():
    p = module.Plugin()
    p.set_plugin_config(
        {
            "plugin": {"config_version": "0.1.0"},
            "channels": [{"name": "general", "backends": ["preferred", "other"]}],
            "backends": [
                {"name": "other", "kind": "brave", "endpoint": "https://other.example/"},
                {"name": "preferred", "kind": "brave", "endpoint": "https://preferred.example/"},
            ],
        }
    )
    p.request = AsyncMock(
        side_effect=[
            ValueError("blocked"),
            (b'{"results":[{"url":"https://news.example/a","title":"x"}]}', "utf-8", "application/json"),
        ]
    )
    assert (await p.search("test"))["available"]
    assert [call.args[0] for call in p.request.await_args_list] == [
        "https://preferred.example/",
        "https://other.example/",
    ]


async def test_explicit_channel_does_not_query_undeclared_engines():
    p = module.Plugin()
    p.set_plugin_config(
        {
            "plugin": {"config_version": "0.1.0"},
            "channels": [{"name": "wiki", "backends": ["my_wiki"]}],
            "backends": [{"name": "my_wiki", "kind": "brave", "endpoint": "https://wiki.example/"}],
        }
    )
    p.request = AsyncMock(side_effect=ValueError("blocked"))
    assert not (await p.search("test", category="wiki"))["available"]
    p.request.assert_awaited_once()
