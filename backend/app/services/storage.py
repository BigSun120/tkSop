import json
import os
import sqlite3
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO, TypeVar

from ..config import settings
from ..db import init_db
from ..models import (
    Conversation,
    CoverVersion,
    Entity,
    MediaAsset,
    Project,
    Provider,
    RenderTask,
    ScriptVersion,
    TaskStatus,
    VoiceProfile,
    utc_now,
)


class PathTraversalError(ValueError):
    """Raised when a requested path would leave the configured workspace."""


class FileSizeLimitError(ValueError):
    """Raised when a streamed file exceeds the configured import limit."""


ModelT = TypeVar("ModelT", bound=Entity)


def _is_link_or_junction(path: Path) -> bool:
    if path.is_symlink() or os.path.islink(path):
        return True
    try:
        attributes = os.lstat(path).st_file_attributes
    except (AttributeError, OSError):
        return False
    # FILE_ATTRIBUTE_REPARSE_POINT covers Windows junctions on Python 3.11,
    # where Path.is_junction() is not available yet.
    return bool(attributes & 0x400)

_MODEL_TABLE: dict[type[Entity], str] = {
    Project: "projects",
    MediaAsset: "media_assets",
    Provider: "providers",
    VoiceProfile: "voice_profiles",
    Conversation: "conversations",
    ScriptVersion: "script_versions",
    CoverVersion: "cover_versions",
    RenderTask: "render_tasks",
}
_PROJECT_SUBDIRECTORIES = ("source", "audio", "cover", "subtitle", "output", "logs")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    )


class ProjectStorage:
    """Persist project entities in SQLite and expose safe workspace paths."""

    def __init__(
        self,
        workspace_root: str | Path | None = None,
        database_path: str | Path | None = None,
        connection: sqlite3.Connection | None = None,
    ) -> None:
        self.workspace_root = Path(
            settings.workspace_root if workspace_root is None else workspace_root
        ).expanduser().resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self._owns_connection = connection is None

        if connection is not None and database_path is None:
            configured_database = self._external_connection_database_path(connection)
        elif database_path is None:
            configured_database = settings.database_path
        else:
            configured_database = database_path
        self.database_path = self._resolve_database_path(configured_database)

        if connection is not None:
            self.connection = connection
            self.connection.row_factory = sqlite3.Row
        else:
            if str(self.database_path) != ":memory:":
                self.database_path.parent.mkdir(parents=True, exist_ok=True)
            self.connection = sqlite3.connect(
                str(self.database_path), check_same_thread=False
            )
            self.connection.row_factory = sqlite3.Row
        init_db(self.connection)

    def close(self) -> None:
        if self._owns_connection:
            self.connection.close()

    def __enter__(self) -> "ProjectStorage":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _within_workspace(self, path: Path) -> Path:
        candidate = path if path.is_absolute() else self.workspace_root / path
        lexical_candidate = Path(os.path.abspath(candidate))
        try:
            relative_candidate = lexical_candidate.relative_to(self.workspace_root)
        except ValueError:
            relative_candidate = None
        if relative_candidate is not None:
            current = self.workspace_root
            for part in relative_candidate.parts:
                current /= part
                if current.exists() and _is_link_or_junction(current):
                    raise PathTraversalError(
                        f"symlink or junction is not allowed in workspace paths: {current}"
                    )
        resolved = path.resolve()
        try:
            resolved.relative_to(self.workspace_root)
        except ValueError as exc:
            raise PathTraversalError(f"path leaves workspace: {path}") from exc
        return resolved

    def resolve_workspace_path(self, path: str | Path) -> Path:
        """Resolve an existing or prospective path while enforcing workspace bounds."""
        return self._within_workspace(Path(path).expanduser())

    def _resolve_database_path(self, database_path: str | Path) -> Path:
        if str(database_path) == ":memory:":
            return Path(":memory:")
        configured_path = Path(database_path).expanduser()
        candidate = (
            configured_path
            if configured_path.is_absolute()
            else self.workspace_root / configured_path
        )
        return self._within_workspace(candidate)

    def _external_connection_database_path(
        self, connection: sqlite3.Connection
    ) -> Path:
        main_database = next(
            (
                row[2]
                for row in connection.execute("PRAGMA database_list")
                if row[1] == "main"
            ),
            "",
        )
        if not main_database:
            return Path(":memory:")
        return self._within_workspace(Path(main_database))

    @staticmethod
    def _safe_segment(value: str, label: str) -> str:
        if (
            not value
            or value in {".", ".."}
            or "\x00" in value
            or Path(value).is_absolute()
            or Path(value).name != value
            or "/" in value
            or "\\" in value
        ):
            raise PathTraversalError(f"unsafe {label}: {value!r}")
        return value

    def project_dir(self, project_id: str) -> Path:
        safe_id = self._safe_segment(str(project_id), "project id")
        projects_dir = self._within_workspace(self.workspace_root / "projects")
        projects_dir.mkdir(parents=True, exist_ok=True)
        project_dir = self._within_workspace(projects_dir / safe_id)
        project_dir.mkdir(parents=True, exist_ok=True)
        for name in _PROJECT_SUBDIRECTORIES:
            self._within_workspace(project_dir / name).mkdir(exist_ok=True)
        return project_dir

    def _asset_path(self, project_id: str, directory: str, filename: str) -> Path:
        safe_filename = self._safe_segment(str(filename), "filename")
        base = self.project_dir(project_id) / directory
        return self._within_workspace(base / safe_filename)

    @staticmethod
    def _unique_path(path: Path) -> Path:
        if not path.exists():
            return path
        stem, suffix = path.stem, path.suffix
        index = 1
        while True:
            candidate = path.with_name(f"{stem}-{index}{suffix}")
            if not candidate.exists():
                return candidate
            index += 1

    def source_file_path(self, project_id: str, filename: str) -> Path:
        return self._unique_path(self._asset_path(project_id, "source", filename))

    def save_source_file(self, project_id: str, filename: str, content: bytes) -> Path:
        """Write a source file using exclusive creation so existing files survive races."""
        path = self.source_file_path(project_id, filename)
        while True:
            try:
                with path.open("xb") as file:
                    file.write(content)
                return path
            except FileExistsError:
                path = self._unique_path(path)

    def save_source_stream(
        self,
        project_id: str,
        filename: str,
        stream: BinaryIO,
        max_bytes: int,
    ) -> tuple[Path, int]:
        """Stream a source file to disk while enforcing a single-file limit."""
        path = self.source_file_path(project_id, filename)
        while True:
            try:
                size = 0
                with path.open("xb") as target:
                    while chunk := stream.read(1024 * 1024):
                        size += len(chunk)
                        if size > max_bytes:
                            raise FileSizeLimitError(
                                f"Asset exceeds the maximum allowed size of {max_bytes} bytes"
                            )
                        target.write(chunk)
                return path, size
            except FileExistsError:
                path = self._unique_path(path)
            except Exception:
                path.unlink(missing_ok=True)
                raise

    def create(self, entity: ModelT) -> ModelT:
        table = self._table_for(entity)
        if isinstance(entity, Project):
            self.project_dir(entity.id)
        columns, values = self._columns_and_values(entity)
        placeholders = ", ".join("?" for _ in columns)
        self.connection.execute(
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
            values,
        )
        self.connection.commit()
        return entity

    def insert(self, entity: ModelT) -> ModelT:
        return self.create(entity)

    def update(self, entity: ModelT) -> ModelT:
        table = self._table_for(entity)
        entity.updated_at = utc_now()
        columns, values = self._columns_and_values(entity)
        assignments = ", ".join(f"{column} = ?" for column in columns if column != "id")
        update_values = [
            value for column, value in zip(columns, values) if column != "id"
        ]
        update_values.append(entity.id)
        cursor = self.connection.execute(
            f"UPDATE {table} SET {assignments} WHERE id = ?", update_values
        )
        if cursor.rowcount != 1:
            raise KeyError(f"entity not found: {entity.id}")
        self.connection.commit()
        return entity

    def get(self, model: type[ModelT], entity_id: str) -> ModelT | None:
        table = _MODEL_TABLE.get(model)
        if table is None:
            raise TypeError(f"unsupported entity type: {model.__name__}")
        row = self.connection.execute(
            f"SELECT * FROM {table} WHERE id = ?", (entity_id,)
        ).fetchone()
        return None if row is None else model(**self._row_to_data(model, row))

    def create_project(self, project: Project) -> Project:
        return self.create(project)

    def get_project(self, project_id: str) -> Project | None:
        return self.get(Project, project_id)

    def delete_project(self, project_id: str) -> None:
        """Delete one project and only its own validated project directory."""
        project = self.get_project(project_id)
        if project is None:
            raise KeyError(f"entity not found: {project_id}")

        projects_dir = self._within_workspace(self.workspace_root / "projects")
        project_dir = self._within_workspace(projects_dir / self._safe_segment(project_id, "project id"))
        if project_dir.parent != projects_dir or project_dir.name != project_id:
            raise PathTraversalError("project directory is outside the projects root")
        try:
            self.connection.execute("BEGIN")
            for table in (
                "media_assets",
                "voice_profiles",
                "conversations",
                "script_versions",
                "cover_versions",
                "render_tasks",
            ):
                self.connection.execute(f"DELETE FROM {table} WHERE project_id = ?", (project_id,))
            self.connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

        if project_dir.exists():
            if not project_dir.is_dir():
                raise PathTraversalError("project directory is not a directory")
            shutil.rmtree(project_dir)

    def create_task(self, task: RenderTask) -> RenderTask:
        return self.create(task)

    def get_task(self, task_id: str) -> RenderTask | None:
        return self.get(RenderTask, task_id)

    def update_task(self, task: RenderTask) -> RenderTask:
        return self.update(task)

    @staticmethod
    def _table_for(entity: Entity) -> str:
        table = _MODEL_TABLE.get(type(entity))
        if table is None:
            raise TypeError(f"unsupported entity type: {type(entity).__name__}")
        return table

    @staticmethod
    def _columns_and_values(entity: Entity) -> tuple[list[str], list[Any]]:
        timestamps = [entity.created_at.isoformat(), entity.updated_at.isoformat()]
        if isinstance(entity, Project):
            return ["id", "name", "description", "created_at", "updated_at"], [
                entity.id,
                entity.name,
                entity.description,
                *timestamps,
            ]
        if isinstance(entity, MediaAsset):
            return [
                "id",
                "project_id",
                "filename",
                "storage_path",
                "source_path",
                "import_mode",
                "media_type",
                "size_bytes",
                "metadata_json",
                "created_at",
                "updated_at",
            ], [
                entity.id,
                entity.project_id,
                entity.filename,
                entity.storage_path,
                entity.source_path,
                entity.import_mode,
                entity.media_type,
                entity.size_bytes,
                _json(entity.metadata),
                *timestamps,
            ]
        if isinstance(entity, Provider):
            return ["id", "name", "provider_type", "config_json", "created_at", "updated_at"], [
                entity.id,
                entity.name,
                entity.provider_type,
                _json(entity.config),
                *timestamps,
            ]
        if isinstance(entity, VoiceProfile):
            return [
                "id",
                "project_id",
                "provider_id",
                "name",
                "voice_id",
                "settings_json",
                "created_at",
                "updated_at",
            ], [
                entity.id,
                entity.project_id,
                entity.provider_id,
                entity.name,
                entity.voice_id,
                _json(entity.settings),
                *timestamps,
            ]
        if isinstance(entity, Conversation):
            return ["id", "project_id", "title", "messages_json", "created_at", "updated_at"], [
                entity.id,
                entity.project_id,
                entity.title,
                _json(entity.messages),
                *timestamps,
            ]
        if isinstance(entity, ScriptVersion):
            return ["id", "project_id", "version", "content", "created_at", "updated_at"], [
                entity.id,
                entity.project_id,
                entity.version,
                entity.content,
                *timestamps,
            ]
        if isinstance(entity, CoverVersion):
            return [
                "id",
                "project_id",
                "version",
                "image_path",
                "prompt",
                "created_at",
                "updated_at",
            ], [
                entity.id,
                entity.project_id,
                entity.version,
                entity.image_path,
                entity.prompt,
                *timestamps,
            ]
        if isinstance(entity, RenderTask):
            return [
                "id",
                "project_id",
                "task_type",
                "status",
                "progress",
                "current_step",
                "error_message",
                "input_json",
                "output_json",
                "created_at",
                "updated_at",
            ], [
                entity.id,
                entity.project_id,
                entity.task_type,
                entity.status.value,
                entity.progress,
                entity.current_step,
                entity.error_message,
                _json(entity.input_json),
                _json(entity.output_json),
                *timestamps,
            ]
        raise TypeError(f"unsupported entity type: {type(entity).__name__}")

    @staticmethod
    def _row_to_data(model: type[Entity], row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["created_at"] = datetime.fromisoformat(data["created_at"])
        data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        json_columns: dict[type[Entity], tuple[tuple[str, str], ...]] = {
            MediaAsset: (("metadata_json", "metadata"),),
            Provider: (("config_json", "config"),),
            VoiceProfile: (("settings_json", "settings"),),
            Conversation: (("messages_json", "messages"),),
            RenderTask: (("input_json", "input_json"), ("output_json", "output_json")),
        }
        for source, target in json_columns.get(model, ()):
            data[target] = json.loads(data.pop(source))
        if model is RenderTask:
            data["status"] = TaskStatus(data["status"])
        return data


Storage = ProjectStorage
