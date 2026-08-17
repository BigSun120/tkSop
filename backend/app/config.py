from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TKSOP_", extra="ignore")

    workspace_root: Path = Path(__file__).resolve().parents[2]
    app_name: str = "口播视频生产工作台"
    database_path: str = "data/tksop.sqlite3"
    max_import_bytes: int = 100 * 1024 * 1024
    ffprobe_timeout_seconds: float = 10.0
    minimax_api_key: str | None = None
    minimax_base_url: str = "https://api.minimaxi.com"
    minimax_model: str = "speech-2.8-hd"
    minimax_timeout_seconds: float = 120.0
    llm_api_key: str | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 120.0
    image_api_key: str | None = None
    image_base_url: str = "https://api.openai.com/v1"
    image_model: str = "gpt-image-1"
    image_timeout_seconds: float = 180.0
    stt_api_key: str | None = None
    stt_base_url: str = "https://api.openai.com/v1"
    stt_model: str = "whisper-1"
    stt_timeout_seconds: float = 180.0


settings = Settings()
