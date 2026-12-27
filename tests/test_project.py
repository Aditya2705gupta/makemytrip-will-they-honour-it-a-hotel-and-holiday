import os
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from generate_dataset import generate  # noqa: E402
from helpers import load, queries, run  # noqa: E402
from model.risk import bookings, flag_queue, headline, supplier_rates  # noqa: E402

needs_neon = pytest.mark.skipif(not os.environ.get("DATABASE_URL") and not (Path(__file__).parent.parent / ".env").exists(),
                                reason="needs DATABASE_URL (Neon)")


def test_data_reproduces():
    assert generate().read_text() == generate().read_text()


def test_queries_are_named():
    assert len(queries()) >= 6


# Scenario 1: a tiny supplier with a terrible record is never ranked under the 50-booking minimum.
def test_small_supplier_is_not_flagged():
    rates = pd.DataFrame({
        "supplier_id": ["TINY", *[f"S{i}" for i in range(20)]],
        "supplier_type": "hotel",
        "bookings": [12, *[100] * 20],
        "failures": [3, *range(20)],
    })
    rates["per_1000"] = 1000 * rates.failures / rates.bookings
    flagged = flag_queue(rates, min_bookings=50, share=0.10)
    assert "TINY" not in set(flagged.supplier_id)
    assert list(flagged.supplier_id) == ["S19", "S18"]  # ceil(20 x 10%) = 2, worst first
    assert "TINY" in set(flag_queue(rates, min_bookings=10, share=0.10).supplier_id)


# Scenario 2: no failures at all: an empty queue and no division by zero.
def test_no_failures_means_empty_queue(tmp_path):
    generate(bookings=3000, out=tmp_path, failures=False)
    b = bookings(tmp_path)
    assert b.fail.sum() == 0
    assert flag_queue(supplier_rates(b)).empty
    h = headline(b)
    assert h["worst_decile_per_1000"] == 0 and h["ratio"] is None


# Scenario 3: every property paid before check-in: denials fall well below the main sample.
def test_paying_on_time_cuts_denials(tmp_path):
    generate(out=tmp_path, late_payout=False)
    on_time = pd.read_csv(tmp_path / "incidents.csv").failure_type.eq("checkin_denied").sum()
    generate()
    today = pd.read_csv(Path(__file__).parent.parent / "data" / "incidents.csv").failure_type.eq("checkin_denied").sum()
    assert on_time < 0.6 * today


def test_worst_decile_is_far_above_median():
    h = headline(bookings())
    assert h["suppliers"] >= 100 and h["ratio"] > 3


@needs_neon
def test_every_query_runs_on_neon():
    generate()
    load()
    for name in queries():
        assert len(run(name)), f"{name} returned no rows"


@needs_neon
def test_sql_headline_matches_python():
    d = run("decile_summary")
    h = headline(bookings())
    assert float(d.loc[d.decile == 1, "per_1000"].iloc[0]) == pytest.approx(h["worst_decile_per_1000"], abs=0.05)
    assert float(d.median_per_1000.iloc[0]) == pytest.approx(h["median_per_1000"], abs=0.05)
