"""Tests for the pure tool functions in tools.py. No LLM calls here."""

import os

import pytest

from tools import (
    check_bid_compliance,
    compute_revenue,
    load_dispatch_data,
    summarise_intervals,
)

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "sample_dispatch.csv")


@pytest.fixture(scope="module")
def rows():
    return load_dispatch_data(DATA)


def test_load_dispatch_data_returns_24_intervals(rows):
    assert len(rows) == 24
    first = rows[0]
    assert first["timestamp"] == "2026-12-22 10:00"
    assert first["price"] == pytest.approx(118.40)
    assert first["dispatch_mw"] == pytest.approx(40)
    assert first["soc_pct"] == pytest.approx(55.0)
    assert first["availability"] == pytest.approx(1)


def test_summarise_intervals(rows):
    s = summarise_intervals(rows)
    assert s["intervals"] == 24
    assert s["avg_price_aud_mwh"] == pytest.approx(127.77)
    assert s["max_price_aud_mwh"] == pytest.approx(348.90)
    assert s["min_price_aud_mwh"] == pytest.approx(24.15)
    assert s["total_dispatch_mwh"] == pytest.approx(29.17)
    assert s["avg_soc_pct"] == pytest.approx(54.7)
    assert s["min_soc_pct"] == pytest.approx(40.4)
    assert s["max_soc_pct"] == pytest.approx(65.0)
    assert s["availability_pct"] == pytest.approx(95.8)
    assert s["intervals_charging"] == 8
    assert s["intervals_discharging"] == 13
    assert s["intervals_idle"] == 3


def test_compute_revenue(rows):
    r = compute_revenue(rows)
    assert r["total_revenue_aud"] == pytest.approx(12326.03)
    assert r["best_interval"]["timestamp"] == "2026-12-22 11:35"
    assert r["best_interval"]["revenue_aud"] == pytest.approx(2907.50)
    assert r["worst_interval"]["timestamp"] == "2026-12-22 10:35"
    assert r["worst_interval"]["revenue_aud"] == pytest.approx(-196.25)
    assert len(r["revenue_by_interval"]) == 24


def _good_bid(**overrides):
    bid = {
        "action": "discharge",
        "mw": 80,
        "duration_min": 30,
        "soc_start_pct": 60,
        "soc_end_pct": 40,  # 80 MW x 0.5 h = 40 MWh = 20% of 200 MWh
        "ramp_mw_per_min": 5,
        "reason": "Price spike above $300/MWh",
    }
    bid.update(overrides)
    return bid


def test_check_bid_compliance_accepts_good_bid():
    result = check_bid_compliance(_good_bid())
    assert result["compliant"] is True
    assert result["violations"] == []


def test_check_bid_compliance_requires_reason():
    result = check_bid_compliance(_good_bid(reason=""))
    assert result["compliant"] is False
    assert any("reason" in v.lower() for v in result["violations"])


def test_check_bid_compliance_rejects_excess_ramp():
    result = check_bid_compliance(_good_bid(ramp_mw_per_min=25))
    assert result["compliant"] is False
    assert any("ramp" in v.lower() for v in result["violations"])


def test_check_bid_compliance_rejects_overrated_power():
    result = check_bid_compliance(_good_bid(mw=150))
    assert result["compliant"] is False
    assert any("100" in v for v in result["violations"])


def test_check_bid_compliance_rejects_impossible_soc_move():
    # 80 MW for 30 min moves SoC by 20 points, not 2.
    result = check_bid_compliance(_good_bid(soc_end_pct=58))
    assert result["compliant"] is False
    assert any("impossible" in v.lower() for v in result["violations"])


def test_check_bid_compliance_rejects_discharge_below_minimum_soc():
    result = check_bid_compliance(_good_bid(soc_start_pct=5, soc_end_pct=0))
    assert result["compliant"] is False
    assert any("minimum" in v.lower() for v in result["violations"])


def test_check_bid_compliance_rejects_hold_with_power():
    result = check_bid_compliance(
        _good_bid(action="hold", mw=20, soc_start_pct=50, soc_end_pct=50)
    )
    assert result["compliant"] is False
    assert any("hold" in v.lower() for v in result["violations"])
