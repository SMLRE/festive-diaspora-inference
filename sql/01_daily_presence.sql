-- Phase 1: one row per customer per day of activity.
-- In person in Nigeria = POS, ATM, agent or branch withdrawal. Card used in person abroad and
-- online activity are kept separately: they are evidence of *where else* the customer lives.
CREATE OR REPLACE TABLE daily_presence AS
SELECT customer_id,
       txn_date,
       MAX(CASE WHEN channel IN ('POS', 'ATM', 'AGENT', 'BRANCH_WDL') THEN 1 ELSE 0 END) AS in_person_ng,
       MAX(CASE WHEN channel = 'CARD_ABROAD' THEN 1 ELSE 0 END)                       AS card_abroad,
       MAX(CASE WHEN channel = 'ONLINE' THEN 1 ELSE 0 END)                            AS online,
       MAX(CASE WHEN channel = 'POS' THEN 1 ELSE 0 END)        AS used_pos,
       MAX(CASE WHEN channel = 'ATM' THEN 1 ELSE 0 END)        AS used_atm,
       MAX(CASE WHEN channel = 'BRANCH_WDL' THEN 1 ELSE 0 END) AS used_branch,
       -- state of the day's in-person activity (most frequent; ties broken alphabetically)
       MODE(state ORDER BY state) FILTER (WHERE state IS NOT NULL) AS state
FROM events
GROUP BY customer_id, txn_date;
