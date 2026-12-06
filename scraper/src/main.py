import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "cache"
USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/KamrunN16/Assignmet-5_Flyrank_ai)"
TIMEOUT = 10  # seconds
DELAY = 0.6  # seconds between real requests (must be at least 0.5)
FIRST_PAGE = "https://books.toscrape.com/catalogue/page-1.html"
MAX_PAGES = 3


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


def parse_catalogue(html, page_url):
    """Return (book_urls, next_page_url_or_None) for one catalogue page."""
    soup = BeautifulSoup(html, "html.parser")

    book_urls = []
    for a in soup.select("article.product_pod h3 a"):
        book_urls.append(urljoin(page_url, a["href"]))  # relative -> absolute

    next_link = soup.select_one("li.next a")
    next_url = urljoin(page_url, next_link["href"]) if next_link else None
    return book_urls, next_url


def discover_books():
    all_urls = []
    pages = 0
    page_url = FIRST_PAGE

    while page_url and pages < MAX_PAGES:
        pages += 1
        html, source = fetch(page_url, f"catalogue-page-{pages}.html")
        urls, next_url = parse_catalogue(html, page_url)
        print(f"{source} page {pages}: {len(urls)} books")
        all_urls.extend(urls)
        page_url = next_url

    unique_urls = list(dict.fromkeys(all_urls))  # removes duplicates, keeps order
    return pages, all_urls, unique_urls


def main():
    pages, all_urls, unique_urls = discover_books()
    print(f"catalogue_pages={pages}, discovered={len(all_urls)}, unique_urls={len(unique_urls)}")


if __name__ == "__main__":
    main()