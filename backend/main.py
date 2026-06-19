from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.config import settings
from backend.database import init_db
from backend.api.funds import router as funds_router
from backend.api.holdings import router as holdings_router
from backend.api.ocr import router as ocr_router
from backend.api.news import router as news_router
from backend.api.agent import router as agent_router
from backend.api.sync import router as sync_router
from backend.scheduler import start_scheduler, stop_scheduler

app = FastAPI(title="Fund Management System", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(funds_router)
app.include_router(holdings_router)
app.include_router(ocr_router)
app.include_router(news_router)
app.include_router(agent_router)
app.include_router(sync_router)

@app.get("/api/health")
async def health():
    return {"code": 0, "data": {"status": "ok"}, "message": "ok"}

@app.on_event("startup")
async def startup():
    await init_db()
    start_scheduler()


@app.on_event("shutdown")
async def shutdown():
    stop_scheduler()
