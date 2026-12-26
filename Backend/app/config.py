import os
from pathlib import Path
from secrets import token_urlsafe

from dotenv import dotenv_values
from pydantic import Field, PrivateAttr, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


def _local_browser_maps_keys() -> set[str] | None:
    """Check every local Vite mode once when loading settings, without exporting values."""
    keys = set()
    frontend = BASE_DIR.parent / "Frontend"
    try:
        for path in (frontend / ".env", *frontend.glob(".env.*")):
            if path.name == ".env.example" or not path.is_file():
                continue
            values = dotenv_values(path, encoding="utf-8-sig", interpolate=False)
            # Vite also accepts backticks and inline comments without a space.
            raw = values.get("VITE_GOOGLE_MAPS_API_KEY") or ""
            key = raw.partition("#")[0].strip(" `\t\r\n")
            if "$" in key:
                # Vite may expand references across files. Never guess the result.
                return None
            if key:
                keys.add(key)
    except (OSError, UnicodeError):
        # Disable only server Maps if local browser configuration cannot be checked.
        return None
    return keys


class Settings(BaseSettings):
    # Application
    APP_NAME: str = (
        "Agentic AI Powered Warehouse Intelligence and Space Planning Platform"
    )
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "production"
    DEBUG: bool = False

    # API
    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8000
    API_PREFIX: str = "/api/v1"
    FRONTEND_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # MySQL
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_NAME: str = "warehouse_intelligence"
    DB_USER: str = Field(repr=False, exclude=True)
    DB_PASSWORD: str = Field(repr=False, exclude=True)

    # Only the local demo scripts use these. Normal API startup needs none of them.
    DEMO_PASSWORD: SecretStr | None = Field(default=None, repr=False, exclude=True)
    DEMO_WAREHOUSE_EMAIL: str = Field(default="", repr=False, exclude=True)
    DEMO_COMPANY_EMAIL: str = Field(default="", repr=False, exclude=True)
    DEMO_SUPPLIER_EMAIL: str = Field(default="", repr=False, exclude=True)

    # Faker
    FAKER_LOCALE: str = "en_IN"
    FAKER_SEED: int = 42
    FAKER_COUNTRY: str = "India"
    FAKER_REGION: str = "PAN_INDIA"
    FAKER_CURRENCY: str = "INR"
    FAKER_TIMEZONE: str = "Asia/Kolkata"
    FAKER_DATE_FORMAT: str = "%Y-%m-%d"
    FAKER_DATASET_MODE: str = "development"

    # Geospatial
    H3_RESOLUTION: int = 8

    # Optimization
    SOLVER_TIME_LIMIT: int = 30

    # Authentication
    JWT_SECRET_KEY: str = Field(default="", repr=False, exclude=True)
    JWT_ALGORITHM: str = "HS256"

    # Gmail SMTP & Password Reset OTP
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USE_TLS: bool = True
    SMTP_TIMEOUT_SECONDS: int = 15
    SMTP_USERNAME: str = Field(default="", repr=False, exclude=True)
    SMTP_PASSWORD: str = Field(default="", repr=False, exclude=True)
    SMTP_FROM_EMAIL: str = Field(default="", repr=False, exclude=True)
    SMTP_FROM_NAME: str = "Warehouse Intelligence"
    OTP_LENGTH: int = 6
    OTP_EXPIRE_MINUTES: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 60
    OTP_MAX_ATTEMPTS: int = 5
    OTP_MAX_RESENDS_WINDOW: int = 3
    OTP_RESEND_WINDOW_MINUTES: int = 15
    RESET_TOKEN_EXPIRE_MINUTES: int = 10

    # Agentic AI (Google Gemini)
    GEMINI_API_KEY: str = Field(default="", repr=False, exclude=True)
    GOOGLE_API_KEY: str = Field(default="", repr=False, exclude=True)
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    MAX_REPLAN_ATTEMPTS: int = 3

    # Google Maps Platform (server-side key only; never exposed to the browser)
    GOOGLE_MAPS_SERVER_API_KEY: str = Field(default="", repr=False, exclude=True)
    # Comparison only. Vite can also receive a browser key from the process environment.
    VITE_GOOGLE_MAPS_API_KEY: str = Field(default="", repr=False, exclude=True)
    _browser_maps_keys: set[str] | None = PrivateAttr(
        default_factory=_local_browser_maps_keys
    )
    # Retained for compatibility with existing settings overrides. Neither supplies a key.
    GOOGLE_MAPS_PLATFORM_API: str = Field(default="", repr=False, exclude=True)
    GOOGLE_MAPS_API_KEY: str = Field(default="", repr=False, exclude=True)
    GOOGLE_MAPS_ENABLE_PLACES: bool = True
    GOOGLE_MAPS_ENABLE_ROUTES: bool = True
    GOOGLE_MAPS_DAILY_PLACES_LIMIT: int = 500
    GOOGLE_MAPS_DAILY_ROUTES_LIMIT: int = 500
    GOOGLE_MAPS_RATE_LIMIT_PER_MINUTE: int = 30
    GOOGLE_MAPS_TIMEOUT_SECONDS: float = 8.0
    GOOGLE_MAPS_MAX_RETRIES: int = 2

    @property
    def local_development(self) -> bool:
        loopback = {"127.0.0.1", "localhost", "::1"}
        return (
            self.APP_ENV == "development"
            and self.DB_HOST in loopback
            and self.API_HOST in loopback
        )

    @field_validator("DB_USER", "DB_PASSWORD")
    @classmethod
    def required_database_setting(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A nonempty MySQL credential is required.")
        return value

    @model_validator(mode="after")
    def validate_authentication(self):
        if not self.local_development and (
            len(self.JWT_SECRET_KEY.strip()) < 32 or self.JWT_ALGORITHM != "HS256"
        ):
            raise ValueError("Configure a strong JWT_SECRET_KEY and HS256 before startup.")
        return self

    @property
    def gemini_key(self) -> str:
        """Return configured Gemini API key (prefers GEMINI_API_KEY over GOOGLE_API_KEY)."""
        return self.GEMINI_API_KEY.strip() or self.GOOGLE_API_KEY.strip()

    @property
    def google_maps_key(self) -> str:
        """Treat absent or browser-visible credentials as unconfigured in every environment."""
        key = self.GOOGLE_MAPS_SERVER_API_KEY.strip()
        if not key or key == self.VITE_GOOGLE_MAPS_API_KEY.strip():
            return ""
        if self._browser_maps_keys is None or key in self._browser_maps_keys:
            return ""
        return key

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
        hide_input_in_errors=True,
    )


def load_settings() -> Settings:
    if os.environ.get("WAREHOUSE_TEST_MODE") != "1":
        return Settings()

    # Test processes never load the application .env or use its service keys.
    from app.database.profiles import TestDatabase

    target = TestDatabase()
    return Settings(
        _env_file=None,
        APP_ENV="development",
        API_HOST="127.0.0.1",
        DB_HOST=target.host,
        DB_PORT=target.port,
        DB_NAME=target.name,
        DB_USER=target.user,
        DB_PASSWORD=target.password.get_secret_value(),
        JWT_SECRET_KEY=token_urlsafe(48),
        SMTP_USERNAME="", SMTP_PASSWORD="", SMTP_FROM_EMAIL="",
        GEMINI_API_KEY="", GOOGLE_API_KEY="", GOOGLE_MAPS_SERVER_API_KEY="",
    )


settings = load_settings()
