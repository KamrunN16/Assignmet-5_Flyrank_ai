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
FIRST_PAGE = "https://books.toscrape.com/catalogue/page-1.html"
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
def fetch(url, cache_name):
    """Return (html, source) where source is 'FETCH' or 'CACHE HIT'."""
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / cache_name

    if path.exists():
        return path.read_text(encoding="utf-8"), "CACHE HIT"

    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"Failed fetch: {url} -> status {resp.status_code}")

    resp.encoding = "utf-8"  # keeps the pound sign correct
    path.write_text(resp.text, encoding="utf-8")
    time.sleep(DELAY)  # be polite: only after a real request
    return resp.text, "FETCH"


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


def discover_books():
    """Return (pages, discovered_count, {book_url: source_page}) with duplicates removed."""
    found = []  # (book_url, source_page)
    pages = 0
    page_url = FIRST_PAGE

    while page_url and pages < MAX_PAGES:
        pages += 1
        html, source = fetch(page_url, f"catalogue-page-{pages}.html")
        urls, next_url = parse_catalogue(html, page_url)
        print(f"{source} catalogue page {pages}: {len(urls)} books")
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
    pages, discovered, unique = discover_books()
    print(f"catalogue_pages={pages}, discovered={discovered}, unique_urls={len(unique)}")

    good = {}  # keyed by canonical product_url, so a duplicate counts once
    errors = []
    fetches = cache_hits = 0

    for product_url, source_page in unique.items():
        slug = urlparse(product_url).path.split("/")[-2]
        cache_name = f"book-{slug}.html"
        html, source = fetch(product_url, cache_name)
        if source == "FETCH":
            fetches += 1
        else:
            cache_hits += 1

        raw = parse_book(html, product_url, source_page, fetched_at_for(cache_name))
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

    print(f"valid_records={len(good)}, invalid_records={len(errors)}")
    print(f"fetched={fetches}, cache_hits={cache_hits}")


if __name__ == "__main__":
    main()