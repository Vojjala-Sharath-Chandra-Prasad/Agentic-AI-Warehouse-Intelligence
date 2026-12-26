from typing import Literal

from fastapi import APIRouter

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.services import cost_evaluation

router = APIRouter(
    prefix="/warehouse/cost-evaluation",
    tags=["Operations"],
    route_class=AuthRoute,
)


@router.get("")
def cost_evaluation_overview(
    user: Admin,
    db: Database,
    target_area_m2: Literal["2500", "5000", "10000", "20000"] = "5000",
):
    return cost_evaluation.overview(db, user.id, int(target_area_m2))
