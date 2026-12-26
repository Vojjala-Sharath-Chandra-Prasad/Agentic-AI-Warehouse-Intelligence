"""google maps location fields, registered logistics services, and maps usage counters

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-19 11:05:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def _add_location_columns(table: str, *, include_address: bool = True, default_category: str | None = None) -> None:
    if include_address:
        op.add_column(table, sa.Column("address", sa.String(length=255), nullable=True))
    op.add_column(table, sa.Column("state", sa.String(length=100), nullable=True))
    op.add_column(table, sa.Column("postal_code", sa.String(length=20), nullable=True))
    op.add_column(
        table,
        sa.Column("country", sa.String(length=100), nullable=True, server_default="India"),
    )
    op.add_column(table, sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True))
    op.add_column(table, sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True))
    op.add_column(table, sa.Column("google_place_id", sa.String(length=255), nullable=True))
    op.add_column(
        table,
        sa.Column(
            "location_category",
            sa.String(length=100),
            nullable=True,
            server_default=default_category,
        ),
    )
    op.add_column(
        table,
        sa.Column("data_source", sa.String(length=50), nullable=True, server_default="application"),
    )
    op.add_column(
        table,
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def _drop_location_columns(table: str, *, include_address: bool = True) -> None:
    for col in (
        "is_demo",
        "data_source",
        "location_category",
        "google_place_id",
        "longitude",
        "latitude",
        "country",
        "postal_code",
        "state",
    ):
        op.drop_column(table, col)
    if include_address:
        op.drop_column(table, "address")


def upgrade() -> None:
    op.add_column("users", sa.Column("city", sa.String(length=100), nullable=True))
    _add_location_columns("users", include_address=False)
    op.create_index("ix_users_city", "users", ["city"])
    op.create_index("ix_users_google_place_id", "users", ["google_place_id"])
    op.create_check_constraint(
        "ck_users_coords",
        "users",
        "(latitude IS NULL OR (latitude >= -90 AND latitude <= 90)) AND "
        "(longitude IS NULL OR (longitude >= -180 AND longitude <= 180))",
    )

    _add_location_columns("warehouses", include_address=True, default_category="Existing warehouse")
    op.add_column(
        "warehouses",
        sa.Column("warehouse_type", sa.String(length=60), nullable=True, server_default="Ambient"),
    )
    op.add_column(
        "warehouses",
        sa.Column("monthly_rental_cost_inr", sa.Numeric(precision=12, scale=2), nullable=True),
    )
    op.add_column("warehouses", sa.Column("availability_status", sa.String(length=40), nullable=True))
    op.create_index("ix_warehouses_google_place_id", "warehouses", ["google_place_id"])
    op.create_check_constraint(
        "ck_warehouses_coords",
        "warehouses",
        "(latitude IS NULL OR (latitude >= -90 AND latitude <= 90)) AND "
        "(longitude IS NULL OR (longitude >= -180 AND longitude <= 180))",
    )

    _add_location_columns("suppliers", include_address=True, default_category="Supplier location")
    op.create_check_constraint(
        "ck_suppliers_coords",
        "suppliers",
        "(latitude IS NULL OR (latitude >= -90 AND latitude <= 90)) AND "
        "(longitude IS NULL OR (longitude >= -180 AND longitude <= 180))",
    )

    _add_location_columns("supplier_profiles", include_address=True, default_category="Supplier location")
    op.create_index("ix_supplier_profiles_google_place_id", "supplier_profiles", ["google_place_id"])
    op.create_check_constraint(
        "ck_supplier_profiles_coords",
        "supplier_profiles",
        "(latitude IS NULL OR (latitude >= -90 AND latitude <= 90)) AND "
        "(longitude IS NULL OR (longitude >= -180 AND longitude <= 180))",
    )

    op.add_column("company_requests", sa.Column("state", sa.String(length=100), nullable=True))
    op.add_column("company_requests", sa.Column("postal_code", sa.String(length=20), nullable=True))
    op.add_column(
        "company_requests",
        sa.Column("country", sa.String(length=100), nullable=True, server_default="India"),
    )
    op.add_column("company_requests", sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True))
    op.add_column("company_requests", sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True))
    op.add_column("company_requests", sa.Column("google_place_id", sa.String(length=255), nullable=True))
    op.add_column("company_requests", sa.Column("preferred_radius_km", sa.Integer(), nullable=True))

    op.add_column("collection_records", sa.Column("city", sa.String(length=100), nullable=True))
    _add_location_columns("collection_records", include_address=False)
    op.create_index("ix_collection_records_city", "collection_records", ["city"])
    op.create_index("ix_collection_records_google_place_id", "collection_records", ["google_place_id"])

    op.create_table(
        "logistics_services",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("service_name", sa.String(length=150), nullable=False),
        sa.Column("service_category", sa.String(length=100), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("postal_code", sa.String(length=20), nullable=True),
        sa.Column("country", sa.String(length=100), nullable=True, server_default="India"),
        sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("google_place_id", sa.String(length=255), nullable=True),
        sa.Column("location_category", sa.String(length=100), nullable=True, server_default="Logistics service"),
        sa.Column("data_source", sa.String(length=50), nullable=True, server_default="application"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("contact_phone", sa.String(length=24), nullable=True),
        sa.Column("facility_id", sa.BigInteger(), sa.ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "(latitude IS NULL OR (latitude >= -90 AND latitude <= 90)) AND "
            "(longitude IS NULL OR (longitude >= -180 AND longitude <= 180))",
            name="ck_logistics_service_coords",
        ),
    )
    op.create_index("ix_logistics_services_owner_id", "logistics_services", ["owner_id"])
    op.create_index("ix_logistics_services_category", "logistics_services", ["service_category"])
    op.create_index("ix_logistics_services_city", "logistics_services", ["city"])
    op.create_index("ix_logistics_services_place_id", "logistics_services", ["google_place_id"])
    op.create_index("ix_logistics_services_facility_id", "logistics_services", ["facility_id"])

    op.create_table(
        "maps_usage_counters",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("service_name", sa.String(length=32), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("usage_date", "service_name", name="uq_maps_usage_day_svc"),
    )
    op.create_index("ix_maps_usage_counters_date", "maps_usage_counters", ["usage_date"])


def downgrade() -> None:
    op.drop_table("maps_usage_counters")
    op.drop_table("logistics_services")

    op.drop_index("ix_collection_records_google_place_id", table_name="collection_records")
    op.drop_index("ix_collection_records_city", table_name="collection_records")
    _drop_location_columns("collection_records", include_address=False)
    op.drop_column("collection_records", "city")

    for col in ("preferred_radius_km", "google_place_id", "longitude", "latitude", "country", "postal_code", "state"):
        op.drop_column("company_requests", col)

    op.drop_constraint("ck_supplier_profiles_coords", "supplier_profiles", type_="check")
    op.drop_index("ix_supplier_profiles_google_place_id", table_name="supplier_profiles")
    _drop_location_columns("supplier_profiles", include_address=True)

    op.drop_constraint("ck_suppliers_coords", "suppliers", type_="check")
    _drop_location_columns("suppliers", include_address=True)

    op.drop_constraint("ck_warehouses_coords", "warehouses", type_="check")
    op.drop_index("ix_warehouses_google_place_id", table_name="warehouses")
    for col in ("availability_status", "monthly_rental_cost_inr", "warehouse_type"):
        op.drop_column("warehouses", col)
    _drop_location_columns("warehouses", include_address=True)

    op.drop_constraint("ck_users_coords", "users", type_="check")
    op.drop_index("ix_users_google_place_id", table_name="users")
    op.drop_index("ix_users_city", table_name="users")
    _drop_location_columns("users", include_address=False)
    op.drop_column("users", "city")
