"""Run the Festive Diaspora Inference SQL phases and produce the funnels the retail team uses."""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, SQL = ROOT / "data" / "raw", ROOT / "sql"
PHASES = ["00_calendar.sql", "01_daily_presence.sql", "02_season_profile.sql",
          "03_season_label.sql", "04_customer_rollup.sql", "05_score.sql"]
TYPES = ["REGULAR_DIASPORA_VISITOR", "REGULAR_FESTIVE_VISITOR", "ONE_OFF_DIASPORA_VISITOR", "ONE_OFF_FESTIVE_VISITOR"]


def connect():
    con = duckdb.connect()
    con.execute("SET threads TO 4")
    # segment / lives_abroad exist ONLY in the synthetic data, for evaluation. The SQL never reads them.
    con.execute(f"CREATE VIEW customers AS SELECT customer_id, phone_flag, kyc_country "
                f"FROM read_parquet('{RAW / 'customers.parquet'}')")
    con.execute(f"CREATE VIEW truth AS SELECT customer_id, segment, lives_abroad "
                f"FROM read_parquet('{RAW / 'customers.parquet'}')")
    con.execute(f"CREATE VIEW events AS SELECT * FROM read_parquet('{RAW / 'events.parquet'}')")
    return con


def run_phases(con) -> pd.DataFrame:
    for f in PHASES:
        con.execute((SQL / f).read_text())
    return con.execute("SELECT * FROM diaspora_score ORDER BY score DESC, customer_id").df()


def season_funnel(con) -> pd.DataFrame:
    """Visits view: within one season every visitor makes exactly one visit."""
    return con.execute("""
        SELECT (SELECT COUNT(*) FROM customers)                                        AS customers,
               season,
               COUNT(*)                                                                AS in_nigeria_in_person,
               SUM(CASE WHEN season_label IN ('DIASPORA_VISIT','SEASONAL_VISIT') THEN 1 ELSE 0 END) AS visitors,
               SUM(CASE WHEN season_label = 'DIASPORA_VISIT' THEN 1 ELSE 0 END)        AS diaspora_visits
        FROM season_label GROUP BY season ORDER BY season
    """).df()


def customer_funnel(con) -> dict:
    """Customers view: across four seasons, who keeps coming back."""
    r = con.execute("""
        SELECT COUNT(*) AS profiled,
               SUM(CASE WHEN visit_seasons >= 2 THEN 1 ELSE 0 END) AS repeat_visitors,
               SUM(CASE WHEN customer_type = 'REGULAR_DIASPORA_VISITOR' THEN 1 ELSE 0 END) AS regular_diaspora,
               SUM(CASE WHEN customer_type = 'REGULAR_DIASPORA_VISITOR' AND lagos_regular THEN 1 ELSE 0 END) AS regular_diaspora_lagos,
               SUM(CASE WHEN customer_type = 'REGULAR_FESTIVE_VISITOR' THEN 1 ELSE 0 END) AS regular_festive,
               SUM(CASE WHEN customer_type = 'REGULAR_FESTIVE_VISITOR' AND lagos_regular THEN 1 ELSE 0 END) AS regular_festive_lagos,
               SUM(CASE WHEN customer_type = 'ONE_OFF_DIASPORA_VISITOR' THEN 1 ELSE 0 END) AS one_off_diaspora,
               SUM(CASE WHEN visit_seasons = 1 THEN 1 ELSE 0 END) AS visited_once,
               SUM(CASE WHEN customer_type = 'REGULAR_DIASPORA_VISITOR' AND phone_flag = 'N' THEN 1 ELSE 0 END) AS regular_diaspora_no_foreign_phone
        FROM diaspora_score
    """).df().iloc[0]
    return {k: int(v) for k, v in r.items()} | {"customers": int(con.execute("SELECT COUNT(*) FROM customers").fetchone()[0])}


def arrival_weeks(df: pd.DataFrame, customer_type: str = "REGULAR_DIASPORA_VISITOR") -> pd.DataFrame:
    """Typical arrival date of a group, bucketed by week (offset 0 = 1 November)."""
    d = df[df.customer_type == customer_type].copy()
    start = pd.Timestamp("2025-11-01")
    d["week_start"] = [(start + pd.Timedelta(days=int(o) - int(o) % 7)).strftime("%d %b") for o in d.arrival_offset]
    d["wk"] = d.arrival_offset.astype(int) // 7
    return d.groupby(["wk", "week_start"]).size().rename("customers").reset_index().drop(columns="wk")


def evaluate_vs_truth(con, df: pd.DataFrame) -> dict:
    """Synthetic-only: how well does the behavioural rule recover people who really live abroad and
    came home in 2+ seasons, compared with a static 'foreign phone or KYC' rule?"""
    t = con.execute("SELECT * FROM truth").df()
    d = t.merge(df[["customer_id", "customer_type", "visit_seasons", "score"]], on="customer_id", how="left")
    c = con.execute("SELECT customer_id, phone_flag, kyc_country FROM customers").df()
    d = d.merge(c, on="customer_id")
    target = d.lives_abroad & (d.visit_seasons >= 2)                     # regular diaspora visitors, truly
    found = d.customer_type == "REGULAR_DIASPORA_VISITOR"
    static = d.phone_flag.isin(["Y", "P"]) | (d.kyc_country != "NG")      # what the records alone would say
    static_target = static & (d.visit_seasons >= 2)
    hidden = target & (d.segment == "DIASPORA_HIDDEN")
    return {
        "true_regular_diaspora": int(target.sum()),
        "behavioural_precision": round(float((found & target).sum() / max(found.sum(), 1)), 3),
        "behavioural_recall": round(float((found & target).sum() / max(target.sum(), 1)), 3),
        "static_records_recall": round(float((static_target & target).sum() / max(target.sum(), 1)), 3),
        "static_records_precision": round(float((static_target & target).sum() / max(static_target.sum(), 1)), 3),
        "recall_excluding_no_evidence": round(float((found & target & ~hidden).sum() / max((target & ~hidden).sum(), 1)), 3),
        "no_evidence_share_of_target": round(float(hidden.sum() / max(target.sum(), 1)), 3),
        "residents_flagged_regular_diaspora": int((found & (d.segment == "RESIDENT")).sum()),
        "low_engagement_flagged_regular_diaspora": int((found & (d.segment == "LOW_ENGAGEMENT")).sum()),
    }
