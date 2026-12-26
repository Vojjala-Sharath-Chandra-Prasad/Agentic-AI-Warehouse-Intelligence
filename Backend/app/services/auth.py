from datetime import UTC
from secrets import token_hex

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import create_token, dummy_hash, passwords, read_token
from app.database.models import Role, User, UserSession
from app.database.repositories import password_reset_repository as audit_repo
from app.database.repositories import users
from app.schemas.auth import (
    CompanyRegistration,
    Login,
    Profile,
    Registration,
    SessionProfile,
    SupplierRegistration,
    WarehouseRegistration,
)
from app.services.operations import register_site


def register(
    db: Session,
    data: Registration,
    previous_token: str | None = None,
    *,
    ip_address: str | None = None,
) -> tuple[str, SessionProfile]:
    user = User(
        full_name=data.full_name,
        email=data.email,
        username=data.username or "user-" + token_hex(10),
        phone=data.phone,
        organization_name=data.organization_name,
        address=data.address,
        city=data.city,
        state=data.state,
        postal_code=data.postal_code,
        country=data.country or "India",
        latitude=data.latitude,
        longitude=data.longitude,
        google_place_id=data.google_place_id,
        data_source="places_autocomplete" if data.google_place_id else "application",
        is_demo=False,
        email_verified=False,
    )
    if isinstance(data, WarehouseRegistration):
        user.role = Role.warehouse
        user.warehouse_capacity_m2 = data.warehouse_capacity_m2
        user.location_category = "Existing warehouse"
    elif isinstance(data, SupplierRegistration):
        user.role = Role.supplier
        user.product_categories = data.product_categories
        user.location_category = "Supplier location"
    elif isinstance(data, CompanyRegistration):
        user.role = Role.company
        user.business_type = data.business_type
        user.location_category = "Company location"
    else:
        raise HTTPException(422, "Choose an account type.")
    user.password_hash = passwords.hash(data.password.get_secret_value())
    db.add(user)
    try:
        db.flush()
        if user.role == Role.warehouse:
            register_site(db, user)
        token, session_id = create_token(user.id)
        previous = read_token(previous_token)
        if previous:
            users.revoke_session(db, *previous)
        users.remove_expired_sessions(db)
        db.add(UserSession(id=session_id, user_id=user.id))
        audit_repo.log_auth_audit(
            db,
            event_type="register_auto_login",
            user_id=user.id,
            email=user.email,
            ip_address=ip_address,
            details=f"Registered {user.role.value} account and created authenticated session.",
        )
        profile = SessionProfile(user=Profile.model_validate(user))
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if error.orig.args[0] != 1062:  # MySQL duplicate key
            raise
        raise HTTPException(409, "Email or username already registered.") from None
    return token, profile


def login(
    db: Session, data: Login, previous_token: str | None
) -> tuple[str, SessionProfile]:
    user = users.find_by_email(db, data.email)
    verified_hash = user.password_hash if user else dummy_hash
    valid = passwords.verify(data.password.get_secret_value(), verified_hash)
    if not valid or not user:
        raise HTTPException(401, "Email or password is incorrect.")

    # A reset can commit while Argon2 runs. Re-read under the same account lock
    # as reset before adding a new session with the previously verified hash.
    user = db.get(User, user.id, with_for_update=True, populate_existing=True)
    if (
        not user
        or not user.is_active
        or (user.is_demo and not settings.local_development)
        or user.password_hash != verified_hash
    ):
        raise HTTPException(401, "Email or password is incorrect.")
    if data.account_type is not None and data.account_type != user.role:
        raise HTTPException(
            403,
            "This account belongs to another role. Select the correct role and try again.",
        )

    token, session_id = create_token(user.id)
    previous = read_token(previous_token)
    if previous:
        users.revoke_session(db, *previous)
    users.remove_expired_sessions(db)
    db.add(UserSession(id=session_id, user_id=user.id))
    profile = SessionProfile(user=Profile.model_validate(user))
    db.commit()
    return token, profile


def current_session(db: Session, token: str | None) -> SessionProfile:
    identity = read_token(token)
    row = users.active_session(db, *identity) if identity else None
    if not row:
        raise HTTPException(401, "Sign in to continue.")
    user, expires = row
    if user.is_demo and not settings.local_development:
        raise HTTPException(401, "Sign in to continue.")
    return SessionProfile(
        user=Profile.model_validate(user),
        expires_at=expires.replace(tzinfo=UTC) if expires else None,
    )


def logout(db: Session, token: str | None):
    identity = read_token(token)
    if identity:
        users.revoke_session(db, *identity)
        db.commit()
