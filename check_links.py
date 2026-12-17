"""
Check every hyperlink on a generated briefing page before publishing it.

Why: links once failed inside the GoDaddy embedded widget because they went
through a redirect host (Google News) that refused to load there
(ERR_BLOCKED_BY_RESPONSE). This script flags anything that could repeat that.

Usage:
    python check_links.py                 # checks output/index.html
    python check_links.py path/to/page.html

For each link it reports:
  FAIL  - not an absolute http(s) URL, goes through a redirect host, or the
          page did not load (not found, server error, timeout)
  BOT   - the site refused this script (HTTP 401/402/403/429). Common for
          sec.gov, finra.org, dfs.ny.gov and paywalled news; these usually open
          fine in a browser, so click-test them rather than treating as broken
  WARN  - redirects to a different website, or plain http (not https)
  ok    - loads directly

It also prints, per website, the headers that control embedding
(X-Frame-Options, CSP frame-ancestors, Cross-Origin-Resource-Policy,
Cross-Origin-Opener-Policy). Links open in a new tab (target="_blank"), so these
should not matter — but if a new website shows a different profile from the
ones already working on the live page, click-test it there first.
"""

import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collector import HEADERS, OUTPUT_FILE, REDIRECTOR_HOSTS  # noqa: E402

TIMEOUT = 20
FRAME_HEADERS = (
    "X-Frame-Options",
    "Content-Security-Policy",
    "Cross-Origin-Resource-Policy",
    "Cross-Origin-Opener-Policy",
)


def frame_profile(headers):
    profile = []
    for name in FRAME_HEADERS:
        value = headers.get(name)
        if not value:
            continue
        if name == "Content-Security-Policy":
            parts = [p.strip() for p in value.split(";") if "frame-ancestors" in p]
            if not parts:
                continue
            value = parts[0]
        profile.append(f"{name}: {value}")
    return "; ".join(profile) or "(none)"


def check(url):
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    problems, warnings = [], []
    if parsed.scheme not in {"http", "https"} or not host:
        return url, "FAIL", ["not an absolute web link"], None, None
    if any(host == h or host.endswith("." + h) for h in REDIRECTOR_HOSTS):
        problems.append(f"goes through redirect host {host}")
    if parsed.scheme == "http":
        warnings.append("plain http")

    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True, stream=True)
        response.close()
    except requests.RequestException as exc:
        return url, "FAIL", problems + [f"did not load ({type(exc).__name__})"], None, None

    final_host = urlparse(response.url).netloc.lower()
    bot_blocked = response.status_code in (401, 402, 403, 429)
    if response.status_code >= 400 and not bot_blocked:
        problems.append(f"HTTP {response.status_code}")
    if bot_blocked:
        warnings.append(f"HTTP {response.status_code} to this script - open in a browser to confirm")
    if final_host.removeprefix("www.") != host.removeprefix("www."):
        warnings.append(f"redirects to {final_host}")

    status = "FAIL" if problems else ("BOT" if bot_blocked else ("WARN" if warnings else "ok"))
    return url, status, problems + warnings, final_host, frame_profile(response.headers)


def main():
    page = Path(sys.argv[1]) if len(sys.argv) > 1 else OUTPUT_FILE
    soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
    anchors = soup.find_all("a", href=True)
    links = list(dict.fromkeys(a["href"] for a in anchors))
    missing_new_tab = [a["href"] for a in anchors if a.get("target") != "_blank"]

    print(f"Checking {len(links)} links in {page}\n")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(check, links))

    # Saved next to the page for gate.py
    page.with_name("links.json").write_text(json.dumps({
        "checked": len(results),
        "broken": [f"{url} ({'; '.join(notes)})" for url, status, notes, *_ in results if status == "FAIL"],
        "refused": [url for url, status, *_ in results if status == "BOT"],
    }, indent=2), encoding="utf-8")

    profiles = defaultdict(set)
    counts = defaultdict(int)
    for url, status, notes, final_host, profile in results:
        counts[status] += 1
        if status != "ok":
            print(f"{status:4}  {url}\n      {'; '.join(notes)}")
        if final_host:
            profiles[final_host].add(profile)

    print("\nEmbedding headers by website:")
    for host in sorted(profiles):
        print(f"  {host}: {' | '.join(sorted(profiles[host]))}")

    if missing_new_tab:
        print(f"\nWARN  {len(missing_new_tab)} links do not open in a new tab:")
        for href in missing_new_tab:
            print(f"      {href}")

    print(
        f"\nSummary: {counts['ok']} ok, {counts['BOT']} refused the script, "
        f"{counts['WARN']} warn, {counts['FAIL']} fail"
    )
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
