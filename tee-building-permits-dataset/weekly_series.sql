-- Copyright 2026 INSIGHTSAI A.E.
-- Licensed under the Apache License, Version 2.0. See the LICENSE file.
--
-- Weekly building-permit series by region, in the long format that DeepTSF reads.
-- Microsoft SQL Server. Read-only.
--
-- Source table: one row per decision, with issue_date, decision_type, postal_code.
-- OA    = building permits
-- EEDMK = small-scale building works approvals
-- Region = first two digits of the postal code.

DECLARE @first_monday  date = '2019-01-07';
DECLARE @last_monday   date = '2026-10-12';
DECLARE @min_decisions int  = 2000;   -- a region gets its own series from this number of decisions

;WITH weeks AS (
    SELECT @first_monday AS week_start
    UNION ALL
    SELECT DATEADD(day, 7, week_start) FROM weeks WHERE week_start < @last_monday
),
src AS (
    SELECT CASE WHEN decision_type LIKE N'Οικοδομική Άδεια%'
                  OR decision_type LIKE N'Οικοδομική άδεια%'
                THEN 'OA' ELSE 'EEDMK' END AS kind,
           CASE WHEN postal_code LIKE '[1-8][0-9]%' THEN LEFT(postal_code, 2) END AS region,
           DATEADD(day, -(DATEDIFF(day, '19000101', issue_date) % 7), CAST(issue_date AS date)) AS week_start
    FROM dbo.TEEProjects
    WHERE issue_date >= @first_monday
      AND issue_date <  DATEADD(day, 7, @last_monday)
      AND ( decision_type LIKE N'Οικοδομική Άδεια%'
         OR decision_type LIKE N'Οικοδομική άδεια%'
         OR decision_type LIKE N'Έγκριση Εργασιών Δόμησης Μικρής Κλίμακας%' )
),
large_regions AS (
    SELECT kind, region
    FROM src
    WHERE region IS NOT NULL
    GROUP BY kind, region
    HAVING COUNT(*) >= @min_decisions
),
labelled AS (   -- small regions and decisions without a valid postal code go to REST
    SELECT s.kind + '_' + ISNULL(l.region, 'REST') AS series_id, s.week_start
    FROM src s
    LEFT JOIN large_regions l ON l.kind = s.kind AND l.region = s.region
),
series AS (
    SELECT DISTINCT series_id FROM labelled
),
counts AS (
    SELECT series_id, week_start, COUNT(*) AS decisions
    FROM labelled
    GROUP BY series_id, week_start
)
SELECT ROW_NUMBER() OVER (ORDER BY s.series_id, w.week_start) - 1 AS [Index],
       CONVERT(char(10), w.week_start, 23)                        AS [Datetime],
       s.series_id                                                AS [ID],
       s.series_id                                                AS [Timeseries ID],
       ISNULL(c.decisions, 0)                                     AS [Value]
FROM series s
CROSS JOIN weeks w
LEFT JOIN counts c ON c.series_id = s.series_id AND c.week_start = w.week_start
ORDER BY [Index]
OPTION (MAXRECURSION 1000);
