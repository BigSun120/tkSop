from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from ..config import settings
from ..models import VoiceProfile
from ..providers.minimax import MiniMaxClient
from .storage import FileSizeLimitError, PathTraversalError, ProjectStorage


VOICE_EXTENSIONS = {".mp3", ".m4a", ".wav"}
VOICE_MAX_BYTES = 20 * 1024 * 1024
VOICE_ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{7,255}$")


class VoiceServiceError(ValueError):
    pass


class VoiceNotFoundError(VoiceServiceError):
    pass


def validate_voice_id(value: str) -> str:
    voice_id = value.strip()
    if not VOICE_ID_PATTERN.fullmatch(voice_id) or voice_id.endswith(("-", "_")):
        raise VoiceServiceError(
            "voice_id must start with a letter, be 8-256 characters, and not end with - or _"
        )
    return voice_id


def _safe_filename(value: str) -> str:
    filename = value.strip()
    if (
        not filename
        or filename in {".", ".."}
        or Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
        or "\x00" in filename
    ):
        raise PathTraversalError("unsafe output filename")
    return filename


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


class VoiceService:
    def __init__(self, storage: ProjectStorage) -> None:
        self.storage = storage

    def _voice_dir(self, voice_id: str) -> Path:
        safe = validate_voice_id(voice_id)
        return self.storage.resolve_workspace_path(self.storage.workspace_root / "voices" / safe)

    def _save_original(self, voice_id: str, filename: str, stream: BinaryIO) -> tuple[Path, int]:
        suffix = Path(filename).suffix.lower()
        if suffix not in VOICE_EXTENSIONS:
            raise VoiceServiceError("voice audio must be mp3, m4a, or wav")
        voice_dir = self._voice_dir(voice_id)
        voice_dir.mkdir(parents=True, exist_ok=True)
        destination = self.storage.resolve_workspace_path(voice_dir / f"original{suffix}")
        if destination.exists():
            raise VoiceServiceError("this voice_id already has a local original audio")
        size = 0
        try:
            with destination.open("xb") as target:
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if size > min(settings.max_import_bytes, VOICE_MAX_BYTES):
                        raise FileSizeLimitError("voice audio exceeds the 20 MB limit")
                    target.write(chunk)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return destination, size

    @staticmethod
    def _profile_from_row(row: Any) -> VoiceProfile:
        return VoiceProfile(
            id=row["id"],
            project_id=row["project_id"],
            provider_id=row["provider_id"],
            name=row["name"],
            voice_id=row["voice_id"],
            settings=json.loads(row["settings_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def list_profiles(self) -> list[VoiceProfile]:
        rows = self.storage.connection.execute(
            "SELECT * FROM voice_profiles ORDER BY created_at DESC"
        ).fetchall()
        return [self._profile_from_row(row) for row in rows]

    def get_profile(self, profile_id: str) -> VoiceProfile:
        profile = self.storage.get(VoiceProfile, profile_id)
        if profile is None:
            raise VoiceNotFoundError("voice profile not found")
        return profile

    def clone(
        self,
        *,
        name: str,
        voice_id: str,
        filename: str,
        stream: BinaryIO,
        client: MiniMaxClient,
        model: str | None = None,
        prompt_text: str | None = None,
        default_model: str | None = None,
    ) -> VoiceProfile:
        if not name.strip():
            raise VoiceServiceError("voice name cannot be empty")
        voice_id = validate_voice_id(voice_id)
        if any(profile.voice_id == voice_id for profile in self.list_profiles()):
            raise VoiceServiceError("this voice_id is already registered")
        original_path, size = self._save_original(voice_id, filename, stream)
        with original_path.open("rb") as upload:
            file_id = client.upload_clone_audio(
                upload, original_path.name, "audio/" + original_path.suffix[1:]
            )
        returned_voice_id = client.clone_voice(
            file_id=file_id,
            voice_id=voice_id,
            model=model,
            prompt_text=prompt_text,
        )
        profile = VoiceProfile(
            name=name.strip(),
            voice_id=returned_voice_id,
            settings={
                "provider": "minimax",
                "model": model or default_model or settings.minimax_model,
                "file_id": file_id,
                "original_path": _relative(self.storage.workspace_root, original_path),
                "original_size_bytes": size,
            },
        )
        return self.storage.create(profile)

    def synthesize(
        self,
        profile_id: str,
        *,
        text: str,
        client: MiniMaxClient,
        project_id: str | None = None,
        output_filename: str | None = None,
        model: str | None = None,
        speed: float = 1.0,
        pitch: int = 0,
        volume: float = 1.0,
        default_model: str | None = None,
    ) -> tuple[VoiceProfile, str, int]:
        if not text.strip():
            raise VoiceServiceError("text cannot be empty")
        profile = self.get_profile(profile_id)
        if project_id and self.storage.get_project(project_id) is None:
            raise VoiceServiceError("project not found")
        audio = client.synthesize(
            text=text,
            voice_id=profile.voice_id,
            model=model or profile.settings.get("model") or default_model or settings.minimax_model,
            speed=speed,
            pitch=pitch,
            volume=volume,
        )
        filename = _safe_filename(output_filename or "speech.mp3")
        if Path(filename).suffix.lower() != ".mp3":
            raise VoiceServiceError("synthesized audio must use an .mp3 filename")
        if project_id:
            directory = self.storage.project_dir(project_id) / "audio"
            relative_dir = Path("projects") / project_id / "audio"
        else:
            directory = self.storage.resolve_workspace_path(self.storage.workspace_root / "audio") / profile.voice_id
            relative_dir = Path("audio") / profile.voice_id
        directory = self.storage.resolve_workspace_path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / filename
        index = 1
        while destination.exists():
            destination = directory / f"{Path(filename).stem}-{index}{Path(filename).suffix}"
            index += 1
        destination = self.storage.resolve_workspace_path(destination)
        with destination.open("xb") as target:
            target.write(audio)
        relative_path = (relative_dir / destination.name).as_posix()
        return profile, relative_path, len(audio)
