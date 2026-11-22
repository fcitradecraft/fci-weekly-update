# FCI Weekly Update (Beginner Guide)

This project builds a weekly HTML update page from a list of sources.

## What this project does

1. Reads source definitions from `sources.json`
2. Collects recent items from agency pages, RSS feeds, the Federal Register API and Bing News
3. Groups items by category and calculates report stats
4. Renders a polished HTML briefing using `templates/weekly_update.html`
5. Writes the final page to `output/index.html`

## Project structure

- `collector.py`: main script
- `sources.json`: list of sources and categories
- `templates/weekly_update.html`: HTML template
- `output/index.html`: generated page
- `requirements.txt`: Python dependencies
- `data/`: reserved for future data files
- `venv/`: virtual environment

## Setup (first time)

From the `fci-weekly-update` folder:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run the project

From the `fci-weekly-update` folder:

```bash
source venv/bin/activate
python collector.py
```

Expected terminal message:

```text
Weekly update page created: .../fci-weekly-update/output/index.html
```

## View the result

Open this file in your browser:

- `output/index.html`

## Current output features

- A briefing-style header with issue date and report totals
- Category summary cards for quick scanning
- Ordered sections for Regulatory, News, and Industry Commentary
- Cleaner source cards that are ready for real summaries later

## Check links before publishing

```bash
python check_links.py            # checks output/index.html
```

Every link must go straight to the publisher. Redirect links (Google News) once
broke inside the GoDaddy embedded widget. `FAIL` means a link is broken or goes
through a redirect. `BOT` means the site refused the script (sec.gov, FINRA,
NYDFS, paywalled news); those usually open fine in a browser.

Test run without touching the live page:

```bash
python collector.py --output /some/scratch/test.html
```

## Source options (`sources.json`)

| Field | Meaning |
|---|---|
| `type` | `web` (scrape a listing page), `rss`, `news_query` (Bing News), `federal_register` (Federal Register API), `reference` (shown only as a link chip, for sites that block scripts) |
| `max_items` | most items this source can contribute (default 2) |
| `keyword_set` / `keywords` | keep only items whose title/summary contains one of these words; `keyword_sets` at the top of the file holds shared lists (e.g. `bsa_aml`) |
| `exclude_title_patterns` | regexes; matching titles are dropped |
| `link_pattern` | regex an article URL must match (agency listing pages) |
| `row_listing` | the date/description sit in the link's table row, list item or teaser; reads US MM/DD/YYYY dates |
| `allow_pdf` | allow PDF links (FinCEN consent orders) |
| `reference_url` | human-readable page shown as a chip when the source has nothing new |
| `agencies`, `doc_types`, `term` | Federal Register filters (agency slugs, RULE/PRORULE/NOTICE, full-text search) |

Ranking within each section: official agency items first, then general news,
then paywalled/commentary (JDSupra, Compliance Week, …); newest first within each.
Each section holds up to 16 items; items older than 45 days are dropped.
Official sources with nothing new in that window appear under "Official Sources".

## Common beginner issues

- `ModuleNotFoundError`: activate the virtual environment and install requirements.
- `No sources found in sources.json`: make sure `sources.json` includes a top-level `sources` list.
- Template error: confirm `templates/weekly_update.html` exists.

## Next improvement ideas

1. Replace placeholder items with real article collection.
2. Save collected items into `data/` so each issue can be archived.
3. Add tests for source loading, ordering, and HTML rendering.
