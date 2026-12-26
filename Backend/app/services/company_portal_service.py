"""Company-scoped backend services reusing existing MySQL models with strict tenant isolation."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from secrets import token_hex

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.models import User
from app.database.models.inventory import (
    DeliveryItem,
    InventoryAuditLog,
    Product,
    PurchaseRequest,
    PurchaseRequestItem,
    StockTransaction,
    SupplierCatalogItem,
    SupplierDelivery,
    SupplierProfile,
)
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    PurchaseOrder,
    StockMovement,
    Supplier,
    WarehouseProposal,
)
from app.database.models.user import utc_now
from app.database.repositories.operations import IST, stamp
from app.geospatial.locations import match_city_coords
from app.schemas.auth import Profile
from app.schemas.company_portal import (
    CompanyInventoryCreate,
    CompanyInventoryUpdate,
    CompanyPurchaseRequestCreate,
    CompanySupplierCreate,
    CompanySupplierUpdate,
)
from app.services import stock_service


def _assigned_warehouse_rows(db: Session, company_id: int) -> list[tuple[Facility, WarehouseProposal, CompanyRequest, str]]:
    """Return every accepted, published warehouse assignment belonging to this Company."""
    rows = db.execute(
        select(Facility, WarehouseProposal, CompanyRequest, User.organization_name)
        .join(WarehouseProposal, WarehouseProposal.facility_id == Facility.id)
        .join(CompanyRequest, CompanyRequest.id == WarehouseProposal.request_id)
        .join(User, User.id == Facility.owner_id)
        .where(
            CompanyRequest.company_id == company_id,
            WarehouseProposal.status == "Accepted",
            WarehouseProposal.published_at.is_not(None),
        )
        .order_by(Facility.id.desc())
    ).all()
    return [(fac, prop, req, org or f"Provider {fac.owner_id}") for fac, prop, req, org in rows]


def _assigned_facility_map(db: Session, company_id: int) -> dict[int, dict]:
    mapping: dict[int, dict] = {}
    for fac, prop, req, org in _assigned_warehouse_rows(db, company_id):
        entry = mapping.get(fac.id)
        if entry is None:
            mapping[fac.id] = {
                "facility": fac,
                "proposal_id": prop.id,
                "provider_id": fac.owner_id,
                "provider_name": org,
                "reserved_for_company_m2": float(req.capacity),
            }
        else:
            entry["reserved_for_company_m2"] += float(req.capacity)
    return mapping


def _facility_status(used: float, capacity: float, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    if capacity <= 0:
        return "Unavailable"
    pct = (used / capacity) * 100
    if pct >= 95:
        return "Full"
    if pct >= 80:
        return "Near capacity"
    return "Available"


def _order_bucket(status: str) -> str:
    low = (status or "").strip().lower()
    if low in ("received", "completed", "delivered"):
        return "completed"
    if low in ("rejected", "cancelled", "canceled"):
        return "cancelled"
    return "pending"


def _parse_date(value: str | None) -> date | None:
    if not value or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise HTTPException(422, "Invalid date format. Use YYYY-MM-DD.") from None


def _company_orders(company_id: int):
    # A shared facility alone does not establish ownership of a purchase.
    return select(InventoryAuditLog.entity_id).where(
        InventoryAuditLog.entity_type == "purchase_request",
        InventoryAuditLog.action == "company_created",
        InventoryAuditLog.actor_id == company_id,
    )


def _collect_company_orders(
    db: Session,
    company_id: int,
    assigned_map: dict[int, dict],
) -> list[dict]:
    wh_ids = list(assigned_map.keys())
    if not wh_ids:
        return []

    orders: list[dict] = []

    # 1. Operational Purchase Requests tied to assigned warehouses
    pr_rows = db.execute(
        select(PurchaseRequest, Facility.name)
        .join(Facility, Facility.id == PurchaseRequest.warehouse_id)
        .where(
            PurchaseRequest.warehouse_id.in_(wh_ids),
            PurchaseRequest.id.in_(_company_orders(company_id)),
        )
        .order_by(PurchaseRequest.id.desc())
    ).all()
    pr_ids = [pr.id for pr, _ in pr_rows]
    items_by_pr: dict[int, list[PurchaseRequestItem]] = defaultdict(list)
    deliveries_by_pr: dict[int, list[SupplierDelivery]] = defaultdict(list)
    if pr_ids:
        for it in db.scalars(
            select(PurchaseRequestItem).where(PurchaseRequestItem.purchase_request_id.in_(pr_ids))
        ):
            items_by_pr[it.purchase_request_id].append(it)
        for d in db.scalars(
            select(SupplierDelivery).where(SupplierDelivery.purchase_request_id.in_(pr_ids))
        ):
            deliveries_by_pr[d.purchase_request_id].append(d)

    for pr, wh_name in pr_rows:
        pr_items = items_by_pr.get(pr.id, [])
        first_name = pr_items[0].product_name if pr_items else "Warehouse Replenishment"
        product_label = (
            first_name if len(pr_items) <= 1 else f"{first_name} (+{len(pr_items) - 1} more)"
        )
        total_qty = sum(int(i.requested_quantity) for i in pr_items)
        order_dt = (pr.request_date + IST).date() if pr.request_date else None
        payment_status = "Invoiced on receipt" if pr.status == "Received" else "Not tracked"
        orders.append(
            {
                "order_ref": f"PR-{pr.id}",
                "order_id": pr.request_number,
                "source": "Purchase Request",
                "warehouse_id": pr.warehouse_id,
                "warehouse_name": wh_name,
                "product_name": product_label,
                "supplier_name": pr.supplier_name,
                "quantity": total_qty,
                "total_value_inr": float(pr.total_estimated_cost or 0),
                "order_date": order_dt.isoformat() if order_dt else None,
                "order_date_display": stamp(pr.request_date),
                "expected_delivery_date": (
                    pr.expected_delivery_date.isoformat() if pr.expected_delivery_date else None
                ),
                "status": pr.status,
                "bucket": _order_bucket(pr.status),
                "payment_status": payment_status,
                "remarks": pr.remarks,
                "items": [
                    {
                        "product_name": it.product_name,
                        "sku": it.sku,
                        "requested_quantity": int(it.requested_quantity),
                        "received_quantity": int(it.received_quantity),
                        "unit_price_inr": float(it.unit_price_inr),
                    }
                    for it in pr_items
                ],
                "deliveries": [
                    {
                        "id": d.id,
                        "dispatch_reference": d.dispatch_reference,
                        "status": d.status,
                        "dispatched_at": stamp(d.dispatched_at),
                        "confirmed_at": stamp(d.confirmed_at),
                    }
                    for d in deliveries_by_pr.get(pr.id, [])
                ],
            }
        )

    # 2. Legacy/Standard PurchaseOrders tied to assigned warehouses
    po_rows = db.execute(
        select(PurchaseOrder, Facility.name, Supplier.name)
        .join(Facility, Facility.id == PurchaseOrder.facility_id)
        .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
        .where(PurchaseOrder.facility_id.in_(wh_ids), Supplier.owner_id == company_id)
        .order_by(PurchaseOrder.id.desc())
    ).all()
    for po, wh_name, sup_name in po_rows:
        po_dt = (po.created_at + IST).date() if po.created_at else None
        orders.append(
            {
                "order_ref": f"PO-{po.id}",
                "order_id": f"PO-{po.id:04d}",
                "source": "Purchase Order",
                "warehouse_id": po.facility_id,
                "warehouse_name": wh_name,
                "product_name": po.product,
                "supplier_name": sup_name,
                "quantity": int(po.quantity),
                "total_value_inr": round(float(po.price) * int(po.quantity), 2),
                "order_date": po_dt.isoformat() if po_dt else None,
                "order_date_display": stamp(po.created_at),
                "expected_delivery_date": None,
                "status": po.status,
                "bucket": _order_bucket(po.status),
                "payment_status": "Settled" if po.status in ("Completed", "Received", "Delivered") else "Not tracked",
                "remarks": None,
                "items": [
                    {
                        "product_name": po.product,
                        "sku": f"PO-{po.id}",
                        "requested_quantity": int(po.quantity),
                        "received_quantity": int(po.quantity) if _order_bucket(po.status) == "completed" else 0,
                        "unit_price_inr": float(po.price),
                    }
                ],
                "deliveries": [],
            }
        )

    orders.sort(key=lambda o: o["order_date"] or "", reverse=True)
    return orders


def get_company_inventory(
    db: Session,
    user: Profile,
    *,
    q: str = "",
    warehouse_id: int | None = None,
    category: str = "",
    status: str = "",
) -> dict:
    listing = stock_service.list_inventory(
        db, user, q=q, warehouse_id=warehouse_id, category=category, status=status, page=1, size=200
    )
    all_items = stock_service.list_inventory(db, user, page=1, size=500)["items"]
    assigned = _assigned_facility_map(db, user.id)
    categories = sorted({r["category"] for r in all_items if r.get("category")})
    warehouses = [
        {
            "id": entry["facility"].id,
            "name": entry["facility"].name,
            "city": entry["facility"].city,
        }
        for entry in assigned.values()
    ]
    total_available = sum(int(r["available_quantity"]) for r in all_items)
    low_count = sum(1 for r in all_items if r["status"] == "Low stock")
    out_count = sum(1 for r in all_items if r["status"] == "Out of stock")
    return {
        "items": listing["items"],
        "total": listing["total"],
        "summary": {
            "total_products": len(all_items),
            "available_stock": total_available,
            "low_stock_items": low_count,
            "out_of_stock_items": out_count,
        },
        "categories": categories,
        "warehouses": warehouses,
    }


def create_company_inventory(
    db: Session, user: Profile, payload: CompanyInventoryCreate
) -> dict:
    assigned = _assigned_facility_map(db, user.id)
    entry = assigned.get(payload.facility_id)
    if not entry:
        raise HTTPException(
            403, "You can only add inventory inside warehouses assigned to your company."
        )
    fac: Facility = entry["facility"]
    existing = db.scalar(
        select(Inventory).where(
            Inventory.facility_id == fac.id,
            func.lower(Inventory.name) == payload.product_name.lower(),
            Inventory.archived_at.is_(None),
        )
    )
    if existing:
        raise HTTPException(409, "That product already exists in this assigned warehouse.")

    product_id: int | None = None
    if payload.sku:
        prod = db.scalar(
            select(Product).where(
                Product.owner_id == fac.owner_id,
                func.upper(Product.sku) == payload.sku.upper(),
            )
        )
        if prod:
            product_id = prod.id
        else:
            prod = Product(
                owner_id=fac.owner_id,
                sku=payload.sku.upper(),
                name=payload.product_name,
                category=payload.category,
                unit="Units",
                status="Active",
            )
            db.add(prod)
            db.flush()
            product_id = prod.id

    inv = Inventory(
        facility_id=fac.id,
        proposal_id=entry["proposal_id"],
        product_id=product_id,
        company_id=user.id,
        name=payload.product_name,
        quantity=payload.quantity,
        reserved_quantity=payload.reserved_quantity,
        min_stock_level=payload.min_stock_level,
        reorder=payload.reorder_level,
        reorder_quantity=payload.reorder_quantity,
    )
    db.add(inv)
    db.flush()
    if payload.quantity > 0:
        db.add(StockMovement(item_id=inv.id, delta=payload.quantity))
        db.add(
            StockTransaction(
                owner_id=fac.owner_id,
                inventory_id=inv.id,
                product_id=product_id,
                warehouse_id=fac.id,
                transaction_type="STOCK_IN",
                quantity=payload.quantity,
                previous_stock=0,
                updated_stock=payload.quantity,
                reference_id=f"CO-{user.id}",
                reason="Initial stock registered by Company user",
                performed_by=user.id,
            )
        )
    db.add(
        InventoryAuditLog(
            owner_id=fac.owner_id,
            actor_id=user.id,
            entity_type="inventory",
            entity_id=inv.id,
            action="company_created",
            details={"name": inv.name, "quantity": inv.quantity, "company_id": user.id},
        )
    )
    db.commit()
    db.refresh(inv)
    prod_row = db.get(Product, product_id) if product_id else None
    return stock_service.serialize_inventory_row(inv, fac, prod_row)


def update_company_inventory(
    db: Session, user: Profile, inventory_id: int, payload: CompanyInventoryUpdate
) -> dict:
    row = db.execute(
        select(Inventory, Facility, Product)
        .join(Facility, Facility.id == Inventory.facility_id)
        .outerjoin(Product, Product.id == Inventory.product_id)
        .outerjoin(WarehouseProposal, WarehouseProposal.id == Inventory.proposal_id)
        .outerjoin(CompanyRequest, CompanyRequest.id == WarehouseProposal.request_id)
        .where(
            Inventory.id == inventory_id,
            Inventory.archived_at.is_(None),
            or_(
                Inventory.company_id == user.id,
                (
                    (CompanyRequest.company_id == user.id)
                    & (WarehouseProposal.status == "Accepted")
                    & (WarehouseProposal.published_at.is_not(None))
                ),
            ),
        )
        .with_for_update()
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Inventory record not found for your company.")

    inv, fac, prod = row
    next_qty = inv.quantity if payload.quantity is None else payload.quantity
    next_reserved = inv.reserved_quantity if payload.reserved_quantity is None else payload.reserved_quantity
    if next_reserved > next_qty:
        raise HTTPException(422, "Reserved quantity cannot exceed quantity on hand.")

    old_qty = inv.quantity
    inv.quantity = next_qty
    inv.reserved_quantity = next_reserved
    if payload.min_stock_level is not None:
        inv.min_stock_level = payload.min_stock_level
    if payload.reorder_level is not None:
        inv.reorder = payload.reorder_level
    if payload.reorder_quantity is not None:
        inv.reorder_quantity = payload.reorder_quantity
    inv.version += 1

    if next_qty != old_qty:
        delta = next_qty - old_qty
        db.add(StockMovement(item_id=inv.id, delta=delta))
        db.add(
            StockTransaction(
                owner_id=fac.owner_id,
                inventory_id=inv.id,
                product_id=inv.product_id,
                warehouse_id=fac.id,
                transaction_type="ADJUSTMENT",
                quantity=abs(delta),
                previous_stock=old_qty,
                updated_stock=next_qty,
                reference_id=f"CO-{user.id}",
                reason=payload.reason or "Stock updated by Company user",
                performed_by=user.id,
            )
        )
    db.add(
        InventoryAuditLog(
            owner_id=fac.owner_id,
            actor_id=user.id,
            entity_type="inventory",
            entity_id=inv.id,
            action="company_updated",
            details={
                "old_quantity": old_qty,
                "new_quantity": next_qty,
                "reorder_level": inv.reorder,
                "reason": payload.reason,
            },
        )
    )
    db.commit()
    db.refresh(inv)
    return stock_service.serialize_inventory_row(inv, fac, prod)


def get_company_orders(
    db: Session,
    user: Profile,
    *,
    q: str = "",
    status: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    warehouse_id: int | None = None,
) -> dict:
    assigned = _assigned_facility_map(db, user.id)
    all_orders = _collect_company_orders(db, user.id, assigned)
    d_from = _parse_date(date_from)
    d_to = _parse_date(date_to)
    if d_from and d_to and d_from > d_to:
        raise HTTPException(422, "Start date cannot be after end date.")

    filtered = []
    for o in all_orders:
        if warehouse_id is not None and o["warehouse_id"] != warehouse_id:
            continue
        if status.strip():
            low_s = status.strip().lower()
            if low_s in ("pending", "completed", "cancelled"):
                if o["bucket"] != low_s and o["status"].lower() != low_s:
                    continue
            elif o["status"].lower() != low_s:
                continue
        if d_from and o["order_date"] and date.fromisoformat(o["order_date"]) < d_from:
            continue
        if d_to and o["order_date"] and date.fromisoformat(o["order_date"]) > d_to:
            continue
        if q.strip():
            needle = q.strip().lower()
            hay = f"{o['order_id']} {o['product_name']} {o['supplier_name']} {o['warehouse_name']} {o['status']}".lower()
            if needle not in hay:
                continue
        filtered.append(o)

    return {
        "items": filtered,
        "summary": {
            "total_orders": len(all_orders),
            "pending_orders": sum(1 for o in all_orders if o["bucket"] == "pending"),
            "completed_orders": sum(1 for o in all_orders if o["bucket"] == "completed"),
            "cancelled_orders": sum(1 for o in all_orders if o["bucket"] == "cancelled"),
        },
        "warehouses": [
            {"id": e["facility"].id, "name": e["facility"].name}
            for e in assigned.values()
        ],
    }


def get_company_suppliers(
    db: Session,
    user: Profile,
    *,
    q: str = "",
    category: str = "",
    status: str = "",
) -> dict:
    assigned = _assigned_facility_map(db, user.id)
    orders = _collect_company_orders(db, user.id, assigned)
    orders_by_supplier: dict[str, list[dict]] = defaultdict(list)
    for o in orders:
        orders_by_supplier[o["supplier_name"].strip().lower()].append(o)

    provider_ids = {e["provider_id"] for e in assigned.values()}
    catalog_counts = dict(
        db.execute(
            select(SupplierCatalogItem.supplier_profile_id, func.count(SupplierCatalogItem.id))
            .group_by(SupplierCatalogItem.supplier_profile_id)
        ).all()
    )

    items: list[dict] = []
    seen_names: set[str] = set()

    # 1. Company-owned custom supplier directory records
    for sup in db.scalars(
        select(Supplier).where(Supplier.owner_id == user.id).order_by(Supplier.id.desc())
    ):
        key = sup.name.strip().lower()
        seen_names.add(key)
        linked = orders_by_supplier.get(key, [])
        items.append(
            {
                "id": sup.id,
                "source": "company_supplier",
                "editable": True,
                "name": sup.name,
                "city": sup.city,
                "address": sup.address or sup.city,
                "category": sup.category,
                "contact_email": None,
                "status": "Active",
                "catalog_count": 0,
                "order_count": len(linked),
                "total_quantity": sum(o["quantity"] for o in linked),
                "orders": linked[:10],
            }
        )

    # 2. Platform active/inactive SupplierProfiles connected to assigned warehouses or available for sourcing
    for prof in db.scalars(select(SupplierProfile).order_by(SupplierProfile.id.asc())):
        key = prof.name.strip().lower()
        seen_names.add(key)
        linked = orders_by_supplier.get(key, [])
        items.append(
            {
                "id": prof.id,
                "source": "supplier_profile",
                "editable": False,
                "name": prof.name,
                "city": prof.city,
                "address": prof.address or prof.city,
                "category": prof.category,
                "contact_email": prof.contact_email,
                "status": "Active" if prof.is_active else "Inactive",
                "catalog_count": int(catalog_counts.get(prof.id, 0)),
                "order_count": len(linked),
                "total_quantity": sum(o["quantity"] for o in linked),
                "orders": linked[:10],
            }
        )

    # 3. Read-only suppliers linked to assigned Warehouse Owners (without exposing unrelated accounts)
    if provider_ids:
        for sup in db.scalars(
            select(Supplier).where(Supplier.owner_id.in_(provider_ids)).order_by(Supplier.id.desc())
        ):
            key = sup.name.strip().lower()
            if key in seen_names:
                continue
            seen_names.add(key)
            linked = orders_by_supplier.get(key, [])
            items.append(
                {
                    "id": sup.id,
                    "source": "warehouse_supplier",
                    "editable": False,
                    "name": sup.name,
                    "city": sup.city,
                    "address": sup.address or sup.city,
                    "category": sup.category,
                    "contact_email": None,
                    "status": "Active",
                    "catalog_count": 0,
                    "order_count": len(linked),
                    "total_quantity": sum(o["quantity"] for o in linked),
                    "orders": linked[:10],
                }
            )

    by_category_map: dict[str, int] = defaultdict(int)
    for it in items:
        by_category_map[it["category"]] += 1
    categories = sorted(by_category_map.keys())

    filtered = []
    for it in items:
        if category.strip() and it["category"].lower() != category.strip().lower():
            continue
        if status.strip() and it["status"].lower() != status.strip().lower():
            continue
        if q.strip():
            needle = q.strip().lower()
            hay = f"{it['name']} {it['city']} {it['category']} {it['contact_email'] or ''}".lower()
            if needle not in hay:
                continue
        filtered.append(it)

    return {
        "items": filtered,
        "summary": {
            "total_suppliers": len(items),
            "active_suppliers": sum(1 for it in items if it["status"] == "Active"),
            "inactive_suppliers": sum(1 for it in items if it["status"] == "Inactive"),
            "by_category": [
                {"category": k, "count": v}
                for k, v in sorted(by_category_map.items(), key=lambda pair: (-pair[1], pair[0]))
            ],
        },
        "categories": categories,
    }


def create_company_supplier(
    db: Session, user: Profile, payload: CompanySupplierCreate
) -> dict:
    exists = db.scalar(
        select(Supplier.id).where(
            Supplier.owner_id == user.id,
            func.lower(Supplier.name) == payload.name.lower(),
        )
    )
    if exists:
        raise HTTPException(409, "A supplier with that name already exists in your directory.")
    row = Supplier(
        owner_id=user.id,
        name=payload.name,
        city=payload.city,
        address=payload.address or payload.city,
        category=payload.category,
        location_category="Supplier location",
        data_source="application",
        is_demo=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "source": "company_supplier",
        "editable": True,
        "name": row.name,
        "city": row.city,
        "address": row.address or row.city,
        "category": row.category,
        "contact_email": None,
        "status": "Active",
        "catalog_count": 0,
        "order_count": 0,
        "total_quantity": 0,
        "orders": [],
    }


def update_company_supplier(
    db: Session, user: Profile, supplier_id: int, payload: CompanySupplierUpdate
) -> dict:
    row = db.scalar(
        select(Supplier)
        .where(Supplier.id == supplier_id, Supplier.owner_id == user.id)
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Editable supplier record not found for your company.")
    if payload.name is not None:
        dup = db.scalar(
            select(Supplier.id).where(
                Supplier.owner_id == user.id,
                func.lower(Supplier.name) == payload.name.lower(),
                Supplier.id != supplier_id,
            )
        )
        if dup:
            raise HTTPException(409, "Another supplier in your directory already uses that name.")
        row.name = payload.name
    if payload.city is not None:
        row.city = payload.city
    if payload.address is not None:
        row.address = payload.address
    if payload.category is not None:
        row.category = payload.category
    row.version += 1
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "source": "company_supplier",
        "editable": True,
        "name": row.name,
        "city": row.city,
        "address": row.address or row.city,
        "category": row.category,
        "contact_email": None,
        "status": "Active",
        "catalog_count": 0,
        "order_count": 0,
        "total_quantity": 0,
        "orders": [],
    }


def get_company_warehouses(
    db: Session,
    user: Profile,
    *,
    q: str = "",
    city: str = "",
    status: str = "",
) -> dict:
    assigned = _assigned_facility_map(db, user.id)
    inv_items = stock_service.list_inventory(db, user, page=1, size=500)["items"]
    orders = _collect_company_orders(db, user.id, assigned)

    inv_by_wh: dict[int, list[dict]] = defaultdict(list)
    for item in inv_items:
        inv_by_wh[item["warehouse_id"]].append(item)
    orders_by_wh: dict[int, list[dict]] = defaultdict(list)
    for o in orders:
        orders_by_wh[o["warehouse_id"]].append(o)

    warehouses: list[dict] = []
    for entry in assigned.values():
        fac: Facility = entry["facility"]
        cap = float(fac.capacity)
        used = float(fac.used)
        avail = max(0.0, cap - used)
        util_pct = round((used / cap) * 100, 1) if cap > 0 else 0.0
        st = _facility_status(used, cap, fac.availability_status)
        lat = float(fac.latitude) if fac.latitude is not None else None
        lon = float(fac.longitude) if fac.longitude is not None else None
        if lat is None or lon is None:
            matched = match_city_coords(fac.city)
            if matched:
                lat, lon = matched
        w_inv = inv_by_wh.get(fac.id, [])
        w_ord = orders_by_wh.get(fac.id, [])
        warehouses.append(
            {
                "id": fac.id,
                "name": fac.name,
                "city": fac.city,
                "address": fac.address or fac.city,
                "state": fac.state,
                "warehouse_type": fac.warehouse_type or "Ambient",
                "latitude": lat,
                "longitude": lon,
                "capacity": cap,
                "used": used,
                "available_area": round(avail, 2),
                "utilization_pct": util_pct,
                "reserved_for_company_m2": round(entry["reserved_for_company_m2"], 2),
                "monthly_rental_cost_inr": (
                    float(fac.monthly_rental_cost_inr)
                    if fac.monthly_rental_cost_inr is not None
                    else None
                ),
                "status": st,
                "provider_name": entry["provider_name"],
                "inventory_count": len(w_inv),
                "available_stock": sum(int(i["available_quantity"]) for i in w_inv),
                "order_count": len(w_ord),
                "inventory": w_inv[:25],
                "orders": w_ord[:15],
            }
        )

    cities = sorted({w["city"] for w in warehouses if w.get("city")})
    filtered = []
    for w in warehouses:
        if city.strip() and w["city"].lower() != city.strip().lower():
            continue
        if status.strip() and w["status"].lower() != status.strip().lower():
            continue
        if q.strip():
            needle = q.strip().lower()
            hay = f"{w['name']} {w['city']} {w['address']} {w['warehouse_type']} {w['provider_name']}".lower()
            if needle not in hay:
                continue
        filtered.append(w)

    total_cap = round(sum(w["capacity"] for w in warehouses), 2)
    total_used = round(sum(w["used"] for w in warehouses), 2)
    avg_util = (
        round(sum(w["utilization_pct"] for w in warehouses) / len(warehouses), 1)
        if warehouses
        else 0.0
    )
    return {
        "items": filtered,
        "summary": {
            "total_warehouses": len(warehouses),
            "active_warehouses": sum(1 for w in warehouses if w["status"] != "Unavailable"),
            "total_capacity": total_cap,
            "total_occupied": total_used,
            "avg_utilization_pct": avg_util,
        },
        "cities": cities,
    }


def get_company_analytics(
    db: Session,
    user: Profile,
    *,
    warehouse_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict:
    inv_data = get_company_inventory(db, user, warehouse_id=warehouse_id)
    ord_data = get_company_orders(
        db, user, warehouse_id=warehouse_id, date_from=date_from, date_to=date_to
    )
    wh_data = get_company_warehouses(db, user)
    sup_data = get_company_suppliers(db, user)

    inv_items = inv_data["items"]
    orders = ord_data["items"]
    warehouses = (
        [w for w in wh_data["items"] if w["id"] == warehouse_id]
        if warehouse_id is not None
        else wh_data["items"]
    )

    # Category distribution
    cat_map: dict[str, dict] = {}
    wh_inv_map: dict[int, dict] = {}
    for item in inv_items:
        cat = item["category"] or "General"
        cb = cat_map.setdefault(cat, {"category": cat, "quantity": 0, "available": 0, "items": 0})
        cb["quantity"] += int(item["quantity_on_hand"])
        cb["available"] += int(item["available_quantity"])
        cb["items"] += 1

        wb = wh_inv_map.setdefault(
            item["warehouse_id"],
            {
                "warehouse_id": item["warehouse_id"],
                "warehouse_name": item["warehouse_name"],
                "quantity": 0,
                "available": 0,
            },
        )
        wb["quantity"] += int(item["quantity_on_hand"])
        wb["available"] += int(item["available_quantity"])

    # Order trends by date
    trend_map: dict[str, dict] = {}
    sup_perf_map: dict[str, dict] = {}
    for o in orders:
        dt = o["order_date"] or "Unknown"
        tb = trend_map.setdefault(dt, {"date": dt, "orders": 0, "quantity": 0})
        tb["orders"] += 1
        tb["quantity"] += int(o["quantity"])

        sname = o["supplier_name"]
        sb = sup_perf_map.setdefault(
            sname,
            {
                "supplier_name": sname,
                "order_count": 0,
                "completed_count": 0,
                "total_quantity": 0,
            },
        )
        sb["order_count"] += 1
        sb["total_quantity"] += int(o["quantity"])
        if o["bucket"] == "completed":
            sb["completed_count"] += 1

    supplier_performance = [
        {
            **entry,
            "completion_rate_pct": (
                round((entry["completed_count"] / entry["order_count"]) * 100, 1)
                if entry["order_count"] > 0
                else 0.0
            ),
        }
        for entry in sorted(sup_perf_map.values(), key=lambda x: (-x["order_count"], x["supplier_name"]))
    ]

    total_cap = round(sum(w["capacity"] for w in warehouses), 2)
    total_used = round(sum(w["used"] for w in warehouses), 2)
    avg_util = (
        round(sum(w["utilization_pct"] for w in warehouses) / len(warehouses), 1)
        if warehouses
        else 0.0
    )

    return {
        "filters": {
            "warehouse_id": warehouse_id,
            "date_from": date_from,
            "date_to": date_to,
            "warehouses": [{"id": w["id"], "name": w["name"]} for w in wh_data["items"]],
        },
        "inventory": {
            "total_quantity": sum(int(i["quantity_on_hand"]) for i in inv_items),
            "available_stock": sum(int(i["available_quantity"]) for i in inv_items),
            "low_stock_count": sum(1 for i in inv_items if i["status"] == "Low stock"),
            "out_of_stock_count": sum(1 for i in inv_items if i["status"] == "Out of stock"),
            "category_distribution": sorted(
                cat_map.values(), key=lambda x: (-x["quantity"], x["category"])
            ),
            "warehouse_distribution": list(wh_inv_map.values()),
        },
        "orders": {
            "total_orders": len(orders),
            "completed_orders": sum(1 for o in orders if o["bucket"] == "completed"),
            "pending_orders": sum(1 for o in orders if o["bucket"] == "pending"),
            "cancelled_orders": sum(1 for o in orders if o["bucket"] == "cancelled"),
            "trends": sorted(trend_map.values(), key=lambda x: x["date"]),
            "status_breakdown": [
                {"name": "Completed", "value": sum(1 for o in orders if o["bucket"] == "completed")},
                {"name": "Pending / Active", "value": sum(1 for o in orders if o["bucket"] == "pending")},
                {"name": "Cancelled / Rejected", "value": sum(1 for o in orders if o["bucket"] == "cancelled")},
            ],
        },
        "warehouses": {
            "total_assigned": len(warehouses),
            "total_capacity": total_cap,
            "total_occupied": total_used,
            "avg_utilization_pct": avg_util,
            "items": [
                {
                    "id": w["id"],
                    "name": w["name"],
                    "city": w["city"],
                    "capacity": w["capacity"],
                    "used": w["used"],
                    "available_area": w["available_area"],
                    "utilization_pct": w["utilization_pct"],
                }
                for w in warehouses
            ],
        },
        "suppliers": {
            "total_suppliers": sup_data["summary"]["total_suppliers"],
            "active_suppliers": sup_data["summary"]["active_suppliers"],
            "inactive_suppliers": sup_data["summary"]["inactive_suppliers"],
            "order_distribution": supplier_performance,
        },
    }


def create_company_purchase_request(
    db: Session, user: Profile, payload: CompanyPurchaseRequestCreate
) -> dict:
    """Create a live PurchaseRequest from a Company to a Supplier for an assigned warehouse."""
    assigned_map = _assigned_facility_map(db, user.id)
    entry = assigned_map.get(payload.warehouse_id)
    if not entry:
        raise HTTPException(
            403, "Selected warehouse is not assigned to your company."
        )
    facility: Facility = entry["facility"]

    prof = db.get(SupplierProfile, payload.supplier_profile_id)
    if not prof or not prof.is_active:
        raise HTTPException(404, "Supplier profile not found or inactive.")

    expected_date = _parse_date(payload.expected_delivery_date)
    pr_number = f"PO-{token_hex(3).upper()}"
    total = Decimal("0.00")

    prepared_items = []
    for line in payload.items:
        unit_price = Decimal(str(line.unit_price_inr or 0))
        cat_item = None
        if line.catalog_item_id:
            cat_item = db.scalar(
                select(SupplierCatalogItem).where(
                    SupplierCatalogItem.id == line.catalog_item_id,
                    SupplierCatalogItem.supplier_profile_id == prof.id,
                )
            )
            if not cat_item:
                raise HTTPException(404, "Catalog item not found for this supplier.")
            if unit_price <= 0:
                unit_price = Decimal(str(cat_item.unit_price_inr))
        total += unit_price * line.quantity
        prepared_items.append((line, cat_item, unit_price))

    pr = PurchaseRequest(
        owner_id=facility.owner_id,
        request_number=pr_number,
        warehouse_id=facility.id,
        supplier_profile_id=prof.id,
        supplier_user_id=prof.user_id,
        supplier_name=prof.name,
        expected_delivery_date=expected_date,
        total_estimated_cost=total.quantize(Decimal("0.01")),
        status="Pending",
        remarks=payload.remarks or f"Submitted by company user {user.email}",
    )
    db.add(pr)
    db.flush()

    db.add(InventoryAuditLog(
        owner_id=facility.owner_id, actor_id=user.id, entity_type="purchase_request",
        entity_id=pr.id, action="company_created", details={"warehouse_id": facility.id},
    ))
    for line, cat_item, unit_price in prepared_items:
        sku = line.sku or (cat_item.sku if cat_item else None)
        query = select(Inventory).outerjoin(Product, Product.id == Inventory.product_id).where(
            Inventory.facility_id == facility.id,
            Inventory.company_id == user.id,
            Inventory.archived_at.is_(None),
        )
        if line.inventory_id is not None:
            inv = db.scalar(query.where(Inventory.id == line.inventory_id))
            if not inv:
                raise HTTPException(404, "Inventory not found for your company at this warehouse.")
        elif sku:
            inv = db.scalar(query.where(Product.sku == sku))
        else:
            inv = db.scalar(query.where(Inventory.name == line.product_name))
        inv_id = inv.id if inv else None
        prod_id = inv.product_id if inv else None
        if not sku and prod_id:
            sku = db.get(Product, prod_id).sku

        db.add(
            PurchaseRequestItem(
                purchase_request_id=pr.id,
                product_id=prod_id,
                inventory_id=inv_id,
                catalog_item_id=cat_item.id if cat_item else None,
                product_name=line.product_name,
                sku=sku or f"{pr_number}-{token_hex(4)}",
                requested_quantity=line.quantity,
                received_quantity=0,
                unit_price_inr=unit_price.quantize(Decimal("0.01")),
            )
        )

    db.commit()
    db.refresh(pr)
    return {
        "id": pr.id,
        "order_ref": f"PR-{pr.id}",
        "order_id": pr.request_number,
        "warehouse_id": pr.warehouse_id,
        "warehouse_name": facility.name,
        "supplier_name": pr.supplier_name,
        "total_estimated_cost": float(pr.total_estimated_cost),
        "status": pr.status,
    }


def receive_company_order(
    db: Session, user: Profile, request_id: int
) -> dict:
    """Confirm receipt of a dispatched PurchaseRequest and update inventory atomically."""
    assigned_map = _assigned_facility_map(db, user.id)
    wh_ids = list(assigned_map.keys())
    if not wh_ids:
        raise HTTPException(403, "No assigned warehouses found for your company.")

    pr = db.scalar(
        select(PurchaseRequest)
        .where(
            PurchaseRequest.id == request_id,
            PurchaseRequest.id.in_(_company_orders(user.id)),
            PurchaseRequest.warehouse_id.in_(wh_ids),
        )
        .with_for_update()
    )
    if not pr:
        raise HTTPException(404, "Purchase request not found for your warehouses.")
    if pr.status == "Received":
        raise HTTPException(409, "This order has already been received.")
    if pr.status != "Dispatched":
        raise HTTPException(409, "Only a dispatched shipment can be received.")

    delivery = db.scalar(
        select(SupplierDelivery).where(
            SupplierDelivery.purchase_request_id == pr.id,
            SupplierDelivery.status == "Dispatched",
        ).with_for_update()
    )
    if not delivery:
        raise HTTPException(409, "No dispatched shipment awaits confirmation.")
    items = {
        item.id: item for item in db.scalars(
            select(PurchaseRequestItem).where(
                PurchaseRequestItem.purchase_request_id == pr.id
            ).with_for_update()
        )
    }
    updated_inventory = []
    for shipment in db.scalars(
        select(DeliveryItem).where(DeliveryItem.delivery_id == delivery.id).with_for_update()
    ):
        it = items.get(shipment.purchase_request_item_id)
        units = shipment.dispatched_quantity
        if not it or units <= 0 or it.received_quantity + units > it.requested_quantity:
            raise HTTPException(409, "Dispatched quantities do not match the order.")
        query = select(Inventory).where(Inventory.facility_id == pr.warehouse_id)
        if it.inventory_id:
            query = query.where(Inventory.id == it.inventory_id)
        else:
            query = query.where(Inventory.name == it.product_name)
        inv = db.scalar(query.with_for_update())
        if inv is None and not it.inventory_id:
            inv = Inventory(
                facility_id=pr.warehouse_id,
                company_id=user.id,
                proposal_id=assigned_map[pr.warehouse_id]["proposal_id"],
                product_id=it.product_id,
                name=it.product_name,
                quantity=0,
                reorder=20,
            )
            db.add(inv)
            db.flush()
        if not inv or inv.company_id != user.id or inv.archived_at is not None:
            raise HTTPException(409, "The stock record is unavailable for this company.")
        previous = inv.quantity
        inv.quantity += units
        inv.version += 1
        it.received_quantity += units
        it.inventory_id = inv.id
        shipment.received_quantity = units
        db.add(StockMovement(item_id=inv.id, delta=units))
        db.add(StockTransaction(
            owner_id=pr.owner_id, inventory_id=inv.id, product_id=inv.product_id,
            warehouse_id=pr.warehouse_id, transaction_type="STOCK_IN", quantity=units,
            previous_stock=previous, updated_stock=inv.quantity, reference_id=pr.request_number,
            reason="Company confirmed supplier delivery", performed_by=user.id,
        ))
        updated_inventory.append({
            "inventory_id": inv.id, "product": inv.name, "previous_quantity": previous,
            "added_quantity": units, "updated_quantity": inv.quantity,
        })
    if not updated_inventory:
        raise HTTPException(409, "The shipment has no items.")
    delivery.status = "Confirmed"
    delivery.confirmed_at = utc_now()
    delivery.confirmed_by = user.id
    complete = all(it.received_quantity == it.requested_quantity for it in items.values())
    pr.status = "Received" if complete else "Partially Received"
    pr.version = (pr.version or 1) + 1
    db.commit()

    return {
        "id": pr.id,
        "order_id": pr.request_number,
        "status": pr.status,
        "updated_inventory": updated_inventory,
    }
