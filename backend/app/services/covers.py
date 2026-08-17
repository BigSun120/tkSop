from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config import settings
from ..models import CoverVersion, MediaAsset
from ..providers.image import ImageEditClient
from .storage import ProjectStorage


class CoverServiceError(ValueError):
    pass


def _cover_from_row(row: Any) -> CoverVersion:
    return CoverVersion(
        id=row["id"],
        project_id=row["project_id"],
        version=row["version"],
        image_path=row["image_path"],
        prompt=row["prompt"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


class CoverService:
    def __init__(self, storage: ProjectStorage) -> None:
        self.storage = storage

    def _video_path(self, project_id: str, asset_id: str) -> Path:
        asset = self.storage.get(MediaAsset, asset_id)
        if asset is None or asset.project_id != project_id:
            raise CoverServiceError("video asset not found")
        if asset.metadata.get("kind") != "video" and not asset.media_type.startswith("video/"):
            raise CoverServiceError("selected asset is not a video")
        path = Path(asset.storage_path)
        if asset.import_mode == "copy":
            path = self.storage.project_dir(project_id) / path
        path = self.storage.resolve_workspace_path(path)
        if not path.is_file():
            raise CoverServiceError("video source file is not available")
        return path

    def generate(
        self,
        project_id: str,
        asset_id: str,
        prompt: str,
        client: ImageEditClient,
        model: str | None = None,
    ) -> tuple[CoverVersion, str]:
        if self.storage.get_project(project_id) is None:
            raise CoverServiceError("project not found")
        if not prompt.strip():
            raise CoverServiceError("cover prompt cannot be empty")
        video = self._video_path(project_id, asset_id)
        project_dir = self.storage.project_dir(project_id)
        reference = self.storage.resolve_workspace_path(project_dir / "cover" / "reference.png")
        try:
            completed = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video),
                    "-frames:v", "1", "-f", "image2", str(reference),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=settings.ffprobe_timeout_seconds * 6,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CoverServiceError("could not extract the video first frame") from exc
        if completed.returncode != 0 or not reference.is_file():
            raise CoverServiceError("could not extract the video first frame")
        with reference.open("rb") as source:
            image = client.edit(source, reference.name, prompt, model=model)
        output = self.storage.resolve_workspace_path(project_dir / "cover" / "cover.png")
        index = 1
        while output.exists():
            output = self.storage.resolve_workspace_path(project_dir / "cover" / f"cover-{index}.png")
            index += 1
        with output.open("xb") as target:
            target.write(image)
        row = self.storage.connection.execute(
            "SELECT COALESCE(MAX(version), 0) FROM cover_versions WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        version = self.storage.create(
            CoverVersion(
                project_id=project_id,
                version=int(row[0]) + 1,
                image_path=output.relative_to(project_dir).as_posix(),
                prompt=prompt.strip(),
            )
        )
        return version, reference.relative_to(project_dir).as_posix()
