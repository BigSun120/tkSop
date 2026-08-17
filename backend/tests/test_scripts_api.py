from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.projects import get_project_storage
from app.main import app
from app.services.storage import ProjectStorage


@pytest.fixture
def scripts_client(tmp_path: Path) -> Iterator[TestClient]:
    workspace_root = tmp_path / "workspace"
    storage = ProjectStorage(
        workspace_root=workspace_root,
        database_path=workspace_root / "state.sqlite3",
    )
    app.dependency_overrides[get_project_storage] = lambda: storage
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        storage.close()


def create_project(client: TestClient) -> dict:
    response = client.post("/api/projects", json={"name": "Script project"})
    assert response.status_code == 201
    return response.json()


def test_save_script_version_returns_created_version(scripts_client: TestClient) -> None:
    project = create_project(scripts_client)

    response = scripts_client.post(
        f"/api/projects/{project['id']}/scripts/versions",
        json={"content": "  Edited script  "},
    )

    assert response.status_code == 201
    assert response.json()["project_id"] == project["id"]
    assert response.json()["version"] == 1
    assert response.json()["content"] == "Edited script"


@pytest.mark.parametrize("content", ["", "   "])
def test_save_script_version_rejects_blank_content(
    scripts_client: TestClient, content: str
) -> None:
    project = create_project(scripts_client)

    response = scripts_client.post(
        f"/api/projects/{project['id']}/scripts/versions",
        json={"content": content},
    )

    assert response.status_code == 422


def test_save_script_version_returns_404_for_unknown_project(
    scripts_client: TestClient,
) -> None:
    response = scripts_client.post(
        "/api/projects/missing/scripts/versions",
        json={"content": "Edited script"},
    )

    assert response.status_code == 404
