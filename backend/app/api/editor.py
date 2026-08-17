import json
import os
from threading import RLock
from contextlib import contextmanager
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..media.edit_decisions import EditDecision, EditDecisionError
from ..schemas import (
    EditorDeleteRequest,
    EditorResetRequest,
    EditorResponse,
    EditorSegmentResponse,
    EditorSplitRequest,
)
from ..services.projects import ProjectNotFoundError, ProjectService
from ..services.storage import ProjectStorage
from .projects import get_project_storage


router = APIRouter(prefix="/api/projects", tags=["editor"])
EDIT_DECISIONS_FILENAME = "edit_decisions.json"
EDIT_DECISIONS_LOCK = RLock()


class EditorAssetNotFoundError(ValueError):
    pass


class EditorValidationError(ValueError):
    pass


class EditorPersistenceError(RuntimeError):
    pass


class EditorService:
    def __init__(self, storage: ProjectStorage) -> None:
        self.storage = storage
        self.projects = ProjectService(storage)

    def get(self, project_id: str, source_asset_id: str | None = None) -> EditDecision:
        asset = self._select_video_asset(project_id, source_asset_id)
        decision_path = self._decision_path(project_id, source_asset_id)
        with EDIT_DECISIONS_LOCK, self._file_lock(decision_path):
            return self._get_or_create(project_id, asset, decision_path)

    def _get_or_create(self, project_id: str, asset: Any, decision_path: Path) -> EditDecision:
        if decision_path.exists():
            decision = self._read_decision(decision_path)
            self._get_video_asset(project_id, decision.source_asset_id)
            if decision.source_asset_id != asset.id:
                raise EditorValidationError("source asset does not match the persisted editor decision")
            return decision

        legacy_path = self._decision_path(project_id)
        if legacy_path != decision_path:
            with self._file_lock(legacy_path):
                if legacy_path.exists():
                    legacy = self._read_decision(legacy_path)
                    if legacy.source_asset_id == asset.id:
                        self._write_decision(project_id, legacy, decision_path)
                        return legacy

        duration = asset.metadata.get("duration")
        if not isinstance(duration, (int, float)) or isinstance(duration, bool):
            raise EditorValidationError(
                f"Video asset has no valid duration metadata: {asset.id}"
            )
        try:
            decision = EditDecision.default(asset.id, float(duration))
        except EditDecisionError as exc:
            raise EditorValidationError(str(exc)) from exc
        self._write_decision(project_id, decision, decision_path)
        return decision

    def split(
        self, project_id: str, time: float, source_asset_id: str | None = None
    ) -> EditDecision:
        with EDIT_DECISIONS_LOCK:
            asset = self._select_video_asset(project_id, source_asset_id)
            decision_path = self._decision_path(project_id, source_asset_id)
            with self._file_lock(decision_path):
                decision = self._get_or_create(project_id, asset, decision_path)
                try:
                    decision.split_at(time)
                except EditDecisionError as exc:
                    raise EditorValidationError(str(exc)) from exc
                self._write_decision(project_id, decision, decision_path)
                return decision

    def delete(
        self,
        project_id: str,
        *,
        source_asset_id: str | None = None,
        segment_id: str | None = None,
        start: float | None = None,
        end: float | None = None,
    ) -> EditDecision:
        with EDIT_DECISIONS_LOCK:
            asset = self._select_video_asset(project_id, source_asset_id)
            decision_path = self._decision_path(project_id, source_asset_id)
            with self._file_lock(decision_path):
                decision = self._get_or_create(project_id, asset, decision_path)
                try:
                    if segment_id is not None:
                        decision.delete_segment(segment_id)
                    elif start is not None and end is not None:
                        decision.delete_range(start, end)
                    else:
                        raise EditDecisionError("provide either segment_id or both start and end")
                except EditDecisionError as exc:
                    raise EditorValidationError(str(exc)) from exc
                self._write_decision(project_id, decision, decision_path)
                return decision

    def restore(
        self, project_id: str, source_asset_id: str | None = None
    ) -> EditDecision:
        with EDIT_DECISIONS_LOCK:
            asset = self._select_video_asset(project_id, source_asset_id)
            decision_path = self._decision_path(project_id, source_asset_id)
            with self._file_lock(decision_path):
                decision = self._get_or_create(project_id, asset, decision_path)
                decision.restore_default()
                self._write_decision(project_id, decision, decision_path)
                return decision

    def _select_video_asset(self, project_id: str, source_asset_id: str | None) -> Any:
        assets = self.projects.list_assets(project_id)
        video_assets = [
            asset
            for asset in assets
            if asset.media_type.startswith("video/")
            or asset.metadata.get("kind") == "video"
        ]
        if source_asset_id is not None:
            return self._get_video_asset(project_id, source_asset_id)
        if not video_assets:
            raise EditorAssetNotFoundError(f"Video asset not found for project: {project_id}")
        if len(video_assets) > 1:
            raise EditorValidationError(
                "source_asset_id is required when project has multiple video assets"
            )
        return video_assets[0]

    def _get_video_asset(self, project_id: str, asset_id: str) -> Any:
        assets = self.projects.list_assets(project_id)
        asset = next((item for item in assets if item.id == asset_id), None)
        if asset is None or not (
            asset.media_type.startswith("video/")
            or asset.metadata.get("kind") == "video"
        ):
            raise EditorAssetNotFoundError(f"Video asset not found: {asset_id}")
        return asset

    def _decision_path(self, project_id: str, source_asset_id: str | None = None) -> Path:
        self.projects.get_project(project_id)
        project_dir = self.storage.project_dir(project_id)
        if source_asset_id is None:
            return project_dir / EDIT_DECISIONS_FILENAME
        safe_asset_id = self.storage._safe_segment(source_asset_id, "source asset id")
        return project_dir / f"edit_decisions-{safe_asset_id}.json"

    @contextmanager
    def _file_lock(self, path: Path):
        lock_path = path.with_name(f".{path.name}.lock")
        descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR)
        try:
            if os.name == "nt":
                import msvcrt
                os.write(descriptor, b"0")
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)

    @staticmethod
    def _read_decision(path: Path) -> EditDecision:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise EditDecisionError("edit decision must be an object")
            return EditDecision.from_dict(payload)
        except (OSError, json.JSONDecodeError, EditDecisionError) as exc:
            raise EditorPersistenceError("Could not read edit decisions") from exc

    def _write_decision(self, project_id: str, decision: EditDecision, path: Path | None = None) -> None:
        path = path or self._decision_path(project_id, decision.source_asset_id)
        temp_path = path.with_name(f".{path.name}.{os.urandom(8).hex()}.tmp")
        try:
            temp_path.write_text(
                json.dumps(decision.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temp_path, path)
        except OSError as exc:
            temp_path.unlink(missing_ok=True)
            raise EditorPersistenceError("Could not save edit decisions") from exc


def _response(decision: EditDecision) -> EditorResponse:
    return EditorResponse(
        source_asset_id=decision.source_asset_id,
        source_duration=decision.source_duration,
        segments=[EditorSegmentResponse(**segment.to_dict()) for segment in decision.segments],
        kept_time_ranges=decision.kept_time_ranges(),
    )


def _editor_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ProjectNotFoundError):
        project_id = str(exc.args[0]) if exc.args else "unknown"
        return HTTPException(status_code=404, detail=f"Project not found: {project_id}")
    if isinstance(exc, EditorAssetNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, EditorValidationError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, EditorPersistenceError):
        return HTTPException(status_code=500, detail=str(exc))
    return HTTPException(status_code=500, detail="Could not process edit decisions")


@router.get("/{project_id}/editor", response_model=EditorResponse)
def get_editor(
    project_id: str,
    asset_id: str | None = Query(default=None),
    storage: ProjectStorage = Depends(get_project_storage),
) -> EditorResponse:
    try:
        return _response(EditorService(storage).get(project_id, asset_id))
    except Exception as exc:
        raise _editor_error(exc) from exc


@router.post("/{project_id}/editor/split", response_model=EditorResponse)
def split_editor(
    project_id: str,
    payload: EditorSplitRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> EditorResponse:
    try:
        return _response(EditorService(storage).split(project_id, payload.time, payload.source_asset_id))
    except Exception as exc:
        raise _editor_error(exc) from exc


@router.post("/{project_id}/editor/delete", response_model=EditorResponse)
def delete_editor(
    project_id: str,
    payload: EditorDeleteRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> EditorResponse:
    if payload.segment_id is not None and (payload.start is not None or payload.end is not None):
        raise HTTPException(status_code=422, detail="provide either segment_id or a range")
    if payload.segment_id is None and (payload.start is None or payload.end is None):
        raise HTTPException(status_code=422, detail="provide either segment_id or both start and end")
    try:
        return _response(
            EditorService(storage).delete(
                project_id,
                source_asset_id=payload.source_asset_id,
                segment_id=payload.segment_id,
                start=payload.start,
                end=payload.end,
            )
        )
    except Exception as exc:
        raise _editor_error(exc) from exc


def _restore_editor(
    project_id: str,
    payload: EditorResetRequest | None = None,
    storage: ProjectStorage = Depends(get_project_storage),
) -> EditorResponse:
    try:
        source_asset_id = payload.source_asset_id if payload is not None else None
        return _response(EditorService(storage).restore(project_id, source_asset_id))
    except Exception as exc:
        raise _editor_error(exc) from exc


@router.post("/{project_id}/editor/restore", response_model=EditorResponse)
def restore_editor(
    project_id: str,
    payload: EditorResetRequest | None = None,
    storage: ProjectStorage = Depends(get_project_storage),
) -> EditorResponse:
    return _restore_editor(project_id, payload, storage)


@router.post("/{project_id}/editor/reset", response_model=EditorResponse)
def reset_editor(
    project_id: str,
    payload: EditorResetRequest | None = None,
    storage: ProjectStorage = Depends(get_project_storage),
) -> EditorResponse:
    return _restore_editor(project_id, payload, storage)
