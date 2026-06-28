from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.database import get_db
from backend.models.alert import PriceAlert
from backend.schemas.alert import AlertCreate, AlertUpdate, AlertOut
from backend.schemas.common import APIResponse
from backend.services.fund_sync import fetch_realtime_estimate

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
async def list_alerts(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(PriceAlert).order_by(PriceAlert.created_at.desc()))
    alerts = result.scalars().all()
    return APIResponse(data=[AlertOut.model_validate(a).model_dump() for a in alerts])


@router.post("", status_code=201)
async def create_alert(body: AlertCreate, db: AsyncSession = Depends(get_db)):
    # Check for duplicate
    existing = await db.execute(
        select(PriceAlert).where(PriceAlert.fund_code == body.fund_code)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Alert already exists for this fund")

    alert = PriceAlert(
        fund_code=body.fund_code,
        fund_name=body.fund_name,
        threshold_pct=body.threshold_pct,
    )
    db.add(alert)
    await db.flush()
    return APIResponse(data=AlertOut.model_validate(alert).model_dump(), message="created")


@router.put("/{alert_id}")
async def update_alert(alert_id: str, body: AlertUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(PriceAlert).where(PriceAlert.id == alert_id))
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    for key, val in body.model_dump(exclude_unset=True).items():
        setattr(alert, key, val)
    await db.flush()
    return APIResponse(data=AlertOut.model_validate(alert).model_dump(), message="updated")


@router.delete("/{alert_id}")
async def delete_alert(alert_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(PriceAlert).where(PriceAlert.id == alert_id))
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    await db.delete(alert)
    await db.flush()
    return APIResponse(message="deleted")


@router.post("/check")
async def check_alerts(db: AsyncSession = Depends(get_db)):
    """Check all enabled alerts against real-time NAV estimates. Returns triggered alerts."""
    result = await db.execute(
        select(PriceAlert).where(PriceAlert.enabled == True)
    )
    alerts = result.scalars().all()
    triggered = []

    from datetime import datetime, timezone

    for alert in alerts:
        try:
            estimate = await fetch_realtime_estimate(alert.fund_code)
            if not estimate or not estimate.get("estimate_change_pct"):
                continue
            change_pct = float(estimate["estimate_change_pct"])
            if abs(change_pct) >= alert.threshold_pct:
                triggered.append({
                    "alert_id": str(alert.id),
                    "fund_code": alert.fund_code,
                    "fund_name": alert.fund_name,
                    "threshold_pct": alert.threshold_pct,
                    "current_change_pct": change_pct,
                    "nav_estimate": estimate.get("nav_estimate", 0),
                    "direction": "up" if change_pct >= 0 else "down",
                })
                alert.last_triggered_at = datetime.now(timezone.utc)
        except Exception:
            continue

    await db.flush()
    return APIResponse(data={"triggered": triggered, "checked": len(alerts)})
