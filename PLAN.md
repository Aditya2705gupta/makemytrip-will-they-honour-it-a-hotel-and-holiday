# Plan: Will they honour it

## Who uses it
The hotels and holidays supplier-quality lead at MakeMyTrip, with the on-trip escalation team and payments
(payout to property). They meet once a week and decide which properties and holiday vendors go to review.
Master project for the Travel and experiences cluster: any OTA or package seller that resells a supplier's promise.

## The one question
Which hotels, homestays and holiday vendors fail to honour prepaid bookings, and which ones should be reviewed
(payout released early, stay reconfirmed, backup room held) before the next family arrives?

## Evidence (RESEARCH.md rows 4 and 5)
- 3 Dec 2026: hotel refused the room, staff said the payment had not been transferred.
- 10 Dec 2026: dirty room with cockroaches, next-day refund denied as non-refundable.
- 2 Dec 2026: paid homestay swapped for another one, plus Rs500 demanded.
- 29 Nov-1 Dec, 11-15 Nov, 28 Oct 2026 packages: below-promised rooms, vehicle failure, unlivable property,
  driver and tour-manager failure, Rs4,500 partial refund instead of a fix.
These are dated cases, not a rate. Every rate in the sample is my assumption.

## Data model (synthetic, fixed seed, `generate_dataset.py`)
- `suppliers.csv`: supplier_id, supplier_type (hotel, homestay, holiday_vendor), city, months_listed.
- `bookings.csv`: booking_id, supplier_id, product (hotel, holiday), checkin_date, nights, amount_inr,
  payout_hours_before_checkin (negative = the property was paid after the guest arrived), rebooked_90d.
- `incidents.csv`: incident_id, booking_id, failure_type (checkin_denied, room_mismatch, hygiene,
  vendor_no_show, upsell_demand), resolved_on_trip, resolution, hours_to_resolve, refund_inr, relocation_cost_inr.
- `supplier_risk.csv`, `model_card.csv`, `model_coefs.csv`: written by `model/risk.py`.

Honouring failure = check-in denied, or room/property not as booked, or any on-trip escalation not resolved
before the guest left.

## Analysis
- SQL (`sql/queries.sql`): supplier scorecard with NTILE deciles and RANK, worst decile vs median, city by
  failure-type heatmap, payout timing vs denial, escalation ageing, monthly trend with LAG and running total,
  cost per failure and repeat booking after a failure, model card.
- Python (`model/risk.py`): logistic regression for "will this supplier's next booking fail", time split
  (history Jul-Sep, train Oct, test Nov-Dec). Baseline: the supplier's own past failure rate. Model adds payout
  timing, supplier type, booking volume and tenure. AUC and "failures caught in the riskiest 10% of bookings",
  coefficients shown as odds ratios.
- Guardrail: suppliers need 50+ bookings to be ranked; the score flags review, it never delists.

## Prototype screen
- Customer view: a makemytrip.com "My trips" booking page in a browser frame. Three stays from the flag queue
  (prepaid hotel, homestay, holiday package). Today: arrive, refused, support offers a partial refund. With the
  scorecard: reconfirmed the evening before, backup held, family moved before they travel.
- Team view: flag queue with filters (supplier type, minimum bookings, worst 5/10/20%), headline metrics,
  city heatmap, payout timing, model card, "Check the numbers".

## Three test scenarios (differ from the main data)
1. A tiny supplier (12 bookings, 3 denials) is never flagged under the 50-booking minimum.
2. No failures at all: the queue is empty and nothing divides by zero.
3. Every property paid before check-in: check-in denials drop well below the main sample's rate.

## Headline number
Honouring failures per 1,000 bookings, worst decile of suppliers vs the median supplier (suppliers with 50+
bookings), from the `decile_summary` query.
