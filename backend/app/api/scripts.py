from fastapi import APIRouter, Depends, HTTPException

from ..config import settings
from ..providers.llm import LLMError, OpenAICompatibleClient
from ..schemas import ScriptGenerateRequest, ScriptGenerateResponse, ScriptVersionResponse
from ..services.scripts import ScriptNotFoundError, ScriptService, ScriptServiceError
from ..services.storage import ProjectStorage
from .projects import get_project_storage


router = APIRouter(prefix="/api/projects/{project_id}/scripts", tags=["scripts"])


def _client() -> OpenAICompatibleClient:
    if not settings.llm_api_key:
        raise HTTPException(status_code=503, detail="LLM API key is not configured")
    return OpenAICompatibleClient(
        settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
    )


@router.get("", response_model=list[ScriptVersionResponse])
def list_scripts(project_id: str, storage: ProjectStorage = Depends(get_project_storage)) -> list[ScriptVersionResponse]:
    try:
        versions = ScriptService(storage).list_versions(project_id)
    except ScriptNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [ScriptVersionResponse.model_validate(version.__dict__) for version in versions]


@router.post("/generate", response_model=ScriptGenerateResponse)
def generate_script(
    project_id: str,
    payload: ScriptGenerateRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> ScriptGenerateResponse:
    client = _client()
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
