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


class Product(Record, Owned, Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("owner_id", "sku", name="uq_product_owner_sku"),
        CheckConstraint("unit_price_inr >= 0", name="ck_product_price"),
    )
    sku: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(100), index=True)
    description: Mapped[str | None] = mapped_column(String(500))
    length_cm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    width_cm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    handling_type: Mapped[str] = mapped_column(String(40), default="Standard")
    unit: Mapped[str] = mapped_column(String(32), default="Units")
    unit_price_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00")
    )
    status: Mapped[str] = mapped_column(String(24), default="Active", index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
    version: Mapped[int] = mapped_column(default=1)


class StockTransaction(Record, Owned, Base):
    __tablename__ = "stock_transactions"
    __table_args__ = (
        UniqueConstraint(
            "owner_id", "idempotency_key", name="uq_stock_tx_idempotency"
        ),
        Index("ix_stock_tx_inventory_time", "inventory_id", "created_at"),
    )
    inventory_id: Mapped[int] = mapped_column(ForeignKey("inventory.id"), index=True)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id"), index=True
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    transaction_type: Mapped[str] = mapped_column(String(24), index=True)
    quantity: Mapped[int]
    previous_stock: Mapped[int]
    updated_stock: Mapped[int]
    reference_id: Mapped[str | None] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    reason: Mapped[str | None] = mapped_column(String(300))
    performed_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)


class SupplierProfile(Record, Base):
    __tablename__ = "supplier_profiles"
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(100), default="Chennai")
    address: Mapped[str | None] = mapped_column(String(255))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(100), default="India")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    google_place_id: Mapped[str | None] = mapped_column(String(255), index=True)
    location_category: Mapped[str | None] = mapped_column(
        String(100), default="Supplier location"
    )
    data_source: Mapped[str | None] = mapped_column(String(50), default="application")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str] = mapped_column(String(120), default="Packaging")
    contact_email: Mapped[str | None] = mapped_column(String(254))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class SupplierCatalogItem(Record, Base):
    __tablename__ = "supplier_catalog_items"
    __table_args__ = (
        UniqueConstraint(
            "supplier_profile_id", "sku", name="uq_supplier_catalog_sku"
        ),
        CheckConstraint(
            "unit_price_inr >= 0 AND available_quantity >= 0 AND lead_time_days >= 1",
            name="ck_supplier_catalog_vals",
        ),
    )
    supplier_profile_id: Mapped[int] = mapped_column(
        ForeignKey("supplier_profiles.id", ondelete="CASCADE"), index=True
    )
    sku: Mapped[str] = mapped_column(String(64))
    product_name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(100), default="General")
    unit_price_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    available_quantity: Mapped[int] = mapped_column(default=0)
    unit: Mapped[str] = mapped_column(String(32), default="Units")
    lead_time_days: Mapped[int] = mapped_column(default=3)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
    version: Mapped[int] = mapped_column(default=1)


class PurchaseRequest(Record, Owned, Base):
    __tablename__ = "purchase_requests"
    __table_args__ = (
        CheckConstraint("total_estimated_cost >= 0", name="ck_pr_total_cost"),
        Index("ix_pr_supplier_status", "supplier_profile_id", "status"),
    )
    request_number: Mapped[str] = mapped_column(String(40), unique=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("suppliers.id"), index=True
    )
    supplier_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("supplier_profiles.id"), index=True
    )
    supplier_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    supplier_name: Mapped[str] = mapped_column(String(160))
    request_date: Mapped[datetime] = mapped_column(default=utc_now)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    total_estimated_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00")
    )
    status: Mapped[str] = mapped_column(String(24), default="Pending", index=True)
    remarks: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
    version: Mapped[int] = mapped_column(default=1)


class PurchaseRequestItem(Record, Base):
    __tablename__ = "purchase_request_items"
    __table_args__ = (
        CheckConstraint(
            "requested_quantity > 0 AND received_quantity >= 0 AND received_quantity <= requested_quantity AND unit_price_inr >= 0",
            name="ck_pr_item_qty",
        ),
    )
    purchase_request_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_requests.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id"), index=True
    )
    inventory_id: Mapped[int | None] = mapped_column(
        ForeignKey("inventory.id"), index=True
    )
    catalog_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("supplier_catalog_items.id"), index=True
    )
    product_name: Mapped[str] = mapped_column(String(160))
    sku: Mapped[str] = mapped_column(String(64))
    requested_quantity: Mapped[int]
    received_quantity: Mapped[int] = mapped_column(default=0)
    unit_price_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00")
    )


class SupplierDelivery(Record, Base):
    __tablename__ = "supplier_deliveries"
    purchase_request_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_requests.id", ondelete="CASCADE"), index=True
    )
    supplier_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    dispatch_reference: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(24), default="Dispatched")
    dispatched_at: Mapped[datetime] = mapped_column(default=utc_now)
    confirmed_at: Mapped[datetime | None]
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(String(300))


class DeliveryItem(Record, Base):
    __tablename__ = "delivery_items"
    __table_args__ = (
        CheckConstraint(
            "dispatched_quantity > 0 AND received_quantity >= 0",
            name="ck_delivery_item_qty",
        ),
    )
    delivery_id: Mapped[int] = mapped_column(
        ForeignKey("supplier_deliveries.id", ondelete="CASCADE"), index=True
    )
    purchase_request_item_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_request_items.id", ondelete="CASCADE"), index=True
    )
    dispatched_quantity: Mapped[int]
    received_quantity: Mapped[int] = mapped_column(default=0)


class StockAlert(Record, Owned, Base):
    __tablename__ = "stock_alerts"
    __table_args__ = (
        Index("ix_stock_alert_status", "owner_id", "status", "alert_type"),
    )
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    inventory_id: Mapped[int] = mapped_column(ForeignKey("inventory.id"), index=True)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id"), index=True
    )
    alert_type: Mapped[str] = mapped_column(String(24))
    severity: Mapped[str] = mapped_column(String(16))
    available_quantity: Mapped[int]
    reorder_level: Mapped[int]
    recommended_quantity: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(16), default="Open")
    message: Mapped[str] = mapped_column(String(300))
    resolved_at: Mapped[datetime | None]


class InventoryAuditLog(Record, Owned, Base):
    __tablename__ = "inventory_audit_logs"
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(48), index=True)
    entity_id: Mapped[int]
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON)
