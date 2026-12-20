import json, os, time, traceback, urllib.parse, urllib.request, datetime as dt
API = "https://datasets-server.huggingface.co/filter"
DS = "lmarena-ai/leaderboard-dataset"
ARENAS = [
    ("text", "文本总榜", "text_style_control", "overall", 10),
    ("coding", "编程", "text_style_control", "coding", 5),
    ("webdev", "网页开发", "webdev", "overall", 5),
    ("image", "图像生成", "text_to_image", "overall", 5),
    ("video", "视频生成", "text_to_video", "overall", 5),
]
log = []
os.makedirs("data/archive", exist_ok=True)

def rows(config, split, where):
    q = urllib.parse.urlencode({"dataset": DS, "config": config, "split": split, "where": where, "offset": 0, "length": 100})
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + "?" + q, headers={"User-Agent": "ai-pulse"}), timeout=60) as r:
                return [x["row"] for x in json.load(r)["rows"]]
        except Exception as e:
            log.append(f"{config}/{split}/{where}: {e}")
            time.sleep(2 * (i + 1))
    return None

def score(r):
    return r.get("rating") if r.get("rating") is not None else r.get("score")

def archived(key, limit):
    fs = sorted(f for f in os.listdir("data/archive") if f.startswith(key + "-") and f[len(key) + 1:-5] <= limit)
    if not fs: return None, None
    return {r["model_name"]: r for r in json.load(open("data/archive/" + fs[-1]))}, fs[-1][len(key) + 1:-5]

old = {}
if os.path.exists("data/latest.json"):
    old = {a["key"]: a for a in json.load(open("data/latest.json")).get("arenas", [])}
out = []

def run(key, label, config, cat, n):
    cur = rows(config, "latest", f"\"category\"='{cat}'")
    if not cur:
        if key in old:
            a = dict(old[key]); a["stale"] = True; out.append(a)
        log.append(f"{key}: no data")
        return
    cur.sort(key=lambda r: r["rank"])
    date = max(r["leaderboard_publish_date"] for r in cur)
    json.dump([{"model_name": r["model_name"], "rank": r["rank"], "rating": score(r)} for r in cur],
              open(f"data/archive/{key}-{date}.json", "w"), ensure_ascii=False)
    base = dt.date.fromisoformat(date)
    prev, prev_date = archived(key, (base - dt.timedelta(days=5)).isoformat())
    if prev is None:
        for off in (7, 8, 6, 9, 5, 10, 11, 12, 13, 14):
            d = (base - dt.timedelta(days=off)).isoformat()
            p = rows(config, "full", f"\"category\"='{cat}' AND \"leaderboard_publish_date\"='{d}'")
            log.append(f"probe {key} {d}: {None if p is None else len(p)}")
            if p:
                prev, prev_date = {r["model_name"]: r for r in p}, d
                break
    top = []
    for r in cur[:n]:
        item = {"rank": r["rank"], "model": r["model_name"], "org": r.get("organization"),
                "score": round(score(r) or 0, 1), "lo": round(r.get("rating_lower") or r.get("score_ci_lower") or 0, 1),
                "hi": round(r.get("rating_upper") or r.get("score_ci_upper") or 0, 1), "votes": r.get("vote_count", r.get("session_count"))}
        if prev is not None:
            q = prev.get(r["model_name"])
            if q: item["d_rank"] = q["rank"] - r["rank"]; item["d_score"] = round((score(r) or 0) - (score(q) or 0), 1)
            else: item["new"] = True
        top.append(item)
    out.append({"key": key, "label": label, "config": config, "category": cat, "date": date, "prev_date": prev_date, "rows": top})

for a in ARENAS:
    try:
        run(*a)
    except Exception:
        log.append(a[0] + " ERROR " + traceback.format_exc()[-600:])
if out:
    data = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "attribution": "LMArena Leaderboard Dataset (CC BY 4.0)", "arenas": out}
    json.dump(data, open("data/latest.json", "w"), ensure_ascii=False, indent=1)
open("data/_log.txt", "w").write("\n".join(log) or "ok")
# --- temporary diagnostics
try:
    d = []
    for cfg in ("text_style_control", "text"):
        p = rows(cfg, "full", "\"category\"='overall' AND \"leaderboard_publish_date\">='2026-11-25' AND \"leaderboard_publish_date\"<='2026-12-14'")
        ds = sorted({r["leaderboard_publish_date"] for r in (p or [])})
        d.append(f"DIAG {cfg}: n={len(p or [])} dates={ds}")
    open("data/_log.txt", "a").write("\n" + "\n".join(d))
except Exception:
    open("data/_log.txt", "a").write("\nDIAG ERROR " + traceback.format_exc()[-400:])
