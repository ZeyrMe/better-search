# 更好的麦麦联网搜索（better-search）

更自然的麦麦联网搜索与网页正文抓取工具：零配置免 API Key 开箱可用，支持 Tavily、博查、Exa、Brave、Serper、Jina、SearXNG、复用宿主搜索与自定义规则自动切换；可按用途划分搜索频道与限定网站，可选后台自动查链接背景，支持白名单与 WebUI 连通测试。

![Version](https://img.shields.io/badge/version-0.4.1-brightgreen)
![MaiBot](https://img.shields.io/badge/MaiBot-1.4.8%2B-2f81f7)
![SDK](https://img.shields.io/badge/SDK-2.23.0-0e8a16)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776ab)
![Standalone](https://img.shields.io/badge/独立运行-支持-blue)
![License](https://img.shields.io/badge/License-MIT-lightgrey)

| 项目 | 说明 |
|---|---|
| 当前版本 | `0.4.1` |
| 兼容范围 | MaiBot `1.4.8+` / SDK `2.23.0` |
| 额外依赖 | `httpx`、`beautifulsoup4`、`trafilatura`、`charset-normalizer` |
| 问题反馈 | [GitHub Issues](https://github.com/ZeyrMe/better-search/issues) |

## 功能介绍

- **免配置开箱即用**：不配密钥也能先用内置免费搜索；新增 `tavily`、`exa`、`brave`、`bocha`（博查）、`serper`、`jina`、`searxng` 与 `host_web` 时，主流接口自动补全官方地址，也支持填自定义地址或代理地址。
- **支持专用搜索规则与网站直查**：除常规接口外，支持通过 JSON / XPath 规则提取任意网站结果，或填 Chrome 风格 `%s` 搜索模板直接抓取词条正文。
- **按用途划分搜索频道**：只向模型暴露能力频道代号与说明（如 `general`、`game`、`wiki`），不暴露底层搜索引擎名称；配置 `sites` 自动限定站内检索，`auto_attach` 在常规搜索时并发附带，多个并发频道的结果会交错合并。
- **三层网页正文抓取与安全护栏**：采用编码自动识别与正文抽取，遇到 `403`/验证拦截或需要渲染的空白页面时，按 `本地抽取 → 宿主联网 → Reader 服务` 依次尝试；同时遵守外链安全校验，支持系统代理与管理员显式配置的自建内网服务。

## 效果示例

- **按频道与站点搜索**：配置好 `game`（限定百科/攻略域名）和 `wiki` 频道后，问到游戏机制时自动拼接 `site:` 定向查询，模型只看到能力代号而不知道底层引擎名。
- **网页正文读取与分段翻页**：群友发来一篇长文章链接，调用 `smart_fetch` 提取清洗后的正文并缓存；超长页面可通过 `offset` 继续分段读取，遇到验证拦截或空白页面会自动切换下一级抓取方案。

## 如何使用

1. **安装插件**（通过插件市场安装时会自动安装依赖；手动克隆需确认宿主的 Python 环境已安装 `httpx`、`beautifulsoup4`、`trafilatura` 和 `charset-normalizer`）：
   ```bash
   cd /path/to/MaiBot/plugins
   git clone https://github.com/ZeyrMe/better-search.git
   ```
2. 重启后在 **搜索频道** 中维护需要的搜索用途与限定网站；若有 Tavily、博查、Exa、Brave、Serper 或自建 SearXNG 等后端，可在 **搜索引擎配置** 中添加（主流接口地址留空即用官方默认地址）。
3. 在顶部控制台点击 **一键后端连通检查** 确认各个后端工作正常。

## 使用前注意

- **与宿主自带搜索共存不打架**：如果之前已经在 MaiBot 里配置好了联网搜索，无需删掉原有配置——默认开启的「合并宿主搜索入口」会在生效会话中自动收起重复入口，让模型只看到统一工具，同时你可以在后端池添加 `host_web` 或在抓取链中复用宿主的搜索与网页读取服务。
- **专用频道与兜底策略**：未填写 `backends` 的频道会按通用策略尝试并在必要时使用内置免费源兜底；如果某频道显式指定了专用 `backends`，就只会按你指定的后端依次切换，不会混入无关通用结果。
- **代理与内网自建服务**：默认会自动跟随系统或容器代理（`proxy_mode = "env"`），可在「网络与代理」分组改成直连或指定代理；管理员配置的内网 SearXNG 或自建 Reader 可直接访问，而网页抓取仍严格校验目标外链，防止访问未授权的本地或内网地址。

<details>
<summary>进阶：将本插件注册为宿主全局原生联网适配器</summary>

如果希望整个实例统一沿用宿主的原生工具入口（`web_search` / `web_fetch` + `read_tool_result`），且全实例所有群聊和私聊都允许使用联网能力，可在 `config.toml` 开启 `native_web_adapter_enabled = true`，并在宿主 `model_config.toml` 的 `[web.services]` 中选用 `adapter = "plugin:zeyr.better-search/zeyr.better-search.web"`。该模式由宿主统一传入查询词与结果数量，会自动跳过 `host_web` 以避免重复调用。

</details>

<details>
<summary>config.toml 配置示例</summary>

```toml
enabled = true

[[backends]]
name = "main_search"
kind = "tavily"                                      # tavily | bocha | exa | brave | serper | jina | searxng | duckduckgo | bing | json | host_web | json_engine | xpath | url_template
api_key = "YOUR_API_KEY"

[[channels]]
name = "general"
desc = "查网页资料、百科知识与近期动态"
auto_attach = false
backends = ["main_search"]

[[channels]]
name = "game"
desc = "查游戏攻略、角色机制与官方公告"
auto_attach = false
sites = ["wiki.biligame.com", "zh.moegirl.org.cn"]

[[channels]]
name = "wiki"
desc = "查词条与百科解释"
auto_attach = true
sites = ["zh.wikipedia.org"]
```

</details>

## 配置说明

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `channels` | `[general]` | 搜索频道列表，支持指定限定域名、时效、语言、地区和并发开关 |
| `backends` | `[]` | 搜索引擎列表，支持 14 种接入方式；留空时自动使用免密钥默认源 |
| `reader_fallback` | 默认关闭 | 高级设置：普通抓取正文过短时，拼接 Reader 前缀重新提取正文 |
| `passive_peek` | 默认关闭 | 高级设置：开启后台自动搜索后，可异步抓取链接或陌生词背景写入上下文 |
| `timeout_seconds` | `8.0` | 高级设置：单个搜索源或网页请求超时时间（秒） |
| `cache_minutes` | `30` | 高级设置：搜索结果和网页正文在内存中的缓存时长（分钟） |

### 后台自动搜索

`passive_peek.enabled` 默认关闭。开启后，插件会跳过自己的消息、系统通知和其他插件已标记 `service_handled` 的消息，并去掉引用内容。`passive_peek.trigger` 决定如何处理剩余正文。

- `url` 只读取第一条 HTTP 或 HTTPS 链接，不调用模型判断。普通聊天不会占用冷却时间。
- `unknown_term` 先去掉网址，再请模型从剩余文字中提取搜索词。只有链接、标点或图片占位符时不会调用模型，也不会占用冷却时间。这个模式不会直接打开消息里的网址。

同一会话在实际开始抓取或调用判断模型后进入冷却，默认 600 秒。结果只补充到会话上下文，不会发消息。

## 命令与工具

| 类别 | 名称 | 说明 |
|---|---|---|
| 对话工具 | `smart_search(query, category, site, time_range)` | 按频道、指定站点和时间范围联网搜索资料 |
| 对话工具 | `smart_fetch(url, offset=0)` | 抓取并提取指定网页的正文内容，支持传入 `offset` 分段继续阅读（带内存缓存） |
| 联动 API | `query(...)` / `fetch(url, offset=0, ...)` | 供见闻等插件检索与补全 RSS 原文。提供会话参数时，`fetch` 在读取和命中缓存前检查范围 |
| 联动 API | `can_fetch(platform, group_id="", user_id="", stream_id="")` | 供深读检查插件开关和指定会话范围，返回布尔 `data.value`，不访问网页 |
| WebUI 控件 | `一键后端连通检查` / `清空搜索与正文缓存` | 测试各搜索源可用性并查看模型当前可见的频道说明 |

<details>
<summary>开发与自检</summary>

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r .github/requirements-ci.txt
.venv/bin/python scripts/check.py
```

</details>

## 联动与同系列插件

本插件可单独使用；与同系列插件一起安装时会自动联动：

- **搭配 `deep-extract`** 时，普通网页按需交给搜索读取。深读的群卡片不会触发普通网页抓取。后台读取普通网页需要单独开启深读的 `insights_web_enabled` 和见闻联动。本插件自己的 `passive_peek` 是独立开关，默认关闭。
- **搭配 `mai-insights`** 时，见闻可以调用 `fetch` 为 RSS 补充正文。此类后台请求不带会话身份。见闻 0.4.1 起不再为收到的群分享重复抓取原文。
- **搭配 `mai-circle`**：生效范围 `[scope]` 支持使用 `@set:集合名` 与 `@tag:标签名` 引用公共名单。

同系列插件：

- [麦设（麦麦人设扩展）](https://github.com/ZeyrMe/mai-profile) — 分栏/正文双模式人设与追问松口控制
- [群关系（麦麦人物标识与好感度）](https://github.com/ZeyrMe/mai-circle) — 人物标签、动态好感度与公共集合
- [麦记（麦麦日历与待办提醒）](https://github.com/ZeyrMe/mai-calendar) — 节假日调休自动同步、农历节气与待办提醒
- [更好的麦麦联网搜索](https://github.com/ZeyrMe/better-search) — 免配置开箱可用的多源联网搜索与正文抓取
- [麦麦见闻（资讯订阅与群聊总结）](https://github.com/ZeyrMe/mai-insights) — RSS 与观察群订阅、空闲分享与客观总结
- [麦的一天（麦麦生活日程）](https://github.com/ZeyrMe/mai-day) — 日常作息模板、夜间安静与睡醒消息回顾
- [麦的一天（麦麦生活日程）](https://github.com/ZeyrMe/mai-day) — 日常作息模板、夜间安静与睡醒消息回顾
