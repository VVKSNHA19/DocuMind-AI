from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session


def test_transaction_isolation(test_engine):
    table_name = "isolation_probe_" + uuid4().hex

    with test_engine.connect() as connection:
        database = connection.execute(
            text("SELECT current_database()")
        ).scalar()

        assert database == "documind_test"

        connection.rollback()

        transaction = connection.begin()

        session = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        )

        try:
            session.execute(
                text(
                    f"CREATE TABLE {table_name} "
                    "(id INTEGER PRIMARY KEY)"
                )
            )

            session.execute(
                text(
                    f"INSERT INTO {table_name} "
                    "VALUES (1)"
                )
            )

            session.commit()

            count = session.execute(
                text(f"SELECT COUNT(*) FROM {table_name}")
            ).scalar()

            assert count == 1

            print("Internal session commit: PASSED")

        finally:
            session.close()

            if transaction.is_active:
                transaction.rollback()

    with test_engine.connect() as connection:
        result = connection.execute(
            text("SELECT to_regclass(:name)"),
            {"name": table_name},
        ).scalar()

        assert result is None

    print("Outer transaction rollback: PASSED")
    print("Automatic test cleanup: PASSED")
    print("Database isolation: PASSED")
