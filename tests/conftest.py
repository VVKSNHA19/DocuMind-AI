import pytest

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.database.connection import Base
from app.database.session import get_db
from app.main import app
from app.models.document import Document, DocumentChunk


@pytest.fixture(scope="session")
def test_engine():
    config = dotenv_values("infrastructure/.env.local")

    test_database = "documind_test"

    assert config["POSTGRES_DB"] != test_database

    url = URL.create(
        drivername="postgresql+psycopg",
        username=config["POSTGRES_USER"],
        password=config["POSTGRES_PASSWORD"],
        host="127.0.0.1",
        port=5434,
        database=test_database,
    )

    engine = create_engine(
        url,
        pool_pre_ping=True,
        echo=False,
    )

    try:
        with engine.connect() as connection:
            actual_database = connection.execute(
                text("SELECT current_database()")
            ).scalar()

            assert actual_database == test_database

        Base.metadata.create_all(engine)

        yield engine

    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session

    finally:
        session.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()


@pytest.fixture(autouse=True)
def override_document_database(request):
    if request.node.path.name not in {"test_documents.py", "test_persistent_api.py"}:
        yield
        return

    session = request.getfixturevalue("db_session")

    def override_get_db():
        yield session

    previous_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

# Isolated cache dependency for automated tests
from app.cache.redis_cache import get_cache
from app.cache.memory_cache import MemoryCache


@pytest.fixture(autouse=True)
def isolated_document_cache():
    cache = MemoryCache()

    missing = object()
    previous = app.dependency_overrides.get(
        get_cache, missing
    )

    app.dependency_overrides[get_cache] = lambda: cache

    try:
        yield cache
    finally:
        cache.close()

        if previous is missing:
            app.dependency_overrides.pop(
                get_cache, None
            )
        else:
            app.dependency_overrides[get_cache] = previous
