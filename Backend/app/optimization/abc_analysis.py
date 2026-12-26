"""ABC inventory classification based on picking/order activity."""

import pandas as pd


def classify_abc(
    products: list[dict],
    *,
    a_cutoff: float = 0.80,
    b_cutoff: float = 0.95,
) -> dict[int, dict]:
    """Return {product_id: {'abc_class': 'A'|'B'|'C', 'activity': float, 'cum_share': float}}."""
    if not products:
        return {}

    df = pd.DataFrame(
        [
            {
                "product_id": int(p["product_id"]),
                "activity": max(0.0, float(p.get("picking_frequency", 0.0) or 0.0)),
            }
            for p in products
        ]
    )
    df = df.sort_values(by=["activity", "product_id"], ascending=[False, True]).reset_index(drop=True)
    total_activity = float(df["activity"].sum())

    if total_activity <= 0:
        return {
            int(row["product_id"]): {
                "abc_class": "C",
                "activity": 0.0,
                "cum_share": 0.0,
            }
            for _, row in df.iterrows()
        }

    df["cum_share"] = df["activity"].cumsum() / total_activity
    result: dict[int, dict] = {}
    prev_cum = 0.0
    for _, row in df.iterrows():
        pid = int(row["product_id"])
        act = float(row["activity"])
        cum = float(row["cum_share"])
        if act <= 0:
            cls = "C"
        elif prev_cum < a_cutoff:
            cls = "A"
        elif prev_cum < b_cutoff:
            cls = "B"
        else:
            cls = "C"
        result[pid] = {
            "abc_class": cls,
            "activity": round(act, 2),
            "cum_share": round(cum, 4),
        }
        prev_cum = cum
    return result
