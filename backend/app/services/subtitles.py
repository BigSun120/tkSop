from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..config import settings
from ..models import MediaAsset
from ..providers.stt import TranscriptionClient
from .storage import ProjectStorage


class SubtitleServiceError(ValueError):
    pass


def _timestamp(seconds: float) -> str:
    seconds = max(0, seconds)
    whole = int(seconds)
    millis = int(round((seconds - whole) * 1000))
    if millis == 1000:
        whole += 1
        millis = 0
    hours, remainder = divmod(whole, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


class SubtitleService:
    def __init__(self, storage: ProjectStorage) -> None:
        self.storage = storage

    def _audio_path(self, project_id: str, asset_id: str) -> Path:
        asset = self.storage.get(MediaAsset, asset_id)
        if asset is None or asset.project_id != project_id:
            raise SubtitleServiceError("audio asset not found")
        if asset.metadata.get("kind") != "audio" and not asset.media_type.startswith("audio/"):
            raise SubtitleServiceError("selected asset is not audio")
        path = Path(asset.storage_path)
        if asset.import_mode == "copy":
            path = self.storage.project_dir(project_id) / path
        path = self.storage.resolve_workspace_path(path)
        if not path.is_file():
            raise SubtitleServiceError("audio source file is not available")
        return path

    def transcribe(self, project_id: str, asset_id: str, client: TranscriptionClient, highlights: list[str], model: str | None = None) -> str:
        audio = self._audio_path(project_id, asset_id)
        with audio.open("rb") as source:
            payload = client.transcribe(source, audio.name, model=model)
        segments = payload.get("segments")
        normalized: list[tuple[float, float, str]] = []
        if isinstance(segments, list):
            for item in segments:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    start = float(item.get("start", 0))
                    end = float(item.get("end", start + 3))
                    normalized.append((start, max(start + 0.1, end), item["text"].strip()))
        if not normalized:
            normalized = [(0, max(3, float(payload.get("duration", 3))), payload["text"].strip())]
        project_dir = self.storage.project_dir(project_id)
        output = self.storage.resolve_workspace_path(project_dir / "subtitle" / "captions.ass")
        index = 1
        while output.exists():
            output = self.storage.resolve_workspace_path(project_dir / "subtitle" / f"captions-{index}.ass")
            index += 1
        patterns = [re.escape(item) for item in highlights if item.strip()]
        header = """[Script Info]\nScriptType: v4.00+\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Microsoft YaHei,54,&H00000000,&H00000000,&H00FFFFFF,&H00FFFFFF,0,0,3,18,0,2,40,40,80,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"""
        lines = [header]
        for start, end, text in normalized:
            rendered = _ass_escape(text)
            for pattern in patterns:
                rendered = re.sub(pattern, lambda match: r"{\c&H0000FF&}" + match.group(0) + r"{\c&H000000&}", rendered, flags=re.IGNORECASE)
            lines.append(f"Dialogue: 0,{_timestamp(start).replace(',', '.')},{_timestamp(end).replace(',', '.')},Default,,0,0,0,,{rendered}\n")
        output.write_text("".join(lines), encoding="utf-8")
        return output.relative_to(project_dir).as_posix()
