# Catch the hotels and holiday vendors that won't honour a prepaid booking, before the family arrives

An independent project on **MakeMyTrip**, built with public information by Aditya Gupta, B.Tech, NSUT.
It is not affiliated with or endorsed by MakeMyTrip.

**Live prototype:** https://makemytrip-will-they-honour-it-a-ho.vercel.app  ·  **Report:** [report/report.pdf](report/report.pdf)

> Synthetic data, generated to match public facts. Findings are illustrative, not the company's real numbers.

## Problem

A family prepays a hotel, a homestay or a holiday package on MakeMyTrip. At the door, the supplier does not honour it,
and support offers a partial refund after the trip instead of a fix. Dated reviews from late 2026
(via RESEARCH.md):

- 3 Dec 2026: a hotel refused the room; staff said the website had not transferred the payment.
  ([uk.trustpilot.com](https://uk.trustpilot.com/review/www.makemytrip.com))
- 2 Dec 2026: a paid property was changed to another homestay, plus Rs500 demanded. 10 Dec 2026: a dirty room with
  cockroaches, next-day refund denied as non-refundable. ([uk.trustpilot.com](https://uk.trustpilot.com/review/www.makemytrip.com))
- 11 to 15 Nov 2026 South India package: an unlivable Coorg property, no real on-trip support, a Rs4,500 partial
  refund not to the original card. ([ie.trustpilot.com](https://ie.trustpilot.com/review/www.makemytrip.com))
- 29 Nov to 1 Dec 2026 package: rooms below 3 stars, a vehicle fuel failure, an upgrade upsell
  ([nz.trustpilot.com](https://nz.trustpilot.com/review/www.makemytrip.com)); 28 Oct 2026 Kerala package: driver and
  tour-manager coordination failure ([ca.trustpilot.com](https://ca.trustpilot.com/review/www.makemytrip.com?page=5)).

MakeMyTrip's AI hotel recommendations, loyalty and new package supply (Jul to Sep 2026,
[retailintel.in](https://www.retailintel.in/brand/makemytrip)) work on discovery. I found no release on check-in
honouring, payout-to-property visibility or on-trip escalation.

## The customer

A parent with two children lands at 9 pm, reaches a hotel they paid for two weeks ago, and hears "the payment has not
reached us". Their journey:

1. Book and prepay. The page says "Confirmed", often "Non-refundable".
2. Travel. Nothing on the booking page changes; nobody checks the property.
3. Arrive at night. Refused, swapped to another property, or asked to pay more. This is where it hurts: tired
   children, no other booking, no leverage.
4. Call support. The offer is a partial refund, decided after the trip, about 23 days later in this sample.
5. Do they book again? In the sample, 8.6% of families refunded after a failure rebook within 90 days, against 28.0%
   with no incident.

The fix in the prototype moves the check to the evening before: pay the property early, reconfirm the room, hold a
backup, and move the family before they leave home.

## Product thinking

- **Why this first:** failures cluster by supplier, so a ranked list turns scattered complaints into a short weekly
  queue. The worst 10% of ranked suppliers (13 in the sample) cause 13.8% of all failures from 3.5% of bookings.
- **Success metric:** honouring failures per 1,000 bookings at queued suppliers, and the share of failures fixed on
  the trip rather than refunded after.
- **Guardrail:** relocation cost per booking, and a minimum of 50 bookings before a supplier is ranked. The score flags
  review; it never delists on its own, and the supplier gets to respond.
- **Smallest version worth shipping:** the review queue plus one action per supplier (pay before check-in, reconfirm and
  hold a backup, or escalation review). No model needed for version one: the model barely beats the supplier's own record.
- **Trade-off:** removing suppliers in thin destinations like Coorg or Munnar can raise prices and cut choice. I chose
  review and relocation cover over removal, and accept the relocation cost (₹5,676 per relocated booking in the sample).
- **Next test:** shadow mode for four weeks, then an A/B split of queued suppliers by payout timing.

## Business questions

- Which suppliers fail families most often, per 1,000 bookings, once small suppliers are set aside?
- How concentrated are failures: what share comes from the worst decile?
- Does paying the property late explain check-in denials?
- How many failures are fixed on the trip, and what do the rest cost in refunds and repeat bookings?
- Can a simple model predict the next failing booking better than the supplier's record alone?

## Findings

1. **4.7× the median.** The worst decile of suppliers has 122.3 honouring failures per 1,000 bookings; the median
   supplier has 26.0 (130 suppliers with 50+ bookings).

   ![Failures per 1,000 bookings by supplier decile](report/chart_deciles.png)
2. **Concentrated.** The worst decile is 3.5% of bookings and 18.8% of ranked suppliers' failures; the worst three
   deciles cause 59.0%.
3. **Late payout, more denials.** Stays paid after check-in: 35.6 denials per 1,000. Paid a day or more before: 5.1.
   (The size of this effect is an assumption in the synthetic data, taken from the 3 Dec review.)
4. **Mostly not fixed on the trip.** 35.0% of check-in denials and 45.3% of mismatches are fixed on the trip. Refunded
   cases average ₹7,313 and rebook at 8.6%; relocated or fixed cases rebook at 19.5%. In total 187 repeat bookings are
   lost against the no-incident rate.
5. **Model: small gain.** On 9,775 unseen Nov and Dec check-ins, AUC 0.686 for the logistic model against 0.672 for the
   past rate alone; paying after check-in multiplies failure odds by 2.6.
6. **The guardrail has a cost.** 270 of 400 suppliers have fewer than 50 bookings. They hold 25% of bookings and 27% of
   failures, so they need their own watch list.

## Recommendations

1. **Weekly review queue, worst 10% of ranked suppliers.** Owner: hotels and holidays supplier quality. Impact in the
   sample: 13.8% of failures sit with 13 suppliers. Test: four weeks in shadow mode, then compare queued suppliers with
   similar unqueued ones.
2. **Pay queued properties at least 24 hours before check-in.** Owner: payments. Impact: denials at those suppliers move
   toward 5.1 per 1,000. Test: A/B by payout timing within the queue; ship if denials fall and refunds don't rise.
3. **Evening-before reconfirmation with a held backup.** Owner: on-trip CX. Impact: more failures fixed before travel;
   about ₹7.4 lakh to relocate every family the worst decile failed in this sample. Test: share fixed on the trip,
   with relocation cost per booking as the guardrail.

## SQL queries

| Query | Purpose | Rows |
|---|---|---|
| `supplier_scorecard` | One row per supplier: failures per 1,000, denials, mismatches, unresolved, payout timing, RANK within type, model risk | 400 |
| `decile_summary` | NTILE deciles of ranked suppliers, share and running share of failures, × the median | 10 |
| `failure_heatmap` | City by supplier type: bookings, denials, mismatches, unresolved | 30 |
| `payout_timing` | Check-in denials per 1,000 by when the property was paid | 3 |
| `escalation_ageing` | Per failure type: share fixed on the trip, median hours to fix, median days to close after | 5 |
| `monthly_trend` | Failures per 1,000 by month, LAG change and running total | 6 |
| `cost_of_failure` | Refund, relocation and 90-day rebooking by outcome, repeat bookings lost | 3 |
| `model_card` | Test-set AUC and top-10% capture, baseline vs model, plus the headline | 12 |
| `model_coefs` | Logistic regression coefficients and odds ratios | 6 |

## Walkthrough

1. **Customer view, with the scorecard:** the stay is hotel HTL-0245 in Manali, on the review list (96.0 failures per 1,000 bookings, 6 check-in denials). Tap
   "See tonight's check": the property was paid early but didn't confirm, so a backup room is held. Tap
   "Move to the held room".
2. **Today:** tap "Today", then "Arrive at the property" and "Call support". The family is refused and offered a
   partial refund after the trip.
3. Pick "Holiday package, driver no-show" for the same pattern on a package vendor.
4. **Team view:** flip the switch. Change "Send to review" to "Worst 20%" and drag the minimum-bookings slider; the
   queue, the metrics and the heatmap recompute. "Check the numbers" links each number to its SQL lines and CSVs.

## Tested with

`tests/test_project.py`, 11 tests, all passing on Neon:

1. **A tiny supplier** (12 bookings, 3 denials, 250 per 1,000) is not ranked at the 50-booking minimum, and is ranked
   once the minimum drops to 10.
2. **No failures at all** (3,000 bookings): the queue is empty and the headline ratio is empty, not a division error.
3. **Every property paid before check-in:** check-in denials fall from 220 to 72.

Also: the SQL headline (`decile_summary`) matches the Python headline to 0.05, and every query returns rows on Neon.

## How I used AI and how I checked it

Claude wrote the generator, SQL, model, prototype and this text from my plan and RESEARCH.md. I checked by hand that
the SQL decile and the Python headline agree (a test now enforces it), that NTILE's group sizes match the prototype's
`ceil(n × share)` so the page and the report show the same 13 suppliers, and that each review quote matches
RESEARCH.md. One correction: the first model used the raw past failure rate as a feature and predicted a 704 per 1,000
risk for a 40-booking hotel. I switched it to the log of a smoothed rate, which keeps every risk under 205 per 1,000 and
slightly improved the AUC.

## Decisions

- **Synthetic data:** Trustpilot and the App Store feed are disallowed by robots.txt and ConsumerAffairs refused
  requests on 27 Dec 2026, so no live reviews. The prototype says "Data last updated: not live" instead of a fetch date.
- **No phone walk-through was used.** project.json says "phone", but there is no `research/teardown.md` or screens in
  this folder; the journey comes from the RESEARCH.md reviews, and the customer mock is a desktop web page, not app
  screens.
- **Web page, not a phone frame:** the problem is the booking page the family checks the evening before, which is
  just as often on a laptop. A phone frame wasn't necessary.
- **Font: Lato**, as I understand makemytrip.com uses it; I couldn't open the site's CSS in this build to confirm.
- **Accent:** MakeMyTrip's blue, darkened to #0a6fd6 so white button text passes AA contrast.
- **No AI complaint classifier:** the idea lists it as an optional variant. Without real complaint text it would only
  classify text I wrote myself, so I left it as the next step.
- **Minimum 50 bookings** for ranking, and smoothing with 50 average bookings in the model: a round number that keeps
  130 suppliers ranked.
- **Each customer story picks the worst supplier of its type** (hotel, homestay, vendor) from that type's worst 10%,
  since no holiday vendor is in the overall worst decile.

## Limitations

- Synthetic data: real numbers will differ. The reviews show these failures happen, not how often, so every rate
  (including the payout effect) is my assumption.
- At most one failure per booking, and no customer IDs: repeat behaviour is a simple 90-day flag.
- The 50-booking minimum leaves 270 small suppliers unranked; the model's watch list covers them only roughly.
- No complaint text, so failure types are given in the data, not classified.
- No phone walk-through: the journey comes from public reviews, not from using the app.

## Reproduce

Needs a Postgres connection string in `.env` as `DATABASE_URL` (a free Neon database works).

```bash
pip install -r requirements.txt
python generate_dataset.py      # writes data/*.csv (fixed seed) and runs model/risk.py
python helpers.py               # loads the CSVs into Postgres and runs every query in sql/queries.sql
python -m pytest -q
```

`python model/chart.py` redraws the two charts in `report/`.
