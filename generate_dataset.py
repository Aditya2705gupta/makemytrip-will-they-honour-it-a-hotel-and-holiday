"""Synthetic hotel, homestay and holiday-package bookings with check-in and on-trip failures. Fixed seed.

Shaped to the dated cases in RESEARCH.md rows 4 and 5 (Trustpilot, Oct-Dec 2026): a hotel refusing a prepaid
room because the payment "had not been transferred", a paid homestay swapped for another plus Rs500 demanded,
dirty rooms, below-promised package hotels, vehicle and driver failures, partial refunds instead of a fix.
Those are dated examples, not rates: every rate below is an assumption, labelled as one.
"""
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
DATA = Path(__file__).parent / "data"
START, DAYS = date(2026, 7, 1), 168  # check-ins 1 Jul to 15 Dec 2026

CITIES = {  # destination: booking weight (assumption)
    "Goa": 14, "Jaipur": 10, "Manali": 9, "Coorg": 7, "Munnar": 7, "Kochi": 8,
    "Nagpur": 6, "Delhi": 14, "Mumbai": 13, "Bengaluru": 12,
}
TYPES = {"hotel": 0.65, "homestay": 0.20, "holiday_vendor": 0.15}
PREFIX = {"hotel": "HTL", "homestay": "HMS", "holiday_vendor": "VND"}

# Base chance per booking of each failure (assumption), before the supplier's own quality multiplier.
BASE = {
    "hotel": {"checkin_denied": 0.0030, "room_mismatch": 0.006, "hygiene": 0.010, "upsell_demand": 0.002},
    "homestay": {"checkin_denied": 0.0040, "room_mismatch": 0.014, "hygiene": 0.012, "upsell_demand": 0.004},
    "holiday_vendor": {"vendor_no_show": 0.016, "room_mismatch": 0.012, "hygiene": 0.008, "upsell_demand": 0.008},
}
FIX_ON_TRIP = {"checkin_denied": 0.45, "room_mismatch": 0.50, "hygiene": 0.55, "vendor_no_show": 0.60, "upsell_demand": 0.70}
LATE_PAYOUT_DENIAL_X = 6  # a property not yet paid at check-in is far likelier to refuse the room (assumption)


def _write(out: Path, name: str, header: list[str], rows: list[list]) -> Path:
    path = out / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path


def generate(bookings: int = 30000, suppliers: int = 400, seed: int = SEED,
             late_payout: bool = True, failures: bool = True, out: Path = DATA) -> Path:
    """Writes suppliers.csv, bookings.csv and incidents.csv into `out`. The keyword arguments exist for the
    three test scenarios in PLAN.md (no failures, every property paid on time)."""
    rng = random.Random(seed)
    out.mkdir(exist_ok=True)

    sup = []
    for i in range(1, suppliers + 1):
        t = rng.choices(list(TYPES), weights=list(TYPES.values()))[0]
        months = rng.choice([2, 4, 5, 8, 12, 18, 24, 36, 48, 60])
        q = math.exp(rng.gauss(0, 0.55))           # most suppliers near average
        if rng.random() < 0.08:
            q *= 4                                   # a few chronic offenders
        if months < 6:
            q *= 1.5                                 # new listings fail more (assumption)
        late = min(0.9, rng.betavariate(1.2, 12) * (3 if rng.random() < 0.12 else 1)) if late_payout else 0.0
        pop = rng.paretovariate(1.3)                 # long tail: many small properties, a few big ones
        sup.append({"id": f"{PREFIX[t]}-{i:04d}", "type": t, "city": rng.choices(list(CITIES), weights=list(CITIES.values()))[0],
                    "months": months, "q": q, "late": late, "pop": pop})
    _write(out, "suppliers", ["supplier_id", "supplier_type", "city", "months_listed"],
           [[s["id"], s["type"], s["city"], s["months"]] for s in sup])

    brows, irows = [], []
    weights = [s["pop"] for s in sup]
    for b in range(1, bookings + 1):
        s = rng.choices(sup, weights=weights)[0]
        day = int(DAYS * (rng.random() ** 0.8))     # more check-ins in the Oct-Dec season
        checkin = START + timedelta(days=day)
        holiday = s["type"] == "holiday_vendor"
        nights = rng.randint(3, 6) if holiday else rng.choice([1, 1, 2, 2, 3, 4])
        per_night = {"hotel": (2500, 9000), "homestay": (1800, 5000), "holiday_vendor": (5000, 14000)}[s["type"]]
        amount = round(nights * rng.uniform(*per_night), -1)
        late = rng.random() < s["late"]
        payout = -rng.randint(1, 30) if late else rng.randint(2, 96)
        bid = f"B{b:06d}"

        failed = None
        for ftype, p in BASE[s["type"]].items():
            p *= s["q"] * (LATE_PAYOUT_DENIAL_X if (late and ftype == "checkin_denied") else 1)
            if failures and rng.random() < p:
                failed = ftype
                break
        rebook = 0.28
        if failed:
            fixed = rng.random() < FIX_ON_TRIP[failed] * (0.7 if s["q"] > 2 else 1)
            relocation = refund = 0
            if fixed:
                resolution = {"checkin_denied": "relocated", "room_mismatch": "relocated", "hygiene": "room_changed",
                              "vendor_no_show": "replacement_sent", "upsell_demand": "charge_waived"}[failed]
                hours = round(math.exp(rng.gauss(1.0, 0.6)), 1)
                if resolution == "relocated":
                    relocation = round(amount * rng.uniform(0.2, 0.6), -1)  # MakeMyTrip pays the difference (assumption)
                rebook = 0.20
            else:
                resolution = rng.choices(["partial_refund", "full_refund", "no_refund"], weights=[60, 25, 15])[0]
                hours = round(24 * nights + 24 * rng.uniform(3, 40), 1)    # closed after the trip, by refund
                refund = {"partial_refund": round(amount * rng.uniform(0.15, 0.4), -1), "full_refund": amount, "no_refund": 0}[resolution]
                rebook = 0.09
            irows.append([f"I{len(irows) + 1:05d}", bid, failed, int(fixed), resolution, hours, refund, relocation])
        brows.append([bid, s["id"], "holiday" if holiday else "hotel", checkin.isoformat(), nights, amount, payout,
                      int(rng.random() < rebook)])

    _write(out, "bookings", ["booking_id", "supplier_id", "product", "checkin_date", "nights", "amount_inr",
                        "payout_hours_before_checkin", "rebooked_90d"], brows)
    _write(out, "incidents", ["incident_id", "booking_id", "failure_type", "resolved_on_trip", "resolution",
                         "hours_to_resolve", "refund_inr", "relocation_cost_inr"], irows)
    return out / "bookings.csv"


if __name__ == "__main__":
    print(f"wrote {generate()}")
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from model.risk import run
    print(run())
