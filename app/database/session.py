from functools import lru_cache

from app.database.connection import (
    create_database_engine,
    create_session_factory,
)


@lru_cache(maxsize=1)
def get_engine():
    return create_database_engine()


@lru_cache(maxsize=1)
def get_session_factory():
    return create_session_factory(get_engine())


def get_db():
    session = get_session_factory()()

    try:
        yield session

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()
