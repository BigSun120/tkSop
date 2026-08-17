from fastapi import APIRouter, Depends, HTTPException

from ..providers.image import ImageEditClient, ImageGenerationError
from ..schemas import CoverGenerateRequest, CoverGenerateResponse
from ..services.covers import CoverService, CoverServiceError
from ..services.storage import ProjectStorage
from ..services.settings import effective_provider_config
from .projects import get_project_storage


router = APIRouter(prefix="/api/projects/{project_id}/covers", tags=["covers"])


def _client(storage: ProjectStorage) -> ImageEditClient:
    config = effective_provider_config(storage, "image")
    if not config.get("api_key"):
        raise HTTPException(status_code=503, detail="image API key is not configured")
    return ImageEditClient(config["api_key"], base_url=config["base_url"], model=config["model"], timeout=config["timeout_seconds"])


@router.post("/generate", response_model=CoverGenerateResponse)
def generate_cover(project_id: str, payload: CoverGenerateRequest, storage: ProjectStorage = Depends(get_project_storage)) -> CoverGenerateResponse:
    client = _client(storage)
    try:
        version, reference_path = CoverService(storage).generate(project_id, payload.video_asset_id, payload.prompt, client, payload.model)
        return CoverGenerateResponse(version=version, reference_path=reference_path)
    except CoverServiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ImageGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        client.close()
