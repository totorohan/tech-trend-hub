# Tech Trend Hub — 项目总纲与迭代路线图

> **最后更新**：2026-12-23  
> **仓库**：`totorohan/tech-trend-hub`  
> **站点**：https://totorohan.github.io/tech-trend-hub

---

## 1. 核心定位与设计原则
- **定位**：对标 SimpleTechTrend.com 的零后端、自动化行业情报与趋势站点，聚焦 AI 基础设施、数据中心、液冷散热、400G/800G/1.6T 高速光互联/CPO、交换机与服务器供应链。
- **架构原则**：同一站点、按更新频率分层（不拆站），做到“每日快讯追踪变化 → 每周综述提炼趋势 → 季度看板沉淀格局”。
- **安全底线**：
  - 所有 Key/Webhook 仅通过 GitHub Secrets (`os.getenv`) 读取，绝不写死在代码里。
  - `cron-job.org` 使用最小权限 Fine-grained Token（仅限 `tech-trend-hub` 仓库，`Actions: Read and write`）。
  - 仓库开启 Secret scanning 与 Push protection。
  - 脚本报错日志不打印请求头或敏感 URL。

---

## 2. 已落地模块（当前基线）
- **前端展示与导航**：
  - Astro 静态站 + GitHub Pages（由 `Deploy Astro site to GitHub Pages` / `deploy-astro.yml` 自动构建部署）。
  - 全站统一顶部导航栏，已打通 **`动态速递 | 云厂与数据中心 | 友商地图`** 三个核心页面。
  - 首页支持分类筛选与实时搜索。
- **自动化抓取 (`scripts/fetch_and_translate.py`)**：
  - **数据源 (`sources.json`)**：7 大行业媒体（DCD、STH、Next Platform、DCK、NVIDIA Blog、EE Times、Light Reading）+ 5 家友商 Google News RSS（华勤、天弘/Celestica、智邦/Accton、富士康/鸿海、新华三/H3C）+ 4 组扩展 RSS（海外云厂 AWS/微软/Google/Meta、国内云厂阿里/腾讯/字节、液冷与散热、CPO 与 1.6T 光互联）。
  - **四道去噪与时效闸门**：黑名单排除词 (`exclude_keywords`) → **7 天时效双保险**（Google News RSS 统一加 `+when:7d` + Python 脚本校验 `published_parsed` / `updated_parsed`）→ 单源上限 2 条 / 全站每日上限 8 条 → AI 价值打分 (`skip: true` 自动丢弃并记入去重池 `scripts/seen_urls.json`)。
  - **通知分发**：每日自动生成 Markdown（含 `category` 字段）与 HTML 日报归档，并推送蓝色飞书互动卡片。
- **每周深度综述与可视化 (`scripts/weekly_digest.py` + `.github/workflows/weekly-digest.yml`)**：
  - 自动汇总过去 7 天内的每日快讯，按 4 大板块生成《本周 AI 与数据中心趋势观察》。
  - **硬核 Mermaid 图表可视化**（已废弃无意义的“行业动态分类占比”饼图）：
    - **图 1（技术架构图 / 原理图）**：针对 800VDC 直流配电架构、冷板液冷 CDU 回路、CPO/光互联等专业术语生成分层 `flowchart` + `subgraph` 架构图。
    - **图 2（区域布局 / 产业链流向图）**：按北美 / 欧洲 / 东南亚 / 中国大陆等区域分组，展示数据中心、海底光缆与供应链节点流向。
  - **前端渲染与美化 (`src/pages/posts/[slug].astro`)**：采用 `<script is:inline type="module">` 引入 Mermaid CDN，自动将中文引号/冒号转为英文半角容错，并定制**蓝灰极简商务风 (`theme: 'base'`) + 8px 圆角卡片 + 贝塞尔曲线连线**。
  - **新版 Indigo 紫色飞书互动卡片**：自动剔除飞书不支持的 `##` 符号与 Mermaid 代码块，按板块加粗分段并用分割线隔开，底部提供「阅读完整周报」与「打开网站首页」双按钮。
- **季度结构化看板（P2 骨架已上线）**：
  - **`/datacenters` (`src/pages/datacenters.astro` + `src/data/datacenters.json`)**：覆盖微软 Azure、AWS、Google Cloud、Meta、阿里云、腾讯云/字节跳动等 Top 云厂的 CapEx 趋势、核心区域、液冷重点、网络演进与 IR 核验入口。
  - **`/competitors` (`src/pages/competitors.astro` + `src/data/competitors.json`)**：覆盖智邦、天弘、华勤、富士康/鸿海、新华三的定位、核心产品线、全球工厂分布、产能转移观察与核验入口。
- **全自动错峰定时触发（`cron-job.org` 已全部验证 `204 No Content`）**：
  - 每日抓取：每天北京时间 **`08:00`**（`Asia/Shanghai`）POST 触发 `daily-fetch.yml`。
  - 每周综述生成与飞书推送：每周日北京时间 **`20:17`** POST 触发 `weekly-digest.yml`（避开整点/半点高峰）。
  - 每周网站自动部署：每周日北京时间 **`20:25`**（预留 8 分钟缓冲）POST 触发 `deploy-astro.yml`，彻底绕过 `GITHUB_TOKEN` 提交不触发二次构建的限制。

---

## 3. 网站信息架构（目标 4+1 个导航 Tab）

| 导航 Tab | 更新频率 | 核心内容 | 实现方式 |
| --- | --- | --- | --- |
| **动态速递（首页）** | 每日自动 | 行业快讯 + 友商情报 + 分类筛选 + 站内搜索 | `articles/auto/` + `category` 字段 + 搜索筛选 |
| **深度综述** | 每周 / 按需 | 《本周行业趋势观察》+ 硬核技术/区域 Mermaid 图表 | `scripts/weekly_digest.py` 自动生成 + 手动补充 |
| **云厂与数据中心** | 每季度 | 全球数据中心分布、建设规划、CapEx 投入 | `src/data/datacenters.json` 结构化看板 |
| **友商地图** | 每季度 | 华勤、天弘、智邦、富士康、H3C 全球工厂分布与产能转移 | `src/data/competitors.json` 对比看板 |
| **Spec 工具（预留）** | 按需 | 光模块 / 交换机 / 液冷硬件规格筛选与横向对比 | 结构化 JSON + 前端筛选对比组件 |

---

## 4. 待办与迭代优先级
- [x] **P0 - 扩展数据源**：在 `sources.json` 追加 AWS/微软/Google/Meta 数据中心与 CapEx、国内云厂（阿里/腾讯/字节）、液冷散热、CPO/1.6T 光互联的 Google News RSS。
- [x] **P1 - 分类细化、时效过滤与检索**：
  - [x] `fetch_and_translate.py` 写入 `category` 字段到 Markdown frontmatter。
  - [x] Astro 首页增加分类筛选按钮与实时搜索筛选。
  - [x] 增加 7 天时效双保险（`+when:7d` + `published_parsed` / `updated_parsed` 校验）。
  - [x] 清理早期未翻译的旧英文标题文章并重置 `seen_urls.json`。
- [x] **P1 - 每周深度综述与可视化上线**：
  - [x] 部署 `scripts/weekly_digest.py` 与 `.github/workflows/weekly-digest.yml`。
  - [x] 优化飞书互动卡片排版（分段加粗 + 分割线 + 双按钮）。
  - [x] 升级 Mermaid 图表为「技术架构图 + 区域布局图」，完成前端 `is:inline` 渲染与蓝白商务风美化。
  - [x] 在 `cron-job.org` 配置每周日 **`20:17`** 生成周报 + **`20:25`** 自动部署闭环。
- [x] **P2 - 季度结构化看板骨架上线**：新建 `/datacenters` 与 `/competitors` 页面、JSON 模板及全站统一顶部导航。
- [ ] **P2.5 - 季度数据填充与体验升级（下一步）**：
  - [ ] 核验并填充 `src/data/datacenters.json` 与 `src/data/competitors.json` 的真实季度 CapEx 与产能数据。
  - [ ] 评估在 `/datacenters` 或 `/competitors` 看板引入真实世界地图可视化（如 `ECharts` / `Leaflet` 标点分布）。
  - [ ] 按需为 Mermaid 架构图增加分层配色（`classDef` 区分输入层/核心算力层/散热光通信层）。
- [ ] **P3 - 未来规划与想法池**：
  - [ ] 上线 **Spec 工具** Tab（光模块 / 交换机 / 液冷硬件规格筛选与横向对比）。
  - [ ] 按需升级 Pagefind 全站静态全文搜索。
  - [ ] 清理 GitHub Actions 中遗留的旧版 `pages-build-deployment` 避免干扰视线。

---

## 5. 季度人工核验固定入口
- **智邦 (2345.TW) / 鸿海 (2317.TW)**：财报狗（法说会整理）、公开资讯观测站。
- **华勤 (603296.SH) / 紫光股份-H3C (000938.SZ)**：巨潮资讯网、雪球（季报与投资者关系活动记录表）。
- **天弘 (Celestica, CLS)**：Celestica IR 官网季度财报 PDF、Seeking Alpha。
- **全球数据中心与云厂**：Data Center Map、DCD 季度园区追踪、Top 云厂季报电话会 CapEx。
