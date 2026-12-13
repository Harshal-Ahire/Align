"""Runtime settings, read from the environment on every call so tests can override them."""
import os
from types import SimpleNamespace


def _bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    return default if v is None else v.strip().lower() in {"1", "true", "yes", "on"}


def settings() -> SimpleNamespace:
    e = os.getenv
    return SimpleNamespace(
        env=e("APP_ENV", "dev"),
        database_url=e("DATABASE_URL", "sqlite:///./align.db"),
        checkpoint_path=e("CHECKPOINT_PATH", "./align_checkpoints.db"),
        frontend_url=e("FRONTEND_URL", "http://localhost:5173"),
        cors_origins=[o.strip() for o in e("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()],
        # LLM chain: primary -> fallback -> last resort
        llm_providers=[p.strip() for p in e("LLM_PROVIDERS", "gemini,groq,ollama").split(",") if p.strip()],
        gemini_api_key=e("GEMINI_API_KEY", ""),
        gemini_model=e("GEMINI_MODEL", "gemini-2.5-flash"),
        groq_api_key=e("GROQ_API_KEY", ""),
        groq_model=e("GROQ_MODEL", "llama-3.3-70b-versatile"),
        ollama_url=e("OLLAMA_URL", ""),
        ollama_model=e("OLLAMA_MODEL", "qwen2.5:7b-instruct"),
        embedding_model=e("EMBEDDING_MODEL", "gemini-embedding-001"),
        llm_timeout=float(e("LLM_TIMEOUT", "45")),
        llm_retries=int(e("LLM_RETRIES", "3")),
        # agent loop limits
        max_repair_iterations=int(e("MAX_REPAIR_ITERATIONS", "3")),
        recursion_limit=int(e("GRAPH_RECURSION_LIMIT", "40")),
        flag_threshold=float(e("FLAG_THRESHOLD", "0.75")),
        ground_threshold=float(e("GROUND_THRESHOLD", "0.85")),
        max_transcript_chars=int(e("MAX_TRANSCRIPT_CHARS", "200000")),
        chunk_chars=int(e("CHUNK_CHARS", "6000")),
        # auth
        auth_disabled=_bool("AUTH_DISABLED", e("APP_ENV", "dev") == "dev" and not e("SUPABASE_JWT_SECRET") and not e("SUPABASE_URL")),
        supabase_url=e("SUPABASE_URL", ""),
        supabase_jwt_secret=e("SUPABASE_JWT_SECRET", ""),
        encryption_key=e("ENCRYPTION_KEY", ""),
        # integrations
        google_client_id=e("GOOGLE_CLIENT_ID", ""),
        google_client_secret=e("GOOGLE_CLIENT_SECRET", ""),
        google_redirect_uri=e("GOOGLE_REDIRECT_URI", "http://localhost:8000/integrations/google/callback"),
        # observability
        langfuse_public_key=e("LANGFUSE_PUBLIC_KEY", ""),
        langfuse_secret_key=e("LANGFUSE_SECRET_KEY", ""),
        langfuse_host=e("LANGFUSE_HOST", "https://cloud.langfuse.com"),
        digest_secret=e("DIGEST_SECRET", ""),
        evals_dir=e("EVALS_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "evals")),
    )
