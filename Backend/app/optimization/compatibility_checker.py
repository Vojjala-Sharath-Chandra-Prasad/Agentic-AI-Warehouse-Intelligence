"""Hard compatibility checks for storage types, safety, and handling classes."""

HEAVY_WEIGHT_THRESHOLD_KG = 20.0


def check_compatibility(product: dict, bin_row: dict) -> tuple[bool, str]:
    """Validate mandatory product handling and bin operational compatibility."""
    if bin_row.get("status") in ("Blocked", "Maintenance"):
        return False, f"Bin status is {bin_row.get('status')}."
    if bin_row.get("rack_status") == "Blocked":
        return False, "Parent rack is blocked."

    handling = (product.get("handling_type") or "Standard").strip()
    storage_type = (bin_row.get("storage_type") or "Standard").strip()
    shelf_level = int(bin_row.get("shelf_level") or 1)
    weight_kg = float(product.get("weight_kg") or 0.0)

    if handling == "Cold" and storage_type != "Cold":
        return False, "Cold-storage product requires a Cold storage bin."
    if handling == "Hazardous" and storage_type != "Hazardous":
        return False, "Hazardous material requires a Hazardous containment bin."
    if handling == "Fragile" and storage_type not in ("Fragile", "Standard", "Fast-Moving"):
        return False, f"Fragile product cannot be placed in {storage_type} storage."
    if handling == "Heavy" or weight_kg >= HEAVY_WEIGHT_THRESHOLD_KG:
        if storage_type == "Fragile":
            return False, "Heavy product cannot be placed in Fragile storage."
        if shelf_level > 2 and storage_type != "Heavy":
            return False, "Heavy products require lower shelf levels (level <= 2) or Heavy rack."

    return True, "Compatible"
