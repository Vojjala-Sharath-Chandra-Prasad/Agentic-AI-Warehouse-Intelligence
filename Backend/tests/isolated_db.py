"""Exercise the migrated MySQL schema without committing test accounts."""

from contextlib import contextmanager
from threading import Lock

from sqlalchemy.orm import Session

from app.api.v1.auth import recovery_sessions
from app.config import settings
from app.database.connection import engine, get_db
from app.database.profiles import TestDatabase


@contextmanager
def isolated_database(app):
    target = TestDatabase()
    if (
        not settings.local_development
        or (engine.url.host, engine.url.port, engine.url.username, engine.url.database)
        != (target.host, target.port, target.user, target.name)
        or settings.DB_NAME != target.name
    ):
        raise RuntimeError("Refusing to test outside the dedicated local test database.")

    # Route commits release only their SAVEPOINT. The outer transaction rolls
    # back on exit or if the test server disconnects.
    with engine.connect() as connection:
        transaction = connection.begin()
        if connection.exec_driver_sql("SELECT EXISTS(SELECT 1 FROM users)").scalar():
            transaction.rollback()
            raise RuntimeError("The isolated test database must have no existing users.")
        lock = Lock()

        def test_db():
            with (
                lock,
                Session(
                    bind=connection, join_transaction_mode="create_savepoint"
                ) as db,
            ):
                yield db

        app.dependency_overrides[get_db] = test_db
        # Recovery tasks run after the HTTP response and need their own
        # short-lived session within the same rollback-only connection.
        app.dependency_overrides[recovery_sessions] = lambda: contextmanager(test_db)
        try:
            yield connection
        finally:
            app.dependency_overrides.pop(recovery_sessions, None)
            app.dependency_overrides.pop(get_db, None)
            transaction.rollback()
