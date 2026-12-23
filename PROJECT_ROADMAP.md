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
- **前端展示**：Astro 静态站 + GitHub Pages 自动部署，首页支持分类筛选与实时搜索，详情页支持 Markdown 与 **Mermaid SVG 矢量图表**自动渲染。
- **自动化抓取 (`scripts/fetch_and_translate.py`)**：
  - **数据源 (`sources.json`)**：7 大行业媒体（DCD、STH、Next Platform、DCK、NVIDIA Blog、EE Times、Light Reading）+ 5 家友商 Google News RSS（华勤、天弘/Celestica、智邦/Accton、富士康/鸿海、新华三/H3C）+ 4 组扩展 RSS（海外云厂 AWS/微软/Google/Meta、国内云厂阿里/腾讯/字节、液冷与散热、CPO 与 1.6T 光互联）。
  - **四道去噪与时效闸门**：黑名单排除词 (`exclude_keywords`) → **7 天时效双保险**（Google News RSS 统一加 `+when:7d` + Python 脚本校验 `published_parsed` / `updated_parsed`）→ 单源上限 2 条 / 全站每日上限 8 条 → AI 价值打分 (`skip: true` 自动丢弃并记入去重池 `scripts/seen_urls.json`)。
  - **通知分发**：每日自动生成 Markdown（含 `category` 字段）与 HTML 日报归档，并推送蓝色飞书互动卡片。
- **每周深度综述 (`scripts/weekly_digest.py` + `.github/workflows/weekly-digest.yml`)**：
  - 自动汇总过去 7 天内的每日快讯，按 4 大板块生成《本周 AI 与数据中心趋势观察》。
  - 内置 **Mermaid 图表可视化**（提示词自动生成分类条数分布 `pie` 饼图 + 技术演进/产业链 `flowchart LR` 流程图，前端渲染为 SVG）。
  - 新版 **Indigo 紫色飞书互动卡片**：自动剔除飞书不支持的 `##` 符号与 Mermaid 代码块，按板块加粗分段并用分割线隔开，底部提供「阅读完整周报」与「打开网站首页」双按钮。
- **定时触发**：已绕过 GitHub 自带 cron 漏跑问题，接入 `cron-job.org`：
  - 每日抓取：每天北京时间 08:00（`Asia/Shanghai`）POST 触发 `daily-fetch.yml`（已验证返回 `204 No Content`）。
  - 每周综述：每周日北京时间 20:00（`Asia/Shanghai`）POST 触发 `weekly-digest.yml`。

---

## 3. 网站信息架构（目标 4+1 个导航 Tab）

| 导航 Tab | 更新频率 | 核心内容 | 实现方式 |
| --- | --- | --- | --- |
| **动态速递（首页）** | 每日自动 | 行业快讯 + 友商情报 + 分类筛选 + 站内搜索 | `articles/auto/` + `category` 字段 + 搜索筛选 |
| **深度综述** | 每周 / 按需 | 《本周行业趋势观察》+ Mermaid 图表 + 专题长文 | `scripts/weekly_digest.py` 自动生成 + 手动补充 |
| **云厂与数据中心** | 每季度 | 全球数据中心分布、建设规划、CapEx 投入（重点监控微软、AWS、Google、Meta、阿里、腾讯、字节等 Top 云厂） | `src/data/datacenters.json` 结构化看板 |
| **友商地图** | 每季度 | 华勤、天弘、智邦、富士康、H3C 全球工厂分布、核心产品线、大客户绑定与产能转移（马来/越南/墨西哥等） | `src/data/competitors.json` 对比看板 |
| **Spec 工具（预留）** | 按需 | 光模块 / 交换机 / 液冷硬件规格筛选与横向对比 | 结构化 JSON + 前端筛选对比组件 |

---

## 4. 待办与迭代优先级
- [x] **P0 - 扩展数据源**：在 `sources.json` 追加 AWS/微软/Google/Meta 数据中心与 CapEx、国内云厂（阿里/腾讯/字节）、液冷散热、CPO/1.6T 光互联的 Google News RSS。
- [x] **P1 - 分类细化、时效过滤与检索**：
  - [x] `fetch_and_translate.py` 写入 `category` 字段到 Markdown frontmatter。
  - [x] Astro 首页增加分类筛选按钮（全部 / 数据中心 / 云厂与数据中心 / 光通信与网络 / 液冷与基础设施 / 友商情报 / 每周深度整合）。
  - [x] 集成实时搜索筛选（后续可按需升级 Pagefind 全站静态搜索）。
  - [x] 增加 7 天时效双保险（`+when:7d` + `published_parsed` / `updated_parsed` 校验），防止抓取 2025 年旧财报。
  - [x] 清理早期未翻译的旧英文标题文章并重置 `seen_urls.json` 重抓。
- [x] **P1 - 每周深度综述上线**：
  - [x] 部署 `scripts/weekly_digest.py` 与 `.github/workflows/weekly-digest.yml`。
  - [x] 优化飞书互动卡片排版（分段加粗 + 分割线 + 双按钮）。
  - [x] 增加 Mermaid 图表可视化（`pie` 饼图 + `flowchart LR` 流程图）及前端 SVG 自动渲染。
  - [ ] 在 `cron-job.org` 确认每周日 20:00 自动触发任务已开启。
- [ ] **P2 - 季度结构化看板**：新建 `/datacenters` 与 `/competitors` 两个 Astro 页面及对应 JSON 模板，并统一顶部导航栏。
- [ ] **P3 - 想法池（随时补充）**：
  - （在此记录新冒出来的需求、新友商、新板块）

---

## 5. 季度人工核验固定入口
- **智邦 (2345.TW) / 鸿海 (2317.TW)**：财报狗（法说会整理）、公开资讯观测站。
- **华勤 (603296.SH) / 紫光股份-H3C (000938.SZ)**：巨潮资讯网、雪球（季报与投资者关系活动记录表）。
- **天弘 (Celestica, CLS)**：Celestica IR 官网季度财报 PDF、Seeking Alpha。
- **全球数据中心与云厂**：Data Center Map、DCD 季度园区追踪、Top 云厂季报电话会 CapEx。
