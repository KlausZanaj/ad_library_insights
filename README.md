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
  <img src="docs/images/opening-light.gif" width="900" alt="The answer for one company: it makes an offer less often than the others, in 26% of its texts against 68% and 76%. Then how to get there: the opening screen, with drawings made of dots, where the company name is typed into the search field.">
</picture>

[Install](#install) · [Three questions](#three-questions) · [How it decides](#how-it-decides) · [Meta and Google](#meta-and-google) · [AI assistants](#use-it-with-an-ai-assistant) · [Limits](#what-it-cannot-tell-you)

</div>

The Meta Ad Library shows every ad a company is running in one long list: the same video twenty times, no rating, no summary. Ad Library Insights joins the copies, gives each idea a rating in which the people reached per day weigh most, and compares one company with its competitors.

## Install

1. Install [Python 3.13](https://www.python.org/downloads/release/python-31317/): at the bottom of that page choose **Windows installer (64-bit)** or **macOS installer**. Ignore the link to the newer 3.13.18, which has no installer. On Windows tick **Add python.exe to PATH** while installing. The app is tested with 3.13 on Windows; 3.10 is the oldest that works.
2. [Download the ZIP](https://github.com/KlausZanaj/ad_library_insights/archive/refs/heads/main.zip) and extract it.
3. Open the folder and double-click **`avvia.bat`** on Windows or **`start.command`** on macOS.

The first start installs what is missing and takes a few minutes. The app opens in your browser, under the name Ad Library Studio. Windows may ask you to confirm a file that comes from the internet. If macOS blocks it, allow it in System Settings, under Privacy & Security.

Keep the terminal window open while you use the app: closing it stops the app. To open it again, double-click the same file.

<details>
<summary>Install by hand, or on Linux</summary>

```bash
git clone https://github.com/KlausZanaj/ad_library_insights.git
cd ad_library_insights
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m playwright install chromium
.venv/bin/python -m ad_library_insights app
```

On Windows use `py -3 -m venv .venv` and `.venv\Scripts\python.exe` in the other lines.

</details>

## Three questions

Type a company name and choose how far to go. In the app the three questions are called levels 1, 2 and 3. The interface is in English and Italian. The pictures of questions 1 and 2 show real ads read in November and December 2026, with names and creatives hidden. The one of question 3 is an example with invented figures.

### 1. What does this company do?

One page, six questions, and for each a sentence and a drawing: how hard it is pushing now, which ads matter, who sees them, how long they last, how many different ideas it has, and what you can do about it. The full figures open under each question.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/company-first-dark.png">
  <img src="docs/images/company-first-light.png" alt="How hard is it pushing right now? It publishes less than usual: 84 new ads in four weeks, usually 179. Today 44 are active. Under the sentence, a year of ads: one dot for each ad, in the week it started, blue if it is active today.">
</picture>

Copies of an ad are joined into one message, so the same video does not count twenty times. People reached are read for the 10, 20 or 50 most shown messages, as you choose, and for as many that have ended: 10 takes about three minutes, 50 about eleven.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/company-ads-dark.png">
  <img src="docs/images/company-ads-light.png" alt="Which ads matter? A single message makes 61% of the audience we read. Under the sentence, one picture for each message, as large as the people it reached: 2.5 million, 768 thousand, 375 thousand and less. Drawings stand in for the real creatives.">
</picture>

When a message runs as several ads, up to three are read and added up: the real total can be higher, and one person can count more than once. In the table each message also has a rating from 0 to 100 and a verdict. **Scaling** means 14 to 89 days on air and in the top third by people per day; **testing** means under 30 days on air and not scaling: too early to tell. How they are worked out: [docs/methods.md](docs/methods.md#rating-from-0-to-100).

For ads shown in the EU and the UK you also see who the company asked Meta to reach and who was reached.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/company-people-dark.png">
  <img src="docs/images/company-people-light.png" alt="Who sees them? Women and men see them almost equally. The age reached most is 25 to 34. Under the sentence, a hundred dots, one for each person in a hundred, by age and gender.">
</picture>

You can also put two companies side by side, search a topic to see who advertises on it, and search again later to see which messages are new and which have ended.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/two-companies-dark.png">
  <img src="docs/images/two-companies-light.png" alt="Two companies. In the last 28 days Brand A launched 195 ads, Brand B 30. Under the sentence, the ads each one started in every week, on the same scale.">
</picture>

### 2. What does it do differently?

A discount means little if every competitor offers one. Choose up to four competitors: the app compares the texts and formats of their ads and calls a difference solid only when it holds against every one of them. If it cannot be told from one competitor, the app says which. It opens with one sentence on the widest solid difference, then lists the others. It also shows what almost nobody does, and one way to try each idea in your own ads. The rows about promises need an [AI assistant](#use-it-with-an-ai-assistant); the others do not.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/level-2-dark.png">
  <img src="docs/images/level-2-light.png" alt="Comparison of Brand A with two competitors. Brand A makes an offer in 26% of its texts, 37 of 140, the competitors in 68% and 76%. It uses pictures to swipe in 37%, the competitors in 0% and 5%. It uses video less than one competitor, with no clear difference from the other. Nobody quotes reviews or gives a guarantee.">
</picture>

For Brand B, about a quarter of its 1,941 ads were read, and the app says so below the table.

### 3. What should I test?

Enter what a customer is worth to you and how much you want to spend. You get the number of ads to test, the most a sale or a contact may cost, the point at which to turn an ad off, and the risk of closing at a loss. Then enter the results or upload the Ads Manager export (CSV): each ad gets one answer, such as raise the budget, wait or turn it off, with the cost to expect from it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/level-3-dark.png">
  <img src="docs/images/level-3-light.png" alt="Test sheet: 4 ads at 93.75 euros each. A contact may cost up to 29.13 euros. Turn an ad off at 72.83 euros with no contact. The test costs 575 euros. About 41 tests like this one in 100 close at a loss, counting the 3,000 euros spent afterwards.">
</picture>

If this is useful to you, a star helps other people find it.

## How it decides

Every figure is computed by Python code you can read. No AI model counts, ranks or does the math.

| Question | Rule | Code |
|---|---|---|
| Which ads are the same idea? | Copies, translations and catalogue variants are joined into one row | [`rating.py`](src/ad_library_insights/rating.py) |
| Which ad is pushed hardest? | Up to 60 points for people reached per day, 25 for time on air, 15 for number of creatives | [`rating.py`](src/ad_library_insights/rating.py) |
| Is a difference real? | Exact test on families of similar texts, corrected for the number of points checked, then repeated against every single competitor with a gap of at least 15 points | [`lab/differenze.py`](src/ad_library_insights/lab/differenze.py) |
| How many ads should I test? | The smallest number whose expected gain is within 5% of the best | [`lab/prova.py`](src/ad_library_insights/lab/prova.py) |
| When do I turn an ad off? | With no result, after 2.5 times the most a result may cost, or at its planned spend if that is lower. With results, once it has spent its share and its expected cost is above that limit | [`lab/prova.py`](src/ad_library_insights/lab/prova.py) |
| Does the best ad deserve more money? | Only if its expected cost is below the most a result may cost. With few results the estimate stays close to the average ad, so a lucky start does not pass for a winner | [`lab/prova.py`](src/ad_library_insights/lab/prova.py) |

When advice rests on a study, the app names it, says what was measured and where it does not apply. An example: the app assumes ads differ from each other by about half of their average, a spread measured on [617 ads in 146 experiments](https://alexandercoppock.com/hewitt_etal_2024.pdf). Those were political ads in the United States, and the app says so. As you enter the results of your own tests, the average moves towards your ads, one product at a time.

All formulas, thresholds and studies are in [docs/methods.md](docs/methods.md).

## Meta and Google

Both companies publish the ads they show, but the two archives measure different things. The app never adds them up.

| | [Meta Ad Library](https://transparency.meta.com/researchtools/ad-library-tools) | [Google Ads Transparency Center](https://support.google.com/adspolicy/answer/13733850) |
|---|---|---|
| Where the ads appear | Facebook, Instagram, Messenger and other Meta apps | Search, YouTube, Display, Gmail and other Google services |
| What is counted | People reached, once each within one ad | Times shown, in ranges, 90 days later |
| Where that figure exists | Ads shown in the EU and the UK | Ads shown in the European Economic Area and Türkiye |
| Audience | Age, gender and places, chosen and reached | Whether a criterion was used, not which one |
| In this app | Read and analysed | The ads that lead to the company's site: how many are active, since when, on how many days they were shown |

Google sometimes refuses automatic readings. The app then stops, shows the last reading it saved with its date, or a link to the company's ads on Google's own page. The part about Meta does not depend on it.

How each line was checked: [docs/methods.md](docs/methods.md#meta-and-google).

## Use it with an AI assistant

The app works without one. If you already use Claude Code, Google Antigravity, Codex or another assistant that supports MCP, it can run the searches for you, read what the ads promise and draft your ads. It uses your own plan; there is no key to enter. Press **Connect assistant** at the top of the app and choose yours.

Then ask, for example: *"Compare this company with its two main competitors in Italy and tell me which differences are solid."*

When an assistant reads the promises, it gets the texts shuffled and without company names, and some texts appear twice to check that it answers the same way. The counting stays in the code.

Setup by hand or from a terminal: [docs/connect.md](docs/connect.md). All tools and commands: [docs/reference.md](docs/reference.md).

## What it cannot tell you

- **Spend and sales.** For commercial ads Meta publishes neither. An ad that has run for months is a clue that it pays, not proof.
- **Reach and audience of every ad.** They are read for the 10, 20 or 50 most shown ideas. The rest has an estimated place and no audience.
- **Reach outside the EU and the UK.** Meta does not publish it for commercial ads. There the ranking uses the order of Meta's list and says so.
- **Offers and prices without mistakes.** The app recognises them by their wording and sometimes gets one wrong. Checked against the reading of AI assistants, not of a person, the offer rule was right on 133 of 149 real ads, about two thirds in Italian, picked at random from the searches saved while building the app; the price rule on 189 of 200 invented sentences. [How this was checked](docs/methods.md#level-2-differences).
- **Why a difference exists.** The app says what a company does more often than others. Whether it works for you takes a test.
- **Very large advertisers in full.** When a list is read only in part, the results say how much was read.
- **Anything, for a while, if Meta changes the page.** The app opens the public page in an automated browser and reads it. When it cannot, it reports an error, never "0 ads".

## Development

```bash
pip install -e ".[dev]"
python -m pytest
```

The tests run offline on recorded pages. See [CONTRIBUTING.md](CONTRIBUTING.md) to add one, and [docs/methods.md](docs/methods.md) for how each figure is worked out and checked.

This is an independent project, not affiliated with Meta or Google.

MIT License. Copyright (c) 2026 Klaus Zanaj.
