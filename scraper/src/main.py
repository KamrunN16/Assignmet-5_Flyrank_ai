import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, ValidationError, field_validator

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "cache"
OUTPUT_DIR = BASE_DIR / "output"
USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/KamrunN16/Assignmet-5_Flyrank_ai)"
TIMEOUT = 10  # seconds
DELAY = 0.6  # seconds between real requests (must be at least 0.5)
RETRY_WAIT = 2  # seconds to wait before the single retry
FIRST_PAGE = "https://books.toscrape.com/catalogue/page-1.html"
FAKE_URL = "https://books.toscrape.com/catalogue/fake-book-for-testing_9999/index.html"
MAX_PAGES = 3


# ---------- Schema (the "recipe" for a finished record) ----------
class Book(BaseModel):
    title: str
    product_url: str
    price_text: str
    price_gbp: float
    availability_text: str
    rating_text: str
    description: Optional[str] = None  # optional: some books have none
    source_page: str
    fetched_at: str

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v):
        if not v.strip():
            raise ValueError("title is empty")
        return v

    @field_validator("product_url", "source_page")
    @classmethod
    def must_be_https(cls, v):
        if not v.startswith("https://"):
            raise ValueError("URL must start with https://")
        return v

    @field_validator("price_gbp")
    @classmethod
    def price_not_negative(cls, v):
        if v < 0:
            raise ValueError("price cannot be negative")
        return v


# ---------- Fetching ----------
class FetchError(Exception):
    pass


def fetch(url, cache_name, stats):
    """Return html. Reads the cache first. Retries once on timeout or 5xx only."""
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / cache_name

    if path.exists():
        stats["cache_hits"] += 1
        return path.read_text(encoding="utf-8")

    last_error = None
    for attempt in (1, 2):  # first try + one retry
        try:
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as e:
            last_error = FetchError(f"{type(e).__name__} for {url}")
            retryable = True
        else:
            time.sleep(DELAY)  # be polite after every real request
            if resp.status_code == 200:
                resp.encoding = "utf-8"  # keeps the pound sign correct
                path.write_text(resp.text, encoding="utf-8")
                stats["pages_fetched"] += 1
                return resp.text
            last_error = FetchError(f"status {resp.status_code} for {url}")
            retryable = resp.status_code >= 500  # never retry 404 or 403

        if not retryable or attempt == 2:
            break
        time.sleep(RETRY_WAIT)

    raise last_error


def fetched_at_for(cache_name):
    """When the cached file was saved, as an ISO UTC timestamp."""
    mtime = (CACHE_DIR / cache_name).stat().st_mtime
    return datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- Discovery ----------
def parse_catalogue(html, page_url):
    """Return (book_urls, next_page_url_or_None) for one catalogue page."""
    soup = BeautifulSoup(html, "html.parser")
    book_urls = [urljoin(page_url, a["href"]) for a in soup.select("article.product_pod h3 a")]
    next_link = soup.select_one("li.next a")
    next_url = urljoin(page_url, next_link["href"]) if next_link else None
    return book_urls, next_url


def discover_books(stats, failed):
    """Return (pages, discovered_count, {book_url: source_page}) with duplicates removed."""
    found = []  # (book_url, source_page)
    pages = 0
    page_url = FIRST_PAGE

    while page_url and pages < MAX_PAGES:
        pages += 1
        try:
            html = fetch(page_url, f"catalogue-page-{pages}.html", stats)
            urls, next_url = parse_catalogue(html, page_url)
        except Exception as e:
            failed.append({"url": page_url, "reason": str(e)})
            print(f"FAILED catalogue page {pages}: {e}")
            break
        print(f"catalogue page {pages}: {len(urls)} books")
        found.extend((u, page_url) for u in urls)
        page_url = next_url

    unique = {}
    for book_url, source_page in found:
        unique.setdefault(book_url, source_page)
    return pages, len(found), unique


# ---------- Extract (raw record) ----------
def parse_book(html, product_url, source_page, fetched_at):
    """Turn one book page into the 8-field raw record."""
    soup = BeautifulSoup(html, "html.parser")
    product = soup.select_one("article.product_page")  # the product area only
    main = product.select_one("div.product_main")

    rating_tag = main.select_one("p.star-rating")
    rating_text = next((c for c in rating_tag.get("class", []) if c != "star-rating"), None)

    desc_tag = product.select_one("#product_description + p")
    description = desc_tag.get_text(strip=True) if desc_tag else None  # null, never invented

    return {
        "title": main.select_one("h1").get_text(strip=True),
        "product_url": product_url,
        "price_text": main.select_one("p.price_color").get_text(strip=True),
        "availability_text": " ".join(main.select_one("p.availability").get_text().split()),
        "rating_text": rating_text,
        "description": description,
        "source_page": source_page,
        "fetched_at": fetched_at,
    }


# ---------- Normalize + validate ----------
def normalize_price(price_text):
    """'£51.77' -> 51.77 (None if there are no digits)."""
    cleaned = re.sub(r"[^\d.]", "", price_text or "")
    return float(cleaned) if cleaned else None


def clean_record(raw):
    """Keep the raw text AND add the clean number side by side."""
    return {**raw, "price_gbp": normalize_price(raw["price_text"])}


def reason_from(error):
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors()
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--add-fake-url",
        action="store_true",
        help="add one made-up book URL to prove a broken page does not kill the run",
    )
    args = parser.parse_args()

    started_at = datetime.now(timezone.utc)
    t0 = time.monotonic()
    stats = {"pages_fetched": 0, "cache_hits": 0}
    failed = []

    pages, discovered, unique = discover_books(stats, failed)
    print(f"catalogue_pages={pages}, discovered={discovered}, unique_urls={len(unique)}")

    if args.add_fake_url:
        unique[FAKE_URL] = FIRST_PAGE

    good = {}  # keyed by canonical product_url, so a duplicate counts once
    errors = []

    for product_url, source_page in unique.items():
        try:  # each page is handled separately: one bad page is logged and skipped
            slug = urlparse(product_url).path.split("/")[-2]
            cache_name = f"book-{slug}.html"
            html = fetch(product_url, cache_name, stats)
            raw = parse_book(html, product_url, source_page, fetched_at_for(cache_name))
        except Exception as e:
            failed.append({"url": product_url, "reason": str(e)})
            print(f"FAILED {product_url}: {e}")
            continue

        try:
            book = Book(**clean_record(raw))
            good[book.product_url] = book.model_dump()
        except ValidationError as e:
            errors.append({"product_url": product_url, "reason": reason_from(e), "raw": raw})

    OUTPUT_DIR.mkdir(exist_ok=True)
    # files are overwritten every run, so a rerun gives the same 60 records (idempotent)
    (OUTPUT_DIR / "books.json").write_text(
        json.dumps(list(good.values()), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUTPUT_DIR / "errors.json").write_text(
        json.dumps(errors, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    report = {
        "started_at": started_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": round(time.monotonic() - t0, 2),
        "pages_fetched": stats["pages_fetched"],
        "cache_hits": stats["cache_hits"],
        "valid_records": len(good),
        "invalid_records": len(errors),
        "failed_pages": len(failed),
        "failed_details": failed,
    }
    (OUTPUT_DIR / "run-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()