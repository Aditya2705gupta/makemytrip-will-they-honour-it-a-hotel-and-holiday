"""Scrape public MakeMyTrip customer reviews from ConsumerAffairs into data/live/reviews.csv.

Source: https://www.consumeraffairs.com/travel/makemytrip.html (linked in RESEARCH.md; robots.txt allows it,
terms of use have no automated-access ban, checked 2026-12-27). App Store RSS and Trustpilot are disallowed
by their robots.txt. Reviewer name, avatar and location are dropped: only id, date, rating, tags and text kept.
Run: .venv/bin/python scraper/scrape.py
"""
import csv
import re
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

try:
    from scraper import polite
except ImportError:  # run as a script
    import polite

OUT = Path(__file__).resolve().parent.parent / "data" / "live"
URL = "https://www.consumeraffairs.com/travel/makemytrip.html"
MAX_PAGES = 60  # shortcut: stops at 60 pages (~600 reviews max at 10/page); raise if the page count grows


def save(name: str, rows: list[dict]) -> Path:
    """Write rows to data/live/<name>.csv with a fetched_at column."""
    if not rows:
        raise SystemExit(f"{name}: no rows scraped; the page may have changed")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = OUT / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*rows[0].keys(), "fetched_at"])
        w.writeheader()
        w.writerows({**r, "fetched_at": stamp} for r in rows)
    return path


def parse(html: str) -> list[dict]:
    rows = []
    for r in BeautifulSoup(html, "html.parser").select("div.rvw[data-id]"):
        date = r.select_one(".rvw__rvd-dt")
        body = r.select_one(".rvw__bd")
        rating = r.select_one("[itemprop=ratingValue]")
        if not (date and body):
            continue
        # "Reviewed Dec. 13, 2026" or "Updated review: April 21, 2017"; AP months, so 3 letters are enough for %b
        m = re.search(r"([A-Z][a-z]+)\.? (\d{1,2}), (\d{4})", date.get_text(" ", strip=True))
        if not m:
            continue
        rows.append({
            "review_id": r["data-id"],
            "reviewed_on": datetime.strptime(f"{m[1][:3]} {m[2]} {m[3]}", "%b %d %Y").date().isoformat(),
            "rating": rating["content"] if rating else "",
            "tags": "|".join(t.get_text(strip=True) for t in r.select(".rvw__tag")),
            "text": " ".join(body.get_text(" ", strip=True).split()),
        })
    return rows


def main() -> None:
    polite.DELAY_SECONDS = 5.0  # the site answers 403 at 1 request/second
    seen: dict[str, dict] = {}
    for page in range(1, MAX_PAGES + 1):
        try:
            rows = parse(polite.get(URL if page == 1 else f"{URL}?page={page}").text)
        except requests.HTTPError as e:
            if page == 1:
                raise
            print(f"page {page}: {e.response.status_code}, the site refused; keeping pages 1-{page - 1}")
            break
        new = [r for r in rows if r["review_id"] not in seen]
        if not new:
            break
        seen.update((r["review_id"], r) for r in new)
        print(f"page {page}: {len(new)} reviews")
    print(save("reviews", sorted(seen.values(), key=lambda r: r["reviewed_on"], reverse=True)))


if __name__ == "__main__":
    main()
