from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.database.models import User, UserSession
from app.database.models.user import utc_now


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def active_session(db: Session, user_id: int, session_id: str):
    return db.execute(
        select(User, UserSession.expires_at)
        .join(UserSession)
        .where(
            User.id == user_id,
            User.is_active.is_(True),
            UserSession.id == session_id,
            or_(UserSession.expires_at.is_(None), UserSession.expires_at > utc_now()),
        )
    ).one_or_none()


def revoke_session(db: Session, user_id: int, session_id: str):
    db.execute(
        delete(UserSession).where(
            UserSession.id == session_id, UserSession.user_id == user_id
        )
    )


def revoke_all_sessions(db: Session, user_id: int) -> int:
    res = db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    return int(res.rowcount or 0)


def remove_expired_sessions(db: Session):
    db.execute(delete(UserSession).where(UserSession.expires_at <= utc_now()))
