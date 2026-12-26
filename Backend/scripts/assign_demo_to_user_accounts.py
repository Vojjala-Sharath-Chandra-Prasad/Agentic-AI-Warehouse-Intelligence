"""Attach the demo data to explicitly configured local accounts without editing their profiles."""

from __future__ import annotations

import csv
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import SessionLocal
from app.database.models import User
from app.database.models.data import DataRecord, LogisticsServiceRecord
from app.database.models.inventory import (
    DeliveryItem,
    PurchaseRequest,
    PurchaseRequestItem,
    StockTransaction,
    SupplierCatalogItem,
    SupplierDelivery,
    SupplierProfile,
)
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    WarehouseActivity,
    WarehouseProposal,
)
from app.services.supplier_service import ensure_supplier_profile

DEMO_DIR = REPO / "Backend" / "scripts" / "demo_data"

SERVICE_CATEGORY_MAP = {
    "Transport": "Transport / trucking company",
    "Cold Chain": "Cold storage facility",
    "Packaging": "Packaging supplier",
    "Fuel": "Fuel station",
    "Port/ICD": "Logistics hub",
    "Rail": "Logistics hub",
    "Highway": "Highway access",
}

PR_STATUS_MAP = {
    "delivered": "Received",
    "in_transit": "Dispatched",
    "pending": "Pending",
    "accepted": "Accepted",
    "rejected": "Rejected",
}

REQUEST_STATUS_MAP = {
    "approved": "Approved",
    "proposal_published": "Proposal published",
    "under_review": "Under review",
    "pending": "Pending review",
    "rejected": "Rejected",
}


def _read_csv(name: str) -> list[dict[str, str]]:
    with (DEMO_DIR / name).open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _parse_date(val: str | None) -> date | None:
    if not val or not val.strip():
        return None
    return date.fromisoformat(val.strip()[:10])


def _parse_dt(val: str | None) -> datetime:
    d = _parse_date(val)
    if d is None:
        return datetime.now(UTC).replace(tzinfo=None)
    return datetime(d.year, d.month, d.day, 10, 0, 0)


def seed_for_user_accounts(db: Session) -> dict[str, int]:
    if not settings.local_development:
        raise RuntimeError("Account assignment is limited to local development.")

    def required_user(role: str, address: str) -> User:
        if not address.strip():
            raise RuntimeError(f"Set DEMO_{role.upper()}_EMAIL locally.")
        user = db.scalar(select(User).where(User.email == address.strip()))
        if not user or not user.is_active or user.role.value != role:
            raise RuntimeError(f"Check the configured {role} account and role.")
        return user

    wh_user = required_user("warehouse", settings.DEMO_WAREHOUSE_EMAIL)
    co_user = required_user("company", settings.DEMO_COMPANY_EMAIL)
    su_user = required_user("supplier", settings.DEMO_SUPPLIER_EMAIL)

    counts: dict[str, int] = {}

    locations_csv = _read_csv("Locations.csv")
    planning_csv = _read_csv("Planning_Inputs.csv")
    roads_csv = _read_csv("Roads.csv")
    land_csv = _read_csv("Land_Rental.csv")
    warehouses_csv = _read_csv("Warehouses.csv")
    services_csv = _read_csv("Services.csv")
    products_csv = _read_csv("Products.csv")
    requests_csv = _read_csv("Requests.csv")
    proposals_csv = _read_csv("Proposals.csv")
    inventory_csv = _read_csv("Inventory.csv")
    orders_csv = _read_csv("Purchase_Orders.csv")
    deliveries_csv = _read_csv("Deliveries.csv")
    movements_csv = _read_csv("Stock_Movements.csv")
    activity_csv = _read_csv("Activity.csv")

    loc_by_id = {r["location_id"]: r for r in locations_csv}
    prod_by_id = {r["product_id"]: r for r in products_csv}
    prop_by_req = {r["request_id"]: r for r in proposals_csv}
    deliv_by_po = {r["order_id"]: r for r in deliveries_csv}

    # 1. Warehouses
    wh_map: dict[str, Facility] = {}
    wh_added = 0
    for row in warehouses_csv:
        if row["owner_id"] != "W01":
            continue
        loc = loc_by_id[row["location_id"]]
        place_id = f"UDEMO-{row['warehouse_id']}"
        fac = db.scalar(
            select(Facility).where(
                Facility.owner_id == wh_user.id,
                Facility.google_place_id == place_id,
            )
        )
        if not fac:
            total = float(row["total_m2"])
            used = float(row["occupied_m2"])
            fac = Facility(
                owner_id=wh_user.id,
                name=f"{row['name'].replace(' Demo', '')} ({row['warehouse_id']})",
                city=loc["city"],
                state=loc["state"],
                country="India",
                address=f"{loc['city']} Industrial Hub, {loc['state']}",
                latitude=Decimal(loc["latitude_demo"]),
                longitude=Decimal(loc["longitude_demo"]),
                google_place_id=place_id,
                location_category="Existing warehouse",
                warehouse_type="Ambient",
                monthly_rental_cost_inr=Decimal(row["rent_inr_m2_month"]) * Decimal(row["total_m2"]),
                availability_status="Available" if used < total else "Full",
                capacity=total,
                used=used,
                data_source="DEMO DATA",
                is_demo=True,
            )
            db.add(fac)
            db.flush()
            wh_added += 1
        wh_map[row["warehouse_id"]] = fac
    counts["warehouses_added"] = wh_added

    # 2. Geographic, Population, Roads & Land records under Warehouse Owner
    dr_added = 0
    for row in locations_csv:
        ref = f"UDEMO-{row['location_id']}"
        if not db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == wh_user.id,
                DataRecord.dataset == "geographic",
                DataRecord.reference == ref,
            )
        ):
            db.add(
                DataRecord(
                    owner_id=wh_user.id,
                    dataset="geographic",
                    reference=ref,
                    city=row["city"],
                    state=row["state"],
                    country="India",
                    latitude=Decimal(row["latitude_demo"]),
                    longitude=Decimal(row["longitude_demo"]),
                    data_source="DEMO DATA",
                    is_demo=True,
                    payload={
                        "region_code": ref,
                        "region_name": f"{row['city']} Industrial Hub",
                        "region_type": "Candidate location",
                        "city": row["city"],
                        "state": row["state"],
                        "latitude": float(row["latitude_demo"]),
                        "longitude": float(row["longitude_demo"]),
                        "data_source": "DEMO DATA",
                        "is_demo": True,
                    },
                )
            )
            dr_added += 1

    for row in planning_csv:
        loc = loc_by_id[row["location_id"]]
        ref = f"UDEMO-POP-{row['location_id']}"
        if not db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == wh_user.id,
                DataRecord.dataset == "population",
                DataRecord.reference == ref,
            )
        ):
            pop = int(row["population_demo"])
            db.add(
                DataRecord(
                    owner_id=wh_user.id,
                    dataset="population",
                    reference=ref,
                    city=loc["city"],
                    state=loc["state"],
                    country="India",
                    latitude=Decimal(loc["latitude_demo"]),
                    longitude=Decimal(loc["longitude_demo"]),
                    data_source="DEMO DATA",
                    is_demo=True,
                    payload={
                        "area_name": f"{loc['city']} Catchment",
                        "city": loc["city"],
                        "population": pop,
                        "density_per_km2": round(pop / 25.0, 1),
                        "growth_rate_pct": 3.2,
                        "demand_index": float(row["demand_score_demo"]),
                        "service_score": float(row["service_score_demo"]),
                        "latitude": float(loc["latitude_demo"]),
                        "longitude": float(loc["longitude_demo"]),
                        "data_source": "DEMO DATA",
                        "is_demo": True,
                    },
                )
            )
            dr_added += 1

    for row in roads_csv:
        loc = loc_by_id[row["location_id"]]
        ref = f"UDEMO-{row['road_id']}"
        if not db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == wh_user.id,
                DataRecord.dataset == "roads",
                DataRecord.reference == ref,
            )
        ):
            lat = float(loc["latitude_demo"])
            lon = float(loc["longitude_demo"])
            db.add(
                DataRecord(
                    owner_id=wh_user.id,
                    dataset="roads",
                    reference=ref,
                    city=loc["city"],
                    country="India",
                    latitude=Decimal(loc["latitude_demo"]),
                    longitude=Decimal(loc["longitude_demo"]),
                    data_source="DEMO DATA",
                    is_demo=True,
                    payload={
                        "road_name": row["road_name_demo"],
                        "road_type": "National Highway",
                        "corridor": f"{loc['city']} Highway Access",
                        "city": loc["city"],
                        "lanes": 4,
                        "freight_access_score": float(row["connectivity_score"]),
                        "distance_to_highway_km": float(row["distance_to_highway_km_demo"]),
                        "start_lat": lat,
                        "start_lon": lon,
                        "end_lat": round(lat + 0.012, 4),
                        "end_lon": round(lon + 0.015, 4),
                        "data_source": "DEMO DATA",
                        "is_demo": True,
                    },
                )
            )
            dr_added += 1

    for row in land_csv:
        if row["owner_id"] != "W01":
            continue
        loc = loc_by_id[row["location_id"]]
        ref = f"UDEMO-{row['listing_id']}"
        if not db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == wh_user.id,
                DataRecord.dataset == "land",
                DataRecord.reference == ref,
            )
        ):
            db.add(
                DataRecord(
                    owner_id=wh_user.id,
                    dataset="land",
                    reference=ref,
                    city=loc["city"],
                    state=loc["state"],
                    country="India",
                    latitude=Decimal(loc["latitude_demo"]),
                    longitude=Decimal(loc["longitude_demo"]),
                    location_category="Land and rental property",
                    data_source="DEMO DATA",
                    is_demo=True,
                    payload={
                        "site_code": ref,
                        "land_location": f"{loc['city']} Industrial Plot ({row['listing_id']})",
                        "address": f"{loc['city']} Logistics Park, {loc['state']}",
                        "city": loc["city"],
                        "state": loc["state"],
                        "available_area_m2": float(row["parcel_m2"]),
                        "land_cost_inr_sqm": float(row["sale_inr_m2"]),
                        "rental_cost_inr_sqm_month": float(row["rent_inr_m2_month"]),
                        "zoning": "Logistics Park",
                        "latitude": float(loc["latitude_demo"]),
                        "longitude": float(loc["longitude_demo"]),
                        "data_source": "DEMO DATA",
                        "is_demo": True,
                    },
                )
            )
            dr_added += 1
    counts["data_records_added"] = dr_added

    # 3. Nearby Logistics Services for W01 warehouses
    svc_added = 0
    for row in services_csv:
        fac = wh_map.get(row["warehouse_id"])
        if not fac:
            continue
        svc_name = row["name_demo"]
        if not db.scalar(
            select(LogisticsServiceRecord.id).where(
                LogisticsServiceRecord.owner_id == wh_user.id,
                LogisticsServiceRecord.service_name == svc_name,
            )
        ):
            db.add(
                LogisticsServiceRecord(
                    owner_id=wh_user.id,
                    facility_id=fac.id,
                    service_name=svc_name,
                    service_category=SERVICE_CATEGORY_MAP.get(row["category"], row["category"]),
                    address=f"{fac.city} Corridor ({row['distance_km_straight']} km straight-line)",
                    city=fac.city,
                    state="Telangana",
                    country="India",
                    latitude=Decimal(row["latitude_demo"]),
                    longitude=Decimal(row["longitude_demo"]),
                    location_category="Logistics service",
                    data_source="DEMO DATA",
                    is_demo=True,
                )
            )
            svc_added += 1
    counts["services_added"] = svc_added

    # 4. Supplier Profile + Catalog items
    sup_prof: SupplierProfile = ensure_supplier_profile(db, su_user)
    cat_map: dict[str, SupplierCatalogItem] = {}
    cat_added = 0
    for row in products_csv:
        if row["supplier_id"] != "S01":
            continue
        sku = f"SDEMO-{row['product_id']}"
        item = db.scalar(
            select(SupplierCatalogItem).where(
                SupplierCatalogItem.supplier_profile_id == sup_prof.id,
                SupplierCatalogItem.sku == sku,
            )
        )
        if not item:
            item = SupplierCatalogItem(
                supplier_profile_id=sup_prof.id,
                sku=sku,
                product_name=row["name"],
                category=row["category"],
                unit_price_inr=Decimal(row["unit_price_inr"]),
                available_quantity=int(row["supplier_stock"]),
                unit=row["unit"] or "Units",
                lead_time_days=3,
                is_available=(row["status"] == "active"),
            )
            db.add(item)
            db.flush()
            cat_added += 1
        cat_map[row["product_id"]] = item
    counts["catalog_items_added"] = cat_added

    # 5. Company Planning Requests + Proposals
    req_map: dict[str, CompanyRequest] = {}
    req_added = 0
    for row in requests_csv:
        if row["company_id"] != "C01":
            continue
        rid = row["request_id"]
        note_tag = f"[UDEMO:{rid}] Warehouse establishment in {loc_by_id[row['location_id']]['city']}"
        existing = db.scalar(
            select(CompanyRequest).where(
                CompanyRequest.company_id == co_user.id,
                CompanyRequest.notes == note_tag,
            )
        )
        if existing:
            req_map[rid] = existing
            continue
        loc = loc_by_id[row["location_id"]]
        st = REQUEST_STATUS_MAP.get(row["status"], "Submitted")
        req = CompanyRequest(
            owner_id=wh_user.id,
            company_id=co_user.id,
            company=co_user.organization_name or co_user.full_name,
            service="Warehouse establishment",
            city=loc["city"],
            state=loc["state"],
            country="India",
            latitude=Decimal(loc["latitude_demo"]),
            longitude=Decimal(loc["longitude_demo"]),
            preferred_radius_km=25,
            capacity=Decimal(row["requested_m2"]),
            storage="Ambient",
            notes=note_tag,
            product_category="Packaging",
            expected_units=1000,
            preferred_budget_inr=Decimal(row["budget_inr_month"]),
            transport="Standard highway freight",
            instructions="DEMO DATA attached to user account.",
            status=st,
            created_at=_parse_dt(row["submitted_date"]),
        )
        db.add(req)
        db.flush()
        req_map[rid] = req
        req_added += 1

        prop_row = prop_by_req.get(rid)
        if prop_row and prop_row["warehouse_id"] in wh_map:
            fac = wh_map[prop_row["warehouse_id"]]
            is_accepted = prop_row["status"] == "accepted"
            db.add(
                WarehouseProposal(
                    request_id=req.id,
                    facility_id=fac.id,
                    analysis={
                        "sites": [
                            {
                                "id": fac.id,
                                "name": fac.name,
                                "city": fac.city,
                                "score": 88,
                                "freight_km": 4.5,
                                "eligible": True,
                            }
                        ]
                    },
                    terms=(
                        f"[UDEMO:{prop_row['proposal_id']}] Offered {prop_row['offered_m2']} m² "
                        f"at INR {prop_row['rent_inr_m2_month']}/m²/month (Total INR {prop_row['monthly_total_inr']}/month)"
                    ),
                    published_at=_parse_dt(prop_row["published_date"]),
                    answered_at=_parse_dt(prop_row["published_date"]) if is_accepted else None,
                    status="Accepted" if is_accepted else "For review",
                )
            )
    counts["requests_added"] = req_added

    # 6. Inventory on WH01
    wh01 = wh_map["WH01"]
    p01_prop = (
        db.scalar(
            select(WarehouseProposal).where(WarehouseProposal.request_id == req_map["R01"].id)
        )
        if "R01" in req_map
        else None
    )
    inv_map: dict[str, Inventory] = {}
    inv_added = 0
    for row in inventory_csv:
        if row["company_id"] != "C01":
            continue
        prod = prod_by_id[row["product_id"]]
        inv = db.scalar(
            select(Inventory).where(
                Inventory.facility_id == wh01.id,
                Inventory.name == prod["name"],
                Inventory.archived_at.is_(None),
            )
        )
        if not inv:
            inv = Inventory(
                facility_id=wh01.id,
                proposal_id=p01_prop.id if p01_prop else None,
                company_id=co_user.id,
                name=prod["name"],
                quantity=int(row["on_hand_qty"]),
                reserved_quantity=0,
                min_stock_level=int(row["reorder_level"]),
                reorder=int(row["reorder_level"]),
                reorder_quantity=max(20, int(row["reorder_level"]) * 2),
            )
            db.add(inv)
            db.flush()
            inv_added += 1
        inv_map[row["product_id"]] = inv
    counts["inventory_added"] = inv_added

    # 7. Purchase Orders
    pr_added = 0
    for row in orders_csv:
        if row["company_id"] != "C01":
            continue
        pr_num = f"UDEMO-{row['order_id']}"
        if db.scalar(select(PurchaseRequest.id).where(PurchaseRequest.request_number == pr_num)):
            continue
        prod = prod_by_id[row["product_id"]]
        cat_item = cat_map.get(row["product_id"])
        inv = inv_map.get(row["product_id"])
        st = PR_STATUS_MAP.get(row["status"], "Pending")
        qty = int(row["quantity"])
        price = Decimal(row["unit_price_inr"])
        total = Decimal(row["total_inr"])

        pr = PurchaseRequest(
            owner_id=wh_user.id,
            request_number=pr_num,
            warehouse_id=wh01.id,
            supplier_profile_id=sup_prof.id,
            supplier_user_id=su_user.id,
            supplier_name=sup_prof.name,
            request_date=_parse_dt(row["created_date"]),
            expected_delivery_date=_parse_date(row["created_date"]),
            total_estimated_cost=total.quantize(Decimal("0.01")),
            status=st,
            remarks=f"Linked demo order {row['order_id']}",
        )
        db.add(pr)
        db.flush()

        pr_item = PurchaseRequestItem(
            purchase_request_id=pr.id,
            inventory_id=inv.id if inv else None,
            catalog_item_id=cat_item.id if cat_item else None,
            product_name=prod["name"],
            sku=f"SDEMO-{row['product_id']}",
            requested_quantity=qty,
            received_quantity=qty if st == "Received" else 0,
            unit_price_inr=price.quantize(Decimal("0.01")),
        )
        db.add(pr_item)
        db.flush()

        d_row = deliv_by_po.get(row["order_id"])
        if d_row:
            d_status = "Confirmed" if st == "Received" else "Dispatched"
            delivery = SupplierDelivery(
                purchase_request_id=pr.id,
                supplier_user_id=su_user.id,
                dispatch_reference=f"UDEMO-{d_row['delivery_id']}",
                status=d_status,
                dispatched_at=_parse_dt(d_row["dispatch_date"]),
                confirmed_at=(
                    _parse_dt(d_row["delivery_date"])
                    if d_row.get("delivery_date")
                    else None
                ),
                confirmed_by=co_user.id if st == "Received" else None,
                notes=d_row.get("carrier_demo") or None,
            )
            db.add(delivery)
            db.flush()
            db.add(
                DeliveryItem(
                    delivery_id=delivery.id,
                    purchase_request_item_id=pr_item.id,
                    dispatched_quantity=qty,
                    received_quantity=qty if st == "Received" else 0,
                )
            )
        pr_added += 1
    counts["purchase_requests_added"] = pr_added

    # 8. Stock Movements / Transactions
    inv_prod_by_id = {r["inventory_id"]: r["product_id"] for r in inventory_csv}
    tx_added = 0
    for row in movements_csv:
        idem = f"UDEMO-{row['movement_id']}"
        if db.scalar(select(StockTransaction.id).where(StockTransaction.idempotency_key == idem)):
            continue
        pid = inv_prod_by_id.get(row["inventory_id"])
        inv = inv_map.get(pid) if pid else None
        if not inv:
            continue
        qty = int(row["quantity"])
        m_type = row["type"]
        is_receipt = m_type.lower() in ("receipt", "in", "stock_in")
        db.add(
            StockTransaction(
                owner_id=wh_user.id,
                inventory_id=inv.id,
                warehouse_id=wh01.id,
                transaction_type="STOCK_IN" if is_receipt else "STOCK_OUT",
                quantity=qty,
                previous_stock=50,
                updated_stock=50 + qty if is_receipt else max(0, 50 - qty),
                reference_id=f"UDEMO-{row['order_id']}" if row["order_id"] else idem,
                idempotency_key=idem,
                reason=m_type,
                performed_by=wh_user.id,
            )
        )
        tx_added += 1
    counts["stock_transactions_added"] = tx_added

    # 9. Warehouse Activity feed
    act_added = 0
    for row in activity_csv:
        label = f"[DEMO] {row.get('event') or 'Activity'}"
        detail = row.get("reference_id") or ""
        if not db.scalar(
            select(WarehouseActivity.id).where(
                WarehouseActivity.owner_id == wh_user.id,
                WarehouseActivity.label == label,
                WarehouseActivity.detail == detail,
            )
        ):
            db.add(
                WarehouseActivity(
                    owner_id=wh_user.id,
                    label=label,
                    detail=detail,
                    page="requests" if "R0" in detail else "suppliers" if "PO" in detail else "dashboard",
                    seen=False,
                    created_at=_parse_dt(row.get("date")),
                )
            )
            act_added += 1
    counts["activities_added"] = act_added

    db.commit()
    return counts


if __name__ == "__main__":
    session = SessionLocal()
    try:
        report = seed_for_user_accounts(session)
        print("=== USER ACCOUNT DEMO SEED REPORT ===")
        print("Inserted:", report)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
