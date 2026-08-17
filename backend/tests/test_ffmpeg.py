from __future__ import annotations

import math
from pathlib import Path
import subprocess
from unittest.mock import Mock, patch

import pytest

from app.media.ffmpeg import (
    AlignmentPlan,
    MediaEngineError,
    build_alignment_command,
    build_alignment_plan,
    probe_duration,
    run_render,
)


@pytest.mark.parametrize("value", [0, -1, math.inf, -math.inf, math.nan])
def test_build_alignment_plan_requires_finite_positive_durations(value: float) -> None:
    with pytest.raises(ValueError, match="finite positive"):
        build_alignment_plan(value, 10)
    with pytest.raises(ValueError, match="finite positive"):
        build_alignment_plan(10, value)


def test_plan_trims_longer_video_to_audio_duration() -> None:
    plan = build_alignment_plan(12, 10)

    assert plan.strategy == "trim"
    assert plan.target_duration == 10
    assert plan.trim_duration == 10
    assert plan.speed_factor == 1.0
    assert plan.loop_count == 0
    assert plan.freeze_duration == 0


def test_plan_pads_close_short_video_with_last_frame() -> None:
    plan = build_alignment_plan(9.8, 10, tolerance=0.5)

    assert plan.strategy == "tpad"
    assert plan.target_duration == 10
    assert plan.freeze_duration == pytest.approx(0.2)
    assert plan.target_duration >= plan.audio_duration
    assert plan.target_duration <= plan.audio_duration + plan.tolerance


def test_plan_loops_short_video_then_freezes_remainder() -> None:
    plan = build_alignment_plan(4, 10)

    assert plan.strategy == "loop_freeze"
    assert plan.loop_count == 1
    assert plan.freeze_duration == pytest.approx(2)
    assert plan.target_duration == 10
    assert plan.target_duration >= plan.audio_duration
    assert plan.target_duration <= plan.audio_duration + plan.tolerance


def test_build_command_maps_only_video_and_replacement_audio() -> None:
    plan = build_alignment_plan(4, 10)
    command = build_alignment_command(
        r"C:\media\source.mp4",
        r"C:\media\voice.wav",
        r"C:\media\rendered.mp4",
        plan,
    )

    assert "-n" in command
    assert command[command.index("-stream_loop") + 1] == "1"
    assert command.count("-map") == 2
    assert command[command.index("-map") + 1] == "0:v:0"
    assert command[command.index("-map", command.index("-map") + 1) + 1] == "1:a:0"
    assert "-vf" in command
    filter_value = command[command.index("-vf") + 1]
    assert "tpad=stop_mode=clone" in filter_value
    assert "scale" not in " ".join(command)
    assert ["-c:v", "libx264"] == command[command.index("-c:v") : command.index("-c:v") + 2]
    assert command[-1] == r"C:\media\rendered.mp4"


@pytest.mark.parametrize("source_index", [0, 1])
def test_build_command_rejects_output_equal_to_source(source_index: int) -> None:
    sources = [Path("media/source.mp4"), Path("media/audio.wav")]
    output = sources[source_index]

    with pytest.raises(ValueError, match="differ"):
        build_alignment_command(
            sources[0],
            sources[1],
            output,
            build_alignment_plan(4, 10),
        )


def test_probe_duration_uses_mocked_subprocess() -> None:
    completed = Mock(returncode=0, stdout="12.375\n", stderr="")
    with patch("app.media.ffmpeg.subprocess.run", return_value=completed) as run:
        duration = probe_duration("media/input.mp4", timeout=7)

    assert duration == pytest.approx(12.375)
    assert run.call_args.kwargs["timeout"] == 7
    assert Path(run.call_args.args[0][-1]) == Path("media/input.mp4")


def test_probe_duration_hides_failure_details_and_local_path() -> None:
    path = r"C:\private\input.mp4"
    completed = Mock(returncode=1, stdout="", stderr=f"failed to open {path}")
    with patch("app.media.ffmpeg.subprocess.run", return_value=completed):
        with pytest.raises(MediaEngineError) as error:
            probe_duration(path)

    assert "FFprobe failed" in str(error.value)
    assert path not in str(error.value)


def test_probe_duration_hides_timeout_details_and_local_path() -> None:
    path = r"C:\private\input.mp4"
    with patch(
        "app.media.ffmpeg.subprocess.run",
        side_effect=subprocess.TimeoutExpired(["ffprobe", path], 1),
    ):
        with pytest.raises(MediaEngineError) as error:
            probe_duration(path, timeout=1)

    assert "timed out" in str(error.value)
    assert path not in str(error.value)


def test_run_render_uses_mocked_subprocess_and_returns_requested_output() -> None:
    plan = build_alignment_plan(12, 10)
    completed = Mock(returncode=0, stdout="", stderr="")
    with patch("app.media.ffmpeg.subprocess.run", return_value=completed) as run:
        output = run_render("video.mp4", "audio.wav", "result.mp4", plan, timeout=9)

    assert output == Path("result.mp4")
    assert run.call_args.kwargs["timeout"] == 9
    assert run.call_args.args[0][-1] == "result.mp4"


@pytest.mark.parametrize("failure", ["returncode", "timeout"])
def test_run_render_hides_failure_details_and_local_paths(failure: str) -> None:
    video = r"C:\private\video.mp4"
    audio = r"C:\private\audio.wav"
    output = r"C:\private\result.mp4"
    if failure == "returncode":
        subprocess_result = Mock(returncode=2, stdout="", stderr=f"cannot write {output}")
    else:
        subprocess_result = subprocess.TimeoutExpired(["ffmpeg", video], 1)

    with patch("app.media.ffmpeg.subprocess.run", side_effect=subprocess_result):
        with pytest.raises(MediaEngineError) as error:
            run_render(video, audio, output, build_alignment_plan(4, 10), timeout=1)

    message = str(error.value)
    assert "FFmpeg" in message
    assert video not in message
    assert audio not in message
    assert output not in message
