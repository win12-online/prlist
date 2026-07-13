# prlist

> **Note:** The organization's GitHub PR list **has been restored**, and this page is now **read-only**.

[![code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Update PR List](https://github.com/win12-online/prlist/actions/workflows/update-prs.yml/badge.svg)](https://github.com/win12-online/prlist/actions/workflows/update-prs.yml)

Generates a static HTML page listing pull requests across all repositories in the [win12-online](https://github.com/win12-online) organization.

## Requirements

Python 3.14+

## Usage

**Recommended — use [uv](https://docs.astral.sh/uv/) for faster execution:**

```bash
uv run generate_prlist.py
```

Or with standard Python:

```bash
python3 generate_prlist.py
```

## About

prlist fetches pull requests from all repositories in `win12-online` via the GitHub API, groups them by open/closed/merged status, and renders them into a standalone HTML page with per-repository subpages.

## License

[Apache-2.0](LICENSE)
