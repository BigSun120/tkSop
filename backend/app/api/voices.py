from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..providers.minimax import MiniMaxClient, MiniMaxError
from ..schemas import (
    VoiceCloneResponse,
    VoiceProfileSummary,
    VoiceSynthesizeRequest,
    VoiceSynthesizeResponse,
)
from ..services.storage import FileSizeLimitError, PathTraversalError, ProjectStorage
from ..services.settings import effective_provider_config
from ..services.voices import VoiceNotFoundError, VoiceService, VoiceServiceError
from .projects import get_project_storage


router = APIRouter(prefix="/api/voices", tags=["voices"])


def _client(storage: ProjectStorage) -> MiniMaxClient:
    config = effective_provider_config(storage, "minimax")
    if not config.get("api_key"):
        raise HTTPException(status_code=503, detail="MiniMax API key is not configured")
    return MiniMaxClient(
        config["api_key"],
        base_url=config["base_url"],
        model=config["model"],
        timeout=config["timeout_seconds"],
    )


def _summary(profile: object, default_model: str | None = None) -> VoiceProfileSummary:
    data = profile.__dict__
    profile_settings = data.get("settings", {})
    return VoiceProfileSummary(
        id=data["id"],
        created_at=data["created_at"],
        updated_at=data["updated_at"],
        name=data["name"],
        voice_id=data["voice_id"],
        project_id=data.get("project_id"),
        provider="minimax",
        model=profile_settings.get("model") or default_model,
        original_path=profile_settings.get("original_path"),
    )


@router.get("", response_model=list[VoiceProfileSummary])
def list_voices(storage: ProjectStorage = Depends(get_project_storage)) -> list[VoiceProfileSummary]:
    default_model = effective_provider_config(storage, "minimax")["model"]
    return [_summary(profile, default_model) for profile in VoiceService(storage).list_profiles()]


@router.post("/clone", response_model=VoiceCloneResponse, status_code=201)
def clone_voice(
    name: str = Form(...),
    voice_id: str = Form(...),
    file: UploadFile = File(...),
    model: str | None = Form(default=None),
    prompt_text: str | None = Form(default=None),
    storage: ProjectStorage = Depends(get_project_storage),
) -> VoiceCloneResponse:
    config = effective_provider_config(storage, "minimax")
    client = _client(storage)
    try:
        profile = VoiceService(storage).clone(
            name=name,
            voice_id=voice_id,
            filename=file.filename or "voice.wav",
            stream=file.file,
            client=client,
            model=model,
            prompt_text=prompt_text,
            default_model=config["model"],
        )
        return VoiceCloneResponse(profile=_summary(profile, config["model"]))
    except FileSizeLimitError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except (VoiceServiceError, PathTraversalError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MiniMaxError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        client.close()


@router.post("/{profile_id}/synthesize", response_model=VoiceSynthesizeResponse)
def synthesize_voice(
    profile_id: str,
    payload: VoiceSynthesizeRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> VoiceSynthesizeResponse:
    config = effective_provider_config(storage, "minimax")
    client = _client(storage)
    try:
        profile, output_path, size = VoiceService(storage).synthesize(
            profile_id,
            text=payload.text,
            project_id=payload.project_id,
            output_filename=payload.output_filename,
            model=payload.model,
            speed=payload.speed,
            pitch=payload.pitch,
            volume=payload.volume,
            client=client,
            default_model=config["model"],
        )
        return VoiceSynthesizeResponse(
            profile=_summary(profile, config["model"]),
            output_path=output_path,
            size_bytes=size,
        )
    except VoiceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (VoiceServiceError, PathTraversalError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MiniMaxError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        client.close()
