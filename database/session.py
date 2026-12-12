"""SQLAlchemy session factory and transaction-safe session context manager."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from database.engine import get_engine


def create_session_factory(
    engine: Engine | None = None,
) -> sessionmaker[Session]:
    """Create a configured SQLAlchemy sessionmaker bound to the given or shared Engine."""
    target_engine = engine if engine is not None else get_engine()
    return sessionmaker(
        bind=target_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )


@contextmanager
def get_session(
    session_factory: sessionmaker[Session] | None = None,
    *,
    auto_commit: bool = True,
) -> Iterator[Session]:
    """Yield a SQLAlchemy Session with automatic rollback on error and guaranteed close."""
    factory = (
        session_factory if session_factory is not None else create_session_factory()
    )
    session = factory()
    try:
        yield session
        if auto_commit:
            session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
