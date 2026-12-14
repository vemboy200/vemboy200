"""Draw vemboy200's commits from the past year, split by repo, as commits.svg."""

import json
import subprocess
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

OUT = Path("commits.svg")
USER = "vemboy200"
TOP = 8  # repos shown by name, the rest go into "other repos"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      commitContributionsByRepository(maxRepositories: 100) {
        repository { name owner { login } }
        contributions { totalCount }
      }
    }
    repositories(first: 100, isFork: true, privacy: PUBLIC, ownerAffiliations: OWNER) {
      nodes { name parent { nameWithOwner } }
    }
  }
}
"""

def gh(*args: str) -> str:
    # The gh CLI is on GitHub's runners and signs in with GH_TOKEN there, or with your own login locally.
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


user = json.loads(gh("api", "graphql", "-f", f"query={QUERY}", "-f", f"login={USER}"))["data"]["user"]
collection = user["contributionsCollection"]

counts = {}
for item in collection["commitContributionsByRepository"]:
    repo = item["repository"]
    counts[f"{repo['owner']['login']}/{repo['name']}"] = item["contributions"]["totalCount"]

# GitHub leaves commits to forks out of its count, so count those straight from each public fork's
# default branch. Commits that also landed upstream through a merged PR are already counted under
# the original repo, so a fork and its original become one row with the bigger of the two numbers.
since = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
for fork in user["repositories"]["nodes"]:
    pages = gh("api", "--paginate", f"repos/{USER}/{fork['name']}/commits?author={USER}&since={since}&per_page=100", "--jq", "length")
    mine = sum(int(n) for n in pages.split())
    upstream = counts.pop(fork["parent"]["nameWithOwner"], 0) if fork["parent"] else 0
    if max(mine, upstream):
        counts[f"{USER}/{fork['name']}"] = max(mine, upstream)

rows = []
for full_name, count in counts.items():
    owner, name = full_name.split("/")
    # Own repos by name only, other people's with the owner in front.
    rows.append((name if owner == USER else full_name, count))
rows.sort(key=lambda row: -row[1])

shown, rest = rows[:TOP], rows[TOP:]
if rest:
    shown.append((f"{len(rest)} other repos", sum(count for _, count in rest)))
# Commits to private repos only come as a total, without repo names.
if collection["restrictedContributionsCount"]:
    shown.append(("private repos", collection["restrictedContributionsCount"]))

total = sum(count for _, count in shown)
biggest = max(count for _, count in shown)

WIDTH, LABEL_W, BAR_X, BAR_MAX, ROW_H, TOP_PAD = 495, 230, 240, 190, 26, 52
height = TOP_PAD + ROW_H * len(shown) + 14

parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="title">',
    f'<title id="title">{escape(USER)}\'s commits by repo, past year: {total}</title>',
    "<style>",
    "text { font: 400 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: #333; }",
    ".head { font-weight: 600; font-size: 18px; fill: #2f80ed; }",
    ".count { fill: #666; }",
    ".card { fill: #fffefe; stroke: #e4e2e2; }",
    ".bar { fill: #2f80ed; }",
    "@media (prefers-color-scheme: dark) {",
    "  text { fill: #c9d1d9; } .count { fill: #8b949e; } .head { fill: #58a6ff; }",
    "  .card { fill: #0d1117; stroke: #30363d; } .bar { fill: #58a6ff; }",
    "}",
    "</style>",
    f'<rect class="card" x="0.5" y="0.5" rx="4.5" width="{WIDTH - 1}" height="{height - 1}"/>',
    f'<text class="head" x="25" y="34">Commits by repo (past year): {total}</text>',
]
for i, (name, count) in enumerate(shown):
    y = TOP_PAD + i * ROW_H
    bar = max(2, round(BAR_MAX * count / biggest))
    label = name if len(name) <= 30 else name[:29] + "…"
    parts.append(f'<text x="25" y="{y + 14}">{escape(label)}</text>')
    parts.append(f'<rect class="bar" x="{BAR_X}" y="{y + 3}" width="{bar}" height="14" rx="3"/>')
    parts.append(f'<text class="count" x="{BAR_X + bar + 6}" y="{y + 14}">{count}</text>')
parts.append("</svg>")

OUT.write_text("\n".join(parts) + "\n")
print(f"{total} commits in {len(rows)} repos")
