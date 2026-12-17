import importlib.util
import os
import uuid
from pathlib import Path
from types import ModuleType

# Must be set before app.config is imported. Both URLs are pinned so tests (which truncate
# tables) never touch the Neon database configured in .env.local.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://stayfit:stayfit@localhost:5432/stayfit_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["DATABASE_URL_UNPOOLED"] = TEST_DATABASE_URL
# Auth settings the tests rely on, independent of any local .env.
os.environ["CORS_ORIGINS"] = '["http://localhost:8081"]'
os.environ["COOKIE_SECURE"] = "true"
# Tests never send traces to LangSmith, whatever .env says.
os.environ["LANGSMITH_TRACING"] = "false"

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from alembic import command  # noqa: E402
from app.db import engine  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _create_database_if_missing() -> None:
    url = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


def _load_unit_seeds() -> ModuleType:
    """The migration that seeds the everyday units, whose lists the tests reseed from."""
    [path] = (BACKEND_DIR / "alembic" / "versions").glob("*_everyday_units.py")
    spec = importlib.util.spec_from_file_location("everyday_units_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


UNIT_SEEDS = _load_unit_seeds()


def _reset_tables() -> None:
    """Empty every table, then put back the everyday units and aliases the migration seeds."""
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE users, voice_updates, auth_sessions, eating_tracker, calorie_chart, "
                "everyday_units, everyday_unit_aliases, food_unit_portions, food_names"
            )
        )
        ids = {name: uuid.uuid4() for name in UNIT_SEEDS.UNITS}
        conn.execute(
            text(
                "INSERT INTO everyday_units (id, name, kind, ml_per_unit, grams_per_unit) "
                "VALUES (:id, :name, :kind, :ml, :g)"
            ),
            [
                {"id": ids[name], "name": name, "kind": kind, "ml": ml, "g": g}
                for name, (kind, ml, g) in UNIT_SEEDS.UNITS.items()
            ],
        )
        conn.execute(
            text("INSERT INTO everyday_unit_aliases (alias, unit_id) VALUES (:alias, :unit_id)"),
            [
                {"alias": alias, "unit_id": ids[name]}
                for name, others in UNIT_SEEDS.ALIASES.items()
                for alias in [name, *others]
            ],
        )


@pytest.fixture(scope="session", autouse=True)
def _migrated_db() -> None:
    _create_database_if_missing()
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    _reset_tables()


@pytest.fixture(autouse=True)
def _clean_tables() -> None:
    yield
    _reset_tables()
