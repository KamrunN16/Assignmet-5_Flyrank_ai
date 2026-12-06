# The Polite Scraper (FlyRank A9)

A small scraping pipeline in Python: fetch, extract, normalize, validate, store, report. It collects 60 books from the first 3 catalogue pages of Books to Scrape.

## Target classification
- **Site:** https://books.toscrape.com
- **Why:** it is a sandbox built so people can practise scraping on it. toscrape.com describes the site as a safe place for beginners to learn web scraping.
- **How much:** the first 3 catalogue pages only (60 books).
- **Data collected:** title, product URL, price, availability, rating, description.
- **robots.txt result:** HTTP 404, no robots file found. A missing file is not permission, so I rely on the sandbox statement on toscrape.com.
- **Why this is appropriate:** it is a public practice sandbox made for this purpose, and I only collect a small amount slowly.

I will not reuse this code on another site without checking its rules and terms first.

## Lane and install
Python 3.10+ with Requests, Beautiful Soup and Pydantic.

```bash
pip install -r scraper/requirements.txt
```

## Run
```bash
python scraper/src/main.py
```
This processes the first 3 catalogue pages, visits all 60 book pages, and writes:
- `scraper/output/books.json` (valid records)
- `scraper/output/errors.json` (records that failed validation, with reasons)
- `scraper/output/run-report.json` (what happened in the run)

To test failure handling, add one made-up URL on purpose:
```bash
python scraper/src/main.py --add-fake-url
```
The run still finishes, the 60 good records survive, and the report shows `failed_pages: 1`.

## Record schema
| Field | Type | Notes |
|---|---|---|
| title | string | required, not empty |
| product_url | string | required, absolute https URL, used as the record's identity |
| price_text | string | raw text, e.g. "£51.77" |
| price_gbp | number | clean value, e.g. 51.77, not negative |
| availability_text | string | e.g. "In stock (22 available)" |
| rating_text | string | e.g. "Three" |
| description | string or null | optional, null when the page has none |
| source_page | string | catalogue page where the book was found (https) |
| fetched_at | string | UTC time the page was fetched |

## Politeness rules
- **User-agent:** `FlyRankInternship-A9/1.0 (+repo link)` on every real request.
- **Delay:** 0.6 s after every real request (never below 0.5 s).
- **Timeout:** 10 s per request.
- **Status check:** only 200 is parsed. Timeouts and 5xx get one retry; 404 and 403 are never retried.
- **Cache:** every page is saved in `cache/` and read from there on later runs, so reruns barely touch the site. `cache/` is git-ignored.

## Idempotency
Records are keyed by their absolute `product_url` and the output files are rewritten on every run, so a rerun produces the same 60 records, never 120.

## Sample run report
```json
{
  "started_at": "2026-12-06T06:09:29Z",
  "duration_seconds": 0.87,
  "pages_fetched": 0,
  "cache_hits": 63,
  "valid_records": 60,
  "invalid_records": 0,
  "failed_pages": 0,
  "failed_details": []
}
```

## Why no browser
The data is already in the HTML the server sends, so a browser would only add cost.

## Limitation
The selectors are tied to the current Books to Scrape layout. If the site changes its HTML, extraction will fail and those pages will show up in `failed_pages`. Retry handling is also basic: one retry with a fixed wait, no backoff.

## Ethics note
- I check a site's rules, terms and robots.txt before I collect anything, and I only scrape sites that allow it. This project only touches a practice sandbox.
- If a site offers an official API, I use that instead of scraping its pages.
- I never bypass logins, paywalls, blocks or rate limits. If a site says no (for example a 403), I stop instead of trying again.
- I collect only the data I need, I go slowly with a delay and a cache, and I identify myself with a clear user-agent so the site owner can contact me.
- I treat scraped data as untrusted input and validate it before storing it.