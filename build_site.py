#!/usr/bin/env python3
"""Builds the static Miyajima tide guide site into ./site (run daily by GitHub Actions).
Tide data: Japan Meteorological Agency tide tables, Hiroshima (Q8). Falls back to data/tides.txt if the fetch fails."""
import os, re, sys, html, datetime as dt, urllib.request
BEACON = '<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon=\'{"token": "7653014e9c3d4fd494aa266c960dab25"}\'></script>'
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

FAQLD = '{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": "When is the Miyajima torii gate surrounded by water?", "acceptedAnswer": {"@type": "Answer", "text": "Around high tide. As an unofficial rule of thumb, when the tide level at Hiroshima port is about 250 cm or more, the shrine and torii look like they float. This page shows the level for every hour of every day."}}, {"@type": "Question", "name": "Can you walk to the torii gate?", "acceptedAnswer": {"@type": "Answer", "text": "Yes, when the water is low enough. The Miyajima Tourism Association gives about 100 cm or less (Hiroshima port tide table) as the level for walking to the base of the gate. Some low tides stay above that, so check the walk-out window for your day and be back before the water returns."}}, {"@type": "Question", "name": "How many high and low tides are there each day?", "acceptedAnswer": {"@type": "Answer", "text": "Usually two high tides and two low tides, about six hours apart. The exact times shift every day, so check the table for your date."}}, {"@type": "Question", "name": "Where does the tide data come from?", "acceptedAnswer": {"@type": "Answer", "text": "From the Japan Meteorological Agency tide tables for Hiroshima (predictions). Itsukushima runs slightly earlier than Hiroshima port, and real water levels also depend on weather."}}]}'

def decode(row):
    k, h, hi, lo = row.split("|")
    ex = lambda s: [(int(x[:2]) * 60 + int(x[2:4]), int(x.split("/")[1]), x[:2] + ":" + x[2:4]) for x in s[2:].split(";") if x]
    return k, [int(v) for v in h.split(",")], ex(hi), ex(lo)

def head(title, desc, url, extra=""):
    t, d = html.escape(title), html.escape(desc)
    return (f'<meta name="description" content="{d}"><link rel="canonical" href="{url}">'
            f'<meta property="og:title" content="{t}"><meta property="og:description" content="{d}"><meta property="og:site_name" content="Miyajimap"><meta property="og:type" content="website"><meta property="og:url" content="{url}"><meta property="og:image" content="https://commons.wikimedia.org/wiki/Special:FilePath/Torii_and_Itsukushima_Shrine.jpg?width=1200"><meta name="twitter:card" content="summary_large_image">'
            f'<link rel="alternate" type="application/rss+xml" title="Miyajimap tide feed" href="{SITE}/feed.xml">{extra}')

FULLMON = ["January","February","March","April","May","June","July","August","September","October","November","December"]
CSS = (":root{--ink:#0b1d26;--text:#14212a;--muted:#5d6b74;--line:#e3e8eb;--red:#e0442b;--sea:#2a7fae;--wash:#f4f6f7}"
       "*{box-sizing:border-box}body{margin:0;font:15px/1.65 -apple-system,BlinkMacSystemFont,'SF Pro Text','Inter','Segoe UI','Hiragino Sans','Noto Sans JP',system-ui,sans-serif;background:#fff;color:var(--text);-webkit-font-smoothing:antialiased}"
       "header{background:var(--ink);padding:14px 20px}header a{color:#fff;text-decoration:none;font-weight:700;font-size:16px;display:inline-flex;align-items:center;gap:9px}header a i{width:9px;height:9px;background:var(--red);border-radius:1px}"
       "main{max-width:760px;margin:0 auto;padding:28px 20px 56px}"
       "h1{font-size:clamp(28px,6vw,40px);line-height:1.08;letter-spacing:-.03em;margin:.3em 0 .5em}h2{font-size:22px;letter-spacing:-.02em;margin:2em 0 .5em}"
       "table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{padding:11px 8px 11px 0;border-bottom:1px solid var(--line);text-align:left;font-size:14px}th{font-size:12px;color:var(--muted);font-weight:600}"
       ".wide{overflow-x:auto}a{color:var(--sea)}.note{font-size:12px;color:var(--muted)}"
       ".cta{display:inline-block;background:var(--ink);color:#fff;padding:12px 20px;border-radius:999px;text-decoration:none;font-weight:600;font-size:14px;margin:18px 0 6px}"
       "nav.pn{display:flex;justify-content:space-between;margin-top:22px;font-size:14px}")

def afloat_ranges(h):
    rs, st = [], None
    for i, v in enumerate(h + [0]):
        if v >= 250 and st is None: st = i
        if v < 250 and st is not None:
            rs.append((st, i - 1)); st = None
    return rs

def fmt_ranges(rs):
    return ", ".join(f"{a:02d}:00-{b+1:02d}:00" for a, b in rs)

def page(title, desc, url, body, extra_ld=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title><meta name="robots" content="index,follow,max-image-preview:large">{head(title, desc, url, extra_ld)}<style>{CSS}</style></head><body>'
            f'<header><a href="{SITE}/"><i></i>Miyajimap</a></header><main>{body}</main>'
            f'{BEACON}</body></html>')

def crumb_ld(items):
    el = ",".join('{"@type":"ListItem","position":%d,"name":"%s","item":"%s"}' % (i + 1, n, u) for i, (n, u) in enumerate(items))
    return '<script type="application/ld+json">{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[%s]}</script>' % el

def day_page(k, h, hi, lo, prev, nxt):
    y, m, d = int(k[:4]), int(k[4:6]), int(k[6:]); wd = DOW[dt.date(y, m, d).weekday()]
    label = f"{wd} {d} {MON[m-1]} {y}"; mx = max(h); peak = max([v for _, v, _ in hi] or [mx])
    rs = afloat_ranges(h); win = fmt_ranges(rs)
    if rs: afloat = f"The water is at or above 250 cm roughly {win} (hourly values), so the shrine and torii can look afloat then."
    else: afloat = "The tide stays under 250 cm today, so the shrine is only partly in the water."
    ev = sorted([(m_, "High tide", v, t) for m_, v, t in hi] + [(m_, "Low tide", v, t) for m_, v, t in lo])
    rows = "".join(f"<tr><td>{n}</td><td>{t}</td><td>{v} cm</td></tr>" for _, n, v, t in ev)
    title = f"Miyajima tide times {label}: when is the torii gate afloat?"
    desc = f"High tide {', '.join(t for _,_,t in hi) or 'none'}; low tide {', '.join(t for _,_,t in lo) or 'none'} on {label} at Miyajima (Hiroshima). {afloat}"
    slug = f"{k[:4]}-{k[4:6]}-{k[6:]}"; url = f"{SITE}/tide/{slug}/"; mon = f"{SITE}/tide/{k[:4]}-{k[4:6]}/"
    nav = "".join(f'<a href="{SITE}/tide/{x[:4]}-{x[4:6]}-{x[6:]}/">{lab}</a>' for x, lab in ((prev, "&larr; Previous day"), (nxt, "Next day &rarr;")) if x)
    body = (f'<p class="note"><a href="{SITE}/">Home</a> &rsaquo; <a href="{mon}">{FULLMON[m-1]} {y}</a> &rsaquo; {d} {MON[m-1]}</p><h1>Miyajima tide times on {label}</h1>'
            f'<p>{html.escape(afloat)}</p><table><tr><th>Event</th><th>Time</th><th>Level</th></tr>{rows}</table>'
            f'<p>Highest tide of the day: <b>{peak} cm</b>. Times are for Hiroshima port predictions; Itsukushima (Miyajima) runs slightly earlier.</p>'
            f'<a class="cta" href="{SITE}/">Interactive torii view, food, ropeway and Japanese phrases</a>'
            f'<h2>More Miyajima tide times</h2><p><a href="{mon}">All of {FULLMON[m-1]} {y}</a> &middot; <a href="{SITE}/">Today</a></p><nav class="pn">{nav}</nav>'
            f'<p class="note">Tide data: Japan Meteorological Agency (Hiroshima station, predictions), reprocessed. The 250 cm line is an unofficial rule of thumb. Check official sites before you go.</p>')
    return page(title, desc, url, body, crumb_ld([("Miyajimap", SITE + "/"), (f"{FULLMON[m-1]} {y}", mon), (label, url)]))

def month_page(ym, days, prevm, nextm):
    y, m = int(ym[:4]), int(ym[5:]); name = f"{FULLMON[m-1]} {y}"
    trs = ""
    for k, h, hi, lo in days:
        d = int(k[6:]); wd = DOW[dt.date(y, m, d).weekday()]; rs = afloat_ranges(h)
        trs += (f'<tr><td><a href="{SITE}/tide/{k[:4]}-{k[4:6]}-{k[6:]}/">{wd} {d}</a></td><td>{", ".join(t for _,_,t in hi) or "-"}</td>'
                f'<td>{", ".join(t for _,_,t in lo) or "-"}</td><td>{max(h)} cm</td><td>{fmt_ranges(rs) or "-"}</td></tr>')
    best = sorted(days, key=lambda x: -max(x[1]))[:5]
    bl = ", ".join(f'<a href="{SITE}/tide/{k[:4]}-{k[4:6]}-{k[6:]}/">{int(k[6:])} {MON[m-1]}</a> ({max(h)} cm)' for k, h, _, _ in best)
    title = f"Miyajima tide times {name}: high and low tide table for the torii gate"
    desc = f"Day-by-day high and low tide times for Miyajima (Itsukushima Shrine torii) in {name}, with the hours when the water is high enough for the torii to look afloat."
    url = f"{SITE}/tide/{ym}/"
    nav = "".join(f'<a href="{SITE}/tide/{x}/">{lab}</a>' for x, lab in ((prevm, "&larr; Previous month"), (nextm, "Next month &rarr;")) if x)
    body = (f'<p class="note"><a href="{SITE}/">Home</a> &rsaquo; {name}</p><h1>Miyajima tide times: {name}</h1>'
            f'<p>High and low tide for each day, from Japan Meteorological Agency predictions for Hiroshima. The last column shows the hours when the level is 250 cm or more (an unofficial rule of thumb for the torii looking afloat).</p>'
            f'<p><b>Highest tides this month:</b> {bl}.</p>'
            f'<div class="wide"><table><tr><th>Day</th><th>High tide</th><th>Low tide</th><th>Peak</th><th>Afloat (250 cm+)</th></tr>{trs}</table></div>'
            f'<a class="cta" href="{SITE}/">Interactive torii view for any day</a><nav class="pn">{nav}</nav>'
            f'<p class="note">Hiroshima port predictions run slightly later than Itsukushima. Always check the shrine or Miyajima Tourism Association tide table before you go.</p>')
    return page(title, desc, url, body, crumb_ld([("Miyajimap", SITE + "/"), (name, url)]))

def main():
    rows = load_rows(); dec = {k: decode(v) for k, v in rows.items()}; keys = list(dec)
    data = "\n".join(rows.values())
    t = open(os.path.join(ROOT, "template.html"), encoding="utf8").read().replace("__TIDE_DATA__", data)
    news = load_news(); t = t.replace("__NEWS__", news_html(news))
    first, last = keys[0], keys[-1]
    title = "Miyajimap: Miyajima Tide Times & Torii Gate Guide (When Is the Torii Afloat?)"
    desc = "Daily Miyajima tide times through 2027 and when the Itsukushima floating torii gate is in the water, plus food, ropeway and easy Japanese tips for visitors."
    ld = '<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebSite","name":"Miyajimap","alternateName":["ミヤジマップ","Miyajima tide guide"],"url":"%s/","inLanguage":["en","ja"]}</script>' % SITE + '<script type="application/ld+json">' + FAQLD + '</script>'
    t = re.sub(r"<title>.*?</title>", "", t, flags=re.S).replace("<head>", f"<head><title>{html.escape(title)}</title>{head(title, desc, SITE + '/', ld)}<meta name=\"robots\" content=\"index,follow,max-image-preview:large\">", 1)
    os.makedirs(OUT, exist_ok=True); open(os.path.join(OUT, "index.html"), "w", encoding="utf8").write(t)
    urls = [SITE + "/"]; items = []; months = {}; today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d")
    for i, k in enumerate(keys):
        _, h, hi, lo = dec[k]; slug = f"{k[:4]}-{k[4:6]}-{k[6:]}"
        p = os.path.join(OUT, "tide", slug); os.makedirs(p, exist_ok=True)
        open(os.path.join(p, "index.html"), "w", encoding="utf8").write(day_page(k, h, hi, lo, keys[i-1] if i else None, keys[i+1] if i+1 < len(keys) else None))
        urls.append(f"{SITE}/tide/{slug}/"); months.setdefault(f"{k[:4]}-{k[4:6]}", []).append((k, h, hi, lo))
        if k >= today and len(items) < 14:
            y, m, d = int(k[:4]), int(k[4:6]), int(k[6:]); lab = f"{DOW[dt.date(y,m,d).weekday()]} {d} {MON[m-1]} {y}"
            txt = f"High: {', '.join(f'{t} ({v} cm)' for _,v,t in hi) or '-'}. Low: {', '.join(f'{t} ({v} cm)' for _,v,t in lo) or '-'}."
            items.append(f"<item><title>Miyajima tide, {lab}</title><link>{SITE}/tide/{slug}/</link><guid>{SITE}/tide/{slug}/</guid><pubDate>{dt.date(y,m,d).strftime('%a, %d %b %Y')} 00:00:00 +0900</pubDate><description>{html.escape(txt)}</description></item>")
    mk = list(months)
    for i, ym in enumerate(mk):
        p = os.path.join(OUT, "tide", ym); os.makedirs(p, exist_ok=True)
        open(os.path.join(p, "index.html"), "w", encoding="utf8").write(month_page(ym, months[ym], mk[i-1] if i else None, mk[i+1] if i+1 < len(mk) else None))
        urls.append(f"{SITE}/tide/{ym}/")
    ml = "".join(f'<li><a href="{SITE}/tide/{ym}/">Miyajima tide times {FULLMON[int(ym[5:])-1]} {ym[:4]}</a></li>' for ym in mk)
    idx = open(os.path.join(OUT, "index.html"), encoding="utf8").read().replace("__MONTHS__", ml)
    open(os.path.join(OUT, "index.html"), "w", encoding="utf8").write(idx)
    now = dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    open(os.path.join(OUT, "feed.xml"), "w", encoding="utf8").write(f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Miyajimap tide feed</title><link>{SITE}/</link><description>Daily Miyajima (Itsukushima) high and low tide times. Data: Japan Meteorological Agency.</description><language>en</language><lastBuildDate>{now}</lastBuildDate>{"".join(items)}</channel></rss>')
    mod = dt.date.today().isoformat()
    open(os.path.join(OUT, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{u}</loc><lastmod>{mod}</lastmod></url>" for u in urls) + "</urlset>")
    open(os.path.join(OUT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    open(os.path.join(OUT, "google80a5ebcc358f124d.html"), "w").write("google-site-verification: google80a5ebcc358f124d.html")
    print(f"built {len(keys)} days ({first}..{last}), {len(urls)} urls")

if __name__ == "__main__": main()
