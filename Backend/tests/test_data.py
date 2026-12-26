import io
import json
import zipfile

from tests.test_auth import AUTH, sign_in
from tests.test_operations import login_admin
from tests.warehouse_fixtures import import_input

pytest_plugins = ["tests.test_auth"]

D = "/api/v1/warehouse/data"


def _minimal_xlsx(headers: list[str], rows: list[list]) -> bytes:
    """Build a minimal valid OOXML .xlsx workbook using stdlib zipfile."""
    def cell_ref(col_idx: int, row_idx: int) -> str:
        return f"{chr(65 + col_idx)}{row_idx}"

    xml_rows = []
    for r_idx, row in enumerate([headers, *rows], start=1):
        cells = []
        for c_idx, val in enumerate(row):
            ref = cell_ref(c_idx, r_idx)
            if isinstance(val, (int, float)):
                cells.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                esc = str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{esc}</t></is></c>')
        xml_rows.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(xml_rows)}</sheetData></worksheet>'
    )
    wb = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def test_data_access_requires_warehouse_role(client, registration):
    assert client.get(f"{D}/geographic").status_code == 401
    sign_in(client, registration)
    assert client.get(f"{D}/geographic").status_code == 403
    assert client.get(f"{D}/geographic/overview").status_code == 403


def test_managed_datasets_crud_and_reference_input_boundaries(client, warehouse):
    login_admin(client, warehouse)

    # Editors are limited to managed datasets. The other inputs feed analysis.
    samples = {
        "geographic": (
            {
                "region_code": "GEO-01",
                "region_name": "Chennai Hub",
                "region_type": "Candidate location",
                "city": "Chennai",
                "latitude": 13.0827,
                "longitude": 80.2707,
                "area_km2": 12.5,
                "connectivity_score": 88,
            },
            {"region_name": "Chennai North Hub"},
        ),
        "population": (
            {
                "area_name": "Ambattur",
                "city": "Chennai",
                "population": 450000,
                "density_per_km2": 9200,
                "growth_rate_pct": 3.1,
                "demand_index": 82,
                "latitude": 13.1143,
                "longitude": 80.1548,
            },
            {"population": 475000},
        ),
        "customers": (
            {
                "customer_id": "CUST-101",
                "customer_name": "Avenstra Retail",
                "customer_location": "Chennai, TN",
                "segment": "Retail",
                "order_frequency": 24,
                "latitude": 13.08,
                "longitude": 80.27,
            },
            {"segment": "Enterprise"},
        ),
        "orders": (
            {
                "order_id": "ORD-9001",
                "customer_id": "CUST-101",
                "customer_location": "Chennai, TN",
                "product": "Pallet Wrap",
                "quantity": 120,
                "order_date": "2026-12-10",
                "delivery_location": "Bengaluru, KA",
                "status": "Delivered",
            },
            {"quantity": 150},
        ),
        "roads": (
            {
                "road_name": "NH-48",
                "road_type": "National Highway",
                "corridor": "Chennai - Bengaluru",
                "city": "Chennai",
                "lanes": 6,
                "freight_access_score": 92,
                "start_lat": 13.0827,
                "start_lon": 80.2707,
                "end_lat": 12.9716,
                "end_lon": 77.5946,
            },
            {"lanes": 8},
        ),
        "land": (
            {
                "site_code": "LND-01",
                "land_location": "Sriperumbudur Park",
                "city": "Chennai",
                "available_area_m2": 8500,
                "land_cost_inr_sqm": 14500,
                "rental_cost_inr_sqm_month": 265,
                "zoning": "Logistics Park",
                "latitude": 12.9675,
                "longitude": 79.9419,
            },
            {"rental_cost_inr_sqm_month": 280},
        ),
        "products": (
            {
                "sku": "SKU-501",
                "product_name": "Thermal Labels",
                "category": "Packaging",
                "unit_price_inr": 420,
                "weight_kg": 1.2,
                "volume_m3": 0.02,
                "storage_type": "Ambient",
            },
            {"unit_price_inr": 450},
        ),
    }

    for dataset, (payload, patch) in samples.items():
        if dataset in ("population", "customers", "roads", "products"):
            path = f"{D}/{dataset}"
            assert client.get(path).status_code == 422
            assert client.post(path, json=payload).status_code == 422
            assert client.put(f"{path}/1?version=1", json=payload | patch).status_code == 422
            assert client.delete(f"{path}/1").status_code == 422
            response = import_input(client, dataset, payload)
            assert response.status_code == 201 and response.json()["imported"] == 1
            continue
        created = client.post(f"{D}/{dataset}", json=payload)
        assert created.status_code == 201, (dataset, created.text)
        item = created.json()
        assert item["version"] == 1

        listed = client.get(f"{D}/{dataset}")
        assert listed.status_code == 200
        assert any(r["id"] == item["id"] for r in listed.json()["records"])

        updated = client.put(
            f"{D}/{dataset}/{item['id']}",
            params={"version": item["version"]},
            json=payload | patch,
        )
        assert updated.status_code == 200
        assert updated.json()["version"] == 2

        # Stale version conflict
        stale = client.put(
            f"{D}/{dataset}/{item['id']}",
            params={"version": 1},
            json=payload | patch,
        )
        assert stale.status_code == 409

        deleted = client.delete(f"{D}/{dataset}/{item['id']}")
        assert deleted.status_code == 204
        assert not any(
            r["id"] == item["id"] for r in client.get(f"{D}/{dataset}").json()["records"]
        )

    # Warehouse Data (backed by Facility)
    wh_payload = {
        "name": "Kochi Hub",
        "city": "Ernakulam, Kochi",
        "capacity": 2500,
        "used": 500,
    }
    wh_res = client.post(f"{D}/warehouses", json=wh_payload)
    assert wh_res.status_code == 201
    wh = wh_res.json()
    assert wh["status"] == "Active" and wh["available_area"] == 2000

    # Inventory Data (backed by Inventory with archived_at soft-delete)
    inv_res = client.post(
        f"{D}/inventory",
        json={"name": "Boxes", "facility_id": wh["id"], "quantity": 40, "reorder": 10},
    )
    assert inv_res.status_code == 201
    inv = inv_res.json()
    assert inv["status"] == "In stock" and inv["warehouse_name"] == "Kochi Hub"

    # Warehouse with inventory cannot be deleted
    assert client.delete(f"{D}/warehouses/{wh['id']}").status_code == 409

    # Archive inventory item via DELETE
    assert client.delete(f"{D}/inventory/{inv['id']}").status_code == 204
    assert client.get(f"{D}/inventory").json()["records"] == []

    # Clean up unlinked facility without inventory
    wh2 = client.post(
        f"{D}/warehouses",
        json={"name": "Spare Hub", "city": "Pune", "capacity": 500, "used": 0},
    ).json()
    assert wh2["status"] == "Available"
    assert client.delete(f"{D}/warehouses/{wh2['id']}").status_code == 204
    assert client.post(f"{AUTH}/logout").status_code == 204


def test_csv_excel_geojson_preview_and_import(client, warehouse):
    login_admin(client, warehouse)

    # Invalid file extension
    bad = client.post(
        f"{D}/customers/preview",
        files={"file": ("bad.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 422

    # CSV preview with 1 valid row and 1 invalid row
    csv_bytes = (
        b"Customer ID,Customer Name,Customer Location,Segment,Order Frequency\n"
        b"C-1,Apex Store,Hyderabad,Retail,12\n"
        b"C-2,,Mumbai,UnknownSegment,-5\n"
    )
    preview = client.post(
        f"{D}/customers/preview",
        files={"file": ("customers.csv", csv_bytes, "text/csv")},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["total"] == 2 and body["valid_count"] == 1 and body["error_count"] == 1
    assert body["errors"][0]["row"] == 2

    # Import valid row
    valid_rows = [r["data"] for r in body["rows"] if r["valid"]]
    imp = client.post(
        f"{D}/customers/import",
        json={"filename": "customers.csv", "size": len(csv_bytes), "rows": valid_rows},
    )
    assert imp.status_code == 201
    assert imp.json()["imported"] == 1
    assert imp.json()["upload"]["filename"] == "customers.csv"

    # Excel (.xlsx) preview & import for Land and Rental Cost Data
    xlsx_bytes = _minimal_xlsx(
        [
            "Site Code",
            "Land Location",
            "City",
            "Available Area",
            "Land Cost",
            "Rental Cost",
            "Zoning",
        ],
        [["LND-X1", "Oragadam Plot", "Chennai", 4000, 12000, 210, "Industrial"]],
    )
    x_prev = client.post(
        f"{D}/land/preview",
        files={
            "file": (
                "land.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert x_prev.status_code == 200
    x_body = x_prev.json()
    assert x_body["valid_count"] == 1 and x_body["error_count"] == 0
    assert (
        client.post(
            f"{D}/land/import",
            json={
                "filename": "land.xlsx",
                "size": len(xlsx_bytes),
                "rows": [x_body["rows"][0]["data"]],
            },
        ).status_code
        == 201
    )

    # GeoJSON FeatureCollection preview & import for Geographic Data + Overview Map
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "region_code": "GEO-GJ1",
                    "region_name": "West Freight Belt",
                    "region_type": "Geographic region",
                    "city": "Pune",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [73.8, 18.5],
                            [73.9, 18.5],
                            [73.9, 18.6],
                            [73.8, 18.6],
                            [73.8, 18.5],
                        ]
                    ],
                },
            }
        ],
    }
    gj_bytes = json.dumps(geojson).encode("utf-8")
    g_prev = client.post(
        f"{D}/geographic/preview",
        files={"file": ("regions.geojson", gj_bytes, "application/geo+json")},
    )
    assert g_prev.status_code == 200
    g_body = g_prev.json()
    assert g_body["valid_count"] == 1
    assert (
        client.post(
            f"{D}/geographic/import",
            json={
                "filename": "regions.geojson",
                "size": len(gj_bytes),
                "rows": [g_body["rows"][0]["data"]],
            },
        ).status_code
        == 201
    )

    overview = client.get(f"{D}/geographic/overview")
    assert overview.status_code == 200
    layers = overview.json()["layers"]
    assert len(layers["geographic"]) == 1
    assert len(layers["customers"]) == 1
    assert len(layers["warehouses"]) == 1


def test_inventory_import_round_trip(client, warehouse):
    login_admin(client, warehouse)
    endpoint = D + "/inventory"
    site = client.get(endpoint).json()["warehouses"][0]
    csv = f"name,warehouse,quantity,reorder\nPallet covers,\"{site['name']}\",50,10\n"
    preview = client.post(
        endpoint + "/preview", files={"file": ("stock.csv", csv.encode(), "text/csv")}
    ).json()
    assert preview["valid_count"] == 1
    assert not client.get(endpoint).json()["records"]
    payload = {
        "filename": preview["filename"],
        "size": preview["size"],
        "rows": [preview["rows"][0]["data"]],
    }
    assert client.post(endpoint + "/import", json=payload).status_code == 201
    row = client.get(endpoint).json()["records"][0]
    assert row["name"] == "Pallet covers" and row["warehouse_name"] == site["name"]
    assert row["facility_id"] == site["id"] and row["quantity"] == 50


def test_preserve_ids_and_handle_invalid_files(client, warehouse):
    login_admin(client, warehouse)

    def preview(name, content):
        return client.post(D + "/customers/preview", files={"file": (name, content)})

    response = preview(
        "ids.csv", b"customer_id,customer_name,customer_location\n00017,Avenstra,Chennai\n"
    )
    assert response.json()["rows"][0]["data"]["customer_id"] == "00017"
    for filename, content in [
        ("empty.csv", b""),
        ("broken.xlsx", b"broken"),
        ("broken.xls", b"broken"),
        ("broken.geojson", b'{"type":"FeatureCollection","features":[null]}'),
    ]:
        assert preview(filename, content).status_code == 422
    assert client.get(D + "/geographic/overview").json()["layers"]["customers"] == []
