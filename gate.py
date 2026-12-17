"""
Decide whether this week's issue is good enough to publish.

Run after collector.py and check_links.py. Limits are in gate_config.json.
Prints a report; exits with an error when any limit is missed, which stops
the weekly workflow before it publishes.
"""

import json
import sys

from collector import BASE_DIR, OUTPUT_FILE


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build_report(limits, issue, links):
    """Return (passed, report text)."""
    stories = len(issue["stories"])
    failed = issue["failed_sources"]
    reached = issue["sources_monitored"] - len(failed)
    broken = links["broken"]
    percent = 100 * len(broken) / links["checked"] if links["checked"] else 100

    checks = [
        (stories >= limits["min_stories"],
         f"Stories: {stories} (need at least {limits['min_stories']})"),
        (percent <= limits["max_broken_link_percent"],
         f"Broken links: {len(broken)} of {links['checked']}, {percent:.0f}% "
         f"(limit {limits['max_broken_link_percent']}%)"),
        (reached >= limits["min_sources_reached"],
         f"Sources reached: {reached} of {issue['sources_monitored']} "
         f"(need at least {limits['min_sources_reached']})"),
    ]
    lines = [f"Issue {issue['issue_date']}", ""]
    lines += [f"- {'PASS' if ok else 'FAIL'}: {text}" for ok, text in checks]
    for heading, rows in (
        ("Sources not reached", failed),
        ("Broken links", broken),
        ("Links that refused the script (not counted as broken)", links["refused"]),
    ):
        if rows:
            lines += ["", f"{heading}:"] + [f"- {row}" for row in rows]
    return all(ok for ok, _ in checks), "\n".join(lines)


def main():
    passed, report = build_report(
        read(BASE_DIR / "gate_config.json"),
        read(OUTPUT_FILE.with_suffix(".json")),
        read(OUTPUT_FILE.with_name("links.json")),
    )
    print(report)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
