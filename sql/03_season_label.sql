-- Phase 3a: one label per customer per festive season.
--   DIASPORA_VISIT  arrive-and-leave shape + evidence of living abroad
--   SEASONAL_VISIT  same shape, no foreign evidence
--   RESIDENT        in Nigeria all through the year
--   SINGLE_DAY      one festive day only: too little to judge
CREATE OR REPLACE TABLE season_label AS
WITH x AS (
    SELECT sp.*, c.phone_flag, c.kyc_country,
           -- shape: at least 2 days in town, >= 3x the usual monthly rate (or no baseline at all),
           -- and activity falls away after January (after-rate <= 1/3 of festive rate)
           (festive_days >= 2
            AND (baseline_days = 0 OR seasonality_ratio >= 3)
            AND after_days / 3.0 <= (festive_days / 3.0) / 3.0)                        AS visit_shape,
           -- evidence of living abroad during the baseline
           (baseline_abroad_days >= 1
            OR (baseline_online_days >= 10 AND baseline_online_share >= 0.8)
            OR ((phone_flag IN ('Y', 'P') OR kyc_country <> 'NG') AND baseline_days <= 2)) AS foreign_evidence
    FROM season_profile sp
    JOIN customers c USING (customer_id)
)
SELECT customer_id, season, festive_days, baseline_days, after_days, seasonality_ratio,
       first_festive_day, last_festive_day, festive_start, festive_channels, festive_state,
       baseline_abroad_days, visit_shape, foreign_evidence,
       CASE WHEN festive_days = 1                    THEN 'SINGLE_DAY'
            WHEN visit_shape AND foreign_evidence    THEN 'DIASPORA_VISIT'
            WHEN visit_shape                         THEN 'SEASONAL_VISIT'
            ELSE 'RESIDENT' END AS season_label
FROM x;
