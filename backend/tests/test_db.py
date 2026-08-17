from pathlib import Path

from app.config import Settings, settings
from app.db import get_database_path


def test_relative_database_path_uses_workspace_root(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path)
    monkeypatch.setattr(settings, "database_path", "data/test.sqlite3")

    assert get_database_path() == tmp_path / "data" / "test.sqlite3"


def test_absolute_database_path_is_not_rebased(monkeypatch, tmp_path: Path) -> None:
    absolute_path = tmp_path / "absolute.sqlite3"
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "workspace")
    monkeypatch.setattr(settings, "database_path", str(absolute_path))

    assert get_database_path() == absolute_path


def test_settings_support_workspace_and_database_environment_overrides(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TKSOP_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("TKSOP_DATABASE_PATH", "custom/database.sqlite3")

    configured = Settings()

    assert configured.workspace_root == tmp_path
    assert configured.database_path == "custom/database.sqlite3"
