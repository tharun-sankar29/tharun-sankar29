"""Generate static, accessible GitHub activity cards using public REST data.

Usage: python scripts/generate_stats.py --output-dir dist
GITHUB_TOKEN is optional locally; Actions supplies its built-in repository token.
Only public user endpoints are read. Failures leave existing cards untouched.
"""

import argparse
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


def fetch(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats",
               "X-GitHub-Api-Version": "2026-03-10"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/{path}", headers=headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def collect(username, now):
    repositories = []
    page = 1
    while True:
        batch = fetch(f"users/{username}/repos?type=owner&per_page=100&page={page}")
        repositories.extend(repo for repo in batch if not repo.get("private", False))
        if len(batch) < 100:
            break
        page += 1
    events = []
    cutoff = now - timedelta(days=30)
    for page in range(1, 4):
        batch = fetch(f"users/{username}/events/public?per_page=100&page={page}")
        events.extend(event for event in batch
                      if event.get("public") is True
                      and datetime.fromisoformat(event["created_at"].replace("Z", "+00:00")) >= cutoff)
        if len(batch) < 100:
            break
    return {
        "repositories": len(repositories),
        "stars": sum(repo["stargazers_count"] for repo in repositories if not repo["fork"]),
        "events": len(events),
    }


def render(username, stats, now, dark=False):
    bg, border, fg, muted, accent = (
        ("#0d1117", "#30363d", "#f0f6fc", "#9198a1", "#79c0ff") if dark else
        ("#ffffff", "#d1d9e0", "#1f2328", "#59636e", "#0969da")
    )
    rows = [("Public repositories", stats["repositories"]),
            ("Stars on non-fork repositories", stats["stars"]),
            ("Recent public events", stats["events"])]
    contents = []
    for index, (label, value) in enumerate(rows):
        y = 91 + index * 42
        contents.append(f'<text x="24" y="{y}" fill="{muted}">{label}</text>'
                        f'<text x="572" y="{y}" text-anchor="end" fill="{accent}" font-weight="600">{value:,}</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="600" height="264" viewBox="0 0 600 264" role="img" aria-labelledby="title description">
<title id="title">{escape(username)} — public GitHub activity</title>
<desc id="description">{stats["repositories"]} public repositories, {stats["stars"]} stars on non-fork repositories, {stats["events"]} recent public events. Events cover up to the latest 300 public events in the past 30 days. Updated {now:%Y-%m-%d} UTC.</desc>
<rect x="0.5" y="0.5" width="599" height="263" rx="12" fill="{bg}" stroke="{border}"/>
<g font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="16">
<text x="24" y="39" fill="{fg}" font-size="21" font-weight="600">Public GitHub activity</text>
{"".join(contents)}
<path d="M24 196 H576" stroke="{border}"/>
<text x="24" y="222" fill="{muted}" font-size="12">Events: latest 300 public events, past 30 days</text>
<text x="24" y="245" fill="{muted}" font-size="12">Updated {now:%Y-%m-%d} UTC · github.com/{escape(username)}</text>
</g>
</svg>
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default="tharun-sankar29")
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", args.username):
        parser.error("Invalid GitHub username")
    now = datetime.now(timezone.utc)
    stats = collect(args.username, now)
    cards = {"github-stats.svg": render(args.username, stats, now),
             "github-stats-dark.svg": render(args.username, stats, now, dark=True)}
    for card in cards.values():
        ET.fromstring(card)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for filename, card in cards.items():
        target = args.output_dir / filename
        temporary = target.with_suffix(".svg.tmp")
        temporary.write_text(card, encoding="utf-8")
        temporary.replace(target)
    print(f"Generated public stats: {stats}")


if __name__ == "__main__":
    main()
