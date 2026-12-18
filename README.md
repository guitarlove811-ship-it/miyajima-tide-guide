# Miyajima tide guide
Daily auto-build (GitHub Actions) -> GitHub Pages.
- Tide: Japan Meteorological Agency, Hiroshima (Q8), fetched every day, 2 years ahead.
- News: Miyajima Tourism Association RSS (titles + links only).
- Outputs: index.html, one page per day (/tide/YYYY-MM-DD/), feed.xml (RSS), sitemap.xml, robots.txt.
If a fetch fails the build keeps the last good data. Local build: `python3 build_site.py` (output in ./site).
