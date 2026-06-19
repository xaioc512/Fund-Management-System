# 基金管理系统 — 设计文档

**日期**: 2026-06-19
**版本**: 1.0
**状态**: 已批准

---

## 1. 项目概述

开发一个类似「养基宝」的基金管理系统网站，在持仓管理基础上新增：
1. **资讯推送** — 持仓相关的财经资讯信息流，支持板块筛选
2. **AI 分析助手** — 基于 RAG + LLM，按需分析资讯对持仓的利好利空及净值影响

### 设计约束

| 维度 | 决定 |
|------|------|
| 技术栈 | FastAPI (Python) + Vue 3 (TypeScript) |
| 数据库 | PostgreSQL + pgvector |
| 数据源 | 免费 API 聚合（天天基金/东方财富） |
| 用户系统 | 单用户 MVP（无鉴权） |
| 基金范围 | A股公募基金 + ETF |
| 持仓录入 | 截图 OCR 识别导入 |
| 资讯展示 | 信息流 + 板块筛选 |
| AI 分析 | DeepSeek API — 情感评分 + 净值波动预估（用户按需触发） |
| 部署 | 本地开发 |

---

## 2. 系统架构

### 分层架构

```
前端 (Vue 3 + Element Plus)
  ├── 持仓仪表盘
  ├── 资讯信息流
  ├── AI 助手对话
  └── OCR 截图导入

后端 (FastAPI 单服务多模块)
  ├── /api/funds         基金数据
  ├── /api/holdings      持仓管理
  ├── /api/news          资讯信息流
  ├── /api/agent         AI 分析
  ├── /api/ocr           截图导入
  └── /api/sync          数据同步

定时任务 (APScheduler)
  ├── 交易日 15:00 后拉取最新净值
  └── 每 30 分钟拉取财经资讯

数据库 (PostgreSQL + pgvector)
  ├── funds             基金基本信息 + 历史净值
  ├── holdings          用户持仓
  ├── news_articles     资讯文章 + 板块标签
  ├── news_vectors      资讯向量 (用于 RAG 检索)
  ├── agent_analyses    AI 分析结果
  └── sectors           行业板块
```

### 数据流

```
天天基金/东财 API ─→ fund_sync.py ─→ PostgreSQL
财经 RSS/API ──→ news_crawler.py ─→ PostgreSQL ─→ embedding.py ─→ pgvector
用户上传截图 ──→ ocr_engine.py ─→ 返回识别结果 ─→ 用户确认 ─→ holdings 表
用户勾选资讯 ──→ agent_service.py ─→ pgvector检索 ─→ DeepSeek ─→ 分析结果
```

---

## 3. 数据模型

### funds 基金表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| code | VARCHAR(6) | 基金代码 |
| name | VARCHAR(200) | 基金名称 |
| fund_type | VARCHAR(20) | 公募 / ETF |
| company | VARCHAR(100) | 基金公司 |
| nav_current | DECIMAL(10,4) | 当前净值 |
| nav_estimate | DECIMAL(10,4) | 实时估算净值 |
| nav_history | JSONB | 历史净值 [{date, nav, growth_rate}] |
| created_at | TIMESTAMP | |
| updated_at | TIMESTAMP | |

### holdings 持仓表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| fund_code | VARCHAR(6) | 基金代码 FK |
| buy_amount | DECIMAL(15,2) | 买入金额 |
| buy_cost | DECIMAL(10,4) | 买入成本净值 |
| buy_date | DATE | 买入日期 |
| current_shares | DECIMAL(15,4) | 持有份额 |
| created_at | TIMESTAMP | |
| updated_at | TIMESTAMP | |

### news_articles 资讯表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| title | VARCHAR(500) | 标题 |
| content | TEXT | 正文 |
| source | VARCHAR(100) | 来源 |
| source_url | VARCHAR(500) | 原文 URL |
| published_at | TIMESTAMP | 发布时间 |
| sectors | ARRAY[VARCHAR] | 板块标签 |
| matched_funds | ARRAY[VARCHAR(6)] | 关联的基金代码 |
| created_at | TIMESTAMP | |

### news_vectors 向量表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| article_id | UUID | FK → news_articles |
| embedding | vector(1536) | DeepSeek Embedding |

### agent_analyses 分析结果表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| article_ids | ARRAY[UUID] | 被分析的资讯 |
| fund_code | VARCHAR(6) | 关联基金 |
| sentiment | VARCHAR(10) | bullish / bearish / neutral |
| sentiment_score | DECIMAL(3,2) | -1.0 ~ +1.0 |
| volatility_estimate | VARCHAR(50) | 预估波动区间 "%±0.5 ~ ±1.2" |
| reasoning | TEXT | DeepSeek 推理过程 |
| raw_response | JSONB | 原始 API 响应 |
| created_at | TIMESTAMP | |

### sectors 板块表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| name | VARCHAR(50) | 板块名 |
| keywords | ARRAY[VARCHAR] | 关键词 |

---

## 4. API 设计

### 统一响应格式
```json
{ "code": 0, "data": {...}, "message": "ok" }
```

### 基金 & 持仓
```
GET    /api/funds              基金列表（分页 + 搜索 + 类型筛选）
GET    /api/funds/{code}       基金详情 + 历史净值
GET    /api/holdings           持仓列表（含实时收益计算）
POST   /api/holdings           新增持仓
PUT    /api/holdings/{id}      更新持仓
DELETE /api/holdings/{id}      删除持仓
GET    /api/holdings/summary   持仓汇总（总资产/盈亏/分布/日涨跌）
```

### 资讯
```
GET    /api/news               信息流（分页 + 板块筛选 + 持仓关联）
GET    /api/news/{id}          资讯详情
GET    /api/news/sectors       板块列表
```

### AI 助手（用户按需触发）
```
POST   /api/agent/analyze      Body: {article_ids, fund_code} → DeepSeek 分析
GET    /api/agent/history       历史分析记录（分页）
GET    /api/agent/analysis/{id} 某次分析详情
```

### OCR
```
POST   /api/ocr/upload          上传截图 → 返回识别结果
POST   /api/ocr/confirm          确认识别结果 → 写入持仓
```

### 数据同步
```
POST   /api/sync/nav            手动触发净值同步
POST   /api/sync/news           手动触发资讯拉取
GET    /api/sync/status         查看同步状态
```

---

## 5. 核心服务设计

### 5.1 基金数据同步 (fund_sync.py)
- 数据源：天天基金公开接口 (fund.eastmoney.com)
- 定时：交易日 15:00 后全量更新净值；盘中 30s 轮询估值
- 策略：增量更新，已存在基金只更新净值，新基金注册入库
- ETF：东方财富行情接口获取实时价

### 5.2 资讯爬取 (news_crawler.py)
- 数据源：东方财富快讯 / 新浪财经 RSS
- 定时：每 30 分钟轮询
- 匹配逻辑：标题+正文正则匹配基金代码/简称 + 重仓股名 → 打关联标签
- 板块分类：关键词匹配（新能源/医药/白酒/科技/金融/消费…）
- 入库后自动调用 embedding 服务生成向量

### 5.3 RAG 检索 + AI 分析 (agent_service.py)
- **触发方式**：用户在前端勾选资讯 → 点击分析 → 手动触发（非自动）
- **RAG 检索**：从 pgvector 检索关联基金的近期 10 条资讯 + 同类板块 5 条资讯 + 基金近期净值走势
- **Prompt 组装**：System Prompt（金融分析师角色）+ RAG 上下文 + 用户选中的资讯
- **结构化输出**：强制 DeepSeek 返回 JSON 格式（sentiment / score / volatility / reasoning）
- **成本控制**：批量分析多条资讯，共用 RAG 上下文，减少 token 消耗

### 5.4 OCR 截图解析 (ocr_engine.py)
- 引擎：PaddleOCR（离线免费）
- 流程：上传 → 文字检测(DB) → 文字识别(CRNN) → 正则提取基金代码 + 金额 → 结构化返回
- 用户核对确认后写入 holdings 表

### 5.5 向量化 (embedding.py)
- Embedding 模型：DeepSeek Embedding API（与 LLM 同源，语义一致性更好）
- fallback：text2vec-base-chinese（本地免费方案）
- 资讯入库时自动生成向量存入 pgvector

---

## 6. 前端设计

### 设计系统：Coinbase 风格
- 主色：蓝 #0052FF，纯白底 #ffffff
- 涨：🟢 #05b169 / 跌：🔴 #cf202f
- 气质：机构级克制，安静专业

### 页面结构

**首页 — 持仓仪表盘**
- 总资产卡片（金额 + 累计盈亏 + 日涨跌）
- 持仓基金列表（基金名、持有金额、收益率、今日估算涨跌）
- 收益走势对比图（1W/1M/3M + 沪深300对比线）
- 点击基金 → 详情页

**资讯信息流**
- 板块标签栏（全部/科技/消费/医药/新能源/金融…）
- 文章卡片（标题、摘要、来源、时间、关联基金标签）
- 每篇文章前复选框 ☑️ → 顶部「分析选中」按钮

**AI 助手**
- 左侧：历史分析列表
- 右侧：分析结果展示（情感标签 + 预估波动 + 推理）

**OCR 导入**
- 拖拽/点击上传区域
- 右侧 OCR 识别结果表格 + 用户核对 + 确认导入

### 首页布局示意

```
┌────────────────────────────────────────────────────┐
│  Logo   [持仓] [资讯] [AI助手] [导入]    🔍搜索...  │
├────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────┐  ┌──────────────┐ │
│  │ 总资产 ¥xxx  │  │ 今日盈亏  │  │  持仓基金数  │ │
│  │ 累计 +¥xxx   │  │ +¥xxx    │  │    5只      │ │
│  └──────────────┘  └──────────┘  └──────────────┘ │
│                                                    │
│  持仓列表:                                          │
│  ┌─────────────────────────────────────────────┐   │
│  │ 易方达蓝筹精选  ¥5,000   +12.3% ↑  +0.8%   │   │
│  │ 中欧医疗健康    ¥3,000   -5.2%  ↓  -0.3%   │   │
│  │ ...                                         │   │
│  └─────────────────────────────────────────────┘   │
│                                                    │
│  收益走势对比 (1W | 1M | 3M)                         │
│  ┌─────────────────────────────────────────────┐   │
│  │          ╱╲    ╱  (组合收益)                 │   │
│  │  ───────/──╲──/──── (沪深300)               │   │
│  └─────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────┘
```

---

## 7. 项目文件结构

```
project_6_Fund_Management_System/
├── backend/
│   ├── main.py                 # FastAPI 入口 + 中间件
│   ├── config.py               # 配置（DB/API Key/定时）
│   ├── database.py             # 数据库连接 + session
│   ├── models/
│   │   ├── __init__.py
│   │   ├── fund.py
│   │   ├── holding.py
│   │   ├── news.py
│   │   ├── analysis.py
│   │   └── sector.py
│   ├── schemas/                # Pydantic 请求/响应模型
│   │   ├── __init__.py
│   │   ├── fund.py
│   │   ├── holding.py
│   │   ├── news.py
│   │   └── agent.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── funds.py
│   │   ├── holdings.py
│   │   ├── news.py
│   │   ├── agent.py
│   │   ├── ocr.py
│   │   └── sync.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── fund_sync.py       # 净值同步
│   │   ├── news_crawler.py     # 资讯爬取 + 匹配
│   │   ├── ocr_engine.py       # PaddleOCR 封装
│   │   ├── agent_service.py    # RAG + LLM 调用
│   │   └── embedding.py        # 向量化服务
│   ├── scheduler.py            # APScheduler 定时
│   ├── requirements.txt
│   └── tests/
│       ├── __init__.py
│       ├── test_funds.py
│       ├── test_holdings.py
│       ├── test_news.py
│       └── test_agent.py
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── index.html
│   ├── src/
│   │   ├── main.ts
│   │   ├── App.vue
│   │   ├── router/index.ts
│   │   ├── views/
│   │   │   ├── Dashboard.vue
│   │   │   ├── NewsFeed.vue
│   │   │   ├── AgentChat.vue
│   │   │   ├── OcrImport.vue
│   │   │   └── FundDetail.vue
│   │   ├── components/
│   │   │   ├── FundCard.vue
│   │   │   ├── NavChart.vue
│   │   │   ├── NewsCard.vue
│   │   │   ├── SectorTabs.vue
│   │   │   └── AnalysisResult.vue
│   │   ├── api/
│   │   │   ├── index.ts       # axios 封装
│   │   │   ├── funds.ts
│   │   │   ├── holdings.ts
│   │   │   ├── news.ts
│   │   │   └── agent.ts
│   │   ├── styles/
│   │   │   └── theme.css      # Coinbase 风格变量
│   │   └── types/
│   │       └── index.ts
│   └── tsconfig.json
├── docs/
│   └── superpowers/
│       └── specs/
│           └── 2026-06-19-fund-management-design.md
├── skills/                     # (已有)
├── .claude/                    # (已有)
└── README.md
```

---

## 8. 非功能需求

- **性能**：API 响应时间 < 500ms（不含 AI 分析），AI 分析 < 15s
- **可靠性**：爬虫失败不崩溃，重试 3 次后记录错误日志
- **数据一致性**：净值同步使用 SERIALIZABLE 事务隔离
- **OCR 体验**：上传后 3s 内返回识别预览

---

## 9. Open Questions（已澄清）

| 问题 | 结论 |
|------|------|
| 是否自动触发 AI 分析？ | 否，用户在信息流中手动勾选资讯 → 点击分析 |
| 港股/美股数据？ | MVP 不做，仅 A 股公募 + ETF |
| 用户系统？ | 单用户，无鉴权 |
| 数据库？ | PostgreSQL + pgvector |

---

## 10. 实现阶段规划

| 阶段 | 内容 | 预估 |
|------|------|------|
| Phase 1 | 后端骨架 + DB 模型 + 基金数据同步 | 先做数据基础 |
| Phase 2 | 持仓 API + 前端仪表盘 | 核心体验 |
| Phase 3 | OCR 截图导入 | 持仓录入 |
| Phase 4 | 资讯爬取 + 信息流前端 | 资讯系统 |
| Phase 5 | RAG + DeepSeek Agent + AI 对话界面 | AI 能力 |
| Phase 6 | 定时任务 + 收益走势图 + 基金详情 | 完善 |

---

*文档结束。下一步：writing-plans 生成详细实现计划。*
