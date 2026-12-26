"""Keep privileged and production settings out of the test and migration paths."""

from secrets import token_urlsafe

import pytest
from pydantic import ValidationError

from app.config import load_settings, settings
from app.database.connection import engine
from app.database.profiles import MigrationDatabase
from app.database.profiles import TestDatabase as IsolatedDatabase


@pytest.mark.parametrize(
    "profile, user",
    [(MigrationDatabase, "warehouse_migration"), (IsolatedDatabase, "warehouse_test")],
)
def test_profiles_require_separate_secrets(monkeypatch, profile, user):
    for prefix in ("TEST_DB_", "MIGRATION_DB_"):
        monkeypatch.delenv(prefix + "PASSWORD", raising=False)
    monkeypatch.setenv("DB_PASSWORD", token_urlsafe(30))
    fields = {
        "_env_file": None,
        "host": "127.0.0.1",
        "port": 3306,
        "name": "warehouse_security_test_abc",
        "user": user,
    }
    with pytest.raises(ValidationError):
        profile(**fields)
    secret = token_urlsafe(32)
    config = profile(**fields, password=secret)
    assert secret not in repr(config) + config.model_dump_json()
    for wrong in ("root", "warehouse_app"):
        with pytest.raises(ValidationError) as error:
            profile(**{**fields, "user": wrong}, password=secret)
        assert secret not in str(error.value)


@pytest.mark.parametrize(
    "key,value",
    [
        ("TEST_DB_HOST", "remote.invalid"),
        ("TEST_DB_USER", "warehouse_migration"),
        ("TEST_DB_NAME", "warehouse_intelligence"),
        ("TEST_DB_PASSWORD", "  "),
    ],
)
def test_unsafe_test_settings_fail_closed(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError):
        load_settings()


def test_suite_uses_dedicated_db_even_with_ambient_runtime_settings(monkeypatch):
    monkeypatch.setenv("DB_USER", "root")
    monkeypatch.setenv("DB_NAME", "warehouse_intelligence")
    target = IsolatedDatabase()
    assert load_settings().DB_USER == target.user == "warehouse_test"
    assert load_settings().DB_NAME == target.name == settings.DB_NAME
    with engine.connect() as connection:
        identity, database = connection.exec_driver_sql(
            "SELECT CURRENT_USER(), DATABASE()"
        ).one()
        assert identity == "warehouse_test@127.0.0.1"
        assert database == target.name
