-- Phase 2: one row per customer per season, for customers in Nigeria in person at least once
-- during that festive season.
CREATE OR REPLACE TABLE season_profile AS
WITH d AS (
    SELECT p.*, s.season,
           CASE WHEN p.txn_date BETWEEN s.baseline_start AND s.baseline_end THEN 'BASE'
                WHEN p.txn_date BETWEEN s.festive_start  AND s.festive_end  THEN 'FEST'
                WHEN p.txn_date BETWEEN s.after_start    AND s.after_end    THEN 'AFTER' END AS win,
           s.festive_start
    FROM daily_presence p
    JOIN seasons s ON p.txn_date BETWEEN s.baseline_start AND s.after_end
),
agg AS (
    SELECT customer_id, season,
           SUM(CASE WHEN win = 'FEST'  THEN in_person_ng ELSE 0 END) AS festive_days,
           SUM(CASE WHEN win = 'BASE'  THEN in_person_ng ELSE 0 END) AS baseline_days,
           SUM(CASE WHEN win = 'AFTER' THEN in_person_ng ELSE 0 END) AS after_days,
           SUM(CASE WHEN win = 'BASE'  THEN card_abroad  ELSE 0 END) AS baseline_abroad_days,
           SUM(CASE WHEN win = 'BASE'  THEN online       ELSE 0 END) AS baseline_online_days,
           MIN(CASE WHEN win = 'FEST' AND in_person_ng = 1 THEN txn_date END) AS first_festive_day,
           MAX(CASE WHEN win = 'FEST' AND in_person_ng = 1 THEN txn_date END) AS last_festive_day,
           MAX(festive_start) AS festive_start,
           MAX(CASE WHEN win = 'FEST' THEN used_pos    ELSE 0 END)
         + MAX(CASE WHEN win = 'FEST' THEN used_atm    ELSE 0 END)
         + MAX(CASE WHEN win = 'FEST' THEN used_branch ELSE 0 END) AS festive_channels,
           MODE(state ORDER BY state) FILTER (WHERE win = 'FEST' AND in_person_ng = 1) AS festive_state
    FROM d
    GROUP BY customer_id, season
)
SELECT a.*,
       -- seasonality ratio: festive days per month (3 months) / baseline days per month (9 months)
       CASE WHEN baseline_days = 0 THEN NULL
            ELSE ROUND((festive_days / 3.0) / (baseline_days / 9.0), 2) END AS seasonality_ratio,
       CASE WHEN baseline_days + baseline_online_days = 0 THEN 0
            ELSE baseline_online_days * 1.0 / (baseline_days + baseline_online_days) END AS baseline_online_share
FROM agg a
WHERE festive_days > 0;
