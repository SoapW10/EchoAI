from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session

from db.models import Base  # noqa: F401 — import Base and all models so create_all sees them

_engine = None
_SessionFactory = None


def init_db(db_path: str) -> None:
    """Initialize the database engine and create all tables.

    Args:
        db_path: Filesystem path to the SQLite database file.
                 The engine URL will be sqlite:///db_path.
    """
    global _engine, _SessionFactory

    # Ensure the parent directory exists before SQLite tries to open the file
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    _engine = create_engine(
        f"sqlite:///{db_path}",
        echo=False,
        connect_args={"check_same_thread": False},  # needed for SQLite in multi-threaded contexts
    )

    # create_all inspects Base.metadata and issues CREATE TABLE statements
    # for any table that does not already exist in the database.
    Base.metadata.create_all(_engine)

    # Migrate existing databases: add mask_path column if it was added after
    # the initial schema was created (SQLite does not support IF NOT EXISTS on
    # ALTER TABLE COLUMN, so we probe the schema first).
    with _engine.connect() as conn:
        cols = [
            row[1]
            for row in conn.execute(text("PRAGMA table_info(analysis_results)"))
        ]
        if "mask_path" not in cols:
            conn.execute(
                text("ALTER TABLE analysis_results ADD COLUMN mask_path VARCHAR(512)")
            )
            conn.commit()

    _SessionFactory = sessionmaker(bind=_engine, autoflush=True, autocommit=False, expire_on_commit=False)


def get_engine():
    """Return the module-level SQLAlchemy engine.

    Raises:
        RuntimeError: If init_db() has not been called yet.
    """
    if _engine is None:
        raise RuntimeError(
            "Database engine is not initialized. Call init_db(db_path) before using the database."
        )
    return _engine


@contextmanager
def get_session():
    """Context manager that yields an open SQLAlchemy Session.

    Commits automatically on a clean exit.
    Rolls back on any exception, then re-raises it.
    Always closes the session in the finally block.

    Usage:
        with get_session() as session:
            session.add(some_object)
    """
    if _SessionFactory is None:
        raise RuntimeError(
            "Database engine is not initialized. Call init_db(db_path) before using the database."
        )

    session: Session = _SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
