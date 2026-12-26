import threading
from typing import List

from langchain_huggingface import HuggingFaceEmbeddings

from app.config import settings


_LOCK = threading.Lock()
_EMBEDDINGS_INSTANCE = None


def get_embeddings() -> HuggingFaceEmbeddings:
    """Return singleton normalized LangChain HuggingFaceEmbeddings instance."""
    global _EMBEDDINGS_INSTANCE
    if _EMBEDDINGS_INSTANCE is None:
        with _LOCK:
            if _EMBEDDINGS_INSTANCE is None:
                _EMBEDDINGS_INSTANCE = HuggingFaceEmbeddings(
                    model_name=settings.EMBEDDING_MODEL,
                    model_kwargs={"device": settings.EMBEDDING_DEVICE},
                    encode_kwargs={"normalize_embeddings": True},
                )
    return _EMBEDDINGS_INSTANCE


def embed_texts(texts: List[str]) -> List[List[float]]:
    emb = get_embeddings()
    return emb.embed_documents(texts)


def embed_query(text: str) -> List[float]:
    emb = get_embeddings()
    return emb.embed_query(text)
