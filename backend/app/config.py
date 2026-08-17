from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TKSOP_", extra="ignore")

    workspace_root: Path = Path(__file__).resolve().parents[2]
    app_name: str = "口播视频生产工作台"
    database_path: str = "data/tksop.sqlite3"


settings = Settings()
