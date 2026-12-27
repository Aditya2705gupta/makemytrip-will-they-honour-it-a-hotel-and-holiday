"""Supplier honouring scorecard helpers and the next-booking failure-risk model.

An honouring failure is a check-in denial, a room or property not as booked, or any on-trip escalation not
resolved before the guest left (same rule as sql/queries.sql).

Model: logistic regression, time split. Supplier history = check-ins Jul-Sep 2026; train = Oct check-ins;
test = 1 Nov-15 Dec check-ins. Baseline = the supplier's own smoothed past failure rate.
Writes data/model_card.csv, data/model_coefs.csv and data/supplier_risk.csv.
Run: .venv/bin/python model/risk.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

DATA = Path(__file__).resolve().parent.parent / "data"
MIN_BOOKINGS = 50
PSEUDO = 50  # smoothing: a supplier's rate starts from the average as if it had 50 average bookings
FEATURES = ["log_past_rate", "log_past_bookings", "paid_after_checkin", "homestay", "holiday_vendor", "new_listing"]


def bookings(data: Path = DATA) -> pd.DataFrame:
    b = pd.read_csv(data / "bookings.csv", parse_dates=["checkin_date"])
    i = pd.read_csv(data / "incidents.csv")
    s = pd.read_csv(data / "suppliers.csv")
    i["fail"] = i.failure_type.isin(["checkin_denied", "room_mismatch"]) | (i.resolved_on_trip == 0)
    b = b.merge(i[["booking_id", "fail"]], on="booking_id", how="left").merge(s, on="supplier_id")
    b["fail"] = b["fail"].fillna(False).astype(int)
    return b


def supplier_rates(b: pd.DataFrame) -> pd.DataFrame:
    r = b.groupby(["supplier_id", "supplier_type"], as_index=False).agg(bookings=("booking_id", "size"), failures=("fail", "sum"))
    r["per_1000"] = 1000 * r.failures / r.bookings
    return r


def flag_queue(rates: pd.DataFrame, min_bookings: int = MIN_BOOKINGS, share: float = 0.10) -> pd.DataFrame:
    """The worst `share` of suppliers with at least `min_bookings` (ties broken by supplier_id, as in SQL).
    Small suppliers are never ranked: the guardrail."""
    ranked = rates[rates.bookings >= min_bookings].sort_values(["per_1000", "supplier_id"], ascending=[False, True])
    if ranked.empty or ranked.failures.sum() == 0:
        return ranked.iloc[0:0]
    return ranked.head(int(np.ceil(len(ranked) * share)))


def headline(b: pd.DataFrame, min_bookings: int = MIN_BOOKINGS) -> dict:
    """Worst-decile pooled failures per 1,000 bookings vs the median supplier's rate."""
    r = supplier_rates(b)
    ranked = r[r.bookings >= min_bookings]
    worst = flag_queue(r, min_bookings)
    median = float(ranked.per_1000.median()) if len(ranked) else 0.0
    worst_rate = float(1000 * worst.failures.sum() / worst.bookings.sum()) if len(worst) else 0.0
    return {"suppliers": len(ranked), "worst_decile_per_1000": worst_rate, "median_per_1000": median,
            "ratio": worst_rate / median if median else None}


def _features(hist: pd.DataFrame, target: pd.DataFrame, prior: float) -> pd.DataFrame:
    h = hist.groupby("supplier_id").agg(past_bookings=("booking_id", "size"), past_fails=("fail", "sum"))
    x = target.join(h, on="supplier_id")
    x[["past_bookings", "past_fails"]] = x[["past_bookings", "past_fails"]].fillna(0)
    x["past_rate_per_1000"] = 1000 * (x.past_fails + PSEUDO * prior) / (x.past_bookings + PSEUDO)
    x["log_past_rate"] = np.log(x.past_rate_per_1000)  # odds grow with the rate, without runaway extrapolation
    x["log_past_bookings"] = np.log1p(x.past_bookings)
    x["paid_after_checkin"] = (x.payout_hours_before_checkin < 0).astype(int)
    x["homestay"] = (x.supplier_type == "homestay").astype(int)
    x["holiday_vendor"] = (x.supplier_type == "holiday_vendor").astype(int)
    x["new_listing"] = (x.months_listed < 6).astype(int)
    return x


def _capture(y: np.ndarray, score: np.ndarray, top: float = 0.10) -> float:
    """Share of all failures that fall in the riskiest `top` share of bookings."""
    n = int(np.ceil(len(y) * top))
    return float(y[np.argsort(-score, kind="stable")[:n]].sum() / max(y.sum(), 1))


def run(data: Path = DATA) -> dict:
    b = bookings(data)
    hist = b[b.checkin_date < "2026-10-01"]
    prior = hist.fail.mean()
    train = _features(hist, b[(b.checkin_date >= "2026-10-01") & (b.checkin_date < "2026-11-01")], prior)
    test = _features(hist, b[b.checkin_date >= "2026-11-01"], prior)

    mu, sd = train[FEATURES].mean(), train[FEATURES].std().replace(0, 1)
    model = LogisticRegression(max_iter=1000).fit((train[FEATURES] - mu) / sd, train.fail)
    p = model.predict_proba((test[FEATURES] - mu) / sd)[:, 1]
    y = test.fail.to_numpy()
    base = test.past_rate_per_1000.to_numpy()

    card = {
        "train_bookings": len(train), "test_bookings": len(test), "test_failures": int(y.sum()),
        "auc_baseline": roc_auc_score(y, base), "auc_model": roc_auc_score(y, p),
        "top10_capture_baseline": _capture(y, base), "top10_capture_model": _capture(y, p),
    }
    coefs = pd.DataFrame({"feature": FEATURES, "coef_per_sd": model.coef_[0], "sd": sd.to_numpy()})
    coefs["odds_ratio_per_sd"] = np.exp(coefs.coef_per_sd)
    # payout timing is 0/1: the odds ratio of "paid after check-in" vs "paid before"
    card["odds_paid_after_checkin"] = float(np.exp(coefs.set_index("feature").loc["paid_after_checkin", "coef_per_sd"]
                                                   / sd["paid_after_checkin"]))

    # Scorecard risk: the next booking of each supplier, history = every check-in in the sample.
    s = pd.read_csv(data / "suppliers.csv")
    nxt = s.assign(booking_id=s.supplier_id, payout_hours_before_checkin=24)
    on_time = _features(b, nxt, b.fail.mean())
    late = on_time.assign(paid_after_checkin=1)
    risk = s[["supplier_id"]].assign(
        risk_per_1000=1000 * model.predict_proba((on_time[FEATURES] - mu) / sd)[:, 1],
        risk_if_paid_late_per_1000=1000 * model.predict_proba((late[FEATURES] - mu) / sd)[:, 1])

    card.update({f"headline_{k}": v for k, v in headline(b).items()})
    pd.DataFrame({"metric": list(card), "value": [round(float(v), 4) for v in card.values()]}).to_csv(data / "model_card.csv", index=False)
    coefs.round(4).to_csv(data / "model_coefs.csv", index=False)
    risk.round(2).to_csv(data / "supplier_risk.csv", index=False)
    return card


if __name__ == "__main__":
    for k, v in run().items():
        print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")
