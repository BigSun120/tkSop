from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.projects import get_project_storage
from app.main import app
from app.models import MediaAsset, Project
from app.services.storage import ProjectStorage


@pytest.fixture
def render_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, ProjectStorage]]:
    workspace_root = tmp_path / "workspace"
    storage = ProjectStorage(workspace_root=workspace_root, database_path=workspace_root / "state.sqlite3")
    app.dependency_overrides[get_project_storage] = lambda: storage
    try:
        yield TestClient(app), storage
    finally:
        app.dependency_overrides.clear()
        storage.close()


def _seed_assets(client: TestClient, storage: ProjectStorage) -> tuple[dict, MediaAsset, MediaAsset]:
    project_response = client.post("/api/projects", json={"name": "Render demo"})
    assert project_response.status_code == 201
    project = project_response.json()
    project_dir = storage.project_dir(project["id"])
    video_path = project_dir / "source" / "video.mp4"
    audio_path = project_dir / "source" / "voice.mp3"
    video_path.write_bytes(b"video")
    audio_path.write_bytes(b"audio")
    video = storage.create(MediaAsset(
        project_id=project["id"], filename="video.mp4", storage_path="source/video.mp4",
        media_type="video/mp4", size_bytes=5, metadata={"kind": "video", "duration": 10},
    ))
    audio = storage.create(MediaAsset(
        project_id=project["id"], filename="voice.mp3", storage_path="source/voice.mp3",
        media_type="audio/mpeg", size_bytes=5, metadata={"kind": "audio", "duration": 8},
    ))
    return project, video, audio


def test_aligned_render_returns_relative_output_and_persists_task(
    render_client: tuple[TestClient, ProjectStorage], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, storage = render_client
    project, video, audio = _seed_assets(client, storage)

    def fake_render(video_path, audio_path, output_path, plan):
        assert video_path != output_path
        assert audio_path != output_path
        output_path.write_bytes(b"rendered")

    monkeypatch.setattr("app.api.render.run_render", fake_render)
    response = client.post(
        f"/api/projects/{project['id']}/render/aligned",
        json={"video_asset_id": video.id, "audio_asset_id": audio.id, "output_filename": "final.mp4"},
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["status"] == "succeeded"
    assert payload["output_path"] == f"projects/{project['id']}/output/final.mp4"
    assert (storage.workspace_root / payload["output_path"]).read_bytes() == b"rendered"
    task = storage.get_task(payload["task_id"])
    assert task is not None
    assert task.progress == 100
    queried = client.get(f"/api/projects/{project['id']}/render/tasks/{task.id}")
    assert queried.status_code == 200
    assert queried.json()["output_path"] == payload["output_path"]


def test_aligned_render_marks_task_failed_when_engine_raises(
    render_client: tuple[TestClient, ProjectStorage], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, storage = render_client
    project, video, audio = _seed_assets(client, storage)

    def fail_render(*args, **kwargs):
        raise RuntimeError("unexpected engine failure with a local path")

    monkeypatch.setattr("app.api.render.run_render", fail_render)
    response = client.post(
        f"/api/projects/{project['id']}/render/aligned",
        json={"video_asset_id": video.id, "audio_asset_id": audio.id},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Aligned render failed"
    task_id = storage.connection.execute("SELECT id FROM render_tasks").fetchone()[0]
    task = storage.get_task(task_id)
    assert task is not None
    assert task.status.value == "failed"
    assert task.error_message == "Aligned render failed"


def test_aligned_render_rejects_existing_output(
    render_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = render_client
    project, video, audio = _seed_assets(client, storage)
    output = storage.project_dir(project["id"]) / "output" / "aligned.mp4"
    output.write_bytes(b"existing")

    response = client.post(
        f"/api/projects/{project['id']}/render/aligned",
        json={"video_asset_id": video.id, "audio_asset_id": audio.id},
    )

    assert response.status_code == 409


def test_aligned_render_rejects_traversal_and_wrong_asset_types(
    render_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = render_client
    project, video, audio = _seed_assets(client, storage)

    traversal = client.post(
        f"/api/projects/{project['id']}/render/aligned",
        json={"video_asset_id": video.id, "audio_asset_id": audio.id, "output_filename": "../escape.mp4"},
    )
    assert traversal.status_code == 400

    wrong_types = client.post(
        f"/api/projects/{project['id']}/render/aligned",
        json={"video_asset_id": audio.id, "audio_asset_id": video.id},
    )
    assert wrong_types.status_code == 422
