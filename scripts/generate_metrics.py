import datetime
import json
import os
import urllib.request
from html import escape

USERNAME = "alviya-fatima"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = "https://api.github.com/graphql"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays { date contributionCount }
        }
      }
    }
    repositories(first: 100, privacy: PUBLIC, ownerAffiliations: [OWNER], isFork: false) {
      nodes {
        stargazerCount
        primaryLanguage { name }
      }
    }
  }
}
"""

MONO = "'JetBrains Mono','SF Mono','Cascadia Code',Consolas,monospace"

DARK = {
    "bg1": "#0B0B0C", "bg2": "#000000",
    "halo": "#FFFFFF", "halo_op": "0.07",
    "grid_op": "0.025",
    "stroke": "#FFFFFF", "border_op": "0.16",
    "primary": "#FFFFFF", "label": "#A0A0A6", "sub": "#6B6B73", "muted": "#6B6B73",
    "rule_op": "0.08", "sep_op": "0.07",
}

LIGHT = {
    "bg1": "#FFFFFF", "bg2": "#F4F4F5",
    "halo": "#000000", "halo_op": "0.025",
    "grid_op": "0.015",
    "stroke": "#000000", "border_op": "0.16",
    "primary": "#0A0A0A", "label": "#52525B", "sub": "#71717A", "muted": "#71717A",
    "rule_op": "0.08", "sep_op": "0.08",
}


def fetch():
    body = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        API,
        data=body,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "alviya-metrics",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def compute(user):
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    calendar = user["contributionsCollection"]["contributionCalendar"]
    weeks = calendar["weeks"]
    days = [
        (d["date"], d["contributionCount"])
        for week in weeks
        for d in week["contributionDays"]
        if d["date"] <= today
    ]

    current = 0
    i = len(days) - 1
    if i >= 0 and days[i][1] == 0:
        i -= 1
    while i >= 0 and days[i][1] > 0:
        current += 1
        i -= 1

    longest = run = 0
    for _, count in days:
        run = run + 1 if count > 0 else 0
        longest = max(longest, run)

    repos = user["repositories"]["nodes"]
    stars = sum(r["stargazerCount"] for r in repos)
    languages = {}
    for repo in repos:
        lang = repo.get("primaryLanguage")
        if lang:
            languages[lang["name"]] = languages.get(lang["name"], 0) + 1
    top_languages = [
        name for name, _ in sorted(languages.items(), key=lambda item: item[1], reverse=True)[:3]
    ]

    return {
        "contributions": calendar["totalContributions"],
        "current_streak": current,
        "longest_streak": longest,
        "repositories": len(repos),
        "stars": stars,
        "followers": user["followers"]["totalCount"],
        "top_languages": top_languages,
        "daily": days,
        "active_days": sum(1 for _, count in days if count > 0),
        "busiest_day": max((count for _, count in days), default=0),
        "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%d %b %Y").upper(),
    }


def value_size(value):
    if len(value) <= 4:
        return 40
    if len(value) == 5:
        return 34
    return 28


def heatmap(days, palette):
    x0, y0, step, cell = 24, 296, 13, 10
    levels = (0.06, 0.22, 0.42, 0.68, 1.0)

    if not days:
        return ""

    parsed = [(datetime.date.fromisoformat(date), count) for date, count in days]
    pad = (parsed[0][0].weekday() + 1) % 7
    columns = [[] for _ in range(pad)]
    for date, count in parsed:
        if len(columns) == 0 or len(columns[-1]) == 7:
            columns.append([])
        columns[-1].append((date, count))
    while columns and len(columns[-1]) < 7:
        columns[-1].append(None)

    parts = []
    for column_index, column in enumerate(columns):
        for row_index, entry in enumerate(column):
            if entry is None:
                continue
            count = entry[1]
            if count == 0:
                level = 0
            elif count <= 1:
                level = 1
            elif count <= 3:
                level = 2
            elif count <= 6:
                level = 3
            else:
                level = 4
            x = x0 + column_index * step
            y = y0 + row_index * step
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="1.5" '
                f'fill="{palette["primary"]}" fill-opacity="{levels[level]}"/>'
            )
    return "".join(parts)


def waveform(days, palette):
    counts = [count for _, count in days]
    if len(counts) < 2:
        return []

    peak = max(max(counts), 1)
    x0, x1, top, base = 24.0, 976.0, 208.0, 250.0
    step = (x1 - x0) / (len(counts) - 1)
    points = [
        (x0 + index * step, base - (count / peak) ** 0.5 * (base - top))
        for index, count in enumerate(counts)
    ]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    area = (
        f"M{x0:.1f},{base:.1f} L"
        + " L".join(f"{x:.1f},{y:.1f}" for x, y in points)
        + f" L{x1:.1f},{base:.1f} Z"
    )
    peak_x, peak_y = points[counts.index(max(counts))]

    parts = [
        f'<path d="{area}" fill="{palette["stroke"]}" fill-opacity="0.07"/>',
        f'<polyline points="{line}" fill="none" stroke="{palette["stroke"]}" stroke-opacity="0.7" stroke-width="1"/>',
        f'<line x1="{peak_x:.1f}" y1="{peak_y - 11:.1f}" x2="{peak_x:.1f}" y2="{peak_y - 4:.1f}" stroke="{palette["stroke"]}" stroke-opacity="0.35"/>',
        f'<circle cx="{peak_x:.1f}" cy="{peak_y:.1f}" r="1.8" fill="{palette["primary"]}"/>',
    ]
    return parts


def meter(x, y, width, ratio, palette, cells=24):
    gap = 2.0
    cell = (width - gap * (cells - 1)) / cells
    filled = round(cells * max(0.0, min(1.0, ratio)))
    parts = []
    for index in range(cells):
        opacity = 0.85 if index < filled else 0.1
        parts.append(
            f'<rect x="{x + index * (cell + gap):.1f}" y="{y}" width="{cell:.1f}" height="3" '
            f'fill="{palette["primary"]}" fill-opacity="{opacity}"/>'
        )
    return parts


def card(palette, data):
    width, height = 1000, 446
    columns = [
        ("[01] CONTRIBUTIONS", f"{data['contributions']:,}", "PAST 12 MONTHS"),
        ("[02] CURRENT STREAK", f"{data['current_streak']:,}", "DAYS"),
        ("[03] REPOSITORIES", f"{data['repositories']:,}", "PUBLIC"),
        ("[04] STARS RECEIVED", f"{data['stars']:,}", "ON PROJECTS"),
        ("[05] FOLLOWERS", f"{data['followers']:,}", "PROFILE"),
    ]
    centers = [132, 316, 500, 684, 868]
    separators = [224, 408, 592, 776]
    languages = " / ".join(data["top_languages"]) if data["top_languages"] else "—"
    days_total = len(data["daily"])
    duty = (data["active_days"] / days_total) if days_total else 0.0

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="GitHub activity metrics for Alviya Fatima">',
        "<defs>",
        "<style>",
        f'.mono {{ font-family: {MONO}; }}',
        ".sweep { animation: sweep 16s linear infinite; }",
        "@keyframes sweep { from { transform: translateX(-240px); } to { transform: translateX(1240px); } }",
        "@media (prefers-reduced-motion: reduce) { .sweep { animation: none; opacity: 0; } }",
        "</style>",
        f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{palette["bg1"]}"/><stop offset="1" stop-color="{palette["bg2"]}"/></linearGradient>',
        f'<radialGradient id="halo" cx="50%" cy="12%" r="80%"><stop offset="0" stop-color="{palette["halo"]}" stop-opacity="{palette["halo_op"]}"/><stop offset="1" stop-color="{palette["halo"]}" stop-opacity="0"/></radialGradient>',
        f'<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M 40 0 H 0 V 40" fill="none" stroke="{palette["stroke"]}" stroke-opacity="{palette["grid_op"]}"/></pattern>',
        f'<pattern id="scan" width="4" height="3" patternUnits="userSpaceOnUse"><line x1="0" y1="1" x2="4" y2="1" stroke="{palette["stroke"]}" stroke-opacity="0.04" stroke-width="1"/></pattern>',
        f'<linearGradient id="sweepGrad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{palette["stroke"]}" stop-opacity="0"/><stop offset="0.5" stop-color="{palette["stroke"]}" stop-opacity="0.05"/><stop offset="1" stop-color="{palette["stroke"]}" stop-opacity="0"/></linearGradient>',
        f'<clipPath id="frame"><rect width="{width}" height="{height}" rx="6"/></clipPath>',
        "</defs>",
        '<g clip-path="url(#frame)">',
        f'<rect width="{width}" height="{height}" fill="url(#bg)"/>',
        f'<rect width="{width}" height="{height}" fill="url(#grid)"/>',
        f'<rect width="{width}" height="{height}" fill="url(#halo)"/>',
        f'<rect x="-240" y="30" width="240" height="{height - 30}" fill="url(#sweepGrad)" class="sweep"/>',
        f'<rect width="1000" height="30" fill="{palette["bg2"]}"/>',
        f'<line x1="0" y1="30" x2="1000" y2="30" stroke="{palette["stroke"]}" stroke-opacity="{palette["rule_op"]}"/>',
        f'<g fill="none" stroke="{palette["stroke"]}" stroke-opacity="0.35">',
        '<circle cx="18" cy="15" r="2.8"/><circle cx="29" cy="15" r="2.8"/>',
        "</g>",
        f'<circle cx="40" cy="15" r="2.8" fill="{palette["stroke"]}" fill-opacity="0.75"/>',
        f'<text x="500" y="19" text-anchor="middle" font-family="{MONO}" font-size="8" letter-spacing="1.6" fill="{palette["label"]}">alviya@obsidian: ~/telemetry.log &#8212; tail -f</text>',
        f'<text x="978" y="19" text-anchor="end" font-family="{MONO}" font-size="7" letter-spacing="1.8" fill="{palette["muted"]}">AUTO-SYNC // {data["updated"]}</text>',
        f'<text x="22" y="52" font-family="{MONO}" font-size="9" letter-spacing="0.4" fill="{palette["label"]}"><tspan fill="{palette["muted"]}">$</tspan> tail -f ~/telemetry.log --window 12mo</text>',
        f'<text x="978" y="56" text-anchor="end" font-family="{MONO}" font-size="8" letter-spacing="1.4" fill="{palette["muted"]}">[ ok ] live</text>',
        f'<circle cx="900" cy="53" r="2.4" fill="{palette["primary"]}"/>',
        f'<line x1="20" y1="68" x2="980" y2="68" stroke="{palette["stroke"]}" stroke-opacity="{palette["rule_op"]}"/>',
    ]

    for x in separators:
        parts.append(
            f'<line x1="{x}" y1="82" x2="{x}" y2="166" stroke="{palette["stroke"]}" stroke-opacity="{palette["sep_op"]}"/>'
        )
        parts.append(
            f'<line x1="{x - 3}" y1="78" x2="{x + 3}" y2="78" stroke="{palette["stroke"]}" stroke-opacity="0.2"/>'
        )

    for center, (label, value, sub) in zip(centers, columns):
        parts.append(
            f'<text x="{center}" y="94" text-anchor="middle" font-family="{MONO}" font-size="8" letter-spacing="1.6" fill="{palette["label"]}">{escape(label)}</text>'
        )
        parts.append(
            f'<text x="{center}" y="140" text-anchor="middle" font-family="{MONO}" font-size="{value_size(value)}" letter-spacing="1" fill="{palette["primary"]}">{value}</text>'
        )
        parts.append(
            f'<text x="{center}" y="160" text-anchor="middle" font-family="{MONO}" font-size="7.5" letter-spacing="1.4" fill="{palette["sub"]}">// {sub}</text>'
        )

    parts.extend(
        [
            f'<line x1="20" y1="174" x2="980" y2="174" stroke="{palette["stroke"]}" stroke-opacity="{palette["rule_op"]}"/>',
            f'<text x="22" y="196" font-family="{MONO}" font-size="9" letter-spacing="0.4" fill="{palette["label"]}"><tspan fill="{palette["muted"]}">$</tspan> ./activity --plot --resolution=day</text>',
            f'<text x="978" y="196" text-anchor="end" font-family="{MONO}" font-size="8" letter-spacing="1.4" fill="{palette["muted"]}">SIGNAL // {days_total} D</text>',
        ]
    )

    for level in (0.25, 0.5, 0.75):
        y = 250 - (250 - 208) * level
        parts.append(
            f'<line x1="24" y1="{y:.1f}" x2="976" y2="{y:.1f}" stroke="{palette["stroke"]}" '
            f'stroke-opacity="0.05" stroke-dasharray="2 4"/>'
        )
    parts.append(
        f'<line x1="24" y1="250.5" x2="976" y2="250.5" stroke="{palette["stroke"]}" stroke-opacity="0.16"/>'
    )
    parts.extend(waveform(data["daily"], palette))

    parts.extend(
        [
            f'<line x1="20" y1="262" x2="980" y2="262" stroke="{palette["stroke"]}" stroke-opacity="{palette["rule_op"]}"/>',
            f'<text x="22" y="284" font-family="{MONO}" font-size="9" letter-spacing="0.4" fill="{palette["label"]}"><tspan fill="{palette["muted"]}">$</tspan> ./contributions --heatmap</text>',
            f'<text x="978" y="284" text-anchor="end" font-family="{MONO}" font-size="8" letter-spacing="1.4" fill="{palette["muted"]}">{days_total} DAYS</text>',
            heatmap(data["daily"], palette),
        ]
    )

    readouts = [
        ("ACTIVE DAYS", f"{data['active_days']}"),
        ("BUSIEST DAY", f"{data['busiest_day']}"),
        ("TOTAL", f"{data['contributions']:,}"),
    ]
    for index, (label, value) in enumerate(readouts):
        y = 306 + index * 26
        parts.append(
            f'<text x="756" y="{y}" font-family="{MONO}" font-size="7.4" letter-spacing="1.8" fill="{palette["sub"]}">{label}</text>'
        )
        parts.append(
            f'<text x="976" y="{y}" text-anchor="end" font-family="{MONO}" font-size="13" letter-spacing="0.5" fill="{palette["primary"]}">{value}</text>'
        )
        if index < len(readouts) - 1:
            parts.append(
                f'<line x1="756" y1="{y + 9}" x2="976" y2="{y + 9}" stroke="{palette["stroke"]}" stroke-opacity="0.06"/>'
            )

    parts.append(
        f'<text x="756" y="392" font-family="{MONO}" font-size="7.4" letter-spacing="1.8" fill="{palette["sub"]}">DUTY CYCLE</text>'
    )
    parts.append(
        f'<text x="976" y="392" text-anchor="end" font-family="{MONO}" font-size="9" letter-spacing="0.6" fill="{palette["label"]}">{duty * 100:.1f}%</text>'
    )
    parts.extend(meter(756, 398, 220, duty, palette))

    legend_opacities = (0.06, 0.22, 0.42, 0.68, 1.0)
    parts.append(f'<text x="24" y="404" font-family="{MONO}" font-size="7" letter-spacing="1.6" fill="{palette["sub"]}">LESS</text>')
    for index, opacity in enumerate(legend_opacities):
        parts.append(
            f'<rect x="{58 + index * 16}" y="395" width="10" height="10" rx="1.5" fill="{palette["primary"]}" fill-opacity="{opacity}"/>'
        )
    parts.append(f'<text x="{58 + len(legend_opacities) * 16 + 6}" y="404" font-family="{MONO}" font-size="7" letter-spacing="1.6" fill="{palette["sub"]}">MORE</text>')

    parts.extend(
        [
            f'<line x1="20" y1="416" x2="980" y2="416" stroke="{palette["stroke"]}" stroke-opacity="{palette["rule_op"]}"/>',
            f'<text x="22" y="434" font-family="{MONO}" font-size="8.5" letter-spacing="1.2" fill="{palette["muted"]}"># top languages &#8212; {escape(languages.upper())}</text>',
            f'<text x="978" y="434" text-anchor="end" font-family="{MONO}" font-size="8.5" letter-spacing="1.2" fill="{palette["muted"]}"># longest streak &#8212; {data["longest_streak"]} days</text>',
            f'<rect width="1000" height="446" fill="url(#scan)"/>',
            "</g>",
            f'<rect x="0.5" y="0.5" width="999" height="445" rx="6" fill="none" stroke="{palette["stroke"]}" stroke-opacity="{palette["border_op"]}"/>',
            "</svg>",
        ]
    )
    return "\n".join(parts) + "\n"


def main():
    user = fetch()
    data = compute(user)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets = os.path.join(root, "assets")
    os.makedirs(assets, exist_ok=True)
    for name, palette in (("metrics-dark.svg", DARK), ("metrics-light.svg", LIGHT)):
        with open(os.path.join(assets, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(card(palette, data))
    print(
        f"contributions={data['contributions']} streak={data['current_streak']} "
        f"longest={data['longest_streak']} repos={data['repositories']} "
        f"stars={data['stars']} followers={data['followers']} "
        f"languages={data['top_languages']}"
    )


if __name__ == "__main__":
    main()
