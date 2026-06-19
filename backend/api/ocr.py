import os
import uuid
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from decimal import Decimal
from backend.database import get_db
from backend.models.holding import Holding
from backend.services.ocr_engine import ocr_image, parse_fund_data_from_text, OCR_AVAILABLE
from backend.schemas.common import APIResponse

router = APIRouter(prefix="/api/ocr", tags=["ocr"])
UPLOAD_DIR = "uploads/ocr"


@router.post("/upload")
async def upload_screenshot(file: UploadFile = File(...)):
    content = await file.read()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    ext = os.path.splitext(file.filename or "img.png")[1] or ".png"
    filename = f"{uuid.uuid4()}{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(content)

    raw_text = ""
    if OCR_AVAILABLE:
        try:
            raw_text = await ocr_image(filepath)
        except Exception as e:
            raw_text = f"OCR failed: {e}"

    results = parse_fund_data_from_text(raw_text)
    return APIResponse(data={
        "filename": filename,
        "raw_text": raw_text,
        "ocr_available": OCR_AVAILABLE,
        "results": results,
    })


@router.post("/confirm")
async def confirm_ocr_results(
    results: list[dict], db: AsyncSession = Depends(get_db)
):
    imported = 0
    for item in results:
        code = item.get("fund_code")
        amount = item.get("buy_amount", 0)
        if not code:
            continue
        holding = Holding(
            fund_code=str(code).zfill(6),
            buy_amount=Decimal(str(amount)),
            buy_cost=Decimal("1.0"),
            buy_date="2026-06-19",
            current_shares=Decimal(str(float(amount))),
        )
        db.add(holding)
        imported += 1
    await db.flush()
    return APIResponse(data={"imported": imported}, message=f"Imported {imported} holdings")
