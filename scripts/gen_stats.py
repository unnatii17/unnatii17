#!/usr/bin/env python3
"""Generate animated GitHub stats SVGs (commit graph + live stats). stdlib only.

Usage:
  python scripts/gen_stats.py                 # real data (needs GH_TOKEN, GH_USER)
  python scripts/gen_stats.py --placeholder   # "waiting for first update" cards
  python scripts/gen_stats.py --demo          # fake data, ONLY for previewing the look
"""
import json, os, sys, math, random, urllib.request
from datetime import datetime, timedelta, timezone

OUT = "assets"
for i, a in enumerate(sys.argv):
    if a == "--out" and i + 1 < len(sys.argv):
        OUT = sys.argv[i + 1]
USER = os.environ.get("GH_USER", "unnatii17")
TOKEN = os.environ.get("GH_TOKEN", "")
FONT = 'font-family="Segoe UI,Helvetica,Arial,sans-serif"'
MONO = 'font-family="Consolas,Menlo,monospace"'
LANG_COLORS = {"JavaScript": "#f1e05a", "HTML": "#e34c26", "CSS": "#563d7c", "Python": "#3572A5",
               "Java": "#b07219", "TypeScript": "#3178c6", "Shell": "#89e051", "Dockerfile": "#384d54",
               "Jupyter Notebook": "#DA5B0B", "C++": "#f34b7d", "C": "#555555", "SCSS": "#c6538c"}
PALETTE = ["#22d3ee", "#a78bfa", "#f472b6", "#fbbf24", "#4ade80", "#fb923c", "#38bdf8"]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def api(url, data=None):
    req = urllib.request.Request(url, data=data)
    req.add_header("User-Agent", "stats-svg-generator")
    if TOKEN:
        req.add_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_calendar():
    q = ("query($l:String!){user(login:$l){contributionsCollection{contributionCalendar{"
         "totalContributions weeks{contributionDays{date contributionCount}}}}}}")
    d = api("https://api.github.com/graphql",
            json.dumps({"query": q, "variables": {"l": USER}}).encode())
    cal = d["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return cal["totalContributions"], [[(x["date"], x["contributionCount"]) for x in w["contributionDays"]] for w in cal["weeks"]]


def fetch_profile():
    u = api(f"https://api.github.com/users/{USER}")
    repos = api(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner")
    stars = sum(r.get("stargazers_count", 0) for r in repos)
    langs = {}
    for r in repos:
        if r.get("fork"):
            continue
        try:
            for k, v in api(r["languages_url"]).items():
                langs[k] = langs.get(k, 0) + v
        except Exception:
            pass
    return {"repos": u.get("public_repos", 0), "followers": u.get("followers", 0), "stars": stars, "langs": langs}


def analyse(total, weeks):
    days = [d for w in weeks for d in w]
    days.sort()
    today = datetime.now(timezone.utc).date().isoformat()
    days = [d for d in days if d[0] <= today]
    counts = [c for _, c in days]
    # current streak (today may still be empty -> start from yesterday)
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:
        i -= 1
    cur = 0
    while i >= 0 and counts[i] > 0:
        cur += 1
        i -= 1
    best_run = run = 0
    for c in counts:
        run = run + 1 if c > 0 else 0
        best_run = max(best_run, run)
    best_day = max(days, key=lambda d: d[1]) if days else ("", 0)
    wk = [sum(c for _, c in w if _ <= today) for w in weeks][-12:]
    wk_dates = [w[0][0] for w in weeks][-12:]
    return {"total": total, "last30": days[-30:], "cur": cur, "longest": best_run, "best": best_day,
            "week": sum(counts[-7:]), "weekly": wk, "weekly_dates": wk_dates}


def head(w, h, title, sub, grad="url(#tt)"):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0d1117"/><stop offset="1" stop-color="#141a2a"/></linearGradient>
<linearGradient id="tt" x1="0" x2="1"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#f472b6"/></linearGradient>
<linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#22d3ee" stop-opacity=".45"/><stop offset="1" stop-color="#22d3ee" stop-opacity="0"/></linearGradient>
<linearGradient id="ln" x1="0" x2="1"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#a78bfa"/></linearGradient>
<linearGradient id="bar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a78bfa"/><stop offset="1" stop-color="#22d3ee"/></linearGradient>
<filter id="gl" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
</defs>
<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="#0d1117" stroke="#21262d" stroke-width="1"/>
<text x="40" y="52" {FONT} font-size="22" font-weight="800" fill="{grad}">{esc(title)}</text>
<text x="40" y="74" {MONO} font-size="11" fill="#94a3b8">{esc(sub)}</text>
'''


def fade(begin, inner):
    return f'<g opacity="0"><animate attributeName="opacity" from="0" to="1" dur=".5s" begin="{begin:.2f}s" fill="freeze"/>{inner}</g>'


def placeholder(name, title, h):
    s = head(900, h, title, "waiting for the first automatic update")
    s += f'<text x="450" y="{h/2+8}" text-anchor="middle" {FONT} font-size="15" font-weight="600" fill="#e2e8f0">Repo → Actions tab → "Update Stats" → Run workflow</text>'
    s += f'<text x="450" y="{h/2+32}" text-anchor="middle" {MONO} font-size="11" fill="#64748b">after that this card refreshes every day by itself</text></svg>'
    open(os.path.join(OUT, name), "w").write(s)


def smooth(pts):
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        mx = (x0 + x1) / 2
        d += f" C{mx:.1f} {y0:.1f} {mx:.1f} {y1:.1f} {x1:.1f} {y1:.1f}"
    return d


def commit_svg(a, updated):
    W, H = 900, 400
    s = head(W, H, "Commit Activity", f"contributions per day · last 30 days · updated {updated} UTC")
    # KPI cards
    best_lbl = f'{a["best"][1]}' if a["best"][1] else "0"
    kp = [("Last 12 months", a["total"], "contributions", "#22d3ee"), ("Current streak", a["cur"], "days", "#fbbf24"),
          ("Longest streak", a["longest"], "days", "#4ade80"), ("Best day · 12 mo", best_lbl, a["best"][0] or "—", "#f472b6")]
    cw, gap = 194.5, 14
    for i, (lab, val, sub, col) in enumerate(kp):
        x = 40 + i * (cw + gap)
        inner = (f'<rect x="{x}" y="94" width="{cw}" height="78" rx="12" fill="{col}" fill-opacity=".07" stroke="{col}" stroke-opacity=".5"/>'
                 f'<text x="{x+16}" y="118" {MONO} font-size="11" fill="#94a3b8">{esc(lab)}</text>'
                 f'<text x="{x+16}" y="152" {FONT} font-size="32" font-weight="800" fill="{col}">{esc(val)}</text>'
                 f'<text x="{x+16+len(str(val))*19+6}" y="152" {MONO} font-size="11" fill="#94a3b8">{esc(sub)}</text>')
        s += fade(0.1 + i * 0.12, inner)
    # chart
    days = a["last30"]
    counts = [c for _, c in days]
    n = len(counts)
    ymax = max(4, max(counts) if counts else 4)
    ymax += ymax % 2
    x0, x1, yb, ht = 80, 860, 340, 120
    for k in range(3):
        y = yb - ht * k / 2
        s += (f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="#fff" stroke-opacity=".07" stroke-dasharray="3 5"/>'
              f'<text x="{x0-10}" y="{y+4:.1f}" text-anchor="end" {MONO} font-size="10.5" fill="#64748b">{int(ymax*k/2)}</text>')
    if n >= 2 and sum(counts) > 0:
        pts = [(x0 + i * (x1 - x0) / (n - 1), yb - c / ymax * ht) for i, c in enumerate(counts)]
        line = smooth(pts)
        s += f'<path d="{line} L{x1} {yb} L{x0} {yb} Z" fill="url(#ar)" opacity="0"><animate attributeName="opacity" from="0" to="1" dur="1s" begin="1.4s" fill="freeze"/></path>'
        s += (f'<path d="{line}" pathLength="1" fill="none" stroke="url(#ln)" stroke-width="2.6" stroke-linecap="round" filter="url(#gl)" stroke-dasharray="1" stroke-dashoffset="1">'
              f'<animate attributeName="stroke-dashoffset" from="1" to="0" dur="1.8s" begin=".5s" fill="freeze"/></path>')
        bi = counts.index(max(counts))
        for i, (px, py) in enumerate(pts):
            if counts[i] > 0:
                big = i == bi
                s += (f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{5 if big else 3.3}" fill="{"#f472b6" if big else "#fff"}" opacity="0">'
                      f'<animate attributeName="opacity" from="0" to="1" dur=".3s" begin="{0.5+1.8*i/(n-1):.2f}s" fill="freeze"/>'
                      f'<animate attributeName="r" values="{5 if big else 3.3};{8 if big else 5};{5 if big else 3.3}" dur="2.6s" begin="{2.5+i*.08:.2f}s" repeatCount="indefinite"/></circle>')
        bx, by = pts[bi]
        s += fade(2.2, f'<text x="{min(max(bx,x0+20),x1-20):.1f}" y="{by-14:.1f}" text-anchor="middle" {FONT} font-size="12" font-weight="800" fill="#f472b6">{counts[bi]}</text>')
    else:
        s += f'<text x="{(x0+x1)/2}" y="{yb-50}" text-anchor="middle" {FONT} font-size="14" fill="#94a3b8">No contributions in the last 30 days — time to ship something 🚀</text>'
    for i in range(0, n, 5):
        dt = datetime.strptime(days[i][0], "%Y-%m-%d")
        px = x0 + i * (x1 - x0) / max(1, n - 1)
        s += f'<text x="{px:.1f}" y="364" text-anchor="middle" {MONO} font-size="10.5" fill="#64748b">{dt.strftime("%b %d")}</text>'
    s += f'<text x="{W-40}" y="{H-12}" text-anchor="end" {MONO} font-size="9.5" fill="#475569">GitHub contribution calendar · commits, PRs, issues &amp; reviews</text></svg>'
    return s


def stats_svg(a, p, updated):
    W, H = 900, 360
    s = head(W, H, "Live GitHub Stats", f"auto-updated daily · {updated} UTC", "url(#tt)")
    s += f'<line x1="340" x2="340" y1="100" y2="{H-30}" stroke="#fff" stroke-opacity=".08"/><line x1="640" x2="640" y1="100" y2="{H-30}" stroke="#fff" stroke-opacity=".08"/>'
    # languages donut
    langs = sorted(p["langs"].items(), key=lambda kv: -kv[1])
    tot = sum(v for _, v in langs) or 1
    top = langs[:5]
    other = sum(v for _, v in langs[5:])
    if other:
        top.append(("Other", other))
    s += f'<text x="40" y="104" {MONO} font-size="11" font-weight="700" fill="#94a3b8" letter-spacing="2">TOP LANGUAGES</text>'
    cx, cy, r = 120, 210, 56
    C = 2 * math.pi * r
    gap = 5 if len(top) > 1 else 0
    s += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#fff" stroke-opacity=".05" stroke-width="22"/>'
    acc = 0.0
    for k, (nm, v) in enumerate(top):
        col = LANG_COLORS.get(nm, PALETTE[k % len(PALETTE)]) if nm != "Other" else "#64748b"
        L = max(1, C * v / tot - gap)
        s += (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{col}" stroke-width="22" transform="rotate({acc/tot*360-90:.2f} {cx} {cy})" '
              f'stroke-dasharray="0 {C:.1f}"><animate attributeName="stroke-dasharray" from="0 {C:.1f}" to="{L:.1f} {C-L:.1f}" dur=".8s" begin="{.3+k*.25:.2f}s" fill="freeze"/></circle>')
        s += fade(.8 + k * .15, f'<rect x="215" y="{150+k*24}" width="10" height="10" rx="3" fill="{col}"/><text x="231" y="{159+k*24}" {FONT} font-size="12.5" font-weight="600" fill="#e2e8f0">{esc(nm)}</text>'
                                 f'<text x="325" y="{159+k*24}" text-anchor="end" {MONO} font-size="11.5" fill="#94a3b8">{v*100/tot:.0f}%</text>')
        acc += v
    if not langs:
        s += f'<text x="120" y="214" text-anchor="middle" {MONO} font-size="11" fill="#64748b">no data</text>'
    s += f'<text x="{cx}" y="{cy+5}" text-anchor="middle" {FONT} font-size="16" font-weight="800" fill="#fff">{len(langs)}</text><text x="{cx}" y="{cy+20}" text-anchor="middle" {MONO} font-size="9" fill="#94a3b8">LANGS</text>'
    # weekly bars
    s += f'<text x="360" y="104" {MONO} font-size="11" font-weight="700" fill="#94a3b8" letter-spacing="2">LAST 12 WEEKS</text>'
    wk = a["weekly"]
    mx = max(4, max(wk) if wk else 4)
    bw, bx0, yb, ht = 16, 366, 300, 140
    for i, v in enumerate(wk):
        h = max(2, v / mx * ht)
        x = bx0 + i * 22
        s += (f'<rect x="{x}" y="{yb}" width="{bw}" height="0" rx="4" fill="url(#bar)"><animate attributeName="height" from="0" to="{h:.1f}" dur=".7s" begin="{.3+i*.07:.2f}s" fill="freeze"/>'
              f'<animate attributeName="y" from="{yb}" to="{yb-h:.1f}" dur=".7s" begin="{.3+i*.07:.2f}s" fill="freeze"/></rect>')
        if v:
            s += fade(1 + i * .07, f'<text x="{x+bw/2}" y="{yb-h-6:.1f}" text-anchor="middle" {MONO} font-size="9.5" fill="#cbd5e1">{v}</text>')
        if i % 3 == 0:
            dt = datetime.strptime(a["weekly_dates"][i], "%Y-%m-%d")
            s += f'<text x="{x+bw/2}" y="{yb+16}" text-anchor="middle" {MONO} font-size="9.5" fill="#64748b">{dt.strftime("%b %d")}</text>'
    # KPIs
    kp = [("Repositories", p["repos"], "#22d3ee"), ("Stars earned", p["stars"], "#fbbf24"),
          ("Followers", p["followers"], "#f472b6"), ("This week", a["week"], "#4ade80")]
    for i, (lab, val, col) in enumerate(kp):
        y = 112 + i * 54
        s += fade(.4 + i * .15, f'<text x="664" y="{y+26}" {FONT} font-size="30" font-weight="800" fill="{col}">{val}</text>'
                                f'<text x="664" y="{y+44}" {MONO} font-size="11" fill="#94a3b8">{lab}</text>'
                                f'<circle cx="850" cy="{y+22}" r="4" fill="{col}"><animate attributeName="opacity" values="1;.25;1" dur="2.2s" begin="{i*.4}s" repeatCount="indefinite"/></circle>')
    return s + "</svg>"


def demo_data():
    random.seed(11)
    weeks, d0 = [], datetime.now(timezone.utc).date() - timedelta(days=364)
    for w in range(53):
        weeks.append([((d0 + timedelta(days=w * 7 + k)).isoformat(), max(0, int(random.gauss(2.2, 2.6)))) for k in range(7)])
    total = sum(c for wk in weeks for _, c in wk)
    p = {"repos": 4, "followers": 12, "stars": 7, "langs": {"JavaScript": 52000, "CSS": 18000, "HTML": 9000, "Python": 14000, "Dockerfile": 1500}}
    return total, weeks, p


def main():
    os.makedirs(OUT, exist_ok=True)
    if "--placeholder" in sys.argv:
        placeholder("commit-graph.svg", "Commit Activity", 400)
        placeholder("activity-stats.svg", "Live GitHub Stats", 360)
        return
    if "--demo" in sys.argv:
        total, weeks, p = demo_data()
    else:
        total, weeks = fetch_calendar()
        p = fetch_profile()
    a = analyse(total, weeks)
    updated = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M")
    open(os.path.join(OUT, "commit-graph.svg"), "w").write(commit_svg(a, updated))
    open(os.path.join(OUT, "activity-stats.svg"), "w").write(stats_svg(a, p, updated))
    print("ok:", a["total"], "contributions;", a["cur"], "day streak")


if __name__ == "__main__":
    main()
