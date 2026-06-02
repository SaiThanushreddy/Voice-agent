from pathlib import Path
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    project_root: Path = Path(__file__).resolve().parent.parent
    data_dir: Path = project_root / "data"
    structured_dir: Path = data_dir / "structured"
    unstructured_dir: Path = data_dir / "unstructured"
    chroma_dir: Path = data_dir / "chroma_db"
    audit_dir: Path = project_root / "audit_logs"
    sales_db_path: Path = structured_dir / "sales.db"
    medicines_csv_path: Path = unstructured_dir / "medicines.csv"

    db_engine: str = "sqlite"
    database_url: str = ""

    openai_api_key: str = ""
    deepgram_api_key: str = ""
    elevenlabs_api_key: str = ""

    openai_model: str = "gpt-4o"
    answer_model: str = "gpt-4.1-mini"
    routing_model: str = "gpt-4.1-nano"
    sql_model: str = "gpt-4.1-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    deepgram_model: str = "nova-3-medical"
    elevenlabs_model: str = "eleven_turbo_v2_5"
    elevenlabs_voice_id: str = "Xb7hH8MSUJpSbSDYk0k2"

    rag_top_k: int = 3
    rag_confidence_threshold: float = 0.3
    chroma_collection_name: str = "pharma_drugs"

    max_conversation_turns: int = 5

    max_sql_retries: int = 3
    max_sql_rows: int = 50

    enable_guardrails: bool = True

    tts_output_format: str = "pcm_44100"
    tts_streaming_latency: int = 4

    host: str = "0.0.0.0"
    port: int = 8000

    livekit_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""

    model_config = {
        "env_file": str(Path(__file__).resolve().parent.parent / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

settings.audit_dir.mkdir(parents=True, exist_ok=True)
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.structured_dir.mkdir(parents=True, exist_ok=True)
settings.unstructured_dir.mkdir(parents=True, exist_ok=True)
settings.chroma_dir.mkdir(parents=True, exist_ok=True)
