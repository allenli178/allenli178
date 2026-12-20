#!/usr/bin/env python3
"""Render the WORK IN PROGRESS sheet from real GitHub activity.

Reads .github/wip.json, pulls commit activity from the GitHub API and writes a
blueprint-style SVG. Run by .github/workflows/wip.yml on a schedule.

    python3 .github/scripts/wip.py --out assets/wip.svg

Set GITHUB_TOKEN to raise the API rate limit (optional; 60 req/h without it).
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
CY, AM, TX, DIM = "#7fd4ff", "#ffd166", "#d6ecf7", "#4d7f9e"

DEFS = """  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#0a1826"/>
      <stop offset="1" stop-color="#0d2233"/>
    </linearGradient>
    <pattern id="grid" width="100" height="100" patternUnits="userSpaceOnUse">
      <path d="M20 0V100M40 0V100M60 0V100M80 0V100M0 20H100M0 40H100M0 60H100M0 80H100" fill="none" stroke="#7fd4ff" stroke-opacity="0.035"/>
      <path d="M100 0H0V100" fill="none" stroke="#7fd4ff" stroke-opacity="0.085"/>
    </pattern>
    <pattern id="hatch" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="9" height="9" fill="#7fd4ff" fill-opacity="0.14"/>
      <path d="M0 0V9" stroke="#7fd4ff" stroke-width="2.4"/>
    </pattern>
    <style>
      .mono { font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace; }
      .ln2 { fill: none; stroke: #7fd4ff; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
      .diml { fill: none; stroke: #4d7f9e; stroke-width: 1.5; }
      .cy { fill: #7fd4ff; }
      .am { fill: #ffd166; }
      .tx { fill: #d6ecf7; }
      .dm { fill: #4d7f9e; }
    </style>
  </defs>"""


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def gh(path, token):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "wip-svg"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(API + path, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def repo_activity(owner, repo, since, token):
    """Return (per-day commit counts, last push date) or None if the repo is missing."""
    try:
        meta = gh(f"/repos/{owner}/{repo}", token)
    except urllib.error.HTTPError as e:
        if e.code in (404, 403):
            return None
        raise
    days = {}
    page = 1
    while page <= 10:
        try:
            batch = gh(
                f"/repos/{owner}/{repo}/commits?since={since}&per_page=100&page={page}", token
            )
        except urllib.error.HTTPError as e:
            if e.code == 409:  # empty repository
                break
            raise
        if not batch:
            break
        for c in batch:
            stamp = c["commit"]["committer"]["date"][:10]
            days[stamp] = days.get(stamp, 0) + 1
        if len(batch) < 100:
            break
        page += 1
    return days, (meta.get("pushed_at") or "")[:10]


def render(cfg, rows, today):
    W, H = 1200, 352
    X0, PITCH, CW, CH = 420, 18, 14, 26
    n = cfg.get("window_days", 30)
    dates = [(today - dt.timedelta(days=n - 1 - i)).isoformat() for i in range(n)]

    body, total = "", 0
    for i, row in enumerate(rows):
        y = 142 + i * 62
        label = esc(row.get("label", ""))
        if row.get("days") is None:
            sub = "no public repo"
            cells = "".join(
                f'    <rect x="{X0 + k*PITCH}" y="{y-CH//2}" width="{CW}" height="{CH}" rx="2.5" '
                f'class="diml" stroke-opacity="0.35" stroke-dasharray="3 3"/>\n' for k in range(n)
            )
            right = f'  <text x="990" y="{y+2}" class="mono dm" font-size="15">—</text>\n'
            right += f'  <text x="990" y="{y+22}" class="mono dm" font-size="12">private / not public</text>\n'
        else:
            sub = esc(row["repo"])
            cells = ""
            for k, d in enumerate(dates):
                c = row["days"].get(d, 0)
                x = X0 + k * PITCH
                if c == 0:
                    cells += f'    <rect x="{x}" y="{y-CH//2}" width="{CW}" height="{CH}" rx="2.5" class="diml" stroke-opacity="0.4"/>\n'
                elif c == 1:
                    cells += f'    <rect x="{x}" y="{y-CH//2}" width="{CW}" height="{CH}" rx="2.5" fill="{CY}" fill-opacity="0.22" stroke="{CY}" stroke-width="1.2"/>\n'
                elif c <= 3:
                    cells += f'    <rect x="{x}" y="{y-CH//2}" width="{CW}" height="{CH}" rx="2.5" fill="{CY}" fill-opacity="0.5" stroke="{CY}" stroke-width="1.2"/>\n'
                else:
                    cells += f'    <rect x="{x}" y="{y-CH//2}" width="{CW}" height="{CH}" rx="2.5" fill="url(#hatch)" stroke="{CY}" stroke-width="1.5"/>\n'
            count = row["count"]
            total += count
            push = row["pushed"] or "—"
            right = f'  <text x="990" y="{y+2}" class="mono am" font-size="17" font-weight="700">{count} commits</text>\n'
            right += f'  <text x="990" y="{y+22}" class="mono dm" font-size="12">pushed {esc(push[5:])}</text>\n'

        body += f'''  <text x="44" y="{y-4}" class="mono tx" font-size="17">{label}</text>
  <text x="44" y="{y+18}" class="mono dm" font-size="13">{sub}</text>
  <g>
{cells}  </g>
{right}'''

    axis_x1 = X0 + n * PITCH
    ticks = "".join(
        f'<path d="M{X0 + k*PITCH} 94V104"/>' for k in range(0, n + 1, 10)
    )
    axis = f'''  <g class="diml" stroke-opacity="0.6"><path d="M{X0} 99H{axis_x1}"/>{ticks}</g>
  <text x="{X0}" y="88" class="mono dm" font-size="12">-{n}d</text>
  <text x="{X0 + n*PITCH//2}" y="88" text-anchor="middle" class="mono dm" font-size="12">-{n//2}d</text>
  <text x="{axis_x1}" y="88" text-anchor="end" class="mono dm" font-size="12">today</text>
  <path d="M{axis_x1+6} 108V292" stroke="{AM}" stroke-width="1.6" stroke-dasharray="10 5 3 5" fill="none"/>
  <text x="{axis_x1+6}" y="310" text-anchor="middle" class="mono am" font-size="12" letter-spacing="2">NOW</text>'''

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="work in progress — real commit activity over the last {n} days">
{DEFS}
  <rect width="{W}" height="{H}" rx="16" fill="url(#bg)"/>
  <rect width="{W}" height="{H}" rx="16" fill="url(#grid)"/>
  <rect x="16" y="16" width="{W-32}" height="{H-32}" rx="8" fill="none" stroke="{CY}" stroke-opacity="0.28" stroke-width="1.5"/>

  <text x="44" y="54" class="mono am" font-size="15" letter-spacing="2.5">{esc(cfg.get("title", "FIG. 3 — WORK IN PROGRESS"))}</text>
  <text x="{W-44}" y="54" text-anchor="end" class="mono dm" font-size="14">window: last {n} days · live data</text>
  <path d="M44 70H{W-44}" class="diml" stroke-opacity="0.55"/>

{axis}

{body}

  <text x="44" y="326" class="mono dm" font-size="13">source: GitHub API · rendered by .github/workflows/wip.yml · data is real, the deadlines are not</text>
  <text x="{W-44}" y="326" text-anchor="end" class="mono am" font-size="13">{total} commits / {n}d</text>
</svg>
'''
    return svg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=".github/wip.json")
    ap.add_argument("--out", default="assets/wip.svg")
    ap.add_argument("--owner", default=os.environ.get("GITHUB_REPOSITORY_OWNER", "allenli178"))
    args = ap.parse_args()

    cfg = json.load(open(args.config, encoding="utf-8"))
    n = cfg.get("window_days", 30)
    today = dt.datetime.now(dt.timezone.utc).date()
    since = (today - dt.timedelta(days=n - 1)).isoformat() + "T00:00:00Z"
    token = os.environ.get("GITHUB_TOKEN")

    rows = []
    for r in cfg["rows"]:
        row = {"label": r.get("label", ""), "repo": r.get("repo")}
        if r.get("repo"):
            res = repo_activity(args.owner, r["repo"], since, token)
            if res is None:
                print(f"! {r['repo']}: not found or private", file=sys.stderr)
                row["days"] = None
            else:
                days, pushed = res
                row["days"] = days
                row["pushed"] = pushed
                row["count"] = sum(days.values())
        else:
            row["days"] = None
        rows.append(row)

    svg = render(cfg, rows, today)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"wrote {args.out} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
