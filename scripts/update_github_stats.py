#!/usr/bin/env python3
"""Generate a self-hosted GitHub contribution dashboard SVG for the profile README."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import html

USERNAME = "navyadonkena"
today = datetime.now(timezone.utc).date()
start = today - timedelta(days=364)

# GitHub's public contributions page exposes one cell per day.
# Exact counts live in <tool-tip> elements linked to each cell by its id.
url = (
    f"https://github.com/users/{USERNAME}/contributions"
    f"?from={start.isoformat()}&to={today.isoformat()}"
)
request = Request(
    url,
    headers={"User-Agent": "Mozilla/5.0 (compatible; profile-readme-stats/1.0)"},
)
with urlopen(request, timeout=30) as response:
    page = response.read().decode("utf-8")

import re

tooltip_counts = {}
for tip in re.finditer(
    r'<tool-tip\\b[^>]*\\bfor="([^"]+)"[^>]*>(.*?)</tool-tip>',
    page,
    re.DOTALL | re.IGNORECASE,
):
    text = html.unescape(re.sub(r"<[^>]+>", " ", tip.group(2)))
    count_match = re.search(r"(\\d[\\d,]*)\\s+contributions?\\s+on", text, re.IGNORECASE)
    tooltip_counts[tip.group(1)] = int(count_match.group(1).replace(",", "")) if count_match else 0

counts_by_date = {}
for cell_match in re.finditer(r"<td\\b([^>]*)>", page, re.DOTALL | re.IGNORECASE):
    attrs = cell_match.group(1)
    if not re.search(r'\\bclass="[^"]*ContributionCalendar-day', attrs):
        continue

    date_match = re.search(r'\\bdata-date="(\\d{4}-\\d{2}-\\d{2})"', attrs)
    if not date_match:
        continue
    activity_date = date.fromisoformat(date_match.group(1))
    if not (start <= activity_date <= today):
        continue

    id_match = re.search(r'\\bid="([^"]+)"', attrs)
    level_match = re.search(r'\\bdata-level="(\\d+)"', attrs)
    direct_count_match = re.search(r'\\bdata-count="(\\d+)"', attrs)

    if direct_count_match:
        count = int(direct_count_match.group(1))
    elif id_match and id_match.group(1) in tooltip_counts:
        count = tooltip_counts[id_match.group(1)]
    elif level_match and level_match.group(1) == "0":
        count = 0
    else:
        raise SystemExit(
            f"Could not read the contribution count for {activity_date}. "
            "GitHub may have changed its contribution-calendar markup."
        )

    counts_by_date[activity_date] = count

if len(counts_by_date) < 350:
    raise SystemExit(
        f"Expected roughly 365 contribution days, but parsed {len(counts_by_date)}. "
        "Not generating an incomplete dashboard."
    )

all_days = []
cursor_date = start
while cursor_date <= today:
    all_days.append((cursor_date, counts_by_date.get(cursor_date, 0)))
    cursor_date += timedelta(days=1)

total = sum(count for _, count in all_days)

# Reconstruct Sunday-first calendar weeks for the SVG heatmap.
weeks = []
week = []
for d, count in all_days:
    if not week:
        week = [None] * ((d.weekday() + 1) % 7)
    week.append({"date": d.isoformat(), "contributionCount": count})
    if d.weekday() == 5:
        weeks.append({"contributionDays": week})
        week = []
if week:
    week.extend([None] * (7 - len(week)))
    weeks.append({"contributionDays": week})
weeks = weeks[-53:]

# Streaks count consecutive calendar days with at least one contribution.
counts = {d: count for d, count in all_days}
cursor = today if counts.get(today, 0) else today - timedelta(days=1)
current_streak = 0
while counts.get(cursor, 0) > 0:
    current_streak += 1
    cursor -= timedelta(days=1)

longest_streak = 0
running = 0
previous = None
for d, count in all_days:
    if count > 0:
        running = running + 1 if previous == d - timedelta(days=1) else 1
        longest_streak = max(longest_streak, running)
        previous = d
    else:
        running = 0
        previous = None

total = int(total)
# GitHub's calendar returns complete weeks. Keep a consistent 53-column grid.
weeks = weeks[-53:]
cell = 12
gap = 4
grid_x = 38
grid_y = 126
grid_w = 53 * (cell + gap)
width = 980
height = 250

palette = ["#ebedf0", "#c4b5fd", "#a78bfa", "#8b5cf6", "#6d28d9"]
def shade(n):
    if n <= 0: return palette[0]
    if n <= 2: return palette[1]
    if n <= 5: return palette[2]
    if n <= 9: return palette[3]
    return palette[4]

parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
    '<title id="title">GitHub activity for Navya</title>',
    '<desc id="desc">Contribution total, current and longest streak, and a contribution heatmap for the past year.</desc>',
    '<rect x="1" y="1" width="978" height="248" rx="16" fill="#ffffff" stroke="#e5e7eb"/>',
    '<g font-family="Arial, Helvetica, sans-serif">',
]

stats = [
    (180, str(total), "Contributions · past year"),
    (490, str(current_streak), "Current streak · days"),
    (800, str(longest_streak), "Longest streak · days"),
]
for x, value, label in stats:
    parts.append(f'<text x="{x}" y="52" text-anchor="middle" font-size="30" font-weight="700" fill="#6d28d9">{html.escape(value)}</text>')
    parts.append(f'<text x="{x}" y="76" text-anchor="middle" font-size="13" fill="#57606a">{html.escape(label)}</text>')
parts.append('<line x1="38" y1="94" x2="942" y2="94" stroke="#e5e7eb"/>')

# Month labels above the heatmap.
seen_months = set()
for wi, week in enumerate(weeks):
    valid = [date.fromisoformat(d["date"]) for d in week["contributionDays"] if d is not None]
    if not valid:
        continue
    first = min(valid)
    key = (first.year, first.month)
    if key not in seen_months:
        seen_months.add(key)
        x = grid_x + wi * (cell + gap)
        parts.append(f'<text x="{x}" y="115" font-size="10" fill="#57606a">{first.strftime("%b")}</text>')

for wi, week in enumerate(weeks):
    for item in week["contributionDays"]:
        if item is None:
            continue
        d = date.fromisoformat(item["date"])
        if d < start or d > today:
            continue
        weekday = (d.weekday() + 1) % 7  # GitHub heatmaps start on Sunday
        x = grid_x + wi * (cell + gap)
        y = grid_y + weekday * (cell + 3)
        count = int(item["contributionCount"])
        title = f"{count} contributions on {d.isoformat()}"
        parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{shade(count)}"><title>{html.escape(title)}</title></rect>')

parts.extend([
    '<text x="38" y="238" font-size="10" fill="#57606a">Less</text>',
])
for i, color in enumerate(palette):
    parts.append(f'<rect x="{78 + i * 17}" y="228" width="11" height="11" rx="2" fill="{color}"/>')
parts.append('<text x="174" y="238" font-size="10" fill="#57606a">More</text>')
parts.append(f'<text x="942" y="238" text-anchor="end" font-size="10" fill="#57606a">Updated {today.isoformat()} · github.com/{USERNAME}</text>')
parts.append('</g></svg>')

output = Path("assets/github-activity.svg")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text("\n".join(parts), encoding="utf-8")
print(f"Wrote {output}")
