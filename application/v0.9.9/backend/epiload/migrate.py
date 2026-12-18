"""Schema migrations (Alembic). Applied automatically at start-up; also runnable: python -m epiload.migrate"""
from pathlib import Path
from alembic import command
from alembic.config import Config
from . import config

HERE = Path(__file__).resolve().parent


def alembic_config() -> Config:
    c = Config()
    c.set_main_option("script_location", str(HERE / "migrations"))
    c.set_main_option("sqlalchemy.url", config.DATABASE_URL.replace("%", "%%"))
    return c


def upgrade():
    command.upgrade(alembic_config(), "head")


if __name__ == "__main__":
    upgrade()
    print("Database schema is up to date.")
