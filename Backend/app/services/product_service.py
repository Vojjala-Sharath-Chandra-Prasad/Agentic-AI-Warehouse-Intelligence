from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.inventory import (
    Product,
    PurchaseRequestItem,
    StockTransaction,
)
from app.database.models.operations import Inventory
from app.database.models.user import utc_now
from app.database.repositories.operations import stamp
from app.schemas.product import ProductInput, ProductUpdate
from app.services.audit import log_audit


def serialize_product(p: Product) -> dict:
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "category": p.category,
        "description": p.description,
        "length_cm": float(p.length_cm) if p.length_cm is not None else None,
        "width_cm": float(p.width_cm) if p.width_cm is not None else None,
        "height_cm": float(p.height_cm) if p.height_cm is not None else None,
        "weight_kg": float(p.weight_kg) if p.weight_kg is not None else None,
        "handling_type": getattr(p, "handling_type", "Standard"),
        "unit": p.unit,
        "unit_price_inr": float(p.unit_price_inr),
        "status": p.status,
        "created_at": stamp(p.created_at),
        "updated_at": stamp(p.updated_at),
        "version": p.version,
    }


def list_products(
    db: Session,
    owner_id: int,
    *,
    q: str = "",
    category: str = "",
    status: str = "",
    sort: str = "id",
    asc: bool = False,
    page: int = 1,
    size: int = 20,
) -> dict:
    query = select(Product).where(
        Product.owner_id == owner_id, Product.deleted_at.is_(None)
    )
    if category.strip():
        query = query.where(Product.category == category.strip())
    if status.strip():
        query = query.where(Product.status == status.strip())
    if q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                Product.sku.ilike(pattern),
                Product.name.ilike(pattern),
                Product.category.ilike(pattern),
            )
        )

    sort_col = {
        "id": Product.id,
        "name": Product.name,
        "sku": Product.sku,
        "category": Product.category,
        "unit_price_inr": Product.unit_price_inr,
        "status": Product.status,
    }.get(sort, Product.id)
    query = query.order_by(sort_col.asc() if asc else sort_col.desc())

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(db.scalars(query.offset((page - 1) * size).limit(size)))
    cats = list(
        db.scalars(
            select(Product.category)
            .where(Product.owner_id == owner_id, Product.deleted_at.is_(None))
            .distinct()
            .order_by(Product.category)
        )
    )
    return {
        "items": [serialize_product(r) for r in rows],
        "total": total,
        "page": page,
        "size": size,
        "categories": cats,
    }


def _get_owned_product(db: Session, owner_id: int, product_id: int) -> Product:
    row = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.owner_id == owner_id,
            Product.deleted_at.is_(None),
        )
    )
    if not row:
        raise HTTPException(404, "Product not found in this warehouse.")
    return row


def get_product(db: Session, owner_id: int, product_id: int) -> dict:
    return serialize_product(_get_owned_product(db, owner_id, product_id))


def create_product(db: Session, owner_id: int, payload: ProductInput) -> dict:
    row = Product(owner_id=owner_id, **payload.model_dump())
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A product with this SKU already exists.") from None
    log_audit(
        db,
        owner_id=owner_id,
        actor_id=owner_id,
        entity_type="product",
        entity_id=row.id,
        action="created",
        details={"sku": row.sku, "name": row.name},
    )
    db.commit()
    db.refresh(row)
    return serialize_product(row)


def update_product(
    db: Session, owner_id: int, product_id: int, payload: ProductUpdate
) -> dict:
    row = _get_owned_product(db, owner_id, product_id)
    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(row, k, v)
    row.version += 1
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A product with this SKU already exists.") from None
    log_audit(
        db,
        owner_id=owner_id,
        actor_id=owner_id,
        entity_type="product",
        entity_id=row.id,
        action="updated",
        details={"fields": sorted(changes.keys())},
    )
    db.commit()
    db.refresh(row)
    return serialize_product(row)


def delete_product(db: Session, owner_id: int, product_id: int) -> dict:
    row = _get_owned_product(db, owner_id, product_id)
    has_history = bool(
        db.scalar(
            select(StockTransaction.id).where(StockTransaction.product_id == product_id).limit(1)
        )
        or db.scalar(select(Inventory.id).where(Inventory.product_id == product_id).limit(1))
        or db.scalar(
            select(PurchaseRequestItem.id)
            .where(PurchaseRequestItem.product_id == product_id)
            .limit(1)
        )
    )
    if has_history:
        row.deleted_at = utc_now()
        row.status = "Inactive"
        mode = "soft_deleted"
    else:
        db.delete(row)
        mode = "deleted"
    log_audit(
        db,
        owner_id=owner_id,
        actor_id=owner_id,
        entity_type="product",
        entity_id=product_id,
        action=mode,
        details={"sku": row.sku},
    )
    db.commit()
    return {"id": product_id, "mode": mode}
