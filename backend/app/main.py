from fastapi import FastAPI

from .api.editor import router as editor_router
from .api.projects import router as projects_router
from .api.render import router as render_router
from .api.scripts import router as scripts_router
from .api.covers import router as covers_router
from .api.subtitles import router as subtitles_router
from .api.voices import router as voices_router
from .api.settings import router as settings_router
from .config import settings


app = FastAPI(title=settings.app_name)
app.include_router(projects_router)
app.include_router(editor_router)
app.include_router(render_router)
app.include_router(scripts_router)
app.include_router(covers_router)
app.include_router(subtitles_router)
app.include_router(voices_router)
app.include_router(settings_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
