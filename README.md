<div align="center">

# Ad Library Insights

**See what any company advertises on Facebook and Instagram, what it does differently from its competitors, and how to test your next ads.**

Free and open source. It runs on your computer and needs no API key.

[![Release](https://img.shields.io/github/v/release/KlausZanaj/ad_library_insights?color=1d4ed8)](https://github.com/KlausZanaj/ad_library_insights/releases)
[![CI](https://github.com/KlausZanaj/ad_library_insights/actions/workflows/ci.yml/badge.svg)](https://github.com/KlausZanaj/ad_library_insights/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-1d4ed8)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-1d4ed8)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/opening-dark.gif">
  <img src="docs/images/opening-light.gif" width="900" alt="The opening screen: a search field for a company name. Below it, thousands of dots form ads, then the people reached, then a ranking.">
</picture>

[Install](#install) · [Three questions](#three-questions) · [How it decides](#how-it-decides) · [Meta and Google](#meta-and-google) · [AI assistants](#use-it-with-an-ai-assistant) · [Limits](#what-it-cannot-tell-you)

</div>

The Meta Ad Library shows every ad a company is running, as one long wall: the same video twenty times, no ranking, no summary. Ad Library Insights reads that wall for you. It joins the copies, ranks what is left by the people it reaches, and compares one company with its competitors.

## Install

You need [Python 3.10 or newer](https://www.python.org/downloads/).

```bash
git clone https://github.com/KlausZanaj/ad_library_insights.git
```

Then open the folder and double-click **`avvia.bat`** on Windows or **`start.command`** on macOS. The first start installs what is missing and takes a few minutes. The app opens in your browser.

<details>
<summary>Install by hand, or on Linux</summary>

```bash
cd ad_library_insights
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m playwright install chromium
.venv/bin/python -m ad_library_insights app
```

On Windows use `py -3 -m venv .venv` and `.venv\Scripts\python.exe` in the other lines.

</details>

## Three questions

Type a company name and choose how far to go. The interface is in English and Italian. The figures in the pictures are real; the names are hidden.

### 1. What does this company do?

Every ad, one row per idea instead of one per copy, ranked by the people it reaches in a day. For ads shown in the EU and the UK you also see who the company asked Meta to reach and who was reached: age, gender and places.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/level-1-dark.png">
  <img src="docs/images/level-1-light.png" alt="Audience of a company. Chosen: women and men aged 20 to 65 and over. Reached: 52% men, 33% aged 45 and over, with the share of each age group.">
</picture>

### 2. What does it do differently?

A discount means little if every competitor offers one. Choose up to four competitors: the app compares the texts and formats of their ads and reports only the differences that hold against each of them. It opens with the widest one, in a sentence, then lists the others with their counts. It also shows what almost nobody does, and one way to try each idea in your own ads.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/level-2-dark.png">
  <img src="docs/images/level-2-light.png" alt="Comparison with two competitors. The company uses video for 68% of its texts, 19 of 28, the competitors for 37% and 24%. It also promises to save time, which they never do. Nobody quotes reviews or gives a guarantee.">
</picture>

### 3. What should I test?

Enter what a customer is worth to you and how much you want to spend. You get the number of ads to test, the most a sale or a contact may cost, the point at which to turn an ad off, and the risk of closing at a loss. Then enter the results or upload the Ads Manager export: each ad gets one answer, such as raise the budget, wait or turn it off, with the cost to expect from it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/level-3-dark.png">
  <img src="docs/images/level-3-light.png" alt="Test sheet: 4 ads at 93.75 euros each. A contact may cost up to 29.13 euros. Turn an ad off at 72.83 euros with no contact. The test costs 575 euros. About 37 tests like this one in 100 close at a loss, counting the 3,000 euros spent afterwards.">
</picture>

## How it decides

Every figure is computed by Python code you can read. No AI model counts, ranks or does the math.

| Question | Rule | Code |
|---|---|---|
| Which ads are the same idea? | Copies, translations and catalogue variants are joined into one row | [`rating.py`](src/ad_library_insights/rating.py) |
| Which ad is pushed hardest? | Up to 60 points for people reached per day, 25 for time on air, 15 for number of creatives | [`rating.py`](src/ad_library_insights/rating.py) |
| Is a difference real? | Exact test on families of similar texts, corrected for the number of points checked, a gap of at least 15 points, same direction against every competitor | [`lab/differenze.py`](src/ad_library_insights/lab/differenze.py) |
| How many ads should I test? | The smallest number whose expected gain is within 5% of the best | [`lab/prova.py`](src/ad_library_insights/lab/prova.py) |
| When do I turn an ad off? | After 2.5 times the most a result may cost, with no result | [`lab/prova.py`](src/ad_library_insights/lab/prova.py) |
| Does the best ad deserve more money? | Only if its expected cost is below the most a result may cost. With few results the estimate stays close to the average ad, so a lucky start does not pass for a winner | [`lab/prova.py`](src/ad_library_insights/lab/prova.py) |

When advice rests on a study, the app names it, says what was measured and where it does not apply. An example: the app assumes ads differ from each other by about half of their average, a spread measured on [617 ads in 146 experiments](https://alexandercoppock.com/hewitt_etal_2024.pdf). Those were political ads in the United States, and the app says so. After five ads and eight results of your own, it uses your figures.

All formulas, thresholds and studies are in [docs/methods.md](docs/methods.md).

## Meta and Google

Both companies publish the ads they show, but the two archives measure different things. The app never adds them up.

| | Meta Ad Library | Google Ads Transparency Center |
|---|---|---|
| Where the ads appear | Facebook, Instagram, Messenger and other Meta apps | Search, YouTube, Maps, Shopping, Play |
| What is counted | People reached, once each (EU and UK) | Times shown, in ranges |
| Audience | Age, gender and places, chosen and reached | Whether a criterion was used, not which one |
| In this app | Read and analysed | A link that opens the company's ads on Google's site |

## Use it with an AI assistant

The app works without one. If you already use Claude Code, Google Antigravity, Codex or another assistant that supports MCP, it can run the searches for you, read what the ads promise and draft your ads. It uses your own plan; there is no key to enter.

```bash
.venv/bin/python -m ad_library_insights connect --claude --antigravity
```

Then ask, for example: *"Compare this company with its two main competitors in Italy and tell me which differences are solid."*

When an assistant reads the promises, it gets the texts shuffled and without company names, and some texts appear twice to check that it answers the same way. The counting stays in the code.

Setup for each assistant: [docs/connect.md](docs/connect.md). All tools and commands: [docs/reference.md](docs/reference.md).

## What it cannot tell you

- **Spend and sales.** Meta publishes neither. An ad that has run for months is a clue that it pays, not proof.
- **Reach outside the EU and the UK.** Meta does not publish it. There the ranking uses the order of Meta's list and says so.
- **Why a difference exists.** The app says what a company does more often than others. Whether it works for you takes a test.
- **Very large advertisers in full.** When a list is read only in part, the results say how much was read.
- **Anything, for a while, if Meta changes the page.** The app reads the public page. When it cannot, it reports an error, never "0 ads".

## Development

```bash
pip install -e ".[dev]"
python -m pytest
```

The tests run offline on recorded pages. See [CONTRIBUTING.md](CONTRIBUTING.md) to add one, and [docs/controllo-qualita.md](docs/controllo-qualita.md) (in Italian) for how each figure was checked against the raw data.

If the app is useful to you, a star helps other people find it.

MIT License. Copyright (c) 2026 Klaus Zanaj.
