from fastapi import APIRouter, HTTPException, Query
from backend.schemas.common import APIResponse
from backend.services.fund_compare import compare_funds

router = APIRouter(prefix="/api/compare", tags=["compare"])


@router.get("")
async def compare(codes: str = Query(..., description="Comma-separated fund codes"), months: int = Query(12, ge=3, le=36)):
    code_list = [c.strip() for c in codes.split(",") if c.strip()]
    result = await compare_funds(code_list, months)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse(data=result)
