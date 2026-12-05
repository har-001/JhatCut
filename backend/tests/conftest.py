"""Shared pytest fixtures providing isolated DB and temporary private storage per test."""

import os
from pathlib import Path
import sys
from typing import Generator

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.database import Base, get_engine, reset_db_engine
from app.core.rate_limit import rate_limiter
from app.main import create_app


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path, None, None]:
    db_file = tmp_path / "test_clipforge.db"
    storage_dir = tmp_path / "private_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("STORAGE_LOCAL_ROOT", str(storage_dir))
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-automated-pytest-only-32chars")
    monkeypatch.setenv("WORKER_INLINE_FALLBACK", "true")

    get_settings.cache_clear()
    rate_limiter.reset()
    engine = reset_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    yield tmp_path
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(isolated_env: Path) -> Generator[TestClient, None, None]:
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
