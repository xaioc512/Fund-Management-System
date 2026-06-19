from pydantic import BaseModel
from typing import Any, Optional


class APIResponse(BaseModel):
    code: int = 0
    data: Optional[Any] = None
    message: str = "ok"
