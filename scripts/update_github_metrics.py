#!/usr/bin/env python3
"""Refresh the three public GitHub metrics directly in README.md."""

from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import json
import re

USERNAME = "navyadonkena"
API = "https://api.github.com"
README_PATH = Path("README.md")
START_MARKER = "<!-- github-metrics:start -->"
END_MARKER = "<!-- github-metrics:end -->"


def get_json(url: str):
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "navyadonkena-profile-metrics",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub API returned HTTP {exc.code}: {body}") from exc
    except URLError as exc:
        raise SystemExit(f"Could not reach GitHub API: {exc}") from exc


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

# Count stars on original repositories only. Forks are excluded so upstream
# project stars are not attributed to this profile.
project_stars = sum(
    int(repo.get("stargazers_count", 0))
    for repo in repositories
    if not repo.get("fork", False)
)

public_repos = int(profile.get("public_repos", len(repositories)))
followers = int(profile.get("followers", 0))

metrics_html = f"""{START_MARKER}
<table width="100%" border="0" cellpadding="0" cellspacing="0">
  <tr>
    <td align="left" valign="top" width="33%">
      <h1>{public_repos}</h1>
      <p>Public repositories</p>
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
{END_MARKER}"""

readme = README_PATH.read_text(encoding="utf-8")

if START_MARKER in readme and END_MARKER in readme:
    before, remainder = readme.split(START_MARKER, 1)
    _, after = remainder.split(END_MARKER, 1)
    updated_readme = before + metrics_html + after
else:
    heading = "### GitHub at a glance 📊"
    old_heading = "### GitHub activity 📊"
    target_heading = heading if heading in readme else old_heading
    start = readme.find(target_heading)
    if start < 0:
        raise SystemExit("Could not find GitHub metrics section in README.md.")
    end = readme.find("\n---", start)
    if end < 0:
        raise SystemExit("Could not find the divider after the GitHub metrics section.")
    updated_readme = (
        readme[:start]
        + heading
        + "\n\n"
        + metrics_html
        + "\n"
        + readme[end:]
    )

README_PATH.write_text(updated_readme, encoding="utf-8")
print(f"Public repositories: {public_repos}")
print(f"Stars on original repositories: {project_stars}")
print(f"Followers: {followers}")
print("Updated README.md")
