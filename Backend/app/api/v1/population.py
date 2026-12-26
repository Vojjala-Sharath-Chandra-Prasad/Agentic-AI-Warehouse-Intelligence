from fastapi import APIRouter

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.schemas.population import PopulationRequest
from app.services import population

router = APIRouter(
    prefix="/warehouse/population-analysis", tags=["Operations"], route_class=AuthRoute
)


@router.get("")
def population_overview(user: Admin, db: Database):
    return population.overview(db, user.id)


@router.post("", status_code=201)
def run_population_analysis(body: PopulationRequest, user: Admin, db: Database):
    return population.run(db, user.id, body)
