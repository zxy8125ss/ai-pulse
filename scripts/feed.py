import json, re, os, time, urllib.request, datetime as dt
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
UA = {"User-Agent": "Mozilla/5.0 (compatible; ai-pulse-bot; +https://github.com/zxy8125ss/ai-pulse)"}
SOURCES = [  # name, [候选地址], 标题过滤
    ("OpenAI", ["https://openai.com/news/rss.xml"], None),
    ("Google", ["https://blog.google/technology/ai/rss/", "https://blog.google/products/gemini/rss/"], None),
    ("Anthropic", ["https://www.anthropic.com/news/rss.xml", "https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_news.xml"], None),
    ("Meta", ["https://about.fb.com/news/feed/"], r"\bAI\b|Muse|Llama|model|assistant"),
    ("Claude Code", ["https://github.com/anthropics/claude-code/releases.atom"], None),
    ("Codex", ["https://github.com/openai/codex/releases.atom"], None),
]
log, items, failed = [], [], []
now = dt.datetime.now(dt.timezone.utc)

def parse_date(s):
    s = (s or "").strip()
    try: d = parsedate_to_datetime(s)
    except Exception:
        try: d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception: return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)

def tag(e): return e.tag.split("}")[-1]

def parse(xml):
    root = ET.fromstring(xml); out = []
    for e in root.iter():
        if tag(e) not in ("item", "entry"): continue
        f = {tag(c): c for c in e}
        title = "".join(f["title"].itertext()).strip() if "title" in f else ""
        link = ""
        if "link" in f: link = f["link"].get("href") or (f["link"].text or "").strip()
        ds = next((f[k].text for k in ("pubDate", "published", "updated", "date") if k in f and f[k].text), None)
        d = parse_date(ds)
        if title and link and d: out.append((title, link, d))
    return out

for name, urls, flt in SOURCES:
    got = None
    for u in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                its = parse(r.read())
            log.append(f"{name} {u}: {len(its)} 条，最新 {max((i[2] for i in its), default=None)}")
            if its: got = its; break
        except Exception as ex:
            log.append(f"{name} {u}: 失败 {type(ex).__name__} {str(ex)[:80]}")
    if not got: failed.append(name); continue
    gh = "github.com" in urls[0]
    kept = 0
    for title, link, d in sorted(got, key=lambda x: x[2], reverse=True):
        if flt and not re.search(flt, title, re.I): continue
        if gh and re.search(r"alpha|beta|\brc\b|nightly|preview", title, re.I): continue
        if gh: title = f"{name} {title}"
        if now - d <= dt.timedelta(days=4) and kept < (2 if gh else 6):
            kept += 1
            items.append({"src": name, "title": title[:140], "url": link, "date": d.astimezone(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")})
# DeepSeek 没有订阅源：官方新闻页的网址以 newsYYMMDD 命名，逐日探测
tz8 = dt.timezone(dt.timedelta(hours=8))
n = 0
for k in range(0, 8):
    d = (now.astimezone(tz8) - dt.timedelta(days=k)).date()
    u = f"https://api-docs.deepseek.com/news/news{d.strftime('%y%m%d')}"
    try:
        with urllib.request.urlopen(urllib.request.Request(u + ".md", headers=UA), timeout=30) as r:
            t = r.read().decode("utf-8", "ignore")
        title = next((l.lstrip("# ").strip() for l in t.splitlines() if l.startswith("#")), "")
        if title:
            n += 1; log.append(f"DeepSeek 找到 {d} {title[:50]}")
            if k <= 4: items.append({"src": "DeepSeek", "title": title[:140], "url": u, "date": d.isoformat()})
    except Exception as ex:
        if "404" not in str(ex): log.append(f"DeepSeek {u}: 失败 {type(ex).__name__} {str(ex)[:60]}")
log.append(f"DeepSeek 新闻页探测：近 8 天 {n} 条")
items.sort(key=lambda x: x["date"], reverse=True)
os.makedirs("data", exist_ok=True)
json.dump({"generated_at": now.isoformat(timespec="seconds"), "items": items[:30], "failed": failed}, open("data/feed.json", "w"), ensure_ascii=False, indent=1)
open("data/_feedlog.txt", "w").write("\n".join(log))
