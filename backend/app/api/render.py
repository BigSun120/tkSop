from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status

from ..media.ffmpeg import MediaEngineError, build_alignment_plan, probe_duration, run_render
from ..models import MediaAsset, RenderTask, TaskStatus
from ..schemas import AlignedRenderRequest, AlignedRenderResponse
from ..services.projects import ProjectNotFoundError, ProjectService
from ..services.storage import PathTraversalError, ProjectStorage
from .projects import get_project_storage


router = APIRouter(prefix="/api/projects", tags=["render"])


def _asset_path(storage: ProjectStorage, project_id: str, asset: MediaAsset) -> Path:
    if asset.import_mode == "reference":
        return storage.resolve_workspace_path(asset.storage_path)
    project_dir = storage.project_dir(project_id)
    return storage.resolve_workspace_path(project_dir / asset.storage_path)


def _asset_kind(asset: MediaAsset) -> str:
    kind = asset.metadata.get("kind")
    if isinstance(kind, str):
        return kind
    return asset.media_type.split("/", 1)[0]


def _find_asset(service: ProjectService, project_id: str, asset_id: str, expected: str) -> MediaAsset:
    asset = next((item for item in service.list_assets(project_id) if item.id == asset_id), None)
    if asset is None or _asset_kind(asset) != expected:
        raise HTTPException(status_code=422, detail=f"{expected} asset not found: {asset_id}")
    return asset


def _duration(asset: MediaAsset, path: Path) -> float:
    value = asset.metadata.get("duration")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return float(value)
    return probe_duration(path)


@router.post(
    "/{project_id}/render/aligned",
    response_model=AlignedRenderResponse,
    status_code=status.HTTP_201_CREATED,
)
def render_aligned(
    project_id: str,
    payload: AlignedRenderRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> AlignedRenderResponse:
    service = ProjectService(storage)
    try:
        service.get_project(project_id)
        video_asset = _find_asset(service, project_id, payload.video_asset_id, "video")
        audio_asset = _find_asset(service, project_id, payload.audio_asset_id, "audio")
        video_path = _asset_path(storage, project_id, video_asset)
        audio_path = _asset_path(storage, project_id, audio_asset)
        if not video_path.is_file() or not audio_path.is_file():
            raise HTTPException(status_code=422, detail="source media file is unavailable")

        project_dir = storage.project_dir(project_id)
        output_name = storage._safe_segment(payload.output_filename, "output filename")
        if Path(output_name).suffix.lower() != ".mp4":
            raise HTTPException(status_code=422, detail="output filename must use .mp4")
        output_path = storage.resolve_workspace_path(project_dir / "output" / output_name)
        if output_path == video_path or output_path == audio_path:
            raise HTTPException(status_code=422, detail="output cannot overwrite a source asset")
        if output_path.exists():
            raise HTTPException(status_code=409, detail="output file already exists")

        plan = build_alignment_plan(
            _duration(video_asset, video_path),
            _duration(audio_asset, audio_path),
            payload.tolerance,
        )
        task = storage.create_task(
            RenderTask(
                project_id=project_id,
                task_type="aligned_render",
                input_json={"video_asset_id": video_asset.id, "audio_asset_id": audio_asset.id},
            )
        )
        task.status = TaskStatus.RUNNING
        task.current_step = "rendering"
        storage.update_task(task)
        try:
            run_render(video_path, audio_path, output_path, plan)
        except Exception as exc:
            task.status = TaskStatus.FAILED
            task.error_message = str(exc) if isinstance(exc, MediaEngineError) else "Aligned render failed"
            storage.update_task(task)
            raise HTTPException(status_code=422, detail=task.error_message) from exc

        task.status = TaskStatus.SUCCEEDED
        task.progress = 100
        task.current_step = "completed"
        task.output_json = {"output_path": output_path.relative_to(storage.workspace_root).as_posix()}
        storage.update_task(task)
        return AlignedRenderResponse(
            task_id=task.id,
            status=task.status,
            output_path=task.output_json["output_path"],
            target_duration=plan.target_duration,
            strategy=plan.strategy,
        )
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}") from exc
    except PathTraversalError as exc:
        raise HTTPException(status_code=400, detail="path is not allowed") from exc
    except HTTPException:
        raise
    except (MediaEngineError, ValueError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/{project_id}/render/tasks/{task_id}",
    response_model=AlignedRenderResponse,
)
def get_render_task(
    project_id: str,
    task_id: str,
    storage: ProjectStorage = Depends(get_project_storage),
) -> AlignedRenderResponse:
    task = storage.get_task(task_id)
    if task is None or task.project_id != project_id:
        raise HTTPException(status_code=404, detail="Render task not found")
    output_path = task.output_json.get("output_path") if task.output_json else None
    return AlignedRenderResponse(
        task_id=task.id,
        status=task.status,
        output_path=output_path if isinstance(output_path, str) else None,
        error_message=task.error_message,
    )
