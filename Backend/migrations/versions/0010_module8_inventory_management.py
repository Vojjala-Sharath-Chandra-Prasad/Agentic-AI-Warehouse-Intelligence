"""module 8 inventory management tables

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-17 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create normalized Module 8 inventory, supplier catalog, purchase request, and audit tables."""
    op.create_table(
        "products",
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("length_cm", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("width_cm", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("height_cm", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("weight_kg", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("unit_price_inr", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("unit_price_inr >= 0", name="ck_product_price"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "sku", name="uq_product_owner_sku"),
    )
    op.create_index(op.f("ix_products_category"), "products", ["category"], unique=False)
    op.create_index(op.f("ix_products_deleted_at"), "products", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_products_owner_id"), "products", ["owner_id"], unique=False)
    op.create_index(op.f("ix_products_status"), "products", ["status"], unique=False)

    op.create_table(
        "supplier_profiles",
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("contact_email", sa.String(length=254), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(op.f("ix_supplier_profiles_user_id"), "supplier_profiles", ["user_id"], unique=True)

    op.create_table(
        "supplier_catalog_items",
        sa.Column("supplier_profile_id", sa.BigInteger(), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("product_name", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("unit_price_inr", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("available_quantity", sa.Integer(), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "unit_price_inr >= 0 AND available_quantity >= 0 AND lead_time_days >= 1",
            name="ck_supplier_catalog_vals",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_profile_id"], ["supplier_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("supplier_profile_id", "sku", name="uq_supplier_catalog_sku"),
    )
    op.create_index(
        op.f("ix_supplier_catalog_items_supplier_profile_id"),
        "supplier_catalog_items",
        ["supplier_profile_id"],
        unique=False,
    )

    op.add_column("inventory", sa.Column("product_id", sa.BigInteger(), nullable=True))
    op.add_column("inventory", sa.Column("company_id", sa.BigInteger(), nullable=True))
    op.add_column(
        "inventory",
        sa.Column("reserved_quantity", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "inventory",
        sa.Column("min_stock_level", sa.Integer(), server_default="10", nullable=False),
    )
    op.add_column(
        "inventory",
        sa.Column("reorder_quantity", sa.Integer(), server_default="50", nullable=False),
    )
    op.add_column(
        "inventory",
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_inventory_product", "inventory", "products", ["product_id"], ["id"]
    )
    op.create_foreign_key(
        "fk_inventory_company", "inventory", "users", ["company_id"], ["id"]
    )
    op.create_index(op.f("ix_inventory_product_id"), "inventory", ["product_id"], unique=False)
    op.create_index(op.f("ix_inventory_company_id"), "inventory", ["company_id"], unique=False)

    op.create_table(
        "stock_transactions",
        sa.Column("inventory_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=True),
        sa.Column("warehouse_id", sa.BigInteger(), nullable=False),
        sa.Column("transaction_type", sa.String(length=24), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("previous_stock", sa.Integer(), nullable=False),
        sa.Column("updated_stock", sa.Integer(), nullable=False),
        sa.Column("reference_id", sa.String(length=80), nullable=True),
        sa.Column("idempotency_key", sa.String(length=80), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("performed_by", sa.BigInteger(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["inventory_id"], ["inventory.id"]),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["performed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"]),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "idempotency_key", name="uq_stock_tx_idempotency"),
    )
    op.create_index("ix_stock_tx_inventory_time", "stock_transactions", ["inventory_id", "created_at"], unique=False)
    op.create_index(op.f("ix_stock_transactions_inventory_id"), "stock_transactions", ["inventory_id"], unique=False)
    op.create_index(op.f("ix_stock_transactions_owner_id"), "stock_transactions", ["owner_id"], unique=False)
    op.create_index(op.f("ix_stock_transactions_product_id"), "stock_transactions", ["product_id"], unique=False)
    op.create_index(op.f("ix_stock_transactions_warehouse_id"), "stock_transactions", ["warehouse_id"], unique=False)
    op.create_index(op.f("ix_stock_transactions_transaction_type"), "stock_transactions", ["transaction_type"], unique=False)

    op.create_table(
        "purchase_requests",
        sa.Column("request_number", sa.String(length=40), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), nullable=True),
        sa.Column("supplier_profile_id", sa.BigInteger(), nullable=True),
        sa.Column("supplier_user_id", sa.BigInteger(), nullable=True),
        sa.Column("supplier_name", sa.String(length=160), nullable=False),
        sa.Column("request_date", sa.DateTime(), nullable=False),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("total_estimated_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("remarks", sa.String(length=500), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("total_estimated_cost >= 0", name="ck_pr_total_cost"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"]),
        sa.ForeignKeyConstraint(["supplier_profile_id"], ["supplier_profiles.id"]),
        sa.ForeignKeyConstraint(["supplier_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_number"),
    )
    op.create_index("ix_pr_supplier_status", "purchase_requests", ["supplier_profile_id", "status"], unique=False)
    op.create_index(op.f("ix_purchase_requests_owner_id"), "purchase_requests", ["owner_id"], unique=False)
    op.create_index(op.f("ix_purchase_requests_status"), "purchase_requests", ["status"], unique=False)
    op.create_index(op.f("ix_purchase_requests_supplier_user_id"), "purchase_requests", ["supplier_user_id"], unique=False)
    op.create_index(op.f("ix_purchase_requests_warehouse_id"), "purchase_requests", ["warehouse_id"], unique=False)

    op.create_table(
        "purchase_request_items",
        sa.Column("purchase_request_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=True),
        sa.Column("inventory_id", sa.BigInteger(), nullable=True),
        sa.Column("catalog_item_id", sa.BigInteger(), nullable=True),
        sa.Column("product_name", sa.String(length=160), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("received_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_inr", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "requested_quantity > 0 AND received_quantity >= 0 AND received_quantity <= requested_quantity AND unit_price_inr >= 0",
            name="ck_pr_item_qty",
        ),
        sa.ForeignKeyConstraint(["catalog_item_id"], ["supplier_catalog_items.id"]),
        sa.ForeignKeyConstraint(["inventory_id"], ["inventory.id"]),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"]),
        sa.ForeignKeyConstraint(["purchase_request_id"], ["purchase_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_purchase_request_items_purchase_request_id"), "purchase_request_items", ["purchase_request_id"], unique=False)

    op.create_table(
        "supplier_deliveries",
        sa.Column("purchase_request_id", sa.BigInteger(), nullable=False),
        sa.Column("supplier_user_id", sa.BigInteger(), nullable=True),
        sa.Column("dispatch_reference", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("confirmed_by", sa.BigInteger(), nullable=True),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["confirmed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["purchase_request_id"], ["purchase_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["supplier_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_supplier_deliveries_purchase_request_id"), "supplier_deliveries", ["purchase_request_id"], unique=False)

    op.create_table(
        "delivery_items",
        sa.Column("delivery_id", sa.BigInteger(), nullable=False),
        sa.Column("purchase_request_item_id", sa.BigInteger(), nullable=False),
        sa.Column("dispatched_quantity", sa.Integer(), nullable=False),
        sa.Column("received_quantity", sa.Integer(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "dispatched_quantity > 0 AND received_quantity >= 0",
            name="ck_delivery_item_qty",
        ),
        sa.ForeignKeyConstraint(["delivery_id"], ["supplier_deliveries.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["purchase_request_item_id"], ["purchase_request_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_delivery_items_delivery_id"), "delivery_items", ["delivery_id"], unique=False)

    op.create_table(
        "stock_alerts",
        sa.Column("warehouse_id", sa.BigInteger(), nullable=False),
        sa.Column("inventory_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=True),
        sa.Column("alert_type", sa.String(length=24), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("available_quantity", sa.Integer(), nullable=False),
        sa.Column("reorder_level", sa.Integer(), nullable=False),
        sa.Column("recommended_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("message", sa.String(length=300), nullable=False),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["inventory_id"], ["inventory.id"]),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"]),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stock_alert_status", "stock_alerts", ["owner_id", "status", "alert_type"], unique=False)

    op.create_table(
        "inventory_audit_logs",
        sa.Column("actor_id", sa.BigInteger(), nullable=False),
        sa.Column("entity_type", sa.String(length=48), nullable=False),
        sa.Column("entity_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_inventory_audit_logs_owner_id"), "inventory_audit_logs", ["owner_id"], unique=False)


def downgrade() -> None:
    """Drop Module 8 inventory management extensions and tables."""
    op.drop_index(op.f("ix_inventory_audit_logs_owner_id"), table_name="inventory_audit_logs")
    op.drop_table("inventory_audit_logs")
    op.drop_index("ix_stock_alert_status", table_name="stock_alerts")
    op.drop_table("stock_alerts")
    op.drop_index(op.f("ix_delivery_items_delivery_id"), table_name="delivery_items")
    op.drop_table("delivery_items")
    op.drop_index(op.f("ix_supplier_deliveries_purchase_request_id"), table_name="supplier_deliveries")
    op.drop_table("supplier_deliveries")
    op.drop_index(op.f("ix_purchase_request_items_purchase_request_id"), table_name="purchase_request_items")
    op.drop_table("purchase_request_items")
    op.drop_index(op.f("ix_purchase_requests_warehouse_id"), table_name="purchase_requests")
    op.drop_index(op.f("ix_purchase_requests_supplier_user_id"), table_name="purchase_requests")
    op.drop_index(op.f("ix_purchase_requests_status"), table_name="purchase_requests")
    op.drop_index(op.f("ix_purchase_requests_owner_id"), table_name="purchase_requests")
    op.drop_index("ix_pr_supplier_status", table_name="purchase_requests")
    op.drop_table("purchase_requests")
    op.drop_index(op.f("ix_stock_transactions_transaction_type"), table_name="stock_transactions")
    op.drop_index(op.f("ix_stock_transactions_warehouse_id"), table_name="stock_transactions")
    op.drop_index(op.f("ix_stock_transactions_product_id"), table_name="stock_transactions")
    op.drop_index(op.f("ix_stock_transactions_owner_id"), table_name="stock_transactions")
    op.drop_index(op.f("ix_stock_transactions_inventory_id"), table_name="stock_transactions")
    op.drop_index("ix_stock_tx_inventory_time", table_name="stock_transactions")
    op.drop_table("stock_transactions")
    op.drop_index(op.f("ix_inventory_company_id"), table_name="inventory")
    op.drop_index(op.f("ix_inventory_product_id"), table_name="inventory")
    op.drop_constraint("fk_inventory_company", "inventory", type_="foreignkey")
    op.drop_constraint("fk_inventory_product", "inventory", type_="foreignkey")
    op.drop_column("inventory", "updated_at")
    op.drop_column("inventory", "reorder_quantity")
    op.drop_column("inventory", "min_stock_level")
    op.drop_column("inventory", "reserved_quantity")
    op.drop_column("inventory", "company_id")
    op.drop_column("inventory", "product_id")
    op.drop_index(op.f("ix_supplier_catalog_items_supplier_profile_id"), table_name="supplier_catalog_items")
    op.drop_table("supplier_catalog_items")
    op.drop_index(op.f("ix_supplier_profiles_user_id"), table_name="supplier_profiles")
    op.drop_table("supplier_profiles")
    op.drop_index(op.f("ix_products_status"), table_name="products")
    op.drop_index(op.f("ix_products_owner_id"), table_name="products")
    op.drop_index(op.f("ix_products_deleted_at"), table_name="products")
    op.drop_index(op.f("ix_products_category"), table_name="products")
    op.drop_table("products")
