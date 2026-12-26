"""Draws the profile README graphics from GitHub data. Standard library only.

Usage: GITHUB_TOKEN=... python scripts/build_profile.py
Stops without writing anything if a request fails, so a bad run never replaces good graphics.
"""
import json, math, os, random, urllib.error, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

USER = "andrewsemtetteh"
OUT = Path(__file__).resolve().parent.parent / "assets"
PRIVATE = OUT.parent / "data" / "private.json"
OFFICIAL = OUT.parent / "data" / "contributions.json"
# Private repos that may be named in public. Every other private repo is only ever called "private".
NAMED = {"oraduku", "timer", "utilkits", "AshesiCreatives", "Pray", "sems", "magiccut", "MyPortfolio", "kodanse", "semsterapp", "Nottaflow", "vasemti"}
PER_WINDOW, SHOWN = 5, 20  # commits per lit window, and buildings in the banner
# Flutter generates these files for every project, so they are not counted as written code.
GENERATED = {"C++", "CMake", "Swift", "C", "Kotlin", "Objective-C"}
FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'
MONO = 'ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace'

DARK = dict(name="dark", sky0="#050505", sky1="#34349a", panel="#0b0b0e", line="#26262e", fg="#ffffff",
            mute="#a3a3ad", wall="#0e0e14", wall2="#15151c", off="#25252f", ground="#050507", orb="#ffffff",
            accent="#8f8fff",
            lang={"TypeScript": "#7c7cff", "JavaScript": "#ffd84d", "PHP": "#d08cff", "Dart": "#2fd6c3",
                  "Python": "#ff9f5a", "Jupyter Notebook": "#ff6b7d", "CSS": "#f48fd0", "HTML": "#ff7d4d",
                  "PLpgSQL": "#8bd17c"}, other="#8d94b8")


def api(path, token=None):
    token = token or os.environ.get("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-readme"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urllib.request.urlopen(urllib.request.Request("https://api.github.com/" + path, headers=headers), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 409:  # empty repository
            return []
        raise


def pages(path, token=None):
    out, n = [], 1
    while True:
        batch = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={n}", token)
        out += batch
        if len(batch) < 100:
            return out
        n += 1


def detail(r, token=None):
    times = [c["commit"]["author"]["date"] for c in pages(f"repos/{r['full_name']}/commits?author={USER}", token)]
    return dict(name=r["name"], lang=r["language"], created=r["created_at"], pushed=r["pushed_at"], live=bool(r["homepage"]) and not r["private"],
                private=r["private"], times=times, bytes=api(f"repos/{r['full_name']}/languages", token) or {})


def fetch(repos, token=None):
    with ThreadPoolExecutor(8) as ex:
        return [r for r in ex.map(lambda r: detail(r, token), repos) if r["times"]]


def private_repos(public):
    """Private repos: dates, languages and commit times, never code or messages.

    PROFILE_TOKEN (a token that can read private repos) refreshes the saved file. Without it, or if it
    has expired, the saved file is used. That file is public, so it only names repos the page shows.
    """
    token = os.environ.get("PROFILE_TOKEN")
    if token:
        try:
            listed = pages("user/repos?visibility=private", token)
            found = fetch([r for r in listed if not r["fork"]], token)
            both = public + found
            shown = sorted(both, key=lambda r: r["pushed"], reverse=True)[:7]  # the departures table
            keep = {id(r) for r in shown if r["name"] in NAMED}
            for r in found:
                r["name"] = r["name"] if id(r) in keep else "private"
            PRIVATE.parent.mkdir(exist_ok=True)
            owned = sum(r["owner"]["login"] == USER for r in listed)
            PRIVATE.write_text(f'{{"owned": {owned}, "repos": [\n' + ",\n".join(json.dumps(r) for r in sorted(found, key=lambda r: r["created"])) + "\n]}\n", encoding="utf-8", newline="\n")
        except OSError as e:  # the message is left out so logs never name a private repo
            print("Could not refresh private repos, using saved data:", type(e).__name__)
    return json.loads(PRIVATE.read_text(encoding="utf-8")) if PRIVATE.exists() else dict(owned=0, repos=[])


def load():
    public = fetch([r for r in pages(f"users/{USER}/repos") if not r["fork"] and r["name"] != USER])
    private = private_repos(public)
    repos = public + private["repos"]
    for r in repos:
        r["times"] = [datetime.fromisoformat(d.replace("Z", "+00:00")) for d in r["times"]]
    return repos, private["owned"]


def calendar():
    """GitHub's own contributions per day. It reports zero while the profile is private, so the saved copy is used then."""
    query = '{user(login:"%s"){contributionsCollection{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}' % USER
    try:
        req = urllib.request.Request("https://api.github.com/graphql", data=json.dumps({"query": query}).encode(),
                                     headers={"Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", ""), "User-Agent": "profile-readme"})
        with urllib.request.urlopen(req, timeout=30) as r:
            weeks = json.load(r)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        days = {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}
        if sum(days.values()):
            OFFICIAL.write_text(json.dumps(days, indent=0) + "\n", encoding="utf-8", newline="\n")
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return json.loads(OFFICIAL.read_text(encoding="utf-8")) if OFFICIAL.exists() else {}


def weather():
    """Current weather in Accra from Open-Meteo (no key needed). None if the service is down."""
    try:
        with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?latitude=5.6&longitude=-0.19"
                                    "&current=temperature_2m,weather_code,cloud_cover", timeout=20) as r:
            c = json.load(r)["current"]
        code = c["weather_code"]
        kind = ("storm" if code >= 95 else "rain" if 51 <= code <= 82 else "haze" if code in (45, 48)
                else "cloudy" if c["cloud_cover"] >= 60 else "partly cloudy" if c["cloud_cover"] >= 25 else "clear")
        return dict(kind=kind, temp=round(c["temperature_2m"]))
    except (OSError, KeyError, ValueError):
        return None


WEATHER = None
REPO_COUNT = 0  # repos the account owns, the same number GitHub shows
CALENDAR = {}  # contributions per day as counted by GitHub, when available
JOINED = None  # when the GitHub account was created


def text(x, y, s, size, fill, weight=400, anchor="start", extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" {extra}>{escape(str(s))}</text>'


def svg(w, h, label, body, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">'
            f"<style>text{{font-family:{FONT}}}.m{{font-family:{MONO}}}{css}"
            f"@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>")


def panel(w, h, t):
    return f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="16" fill="{t["panel"]}" stroke="{t["line"]}" stroke-width="2"/>'


def city(repos, t, phone=False):
    W, H, base = (640, 400, 372) if phone else (1200, 404, 376)
    side, orb = (40, 580) if phone else (90, 1090)
    newest = max(repos, key=lambda r: r["pushed"])
    top = [r for r in sorted(repos, key=lambda r: -len(r["times"])) if r is not newest][:SHOWN - 1]
    order = top[4:]
    random.Random(5).shuffle(order)
    for spot, r in zip((11, 13, 15, 6), top[:4]):
        order.insert(spot, r)
    order.append(newest)
    lit = lambda r: math.ceil(len(r["times"]) / PER_WINDOW)
    cols = lambda n: 1 if n <= 2 else 2 if n <= 8 else 3 if n <= 45 else math.ceil(n / 15)
    widths = [cols(lit(r)) * 15 + 9 for r in order]
    gap = min(16, (W - side - sum(widths)) / max(1, len(order) - 1))
    k = 1.0
    if gap < 3:  # many repos: shrink the whole skyline to fit
        gap = 3
        k = (W - side) / (sum(widths) + gap * (len(order) - 1))
    span = sum(widths) + gap * (len(order) - 1)
    b = [f'<defs><linearGradient id="s" x2="0" y2="1"><stop stop-color="{t["sky0"]}"/><stop offset="1" stop-color="{t["sky1"]}"/></linearGradient>'
         f'<clipPath id="c"><rect width="{W}" height="{H}" rx="18"/></clipPath></defs><g clip-path="url(#c)"><rect width="{W}" height="{H}" fill="url(#s)"/>']
    dark, kind = t["name"] == "dark", WEATHER["kind"] if WEATHER else "clear"
    b.append(f'<defs><radialGradient id="n1"><stop stop-color="#b14dff" stop-opacity="{.5 if dark else .22}"/><stop offset="1" stop-color="#b14dff" stop-opacity="0"/></radialGradient>'
             f'<radialGradient id="n2"><stop stop-color="#23c8ff" stop-opacity="{.36 if dark else .25}"/><stop offset="1" stop-color="#23c8ff" stop-opacity="0"/></radialGradient>'
             '<linearGradient id="pl" x2="1" y2="1"><stop stop-color="#ff9be8"/><stop offset=".55" stop-color="#8f6bff"/><stop offset="1" stop-color="#3a2a9c"/></linearGradient>'
             f'<linearGradient id="nm"><stop stop-color="{"#5fe3ff" if dark else "#0a7fb0"}"/><stop offset=".5" stop-color="{"#a99bff" if dark else "#5b4be8"}"/><stop offset="1" stop-color="{"#ff86dc" if dark else "#c0329a"}"/></linearGradient>'
             '<clipPath id="pc"><circle r="46"/></clipPath></defs>'
             f'<ellipse cx="{orb-60}" cy="110" rx="380" ry="190" fill="url(#n1)"/><ellipse cx="{W*.42:.0f}" cy="230" rx="420" ry="170" fill="url(#n2)"/>')
    if dark:
        rnd = random.Random(7)  # fixed seed: the same sky every run
        for i in range(190 if kind in ("clear", "partly cloudy") else 50):
            sx, sy = rnd.randrange(W), rnd.randrange(270)
            if sx < (520 if phone else 760) and sy < 175:  # keep stars away from the name
                continue
            b.append(f'<circle class="t{i%4}" cx="{sx}" cy="{sy}" r="{.7+(i%3)*.5:.2f}" fill="#fff" opacity=".7"/>')
        b.append(f'<path class="shoot" d="M{W*.62:.0f} 30l-70 26" stroke="#fff" stroke-width="2" stroke-linecap="round"/>')
    ps = .72 if phone else 1.15
    b.append(f'<g transform="translate({orb-(8 if phone else 20)} {64 if phone else 96}) scale({ps}) rotate(-16)"><path d="M-78 0A78 19 0 0 1 78 0" fill="none" stroke="{"#7fe9ff" if dark else "#4a8fd0"}" stroke-width="4" opacity=".6"/>'
             '<circle r="46" fill="url(#pl)"/><g clip-path="url(#pc)" fill="#fff" opacity=".2"><rect x="-50" y="-27" width="100" height="6"/><rect x="-50" y="-9" width="100" height="10"/><rect x="-50" y="16" width="100" height="5"/></g>'
             f'<path d="M-78 0A78 19 0 0 0 78 0" fill="none" stroke="{"#7fe9ff" if dark else "#4a8fd0"}" stroke-width="4"/></g>')
    clouds = {"clear": 0, "partly cloudy": 2, "haze": 4}.get(kind, 5)
    for i, (x, y) in enumerate((((330, 200), (480, 165), (60, 190), (200, 170), (540, 225)) if phone else ((820, 70), (690, 165), (930, 150), (560, 190), (300, 200)))[:clouds]):
        b.append(f'<g class="cloud" style="animation-delay:-{i*9}s" fill="{"#8c8fc4" if dark else "#ffffff"}" opacity="{.5 if dark else .92}"><rect x="{x}" y="{y}" width="96" height="22" rx="11"/><circle cx="{x+36}" cy="{y}" r="17"/><circle cx="{x+60}" cy="{y+3}" r="13"/></g>')
    b.append(f'<rect y="{base}" width="{W}" height="{H-base}" fill="{t["ground"]}"/>')
    b.append(f'<g transform="translate({(W-span*k)/2:.1f} {base}) scale({k:.3f})">')
    x, i = 0, 0
    for r, w in zip(order, widths):
        n, shown = len(r["times"]), lit(r)
        c = cols(shown)
        floors = math.ceil(shown / c)
        h = floors * 17 + 12
        col = t["lang"].get(r["lang"], t["other"])
        b.append(f'<rect x="{x:.1f}" y="{-h}" width="{w}" height="{h}" fill="{t["wall"] if i%2 else t["wall2"]}"/><rect x="{x:.1f}" y="{-h}" width="{w}" height="3" fill="{col}"/>')
        for j in range(floors * c):
            on = j < shown
            cls = f' class="t{(j*7+i)%4}"' if on and (j * 5 + i) % 6 == 0 else ""
            b.append(f'<rect{cls} x="{x+7+j%c*15:.1f}" y="{-(j//c)*17-18}" width="10" height="11" rx="1.5" fill="{col if on else t["off"]}"/>')
        if r is newest:
            m, top, jib = x + w + 5, -max(h + 46, 120), -72
            b.append(f'<g stroke="{t["accent"]}" stroke-width="3" fill="none"><path d="M{m:.1f} 0V{top}M{m+20:.1f} {top+14}H{m+jib:.1f}M{m:.1f} {top}L{m+jib:.1f} {top+14}M{m:.1f} {top}L{m+20:.1f} {top+14}"/>'
                     f'<g class="hook" style="transform-origin:{m-48:.1f}px {top+14}px"><path d="M{m-48:.1f} {top+14}v20"/><rect x="{m-55:.1f}" y="{top+34}" width="14" height="9" fill="{t["accent"]}" stroke="none"/></g></g>')
            label = "now building: " + r["name"]
            right = min(m + 20 + len(label) * 4 / k, span + (W - span * k) / 2 / k - 14 / k)  # keep the label inside the picture
            b.append(text(right, 21 / k if phone else top - 12, label, round(20 / k) if phone else 16, t["accent"], 600, "end"))
        x += w + gap
        i += 1
    b.append("</g>")
    total = sum(len(r["times"]) for r in repos)
    if kind in ("rain", "storm"):
        drops = random.Random(3)
        for i in range(45 if phone else 90):
            b.append(f'<path class="rain" style="animation-delay:-{drops.random():.2f}s" d="M{drops.randrange(W + 110)} -20l-6 22" stroke="{"#8fd8ff" if dark else "#4a7fd0"}" stroke-width="1.6" opacity=".55"/>')
    if kind == "storm":
        b.append(f'<path class="bolt" d="M{W*.66:.0f} 90l-20 46h18l-14 44 42-60h-20l16-30z" fill="#ffe86b"/>')
    if kind == "haze":
        b.append(f'<rect y="{base-90}" width="{W}" height="90" fill="#fff" opacity=".14"/>')
    sky = f'ACCRA {WEATHER["temp"]}°C, {kind.upper()}' if WEATHER else "ACCRA, GHANA"
    if phone:
        b.append(text(29, 164, sky, 20, t["fg"], 600, extra='class="m"'))
    else:
        b.append(text(50, 168, sky, 17, t["fg"], 600, extra='class="m"'))
    if phone:
        b += [text(28, 66, "ANDREW SEM TETTEH", 44, "url(#nm)", 800), text(29, 100, "CREATIVE TECHNOLOGIST / BUILDER", 22, t["accent"], 600, extra='class="m"'),
              text(29, 132, f"{REPO_COUNT} repos, {total:,} commits", 22, t["mute"]), "</g>"]
    else:
        b += [text(48, 78, "ANDREW SEM TETTEH", 50, "url(#nm)", 800, extra='letter-spacing="-.5"'),
              text(50, 110, "CREATIVE TECHNOLOGIST / BUILDER / EXPLORER", 18, t["accent"], 600, extra='class="m"'),
              text(50, 138, f"{REPO_COUNT} repos, {total:,} commits. One lit window per {PER_WINDOW} commits.", 17, t["mute"]), "</g>"]
    css = ("@keyframes tw{0%,100%{opacity:1}50%{opacity:.55}}" + "".join(f".t{q}{{animation:tw {3+q*1.3:.1f}s ease-in-out -{q*1.1:.1f}s infinite}}" for q in range(4)) +
           "@keyframes sw{0%,100%{transform:rotate(-7deg)}50%{transform:rotate(7deg)}}.hook{animation:sw 4s ease-in-out infinite}"
           "@keyframes dr{0%,100%{transform:translateX(-24px)}50%{transform:translateX(24px)}}.cloud{animation:dr 40s ease-in-out infinite}"
           "@keyframes ra{from{transform:translate(0,0)}to{transform:translate(-110px,400px)}}.rain{animation:ra 1s linear infinite}"
           "@keyframes bo{0%,91%,95%,100%{opacity:0}92%,94%,97%{opacity:.9}}.bolt{animation:bo 7s linear infinite}"
           "@keyframes sh{0%{opacity:0;transform:translate(120px,-44px)}4%{opacity:1}9%,100%{opacity:0;transform:translate(-160px,60px)}}.shoot{opacity:0;animation:sh 11s linear infinite}")
    return svg(W, H, f"Andrew Sem Tetteh. A city skyline of the {SHOWN} busiest of {REPO_COUNT} repos, with one lit window per {PER_WINDOW} commits, {total} commits in all. Now building {newest['name']}.", "".join(b), css)


def languages(repos, t):
    W, H = 600, 430
    c = Counter()
    for r in repos:
        for l, n in r["bytes"].items():
            if l not in GENERATED:
                c[l] += n
    total = sum(c.values())
    top = c.most_common(6)
    rest = total - sum(n for _, n in top)
    items = top + ([("Other", rest)] if rest else [])
    raw = [n / total * 100 for _, n in items]
    share = [int(v) for v in raw]  # largest remainder, so the windows add up to exactly 100
    for q in sorted(range(len(raw)), key=lambda q: raw[q] - share[q], reverse=True)[:100 - sum(share)]:
        share[q] += 1
    b = [panel(W, H, t), text(32, 52, "What it's built from", 25, t["fg"], 700), text(32, 80, "Each window is 1% of my code", 18, t["mute"])]
    seq = [q for q, s in enumerate(share) for _ in range(s)]
    b.append(f'<rect x="32" y="104" width="266" height="294" rx="6" fill="{t["wall2"]}"/>')
    for j, q in enumerate(seq):
        col = t["lang"].get(items[q][0], t["other"])
        b.append(f'<rect class="w{j*7%10}" x="{43+j%10*25}" y="{114+j//10*28}" width="19" height="21" rx="2.5" fill="{col}"/>')
    for q, (l, _) in enumerate(items):
        y = 126 + q * 41
        b += [f'<rect x="324" y="{y-14}" width="16" height="17" rx="2.5" fill="{t["lang"].get(l, t["other"])}"/>',
              text(352, y, l.replace("Jupyter Notebook", "Jupyter"), 20, t["fg"], 500), text(568, y, f"{share[q]}%" if share[q] else "<1%", 20, t["mute"], 500, "end")]
    return svg(W, H, "Languages by share of code: " + ", ".join(f"{l} {s}%" for (l, _), s in zip(items, share)), "".join(b),
               "@keyframes tw{0%,100%{opacity:1}50%{opacity:.5}}.w0{animation:tw 4s ease-in-out infinite}.w3{animation:tw 5.5s ease-in-out -2s infinite}")


def clock(repos, t):
    W, H, cx, cy, r0 = 600, 430, 190, 258, 52
    h = Counter(d.astimezone(timezone.utc).hour for r in repos for d in r["times"])  # Accra is UTC+0
    total, peak = sum(h.values()), max(h.values())
    top = max(range(24), key=lambda q: h[q])
    night = round(100 * sum(h[q] for q in (20, 21, 22, 23, 0, 1, 2, 3)) / total)
    name = lambda q: f"{q%12 or 12} {'am' if q < 12 else 'pm'}"
    b = [panel(W, H, t), text(32, 52, "When the lights are on", 25, t["fg"], 700), text(32, 80, "My commits by hour of the day, Accra time", 18, t["mute"])]
    for q in range(24):
        a = math.radians(q * 15 - 90)
        x, y = math.cos(a), math.sin(a)
        late = q >= 20 or q < 4
        ln = 4 + 66 * h[q] / peak
        b.append(f'<path d="M{cx+x*r0:.1f} {cy+y*r0:.1f}L{cx+x*(r0+70):.1f} {cy+y*(r0+70):.1f}" stroke="{t["off"]}" stroke-width="9" stroke-linecap="round"/>')
        b.append(f'<path d="M{cx+x*r0:.1f} {cy+y*r0:.1f}L{cx+x*(r0+ln):.1f} {cy+y*(r0+ln):.1f}" stroke="{t["accent"] if late else t["mute"]}" stroke-width="9" stroke-linecap="round"/>')
    for q, dx, dy in ((0, 0, -132), (6, 148, 6), (12, 0, 148), (18, -148, 6)):
        b.append(text(cx + dx, cy + dy, f"{q:02d}", 17, t["mute"], 500, "middle"))
    b += [text(368, 206, f"{night}%", 58, t["accent"], 700), text(370, 236, "of my commits land", 19, t["fg"]), text(370, 261, "between 8 pm and 4 am", 19, t["fg"]),
          text(370, 312, name(top), 32, t["fg"], 700), text(370, 338, "is my busiest hour", 19, t["mute"])]
    return svg(W, H, f"Commits by hour. {night}% land between 8 pm and 4 am. Busiest hour: {name(top)}.", "".join(b))


def records(repos, t, phone=False):
    W, H = (600, 872) if phone else (1212, 430)
    parts = [languages(repos, t), clock(repos, t)]
    labels = [q.split('aria-label="')[1].split('"')[0] for q in parts]
    spots = ((0, 0), (0, 442)) if phone else ((0, 0), (612, 0))
    body = "".join(q.replace("<svg ", f'<svg x="{x}" y="{y}" width="600" height="430" ', 1) for q, (x, y) in zip(parts, spots))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{" ".join(labels)}">{body}</svg>')


def activity(repos, t, phone=False):
    W, H = (680, 880) if phone else (1200, 470)
    c = Counter((d.year, d.month) for r in repos for d in r["times"])
    now = datetime.now(timezone.utc)
    months, y, m = [], now.year, now.month
    for _ in range(24):
        months.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    months.reverse()
    peak = max([c[q] for q in months] + [1])
    b = [panel(W, H, t), text(36, 54, "Latest departures", 25, t["fg"], 700)]
    for x, s, a in ((36, "LAST PUSH", "start"), (170, "REPO", "start"), (424, "LANGUAGE", "start"), (640, "COMMITS", "end")):
        b.append(text(x, 92, s, 14, t["mute"], 600, a, 'letter-spacing="1"'))
    for i, r in enumerate(sorted(repos, key=lambda r: r["pushed"], reverse=True)[:7]):
        yy = 106 + i * 47
        d = datetime.fromisoformat(r["pushed"].replace("Z", "+00:00"))
        nm = r["name"] if len(r["name"]) <= 22 else r["name"][:21] + "…"
        b.append(f'<g><rect x="28" y="{yy}" width="624" height="41" rx="6" fill="{t["wall2"]}"/>'
                 + text(40, yy + 27, f"{d.day:02d} {d:%b %y}".upper(), 17, t["accent"], 600, extra='class="m"') + text(170, yy + 27, nm, 18, t["fg"], 600, extra='class="m"')
                 + f'<rect x="424" y="{yy+13}" width="13" height="15" rx="2" fill="{t["lang"].get(r["lang"], t["other"])}"/>' + text(446, yy + 27, (r["lang"] or "Mixed").replace("Jupyter Notebook", "Jupyter"), 17, t["mute"])
                 + text(638, yy + 27, len(r["times"]), 18, t["fg"], 600, "end", 'class="m"') + "</g>")
    b.append(f'<g transform="translate({-664 if phone else 0} {440 if phone else 0})">' + text(700, 54, "Commits by month", 25, t["fg"], 700))
    base, step = 396, 19.4
    b.append(f'<path d="M700 {base+.5}H1166" stroke="{t["line"]}" stroke-width="2"/>')
    for i, q in enumerate(months):
        x, hh = 701 + i * step, 270 * c[q] / peak
        if c[q]:
            b.append(f'<rect x="{x:.1f}" y="{base-hh:.1f}" width="14" height="{hh:.1f}" rx="2.5" fill="{t["lang"]["TypeScript"]}"/>')
        if c[q] == peak:
            b.append(text(x + 7, base - hh - 9, c[q], 17, t["fg"], 700, "middle"))
        if i % 6 == 0 or i == 23:
            b.append(text(x + 7, base + 25, f"{datetime(q[0], q[1], 1):%b %y}", 16, t["mute"], 400, "start" if i == 0 else "end" if i == 23 else "middle"))
    b.append("</g>")
    return svg(W, H, f"Most recently updated repos, and commits by month over the last 24 months, peaking at {peak}.", "".join(b))


def terminal(repos, t, phone=False):
    W, size, lh = (640, 21, 31) if phone else (1200, 21, 32)
    langs = Counter()
    for r in repos:
        for l, n in r["bytes"].items():
            if l not in GENERATED:
                langs[l] += n
    recent = sorted(repos, key=lambda r: r["pushed"], reverse=True)
    live = [r["name"] + "/" for r in repos if r["live"]]
    lines = [("$", "whoami"), ("", "Andrew Sem Tetteh"),
             ("$", "cat role.txt"), ("", "builder and creative technologist"),
             ("$", "ls live-sites/"), ("a", "  ".join(live)),
             ("$", "git log --latest"), ("a", f'{recent[0]["name"]}, {datetime.fromisoformat(recent[0]["pushed"].replace("Z", "+00:00")):%d %b %Y}'),
             ("$", "languages --top 3"), ("", ", ".join(l for l, _ in langs.most_common(3))),
             ("$", "uptime"), ("", f"on GitHub since {JOINED.day} {JOINED:%B %Y}")]
    H = 76 + len(lines) * lh + lh + 14
    if not phone:  # two columns on wide screens
        H = 76 + 7 * lh + 10
    b = [f'<defs><linearGradient id="g"><stop stop-color="#23c8ff"/><stop offset=".5" stop-color="{t["accent"]}"/><stop offset="1" stop-color="#ff5fc8"/></linearGradient></defs>'
         f'<rect x="1.5" y="1.5" width="{W-3}" height="{H-3}" rx="16" fill="{t["panel"]}" stroke="url(#g)" stroke-width="3"/><path d="M3 46H{W-3}" stroke="{t["line"]}" stroke-width="2"/>']
    b += [f'<circle cx="{28+q*24}" cy="25" r="7" fill="{c}"/>' for q, c in enumerate(("#ff5f57", "#febc2e", "#28c840"))]
    b.append(text(W / 2, 31, "andrew@studio: ~", 17, t["mute"], 400, "middle", 'class="m"'))
    end = (28, 0)
    for q, (mark, line) in enumerate(lines):
        x, y = (28, 82 + q * lh) if phone or q < 6 else (620, 82 + (q - 6) * lh)
        if mark == "$":
            b.append(text(x, y, "$", size, "#ff5fc8" if t["name"] == "dark" else "#c0329a", 700, extra='class="m"') + text(x + 24, y, line, size, t["fg"], 600, extra='class="m"'))
        else:
            b.append(text(x, y, line, size, t["accent"] if mark else t["mute"], extra='class="m"'))
        end = (x, y + lh)
    b.append(text(end[0], end[1], "$", size, "#ff5fc8", 700, extra='class="m"') + f'<rect class="cur" x="{end[0]+24}" y="{end[1]-17}" width="12" height="21" fill="{t["accent"]}"/>')
    return svg(W, H, "Terminal. " + " ".join(l + "." for _, l in lines), "".join(b), "@keyframes cu{0%,49%{opacity:1}50%,100%{opacity:0}}.cur{animation:cu 1.1s linear infinite}")


def playing(repos, t, phone=False):
    W, H = (640, 420) if phone else (1200, 260)
    r = max(repos, key=lambda q: q["pushed"])
    col = t["lang"].get(r["lang"], t["other"])
    n = 26 if phone else 52
    today = datetime.now(timezone.utc).date()
    c = Counter((today - d.astimezone(timezone.utc).date()).days // 7 for q in repos for d in q["times"])
    weeks = [c[n - 1 - q] for q in range(n)]
    peak = max(weeks + [1])
    b = [f'<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="{"#1b1036" if t["name"] == "dark" else "#efe9ff"}"/><stop offset=".6" stop-color="{t["panel"]}"/><stop offset="1" stop-color="{"#0b2433" if t["name"] == "dark" else "#e2f6ff"}"/></linearGradient>'
         f'<linearGradient id="eq" x2="{W}" gradientUnits="userSpaceOnUse"><stop stop-color="#23c8ff"/><stop offset=".6" stop-color="{t["accent"]}"/><stop offset="1" stop-color="#ff5fc8"/></linearGradient></defs>'
         f'<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="16" fill="url(#bg)" stroke="{t["line"]}" stroke-width="2"/>']
    seed = sum(ord(ch) * (q + 3) for q, ch in enumerate(r["name"]))  # pixel cover art, unique to the repo name
    b.append('<rect x="28" y="28" width="204" height="204" rx="10" fill="#0a0a16"/>')
    for y in range(8):
        for x in range(4):
            seed = (seed * 1103515245 + 12345) % 2 ** 31
            if (seed >> 16) % 100 < 56:
                f = (col, "#ff5fc8", "#23c8ff", "#ffffff")[(seed >> 8) % 4]
                b += [f'<rect x="{42+v*22}" y="{42+y*22}" width="20" height="20" rx="2" fill="{f}"/>' for v in (x, 7 - x)]
    x0 = 262
    b += [text(x0, 62, "NOW PLAYING", 18, t["accent"], 700, extra='class="m" letter-spacing="3"'), text(x0, 112, r["name"], 46, t["fg"], 800),
          text(x0, 146, f'{r["lang"] or "Mixed"}, {len(r["times"])} commits', 22, t["mute"])]
    ex, base, top, step = (28, 366, 110, 22.6) if phone else (560, 200, 150, 11.8)
    for q, v in enumerate(weeks):
        h = 7 + (top - 7) * v / peak
        b.append(f'<rect class="q{q%5}" style="transform-origin:0 {base}px" x="{ex+q*step:.1f}" y="{base-h:.1f}" width="{step*.66:.1f}" height="{h:.1f}" rx="2" fill="url(#eq)"/>')
    b.append(text(ex, base + 28, f"Every bar is a week of my commits, last {n} weeks", 18, t["mute"]))
    return svg(W, H, f'Now playing: {r["name"]}, {r["lang"]}, {len(r["times"])} commits. Equalizer bars show my commits per week.', "".join(b),
               "@keyframes eq{0%,100%{transform:scaleY(1)}50%{transform:scaleY(.72)}}" + "".join(f".q{q}{{animation:eq {1.1+q*.23:.2f}s ease-in-out -{q*.4:.1f}s infinite}}" for q in range(5)))


GLYPHS = {k: [int(v[q:q + 2], 16) for q in range(0, 14, 2)] for k, v in dict(
    M="111B1515111111", A="0E11111F111111", K="11121418141211", E="1F10101E10101F", S="0F10100E01011E", O="0E11111111110E",
    T="1F040404040404", H="1111111F111111", I="0E04040404040E", N="11191513111111", G="0E11101711110F", R="1E11111E141211",
    B="1E11111E11111E", U="1111111111110E", L="1010101010101F", D="1E11111111111E", F="1F10101E101010", X="11110A040A1111",
    P="1E11111E101010").items()}
HEART = ("011101110", "111111111", "111111111", "111111111", "011111110", "001111100", "000111000", "000010000")
CAT = ("#.......#..#", "#.......####", "#.......#o##", ".##########.", ".#########..", ".#########..")
LEGS = (".#.#...#.#..", "..#.#.#.#...")


def pixels(word, x, y, px, fill, extra=""):
    d = "".join(f"M{x+(q*6+c)*px:.1f} {y+r*px:.1f}h{px-1}v{px-1}h-{px-1}z" for q, ch in enumerate(word) if ch in GLYPHS
                for r, row in enumerate(GLYPHS[ch]) for c in range(5) if row >> (4 - c) & 1)
    return f'<path d="{d}" fill="{fill}" {extra}/>'


def pixel(repos, t, phone=False):
    W, H = (640, 470) if phone else (1200, 330)
    rows, px = (("MAKE", "SOMETHING", "INTERESTING"), 9) if phone else (("MAKE SOMETHING INTERESTING",), 7)
    dark = t["name"] == "dark"
    cols = ("#ff5fc8", "#ffd84d", "#2fd6c3", "#7c7cff") if dark else ("#c0329a", "#b98500", "#0b8c7e", "#5b5bf7")
    b = [f'<defs><linearGradient id="g" x2="{W}" gradientUnits="userSpaceOnUse"><stop stop-color="{cols[2]}"/><stop offset=".5" stop-color="{cols[3]}"/><stop offset="1" stop-color="{cols[0]}"/></linearGradient></defs>', panel(W, H, t)]
    for q, w in enumerate(("BUILD", "BREAK", "FIX", "SHIP")):
        cx, x = W / 8 * (2 * q + 1), 0
        hp = 8 if phone else 9
        d = "".join(f"M{cx-4.5*hp+c*hp:.1f} {34+r*hp}h{hp-1}v{hp-1}h-{hp-1}z" for r, row in enumerate(HEART) for c, v in enumerate(row) if v == "1")
        b.append(f'<path class="h" style="transform-origin:{cx:.0f}px 68px;animation-delay:{q*.25:.2f}s" d="{d}" fill="{cols[q]}"/>')
        wp = 4
        b.append(pixels(w, cx - (len(w) * 6 - 1) * wp / 2, 122, wp, t["fg"]))
    y = 184
    for w in rows:
        b.append(pixels(w, (W - (len(w) * 6 - 1) * px) / 2, y, px, "url(#g)", 'class="glow"'))
        y += px * 9
    ground = H - 24
    b.append(f'<path d="M24 {ground+2}H{W-24}" stroke="{t["mute"]}" stroke-width="3" stroke-dasharray="6 6"/>')
    draw = lambda art, oy: "".join(f'<rect x="{c*4}" y="{oy+r*4}" width="4" height="4" fill="{"#ffd84d" if v == "o" else t["fg"]}"/>' for r, row in enumerate(art) for c, v in enumerate(row) if v != ".")
    b.append(f'<g class="walk"><g transform="translate(40 {ground-48}) scale(1.75)">{draw(CAT, 0)}<g class="l1">{draw((LEGS[0],), 24)}</g><g class="l2">{draw((LEGS[1],), 24)}</g></g></g>')
    return svg(W, H, "Build, break, fix, ship. Make something interesting. A pixel cat walks along the ground.", "".join(b),
               "@keyframes be{0%,30%,100%{transform:scale(1)}15%{transform:scale(1.12)}}.h{animation:be 1.8s ease-in-out infinite}"
               f"@keyframes wa{{from{{transform:translateX(0)}}to{{transform:translateX({W-160}px)}}}}.walk{{animation:wa {W//50}s linear infinite}}"
               "@keyframes la{0%,49%{opacity:1}50%,100%{opacity:0}}.l2{opacity:0}.l1{animation:la .5s linear infinite}.l2{animation:la .5s linear -.25s infinite}"
               "@keyframes gl{0%,100%{opacity:1}50%{opacity:.78}}.glow{animation:gl 2.6s ease-in-out infinite}")


def snake(repos, t, phone=False):
    W, H, x0, y0, step = (640, 330, 40, 140, 20.9) if phone else (1200, 300, 48, 112, 20.9)
    back, period = (182, "last six months") if phone else (364, "last year")
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=back + (today.weekday() + 1) % 7)  # weeks start on Sunday
    c = Counter(d.astimezone(timezone.utc).date() for r in repos for d in r["times"])
    last = max(CALENDAR, default="")
    for d in list(c):  # GitHub's numbers win for every day they cover
        if d.isoformat() <= last:
            del c[d]
    c.update({datetime.strptime(d, "%Y-%m-%d").date(): n for d, n in CALENDAR.items()})
    noun = "contributions" if CALENDAR else "commits"
    days = [start + timedelta(days=q) for q in range((today - start).days + 1)]
    total, active = sum(c[d] for d in days), sum(1 for d in days if c[d])
    best = run = 0
    for d in days:
        run = run + 1 if c[d] else 0
        best = max(best, run)
    weeks = math.ceil(len(days) / 7)
    secs = round(weeks * 1.13)
    pt = lambda w, r: (x0 + w * step + 8, y0 + r * step + 8)
    route = [pt(w, r if w % 2 == 0 else 6 - r) for w in range(weeks) for r in range(7)]
    path = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in route)
    b = [panel(W, H, t), text(36, 52, f"{total} {noun} in the {period}", 30 if phone else 25, t["fg"], 700),
         text(36 if phone else 1164, 84 if phone else 52, f"{active} active days, longest streak {best}" + (", private work included" if not CALENDAR and any(r["private"] for r in repos) else ""), 22 if phone else 18, t["mute"], 400, "start" if phone else "end")]
    for q, d in enumerate(days):
        w, r = divmod(q, 7)
        x, y = pt(w, r)
        if d.day == 1 and w < weeks - 1:
            b.append(text(x - 8, y0 - 14, f"{d:%b}", 18 if phone else 15, t["mute"]))
        b.append(f'<rect x="{x-8:.1f}" y="{y-8:.1f}" width="16" height="16" rx="3.5" fill="{t["off"]}"/>')
        if c[d]:
            at = (w * 7 + (r if w % 2 == 0 else 6 - r)) / (weeks * 7 - 1) * secs
            b.append(f'<rect class="e" style="animation-delay:{at:.2f}s" x="{x-8:.1f}" y="{y-8:.1f}" width="16" height="16" rx="3.5" fill="{t["lang"]["TypeScript"]}" fill-opacity="{min(1, .45 + c[d] * .14):.2f}"/>')
    for q in range(5, -1, -1):
        z = 8.5 - q * .8
        b.append(f'<rect class="s" style="animation-delay:{q*.16:.2f}s" x="{-z}" y="{-z}" width="{2*z}" height="{2*z}" rx="5" fill="{t["fg"]}" opacity="{1-q*.13:.2f}"/>')
    return svg(W, H, f"{total} {noun} in the {period} on {active} active days, longest streak {best} days. A snake eats each active day.", "".join(b),
               f'.s{{offset-path:path("{path}");offset-rotate:0deg;animation:go {secs}s linear infinite backwards}}@keyframes go{{from{{offset-distance:0%}}to{{offset-distance:100%}}}}'
               f".e{{animation:eat {secs}s linear infinite}}@keyframes eat{{0%{{opacity:0}}35%{{opacity:0}}42%,100%{{opacity:1}}}}")


if __name__ == "__main__":
    (data, owned), WEATHER, CALENDAR, me = load(), weather(), calendar(), api(f"users/{USER}")
    REPO_COUNT = me["public_repos"] + owned
    JOINED = datetime.fromisoformat(me["created_at"].replace("Z", "+00:00"))
    files = {f"{f.__name__}{'-phone' if phone else ''}.svg": f(data, DARK, phone)
             for f in (city, terminal, playing, records, activity, snake, pixel) for phone in (False, True)}
    OUT.mkdir(exist_ok=True)
    for n, s in files.items():
        (OUT / n).write_text(s, encoding="utf-8", newline="\n")
    print(f"{REPO_COUNT} repos, {sum(len(r['times']) for r in data)} commits, {len(files)} files")
