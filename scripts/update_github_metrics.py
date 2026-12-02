#!/usr/bin/env python3
"""Refresh GitHub profile metrics and a compact one-line contribution graph in README.md."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import html
import json
import os

USERNAME = "navyadonkena"
API = "https://api.github.com"
README_PATH = Path("README.md")
START_MARKER = "<!-- github-metrics:start -->"
END_MARKER = "<!-- github-metrics:end -->"
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")


def request_json(url: str, payload: dict | None = None):
    """Call GitHub's REST or GraphQL API using the workflow's short-lived token."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "navyadonkena-profile-metrics",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    data = None
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(url, data=data, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub API returned HTTP {exc.code}: {body}") from exc
    except URLError as exc:
        raise SystemExit(f"Could not reach GitHub API: {exc}") from exc


def get_weekly_contributions() -> list[int]:
    """Return one contribution total for each of the last 52 weeks."""
    if not GITHUB_TOKEN:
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

    result = request_json(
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

    if result.get("errors"):
        raise SystemExit("GitHub GraphQL error: " + json.dumps(result["errors"]))

    user = result.get("data", {}).get("user")
    if not user:
        raise SystemExit(f"GitHub user {USERNAME!r} was not found.")

    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    totals = [
        sum(int(day["contributionCount"]) for day in week["contributionDays"])
        for week in weeks
    ][-52:]

    if len(totals) < 50:
        raise SystemExit(
            f"Expected at least 50 weeks of contribution data; received {len(totals)}."
        )

    return totals


def render_activity_graph(weekly_totals: list[int]) -> str:
    """Render colored cells directly in README HTML; no image or link is used."""
    palette = ["#ebedf0", "#ddd6fe", "#c4b5fd", "#a78bfa", "#7c3aed"]
    peak = max(weekly_totals, default=0)

    cells = []
    for value in weekly_totals:
        if value == 0 or peak == 0:
            color = palette[0]
        elif value <= peak * 0.20:
            color = palette[1]
        elif value <= peak * 0.40:
            color = palette[2]
        elif value <= peak * 0.70:
            color = palette[3]
        else:
            color = palette[4]

        label = f"{value} contributions in this week"
        cells.append(
            f'<td width="13" height="13" bgcolor="{color}" '
            f'title="{html.escape(label)}">&nbsp;</td>'
        )

    return (
        '<p><sub>Less activity</sub>'
        '　　　　　　　　　　　　　　　　　　　　　　　　　'
        '<sub>More activity</sub></p>\n'
        '<table border="0" cellpadding="0" cellspacing="4" '
        'align="center"><tr>'
        + "".join(cells)
        + '</tr></table>\n'
        '<p align="center"><sub>Each square represents one week over the past year.</sub></p>'
    )


profile = request_json(f"{API}/users/{USERNAME}")
repositories = []
page = 1

while True:
    batch = request_json(
        f"{API}/users/{USERNAME}/repos?type=owner&per_page=100&page={page}"
    )
    if not isinstance(batch, list):
        raise SystemExit("GitHub returned an unexpected repositories response.")
    repositories.extend(batch)
    if len(batch) < 100:
        break
    page += 1

# Count stars on original public repositories only, excluding forks.
project_stars = sum(
    int(repository.get("stargazers_count", 0))
    for repository in repositories
    if not repository.get("fork", False) and not repository.get("private", False)
)

public_repos = int(profile.get("public_repos", len(repositories)))
followers = int(profile.get("followers", 0))
weekly_totals = get_weekly_contributions()
activity_graph = render_activity_graph(weekly_totals)

metrics_html = f"""{START_MARKER}
<table width="100%" border="0" cellpadding="0" cellspacing="0">
  <tr>
    <td align="left" valign="top" width="33%">
      <h1>{public_repos}</h1>
      <p>Repositories</p>
    </td>
    <td align="left" valign="top" width="33%">
      <h1>{project_stars}</h1>
      <p>Stars</p>
    </td>
    <td align="left" valign="top" width="33%">
      <h1>{followers}</h1>
      <p>Followers</p>
    </td>
  </tr>
</table>

<hr>

**Contribution activity**

{activity_graph}
{END_MARKER}"""

readme = README_PATH.read_text(encoding="utf-8")
if START_MARKER not in readme or END_MARKER not in readme:
    raise SystemExit("Could not find the GitHub metrics markers in README.md.")

before, remainder = readme.split(START_MARKER, 1)
_, after = remainder.split(END_MARKER, 1)
README_PATH.write_text(before + metrics_html + after, encoding="utf-8")

print(f"Repositories: {public_repos}")
print(f"Stars on original public repositories: {project_stars}")
print(f"Followers: {followers}")
print(f"Contribution weeks rendered: {len(weekly_totals)}")
print("Updated README.md with inline, non-clickable HTML graph.")
