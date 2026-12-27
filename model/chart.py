"""Static charts for the README and the report, from the SQL on Neon (until the Tableau dashboard is published).
Run: .venv/bin/python model/chart.py  ->  report/chart_deciles.png, report/chart_payout.png"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from helpers import run  # noqa: E402

GREY, RED, TEXT = "#a4b0bc", "#b3112e", "#0a1317"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#ccd3db", "text.color": TEXT, "axes.labelcolor": "#445564",
                     "xtick.color": "#445564", "ytick.color": "#445564"})


def bars(labels, values, colors, title, ylabel, path, note):
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    ax.bar(labels, values, color=colors, width=0.7)
    for x, v in zip(labels, values):
        ax.text(x, v, f"{v:.1f}", ha="center", va="bottom", fontsize=10)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.yaxis.grid(True, color="#e1e6eb")
    ax.set_axisbelow(True)
    fig.text(0.01, 0.01, note, fontsize=8, color="#5f6f7d")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def main():
    d = run("decile_summary")
    median = float(d.median_per_1000.iloc[0])
    bars([f"D{int(x)}" for x in d.decile], d.per_1000.astype(float), [RED] + [GREY] * (len(d) - 1),
         f"Worst decile: {d.per_1000.iloc[0]:.1f} failures per 1,000 bookings; median supplier: {median:.1f}",
         "Honouring failures per 1,000 bookings", ROOT / "report" / "chart_deciles.png",
         f"Synthetic sample: {int(d.suppliers.sum())} suppliers with 50+ bookings, deciles from worst (D1) to best (D10).")
    p = run("payout_timing")
    bars(list(p.payout_timing), p.denials_per_1000.astype(float), [GREY, GREY, RED],
         "Check-in denials by when the property was paid",
         "Denials per 1,000 hotel and homestay stays", ROOT / "report" / "chart_payout.png",
         f"Synthetic sample: {int(p.bookings.sum()):,} stays. The payout effect is an assumption built into the data.")


if __name__ == "__main__":
    main()
