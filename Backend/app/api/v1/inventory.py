from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import PositiveInt

from app.agents import inventory_agent
from app.api.v1.auth import AuthRoute, Database, get_current_session
from app.api.v1.operations import Admin
from app.database.models import Role
from app.schemas.auth import Profile, SessionProfile
from app.schemas.inventory import StockAdjustmentInput, StockChangeInput
from app.services import inventory_seed, stock_service

router = APIRouter(tags=["Inventory"], route_class=AuthRoute)


def _warehouse_or_company(
    session: Annotated[SessionProfile, Depends(get_current_session)],
) -> Profile:
    if session.user.role not in (Role.warehouse, Role.company):
        raise HTTPException(403, "Suppliers cannot access warehouse inventory.")
    return session.user


Viewer = Annotated[Profile, Depends(_warehouse_or_company)]


@router.get("/inventory")
def list_inventory(
    user: Viewer,
    db: Database,
    q: str = "",
    warehouse_id: PositiveInt | None = None,
    category: str = "",
    status: str = "",
    company_id: PositiveInt | None = None,
    sort: str = "id",
    asc: bool = False,
    page: int = Query(default=1, ge=1, le=500),
    size: int = Query(default=20, ge=1, le=100),
):
    return stock_service.list_inventory(
        db,
        user,
        q=q,
        warehouse_id=warehouse_id,
        category=category,
        status=status,
        company_id=company_id,
        sort=sort,
        asc=asc,
        page=page,
        size=size,
    )


@router.get("/inventory/summary")
def inventory_summary(user: Viewer, db: Database, include_deliveries: bool = False):
    result = stock_service.summary(db, user)
    if include_deliveries and user.role == Role.warehouse:
        result["inbound_deliveries"] = stock_service.inbound_deliveries(db, user.id)
    return result


@router.get("/inventory/low-stock")
def low_stock(user: Viewer, db: Database):
    return stock_service.list_inventory(
        db, user, status="Low stock", page=1, size=100
    )


@router.get("/inventory/out-of-stock")
def out_of_stock(user: Viewer, db: Database):
    return stock_service.list_inventory(
        db, user, status="Out of stock", page=1, size=100
    )


@router.get("/inventory/transactions")
def list_transactions(
    user: Admin,
    db: Database,
    tx_type: str = "",
    warehouse_id: PositiveInt | None = None,
    page: int = Query(default=1, ge=1, le=500),
    size: int = Query(default=30, ge=1, le=100),
):
    return stock_service.list_transactions(
        db, user.id, tx_type=tx_type, warehouse_id=warehouse_id, page=page, size=size
    )


@router.get("/inventory/alerts")
def list_alerts(user: Admin, db: Database, status: str = "Open"):
    return {"items": stock_service.list_alerts(db, user.id, status=status)}


@router.get("/inventory/analytics")
def inventory_analytics(user: Viewer, db: Database):
    return stock_service.analytics(db, user)


@router.post("/inventory/seed-sample")
def seed_sample_inventory(user: Admin, db: Database):
    return inventory_seed.seed_development_inventory(db, user.id)


@router.get("/inventory/{inventory_id}")
def get_inventory(inventory_id: PositiveInt, user: Viewer, db: Database):
    return stock_service.get_inventory_item(db, user, inventory_id)


@router.post("/inventory/stock-in")
def stock_in(payload: StockChangeInput, user: Admin, db: Database):
    return stock_service.stock_in(db, user.id, user.id, payload)


@router.post("/inventory/stock-out")
def stock_out(payload: StockChangeInput, user: Admin, db: Database):
    return stock_service.stock_out(db, user.id, user.id, payload)


@router.post("/inventory/adjustments")
def stock_adjustment(payload: StockAdjustmentInput, user: Admin, db: Database):
    return stock_service.adjust_stock(db, user.id, user.id, payload)


@router.post("/agents/inventory/analyze")
def analyze_inventory(user: Admin, db: Database):
    return inventory_agent.run_inventory_analysis(db, user.id)


@router.get("/agents/inventory/recommendations")
def inventory_recommendations(user: Admin, db: Database):
    return inventory_agent.run_inventory_analysis(db, user.id)
