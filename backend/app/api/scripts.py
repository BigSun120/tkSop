from fastapi import APIRouter, Depends, HTTPException, status

from ..providers.llm import LLMError, OpenAICompatibleClient
from ..schemas import (
    ScriptGenerateRequest,
    ScriptGenerateResponse,
    ScriptVersionResponse,
    ScriptVersionSaveRequest,
)
from ..services.scripts import ScriptNotFoundError, ScriptService, ScriptServiceError
from ..services.storage import ProjectStorage
from ..services.settings import effective_provider_config
from .projects import get_project_storage


router = APIRouter(prefix="/api/projects/{project_id}/scripts", tags=["scripts"])


def _client(storage: ProjectStorage) -> OpenAICompatibleClient:
    config = effective_provider_config(storage, "llm")
    if not config.get("api_key"):
        raise HTTPException(status_code=503, detail="LLM API key is not configured")
    return OpenAICompatibleClient(
        config["api_key"],
        base_url=config["base_url"],
        model=config["model"],
        timeout=config["timeout_seconds"],
    )


@router.get("", response_model=list[ScriptVersionResponse])
def list_scripts(project_id: str, storage: ProjectStorage = Depends(get_project_storage)) -> list[ScriptVersionResponse]:
    try:
        versions = ScriptService(storage).list_versions(project_id)
    except ScriptNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [ScriptVersionResponse.model_validate(version.__dict__) for version in versions]


@router.post(
    "/versions",
    response_model=ScriptVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_script_version(
    project_id: str,
    payload: ScriptVersionSaveRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> ScriptVersionResponse:
    try:
        version = ScriptService(storage).save_version(project_id, payload.content)
    except ScriptNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScriptServiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ScriptVersionResponse.model_validate(version.__dict__)


@router.post("/generate", response_model=ScriptGenerateResponse)
def generate_script(
    project_id: str,
    payload: ScriptGenerateRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> ScriptGenerateResponse:
    client = _client(storage)
    try:
        conversation, version = ScriptService(storage).generate(
            project_id,
            topic=payload.topic,
            instruction=payload.instruction,
            conversation_id=payload.conversation_id,
            model=payload.model,
            client=client,
        )
        return ScriptGenerateResponse(
            conversation_id=conversation.id,
            version=ScriptVersionResponse.model_validate(version.__dict__),
        )
    except ScriptNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScriptServiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        client.close()
