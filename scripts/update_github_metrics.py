#!/usr/bin/env python3
"""Update GitHub profile metrics and a one-line contribution sparkline in README.md."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import html
import json

USERNAME = "navyadonkena"
API = "https://api.github.com"
README_PATH = Path("README.md")
START_MARKER = "<!-- github-metrics:start -->"
END_MARKER = "<!-- github-metrics:end -->"
GITHUB_TOKEN = __import__("os").environ.get("GITHUB_TOKEN")


def get_json(url: str, token: str | None = None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "navyadonkena-profile-metrics",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub API returned HTTP {exc.code}: {body}") from exc
    except URLError as exc:
        raise SystemExit(f"Could not reach GitHub API: {exc}") from exc


def get_contribution_sparkline() -> str:
    if not GITHUB_TOKEN:
        raise SystemExit("GITHUB_TOKEN is not available to this workflow.")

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
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "User-Agent": "navya-github-profile-metrics",
        },
    )

    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub GraphQL returned HTTP {exc.code}: {body}") from exc
    except URLError as exc:
        raise SystemExit(f"Could not reach GitHub GraphQL API: {exc}") from exc

    if result.get("errors"):
        raise SystemExit("GitHub GraphQL error: " + json.dumps(result["errors"]))

    user = result.get("data", {}).get("user")
    if not user:
        raise SystemExit(f"GitHub user {USERNAME!r} was not found in GraphQL response.")

    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    weekly_totals = [
        sum(int(day["contributionCount"]) for day in week["contributionDays"])
        for week in weeks
    ][-52:]

    if len(weekly_totals) < 50:
        raise SystemExit(
            f"Expected at least 50 weeks of contribution data; received {len(weekly_totals)}."
        )

    # A one-line sparkline: each character represents one week's contribution volume.
    glyphs = "▁▂▃▄▅▆▇█"
    peak = max(weekly_totals, default=0)
    if peak == 0:
        return glyphs[0] * len(weekly_totals)

    output = []
    for value in weekly_totals:
        if value == 0:
            output.append(glyphs[0])
        else:
            level = max(1, min(7, round(value / peak * 7)))
            output.append(glyphs[level])
    return "".join(output)


profile = get_json(f"{API}/users/{USERNAME}")
repositories = []
page = 1

while True:
    batch = get_json(
        f"{API}/users/{USERNAME}/repos?type=owner&per_page=100&page={page}"
    )
    if not isinstance(batch, list):
        raise SystemExit("GitHub returned an unexpected repositories response.")
    repositories.extend(batch)
    if len(batch) < 100:
        break
    page += 1

# Stars are counted on original public repositories, excluding forked projects.
project_stars = sum(
    int(repo.get("stargazers_count", 0))
    for repo in repositories
    if not repo.get("fork", False)
)

public_repos = int(profile.get("public_repos", len(repositories)))
followers = int(profile.get("followers", 0))
sparkline = get_contribution_sparkline()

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

**Contribution activity** · Weekly contributions over the past year

<p align="center"><code>{html.escape(sparkline)}</code></p>

<p>
  <sub>Less activity</sub>
  <span> · </span>
  <sub>Each bar represents one week</sub>
  <span> · </span>
  <sub>More activity</sub>
</p>
{END_MARKER}"""

readme = README_PATH.read_text(encoding="utf-8")
if START_MARKER not in readme or END_MARKER not in readme:
    raise SystemExit("Could not find the GitHub metrics markers in README.md.")

before, remainder = readme.split(START_MARKER, 1)
_, after = remainder.split(END_MARKER, 1)
updated_readme = before + metrics_html + after

README_PATH.write_text(updated_readme, encoding="utf-8")

print(f"Repositories: {public_repos}")
print(f"Stars on original public repositories: {project_stars}")
print(f"Followers: {followers}")
print(f"Weekly contribution graph: {sparkline}")
print("Updated README.md")
