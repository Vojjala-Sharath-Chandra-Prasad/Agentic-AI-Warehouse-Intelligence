from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.inventory import InventoryAuditLog, StockAlert
from app.database.models.operations import Inventory
from app.database.models.user import utc_now


def log_audit(
    db: Session,
    *,
    owner_id: int,
    actor_id: int,
    entity_type: str,
    entity_id: int,
    action: str,
    details: dict,
) -> None:
    db.add(
        InventoryAuditLog(
            owner_id=owner_id,
            actor_id=actor_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            details=details,
        )
    )


def sync_inventory_alerts(
    db: Session,
    *,
    owner_id: int,
    inv: Inventory,
    warehouse_name: str,
) -> None:
    available = inv.available_quantity
    reorder = int(inv.reorder)
    now = utc_now()

    open_alerts = list(
        db.scalars(
            select(StockAlert).where(
                StockAlert.owner_id == owner_id,
                StockAlert.inventory_id == inv.id,
                StockAlert.status == "Open",
            )
        )
    )

    desired_type = None
    severity = "info"
    recommended = 0
    message = ""
    if available == 0:
        desired_type = "OUT_OF_STOCK"
        severity = "critical"
        recommended = max(int(inv.reorder_quantity or 50), reorder * 2)
        message = f"{inv.name} in {warehouse_name} is out of stock (0 available)."
    elif available <= reorder:
        desired_type = "LOW_STOCK"
        severity = "warning"
        recommended = max(int(inv.reorder_quantity or 50), (reorder * 2) - available)
        message = f"{inv.name} in {warehouse_name} is low ({available} available ≤ reorder {reorder})."

    for alert in open_alerts:
        if alert.alert_type != desired_type:
            alert.status = "Resolved"
            alert.resolved_at = now
        elif desired_type:
            alert.available_quantity = available
            alert.reorder_level = reorder
            alert.recommended_quantity = recommended
            alert.message = message

    if desired_type and not any(a.alert_type == desired_type for a in open_alerts):
        db.add(
            StockAlert(
                owner_id=owner_id,
                warehouse_id=inv.facility_id,
                inventory_id=inv.id,
                product_id=inv.product_id,
                alert_type=desired_type,
                severity=severity,
                available_quantity=available,
                reorder_level=reorder,
                recommended_quantity=recommended,
                status="Open",
                message=message,
            )
        )
