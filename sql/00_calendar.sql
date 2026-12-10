-- Phase 0: season calendar.
-- Each festive season (1 Nov - 31 Jan) has a 9-month baseline before it (Feb - Oct)
-- and a 3-month "after" window (Feb - Apr) used to confirm the customer left again.
CREATE OR REPLACE TABLE seasons AS
SELECT season,
       CAST(make_date(y, 2, 1)     AS DATE) AS baseline_start,
       CAST(make_date(y, 10, 31)   AS DATE) AS baseline_end,
       CAST(make_date(y, 11, 1)    AS DATE) AS festive_start,
       CAST(make_date(y + 1, 1, 31) AS DATE) AS festive_end,
       CAST(make_date(y + 1, 2, 1) AS DATE) AS after_start,
       CAST(make_date(y + 1, 4, 30) AS DATE) AS after_end
FROM (SELECT y, CAST(y AS VARCHAR) || '/' || RIGHT(CAST(y + 1 AS VARCHAR), 2) AS season
      FROM range(2022, 2026) t(y));
