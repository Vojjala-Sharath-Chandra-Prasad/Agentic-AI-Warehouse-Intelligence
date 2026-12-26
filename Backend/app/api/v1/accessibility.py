from typing import Literal

from fastapi import APIRouter

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.services import accessibility

router = APIRouter(
    prefix="/warehouse/accessibility-analysis",
    tags=["Operations"],
    route_class=AuthRoute,
)


@router.get("")
def accessibility_overview(
    user: Admin,
    db: Database,
    max_time_min: Literal["60", "90", "120", "180"] = "120",
):
    return accessibility.overview(db, user.id, int(max_time_min))
