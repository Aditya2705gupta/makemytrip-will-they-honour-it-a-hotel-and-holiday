# Tableau dashboard spec: supplier honouring scorecard

Aditya publishes this on Tableau Public from the extracts in `data/`. Until then the README shows
`report/chart_deciles.png`.

## Data source
- `data/bookings.csv` (one row per booking) left join `data/incidents.csv` on `booking_id`.
- Join `data/suppliers.csv` and `data/supplier_risk.csv` on `supplier_id`.
- Calculated fields:
  - `Failure` = `IF [failure_type] = "checkin_denied" OR [failure_type] = "room_mismatch" OR [resolved_on_trip] = 0 THEN 1 ELSE 0 END`
  - `Bookings` = `COUNTD([booking_id])`
  - `Failures per 1,000` = `1000 * SUM([Failure]) / [Bookings]`
  - `Paid after check-in` = `IF [payout_hours_before_checkin] < 0 THEN 1 ELSE 0 END`
  - `Ranked` (on supplier) = `{FIXED [supplier_id] : COUNTD([booking_id])} >= [Min bookings]`, parameter `Min bookings` = 50

## Sheets
1. **Headline**: text tile. `Failures per 1,000` for the worst decile vs `MEDIAN` of the supplier-level rate, ranked suppliers only.
2. **Supplier heatmap**: rows `city`, columns `failure_type` (denied, not as booked, unresolved), colour `Failures per 1,000` (single red ramp), filter `supplier_type`.
3. **Review queue**: table, rows `supplier_id`, `supplier_type`, `city`; columns bookings, `Failures per 1,000` (bar), denials, mismatches, unresolved, `% Paid after check-in`, `risk_per_1000`. Filter `Ranked` = true, top N by `Failures per 1,000` where N = 10% of ranked suppliers.
4. **Payout timing**: bar, rows payout bucket (after check-in, 0-24 h before, 24 h+ before), columns check-in denials per 1,000, hotel product only.
5. **Monthly trend**: line, columns `MONTH(checkin_date)`, rows `Failures per 1,000`.

## Dashboard layout
- Top: the headline tile (worst decile vs median, and the ×).
- Left column: filters `supplier_type`, parameter `Min bookings`.
- Middle: the review queue. Right: the heatmap. Bottom: payout timing and the monthly trend side by side.

## Click steps
1. Connect to Text file, pick `bookings.csv`; add `incidents.csv` (left join on booking_id), `suppliers.csv` and `supplier_risk.csv` (inner join on supplier_id).
2. Create the parameter `Min bookings` (integer, 50) and the calculated fields above.
3. Build the five sheets as listed; set the heatmap colour to a single red sequential palette.
4. New dashboard, 1200 × 800, place the sheets as in the layout, add the filters as "Apply to all worksheets using this data source".
5. Check the headline tile shows 122.3 vs 26.0 (4.7×) at `Min bookings` = 50, the same as `decile_summary` in `sql/queries.sql`.
6. Publish to Tableau Public and paste the link below.

## Published link
Not yet published.
