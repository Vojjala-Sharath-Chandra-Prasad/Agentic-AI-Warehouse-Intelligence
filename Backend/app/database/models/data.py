from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.models.operations import Owned, Record
from app.database.models.user import utc_now


class DataRecord(Record, Owned, Base):
    __tablename__ = "collection_records"
    __table_args__ = (UniqueConstraint("owner_id", "dataset", "reference"),)
    dataset: Mapped[str] = mapped_column(String(32))
    reference: Mapped[str] = mapped_column(String(160))
    payload: Mapped[dict] = mapped_column(JSON)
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
    version: Mapped[int] = mapped_column(default=1)


class DataUpload(Record, Owned, Base):
    __tablename__ = "collection_uploads"
    __table_args__ = (Index("ix_upload_history", "owner_id", "dataset", "id"),)
    dataset: Mapped[str] = mapped_column(String(32))
    filename: Mapped[str] = mapped_column(String(255))
    size: Mapped[int]
    count: Mapped[int]


class LogisticsServiceRecord(Record, Owned, Base):
    __tablename__ = "logistics_services"
    __table_args__ = (
        CheckConstraint(
            "(latitude IS NULL OR (latitude >= -90 AND latitude <= 90)) AND "
            "(longitude IS NULL OR (longitude >= -180 AND longitude <= 180))",
            name="ck_logistics_service_coords",
        ),
    )
    service_name: Mapped[str] = mapped_column(String(150))
    service_category: Mapped[str] = mapped_column(String(100), index=True)
    address: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(100), index=True)
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(100), default="India")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    google_place_id: Mapped[str | None] = mapped_column(String(255), index=True)
    location_category: Mapped[str | None] = mapped_column(
        String(100), default="Logistics service"
    )
    data_source: Mapped[str | None] = mapped_column(String(50), default="application")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    contact_phone: Mapped[str | None] = mapped_column(String(24))
    facility_id: Mapped[int | None] = mapped_column(
        ForeignKey("warehouses.id", ondelete="SET NULL"), index=True
    )


class MapsUsageCounter(Base):
    __tablename__ = "maps_usage_counters"
    __table_args__ = (
        UniqueConstraint("usage_date", "service_name", name="uq_maps_usage_day_svc"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    usage_date: Mapped[date] = mapped_column(Date, index=True)
    service_name: Mapped[str] = mapped_column(String(32))
    request_count: Mapped[int] = mapped_column(default=0)
    error_count: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
