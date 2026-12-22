"""
Beginner-friendly collector script.

Goal:
1) Read source definitions from sources.json
2) Pull recent article links from each source
3) Group items by category
4) Render clean HTML using templates/weekly_update.html
5) Save the final page to output/index.html
"""

import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs, unquote, quote as url_quote

import feedparser
import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser
from jinja2 import Environment, FileSystemLoader

# Base project folder (the folder where this collector.py file lives)
BASE_DIR = Path(__file__).resolve().parent

# Key file/folder paths used by this script
SOURCES_FILE = BASE_DIR / "sources.json"
TEMPLATES_DIR = BASE_DIR / "templates"
OUTPUT_FILE = BASE_DIR / "output" / "index.html"
PAGE_TITLE = "newshound"
PAGE_INTRO = (
    "A weekly curated update of AML, anti-fraud, anti-financial crime, "
    "sanctions, and compliance developments relevant to practitioners."
)
REGION_ORDER = ["US - News", "US - Regulatory", "International"]
REQUEST_TIMEOUT = 20
DEFAULT_ITEMS_PER_SOURCE = 2
MAX_ITEMS_PER_REGION = {"US - News": 16, "US - Regulatory": 16, "International": 16}
MAX_TOTAL_ITEMS = sum(MAX_ITEMS_PER_REGION.values())
MAX_ITEMS_PER_DOMAIN = 3
# Official agency domains publish many distinct items through several feeds
# (e.g. fincen.gov news + advisories + enforcement), so they get a higher cap.
MAX_ITEMS_PER_OFFICIAL_DOMAIN = 8
WINDOW_DAYS = 45  # rolling freshness window for a weekly briefing
UNKNOWN_DATE = "Date unavailable"
# Sources whose page could not be loaded in this run (reported at the end).
FAILED_SOURCES = []
# From sources.json "outlets": news sites ranked right after official releases, and
# sites whose stories are dropped (clickbait, ad farms). Filled by load_sources().
TRUSTED_OUTLETS = []
BLOCKED_OUTLETS = []
# How much a trusted outlet's copy is preferred when several outlets cover one event.
TRUSTED_PRIORITY_BONUS = 6
BING_NEWS_RSS = "https://www.bing.com/news/search?q={query}&format=RSS"
FEDERAL_REGISTER_API = "https://www.federalregister.gov/api/v1/documents.json"
# Hosts that only redirect to the real article. Links through these broke inside
# the GoDaddy embedded widget (ERR_BLOCKED_BY_RESPONSE), so items whose link
# still points at one of them after unwrapping are dropped.
REDIRECTOR_HOSTS = (
    "news.google.com",
    "bing.com",
    "feedproxy.google.com",
    "feeds.feedburner.com",
    "t.co",
    "lnkd.in",
    "l.facebook.com",
)
# Secondary legal/compliance commentary: kept, but ranked below primary sources.
COMMENTARY_DOMAINS = (
    "jdsupra.com",
    "complianceweek.com",
    "natlawreview.com",
    "lexology.com",
    "mondaq.com",
)
# News aggregators re-host other outlets' stories (and pick up lifestyle/history
# pieces). Kept, but ranked with commentary below primary and original reporting.
AGGREGATOR_DOMAINS = (
    "msn.com",
    "yahoo.com",
)
# A news_query source with no keyword filter of its own uses this keyword_set, so
# broad Bing results must mention a financial-crime term. Set
# "keyword_filter": false on a source (e.g. ICIJ) to keep everything it returns.
DEFAULT_NEWS_KEYWORD_SET = "financial_crime"
# Most items one source may place in a section, so a single busy feed
# (NCA, OFAC, EBA) cannot fill a section on its own.
MAX_ITEMS_PER_SOURCE_PER_SECTION = 3
# The section follows the article's publisher where that is a US agency: an
# agency's own release is "US - Regulatory" (prosecutors: "US - News") whichever
# query found it.
US_REGULATORY_HOSTS = (
    "fincen.gov",
    "treasury.gov",
    "occ.gov",
    "occ.treas.gov",
    "federalreserve.gov",
    "federalregister.gov",
    "fdic.gov",
    "ncua.gov",
    "consumerfinance.gov",
    "sec.gov",
    "dfs.ny.gov",
)
US_PROSECUTOR_HOSTS = ("justice.gov", "irs.gov")
# Generic top-level domains; any other suffix (.com.au, .co.uk, .na) is a
# country domain, so the outlet is foreign.
GENERIC_TLDS = {"com", "org", "net", "gov", "edu", "us", "mil", "info", "io", "news", "tv", "co"}
# Place names, demonyms and currencies that mark a story as foreign. A US-section
# news item that mentions one of these and none of US_MARKERS moves to International.
FOREIGN_MARKERS = (
    "Afghanistan", "Albania", "Albanian", "Algeria", "Angola", "Argentina", "Armenia",
    "Australia", "Australian", "Austria", "Azerbaijan", "Bahamas", "Bangladesh", "Belgium",
    "Brazil", "Brazilian", "Britain", "British", "Bulgaria", "Cambodia", "Cameroon", "Canada",
    "Canadian", "Chile", "China", "Chinese", "Colombia", "Colombian", "Côte d’Ivoire", "Croatia",
    "Cuba", "Curaçao", "Cyprus", "Czech", "Denmark", "Danish", "Dubai", "Ecuador", "Egypt",
    "Estonia", "Ethiopia", "EU", "Europe", "European", "Europol", "FATF", "Finland", "France",
    "French", "Germany", "German", "Ghana", "Greece", "Guatemala", "Haiti", "Hong Kong",
    "Hungary", "India", "Indian", "Indonesia", "INTERPOL", "Interpol", "Iran", "Iraq",
    "Ireland", "Irish", "Israel", "Italy", "Italian", "Japan", "Kazakhstan", "Kenya", "Korea",
    "Kuwait", "Latvia", "Lebanon", "Libya", "Lithuania", "Luxembourg", "Malaysia", "Malta",
    "Mexico", "Mexican", "Moldova", "Morocco", "Myanmar", "Namibia", "Netherlands", "Dutch",
    "New Zealand", "Nigeria", "Nigerian", "Norway", "Pakistan", "Panama", "Peru",
    "Philippines", "Poland", "Polish", "Portugal", "Qatar", "Romania", "Russia", "Russian",
    "Saudi", "Serbia", "Serbian", "Singapore", "Slovakia", "Slovenia", "South Africa", "Spain",
    "Spanish", "Sri Lanka", "Sweden", "Swedish", "Swiss", "Switzerland", "Taiwan", "Tanzania",
    "Thailand", "Uganda", "Ukraine", "Ukrainian", "UAE", "UK", "U.K.", "United Kingdom",
    "England", "Scotland", "London", "Uruguay", "Venezuela", "Vietnam", "Yemen", "Zambia",
    "Zimbabwe", "Delhi", "Mumbai", "Beijing", "Shanghai", "Paris", "Berlin", "Brussels",
    "Toronto", "Sydney", "Melbourne", "Lagos", "Nairobi", "Johannesburg", "Cape Town",
    "Western Cape", "Karachi", "Manila", "Jakarta", "Seoul", "Tokyo", "Moscow", "Kyiv",
    "Ontario", "Quebec", "British Columbia", "Alberta", "Croydon",
    "Iranian", "Pakistani", "Afghan", "Emirati", "Kuwaiti", "Bahamian", "Kenyan", "Ghanaian",
    "Venezuelan", "Peruvian", "Argentine", "Turkish", "Israeli", "Iraqi", "Syrian", "Lebanese",
    "Vietnamese", "Japanese", "Korean", "Filipino", "Indonesian", "Malaysian", "Singaporean",
    "Thai", "Caribbean", "Latin America", "Africa", "African", "Africans", "Asia", "Asian",
    "Middle East", "Gulf", "Balkans",
    "₹", "Rs", "S$", "HK$", "A$", "C$", "£", "€", "crore",
)
US_STATES = (
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut",
    "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa",
    "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan",
    "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
    "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio",
    "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota",
    "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia",
    "Wisconsin", "Wyoming",
)
US_MARKERS = US_STATES + (
    "U.S.", "US", "USA", "United States", "American", "Americans", "Treasury", "FinCEN",
    "OFAC", "DOJ", "FBI", "SEC", "IRS", "Justice Department", "Department of Justice",
    "federal", "Federal", "Congress", "Senate", "Mass.", "Pa.", "Ga.",
    "NJ", "N.J.", "N.Y.", "NYC", "Calif.", "Fla.", "Ill.", "Mich.", "Tenn.", "Ariz.", "Colo.",
    "Conn.", "Md.", "Va.", "Minn.", "Wis.", "Okla.", "Ky.", "La.", "Ala.", "Nev.", "Ore.",
    "N.C.", "S.C.", "D.C.",
)
# Charges that exist only in US federal law: they mark a story as a US case even
# when the only place it names is foreign (a Minnesota fraud that paid for a Kenya resort).
US_LEGAL_MARKERS = (
    "wire fraud", "mail fraud", "Medicare", "Medicaid", "RICO", "U.S. Attorney",
)
# "a Vietnamese national", "Nigerian citizen": describes a person, not where the case is.
_NATIONALITY_OF_PERSON = re.compile(
    r"\b[A-Z][a-z]+(?:[- ]born\b| (?:national|citizen|immigrant)s?\b)"
)
# Names too common to tie two stories to the same event (agencies, institutions,
# acronyms), on top of every place name above.
EVENT_STOP_WORDS = {
    "Treasury", "FinCEN", "OFAC", "SEC", "FDIC", "OCC", "NCUA", "CFPB", "IRS", "FBI", "DOJ",
    "FATF", "AUSTRAC", "FINTRAC", "FCA", "NCA", "EBA", "AMLA", "OFSI", "Europol", "INTERPOL",
    "BSA", "AML", "CFT", "SAR", "SARs", "KYC", "CEO", "LLC", "Inc", "Ltd", "PTI", "AP",
    "Reuters", "USD", "ICAC", "ED", "CBI", "DPP", "NPRM", "Fed", "OCCRP", "ICIJ",
    "GENIUS", "Ponzi", "ATM", "ATMs", "COVID", "Christian", "Fmr", "Gov", "Washington", "WASHINGTON",
    "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "Jun", "Jul", "Aug", "Sep", "Oct",
}
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    )
}
INVALID_LINK_PATTERNS = (
    "/tag/",
    "/tags/",
    "/category/",
    "/categories/",
    "/topic/",
    "/topics/",
    "/author/",
    "/authors/",
    "/sections/",
    "/convert/",
    "/about",
    "/contact",
    "/careers",
    "/privacy",
    "/terms",
    "/search",
    "/subscribe",
    "/newsletter",
    "/login",
    "/signin",
    "/register",
    "/account",
    # OFAC reference/service pages (not individual enforcement actions)
    "/sanctions-programs-and-country-information/",
    "/sanctions-list-service",
    "/consolidated-sanctions-list",
    "/other-ofac-sanctions-lists",
    "/ofac-sanctions-list",
    "/sdn",
    "/faqs/",
)
# Pages a search result can point at that are not one article (digests, topic pages,
# price converters). Narrower than INVALID_LINK_PATTERNS, which would also catch
# article addresses such as /about-the-raid.
FEED_NON_ARTICLE_PATTERNS = (
    "/newsletter", "/newsletters/", "/tag/", "/tags/", "/topic/", "/topics/",
    "/category/", "/sections/", "/author/", "/authors/", "/convert/",
)
US_HOST_PATTERNS = (
    "fincen.gov",
    "treasury.gov",
    "justice.gov",
    "occ.treas.gov",
    "federalreserve.gov",
    "sec.gov",
    "irs.gov",
)
GENERIC_TITLES = {
    "press releases",
    "news releases",
    "publications",
    "press release",
    "view press release",
    "see all updates",
    "see all",
    "skip to main content",
    "news & media",
    "speaking engagements",
    "read 2025 press release",
    # Navigation / listing page titles observed in practice
    "sanctions list updates",
    "consolidated sanctions list (non-sdn lists)",
    "consolidated sanctions list",
    "sanctions list service",
    "other ofac sanctions lists",
    "search ofac's sanctions lists",
    "search ofac sanctions lists",
    "research publications & data analysis",
    "publications & data analysis",
    "recent actions",
    "latest news",
    "news and events",
    "news & events",
    "enforcement actions",
    "recent enforcement actions",
    "show all updates",
    "news & press rss feed",
    "news & press feed",
    "news articles",
    "recent reporting form updates",
    "federal reserve balance sheet developments",
    "federal reserve supervision and regulation report",
    "information on administrative sanctions",
    "remuneration and diversity analysis",
    # Federal Reserve navigation links and off-topic releases
    "speeches & testimony",
    "speeches and testimony",
    "frauds and scams",
    "photo galleries",
    "what is money laundering?",
    "videos",
    # Federal Reserve statistical / data releases (off-topic for AML monitoring)
    "structure and share data for u.s. offices of foreign banks",
    "structure and share data for the u.s. offices of foreign banks",
    "charge-off and delinquency rates on loans and leases at commercial banks",
    "financial accounts of the united states",
    "consumer credit",
    "assets and liabilities of commercial banks in the u.s.",
}
OFFICIAL_DOMAINS = (
    "fincen.gov",
    "treasury.gov",
    "justice.gov",
    "occ.treas.gov",
    "occ.gov",
    "federalreserve.gov",
    "federalregister.gov",
    "fdic.gov",
    "ncua.gov",
    "consumerfinance.gov",
    "sec.gov",
    "irs.gov",
    "fca.org.uk",
    "gov.uk",
    "eba.europa.eu",
    "amla.europa.eu",
    "finance.ec.europa.eu",
    "europol.europa.eu",
    "fatf-gafi.org",
    "interpol.int",
    "nationalcrimeagency.gov.uk",
    "austrac.gov.au",
)
PAYWALL_DOMAINS = (
    "news.bloomberglaw.com",
    "www.law.com",
    "www.americanbanker.com",
    "www.afr.com",
    "www.theaustralian.com.au",
    "www.ft.com",
    "www.wsj.com",
    "www.economist.com",
)
MONTH_NAME_PATTERN = (
    r"(?:Jan|January|Feb|February|Mar|March|Apr|April|May|Jun|June|Jul|July|Aug|August|"
    r"Sep|Sept|September|Oct|October|Nov|November|Dec|December)"
)
_DATE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
    "%B %d, %Y",
    "%b %d, %Y",
    "%B %d %Y",
    "%b %d %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%d-%m-%Y",
)
_DATE_IN_TEXT = re.compile(
    r"((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?"
    r"|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\.?\s+\d{1,2},?\s+20\d{2}"
    r"|20\d{2}[-/](?:0[1-9]|1[0-2])[-/](?:0[1-9]|[12]\d|3[01]))",
    re.IGNORECASE,
)
_US_NUMERIC_DATE = re.compile(r"\b(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/20\d{2}\b")
_ARTICLE_DATE_META = (
    "article:published_time",
    "article:modified_time",
    "og:article:published_time",
    "og:updated_time",
    "publish-date",
    "pubdate",
    "DC.date.created",
    "dcterms.created",
)


def load_sources():
    """
    Read sources.json and return the "sources" list.
    A source may name a shared keyword list with "keyword_set"; it is resolved
    here into the source's "keywords" so the rest of the script sees one field.
    """
    with SOURCES_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    sources = data.get("sources", [])
    if not sources:
        raise ValueError("No sources found in sources.json")

    outlets = data.get("outlets", {})
    TRUSTED_OUTLETS[:] = [d.lower() for d in outlets.get("trusted", [])]
    BLOCKED_OUTLETS[:] = [d.lower() for d in outlets.get("blocked", [])]

    keyword_sets = data.get("keyword_sets", {})
    for source in sources:
        set_name = source.get("keyword_set")
        if (
            not set_name
            and source.get("type") == "news_query"
            and not source.get("keywords")
            and source.get("keyword_filter", True)
        ):
            set_name = DEFAULT_NEWS_KEYWORD_SET
        if set_name:
            if set_name not in keyword_sets:
                raise ValueError(f"Unknown keyword_set '{set_name}' on source {source.get('name')}")
            source["keywords"] = keyword_sets[set_name] + source.get("keywords", [])
    return sources


def matches_keywords(source, *texts):
    """
    Return True when the source has no keyword filter, or when any keyword
    appears (whole-word, case-insensitive) in the given title/summary text.
    Also applies the optional "exclude_title_patterns" regex list.
    """
    combined = " ".join(t or "" for t in texts)
    for pattern in source.get("exclude_title_patterns", []):
        if re.search(pattern, texts[0] or "", re.IGNORECASE):
            return False

    keywords = source.get("keywords")
    if not keywords:
        return True
    if source.get("title_keywords"):
        # The headline itself must name the crime (trusted-outlet searches, which
        # otherwise return any story that mentions fraud in passing).
        combined = texts[0] or ""
    return any(
        re.search(rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])", combined, re.IGNORECASE)
        for word in keywords
    )


def is_safe_link(link):
    """
    Links must be absolute http(s) URLs that go straight to the publisher —
    redirect/wrapper hosts broke click-through inside the embedded widget.
    """
    parsed = urlparse(link or "")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    host = parsed.netloc.lower()
    return not any(host == h or host.endswith("." + h) for h in REDIRECTOR_HOSTS)


def get_source_region(source):
    """
    Return the output section for a source: one of
    "US - News", "US - Regulatory", or "International".
    Reads output_section from the source definition first;
    falls back to URL-pattern detection for sources that lack it.
    """
    explicit_section = source.get("output_section")
    if explicit_section:
        return explicit_section

    hostname = urlparse(source.get("url", "")).netloc.lower()
    if any(pattern in hostname for pattern in US_HOST_PATTERNS):
        return "US - News"
    return "International"


def host_matches(hostname, domain):
    """True when hostname is domain or one of its subdomains."""
    return hostname == domain or hostname.endswith("." + domain)


def mentions_any(text, terms):
    """True when text contains any term as a whole word (case-sensitive)."""
    return any(
        re.search(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z])", text) for term in terms
    )


def foreign_url_section(link):
    """True when a site section in the URL is a foreign place (asiaone.com/singapore/...)."""
    folders = urlparse(link).path.lower().strip("/").split("/")[:-1]
    places = {place.lower().replace(" ", "-") for place in FOREIGN_MARKERS if len(place) > 2}
    return any(folder in places for folder in folders)


def foreign_outlet_name(hostname):
    """True when the outlet's site name contains a foreign place (manilastandard.net)."""
    labels = hostname.split(".")
    site = labels[-2] if len(labels) >= 2 else hostname
    places = {place.lower().replace(" ", "") for place in FOREIGN_MARKERS if len(place) >= 4}
    return any(place in site for place in places)


def route_section(source, title, summary, hostname, link=""):
    """
    Pick the output section for one item. The source's section is the default,
    but where the article was published can override it:
    - a US regulator's own release goes to "US - Regulatory", a prosecutor's
      (DOJ, IRS-CI) to "US - News", whichever search found it;
    - a news story in a US section moves to "International" when the outlet has
      a foreign country domain, or the outlet's name, the story or its URL folder
      names a foreign place and nothing marks it as a US case.
    """
    section = get_source_region(source)
    if any(host_matches(hostname, h) for h in US_REGULATORY_HOSTS):
        return "US - Regulatory"
    if any(host_matches(hostname, h) for h in US_PROSECUTOR_HOSTS):
        return "US - News"
    if section == "International" or any(d in hostname for d in OFFICIAL_DOMAINS):
        return section

    labels = hostname.split(".")
    if len(labels) >= 2 and labels[-1] not in GENERIC_TLDS:
        return "International"
    text = _NATIONALITY_OF_PERSON.sub(" ", f"{title} {summary[:400]}")
    # Brazil, Mexico, Nigeria and Australia have "federal police" too.
    text = re.sub(r"\b[Ff]ederal [Pp]olice\b", " ", text)
    is_foreign = (
        foreign_outlet_name(hostname)
        or foreign_url_section(link)
        or mentions_any(text, FOREIGN_MARKERS)
    )
    if is_foreign and not mentions_any(text, US_MARKERS + US_LEGAL_MARKERS):
        return "International"
    return section


def get_issue_date():
    """
    Return both machine-readable and display-friendly versions of today's date.
    """
    now = datetime.now()
    return {
        "iso": now.strftime("%Y-%m-%d"),
        "display": now.strftime("%B %d, %Y"),
        "generated_at": now.strftime("%B %d, %Y at %I:%M %p"),
    }


def clean_text(value):
    """
    Collapse whitespace so scraped text stays readable in the report.
    """
    return re.sub(r"\s+", " ", value or "").strip()


def shorten_text(value, limit):
    """
    Keep titles and summaries compact for the exported HTML widget.
    """
    cleaned = clean_text(value)
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[: limit - 1].rstrip()}…"


def safe_request(session, url, retries=0):
    """
    Fetch a URL and return a response object or None if the request fails.
    `retries` extra attempts are made before giving up (used for source pages).
    """
    for attempt in range(retries + 1):
        try:
            response = session.get(url, timeout=REQUEST_TIMEOUT, headers=HEADERS)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            if attempt < retries:
                time.sleep(3)
                continue
            print(f"  Warning: could not fetch {url} ({exc})")
            return None


def discover_feed_url(base_url, soup):
    """
    Look for an RSS/Atom feed advertised in the HTML page.
    """
    for link in soup.select("link[rel='alternate'][type]"):
        feed_type = (link.get("type") or "").lower()
        if "rss" in feed_type or "atom" in feed_type or "xml" in feed_type:
            href = link.get("href")
            if href:
                return urljoin(base_url, href)
    return None


def extract_bing_news_url(bing_redirect_url):
    """
    Pull the real article URL out of a Bing News redirect link.
    Bing RSS encodes the destination as a 'url' query parameter.
    """
    qs = parse_qs(urlparse(bing_redirect_url).query)
    urls = qs.get("url", [])
    return unquote(urls[0]) if urls else bing_redirect_url


def parse_feed_entries(feed_url, source, issue_date, limit, session=None, content=None):
    """
    Build items from an RSS or Atom feed.
    For Bing News RSS, extracts the real article URL from the Bing redirect link.
    content: feed bytes already fetched with our browser headers (some agency
    sites, e.g. sec.gov, refuse feedparser's default user agent).
    """
    parsed_feed = feedparser.parse(content if content is not None else feed_url)
    is_bing_news = "bing.com" in feed_url
    items = []

    for entry in parsed_feed.entries:
        if len(items) >= limit:
            break
        link = entry.get("link")
        title = clean_text(entry.get("title", "Untitled article"))
        summary = clean_text(
            BeautifulSoup(entry.get("summary", ""), "html.parser").get_text(" ")
        )

        if not link or not title:
            continue

        if is_generic_title(title):
            continue

        if is_bing_news:
            link = extract_bing_news_url(link)

        if not is_safe_link(link) or any(p in link.lower() for p in FEED_NON_ARTICLE_PATTERNS):
            continue

        if not matches_keywords(source, title, summary):
            continue

        published = format_entry_date(entry)
        if not is_within_window(published):
            continue
        items.append(
            build_item(
                source=source,
                title=title,
                link=link,
                summary=summary or f"Recent article from {source['name']}.",
                date=published,
                priority=20,
            )
        )

    return items


def format_entry_date(entry):
    """
    Convert feedparser date fields into the YYYY-MM-DD format used by the template.
    Uses the pre-parsed time struct so this works for both RSS and Atom feeds.
    """
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            try:
                return datetime(*parsed[:6]).strftime("%Y-%m-%d")
            except (TypeError, ValueError):
                continue
    return UNKNOWN_DATE


def normalize_date_string(raw_value):
    """
    Convert scraped date text into YYYY-MM-DD when possible.
    Uses explicit formats only — no fuzzy parsing, which can silently fill missing
    date parts from today's date and produce wrong results.
    """
    cleaned = clean_text(raw_value)
    if not cleaned:
        return None

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    match = _DATE_IN_TEXT.search(cleaned)
    if match:
        try:
            return date_parser.parse(match.group(0), dayfirst=False).strftime("%Y-%m-%d")
        except (ValueError, OverflowError):
            pass

    return None


def extract_date_from_url(link):
    """
    Pull publication dates from common URL patterns.
    """
    patterns = (
        r"/(20\d{2})/(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])/",
        r"/(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])/",
        # Compact YYYYMMDD path segment, e.g. ofac.treasury.gov/recent-actions/20261113
        r"/(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?:$|[/?#])",
        r"/(20\d{2})/(0[1-9]|1[0-2])/",
    )

    for pattern in patterns:
        match = re.search(pattern, link)
        if not match:
            continue

        parts = match.groups()
        if len(parts) == 3:
            return f"{parts[0]}-{parts[1]}-{parts[2]}"
        if len(parts) == 2:
            return f"{parts[0]}-{parts[1]}-01"

    return None


def row_container(anchor):
    """
    Return the listing "row" that holds a link. Agency listings (FinCEN, NCUA,
    FDIC) put the date and description in sibling cells/elements, not in the
    link's direct parent, so prefer the nearest table row, list item or teaser.
    """
    row = anchor.find_parent(["tr", "li", "article"])
    return row if row is not None else anchor.parent


def extract_candidate_date_text(anchor, use_row=False):
    """
    Look for article date hints near the link.
    """
    date_texts = []

    parent = row_container(anchor) if use_row else anchor.parent
    if parent is None:
        return date_texts

    for time_tag in parent.find_all("time", limit=2):
        date_texts.append(time_tag.get("datetime") or time_tag.get_text(" "))

    for selector in ("span", "p", "div") + (("td",) if use_row else ()):
        for element in parent.find_all(selector, limit=5):
            text = clean_text(element.get_text(" "))
            if not text:
                continue

            if re.search(r"\b20\d{2}\b", text) or re.search(MONTH_NAME_PATTERN, text, re.IGNORECASE):
                date_texts.append(text)

    return date_texts


def extract_article_date(anchor, link, use_row=False):
    """
    Determine the best available date for an HTML-scraped article.
    use_row: the source is a US agency listing whose rows carry MM/DD/YYYY dates.
    """
    url_date = extract_date_from_url(link)
    if url_date:
        return url_date

    for candidate in extract_candidate_date_text(anchor, use_row):
        normalized = normalize_date_string(candidate)
        if normalized:
            return normalized
        if use_row:
            match = _US_NUMERIC_DATE.search(candidate)
            if match:
                try:
                    return datetime.strptime(match.group(0), "%m/%d/%Y").strftime("%Y-%m-%d")
                except ValueError:
                    pass

    return UNKNOWN_DATE


def fetch_article_date(session, article_url):
    """
    Fetch the article page itself and extract its publication date from meta tags,
    JSON-LD structured data, or <time> elements.
    Used as a fallback when the listing page provides no date for a link.
    """
    response = safe_request(session, article_url)
    if response is None:
        return UNKNOWN_DATE

    soup = BeautifulSoup(response.text, "lxml")

    for name in _ARTICLE_DATE_META:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag:
            date = normalize_date_string(tag.get("content", ""))
            if date:
                return date

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, list):
                data = data[0] if data else {}
            for key in ("datePublished", "dateModified", "dateCreated"):
                value = data.get(key, "")
                if value:
                    date = normalize_date_string(value)
                    if date:
                        return date
        except (json.JSONDecodeError, AttributeError):
            continue

    for time_tag in soup.find_all("time"):
        date = normalize_date_string(time_tag.get("datetime") or time_tag.get_text(" "))
        if date:
            return date

    return UNKNOWN_DATE


def fetch_article_description(session, article_url):
    """
    Return the article page's own description (og:description). Used when a listing
    page shows only headlines (DOJ): the description names the people involved,
    which is how the same case in news coverage is recognised as a duplicate.
    """
    response = safe_request(session, article_url)
    if response is None:
        return ""
    soup = BeautifulSoup(response.text, "lxml")
    tag = soup.find("meta", attrs={"property": "og:description"}) or soup.find(
        "meta", attrs={"name": "description"}
    )
    return clean_text(tag.get("content", "")) if tag else ""


def is_within_window(date_string):
    """
    Return True if the item's date falls within the rolling WINDOW_DAYS freshness window,
    or if the date is unknown (kept but sorted below dated items).
    """
    if date_string == UNKNOWN_DATE:
        return True
    try:
        return (
            datetime.strptime(date_string, "%Y-%m-%d")
            >= datetime.now() - timedelta(days=WINDOW_DAYS)
        )
    except ValueError:
        return True


def is_outlet(hostname, outlets):
    """True when hostname belongs to one of the listed outlet domains."""
    return any(host_matches(hostname, domain) for domain in outlets)


def build_news_query_url(query):
    """
    Construct a Bing News RSS URL from one search query.
    Explicit OR operators are stripped — Bing News RSS returns zero results
    when the query contains boolean OR syntax.
    """
    query = re.sub(r"\s+OR\s+", " ", query)
    return BING_NEWS_RSS.format(query=url_quote(query))


def is_generic_title(title):
    """
    Filter utility links that are not useful end-user article titles.
    """
    lowered = clean_text(title).lower()
    if lowered in GENERIC_TITLES:
        return True
    if lowered.startswith(("video text ", "view ", "see all ", "read ", "skip to ", "list of ", "index of ")):
        return True
    if lowered.endswith(("rss feed",)):
        return True
    if "blogposts" in lowered or "blog posts" in lowered:
        return True
    # Federal Reserve statistical release codes (H.x, G.x, Z.x series)
    if re.search(r"\b[ghz]\.\d", lowered):
        return True
    return False


def is_candidate_link(link_url, source_url, allow_pdf=False):
    """
    Filter out navigation and utility links so we keep article-like targets.
    """
    if not link_url:
        return False

    parsed_link = urlparse(link_url)
    parsed_source = urlparse(source_url)

    if parsed_link.scheme not in {"http", "https"}:
        return False

    if parsed_link.netloc and parsed_source.netloc not in parsed_link.netloc:
        return False

    normalized = link_url.lower()
    if any(pattern in normalized for pattern in INVALID_LINK_PATTERNS):
        return False

    if normalized.endswith((".jpg", ".jpeg", ".png", ".gif", ".svg", ".zip")):
        return False
    # Agency documents such as FinCEN consent orders are published only as PDFs.
    if normalized.endswith(".pdf") and not allow_pdf:
        return False

    # Reject facet/filter URLs — these are search refinement links, not articles
    qs = parsed_link.query
    if qs and ("facet_" in qs or "f%5b" in qs.lower() or "f[" in qs):
        return False

    return True


def score_candidate_link(link_url, anchor_text, source):
    """
    Rank candidate links so article pages sort above generic navigation links.
    """
    score = 0
    lowered_url = link_url.lower()
    lowered_text = anchor_text.lower()

    keyword_groups = (
        "news",
        "blog",
        "article",
        "post",
        "press",
        "release",
        "publication",
        "update",
        "insight",
        "analysis",
        "sanctions",
        "fraud",
        "aml",
        "crime",
    )

    for keyword in keyword_groups:
        if keyword in lowered_url:
            score += 3
        if keyword in lowered_text:
            score += 2

    slash_count = lowered_url.count("/")
    if slash_count >= 4:
        score += 2

    if re.search(r"/\d{4}/\d{2}/", lowered_url):
        score += 4

    if len(anchor_text) >= 35:
        score += 2
    elif len(anchor_text) >= 18:
        score += 1

    if source.get("name", "").lower() in lowered_text:
        score -= 1

    if is_generic_title(anchor_text):
        score -= 6

    return score


def extract_link_summary(anchor, use_row=False):
    """
    Grab a little nearby text when available so cards show more than just the title.
    """
    pieces = []
    if use_row:
        row = row_container(anchor)
        if row is not None:
            anchor_text = clean_text(anchor.get_text(" "))
            row_text = clean_text(row.get_text(" ")).replace(anchor_text, "")
            return shorten_text(row_text, 140)

    parent = anchor.parent
    if parent is not None:
        for element in parent.find_all(["p", "span"], limit=3):
            text = clean_text(element.get_text(" "))
            if text and text != clean_text(anchor.get_text(" ")):
                pieces.append(text)

    summary = " ".join(pieces)
    return shorten_text(summary, 140)


def parse_html_entries(response, source, issue_date, limit, session):
    """
    Scrape article-like links from the source landing page.
    Uses the XML parser when the response Content-Type indicates XML,
    avoiding the XMLParsedAsHTMLWarning and improving parse accuracy.
    """
    content_type = response.headers.get("Content-Type", "")
    is_xml = "xml" in content_type or response.text.lstrip().startswith("<?xml")
    parser = "xml" if is_xml else "lxml"
    soup = BeautifulSoup(response.text, parser)
    if not source.get("disable_feed_discovery"):
        feed_url = discover_feed_url(response.url, soup)
        if feed_url:
            feed_items = parse_feed_entries(feed_url, source, issue_date, limit, session)
            if feed_items:
                return feed_items

    candidates = []
    seen_links = set()
    position = 0
    link_pattern = source.get("link_pattern")
    use_row = bool(source.get("row_listing"))

    for anchor in soup.find_all("a", href=True):
        title = clean_text(anchor.get_text(" "))
        if len(title) < 12:
            continue
        if is_generic_title(title):
            continue

        link = urljoin(response.url, anchor["href"])
        normalized = link.rstrip("/")
        if normalized in seen_links:
            continue

        if not is_candidate_link(link, source["url"], source.get("allow_pdf", False)):
            continue

        score = score_candidate_link(link, title, source)
        if link_pattern:
            # An explicit article-URL pattern is a stronger signal than keyword scoring.
            if not re.search(link_pattern, link):
                continue
        elif score < 3:
            continue

        summary = extract_link_summary(anchor, use_row)
        if not matches_keywords(source, title, summary):
            continue

        seen_links.add(normalized)
        candidates.append(
            {
                "title": title,
                "link": link,
                "summary": summary,
                "score": score,
                "date": extract_article_date(anchor, link, use_row),
                "position": position,
            }
        )
        position += 1

    # Sort by date newest-first, then score, then page position (earlier = newer on most
    # press-release listing pages). This prevents a high-scoring older article from
    # displacing a more recent one with fewer keyword matches. Pattern-matched agency
    # listings are already newest-first, so page order beats keyword score there.
    if link_pattern:
        sort_key = lambda c: (sort_date_value(c["date"]), -c["position"])
    else:
        sort_key = lambda c: (sort_date_value(c["date"]), c["score"], -c["position"])
    candidates.sort(key=sort_key, reverse=True)

    items = []
    date_lookups = 0
    for candidate in candidates:
        if len(items) >= limit:
            break
        date = candidate["date"]
        if date == UNKNOWN_DATE:
            # Each lookup is an extra page fetch; stop after a few per source.
            if date_lookups >= limit * 2:
                continue
            date_lookups += 1
            date = fetch_article_date(session, candidate["link"])
        if not is_within_window(date):
            continue
        items.append(
            build_item(
                source=source,
                title=candidate["title"],
                link=candidate["link"],
                summary=(
                    candidate["summary"]
                    or fetch_article_description(session, candidate["link"])
                    or f"Recent article discovered from the {source['name']} source page."
                ),
                date=date,
                priority=candidate["score"],
            )
        )

    return items


def build_item(source, title, link, summary, date, priority=0):
    """
    Normalize one scraped article into the format the template expects.
    "full_title" / "full_summary" keep the uncut text for duplicate detection.
    """
    hostname = urlparse(link).netloc.lower()
    # Some listings (FCA) append the date to the headline, e.g. "... 11/12/2026".
    title = re.sub(r"\s+\d{1,2}/\d{1,2}/20\d{2}$", "", clean_text(title))
    # tier: 2 = official agency, 1 = general news, 0 = paywalled or commentary.
    # Sections rank by tier first, then newest, so a primary-source item is never
    # crowded out by secondary coverage of the same development.
    tier = 1
    trusted = is_outlet(hostname, TRUSTED_OUTLETS)
    if trusted:
        priority += TRUSTED_PRIORITY_BONUS
    if any(domain in hostname for domain in OFFICIAL_DOMAINS):
        priority += 15
        tier = 2
    elif any(domain in hostname for domain in PAYWALL_DOMAINS):
        priority -= 10
        tier = 0
    elif any(domain in hostname for domain in COMMENTARY_DOMAINS):
        priority -= 12
        tier = 0
    elif any(host_matches(hostname, domain) for domain in AGGREGATOR_DOMAINS):
        priority -= 8
        tier = 0
    return {
        "title": shorten_text(title, 120),
        "source": source.get("name", "Unknown Source"),
        "date": date,
        "summary": shorten_text(summary, 140),
        "full_title": title,
        "full_summary": clean_text(summary),
        "link": link,
        "category": route_section(source, title, summary, hostname, link),
        "topic_category": source.get("category", "Uncategorized"),
        "source_type": source.get("type", "web").replace("-", " ").title(),
        "priority": priority,
        "tier": tier,
        "trusted": trusted,
    }



def fetch_federal_register_items(source, limit, session):
    """
    Pull recent documents (rules, proposed rules, notices) from the Federal
    Register API for the agencies listed on the source. Links are the
    federalregister.gov document pages, which open directly (no redirects).
    Source fields: agencies (FR agency slugs), doc_types (RULE, PRORULE,
    NOTICE, PRESDOCU), term (FR full-text search), keywords / keyword_set.
    """
    since = (datetime.now() - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    params = [
        ("order", "newest"),
        ("per_page", "50"),
        ("conditions[publication_date][gte]", since),
    ]
    for field in ("title", "html_url", "publication_date", "type", "abstract"):
        params.append(("fields[]", field))
    for agency in source.get("agencies", []):
        params.append(("conditions[agencies][]", agency))
    for doc_type in source.get("doc_types", []):
        params.append(("conditions[type][]", doc_type))
    if source.get("term"):
        params.append(("conditions[term]", source["term"]))

    try:
        response = session.get(
            FEDERAL_REGISTER_API, params=params, timeout=REQUEST_TIMEOUT, headers=HEADERS
        )
        response.raise_for_status()
        results = response.json().get("results", [])
    except (requests.RequestException, ValueError) as exc:
        print(f"  Warning: Federal Register query failed for {source.get('name')} ({exc})")
        FAILED_SOURCES.append(source["name"])
        return []

    items = []
    seen_titles = set()
    for doc in results:
        if len(items) >= limit:
            break
        title = clean_text(doc.get("title"))
        link = doc.get("html_url")
        abstract = clean_text(doc.get("abstract"))
        if not title or not is_safe_link(link):
            continue
        # OFAC/FinCEN often publish several same-titled notices in a week.
        if title.lower() in seen_titles:
            continue
        if not matches_keywords(source, title, abstract):
            continue
        seen_titles.add(title.lower())
        doc_type = doc.get("type", "Document")
        items.append(
            build_item(
                source=source,
                title=f"{doc_type}: {title}",
                link=link,
                summary=abstract or f"Federal Register {doc_type.lower()}.",
                date=doc.get("publication_date") or UNKNOWN_DATE,
                priority=20,
            )
        )
    return items


def fetch_source_items(source, issue_date, session):
    """
    Pull live items from one source definition.
    Returns an empty list if the source is unreachable or yields nothing —
    no fallback cards are generated.
    """
    max_items = int(source.get("max_items", DEFAULT_ITEMS_PER_SOURCE))
    source_type = source.get("type")

    if source_type == "news_query":
        # "queries" (a list) runs several searches for one source, e.g. one outlet;
        # the source counts as failed only when every search fails.
        queries = source.get("queries") or [source.get("query", "")]
        items, reached = [], False
        for query in queries:
            feed_url = build_news_query_url(query)
            response = safe_request(session, feed_url, retries=1)
            # When Bing turns a script away it can answer with a normal web page, not a feed.
            if response is None or not feedparser.parse(response.content).version:
                continue
            reached = True
            items += parse_feed_entries(
                feed_url, source, issue_date, max_items, session, content=response.content
            )
        if not reached:
            FAILED_SOURCES.append(source["name"])
        return items

    if source_type == "federal_register":
        return fetch_federal_register_items(source, max_items, session)

    if source_type == "reference":
        return []

    source_url = source.get("url")
    if not source_url:
        return []

    response = safe_request(session, source_url, retries=1)
    if response is None:
        FAILED_SOURCES.append(source.get("name", source_url))
        return []

    if source_type == "rss":
        return parse_feed_entries(
            source_url, source, issue_date, max_items, session, content=response.content
        )

    return parse_html_entries(response, source, issue_date, max_items, session)


def build_items_from_sources(sources, issue_date):
    """
    Pull recent items from each source.
    Returns (items, resources). Resources are shown as plain reference links:
    "reference" sources (sites that block automated collection, e.g. NYDFS),
    plus official sources that had nothing new inside the freshness window.
    A source's "reference_url" (a human-readable page) is preferred over its
    feed/API url for the link.
    """
    items = []
    resources = []
    session = requests.Session()

    for source in sources:
        print(f"  Fetching recent items from {source.get('name', 'Unknown Source')}...")
        source_items = [
            item for item in fetch_source_items(source, issue_date, session)
            if is_within_window(item["date"])
        ]
        if source_items:
            items.extend(source_items)
            continue

        reference_url = source.get("reference_url") or (
            source.get("url") if source.get("type") in ("web", "reference") else None
        )
        if reference_url:
            resources.append({
                "name": source["name"],
                "url": reference_url,
                "section": source.get("output_section", ""),
            })

    return limit_items_for_widget(items), resources


_FR_TYPE_PREFIX = re.compile(r"^(?:rule|proposed rule|notice|presidential document)\s*:\s*", re.I)
_STOPWORDS = {"the", "a", "an", "of", "to", "for", "and", "in", "on", "with", "by", "its", "s"}


def title_words(title):
    """Word set used to spot the same development reported by two agencies."""
    words = re.findall(r"[a-z0-9]+", _FR_TYPE_PREFIX.sub("", title.lower()))
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words} - _STOPWORDS


def is_near_duplicate(words, seen_word_sets, threshold=0.8):
    """True when this title shares at least `threshold` of its words with one already kept."""
    for seen in seen_word_sets:
        overlap = len(words & seen) / max(1, min(len(words), len(seen)))
        if overlap >= threshold and min(len(words), len(seen)) >= 4:
            return True
    return False


_DICTIONARY_FILE = BASE_DIR / "words.txt"
_ENGLISH_WORDS = None
# Letters include accented ones (Vučević, Müller).
_NAME_TOKEN = re.compile(r"[A-ZÀ-ÖØ-ÞĀ-ž][^\W\d_]*(?:-[^\W\d_]+)*")
# Officials named across many unrelated releases (not tied to one event).
_COMMON_OFFICIALS = {"Hochul", "Bessent", "Trump", "Biden", "Gould", "Powell", "Atkins"}


def english_words():
    """Lower-case dictionary words (words.txt), to tell names from ordinary words."""
    global _ENGLISH_WORDS
    if _ENGLISH_WORDS is None:
        _ENGLISH_WORDS = set(_DICTIONARY_FILE.read_text(encoding="utf-8").split())
    return _ENGLISH_WORDS


_PLACE_WORDS = {word for place in FOREIGN_MARKERS + US_MARKERS for word in place.split()}
_MONTHS = {
    "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December",
}
_WEEKDAYS = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}


def is_ordinary_word(word, ordinary_words):
    """True for a dictionary word, including simple inflections (Designations, Pushed)."""
    lowered = word.lower()
    candidates = {lowered}
    for suffix in ("s", "es", "ed", "d", "ing", "ly"):
        if lowered.endswith(suffix) and len(lowered) - len(suffix) >= 3:
            candidates.add(lowered[: -len(suffix)])
            if suffix == "ing":
                candidates.add(lowered[:-3] + "e")  # Guiding -> guide
    if lowered.endswith("ies"):
        candidates.add(lowered[:-3] + "y")  # Securities -> security
    return any(c in ordinary_words for c in candidates)


def name_tokens(text, ordinary_words):
    """
    Capitalised words in text that look like names of people, firms or cases
    (Williamson, Entain, MEXC, Guotai): not ordinary words, places, agencies.
    """
    text = text.replace("’", "'")
    if text.endswith("…"):
        # The summary was cut mid-word; drop the fragment.
        text = text.rsplit(" ", 1)[0]
    tokens = set()
    for raw in _NAME_TOKEN.findall(text):
        token = raw.strip("-")
        if len(token) < 3 or token in EVENT_STOP_WORDS or token in _COMMON_OFFICIALS:
            continue
        if token in _PLACE_WORDS or token in _MONTHS or token in _WEEKDAYS:
            continue
        if not token.isupper() and is_ordinary_word(token, ordinary_words):
            continue
        # "Indianapolis-based", "FDIC-Supervised": a description, not a name.
        if "-" in token and any(
            not part or part in EVENT_STOP_WORDS or is_ordinary_word(part, ordinary_words)
            for part in token.split("-")
        ):
            continue
        tokens.add(token.lower())
    return tokens


# An official named in a release ("Judge Troy L. Nunley") appears in many unrelated cases.
# Only judges, prosecutors and the like: a "Commissioner" or "Governor" may be the defendant.
_OFFICIAL_TITLE_AND_NAME = re.compile(
    r"\b(?:Judge|Justice|Attorney General|Attorney|Secretary|Agent in Charge)"
    r"(?: (?:[A-Z]\.|[A-Z][a-z]+(?:[A-Z][a-z]+)?)){1,4}"
)
# Three or more capitalised words in a row in running text: "Feeding Our Future",
# "Directorate of Professional Standards".
_PROPER_PHRASE = re.compile(r"\b[A-Z][a-z]+(?:(?: of| for| the| and)* [A-Z][a-z]+){2,}\b")
# Phrases containing one of these are institutions or laws, not a specific case.
_INSTITUTION_WORDS = {
    "Act", "Action", "Administration", "Agency", "Anti", "Assets", "Association", "Attorney",
    "Authority", "Bank", "Banking", "Board", "Bureau", "Commission", "Commissioner", "Committee",
    "Council", "Court", "Crime", "Crimes", "Criminal", "Department", "Designated", "District",
    "Division", "Enforcement", "Evaluation", "Exchange", "Federal", "Financial", "Force",
    "General", "Government", "Guard", "Guidance", "Intelligence", "International",
    "Investigation", "Journal", "Justice", "Laundering", "Law", "Ministry", "Money", "National",
    "Network", "News", "Office", "Police", "Program", "Report", "Republic", "Reserve", "Revenue",
    "Rule", "Sanctions", "Security", "Service", "Services", "State", "States", "Street", "Times",
    "Treasury", "Union", "Unit", "United",
}
_LARGE_AMOUNT = re.compile(r"\$\s?(\d[\d,.]*)[ -]?(million|billion|[MB])\b", re.I)
# One agency often posts a release, a statement and the rule text for the same
# action; posts about one of these laws within LAW_POST_DAYS count as one event.
LAW_NAMES = ("GENIUS Act", "Corporate Transparency Act")
LAW_POST_DAYS = 3
MIN_MATCH_AMOUNT = 10  # $ million; smaller amounts coincide between unrelated cases
# The looser same-event tests only apply to stories published this close together.
SAME_EVENT_DAYS = 14


def large_amounts(text):
    """Dollar amounts of at least MIN_MATCH_AMOUNT in text, in millions."""
    amounts = set()
    for number, unit in _LARGE_AMOUNT.findall(text):
        try:
            value = float(number.replace(",", "").rstrip("."))
        except ValueError:
            continue
        if unit[0].lower() == "b":
            value *= 1000
        if value >= MIN_MATCH_AMOUNT:
            amounts.add(round(value, 2))
    return amounts


# "Block Inc.", "Apple Corp.": the word before a company suffix is a name even when
# it is also a dictionary word.
_FIRM_NAME = re.compile(r"\b([A-Z][A-Za-z]+),? (?:Inc|Corp|LLC|Ltd|plc|PLC)\b")
# A dollar amount this large, rounded to three figures, in two stories published within
# SAME_AMOUNT_DAYS is one event ($964M and $964.4 million; $319B and $319 billion).
MIN_SHARED_AMOUNT = 100  # $ million
SAME_AMOUNT_DAYS = 7
# Headline words two stories from the same outlet must share to count as one story.
SAME_OUTLET_TITLE_WORDS = 5


def three_figures(value):
    """Round to three significant figures, so $964.4 million matches $964M."""
    return float(f"{value:.3g}")


def firm_names(text):
    return {name.lower() for name in _FIRM_NAME.findall(text)}


def event_details(item, ordinary_words):
    """Collect the facts used to tell whether two items report the same event."""
    title = item["full_title"]
    summary = _OFFICIAL_TITLE_AND_NAME.sub(" ", item["full_summary"])
    text = f"{title} {summary}"
    title_names = name_tokens(title, ordinary_words) | firm_names(title)
    return {
        "date": sort_date_value(item["date"]),
        "text": text.lower(),
        "title_words": title_words(title),
        "title_names": title_names,
        "names": title_names | name_tokens(summary, ordinary_words) | firm_names(summary),
        "phrases": {
            phrase.lower() for phrase in _PROPER_PHRASE.findall(summary)
            if not {w for w in phrase.split() if w[0].isupper()}
            & (_INSTITUTION_WORDS | _PLACE_WORDS | _MONTHS)
        },
        "amounts": large_amounts(text),
        "summary_key": summary.lower()[:100] if len(summary) >= 60 else None,
        "big_amounts": {three_figures(a) for a in large_amounts(text) if a >= MIN_SHARED_AMOUNT},
        "official": item["tier"] == 2,
        "host": urlparse(item["link"]).netloc.lower(),
        "laws": {law for law in LAW_NAMES if mentions_any(title, (law,))},
        "states": {state for state in US_STATES if mentions_any(text, (state,))},
    }


def is_same_event(a, b):
    """
    True when two items report the same event:
    - one name in both headlines (Entain, MEXC), or two names anywhere; or
    - the same dollar amount of $100 million or more, within SAME_AMOUNT_DAYS; or
    - published within SAME_EVENT_DAYS of each other, and sharing
      one name plus three headline words, or a case name (Feeding Our Future),
      or the same large dollar amount in the same US state.
    Two official releases must share a name in their headlines, or be one agency's
    posts about the same law (LAW_NAMES) days apart: agencies reuse the same
    wording and names across separate rules and cases.
    """
    if a["title_names"] & b["title_names"]:
        return True
    if (
        a["host"] == b["host"]
        and not a["official"]
        and len(a["title_words"] & b["title_words"]) >= SAME_OUTLET_TITLE_WORDS
        and abs((a["date"] - b["date"]).days) <= 3
    ):
        return True  # one outlet's two versions of a story (AP US and world desks)
    if a["summary_key"] and a["summary_key"] == b["summary_key"]:
        return True  # one outlet's article and video page with the same blurb
    if a["official"] and b["official"]:
        return bool(
            a["host"] == b["host"]
            and a["laws"] & b["laws"]
            and abs((a["date"] - b["date"]).days) <= LAW_POST_DAYS
        )
    shared_names = a["names"] & b["names"]
    if len(shared_names) >= 2:
        return True
    if datetime.min in (a["date"], b["date"]):
        return False
    days_apart = abs((a["date"] - b["date"]).days)
    if a["big_amounts"] & b["big_amounts"] and days_apart <= SAME_AMOUNT_DAYS:
        return True
    if days_apart > SAME_EVENT_DAYS:
        return False
    if shared_names and len(a["title_words"] & b["title_words"]) >= 3:
        return True
    if any(p in b["text"] for p in a["phrases"]) or any(p in a["text"] for p in b["phrases"]):
        return True
    return bool(a["amounts"] & b["amounts"] and a["states"] & b["states"])


def assign_events(items, ordinary_words):
    """
    Return one event number per item. Items linked through a third story share a
    number: outlet A and outlet B may each match the DOJ release but not each other.
    """
    details = [event_details(item, ordinary_words) for item in items]
    events = list(range(len(items)))
    for i in range(len(items)):
        for j in range(i):
            if events[i] != events[j] and is_same_event(details[i], details[j]):
                old, new = events[i], events[j]
                events = [new if event == old else event for event in events]
    return events


# An official agency item ranks as if it were this many weeks newer, so a
# two-week-old regulator release still beats this week's general news.
OFFICIAL_RANK_BONUS_WEEKS = 2


def section_rank(item):
    """
    Order within a section: newest week first, with official agency items
    counted OFFICIAL_RANK_BONUS_WEEKS newer; within a week, official before news,
    news before aggregator/commentary copies, trusted outlets before other news;
    then newest date. Undated items go last.
    """
    date = sort_date_value(item["date"])
    if date == datetime.min:
        weeks_old = 999
    else:
        weeks_old = (datetime.now() - date).days // 7
        if item["tier"] == 2:
            weeks_old = max(0, weeks_old - OFFICIAL_RANK_BONUS_WEEKS)
    return (
        weeks_old, -item["tier"], -item.get("trusted", False), -date.toordinal(), -item["priority"]
    )


def limit_items_for_widget(items):
    """
    Apply the freshness filter, drop duplicates, then pick each section's items.
    Items with unknown dates are kept but sort below confirmed-recent ones.
    """
    items = [
        item for item in items
        if is_within_window(item["date"])
        and not is_outlet(urlparse(item["link"]).netloc.lower(), BLOCKED_OUTLETS)
    ]

    # Lower-case words seen anywhere in the collected text also count as ordinary
    # words (for words missing from the dictionary).
    ordinary_words = english_words() | {
        w for item in items for w in re.findall(r"\b[a-z]{3,}\b", f"{item['full_title']} {item['full_summary']}")
    }

    # Deduplicate by URL, by headline wording (joint agency releases appear on the
    # OCC, Fed, FDIC and NCUA sites with the same headline) and by event (several
    # outlets covering one case with different headlines). Cap per domain so no
    # single publisher dominates. Items are sorted best-first so the
    # highest-priority copy wins.
    seen_urls: set[str] = set()
    seen_titles: list[set[str]] = []
    seen_events: set[int] = set()
    domain_counts: dict[str, int] = {}
    unique_items = []
    items.sort(key=lambda i: (i["priority"], sort_date_value(i["date"])), reverse=True)
    for item, event in zip(items, assign_events(items, ordinary_words)):
        url = item["link"].rstrip("/")
        title_key = title_words(item["title"])
        domain = urlparse(url).netloc
        is_official = any(d in domain.lower() for d in OFFICIAL_DOMAINS)
        domain_cap = MAX_ITEMS_PER_OFFICIAL_DOMAIN if is_official else MAX_ITEMS_PER_DOMAIN
        if url in seen_urls or is_near_duplicate(title_key, seen_titles):
            continue
        if domain_counts.get(domain, 0) >= domain_cap:
            continue
        if event in seen_events:
            continue
        seen_events.add(event)
        seen_urls.add(url)
        seen_titles.append(title_key)
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
        unique_items.append(item)
    items = unique_items

    limited_items = []
    for region in REGION_ORDER:
        region_items = sorted(
            (item for item in items if item["category"] == region), key=section_rank
        )
        chosen = []
        per_source: dict[str, int] = {}
        for item in region_items:
            if len(chosen) >= MAX_ITEMS_PER_REGION.get(region, MAX_TOTAL_ITEMS):
                break
            if per_source.get(item["source"], 0) >= MAX_ITEMS_PER_SOURCE_PER_SECTION:
                continue
            per_source[item["source"]] = per_source.get(item["source"], 0) + 1
            chosen.append(item)
        limited_items.extend(chosen)

    return sorted(
        limited_items,
        key=lambda item: (item["category"], sort_date_value(item["date"]), item["priority"]),
        reverse=True,
    )


def sort_date_value(date_string):
    """
    Return a sortable timestamp so newest entries appear first.
    """
    try:
        return datetime.strptime(date_string, "%Y-%m-%d")
    except ValueError:
        return datetime.min


def group_items_by_category(items):
    """
    Group items into a dictionary like:
    {
      "Regulatory": [item1, item2],
      "News": [item3, item4]
    }
    """
    grouped = {}
    for item in items:
        category = item["category"]
        grouped.setdefault(category, []).append(item)
    return grouped


def sort_grouped_items(grouped_items):
    """
    Return grouped items as an ordered list for predictable template rendering.
    """
    ordered_sections = []
    remaining_regions = sorted(
        category for category in grouped_items if category not in REGION_ORDER
    )

    for category in REGION_ORDER + remaining_regions:
        if category in grouped_items:
            entries = sorted(
                grouped_items[category],
                key=lambda item: (
                    sort_date_value(item["date"]),
                    item["priority"],
                    item["source"],
                    item["title"],
                ),
                reverse=True,
            )
            ordered_sections.append(
                {
                    "name": category,
                    "count": len(entries),
                    "source_count": len({item["source"] for item in entries}),
                    "entries": entries,
                }
            )

    return ordered_sections


def build_category_stats(items):
    """
    Create lightweight summary stats for the report header.
    """
    counts = Counter(item["category"] for item in items)
    stats = []

    for category in REGION_ORDER:
        if counts.get(category):
            stats.append({"name": category, "count": counts[category]})

    for category in sorted(counts):
        if category not in REGION_ORDER:
            stats.append({"name": category, "count": counts[category]})

    return stats


def save_issue_data(issue_date, items, monitored):
    """Save the stories and source counts next to the page (index.json) for gate.py and newsletter.py."""
    fields = ("title", "full_title", "full_summary", "source", "date", "category", "link", "tier")
    data = {
        "issue_date": issue_date["iso"],
        "sources_monitored": monitored,
        "failed_sources": FAILED_SOURCES,
        "stories": [{field: item[field] for field in fields} for item in items],
    }
    OUTPUT_FILE.with_suffix(".json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def render_and_save_html(grouped_items, issue_date, items, resources=None, sources_monitored=0):
    """
    Render the Jinja template and save final HTML to output/index.html.
    """
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
    template = env.get_template("weekly_update.html")
    ordered_sections = sort_grouped_items(grouped_items)

    html = template.render(
        title=PAGE_TITLE,
        intro=PAGE_INTRO,
        issue_date=issue_date["display"],
        generated_at=issue_date["generated_at"],
        total_items=len(items),
        total_sources=sources_monitored,
        category_stats=build_category_stats(items),
        grouped_sections=ordered_sections,
        resources=resources or [],
    )
    html = compact_html_output(html)

    # Create output folder if it does not exist
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Write the final HTML file
    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        file.write(html)
    save_issue_data(issue_date, items, sources_monitored)


def compact_html_output(html):
    """
    Remove indentation and blank lines so the pasted widget HTML is much shorter.
    """
    return "".join(line.strip() for line in html.splitlines() if line.strip())


def main():
    """
    Run the full pipeline from JSON -> items -> grouped items -> HTML output.
    Optional: python collector.py --output some/other.html  (for test runs)
    """
    global OUTPUT_FILE
    if "--output" in sys.argv:
        OUTPUT_FILE = Path(sys.argv[sys.argv.index("--output") + 1]).resolve()
    try:
        print("Step 1/4: Loading sources...")
        sources = load_sources()
        issue_date = get_issue_date()

        print("Step 2/4: Building items...")
        items, resources = build_items_from_sources(sources, issue_date)

        print("Step 3/4: Grouping by category...")
        grouped_items = group_items_by_category(items)

        print("Step 4/4: Rendering HTML...")
        # "reference" sources are only link chips; nothing is collected from them.
        monitored = sum(1 for source in sources if source.get("type") != "reference")
        render_and_save_html(grouped_items, issue_date, items, resources, monitored)

        print(f"Done. Weekly update page created: {OUTPUT_FILE}")
        if FAILED_SOURCES:
            print("\nWARNING: these sources could not be loaded, so their news is missing:")
            for name in FAILED_SOURCES:
                print(f"  - {name}")
            print("Re-run later before publishing, or check the sites in a browser.")
    except FileNotFoundError as exc:
        sys.exit(f"File not found: {exc}")
    except json.JSONDecodeError as exc:
        sys.exit(f"JSON error in sources.json: {exc}")
    except ValueError as exc:
        sys.exit(f"Data error: {exc}")


if __name__ == "__main__":
    main()
