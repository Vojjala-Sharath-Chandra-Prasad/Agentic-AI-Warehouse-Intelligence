from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
)
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pwdlib.exceptions import PwdlibError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import COOKIE, attempts
from app.database.connection import SessionLocal, get_db
from app.schemas.auth import (
    GMAIL_ERROR,
    PASSWORD_POLICY_ERROR,
    Login,
    Registration,
    SessionProfile,
)
from app.schemas.password_reset import (
    ForgotPasswordRequest,
    GenericMessageResponse,
    OTPActionResponse,
    ResendOTPRequest,
    ResetPasswordRequest,
    VerifyOTPRequest,
    VerifyOTPResponse,
)
from app.services import auth, password_reset_service


class AuthRoute(APIRoute):
    """Keep credentials, request bodies and database errors out of responses."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def protected_handler(request: Request):
            if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
                origin = request.headers.get("origin")
                if origin is not None and origin not in settings.FRONTEND_ORIGINS:
                    raise HTTPException(403, "Untrusted request origin.")
                if request.headers.get("sec-fetch-site") == "cross-site":
                    raise HTTPException(403, "Cross-site request denied.")
            try:
                response = await handler(request)
            except RequestValidationError as error:
                if self.tags and "Operations" in self.tags:
                    raise HTTPException(
                        422, "Check the submitted fields and numeric limits."
                    ) from None
                # FastAPI's default validation errors echo the rejected input.
                fields = {
                    "full_name": "Enter a full name of 2 to 120 characters.",
                    "username": "Use 3 to 40 letters, numbers, dots, underscores or hyphens.",
                    "email": GMAIL_ERROR,
                    "phone": "Enter 7 to 15 digits, optionally starting with +.",
                    "password": PASSWORD_POLICY_ERROR,
                    "new_password": PASSWORD_POLICY_ERROR,
                    "confirm_password": "Check the password confirmation.",
                    "otp": "Enter the 6-digit numeric verification code.",
                    "reset_token": "Password reset session is invalid or missing.",
                    "account_type": "Choose Warehouse, Company or Supplier.",
                    "organization_name": "Enter a name of 2 to 160 characters.",
                    "address": "Enter an address of 5 to 500 characters.",
                    "business_type": "Enter a business type of 2 to 100 characters.",
                    "product_categories": "Enter 1 to 20 distinct categories, each up to 60 characters.",
                    "warehouse_capacity_m2": "Enter a positive capacity in m² with up to two decimal places.",
                }
                first = error.errors()[0]
                field = next((part for part in first["loc"] if part in fields), None)
                message = fields.get(field, "Check the submitted fields.")
                if first["type"] in {"union_tag_invalid", "union_tag_not_found"}:
                    message = fields["account_type"]
                if field is None and first["type"] == "value_error":
                    raw_msg = str(first.get("msg", ""))
                    if "at least 8 characters" in raw_msg:
                        message = PASSWORD_POLICY_ERROR
                    else:
                        message = "Passwords must match and cannot contain only spaces."
                raise HTTPException(422, message) from None
            except (SQLAlchemyError, PwdlibError):
                if self.tags and "Operations" in self.tags:
                    raise HTTPException(
                        503, "Warehouse service unavailable. Try again."
                    ) from None
                raise HTTPException(
                    503, "Account service unavailable. Try again."
                ) from None
            response.headers["Cache-Control"] = "no-store"
            return response

        return protected_handler


router = APIRouter(prefix="/auth", tags=["Authentication"], route_class=AuthRoute)
Database = Annotated[Session, Depends(get_db)]


@router.post("/register", response_model=SessionProfile, status_code=201)
def register(
    data: Registration, request: Request, response: Response, db: Database
):
    attempts.check(request, limit=5)
    client_ip = request.client.host if request.client else None
    token, session = auth.register(
        db, data, request.cookies.get(COOKIE), ip_address=client_ip
    )
    set_session_cookie(response, token)
    return session


def set_session_cookie(response: Response, token: str) -> None:
    # Renew browser storage on verified visits so a browser restart keeps the session.
    response.set_cookie(
        COOKIE,
        token,
        max_age=365 * 24 * 60 * 60,
        path="/api",
        httponly=True,
        secure=settings.APP_ENV != "development",
        samesite="strict",
    )


@router.post("/login", response_model=SessionProfile)
def login(data: Login, request: Request, response: Response, db: Database):
    attempts.check(request, limit=10)
    token, profile = auth.login(db, data, request.cookies.get(COOKIE))
    set_session_cookie(response, token)
    return profile


def get_current_session(request: Request, db: Database) -> SessionProfile:
    return auth.current_session(db, request.cookies.get(COOKIE))


@router.get("/me", response_model=SessionProfile)
def me(
    request: Request,
    response: Response,
    session: Annotated[SessionProfile, Depends(get_current_session)],
):
    if session.expires_at is None:
        set_session_cookie(response, request.cookies[COOKIE])
    return session


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Database):
    auth.logout(db, request.cookies.get(COOKIE))
    response.delete_cookie(
        COOKIE,
        path="/api",
        httponly=True,
        secure=settings.APP_ENV != "development",
        samesite="strict",
    )


def recovery_sessions() -> password_reset_service.SessionFactory:
    return SessionLocal


RecoverySessions = Annotated[password_reset_service.SessionFactory, Depends(recovery_sessions)]


def _queue_recovery(
    email: str, request: Request, tasks: BackgroundTasks, sessions: RecoverySessions, *, resend: bool
):
    attempts.check(request, limit=10)
    result = password_reset_service.delivery_response()
    attempts.check_recovery(email, resend=resend)
    tasks.add_task(
        password_reset_service.deliver_reset_otp, sessions, email,
        ip_address=request.client.host if request.client else None, resend=resend,
    )
    return result


@router.post("/forgot-password", response_model=OTPActionResponse)
def forgot_password(
    data: ForgotPasswordRequest, request: Request, tasks: BackgroundTasks, sessions: RecoverySessions
):
    return _queue_recovery(data.email, request, tasks, sessions, resend=False)


@router.post("/resend-otp", response_model=OTPActionResponse)
def resend_otp(
    data: ResendOTPRequest, request: Request, tasks: BackgroundTasks, sessions: RecoverySessions
):
    return _queue_recovery(data.email, request, tasks, sessions, resend=True)


@router.post("/verify-otp", response_model=VerifyOTPResponse)
def verify_otp(
    data: VerifyOTPRequest, request: Request, db: Database
):
    attempts.check(request, limit=10)
    client_ip = request.client.host if request.client else None
    return password_reset_service.verify_otp_and_issue_token(
        db, data.email, data.otp, ip_address=client_ip
    )


@router.post("/reset-password", response_model=GenericMessageResponse)
def reset_password(
    data: ResetPasswordRequest, request: Request, db: Database
):
    attempts.check(request, limit=10)
    client_ip = request.client.host if request.client else None
    return password_reset_service.complete_password_reset(
        db,
        data.reset_token,
        data.new_password.get_secret_value(),
        ip_address=client_ip,
    )
