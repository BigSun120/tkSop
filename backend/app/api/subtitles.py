from fastapi import APIRouter, Depends, HTTPException

from ..providers.stt import SpeechRecognitionError, TranscriptionClient
from ..schemas import SubtitleGenerateRequest, SubtitleGenerateResponse
from ..services.storage import ProjectStorage
from ..services.subtitles import SubtitleService, SubtitleServiceError
from ..services.settings import effective_provider_config
from .projects import get_project_storage


router = APIRouter(prefix="/api/projects/{project_id}/subtitles", tags=["subtitles"])


def _client(storage: ProjectStorage) -> TranscriptionClient:
    config = effective_provider_config(storage, "stt")
    if not config.get("api_key"):
        raise HTTPException(status_code=503, detail="speech recognition API key is not configured")
    return TranscriptionClient(config["api_key"], base_url=config["base_url"], model=config["model"], timeout=config["timeout_seconds"])


@router.post("/transcribe", response_model=SubtitleGenerateResponse)
def transcribe_subtitles(project_id: str, payload: SubtitleGenerateRequest, storage: ProjectStorage = Depends(get_project_storage)) -> SubtitleGenerateResponse:
    client = _client(storage)
    try:
        path = SubtitleService(storage).transcribe(project_id, payload.audio_asset_id, client, payload.highlight_words, payload.model)
        return SubtitleGenerateResponse(subtitle_path=path, style="white-background-black-text")
    except SubtitleServiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SpeechRecognitionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        client.close()
