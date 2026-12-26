from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response

from app.api.v1.auth import AuthRoute, Database, get_current_session
from app.schemas.auth import Profile, SessionProfile
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["Reports"], route_class=AuthRoute)


def _current_user(
    session: Annotated[SessionProfile, Depends(get_current_session)],
) -> Profile:
    return session.user


CurrentUser = Annotated[Profile, Depends(_current_user)]


@router.get("/catalog")
def list_reports(user: CurrentUser):
    return {"items": report_service.list_authorized_reports(user)}


@router.get("/{report_key}")
def get_report(report_key: str, user: CurrentUser, db: Database):
    return report_service.generate_report(db, user, report_key)


@router.get("/{report_key}/export")
def export_report(
    report_key: str,
    user: CurrentUser,
    db: Database,
    format: Literal["csv", "pdf"] = "csv",
):
    report = report_service.generate_report(db, user, report_key)
    if format == "pdf":
        pdf_bytes = report_service.export_report_pdf(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{report_key}-report.pdf"'},
        )
    csv_text = report_service.export_report_csv(report)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{report_key}-report.csv"'},
    )
