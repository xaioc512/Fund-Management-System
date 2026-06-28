import json
import re
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.database import get_db
from backend.models.user_profile import UserProfile
from backend.schemas.profile import UserProfileUpdate, UserProfileOut, ProfileParseRequest, ProfileParseResponse
from backend.schemas.common import APIResponse
from backend.config import settings

router = APIRouter(prefix="/api/profile", tags=["profile"])


async def _get_or_create_profile(db: AsyncSession) -> UserProfile:
    """Get the singleton user profile, create with defaults if not exists."""
    result = await db.execute(select(UserProfile).limit(1))
    profile = result.scalar_one_or_none()
    if not profile:
        profile = UserProfile()
        db.add(profile)
        await db.flush()
    return profile


@router.get("")
async def get_profile(db: AsyncSession = Depends(get_db)):
    profile = await _get_or_create_profile(db)
    return APIResponse(data={
        "id": str(profile.id),
        "risk_tolerance": profile.risk_tolerance,
        "investment_style": profile.investment_style,
        "preferred_sectors": profile.preferred_sectors,
        "max_single_position_pct": profile.max_single_position_pct,
        "investment_horizon": profile.investment_horizon,
        "updated_at": None,
    })


@router.put("")
async def update_profile(body: UserProfileUpdate, db: AsyncSession = Depends(get_db)):
    profile = await _get_or_create_profile(db)
    for key, val in body.model_dump(exclude_unset=True).items():
        setattr(profile, key, val)
    await db.flush()
    await db.refresh(profile)
    # Manually build output to avoid SQLAlchemy async greenlet issues with onupdate
    out = {
        "id": str(profile.id),
        "risk_tolerance": profile.risk_tolerance,
        "investment_style": profile.investment_style,
        "preferred_sectors": profile.preferred_sectors,
        "max_single_position_pct": profile.max_single_position_pct,
        "investment_horizon": profile.investment_horizon,
        "updated_at": None,  # Avoid accessing lazy-loaded onupdate field
    }
    return APIResponse(data=out, message="updated")


@router.post("/parse")
async def parse_profile(body: ProfileParseRequest):
    """AI parses free-text investment preference into structured profile fields."""
    if not settings.deepseek_api_key:
        raise HTTPException(status_code=400, detail="DeepSeek API key not configured")

    from openai import OpenAI

    prompt = f"""你是一位投资顾问。请根据用户的自然语言描述，提取投资偏好并返回结构化 JSON。

用户描述："{body.text}"

请分析并返回以下字段（只返回JSON，不要其他文字）：
{{
  "risk_tolerance": "conservative/moderate/aggressive",
  "investment_style": "growth/value/dividend/balanced",
  "preferred_sectors": ["科技", "新能源"...] （从以下选项中选：科技、新能源、医药、消费、金融、红利、军工、周期、债券），
  "max_single_position_pct": 数字（10-50之间），
  "investment_horizon": "short/medium/long",
  "confidence_note": "用一句话说明你是如何理解用户意图的"
}}"""

    try:
        client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
        response = client.chat.completions.create(
            model=settings.deepseek_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1, max_tokens=400,
        )
        raw = response.choices[0].message.content
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI parse failed: {str(e)}")

    # Extract JSON
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
    if json_match:
        raw = json_match.group(1)
    if not raw.strip().startswith('{'):
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            raw = json_match.group(0)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail=f"Failed to parse AI response: {raw[:200]}")

    # Validate and clamp
    valid_risk = {"conservative", "moderate", "aggressive"}
    if data.get("risk_tolerance") not in valid_risk:
        data["risk_tolerance"] = "moderate"
    valid_style = {"growth", "value", "dividend", "balanced"}
    if data.get("investment_style") not in valid_style:
        data["investment_style"] = "balanced"
    valid_sectors = {"科技", "新能源", "医药", "消费", "金融", "红利", "军工", "周期", "债券"}
    sectors = data.get("preferred_sectors", [])
    data["preferred_sectors"] = [s for s in sectors if s in valid_sectors]
    pct = float(data.get("max_single_position_pct", 30))
    data["max_single_position_pct"] = max(10.0, min(50.0, pct))
    valid_horizon = {"short", "medium", "long"}
    if data.get("investment_horizon") not in valid_horizon:
        data["investment_horizon"] = "medium"

    return APIResponse(data={
        "risk_tolerance": data["risk_tolerance"],
        "investment_style": data["investment_style"],
        "preferred_sectors": data["preferred_sectors"],
        "max_single_position_pct": data["max_single_position_pct"],
        "investment_horizon": data["investment_horizon"],
        "confidence_note": data.get("confidence_note", ""),
    })
