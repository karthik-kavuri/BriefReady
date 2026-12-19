"""Database engine, session factory and migration bootstrap."""
from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

log = logging.getLogger("briefready.db")


class Base(DeclarativeBase):
    pass


def _install_pool_diagnostics(engine):
    import threading
    import traceback

    held = {}
    lock = threading.Lock()
    high_water = 0

    @event.listens_for(engine, "checkout")
    def checkout(_connection, record, _proxy):
        nonlocal high_water
        frames = [
            f"{frame.filename.split('/backend/')[-1]}:{frame.lineno}:{frame.name}"
            for frame in reversed(traceback.extract_stack()[:-1])
            if "/backend/app/" in frame.filename
        ]
        with lock:
            held[id(record)] = (threading.current_thread().name, frames[:14])
            if len(held) < 8 or len(held) <= high_water:
                return
            high_water = len(held)
            snapshot = tuple(held.values())
        log.debug("DBPOOL outstanding=%d", len(snapshot))
        for thread, stack in snapshot:
            log.debug("DBPOOL HELD thread=%s frames=%s", thread, stack)

    @event.listens_for(engine, "checkin")
    def checkin(_connection, record):
        nonlocal high_water
        with lock:
            held.pop(id(record), None)
            if len(held) < 8:
                high_water = 0


def _make_engine():
    url = settings.database_url
    connect_args = {}
    if url.startswith("sqlite"):
        # Required for FastAPI's threadpool.
        connect_args = {"check_same_thread": False, "timeout": 15}
        if url.startswith("sqlite:///") and not url.endswith(":memory:"):
            path = Path(url.replace("sqlite:///", "")).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)
    from app.services.runtime_metrics import install
    install(engine)

    if log.isEnabledFor(logging.DEBUG):
        _install_pool_diagnostics(engine)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=15000")
            cur.close()

    return engine


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations() -> None:
    """Apply Alembic migrations at startup so a fresh DB is always usable."""
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(cfg, "head")
    log.info("database migrations applied")
