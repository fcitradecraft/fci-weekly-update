"""
Draft a LinkedIn post and a website post from the latest issue, and leave them in Gmail Drafts.
Weeks alternate between the news and Rio's own articles and appearances. The instructions
Claude follows are in prompts/weekly_posts.md.
"""

import base64
import json
import sys
from datetime import date
from email.message import EmailMessage

import anthropic

from newsletter import ISSUES_DIR, NewsletterError, ask, gmail, gmail_session, load_articles


def build_request(today, articles):
    """Return (kind, request): this week's news one week, one of Rio's own pieces the next."""
    week = today.toordinal() // 7
    articles = sorted(articles, key=lambda a: a["date"] or "", reverse=True)[:15]  # the newest 15, in turn
    if week % 2 and articles:
        item = articles[-(week // 2) % len(articles)]
        lines = ["Write about this piece of Rio's own work:",
                 f"[{item['type']}] {item['title']} | {item['publication']} | {item['date'] or 'undated'}", item["url"]]
        if item.get("quote"):
            lines.append(f"Rio is quoted in it: \"{item['quote']}\"")
        return "Rio's work", "\n".join(lines)
    issue = json.loads(max(ISSUES_DIR.glob("*/index.json")).read_text(encoding="utf-8"))
    lines = ["Pick the one story these readers would retell to a coworker, and write about it:"]
    lines += [f"- {s['date']} | {s['source']} | {s['full_title']}\n  {s['link']}" for s in issue["stories"]]
    return "news", "\n".join(lines)


def write_posts(today):
    kind, request = build_request(today, load_articles())
    messages = [{"role": "user", "content": f"Today: {today:%B %d, %Y}\n\n{request}"}]
    try:
        reply, _ = ask(anthropic.Anthropic(), messages, prompts=("weekly_posts.md",))
    except anthropic.APIError as exc:
        raise NewsletterError(f"The Claude API returned an error: {exc}")
    text = "".join(block.text for block in reply.content if block.type == "text")
    if "=== DRAFT ===" not in text:
        raise NewsletterError("Claude did not return a finished draft. Run this again.")
    return kind, text.split("=== DRAFT ===", 1)[1].strip()


def main():
    today = date.today()
    kind, text = write_posts(today)
    email = EmailMessage()
    email["Subject"] = f"Posts for this week ({kind}), {today:%B %d}"
    email.set_content(text)
    gmail(gmail_session().post, json={"message": {"raw": base64.urlsafe_b64encode(email.as_bytes()).decode()}})
    print(f"Done. This week's posts ({kind}) are in Gmail Drafts.")


if __name__ == "__main__":
    try:
        main()
    except NewsletterError as exc:
        sys.exit(f"STOPPED: {exc}")
