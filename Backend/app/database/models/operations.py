from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.models.user import utc_now


class Record:
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Owned:
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)


class Facility(Record, Owned, Base):
    __tablename__ = "warehouses"
    __table_args__ = (
        UniqueConstraint("owner_id", "name"),
        CheckConstraint(
            "capacity > 0 AND used >= 0 AND used <= capacity", name="ck_warehouse_area"
        ),
    )
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(500))
    address: Mapped[str | None] = mapped_column(String(255))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(100), default="India")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    google_place_id: Mapped[str | None] = mapped_column(String(255), index=True)
    location_category: Mapped[str | None] = mapped_column(
        String(100), default="Existing warehouse"
    )
    warehouse_type: Mapped[str | None] = mapped_column(String(60), default="Ambient")
    monthly_rental_cost_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    availability_status: Mapped[str | None] = mapped_column(String(40))
    data_source: Mapped[str | None] = mapped_column(String(50), default="application")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    capacity: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    used: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    version: Mapped[int] = mapped_column(default=1)


class Inventory(Record, Base):
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("facility_id", "name"),
        CheckConstraint(
            "quantity >= 0 AND reorder >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= quantity AND min_stock_level >= 0 AND reorder_quantity > 0",
            name="ck_stock_levels",
        ),
    )
    facility_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    proposal_id: Mapped[int | None] = mapped_column(
        ForeignKey("warehouse_proposals.id", name="fk_inventory_proposal"), index=True
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", name="fk_inventory_product"), index=True
    )
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_inventory_company"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int]
    reserved_quantity: Mapped[int] = mapped_column(default=0)
    min_stock_level: Mapped[int] = mapped_column(default=10)
    reorder: Mapped[int]
    reorder_quantity: Mapped[int] = mapped_column(default=50)
    archived_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
    version: Mapped[int] = mapped_column(default=1)

    @property
    def available_quantity(self) -> int:
        return max(0, int(self.quantity) - int(self.reserved_quantity or 0))


class StockMovement(Record, Base):
    __tablename__ = "stock_movements"
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory.id"), index=True)
    item: Mapped[Inventory] = relationship()
    delta: Mapped[int]


class Supplier(Record, Owned, Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(255))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(100), default="India")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    google_place_id: Mapped[str | None] = mapped_column(String(255))
    location_category: Mapped[str | None] = mapped_column(
        String(100), default="Supplier location"
    )
    data_source: Mapped[str | None] = mapped_column(String(50), default="application")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(default=1)


class PurchaseOrder(Record, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND price > 0", name="ck_order_value"),
    )
    facility_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    product: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int]
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(24), default="Pending")


class CompanyRequest(Record, Owned, Base):
    __tablename__ = "company_requests"
    __table_args__ = (CheckConstraint("capacity > 0", name="ck_request_area"),)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    company: Mapped[str] = mapped_column(String(160))
    service: Mapped[str] = mapped_column(String(80))
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(100), default="India")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    google_place_id: Mapped[str | None] = mapped_column(String(255))
    preferred_radius_km: Mapped[int | None]
    capacity: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    storage: Mapped[str] = mapped_column(String(60))
    notes: Mapped[str] = mapped_column(String(500))
    product_category: Mapped[str | None] = mapped_column(String(120))
    expected_units: Mapped[int | None]
    preferred_budget_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    transport: Mapped[str | None] = mapped_column(String(500))
    instructions: Mapped[str | None] = mapped_column(String(500))
    reviewed_at: Mapped[datetime | None]
    decided_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(24), default="Submitted")


class CoordinatorRun(Record, Base):
    __tablename__ = "coordinator_runs"
    company_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("company_requests.id"), index=True
    )
    status: Mapped[str] = mapped_column(String(24))
    weights: Mapped[dict] = mapped_column(JSON)
    agent_statuses: Mapped[list] = mapped_column(JSON)
    recommendations: Mapped[list] = mapped_column(JSON)
    summary: Mapped[dict] = mapped_column(JSON)


class WarehouseProposal(Record, Base):
    __tablename__ = "warehouse_proposals"
    request_id: Mapped[int] = mapped_column(
        ForeignKey("company_requests.id"), unique=True
    )
    facility_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    analysis: Mapped[dict] = mapped_column(JSON)
    terms: Mapped[str] = mapped_column(String(500))
    published_at: Mapped[datetime | None]
    answered_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(24), default="Draft")


class WarehouseActivity(Record, Owned, Base):
    __tablename__ = "warehouse_activities"
    label: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str] = mapped_column(String(360))
    page: Mapped[str] = mapped_column(String(24))
    seen: Mapped[bool] = mapped_column(default=False)
