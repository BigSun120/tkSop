import json
import mimetypes
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from ..config import settings
from ..models import MediaAsset, Project
from .storage import (
    FileSizeLimitError,
    PathTraversalError,
    ProjectStorage,
)


SUPPORTED_EXTENSIONS = {
    ".txt",
    ".md",
    ".docx",
    ".mp4",
    ".mov",
    ".mkv",
    ".mp3",
    ".wav",
    ".m4a",
    ".png",
    ".jpg",
    ".webp",
}
MEDIA_KINDS = {
    ".mp4": "video",
    ".mov": "video",
    ".mkv": "video",
    ".mp3": "audio",
    ".wav": "audio",
    ".m4a": "audio",
}
TEXT_EXTENSIONS = {".txt", ".md", ".docx"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".webp"}
IMPORT_MODES = {"copy", "reference"}


class ProjectNotFoundError(KeyError):
    pass


class UnsupportedAssetError(ValueError):
    pass


class InvalidImportModeError(ValueError):
    pass


class AssetTooLargeError(ValueError):
    pass


class MediaProbeError(RuntimeError):
    pass


def _normalize_project_name(name: str) -> str:
    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("Project name cannot be empty")
    return normalized_name


def _fraction_to_float(value: Any) -> float | None:
    if not isinstance(value, str) or not value or value in {"0/0", "N/A"}:
        return None
    try:
        numerator, denominator = value.split("/", 1)
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        return None


def _number(value: Any) -> int | float | None:
    if value is None or value in {"N/A", ""}:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return int(parsed) if parsed.is_integer() else parsed


def probe_media(path: Path, *, ffprobe_binary: str | None = None) -> dict[str, Any]:
    """Extract media metadata and normalize every probe failure for the API."""
    executable = ffprobe_binary or shutil.which("ffprobe")
    if not executable:
        raise MediaProbeError(
            "FFprobe is not installed; install FFmpeg/FFprobe to import video or audio files"
        )

    try:
        completed = subprocess.run(
            [
                executable,
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_name,width,height,r_frame_rate,avg_frame_rate,sample_rate",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=settings.ffprobe_timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError(
            f"FFprobe timed out while reading {path.name}; the file may be invalid or too large"
        ) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise MediaProbeError(f"Could not start FFprobe for {path.name}: {exc}") from exc

    if completed.returncode != 0:
        message = str(completed.stderr or "").strip() or "the file is not a readable media file"
        raise MediaProbeError(f"FFprobe could not parse {path.name}: {message}")
    try:
        payload = json.loads(completed.stdout)
    except (TypeError, json.JSONDecodeError) as exc:
        raise MediaProbeError(f"FFprobe returned invalid metadata for {path.name}") from exc
    if not isinstance(payload, dict):
        raise MediaProbeError(f"FFprobe returned an unexpected response for {path.name}")

    streams = payload.get("streams")
    if not isinstance(streams, list) or not streams or not all(
        isinstance(stream, dict) for stream in streams
    ):
        raise MediaProbeError(f"FFprobe found no valid media streams in {path.name}")
    video_stream = next((stream for stream in streams if stream.get("width") is not None), None)
    audio_stream = next((stream for stream in streams if stream.get("sample_rate") is not None), None)
    primary_stream = video_stream or audio_stream or streams[0]
    format_data = payload.get("format")
    if format_data is None:
        format_data = {}
    if not isinstance(format_data, dict):
        raise MediaProbeError(f"FFprobe returned invalid format metadata for {path.name}")

    metadata: dict[str, Any] = {}
    duration = _number(format_data.get("duration"))
    if duration is not None:
        metadata["duration"] = duration
    if video_stream is not None:
        for key in ("width", "height"):
            value = _number(video_stream.get(key))
            if value is not None:
                metadata[key] = value
        frame_rate = _fraction_to_float(
            video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
        )
        if frame_rate is not None:
            metadata["frame_rate"] = frame_rate
    codec = primary_stream.get("codec_name")
    if isinstance(codec, str) and codec:
        metadata["codec"] = codec
    if audio_stream is not None:
        sample_rate = _number(audio_stream.get("sample_rate"))
        if sample_rate is not None:
            metadata["sample_rate"] = sample_rate
    return metadata


def _project_from_row(row: Any) -> Project:
    return Project(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def _asset_from_row(row: Any) -> MediaAsset:
    return MediaAsset(
        id=row["id"],
        project_id=row["project_id"],
        filename=row["filename"],
        storage_path=row["storage_path"],
        source_path=row["source_path"],
        import_mode=row["import_mode"],
        media_type=row["media_type"],
        size_bytes=row["size_bytes"],
        metadata=json.loads(row["metadata_json"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


class ProjectService:
    def __init__(self, storage: ProjectStorage) -> None:
        self.storage = storage

    def create_project(self, name: str, description: str = "") -> Project:
        return self.storage.create(
            Project(name=_normalize_project_name(name), description=description)
        )

    def update_project(
        self, project_id: str, *, name: str | None = None, description: str | None = None
    ) -> Project:
        project = self.get_project(project_id)
        if name is not None:
            project.name = _normalize_project_name(name)
        if description is not None:
            project.description = description
        return self.storage.update(project)

    def delete_project(self, project_id: str) -> None:
        self.get_project(project_id)
        self.storage.delete_project(project_id)

    def list_projects(self) -> list[Project]:
        rows = self.storage.connection.execute(
            "SELECT * FROM projects ORDER BY created_at DESC"
        ).fetchall()
        return [_project_from_row(row) for row in rows]

    def get_project(self, project_id: str) -> Project:
        project = self.storage.get_project(project_id)
        if project is None:
            raise ProjectNotFoundError(project_id)
        return project

    def list_assets(self, project_id: str) -> list[MediaAsset]:
        self.get_project(project_id)
        rows = self.storage.connection.execute(
            "SELECT * FROM media_assets WHERE project_id = ? ORDER BY created_at ASC",
            (project_id,),
        ).fetchall()
        return [_asset_from_row(row) for row in rows]

    def import_upload(
        self,
        project_id: str,
        filename: str,
        stream: BinaryIO,
        media_type: str | None = None,
        import_mode: str = "copy",
    ) -> MediaAsset:
        self.get_project(project_id)
        if import_mode != "copy":
            raise InvalidImportModeError("Uploaded files only support import_mode=copy")
        return self._import_stream(project_id, filename, stream, media_type, None, "copy")

    def import_local_path(
        self, project_id: str, local_path: str, import_mode: str = "copy"
    ) -> MediaAsset:
        self.get_project(project_id)
        self._validate_import_mode(import_mode)
        requested_path = Path(local_path).expanduser()
        if not requested_path.is_absolute():
            requested_path = self.storage.workspace_root / requested_path
        source = self.storage.resolve_workspace_path(requested_path)
        if not source.is_file():
            raise ValueError(f"local_path is not a file: {local_path}")
        if import_mode == "reference":
            return self._import_existing_path(project_id, source, media_type=None)
        with source.open("rb") as stream:
            return self._import_stream(
                project_id,
                source.name,
                stream,
                mimetypes.guess_type(source.name)[0],
                source,
                "copy",
            )

    def _import_existing_path(
        self, project_id: str, source: Path, media_type: str | None
    ) -> MediaAsset:
        extension = self._validate_extension(source.name)
        metadata = self._base_metadata(extension)
        if extension in MEDIA_KINDS:
            metadata.update(probe_media(source))
        source_string = str(source)
        return self.storage.create(
            MediaAsset(
                project_id=project_id,
                filename=source.name,
                storage_path=source_string,
                source_path=source_string,
                import_mode="reference",
                media_type=media_type or mimetypes.guess_type(source.name)[0] or "application/octet-stream",
                size_bytes=source.stat().st_size,
                metadata=metadata,
            )
        )

    def _import_stream(
        self,
        project_id: str,
        filename: str,
        stream: BinaryIO,
        media_type: str | None,
        source_path: Path | None,
        import_mode: str,
    ) -> MediaAsset:
        extension = self._validate_extension(filename)
        path: Path | None = None
        try:
            path, size = self.storage.save_source_stream(
                project_id, filename, stream, settings.max_import_bytes
            )
            metadata = self._base_metadata(extension)
            if extension in MEDIA_KINDS:
                metadata.update(probe_media(path))
            project_dir = self.storage.project_dir(project_id)
            return self.storage.create(
                MediaAsset(
                    project_id=project_id,
                    filename=path.name,
                    storage_path=path.relative_to(project_dir).as_posix(),
                    source_path=str(source_path) if source_path else None,
                    import_mode=import_mode,
                    media_type=media_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                    size_bytes=size,
                    metadata=metadata,
                )
            )
        except FileSizeLimitError as exc:
            raise AssetTooLargeError(str(exc)) from exc
        except Exception:
            if path is not None:
                path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _validate_import_mode(import_mode: str) -> None:
        if import_mode not in IMPORT_MODES:
            raise InvalidImportModeError(
                f"Unsupported import_mode {import_mode!r}; use copy or reference"
            )

    @staticmethod
    def _validate_extension(filename: str) -> str:
        extension = Path(filename).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise UnsupportedAssetError(
                f"Unsupported asset extension {extension or '<none>'}; supported: {supported}"
            )
        return extension

    @staticmethod
    def _base_metadata(extension: str) -> dict[str, Any]:
        if extension in TEXT_EXTENSIONS:
            return {"kind": "text"}
        if extension in IMAGE_EXTENSIONS:
            return {"kind": "image"}
        return {"kind": MEDIA_KINDS[extension]}
