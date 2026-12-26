import hashlib
import json
from datetime import UTC

from fastapi import HTTPException
from h3 import H3BaseException
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models.population import PopulationRun
from app.database.repositories import population as repo
from app.schemas.population import PopulationRequest

METHOD = "h3-centre-population-share-v1"


def snapshot(layers: dict) -> dict:
    common = ("id", "version", "city", "latitude", "longitude")
    return {
        "population": [
            {k: row[k] for k in (*common, "area_name", "population", "density_per_km2")}
            for row in layers["population"]
        ],
        "candidates": [
            {k: row[k] for k in (*common, "region_name", "region_code")}
            for row in layers["geographic"]
            if row["region_type"] == "Candidate location"
        ],
    }


def revision(inputs: dict) -> str:
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def overview(db: Session, owner: int) -> dict:
    layers = repo.layers(db, owner)
    inputs = snapshot(layers)
    history = [
        {
            "id": row.id,
            "analyzed_at": row.created_at.replace(tzinfo=UTC).isoformat(),
            "region_count": row.region_count,
            "radius_km": row.radius_km,
            "resolution": row.resolution,
            "status": row.status,
        }
        for row in repo.recent(db, owner)
    ]
    last = repo.latest(db, owner, history[0]["id"]) if history else None
    current = (
        last is not None
        and last.inputs == inputs
        and last.method == METHOD
        and last.resolution == settings.H3_RESOLUTION
    )
    sites = last.output["sites"] if current else []
    analysis = {
        "status": "Ready"
        if inputs["population"] and inputs["candidates"]
        else "Needs data",
        "processing_status": last.status
        if current
        else "Inputs changed"
        if last
        else "Not run",
        "last_analysis_at": history[0]["analyzed_at"] if last else None,
        "analyzed_regions": last.region_count if current else 0,
        "history": history,
        "errors": last.output["errors"] if current else [],
        "source_revision": revision(inputs),
        "method": METHOD,
        "resolution": settings.H3_RESOLUTION,
        "radius_km": last.radius_km if last else 30,
        "sites": sites,
        "current": current,
        "results": [
            {
                "candidate_id": site["candidate_id"],
                "region_id": region_id,
                "population_score": site["population_score"],
                "status": "Covered",
            }
            for site in sites
            for region_id in site["region_ids"]
        ],
    }
    return {"layers": layers, "population_analysis": analysis}


def run(db: Session, owner: int, body: PopulationRequest) -> dict:
    inputs = snapshot(repo.layers(db, owner))
    if body.source_revision != revision(inputs):
        raise HTTPException(
            409, "Population or candidate data changed. Refresh before running."
        )
    if not inputs["population"] or not inputs["candidates"]:
        raise HTTPException(
            422, "Add population records and at least one candidate location."
        )
    if not any(row["population"] for row in inputs["population"]):
        raise HTTPException(
            422, "Population must total more than zero to calculate coverage."
        )
    if len(inputs["population"]) * len(inputs["candidates"]) > 100_000:
        raise HTTPException(
            422, "This interactive run exceeds 100,000 region and site pairs."
        )
    if not 0 <= settings.H3_RESOLUTION <= 15:
        raise HTTPException(503, "The configured H3 resolution is invalid.")

    from app.agents.population import analyze

    try:
        result = analyze(inputs, body.radius_km, settings.H3_RESOLUTION)
        result["errors"] = []
        covered = sum(bool(site["region_ids"]) for site in result["sites"])
        if not covered:
            status = "No coverage"
        elif covered < len(result["sites"]):
            status = "Partial coverage"
        else:
            status = "Completed"
    except (H3BaseException, ValueError, RuntimeError, ArithmeticError):
        # Preserve a failed execution without returning internal exception text.
        result = {
            "cells": {},
            "sites": [],
            "errors": ["Population analysis failed. Retry or check the server."],
        }
        status = "Failed"

    db.add(
        PopulationRun(
            owner_id=owner,
            method=METHOD,
            resolution=settings.H3_RESOLUTION,
            radius_km=body.radius_km,
            inputs=inputs,
            output=result,
            status=status,
            region_count=len(inputs["population"]) if status != "Failed" else 0,
        )
    )
    db.commit()
    return overview(db, owner)
