"""Role-scoped multi-module analytical reports with JSON, CSV, and PDF exports."""

import csv
import io
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import inventory_agent
from app.config import settings
from app.database.models import Role
from app.database.models.data import DataRecord
from app.database.models.operations import CoordinatorRun, Facility
from app.database.models.slotting_recommendation import (
    OptimizationMetric,
    OptimizationRun,
)
from app.database.models.storage_location import StorageBin
from app.database.models.user import utc_now
from app.database.repositories.data import serialize_collection
from app.database.repositories.operations import IST, stamp
from app.forecasting.demand import forecast as forecast_demand
from app.schemas.auth import Profile
from app.services import accessibility as acc_service
from app.services import cost_evaluation as cost_service
from app.services import replenishment_service, stock_service
from app.services.pdf_writer import build_pdf_report

REPORT_DEFINITIONS = [
    ("location-planning", "Warehouse Location Planning Report", ["warehouse", "company"]),
    ("population-analysis", "Population Analysis Report", ["warehouse"]),
    ("demand-forecasting", "Demand Forecasting Report", ["warehouse"]),
    ("accessibility-analysis", "Accessibility Analysis Report", ["warehouse"]),
    ("cost-evaluation", "Cost and Suitability Evaluation Report", ["warehouse"]),
    ("inventory-status", "Inventory Status Report", ["warehouse", "company"]),
    ("low-stock", "Low-Stock Analysis Report", ["warehouse", "company"]),
    ("supplier-requests", "Supplier Requests Report", ["supplier"]),
    ("space-utilization", "Warehouse Space Utilization Report", ["warehouse"]),
    ("slotting-optimization", "Product Slotting Optimization Report", ["warehouse"]),
]


def list_authorized_reports(user: Profile) -> list[dict]:
    r_name = user.role.value
    return [
        {"key": key, "title": title, "formats": ["json", "csv", "pdf"]}
        for key, title, roles in REPORT_DEFINITIONS
        if r_name in roles
    ]


def generate_report(db: Session, user: Profile, report_key: str) -> dict:
    match = next(((k, t, roles) for k, t, roles in REPORT_DEFINITIONS if k == report_key), None)
    if not match:
        raise HTTPException(404, "Report type not found.")
    key, title, roles = match
    if user.role.value not in roles:
        raise HTTPException(403, f"Role '{user.role.value}' is not authorized to view '{title}'.")

    org = user.organization_name or user.full_name
    generated_at = stamp(utc_now())
    columns: list[str] = []
    rows: list[list[str]] = []
    summary: dict = {}
    recommendations: list[str] = []
    limitations: list[str] = []

    if key == "location-planning":
        q = select(CoordinatorRun)
        q = (
            q.where(CoordinatorRun.provider_id == user.id)
            if user.role == Role.warehouse
            else q.where(CoordinatorRun.company_id == user.id)
        )
        runs = list(db.scalars(q.order_by(CoordinatorRun.id.desc()).limit(10)))
        columns = ["Run ID", "Location", "Overall Score", "Status", "Created"]
        for r in runs:
            top = (r.recommendations or [{}])[0]
            rows.append(
                [
                    f"#{r.id}",
                    str(top.get("location_name") or top.get("region_name") or "Pending"),
                    str(top.get("overall_score", "—")),
                    r.status,
                    stamp(r.created_at),
                ]
            )
        summary = {"total_planning_runs": len(runs)}
        if not runs:
            limitations.append("No location planning runs executed for this organization yet.")

    elif key == "population-analysis":
        recs = list(
            db.scalars(
                select(DataRecord).where(
                    DataRecord.owner_id == user.id, DataRecord.dataset == "population"
                )
            )
        )
        columns = ["Area / City", "Population", "Density (/km2)", "Growth Rate %"]
        for rec in recs[:50]:
            d = serialize_collection(rec)
            area = str(d.get("area_name") or d.get("city") or rec.id)
            city = str(d.get("city") or "")
            label = f"{area} ({city})" if city and area != city else area
            rows.append(
                [
                    label,
                    str(d.get("population", "—")),
                    str(d.get("density_per_km2") if d.get("density_per_km2") is not None else "—"),
                    str(d.get("growth_rate_pct") if d.get("growth_rate_pct") is not None else "—"),
                ]
            )
        summary = {"population_records": len(recs)}
        if not recs:
            limitations.append("No population dataset rows uploaded yet.")

    elif key == "demand-forecasting":
        orders, catalog = [], []
        for rec in db.scalars(
            select(DataRecord).where(
                DataRecord.owner_id == user.id,
                DataRecord.dataset.in_(["orders", "products"]),
            )
        ):
            obj = serialize_collection(rec)
            (orders if rec.dataset == "orders" else catalog).append(obj)
        today = (datetime.now() + IST).date()
        rep = forecast_demand(orders, catalog=catalog, period="90d", horizon=30, today=today)
        columns = ["Product", "Orders", "Historical Qty", "Predicted (30d)"]
        for p in rep.get("products") or []:
            pred = p.get("predicted")
            rows.append(
                [
                    str(p.get("name", "")),
                    str(p.get("orders", 0)),
                    str(p.get("quantity", 0)),
                    str(round(float(pred), 2)) if pred is not None else "—",
                ]
            )
        summary = {
            "status": rep.get("status"),
            "orders": rep.get("orders", 0),
            "predicted_30d": rep.get("predicted"),
        }
        if rep.get("reason"):
            limitations.append(str(rep["reason"]))

    elif key == "accessibility-analysis":
        rep = acc_service.overview(db, user.id, 120)
        sites = rep.get("sites") or []
        columns = ["Candidate", "City", "Nearest Highway", "Avg Travel (min)", "Score"]
        for s in sites:
            nh = s.get("nearest_highway")
            nh_label = (
                f"{nh.get('name', 'Highway')} ({nh.get('distance_km', '?')} km)"
                if isinstance(nh, dict)
                else str(nh or "—")
            )
            avg_t = s.get("avg_travel_time_min")
            score = s.get("accessibility_score")
            rows.append(
                [
                    str(s.get("candidate_name", "")),
                    str(s.get("city", "")),
                    nh_label,
                    str(avg_t) if avg_t is not None else "—",
                    str(score) if score is not None else "—",
                ]
            )
        summary = {
            "status": rep.get("status"),
            "sites_evaluated": len(sites),
            "routes_computed": len(rep.get("routes") or []),
        }
        if rep.get("reason"):
            limitations.append(str(rep["reason"]))

    elif key == "cost-evaluation":
        rep = cost_service.overview(db, user.id, 5000)
        sites = rep.get("sites") or []
        columns = ["Candidate", "City", "Est CapEx (INR)", "Monthly Rent (INR)", "Suitability"]
        for s in sites:
            est = s.get("establishment_cost_inr")
            opex = s.get("operating_cost_inr")
            suit = s.get("suitability_score")
            rows.append(
                [
                    str(s.get("candidate_name", "")),
                    str(s.get("city", "")),
                    str(round(float(est), 2)) if est is not None else "—",
                    str(round(float(opex), 2)) if opex is not None else "—",
                    str(suit) if suit is not None else "—",
                ]
            )
        raw_sum = dict(rep.get("summary") or {})
        for loc_key in ("lowest_cost_location", "highest_suitability_location"):
            val = raw_sum.get(loc_key)
            if isinstance(val, dict):
                raw_sum[loc_key] = f"{val.get('candidate_name', 'Site')} ({val.get('city', '')})"
        summary = raw_sum
        if rep.get("reason"):
            limitations.append(str(rep["reason"]))

    elif key == "inventory-status":
        inv = stock_service.list_inventory(db, user, page=1, size=200)
        columns = ["SKU", "Product", "Warehouse", "On Hand", "Reserved", "Available", "Status"]
        for it in inv["items"]:
            rows.append(
                [
                    it["sku"],
                    it["name"],
                    it["warehouse_name"],
                    str(it["quantity_on_hand"]),
                    str(it["reserved_quantity"]),
                    str(it["available_quantity"]),
                    it["status"],
                ]
            )
        summary = stock_service.summary(db, user)

    elif key == "low-stock":
        inv = stock_service.list_inventory(db, user, page=1, size=200)
        flagged = [i for i in inv["items"] if i["status"] in ("Low stock", "Out of stock")]
        columns = ["SKU", "Product", "Warehouse", "Available", "Reorder Lvl", "Suggested Qty", "Status"]
        for it in flagged:
            rows.append(
                [
                    it["sku"],
                    it["name"],
                    it["warehouse_name"],
                    str(it["available_quantity"]),
                    str(it["reorder_level"]),
                    str(it["reorder_quantity"]),
                    it["status"],
                ]
            )
        if user.role == Role.warehouse:
            rep = inventory_agent.run_inventory_analysis(db, user.id)
            recommendations = (rep.get("explanation") or {}).get("recommended_actions", [])
        summary = {"flagged_items": len(flagged)}

    elif key == "supplier-requests":
        prs = replenishment_service.list_purchase_requests(db, user)
        columns = ["Request #", "Warehouse", "Supplier", "Cost (INR)", "Status", "Expected Delivery"]
        for pr in prs:
            rows.append(
                [
                    pr["request_number"],
                    pr["warehouse_name"],
                    pr["supplier_name"],
                    str(pr["total_estimated_cost"]),
                    pr["status"],
                    str(pr.get("expected_delivery_date") or "—"),
                ]
            )
        summary = {"total_purchase_requests": len(prs)}

    elif key == "space-utilization":
        bins = list(
            db.scalars(
                select(StorageBin).where(StorageBin.owner_id == user.id).order_by(StorageBin.location_code)
            )
        )
        facs = {f.id: f.name for f in db.scalars(select(Facility).where(Facility.owner_id == user.id))}
        columns = ["Location Code", "Warehouse", "Type", "Occupied Qty", "Weight (kg)", "Status"]
        for b in bins:
            rows.append(
                [
                    b.location_code,
                    facs.get(b.warehouse_id, f"WH-{b.warehouse_id}"),
                    b.storage_type,
                    str(b.occupied_quantity),
                    f"{b.occupied_weight_kg}/{b.max_weight_kg}",
                    b.status,
                ]
            )
        summary = {
            "total_bins": len(bins),
            "occupied_bins": sum(1 for b in bins if b.occupied_quantity > 0),
        }

    elif key == "slotting-optimization":
        runs = list(
            db.scalars(
                select(OptimizationRun)
                .where(OptimizationRun.owner_id == user.id)
                .order_by(OptimizationRun.id.desc())
                .limit(20)
            )
        )
        columns = ["Run ID", "Status", "Feasible", "Unassigned", "Est Gain %", "Confirmed Saved (m)"]
        for r in runs:
            m = db.scalar(
                select(OptimizationMetric).where(OptimizationMetric.optimization_run_id == r.id)
            )
            rows.append(
                [
                    f"#{r.id}",
                    r.status,
                    str(r.feasible_recommendations),
                    str(r.unassigned_count),
                    f"{m.distance_improvement_pct}%" if m else "—",
                    str(m.confirmed_distance_saved) if m else "0",
                ]
            )
        summary = {"optimization_runs": len(runs)}

    if not limitations:
        limitations.append("Report generated directly from live MySQL transactional records.")

    return {
        "report_key": key,
        "title": title,
        "organization": org,
        "role": user.role.value,
        "environment": settings.APP_ENV,
        "generated_at": generated_at,
        "summary": summary,
        "columns": columns,
        "rows": rows,
        "recommendations": recommendations,
        "data_limitations": limitations,
    }


def export_report_csv(report: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([report["title"]])
    writer.writerow(["Organization", report["organization"], "Generated At", report["generated_at"]])
    writer.writerow([])
    writer.writerow(report["columns"])
    writer.writerows(report["rows"])
    if report["recommendations"]:
        writer.writerow([])
        writer.writerow(["Recommendations"])
        for rec in report["recommendations"]:
            writer.writerow([rec])
    return buf.getvalue()


def export_report_pdf(report: dict) -> bytes:
    meta = [
        f"Organization: {report['organization']} ({report['role']})",
        f"Generated: {report['generated_at']}",
        f"Summary: {report['summary']}",
    ]
    return build_pdf_report(
        title=report["title"],
        meta_lines=meta,
        columns=report["columns"],
        rows=report["rows"],
        notes=report["data_limitations"] + report["recommendations"],
    )
