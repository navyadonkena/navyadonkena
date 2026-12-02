
#!/usr/bin/env python3

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import json
import html
import os

USERNAME = "navyadonkena"
TOKEN = os.environ.get("GITHUB_TOKEN")

if not TOKEN:
    raise SystemExit("GITHUB_TOKEN is missing.")

today = datetime.now(timezone.utc).date()
start = today - timedelta(days=364)

query = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

payload = {
    "query": query,
    "variables": {
        "login": USERNAME,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{today.isoformat()}T23:59:59Z",
    },
}

request = Request(
    "https://api.github.com/graphql",
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "Accept": "application/vnd.github+json",
        "User-Agent": "navya-github-profile-dashboard",
    },
)

try:
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
except Exception as exc:
    raise SystemExit(f"GitHub API request failed: {exc}")

if result.get("errors"):
    raise SystemExit(
        "GitHub GraphQL error: " + json.dumps(result["errors"])
    )

user = result.get("data", {}).get("user")
if not user:
    raise SystemExit("Could not find the GitHub user.")

calendar = user["contributionsCollection"]["contributionCalendar"]
api_weeks = calendar["weeks"]
total = int(calendar["totalContributions"])

# Build a complete daily count map.
counts = {}

for week in api_weeks:
    for day in week["contributionDays"]:
        d = date.fromisoformat(day["date"])
        if start <= d <= today:
            counts[d] = int(day["contributionCount"])

# Fail rather than silently generate an incomplete heatmap.
if len(counts) < 350:
    raise SystemExit(
        f"Incomplete contribution data: received {len(counts)} days."
    )

# Current streak. If today has no contribution yet,
# use yesterday as the most recent completed day.
cursor = today if counts.get(today, 0) else today - timedelta(days=1)
current_streak = 0

while cursor >= start and counts.get(cursor, 0) > 0:
    current_streak += 1
    cursor -= timedelta(days=1)

# Longest consecutive contribution streak.
longest_streak = 0
running = 0

for offset in range(365):
    d = start + timedelta(days=offset)

    if counts.get(d, 0) > 0:
        running += 1
        longest_streak = max(longest_streak, running)
    else:
        running = 0

# Generate SVG.
WIDTH = 980
HEIGHT = 270
CELL = 12
GAP_X = 4
GAP_Y = 3
GRID_X = 38
GRID_Y = 128

palette = [
    "#ebedf0",
    "#c4b5fd",
    "#a78bfa",
    "#8b5cf6",
    "#6d28d9",
]

def shade(count):
    if count == 0:
        return palette[0]
    if count <= 2:
        return palette[1]
    if count <= 5:
        return palette[2]
    if count <= 9:
        return palette[3]
    return palette[4]

parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" '
    f'width="{WIDTH}" height="{HEIGHT}" '
    f'viewBox="0 0 {WIDTH} {HEIGHT}" '
    f'role="img" aria-labelledby="title desc">',
    '<title id="title">GitHub activity for Navya</title>',
    '<desc id="desc">Annual contribution total, current streak, longest streak, and contribution heatmap.</desc>',
    '<rect x="1" y="1" width="978" height="268" rx="16" fill="#ffffff" stroke="#e5e7eb"/>',
    '<g font-family="Arial, Helvetica, sans-serif">',
]

stats = [
    (180, total, "Contributions · past year"),
    (490, current_streak, "Current streak · days"),
    (800, longest_streak, "Longest streak · days"),
]

for x, value, label in stats:
    parts.append(
        f'<text x="{x}" y="52" text-anchor="middle" '
        f'font-size="30" font-weight="700" fill="#6d28d9">'
        f'{value}</text>'
    )
    parts.append(
        f'<text x="{x}" y="76" text-anchor="middle" '
        f'font-size="13" fill="#57606a">{html.escape(label)}</text>'
    )

parts.append(
    '<line x1="38" y1="94" x2="942" y2="94" stroke="#e5e7eb"/>'
)

# Month labels and contribution squares.
seen_months = set()

for wi, week in enumerate(api_weeks):
    for day_index, item in enumerate(week["contributionDays"]):
        d = date.fromisoformat(item["date"])

        if not (start <= d <= today):
            continue

        x = GRID_X + wi * (CELL + GAP_X)
        y = GRID_Y + day_index * (CELL + GAP_Y)

        month_key = (d.year, d.month)

        if d.day == 1 and month_key not in seen_months:
            seen_months.add(month_key)
            parts.append(
                f'<text x="{x}" y="116" font-size="10" '
                f'fill="#57606a">{d.strftime("%b")}</text>'
            )

        count = int(item["contributionCount"])
        title = f"{count} contributions on {d.isoformat()}"

        parts.append(
            f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" '
            f'rx="3" fill="{shade(count)}">'
            f'<title>{html.escape(title)}</title></rect>'
        )

parts.append(
    '<text x="38" y="247" font-size="10" fill="#57606a">Less</text>'
)

for i, color in enumerate(palette):
    parts.append(
        f'<rect x="{78 + i * 17}" y="237" width="11" height="11" '
        f'rx="2" fill="{color}"/>'
    )

parts.append(
    '<text x="174" y="247" font-size="10" fill="#57606a">More</text>'
)

parts.append(
    f'<text x="942" y="247" text-anchor="end" font-size="10" '
    f'fill="#57606a">Updated {today.isoformat()} · github.com/{USERNAME}</text>'
)

parts.append("</g></svg>")

output = Path("assets/github-activity.svg")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text("\n".join(parts), encoding="utf-8")

print(f"Dashboard generated: {output}")
print(f"Contributions: {total}")
print(f"Current streak: {current_streak}")
print(f"Longest streak: {longest_streak}")
