-- Phase 5: a 0-100 diaspora score that ranks customers within a group.
-- The classification decides the group; the score says how much evidence we hold.
CREATE OR REPLACE TABLE diaspora_score AS
SELECT *,
       CASE WHEN score >= 70 THEN 'HIGH' WHEN score >= 45 THEN 'MEDIUM' ELSE 'LOW' END AS confidence
FROM (
    SELECT p.*,
           LEAST(100,
               CASE phone_flag WHEN 'Y' THEN 15 WHEN 'P' THEN 8 ELSE 0 END   -- 1 foreign phone (P = UK number saved without +44)
             + CASE WHEN kyc_country <> 'NG' THEN 10 ELSE 0 END              -- 2 foreign KYC
             + CASE WHEN card_abroad_ever = 1 THEN 15 ELSE 0 END             -- 3 card used in person abroad during a baseline
             + LEAST(30, 10 * diaspora_visits)                               -- 4 diaspora visits (core signal)
             + LEAST(15, 5 * seasonal_visits)                                -- 5 seasonal visits (weaker)
             + CASE WHEN usual_state_seasons >= 2 THEN 10 ELSE 0 END         -- 6 same festive state 2+ seasons
             + CASE WHEN max_festive_channels >= 2 THEN 5 ELSE 0 END         -- 7 POS/ATM/branch: stronger proof of presence
           ) AS score
    FROM customer_profile p
)
ORDER BY score DESC, customer_id;
