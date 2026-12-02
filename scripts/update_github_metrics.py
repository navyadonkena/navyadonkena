#!/usr/bin/env python3
"""Generate an unlinked, self-hosted SVG dashboard for the GitHub profile README."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import html
import json
import math
import os

USERNAME = "navyadonkena"
API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN")
OUTPUT = Path("assets/github-metrics.svg")


def github_json(url: str, payload: dict | None = None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "navyadonkena-profile-dashboard",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"

    request = Request(url, data=data, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub API error {exc.code}: {detail}") from exc
    except URLError as exc:
        raise SystemExit(f"Could not reach GitHub API: {exc}") from exc


def get_metrics() -> tuple[int, int, int]:
    profile = github_json(f"{API}/users/{USERNAME}")

    repositories = []
    page = 1
    while True:
        batch = github_json(
            f"{API}/users/{USERNAME}/repos?type=owner&per_page=100&page={page}"
        )
        if not isinstance(batch, list):
            raise SystemExit("Unexpected response while reading public repositories.")
        repositories.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    # Count stars on public repositories owned by this account; exclude forks.
    stars = sum(
        int(repo.get("stargazers_count", 0))
        for repo in repositories
        if not repo.get("private", False) and not repo.get("fork", False)
    )

    return (
        int(profile.get("public_repos", len(repositories))),
        stars,
        int(profile.get("followers", 0)),
    )


def get_weekly_contributions() -> list[int]:
    if not TOKEN:
        raise SystemExit("The workflow-provided GITHUB_TOKEN is missing.")

    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=364)

    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            weeks {
              contributionDays {
                contributionCount
              }
            }
          }
        }
      }
    }
    """

    response = github_json(
        "https://api.github.com/graphql",
        {
            "query": query,
            "variables": {
                "login": USERNAME,
                "from": f"{start.isoformat()}T00:00:00Z",
                "to": f"{today.isoformat()}T23:59:59Z",
            },
        },
    )

    if response.get("errors"):
        raise SystemExit("GitHub GraphQL error: " + json.dumps(response["errors"]))

    user = response.get("data", {}).get("user")
    if not user:
        raise SystemExit(f"GitHub user {USERNAME!r} was not found.")

    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    totals = [
        sum(int(day["contributionCount"]) for day in week["contributionDays"])
        for week in weeks
    ][-52:]

    if len(totals) < 50:
        raise SystemExit(f"Expected at least 50 weeks of data; received {len(totals)}.")

    return totals


def level_color(value: int, peak: int) -> str:
    colors = ["#ebedf0", "#ddd6fe", "#c4b5fd", "#a78bfa", "#7c3aed"]
    if value <= 0 or peak <= 0:
        return colors[0]
    # Logarithmic scaling keeps moderate weeks visible despite peak weeks.
    level = max(1, min(4, math.ceil(math.log1p(value) / math.log1p(peak) * 4)))
    return colors[level]


def build_svg(metrics: tuple[int, int, int], weekly: list[int]) -> str:
    repo_count, stars, followers = metrics
    width, height = 1080, 260
    left, right = 24, 1056
    graph_y = 218
    graph_width = right - left
    gap = 6
    cell_width = (graph_width - gap * (len(weekly) - 1)) / len(weekly)
    peak = max(weekly, default=0)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">GitHub activity dashboard for Navya</title>',
        '<desc id="desc">Public repositories, stars, followers, and weekly GitHub contribution activity over the past year.</desc>',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Arial, sans-serif">',
    ]

    centers = [200, 540, 880]
    values = [repo_count, stars, followers]
    labels = ["Repositories", "Stars", "Followers"]

    for x, value, label in zip(centers, values, labels):
        parts.append(
            f'<text x="{x}" y="76" text-anchor="middle" font-size="38" '
            f'font-weight="600" fill="#24292f">{value:,}</text>'
        )
        parts.append(
            f'<text x="{x}" y="108" text-anchor="middle" font-size="17" '
            f'fill="#57606a">{html.escape(label)}</text>'
        )

    # Quiet separators between the three metrics, not card borders.
    parts.append('<line x1="370" y1="28" x2="370" y2="124" stroke="#e5e7eb"/>')
    parts.append('<line x1="710" y1="28" x2="710" y2="124" stroke="#e5e7eb"/>')
    parts.append('<line x1="24" y1="145" x2="1056" y2="145" stroke="#e5e7eb"/>')

    parts.append(
        '<text x="24" y="181" font-size="18" font-weight="600" fill="#24292f">'
        'Contribution activity</text>'
    )
    parts.append(
        '<text x="1056" y="181" text-anchor="end" font-size="13" fill="#57606a">'
        'Past 52 weeks</text>'
    )

    parts.append(
        '<text x="24" y="204" font-size="12" fill="#57606a">Less activity</text>'
    )
    parts.append(
        '<text x="1056" y="204" text-anchor="end" font-size="12" fill="#57606a">'
        'More activity</text>'
    )

    for index, count in enumerate(weekly):
        x = left + index * (cell_width + gap)
        color = level_color(count, peak)
        parts.append(
            f'<rect x="{x:.2f}" y="{graph_y}" width="{cell_width:.2f}" '
            f'height="17" rx="4" fill="{color}">'
            f'<title>{count} contributions in week {index + 1}</title></rect>'
        )

    parts.append('</g></svg>')
    return "\n".join(parts)


def main():
    metrics = get_metrics()
    weekly = get_weekly_contributions()
    svg = build_svg(metrics, weekly)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(svg, encoding="utf-8")

    print(f"Repositories: {metrics[0]}")
    print(f"Stars on public original repositories: {metrics[1]}")
    print(f"Followers: {metrics[2]}")
    print(f"Contribution weeks rendered: {len(weekly)}")
    print(f"Generated unlinked dashboard image: {OUTPUT}")


if __name__ == "__main__":
    main()
