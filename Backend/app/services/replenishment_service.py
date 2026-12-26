from secrets import token_hex

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Role
from app.database.models.inventory import (
    DeliveryItem,
    Product,
    PurchaseRequest,
    PurchaseRequestItem,
    SupplierDelivery,
    SupplierProfile,
)
from app.database.models.operations import Facility
from app.database.repositories.operations import activity, stamp
from app.schemas.auth import Profile
from app.schemas.inventory import StockChangeInput
from app.schemas.purchase_request import (
    DispatchRequestInput,
    ReceiveDeliveryInput,
    RejectRequestInput,
)
from app.services.audit import log_audit
from app.services.stock_service import stock_in


def _serialize_pr(
    db: Session,
    pr: PurchaseRequest,
    warehouse_name: str,
    facility: Facility | None = None,
    supplier_profile: SupplierProfile | None = None,
) -> dict:
    if facility is None:
        facility = db.get(Facility, pr.warehouse_id)
    if supplier_profile is None and pr.supplier_profile_id:
        supplier_profile = db.get(SupplierProfile, pr.supplier_profile_id)
    items = list(
        db.scalars(
            select(PurchaseRequestItem)
            .where(PurchaseRequestItem.purchase_request_id == pr.id)
            .order_by(PurchaseRequestItem.id)
        )
    )
    deliveries = list(
        db.scalars(
            select(SupplierDelivery)
            .where(SupplierDelivery.purchase_request_id == pr.id)
            .order_by(SupplierDelivery.id.desc())
        )
    )
    delivery_rows = []
    for d in deliveries:
        d_items = list(
            db.scalars(
                select(DeliveryItem).where(DeliveryItem.delivery_id == d.id)
            )
        )
        delivery_rows.append(
            {
                "id": d.id,
                "dispatch_reference": d.dispatch_reference,
                "status": d.status,
                "dispatched_at": stamp(d.dispatched_at),
                "confirmed_at": stamp(d.confirmed_at),
                "notes": d.notes,
                "items": [
                    {
                        "id": di.id,
                        "purchase_request_item_id": di.purchase_request_item_id,
                        "dispatched_quantity": di.dispatched_quantity,
                        "received_quantity": di.received_quantity,
                    }
                    for di in d_items
                ],
            }
        )
    return {
        "id": pr.id,
        "request_number": pr.request_number,
        "warehouse_id": pr.warehouse_id,
        "warehouse_name": warehouse_name,
        "warehouse_city": facility.city if facility else None,
        "warehouse_address": facility.address if facility else None,
        "warehouse_latitude": (
            float(facility.latitude)
            if facility and facility.latitude is not None
            else None
        ),
        "warehouse_longitude": (
            float(facility.longitude)
            if facility and facility.longitude is not None
            else None
        ),
        "supplier_profile_id": pr.supplier_profile_id,
        "supplier_name": pr.supplier_name,
        "supplier_city": supplier_profile.city if supplier_profile else None,
        "supplier_address": supplier_profile.address if supplier_profile else None,
        "supplier_latitude": (
            float(supplier_profile.latitude)
            if supplier_profile and supplier_profile.latitude is not None
            else None
        ),
        "supplier_longitude": (
            float(supplier_profile.longitude)
            if supplier_profile and supplier_profile.longitude is not None
            else None
        ),
        "request_date": stamp(pr.request_date),
        "expected_delivery_date": (
            pr.expected_delivery_date.isoformat()
            if pr.expected_delivery_date
            else None
        ),
        "total_estimated_cost": float(pr.total_estimated_cost),
        "status": pr.status,
        "remarks": pr.remarks,
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "inventory_id": it.inventory_id,
                "catalog_item_id": it.catalog_item_id,
                "product_name": it.product_name,
                "sku": it.sku,
                "requested_quantity": it.requested_quantity,
                "received_quantity": it.received_quantity,
                "unit_price_inr": float(it.unit_price_inr),
            }
            for it in items
        ],
        "deliveries": delivery_rows,
    }


def list_purchase_requests(
    db: Session, user: Profile, *, status: str = ""
) -> list[dict]:
    query = select(PurchaseRequest, Facility.name).join(
        Facility, Facility.id == PurchaseRequest.warehouse_id
    )
    if user.role == Role.supplier:
        query = query.where(PurchaseRequest.supplier_user_id == user.id)
    else:
        raise HTTPException(403, "Only suppliers can view assigned requests.")

    if status.strip():
        query = query.where(PurchaseRequest.status == status.strip())

    rows = db.execute(query.order_by(PurchaseRequest.id.desc())).all()
    return [_serialize_pr(db, pr, wname) for pr, wname in rows]


def get_purchase_request(db: Session, user: Profile, request_id: int) -> dict:
    query = (
        select(PurchaseRequest, Facility.name)
        .join(Facility, Facility.id == PurchaseRequest.warehouse_id)
        .where(PurchaseRequest.id == request_id)
    )
    if user.role == Role.supplier:
        query = query.where(PurchaseRequest.supplier_user_id == user.id)
    else:
        raise HTTPException(403, "Unauthorized.")
    row = db.execute(query).one_or_none()
    if not row:
        raise HTTPException(404, "Purchase request not found.")
    return _serialize_pr(db, *row)


def _require_assigned_supplier_pr(
    db: Session, supplier_user: Profile, request_id: int
) -> tuple[PurchaseRequest, str]:
    row = db.execute(
        select(PurchaseRequest, Facility.name)
        .join(Facility, Facility.id == PurchaseRequest.warehouse_id)
        .where(
            PurchaseRequest.id == request_id,
            PurchaseRequest.supplier_user_id == supplier_user.id,
        )
        .with_for_update()
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Purchase request not assigned to your supplier account.")
    return row


def accept_request(db: Session, supplier_user: Profile, request_id: int) -> dict:
    pr, wname = _require_assigned_supplier_pr(db, supplier_user, request_id)
    if pr.status != "Pending":
        raise HTTPException(409, f"Cannot accept request from status {pr.status}.")
    pr.status = "Accepted"
    pr.version += 1
    log_audit(
        db,
        owner_id=pr.owner_id,
        actor_id=supplier_user.id,
        entity_type="purchase_request",
        entity_id=pr.id,
        action="accepted",
        details={"supplier": pr.supplier_name},
    )
    db.add(activity(pr.owner_id, "suppliers", "Supplier accepted", pr.supplier_name))
    db.commit()
    db.refresh(pr)
    return _serialize_pr(db, pr, wname)


def reject_request(
    db: Session, supplier_user: Profile, request_id: int, payload: RejectRequestInput
) -> dict:
    pr, wname = _require_assigned_supplier_pr(db, supplier_user, request_id)
    if pr.status not in ("Pending", "Accepted"):
        raise HTTPException(409, f"Cannot reject request from status {pr.status}.")
    pr.status = "Rejected"
    pr.remarks = payload.remarks
    pr.version += 1
    log_audit(
        db,
        owner_id=pr.owner_id,
        actor_id=supplier_user.id,
        entity_type="purchase_request",
        entity_id=pr.id,
        action="rejected",
        details={"remarks": payload.remarks},
    )
    db.add(activity(pr.owner_id, "suppliers", f"{pr.supplier_name} declined", payload.remarks))
    db.commit()
    db.refresh(pr)
    return _serialize_pr(db, pr, wname)


def dispatch_request(
    db: Session, supplier_user: Profile, request_id: int, payload: DispatchRequestInput
) -> dict:
    pr, wname = _require_assigned_supplier_pr(db, supplier_user, request_id)
    if pr.status not in ("Accepted", "Processing", "Partially Received"):
        raise HTTPException(409, f"Cannot dispatch from status {pr.status}.")

    pr_items = {
        it.id: it
        for it in db.scalars(
            select(PurchaseRequestItem).where(PurchaseRequestItem.purchase_request_id == pr.id)
        )
    }
    if not pr_items:
        raise HTTPException(409, "No line items found on this purchase request.")

    lines = payload.items
    if not lines:
        from app.schemas.purchase_request import DeliveryLineInput

        lines = [
            DeliveryLineInput(
                purchase_request_item_id=it.id,
                quantity=it.requested_quantity - it.received_quantity,
            )
            for it in pr_items.values()
            if it.requested_quantity - it.received_quantity > 0
        ]
    if not lines:
        raise HTTPException(409, "All requested items have already been delivered.")
    if len({line.purchase_request_item_id for line in lines}) != len(lines):
        raise HTTPException(422, "Each order line can appear only once per dispatch.")

    delivery = SupplierDelivery(
        purchase_request_id=pr.id,
        supplier_user_id=supplier_user.id,
        dispatch_reference=payload.dispatch_reference or ("DSP-" + token_hex(3).upper()),
        status="Dispatched",
        notes=payload.notes,
    )
    db.add(delivery)
    db.flush()

    for line in lines:
        it = pr_items.get(line.purchase_request_item_id)
        if not it:
            raise HTTPException(404, "Purchase request line item not found.")
        remaining = it.requested_quantity - it.received_quantity
        if line.quantity > remaining:
            raise HTTPException(
                409, f"Dispatch quantity for {it.product_name} exceeds remaining {remaining}."
            )
        db.add(
            DeliveryItem(
                delivery_id=delivery.id,
                purchase_request_item_id=it.id,
                dispatched_quantity=line.quantity,
                received_quantity=0,
            )
        )

    # Supplier dispatch never updates Warehouse Inventory directly.
    pr.status = "Dispatched"
    pr.version += 1
    log_audit(
        db,
        owner_id=pr.owner_id,
        actor_id=supplier_user.id,
        entity_type="supplier_delivery",
        entity_id=delivery.id,
        action="dispatched",
        details={"request_id": pr.id, "reference": delivery.dispatch_reference},
    )
    db.add(activity(pr.owner_id, "inventory", f"{pr.supplier_name} dispatched", delivery.dispatch_reference or pr.supplier_name))
    db.commit()
    db.refresh(pr)
    return _serialize_pr(db, pr, wname)


def receive_delivery(
    db: Session, warehouse_user: Profile, request_id: int, payload: ReceiveDeliveryInput
) -> dict:
    row = db.execute(
        select(PurchaseRequest, Facility.name)
        .join(Facility, Facility.id == PurchaseRequest.warehouse_id)
        .where(
            PurchaseRequest.id == request_id,
            PurchaseRequest.owner_id == warehouse_user.id,
        )
        .with_for_update()
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Purchase request not found in your warehouse.")
    pr, wname = row
    if pr.status != "Dispatched":
        raise HTTPException(409, f"Cannot confirm receipt while status is {pr.status}.")

    delivery = None
    if payload.delivery_id is not None:
        delivery = db.scalar(
            select(SupplierDelivery)
            .where(
                SupplierDelivery.id == payload.delivery_id,
                SupplierDelivery.purchase_request_id == pr.id,
            )
            .with_for_update()
        )
        if not delivery:
            raise HTTPException(404, "Delivery record not found.")
        if delivery.status != "Dispatched":
            raise HTTPException(409, "This delivery has already been confirmed.")
    else:
        delivery = db.scalar(
            select(SupplierDelivery)
            .where(
                SupplierDelivery.purchase_request_id == pr.id,
                SupplierDelivery.status == "Dispatched",
            )
            .order_by(SupplierDelivery.id.desc())
            .with_for_update()
        )
        if not delivery:
            raise HTTPException(409, "No unconfirmed delivery pending receipt confirmation.")

    pr_items = {
        it.id: it
        for it in db.scalars(
            select(PurchaseRequestItem)
            .where(PurchaseRequestItem.purchase_request_id == pr.id)
            .with_for_update()
        )
    }

    dispatched = {
        di.purchase_request_item_id: di.dispatched_quantity
        for di in db.scalars(select(DeliveryItem).where(DeliveryItem.delivery_id == delivery.id))
    }
    qty_by_item = dispatched
    if payload.items:
        qty_by_item = {line.purchase_request_item_id: line.quantity for line in payload.items}
        if len(qty_by_item) != len(payload.items) or any(
            qty > dispatched.get(key, 0) for key, qty in qty_by_item.items()
        ):
            raise HTTPException(409, "Received quantities must match outstanding shipment lines.")

    if not qty_by_item:
        raise HTTPException(409, "No item quantities specified for receipt.")

    for pr_item_id, rec_qty in qty_by_item.items():
        it = pr_items.get(pr_item_id)
        if not it:
            raise HTTPException(404, "Purchase request line item not found.")
        remaining = it.requested_quantity - it.received_quantity
        if rec_qty <= 0 or rec_qty > remaining:
            raise HTTPException(
                409,
                f"Receipt quantity ({rec_qty}) for {it.product_name} exceeds remaining {remaining}.",
            )

    from app.database.models.user import utc_now

    for pr_item_id, rec_qty in qty_by_item.items():
        it = pr_items[pr_item_id]
        inv_id = it.inventory_id
        prod_id = it.product_id
        if inv_id is None and prod_id is None:
            # Ensure warehouse Product & Inventory row exist seamlessly for catalog items received
            prod = db.scalar(
                select(Product).where(
                    Product.owner_id == warehouse_user.id,
                    Product.sku == it.sku,
                    Product.deleted_at.is_(None),
                )
            )
            if not prod:
                prod = Product(
                    owner_id=warehouse_user.id,
                    sku=it.sku,
                    name=it.product_name,
                    category="Replenished",
                    unit_price_inr=it.unit_price_inr,
                    status="Active",
                )
                db.add(prod)
                db.flush()
            prod_id = prod.id
            it.product_id = prod_id

        idem = (
            f"{payload.idempotency_key}:{pr_item_id}"
            if payload.idempotency_key
            else f"pr:{pr.id}:del:{delivery.id if delivery else 0}:item:{pr_item_id}:r:{it.received_quantity}"
        )
        res = stock_in(
            db,
            warehouse_user.id,
            warehouse_user.id,
            StockChangeInput(
                inventory_id=inv_id,
                warehouse_id=pr.warehouse_id if inv_id is None else None,
                product_id=prod_id if inv_id is None else None,
                quantity=rec_qty,
                reference_id=pr.request_number,
                idempotency_key=idem,
                reason=f"Receipt confirmed for {pr.request_number}",
            ),
            tx_type="RECEIPT",
            auto_commit=False,
        )
        it.inventory_id = res["inventory"]["id"]
        it.received_quantity += rec_qty

    if delivery:
        delivery.status = "Confirmed"
        delivery.confirmed_at = utc_now()
        delivery.confirmed_by = warehouse_user.id
        if payload.notes:
            delivery.notes = payload.notes
        for di in db.scalars(
            select(DeliveryItem).where(DeliveryItem.delivery_id == delivery.id)
        ):
            if di.purchase_request_item_id in qty_by_item:
                di.received_quantity = qty_by_item[di.purchase_request_item_id]

    all_received = all(
        it.received_quantity >= it.requested_quantity for it in pr_items.values()
    )
    pr.status = "Received" if all_received else "Partially Received"
    pr.version += 1
    log_audit(
        db,
        owner_id=warehouse_user.id,
        actor_id=warehouse_user.id,
        entity_type="purchase_request",
        entity_id=pr.id,
        action="receipt_confirmed",
        details={"status": pr.status, "items": qty_by_item},
    )
    db.add(
        activity(
            warehouse_user.id,
            "inventory",
            f"Delivery {pr.status.lower()}",
            f"Inventory updated in {wname}",
        )
    )
    db.commit()
    db.refresh(pr)
    return _serialize_pr(db, pr, wname)
