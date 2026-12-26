"""Transactional password reset service orchestrating Gmail OTPs, reset tokens, and session revocation."""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import timedelta
from secrets import token_urlsafe
from time import monotonic, sleep

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import hash_reset_token, passwords
from app.database.models import User
from app.database.models.password_reset import (
    PasswordResetChallenge,
    PasswordResetToken,
)
from app.database.models.user import utc_now
from app.database.repositories import password_reset_repository as repo
from app.database.repositories import users as users_repo
from app.services import email_service, otp_service

GENERIC_FORGOT_MSG = (
    "If an account exists with this Gmail address, a verification code will be sent shortly."
)
DELIVERY_ERROR = "Unable to deliver verification email. Please try again later."
INVALID_TOKEN = "Password reset session is invalid or has already been used."


def _find_reset_user(db: Session, email: str) -> User | None:
    # Lock the account before reading challenges or tokens. Demo identifiers
    # are synthetic and must never be used as email destinations.
    return db.scalar(
        select(User)
        .where(User.email == email, User.is_active.is_(True), User.is_demo.is_(False))
        .with_for_update()
    )


SessionFactory = Callable[[], AbstractContextManager[Session]]
logger = logging.getLogger(__name__)


def delivery_response() -> dict:
    """Only a system-wide configuration error may change this public response."""
    try:
        email_service.validate_mail_config()
    except email_service.EmailDeliveryError as exc:
        raise HTTPException(503, str(exc)) from None
    return {
        "message": GENERIC_FORGOT_MSG,
        "expires_in_seconds": settings.OTP_EXPIRE_MINUTES * 60,
        "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
    }


def deliver_reset_otp(
    sessions: SessionFactory, email: str, *, ip_address: str | None, resend: bool
) -> None:
    """Runs after the HTTP body has been sent. Never reuse a request-scoped session."""
    try:
        with sessions() as db:
            user = _find_reset_user(db, email)
            if user is None:
                return
            try:
                issue = otp_service.issue_resend_challenge if resend else otp_service.issue_initial_challenge
                challenge, otp = issue(db, user)
            except HTTPException as error:
                # The persistent per-user limits still apply across workers and restarts.
                if error.status_code == 429:
                    return
                raise
            user_id, challenge_id, recipient = user.id, challenge.id, user.email
            repo.log_auth_audit(
                db, event_type="otp_resent" if resend else "forgot_password_requested",
                user_id=user_id, email=email, ip_address=ip_address,
                details=f"Issued password reset challenge #{challenge_id}.",
            )
            # Release the account lock before network I/O. Neither an OTP check
            # nor another recovery request should wait for the SMTP timeout.
            db.commit()

        try:
            email_service.send_password_reset_otp(recipient, otp)
        except (email_service.EmailDeliveryError, OSError, UnicodeError):
            with sessions() as db:
                # Retain the failed attempt for throttling. A later challenge
                # issued while the server was sending must remain usable.
                db.execute(
                    update(PasswordResetChallenge).where(
                        PasswordResetChallenge.id == challenge_id,
                        PasswordResetChallenge.consumed_at.is_(None),
                        PasswordResetChallenge.invalidated_at.is_(None),
                    ).values(invalidated_at=utc_now())
                )
                repo.log_auth_audit(
                    db, event_type="smtp_delivery_failed", user_id=user_id,
                    email=email, ip_address=ip_address, details=DELIVERY_ERROR,
                )
                db.commit()
    except (SQLAlchemyError, HTTPException):
        # Provider and driver diagnostics may include private data.
        logger.error("Password recovery task could not complete.")


def verify_otp_and_issue_token(
    db: Session, email: str, otp: str, *, ip_address: str | None = None
) -> dict:
    start = monotonic()
    user = _find_reset_user(db, email)
    try:
        if not user:
            db.rollback()
            raise HTTPException(400, otp_service.INVALID_CODE)
        challenge = otp_service.verify_user_otp(db, user, otp, ip_address=ip_address)
    except HTTPException as error:
        if error.status_code not in (400, 429):
            raise
        # Expiry and lockout are private. Pad invalid attempts after releasing
        # the database lock to cover the extra challenge update and audit work.
        sleep(max(0.0, 0.05 - (monotonic() - start)))
        raise HTTPException(400, otp_service.INVALID_CODE) from None
    repo.invalidate_user_reset_tokens(db, user.id)

    raw_token = token_urlsafe(32)
    now = utc_now()
    reset_ttl = settings.RESET_TOKEN_EXPIRE_MINUTES * 60
    db.add(
        PasswordResetToken(
            user_id=user.id,
            challenge_id=challenge.id,
            token_hash=hash_reset_token(raw_token),
            expires_at=now + timedelta(minutes=settings.RESET_TOKEN_EXPIRE_MINUTES),
        )
    )
    repo.log_auth_audit(
        db,
        event_type="otp_verified",
        user_id=user.id,
        email=user.email,
        ip_address=ip_address,
        details=f"Verified OTP challenge #{challenge.id} and issued single-use reset token.",
    )
    db.commit()
    return {
        "message": "Verification code confirmed.",
        "reset_token": raw_token,
        "expires_in_seconds": reset_ttl,
    }


def complete_password_reset(
    db: Session, reset_token: str, new_password: str, *, ip_address: str | None = None
) -> dict:
    token_hash = hash_reset_token(reset_token.strip())
    # Resolve the account first so every reset path locks in the same order.
    user_id = db.scalar(
        select(PasswordResetToken.user_id).where(PasswordResetToken.token_hash == token_hash)
    )
    if user_id is None:
        raise HTTPException(400, INVALID_TOKEN)
    user = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if not user or not user.is_active or user.is_demo:
        raise HTTPException(400, INVALID_TOKEN)
    token_row = repo.get_token_by_hash(db, token_hash, for_update=True)
    if not token_row or token_row.user_id != user_id or token_row.used_at is not None:
        raise HTTPException(400, INVALID_TOKEN)

    now = utc_now()
    if token_row.expires_at <= now:
        token_row.used_at = now
        db.commit()
        raise HTTPException(400, "Password reset session has expired. Verify a new code.")

    user.password_hash = passwords.hash(new_password)
    token_row.used_at = now
    repo.invalidate_open_challenges(db, user.id)
    repo.invalidate_user_reset_tokens(db, user.id)
    revoked_count = users_repo.revoke_all_sessions(db, user.id)
    repo.log_auth_audit(
        db,
        event_type="password_reset_completed",
        user_id=user.id,
        email=user.email,
        ip_address=ip_address,
        details=f"Password updated cleanly; revoked {revoked_count} active session(s).",
    )
    db.commit()
    return {
        "message": "Your password has been reset successfully. Please sign in using your new password."
    }
