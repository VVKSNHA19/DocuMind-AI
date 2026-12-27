import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def create_database_engine(database_url=None):
    url = database_url or os.getenv("DATABASE_URL")

    if not url:
        raise RuntimeError("DATABASE_URL is not configured")

    return create_engine(
        url,
        pool_pre_ping=True,
        echo=False,
    )


def create_session_factory(engine):
    return sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )


def check_database_connection(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar() == 1
