"""
Synthetic data for Festive Diaspora Inference.

The bank has no reliable "lives abroad" field. Some customers live overseas and
come home for the festive season (November to January). The only evidence is
behavioural: when and where they transact in person, how they bank the rest of
the year, and a few static records (phone number, KYC country).

    customers.parquet   customer_id, phone_flag (Y / P / N), kyc_country
                        (+ segment, lives_abroad: hidden, synthetic only, for evaluation)
    events.parquet      customer_id, txn_date, channel, state, country
                        channel: POS / ATM / AGENT / BRANCH_WDL   (in person in Nigeria)
                                 CARD_ABROAD                      (card used in person abroad)
                                 ONLINE                           (web / e-commerce, location-free)

Window: Feb 2022 to Apr 2026 = four festive seasons (2022/23 .. 2025/26), each
with the Feb-Oct baseline before it and the Feb-Apr after it.

Segments (hidden truth) and the behaviour that makes the problem non-trivial:
  RESIDENT         in Nigeria all year; busier in December (x1.5). Some holiday abroad in summer.
  LOW_ENGAGEMENT   residents who rarely use the card at home but spike over Christmas.
                   They have the same arrive-and-leave shape as a visitor.
  DIASPORA         lives abroad, comes home in most seasons. Card abroad and/or mostly online
                   during the year. Only ~38% have a foreign or UK-without-+44 phone on file.
  DIASPORA_ONEOFF  lives abroad, came home in one season only.
  DIASPORA_HIDDEN  lives abroad and comes home in most seasons, but banks with us only when home:
                   no foreign evidence at all. No behavioural rule can find them; they are kept to show the limit.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

START, END = pd.Timestamp("2022-02-01"), pd.Timestamp("2026-04-30")
DAYS = pd.date_range(START, END, freq="D")
SEASON_STARTS = [pd.Timestamp(f"{y}-11-01") for y in (2022, 2023, 2024, 2025)]

STATES = ["LAGOS", "ABUJA_FCT", "RIVERS", "OYO", "OGUN", "ANAMBRA", "ENUGU", "DELTA", "EDO", "IMO", "KANO", "KADUNA"]
HOME_P = np.array([.34, .12, .08, .07, .07, .06, .05, .05, .04, .04, .04, .04])
VISIT_P = np.array([.68, .07, .03, .03, .04, .04, .03, .02, .02, .02, .01, .01])  # where visitors spend the season
ABROAD = ["GB", "US", "CA", "IE", "DE", "AE"]
ABROAD_P = np.array([.42, .28, .14, .06, .05, .05])
CHANNELS = np.array(["POS", "ATM", "AGENT", "BRANCH_WDL"])
CH_P = np.array([.50, .30, .10, .10])

MIX = {"RESIDENT": .855, "LOW_ENGAGEMENT": .110, "DIASPORA": .016, "DIASPORA_ONEOFF": .011, "DIASPORA_HIDDEN": .008}


def _festive_multiplier():
    """Resident activity by day: busier from mid-November, peak in December."""
    m = np.ones(len(DAYS), dtype=np.float32)
    md = DAYS.month.values
    m[md == 11] = 1.15
    m[md == 12] = 1.6
    m[md == 1] = 1.2
    return m


def generate(n: int = 20000, seed: int = 26):
    rng = np.random.default_rng(seed)
    seg = rng.choice(list(MIX), n, p=list(MIX.values()))
    cid = np.array([f"D{7_000_000 + i}" for i in range(n)])
    abroad = np.isin(seg, ["DIASPORA", "DIASPORA_ONEOFF", "DIASPORA_HIDDEN"])
    home = rng.choice(STATES, n, p=HOME_P)
    visit_state = np.where(rng.random(n) < 0.8, rng.choice(STATES, n, p=VISIT_P), home)
    country = rng.choice(ABROAD, n, p=ABROAD_P)

    # static records
    u = rng.random(n)
    phone = np.where(abroad & (seg != "DIASPORA_HIDDEN"), np.where(u < .30, "Y", np.where(u < .38, "P", "N")),
                     np.where(u < .006, "Y", np.where(u < .009, "P", "N")))
    kyc = np.where(abroad & (seg != "DIASPORA_HIDDEN") & (rng.random(n) < .15), country,
                   np.where(rng.random(n) < .003, rng.choice(ABROAD, n), "NG"))

    fest = _festive_multiplier()
    D = len(DAYS)
    day_ix = np.arange(D)
    frames = []

    # ---------------- residents and low-engagement customers (in Nigeria all year)
    for s, base_mean, fest_boost in [("RESIDENT", .16, None), ("LOW_ENGAGEMENT", .012, 7.0)]:
        idx = np.where(seg == s)[0]
        for chunk in np.array_split(idx, max(1, len(idx) // 1500)):
            k = len(chunk)
            p = rng.gamma(2.0, base_mean / 2.0, k).astype(np.float32)[:, None]
            if fest_boost is None:
                prob = p * fest[None, :]
            else:  # quiet all year, then a Christmas spike that falls away in February
                boost = np.where(np.isin(DAYS.month.values, [12]), fest_boost,
                                 np.where(np.isin(DAYS.month.values, [11, 1]), fest_boost / 2.5, 1.0)).astype(np.float32)
                prob = p * boost[None, :]
            present = rng.random((k, D), dtype=np.float32) < np.clip(prob, 0, .95)
            r, c = np.nonzero(present)
            st = np.where(rng.random(len(r)) < .9, home[chunk][r], rng.choice(STATES, len(r)))
            frames.append(pd.DataFrame({"customer_id": cid[chunk][r], "txn_date": DAYS[c],
                                        "channel": rng.choice(CHANNELS, len(r), p=CH_P), "state": st, "country": "NG"}))
            # online banking: residents use it moderately; a few low-engagement customers live online
            online_rate = np.where(rng.random(k) < (.03 if s == "LOW_ENGAGEMENT" else .0), .12,
                                   (0.6 * p[:, 0] if s == "RESIDENT" else .006)).astype(np.float32)[:, None]
            on = rng.random((k, D), dtype=np.float32) < online_rate
            r, c = np.nonzero(on)
            frames.append(pd.DataFrame({"customer_id": cid[chunk][r], "txn_date": DAYS[c], "channel": "ONLINE",
                                        "state": None, "country": None}))
        # a few residents holiday abroad in summer: card abroad, but no arrive-and-leave shape at home
        if s == "RESIDENT":
            hol = idx[rng.random(len(idx)) < .04]
            for i in hol:
                y = rng.choice([2022, 2023, 2024, 2025])
                d0 = pd.Timestamp(f"{y}-07-01") + pd.to_timedelta(int(rng.integers(0, 50)), unit="D")
                dd = pd.date_range(d0, periods=int(rng.integers(5, 15)))
                frames.append(pd.DataFrame({"customer_id": cid[i], "txn_date": dd, "channel": "CARD_ABROAD",
                                            "state": None, "country": country[i]}))

    # ---------------- people who live abroad
    idx = np.where(abroad)[0]
    rows = []
    for i in idx:
        s = seg[i]
        usual_arrival = rng.normal(35, 18)          # days after 1 Nov; mean around 6 Dec
        usual_stay = rng.uniform(9, 30)
        if s in ("DIASPORA", "DIASPORA_HIDDEN"):
            seasons = np.where(rng.random(4) < .62)[0]
            if len(seasons) < 2:
                seasons = rng.choice(4, 2, replace=False)
        else:
            seasons = rng.choice(4, 1)
        in_person_home = np.zeros(D, bool)
        for sidx in seasons:
            a = int(np.clip(usual_arrival + rng.normal(0, 7), -6, 78))
            stay = int(np.clip(usual_stay + rng.normal(0, 4), 3, 45))
            start = SEASON_STARTS[sidx] + pd.to_timedelta(a, unit="D")
            dd = pd.date_range(start, periods=stay)
            on = dd[rng.random(stay) < .7]
            if len(on) == 0:
                on = dd[:1]
            in_person_home[np.searchsorted(DAYS, on)] = True
        r = np.nonzero(in_person_home)[0]
        st = np.where(rng.random(len(r)) < .88, visit_state[i], rng.choice(STATES, len(r)))
        rows.append(pd.DataFrame({"customer_id": cid[i], "txn_date": DAYS[r], "channel": rng.choice(CHANNELS, len(r), p=CH_P),
                                  "state": st, "country": "NG"}))
        if s == "DIASPORA_HIDDEN":
            continue
        # the rest of the year: card abroad and/or online, never in person at home
        away = ~in_person_home
        uses_card_abroad = rng.random() < .55
        uses_online = (rng.random() < .8) or not uses_card_abroad
        if uses_card_abroad:
            r = np.nonzero(away & (rng.random(D) < .05))[0]
            rows.append(pd.DataFrame({"customer_id": cid[i], "txn_date": DAYS[r], "channel": "CARD_ABROAD",
                                      "state": None, "country": country[i]}))
        if uses_online:
            r = np.nonzero(rng.random(D) < .09)[0]
            rows.append(pd.DataFrame({"customer_id": cid[i], "txn_date": DAYS[r], "channel": "ONLINE",
                                      "state": None, "country": None}))
    frames += rows

    events = (pd.concat(frames, ignore_index=True)
              .drop_duplicates(["customer_id", "txn_date", "channel"])
              .sort_values(["customer_id", "txn_date", "channel"]).reset_index(drop=True))
    events["txn_date"] = events.txn_date.dt.date
    customers = pd.DataFrame({"customer_id": cid, "phone_flag": phone, "kyc_country": kyc,
                              "segment": seg, "lives_abroad": abroad})
    return customers, events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=26)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "raw")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    c, e = generate(a.customers, a.seed)
    c.to_parquet(a.out / "customers.parquet", index=False)
    e.to_parquet(a.out / "events.parquet", index=False)
    print(f"customers {len(c):,} | event rows {len(e):,}")
    print(c.segment.value_counts().to_string())


if __name__ == "__main__":
    main()
