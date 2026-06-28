"""Backfill embeddings for existing news articles that don't have vectors yet."""

import asyncio
import sys
sys.path.insert(0, '.')
from backend.database import async_session
from backend.models.news import NewsArticle, NewsVector
from backend.services.embedding import compute_embedding, embed_article
from sqlalchemy import select as sa_select


async def backfill():
    async with async_session() as session:
        # Find articles without embeddings
        r = await session.execute(
            sa_select(NewsArticle.id, NewsArticle.title)
            .where(~NewsArticle.id.in_(
                sa_select(NewsVector.article_id)
            ))
            .limit(500)
        )
        missing = r.all()
        print(f"Found {len(missing)} articles without embeddings")

        count = 0
        for art_id, title in missing:
            try:
                await embed_article(str(art_id), title)
                count += 1
                if count % 50 == 0:
                    print(f"  Progress: {count}/{len(missing)}")
            except Exception as e:
                print(f"  Failed {art_id}: {e}")

        print(f"Done! Embedded {count} articles")
        await session.commit()


if __name__ == "__main__":
    asyncio.run(backfill())
