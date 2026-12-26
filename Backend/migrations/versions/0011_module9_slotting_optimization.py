"""module 9 slotting and space optimization tables

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-17 20:30:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "products",
        "length_cm",
        existing_type=sa.Numeric(10, 2),
        nullable=True,
    )
    op.alter_column(
        "products",
        "width_cm",
        existing_type=sa.Numeric(10, 2),
        nullable=True,
    )
    op.alter_column(
        "products",
        "height_cm",
        existing_type=sa.Numeric(10, 2),
        nullable=True,
    )
    op.alter_column(
        "products",
        "weight_kg",
        existing_type=sa.Numeric(10, 2),
        nullable=True,
    )
    op.add_column(
        "products",
        sa.Column(
            "handling_type",
            sa.String(length=40),
            nullable=False,
            server_default="Standard",
        ),
    )

    op.create_table(
        "warehouse_layouts",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("layout_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("name", sa.String(length=140), nullable=False, server_default="Primary Floor Layout"),
        sa.Column("length_m", sa.Numeric(10, 2), nullable=False),
        sa.Column("width_m", sa.Numeric(10, 2), nullable=False),
        sa.Column("height_m", sa.Numeric(10, 2), nullable=False),
        sa.Column("total_floor_area_m2", sa.Numeric(12, 2), nullable=False),
        sa.Column("grid_rows", sa.Integer(), nullable=False, server_default="16"),
        sa.Column("grid_cols", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("receiving_x", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("receiving_y", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("dispatch_x", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("dispatch_y", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("blocked_cells", sa.JSON(), nullable=False),
        sa.Column("walkable_paths", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Active"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("warehouse_id", "layout_version", name="uq_layout_warehouse_version"),
        sa.CheckConstraint(
            "length_m > 0 AND width_m > 0 AND height_m > 0 AND grid_rows > 0 AND grid_cols > 0",
            name="ck_layout_dims",
        ),
    )
    op.create_index("ix_warehouse_layouts_owner_id", "warehouse_layouts", ["owner_id"])
    op.create_index("ix_warehouse_layouts_warehouse_id", "warehouse_layouts", ["warehouse_id"])
    op.create_index("ix_warehouse_layouts_status", "warehouse_layouts", ["status"])

    op.create_table(
        "warehouse_zones",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("layout_id", sa.BigInteger(), sa.ForeignKey("warehouse_layouts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("zone_type", sa.String(length=40), nullable=False, server_default="Standard"),
        sa.Column("x_start", sa.Integer(), nullable=False),
        sa.Column("y_start", sa.Integer(), nullable=False),
        sa.Column("x_end", sa.Integer(), nullable=False),
        sa.Column("y_end", sa.Integer(), nullable=False),
        sa.Column("color_hex", sa.String(length=16), nullable=False, server_default="#10b981"),
        sa.UniqueConstraint("layout_id", "code", name="uq_zone_layout_code"),
        sa.CheckConstraint("x_start >= 0 AND y_start >= 0 AND x_end >= x_start AND y_end >= y_start", name="ck_zone_bounds"),
    )
    op.create_index("ix_warehouse_zones_owner_id", "warehouse_zones", ["owner_id"])
    op.create_index("ix_warehouse_zones_layout_id", "warehouse_zones", ["layout_id"])
    op.create_index("ix_warehouse_zones_warehouse_id", "warehouse_zones", ["warehouse_id"])

    op.create_table(
        "warehouse_aisles",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("zone_id", sa.BigInteger(), sa.ForeignKey("warehouse_zones.id", ondelete="CASCADE"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("x_start", sa.Integer(), nullable=False),
        sa.Column("y_start", sa.Integer(), nullable=False),
        sa.Column("x_end", sa.Integer(), nullable=False),
        sa.Column("y_end", sa.Integer(), nullable=False),
        sa.Column("width_m", sa.Numeric(8, 2), nullable=False, server_default="2.50"),
        sa.Column("is_walkable", sa.Boolean(), nullable=False, server_default="1"),
        sa.UniqueConstraint("zone_id", "code", name="uq_aisle_zone_code"),
    )
    op.create_index("ix_warehouse_aisles_owner_id", "warehouse_aisles", ["owner_id"])
    op.create_index("ix_warehouse_aisles_zone_id", "warehouse_aisles", ["zone_id"])
    op.create_index("ix_warehouse_aisles_warehouse_id", "warehouse_aisles", ["warehouse_id"])

    op.create_table(
        "warehouse_racks",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("aisle_id", sa.BigInteger(), sa.ForeignKey("warehouse_aisles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("zone_id", sa.BigInteger(), sa.ForeignKey("warehouse_zones.id"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("x_coord", sa.Integer(), nullable=False),
        sa.Column("y_coord", sa.Integer(), nullable=False),
        sa.Column("max_weight_kg", sa.Numeric(12, 2), nullable=False, server_default="2000.00"),
        sa.Column("allowed_storage_type", sa.String(length=40), nullable=False, server_default="Standard"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Active"),
        sa.UniqueConstraint("aisle_id", "code", name="uq_rack_aisle_code"),
        sa.CheckConstraint("max_weight_kg > 0", name="ck_rack_weight"),
    )
    op.create_index("ix_warehouse_racks_owner_id", "warehouse_racks", ["owner_id"])
    op.create_index("ix_warehouse_racks_aisle_id", "warehouse_racks", ["aisle_id"])
    op.create_index("ix_warehouse_racks_warehouse_id", "warehouse_racks", ["warehouse_id"])

    op.create_table(
        "rack_shelves",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("rack_id", sa.BigInteger(), sa.ForeignKey("warehouse_racks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("level_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("z_coord_m", sa.Numeric(8, 2), nullable=False, server_default="0.00"),
        sa.Column("max_weight_kg", sa.Numeric(12, 2), nullable=False, server_default="500.00"),
        sa.Column("height_cm", sa.Numeric(10, 2), nullable=False, server_default="120.00"),
        sa.UniqueConstraint("rack_id", "code", name="uq_shelf_rack_code"),
        sa.CheckConstraint("level_number >= 1 AND max_weight_kg > 0 AND height_cm > 0", name="ck_shelf_vals"),
    )
    op.create_index("ix_rack_shelves_owner_id", "rack_shelves", ["owner_id"])
    op.create_index("ix_rack_shelves_rack_id", "rack_shelves", ["rack_id"])
    op.create_index("ix_rack_shelves_warehouse_id", "rack_shelves", ["warehouse_id"])

    op.create_table(
        "storage_bins",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("layout_id", sa.BigInteger(), sa.ForeignKey("warehouse_layouts.id"), nullable=False),
        sa.Column("zone_id", sa.BigInteger(), sa.ForeignKey("warehouse_zones.id"), nullable=False),
        sa.Column("aisle_id", sa.BigInteger(), sa.ForeignKey("warehouse_aisles.id"), nullable=False),
        sa.Column("rack_id", sa.BigInteger(), sa.ForeignKey("warehouse_racks.id"), nullable=False),
        sa.Column("shelf_id", sa.BigInteger(), sa.ForeignKey("rack_shelves.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bin_code", sa.String(length=24), nullable=False),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("length_cm", sa.Numeric(10, 2), nullable=False),
        sa.Column("width_cm", sa.Numeric(10, 2), nullable=False),
        sa.Column("height_cm", sa.Numeric(10, 2), nullable=False),
        sa.Column("max_weight_kg", sa.Numeric(12, 2), nullable=False),
        sa.Column("max_volume_cm3", sa.Numeric(16, 2), nullable=False),
        sa.Column("occupied_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("occupied_weight_kg", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("occupied_volume_cm3", sa.Numeric(16, 2), nullable=False, server_default="0.00"),
        sa.Column("x_coord", sa.Integer(), nullable=False),
        sa.Column("y_coord", sa.Integer(), nullable=False),
        sa.Column("z_coord", sa.Numeric(8, 2), nullable=False, server_default="0.00"),
        sa.Column("access_x", sa.Integer(), nullable=False),
        sa.Column("access_y", sa.Integer(), nullable=False),
        sa.Column("storage_type", sa.String(length=40), nullable=False, server_default="Standard"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Available"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("warehouse_id", "location_code", name="uq_bin_warehouse_code"),
        sa.CheckConstraint(
            "length_cm > 0 AND width_cm > 0 AND height_cm > 0 "
            "AND max_weight_kg > 0 AND max_volume_cm3 > 0 "
            "AND occupied_quantity >= 0 AND occupied_weight_kg >= 0 AND occupied_volume_cm3 >= 0",
            name="ck_storage_bin_capacity",
        ),
    )
    op.create_index("ix_storage_bins_owner_id", "storage_bins", ["owner_id"])
    op.create_index("ix_storage_bins_warehouse_id", "storage_bins", ["warehouse_id"])
    op.create_index("ix_storage_bins_location_code", "storage_bins", ["location_code"])
    op.create_index("ix_storage_bins_status", "storage_bins", ["status"])

    op.create_table(
        "product_storage_assignments",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("company_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("inventory_id", sa.BigInteger(), sa.ForeignKey("inventory.id"), nullable=True),
        sa.Column("bin_id", sa.BigInteger(), sa.ForeignKey("storage_bins.id"), nullable=False),
        sa.Column("assigned_quantity", sa.Integer(), nullable=False),
        sa.Column("assigned_weight_kg", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("assigned_volume_cm3", sa.Numeric(16, 2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Active"),
        sa.Column("assigned_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "assigned_quantity > 0 AND assigned_weight_kg >= 0 AND assigned_volume_cm3 >= 0",
            name="ck_storage_assignment_qty",
        ),
    )
    op.create_index("ix_product_storage_assignments_owner_id", "product_storage_assignments", ["owner_id"])
    op.create_index("ix_product_storage_assignments_warehouse_id", "product_storage_assignments", ["warehouse_id"])
    op.create_index("ix_product_storage_assignments_product_id", "product_storage_assignments", ["product_id"])
    op.create_index("ix_product_storage_assignments_bin_id", "product_storage_assignments", ["bin_id"])
    op.create_index("ix_product_storage_assignments_status", "product_storage_assignments", ["status"])

    op.create_table(
        "optimization_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("layout_id", sa.BigInteger(), sa.ForeignKey("warehouse_layouts.id"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Pending"),
        sa.Column("abc_thresholds", sa.JSON(), nullable=False),
        sa.Column("weights", sa.JSON(), nullable=False),
        sa.Column("total_products", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("feasible_recommendations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unassigned_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("ai_explanation", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_optimization_runs_owner_id", "optimization_runs", ["owner_id"])
    op.create_index("ix_optimization_runs_warehouse_id", "optimization_runs", ["warehouse_id"])
    op.create_index("ix_optimization_runs_status", "optimization_runs", ["status"])

    op.create_table(
        "slotting_recommendations",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("optimization_run_id", sa.BigInteger(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("inventory_id", sa.BigInteger(), sa.ForeignKey("inventory.id"), nullable=True),
        sa.Column("abc_class", sa.String(length=8), nullable=False, server_default="C"),
        sa.Column("current_bin_id", sa.BigInteger(), sa.ForeignKey("storage_bins.id"), nullable=True),
        sa.Column("current_location_code", sa.String(length=64), nullable=True),
        sa.Column("recommended_bin_id", sa.BigInteger(), sa.ForeignKey("storage_bins.id"), nullable=True),
        sa.Column("recommended_location_code", sa.String(length=64), nullable=True),
        sa.Column("recommended_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_picking_distance", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("optimized_picking_distance", sa.Numeric(10, 2), nullable=False, server_default="0.00"),
        sa.Column("score", sa.Numeric(8, 2), nullable=False, server_default="0.00"),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Pending"),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_slotting_recommendations_run", "slotting_recommendations", ["optimization_run_id"])
    op.create_index("ix_slotting_recommendations_status", "slotting_recommendations", ["status"])

    op.create_table(
        "product_movement_tasks",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("optimization_run_id", sa.BigInteger(), sa.ForeignKey("optimization_runs.id"), nullable=False),
        sa.Column("recommendation_id", sa.BigInteger(), sa.ForeignKey("slotting_recommendations.id"), nullable=False, unique=True),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("inventory_id", sa.BigInteger(), sa.ForeignKey("inventory.id"), nullable=True),
        sa.Column("from_bin_id", sa.BigInteger(), sa.ForeignKey("storage_bins.id"), nullable=True),
        sa.Column("to_bin_id", sa.BigInteger(), sa.ForeignKey("storage_bins.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Pending"),
        sa.Column("idempotency_key", sa.String(length=80), nullable=True),
        sa.Column("completed_by", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.UniqueConstraint("owner_id", "idempotency_key", name="uq_movement_idempotency"),
        sa.CheckConstraint("quantity > 0", name="ck_movement_qty"),
    )
    op.create_index("ix_product_movement_tasks_owner_id", "product_movement_tasks", ["owner_id"])
    op.create_index("ix_product_movement_tasks_status", "product_movement_tasks", ["status"])

    op.create_table(
        "optimization_metrics",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("optimization_run_id", sa.BigInteger(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("warehouse_id", sa.BigInteger(), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("total_locations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_locations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("occupied_locations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_utilization_pct", sa.Numeric(6, 2), nullable=False, server_default="0.00"),
        sa.Column("proposed_utilization_pct", sa.Numeric(6, 2), nullable=False, server_default="0.00"),
        sa.Column("current_picking_distance", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("proposed_picking_distance", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("distance_improvement_pct", sa.Numeric(6, 2), nullable=False, server_default="0.00"),
        sa.Column("confirmed_distance_saved", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("relocated_products", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unassigned_products", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("feasible_recommendations", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_optimization_metrics_owner_id", "optimization_metrics", ["owner_id"])


def downgrade() -> None:
    op.drop_table("optimization_metrics")
    op.drop_table("product_movement_tasks")
    op.drop_table("slotting_recommendations")
    op.drop_table("optimization_runs")
    op.drop_table("product_storage_assignments")
    op.drop_table("storage_bins")
    op.drop_table("rack_shelves")
    op.drop_table("warehouse_racks")
    op.drop_table("warehouse_aisles")
    op.drop_table("warehouse_zones")
    op.drop_table("warehouse_layouts")
    op.drop_column("products", "handling_type")
    op.alter_column("products", "weight_kg", existing_type=sa.Numeric(10, 2), nullable=False)
    op.alter_column("products", "height_cm", existing_type=sa.Numeric(10, 2), nullable=False)
    op.alter_column("products", "width_cm", existing_type=sa.Numeric(10, 2), nullable=False)
    op.alter_column("products", "length_cm", existing_type=sa.Numeric(10, 2), nullable=False)
