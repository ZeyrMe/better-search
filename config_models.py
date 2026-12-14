from typing import Literal

from maibot_sdk import Field, PluginConfigBase
from pydantic import AliasChoices, field_validator, model_validator

from .ecosystem import ScopeConfig
from .network import NetworkConfig
from .providers import API_KEY_KINDS


class Header(PluginConfigBase):
    name: str = Field(
        default="",
        description="HTTP 请求头名称。",
        json_schema_extra={
            "label": "请求头名",
            "placeholder": "写请求头字段名，如 X-API-Key 或 Authorization",
        },
    )
    value: str = Field(
        default="",
        description="请求头内容；密钥只保存在本地实例里。",
        json_schema_extra={
            "label": "请求头值",
            "input_type": "password",
            "placeholder": "填对应的密钥或 Token（仅存本地）",
        },
    )


class DomainRoute(PluginConfigBase):
    scope: str = Field(default="web", description="搜索能力范围名", json_schema_extra={"label": "范围名"})
    domains: list[str] = Field(
        default_factory=list, description="偏好域名", json_schema_extra={"label": "偏好域名"}
    )


_CUSTOM_ONLY_KINDS = frozenset({"json", "json_engine", "xpath", "url_template"})
_CUSTOM_ONLY_FIELDS = ("search_url", "results_query", "categories", "engines", "headers")


class SimpleBackend(PluginConfigBase):
    enabled: bool = Field(
        default=True,
        description="是否启用这个搜索后端。",
        json_schema_extra={"label": "启用"},
    )
    kind: Literal[
        "tavily",
        "exa",
        "firecrawl",
        "bocha",
        "zhipu",
        "metaso",
        "perplexity",
        "serper",
        "serpapi",
        "brave",
        "kagi",
        "you",
        "linkup",
        "jina",
        "anysearch",
        "ollama",
        "deepseek",
        "parallel",
        "querit",
        "searxng",
        "host_web",
        "duckduckgo",
        "bing",
    ] = Field(
        default="tavily",
        description="接入协议类型。",
        json_schema_extra={
            "label": "接口类型",
            "enum_labels": {
                "tavily": "Tavily（中文事实检索稳，兼职正文提取）",
                "exa": "Exa（语义检索友好，兼职正文提取）",
                "firecrawl": "Firecrawl（搜+抓一体，强项 JS 渲染转正文）",
                "bocha": "博查 Bocha（国内中文检索）",
                "zhipu": "智谱 / Z.ai（Web Search API）",
                "metaso": "秘塔 Metaso（中文搜索 API）",
                "perplexity": "Perplexity（Search API）",
                "serper": "Serper（Google 搜索接口）",
                "serpapi": "SerpApi（Google/多引擎 SERP）",
                "brave": "Brave Search（全球网页检索）",
                "kagi": "Kagi（高质量无广告搜索）",
                "you": "You.com（AI 网页与新闻检索）",
                "linkup": "Linkup（AI Grounding 检索）",
                "jina": "Jina（s.jina.ai 搜索 + r.jina.ai 正文）",
                "anysearch": "AnySearch（搜索 + 提取一体）",
                "ollama": "Ollama（Web Search API）",
                "deepseek": "DeepSeek（tools/search + fetch）",
                "parallel": "Parallel（AI Search API）",
                "querit": "Querit（多语种与代码检索）",
                "searxng": "SearXNG（自建元搜索引擎实例）",
                "host_web": "host_web（直接复用宿主内置联网搜索）",
                "duckduckgo": "DuckDuckGo（免密钥 HTML 抓取）",
                "bing": "Bing（免密钥 HTML 抓取）",
            },
        },
    )
    api_key: str = Field(
        default="",
        description="API 密钥（仅存在本地 config.toml）。",
        json_schema_extra={
            "label": "API 密钥",
            "input_type": "password",
            "placeholder": "填入对应平台 API Key；免密钥/SearXNG/host_web 留空",
        },
    )
    endpoint: str = Field(
        default="",
        description="接口地址或自定义代理/镜像地址；主流接口留空即用官方地址，SearXNG 填实例地址。",
        json_schema_extra={
            "label": "接口地址（选填）",
            "placeholder": "主流接口留空用官方地址；SearXNG 或中转站填实际 URL",
        },
    )
    name: str = Field(
        default="",
        description="后端代号，留空自动按接口类型命名；仅频道引用时需自定义。",
        json_schema_extra={
            "label": "后端代号（选填）",
            "placeholder": "留空自动按接口类型命名（如 bocha）",
        },
    )
    domains: list[str] = Field(
        default_factory=list,
        description="该后端优先照顾的网站域名。",
        json_schema_extra={"label": "优先域名", "hidden": True},
    )
    scopes: list[str] = Field(
        default_factory=list,
        description="限定适用的范围，留空表示全部可用。",
        json_schema_extra={"label": "适用范围", "hidden": True},
    )


class SearchSource(PluginConfigBase):
    enabled: bool = Field(
        default=True,
        description="是否启用这个搜索后端。",
        json_schema_extra={"label": "启用"},
    )
    kind: Literal[
        "tavily",
        "exa",
        "firecrawl",
        "bocha",
        "zhipu",
        "metaso",
        "perplexity",
        "serper",
        "serpapi",
        "brave",
        "kagi",
        "you",
        "linkup",
        "jina",
        "anysearch",
        "ollama",
        "deepseek",
        "parallel",
        "querit",
        "searxng",
        "host_web",
        "duckduckgo",
        "bing",
        "json",
        "json_engine",
        "xpath",
        "url_template",
    ] = Field(
        default="tavily",
        description="接入协议类型。",
        json_schema_extra={
            "label": "接口类型",
            "enum_labels": {
                "tavily": "Tavily（中文事实检索稳，兼职正文提取）",
                "exa": "Exa（语义检索友好，兼职正文提取）",
                "firecrawl": "Firecrawl（搜+抓一体，强项 JS 渲染转正文）",
                "bocha": "博查 Bocha（国内中文检索）",
                "zhipu": "智谱 / Z.ai（Web Search API）",
                "metaso": "秘塔 Metaso（中文搜索 API）",
                "perplexity": "Perplexity（Search API）",
                "serper": "Serper（Google 搜索接口）",
                "serpapi": "SerpApi（Google/多引擎 SERP）",
                "brave": "Brave Search（全球网页检索）",
                "kagi": "Kagi（高质量无广告搜索）",
                "you": "You.com（AI 网页与新闻检索）",
                "linkup": "Linkup（AI Grounding 检索）",
                "jina": "Jina（s.jina.ai 搜索 + r.jina.ai 正文）",
                "anysearch": "AnySearch（搜索 + 提取一体）",
                "ollama": "Ollama（Web Search API）",
                "deepseek": "DeepSeek（tools/search + fetch）",
                "parallel": "Parallel（AI Search API）",
                "querit": "Querit（多语种与代码检索）",
                "searxng": "SearXNG（自建元搜索引擎实例）",
                "host_web": "host_web（直接复用宿主内置联网搜索）",
                "duckduckgo": "DuckDuckGo（免密钥 HTML 抓取）",
                "bing": "Bing（免密钥 HTML 抓取）",
                "json": "json（自定义 JSON 接口模板）",
                "json_engine": "json_engine（通用 JSON 规则提取）",
                "xpath": "xpath（通用网页 XPath 提取）",
                "url_template": "url_template（Chrome 风格 %s 直查正文）",
            },
        },
    )
    name: str = Field(
        default="",
        description="后端代号，留空自动按接口类型命名；仅频道引用时需自定义。",
        json_schema_extra={
            "label": "后端代号（选填）",
            "placeholder": "留空自动按接口类型命名（如 tavily）",
        },
    )
    api_key: str = Field(
        default="",
        description="API 密钥（仅存在本地 config.toml）。",
        json_schema_extra={
            "label": "API 密钥",
            "input_type": "password",
            "placeholder": "填入对应平台 API Key（仅存本地）",
            "depends_on": "kind",
            "depends_value": list(API_KEY_KINDS),
        },
    )
    endpoint: str = Field(
        default="",
        description="接口地址或自定义代理/镜像地址；主流接口留空即用官方地址，searxng/json 必填实际地址。",
        json_schema_extra={
            "label": "接口地址（选填）",
            "placeholder": "主流接口留空即用官方地址；自建 SearXNG 或中转站填实际 URL",
        },
    )
    search_url: str = Field(
        default="",
        description="支持 %s 或 {query} 占位的搜索页或接口地址模板，不填则使用下方接口地址或官方默认地址。",
        json_schema_extra={
            "label": "搜索地址模板",
            "placeholder": "如 https://zh.moegirl.org.cn/index.php?search=%s",
            "depends_on": "kind",
            "depends_value": ["json", "json_engine", "xpath", "url_template"],
        },
    )
    results_query: str = Field(
        default="",
        validation_alias=AliasChoices("results_query", "results_xpath"),
        description="仅 json_engine 或 xpath 类型需要：填写定位结果列表的 JSON 路径或 XPath。",
        json_schema_extra={
            "label": "结果列表路径",
            "placeholder": "如 $.items 或 //div[@class='result']",
            "depends_on": "kind",
            "depends_value": ["json_engine", "xpath"],
        },
    )
    url_query: str = Field(
        default="url",
        validation_alias=AliasChoices("url_query", "url_xpath"),
        description="仅 json_engine 或 xpath 类型需要：从单条结果提取网页链接的路径或 XPath。",
        json_schema_extra={
            "label": "结果链接路径",
            "placeholder": "默认 url；XPath 可写 .//a/@href",
            "depends_on": "kind",
            "depends_value": ["json_engine", "xpath"],
        },
    )
    title_query: str = Field(
        default="title",
        validation_alias=AliasChoices("title_query", "title_xpath"),
        description="仅 json_engine 或 xpath 类型需要：从单条结果提取标题的路径或 XPath。",
        json_schema_extra={
            "label": "结果标题路径",
            "placeholder": "默认 title；XPath 可写 .//h3",
            "depends_on": "kind",
            "depends_value": ["json_engine", "xpath"],
        },
    )
    content_query: str = Field(
        default="content",
        validation_alias=AliasChoices("content_query", "content_xpath"),
        description="仅 json_engine 或 xpath 类型需要：从单条结果提取摘要正文的路径或 XPath。",
        json_schema_extra={
            "label": "结果摘要路径",
            "placeholder": "默认 content；XPath 可写 .//p",
            "depends_on": "kind",
            "depends_value": ["json_engine", "xpath"],
        },
    )
    categories: list[str] = Field(
        default_factory=list,
        description="仅 searxng 类型需要：限定搜索分类名称（如 general、it、science）。",
        json_schema_extra={
            "label": "SearXNG 分类",
            "placeholder": "例如 general、it",
            "depends_on": "kind",
            "depends_value": "searxng",
        },
    )
    engines: list[str] = Field(
        default_factory=list,
        description="仅 searxng 类型需要：显式指定要调用的引擎名（如 wikipedia、github）。",
        json_schema_extra={
            "label": "SearXNG 引擎",
            "placeholder": "例如 wikipedia、github；留空用实例默认",
            "depends_on": "kind",
            "depends_value": "searxng",
        },
    )
    headers: list[Header] = Field(
        default_factory=list,
        description="需要额外携带的请求头。",
        json_schema_extra={
            "label": "附加请求头",
            "depends_on": "kind",
            "depends_value": ["json", "json_engine", "xpath", "searxng"],
        },
    )

    @field_validator("headers", mode="before")
    @classmethod
    def legacy_headers(cls, value):
        return (
            [{"name": name, "value": text} for name, text in value.items()]
            if isinstance(value, dict)
            else value
        )

    domains: list[str] = Field(
        default_factory=list,
        description="该后端优先照顾的网站域名。",
        json_schema_extra={"label": "优先域名", "hidden": True},
    )
    scopes: list[str] = Field(
        default_factory=list,
        description="限定适用的范围，留空表示全部可用。",
        json_schema_extra={"label": "适用范围", "hidden": True},
    )


class Channel(PluginConfigBase):
    name: str = Field(
        default="general",
        description="对外暴露的能力代号（比如 general、game、meme、wiki）。",
        json_schema_extra={
            "label": "频道代号",
            "placeholder": "写能力用途英文短名，如 general、game、meme、wiki",
        },
    )
    desc: str = Field(
        default="查网页资料、百科知识与近期动态",
        description="告诉模型这个频道擅长查什么，绝对不要写谷歌/必应/Tavily 等品牌名。",
        json_schema_extra={
            "label": "能力说明",
            "placeholder": "向模型介绍该能力用途，如：查游戏攻略、角色机制与官方公告",
        },
    )
    auto_attach: bool = Field(
        default=False,
        description="打开后，每次常规搜索都会自动顺带把这路频道一起查了。",
        json_schema_extra={"label": "默认顺带查"},
    )
    sites: list[str] = Field(
        default_factory=list,
        description="只填域名就能自动按 site: 定向搜索，无需单配 API。",
        json_schema_extra={
            "label": "限定网站",
            "placeholder": "填网站域名即可限定站内搜索，如 wiki.biligame.com；不限则留空",
        },
    )
    backends: list[str] = Field(
        default_factory=list,
        description="按优先顺序填引擎凭证池里的后端代号；留空自动复用通用后端。",
        json_schema_extra={
            "label": "指定后端",
            "placeholder": "填下方引擎池里的后端代号（按故障切换顺序）；留空自动复用默认后端",
        },
    )
    time_range: Literal["any", "day", "week", "month"] = Field(
        default="any",
        description="偏好的信息新旧范围。",
        json_schema_extra={
            "label": "时效偏好",
            "enum_labels": {
                "any": "any（不限时间）",
                "day": "day（尽量查一天内新内容）",
                "week": "week（近一周内）",
                "month": "month（近一月内）",
            },
        },
    )
    lang: str = Field(
        default="",
        description="偏好搜索语言代码，如 zh 或 en。",
        json_schema_extra={"label": "偏好语言", "placeholder": "选填语言代码，如 zh、en、ja；留空不限制"},
    )
    region: str = Field(
        default="",
        description="偏好地区代码，如 cn 或 jp。",
        json_schema_extra={"label": "偏好地区", "placeholder": "选填地区代码，如 cn、us、jp；留空不限制"},
    )


class ReaderConfig(PluginConfigBase):
    """普通抓取失败或遇到需要浏览器渲染的空白网页时，可交给外部 Reader 服务或复用搜索源密钥提取正文。"""

    __ui_label__ = "网页正文提取"
    auto_reuse_keys: bool = Field(
        default=True,
        description="开启后自动复用已启用的 Firecrawl / Tavily / Exa / Jina / AnySearch / DeepSeek 后端密钥来提取网页正文。",
        json_schema_extra={
            "label": "自动复用搜索源密钥",
            "order": 1,
            "hint": "建议开启：已在上方配置过这些搜索源的 API Key 时，遇到反爬或空白动态页会自动用来提取正文，无需重复填写。",
        },
    )
    enabled: bool = Field(
        default=False,
        description="启用下方独立指定的外部 Reader 服务。",
        json_schema_extra={
            "label": "启用独立 Reader 服务",
            "order": 2,
            "hint": "如果已开启「自动复用搜索源密钥」，通常无需再单独配置这里。",
        },
    )
    kind: Literal["jina_prefix", "firecrawl", "tavily", "exa", "anysearch", "deepseek"] = Field(
        default="jina_prefix",
        description="Reader 正文提取协议类型。",
        json_schema_extra={
            "label": "Reader 协议类型",
            "order": 3,
            "enum_labels": {
                "jina_prefix": "URL 前缀拼接（如 Jina https://r.jina.ai/）",
                "firecrawl": "Firecrawl（/v2/scrape 转 Markdown）",
                "tavily": "Tavily（/extract 正文提取）",
                "exa": "Exa（/contents 正文提取）",
                "anysearch": "AnySearch（/v1/extract 正文提取）",
                "deepseek": "DeepSeek（/v1/tools/fetch 正文提取）",
            },
        },
    )
    url_prefix: str = Field(
        default="",
        description="Reader 服务 URL 前缀，允许管理员明确配置私有实例。",
        json_schema_extra={
            "label": "Reader 前缀",
            "order": 4,
            "placeholder": "填写 Reader 服务地址前缀，如 https://r.jina.ai/",
            "hint": "填写 Reader 服务前缀，如 https://r.jina.ai/；只把网页 URL 交给该服务。",
            "depends_on": "kind",
            "depends_value": "jina_prefix",
        },
    )
    endpoint: str = Field(
        default="",
        description="自定义接口地址（留空使用对应协议官方地址）。",
        json_schema_extra={
            "label": "自定义接口地址",
            "order": 4,
            "placeholder": "留空使用官方地址",
            "depends_on": "kind",
            "depends_value": ["firecrawl", "tavily", "exa", "anysearch", "deepseek"],
        },
    )
    api_key: str = Field(
        default="",
        description="仅发送给你自己配置的外部正文提取服务。",
        json_schema_extra={
            "label": "正文服务密钥",
            "order": 5,
            "input_type": "password",
            "placeholder": "需要密钥的 Reader 服务填这里；不需要则留空",
        },
    )
    min_chars: int = Field(
        default=100,
        ge=0,
        le=2000,
        description="普通抓取拿回来的正文少于多少字时触发降级重抓。",
        json_schema_extra={
            "label": "触发降级字数",
            "order": 6,
            "hint": "单位：字数（默认 100）。正常新闻或词条通常远超 100 字，只有前端空壳页面才会低于该阈值。",
        },
    )


class PeekConfig(PluginConfigBase):
    """收到网页链接或聊天提及陌生词时，异步在后台抓取或搜索背景资料写入上下文，不打断正常对话。"""

    __ui_label__ = "后台自动搜索"
    enabled: bool = Field(
        default=False,
        description="开启后根据聊天内容自动在后台搜索或抓取背景资料写入上下文。",
        json_schema_extra={
            "label": "启用后台搜索",
            "order": 1,
            "hint": "默认关闭（通常由模型按需调用 smart_search 即可）；需要提前补充链接或新词背景时开启。",
        },
    )
    trigger: Literal["url", "unknown_term"] = Field(
        default="url",
        description="决定什么情况触发后台自动搜索。",
        json_schema_extra={
            "label": "触发方式",
            "order": 2,
            "enum_labels": {
                "url": "url（仅在消息包含 HTTP 链接时抓取标题和正文）",
                "unknown_term": "unknown_term（由小模型判断消息中是否有需要查背景的新词）",
            },
            "hint": "url 只读取新正文中的首条链接。unknown_term 去掉引用和网址后，让小模型判断剩余文字是否值得搜索。",
        },
    )
    model_task: str = Field(
        default="",
        description="用于判断该不该后台搜的小模型任务名，留空用宿主默认模型。",
        json_schema_extra={
            "label": "判断模型任务",
            "order": 3,
            "placeholder": "写 model_config.toml 里的任务名（如 utils）；留空沿用宿主默认模型",
            "hint": "建议填轻量低价模型任务（如 flash / utils），只在 trigger=unknown_term 时调用。",
        },
    )
    cooldown_seconds: float = Field(
        default=600,
        ge=1,
        le=86400,
        description="同一个会话间隔多少秒才允许再次后台自动搜索。",
        json_schema_extra={
            "label": "单聊冷却秒数",
            "order": 4,
            "hint": "单位：秒（默认 600 秒 = 10 分钟），防止群友连发链接或刷屏时反复触发后台查询。",
        },
    )
    max_chars: int = Field(
        default=500,
        ge=50,
        le=2000,
        description="塞进聊天上下文里的背景卡片最多保留多少字。",
        json_schema_extra={
            "label": "卡片字数上限",
            "order": 5,
            "hint": "单位：字数（默认 500）。卡片以只读客观背景注入且不可直接回复。",
        },
    )
    max_pending: int = Field(
        default=4,
        ge=1,
        le=32,
        description="最多同时后台任务",
        json_schema_extra={"label": "后台并发上限", "hidden": True},
    )
    timeout_seconds: float = Field(
        default=45,
        ge=1,
        le=120,
        description="后台任务超时",
        json_schema_extra={"label": "后台超时秒数", "hidden": True},
    )
    instruction: str = Field(
        default='看看这段对话里有没有提到大家可能不太熟的新梗、刚出的作品或具体新闻。需要查一下背景就返回 JSON {"query":"搜索词"}，不需要就返回 {"query":""}。对话：',
        description="让轻量模型判断是否值得后台查背景的提示语。",
        json_schema_extra={
            "label": "判断提示词",
            "order": 6,
            "hint": "必须要求返回含 query 字段的 JSON，空字符串代表不用查。",
        },
    )


class PluginInfo(PluginConfigBase):
    config_version: str = Field(default="0.2.0", description="配置版本，由 Runner 管理")


class Config(PluginConfigBase):
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    native_web_adapter_enabled: bool = Field(
        default=False,
        description="允许宿主调用本插件的全局联网适配器。仅用于未限制会话范围的实例。",
        json_schema_extra={"label": "宿主原生适配器", "hidden": True},
    )
    takeover_host_web_tools: bool = Field(
        default=True,
        description="在启用本插件的会话里自动收起宿主自带搜索入口，只留统一的一套搜索与抓取工具，同时继续复用宿主服务。",
        json_schema_extra={
            "label": "合并宿主搜索入口",
            "hint": "建议保持开启：既能保留宿主里配好的联网服务，又不会让模型面对两套重复工具不知怎么选。",
        },
    )
    fetch_chain: list[Literal["local", "host_web", "reader"]] = Field(
        default_factory=lambda: ["local", "host_web", "reader"],
        description="抓取网页正文时的尝试顺序（local 本地抽取 → host_web 宿主服务 → reader 外部提取）。",
        json_schema_extra={
            "label": "网页抓取顺序",
            "hint": "遇到反爬拦截或空白动态页时，会按这里排列的顺序依次尝试下一级。",
        },
    )
    fetch_concurrency: int = Field(
        default=4,
        ge=1,
        le=16,
        description="同时抓取网页正文的最大并发数量。",
        json_schema_extra={
            "label": "正文抓取并发",
            "hint": "默认 4。一般无需改动，避免并发过高触发目标站点限流。",
        },
    )
    scope: ScopeConfig = Field(default_factory=ScopeConfig, description="独立控制哪些群或人允许用搜索")
    show_advanced: bool = Field(
        default=False,
        description="展开网页正文提取、后台自动搜索与缓存超时等高阶选项。",
        json_schema_extra={
            "label": "显示高级设置",
            "order": 9,
            "hint": "不配搜索引擎也可使用免密钥默认源直接搜索；需要调超时、缓存或开启网页提取/后台搜索时再展开。",
        },
    )
    plugin: PluginInfo = Field(default_factory=PluginInfo)
    enabled: bool = Field(
        default=True,
        description="开启后可使用多源联网搜索与网页正文抓取。",
        json_schema_extra={
            "label": "启用搜索",
            "order": 1,
            "hint": "保留宿主联网配置也能使用。默认在插件生效的会话里合并重复工具。",
        },
    )
    channels: list[Channel] = Field(
        default_factory=lambda: [Channel()],
        description="按用途分类配置搜索频道；模型只看到频道代号与说明。",
        json_schema_extra={
            "label": "搜索频道",
            "order": 2,
            "hint": "新建垂直频道（如 game、wiki）并填写限定网站后，会自动使用通用后端拼接 site: 检索；勾选默认顺带查则在常规搜索时并发查询。",
        },
    )
    backends: list[SimpleBackend] = Field(
        default_factory=list,
        description="集中配置搜索接口与密钥，留空自动使用免密钥默认源。",
        json_schema_extra={
            "label": "搜索引擎配置",
            "order": 3,
            "hint": "只需选「接口类型」并填入 API Key 即可生效，其余字段均可留空；支持多源自动故障切换。",
        },
    )
    custom_sources: list[SearchSource] = Field(
        default_factory=list,
        description="高阶自定义规则源（XPath / JSON 路径提取 / SearXNG 分类引擎指定）。",
        json_schema_extra={
            "label": "自定义规则源",
            "hint": "仅需要自己写 XPath、JSONPath 规则或指定 SearXNG 引擎/请求头时填写。",
        },
    )
    reader_fallback: ReaderConfig = Field(default_factory=ReaderConfig)
    fetch_readers: list[ReaderConfig] = Field(
        default_factory=list,
        description="按顺序尝试的多个外部网页正文提取服务；下方单一正文提取设置仍作为最后备用。",
        json_schema_extra={
            "label": "正文服务列表",
            "hint": "需要多个外部 Reader 互为备份时填写；只用一个直接填下方「网页正文提取」即可。",
        },
    )
    passive_peek: PeekConfig = Field(default_factory=PeekConfig)
    sources: list[SearchSource] = Field(
        default_factory=list,
        description="旧版搜索源兼容字段。",
        json_schema_extra={"label": "兼容旧搜索源", "hidden": True},
    )
    preferred_domains: list[str] = Field(
        default_factory=list,
        description="旧版偏好站点兼容字段。",
        json_schema_extra={"label": "兼容旧站点", "hidden": True},
    )
    domain_routes: list[DomainRoute] = Field(
        default_factory=list,
        description="旧版能力范围与偏好站点条目兼容字段。",
        json_schema_extra={"label": "兼容旧路由", "hidden": True},
    )
    timeout_seconds: float = Field(
        default=8.0,
        ge=1,
        le=30,
        description="单个搜索引擎或网页抓取最多等待多少秒后切换备选。",
        json_schema_extra={
            "label": "请求超时秒数",
            "hint": "单位：秒（默认 8 秒）。一个源超时后会立刻故障切换到同频道的下一个备选后端。",
        },
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=20,
        description="每次搜索最多取回几条结果。",
        json_schema_extra={
            "label": "最多返回条数",
            "hint": "单位：条（默认 5 条）。设太大容易让 Planner 上下文变长。",
        },
    )
    cache_minutes: int = Field(
        default=30,
        ge=0,
        le=1440,
        description="同一搜索词和同一网页正文在内存里缓存多少分钟。",
        json_schema_extra={
            "label": "结果缓存分钟",
            "hint": "单位：分钟（默认 30）；填 0 关闭缓存，WebUI 控制台可随时手动清空。",
        },
    )
    max_cache_entries: int = Field(
        default=128,
        ge=1,
        le=1000,
        description="缓存条目上限",
        json_schema_extra={"label": "缓存条目上限", "hidden": True},
    )
    max_body_chars: int = Field(
        default=12000,
        ge=1000,
        le=50000,
        description="正文上限",
        json_schema_extra={"label": "正文最大字数", "hidden": True},
    )
    max_response_bytes: int = Field(
        default=2000000,
        ge=1000,
        le=10000000,
        description="单次下载字节上限",
        json_schema_extra={"label": "下载字节上限", "hidden": True},
    )
    user_agent: str = Field(
        default="",
        description="请求 User-Agent",
        json_schema_extra={"label": "请求 UA", "hidden": True},
    )
    default_sources: list[SearchSource] = Field(
        default_factory=lambda: [
            SearchSource(
                name="duckduckgo", kind="duckduckgo", endpoint="https://html.duckduckgo.com/html/?q={query}"
            ),
            SearchSource(name="bing", kind="bing", endpoint="https://www.bing.com/search?q={query}"),
        ],
        description="零配置搜索源与降级次序",
        json_schema_extra={"label": "免配兜底链", "hidden": True},
    )

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy(cls, values):
        if isinstance(values, dict):
            values = dict(values)
            legacy_agent = values.get("user_agent")
            if isinstance(legacy_agent, str) and legacy_agent:
                network = values.get("network", {})
                default_agent = NetworkConfig.model_fields["user_agent"].default
                if (
                    legacy_agent != "zeyr-better-search/0.1"
                    and isinstance(network, dict)
                    and network.get("user_agent", default_agent) == default_agent
                ):
                    values["network"] = {**network, "user_agent": legacy_agent}
                values["user_agent"] = ""
            if "scope_domains" in values and "domain_routes" not in values:
                values["domain_routes"] = [
                    {"scope": scope, "domains": domains} for scope, domains in values["scope_domains"].items()
                ]
            if isinstance(values.get("channels"), list):
                values["channels"] = [
                    {**channel, "time_range": "any"}
                    if isinstance(channel, dict) and channel.get("time_range") == ""
                    else channel
                    for channel in values["channels"]
                ]
            if isinstance(values.get("backends"), list):
                simple_list = []
                custom_list = list(values.get("custom_sources") or [])
                for item in values["backends"]:
                    raw = item.model_dump() if isinstance(item, PluginConfigBase) else item
                    if isinstance(raw, dict):
                        is_custom = raw.get("kind") in _CUSTOM_ONLY_KINDS or any(
                            bool(raw.get(field)) for field in _CUSTOM_ONLY_FIELDS
                        )
                        if is_custom:
                            custom_list.append(raw)
                        else:
                            simple_list.append(raw)
                    else:
                        simple_list.append(item)
                values["backends"] = simple_list
                if custom_list:
                    values["custom_sources"] = custom_list
        return values

    @model_validator(mode="after")
    def unique_channels(self):
        names = [row.name for row in self.channels]
        if not names or any(not name for name in names) or len(names) != len(set(names)):
            raise ValueError("频道名不能为空或重复，至少保留一个频道")
        all_backends = [*self.backends, *self.custom_sources]
        used: set[str] = {
            (row["name"] if isinstance(row, dict) else row.name).strip()
            for row in all_backends
            if (row["name"] if isinstance(row, dict) else row.name).strip()
        }
        for row in all_backends:
            name = (row["name"] if isinstance(row, dict) else row.name).strip()
            kind = row["kind"] if isinstance(row, dict) else row.kind
            if not name:
                candidate = kind
                idx = 2
                while candidate in used:
                    candidate = f"{kind}_{idx}"
                    idx += 1
                if isinstance(row, dict):
                    row["name"] = candidate
                else:
                    row.name = candidate
                used.add(candidate)
        backend_names = [row["name"] if isinstance(row, dict) else row.name for row in all_backends]
        if len(backend_names) != len(set(backend_names)):
            raise ValueError("后端名不能重复")
        for channel in self.channels:
            if any(name not in backend_names for name in channel.backends):
                raise ValueError("频道引用不存在的后端")
        return self

    @property
    def scope_domains(self):
        return {row.scope: row.domains for row in self.domain_routes}


_BASIC_FIELDS = ["enabled", "show_advanced", "channels", "backends"]
for _name, _field in Config.model_fields.items():
    if _name not in _BASIC_FIELDS and _name != "plugin":
        _field.json_schema_extra = {
            **(_field.json_schema_extra or {}),
            "depends_on": "show_advanced",
            "depends_value": True,
        }
Config.model_rebuild(force=True)

for _model in list(globals().values()):
    if isinstance(_model, type) and issubclass(_model, PluginConfigBase):
        for _field_name, _field_info in _model.model_fields.items():
            _field_info.json_schema_extra = {
                "label": _field_info.description or _field_name,
                **(_field_info.json_schema_extra or {}),
            }
        _model.model_rebuild(force=True)
