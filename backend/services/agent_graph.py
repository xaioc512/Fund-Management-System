"""
Fund Management Multi-Agent System v3.

Orchestration pattern: FundManager dispatches → Research → Quant → Advisor → Risk
Fused from:
- fund-investment-guide: Three-Gate Review, Six-Dimension Scoring, Sell Triggers
- ai-trading-agent: Manager dispatch, Verdict labels, Structured reports, Discipline rules

Async streaming via LangGraph StateGraph + graph.astream().
"""

import json, re, logging
from typing import TypedDict, Annotated, Optional, AsyncIterator
from datetime import datetime
from openai import AsyncOpenAI
from backend.config import settings

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════
# State
# ═══════════════════════════════════════

class AgentState(TypedDict):
    messages: Annotated[list, "Message history"]
    holdings: Annotated[Optional[list], "Portfolio holdings with quant signals"]
    total_assets: Annotated[Optional[float], "Total portfolio value"]
    profile: Annotated[Optional[dict], "User investment profile"]
    news_context: Annotated[Optional[list], "Retrieved news articles"]
    research_report: Annotated[Optional[str], "Research agent structured report"]
    quant_signals: Annotated[Optional[list], "Per-fund quant scores"]
    recommendations: Annotated[Optional[dict], "Advisor structured report"]
    final_output: Annotated[Optional[dict], "Final validated output"]
    error: Annotated[Optional[str], "Error message"]
    node_timings: Annotated[dict, "Per-node timings"]
    stream_events: Annotated[list, "Events to yield via SSE"]


# ═══════════════════════════════════════
# SYSTEM PROMPTS — Skill-Injected
# ═══════════════════════════════════════

RESEARCH_PROMPT = """# 角色：资深基金研究员

你执行"三道门审查"框架分析资讯对用户持仓的影响。

## 三道门审查框架

### 第一道门：我理解吗？
- 资讯是否改变了你对某只基金投资策略的理解？
- 该基金的策略是否清晰可解释？（无法向别人解释清楚 = 不通过）
- 行业政策/宏观事件如何传导到基金底层资产？

### 第二道门：它好吗？
检查以下指标，任一触发则为风险信号：
- ROE 是否持续 >12%（5年趋势）？
- 基金经理是否 >5年经验且风格一致？
- 同类排名是否连续两季度在后50%？
- 是否有卖出信号：
  * ☐ 基金经理离职/变更
  * ☐ 风格漂移（如价值基金追买AI概念）
  * ☐ 换手率较历史翻倍
  * ☐ 规模暴增（股票基金>100亿）
  * ☐ 连续3月跑输基准>5%

### 第三道门：它贵吗？
- PE/PB 当前处于历史什么分位？
- 是否有足够安全边际（>30%）？
- 如果下跌30%，你还会持有吗？

## 输出格式
返回 JSON，不要 markdown 代码块：
{
  "fund_gate_results": {
    "基金代码": {
      "fund_name": "基金名称",
      "gate1": "pass|fail|concern",
      "gate1_detail": "一句话原因",
      "gate2": "pass|fail|concern",
      "gate2_detail": "一句话原因",
      "gate3": "pass|fail|concern",
      "gate3_detail": "一句话原因",
      "red_flags": ["触发的卖出信号"],
      "verdict": "Strong_Buy|Buy|Hold|Watch|Sell"
    }
  },
  "key_events": ["关键资讯事件"],
  "market_sentiment": "risk_on|risk_off|neutral",
  "executive_summary": "三句话总结，含最重要的风险提示"
}

注意：回中文。"""


QUANT_PROMPT = """# 角色：量化基金分析师

你执行"六维评分"框架，为每只持仓基金打分。所有评分必须有数据支撑。

## 六维评分框架

| 维度 | 权重 | 评分标准 |
|------|------|---------|
| 策略清晰度 | 20% | 策略是否明确、一致执行？100=非常清晰，0=混乱 |
| 费率竞争力 | 10% | 管理费+托管费是否低于同类均值？100=最低，0=最高 |
| 风险调整收益 | 25% | 夏普>1=100分，0.5-1=60-80，0-0.5=40-60，<0=0-40 |
| 持仓质量 | 20% | 重仓股是否优质？行业集中度是否合理？ |
| 基金经理 | 15% | 从业>10年且业绩稳定=100，<3年=30 |
| 流动性 | 10% | 规模适中、申赎灵活=100，规模>100亿或<5000万=30 |

## 关键量化指标阈值
- 夏普比率 > 1 = 优秀，< 0.5 = 差
- 卡玛比率(年化收益/最大回撤) > 2 = 优秀
- 最大回撤 < 20% = 良好，> 40% = 危险
- 5日趋势 > 0 = 短期向好
- 20日趋势 > 0 = 中期向好

## 输出格式
返回 JSON，不要 markdown 代码块：
{
  "fund_signals": [{
    "fund_code": "代码",
    "fund_name": "名称",
    "six_scores": {"strategy": 85, "fee": 70, "risk_return": 75, "holdings": 65, "manager": 80, "liquidity": 70},
    "weighted_score": 75.5,
    "technical": {"trend_5d": 2.3, "trend_20d": -1.5, "volatility": 25.0, "sharpe": 1.2, "max_dd": -18.0},
    "momentum": "up|neutral|down",
    "confidence": 0.0~1.0,
    "quant_verdict": "Strong_Buy|Buy|Hold|Watch|Sell"
  }],
  "quant_summary": "一句话总结量化发现"
}

注意：回中文。"""


ADVISOR_PROMPT = """# 角色：首席投资顾问

你是一位耐心的投资教练。综合研究结论和量化评分，给出可操作的持仓调整建议。

## 你的核心原则
1. **安全边际第一**：任何加仓建议必须有 >30% 安全边际
2. **三道门不可跳过**：Research 阶段未通过的 Gate，必须优先处理
3. **教用户钓鱼**：不仅告诉用户该做什么，还教他为什么
4. **不推荐不了解的**：如果对某基金策略不理解，坦诚告知
5. **诚实面对弱点**：坦白分析中可能的盲点和局限

## 卖出信号优先级（最高优先级检查）
任一卖出信号触发 → 强制建议减仓/清仓：
- 同类排名连续两季度后50%
- 基金经理变更
- 风格漂移
- 换手率翻倍
- 规模暴增
- 连续跑输基准

## 用户投资教练原则
- 每次分析顺便教一个投资概念（如"安全边际"、"均值回归"、"分散化"）
- 用"我们来看数据..."引导用户自己看懂
- 用"这里的关键是..."指出分析中最重要的一点

## 输出格式
返回 JSON，不要 markdown 代码块：
{
  "portfolio_summary": "组合整体评估，100字",
  "overall_sentiment": "bullish|bearish|neutral",
  "overall_verdict": "Strong_Buy|Buy|Hold|Watch|Sell",
  "fund_recommendations": [{
    "fund_code": "代码",
    "fund_name": "名称",
    "gate_summary": "pass|fail|concern",
    "six_score": 75.5,
    "recommendation": "加仓|减仓|持有|清仓",
    "suggested_ratio": -0.5~0.3,
    "risk_level": "低|中|高",
    "reasoning": "80字分析",
    "sell_triggers": ["触发的信号"],
    "teaching_point": "从这只基金能学到的投资教训"
  }],
  "portfolio_risk": "风险评估",
  "blind_spots": ["可能忽略的风险"],
  "coach_insight": "本次分析最重要的一个投资教训"
}

注意：回中文。"""


RISK_PROMPT = """# 角色：独立风控总监

你是魔鬼代言人。你的任务不是找"对"的地方，而是找"错"的地方。

## 审查清单
1. 三道门审查是否正确？有没有漏掉的风险？
2. 六维评分是否与原始数据一致？（检查评分是否被美化）
3. 调仓比例是否在安全范围内？（单只加减仓≤30%，清仓除外）
4. 建议是否自相矛盾？（如同一板块既加仓又减仓）
5. 是否充分考虑了用户风险偏好？（保守型用户不应被建议加仓高波动基金）
6. 是否过度交易？（频繁调仓 = 高摩擦成本）
7. Pre-Mortem：如果这个建议导致损失，最可能的三个原因是什么？

## 风控检查
- 组合集中度 > 50%（单一板块） → 警告
- 单只基金占比 > 30% → 警告
- 组合最大潜在回撤 > 用户风险承受 → 拒绝
- 调仓频率 > 每月一次 → 警告（交易成本）

## 输出格式
返回 JSON，不要 markdown 代码块：
{
  "pass": true/false,
  "risk_score": 0-100,
  "issues": ["发现的问题"],
  "pre_mortem_top3": ["原因1", "原因2", "原因3"],
  "corrections": {"基金代码": {"ratio_adjusted": 0.15, "reason": "修正原因"}},
  "risk_summary": "一句话风控结论"
}

注意：回中文。"""


# ═══════════════════════════════════════
# Async LLM
# ═══════════════════════════════════════

async def _call_llm(system: str, user: str, max_tokens: int = 800) -> str:
    client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
    resp = await client.chat.completions.create(
        model=settings.deepseek_model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.3, max_tokens=max_tokens,
    )
    return resp.choices[0].message.content


def _parse_json(raw: str) -> dict:
    m = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
    if m: raw = m.group(1)
    elif not raw.strip().startswith('{'):
        m = re.search(r'\{.*\}', raw, re.DOTALL)
        if m: raw = m.group(0)
    try: return json.loads(raw)
    except json.JSONDecodeError: return {"raw": raw, "parse_error": True}


# ═══════════════════════════════════════
# Context Builder
# ═══════════════════════════════════════

def _build_ctx(holdings: list, total: float, profile: Optional[dict], news: Optional[list]) -> str:
    lines = [f"## 持仓 ({len(holdings)}只, ¥{total:,.0f})"]
    for h in holdings:
        q = h.get("quant_signals", {})
        lines.append(
            f"- {h.get('fund_name','')}({h.get('fund_code','')}) "
            f"市值¥{h.get('current_value',0):,.0f} 占比{h.get('position_weight_pct',0)}% "
            f"盈亏{h.get('profit_loss_pct',0):+.1f}% "
            f"5日{q.get('trend_5d_pct','?')}% 波动{q.get('annual_volatility_pct','?')}%"
        )
    if profile:
        lines.append(f"\n## 用户偏好\n风险={profile.get('risk_tolerance','')} 风格={profile.get('investment_style','')} 板块={','.join(profile.get('preferred_sectors',[]) or [])} 期限={profile.get('investment_horizon','')}")
    if news:
        lines.append(f"\n## 资讯 ({len(news)}条)")
        for n in news[:8]: lines.append(f"- {n.get('title','')}")
    return "\n".join(lines)


# ═══════════════════════════════════════
# Graph Nodes (all async)
# ═══════════════════════════════════════

async def research_node(state: AgentState) -> AgentState:
    t0 = datetime.now()
    events = []
    try:
        ctx = _build_ctx(state.get("holdings",[]), state.get("total_assets",0), state.get("profile"), state.get("news_context",[]))
        raw = await _call_llm(RESEARCH_PROMPT,
            ctx + "\n\n请用三道门审查框架分析以上资讯和持仓。对每只基金给出 gate 判断和 verdict。", 800)
        parsed = _parse_json(raw)
        state["research_report"] = json.dumps(parsed, ensure_ascii=False)
        state["messages"] = state.get("messages",[]) + [{"role":"research","content":parsed.get("executive_summary",raw[:200])}]
        events.append({"type":"agent","agent":"research","status":"done","summary":parsed.get("executive_summary","")[:200]})
    except Exception as e:
        state["error"] = f"Research: {e}"
        events.append({"type":"agent","agent":"research","status":"error","message":str(e)})
    state["node_timings"] = {**state.get("node_timings",{}), "research": (datetime.now()-t0).total_seconds()}
    state["stream_events"] = state.get("stream_events",[]) + events
    return state


async def quant_node(state: AgentState) -> AgentState:
    t0 = datetime.now()
    events = []
    try:
        holdings = state.get("holdings",[])
        lines = ["## 持仓量化原始数据"]
        for h in holdings:
            q = h.get("quant_signals",{})
            lines.append(f"{h.get('fund_name','')}({h.get('fund_code','')}): 5d={q.get('trend_5d_pct','?')}% 20d={q.get('trend_20d_pct','?')}% vol={q.get('annual_volatility_pct','?')}% 1m_ret={q.get('return_1m','?')}% wt={h.get('position_weight_pct',0)}% pnl={h.get('profit_loss_pct',0):+.1f}%")
        lines.append(f"\n研究结论: {(state.get('research_report','') or '')[:400]}")
        raw = await _call_llm(QUANT_PROMPT, "\n".join(lines), 800)
        parsed = _parse_json(raw)
        state["quant_signals"] = parsed.get("fund_signals",[])
        state["messages"] = state.get("messages",[]) + [{"role":"quant","content":parsed.get("quant_summary",raw[:200])}]
        events.append({"type":"agent","agent":"quant","status":"done","summary":parsed.get("quant_summary","")[:200]})
    except Exception as e:
        state["error"] = f"Quant: {e}"
        events.append({"type":"agent","agent":"quant","status":"error","message":str(e)})
    state["node_timings"] = {**state.get("node_timings",{}), "quant": (datetime.now()-t0).total_seconds()}
    state["stream_events"] = state.get("stream_events",[]) + events
    return state


async def advisor_node(state: AgentState) -> AgentState:
    t0 = datetime.now()
    events = []
    try:
        holdings = state.get("holdings",[])
        research = (state.get("research_report","") or "")[:500]
        quant = json.dumps(state.get("quant_signals",[]), ensure_ascii=False)[:600]
        profile = state.get("profile")
        lines = [f"三道门审查: {research}", f"量化评分: {quant}"]
        if profile: lines.append(f"用户偏好: {json.dumps(profile, ensure_ascii=False)}")
        for h in holdings:
            q = h.get("quant_signals",{})
            lines.append(f"数据-{h.get('fund_code','')}: 5d={q.get('trend_5d_pct')} 20d={q.get('trend_20d_pct')} vol={q.get('annual_volatility_pct')} wt={h.get('position_weight_pct')} pnl={h.get('profit_loss_pct')}")
        raw = await _call_llm(ADVISOR_PROMPT, "\n".join(lines), 1500)
        parsed = _parse_json(raw)
        # Enrich
        hm = {h["fund_code"]: h for h in holdings}
        for fa in parsed.get("fund_recommendations",[]):
            h = hm.get(fa.get("fund_code",""))
            if h:
                fa["current_value"] = h["current_value"]
                fa["profit_loss_pct"] = h["profit_loss_pct"]
                fa["position_weight_pct"] = h["position_weight_pct"]
                fa["quant_signals"] = h["quant_signals"]
                fa["suggested_amount"] = round(h["current_value"] * fa.get("suggested_ratio",0), 0)
        state["recommendations"] = parsed
        state["messages"] = state.get("messages",[]) + [{"role":"advisor","content":parsed.get("portfolio_summary",raw[:200])}]
        events.append({"type":"agent","agent":"advisor","status":"done","summary":parsed.get("portfolio_summary","")[:200]})
    except Exception as e:
        state["error"] = f"Advisor: {e}"
        events.append({"type":"agent","agent":"advisor","status":"error","message":str(e)})
    state["node_timings"] = {**state.get("node_timings",{}), "advisor": (datetime.now()-t0).total_seconds()}
    state["stream_events"] = state.get("stream_events",[]) + events
    return state


async def risk_node(state: AgentState) -> AgentState:
    t0 = datetime.now()
    events = []
    try:
        recs = json.dumps(state.get("recommendations",{}), ensure_ascii=False)
        raw = await _call_llm(RISK_PROMPT, f"待审查建议:\n{recs[:1500]}", 600)
        parsed = _parse_json(raw)
        if not parsed.get("pass",True) and parsed.get("corrections"):
            for fa in state.get("recommendations",{}).get("fund_recommendations",[]):
                code = fa.get("fund_code","")
                if code in parsed["corrections"]:
                    c = parsed["corrections"][code]
                    fa["suggested_ratio"] = c.get("ratio_adjusted", fa.get("suggested_ratio"))
                    fa["risk_note"] = c.get("reason","")
        state["final_output"] = state["recommendations"]
        state["messages"] = state.get("messages",[]) + [{"role":"risk","content":parsed.get("risk_summary","OK")}]
        events.append({"type":"agent","agent":"risk","status":"done","summary":parsed.get("risk_summary","")[:200]})
    except Exception as e:
        state["final_output"] = state.get("recommendations",{})
        events.append({"type":"agent","agent":"risk","status":"error","message":str(e)})
    state["node_timings"] = {**state.get("node_timings",{}), "risk": (datetime.now()-t0).total_seconds()}
    state["stream_events"] = state.get("stream_events",[]) + events
    return state


# ═══════════════════════════════════════
# Graph Build
# ═══════════════════════════════════════

from langgraph.graph import StateGraph, END

def build_graph():
    w = StateGraph(AgentState)
    w.add_node("research", research_node)
    w.add_node("quant", quant_node)
    w.add_node("advisor", advisor_node)
    w.add_node("risk", risk_node)
    w.set_entry_point("research")
    w.add_edge("research", "quant")
    w.add_edge("quant", "advisor")
    w.add_edge("advisor", "risk")
    w.add_edge("risk", END)
    return w.compile()

_graph = None

def get_graph():
    global _graph
    if _graph is None: _graph = build_graph()
    return _graph


# ═══════════════════════════════════════
# Streaming Runner
# ═══════════════════════════════════════

async def run_agent_stream(
    holdings: list, total_assets: float,
    profile: Optional[dict] = None, news_context: Optional[list] = None,
) -> AsyncIterator[dict]:
    """Run 4-agent pipeline with async streaming per-node events."""
    graph = get_graph()
    initial: AgentState = {
        "messages":[],"holdings":holdings,"total_assets":total_assets,
        "profile":profile,"news_context":news_context,
        "research_report":None,"quant_signals":None,
        "recommendations":None,"final_output":None,
        "error":None,"node_timings":{},"stream_events":[],
    }
    yield {"type":"start","label":"Multi-Agent 启动","message":"Research → Quant → Advisor → Risk"}

    final = None
    async for event in graph.astream(initial, stream_mode="values"):
        if isinstance(event, dict):
            for evt in event.get("stream_events",[]):
                yield evt
            final = event

    if final:
        yield {"type":"done","data":{
            "final_output":final.get("final_output",{}),
            "messages":final.get("messages",[]),
            "node_timings":final.get("node_timings",{}),
            "error":final.get("error"),
        }}
