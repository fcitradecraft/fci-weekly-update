"""
Draft the monthly Fincrime Newscast newsletter and leave it, unsent, in Gmail Drafts.

Steps:
1) Stop if Gmail already holds a draft for that month
2) Load last month's published issues (issues/<date>/index.json)
3) Claude picks two stories, opens the original sources and writes the newsletter
4) Every quote and figure is looked up again in its source; one round of corrections
5) Save the Gmail draft, with a warning line at the top if anything is still unconfirmed

The instructions Claude follows are in prompts/. Settings come from environment
variables (GitHub secrets). This repository and its logs are public, so nothing
private is printed. This script contains no code that can send email.
"""

import base64
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import List, Optional

import anthropic
import requests
from bs4 import BeautifulSoup
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel
from pypdf import PdfReader

from collector import BASE_DIR, HEADERS, TEMPLATES_DIR, is_safe_link

NEWS_PAGE = "https://fcitradecraft.com/fincrime-news"
ARTICLES_HEADING = "Articles by Rio Miner"
ISSUES_DIR = BASE_DIR / "issues"
PROMPTS_DIR = BASE_DIR / "prompts"
GMAIL_DRAFTS = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
SECRETS = ("ANTHROPIC_API_KEY", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
           "GMAIL_REFRESH_TOKEN", "POSTAL_ADDRESS", "REPLY_TO")

MODEL = "claude-opus-5-5"
MAX_TOKENS = 64000
MAX_RESUMES = 6  # times a long research turn may be continued
TOOLS = [
    {"type": "web_search_20260318", "name": "web_search", "max_uses": 8},
    # "direct": Claude reads the document itself rather than a filtered extract,
    # so the quotes it returns are the document's own words.
    {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 14,
     "max_content_tokens": 60000, "allowed_callers": ["direct"]},
]
# If a safety filter declines a request (crime topics can trigger one by mistake),
# the API retries it on another Claude model.
FALLBACK = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


class NewsletterError(Exception):
    """A problem that stops the run, worded for the person running it."""


# ---- What Claude returns -------------------------------------------------

class Fact(BaseModel):
    claim: str
    quote: str
    source_url: str


class Story(BaseModel):
    headline: str
    paragraphs: List[str]
    primary_url: str
    link_label: str
    issue_story_number: Optional[int]  # null = not one of the published stories
    event_date: str
    published_date: str
    facts: List[Fact]


class ReadingRoom(BaseModel):
    article_number: int
    sentence: str  # contains {article}


class Newsletter(BaseModel):
    subject_headline: str
    lead: Story
    huddle_question: str
    second: Optional[Story]
    reading_room: Optional[ReadingRoom]
    closing: str


# ---- Last month's stories and Rio's articles ------------------------------

def load_month(month):
    """Stories that first appeared in that month's issues (month is "2026-12")."""
    stories, earlier = {}, set()
    for file in sorted(ISSUES_DIR.glob("*/index.json")):
        for story in json.loads(file.read_text(encoding="utf-8"))["stories"]:
            if file.parent.name < month:
                earlier.add(story["link"])
            elif file.parent.name.startswith(month) and story["link"] not in earlier:
                stories.setdefault(story["link"], story)
    if not stories:
        raise NewsletterError(f"No published issues were found for {month}.")
    return list(stories.values())


def load_articles():
    """Rio's articles listed on the website; empty if the page can't be read."""
    try:
        response = requests.get(NEWS_PAGE, headers=HEADERS, timeout=40)
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"  Article list not available ({type(exc).__name__}); no reading room this month.")
        return []
    soup = BeautifulSoup(response.content, "lxml")
    articles = []
    heading = soup.find(lambda tag: tag.name == "h2" and ARTICLES_HEADING in tag.get_text())
    for element in heading.find_all_next(["a", "h2", "h3"]) if heading else []:
        if element.name != "a":
            break  # the next heading ends the article list
        title, url = element.get_text(" ", strip=True), element.get("href", "")
        if title and is_safe_link(url):
            articles.append({"title": title.removesuffix(" - FraudBeat"), "url": url})
    return articles


# ---- Research and writing ------------------------------------------------

def ask(client, messages, container=None, output_format=None):
    """
    Send the conversation and return (final message, container id). Long research turns
    pause; the paused reply is added to messages and the request sent again.
    """
    system = "\n".join(
        (PROMPTS_DIR / name).read_text(encoding="utf-8") for name in ("newsletter_instructions.md", "voice.md")
    )
    for _ in range(MAX_RESUMES):
        options = dict(FALLBACK)
        if container:
            options["container"] = container
        if output_format:
            options["output_format"] = output_format
        with client.beta.messages.stream(
            model=MODEL, max_tokens=MAX_TOKENS, system=system, tools=TOOLS, messages=messages,
            output_config={"effort": "high"}, cache_control={"type": "ephemeral"}, **options,
        ) as stream:
            for event in stream:
                if event.type == "content_block_stop" and event.content_block.type == "server_tool_use":
                    request = event.content_block.input or {}
                    detail = request.get("url") or request.get("query")
                    if detail:
                        print(f"  {event.content_block.name.replace('_', ' ')}: {detail}")
            reply = stream.get_final_message()

        messages.append({"role": "assistant", "content": reply.content})
        if reply.container:
            container = reply.container.id
        if reply.stop_reason == "pause_turn":
            continue
        if reply.stop_reason == "refusal":
            raise NewsletterError("Claude declined to write about these stories. No newsletter was made.")
        if reply.stop_reason == "max_tokens":
            raise NewsletterError("The research ran too long and was cut off. Run this again.")
        return reply, container
    raise NewsletterError("The research did not finish. Run this again.")


def research_request(stories, articles, month_name):
    """The first message: today's date, last month's stories and Rio's articles."""
    lines = ["STEP 1: RESEARCH", f"Today: {datetime.now():%B %d, %Y}", f"Newsletter month: {month_name}", "",
             "PUBLISHED STORIES"]
    for number, story in enumerate(stories, 1):
        lines.append(f"{number}. [{story['category']}] {story['date']} | {story['source']} | "
                     f"{story['full_title']}\n   {story['link']}")
    lines += ["", "ARTICLES BY RIO"]
    lines += [f"{n}. {a['title']}\n   {a['url']}" for n, a in enumerate(articles, 1)] or ["none"]
    return "\n".join(lines)


def write_newsletter(stories, articles, month_name):
    """Research, write and check, with one correction round. Returns (newsletter, problems)."""
    client, cache = anthropic.Anthropic(), {}
    messages = [{"role": "user", "content": research_request(stories, articles, month_name)}]
    try:
        _, container = ask(client, messages)
        request = "STEP 2: WRITE"
        for attempt in range(2):
            messages.append({"role": "user", "content": request})
            reply, container = ask(client, messages, container, Newsletter)
            newsletter = reply.parsed_output
            problems = find_problems(newsletter, check_facts(newsletter, messages, cache), articles, stories)
            print(f"  Check {attempt + 1}: {len(problems)} problem(s)")
            if not problems:
                break
            request = "STEP 3: CORRECT\n- " + "\n- ".join(problems)
    except anthropic.APIStatusError as exc:
        raise NewsletterError(f"The Claude API returned an error ({exc.status_code}): {exc.message}")
    except anthropic.APIConnectionError:
        raise NewsletterError("The Claude API could not be reached.")
    if newsletter.second is None:
        problems.append("Only one story could be verified.")
    return newsletter, problems


# ---- Checking the quotes -------------------------------------------------

PAGE_BREAK = "\f"
MIN_QUOTE_PART = 12  # letters that must match on each side of a page break


def plain(text):
    """Letters and digits only, so spacing, hyphenation and quote marks do not matter."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def quote_in(quote, text):
    """
    True when the quote is in the text. In a PDF a sentence can run over a page break,
    with footnotes and headers in between, so the two halves may sit on facing pages.
    """
    wanted = plain(quote)
    if not wanted:
        return False
    pages = [plain(page) for page in text.split(PAGE_BREAK)]
    if wanted in "".join(pages):
        return True
    for first, second in zip(pages, pages[1:]):
        for cut in range(MIN_QUOTE_PART, len(wanted) - MIN_QUOTE_PART + 1):
            if wanted[:cut] in first and wanted[cut:] in second:
                return True
    return False


def fetched_texts(messages):
    """Text of every page Claude opened, by URL, as returned by the web fetch tool."""
    texts = {}
    for message in messages:
        if message["role"] != "assistant":
            continue
        for block in message["content"]:
            if block.type != "web_fetch_tool_result" or block.content.type != "web_fetch_result":
                continue
            source = block.content.content.source
            if source.type == "text":
                texts[block.content.url] = source.data
    return texts


def download_text(url):
    """Open a source directly and return its text, or None if it refuses this script."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=40)
        response.raise_for_status()
        if response.content[:5] == b"%PDF-":
            return PAGE_BREAK.join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
        return BeautifulSoup(response.content, "lxml").get_text(" ")
    except Exception as exc:  # damaged PDFs raise many error types; treat all as "could not open"
        print(f"  Could not open {url} directly ({type(exc).__name__})")
        return None


def check_facts(newsletter, messages, cache):
    """Look up every quote in its source. Returns {story headline: [checked facts]}."""
    opened = fetched_texts(messages)

    def found_at(quote, url):
        if url not in cache:
            cache[url] = download_text(url)
        return any(quote_in(quote, text) for text in (cache[url], opened.get(url)) if text)

    checked = {}
    for story in filter(None, (newsletter.lead, newsletter.second)):
        rows = []
        for fact in story.facts:
            url = fact.source_url
            result = "Found in source"
            if not found_at(fact.quote, url):
                # Right words, wrong document: credit the story's source that has them.
                others = dict.fromkeys([story.primary_url, *(f.source_url for f in story.facts)])
                actual = next((u for u in others if u != url and found_at(fact.quote, u)), None)
                if actual:
                    fact.source_url = actual
                elif cache[url] or opened.get(url):
                    result = "NOT FOUND in source"
                else:
                    result = "Could not open source"
            rows.append({**fact.model_dump(), "result": result})
        checked[story.headline] = rows
    return checked


def unsupported_numbers(story):
    """Figures in the story text that appear in none of its quotes."""
    def numbers(text):
        return {n.rstrip(".,").replace(",", "") for n in re.findall(r"\d[\d,.]*", text)}
    evidence = " ".join(f.quote for f in story.facts) + f" {story.event_date} {story.published_date}"
    known = numbers(evidence) | {str(int(n)) for n in re.findall(r"\b\d{1,2}\b", evidence)}
    return sorted(numbers(" ".join([story.headline, *story.paragraphs])) - known)


def find_problems(newsletter, checked, articles, stories):
    """Everything that could not be confirmed, as plain sentences."""
    problems = []
    for story in filter(None, (newsletter.lead, newsletter.second)):
        for row in checked[story.headline]:
            if row["result"] != "Found in source":
                problems.append(f"{row['result']}: “{row['quote']}” ({row['source_url']})")
        if not story.facts:
            problems.append(f"No supporting quotes were given for “{story.headline}”.")
        for number in unsupported_numbers(story):
            problems.append(f"The figure {number} in “{story.headline}” is not in any supporting quote.")
        if not is_safe_link(story.primary_url):
            problems.append(f"The source link for “{story.headline}” is not a direct web link.")
        elif story.primary_url not in {f.source_url for f in story.facts}:
            problems.append(f"No quote for “{story.headline}” comes from the document it links to.")
        number = story.issue_story_number
        if number is not None and not 1 <= number <= len(stories):
            problems.append(f"“{story.headline}” points to a story number that is not in the list.")
    room = newsletter.reading_room
    if room and not 1 <= room.article_number <= len(articles):
        problems.append("The reading room pick is not one of the listed articles.")
    return problems


# ---- The Gmail draft -----------------------------------------------------

def month_marker(month):
    """One searchable word, hidden in the email, that identifies the month's newsletter."""
    return "fincrimenewscast" + month.replace("-", "")


def gmail_session():
    return AuthorizedSession(Credentials(
        token=None, refresh_token=os.environ["GMAIL_REFRESH_TOKEN"],
        client_id=os.environ["GOOGLE_CLIENT_ID"], client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
    ))


def gmail(call, **options):
    """Make one Gmail request and return its data, with errors worded for Rio."""
    try:
        response = call(GMAIL_DRAFTS, timeout=40, **options)
    except GoogleAuthError:
        raise NewsletterError("Google did not accept the Gmail sign-in. Run get_token.py again and update "
                              "GMAIL_REFRESH_TOKEN; check GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET too.")
    except requests.RequestException as exc:
        raise NewsletterError(f"Gmail could not be reached ({type(exc).__name__}).")
    if not response.ok:
        raise NewsletterError(f"Gmail returned an error ({response.status_code}). Is the Gmail API enabled?")
    return response.json()


def render_email(newsletter, problems, articles, month, month_name):
    """Return (subject, email HTML)."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True,
        finalize=lambda value: value.replace("'", "’") if type(value) is str else value,
    )
    article, room = None, newsletter.reading_room
    if room and 1 <= room.article_number <= len(articles):
        before, marker, after = room.sentence.partition("{article}")
        article = {**articles[room.article_number - 1], "before": before if marker else before + " ", "after": after}
    subject = " ".join(f"Fincrime Newscast | {newsletter.subject_headline}".split())
    html = env.get_template("newsletter_email.html").render(
        subject=subject, issue_date=month_name, lead=newsletter.lead, second=newsletter.second,
        huddle_question=newsletter.huddle_question, article=article, closing=newsletter.closing,
        warning=" ".join(problems), marker=month_marker(month),
        reply_to=os.environ["REPLY_TO"], postal_address=os.environ["POSTAL_ADDRESS"],
    )
    return subject, html


def draft_body(subject, html):
    """The Gmail API request for an unsent draft. To, Cc and Bcc are left for Rio."""
    email = EmailMessage()
    email["Subject"] = subject
    email["Reply-To"] = os.environ["REPLY_TO"]
    email.set_content(html, subtype="html")
    return {"message": {"raw": base64.urlsafe_b64encode(email.as_bytes()).decode()}}


def main():
    missing = [name for name in SECRETS if not os.environ.get(name)]
    if missing:
        raise NewsletterError(f"These GitHub secrets are missing: {', '.join(missing)}")
    last_month = datetime.now().replace(day=1) - timedelta(days=1)
    month, month_name = f"{last_month:%Y-%m}", f"{last_month:%B %Y}"

    print(f"Step 1/4: Looking for an existing {month_name} draft...")
    session = gmail_session()
    if gmail(session.get, params={"q": month_marker(month)}).get("drafts"):
        print("  There is already one, so nothing was changed. Delete it in Gmail to get a new one.")
        return

    print("Step 2/4: Loading last month's stories...")
    stories = load_month(month)
    articles = load_articles()
    print(f"  {len(stories)} stories, {len(articles)} articles")

    print("Step 3/4: Researching, writing and checking (this takes several minutes)...")
    newsletter, problems = write_newsletter(stories, articles, month_name)

    print("Step 4/4: Saving the Gmail draft...")
    gmail(session.post, json=draft_body(*render_email(newsletter, problems, articles, month, month_name)))
    print("Done. The draft is in Gmail" + (", with a warning line at the top." if problems else "."))


if __name__ == "__main__":
    try:
        main()
    except NewsletterError as exc:
        sys.exit(f"STOPPED: {exc}")
