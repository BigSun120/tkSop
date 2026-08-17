import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.projects import get_project_storage
from app.main import app
from app.services import projects as projects_service
from app.services.storage import ProjectStorage


@pytest.fixture
def editor_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, ProjectStorage]]:
    workspace_root = tmp_path / "workspace"
    storage = ProjectStorage(
        workspace_root=workspace_root,
        database_path=workspace_root / "state.sqlite3",
    )
    monkeypatch.setattr(
        projects_service,
        "probe_media",
        lambda path: {"kind": "video", "duration": 10},
    )
    app.dependency_overrides[get_project_storage] = lambda: storage
    try:
        yield TestClient(app), storage
    finally:
        app.dependency_overrides.clear()
        storage.close()


def create_project(client: TestClient) -> dict:
    response = client.post("/api/projects", json={"name": "Editor demo"})
    assert response.status_code == 201
    return response.json()


def create_video(client: TestClient, project_id: str) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/assets",
        data={"local_path": "incoming/source.mp4"},
    )
    assert response.status_code == 201
    return response.json()


def test_split_preserves_order_and_kept_ranges() -> None:
    from app.media.edit_decisions import EditDecision

    decision = EditDecision.default("asset-1", 10)
    decision.split_at(4)
    decision.split_at(7)

    assert [(segment.start, segment.end) for segment in decision.segments] == [
        (0, 4),
        (4, 7),
        (7, 10),
    ]
    assert decision.kept_time_ranges() == [(0, 4), (4, 7), (7, 10)]


def test_delete_segment_and_interval_keep_correct_ranges() -> None:
    from app.media.edit_decisions import EditDecision

    decision = EditDecision.default("asset-1", 10)
    decision.split_at(4)
    decision.split_at(7)
    decision.delete_segment(decision.segments[1].id)

    assert decision.kept_time_ranges() == [(0, 4), (7, 10)]

    decision.delete_range(8, 9)
    assert decision.kept_time_ranges() == [(0, 4), (7, 8), (9, 10)]


def test_restore_default_returns_one_full_source_segment() -> None:
    from app.media.edit_decisions import EditDecision

    decision = EditDecision.default("asset-1", 10)
    decision.split_at(4)
    decision.delete_segment(decision.segments[0].id)
    decision.restore_default()

    assert decision.source_asset_id == "asset-1"
    assert decision.kept_time_ranges() == [(0, 10)]
    assert len(decision.segments) == 1
    assert decision.segments[0].deleted is False


@pytest.mark.parametrize(
    ("operation", "value"),
    [
        ("split", -0.1),
        ("split", 10.1),
        ("delete", (-1, 2)),
        ("delete", (8, 7)),
        ("delete", (0, 10)),
    ],
)
def test_rejects_invalid_times_and_empty_result(operation: str, value: object) -> None:
    from app.media.edit_decisions import EditDecision, EditDecisionError

    decision = EditDecision.default("asset-1", 10)
    with pytest.raises(EditDecisionError):
        if operation == "split":
            decision.split_at(value)  # type: ignore[arg-type]
        else:
            start, end = value  # type: ignore[misc]
            decision.delete_range(start, end)


def test_rejects_nonexistent_segment() -> None:
    from app.media.edit_decisions import EditDecision, EditDecisionError

    with pytest.raises(EditDecisionError, match="segment not found"):
        EditDecision.default("asset-1", 10).delete_segment("missing")


def test_editor_api_persists_split_delete_restore_and_preserves_source(
    editor_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = editor_client
    project = create_project(client)
    incoming = storage.workspace_root / "incoming" / "source.mp4"
    incoming.parent.mkdir(parents=True)
    incoming.write_bytes(b"source-video-bytes")
    asset = create_video(client, project["id"])
    source_path = (storage.workspace_root / "projects" / project["id"] / "source" / "source.mp4")
    expected_source = incoming.read_bytes()

    initial = client.get(f"/api/projects/{project['id']}/editor")
    assert initial.status_code == 200
    assert initial.json()["source_asset_id"] == asset["id"]
    assert initial.json()["source_duration"] == 10

    split = client.post(
        f"/api/projects/{project['id']}/editor/split",
        json={"time": 4},
    )
    assert split.status_code == 200
    segments = split.json()["segments"]
    assert [(item["start"], item["end"]) for item in segments] == [(0, 4), (4, 10)]

    delete = client.post(
        f"/api/projects/{project['id']}/editor/delete",
        json={"segment_id": segments[0]["id"]},
    )
    assert delete.status_code == 200
    assert delete.json()["kept_time_ranges"] == [[4, 10]]

    decision_path = storage.workspace_root / "projects" / project["id"] / "edit_decisions.json"
    persisted = json.loads(decision_path.read_text(encoding="utf-8"))
    assert persisted["source_asset_id"] == asset["id"]
    assert persisted["source_duration"] == 10
    assert source_path.read_bytes() == expected_source

    restored = client.post(f"/api/projects/{project['id']}/editor/restore")
    assert restored.status_code == 200
    assert restored.json()["kept_time_ranges"] == [[0, 10]]
    assert source_path.read_bytes() == expected_source


def test_editor_api_rejects_invalid_interval_and_unknown_project(
    editor_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = editor_client
    project = create_project(client)
    incoming = storage.workspace_root / "incoming" / "source.mp4"
    incoming.parent.mkdir(parents=True)
    incoming.write_bytes(b"source-video-bytes")
    create_video(client, project["id"])

    invalid = client.post(
        f"/api/projects/{project['id']}/editor/delete",
        json={"start": 8, "end": 7},
    )
    assert invalid.status_code == 422
    assert "reverse" in invalid.json()["detail"]

    missing = client.get("/api/projects/missing/editor")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Project not found: missing"
