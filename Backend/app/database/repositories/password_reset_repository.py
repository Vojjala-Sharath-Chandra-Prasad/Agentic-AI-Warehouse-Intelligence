"""Database repository for OTP challenges, single-use reset tokens, and auth audit logs."""

from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database.models.password_reset import (
    AuthAuditLog,
    PasswordResetChallenge,
    PasswordResetToken,
)
from app.database.models.user import utc_now


def log_auth_audit(
    db: Session,
    *,
    event_type: str,
    user_id: int | None = None,
    email: str | None = None,
    ip_address: str | None = None,
    details: str = "",
) -> AuthAuditLog:
    row = AuthAuditLog(
        user_id=user_id,
        email=email[:254] if email else None,
        event_type=event_type[:64],
        ip_address=ip_address[:64] if ip_address else None,
        details=details[:400],
    )
    db.add(row)
    return row


def get_latest_challenge(
    db: Session, user_id: int, *, for_update: bool = False
) -> PasswordResetChallenge | None:
    q = (
        select(PasswordResetChallenge)
        .where(
            PasswordResetChallenge.user_id == user_id,
            PasswordResetChallenge.invalidated_at.is_(None),
            PasswordResetChallenge.consumed_at.is_(None),
        )
        .order_by(PasswordResetChallenge.id.desc())
        .limit(1)
    )
    if for_update:
        q = q.with_for_update()
    return db.scalar(q)


def get_last_sent_challenge(
    db: Session, user_id: int, *, for_update: bool = False
) -> PasswordResetChallenge | None:
    q = (
        select(PasswordResetChallenge)
        .where(PasswordResetChallenge.user_id == user_id)
        .order_by(PasswordResetChallenge.id.desc())
        .limit(1)
    )
    if for_update:
        q = q.with_for_update()
    return db.scalar(q)


def count_challenges_since(db: Session, user_id: int, since: datetime) -> int:
    val = db.scalar(
        select(func.count(PasswordResetChallenge.id)).where(
            PasswordResetChallenge.user_id == user_id,
            PasswordResetChallenge.created_at >= since,
        )
    )
    return int(val or 0)


def invalidate_open_challenges(
    db: Session, user_id: int, *, exclude_id: int | None = None
) -> None:
    now = utc_now()
    q = update(PasswordResetChallenge).where(
        PasswordResetChallenge.user_id == user_id,
        PasswordResetChallenge.invalidated_at.is_(None),
        PasswordResetChallenge.consumed_at.is_(None),
    )
    if exclude_id is not None:
        q = q.where(PasswordResetChallenge.id != exclude_id)
    db.execute(q.values(invalidated_at=now))


def invalidate_user_reset_tokens(db: Session, user_id: int) -> None:
    now = utc_now()
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )


def get_token_by_hash(
    db: Session, token_hash: str, *, for_update: bool = False
) -> PasswordResetToken | None:
    q = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    if for_update:
        q = q.with_for_update()
    return db.scalar(q)


def create_challenge(
    db: Session,
    *,
    user_id: int,
    otp_digest: str,
    expire_minutes: int,
    resend_count: int = 0,
    resend_window_started_at: datetime | None = None,
) -> PasswordResetChallenge:
    now = utc_now()
    ch = PasswordResetChallenge(
        user_id=user_id,
        otp_digest=otp_digest,
        expires_at=now + timedelta(minutes=expire_minutes),
        verification_attempts=0,
        resend_count=resend_count,
        last_sent_at=now,
        resend_window_started_at=resend_window_started_at or now,
    )
    db.add(ch)
    db.flush()
    return ch
