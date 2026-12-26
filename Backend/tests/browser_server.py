"""Local browser-test entry point. Never run it as the development API."""

from secrets import token_urlsafe

import uvicorn
from sqlalchemy import select

from tests import bootstrap  # noqa: F401 - configure MySQL before app imports

# isort: split
from app.api.v1 import auth as auth_api
from app.api.v1.auth import Database
from app.api.v1.operations import Admin
from app.config import settings
from app.core.security import AttemptLimiter
from app.database.models.inventory import SupplierProfile
from app.database.models.operations import Facility, Inventory
from app.main import app
from app.services import email_service
from tests.isolated_db import isolated_database
from tests.warehouse_fixtures import existing_assignment

_CAPTURED_OTP_OUTBOX: dict[str, str] = {}


class _BrowserLimiter(AttemptLimiter):
    """Allow sequential multi-role E2E suites from loopback without 60s stalls."""

    def check(self, request, limit: int):
        return super().check(request, max(limit, 100))


def _capture_otp_email(recipient_email: str, otp: str) -> None:
    """Capture generated OTPs for isolated browser tests without touching external Gmail servers."""
    _CAPTURED_OTP_OUTBOX[recipient_email.lower()] = otp


@app.get("/__test__/last-otp")
def _get_last_test_otp(email: str):
    return {"email": email.lower(), "otp": _CAPTURED_OTP_OUTBOX.get(email.lower())}


if __name__ == "__main__":
    @app.post("/api/v1/__test__/supplier-history")
    def supplier_history(supplier_name: str, user: Admin, db: Database):
        supplier = db.scalars(select(SupplierProfile).where(SupplierProfile.name == supplier_name)).one()
        for name, quantity in [("Safety Gloves Pack", 40), ("Euro Wooden Pallets", 25)]:
            line = db.scalars(select(Inventory).join(Facility).where(
                Facility.owner_id == user.id, Inventory.name == name
            )).one()
            existing_assignment(db, line.id, supplier.id, quantity)
        db.commit()

    settings.JWT_SECRET_KEY = token_urlsafe(48)
    settings.FRONTEND_ORIGINS[:] = ["http://127.0.0.1:5174"]
    settings.GOOGLE_MAPS_SERVER_API_KEY = ""
    settings.GOOGLE_MAPS_PLATFORM_API = ""
    settings.GOOGLE_MAPS_API_KEY = ""
    settings.GEMINI_API_KEY = ""
    auth_api.attempts = _BrowserLimiter()
    email_service.validate_mail_config = lambda: None
    email_service.send_password_reset_otp = _capture_otp_email
    with isolated_database(app):
        uvicorn.run(app, host="127.0.0.1", port=8001, log_level="warning")
