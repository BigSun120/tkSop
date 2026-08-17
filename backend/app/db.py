import sqlite3
from pathlib import Path

from .config import settings


def connect() -> sqlite3.Connection:
    """Open the local database connection used by later application tasks."""
    database_path = Path(settings.database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(database_path)
