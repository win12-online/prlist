#!/usr/bin/env python3

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
import json
import os
from pathlib import Path
import sys
from typing import Any, Iterable, Optional
import urllib.error
import urllib.request


ORG_NAME = "win12-online"
OUTPUT_PATH = Path("index.html")
REPO_PAGES_DIR = Path("repos")
REQUEST_HEADERS = {
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "win12-prlist-generator",
}
EXCLUDED_REPOSITORIES = {"prlist", ".github", "win12-online.github.io"}
FOOTER_LINKS = (
    ("Win12 Online", "https://win12-online.github.io/"),
    ("View source", "https://github.com/win12-online/prlist"),
    ("Report an issue", "https://github.com/win12-online/prlist/issues/new"),
)
FOOTER_SEPARATOR = " | "
NOTICE_HTML = "The organization's GitHub PR list <strong>has been restored</strong>, and this page is now <strong>read-only</strong>."


@dataclass(frozen=True)
class PullRequest:
    number: int | str
    title: str
    state: str
    created_at: Optional[str]
    closed_at: Optional[str]
    merged_at: Optional[str]
    author: str
    html_url: str

    @property
    def display_state(self) -> str:
        if self.merged_at:
            return "merged"
        if self.state == "open":
            return "open"
        return "closed"


@dataclass(frozen=True)
class RepoPRs:
    name: str
    pull_requests: list[PullRequest]


def main() -> None:
    repo_names = fetch_repos(ORG_NAME)
    if not repo_names:
        fail("No repositories found in organization.")

    repo_prs_list: list[RepoPRs] = []
    for repo_name in repo_names:
        pull_requests = fetch_repo_prs(ORG_NAME, repo_name)
        if pull_requests:
            repo_prs_list.append(RepoPRs(name=repo_name, pull_requests=pull_requests))

    if not repo_prs_list:
        fail("No pull requests found across any repository.")

    write_site(ORG_NAME, repo_prs_list)


def write_site(org: str, repo_prs_list: list[RepoPRs]) -> None:
    REPO_PAGES_DIR.mkdir(parents=True, exist_ok=True)
    for path in REPO_PAGES_DIR.glob("*.html"):
        path.unlink()

    OUTPUT_PATH.write_text(render_index_html(org, repo_prs_list), encoding="utf-8")
    for repo_prs in repo_prs_list:
        repo_page_path(repo_prs.name).write_text(
            render_repo_html(org, repo_prs),
            encoding="utf-8",
        )


def fetch_repos(org: str) -> list[str]:
    repos: list[dict[str, Any]] = []
    next_url: Optional[str] = f"https://api.github.com/orgs/{org}/repos?per_page=100"

    while next_url:
        page_data, next_url = fetch_page(next_url)
        repos.extend(page_data)

    return sorted(
        repo["name"]
        for repo in repos
        if repo["name"] not in EXCLUDED_REPOSITORIES and not repo.get("private")
    )


def fetch_repo_prs(org: str, repo: str) -> list[PullRequest]:
    pull_requests: list[PullRequest] = []
    next_url: Optional[str] = (
        f"https://api.github.com/repos/{org}/{repo}/pulls?state=all&per_page=100"
    )

    while next_url:
        page_data, next_url = fetch_page(next_url)
        pull_requests.extend(parse_pull_request(item) for item in page_data)

    return pull_requests


def fetch_page(url: str) -> tuple[list[dict[str, Any]], Optional[str]]:
    request = urllib.request.Request(url, headers=request_headers())

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status != 200:
                fail(f"GitHub API request failed: HTTP {response.status}")

            data = json.loads(response.read().decode("utf-8"))
            if not isinstance(data, list):
                fail("GitHub API response is not a list.")

            return data, parse_next_link(response.headers.get("Link", ""))
    except urllib.error.HTTPError as error:
        message = error.read().decode("utf-8", errors="replace")
        fail(f"GitHub API request failed: HTTP {error.code} {message}")
    except urllib.error.URLError as error:
        fail(f"GitHub API request failed: {error}")
    except json.JSONDecodeError as error:
        fail(f"Failed to parse GitHub API response: {error}")


def request_headers() -> dict[str, str]:
    headers = dict(REQUEST_HEADERS)
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def parse_next_link(link_header: str) -> Optional[str]:
    for item in link_header.split(","):
        url_part, *params = (part.strip() for part in item.split(";"))
        if "rel=\"next\"" not in params:
            continue
        if url_part.startswith("<") and url_part.endswith(">"):
            return url_part[1:-1]

    return None


def parse_pull_request(item: dict[str, Any]) -> PullRequest:
    user = item.get("user") or {}

    return PullRequest(
        number=item.get("number", ""),
        title=item.get("title", ""),
        state=item.get("state", ""),
        created_at=item.get("created_at"),
        closed_at=item.get("closed_at"),
        merged_at=item.get("merged_at"),
        author=user.get("login", ""),
        html_url=item.get("html_url", ""),
    )


def render_index_html(org: str, repo_prs_list: list[RepoPRs]) -> str:
    total_open = sum(
        1
        for repo_prs in repo_prs_list
        for pull_request in repo_prs.pull_requests
        if pull_request.state == "open"
    )
    total_closed = sum(
        1
        for repo_prs in repo_prs_list
        for pull_request in repo_prs.pull_requests
        if pull_request.state == "closed"
    )
    total_merged = sum(
        1
        for repo_prs in repo_prs_list
        for pull_request in repo_prs.pull_requests
        if pull_request.merged_at
    )
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    project_rows = "\n".join(render_project_row(repo_prs) for repo_prs in repo_prs_list)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>{escape(org)} - Pull Requests</title>
{render_style()}
</head>
<body>
  <h1>{escape(org)} - Pull Requests</h1>
  {render_notice()}
  <p>Total: {total_open} Open / {total_closed} Closed ({total_merged} Merged) across {len(repo_prs_list)} repos — Last updated (UTC): {escape(updated_at)}</p>
  {render_footer()}
  <h2>Projects</h2>
  <table>
    <thead>
      <tr><th>Project</th><th>Open</th><th>Closed</th><th>Merged</th></tr>
    </thead>
    <tbody>
{project_rows}
    </tbody>
  </table>
</body>
</html>
"""


def render_project_row(repo_prs: RepoPRs) -> str:
    open_count = sum(
        1 for pull_request in repo_prs.pull_requests if pull_request.state == "open"
    )
    closed_count = sum(
        1 for pull_request in repo_prs.pull_requests if pull_request.state == "closed"
    )
    merged_count = sum(1 for pull_request in repo_prs.pull_requests if pull_request.merged_at)
    page_url = f"repos/{repo_prs.name}.html"

    return (
        "      <tr>\n"
        f"        <td><a href=\"{escape(page_url, quote=True)}\">{escape(repo_prs.name)}</a></td>\n"
        f"        <td>{open_count}</td>\n"
        f"        <td>{closed_count}</td>\n"
        f"        <td>{merged_count}</td>\n"
        "      </tr>"
    )


def render_repo_html(org: str, repo_prs: RepoPRs) -> str:
    open_prs = sorted(
        (
            pull_request
            for pull_request in repo_prs.pull_requests
            if pull_request.state == "open"
        ),
        key=lambda pull_request: pull_request.created_at or "",
        reverse=True,
    )
    closed_prs = sorted(
        (
            pull_request
            for pull_request in repo_prs.pull_requests
            if pull_request.state == "closed"
        ),
        key=lambda pull_request: pull_request.closed_at or "",
        reverse=True,
    )
    merged_count = sum(1 for pull_request in closed_prs if pull_request.merged_at)
    repo_url = f"https://github.com/{org}/{repo_prs.name}"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>{escape(org)}/{escape(repo_prs.name)} - Pull Requests</title>
{render_style()}
</head>
<body>
  <h1><a href="{escape(repo_url, quote=True)}">{escape(org)}/{escape(repo_prs.name)}</a> - Pull Requests</h1>
  {render_notice()}
  <p>{len(open_prs)} Open / {len(closed_prs)} Closed ({merged_count} Merged)</p>
  {render_footer()}
  <p><a href="../index.html">&larr; Back to projects</a></p>
  <h3>Open PRs</h3>
{render_table(open_prs)}
  <h3>Closed PRs</h3>
{render_table(closed_prs)}
</body>
</html>
"""


def render_style() -> str:
    return """  <style>
    body {
      font-family: monospace, sans-serif;
      background: #fff;
      color: #000;
      margin: 20px;
    }
    h1, h2, h3 {
      font-weight: normal;
    }
    table {
      border-collapse: collapse;
      width: 100%;
    }
    th, td {
      border: 1px solid #ccc;
      padding: 4px 8px;
      text-align: left;
      vertical-align: top;
    }
    th {
      background: #f0f0f0;
    }
    a { color: #00f; }
    a:visited { color: #551a8b; }
    .state-open { color: #090; font-weight: bold; }
    .state-merged { color: #60b; font-weight: bold; }
    .state-closed { color: #c00; font-weight: bold; }
    p { margin: 8px 0; }
    .notice-banner {
      display: flex;
      align-items: center;
      background: #e0e0e0;
      border: 2px solid #d52a2a;
      padding: 12px 16px;
      margin: 12px 0;
    }
    .notice-text strong {
      font-weight: bold;
    }
  </style>"""


def repo_page_path(repo_name: str) -> Path:
    return REPO_PAGES_DIR / f"{repo_name}.html"


def render_table(pull_requests: Iterable[PullRequest]) -> str:
    rows = [render_row(pull_request) for pull_request in pull_requests]
    if not rows:
        rows = ["      <tr><td colspan=\"6\" style=\"color:#999;\">No PRs found.</td></tr>"]

    return (
        "  <table>\n"
        "    <thead>\n"
        "      <tr><th>#</th><th>Title</th><th>State</th><th>Author</th><th>Created</th><th>Closed</th></tr>\n"
        "    </thead>\n"
        "    <tbody>\n"
        f"{chr(10).join(rows)}\n"
        "    </tbody>\n"
        "  </table>"
    )


def render_row(pull_request: PullRequest) -> str:
    return (
        "      <tr>\n"
        f"        <td><a href=\"{escape(pull_request.html_url, quote=True)}\">#{escape(str(pull_request.number))}</a></td>\n"
        f"        <td>{escape(pull_request.title)}</td>\n"
        f"        <td>{render_state(pull_request)}</td>\n"
        f"        <td>{escape(pull_request.author)}</td>\n"
        f"        <td>{escape(format_date(pull_request.created_at))}</td>\n"
        f"        <td>{render_closed_date(pull_request)}</td>\n"
        "      </tr>"
    )


def render_state(pull_request: PullRequest) -> str:
    states = {
        "open": ("state-open", "OPEN"),
        "merged": ("state-merged", "MERGED"),
        "closed": ("state-closed", "CLOSED"),
    }
    css_class, label = states[pull_request.display_state]
    return f"<span class=\"{css_class}\">{label}</span>"


def render_closed_date(pull_request: PullRequest) -> str:
    if pull_request.merged_at:
        return f"{escape(format_date(pull_request.merged_at))} (merged)"
    if pull_request.closed_at:
        return escape(format_date(pull_request.closed_at))
    return "-"


def render_notice() -> str:
    return (
        '<div class="notice-banner">\n'
        '    <div class="notice-text"><strong>Note:</strong> '
        f"{NOTICE_HTML}</div>\n"
        "  </div>"
    )


def render_footer() -> str:
    links = (
        f"<a href=\"{escape(url, quote=True)}\">{escape(label)}</a>"
        for label, url in FOOTER_LINKS
    )
    return f"<p>{FOOTER_SEPARATOR.join(links)}</p>"


def format_date(value: Optional[str]) -> str:
    if value:
        return value[:10]
    return "-"


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
