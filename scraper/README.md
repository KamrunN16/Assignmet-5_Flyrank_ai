# The Polite Scraper (FlyRank A9)

A small scraping pipeline in Python: fetch, extract, normalize, validate, store, report.

## Target classification
- **Site:** https://books.toscrape.com
- **Why:** it is a sandbox built so people can practise scraping on it. toscrape.com describes the site as a safe place for beginners to learn web scraping.
- **How much:** the first 3 catalogue pages only (60 books).
- **Data collected:** title, product URL, price, availability, rating, description.
- **robots.txt result:** HTTP 404, no robots file found. A missing file is not permission, so I rely on the sandbox statement on toscrape.com.
- **Why this is appropriate:** it is a public practice sandbox made for this purpose, and I only collect a small amount slowly.

I will not reuse this code on another site without checking its rules and terms first.