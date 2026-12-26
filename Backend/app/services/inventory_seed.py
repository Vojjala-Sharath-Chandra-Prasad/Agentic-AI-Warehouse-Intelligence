"""Development-only realistic India-centric Faker data seeder for Module 8."""

from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models.inventory import (
    Product,
    StockTransaction,
    SupplierCatalogItem,
    SupplierProfile,
)
from app.database.models.operations import Facility, Inventory, StockMovement
from app.services.audit import log_audit, sync_inventory_alerts
from app.services.supplier_service import sync_registered_suppliers
from data_generation.config import fake


def seed_development_inventory(db: Session, owner_id: int) -> dict:
    if settings.APP_ENV != "development":
        raise HTTPException(403, "Sample seeding is only allowed in development mode.")

    fac = db.scalar(
        select(Facility).where(Facility.owner_id == owner_id).order_by(Facility.id)
    )
    if not fac:
        fac = Facility(
            owner_id=owner_id,
            name=fake.corporate_warehouse("Chennai"),
            city="Chennai",
            address="Oragadam Industrial Corridor, Chennai",
            state="Tamil Nadu",
            postal_code="602105",
            country="India",
            latitude=Decimal("12.8280000"),
            longitude=Decimal("79.9410000"),
            warehouse_type="Ambient",
            monthly_rental_cost_inr=Decimal("265.00"),
            data_source="DEMO DATA",
            is_demo=True,
            capacity=Decimal("2500.00"),
            used=Decimal("800.00"),
        )
        db.add(fac)
        db.flush()

    sync_registered_suppliers(db)
    sup_prof = db.scalar(select(SupplierProfile).order_by(SupplierProfile.id))
    if not sup_prof:
        sup_prof = SupplierProfile(
            name="Nexvanta Packaging Pvt. Ltd.",
            city="Hyderabad",
            address="Nacharam Industrial Area, Hyderabad",
            state="Telangana",
            postal_code="500076",
            country="India",
            latitude=Decimal("17.4310000"),
            longitude=Decimal("78.5560000"),
            data_source="DEMO DATA",
            is_demo=True,
            category="Packaging, Industrial",
            contact_email="dispatch@nexvanta.example",
            is_active=True,
        )
        db.add(sup_prof)
        db.flush()

    sample_specs = [
        ("SKU-IND-101", "Corrugated Master Cartons", "Packaging", 45.0, 240, 20, 60, 120),
        ("SKU-IND-102", "Stretch Film Rolls (24 inch)", "Packaging", 320.0, 18, 5, 25, 60),
        ("SKU-IND-103", "Euro Wooden Pallets", "Handling", 850.0, 0, 0, 15, 40),
        ("SKU-IND-104", "Thermal Barcode Labels", "Labeling", 240.0, 520, 40, 50, 100),
    ]

    created_products = 0
    created_inv = 0
    for sku, name, cat, price, qty, reserved, reorder, req_qty in sample_specs:
        prod = db.scalar(
            select(Product).where(Product.owner_id == owner_id, Product.sku == sku)
        )
        if not prod:
            prod = Product(
                owner_id=owner_id,
                sku=sku,
                name=name,
                category=cat,
                description=f"Standard Indian industrial grade {name.lower()}",
                length_cm=Decimal("45.00"),
                width_cm=Decimal("35.00"),
                height_cm=Decimal("30.00"),
                weight_kg=Decimal("2.50"),
                unit="Units",
                unit_price_inr=Decimal(f"{price:.2f}"),
                status="Active",
            )
            db.add(prod)
            db.flush()
            created_products += 1

        cat_item = db.scalar(
            select(SupplierCatalogItem).where(
                SupplierCatalogItem.supplier_profile_id == sup_prof.id,
                SupplierCatalogItem.sku == sku,
            )
        )
        if not cat_item:
            db.add(
                SupplierCatalogItem(
                    supplier_profile_id=sup_prof.id,
                    sku=sku,
                    product_name=name,
                    category=cat,
                    unit_price_inr=Decimal(f"{price:.2f}"),
                    available_quantity=1000,
                    unit="Units",
                    lead_time_days=3,
                    is_available=True,
                )
            )

        inv = db.scalar(
            select(Inventory).where(
                Inventory.facility_id == fac.id,
                Inventory.name == name,
                Inventory.archived_at.is_(None),
            )
        )
        if not inv:
            inv = Inventory(
                facility_id=fac.id,
                product_id=prod.id,
                name=name,
                quantity=qty,
                reserved_quantity=reserved,
                min_stock_level=max(5, reorder // 2),
                reorder=reorder,
                reorder_quantity=req_qty,
            )
            db.add(inv)
            db.flush()
            created_inv += 1
            if qty > 0:
                db.add(
                    StockTransaction(
                        owner_id=owner_id,
                        inventory_id=inv.id,
                        product_id=prod.id,
                        warehouse_id=fac.id,
                        transaction_type="STOCK_IN",
                        quantity=qty,
                        previous_stock=0,
                        updated_stock=qty,
                        reference_id="SEED-INIT",
                        reason="Development sample baseline",
                        performed_by=owner_id,
                    )
                )
                db.add(StockMovement(item_id=inv.id, delta=qty))
            sync_inventory_alerts(db, owner_id=owner_id, inv=inv, warehouse_name=fac.name)

    log_audit(
        db,
        owner_id=owner_id,
        actor_id=owner_id,
        entity_type="seed",
        entity_id=owner_id,
        action="development_sample_seeded",
        details={"products": created_products, "inventory_lines": created_inv},
    )
    db.commit()
    return {
        "synthetic": True,
        "created_products": created_products,
        "created_inventory_lines": created_inv,
    }
