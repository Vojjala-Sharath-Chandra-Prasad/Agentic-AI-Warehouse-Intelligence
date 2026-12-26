"""Cryptographic OTP challenge lifecycle, cooldowns, and brute-force protection."""

from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import generate_otp, otp_hmac, verify_otp_hmac
from app.database.models.password_reset import PasswordResetChallenge
from app.database.models.user import User, utc_now
from app.database.repositories import password_reset_repository as repo

INVALID_CODE = "Invalid verification code or code has expired."


def _check_send_limit(db: Session, user_id: int, window_start: datetime) -> None:
    # A fresh forgot-password request starts a new challenge but still counts
    # toward the same rolling limit as a resend.
    recent_count = repo.count_challenges_since(db, user_id, window_start)
    if recent_count >= settings.OTP_MAX_RESENDS_WINDOW + 1:
        raise HTTPException(
            429,
            "Too many verification code requests. Please try again later.",
            headers={"Retry-After": str(settings.OTP_RESEND_WINDOW_MINUTES * 60)},
        )


def issue_initial_challenge(db: Session, user: User) -> tuple[PasswordResetChallenge, str]:
    now = utc_now()
    _check_send_limit(db, user.id, now - timedelta(minutes=settings.OTP_RESEND_WINDOW_MINUTES))
    repo.invalidate_open_challenges(db, user.id)
    otp = generate_otp(settings.OTP_LENGTH)
    challenge = repo.create_challenge(
        db,
        user_id=user.id,
        otp_digest=otp_hmac(user.id, otp),
        expire_minutes=settings.OTP_EXPIRE_MINUTES,
        resend_count=0,
        resend_window_started_at=now,
    )
    return challenge, otp


def issue_resend_challenge(db: Session, user: User) -> tuple[PasswordResetChallenge, str]:
    now = utc_now()
    last = repo.get_last_sent_challenge(db, user.id, for_update=True)
    if last and settings.OTP_RESEND_COOLDOWN_SECONDS > 0:
        elapsed = (now - last.last_sent_at).total_seconds()
        if elapsed < settings.OTP_RESEND_COOLDOWN_SECONDS:
            wait_sec = max(1, int(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed))
            raise HTTPException(
                429,
                f"Please wait {wait_sec} seconds before requesting another verification code.",
                headers={"Retry-After": str(wait_sec)},
            )

    window_start = now - timedelta(minutes=settings.OTP_RESEND_WINDOW_MINUTES)
    _check_send_limit(db, user.id, window_start)
    if last and last.resend_window_started_at >= window_start:
        if last.resend_count >= settings.OTP_MAX_RESENDS_WINDOW:
            raise HTTPException(
                429,
                "Too many attempts. Please try again later.",
                headers={"Retry-After": str(settings.OTP_RESEND_WINDOW_MINUTES * 60)},
            )
        next_resends = last.resend_count + 1
        next_window_start = last.resend_window_started_at
    else:
        next_resends = 1
        next_window_start = now

    repo.invalidate_open_challenges(db, user.id)
    otp = generate_otp(settings.OTP_LENGTH)
    challenge = repo.create_challenge(
        db,
        user_id=user.id,
        otp_digest=otp_hmac(user.id, otp),
        expire_minutes=settings.OTP_EXPIRE_MINUTES,
        resend_count=next_resends,
        resend_window_started_at=next_window_start,
    )
    return challenge, otp


def verify_user_otp(
    db: Session, user: User, otp: str, *, ip_address: str | None = None
) -> PasswordResetChallenge:
    challenge = repo.get_latest_challenge(db, user.id, for_update=True)
    if not challenge:
        repo.log_auth_audit(
            db,
            event_type="otp_failed",
            user_id=user.id,
            email=user.email,
            ip_address=ip_address,
            details="No active OTP challenge found.",
        )
        db.commit()
        raise HTTPException(400, "Invalid verification code.")

    now = utc_now()
    if challenge.expires_at <= now:
        challenge.invalidated_at = now
        repo.log_auth_audit(
            db,
            event_type="otp_expired",
            user_id=user.id,
            email=user.email,
            ip_address=ip_address,
            details="Submitted expired OTP challenge.",
        )
        db.commit()
        raise HTTPException(400, "Your verification code has expired.")

    if challenge.verification_attempts >= settings.OTP_MAX_ATTEMPTS:
        challenge.invalidated_at = now
        repo.log_auth_audit(
            db,
            event_type="otp_locked",
            user_id=user.id,
            email=user.email,
            ip_address=ip_address,
            details="Exceeded maximum OTP verification attempts.",
        )
        db.commit()
        raise HTTPException(429, "Too many attempts. Please try again later.")

    if not verify_otp_hmac(user.id, otp, challenge.otp_digest):
        challenge.verification_attempts += 1
        exhausted = challenge.verification_attempts >= settings.OTP_MAX_ATTEMPTS
        if exhausted:
            challenge.invalidated_at = now
        repo.log_auth_audit(
            db,
            event_type="otp_failed",
            user_id=user.id,
            email=user.email,
            ip_address=ip_address,
            details=f"Invalid OTP attempt ({challenge.verification_attempts}/{settings.OTP_MAX_ATTEMPTS}).",
        )
        db.commit()
        if exhausted:
            raise HTTPException(429, "Too many attempts. Please try again later.")
        raise HTTPException(400, "Invalid verification code.")

    challenge.verified_at = now
    challenge.consumed_at = now
    user.email_verified = True
    return challenge
