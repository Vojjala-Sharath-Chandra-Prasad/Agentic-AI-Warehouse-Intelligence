"""Separate MySQL configuration for offline tools and isolated tests."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND = Path(__file__).resolve().parents[2]


class DatabaseProfile(BaseSettings):
    model_config = SettingsConfigDict(
        env_file_encoding="utf-8-sig", hide_input_in_errors=True
    )
    host: str
    port: int = Field(ge=1, le=65535)
    name: str = Field(pattern=r"^[a-zA-Z0-9_]{1,64}$")
    user: str = Field(repr=False, exclude=True)
    password: SecretStr = Field(repr=False, exclude=True)

    @field_validator("password")
    @classmethod
    def nonempty_password(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("A dedicated database password is required.")
        return value


class TestDatabase(DatabaseProfile):
    model_config = SettingsConfigDict(
        env_prefix="TEST_DB_", env_file=BACKEND / ".env.test"
    )
    host: Literal["127.0.0.1"]
    user: Literal["warehouse_test"] = Field(repr=False, exclude=True)
    name: str = Field(pattern=r"^warehouse_security_test_[0-9a-f]{1,40}$")


class MigrationDatabase(DatabaseProfile):
    model_config = SettingsConfigDict(
        env_prefix="MIGRATION_DB_", env_file=BACKEND / ".env.migration"
    )
    user: Literal["warehouse_migration"] = Field(repr=False, exclude=True)

    def url(self) -> URL:
        return URL.create(
            "mysql+pymysql",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.name,
            query={"charset": "utf8mb4"},
        )
