# Fund Management System — AI Agent 驱动的基金投研平台

## 项目概述

基于 **Multi-Agent 协作架构** 的智能基金投研系统。采用 LangGraph 编排 4 个专业化 AI Agent（Research → Quant → Advisor → Critic），结合 RAG 向量检索、Function Calling 工具链和实时 SSE 流式输出，为用户提供个性化的持仓分析和加减仓策略建议。

前端采用 Vue 3 + Element Plus + ECharts，后端采用 FastAPI + LangGraph + pgvector + DeepSeek。

## 架构图

```mermaid
graph TB
    subgraph Frontend["前端 (Vue 3)"]
        Dashboard["📊 持仓仪表盘"]
        AgentChat["🧠 AI 助手"]
        Compare["📊 基金对比"]
        Backtest["📈 定投回测"]
        NewsFeed["📰 资讯流"]
    end

    subgraph Backend["后端 (FastAPI)"]
        API["REST API Layer"]
        SSE["SSE Streaming"]

        subgraph AgentCore["AI Agent 核心引擎"]
            LangGraph["LangGraph StateGraph"]
            Research["Research Agent\n资讯分析"]
            Quant["Quant Agent\n量化计算"]
            Advisor["Advisor Agent\n策略建议"]
            Critic["Critic Agent\n风控审查"]
            Tools["Tool Node\n5 工具函数"]
        end

        subgraph RAG["RAG 检索管道"]
            Embedding["BGE-M3\nEmbedding"]
            VectorDB["pgvector\n向量检索"]
            Reranker["Cross-Encoder\nReranker"]
        end

        Services["Service Layer\nfund_sync | news_crawler\nbacktest | holding_analysis"]
    end

    subgraph Data["数据层"]
        PG[("PostgreSQL\n+ pgvector")]
        EastMoney["东方财富 API\n基金净值/资讯"]
    end

    Frontend -->|REST/SSE| API
    API --> AgentCore
    AgentCore --> RAG
    AgentCore --> Services
    Services --> PG
    Services --> EastMoney
    RAG --> PG
```

## Multi-Agent 分析流程

```
用户触发分析
    │
    ▼
数据聚合 ─── RAG 向量检索相关资讯
    │
    ▼
┌─────────────────────────────────────────┐
│ Research Agent  │  分析资讯，提取关键事件  │
│      │                                    │
│      ▼                                    │
│ Quant Agent     │  计算量化信号，评分基金  │
│      │                                    │
│      ▼                                    │
│ Advisor Agent   │  综合建议，个性化加减仓  │
│      │                                    │
│      ▼                                    │
│ Critic Agent    │  风控审查，修正不合理建议 │
└─────────────────────────────────────────┘
    │
    ▼
SSE 流式输出 → 前端实时展示
```

## 技术栈

| 层级 | 技术 | 用途 |
|------|------|------|
| Agent 编排 | **LangGraph** + StateGraph | Multi-Agent 协作流程 |
| LLM | **DeepSeek** API (OpenAI 兼容) | 4 Agent 推理 |
| RAG | **BGE-M3** + pgvector + Cross-Encoder | 语义检索 |
| 工具调用 | **Function Calling** (OpenAI 协议) | Agent 自主调工具 |
| 流式输出 | **SSE** (Server-Sent Events) | 实时 Agent 进度 |
| 后端 | **FastAPI** + SQLAlchemy (async) | REST API |
| 向量数据库 | **pgvector** (PostgreSQL 扩展) | ANN 相似检索 |
| 前端 | **Vue 3** + Element Plus + ECharts | 数据可视化 |
| 量化计算 | 纯 Python (SciPy 兼容) | 夏普/波动率/回撤 |

## 快速启动

### 环境要求

- Python 3.11+
- Node.js 20+
- PostgreSQL 16 + pgvector 扩展
- DeepSeek API Key

### 1. 安装依赖

```bash
# 后端
pip install -r backend/requirements.txt

# 前端
cd frontend && npm install
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入你的配置
```

### 3. 启动服务

```bash
# 终端 1: 后端
python -m uvicorn backend.main:app --port 8001 --reload

# 终端 2: 前端
cd frontend && npm run dev
```

### 4. 同步数据

```bash
# 同步基金净值数据
curl -X POST http://localhost:8001/api/sync/nav

# 同步财经资讯
curl -X POST http://localhost:8001/api/sync/news
```

## 项目结构

```
├── backend/
│   ├── main.py              # FastAPI 入口
│   ├── config.py            # 配置管理
│   ├── scheduler.py         # 定时任务 (APScheduler)
│   ├── api/                 # REST 端点
│   │   ├── agent.py         # AI Agent 分析 API
│   │   ├── funds.py         # 基金数据 API
│   │   ├── holdings.py      # 持仓管理 API
│   │   ├── compare.py       # 基金对比 API
│   │   ├── backtest.py      # 定投回测 API
│   │   ├── dca.py           # 定投计划 API
│   │   └── alerts.py        # 净值提醒 API
│   ├── services/
│   │   ├── agent_graph.py   # ⭐ LangGraph Multi-Agent 核心
│   │   ├── agent_service.py # Agent 服务层
│   │   ├── tools.py         # ⭐ Function Calling 工具链
│   │   ├── embedding.py     # ⭐ BGE-M3 Embedding 服务
│   │   ├── fund_sync.py     # 东方财富数据同步
│   │   ├── news_crawler.py  # 财经新闻爬虫
│   │   ├── backtest.py      # 定投回测引擎
│   │   └── holding_analysis.py  # 穿透持仓分析
│   ├── models/              # SQLAlchemy ORM 模型
│   ├── schemas/             # Pydantic 请求/响应模型
│   └── tests/               # 测试 (pytest)
├── frontend/
│   └── src/
│       ├── views/           # 页面组件
│       ├── api/             # API 调用层
│       ├── types/           # TypeScript 类型
│       └── styles/          # 主题样式
├── .env.example             # 配置模板
└── README.md
```

## 技术决策

| 决策 | 选择 | 原因 |
|------|------|------|
| Agent 框架 | LangGraph | 状态图清晰、支持 Checkpoint、Token 效率最优 |
| LLM | DeepSeek | 中文友好、性价比高、OpenAI 兼容 |
| Embedding | BGE-M3 (1024d) | 中英双语、开源可本地部署、SiliconFlow 有免费额度 |
| 向量数据库 | pgvector | 与 PostgreSQL 一体、零运维、支持 HNSW 索引 |
| 流式输出 | SSE | HTTP 原生、自动重连、比 WebSocket 更简单 |
| 前端 | Vue 3 + Element Plus | 国内生态完善、组合式 API、TypeScript 支持好 |

## 核心功能一览

| 功能 | 说明 |
|------|------|
| **Multi-Agent 分析** | 4 Agent 协作（Research→Quant→Advisor→Critic）|
| **RAG 向量检索** | BGE-M3 + pgvector 语义搜索替代关键词匹配 |
| **Tool Calling** | 5 个金融工具函数，Agent 自主调用 |
| **SSE 流式输出** | 实时推送 Agent 分析进度 |
| **投资偏好注入** | 自然语言输入→AI 解析→个性化分析 |
| **定投回测** | DCA 模拟、夏普/回撤/年化指标 |
| **穿透持仓** | 底层股票聚合 + 行业分布分析 |
| **基金对比** | 多基金收益/波动/排名并列比较 |
| **市场温度计** | 主要指数 PE 分位数仪表盘 |

## License

MIT
