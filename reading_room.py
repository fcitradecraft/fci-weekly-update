"""
Build the FCIT Reading Room page from reading_room.json.

The list is kept by hand. This script checks it and writes site/reading-room/index.html.
newsletter.py reads the same list to choose its monthly reading room pick.

    python reading_room.py            # check the list and build the page
    python reading_room.py --check    # check the list only
"""

import json
import sys
from datetime import date, datetime

from jinja2 import Environment, FileSystemLoader

from collector import BASE_DIR, TEMPLATES_DIR, is_safe_link

LIST_FILE = BASE_DIR / "reading_room.json"
OUTPUT_FILE = BASE_DIR / "site" / "reading-room" / "index.html"
GROUPS = {  # page order and headings
    "writing": "Writing",
    "quoted": "Quoted in",
    "listen": "Podcasts, video and talks",
}
REQUIRED = ("group", "type", "title", "publication", "date", "url")


def load_items():
    """All items, checked, newest first within each group (undated last). Raises ValueError."""
    items = json.loads(LIST_FILE.read_text(encoding="utf-8"))["items"]
    problems, seen = [], set()
    for number, item in enumerate(items, 1):
        where = f"Item {number} ({item.get('title', 'no title')})"
        missing = [field for field in REQUIRED if not isinstance(item.get(field), str)]
        if missing:
            problems.append(f"{where}: missing {', '.join(missing)}")
            continue
        if item["group"] not in GROUPS:
            problems.append(f"{where}: group must be one of {', '.join(GROUPS)}")
        if not item["title"].strip() or not item["publication"].strip():
            problems.append(f"{where}: title and publication can't be empty")
        if not is_safe_link(item["url"]):
            problems.append(f"{where}: the link must go straight to the publisher")
        if item["url"] in seen:
            problems.append(f"{where}: the same link is listed twice")
        seen.add(item["url"])
        if item["date"]:
            try:
                date.fromisoformat(item["date"])
            except ValueError:
                problems.append(f"{where}: date must be YYYY-MM-DD or empty")
        if (item["group"] == "quoted") != bool(item.get("quote", "").strip()):
            problems.append(f"{where}: a quote goes with group quoted, and only there")
    if problems:
        raise ValueError("reading_room.json has problems:\n  " + "\n  ".join(problems))
    newest_first = sorted(items, key=lambda i: i["date"], reverse=True)  # "" (undated) sorts last
    return sorted(newest_first, key=lambda i: list(GROUPS).index(i["group"]))


def display_date(value):
    return datetime.strptime(value, "%Y-%m-%d").strftime("%B %-d, %Y") if value else ""


def build(items):
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    env.filters["display_date"] = display_date
    groups = [(heading, [i for i in items if i["group"] == key]) for key, heading in GROUPS.items()]
    html = env.get_template("reading_room.html").render(
        groups=[(heading, entries) for heading, entries in groups if entries],
        total=len(items), updated=f"{datetime.now():%B %-d, %Y}",
    )
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(html, encoding="utf-8")


def main():
    try:
        items = load_items()
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        sys.exit(f"STOPPED: {exc}")
    counts = ", ".join(f"{sum(i['group'] == key for i in items)} {key}" for key in GROUPS)
    print(f"reading_room.json is fine: {len(items)} items ({counts})")
    if "--check" not in sys.argv:
        build(items)
        print(f"Page written to {OUTPUT_FILE.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()
