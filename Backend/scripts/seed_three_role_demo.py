"""Load the six local demo identities or explicitly rotate their passwords.

Shared seeding is restricted to a loopback development schema without real users.
Rotation is a separate interactive command and never runs as part of a seed.
"""

from __future__ import annotations

import argparse
import csv
import getpass
import sys
import warnings
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_DIR = ROOT / "scripts" / "demo_data"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import passwords
from app.database.connection import SessionLocal
from app.database.models import Role, User, UserSession
from app.database.models.data import DataRecord, LogisticsServiceRecord
from app.database.models.inventory import (
    DeliveryItem,
    Product,
    PurchaseRequest,
    PurchaseRequestItem,
    StockAlert,
    StockTransaction,
    SupplierCatalogItem,
    SupplierDelivery,
    SupplierProfile,
)
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    StockMovement,
    Supplier,
    WarehouseActivity,
    WarehouseProposal,
)
from app.database.models.user import utc_now
from app.database.repositories import password_reset_repository as resets
from app.schemas.auth import PASSWORD_POLICY_ERROR, validate_strong_password

# Fixed synthetic identifiers. Never infer account ownership from an address alone.
ACCOUNT_EMAILS: dict[str, tuple[str, str, Role]] = {
    "C01": ("demo.company1@gmail.com", "demo_c01", Role.company),
    "C02": ("demo.company2@gmail.com", "demo_c02", Role.company),
    "W01": ("demo.owner1@gmail.com", "demo_w01", Role.warehouse),
    "W02": ("demo.owner2@gmail.com", "demo_w02", Role.warehouse),
    "S01": ("demo.supplier1@gmail.com", "demo_s01", Role.supplier),
    "S02": ("demo.supplier2@gmail.com", "demo_s02", Role.supplier),
}

SERVICE_CATEGORY_MAP = {
    "Fuel": "Fuel stations",
    "Truck parking": "Truck parking facilities",
    "Repair": "Transportation services",
}


class DemoError(Exception):
    """Non-sensitive instructions suitable for a local operator."""


def _require_local(db: Session) -> None:
    url = db.get_bind().engine.url
    if (
        not settings.local_development
        or url.host not in {"127.0.0.1", "localhost", "::1"}
        or url.database != settings.DB_NAME
    ):
        raise DemoError("Demo operations require local development and a loopback database.")


def _validate_password(value: str, label: str) -> str:
    if len(value) > 256:
        raise DemoError(f"{label} must be at most 256 characters.")
    try:
        return validate_strong_password(value)
    except ValueError:
        raise DemoError(f"Invalid {label}. {PASSWORD_POLICY_ERROR}") from None


def _seed_password() -> str:
    value = settings.DEMO_PASSWORD
    if not value or not value.get_secret_value().strip():
        raise DemoError("Set DEMO_PASSWORD in Backend/.env for isolated local seeding.")
    return _validate_password(value.get_secret_value(), "DEMO_PASSWORD")


def _existing_demo(db: Session, aid: str) -> User | None:
    email, username, role = ACCOUNT_EMAILS[aid]
    matches = db.scalars(
        select(User).where(or_(User.email == email, User.username == username))
        .with_for_update().execution_options(populate_existing=True)
    ).all()
    if not matches:
        return None
    user = matches[0]
    if (
        len(matches) != 1 or not user.is_demo or user.data_source != "DEMO DATA"
        or user.email != email or user.username != username or user.role != role
    ):
        raise DemoError(f"Identity conflict for {aid}. No accounts were changed.")
    return user


def _rotate(db: Session) -> None:
    _require_local(db)
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise DemoError("Use an interactive terminal for local rotation.")
    approval = input("Replace all six demo passwords and revoke sessions? Type ROTATE SIX DEMOS: ")
    if approval != "ROTATE SIX DEMOS":
        raise DemoError("Rotation cancelled. No accounts were changed.")

    # Collect credentials before locking rows. Never accept passwords as command arguments.
    replacements: dict[str, str] = {}
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        for aid, (_, _, role) in ACCOUNT_EMAILS.items():
            value = _validate_password(
                getpass.getpass(f"New password for {aid} ({role.value}): "), "password"
            )
            if value != getpass.getpass(f"Confirm password for {aid}: "):
                raise DemoError("Passwords do not match. Rotation cancelled.")
            if value in replacements.values() or (
                settings.DEMO_PASSWORD and value == settings.DEMO_PASSWORD.get_secret_value()
            ):
                raise DemoError("Choose distinct passwords different from the shared seed password.")
            replacements[aid] = value

    with db.begin():
        # Check all identifiers before changing any credential.
        accounts = {}
        for aid, value in replacements.items():
            user = _existing_demo(db, aid)
            if user is None or passwords.verify(value, user.password_hash):
                raise DemoError(f"Missing demo account or unchanged password for {aid}.")
            accounts[aid] = user
        # MySQL can round a fractional DATETIME(0) into the next second.
        # Use one whole-second cutoff so every old session expires immediately.
        cutoff = utc_now().replace(microsecond=0)
        for aid, user in accounts.items():
            user.password_hash = passwords.hash(replacements[aid])
            db.execute(
                update(UserSession).where(
                    UserSession.user_id == user.id,
                    or_(UserSession.expires_at.is_(None), UserSession.expires_at > cutoff),
                ).values(expires_at=cutoff)
            )
            resets.invalidate_open_challenges(db, user.id)
            resets.invalidate_user_reset_tokens(db, user.id)
    print("Rotated six demo accounts and revoked active sessions and reset challenges.")


def _read_csv(filename: str) -> list[dict[str, str]]:
    path = CSV_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing required demo CSV: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _dt(date_str: str | None) -> datetime | None:
    if not date_str or not date_str.strip():
        return None
    d = date.fromisoformat(date_str.strip())
    return datetime(d.year, d.month, d.day, 9, 0, 0, tzinfo=UTC)


def _seed(db: Session) -> dict[str, int]:
    _require_local(db)
    password = _seed_password()
    if db.scalar(select(User.id).where(User.is_demo.is_(False)).limit(1)) is not None:
        raise DemoError("Shared demo seeding requires an isolated database without real accounts.")
    counts: dict[str, int] = {}

    accounts_csv = _read_csv("Accounts.csv")
    locations_csv = _read_csv("Locations.csv")
    warehouses_csv = _read_csv("Warehouses.csv")
    land_csv = _read_csv("Land_Rental.csv")
    services_csv = _read_csv("Services.csv")
    roads_csv = _read_csv("Roads.csv")
    planning_csv = _read_csv("Planning_Inputs.csv")
    products_csv = _read_csv("Products.csv")
    links_csv = _read_csv("Supplier_Links.csv")
    requests_csv = _read_csv("Requests.csv")
    proposals_csv = _read_csv("Proposals.csv")
    assignments_csv = _read_csv("Assignments.csv")
    orders_csv = _read_csv("Purchase_Orders.csv")
    deliveries_csv = _read_csv("Deliveries.csv")
    inventory_csv = _read_csv("Inventory.csv")
    movements_csv = _read_csv("Stock_Movements.csv")
    transactions_csv = _read_csv("Transactions.csv")
    activity_csv = _read_csv("Activity.csv")
    notifications_csv = _read_csv("Notifications.csv")

    if len(accounts_csv) != len(ACCOUNT_EMAILS) or {
        row["account_id"] for row in accounts_csv
    } != set(ACCOUNT_EMAILS):
        raise DemoError("The demo account list does not match the six expected identifiers.")
    loc_by_id = {r["location_id"]: r for r in locations_csv}
    prod_by_id = {r["product_id"]: r for r in products_csv}
    prop_by_req = {r["request_id"]: r for r in proposals_csv}
    tx_by_order = {r["order_id"]: r for r in transactions_csv}
    deliv_by_order = {r["order_id"]: r for r in deliveries_csv}

    # 1. Users (isolated demo Gmail accounts)
    user_map: dict[str, User] = {}
    users_added = 0
    for row in accounts_csv:
        aid = row["account_id"]
        email, username, role = ACCOUNT_EMAILS[aid]
        existing = _existing_demo(db, aid)
        if existing:
            user_map[aid] = existing
            continue
        user = User(
            full_name=row["display_name"],
            username=username,
            email=email,
            phone="+919000000000",
            password_hash=passwords.hash(password),
            role=role,
            organization_name=row["organization"],
            address="Patancheru Industrial Corridor, Hyderabad, Telangana",
            city="Hyderabad",
            state="Telangana",
            country="India",
            latitude=Decimal("17.5323000"),
            longitude=Decimal("78.2645000"),
            business_type="Retail" if role == Role.company else None,
            product_categories=["Packaging", "Handling", "Safety"] if role == Role.supplier else None,
            warehouse_capacity_m2=Decimal("7500.00") if aid == "W01" else (Decimal("8000.00") if aid == "W02" else None),
            location_category=(
                "Company location" if role == Role.company
                else "Existing warehouse" if role == Role.warehouse
                else "Supplier location"
            ),
            data_source="DEMO DATA",
            is_demo=True,
            email_verified=False,
            is_active=True,
        )
        db.add(user)
        db.flush()
        user_map[aid] = user
        users_added += 1
    counts["users_added"] = users_added

    # 2. Warehouses (Facilities)
    wh_map: dict[str, Facility] = {}
    wh_added = 0
    for row in warehouses_csv:
        wid = row["warehouse_id"]
        owner = user_map[row["owner_id"]]
        loc = loc_by_id[row["location_id"]]
        total_m2 = Decimal(row["total_m2"])
        occ_m2 = Decimal(row["occupied_m2"])
        avail_m2 = Decimal(row["available_m2"])
        if total_m2 - occ_m2 != avail_m2:
            raise ValueError(f"Warehouse {wid} area mismatch: {total_m2} - {occ_m2} != {avail_m2}")
        existing = db.scalar(
            select(Facility).where(Facility.owner_id == owner.id, Facility.name == row["name"])
        )
        if existing:
            wh_map[wid] = existing
            continue
        fac = Facility(
            owner_id=owner.id,
            name=row["name"],
            city=loc["city"],
            address=f"{row['name']}, {loc['city']}, {loc['state']}",
            state=loc["state"],
            country="India",
            latitude=Decimal(row["latitude_demo"]),
            longitude=Decimal(row["longitude_demo"]),
            location_category="Existing warehouse",
            warehouse_type="Ambient",
            monthly_rental_cost_inr=Decimal(row["rent_inr_m2_month"]) * total_m2,
            availability_status="Full" if row["status"] == "full" else "Available",
            data_source="DEMO DATA",
            is_demo=True,
            capacity=total_m2,
            used=occ_m2,
        )
        db.add(fac)
        db.flush()
        wh_map[wid] = fac
        wh_added += 1
    counts["warehouses_added"] = wh_added

    # 3. Geographic Locations, Population, Planning Inputs & Roads (DataRecord)
    dr_added = 0
    for row in locations_csv:
        ref = f"DEMO-{row['location_id']}"
        exists = db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == user_map["W01"].id,
                DataRecord.dataset == "geographic",
                DataRecord.reference == ref,
            )
        )
        if not exists:
            db.add(
                DataRecord(
                    owner_id=user_map["W01"].id,
                    dataset="geographic",
                    reference=ref,
                    city=row["city"],
                    state=row["state"],
                    country="India",
                    latitude=Decimal(row["latitude_demo"]),
                    longitude=Decimal(row["longitude_demo"]),
                    location_category="Candidate location",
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
                        "connectivity_score": float(row["road_score"]),
                        "rent_inr_m2_month": float(row["rent_inr_m2_month"]),
                        "population": int(row["population_demo"]),
                        "data_source": "DEMO DATA",
                        "is_demo": True,
                    },
                )
            )
            dr_added += 1

    for row in planning_csv:
        loc = loc_by_id[row["location_id"]]
        ref = f"DEMO-POP-{row['location_id']}"
        exists = db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == user_map["W01"].id,
                DataRecord.dataset == "population",
                DataRecord.reference == ref,
            )
        )
        if not exists:
            pop = int(row["population_demo"])
            db.add(
                DataRecord(
                    owner_id=user_map["W01"].id,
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
        ref = f"DEMO-{row['road_id']}"
        exists = db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == user_map["W01"].id,
                DataRecord.dataset == "roads",
                DataRecord.reference == ref,
            )
        )
        if not exists:
            lat = float(loc["latitude_demo"])
            lon = float(loc["longitude_demo"])
            db.add(
                DataRecord(
                    owner_id=user_map["W01"].id,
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

    # 4. Land & Rental Cost Listings
    for row in land_csv:
        owner = user_map[row["owner_id"]]
        loc = loc_by_id[row["location_id"]]
        ref = f"DEMO-{row['listing_id']}"
        exists = db.scalar(
            select(DataRecord.id).where(
                DataRecord.owner_id == owner.id,
                DataRecord.dataset == "land",
                DataRecord.reference == ref,
            )
        )
        if not exists:
            db.add(
                DataRecord(
                    owner_id=owner.id,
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

    # 5. Nearby Logistics Services (18 services across 6 warehouses)
    svc_added = 0
    for row in services_csv:
        fac = wh_map[row["warehouse_id"]]
        exists = db.scalar(
            select(LogisticsServiceRecord.id).where(
                LogisticsServiceRecord.owner_id == fac.owner_id,
                LogisticsServiceRecord.service_name == row["name_demo"],
            )
        )
        if not exists:
            db.add(
                LogisticsServiceRecord(
                    owner_id=fac.owner_id,
                    facility_id=fac.id,
                    service_name=row["name_demo"],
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

    # 6. Supplier Profiles, Catalog Items, Directory Links & Warehouse Products
    sup_prof_map: dict[str, SupplierProfile] = {}
    sup_cat_map: dict[str, SupplierCatalogItem] = {}
    sup_rec_map: dict[tuple[int, str], Supplier] = {}
    for sid in ("S01", "S02"):
        su = user_map[sid]
        prof = db.scalar(select(SupplierProfile).where(SupplierProfile.user_id == su.id))
        if not prof:
            prof = SupplierProfile(
                user_id=su.id,
                name=su.organization_name or su.full_name,
                city="Hyderabad",
                address="Patancheru Industrial Area, Hyderabad",
                state="Telangana",
                country="India",
                latitude=Decimal("17.5300000") if sid == "S01" else Decimal("17.4500000"),
                longitude=Decimal("78.2600000") if sid == "S01" else Decimal("78.4200000"),
                category="Packaging, Handling, Safety" if sid == "S01" else "Handling, Packaging",
                contact_email=su.email,
                location_category="Supplier location",
                data_source="DEMO DATA",
                is_demo=True,
                is_active=True,
            )
            db.add(prof)
            db.flush()
        sup_prof_map[sid] = prof

    for link in links_csv:
        cu = user_map[link["company_id"]]
        su = user_map[link["supplier_id"]]
        sname = su.organization_name or su.full_name
        existing_sup = db.scalar(
            select(Supplier).where(Supplier.owner_id == cu.id, Supplier.name == sname)
        )
        if not existing_sup:
            existing_sup = Supplier(
                owner_id=cu.id,
                name=sname,
                city="Hyderabad",
                address="Hyderabad, Telangana",
                state="Telangana",
                country="India",
                category="Packaging & Handling",
                location_category="Supplier location",
                data_source="DEMO DATA",
                is_demo=True,
            )
            db.add(existing_sup)
            db.flush()
        sup_rec_map[(cu.id, link["supplier_id"])] = existing_sup

    cat_added = 0
    wh_prod_map: dict[str, Product] = {}
    w01_id = user_map["W01"].id
    for row in products_csv:
        pid = row["product_id"]
        prof = sup_prof_map[row["supplier_id"]]
        item = db.scalar(
            select(SupplierCatalogItem).where(
                SupplierCatalogItem.supplier_profile_id == prof.id,
                SupplierCatalogItem.sku == row["sku"],
            )
        )
        if not item:
            item = SupplierCatalogItem(
                supplier_profile_id=prof.id,
                sku=row["sku"],
                product_name=row["name"],
                category=row["category"],
                unit_price_inr=Decimal(row["unit_price_inr"]),
                available_quantity=int(row["supplier_stock"]),
                unit=row["unit"],
                lead_time_days=3 if row["supplier_id"] == "S01" else 4,
                is_available=row["status"] == "active",
            )
            db.add(item)
            db.flush()
            cat_added += 1
        sup_cat_map[pid] = item

        wprod = db.scalar(
            select(Product).where(Product.owner_id == w01_id, Product.sku == row["sku"])
        )
        if not wprod:
            wprod = Product(
                owner_id=w01_id,
                sku=row["sku"],
                name=row["name"],
                category=row["category"],
                unit=row["unit"],
                unit_price_inr=Decimal(row["unit_price_inr"]),
                status="Active",
            )
            db.add(wprod)
            db.flush()
        wh_prod_map[pid] = wprod
    counts["catalog_items_added"] = cat_added

    # 7. Company Requests, Proposals & Assignments
    req_map: dict[str, CompanyRequest] = {}
    req_added = 0
    assign_by_prop = {a["proposal_id"]: a for a in assignments_csv}
    status_map_req = {
        "approved": "Approved",
        "proposal_published": "Approved",
        "under_review": "Under review",
        "pending": "Submitted",
        "rejected": "Rejected",
    }
    for row in requests_csv:
        rid = row["request_id"]
        cu = user_map[row["company_id"]]
        ow = user_map[row["owner_id"]]
        loc = loc_by_id[row["location_id"]]
        note_tag = f"[DEMO:{rid}] Warehouse establishment in {loc['city']}"
        existing = db.scalar(
            select(CompanyRequest).where(
                CompanyRequest.company_id == cu.id,
                CompanyRequest.notes == note_tag,
            )
        )
        if existing:
            req_map[rid] = existing
            continue
        cr = CompanyRequest(
            owner_id=ow.id,
            company_id=cu.id,
            company=cu.organization_name or cu.full_name,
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
            instructions="DEMO DATA — do not dispatch real trucks.",
            status=status_map_req.get(row["status"], "Submitted"),
            created_at=_dt(row["submitted_date"]),
        )
        db.add(cr)
        db.flush()
        req_map[rid] = cr
        req_added += 1

        if rid in prop_by_req:
            p = prop_by_req[rid]
            fac = wh_map[p["warehouse_id"]]
            is_assigned = p["proposal_id"] in assign_by_prop
            db.add(
                WarehouseProposal(
                    request_id=cr.id,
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
                    terms=f"[DEMO:{p['proposal_id']}] Offered {p['offered_m2']} m² at INR {p['rent_inr_m2_month']}/m²/month (Total INR {p['monthly_total_inr']}/month)",
                    published_at=_dt(p["published_date"]),
                    answered_at=_dt(assign_by_prop[p["proposal_id"]]["start_date"]) if is_assigned else None,
                    status="Accepted" if is_assigned else "For review",
                )
            )
    counts["requests_added"] = req_added

    # 8. Inventory (C01 @ WH01) — exact opening + received - issued validation
    inv_map: dict[str, Inventory] = {}
    p01_prop = db.scalar(
        select(WarehouseProposal).where(WarehouseProposal.request_id == req_map["R01"].id)
    )
    inv_added = 0
    for row in inventory_csv:
        opening = int(row["opening_qty"])
        received = int(row["received_qty"])
        issued = int(row["issued_qty"])
        on_hand = int(row["on_hand_qty"])
        if opening + received - issued != on_hand:
            raise ValueError(f"Inventory {row['inventory_id']} math mismatch!")
        fac = wh_map[row["warehouse_id"]]
        cu = user_map[row["company_id"]]
        pinfo = prod_by_id[row["product_id"]]
        wprod = wh_prod_map[row["product_id"]]
        existing = db.scalar(
            select(Inventory).where(
                Inventory.facility_id == fac.id,
                Inventory.name == pinfo["name"],
                Inventory.archived_at.is_(None),
            )
        )
        if existing:
            inv_map[row["inventory_id"]] = existing
            continue
        inv = Inventory(
            facility_id=fac.id,
            proposal_id=p01_prop.id if p01_prop else None,
            product_id=wprod.id,
            company_id=cu.id,
            name=pinfo["name"],
            quantity=on_hand,
            reserved_quantity=0,
            min_stock_level=int(row["reorder_level"]),
            reorder=int(row["reorder_level"]),
            reorder_quantity=50,
        )
        db.add(inv)
        db.flush()
        inv_map[row["inventory_id"]] = inv
        inv_added += 1
        if on_hand <= int(row["reorder_level"]):
            db.add(
                StockAlert(
                    owner_id=fac.owner_id,
                    warehouse_id=fac.id,
                    inventory_id=inv.id,
                    product_id=wprod.id,
                    alert_type="LOW_STOCK" if on_hand > 0 else "OUT_OF_STOCK",
                    severity="warning" if on_hand > 0 else "critical",
                    available_quantity=on_hand,
                    reorder_level=int(row["reorder_level"]),
                    recommended_quantity=max(50, int(row["reorder_level"]) * 2 - on_hand),
                    status="Open",
                    message=f"{pinfo['name']} is at {on_hand} (reorder level {row['reorder_level']}).",
                )
            )
    counts["inventory_added"] = inv_added

    # 9. Purchase Orders (PurchaseRequests + Deliveries + Stock Movements)
    pr_status_map = {
        "delivered": "Received",
        "in_transit": "Dispatched",
        "accepted": "Accepted",
        "pending": "Pending",
        "rejected": "Rejected",
    }
    pr_added = 0
    for row in orders_csv:
        oid = row["order_id"]
        req_num = f"DEMO-{oid}"
        qty = int(row["quantity"])
        unit_price = Decimal(row["unit_price_inr"])
        total = Decimal(row["total_inr"])
        if qty * unit_price != total:
            raise ValueError(f"Order {oid} total mismatch: {qty} * {unit_price} != {total}")
        existing_pr = db.scalar(
            select(PurchaseRequest).where(PurchaseRequest.request_number == req_num)
        )
        if existing_pr:
            continue
        fac = wh_map[row["warehouse_id"]]
        su = user_map[row["supplier_id"]]
        prof = sup_prof_map[row["supplier_id"]]
        pinfo = prod_by_id[row["product_id"]]
        cat_item = sup_cat_map[row["product_id"]]
        wprod = wh_prod_map[row["product_id"]]
        tx = tx_by_order.get(oid)
        pr = PurchaseRequest(
            owner_id=fac.owner_id,
            request_number=req_num,
            warehouse_id=fac.id,
            supplier_profile_id=prof.id,
            supplier_user_id=su.id,
            supplier_name=su.organization_name or su.full_name,
            request_date=_dt(row["created_date"]),
            expected_delivery_date=date.fromisoformat(tx["payment_date"]) if tx else None,
            total_estimated_cost=total,
            status=pr_status_map[row["status"]],
            remarks=f"DEMO DATA · Payment: {tx['status']} ({tx['payment_date']})" if tx else "DEMO DATA",
        )
        db.add(pr)
        db.flush()
        pr_item = PurchaseRequestItem(
            purchase_request_id=pr.id,
            product_id=wprod.id,
            catalog_item_id=cat_item.id,
            product_name=pinfo["name"],
            sku=pinfo["sku"],
            requested_quantity=qty,
            received_quantity=qty if row["status"] == "delivered" else 0,
            unit_price_inr=unit_price,
        )
        db.add(pr_item)
        db.flush()
        if oid in deliv_by_order:
            dl = deliv_by_order[oid]
            sd = SupplierDelivery(
                purchase_request_id=pr.id,
                supplier_user_id=su.id,
                dispatch_reference=f"DEMO-{dl['delivery_id']}",
                status="Received" if dl["status"] == "delivered" else "Dispatched",
                dispatched_at=_dt(dl["dispatch_date"]),
                confirmed_at=_dt(dl["delivery_date"]) if dl["delivery_date"] else None,
                confirmed_by=fac.owner_id if dl["delivery_date"] else None,
                notes=f"Simulated delivery ({dl['carrier_demo']})",
            )
            db.add(sd)
            db.flush()
            db.add(
                DeliveryItem(
                    delivery_id=sd.id,
                    purchase_request_item_id=pr_item.id,
                    dispatched_quantity=int(dl["sent_qty"]),
                    received_quantity=int(dl["delivered_qty"]),
                )
            )
        pr_added += 1
    counts["purchase_requests_added"] = pr_added

    # 10. Stock Movements (idempotent via unique idempotency_key)
    mv_added = 0
    for row in movements_csv:
        idem = f"DEMO-MV-{row['movement_id']}"
        inv = inv_map[row["inventory_id"]]
        fac = db.get(Facility, inv.facility_id)
        exists = db.scalar(
            select(StockTransaction.id).where(
                StockTransaction.owner_id == fac.owner_id,
                StockTransaction.idempotency_key == idem,
            )
        )
        if not exists:
            qty = int(row["quantity"])
            is_receipt = row["type"] == "receipt"
            db.add(StockMovement(item_id=inv.id, delta=qty if is_receipt else -qty, created_at=_dt(row["date"])))
            db.add(
                StockTransaction(
                    owner_id=fac.owner_id,
                    inventory_id=inv.id,
                    product_id=inv.product_id,
                    warehouse_id=fac.id,
                    transaction_type="STOCK_IN" if is_receipt else "STOCK_OUT",
                    quantity=qty,
                    previous_stock=50,
                    updated_stock=50 + qty if is_receipt else max(0, 50 - qty),
                    reference_id=f"DEMO-{row['order_id']}" if row["order_id"] else idem,
                    idempotency_key=idem,
                    reason=f"DEMO {row['type']} ({row['movement_id']})",
                    performed_by=fac.owner_id,
                    created_at=_dt(row["date"]),
                )
            )
            mv_added += 1
    counts["stock_movements_added"] = mv_added

    # 11. Activity & Notifications
    act_added = 0
    for row in activity_csv + notifications_csv:
        owner_id = user_map[row["account_id"]].id
        label = row.get("event") or "Notification"
        detail = row.get("reference_id") or row.get("message") or ""
        exists = db.scalar(
            select(WarehouseActivity.id).where(
                WarehouseActivity.owner_id == owner_id,
                WarehouseActivity.label == f"[DEMO] {label}",
                WarehouseActivity.detail == detail,
            )
        )
        if not exists:
            db.add(
                WarehouseActivity(
                    owner_id=owner_id,
                    label=f"[DEMO] {label}",
                    detail=detail,
                    page="requests" if "R0" in detail else "suppliers" if "PO" in detail else "dashboard",
                    seen=False,
                    created_at=_dt(row["date"]),
                )
            )
            act_added += 1
    counts["activities_added"] = act_added

    db.commit()

    # Verification summary against prompt targets
    w01_facs = list(db.scalars(select(Facility).where(Facility.owner_id == user_map["W01"].id)))
    w01_total = sum(float(f.capacity) for f in w01_facs)
    w01_used = sum(float(f.used) for f in w01_facs)
    s01_prof = sup_prof_map["S01"]
    s01_cat = db.scalar(select(func.count(SupplierCatalogItem.id)).where(SupplierCatalogItem.supplier_profile_id == s01_prof.id))
    s01_prs = list(db.scalars(select(PurchaseRequest).where(PurchaseRequest.supplier_profile_id == s01_prof.id)))
    s01_pending = sum(1 for p in s01_prs if p.status == "Pending")
    s01_transit = sum(1 for p in s01_prs if p.status == "Dispatched")
    s01_delivered_val = sum(float(p.total_estimated_cost) for p in s01_prs if p.status == "Received")

    print("=== DEMO SEED REPORT ===")
    print("Inserted counts:", counts)
    print(f"W01 Warehouses: {len(w01_facs)} | Total: {w01_total:.0f} m² | Occupied: {w01_used:.0f} m² | Available: {w01_total - w01_used:.0f} m² | Util: {(w01_used / w01_total * 100):.2f}%")
    print(f"S01 Supplier: {s01_cat} catalog items | {s01_pending} pending | {s01_transit} in transit | Delivered Value: INR {s01_delivered_val:.0f}")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rotate-demo-passwords", action="store_true",
        help="Prompt for approval and six new passwords instead of seeding.",
    )
    args = parser.parse_args()
    try:
        with SessionLocal() as session:
            if args.rotate_demo_passwords:
                _rotate(session)
            else:
                _seed(session)
    except DemoError as error:
        raise SystemExit(str(error)) from None
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        raise SystemExit("Demo operation cancelled.") from None


if __name__ == "__main__":
    main()
