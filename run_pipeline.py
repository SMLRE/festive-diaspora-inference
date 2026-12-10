"""
End-to-end Festive Diaspora Inference.

    1. Generate synthetic data (if missing)
    2. Run SQL phases 0-5: calendar -> daily presence -> season profile -> season label
       -> customer roll-up -> 0-100 diaspora score
    3. Two funnels: visits in a typical season, and customers across four seasons
    4. Typical arrival weeks for the target group
    5. Synthetic-only check against the hidden truth (impossible in production, possible here)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.fdi import arrival_weeks, connect, customer_funnel, evaluate_vs_truth, run_phases, season_funnel

ROOT = Path(__file__).parent
REPORTS, FIG = ROOT / "reports", ROOT / "reports" / "figures"
ACCENT, BLUE, GREY = "#E8A54B", "#5B8DEF", "#8A8A8A"
plt.rcParams.update({"figure.dpi": 120, "axes.spines.top": False, "axes.spines.right": False})


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    if not (ROOT / "data/raw/events.parquet").exists():
        subprocess.run([sys.executable, str(ROOT / "data/generate_synthetic.py")], check=True)
    con = connect()
    df = run_phases(con)

    sf = season_funnel(con)
    cf = customer_funnel(con)
    arr = arrival_weeks(df)
    ev = evaluate_vs_truth(con, df)
    typical = sf[["in_nigeria_in_person", "visitors", "diaspora_visits"]].mean().round(0).astype(int).to_dict()
    print(sf.to_string(index=False))
    print("typical season:", typical)
    print("customers:", cf)
    print("vs truth:", ev)

    # ---- figures
    fig, ax = plt.subplots(figsize=(7, 3.6))
    steps = ["Repeat visitors\n(2+ seasons)", "Regular diaspora\nvisitors", "…usually in Lagos"]
    vals = [cf["repeat_visitors"], cf["regular_diaspora"], cf["regular_diaspora_lagos"]]
    ax.barh(steps[::-1], vals[::-1], color=[ACCENT, BLUE, GREY])
    for i, v in enumerate(vals[::-1]):
        ax.text(v, i, f"  {v:,}", va="center")
    ax.set_title(f"Across four seasons: {cf['profiled']:,} customers visited at least once")
    fig.tight_layout(); fig.savefig(FIG / "customer_funnel.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.4))
    ax.bar(arr.week_start, arr.customers, color=ACCENT)
    ax.set_ylabel("regular diaspora visitors"); ax.set_title("Typical arrival week (week starting)")
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    fig.tight_layout(); fig.savefig(FIG / "arrival_weeks.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 3.6))
    labels = ["Foreign phone / KYC\nrecords only", "Behavioural model"]
    rec = [ev["static_records_recall"] * 100, ev["behavioural_recall"] * 100]
    ax.bar(labels, rec, color=[GREY, ACCENT])
    for i, v in enumerate(rec):
        ax.text(i, v + 1.5, f"{v:.0f}%", ha="center")
    ax.set_ylim(0, 105); ax.set_ylabel("% of true regular diaspora found")
    ax.set_title("Who lives abroad and keeps coming home (synthetic truth)")
    fig.tight_layout(); fig.savefig(FIG / "behaviour_vs_records.png"); plt.close(fig)

    df.to_csv(REPORTS / "diaspora_scores.csv", index=False)
    metrics = {
        "season_funnel": sf.to_dict(orient="records"),
        "typical_season": typical,
        "customer_funnel": cf,
        "customer_types": df.customer_type.value_counts().to_dict(),
        "confidence_mix": df.confidence.value_counts().to_dict(),
        "top_score": int(df.score.max()),
        "arrival_weeks_regular_diaspora": arr.to_dict(orient="records"),
        "share_regular_diaspora_no_foreign_phone": round(cf["regular_diaspora_no_foreign_phone"] / max(cf["regular_diaspora"], 1), 4),
        "synthetic_vs_truth": ev,
    }
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str))
    return metrics


if __name__ == "__main__":
    main()
