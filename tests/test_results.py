"""Regression checks: run after `python run_pipeline.py`. Fails CI if results drift outside expected ranges."""
import json
from pathlib import Path

M = json.loads((Path(__file__).resolve().parents[1] / "reports" / "metrics.json").read_text())


def test_customer_funnel_reconciles():
    c = M["customer_funnel"]
    assert c["profiled"] == c["repeat_visitors"] + c["visited_once"]
    assert c["repeat_visitors"] == c["regular_diaspora"] + c["regular_festive"]
    assert c["regular_diaspora_lagos"] <= c["regular_diaspora"]


def test_behaviour_beats_records():
    e = M["synthetic_vs_truth"]
    assert e["behavioural_precision"] > 0.75
    assert e["behavioural_recall"] > e["static_records_recall"] + 0.2


def test_finds_people_records_miss():
    # in production, 152 of 246 regular diaspora visitors (62%) had no foreign phone on file
    assert M["share_regular_diaspora_no_foreign_phone"] > 0.4


def test_residents_rarely_flagged():
    assert M["synthetic_vs_truth"]["residents_flagged_regular_diaspora"] <= 10


def test_stable_across_seasons():
    d = [s["diaspora_visits"] for s in M["season_funnel"]]
    assert max(d) / min(d) < 1.35
