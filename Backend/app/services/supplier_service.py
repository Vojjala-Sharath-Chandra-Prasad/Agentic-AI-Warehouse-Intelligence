from collections import defaultdict
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import Role, User
from app.database.models.inventory import (
    PurchaseRequest,
    PurchaseRequestItem,
    SupplierCatalogItem,
    SupplierDelivery,
    SupplierProfile,
)
from app.database.models.operations import Facility
from app.database.repositories.operations import stamp
from app.schemas.product import SupplierCatalogInput, SupplierCatalogUpdate


def ensure_supplier_profile(db: Session, user: User) -> SupplierProfile:
    prof = db.scalar(
        select(SupplierProfile).where(SupplierProfile.user_id == user.id)
    )
    if prof:
        return prof
    cat = ", ".join(user.product_categories or []) or "Industrial Supplies"
    prof = SupplierProfile(
        user_id=user.id,
        name=user.organization_name or user.full_name,
        city=(user.city or (user.address or "Chennai").split(",")[-1].strip())[:100]
        or "Chennai",
        address=user.address[:255] if user.address else None,
        state=user.state,
        postal_code=user.postal_code,
        country=user.country or "India",
        latitude=user.latitude,
        longitude=user.longitude,
        google_place_id=user.google_place_id,
        location_category="Supplier location",
        data_source="places_autocomplete" if user.google_place_id else "application",
        is_demo=bool(getattr(user, "is_demo", False)),
        category=cat[:120],
        contact_email=user.email,
        is_active=user.is_active,
    )
    db.add(prof)
    db.commit()
    db.refresh(prof)
    return prof


def sync_registered_suppliers(db: Session) -> None:
    registered = list(
        db.scalars(
            select(User).where(User.role == Role.supplier, User.is_active.is_(True))
        )
    )
    existing_user_ids = set(
        db.scalars(
            select(SupplierProfile.user_id).where(SupplierProfile.user_id.is_not(None))
        )
    )
    added = False
    for u in registered:
        if u.id not in existing_user_ids:
            cat = ", ".join(u.product_categories or []) or "Industrial Supplies"
            db.add(
                SupplierProfile(
                    user_id=u.id,
                    name=u.organization_name or u.full_name,
                    city=(u.address or "Chennai")[:100],
                    category=cat[:120],
                    contact_email=u.email,
                    is_active=True,
                )
            )
            added = True
    if added:
        db.commit()


def serialize_catalog_item(item: SupplierCatalogItem) -> dict:
    return {
        "id": item.id,
        "supplier_profile_id": item.supplier_profile_id,
        "sku": item.sku,
        "product_name": item.product_name,
        "category": item.category,
        "unit_price_inr": float(item.unit_price_inr),
        "available_quantity": item.available_quantity,
        "unit": item.unit,
        "lead_time_days": item.lead_time_days,
        "is_available": item.is_available,
        "updated_at": stamp(item.updated_at),
        "version": item.version,
    }


def list_suppliers(db: Session) -> list[dict]:
    sync_registered_suppliers(db)
    rows = list(
        db.scalars(
            select(SupplierProfile)
            .where(SupplierProfile.is_active.is_(True))
            .order_by(SupplierProfile.id)
        )
    )
    counts = dict(
        db.execute(
            select(
                SupplierCatalogItem.supplier_profile_id,
                func.count(SupplierCatalogItem.id),
            ).group_by(SupplierCatalogItem.supplier_profile_id)
        ).all()
    )
    return [
        {
            "id": p.id,
            "user_id": p.user_id,
            "name": p.name,
            "city": p.city,
            "address": p.address,
            "state": p.state,
            "postal_code": p.postal_code,
            "country": p.country,
            "latitude": float(p.latitude) if p.latitude is not None else None,
            "longitude": float(p.longitude) if p.longitude is not None else None,
            "google_place_id": p.google_place_id,
            "data_source": p.data_source,
            "is_demo": p.is_demo,
            "category": p.category,
            "contact_email": p.contact_email,
            "catalog_count": counts.get(p.id, 0),
        }
        for p in rows
    ]


def list_supplier_products(db: Session, supplier_id: int) -> list[dict]:
    prof = db.get(SupplierProfile, supplier_id)
    if not prof or not prof.is_active:
        raise HTTPException(404, "Supplier not found.")
    items = list(
        db.scalars(
            select(SupplierCatalogItem)
            .where(
                SupplierCatalogItem.supplier_profile_id == supplier_id,
                SupplierCatalogItem.is_available.is_(True),
            )
            .order_by(SupplierCatalogItem.product_name)
        )
    )
    return [serialize_catalog_item(i) for i in items]


def list_my_catalog(db: Session, supplier_user: User) -> list[dict]:
    prof = ensure_supplier_profile(db, supplier_user)
    items = list(
        db.scalars(
            select(SupplierCatalogItem)
            .where(SupplierCatalogItem.supplier_profile_id == prof.id)
            .order_by(SupplierCatalogItem.id.desc())
        )
    )
    return [serialize_catalog_item(i) for i in items]


def create_catalog_item(
    db: Session, supplier_user: User, payload: SupplierCatalogInput
) -> dict:
    prof = ensure_supplier_profile(db, supplier_user)
    item = SupplierCatalogItem(supplier_profile_id=prof.id, **payload.model_dump())
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A catalog product with this SKU already exists.") from None
    db.refresh(item)
    return serialize_catalog_item(item)


def update_catalog_item(
    db: Session, supplier_user: User, item_id: int, payload: SupplierCatalogUpdate
) -> dict:
    prof = ensure_supplier_profile(db, supplier_user)
    item = db.scalar(
        select(SupplierCatalogItem).where(
            SupplierCatalogItem.id == item_id,
            SupplierCatalogItem.supplier_profile_id == prof.id,
        )
    )
    if not item:
        raise HTTPException(404, "Catalog product not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(item, k, v)
    item.version += 1
    db.commit()
    db.refresh(item)
    return serialize_catalog_item(item)


def get_supplier_dashboard(db: Session, supplier_user: User) -> dict:
    """Return live MySQL-backed KPIs, fulfilment series, recent requests, and activity."""
    prof = ensure_supplier_profile(db, supplier_user)
    catalog_items = list(
        db.scalars(
            select(SupplierCatalogItem).where(
                SupplierCatalogItem.supplier_profile_id == prof.id
            )
        )
    )
    active_catalog = sum(1 for item in catalog_items if item.is_available)

    rows = db.execute(
        select(PurchaseRequest, Facility.name)
        .join(Facility, Facility.id == PurchaseRequest.warehouse_id)
        .where(PurchaseRequest.supplier_user_id == supplier_user.id)
        .order_by(PurchaseRequest.id.desc())
    ).all()

    pending_count = 0
    in_transit_count = 0
    delivered_count = 0
    delivered_value = Decimal("0.00")
    total_order_value = Decimal("0.00")
    status_counts: dict[str, int] = defaultdict(int)
    monthly_series: dict[str, dict] = defaultdict(
        lambda: {"period": "", "orders": 0, "value_inr": 0.0, "delivered": 0}
    )

    recent_requests = []
    activity_items = []
    for pr, wh_name in rows:
        st = (pr.status or "Pending").strip()
        low = st.lower()
        cost = Decimal(str(pr.total_estimated_cost or 0))
        total_order_value += cost
        status_counts[st] += 1

        if low == "pending":
            pending_count += 1
        elif low in ("dispatched", "in transit", "in_transit"):
            in_transit_count += 1
        elif low in ("received", "delivered", "completed"):
            delivered_count += 1
            delivered_value += cost

        period = pr.request_date.strftime("%Y-%m") if pr.request_date else "Unknown"
        bucket = monthly_series[period]
        bucket["period"] = period
        bucket["orders"] += 1
        bucket["value_inr"] = round(bucket["value_inr"] + float(cost), 2)
        if low in ("received", "delivered", "completed"):
            bucket["delivered"] += 1

        if len(recent_requests) < 8:
            item_count = (
                db.scalar(
                    select(func.coalesce(func.sum(PurchaseRequestItem.requested_quantity), 0))
                    .where(PurchaseRequestItem.purchase_request_id == pr.id)
                )
                or 0
            )
            recent_requests.append(
                {
                    "id": pr.id,
                    "request_number": pr.request_number,
                    "warehouse_name": wh_name,
                    "status": st,
                    "total_units": int(item_count),
                    "total_estimated_cost": float(cost),
                    "request_date": stamp(pr.request_date),
                    "expected_delivery_date": (
                        pr.expected_delivery_date.isoformat()
                        if pr.expected_delivery_date
                        else None
                    ),
                }
            )
        if len(activity_items) < 6:
            activity_items.append(
                {
                    "id": pr.id,
                    "title": f"{pr.request_number} · {st}",
                    "detail": f"{wh_name} · ₹{float(cost):,.0f}",
                    "timestamp": stamp(pr.updated_at or pr.request_date),
                }
            )

    deliveries = list(
        db.scalars(
            select(SupplierDelivery)
            .where(SupplierDelivery.supplier_user_id == supplier_user.id)
            .order_by(SupplierDelivery.id.desc())
        )
    )

    return {
        "supplier_name": prof.name,
        "city": prof.city,
        "category": prof.category,
        "kpis": {
            "catalog_count": len(catalog_items),
            "active_catalog_count": active_catalog,
            "pending_count": pending_count,
            "in_transit_count": in_transit_count,
            "delivered_count": delivered_count,
            "delivered_value_inr": float(delivered_value),
            "total_order_value_inr": float(total_order_value),
            "total_requests": len(rows),
            "delivery_records": len(deliveries),
        },
        "status_breakdown": [
            {"status": k, "count": v} for k, v in sorted(status_counts.items())
        ],
        "fulfilment_series": [
            monthly_series[p] for p in sorted(monthly_series.keys())
        ],
        "recent_requests": recent_requests,
        "activity": activity_items,
        "is_live": True,
    }


def get_supplier_transactions(db: Session, supplier_user: User) -> dict:
    """Return all financial transaction records derived from supplier purchase orders."""
    rows = db.execute(
        select(PurchaseRequest, Facility.name)
        .join(Facility, Facility.id == PurchaseRequest.warehouse_id)
        .where(PurchaseRequest.supplier_user_id == supplier_user.id)
        .order_by(PurchaseRequest.id.desc())
    ).all()

    items = []
    settled_total = Decimal("0.00")
    pending_total = Decimal("0.00")
    for pr, wh_name in rows:
        st = (pr.status or "Pending").strip()
        low = st.lower()
        amt = Decimal(str(pr.total_estimated_cost or 0))
        if low in ("received", "delivered", "completed"):
            tx_status = "Paid"
            settled_total += amt
        elif low in ("rejected", "cancelled"):
            tx_status = "Cancelled"
        else:
            tx_status = "Pending"
            pending_total += amt

        items.append(
            {
                "id": pr.id,
                "reference": f"TXN-{pr.request_number}",
                "order_number": pr.request_number,
                "warehouse_name": wh_name,
                "amount_inr": float(amt),
                "order_status": st,
                "payment_status": tx_status,
                "transaction_date": stamp(pr.updated_at or pr.request_date),
                "remarks": pr.remarks,
            }
        )

    return {
        "items": items,
        "summary": {
            "total_transactions": len(items),
            "settled_value_inr": float(settled_total),
            "pending_value_inr": float(pending_total),
        },
    }
