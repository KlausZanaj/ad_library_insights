# Tools and commands

In the commands below, `ad-library-insights` is available once the virtual environment is active. Otherwise use `.venv/bin/python -m ad_library_insights` (`.venv\Scripts\python.exe` on Windows).

## Command line

```bash
ad-library-insights app                                            # open the app
ad-library-insights pages --country IT --name "<company>"          # find the page of a company
ad-library-insights company --country IT --page-id <id> --deep 20  # every ad of a page, as Markdown and CSV
ad-library-insights report --country DE --query "<keyword>"        # the same for a keyword
ad-library-insights breakeven --price 80 --product-cost 28 --csv export.csv
ad-library-insights video --ad-id <id>                             # stills of the first seconds of a video
ad-library-insights connect --claude --antigravity                 # connect an assistant
```

`--country` takes a two-letter code, or `EU` for the European Union and the United Kingdom. Add `--help` to any command for all its options.

## MCP tools

### Search

| Tool | What it does |
|---|---|
| `find_advertiser_pages` | Lists the pages that match a company name |
| `analyze_company` | Loads and ranks every active ad of a page |
| `search_ads` | Ranks the ads found by keyword or advertiser |
| `scrape_library_url` | Ranks the ads of an Ad Library address you already have |
| `compare_companies` | Puts two companies side by side on the same figures |
| `what_changed` | New, stopped and changed ads since the previous search |
| `analyze_top_ads` | Splits the top ads into hook, promise, proof and call to action |
| `inspect_video` | Stills of a video, and a local transcript if installed |

### Differences and tests

| Tool | What it does |
|---|---|
| `find_differences` | What a page does that up to four competitors do not |
| `count_promises` | Counts the promises an assistant read without company names |
| `plan_test` | How many ads, how much each, when to stop, what the test costs and how often it closes at a loss. With `restart`, the earlier tests of the product stop counting |
| `read_test` | Reads the results of a test: raise, keep, wait, check or stop. While `missing` is above 0 the test is not over: an ad that never ran is sent with a spend of 0 |
| `check_breakeven_cpa` | The most a sale may cost, and which ads exceed it |
| `get_project`, `save_project` | Your product, costs and test budget, kept on your computer |

### Reports

| Tool | What it does |
|---|---|
| `estimate_consumption` | Rough size of a report before any data is collected |
| `prepare_analysis` | Writes the data of a report as files, one per topic |
| `check_report` | Checks the ad IDs and figures of a finished report against the data |
| `export_report` | Writes a Markdown brief and a CSV |
| `open_studio` | Opens the app inside the assistant, or in the browser |
| `app_studio_action` | Used by the app inside the assistant; not meant to be called by hand |

## Skills

| Skill | Use it for |
|---|---|
| [`ad-library-research`](../skills/ad-library-research/SKILL.md) | What companies advertise for a product and a country |
| [`competitor-analysis`](../skills/competitor-analysis/SKILL.md) | A report on what one company does differently |
| [`competitor-plan`](../skills/competitor-plan/SKILL.md) | Your next test, with the texts of the ads |
| [`weekly-competitor-report`](../skills/weekly-competitor-report/SKILL.md) | A regular summary of a list of companies |
| [`inspect-video`](../skills/inspect-video/SKILL.md) | One video in detail |
| [`breakeven-cpa-check`](../skills/breakeven-cpa-check/SKILL.md) | Which of your ads to turn off |

In Claude Code, `competitor-analysis` hands copy, creatives, reach and testing to four [sub-agents](../.claude/agents). Each reads only its own file.

## Transcripts of videos

Optional and experimental. The transcript is made on your computer.

```bash
pip install -e ".[video]"
ad-library-insights video-setup --model base
```

## A complete example

[`examples/`](../examples) holds a real report and plan with the data they were written from. The tests check that every figure and ad ID in them matches the data.
