from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://gst:gst_dev_password@mysql:3306/gst_agent"
    redis_url: str = "redis://redis:6379/0"
    chroma_host: str = "chromadb"
    chroma_port: int = 8000
    jwt_secret: str = "change-me-in-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 12

    # object storage (MinIO)
    storage_bucket: str = "gst-agent-dev"
    storage_endpoint_url: str | None = None
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "gst_minio_admin"
    minio_secret_key: str = "gst_minio_dev_password"
    minio_secure: bool = False

    # Groq LLM verification pass (Phase 2 accuracy layer)
    groq_api_key: str = ""
    groq_vision_model: str = "qwen/qwen3.8-27b"  # confirmed active + vision-capable via
    # GET /v1/models on this account (Sept 2026) -- qwen3.6-27b, despite being
    # documented on Groq's own docs site, returned 404 and isn't in the live
    # model list. Revisit if this one also gets deprecated/renamed.
    llm_verification_confidence_threshold: float = 0.7

    # Duplicate detection (Phase 3). Cosine distance in ChromaDB's default
    # (all-MiniLM-L6-v2, local, free) embedding space -- 0.0 is identical,
    # larger is less similar. 0.15 is a conservative starting guess, NOT
    # tuned against real data yet -- expect to adjust once there's a real
    # set of near-duplicate vs. genuinely-different invoices to check
    # against. Exact-match duplicates (same GSTIN + invoice number + total)
    # are caught separately via a direct DB query and don't use this at all.
    duplicate_similarity_threshold: float = 0.15

    class Config:
        env_file = ".env"


settings = Settings()
