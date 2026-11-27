# 更新日志 · 更好的搜索（`zeyr.better-search`）

本日志遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 规范。

## [Unreleased]

### 新增
- **主流源与规则提取扩展**：内置 `tavily`、`exa`、`brave`、`bocha`（博查）、`serper`、`jina` 官方默认地址并支持自定义地址覆盖；补齐 SearXNG 分类/引擎参数映射，以及 `json_engine` / `xpath` 声明式规则与 Chrome 风格 `%s` 模板直查。
- **三级正文抓取与分段翻页**：引入 `trafilatura` 与 `charset-normalizer` 处理正文抽取与中文编码识别；遇验证页、拦截或动态空壳按 `local → host_web → reader` 顺序自动回退；`smart_fetch` 支持 `offset` 分段继续阅读。
- **宿主合并与网络策略**：默认合并宿主重复的 `web_search` / `web_fetch` 工具入口并同时复用宿主 `web.fetch` 能力；新增全局「网络与代理」配置（默认 `env` 自动跟随环境代理），在保护目标外链同时放行自建内网后端与 Reader；可选提供宿主原生联网适配器。

### 优化
- **频道公平配额与表单说明**：`auto_attach` 并发频道结果按轮转交错合并；专用频道显式指定后端时不再强制混入通用免密钥源；补齐规则路径、网络代理的中文引导，并将后端连通状态映射为易懂中文提示。

### 修复
- 修复 `passive_peek` 解析模型返回 Markdown 代码块 JSON 时失败的问题，以及公开跳转时遵循安全校验的问题。

## [0.2.0] - 2026-11-27

### 新增
- **频道与后端分离编排**：区分 `channels`（搜索频道）与 `backends`（搜索引擎配置），支持按序故障切换、`auto_attach` 并发附带查询与基于 `sites` 域名的 `site:` 定向搜索。
- **后端名称屏蔽**：向模型暴露的工具描述、返回结果及报错仅包含频道代号，不透出底层搜索引擎名称；支持 `host_web` 复用宿主原有搜索能力。
- **网页正文提取与可选后台搜索**：`smart_search` 支持 `query` / `category` / `site` / `time_range` 与语言/地区偏好；新增 `reader_fallback` 正文提取降级与可选 `passive_peek` 后台自动补充背景信息。
- **生效范围与控制台**：新增独立生效范围 `[scope]`、可见能力预览、后端连通性检查与清空缓存按钮。

### 优化
- **精简 WebUI 表单**：隐藏旧版兼容字段及内部下载/缓存上限参数，`scope_domains` 与 `headers` 自动迁移并补齐中文短标题。

### 修复
- 将频道时效默认选项统一设为非空值 `"any"`，兼容旧配置中的空字符串迁移。

## [0.1.0] - 2026-11-26

### 新增
- 初始版本：免密钥多源降级搜索、公网校验网页正文抓取、结果缓存与 `query`/`fetch` 接口。
