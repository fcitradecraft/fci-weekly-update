# FCI Weekly Update ("newshound")

This project builds the weekly AML / financial crime briefing page that is
embedded on the FCI Tradecraft website (GoDaddy embedded HTML widget).

## What this project does

1. Reads source definitions from `sources.json`
2. Collects recent items from agency pages, RSS feeds, the Federal Register API and Bing News
3. Ranks, de-duplicates and groups items into three sections: US - News, US - Regulatory, International
4. Renders the page using `templates/weekly_update.html`
5. Writes the final page to `output/index.html`

## Project structure

- `collector.py`: main script
- `sources.json`: list of sources and shared keyword lists
- `templates/weekly_update.html`: HTML template
- `check_links.py`: checks every link in the finished page
- `output/index.html`: generated page (not tracked in git)
- `requirements.txt`: Python dependencies

## Setup (first time)

The script needs a few Python packages (listed in `requirements.txt`). They are
installed into a *virtual environment*: a private folder of packages for this
project, so they don't clash with other projects or with the Mac's own Python.

From the `fci-weekly-update` folder:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

`venv/` is ignored by git. You only do this once; after that, just run
`source venv/bin/activate` at the start of each session.

## Weekly run

From the `fci-weekly-update` folder:

```bash
source venv/bin/activate
python collector.py
python check_links.py
```

Then open `output/index.html` in a browser to review it, and paste its contents
into the GoDaddy embedded HTML widget.

Test run without touching the real output file:

```bash
python collector.py --output /some/scratch/test.html
```

## Check links before publishing

Every link must go straight to the publisher. Redirect links (Google News) once
broke inside the GoDaddy embedded widget. `check_links.py` checks
`output/index.html` (or a file you pass it):

- `FAIL`: the link is broken or goes through a redirect. Fix before publishing.
- `BOT`: the site refused the script (sec.gov, FINRA, NYDFS, paywalled news).
  These usually open fine in a browser.

## What the page shows

- Header with the issue date and item totals
- Three sections: US - News, US - Regulatory, International (up to 16 items each)
- "Official Sources": links to agency sites that had nothing new in the window,
  and sites that block automated collection (NYDFS, FINRA, SEC litigation)

Ranking within each section: newest week first. Official agency items count
as two weeks newer, so a recent regulator release still beats this week's
general news. Within a week: official items, then general news, then
paywalled, commentary and aggregator copies (JDSupra, Compliance Week, MSN, Yahoo).
Items older than 45 days are dropped. Each publisher is limited to 3 items
(8 for official agency sites), and each source to 3 items per section.

Duplicates appear only once: same link, near-identical headlines (joint agency
releases), and the same event covered by several outlets. Two items count as
the same event when both headlines name the same person, company or case
(Entain, MEXC), or their headlines and summaries share two such names (Dana Williamson).
Stories published within 14 days of each other also match when they share one name
plus three headline words, a case name ("Feeding Our Future"), or the same dollar
amount ($10 million or more) in the same US state. Two official releases are held
to a stricter test, because agencies reuse the same wording for separate actions.
If two different stories are merged because of a common word, add that word to
`EVENT_STOP_WORDS` in `collector.py`.

Section: an item goes to its source's section, except that a US regulator's
own release always goes to US - Regulatory and a DOJ/IRS release to US - News.
A news story in a US section moves to International when the outlet has a
foreign country domain (.com.au, .ng), or when it (or its
web address, as in asiaone.com/singapore/) names a foreign place and nothing marks
it as a US case. A US-only charge such as wire fraud counts as a US mark; a person's
nationality ("a Vietnamese national") does not count as a foreign place.

"Sources monitored" at the top of the page counts every source the script collects
from; each section shows how many sources its entries came from.

## Searches (Bing News)

Bing News returns nothing for long searches. Keep each `query` to 2-4 words
(`wire fraud sentenced`). To get news from an agency site that blocks the
script (FDIC, INTERPOL, NYDFS), search `site:fdic.gov`; the results link straight
to the agency page. Searches with no keyword filter of their own are filtered
with the `financial_crime` keyword list.

## Source options (`sources.json`)

| Field | Meaning |
|---|---|
| `type` | `web` (scrape a listing page), `rss`, `news_query` (Bing News), `federal_register` (Federal Register API), `reference` (shown only as a link chip, for sites that block scripts) |
| `max_items` | most items this source can contribute (default 2) |
| `keyword_set` / `keywords` | keep only items whose title/summary contains one of these words; `keyword_sets` at the top of the file holds shared lists (`bsa_aml`, `financial_crime`) |
| `keyword_filter` | `false` turns off the default `financial_crime` filter on a search (ICIJ) |
| `exclude_title_patterns` | regexes; matching titles are dropped |
| `link_pattern` | regex an article URL must match (agency listing pages) |
| `row_listing` | the date/description sit in the link's table row, list item or teaser; reads US MM/DD/YYYY dates |
| `allow_pdf` | allow PDF links (FinCEN consent orders) |
| `reference_url` | human-readable page shown as a chip when the source has nothing new |
| `agencies`, `doc_types`, `term` | Federal Register filters (agency slugs, RULE/PRORULE/NOTICE, full-text search) |

## Common issues

- `ModuleNotFoundError`: the virtual environment isn't active (`source venv/bin/activate`) or packages aren't installed (`pip install -r requirements.txt`).
- `No sources found in sources.json`: make sure `sources.json` includes a top-level `sources` list.
- Template error: confirm `templates/weekly_update.html` exists.
- A section looks thin: a source site may have changed its layout. Check the terminal output for that source.
