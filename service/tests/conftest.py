import os
import secrets
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

# Изоляция от рабочей БД и .env до импорта приложения.
temp = TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{temp.name}/tests.db"
os.environ["JWT_SECRET"] = secrets.token_hex(32)


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    from app.db import engine
    from app.main import app

    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    command.check(config)
    with TestClient(app) as http:
        yield http
    command.downgrade(config, "base")
    engine.dispose()
    temp.cleanup()
