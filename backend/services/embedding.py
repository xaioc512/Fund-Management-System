import logging
from openai import OpenAI
from backend.config import settings

logger = logging.getLogger(__name__)

_client = None

def get_embedding_client():
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=settings.deepseek_api_key or "sk-placeholder",
            base_url=settings.deepseek_base_url,
        )
    return _client


async def compute_embedding(text: str) -> list[float]:
    """Get embedding vector for text using DeepSeek API."""
    if not settings.deepseek_api_key:
        logger.warning("DeepSeek API key not set, using zero vector")
        return [0.0] * 1536

    truncated = text[:8000] if len(text) > 8000 else text
    try:
        client = get_embedding_client()
        resp = client.embeddings.create(model="deepseek-chat", input=truncated)
        return resp.data[0].embedding
    except Exception as e:
        logger.warning(f"Embedding failed: {e}")
        return [0.0] * 1536


async def embed_article(article_id: str, text: str):
    """Compute and store embedding for an article."""
    from backend.database import async_session
    from backend.models.news import NewsVector
    embedding = await compute_embedding(text)
    async with async_session() as session:
        vector = NewsVector(article_id=article_id, embedding=embedding)
        session.add(vector)
        await session.flush()
    return embedding
