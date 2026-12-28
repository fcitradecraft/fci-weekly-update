# FCI Weekly Update ("newshound")

This project publishes the weekly AML / financial crime briefing at
https://fcitradecraft.com/fincrime-news and drafts the monthly Fincrime Newscast newsletter.
Both run on GitHub Actions. First-time setup, including the code in the GoDaddy
widget that loads the latest issue, is in [SETUP.md](SETUP.md).

## What runs, and when

**Weekly issue** (Mondays between 5 and 6 am Pacific, started by `timer.gs`, or the **Run workflow** button):

1. `collector.py` gathers stories and builds the page
2. `check_links.py` tests every link
3. `gate.py` compares the result with the limits in `gate_config.json`
4. Pass: the issue is saved in `issues/<date>/` and published. Fail: the last issue stays
   live and a GitHub Issue says why

5. `weekly_posts.py` leaves a LinkedIn post and a website post in Gmail Drafts, one week from
   the news and the next from Rio's own articles and appearances (`prompts/weekly_posts.md`)

**Monthly newsletter draft** (the 1st between 5 and 6 am Pacific, started by `timer.gs`, or the button):
`newsletter.py` reads last month's issues. Claude picks two stories, opens the original
sources and writes the newsletter. Each quote and figure is looked up again in its source,
with one round of corrections. The result is an **unsent Gmail draft** with To, Cc and Bcc
blank. If something is still unconfirmed, a warning line at the top says what.

- The check confirms that the words exist in the source, not that the newsletter reads them
  correctly. That part is your review.
- If that month's draft already exists, the run changes nothing. Once you send the draft,
  the tool can no longer see it, so pressing the button again would make a second one.
- Nothing is ever sent. `safety.yml` fails if sending code is added.

**Reading room** (when `reading_room.json` changes on `main`, or the **Run workflow** button
on "Update reading room"): `reading_room.py` checks the list and publishes it as its own page,
next to the latest issue. The weekly run republishes it too. If the list has a mistake, the
page is not updated and a GitHub Issue says which item and why.

## What you can edit

- `reading_room.json`: Rio's writing, quotes, podcasts and talks. Add an entry to the
  `items` list (the note at the top of the file explains each field). It is the newsletter's
  reading room, so only list items that are public and go straight to the publisher.

- `prompts/newsletter_instructions.md`: story choice, checking rules, structure
- `prompts/voice.md`: voice and style
- `gate_config.json`: publishing limits
- `sources.json`: sources, keyword lists, and the trusted and blocked outlet lists (`outlets`)

Changes take effect once they are on `main`.

## Other files

- `templates/`: layouts for the page and the email
- `words.txt`: English word list, used to tell names from ordinary words when removing duplicates
- `get_token.py`: one-time Gmail sign-in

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

## Trying it on your own computer

```bash
source venv/bin/activate
python collector.py
python check_links.py
python gate.py
```

This writes to `output/`, which git ignores, and publishes nothing.

In the link report, `FAIL` means broken or going through a redirect host. `BOT` means the
site refused the script (sec.gov, FINRA, NYDFS, paywalled news); these usually open fine in
a browser and don't count as broken.

## What the page shows

- Header with the issue date and item totals
- Three sections: US - News, US - Regulatory, International (up to 16 items each)
- "Official Sources": links to agency sites that had nothing new in the window,
  and sites that block automated collection (NYDFS, FINRA, SEC litigation)

Ranking within each section: newest week first. Official agency items count
as two weeks newer, so a recent regulator release still beats this week's
general news. Within a week: official items, then trusted outlets, then other
general news, then paywalled, commentary and aggregator copies (JDSupra,
Compliance Week, MSN, Yahoo).

Outlets (`outlets` at the top of `sources.json`): `trusted` lists news sites
(Reuters, AP, BBC...) that rank right after official releases and win when
several outlets cover one event; the open keyword searches only fill the
slots left over. `blocked` lists sites whose stories are always dropped. Add
or remove a domain (`reuters.com`, no `www.`) to change either list. Each
trusted site also has its own search source (category "Trusted Outlets") that
runs three short searches and keeps only stories whose headline names a
financial crime.
Items older than 45 days are dropped. Each publisher is limited to 3 items
(8 for official agency sites), and each source to 3 items per section.

Duplicates appear only once: same link, near-identical headlines (joint agency
releases), and the same event covered by several outlets. Two items count as
the same event when both headlines name the same person, company or case
(Entain, MEXC), or their headlines and summaries share two such names (Dana Williamson).
Stories published within 14 days of each other also match when they share one name
plus three headline words, a case name ("Feeding Our Future"), or the same dollar
amount ($10 million or more) in the same US state. The same amount of $100 million
or more within 7 days ($964M and $964.4 million), the same company before Inc./Corp.,
an identical summary, or one outlet's two headlines sharing five words within 3 days
also match. Two official releases are held
to a stricter test, because agencies reuse the same wording for separate actions.
If two different stories are merged because of a common word, add that word to
`EVENT_STOP_WORDS` in `collector.py`.

Section: an item goes to its source's section, except that a US regulator's
own release always goes to US - Regulatory and a DOJ/IRS release to US - News.
A news story in a US section moves to International when the outlet has a
foreign country domain (.com.au, .ng) or a foreign place in its name
(manilastandard.net), or when it (or its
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
| `queries` | several searches for one `news_query` source (used for trusted outlets) |
| `title_keywords` | `true`: the keyword must be in the headline, not just the summary |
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
