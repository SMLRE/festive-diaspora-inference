-- Phase 3b + 4: roll the four seasons up to one row per customer who visited at least once.
CREATE OR REPLACE TABLE customer_profile AS
WITH v AS (
    SELECT * FROM season_label WHERE season_label IN ('DIASPORA_VISIT', 'SEASONAL_VISIT')
),
state_counts AS (
    SELECT customer_id, festive_state, COUNT(*) AS n
    FROM v GROUP BY customer_id, festive_state
),
usual AS (
    SELECT customer_id, festive_state AS usual_state, n AS usual_state_seasons
    FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY n DESC, festive_state) AS rk FROM state_counts)
    WHERE rk = 1
),
agg AS (
    SELECT customer_id,
           COUNT(*)                                                   AS visit_seasons,
           SUM(CASE WHEN season_label = 'DIASPORA_VISIT' THEN 1 ELSE 0 END) AS diaspora_visits,
           SUM(CASE WHEN season_label = 'SEASONAL_VISIT' THEN 1 ELSE 0 END) AS seasonal_visits,
           SUM(CASE WHEN festive_state = 'LAGOS' THEN 1 ELSE 0 END)   AS lagos_seasons,
           MAX(CASE WHEN baseline_abroad_days > 0 THEN 1 ELSE 0 END)  AS card_abroad_ever,
           MAX(CASE WHEN foreign_evidence THEN 1 ELSE 0 END)          AS foreign_evidence_ever,
           MAX(festive_channels)                                      AS max_festive_channels,
           -- typical arrival / departure as days after 1 November (median over visit seasons)
           MEDIAN(date_diff('day', festive_start, first_festive_day)) AS arrival_offset,
           MEDIAN(date_diff('day', festive_start, last_festive_day))  AS departure_offset
    FROM v GROUP BY customer_id
)
SELECT a.*, u.usual_state, u.usual_state_seasons, c.phone_flag, c.kyc_country,
       (a.lagos_seasons >= 2) AS lagos_regular,
       CASE WHEN a.diaspora_visits >= 2
              OR (a.visit_seasons >= 2 AND (a.foreign_evidence_ever = 1 OR c.phone_flag IN ('Y', 'P') OR c.kyc_country <> 'NG'))
                                         THEN 'REGULAR_DIASPORA_VISITOR'
            WHEN a.visit_seasons >= 2     THEN 'REGULAR_FESTIVE_VISITOR'
            WHEN a.diaspora_visits = 1    THEN 'ONE_OFF_DIASPORA_VISITOR'
            ELSE 'ONE_OFF_FESTIVE_VISITOR' END AS customer_type
FROM agg a
JOIN usual u USING (customer_id)
JOIN customers c USING (customer_id);
