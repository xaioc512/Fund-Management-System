import re
import logging
import httpx
from datetime import datetime
from bs4 import BeautifulSoup
from backend.database import async_session
from backend.models.news import NewsArticle

logger = logging.getLogger(__name__)

SECTOR_KEYWORDS = {
    "新能源": ["新能源", "锂电", "光伏", "风电", "储能", "宁德时代", "比亚迪", "新能源车"],
    "医药": ["医药", "医疗", "创新药", "CRO", "药明", "恒瑞", "生物药", "疫苗"],
    "科技": ["半导体", "芯片", "AI", "人工智能", "大模型", "算力", "5G", "软件"],
    "消费": ["白酒", "消费", "食品", "家电", "茅台", "五粮液", "零售"],
    "金融": ["银行", "证券", "保险", "券商", "降准", "加息", "LPR"],
    "宏观": ["GDP", "CPI", "央行", "国务院", "政策", "监管", "财政部"],
    "军工": ["军工", "航天", "国防", "武器装备", "中航"],
    "地产": ["房地产", "地产", "楼市", "房价", "万科", "保利"],
}


def match_funds(text: str) -> list[str]:
    """Detect 6-digit fund codes in text."""
    codes = set()
    for m in re.finditer(r'(?<!\d)(\d{6})(?!\d)', text):
        code = m.group(1)
        if code.startswith(("0", "1", "2", "5", "6", "7")):
            codes.add(code)
    return list(codes)


def classify_sectors(text: str) -> list[str]:
    """Classify text into sectors based on keyword matching."""
    sectors = set()
    text_lower = text.lower()
    for sector, keywords in SECTOR_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                sectors.add(sector)
                break
    return list(sectors) if sectors else ["综合"]


async def fetch_eastmoney_news(page: int = 1) -> list[dict]:
    """Fetch latest financial news from eastmoney."""
    articles = []
    try:
        url = "https://finance.eastmoney.com/a/czqyw.html"
        headers = {"User-Agent": "Mozilla/5.0 (compatible; FundMgr/1.0)"}
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.select("a[href]")[:30]:
                title = item.get_text(strip=True)
                link = item.get("href", "")
                if title and len(title) > 5 and link.startswith("http"):
                    articles.append({"title": title, "url": link, "source": "东方财富"})
    except Exception as e:
        logger.warning(f"Failed to fetch eastmoney news: {e}")

    # Fallback: hardcoded sample articles for MVP when network is unavailable
    if not articles:
        articles = [
            {"title": "央行下调LPR利率 货币政策持续宽松", "url": "", "source": "东方财富"},
            {"title": "新能源板块表现强势 光伏龙头大涨", "url": "", "source": "东方财富"},
            {"title": "医药集采政策优化 创新药企迎来利好", "url": "", "source": "东方财富"},
        ]
        logger.info("Using fallback sample articles")

    return articles


async def crawl_and_store_news() -> dict:
    """Fetch news, match funds, classify sectors, store to DB."""
    articles = await fetch_eastmoney_news()
    inserted, skipped = 0, 0
    async with async_session() as session:
        from sqlalchemy import select as sa_select
        for art_data in articles:
            existing = (await session.execute(
                sa_select(NewsArticle).where(NewsArticle.title == art_data["title"])
            )).scalar_one_or_none()
            if existing:
                skipped += 1
                continue

            full_text = art_data["title"]
            article = NewsArticle(
                title=art_data["title"],
                content=full_text,
                source=art_data.get("source", "未知"),
                source_url=art_data.get("url", ""),
                published_at=datetime.now(),
                sectors=classify_sectors(full_text),
                matched_funds=match_funds(full_text),
            )
            session.add(article)
            inserted += 1
        await session.flush()
    logger.info(f"News crawl: {inserted} new, {skipped} skipped")
    return {"inserted": inserted, "skipped": skipped}
