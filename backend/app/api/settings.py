from fastapi import APIRouter, Depends, HTTPException

from ..schemas import SettingsResponse, SettingsUpdate, ProviderSettingsResponse
from ..services.settings import public_provider_configs, save_provider_configs
from ..services.storage import ProjectStorage
from .projects import get_project_storage


router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsResponse)
def get_settings(storage: ProjectStorage = Depends(get_project_storage)) -> SettingsResponse:
    return SettingsResponse(
        providers=[ProviderSettingsResponse.model_validate(item) for item in public_provider_configs(storage)]
    )


@router.patch("", response_model=SettingsResponse)
def update_settings(
    payload: SettingsUpdate,
    storage: ProjectStorage = Depends(get_project_storage),
) -> SettingsResponse:
    try:
        providers = save_provider_configs(
            storage,
            {provider_id: values.model_dump(exclude_unset=True) for provider_id, values in payload.providers.items()},
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return SettingsResponse(
        providers=[ProviderSettingsResponse.model_validate(item) for item in providers]
    )
