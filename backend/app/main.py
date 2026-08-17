from fastapi import FastAPI

from .api.projects import router as projects_router
from .config import settings


app = FastAPI(title=settings.app_name)
app.include_router(projects_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
