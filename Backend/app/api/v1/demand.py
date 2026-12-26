from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import select

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.database.models.data import DataRecord
from app.database.repositories.operations import IST
from app.forecasting.demand import Period, forecast

router = APIRouter(prefix="/warehouse", tags=["Operations"], route_class=AuthRoute)


@router.get("/demand-forecast")
def demand_forecast(
    user: Admin,
    db: Database,
    period: Period = "30d",
    horizon: Literal["7", "30", "90"] = "7",
):
    sources = {"orders": [], "products": []}
    for dataset, payload in db.execute(
        select(DataRecord.dataset, DataRecord.payload)
        .where(DataRecord.owner_id == user.id, DataRecord.dataset.in_(sources.keys()))
        .order_by(DataRecord.id)
    ):
        sources[dataset].append(payload)
    today = (datetime.now(UTC) + IST).date()
    return forecast(sources["orders"], sources["products"], period, int(horizon), today)
