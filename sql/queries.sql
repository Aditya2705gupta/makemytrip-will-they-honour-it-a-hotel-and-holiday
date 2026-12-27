-- Every query starts with "-- name: <query_name>". helpers.py runs them by name.
-- Postgres (Neon). helpers.py sets the search_path to this project's schema, so use bare table names.
-- Honouring failure: check-in denied, room or property not as booked, or an on-trip escalation not resolved
-- before the guest left. Suppliers need 50+ bookings to be ranked (the small-supplier guardrail).

-- name: supplier_scorecard
WITH outcome AS (
  SELECT b.booking_id, b.supplier_id, b.amount_inr, b.payout_hours_before_checkin, i.failure_type, i.resolved_on_trip,
         (i.failure_type IN ('checkin_denied', 'room_mismatch') OR i.resolved_on_trip = 0) AS fail
  FROM bookings b LEFT JOIN incidents i USING (booking_id)
), per_supplier AS (
  SELECT s.supplier_id, s.supplier_type, s.city, s.months_listed,
         COUNT(*) AS bookings,
         COUNT(*) FILTER (WHERE o.fail) AS failures,
         COUNT(*) FILTER (WHERE o.failure_type = 'checkin_denied') AS denials,
         COUNT(*) FILTER (WHERE o.failure_type = 'room_mismatch') AS mismatches,
         COUNT(*) FILTER (WHERE o.resolved_on_trip = 0) AS unresolved,
         ROUND(100 * AVG((o.payout_hours_before_checkin < 0)::int), 1) AS paid_late_pct,
         ROUND(AVG(o.amount_inr)) AS avg_booking_inr
  FROM suppliers s JOIN outcome o USING (supplier_id)
  GROUP BY s.supplier_id, s.supplier_type, s.city, s.months_listed
)
SELECT p.*, ROUND(1000.0 * p.failures / p.bookings, 1) AS per_1000,
       CASE WHEN p.bookings >= 50 THEN RANK() OVER (PARTITION BY p.supplier_type, p.bookings >= 50
                                                   ORDER BY p.failures::numeric / p.bookings DESC) END AS rank_in_type,
       r.risk_per_1000, r.risk_if_paid_late_per_1000
FROM per_supplier p JOIN supplier_risk r USING (supplier_id)
ORDER BY p.failures::numeric / p.bookings DESC, p.supplier_id;

-- name: decile_summary
WITH outcome AS (
  SELECT b.supplier_id, (i.failure_type IN ('checkin_denied', 'room_mismatch') OR i.resolved_on_trip = 0) AS fail
  FROM bookings b LEFT JOIN incidents i USING (booking_id)
), per_supplier AS (
  SELECT supplier_id, COUNT(*) AS bookings, COUNT(*) FILTER (WHERE fail) AS failures
  FROM outcome GROUP BY supplier_id HAVING COUNT(*) >= 50
), ranked AS (
  SELECT *, NTILE(10) OVER (ORDER BY failures::numeric / bookings DESC, supplier_id) AS decile FROM per_supplier
), median AS (
  SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY 1000.0 * failures / bookings) AS median_per_1000 FROM per_supplier
)
SELECT decile, COUNT(*) AS suppliers, SUM(bookings) AS bookings, SUM(failures) AS failures,
       ROUND(1000.0 * SUM(failures) / SUM(bookings), 1) AS per_1000,
       ROUND(100.0 * SUM(failures) / SUM(SUM(failures)) OVER (), 1) AS share_of_failures_pct,
       ROUND(100.0 * SUM(SUM(failures)) OVER (ORDER BY decile) / SUM(SUM(failures)) OVER (), 1) AS cumulative_share_pct,
       ROUND(m.median_per_1000::numeric, 1) AS median_per_1000,
       ROUND((1000.0 * SUM(failures) / SUM(bookings) / m.median_per_1000)::numeric, 1) AS times_median
FROM ranked CROSS JOIN median m
GROUP BY decile, m.median_per_1000
ORDER BY decile;

-- name: failure_heatmap
SELECT s.city, s.supplier_type, COUNT(*) AS bookings,
       COUNT(*) FILTER (WHERE i.failure_type IN ('checkin_denied', 'room_mismatch') OR i.resolved_on_trip = 0) AS failures,
       COUNT(*) FILTER (WHERE i.failure_type = 'checkin_denied') AS denials,
       COUNT(*) FILTER (WHERE i.failure_type = 'room_mismatch') AS mismatches,
       COUNT(*) FILTER (WHERE i.resolved_on_trip = 0) AS unresolved
FROM bookings b
JOIN suppliers s USING (supplier_id)
LEFT JOIN incidents i USING (booking_id)
GROUP BY s.city, s.supplier_type
ORDER BY s.city, s.supplier_type;

-- name: payout_timing
WITH stays AS (
  SELECT b.booking_id, i.failure_type,
         CASE WHEN b.payout_hours_before_checkin < 0 THEN 'Paid after check-in'
              WHEN b.payout_hours_before_checkin < 24 THEN 'Paid 0-24 h before'
              ELSE 'Paid 24 h or more before' END AS payout_timing,
         CASE WHEN b.payout_hours_before_checkin < 0 THEN 3 WHEN b.payout_hours_before_checkin < 24 THEN 2 ELSE 1 END AS sort_order
  FROM bookings b LEFT JOIN incidents i USING (booking_id)
  WHERE b.product = 'hotel'
)
SELECT payout_timing, COUNT(*) AS bookings,
       COUNT(*) FILTER (WHERE failure_type = 'checkin_denied') AS denials,
       ROUND(1000.0 * COUNT(*) FILTER (WHERE failure_type = 'checkin_denied') / COUNT(*), 1) AS denials_per_1000
FROM stays
GROUP BY payout_timing, sort_order
ORDER BY sort_order;

-- name: escalation_ageing
SELECT failure_type, COUNT(*) AS incidents,
       ROUND(100.0 * AVG(resolved_on_trip), 1) AS resolved_on_trip_pct,
       ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY hours_to_resolve) FILTER (WHERE resolved_on_trip = 1))::numeric, 1) AS median_hours_fixed_on_trip,
       ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY hours_to_resolve) FILTER (WHERE resolved_on_trip = 0) / 24)::numeric, 1) AS median_days_to_close_after,
       COUNT(*) FILTER (WHERE resolution = 'partial_refund') AS partial_refunds,
       COUNT(*) FILTER (WHERE resolution = 'no_refund') AS no_refund
FROM incidents
GROUP BY failure_type
ORDER BY incidents DESC;

-- name: monthly_trend
WITH monthly AS (
  SELECT to_char(b.checkin_date::date, 'YYYY-MM') AS month, COUNT(*) AS bookings,
         COUNT(*) FILTER (WHERE i.failure_type IN ('checkin_denied', 'room_mismatch') OR i.resolved_on_trip = 0) AS failures
  FROM bookings b LEFT JOIN incidents i USING (booking_id)
  GROUP BY 1
)
SELECT month, bookings, failures, ROUND(1000.0 * failures / bookings, 1) AS per_1000,
       ROUND(1000.0 * failures / bookings - LAG(1000.0 * failures / bookings) OVER (ORDER BY month), 1) AS change_vs_last_month,
       SUM(failures) OVER (ORDER BY month) AS running_failures
FROM monthly
ORDER BY month;

-- name: cost_of_failure
WITH stays AS (
  SELECT b.booking_id, b.rebooked_90d, COALESCE(i.refund_inr, 0) AS refund_inr, COALESCE(i.relocation_cost_inr, 0) AS relocation_inr,
         CASE WHEN i.booking_id IS NULL THEN 'No incident'
              WHEN i.resolved_on_trip = 1 THEN 'Fixed on the trip'
              ELSE 'Refunded after the trip' END AS outcome
  FROM bookings b LEFT JOIN incidents i USING (booking_id)
), grouped AS (
  SELECT outcome, COUNT(*) AS bookings, ROUND(AVG(refund_inr)) AS avg_refund_inr,
         ROUND(AVG(relocation_inr) FILTER (WHERE relocation_inr > 0)) AS avg_relocation_inr,
         COUNT(*) FILTER (WHERE relocation_inr > 0) AS relocations,
         ROUND(100.0 * AVG(rebooked_90d), 1) AS rebooked_90d_pct, AVG(rebooked_90d) AS rebook_rate
  FROM stays GROUP BY outcome
)
SELECT outcome, bookings, avg_refund_inr, avg_relocation_inr, relocations, rebooked_90d_pct,
       ROUND(bookings * (MAX(rebook_rate) FILTER (WHERE outcome = 'No incident') OVER () - rebook_rate)) AS repeat_bookings_lost
FROM grouped
ORDER BY rebook_rate DESC;

-- name: model_card
SELECT metric, value FROM model_card ORDER BY metric;

-- name: model_coefs
SELECT feature, coef_per_sd, odds_ratio_per_sd FROM model_coefs ORDER BY ABS(coef_per_sd) DESC;
