"""Plain Python tools for the battery bidding analyst.

These are pure functions with no LLM calls, so they can be unit-tested
directly. ADK wraps them as tools the agents can call.

Conventions (AEMO 5-minute dispatch):
- dispatch_mw > 0 means discharging (exporting to the grid).
- dispatch_mw < 0 means charging (importing from the grid).
- Revenue for one interval = price ($/MWh) * dispatch (MW) * 5/60 hours.
"""

import csv

BATTERY_MW = 100.0  # Rated power of the battery (MW).
BATTERY_MWH = 200.0  # Energy capacity of the battery (MWh).
INTERVAL_HOURS = 5 / 60  # One dispatch interval is 5 minutes.
MAX_RAMP_MW_PER_MIN = 10.0  # Realistic ramp limit (MW per minute).
MIN_SOC_PCT = 10.0  # Do not discharge below this state of charge.
MAX_SOC_PCT = 100.0


def load_dispatch_data(csv_path: str) -> list[dict]:
    """Load 5-minute dispatch intervals from a CSV file.

    Expected columns: timestamp, price_aud_mwh, dispatch_mw, soc_pct,
    availability (1 = available, 0 = unavailable).
    """
    with open(csv_path, newline="") as f:
        rows = []
        for row in csv.DictReader(f):
            rows.append(
                {
                    "timestamp": row["timestamp"],
                    "price": float(row["price_aud_mwh"]),
                    "dispatch_mw": float(row["dispatch_mw"]),
                    "soc_pct": float(row["soc_pct"]),
                    "availability": float(row["availability"]),
                }
            )
    return rows


def summarise_intervals(rows: list[dict]) -> dict:
    """Summarise a list of dispatch intervals: prices, SoC, availability."""
    prices = [r["price"] for r in rows]
    socs = [r["soc_pct"] for r in rows]
    return {
        "intervals": len(rows),
        "avg_price_aud_mwh": round(sum(prices) / len(prices), 2),
        "max_price_aud_mwh": max(prices),
        "min_price_aud_mwh": min(prices),
        "total_dispatch_mwh": round(
            sum(r["dispatch_mw"] for r in rows) * INTERVAL_HOURS, 2
        ),
        "avg_soc_pct": round(sum(socs) / len(socs), 1),
        "min_soc_pct": min(socs),
        "max_soc_pct": max(socs),
        "availability_pct": round(
            sum(r["availability"] for r in rows) / len(rows) * 100, 1
        ),
        "intervals_charging": sum(1 for r in rows if r["dispatch_mw"] < 0),
        "intervals_discharging": sum(1 for r in rows if r["dispatch_mw"] > 0),
        "intervals_idle": sum(1 for r in rows if r["dispatch_mw"] == 0),
    }


def compute_revenue(rows: list[dict]) -> dict:
    """Compute revenue per interval and in total.

    Positive revenue = the battery earned money (discharged at a
    positive price, or was paid to charge at a negative price).
    """
    by_interval = [
        {
            "timestamp": r["timestamp"],
            "revenue_aud": round(r["price"] * r["dispatch_mw"] * INTERVAL_HOURS, 2),
        }
        for r in rows
    ]
    best = max(by_interval, key=lambda x: x["revenue_aud"])
    worst = min(by_interval, key=lambda x: x["revenue_aud"])
    return {
        "total_revenue_aud": round(sum(x["revenue_aud"] for x in by_interval), 2),
        "best_interval": best,
        "worst_interval": worst,
        "revenue_by_interval": by_interval,
    }


def check_bid_compliance(bid: dict) -> dict:
    """Check one bid band against AEMO-style bidding rules.

    bid keys: action ("charge" | "discharge" | "hold"), mw (MW, positive),
    duration_min, soc_start_pct, soc_end_pct, ramp_mw_per_min, reason.

    Rules: a rebid reason is mandatory; power and ramp must stay within
    the battery's physical limits; SoC must stay in range; and the SoC
    move must match the energy the bid actually moves.
    """
    violations = []
    action = bid.get("action")
    mw = float(bid.get("mw", 0))
    duration_min = float(bid.get("duration_min", 0))
    soc_start = float(bid.get("soc_start_pct", 0))
    soc_end = float(bid.get("soc_end_pct", 0))
    ramp = float(bid.get("ramp_mw_per_min", 0))

    if not bid.get("reason"):
        violations.append("Missing rebid reason: AEMO requires a reason for every bid change.")
    if action not in ("charge", "discharge", "hold"):
        violations.append(f"Unknown action '{action}': must be charge, discharge or hold.")
    if mw < 0 or mw > BATTERY_MW:
        violations.append(f"Bid {mw} MW is outside the battery rating of 0-{BATTERY_MW} MW.")
    if ramp < 0 or ramp > MAX_RAMP_MW_PER_MIN:
        violations.append(
            f"Ramp {ramp} MW/min exceeds the realistic limit of {MAX_RAMP_MW_PER_MIN} MW/min."
        )
    if not (0 <= soc_end <= MAX_SOC_PCT):
        violations.append(f"End SoC {soc_end}% is outside 0-{MAX_SOC_PCT}%.")
    if action == "discharge" and soc_start < MIN_SOC_PCT:
        violations.append(
            f"Cannot discharge from SoC {soc_start}%: minimum is {MIN_SOC_PCT}%."
        )
    if action == "hold" and mw != 0:
        violations.append("Hold bid must have 0 MW.")
    if action in ("charge", "discharge") and duration_min > 0:
        # Energy moved (MWh) as a share of capacity, in percentage points.
        # Discharge lowers SoC, charge raises it.
        moved_pct = mw * (duration_min / 60) / BATTERY_MWH * 100
        expected_end = soc_start - moved_pct if action == "discharge" else soc_start + moved_pct
        if abs(expected_end - soc_end) > 2.0:
            violations.append(
                f"SoC move is impossible: {action} at {mw} MW for {duration_min} min "
                f"from {soc_start}% ends near {expected_end:.1f}%, not {soc_end}%."
            )
    return {"compliant": not violations, "violations": violations}
