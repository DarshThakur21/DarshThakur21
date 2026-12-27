"""Generate both profile cards from GitHub's contribution calendar and public repos."""

import calendar
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

OWNER = "DarshThakur21"
OUTPUT = Path(__file__).resolve().parents[1] / "stats"
DIM = "#b2bbd2"
COLORS = ["#9397ff", "#fbd771", "#70dbbf", "#67baff", "#ff9a7a", "#8791a6"]
QUERY = """
query($owner: String!, $start: DateTime!, $end: DateTime!) {
  user(login: $owner) {
    contributionsCollection(from: $start, to: $end) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def github(*args):
    result = subprocess.run(["gh", "api", *args], check=True, stdout=subprocess.PIPE)
    return json.loads(result.stdout)


def contributions(now):
    # Include the current month and the preceding eleven, even at the year boundary.
    first_index = now.year * 12 + now.month - 12
    months = {}
    for index in range(first_index, first_index + 12):
        year, month = divmod(index, 12)
        months[f"{year}-{month + 1:02d}"] = 0

    start = next(iter(months)) + "-01T00:00:00Z"
    end = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    response = github("graphql", "-f", f"query={QUERY}", "-f", f"owner={OWNER}",
                      "-f", f"start={start}", "-f", f"end={end}")
    if response.get("errors"):
        raise RuntimeError(response["errors"])
    weeks = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    seen = set()
    for week in weeks:
        for day in week["contributionDays"]:
            date = day["date"]
            if date[:7] in months and date not in seen:
                months[date[:7]] += day["contributionCount"]
                seen.add(date)
    if {date[:7] for date in seen} != set(months):
        raise RuntimeError("GitHub returned an incomplete contribution calendar")
    return months


def languages():
    pages = github(f"users/{OWNER}/repos?type=owner&per_page=100", "--paginate", "--slurp")
    counts = Counter(
        repo["language"] or "Unclassified"
        for page in pages for repo in page if not repo["private"]
    )
    if not counts:
        raise RuntimeError("GitHub returned no public repositories")
    groups = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    if len(groups) > len(COLORS):
        tail = groups[len(COLORS) - 1:]
        groups = groups[:len(COLORS) - 1] + [("Other", sum(n for _, n in tail))]
    return groups


def text(x, y, value, size=14, weight=500, color="#f6f7ff", align="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{align}" fill="{color}">{escape(str(value))}</text>')


def card(title, elements):
    body = "\n".join(elements)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="430" height="265" viewBox="0 0 430 265" role="img">
<title>{escape(title)}</title>
<rect x="1" y="1" width="428" height="263" rx="16" fill="#121927" stroke="#30394d" stroke-width="2"/>
<g font-family="Arial, sans-serif">
{body}
</g>
</svg>
"""
    ElementTree.fromstring(svg)
    return svg


def month_label(key):
    year, month = key.split("-")
    return f"{calendar.month_abbr[int(month)]} {year}"


def activity_card(months):
    first, last = next(iter(months)), next(reversed(months))
    period = f"{month_label(first)} – {month_label(last)}"
    total = sum(months.values())
    peak = max(1, max(months.values()))
    items = [
        text(22, 34, "Contributions", 19, 700),
        text(408, 34, period, 14, 500, DIM, "end"),
        text(22, 78, f"{total:,}", 34, 700, "#8aebcb"),
        text(408, 76, "across GitHub", 15, 500, DIM, "end"),
    ]
    for y in (113, 157, 201):
        items.append(f'<path d="M22 {y}H408" stroke="#303c51" stroke-dasharray="3 4"/>')
    for index, (month, count) in enumerate(months.items()):
        x = 30 + index * 32
        height = max(1, round(86 * count / peak)) if count else 0
        y = 201 - height
        items.extend([
            f'<rect x="{x}" y="{y}" width="18" height="{height}" rx="3" fill="#63d9ba"/>',
            text(x + 9, y - 6, count, 12, 600, "#cbf9ee", "middle"),
            text(x + 9, 219, month_label(month)[:3], 11, 500, DIM, "middle"),
        ])
    items.append(text(22, 246, "Monthly contributions · Current month in progress", 12, 500, DIM))
    return card(f"{total} contributions from {period}", items)


def language_card(groups):
    total = sum(count for _, count in groups)
    items = [
        text(22, 34, "Primary languages", 19, 700),
        text(408, 34, f"{total} repos", 14, 500, DIM, "end"),
    ]
    offset = 0
    for index, (language, count) in enumerate(groups):
        color = COLORS[index]
        left = round(offset / total * 386)
        offset += count
        width = round(offset / total * 386) - left
        y = 98 + index * 24
        items.extend([
            f'<rect x="{22 + left}" y="54" width="{max(0, width - 2)}" height="16" rx="2" fill="{color}"/>',
            f'<rect x="22" y="{y - 10}" width="10" height="10" rx="2" fill="{color}"/>',
            text(43, y, language),
            text(331, y, count, 14, 600, "#f3f4ff", "end"),
            text(406, y, f"{count / total:.1%}", 14, 500, DIM, "end"),
        ])
    items.append(text(22, 246, "Public repositories · One primary language per repo", 12, 500, DIM))
    return card(f"Primary languages across {total} public repositories", items)


def main():
    months = contributions(datetime.now(timezone.utc))
    groups = languages()
    activity = activity_card(months)
    breakdown = language_card(groups)
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "activity.svg").write_text(activity, encoding="utf-8", newline="\n")
    (OUTPUT / "languages.svg").write_text(breakdown, encoding="utf-8", newline="\n")
    print(f"{sum(months.values())} contributions, {sum(n for _, n in groups)} public repos")


if __name__ == "__main__":
    main()
