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

SANS = "'Helvetica Neue','Segoe UI Light','Segoe UI',Arial,sans-serif"
MONO = "'JetBrains Mono','SF Mono','Cascadia Code',Consolas,monospace"

DARK = {
    "bg1": "#0B0B0C", "bg2": "#000000",
    "halo": "#FFFFFF", "halo_op": "0.07",
    "grid_op": "0.025",
    "stroke": "#FFFFFF", "border_op": "0.16",
    "primary": "#FFFFFF", "label": "#8A8A8E", "sub": "#52525B", "muted": "#5C5C60",
    "rule_op": "0.08", "sep_op": "0.07",
    "spark_line": "#FFFFFF", "spark_line_op": "0.20",
    "spark_fill": "#FFFFFF", "spark_fill_op": "0.035",
}

LIGHT = {
    "bg1": "#FFFFFF", "bg2": "#F4F4F5",
    "halo": "#000000", "halo_op": "0.025",
    "grid_op": "0.015",
    "stroke": "#000000", "border_op": "0.16",
    "primary": "#0A0A0A", "label": "#71717A", "sub": "#A1A1AA", "muted": "#A1A1AA",
    "rule_op": "0.08", "sep_op": "0.08",
    "spark_line": "#000000", "spark_line_op": "0.20",
    "spark_fill": "#000000", "spark_fill_op": "0.03",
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
    weekly = [sum(d["contributionCount"] for d in week["contributionDays"]) for week in weeks]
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
        "weekly": weekly,
        "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%d %b %Y").upper(),
    }


def sparkline(weekly, palette):
    x0, x1, baseline, top = 40, 960, 158, 74
    n = len(weekly)
    if n < 2:
        weekly = weekly * 2
        n = 2
    peak = max(weekly) or 1
    points = []
    for index, value in enumerate(weekly):
        x = x0 + (x1 - x0) * index / (n - 1)
        y = baseline - (baseline - top) * value / peak
        points.append((x, y))
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    area = f"M {x0} {baseline} " + " ".join(f"L {x:.1f} {y:.1f}" for x, y in points)
    area += f" L {x1} {baseline} Z"
    last_x, last_y = points[-1]
    return (
        f'<path d="{area}" fill="{palette["spark_fill"]}" fill-opacity="{palette["spark_fill_op"]}"/>'
        f'<polyline points="{line}" fill="none" stroke="{palette["spark_line"]}" '
        f'stroke-opacity="{palette["spark_line_op"]}" stroke-width="1.2" '
        f'stroke-linejoin="round" stroke-linecap="round"/>'
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="2" fill="{palette["spark_line"]}" fill-opacity="0.85"/>'
    )


def value_size(value):
    if len(value) <= 4:
        return 42
    if len(value) == 5:
        return 36
    return 30


def card(palette, data):
    columns = [
        ("01 / CONTRIBUTIONS", f"{data['contributions']:,}", "PAST 12 MONTHS"),
        ("02 / CURRENT STREAK", f"{data['current_streak']:,}", "DAYS"),
        ("03 / REPOSITORIES", f"{data['repositories']:,}", "PUBLIC"),
        ("04 / STARS RECEIVED", f"{data['stars']:,}", "ON PROJECTS"),
        ("05 / FOLLOWERS", f"{data['followers']:,}", "PROFILE"),
    ]
    centers = [132, 316, 500, 684, 868]
    separators = [224, 408, 592, 776]
    languages = " / ".join(data["top_languages"]) if data["top_languages"] else "—"
    clip_path = "M 14 0 H 986 L 1000 14 V 196 L 986 210 H 14 L 0 196 V 14 Z"
    border_path = "M 14 0.75 H 986 L 999.25 14 V 196 L 986 209.25 H 14 L 0.75 196 V 14 Z"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="210" viewBox="0 0 1000 210" role="img" aria-label="GitHub activity metrics for Alviya Fatima">',
        "<defs>",
        f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{palette["bg1"]}"/><stop offset="1" stop-color="{palette["bg2"]}"/></linearGradient>',
        f'<radialGradient id="halo" cx="50%" cy="12%" r="80%"><stop offset="0" stop-color="{palette["halo"]}" stop-opacity="{palette["halo_op"]}"/><stop offset="1" stop-color="{palette["halo"]}" stop-opacity="0"/></radialGradient>',
        f'<pattern id="grid" width="50" height="50" patternUnits="userSpaceOnUse"><path d="M 50 0 H 0 V 50" fill="none" stroke="{palette["stroke"]}" stroke-opacity="{palette["grid_op"]}"/></pattern>',
        f'<clipPath id="frame"><path d="{clip_path}"/></clipPath>',
        "</defs>",
        '<g clip-path="url(#frame)">',
        '<rect width="1000" height="210" fill="url(#bg)"/>',
        '<rect width="1000" height="210" fill="url(#grid)"/>',
        '<rect width="1000" height="210" fill="url(#halo)"/>',
        sparkline(data["weekly"], palette),
        "</g>",
        f'<path d="{border_path}" fill="none" stroke="{palette["stroke"]}" stroke-opacity="{palette["border_op"]}"/>',
        f'<g fill="none" stroke="{palette["stroke"]}" stroke-opacity="0.3">',
        '<path d="M 24 38 V 24 H 38"/>',
        '<path d="M 962 24 H 976 V 38"/>',
        '<path d="M 24 172 V 186 H 38"/>',
        '<path d="M 962 186 H 976 V 172"/>',
        "</g>",
        f'<text x="44" y="38" font-family="{MONO}" font-size="9" letter-spacing="3" fill="{palette["label"]}">TELEMETRY / ACTIVITY</text>',
        f'<text x="956" y="38" text-anchor="end" font-family="{MONO}" font-size="9" letter-spacing="2" fill="{palette["muted"]}">AUTO-SYNC // {data["updated"]}</text>',
        f'<line x1="40" y1="54" x2="960" y2="54" stroke="{palette["stroke"]}" stroke-opacity="{palette["rule_op"]}"/>',
    ]

    for x in separators:
        parts.append(
            f'<line x1="{x}" y1="68" x2="{x}" y2="158" stroke="{palette["stroke"]}" stroke-opacity="{palette["sep_op"]}"/>'
        )
        parts.append(
            f'<line x1="{x - 3}" y1="64" x2="{x + 3}" y2="64" stroke="{palette["stroke"]}" stroke-opacity="0.2"/>'
        )

    for center, (label, value, sub) in zip(centers, columns):
        parts.append(
            f'<text x="{center}" y="84" text-anchor="middle" font-family="{MONO}" font-size="9" letter-spacing="2" fill="{palette["label"]}">{label}</text>'
        )
        parts.append(
            f'<text x="{center}" y="132" text-anchor="middle" font-family="{SANS}" font-size="{value_size(value)}" font-weight="200" fill="{palette["primary"]}">{value}</text>'
        )
        parts.append(
            f'<text x="{center}" y="152" text-anchor="middle" font-family="{MONO}" font-size="8" letter-spacing="1.5" fill="{palette["sub"]}">{sub}</text>'
        )

    parts.extend(
        [
            f'<line x1="40" y1="172" x2="960" y2="172" stroke="{palette["stroke"]}" stroke-opacity="{palette["rule_op"]}"/>',
            f'<text x="44" y="193" font-family="{MONO}" font-size="8.5" letter-spacing="1.5" fill="{palette["muted"]}">TOP LANGUAGES — {escape(languages.upper())}</text>',
            f'<text x="956" y="193" text-anchor="end" font-family="{MONO}" font-size="8.5" letter-spacing="1.5" fill="{palette["muted"]}">LONGEST STREAK — {data["longest_streak"]} DAYS</text>',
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
