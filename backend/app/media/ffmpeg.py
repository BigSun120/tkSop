"""FFmpeg helpers for rendering a video with a replacement audio track.

The module deliberately contains no API or persistence concerns.  It turns
validated media durations into an immutable alignment plan, builds a safe
FFmpeg command, and wraps FFprobe/FFmpeg failures without exposing local
filesystem paths.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import os
from pathlib import Path
import subprocess
from typing import Literal


AlignmentStrategy = Literal["none", "trim", "tpad", "loop_freeze"]


class MediaEngineError(RuntimeError):
    """Raised when FFprobe or FFmpeg cannot complete a media operation."""


def _positive_finite(value: object, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite positive number")
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite positive number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError(f"{label} must be a finite positive number")
    return parsed


def _non_negative_finite(value: object, label: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a finite non-negative number")
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite non-negative number") from exc
    if not math.isfinite(parsed) or parsed < 0:
        raise ValueError(f"{label} must be a finite non-negative number")
    return parsed


def _timeout(value: object) -> float:
    return _positive_finite(value, "timeout")


def _path(value: str | os.PathLike[str], label: str) -> Path:
    if not isinstance(value, (str, os.PathLike)):
        raise TypeError(f"{label} must be a path")
    path = Path(value)
    if not str(path):
        raise ValueError(f"{label} must be a path")
    return path


def _same_path(first: Path, second: Path) -> bool:
    """Compare paths without requiring either path to exist."""
    try:
        first_resolved = first.resolve(strict=False)
        second_resolved = second.resolve(strict=False)
    except OSError:
        first_resolved = Path(os.path.abspath(first))
        second_resolved = Path(os.path.abspath(second))
    return os.path.normcase(str(first_resolved)) == os.path.normcase(
        str(second_resolved)
    )


@dataclass(frozen=True, slots=True)
class AlignmentPlan:
    """A validated, explicit description of video/audio duration alignment.

    ``trim_duration`` is the target for a trim operation.  ``speed_factor``
    is retained for future callers that choose a speed-based plan and is
    always ``1.0`` for plans returned by :func:`build_alignment_plan`.
    ``loop_count`` is the number of additional video copies and
    ``freeze_duration`` is the final cloned-frame duration.
    """

    video_duration: float
    audio_duration: float
    tolerance: float
    target_duration: float
    strategy: AlignmentStrategy
    trim_duration: float | None = None
    speed_factor: float = 1.0
    loop_count: int = 0
    freeze_duration: float = 0.0

    def __post_init__(self) -> None:
        video_duration = _positive_finite(self.video_duration, "video duration")
        audio_duration = _positive_finite(self.audio_duration, "audio duration")
        tolerance = _non_negative_finite(self.tolerance, "tolerance")
        target_duration = _positive_finite(self.target_duration, "target duration")
        speed_factor = _positive_finite(self.speed_factor, "speed factor")
        freeze_duration = _non_negative_finite(
            self.freeze_duration, "freeze duration"
        )

        if self.strategy not in {"none", "trim", "tpad", "loop_freeze"}:
            raise ValueError("alignment strategy is not supported")
        if not isinstance(self.loop_count, int) or isinstance(self.loop_count, bool):
            raise ValueError("loop count must be a non-negative integer")
        if self.loop_count < 0:
            raise ValueError("loop count must be a non-negative integer")
        if target_duration < audio_duration or target_duration > audio_duration + tolerance:
            raise ValueError("target duration must be within the audio duration tolerance")
        if self.trim_duration is not None:
            trim_duration = _positive_finite(self.trim_duration, "trim duration")
            object.__setattr__(self, "trim_duration", trim_duration)

        object.__setattr__(self, "video_duration", video_duration)
        object.__setattr__(self, "audio_duration", audio_duration)
        object.__setattr__(self, "tolerance", tolerance)
        object.__setattr__(self, "target_duration", target_duration)
        object.__setattr__(self, "speed_factor", speed_factor)
        object.__setattr__(self, "freeze_duration", freeze_duration)


def build_alignment_plan(
    video_duration: float,
    audio_duration: float,
    tolerance: float = 0.5,
) -> AlignmentPlan:
    """Build a plan whose target is the audio duration.

    A longer video is trimmed.  A video shorter by at most ``tolerance`` is
    padded with its last frame.  A substantially shorter video is repeated as
    whole copies first, then padded with its last frame for the remainder.
    Speed is intentionally left at ``1.0`` and is never selected by default.
    """

    video = _positive_finite(video_duration, "video duration")
    audio = _positive_finite(audio_duration, "audio duration")
    allowed_tolerance = _non_negative_finite(tolerance, "tolerance")

    if video > audio:
        return AlignmentPlan(
            video_duration=video,
            audio_duration=audio,
            tolerance=allowed_tolerance,
            target_duration=audio,
            strategy="trim",
            trim_duration=audio,
        )

    shortfall = audio - video
    if shortfall <= allowed_tolerance:
        return AlignmentPlan(
            video_duration=video,
            audio_duration=audio,
            tolerance=allowed_tolerance,
            target_duration=audio,
            strategy="tpad" if shortfall else "none",
            freeze_duration=shortfall,
        )

    full_copies = math.floor(audio / video)
    loop_count = max(0, full_copies - 1)
    freeze_duration = max(0.0, audio - video * (loop_count + 1))
    return AlignmentPlan(
        video_duration=video,
        audio_duration=audio,
        tolerance=allowed_tolerance,
        target_duration=audio,
        strategy="loop_freeze",
        loop_count=loop_count,
        freeze_duration=freeze_duration,
    )


def _format_seconds(value: float) -> str:
    return f"{value:.6f}"


def build_alignment_command(
    video_path: str | os.PathLike[str],
    audio_path: str | os.PathLike[str],
    output_path: str | os.PathLike[str],
    plan: AlignmentPlan,
    *,
    ffmpeg_bin: str = "ffmpeg",
) -> list[str]:
    """Build a non-overwriting FFmpeg command for the supplied plan."""

    video = _path(video_path, "video path")
    audio = _path(audio_path, "audio path")
    output = _path(output_path, "output path")
    if _same_path(video, output) or _same_path(audio, output):
        raise ValueError("output path must differ from every source path")
    if not isinstance(plan, AlignmentPlan):
        raise TypeError("plan must be an AlignmentPlan")
    if not isinstance(ffmpeg_bin, str) or not ffmpeg_bin.strip():
        raise ValueError("ffmpeg executable must be a non-empty string")

    command = [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-nostdin", "-n"]
    if plan.loop_count:
        command.extend(["-stream_loop", str(plan.loop_count)])
    command.extend(["-i", str(video), "-i", str(audio)])
    command.extend(["-map", "0:v:0", "-map", "1:a:0", "-map_metadata", "-1"])

    filters: list[str] = []
    if plan.speed_factor != 1.0:
        filters.append(f"setpts=PTS/{_format_seconds(plan.speed_factor)}")
    if plan.freeze_duration > 0:
        filters.append(
            "tpad=stop_mode=clone:stop_duration="
            + _format_seconds(plan.freeze_duration)
        )
    if filters:
        command.extend(["-vf", ",".join(filters)])

    command.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            "-t",
            _format_seconds(plan.target_duration),
            str(output),
        ]
    )
    return command


def probe_duration(
    media_path: str | os.PathLike[str],
    *,
    timeout: float = 30.0,
    ffprobe_bin: str = "ffprobe",
) -> float:
    """Read a positive finite media duration through FFprobe."""

    path = _path(media_path, "media path")
    timeout_seconds = _timeout(timeout)
    if not isinstance(ffprobe_bin, str) or not ffprobe_bin.strip():
        raise ValueError("ffprobe executable must be a non-empty string")
    command = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaEngineError(
            f"FFprobe timed out after {timeout_seconds:g} seconds"
        ) from exc
    except OSError as exc:
        raise MediaEngineError("FFprobe could not be started") from exc

    if result.returncode != 0:
        raise MediaEngineError(
            f"FFprobe failed with exit code {result.returncode}"
        )
    try:
        duration = _positive_finite(result.stdout.strip(), "probed duration")
    except ValueError as exc:
        raise MediaEngineError("FFprobe returned an invalid duration") from exc
    return duration


def run_render(
    video_path: str | os.PathLike[str],
    audio_path: str | os.PathLike[str],
    output_path: str | os.PathLike[str],
    plan: AlignmentPlan,
    *,
    timeout: float = 600.0,
    ffmpeg_bin: str = "ffmpeg",
) -> Path:
    """Render the aligned media and return the caller-provided output path."""

    timeout_seconds = _timeout(timeout)
    command = build_alignment_command(
        video_path,
        audio_path,
        output_path,
        plan,
        ffmpeg_bin=ffmpeg_bin,
    )
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaEngineError(
            f"FFmpeg render timed out after {timeout_seconds:g} seconds"
        ) from exc
    except OSError as exc:
        raise MediaEngineError("FFmpeg could not be started") from exc

    if result.returncode != 0:
        raise MediaEngineError(
            f"FFmpeg render failed with exit code {result.returncode}"
        )
    return _path(output_path, "output path")
