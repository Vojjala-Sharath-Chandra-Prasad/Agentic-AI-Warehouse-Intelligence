from datetime import datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.models import Role
from app.database.models.inventory import (
    DeliveryItem,
    Product,
    PurchaseRequest,
    PurchaseRequestItem,
    StockAlert,
    StockTransaction,
    SupplierDelivery,
)
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    StockMovement,
    WarehouseProposal,
)
from app.database.models.user import utc_now
from app.database.repositories.operations import IST, activity, stamp
from app.schemas.auth import Profile
from app.schemas.inventory import StockAdjustmentInput, StockChangeInput
from app.services.audit import log_audit, sync_inventory_alerts


def _stock_status(inv: Inventory) -> str:
    avail = inv.available_quantity
    if avail == 0:
        return "Out of stock"
    if avail <= inv.reorder:
        return "Low stock"
    return "Healthy"


def serialize_inventory_row(
    inv: Inventory,
    facility: Facility,
    product: Product | None = None,
) -> dict:
    return {
        "id": inv.id,
        "warehouse_id": facility.id,
        "warehouse_name": facility.name,
        "warehouse_city": facility.city,
        "product_id": inv.product_id,
        "sku": product.sku if product else f"INV-{inv.id}",
        "name": inv.name,
        "category": product.category if product else "General",
        "unit": product.unit if product else "Units",
        "unit_price_inr": float(product.unit_price_inr) if product else 0.0,
        "product_status": product.status if product else "Active",
        "company_id": inv.company_id,
        "proposal_id": inv.proposal_id,
        "quantity_on_hand": inv.quantity,
        "reserved_quantity": inv.reserved_quantity,
        "available_quantity": inv.available_quantity,
        "min_stock_level": inv.min_stock_level,
        "reorder_level": inv.reorder,
        "reorder_quantity": inv.reorder_quantity,
        "status": _stock_status(inv),
        "last_updated": stamp(inv.updated_at or inv.created_at),
        "version": inv.version,
    }


def serialize_transaction(
    tx: StockTransaction, facility_name: str, product_name: str
) -> dict:
    return {
        "id": tx.id,
        "inventory_id": tx.inventory_id,
        "product_id": tx.product_id,
        "product_name": product_name,
        "warehouse_id": tx.warehouse_id,
        "warehouse_name": facility_name,
        "transaction_type": tx.transaction_type,
        "quantity": tx.quantity,
        "previous_stock": tx.previous_stock,
        "updated_stock": tx.updated_stock,
        "reference_id": tx.reference_id,
        "reason": tx.reason,
        "performed_by": tx.performed_by,
        "timestamp": stamp(tx.created_at),
    }


def _inventory_query(db: Session, user: Profile):
    if user.role == Role.warehouse:
        return (
            select(Inventory, Facility, Product)
            .join(Facility, Facility.id == Inventory.facility_id)
            .outerjoin(Product, Product.id == Inventory.product_id)
            .where(Facility.owner_id == user.id, Inventory.archived_at.is_(None))
        )
    if user.role == Role.company:
        # Company sees only inventory bound to its accepted proposals or explicitly assigned company_id.
        return (
            select(Inventory, Facility, Product)
            .join(Facility, Facility.id == Inventory.facility_id)
            .outerjoin(Product, Product.id == Inventory.product_id)
            .outerjoin(WarehouseProposal, WarehouseProposal.id == Inventory.proposal_id)
            .outerjoin(CompanyRequest, CompanyRequest.id == WarehouseProposal.request_id)
            .where(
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
        )
    raise HTTPException(403, "Suppliers cannot directly access warehouse inventory.")


def list_inventory(
    db: Session,
    user: Profile,
    *,
    q: str = "",
    warehouse_id: int | None = None,
    category: str = "",
    status: str = "",
    company_id: int | None = None,
    sort: str = "id",
    asc: bool = False,
    page: int = 1,
    size: int = 20,
) -> dict:
    rows = db.execute(_inventory_query(db, user).order_by(Inventory.id.desc())).all()
    items = [serialize_inventory_row(inv, fac, prod) for inv, fac, prod in rows]

    if warehouse_id is not None:
        items = [r for r in items if r["warehouse_id"] == warehouse_id]
    if category.strip():
        items = [r for r in items if r["category"].lower() == category.strip().lower()]
    if status.strip():
        items = [r for r in items if r["status"].lower() == status.strip().lower()]
    if company_id is not None and user.role == Role.warehouse:
        items = [r for r in items if r["company_id"] == company_id]
    if q.strip():
        needle = q.strip().lower()
        items = [
            r
            for r in items
            if needle in f"{r['name']} {r['sku']} {r['category']} {r['warehouse_name']}".lower()
        ]

    if sort in ("name", "warehouse_name", "category", "status"):
        items.sort(key=lambda r: str(r[sort]).lower(), reverse=not asc)
    elif sort in ("quantity_on_hand", "available_quantity", "reorder_level"):
        items.sort(key=lambda r: int(r[sort]), reverse=not asc)
    else:
        items.sort(key=lambda r: int(r["id"]), reverse=not asc)

    total = len(items)
    start = (page - 1) * size
    return {
        "items": items[start : start + size],
        "total": total,
        "page": page,
        "size": size,
    }


def get_inventory_item(db: Session, user: Profile, inventory_id: int) -> dict:
    row = db.execute(
        _inventory_query(db, user).where(Inventory.id == inventory_id)
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Inventory record not found.")
    inv, fac, prod = row
    item = serialize_inventory_row(inv, fac, prod)
    tx_rows = db.execute(
        select(StockTransaction, Facility.name, Inventory.name)
        .join(Facility, Facility.id == StockTransaction.warehouse_id)
        .join(Inventory, Inventory.id == StockTransaction.inventory_id)
        .where(StockTransaction.inventory_id == inventory_id)
        .order_by(StockTransaction.id.desc())
        .limit(20)
    ).all()
    item["transactions"] = [
        serialize_transaction(tx, fname, pname) for tx, fname, pname in tx_rows
    ]
    return item


def inbound_deliveries(db: Session, owner: int) -> list[dict]:
    """Stock-in still needs to receive goods dispatched against existing orders."""
    rows = db.execute(
        select(
            SupplierDelivery,
            PurchaseRequest,
            Facility.name,
            PurchaseRequestItem.product_name,
            DeliveryItem.dispatched_quantity,
        )
        .select_from(SupplierDelivery)
        .join(PurchaseRequest, PurchaseRequest.id == SupplierDelivery.purchase_request_id)
        .join(Facility, Facility.id == PurchaseRequest.warehouse_id)
        .join(DeliveryItem, DeliveryItem.delivery_id == SupplierDelivery.id)
        .join(PurchaseRequestItem, PurchaseRequestItem.id == DeliveryItem.purchase_request_item_id)
        .where(
            PurchaseRequest.owner_id == owner,
            Facility.owner_id == owner,
            SupplierDelivery.status == "Dispatched",
        )
        .order_by(SupplierDelivery.id, DeliveryItem.id)
    )
    deliveries = {}
    for delivery, order, warehouse, product, quantity in rows:
        entry = deliveries.setdefault(delivery.id, {
            "id": delivery.id,
            "request_id": order.id,
            "reference": delivery.dispatch_reference or f"Delivery #{delivery.id}",
            "supplier_name": order.supplier_name,
            "warehouse_name": warehouse,
            "items": [],
        })
        entry["items"].append(f"{product} × {quantity}")
    return list(deliveries.values())


def summary(db: Session, user: Profile) -> dict:
    rows = db.execute(_inventory_query(db, user)).all()
    items = [serialize_inventory_row(inv, fac, prod) for inv, fac, prod in rows]
    total_qty = sum(r["quantity_on_hand"] for r in items)
    total_avail = sum(r["available_quantity"] for r in items)
    total_res = sum(r["reserved_quantity"] for r in items)
    low_count = sum(1 for r in items if r["status"] == "Low stock")
    out_count = sum(1 for r in items if r["status"] == "Out of stock")

    if user.role == Role.warehouse:
        total_products = (
            db.scalar(
                select(func.count(Product.id)).where(
                    Product.owner_id == user.id, Product.deleted_at.is_(None)
                )
            )
            or len({r["name"] for r in items})
        )
    else:
        total_products = len({r["sku"] for r in items})

    return {
        "total_products": total_products,
        "total_inventory_lines": len(items),
        "total_stock_quantity": total_qty,
        "available_stock": total_avail,
        "reserved_stock": total_res,
        "low_stock_products": low_count,
        "out_of_stock_products": out_count,
        **({"pending_supplier_requests": 0} if user.role == Role.company else {}),
    }


def _check_idempotency(db: Session, owner_id: int, key: str | None) -> StockTransaction | None:
    if not key:
        return None
    return db.scalar(
        select(StockTransaction).where(
            StockTransaction.owner_id == owner_id,
            StockTransaction.idempotency_key == key,
        )
    )


def _require_warehouse_facility(db: Session, owner_id: int, warehouse_id: int) -> Facility:
    fac = db.scalar(
        select(Facility).where(Facility.id == warehouse_id, Facility.owner_id == owner_id)
    )
    if not fac:
        raise HTTPException(404, "Warehouse facility not found in your account.")
    return fac


def stock_in(
    db: Session,
    owner_id: int,
    actor_id: int,
    payload: StockChangeInput,
    *,
    tx_type: str = "STOCK_IN",
    auto_commit: bool = True,
) -> dict:
    existing = _check_idempotency(db, owner_id, payload.idempotency_key)
    if existing:
        row = db.execute(
            select(Inventory, Facility, Product)
            .join(Facility, Facility.id == Inventory.facility_id)
            .outerjoin(Product, Product.id == Inventory.product_id)
            .where(Inventory.id == existing.inventory_id)
        ).one()
        return {
            "duplicate": True,
            "transaction_id": existing.id,
            "inventory": serialize_inventory_row(*row),
        }

    if payload.inventory_id is not None:
        inv = db.scalar(
            select(Inventory)
            .join(Facility, Facility.id == Inventory.facility_id)
            .where(
                Inventory.id == payload.inventory_id,
                Facility.owner_id == owner_id,
                Inventory.archived_at.is_(None),
            )
            .with_for_update()
        )
        if not inv:
            raise HTTPException(404, "Inventory item not found.")
        fac = _require_warehouse_facility(db, owner_id, inv.facility_id)
        prod = db.get(Product, inv.product_id) if inv.product_id else None
    else:
        if payload.warehouse_id is None or payload.product_id is None:
            raise HTTPException(422, "Specify inventory_id, or both warehouse_id and product_id.")
        fac = _require_warehouse_facility(db, owner_id, payload.warehouse_id)
        prod = db.scalar(
            select(Product).where(
                Product.id == payload.product_id,
                Product.owner_id == owner_id,
                Product.deleted_at.is_(None),
            )
        )
        if not prod:
            raise HTTPException(404, "Product not found in your warehouse catalog.")
        inv = db.scalar(
            select(Inventory)
            .where(
                Inventory.facility_id == fac.id,
                or_(Inventory.product_id == prod.id, Inventory.name == prod.name),
                Inventory.archived_at.is_(None),
            )
            .with_for_update()
        )
        if not inv:
            inv = Inventory(
                facility_id=fac.id,
                product_id=prod.id,
                name=prod.name,
                quantity=0,
                reserved_quantity=payload.reserved_quantity or 0,
                min_stock_level=payload.min_stock_level or 10,
                reorder=payload.reorder_level if payload.reorder_level is not None else 25,
                reorder_quantity=payload.reorder_quantity or 50,
            )
            db.add(inv)
            db.flush()

    prev = int(inv.quantity)
    inv.quantity = prev + int(payload.quantity)
    if payload.reorder_level is not None:
        inv.reorder = payload.reorder_level
    if payload.min_stock_level is not None:
        inv.min_stock_level = payload.min_stock_level
    if payload.reorder_quantity is not None:
        inv.reorder_quantity = payload.reorder_quantity
    inv.updated_at = utc_now()
    inv.version += 1

    tx = StockTransaction(
        owner_id=owner_id,
        inventory_id=inv.id,
        product_id=inv.product_id,
        warehouse_id=fac.id,
        transaction_type=tx_type,
        quantity=payload.quantity,
        previous_stock=prev,
        updated_stock=inv.quantity,
        reference_id=payload.reference_id,
        idempotency_key=payload.idempotency_key,
        reason=payload.reason or "Stock inbound recorded",
        performed_by=actor_id,
    )
    db.add(tx)
    db.add(StockMovement(item_id=inv.id, delta=payload.quantity))
    db.flush()
    sync_inventory_alerts(db, owner_id=owner_id, inv=inv, warehouse_name=fac.name)
    log_audit(
        db,
        owner_id=owner_id,
        actor_id=actor_id,
        entity_type="inventory",
        entity_id=inv.id,
        action=tx_type.lower(),
        details={"previous": prev, "updated": inv.quantity, "qty": payload.quantity},
    )
    db.add(activity(owner_id, "inventory", f"Stock-in · {inv.name}", f"+{payload.quantity} units in {fac.name}"))
    if auto_commit:
        db.commit()
        db.refresh(inv)
    else:
        db.flush()
    return {
        "duplicate": False,
        "transaction_id": tx.id,
        "inventory": serialize_inventory_row(inv, fac, prod),
    }


def stock_out(db: Session, owner_id: int, actor_id: int, payload: StockChangeInput) -> dict:
    existing = _check_idempotency(db, owner_id, payload.idempotency_key)
    if existing:
        row = db.execute(
            select(Inventory, Facility, Product)
            .join(Facility, Facility.id == Inventory.facility_id)
            .outerjoin(Product, Product.id == Inventory.product_id)
            .where(Inventory.id == existing.inventory_id)
        ).one()
        return {
            "duplicate": True,
            "transaction_id": existing.id,
            "inventory": serialize_inventory_row(*row),
        }

    if payload.inventory_id is None:
        raise HTTPException(422, "Specify inventory_id for stock-out.")
    inv = db.scalar(
        select(Inventory)
        .join(Facility, Facility.id == Inventory.facility_id)
        .where(
            Inventory.id == payload.inventory_id,
            Facility.owner_id == owner_id,
            Inventory.archived_at.is_(None),
        )
        .with_for_update()
    )
    if not inv:
        raise HTTPException(404, "Inventory item not found.")

    available = inv.available_quantity
    if payload.quantity > available:
        raise HTTPException(
            409,
            f"Insufficient available stock ({available} available; {inv.reserved_quantity} reserved).",
        )

    fac = _require_warehouse_facility(db, owner_id, inv.facility_id)
    prod = db.get(Product, inv.product_id) if inv.product_id else None
    prev = int(inv.quantity)
    inv.quantity = prev - int(payload.quantity)
    inv.updated_at = utc_now()
    inv.version += 1

    tx = StockTransaction(
        owner_id=owner_id,
        inventory_id=inv.id,
        product_id=inv.product_id,
        warehouse_id=fac.id,
        transaction_type="STOCK_OUT",
        quantity=-int(payload.quantity),
        previous_stock=prev,
        updated_stock=inv.quantity,
        reference_id=payload.reference_id,
        idempotency_key=payload.idempotency_key,
        reason=payload.reason or "Outbound dispatch",
        performed_by=actor_id,
    )
    db.add(tx)
    db.add(StockMovement(item_id=inv.id, delta=-int(payload.quantity)))
    db.flush()
    sync_inventory_alerts(db, owner_id=owner_id, inv=inv, warehouse_name=fac.name)
    log_audit(
        db,
        owner_id=owner_id,
        actor_id=actor_id,
        entity_type="inventory",
        entity_id=inv.id,
        action="stock_out",
        details={"previous": prev, "updated": inv.quantity, "qty": payload.quantity},
    )
    db.add(activity(owner_id, "inventory", f"Stock-out · {inv.name}", f"-{payload.quantity} units in {fac.name}"))
    db.commit()
    db.refresh(inv)
    return {
        "duplicate": False,
        "transaction_id": tx.id,
        "inventory": serialize_inventory_row(inv, fac, prod),
    }


def adjust_stock(db: Session, owner_id: int, actor_id: int, payload: StockAdjustmentInput) -> dict:
    existing = _check_idempotency(db, owner_id, payload.idempotency_key)
    if existing:
        row = db.execute(
            select(Inventory, Facility, Product)
            .join(Facility, Facility.id == Inventory.facility_id)
            .outerjoin(Product, Product.id == Inventory.product_id)
            .where(Inventory.id == existing.inventory_id)
        ).one()
        return {
            "duplicate": True,
            "transaction_id": existing.id,
            "inventory": serialize_inventory_row(*row),
        }

    inv = db.scalar(
        select(Inventory)
        .join(Facility, Facility.id == Inventory.facility_id)
        .where(
            Inventory.id == payload.inventory_id,
            Facility.owner_id == owner_id,
            Inventory.archived_at.is_(None),
        )
        .with_for_update()
    )
    if not inv:
        raise HTTPException(404, "Inventory item not found.")

    next_reserved = (
        payload.reserved_quantity
        if payload.reserved_quantity is not None
        else inv.reserved_quantity
    )
    if payload.new_quantity < next_reserved:
        raise HTTPException(
            409,
            f"Adjusted quantity ({payload.new_quantity}) cannot be less than reserved stock ({next_reserved}).",
        )

    fac = _require_warehouse_facility(db, owner_id, inv.facility_id)
    prod = db.get(Product, inv.product_id) if inv.product_id else None
    prev = int(inv.quantity)
    delta = int(payload.new_quantity) - prev
    inv.quantity = int(payload.new_quantity)
    inv.reserved_quantity = int(next_reserved)
    if payload.reorder_level is not None:
        inv.reorder = payload.reorder_level
    inv.updated_at = utc_now()
    inv.version += 1

    tx = StockTransaction(
        owner_id=owner_id,
        inventory_id=inv.id,
        product_id=inv.product_id,
        warehouse_id=fac.id,
        transaction_type="ADJUSTMENT",
        quantity=delta,
        previous_stock=prev,
        updated_stock=inv.quantity,
        reference_id=payload.reference_id,
        idempotency_key=payload.idempotency_key,
        reason=payload.reason,
        performed_by=actor_id,
    )
    db.add(tx)
    if delta != 0:
        db.add(StockMovement(item_id=inv.id, delta=delta))
    db.flush()
    sync_inventory_alerts(db, owner_id=owner_id, inv=inv, warehouse_name=fac.name)
    log_audit(
        db,
        owner_id=owner_id,
        actor_id=actor_id,
        entity_type="inventory",
        entity_id=inv.id,
        action="adjustment",
        details={"previous": prev, "updated": inv.quantity, "reason": payload.reason},
    )
    db.commit()
    db.refresh(inv)
    return {
        "duplicate": False,
        "transaction_id": tx.id,
        "inventory": serialize_inventory_row(inv, fac, prod),
    }


def list_transactions(
    db: Session,
    owner_id: int,
    *,
    tx_type: str = "",
    warehouse_id: int | None = None,
    page: int = 1,
    size: int = 30,
) -> dict:
    query = (
        select(StockTransaction, Facility.name, Inventory.name)
        .join(Facility, Facility.id == StockTransaction.warehouse_id)
        .join(Inventory, Inventory.id == StockTransaction.inventory_id)
        .where(StockTransaction.owner_id == owner_id)
    )
    if tx_type.strip():
        query = query.where(StockTransaction.transaction_type == tx_type.strip())
    if warehouse_id is not None:
        query = query.where(StockTransaction.warehouse_id == warehouse_id)
    query = query.order_by(StockTransaction.id.desc())
    rows = db.execute(query).all()
    total = len(rows)
    start = (page - 1) * size
    return {
        "items": [
            serialize_transaction(tx, fname, iname)
            for tx, fname, iname in rows[start : start + size]
        ],
        "total": total,
        "page": page,
        "size": size,
    }


def list_alerts(db: Session, owner_id: int, *, status: str = "Open") -> list[dict]:
    # Refresh alerts cleanly for active inventory items first so dashboard always matches DB truth
    rows = db.execute(
        select(Inventory, Facility)
        .join(Facility, Facility.id == Inventory.facility_id)
        .where(Facility.owner_id == owner_id, Inventory.archived_at.is_(None))
    ).all()
    for inv, fac in rows:
        sync_inventory_alerts(db, owner_id=owner_id, inv=inv, warehouse_name=fac.name)
    db.commit()

    query = (
        select(StockAlert, Facility.name, Inventory.name)
        .join(Facility, Facility.id == StockAlert.warehouse_id)
        .join(Inventory, Inventory.id == StockAlert.inventory_id)
        .where(StockAlert.owner_id == owner_id)
    )
    if status.strip():
        query = query.where(StockAlert.status == status.strip())
    alerts = db.execute(query.order_by(StockAlert.id.desc())).all()
    return [
        {
            "id": a.id,
            "warehouse_id": a.warehouse_id,
            "warehouse_name": fname,
            "inventory_id": a.inventory_id,
            "product_id": a.product_id,
            "item_name": iname,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "available_quantity": a.available_quantity,
            "reorder_level": a.reorder_level,
            "recommended_quantity": a.recommended_quantity,
            "status": a.status,
            "message": a.message,
            "created_at": stamp(a.created_at),
            "resolved_at": stamp(a.resolved_at),
        }
        for a, fname, iname in alerts
    ]


def analytics(db: Session, user: Profile) -> dict:
    inv_res = list_inventory(db, user, page=1, size=500)["items"]
    by_category: dict[str, int] = {}
    by_status: dict[str, int] = {"Healthy": 0, "Low stock": 0, "Out of stock": 0}
    for item in inv_res:
        by_category[item["category"]] = by_category.get(item["category"], 0) + item["quantity_on_hand"]
        by_status[item["status"]] = by_status.get(item["status"], 0) + 1

    today = (utc_now() + IST).date()
    days = {
        (today - timedelta(days=i)).isoformat(): {"inbound": 0, "outbound": 0}
        for i in range(13, -1, -1)
    }
    if user.role == Role.warehouse:
        start = datetime.combine(today - timedelta(days=13), time.min) - IST
        changes = db.scalars(
            select(StockMovement)
            .join(Inventory)
            .join(Facility)
            .where(Facility.owner_id == user.id, StockMovement.created_at >= start)
        )
        for ch in changes:
            key = (ch.created_at + IST).date().isoformat()
            if key in days:
                days[key]["inbound" if ch.delta > 0 else "outbound"] += abs(ch.delta)
        alerts_list = list_alerts(db, user.id, status="")
    else:
        alerts_list = []

    top_items = sorted(inv_res, key=lambda r: -r["quantity_on_hand"])[:8]
    return {
        "summary": summary(db, user),
        "movement": [{"date": d, **vals} for d, vals in days.items()],
        "category_distribution": [
            {"category": k, "units": v} for k, v in sorted(by_category.items())
        ],
        "status_distribution": [
            {"status": k, "count": v} for k, v in by_status.items()
        ],
        "top_stocked_items": top_items,
        "alerts": alerts_list,
    }
