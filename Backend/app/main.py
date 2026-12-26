from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.v1 import maps as maps_api
from app.config import settings

# Initialize FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "An Agentic AI powered enterprise platform for "
        "warehouse intelligence, demand forecasting, "
        "geospatial planning, space optimization, "
        "digital twin simulation and decision support."
    ),
    # Never return exception tracebacks (which can contain request credentials).
    debug=False,
)


# Configure frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register centralized API router
app.include_router(
    api_router,
    prefix=settings.API_PREFIX,
)
app.include_router(maps_api.router, prefix="/api")


# Application root endpoint
@app.get("/", tags=["Application"])
def root():
    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "environment": settings.APP_ENV,
        "documentation": "/docs",
        "health_check": f"{settings.API_PREFIX}/health",
    }
