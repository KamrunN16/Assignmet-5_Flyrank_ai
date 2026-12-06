from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "cache"
USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/KamrunN16/Assignmet-5_Flyrank_ai)"
TIMEOUT = 10  # seconds
FIRST_PAGE = "https://books.toscrape.com/catalogue/page-1.html"


def fetch(url, cache_name):
    """Return (html, source) where source is 'FETCH' or 'CACHE HIT'."""
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / cache_name

    if path.exists():
        html = path.read_text(encoding="utf-8")
        return html, "CACHE HIT"

    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"Failed fetch: {url} -> status {resp.status_code}")

    resp.encoding = "utf-8"  # the site sends no charset; this keeps the £ sign correct
    path.write_text(resp.text, encoding="utf-8")
    return resp.text, "FETCH"


def main():
    html, source = fetch(FIRST_PAGE, "catalogue-page-1.html")
    print(f"{source} {FIRST_PAGE} size={len(html)} bytes")


if __name__ == "__main__":
    main()