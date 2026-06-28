"""
Embedding Service — multi-provider vector embeddings.

Supported backends:
- siliconflow: BGE-M3 (1024d) via api.siliconflow.cn
- openai: text-embedding-3-small (1536d) via api.openai.com
- local: BGE-M3 (1024d) via sentence-transformers (requires pip install sentence-transformers)
"""

import logging
from typing import Optional
from openai import OpenAI
from backend.config import settings

logger = logging.getLogger(__name__)

BGE_M3_DIM = 1024
OPENAI_DIM = 1536


def _get_embedding_dim() -> int:
    backend = getattr(settings, 'embedding_backend', 'siliconflow')
    if backend == 'openai':
        return OPENAI_DIM
    return BGE_M3_DIM


def _get_embedding_client() -> Optional[OpenAI]:
    backend = getattr(settings, 'embedding_backend', 'siliconflow')
    if backend == 'siliconflow':
        key = getattr(settings, 'siliconflow_api_key', '') or settings.deepseek_api_key
        base = getattr(settings, 'siliconflow_base_url', 'https://api.siliconflow.cn/v1')
        if not key:
            logger.warning("No SiliconFlow API key configured")
            return None
        return OpenAI(api_key=key, base_url=base)
    elif backend == 'openai':
        key = getattr(settings, 'openai_api_key', '')
        if not key:
            logger.warning("No OpenAI API key configured")
            return None
        return OpenAI(api_key=key)
    return None


async def compute_embedding(text: str) -> list[float]:
    """Get embedding vector for text. Returns real vectors for supported backends."""
    backend = getattr(settings, 'embedding_backend', 'siliconflow')
    dim = _get_embedding_dim()

    # Try API-based backends
    if backend in ('siliconflow', 'openai'):
        client = _get_embedding_client()
        if client:
            try:
                model = 'BAAI/bge-m3' if backend == 'siliconflow' else 'text-embedding-3-small'
                resp = client.embeddings.create(model=model, input=text)
                return resp.data[0].embedding
            except Exception as e:
                logger.error(f"Embedding API failed ({backend}): {e}")

    # Try local model
    if backend == 'local':
        try:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer('BAAI/bge-m3')
            emb = model.encode(text, normalize_embeddings=True)
            return emb.tolist()
        except ImportError:
            logger.warning("sentence-transformers not installed, install: pip install sentence-transformers")
        except Exception as e:
            logger.error(f"Local embedding failed: {e}")

    logger.warning(f"All embedding backends failed, returning zero vector ({dim}d)")
    return [0.0] * dim


async def compute_embeddings_batch(texts: list[str]) -> list[list[float]]:
    """Batch compute embeddings for efficiency."""
    backend = getattr(settings, 'embedding_backend', 'siliconflow')
    dim = _get_embedding_dim()

    if backend in ('siliconflow', 'openai'):
        client = _get_embedding_client()
        if client:
            try:
                model = 'BAAI/bge-m3' if backend == 'siliconflow' else 'text-embedding-3-small'
                resp = client.embeddings.create(model=model, input=texts)
                return [r.embedding for r in resp.data]
            except Exception as e:
                logger.error(f"Batch embedding failed: {e}")

    # Fallback: compute one by one
    results = []
    for t in texts:
        results.append(await compute_embedding(t))
    return results


async def embed_article(article_id: str, text: str) -> list[float]:
    """Compute and store embedding for a single article."""
    from backend.database import async_session
    from backend.models.news import NewsVector
    from sqlalchemy import select as sa_select

    embedding = await compute_embedding(text)
    async with async_session() as session:
        # Check if already exists
        r = await session.execute(sa_select(NewsVector).where(NewsVector.article_id == article_id))
        existing = r.scalar_one_or_none()
        if existing:
            existing.embedding = embedding
        else:
            session.add(NewsVector(article_id=article_id, embedding=embedding))
        await session.flush()
        await session.commit()
    return embedding


async def search_similar_articles(
    query_embedding: list[float],
    limit: int = 5,
    exclude_ids: Optional[list[str]] = None,
) -> list[dict]:
    """Vector similarity search for news articles. Uses pgvector cosine distance."""
    from backend.database import async_session
    from backend.models.news import NewsArticle, NewsVector
    from sqlalchemy import select as sa_select, text

    async with async_session() as session:
        # pgvector cosine_distance operator: <=>
        # Build query with vector similarity
        emb_str = f"[{','.join(str(x) for x in query_embedding)}]"
        sql = text(f"""
            SELECT nv.article_id, 1 - (nv.embedding <=> '{emb_str}'::vector) AS similarity
            FROM news_vectors nv
            WHERE nv.embedding IS NOT NULL
            ORDER BY nv.embedding <=> '{emb_str}'::vector
            LIMIT :limit
        """)
        r = await session.execute(sql, {"limit": limit})
        results = r.all()

        if not results:
            return []

        article_ids = [row[0] for row in results]
        similarities = {str(row[0]): float(row[1]) for row in results}

        # Fetch article details
        ar = await session.execute(
            sa_select(NewsArticle).where(NewsArticle.id.in_(article_ids))
        )
        articles = ar.scalars().all()
        article_map = {str(a.id): a for a in articles}

        out = []
        for aid in article_ids:
            a = article_map.get(str(aid))
            if a and (not exclude_ids or str(aid) not in exclude_ids):
                out.append({
                    "id": str(a.id),
                    "title": a.title,
                    "content": a.content or a.title,
                    "source": a.source or "",
                    "published_at": str(a.published_at) if a.published_at else "",
                    "similarity": round(similarities.get(str(aid), 0), 4),
                })
        return out
