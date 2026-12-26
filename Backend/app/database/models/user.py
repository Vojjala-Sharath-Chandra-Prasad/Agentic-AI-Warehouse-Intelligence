from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import JSON, BigInteger, Boolean, Enum, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    # MySQL DATETIME stores naive UTC. Convert to aware UTC at the API boundary.
    return datetime.now(UTC).replace(tzinfo=None)


class Role(StrEnum):
    company = "company"
    supplier = "supplier"
    warehouse = "warehouse"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    username: Mapped[str] = mapped_column(String(40), unique=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    phone: Mapped[str | None] = mapped_column(String(16))
    # Profiles created before revision 0002 may not have business details.
    organization_name: Mapped[str | None] = mapped_column(String(160))
    address: Mapped[str | None] = mapped_column(String(500))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(100), default="India")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    google_place_id: Mapped[str | None] = mapped_column(String(255), index=True)
    location_category: Mapped[str | None] = mapped_column(String(100))
    data_source: Mapped[str | None] = mapped_column(String(50), default="application")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    business_type: Mapped[str | None] = mapped_column(String(100))
    warehouse_capacity_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    product_categories: Mapped[list[str] | None] = mapped_column(
        JSON(none_as_null=True)
    )
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.company)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # A null deadline means the session remains valid until revoked.
    expires_at: Mapped[datetime | None] = mapped_column(index=True)
