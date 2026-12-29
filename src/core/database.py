import json
from contextlib import contextmanager

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from config.settings import settings
from src.core.models import Base, Channel

_engine = None
_Session = None


def init_db() -> None:
    global _engine, _Session
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    # GUI thread và job runner thread cùng dùng DB
    _engine = create_engine(
        f"sqlite:///{settings.data_dir / 'meme_studio.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    _Session = sessionmaker(_engine, expire_on_commit=False)
    Base.metadata.create_all(_engine)
    _migrate(_engine)
    with session_scope() as s:
        if s.query(Channel).first() is None:
            preset = {}
            if settings.brand_preset.exists():
                preset = json.loads(settings.brand_preset.read_text(encoding="utf-8"))
            s.add(Channel(**preset))


def _migrate(engine) -> None:
    """Thêm cột mới cho DB tạo từ V1."""
    cols = {c["name"] for c in inspect(engine).get_columns("jobs")}
    with engine.begin() as conn:
        if "progress" not in cols:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN progress INTEGER DEFAULT 0"))
        if "next_run_at" not in cols:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN next_run_at DATETIME"))


@contextmanager
def session_scope():
    session = _Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
