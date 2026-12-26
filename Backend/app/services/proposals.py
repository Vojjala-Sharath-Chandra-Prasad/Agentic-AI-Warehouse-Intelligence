from fastapi import HTTPException
from sqlalchemy import select

from app.database.models.operations import CompanyRequest, Facility, WarehouseProposal
from app.database.models.user import utc_now
from app.database.repositories.operations import activity, require_owned
from app.services.operations import commit


def analyze(db, owner, key, data):
    from app.agents.location import recommend
    from app.services import google_maps

    request = require_owned(db, CompanyRequest, owner, key)
    if not request.company_id or request.status != "Approved":
        raise HTTPException(
            409, "An approved request from a registered Company is required."
        )
    draft = db.scalar(
        select(WarehouseProposal)
        .where(WarehouseProposal.request_id == key)
        .with_for_update()
    )
    if draft and draft.published_at:
        raise HTTPException(409, "The published analysis cannot be changed.")
    sites = []
    locations = {}
    for candidate in sorted(data.candidates, key=lambda c: c.facility_id):
        facility = require_owned(db, Facility, owner, candidate.facility_id)
        locations[facility.id] = facility.city
        sites.append(
            {
                "id": facility.id,
                "name": facility.name,
                "city": candidate.city,
                "freight_km": candidate.freight_km,
                "eligible": facility.capacity - facility.used >= request.capacity,
            }
        )
    use_gmaps = google_maps.is_configured()
    result = recommend(
        data.origin, data.distance_weight, sites, use_google_maps=use_gmaps
    )
    if result["winner"] < 0:
        raise HTTPException(
            409, "No suitable assignment was found. Check available capacity."
        )
    winner = result["sites"][result["winner"]]
    if not draft:
        draft = WarehouseProposal(request_id=key)
        db.add(draft)
    draft.facility_id = winner["id"]
    draft.terms = data.terms
    draft.analysis = {
        "method": "location-v1",
        "maps_provider": "google_maps" if use_gmaps else "city_reference",
        "origin_coords": result.get("origin_coords"),
        "revision": (draft.analysis or {}).get("revision", 0) + 1,
        "_location": locations[winner["id"]],
        "origin": data.origin,
        "distance_weight": data.distance_weight,
        "sites": [
            {k: v for k, v in site.items() if k != "id"}
            for site in result["sites"]
            if site["eligible"]
        ],
        "excluded": sum(not site["eligible"] for site in result["sites"]),
    }
    draft.created_at = utc_now()
    db.add(activity(owner, "requests", f"Proposal drafted for #{key}", winner["name"]))
    commit(db)


def publish(db, owner, key, revision):
    request = require_owned(db, CompanyRequest, owner, key)
    draft = db.scalar(
        select(WarehouseProposal)
        .where(WarehouseProposal.request_id == key)
        .with_for_update()
    )
    if not draft or draft.published_at or request.status != "Approved":
        raise HTTPException(409, "No draft available for publication.")
    if draft.analysis.get("revision") != revision:
        raise HTTPException(
            409, "The draft changed. Refresh and review it before publishing."
        )
    site = require_owned(db, Facility, owner, draft.facility_id)
    check_availability(site, request, draft)
    draft.published_at = utc_now()
    draft.status = "For review"
    db.add(
        activity(owner, "requests", f"Proposal published for #{key}", request.company)
    )
    commit(db)


def check_availability(site, request, proposal):
    if (
        site.capacity - site.used < request.capacity
        or site.city != proposal.analysis.get("_location")
        or site.name != proposal.analysis["sites"][0]["name"]
    ):
        raise HTTPException(
            409, "The proposed site has changed or lacks space. Contact the provider."
        )


def respond(db, company, key, status):
    pair = db.execute(
        select(WarehouseProposal, CompanyRequest)
        .join(CompanyRequest)
        .where(
            WarehouseProposal.id == key,
            WarehouseProposal.published_at.is_not(None),
            CompanyRequest.company_id == company,
        )
        .with_for_update()
    ).one_or_none()
    if not pair:
        raise HTTPException(404, "Proposal unavailable.")
    proposal, request = pair
    if proposal.status != "For review":
        raise HTTPException(409, "A decision was already recorded.")
    if status == "Accepted":
        site = require_owned(db, Facility, request.owner_id, proposal.facility_id)
        check_availability(site, request, proposal)
        site.used += request.capacity
        site.version += 1
    proposal.status = status
    proposal.answered_at = utc_now()
    db.add(
        activity(
            request.owner_id, "requests", f"Proposal #{key} · {status}", request.company
        )
    )
    commit(db)
