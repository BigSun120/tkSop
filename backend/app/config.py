from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "口播视频生产工作台"
    database_path: str = "data/tksop.sqlite3"


settings = Settings()
