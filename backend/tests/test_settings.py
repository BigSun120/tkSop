from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.projects import get_project_storage
from app.main import app
from app.services.settings import effective_provider_config
from app.services.storage import ProjectStorage


@pytest.fixture
def settings_client(tmp_path: Path) -> Iterator[tuple[TestClient, ProjectStorage]]:
    workspace = tmp_path / "workspace"
    storage = ProjectStorage(workspace_root=workspace, database_path=workspace / "state.sqlite3")
    app.dependency_overrides[get_project_storage] = lambda: storage
    try:
        yield TestClient(app), storage
    finally:
        app.dependency_overrides.clear()
        storage.close()


def test_settings_are_masked_and_saved_without_exposing_api_key(
    settings_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = settings_client

    initial = client.get("/api/settings")
    assert initial.status_code == 200
    assert len(initial.json()["providers"]) == 4
    assert all("api_key" not in provider for provider in initial.json()["providers"])

    updated = client.patch(
        "/api/settings",
        json={"providers": {"minimax": {
            "api_key": "sk-local-example-1234",
            "base_url": "https://example.test",
            "model": "speech-test",
            "timeout_seconds": 60,
        }}},
    )

    assert updated.status_code == 200
    minimax = next(item for item in updated.json()["providers"] if item["id"] == "minimax")
    assert minimax["configured"] is True
    assert minimax["masked_api_key"] == "sk-l****1234"
    assert minimax["base_url"] == "https://example.test"
    assert "sk-local-example-1234" not in updated.text
    runtime = effective_provider_config(storage, "minimax")
    assert runtime["api_key"] == "sk-local-example-1234"
    assert runtime["model"] == "speech-test"


def test_blank_api_key_preserves_existing_key(
    settings_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = settings_client
    first = client.patch("/api/settings", json={"providers": {"llm": {"api_key": "llm-secret"}}})
    assert first.status_code == 200

    second = client.patch("/api/settings", json={"providers": {"llm": {"api_key": "", "model": "new-model"}}})

    assert second.status_code == 200
    llm = next(item for item in second.json()["providers"] if item["id"] == "llm")
    assert llm["configured"] is True
    assert effective_provider_config(storage, "llm")["api_key"] == "llm-secret"
    assert effective_provider_config(storage, "llm")["model"] == "new-model"
