"""Existing supplier assignments and analytical inputs for isolated tests."""

from decimal import Decimal
from secrets import token_hex

from app.database.models.inventory import (
    Product,
    PurchaseRequest,
    PurchaseRequestItem,
    SupplierProfile,
)
from app.database.models.operations import Facility, Inventory


def import_input(client, dataset, row):
    return client.post(
        f"/api/v1/warehouse/data/{dataset}/import",
        json={"filename": f"{dataset}.csv", "size": len(str(row)), "rows": [row]},
    )


def existing_assignment(db, inventory_id, supplier_id, quantity, catalog_id=None):
    """Model a pending assignment made before Warehouse request creation was retired."""
    line = db.get(Inventory, inventory_id)
    facility = db.get(Facility, line.facility_id)
    supplier = db.get(SupplierProfile, supplier_id)
    product = db.get(Product, line.product_id)
    request = PurchaseRequest(
        request_number="TEST-" + token_hex(6),
        owner_id=facility.owner_id,
        warehouse_id=facility.id,
        supplier_profile_id=supplier.id,
        supplier_name=supplier.name,
        supplier_user_id=supplier.user_id,
        total_estimated_cost=Decimal(quantity) * product.unit_price_inr,
    )
    db.add(request)
    db.flush()
    item = PurchaseRequestItem(
        purchase_request_id=request.id,
        inventory_id=line.id,
        product_id=product.id,
        catalog_item_id=catalog_id,
        product_name=product.name,
        sku=product.sku,
        requested_quantity=quantity,
        unit_price_inr=product.unit_price_inr,
    )
    db.add(item)
    db.flush()
    return request.id, item.id
