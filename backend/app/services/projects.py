import json
import mimetypes
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from ..models import MediaAsset, Project
from .storage import PathTraversalError, ProjectStorage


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


class ProjectNotFoundError(KeyError):
    pass


class UnsupportedAssetError(ValueError):
    pass


class MediaProbeError(RuntimeError):
    pass


def _fraction_to_float(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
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
    """Extract media metadata without performing any rendering or transcoding."""
    executable = ffprobe_binary or shutil.which("ffprobe")
    if not executable:
        raise MediaProbeError(
            "FFprobe is not installed; install FFmpeg/FFprobe to import video or audio files"
        )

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
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or "the file is not a readable media file"
        raise MediaProbeError(f"FFprobe could not parse {path.name}: {message}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise MediaProbeError(f"FFprobe returned invalid metadata for {path.name}") from exc

    streams = payload.get("streams") or []
    if not streams:
        raise MediaProbeError(f"FFprobe found no media streams in {path.name}")
    video_stream = next((stream for stream in streams if stream.get("width") is not None), None)
    audio_stream = next((stream for stream in streams if stream.get("sample_rate") is not None), None)
    primary_stream = video_stream or audio_stream or streams[0]
    format_data = payload.get("format") or {}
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
    if codec:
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
        return self.storage.create(Project(name=name, description=description))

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
        content: bytes,
        media_type: str | None = None,
    ) -> MediaAsset:
        self.get_project(project_id)
        return self._import_bytes(project_id, filename, content, media_type)

    def import_local_path(self, project_id: str, local_path: str) -> MediaAsset:
        self.get_project(project_id)
        source = self.storage.resolve_workspace_path(local_path)
        if not source.is_file():
            raise ValueError(f"local_path is not a file: {local_path}")
        return self._import_bytes(
            project_id,
            source.name,
            source.read_bytes(),
            mimetypes.guess_type(source.name)[0],
        )

    def _import_bytes(
        self,
        project_id: str,
        filename: str,
        content: bytes,
        media_type: str | None,
    ) -> MediaAsset:
        extension = Path(filename).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise UnsupportedAssetError(
                f"Unsupported asset extension {extension or '<none>'}; supported: {supported}"
            )
        kind = MEDIA_KINDS.get(extension)
        metadata: dict[str, Any]
        if extension in TEXT_EXTENSIONS:
            metadata = {"kind": "text"}
        elif extension in IMAGE_EXTENSIONS:
            metadata = {"kind": "image"}
        else:
            metadata = {"kind": kind}

        self.storage.source_file_path(project_id, filename)
        path = self.storage.save_source_file(project_id, filename, content)
        try:
            if kind is not None:
                metadata.update(probe_media(path))
        except Exception:
            path.unlink(missing_ok=True)
            raise

        asset = MediaAsset(
            project_id=project_id,
            filename=path.name,
            storage_path=path.relative_to(self.storage.project_dir(project_id)).as_posix(),
            media_type=media_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream",
            size_bytes=len(content),
            metadata=metadata,
        )
        return self.storage.create(asset)
