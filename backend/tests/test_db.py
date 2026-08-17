from pathlib import Path

import pytest

from app.config import Settings, settings
from app.db import get_database_path


def test_relative_database_path_uses_workspace_root(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path)
    monkeypatch.setattr(settings, "database_path", "data/test.sqlite3")

    assert get_database_path() == tmp_path / "data" / "test.sqlite3"


def test_absolute_database_path_inside_workspace_is_allowed(
    monkeypatch, tmp_path: Path
) -> None:
    workspace_root = tmp_path / "workspace"
    absolute_path = workspace_root / "absolute.sqlite3"
    monkeypatch.setattr(settings, "workspace_root", workspace_root)
    monkeypatch.setattr(settings, "database_path", str(absolute_path))

    assert get_database_path() == absolute_path.resolve()


def test_absolute_database_path_outside_workspace_is_rejected(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "workspace")
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "outside.sqlite3"))

    with pytest.raises(ValueError, match="within workspace root"):
        get_database_path()


def test_parent_database_path_escape_is_rejected(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "workspace")
    monkeypatch.setattr(settings, "database_path", "../outside.sqlite3")

    with pytest.raises(ValueError, match="within workspace root"):
        get_database_path()


def test_settings_support_workspace_and_database_environment_overrides(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TKSOP_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("TKSOP_DATABASE_PATH", "custom/database.sqlite3")

    configured = Settings()

    assert configured.workspace_root == tmp_path
    assert configured.database_path == "custom/database.sqlite3"
