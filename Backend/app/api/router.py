from fastapi import APIRouter

from app.api.v1 import (
    accessibility,
    agents,
    auth,
    company_portal,
    coordinator,
    cost_evaluation,
    data,
    demand,
    geo,
    health,
    inventory,
    maps,
    operations,
    optimization,
    population,
    products,
    purchase_requests,
    reports,
    suppliers,
    warehouse_layout,
)

api_router = APIRouter()


# System health endpoints
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(operations.router)
api_router.include_router(company_portal.router)
api_router.include_router(data.router)
api_router.include_router(geo.router)
api_router.include_router(population.router)
api_router.include_router(demand.router)
api_router.include_router(accessibility.router)
api_router.include_router(cost_evaluation.router)
api_router.include_router(coordinator.router)
api_router.include_router(products.router)
api_router.include_router(inventory.router)
api_router.include_router(maps.router)
api_router.include_router(suppliers.router)
api_router.include_router(purchase_requests.router)
api_router.include_router(warehouse_layout.router)
api_router.include_router(optimization.router)
api_router.include_router(agents.router)
api_router.include_router(reports.router)
