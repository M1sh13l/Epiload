"""Database engine and transaction helpers.

PostgreSQL is the production database. SQLite is supported for zero-setup local runs: every SQLite
transaction starts with BEGIN IMMEDIATE so writers are fully serialized (correct, less concurrent).
On PostgreSQL, inventory-changing transactions lock the affected hospital rows (SELECT ... FOR UPDATE,
always in sorted id order to avoid deadlocks), and unique partial indexes are the final guard against
double allocation.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker, Session
from . import config

IS_SQLITE = config.DATABASE_URL.startswith("sqlite")
if IS_SQLITE:
    config.RUNTIME.mkdir(parents=True, exist_ok=True)
    engine = create_engine(config.DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def _sqlite_connect(dbapi_conn, _):
        dbapi_conn.isolation_level = None  # we issue BEGIN ourselves
        dbapi_conn.execute("PRAGMA foreign_keys=ON")
        dbapi_conn.execute("PRAGMA journal_mode=WAL")

    @event.listens_for(engine, "begin")
    def _sqlite_begin(conn):
        conn.exec_driver_sql("BEGIN IMMEDIATE")
else:
    engine = create_engine(config.DATABASE_URL, pool_pre_ping=True, pool_size=10, max_overflow=10)

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=True)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt):
    """SQLite returns naive datetimes; all stored values are UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def today():
    return datetime.now(config.TIMEZONE).date()


@contextmanager
def transaction():
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def lock_hospitals(s: Session, *hospital_ids):
    """Serialize inventory changes per hospital. No-op on SQLite (BEGIN IMMEDIATE already serializes)."""
    from .tables import Hospital
    ids = sorted({h for h in hospital_ids if h})
    if ids and not IS_SQLITE:
        s.execute(select(Hospital.id).where(Hospital.id.in_(ids)).order_by(Hospital.id).with_for_update()).all()


def get_session():
    """FastAPI dependency: one transaction per request."""
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
