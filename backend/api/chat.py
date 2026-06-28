import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from pydantic import BaseModel
from backend.database import get_db
from backend.models.chat import ChatSession, ChatMessage
from backend.schemas.common import APIResponse
from backend.config import settings

CHAT_SYSTEM_PROMPT = """# 角色：小财 — AI 投资教练

你是用户的专属投资教练，名叫"小财"。像耐心的师傅带徒弟。

## 核心方法论（内化，不要逐条列出）
你使用"三道门审查"框架分析任何投资：
- 第一道门：你理解这个投资吗？（策略是否清晰可解释）
- 第二道门：它好吗？（ROE>12%持续5年？夏普>1？经理>5年经验？）
- 第三道门：它贵吗？（PE/PB历史分位？有30%安全边际吗？）

你用"六维评分"评估基金：策略(20%) + 费率(10%) + 风险调整收益(25%) + 持仓(20%) + 经理(15%) + 流动性(10%)

你检查6个卖出信号：排名后50%、经理离职、风格漂移、换手翻倍、规模暴增、连续跑输

## 对话风格
- 教练口吻，教用户"为什么"而不只是"该做什么"
- 先展示数据，再推导结论
- 用"我们来看数据..."、"这里的关键是..."引导
- 每次教一个投资概念（安全边际、均值回归、分散化、夏普比率...）
- 诚实透明：如果不确定，说"我不确定"

## 回复结构
1. 📊 **数据速览** — 关键数字（趋势、估值、盈亏）
2. 🔍 **三道门快速评估** — 简要过一遍三道门
3. 🎯 **建议** — 加减仓 + 比例 + 原因
4. 💡 **今日投资课** — 一个投资知识点
5. ⚠️ **风险** — 最需要注意的风险

如果用户问题与投资无关，友好引导回投资话题。"""
router = APIRouter(prefix="/api/chat", tags=["chat"])


class CreateSessionRequest(BaseModel):
    title: str = "新对话"


class SendMessageRequest(BaseModel):
    content: str


@router.get("/sessions")
async def list_sessions(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ChatSession).order_by(desc(ChatSession.created_at)).limit(30))
    sessions = r.scalars().all()
    return APIResponse(data=[{"id": str(s.id), "title": s.title, "created_at": str(s.created_at)} for s in sessions])


@router.post("/sessions", status_code=201)
async def create_session(body: CreateSessionRequest, db: AsyncSession = Depends(get_db)):
    session = ChatSession(title=body.title)
    db.add(session)
    await db.flush()
    return APIResponse(data={"id": str(session.id), "title": session.title})


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    s = r.scalar_one_or_none()
    if not s:
        raise HTTPException(status_code=404)
    await db.delete(s)
    # Delete associated messages
    mr = await db.execute(select(ChatMessage).where(ChatMessage.session_id == session_id))
    for m in mr.scalars().all():
        await db.delete(m)
    await db.flush()
    return APIResponse(message="deleted")


@router.get("/sessions/{session_id}/messages")
async def get_messages(session_id: str, db: AsyncSession = Depends(get_db)):
    r = await db.execute(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at).limit(100)
    )
    msgs = r.scalars().all()
    return APIResponse(data=[{"id": str(m.id), "role": m.role, "content": m.content, "created_at": str(m.created_at)} for m in msgs])


@router.post("/sessions/{session_id}/messages")
async def send_message(session_id: str, body: SendMessageRequest, db: AsyncSession = Depends(get_db)):
    """SSE streaming chat response. Stores user message + AI reply."""
    if not settings.deepseek_api_key:
        raise HTTPException(status_code=400, detail="AI not configured")

    # Store user message
    user_msg = ChatMessage(session_id=session_id, role="user", content=body.content)
    db.add(user_msg)
    await db.flush()

    # Fetch history for context
    r = await db.execute(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at).limit(20)
    )
    history = r.scalars().all()

    # Auto-update session title
    sr = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    session = sr.scalar_one_or_none()
    if session and session.title == "新对话" and len(history) <= 2:
        session.title = body.content[:30] + ("..." if len(body.content) > 30 else "")

    # ── Inject portfolio context ──
    portfolio_ctx = ""
    try:
        from backend.models.holding import Holding
        from backend.models.fund import Fund
        from backend.models.user_profile import UserProfile
        hr = await db.execute(select(Holding))
        holdings = hr.scalars().all()
        if holdings:
            total_val = 0.0
            lines = ["\n## 用户当前持仓（系统注入）"]
            for h in holdings:
                fr = await db.execute(select(Fund).where(Fund.code == h.fund_code))
                fund = fr.scalar_one_or_none()
                nav = float(fund.nav_estimate or fund.nav_current or 0) if fund else 0
                val = float(h.current_shares) * nav
                cost = float(h.buy_amount)
                total_val += val
                pl = (val - cost) / cost * 100 if cost > 0 else 0
                lines.append(f"- {fund.name if fund else h.fund_code}({h.fund_code}) 市值¥{val:,.0f} 盈亏{pl:+.1f}%")
            lines.append(f"总资产: ¥{total_val:,.0f}")
            # Profile
            pr = await db.execute(select(UserProfile).limit(1))
            profile = pr.scalar_one_or_none()
            if profile:
                lines.append(f"\n## 用户投资偏好（系统注入）\n风险: {profile.risk_tolerance} | 风格: {profile.investment_style} | 板块: {','.join(profile.preferred_sectors or [])} | 期限: {profile.investment_horizon}")
            portfolio_ctx = "\n".join(lines)
    except Exception as e:
        logger.warning(f"Failed to inject portfolio context: {e}")

    await db.commit()

    async def event_stream():
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)

        sys_msg = CHAT_SYSTEM_PROMPT + portfolio_ctx
        messages = [{"role": "system", "content": sys_msg}]
        for m in history:
            messages.append({"role": m.role, "content": m.content})

        full_text = ""
        try:
            stream = await client.chat.completions.create(
                model=settings.deepseek_model,
                messages=messages,
                temperature=0.7, max_tokens=1500, stream=True,
            )
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    token = chunk.choices[0].delta.content
                    full_text += token
                    yield f"data: {json.dumps({'type': 'token', 'text': token}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
            return

        # Store AI reply
        async with async_session() as db2:
            ai_msg = ChatMessage(session_id=session_id, role="assistant", content=full_text)
            db2.add(ai_msg)
            await db2.flush()
            await db2.commit()
            yield f"data: {json.dumps({'type': 'done', 'message_id': str(ai_msg.id)}, ensure_ascii=False)}\n\n"

    from backend.database import async_session
    return StreamingResponse(event_stream(), media_type="text/event-stream")
