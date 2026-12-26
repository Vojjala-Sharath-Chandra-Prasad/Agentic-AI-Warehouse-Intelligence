from fastapi import APIRouter, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database.connection import engine

router = APIRouter(tags=["System Health"])


@router.get("/health")
def health_check(response: Response):

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        database_status = "connected"

    except SQLAlchemyError:
        database_status = "disconnected"
        response.status_code = 503

    return {
        "status": (
            "healthy"
            if database_status == "connected"
            else "degraded"
        ),
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "backend": "FastAPI",
        "database": "MySQL",
        "database_status": database_status,
        "faker_locale": settings.FAKER_LOCALE,
        "faker_region": settings.FAKER_REGION,
        "currency": settings.FAKER_CURRENCY,
        "h3_resolution": settings.H3_RESOLUTION,
        "ai_provider": "gemini",
        "ai_configured": bool(settings.gemini_key),
    }