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


REPOSITORY = "win12-online/win12"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/pulls?state=all&per_page=100"
OUTPUT_DIR = Path("public")
OUTPUT_PATH = OUTPUT_DIR / "index.html"
REQUEST_HEADERS = {
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "win12-prlist-generator",
}
FOOTER_LINKS = (
    ("Win12 Online", "https://win12-online.github.io/"),
    ("View source", "https://github.com/win12-online/prlist"),
    ("Report an issue", "https://github.com/win12-online/prlist/issues/new"),
)
FOOTER_SEPARATOR = " | "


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


def main() -> None:
    pull_requests = fetch_pull_requests()
    html = render_html(pull_requests)

    if not html.strip():
        fail("Generated HTML is empty.")

    OUTPUT_DIR.mkdir(exist_ok=True)
    (OUTPUT_DIR / ".nojekyll").touch()
    OUTPUT_PATH.write_text(html, encoding="utf-8")


def fetch_pull_requests() -> list[PullRequest]:
    pull_requests: list[PullRequest] = []
    next_url: Optional[str] = API_URL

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
                fail("GitHub API response is not a pull request list.")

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


def render_html(pull_requests: list[PullRequest]) -> str:
    open_prs = sorted(
        (pull_request for pull_request in pull_requests if pull_request.state == "open"),
        key=lambda pull_request: pull_request.created_at or "",
        reverse=True,
    )
    closed_prs = sorted(
        (pull_request for pull_request in pull_requests if pull_request.state == "closed"),
        key=lambda pull_request: pull_request.closed_at or "",
        reverse=True,
    )
    merged_count = sum(1 for pull_request in closed_prs if pull_request.merged_at)
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>{escape(REPOSITORY)} - Pull Requests</title>
  <style>
    body {{
      font-family: monospace, sans-serif;
      background: #fff;
      color: #000;
      margin: 20px;
    }}
    h1, h2 {{
      font-weight: normal;
    }}
    table {{
      border-collapse: collapse;
      width: 100%;
    }}
    th, td {{
      border: 1px solid #ccc;
      padding: 4px 8px;
      text-align: left;
      vertical-align: top;
    }}
    th {{
      background: #f0f0f0;
    }}
    a {{ color: #00f; }}
    a:visited {{ color: #551a8b; }}
    .state-open {{ color: #090; font-weight: bold; }}
    .state-merged {{ color: #60b; font-weight: bold; }}
    .state-closed {{ color: #c00; font-weight: bold; }}
    p {{ margin: 8px 0; }}
  </style>
</head>
<body>
  <h1>{escape(REPOSITORY)} - Pull Requests</h1>
  <p>{len(open_prs)} Open / {len(closed_prs)} Closed ({merged_count} Merged) — Last updated (UTC): {escape(updated_at)}</p>
  {render_footer()}
  <h2>Open PRs</h2>
{render_table(open_prs)}
  <h2>Closed PRs</h2>
{render_table(closed_prs)}
</body>
</html>
"""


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
