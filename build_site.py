#!/usr/bin/env python3
"""Builds the static Miyajima tide guide site into ./site (run daily by GitHub Actions).
Tide data: Japan Meteorological Agency tide tables, Hiroshima (Q8). Falls back to data/tides.txt if the fetch fails."""
import os, re, sys, html, datetime as dt, urllib.request
SITE = os.environ.get("SITE_URL", "https://guitarlove811-ship-it.github.io/miyajima-tide-guide").rstrip("/")
ROOT = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(ROOT, "site")
JMA = "https://www.data.jma.go.jp/kaiyou/data/db/tide/suisan/txt/{y}/Q8.txt"
DOW = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]; MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

def slots(chunk):
    out = []
    for i in range(0, 28, 7):
        hhmm = chunk[i:i+4].replace(" ", "0"); lv = chunk[i+4:i+7].strip()
        if hhmm == "9999" or lv in ("999", ""): continue
        out.append(f"{hhmm}/{int(lv)}")
    return out

def parse_line(line):
    line = line.rstrip("\r\n")
    if len(line) < 136: return None
    vals = [int(line[i*3:i*3+3]) for i in range(24)]
    y, m, d = (int(line[72:74].strip()) + 2000, int(line[74:76].strip()), int(line[76:78].strip()))
    if line[78:80] != "Q8" or any(v > 900 for v in vals): return None
    key = f"{y:04d}{m:02d}{d:02d}"
    return key, f"{key}|{','.join(map(str, vals))}|H:{';'.join(slots(line[80:108]))}|L:{';'.join(slots(line[108:136]))}"

def fetch_year(y):
    req = urllib.request.Request(JMA.format(y=y), headers={"User-Agent": "miyajima-tide-guide (personal project)"})
    txt = urllib.request.urlopen(req, timeout=30).read().decode("ascii", "replace")
    rows = dict(r for r in map(parse_line, txt.splitlines()) if r)
    if len(rows) < 360: raise ValueError(f"{y}: only {len(rows)} rows")
    return rows

def load_rows():
    rows = {}
    for l in open(os.path.join(ROOT, "data/tides.txt"), encoding="utf8"):
        if l.strip(): rows[l[:8]] = l.strip()
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
    for y in (today.year, today.year + 1):
        try: rows.update(fetch_year(y)); print("fetched", y)
        except Exception as e: print("WARN fetch failed", y, e, file=sys.stderr)
    # keep from yesterday on, so the file stays small
    cut = (today - dt.timedelta(days=1)).strftime("%Y%m%d")
    rows = {k: v for k, v in sorted(rows.items()) if k >= cut}
    if len(rows) < 120: sys.exit("too little tide data: refusing to build")
    with open(os.path.join(ROOT, "data/tides.txt"), "w", encoding="utf8") as f: f.write("\n".join(rows.values()) + "\n")
    return rows

NEWS_URL = "https://www.miyajima.or.jp/new/feed/"
def load_news():
    """Latest titles+links from the Miyajima Tourism Association RSS (title and link only). Keeps the last good copy if the fetch fails."""
    import json, email.utils, xml.etree.ElementTree as ET
    path = os.path.join(ROOT, "data/news.json")
    try:
        req = urllib.request.Request(NEWS_URL, headers={"User-Agent": "miyajima-tide-guide (personal project)"})
        root = ET.fromstring(urllib.request.urlopen(req, timeout=30).read())
        items = []
        for it in root.iter("item"):
            t, l, p = [(it.findtext(x) or "").strip() for x in ("title", "link", "pubDate")]
            if t and l.startswith("https://www.miyajima.or.jp/"):
                items.append({"t": t, "l": l, "d": email.utils.parsedate_to_datetime(p).strftime("%Y-%m-%d") if p else ""})
        if items: json.dump(items[:8], open(path, "w", encoding="utf8"), ensure_ascii=False); print("fetched news", len(items))
    except Exception as e: print("WARN news fetch failed", e, file=sys.stderr)
    try: return json.load(open(path, encoding="utf8"))
    except Exception: return []

def news_html(items):
    if not items: return ""
    li = "".join(f'<li><time datetime="{n["d"]}">{n["d"]}</time><a href="{html.escape(n["l"])}" rel="noopener">{html.escape(n["t"])}</a></li>' for n in items)
    return f'<section class="card news" id="news"><h3>Latest from the Miyajima Tourism Association</h3><p class="ns">Official news (in Japanese). Updated daily.</p><ul>{li}</ul></section>'

def decode(row):
    k, h, hi, lo = row.split("|")
    ex = lambda s: [(int(x[:2]) * 60 + int(x[2:4]), int(x.split("/")[1]), x[:2] + ":" + x[2:4]) for x in s[2:].split(";") if x]
    return k, [int(v) for v in h.split(",")], ex(hi), ex(lo)

def head(title, desc, url, extra=""):
    t, d = html.escape(title), html.escape(desc)
    return (f'<meta name="description" content="{d}"><link rel="canonical" href="{url}">'
            f'<meta property="og:title" content="{t}"><meta property="og:description" content="{d}"><meta property="og:type" content="website"><meta property="og:url" content="{url}"><meta property="og:image" content="https://commons.wikimedia.org/wiki/Special:FilePath/Torii_and_Itsukushima_Shrine.jpg?width=1200"><meta name="twitter:card" content="summary_large_image">'
            f'<link rel="alternate" type="application/rss+xml" title="Miyajima tide feed" href="{SITE}/feed.xml">{extra}')

def day_page(k, h, hi, lo, prev, nxt):
    y, m, d = int(k[:4]), int(k[4:6]), int(k[6:]); wd = DOW[dt.date(y, m, d).weekday()]
    label = f"{wd} {d} {MON[m-1]} {y}"; mx = max(h)
    afloat = "At its highest the water reaches 250 cm or more, so the shrine and torii can look afloat." if max([v for _, v, _ in hi] or [mx]) >= 250 else "The tide stays under 250 cm today, so the shrine is only partly in the water."
    rows = "".join(f"<tr><td>High</td><td>{t}</td><td>{v} cm</td></tr>" for _, v, t in hi) + "".join(f"<tr><td>Low</td><td>{t}</td><td>{v} cm</td></tr>" for _, v, t in lo)
    title = f"Miyajima tide on {label}: torii gate high and low tide times"
    desc = f"High tide {', '.join(t for _,_,t in hi) or 'none'}; low tide {', '.join(t for _,_,t in lo) or 'none'} on {label} at Miyajima (Hiroshima). {afloat}"
    nav = "".join(f'<a href="{SITE}/tide/{x[:4]}-{x[4:6]}-{x[6:]}/">{lab}</a> ' for x, lab in ((prev, "← Previous day"), (nxt, "Next day →")) if x)
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>{head(title, desc, f"{SITE}/tide/{k[:4]}-{k[4:6]}-{k[6:]}/")}
<style>body{{font:16px/1.6 system-ui,sans-serif;background:#0a1a24;color:#dce9ef;max-width:560px;margin:0 auto;padding:24px 18px}}a{{color:#8fd0ea}}table{{border-collapse:collapse;width:100%}}td{{padding:8px 4px;border-top:1px solid #234}}small{{color:#8aa}}</style></head><body>
<p><a href="{SITE}/">← Miyajima tide guide (interactive)</a></p><h1>Miyajima tide on {label}</h1><p>{html.escape(afloat)}</p>
<table>{rows}</table><p><a href="{SITE}/">See the torii for any time of day, plus food, ropeway and Japanese phrases →</a></p><p>{nav}</p>
<p><small>Tide data: Japan Meteorological Agency (Hiroshima station, predictions). Itsukushima port runs slightly earlier. The 250 cm line is an unofficial rule of thumb. Check official sites before you go.</small></p></body></html>'''

def main():
    rows = load_rows(); dec = {k: decode(v) for k, v in rows.items()}; keys = list(dec)
    data = "\n".join(rows.values())
    t = open(os.path.join(ROOT, "template.html"), encoding="utf8").read().replace("__TIDE_DATA__", data)
    news = load_news(); t = t.replace("__NEWS__", news_html(news))
    first, last = keys[0], keys[-1]
    title = "Miyajima tide guide: when is the Itsukushima torii afloat?"
    desc = "Tide times for Miyajima and the Itsukushima torii gate, with a food guide, ropeway tips and easy Japanese phrases for visitors."
    ld = '<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebSite","name":"Miyajima tide guide","url":"%s/","inLanguage":["en","ja"]}</script>' % SITE
    t = re.sub(r"<title>.*?</title>", "", t, flags=re.S).replace("<head>", f"<head><title>{html.escape(title)}</title>{head(title, desc, SITE + '/', ld)}", 1)
    os.makedirs(OUT, exist_ok=True); open(os.path.join(OUT, "index.html"), "w", encoding="utf8").write(t)
    urls = [SITE + "/"]; items = []; today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d")
    for i, k in enumerate(keys):
        _, h, hi, lo = dec[k]; slug = f"{k[:4]}-{k[4:6]}-{k[6:]}"
        p = os.path.join(OUT, "tide", slug); os.makedirs(p, exist_ok=True)
        open(os.path.join(p, "index.html"), "w", encoding="utf8").write(day_page(k, h, hi, lo, keys[i-1] if i else None, keys[i+1] if i+1 < len(keys) else None))
        urls.append(f"{SITE}/tide/{slug}/")
        if k >= today and len(items) < 14:
            y, m, d = int(k[:4]), int(k[4:6]), int(k[6:]); lab = f"{DOW[dt.date(y,m,d).weekday()]} {d} {MON[m-1]} {y}"
            txt = f"High: {', '.join(f'{t} ({v} cm)' for _,v,t in hi) or '-'}. Low: {', '.join(f'{t} ({v} cm)' for _,v,t in lo) or '-'}."
            items.append(f"<item><title>Miyajima tide, {lab}</title><link>{SITE}/tide/{slug}/</link><guid>{SITE}/tide/{slug}/</guid><pubDate>{dt.date(y,m,d).strftime('%a, %d %b %Y')} 00:00:00 +0900</pubDate><description>{html.escape(txt)}</description></item>")
    now = dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    open(os.path.join(OUT, "feed.xml"), "w", encoding="utf8").write(f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Miyajima tide feed</title><link>{SITE}/</link><description>Daily Miyajima (Itsukushima) high and low tide times. Data: Japan Meteorological Agency.</description><language>en</language><lastBuildDate>{now}</lastBuildDate>{"".join(items)}</channel></rss>')
    mod = dt.date.today().isoformat()
    open(os.path.join(OUT, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{u}</loc><lastmod>{mod}</lastmod></url>" for u in urls) + "</urlset>")
    open(os.path.join(OUT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    open(os.path.join(OUT, "google80a5ebcc358f124d.html"), "w").write("google-site-verification: google80a5ebcc358f124d.html")
    print(f"built {len(keys)} days ({first}..{last}), {len(urls)} urls")

if __name__ == "__main__": main()
