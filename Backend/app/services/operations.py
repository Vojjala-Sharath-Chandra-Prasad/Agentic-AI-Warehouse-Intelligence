from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database.models import Role, User
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    StockMovement,
    Supplier,
    WarehouseProposal,
)
from app.database.models.user import utc_now
from app.database.repositories.operations import activity, require_owned

PAGES = {Facility: "facilities", Inventory: "inventory", Supplier: "suppliers"}
REQUEST_ACTIONS = {
    "Submitted": {"Under review"},
    "Under review": {"Approved", "Rejected"},
}


def commit(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if exc.orig.args[0] == 1062:
            raise HTTPException(
                409, "That name already exists in this workspace or warehouse."
            ) from None
        raise


def register_site(db, user):
    db.add(
        Facility(
            owner_id=user.id,
            name=user.organization_name,
            city=user.city or user.address,
            address=user.address[:255] if user.address else None,
            state=user.state,
            postal_code=user.postal_code,
            country=user.country or "India",
            latitude=user.latitude,
            longitude=user.longitude,
            google_place_id=user.google_place_id,
            location_category="Existing warehouse",
            data_source="places_autocomplete" if user.google_place_id else "application",
            is_demo=bool(getattr(user, "is_demo", False)),
            capacity=user.warehouse_capacity_m2,
        )
    )
    db.add(
        activity(user.id, "facilities", "Warehouse registered", user.organization_name)
    )


def save_record(db, owner, model, values, key=None, version=None):
    stage_record(db, owner, model, values, key, version)
    commit(db)


def stage_record(db, owner, model, values, key=None, version=None):
    """Share validation, stock movements and audit logging with atomic imports."""
    fields = values.model_dump()
    if model is Inventory:
        require_owned(db, Facility, owner, values.facility_id)
        if values.proposal_id is not None and not db.scalar(
            select(WarehouseProposal.id)
            .join(CompanyRequest)
            .where(
                WarehouseProposal.id == values.proposal_id,
                WarehouseProposal.facility_id == values.facility_id,
                CompanyRequest.owner_id == owner,
                WarehouseProposal.status == "Accepted",
            )
        ):
            raise HTTPException(422, "Select an accepted assignment at this warehouse.")
    if key is None:
        row = model(**fields)
        if model is not Inventory:
            row.owner_id = owner
        old_quantity = 0
        db.add(row)
    else:
        row = require_owned(db, model, owner, key)
        if row.version != version:
            raise HTTPException(
                409, "This record changed. Close the editor and refresh before editing."
            )
        if model is Inventory and row.facility_id != values.facility_id:
            raise HTTPException(
                422, "A stock item cannot be moved by editing its warehouse."
            )
        if model is Inventory and row.proposal_id != values.proposal_id:
            raise HTTPException(409, "A stock item's customer cannot be changed.")
        if model is Facility:
            reserved = sum(
                db.scalars(
                    select(CompanyRequest.capacity)
                    .join(WarehouseProposal)
                    .where(
                        WarehouseProposal.facility_id == key,
                        WarehouseProposal.status == "Accepted",
                    )
                    .with_for_update()
                )
            )
            if values.used < reserved:
                raise HTTPException(
                    409, "Occupied area must include all accepted Company assignments."
                )
        old_quantity = getattr(row, "quantity", 0)
        for field, value in fields.items():
            setattr(row, field, value)
        row.version += 1
    if model is Inventory and row.quantity != old_quantity:
        db.add(StockMovement(item=row, delta=row.quantity - old_quantity))
    kind = {Facility: "Warehouse", Inventory: "Stock item", Supplier: "Supplier"}[model]
    detail = row.name
    if model is Inventory:
        detail += f" · {row.quantity} units"
    db.add(
        activity(owner, PAGES[model], kind + (" updated" if key else " added"), detail)
    )
    return row


def submit_request(db, user, values):
    fields = values.model_dump()
    company_id = None
    owner = user.id
    if user.role == Role.company:
        owner = fields.pop("provider_id")
        if not db.scalar(
            select(User.id).where(
                User.id == owner, User.is_active.is_(True), User.role == Role.warehouse
            )
        ):
            raise HTTPException(404, "Warehouse provider unavailable.")
        company_id = user.id
        fields["company"] = user.organization_name or user.full_name
    row = CompanyRequest(owner_id=owner, company_id=company_id, **fields)
    db.add(row)
    db.add(
        activity(
            owner, "requests", "New company request", row.company + " · " + row.city
        )
    )
    commit(db)


def review_request(db, owner, key, status):
    row = require_owned(db, CompanyRequest, owner, key)
    if status not in REQUEST_ACTIONS.get(row.status, set()):
        raise HTTPException(
            409, "Status changed or action unavailable. Refresh and try again."
        )
    row.status = status
    if status == "Under review":
        row.reviewed_at = utc_now()
    else:
        row.decided_at = utc_now()
    db.add(activity(owner, "requests", f"Request #{key} · {status}", row.company))
    commit(db)
