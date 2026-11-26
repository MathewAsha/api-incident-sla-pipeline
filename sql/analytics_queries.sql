-- Analytical SQL queries for the Incident & SLA Analytics Pipeline
-- Compatible with SQLite 3.25+ and PostgreSQL (using standard CTEs, JOINs, and Window Functions).

-- name: sla_summary_by_severity
-- 1. JOIN + Aggregation: Compare actual incident volume and SLA breaches against each policy tier.
SELECT
    p.severity,
    p.description AS policy_description,
    p.sla_target_hours,
    COUNT(i.incident_id) AS total_incidents,
    COALESCE(SUM(i.sla_breached), 0) AS breached_count,
    ROUND(
        100.0 * COALESCE(SUM(i.sla_breached), 0) / NULLIF(COUNT(i.incident_id), 0),
        1
    ) AS breach_rate_pct,
    ROUND(AVG(i.resolution_hours), 2) AS avg_resolution_hours
FROM sla_policies AS p
LEFT JOIN incidents AS i
    ON p.severity = i.severity
GROUP BY p.severity, p.description, p.sla_target_hours
ORDER BY p.sla_target_hours ASC;

-- name: breached_incidents_detail
-- 2. CTE + JOIN: Calculate how many hours each breached ticket exceeded its SLA target.
WITH incident_sla AS (
    SELECT
        i.incident_id,
        i.title,
        i.state,
        i.severity,
        p.description AS policy_description,
        i.resolution_hours,
        p.sla_target_hours,
        ROUND(i.resolution_hours - p.sla_target_hours, 2) AS hours_over_sla,
        i.sla_breached,
        i.reporter
    FROM incidents AS i
    INNER JOIN sla_policies AS p
        ON i.severity = p.severity
)
SELECT
    incident_id,
    severity,
    state,
    resolution_hours,
    sla_target_hours,
    hours_over_sla,
    reporter,
    title
FROM incident_sla
WHERE sla_breached = 1
ORDER BY hours_over_sla DESC;

-- name: ranked_incidents_by_severity
-- 3. Window Functions: Rank incidents from slowest to fastest within each severity tier
--    and show the tier's average resolution time beside each row.
SELECT
    incident_id,
    severity,
    state,
    resolution_hours,
    ROUND(AVG(resolution_hours) OVER (PARTITION BY severity), 2) AS severity_avg_hours,
    ROW_NUMBER() OVER (
        PARTITION BY severity
        ORDER BY resolution_hours DESC, incident_id ASC
    ) AS slowest_rank_in_tier,
    sla_breached,
    title
FROM incidents
WHERE resolution_hours IS NOT NULL
ORDER BY severity ASC, slowest_rank_in_tier ASC;

-- name: reporter_workload
-- 4. Aggregation + Window Function: Rank reporters by ticket volume and breach count.
SELECT
    reporter,
    COUNT(*) AS total_tickets,
    SUM(sla_breached) AS breached_tickets,
    ROUND(AVG(resolution_hours), 2) AS avg_resolution_hours,
    DENSE_RANK() OVER (ORDER BY COUNT(*) DESC) AS volume_rank
FROM incidents
GROUP BY reporter
ORDER BY volume_rank ASC, total_tickets DESC, reporter ASC;
