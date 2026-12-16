from typing import Optional, Protocol

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from backend.config import settings


class EmbeddingProvider(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def get_embedding_client(
    model: Optional[str] = None,
    api_key: Optional[str] = None,
) -> EmbeddingProvider:
    """Create a configurable Gemini embedding client, separate from chat generation."""
    resolved_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
    if not resolved_key or resolved_key == "your_gemini_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Add a valid Gemini API key (starting with 'AIza...') to .env."
        )

    resolved_model = model or settings.gemini_embedding_model
    return GoogleGenerativeAIEmbeddings(model=resolved_model, google_api_key=resolved_key)


def embed_texts(texts: list[str], embedder: Optional[EmbeddingProvider] = None) -> list[list[float]]:
    """Generate embeddings for a batch of document chunks."""
    if not texts:
        return []
    client = embedder or get_embedding_client()
    return client.embed_documents(texts)


def embed_query(query: str, embedder: Optional[EmbeddingProvider] = None) -> list[float]:
    """Generate an embedding vector for a single user search query."""
    client = embedder or get_embedding_client()
    return client.embed_query(query)
