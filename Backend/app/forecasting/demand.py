"""Read-only weekday demand estimates, expressed in ordered units."""

from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, timedelta
from math import ceil
from typing import Literal

Period = Literal["7d", "30d", "90d", "6m", "1y"]
DAY = timedelta(days=1)


def window_start(end: date, period: Period) -> date:
    if period.endswith("d"):
        return end - DAY * (int(period[:-1]) - 1)
    # Calendar months, ending on the selected date inclusive.
    year, month = divmod(
        end.year * 12 + end.month - 1 - (6 if period == "6m" else 12), 12
    )
    return date(year, month + 1, min(end.day, monthrange(year, month + 1)[1])) + DAY


def history_series(daily, first, start, end, period):
    """Rolling one-day backtest. Never use the observation being predicted."""
    series, errors = [], []
    if not first:
        return series, None
    day = max(start, first)
    while day <= end:
        estimate = None
        prior = day - 7 * DAY
        cutoff = max(first, window_start(day - DAY, period))
        samples = []
        while prior >= cutoff:
            samples.append(daily[prior])
            prior -= 7 * DAY
        if samples:
            estimate = round(sum(samples) / len(samples), 2)
            errors.append(abs(estimate - daily[day]))
        series.append({"date": day, "actual": daily[day], "predicted": estimate})
        day += DAY
    # Empirical daily error band, not a confidence interval for the period total.
    width = sorted(errors)[ceil(len(errors) * 0.90) - 1] if len(errors) >= 20 else None
    return series, width


def breakdown(groups, weekdays, future_days, ready, categories, labels, half):
    rows = []
    products, regions = {}, {}
    daily = Counter()
    for (product, region), orders in sorted(groups.items()):
        by_day = Counter()
        for day, units in orders:
            by_day[day.weekday()] += units
        # Round at the product/region/weekday level. Rollups use the same estimates.
        rates = (
            {i: round(by_day[i] / weekdays[i], 2) for i in range(7)} if ready else {}
        )
        daily.update(rates)
        quantity = sum(by_day.values())
        predicted = (
            round(sum(rates[i] * n for i, n in future_days.items()), 2)
            if ready
            else None
        )
        older = sum(n for d, n in orders if half and half[0] <= d < half[1])
        recent = sum(n for d, n in orders if half and d >= half[1])
        trend = (
            "Unavailable"
            if not half
            else "Rising"
            if recent > older
            else "Falling"
            if recent < older
            else "Stable"
        )
        name, area = labels["product"][product], labels["region"][region]
        rows.append(
            {
                "product": name,
                "category": categories.get(product),
                "region": area,
                "quantity": quantity,
                "predicted": predicted,
                "trend": trend,
            }
        )
        for summary, label in ((products, name), (regions, area)):
            item = summary.setdefault(
                label,
                {
                    "name": label,
                    "orders": 0,
                    "quantity": 0,
                    "predicted": 0 if ready else None,
                },
            )
            item["orders"] += len(orders)
            item["quantity"] += quantity
            if ready:
                item["predicted"] = round(item["predicted"] + predicted, 2)
    peak = max((r["predicted"] or 0 for r in regions.values()), default=0)
    for item in regions.values():
        score = round(100 * item["predicted"] / peak, 2) if peak else None
        item["score"] = score
        item["category"] = (
            None
            if score is None
            else "High"
            if score >= 70
            else "Moderate"
            if score >= 35
            else "Low"
        )
    return (
        rows,
        sorted(products.values(), key=lambda p: -p["quantity"]),
        sorted(
            regions.values(), key=lambda r: (-(r["predicted"] or 0), -r["quantity"])
        ),
        daily,
    )


def forecast(orders, catalog, period: Period, horizon: int, today: date) -> dict:
    start = window_start(today, period)
    daily = Counter()
    groups = defaultdict(list)
    labels = {"product": {}, "region": {}}
    matches = defaultdict(set)
    for item in catalog:
        for key in (item["product_name"], item["sku"]):
            matches[key.casefold()].add((item["product_name"], item["category"]))
    # Only merge a SKU with a catalog name when both identify the same product.
    names = {}
    categories = {}
    for key, options in matches.items():
        if len(options) == 1:
            name, category = next(iter(options))
            categories[key] = category
            if len(matches[name.casefold()]) == 1:
                names[key] = name
    for order in orders:
        day = date.fromisoformat(order["order_date"])
        if order["status"] == "Cancelled" or day > today:
            continue
        daily[day] += order["quantity"]
        if day >= start:
            product, region = order["product"], order["delivery_location"]
            product = names.get(product.casefold(), product)
            labels["product"].setdefault(product.casefold(), product)
            labels["region"].setdefault(region.casefold(), region)
            groups[product.casefold(), region.casefold()].append(
                (day, order["quantity"])
            )

    first = min(daily, default=None)
    series, width = history_series(daily, first, start, today, period)
    reason = None
    if not groups:
        reason = "No eligible orders in this period."
    elif len(series) < 7 or sum(row["actual"] > 0 for row in series) < 2:
        reason = "Forecasts need seven calendar days of history and orders on at least two dates in this period."
    elif (today - max(daily)).days >= 28:
        reason = (
            "The newest order is at least 28 days old. Import recent order history."
        )
    dates = [today + i * DAY for i in range(1, horizon + 1)]
    weekdays = Counter(row["date"].weekday() for row in series)
    length = len(series) // 2
    half = (
        (today - DAY * (2 * length - 1), today - DAY * (length - 1)) if length else None
    )
    rows, products, regions, rates = breakdown(
        groups,
        weekdays,
        Counter(d.weekday() for d in dates),
        not reason,
        categories,
        labels,
        half,
    )
    future = []
    if not reason:
        for day in dates:
            value = round(rates[day.weekday()], 2)
            future.append(
                {
                    "date": day,
                    "predicted": value,
                    "lower": max(0, round(value - width, 2))
                    if width is not None
                    else None,
                    "upper": round(value + width, 2) if width is not None else None,
                }
            )
    frequent = min(products, key=lambda p: (-p["orders"], p["name"]), default=None)
    baseline_start = today - DAY * (horizon - 1)
    return {
        "period": period,
        "horizon": horizon,
        "start": start,
        "end": today,
        "forecast_start": dates[0],
        "forecast_end": dates[-1],
        "status": "Insufficient history" if reason else "Ready",
        "reason": reason,
        "model": "Weekday seasonal mean",
        "training_days": len(series),
        "interval": "90th percentile of absolute one-day backtest errors"
        if future and width is not None
        else None,
        "orders": sum(p["orders"] for p in products),
        "quantity": sum(p["quantity"] for p in products),
        "predicted": round(sum(row["predicted"] for row in future), 2)
        if future
        else None,
        "previous_quantity": sum(daily[today - i * DAY] for i in range(horizon))
        if first and first <= baseline_start
        else None,
        "frequent": frequent,
        "highest": regions[0] if regions else None,
        "history": series,
        "future": future,
        "rows": rows,
        "products": products,
        "regions": regions,
    }
