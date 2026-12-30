"""Redraws assets/stats.svg from live GitHub data. Uses only the Python standard library.

Usage: GITHUB_TOKEN=... python scripts/update_stats.py
"""
import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER = "sonika-tang"
GROUP_AS_OTHER = {"C", "C++", "Java"}  # counted under "Other"
PREFERRED = {"Python", "TypeScript", "JavaScript", "Dart"}  # shown first when counts are tied
ROOT = Path(__file__).resolve().parent.parent
GLYPHS = json.loads((ROOT / "scripts/glyphs.json").read_text())  # JetBrains Mono outlines (OFL)

BG, BAR, INK, DIM = "#1c1528", "#2a2039", "#f3ecfa", "#a99bbd"
YELLOW, CORAL, TEAL, LILAC = "#ffcb57", "#ff7f6e", "#4fd6be", "#b99eff"

QUERY = """query($login: String!, $after: String) { user(login: $login) {
  contributionsCollection { contributionCalendar { totalContributions
    weeks { contributionDays { date contributionCount } } } }
  repositories(first: 100, after: $after, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER) {
    totalCount pageInfo { hasNextPage endCursor } nodes { primaryLanguage { name } } } } }"""


def fetch(after=None):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER, "after": after}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "readme-stats"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise SystemExit(f"GitHub API error: {result['errors']}")
    return result["data"]["user"]


def width(s, size):
    return len(s) * GLYPHS["advance"] * size / GLYPHS["upem"]


def text(s, x, y, size, fill, weight="regular", center=False):
    x -= width(s, size) / 2 if center else 0
    k = size / GLYPHS["upem"]
    paths = "".join(
        f'<path transform="translate({i * GLYPHS["advance"]})" d="{GLYPHS[weight][ch]}"/>'
        for i, ch in enumerate(s) if GLYPHS[weight].get(ch))
    return f'<g fill="{fill}" transform="translate({x:.2f} {y}) scale({k:.5f} {-k:.5f})">{paths}</g>'


def main():
    user = fetch()
    repos, page = user["repositories"], user["repositories"]
    nodes = list(repos["nodes"])
    while page["pageInfo"]["hasNextPage"]:
        page = fetch(page["pageInfo"]["endCursor"])["repositories"]
        nodes += page["nodes"]

    calendar = user["contributionsCollection"]["contributionCalendar"]
    counts = [d["contributionCount"] for w in calendar["weeks"] for d in w["contributionDays"]]
    best = streak = 0
    for count in counts:
        streak = streak + 1 if count else 0
        best = max(best, streak)
    active = sum(count > 0 for count in counts)
    total = calendar["totalContributions"]

    languages = Counter(n["primaryLanguage"]["name"] for n in nodes if n["primaryLanguage"])
    ranked = sorted(languages.items(), key=lambda item: (-item[1], item[0] not in PREFERRED, item[0]))
    top = [(n, c) for n, c in ranked if n not in GROUP_AS_OTHER][:5]
    other = sum(languages.values()) - sum(c for _, c in top)
    if other:
        top.append(("Other", other))

    today = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%b %d, %Y")  # Phnom Penh
    out = [f'<rect width="840" height="340" rx="12" fill="{BG}"/>'
           f'<path d="M0 40V12A12 12 0 0 1 12 0H828A12 12 0 0 1 840 12V40Z" fill="{BAR}"/>']
    out += [f'<circle cx="{24 + i * 20}" cy="20" r="6" fill="{c}"/>' for i, c in enumerate([CORAL, YELLOW, TEAL])]
    out.append(text("stats.log", 420, 26, 16, DIM, center=True))
    figures = [(total, "contributions", YELLOW), (active, "active days", TEAL),
               (best, "day best streak", CORAL), (repos["totalCount"], "public repos", LILAC)]
    for i, (value, label, color) in enumerate(figures):
        x = 24 + i * 204
        out += [text(str(value), x, 100, 42, color, "bold"), text(label, x, 128, 17, INK)]
    out.append(text("Repositories by main language", 24, 186, 18, DIM))
    x, repo_sum = 24, sum(c for _, c in top) or 1
    for i, ((name, count), color) in enumerate(zip(top, [YELLOW, TEAL, LILAC, CORAL, INK, DIM])):
        w = count / repo_sum * 792
        out.append(f'<rect x="{x:.1f}" y="202" width="{max(w - 4, 2):.1f}" height="20" rx="5" fill="{color}"/>')
        x += w
        cx, cy = 24 + i % 3 * 264, 254 + i // 3 * 30
        out += [f'<circle cx="{cx + 7}" cy="{cy - 6}" r="7" fill="{color}"/>', text(name, cx + 24, cy, 17, INK),
                text(str(count), cx + 24 + width(name + " ", 17), cy, 17, color, "bold")]
    out.append(text(f"Past 12 months, updated {today}", 24, 320, 15, DIM))

    label = (f"GitHub stats, updated {today}: {total} contributions in the past year, {active} active days, "
             f"best streak {best} days, {repos['totalCount']} public repositories.")
    (ROOT / "assets/stats.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 340" role="img" aria-label="{label}">'
        f'<title>{label}</title>{"".join(out)}</svg>\n')
    print(label, top)


if __name__ == "__main__":
    main()
