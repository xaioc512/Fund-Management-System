import asyncio
from backend.database import init_db, async_session
from backend.models.sector import Sector

SECTORS = [
    {"name": "新能源", "keywords": ["新能源", "锂电", "光伏", "风电", "储能", "宁德时代", "比亚迪", "新能源车"]},
    {"name": "医药", "keywords": ["医药", "医疗", "创新药", "CRO", "药明", "恒瑞", "生物药"]},
    {"name": "科技", "keywords": ["半导体", "芯片", "AI", "人工智能", "大模型", "算力", "5G"]},
    {"name": "消费", "keywords": ["白酒", "消费", "食品", "家电", "茅台", "五粮液"]},
    {"name": "金融", "keywords": ["银行", "证券", "保险", "券商", "降准", "加息", "LPR"]},
    {"name": "宏观", "keywords": ["GDP", "CPI", "央行", "国务院", "政策", "监管", "财政部"]},
    {"name": "军工", "keywords": ["军工", "航天", "国防", "武器装备"]},
    {"name": "地产", "keywords": ["房地产", "地产", "楼市", "房价", "万科"]},
]


async def seed():
    await init_db()
    async with async_session() as session:
        for s in SECTORS:
            from sqlalchemy import select as sa_select
            existing = (await session.execute(
                sa_select(Sector).where(Sector.name == s["name"])
            )).scalar_one_or_none()
            if not existing:
                sector = Sector(name=s["name"], keywords=s["keywords"])
                session.add(sector)
        await session.commit()
        print("Sectors seeded.")


if __name__ == "__main__":
    asyncio.run(seed())
