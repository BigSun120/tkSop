from collections.abc import Iterator

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from ..schemas import (
    MediaAssetResponse,
    ProjectCreate,
    ProjectDetailResponse,
    ProjectResponse,
    ProjectUpdate,
)
from ..services.projects import (
    AssetTooLargeError,
    InvalidImportModeError,
    MediaProbeError,
    ProjectNotFoundError,
    ProjectService,
    UnsupportedAssetError,
)
from ..services.storage import PathTraversalError, ProjectStorage


router = APIRouter(prefix="/api/projects", tags=["projects"])


def get_project_storage() -> Iterator[ProjectStorage]:
    storage = ProjectStorage()
    try:
        yield storage
    finally:
        storage.close()


def get_project_service(
    storage: ProjectStorage = Depends(get_project_storage),
) -> ProjectService:
    return ProjectService(storage)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    service: ProjectService = Depends(get_project_service),
) -> ProjectResponse:
    return service.create_project(payload.name, payload.description)


@router.get("", response_model=list[ProjectResponse])
def list_projects(service: ProjectService = Depends(get_project_service)) -> list[ProjectResponse]:
    return service.list_projects()


@router.patch("/{project_id}", response_model=ProjectResponse)
@router.put("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    service: ProjectService = Depends(get_project_service),
) -> ProjectResponse:
    try:
        return service.update_project(
            project_id, name=payload.name, description=payload.description
        )
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    service: ProjectService = Depends(get_project_service),
) -> None:
    try:
        service.delete_project(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    except PathTraversalError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/{project_id}", response_model=ProjectDetailResponse)
def get_project(
    project_id: str,
    service: ProjectService = Depends(get_project_service),
) -> ProjectDetailResponse:
    try:
        project = service.get_project(project_id)
        assets = service.list_assets(project_id)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    return ProjectDetailResponse.model_validate(
        {**project.__dict__, "assets": [asset.__dict__ for asset in assets]}
    )


@router.post(
    "/{project_id}/assets",
    response_model=MediaAssetResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_asset(
    project_id: str,
    file: UploadFile | None = File(default=None),
    local_path: str | None = Form(default=None),
    import_mode: str = Form(default="copy"),
    service: ProjectService = Depends(get_project_service),
) -> MediaAssetResponse:
    if (file is None) == (local_path is None):
        raise HTTPException(
            status_code=400,
            detail="Provide exactly one of file or local_path",
        )
    try:
        if file is not None:
            filename = file.filename or ""
            asset = service.import_upload(
                project_id, filename, file.file, file.content_type, import_mode
            )
        else:
            asset = service.import_local_path(project_id, local_path or "", import_mode)
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    except UnsupportedAssetError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except InvalidImportModeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AssetTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except PathTraversalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except MediaProbeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return asset
