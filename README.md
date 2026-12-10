# Festive Diaspora Inference

[![CI](https://github.com/SMLRE/festive-diaspora-inference/actions/workflows/ci.yml/badge.svg)](https://github.com/SMLRE/festive-diaspora-inference/actions/workflows/ci.yml)

Finds retail customers who **live abroad and come home for the festive season** (November to January). It also shows where they spend it and when they usually arrive and leave. The bank holds no reliable "lives abroad" field, so the model infers it from **behaviour** across four festive seasons.

> **About the data.** This is a public re-implementation of an analysis I built and presented to the retail leadership of a Nigerian commercial bank. Customer data is **not** in this repo. The code runs on synthetic transactions with the same structure. The "In production" section reports the real findings. Results after it come from the synthetic data.

![Customer funnel](reports/figures/customer_funnel.png)

## In production: real findings (Nov 2026)

Oracle SQL over Feb 2022 – Apr 2026, covering the festive seasons 2022/23 to 2025/26.

**A typical festive season** (average of the four)

| | Customers | Share of the step above |
|---|---|---|
| Individual customers in the base | **7.49M** | |
| In Nigeria in person over the festive season | **1.06M** | 14% |
| Arrive-and-leave visitors | **31,882** | 3% |
| …with evidence of living abroad | **~640** | 2% (between 607 and 685 every season) |

**Across four seasons: who keeps coming back**

| | Customers |
|---|---|
| Visited in at least one season (profiled) | **118,779** |
| Came back in 2 or more seasons | **8,062** |
| …regular diaspora visitors (evidence of living abroad) | **246** |
| …of whom usually spend the season in **Lagos** | **168** |
| Regular festive visitors (same pattern, no foreign evidence) | **7,816** (5,352 in Lagos) |
| One-off diaspora visitors | **2,063** |

* **152 of the 246 (62%) have no foreign phone number on file.** Their behaviour found them, not their records.
* **136 of the 246 usually arrive from 26 November onwards.** Arrivals run from late October to mid-January, so the findings landed while the season's window was still open.
* Delivered as a 16-slide deck to the Head of Retail, with three worked customer examples: one found through a foreign phone, one through card use abroad, and one through behaviour alone.

**Honest limits I reported with it:** no customer reached HIGH confidence (the top score was 65); city labels on POS terminals were unreliable, so the model works at state level; and a foreign country code that turned out to be a misparsed Nigerian merchant had to be handled.

## Approach

The model works in two layers. First, each customer's festive season gets **one label**. Then the four seasons roll up into **one customer type**.

| Phase | What it does | Where |
|---|---|---|
| 0 | Season calendar: festive window Nov–Jan, a 9-month baseline before it (Feb–Oct), and a 3-month after-window (Feb–Apr) | `sql/00_calendar.sql` |
| 1 | One row per customer per day: in person in Nigeria (POS, ATM, agent, branch withdrawal), card used abroad, online | `sql/01_daily_presence.sql` |
| 2 | Season profile: festive, baseline and after days, seasonality ratio, festive state, arrival and departure | `sql/02_season_profile.sql` |
| 3a | Season label (below) | `sql/03_season_label.sql` |
| 3b–4 | Roll-up to customer type, usual state, Lagos-regular flag, typical arrival and departure | `sql/04_customer_rollup.sql` |
| 5 | 0–100 diaspora score with HIGH / MEDIUM / LOW | `sql/05_score.sql` |

**Season label**

| Label | Rule |
|---|---|
| Diaspora visit | At least 2 days in town, **3× the usual monthly rate** (or no activity at home at all), activity falls away after January, **and** evidence of living abroad |
| Seasonal visit | The same arrive-and-leave shape with no foreign evidence |
| Resident | Active in Nigeria through the year |
| Single day | One festive day: too little to judge |

*Seasonality ratio* = (festive days ÷ 3) ÷ (baseline days ÷ 9). A ratio of 3 means the customer is in town at least three times as often per month over the festive season. Ordinary December shopping can push a resident's activity up by half or even double it, but not triple it **and** then disappear.

*Evidence of living abroad:* card used in person abroad during the year, mostly online banking, or a foreign phone or KYC country together with almost no in-person activity at home.

**Customer type (across four seasons)**

| Type | Rule |
|---|---|
| Regular diaspora visitor | 2+ diaspora visits, or 2+ visits plus any foreign evidence |
| Regular festive visitor | 2+ visits, no foreign evidence |
| One-off diaspora visitor | One diaspora visit |
| One-off festive visitor | One seasonal visit |

**Diaspora score (0–100).** The classification decides the group; the score ranks customers inside it by how much evidence we hold. Foreign phone 15 (8 for a UK number saved without +44) · foreign KYC 10 · card used in person abroad 15 · 10 per diaspora visit (max 30) · 5 per seasonal visit (max 15) · same festive state in 2+ seasons 10 · two or more of POS, ATM and branch in a season 5. HIGH ≥ 70, MEDIUM 45–69, LOW < 45.

## Results on the synthetic reproduction

The synthetic population (20k customers) deliberately over-samples people who live abroad so there is enough to study. Its absolute ratios are **not** calibrated to production. It does include the cases that make the problem hard:

* **Low-engagement residents** who barely use their card at home but spike at Christmas. They have exactly the arrive-and-leave shape of a visitor.
* **Residents who holiday abroad** in summer, so their card is used abroad but they never "arrive".
* **Diaspora customers with no foreign evidence at all**, who only bank with us when they are home.

Because the synthetic data has a hidden truth, the method can be checked directly:

| | Foreign phone / KYC records only | Behavioural model |
|---|---|---|
| Share of true regular diaspora found | 33% | **67%** |
| Precision | 90% | 84% |

* The model finds **every** regular diaspora customer who leaves *any* foreign trace. The 33% it misses have no trace at all; they land in **regular festive visitors**, which is why that group is the retail team's second pool.
* **63%** of the regular diaspora visitors it finds have no foreign phone, close to the 62% seen in production.
* Only **1** resident was wrongly typed as regular diaspora. Most false positives are low-engagement customers who live online all year.

![Behaviour vs records](reports/figures/behaviour_vs_records.png)
![Arrival weeks](reports/figures/arrival_weeks.png)

*Accuracy on synthetic data is optimistic by construction. The point is the direction of the comparison, not the absolute level.*

## Run it

```bash
pip install -r requirements.txt
python run_pipeline.py     # ~7M synthetic transactions, about 30 seconds
pytest -q tests            # funnel reconciles, behaviour beats records, stable across seasons
```

## Repo layout

```
data/generate_synthetic.py     20k customers, daily transactions Feb 2022 – Apr 2026, hidden truth
sql/00..05_*.sql               the six phases (DuckDB here; Oracle SQL in production)
src/fdi.py                     runs the phases; season & customer funnels; arrival weeks; synthetic-only evaluation
run_pipeline.py
notebooks/walkthrough.ipynb
tests/test_results.py
```

Related: [customer-residence-inference](https://github.com/SMLRE/customer-residence-inference) infers where customers live *inside* Nigeria from the same kind of footprint.

## Author

**Oluwasemilore Sadare**, Data Scientist · [LinkedIn](https://www.linkedin.com/in/oluwasemilore-sadare) · [GitHub](https://github.com/SMLRE)
