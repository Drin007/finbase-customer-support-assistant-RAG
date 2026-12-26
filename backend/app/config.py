from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "FinBase RAG Studio"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"

    DATA_DIR: str = str(BASE_DIR / "data")
    UPLOAD_DIR: str = str(BASE_DIR / "data" / "uploads")
    SAMPLE_DIR: str = str(BASE_DIR / "data" / "samples")
    VECTOR_DB_PATH: str = str(BASE_DIR / "vector_store")
    SQLITE_DB_PATH: str = str(BASE_DIR / "data" / "finbase_rag.db")
    AKM_STORE_PATH: str = str(BASE_DIR / "data" / "akm_secrets.json")

    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DEVICE: str = "cpu"
    CHUNK_SIZE: int = 850
    CHUNK_OVERLAP: int = 120
    RETRIEVAL_TOP_K: int = 5
    DENSE_WEIGHT: float = 0.6
    BM25_WEIGHT: float = 0.4
    RELEVANCE_THRESHOLD: float = 0.58

    GEMINI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    DEFAULT_LLM_PROVIDER: str = ""
    DEFAULT_LLM_MODEL: str = ""

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    def ensure_directories(self) -> None:
        for d in [self.DATA_DIR, self.UPLOAD_DIR, self.SAMPLE_DIR, self.VECTOR_DB_PATH]:
            Path(d).mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
