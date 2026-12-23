# How the figures are computed

Each section says what is measured, with which rule, and when the app declines to answer. All of it is plain Python in [`src/ad_library_insights`](../src/ad_library_insights), without machine-learning libraries.

## Level 1: ranking and audience

### One row per idea

Copies of one ad, versions of a dynamic ad, catalogue ads and translations are joined into one concept. Only different videos or pictures count as creatives. When a concept runs as several ads, up to three are opened and their reach is added up; the row says how many were read when there are more. Code: [`rating.py`](../src/ad_library_insights/rating.py).

### Rating from 0 to 100

| Part | Measure | Points |
|---|---|---:|
| Scale | People reached per day in the country searched, against the best ad of the search, on a logarithmic scale | 60 |
| Staying power | Days on air, full marks at 90 | 25 |
| Creative investment | Different creatives of the same concept, on a logarithmic scale, full marks at 10 | 15 |

`scale points = 60 × (1 − ln(best ÷ reach per day) ÷ ln(1000))`, so an ad that reaches a thousand times fewer people than the best gets zero.

`creative points = 15 × ln(creatives) ÷ ln(10)`, so one creative gets zero and three get about 7.

The reach of each ad is divided by its own days on air, never by fewer than 7, and then the ads of one concept are added up. The daily figure can therefore be higher than the total divided by the days of the concept, and a person who saw two of its ads counts twice. An ad on air for fewer than 7 days does not set the best of the search, unless all are that recent. Where Meta publishes no reach, scale comes from the position in Meta's own list, which is ordered by impressions, as set out below. The ads opened are those of the 10, 20 or 50 most shown concepts, as chosen before the search. Every rating carries a reliability: high when reach was read, medium when it rests on the position, low otherwise. Three real searches before and after this rule: [valutazione.md](valutazione.md) (in Italian).

**When reach was not read.** An ad that was not opened gets the lowest reach read among the ads listed before it, divided by its own days on air (never by fewer than 7), and never more than the weakest ad that was read. Past the last ad read, the estimate falls in proportion to the position. With no reach, or with fewer than three ads that have it: `scale points = 60 × (1 − ln(position) ÷ ln(ads listed))`.

### Verdict

| Verdict | When |
|---|---|
| Scaling | 14 to 89 days on air, scale of at least 70 out of 100 and in the top third by scale |
| Holding up | At least 90 days on air, scale of at least 40 |
| Testing | Fewer than 30 days on air and not scaling |
| Worth checking | At least 90 days on air, no newer ad added in the last 90, scale of 25 or less, total reach below the middle of the search |
| Average | Every other active ad |
| Ended | No longer on air |

Scaling and worth checking are given only to ads whose reach was read, and only when at least 5 were read. Below 7 days an ad is always testing.

### Audience chosen and reached

Ads of one page are compared only when they share the same chosen audience and started within 30 days of each other. A gap is pointed out when it exceeds the one found between ads with the same text, measured on 45 pairs from 22 pages. Below 1,000 people no share is shown. The data does not say why two ads reach different people, and neither does the app. Code: [`lab/pubblico.py`](../src/ad_library_insights/lab/pubblico.py).

### Lifespan, pace and structure

| Screen | Method | When it does not answer |
|---|---|---|
| Lifespan: how long ideas stay on air | Kaplan-Meier survival with confidence band; Weibull shape; chance of lasting on | Less than 90% of the ads loaded, or fewer than 10 concepts |
| Launch pace: is this week unusual? | Last week against the previous eight, with an exact binomial test | Partial list or keyword search |
| Format change: when did video take over? | CUSUM on the order of launches | Same, or fewer than 16 concepts over 14 days |
| Structure: how many ads carry the account? | Concentration of reach (HHI, Gini); families of similar texts by compression distance | Fewer than 3 concepts with reach |
| Shared audience between two companies | Pianka index on country, age and gender | No reach published |

Code: [`lab/durata.py`](../src/ad_library_insights/lab/durata.py), [`lab/ritmo.py`](../src/ad_library_insights/lab/ritmo.py), [`lab/struttura.py`](../src/ad_library_insights/lab/struttura.py), [`lab/anomalie.py`](../src/ad_library_insights/lab/anomalie.py).

## Level 2: differences

The texts of one company are set against those of one to four competitors, on eleven points: price, offer, deadline, reviews, guarantee, opening question, short text, video, carousel, purchase button, contact button. A difference is called solid when all four conditions hold:

1. Fisher's exact test, with one vote per family of similar texts, so that ten rewrites of one script count once.
2. Holm's correction for the number of points checked, at 5%.
3. A gap of at least 15 points between the company and the average of the competitors.
4. A gap of at least 15 points, in the same direction, against every single competitor, each confirmed by a Fisher test of its own at 5%.

When the first three hold and the fourth fails for some competitors, the row goes under "Differences from some only". It names the competitors from which the company differs and those for which the gap is small or may be chance.

The opening sentence takes the widest solid difference. What code counts comes before what an AI assistant reads, and a sentence that rests on the assistant says so.

Only ads on air in the last 12 months count, unless that leaves a company with fewer than 10 texts; the report then says that older ads are included. A free quiz, guide or consultation is not counted as an offer. A discount, a gift, a minimum spend or a salary is not counted as a price. Code: [`copy_analysis.py`](../src/ad_library_insights/copy_analysis.py).

How often these rules are right. The labels come from AI assistants that read the texts one by one without knowing the rules; no person has checked them:

| Texts | Price | Offer |
|---|---|---|
| 150 real ads of 150 advertisers, picked at random from saved searches, two readers; the 149 on which they agree | not a fair check, see below | 133 of 149 |
| 200 invented ad sentences, one reader | 189 of 200 | 173 of 200 |

What the app shows is a share, and there the mistakes partly cancel out: of the 150 real ads the rule counted 50 with an offer, the two readers 52 and 51. About two thirds of these ads are in Italian, and most come from four searches: sunglasses, fitness equipment, standing desks and running shoes. In English the offer rule was right on 37 of 41. French, German and Spanish were checked almost only on invented sentences, 30 in all, and other sectors have hardly been measured. A single company whose ads repeat a phrase the rule does not know can be further off.

Both rows were measured before the last corrections. After the sentences, common phrases that were missed were added to the offer rule; after the real ads, two general faults were fixed (bold characters and thousands in "$4,000 off"). The sentences are in [`sentences_never_seen.json`](../tests/fixtures/sentences_never_seen.json); the real ads are not published because they carry company names. The price rule was built on 177 real texts and gets 172 of them right. Nearly all of the 26 random ads with an amount are among those texts, so its result there, 149 of 149, proves little. A few of the random ads may also have been seen while the offer rule was being corrected. Shortened excerpts of the 177 texts, on which it gets 170, are in [`amounts_read_one_by_one.json`](../tests/fixtures/amounts_read_one_by_one.json).

A company needs at least 10 different texts. "Almost nobody does it" means at most 5% of the texts of every company, on at least 40 texts in all. Words are recognised in Italian, English, French, German and Spanish; when more than 20% of the texts are in other languages, the points based on words are not counted. Code: [`lab/differenze.py`](../src/ad_library_insights/lab/differenze.py).

### What the ads promise

Promises such as saving time or feeling safe cannot be read by rules, so an AI assistant reads them if you ask. It gets up to 40 texts per company, shuffled, under neutral codes and with the company names masked. Eight texts appear twice: if the assistant contradicts itself on more than a quarter of them, the reading is discarded. The labels are then counted and tested as above.

## Level 3: the next test

**Highest cost of a result.** For a product, the margin of one order after VAT, shipping, fees and returns. When VAT is left empty the app uses the standard rate of the country and says so: rates of the EU countries from [Your Europe](https://europa.eu/youreurope/business/finance-and-tax/vat/vat-rules-rates/index_en.htm) (July 2026), the United Kingdom from [GOV.UK](https://www.gov.uk/vat-rates), Switzerland from its [tax administration](https://www.estv.admin.ch/estv/en/home/value-added-tax/vat-rates-switzerland.html). For other countries nothing is taken off. The sheet lists each amount between the price and the limit. For a contact, what a customer leaves times the share of contacts that become customers. For a subscription, the monthly margin times the months a customer stays. Meta adds a fee to the bill for ads shown in some countries, and it does not appear in Ads Manager: 2% in the United Kingdom, 3% in France, Italy and Spain, 5% in Austria and Türkiye (2.5% in Türkiye from 1 January 2027). It is taken off. The rates come from three guides updated in 2026 ([1](https://www.digitalapplied.com/blog/meta-europe-location-fees-july-2026-advertiser-guide), [2](https://powerads.group/hub/meta-location-fees-explained/), [3](https://www.threasury.io/blog/meta-location-fees-digital-service-tax-guide)) that cite [Meta's page](https://www.facebook.com/business/help/1238737454289085), which could not be read directly.

**How many ads.** Ads differ from each other: their yield is drawn from a gamma distribution and results follow a Poisson distribution. The app computes the expected gain for two to six ads and picks the smallest number within 5% of the best. Below four times the highest cost of a result there is no plan: the budget cannot tell two ads apart.

**When to stop.** After 2.5 times the highest cost with no result, or at the planned spend of the ad when that is lower. At 2.5 times, an ad that would break even is stopped by mistake about 8 times in 100.

**Risk.** The share of 6,000 simulated tests that close at a loss, counting both the test and the money spent on the best ad afterwards. It is also shown for ads that yield 30% less than the app assumes, together with the loss exceeded in the worst 5 tests out of 100.

**Going on with the best ad.** The plan and the reading of the results follow one rule: put more money on the best ad only when its expected cost is below your limit. The expected cost blends the results of the ad with the average ad:

`expected cost = limit × (k ÷ m + spend ÷ limit) ÷ (k + results)`

Here `k` is 1 divided by the square of the spread between ads, 3.84 with the general one: the average ad weighs as much as about four results. `m` is the average yield, where 1 is break-even. It starts from 1 and moves with every ad of yours for the same product, those of the test being read included:

`m = (8 + results of all your ads) ÷ (8 + their spend ÷ limit)`

An example with a limit of €29.13 and a first test of four ads: three spent €94 and brought 6, 3 and 2 contacts, one was stopped at €80 with none. That makes 11 contacts for 12.4 times the limit, so `m` is 0.93. The first ad has cost €15.67 a contact so far, and €21.78 is the cost to expect. The second has cost €31.33, the cost to expect is €31.32, above the limit: that ad gets no more money. Had the other three ads brought nothing, the cost to expect from the first would rise to €26.15: its 6 contacts would be just enough, while 5 would not.

Good tests never speak for an ad: one that has cost more than the limit so far, or has brought nothing, never gets more money, whatever `m` is.

**While the test is running.** The app is more cautious, because more data is coming. It says raise when an ad has brought at least 3 results and is at least 80% likely to stay under your limit, and stop when it is at most 10% likely and has spent at least twice the limit. An ad with no result is stopped at the spend written on the sheet; if its public put at least 5 products in the cart, the app adds to check the checkout page. An ad that has spent its share and whose expected cost is above the limit is stopped at once, without waiting for the others. Otherwise it says wait. The test is over when the results of every planned ad are in and each has spent at least 90% of its share or has been stopped (an ad that never ran is entered with a spend of 0); from then on nothing waits. An ad that pays but is not the best stays on with the same budget ("Keep it on, same budget"); one whose expected cost is above the limit is turned off; ads within 2% of the best share the money.

**Two assumptions, always shown.** The average ad breaks even, and ads differ by about half of their average. Every result you enter moves the first towards your own ads: the general average weighs as much as 8 results, because the average of a few ads is partly luck. The sheet of the next test and the verdicts on the last one start from the same figure. The spread moves only after five ads and eight results, and slowly, with the general one weighing as much as 30 ads: five ads often look alike by chance, and a spread that is too small would turn off a good ad.

Tests of other products do not count, because margin and public differ. Earlier spend is measured against the highest cost of today, so a cost added later counts at once, in the plan and in the tests already read. When the price has changed, a saved test is measured with the lower of the two limits, because nobody knows whether people would have bought as much at a higher price. If you change the offer, the price or the page, a command under the sheet sets the tests already read aside and the app starts afresh. A test still waiting for its results is taken as the new one. Each test set aside can be counted again. A saved test can also be deleted.

Code: [`lab/prova.py`](../src/ad_library_insights/lab/prova.py).

## Meta and Google

On the page of a company the app reads both archives and shows them one under the other, Meta first. The figures are never added up: Meta is one Facebook page, Google is every ad that leads to a website. Keyword searches, comparisons, reports and AI assistants use Meta only.

What the app reads on Google:

- **Which ads.** Those that lead to the site most of the company's Meta ads lead to; it can be changed on the page. Agencies and resellers may publish some of them: the page says how many are by the main advertiser.
- **How many requests.** One for each company, with the 100 ads shown last; two when that completes a list of 200 at most. When Google finds no ads, one more request on another site checks that its answers can be trusted. A list of up to 500 is read to its end only when asked. Never more than 25 requests an hour.
- **Active.** Shown in the last three days, because Google publishes with a delay of two or three. The list is ordered by last day shown, so the count is exact as long as the oldest ad read is older than that; otherwise the page says "at least".
- **Days shown.** The days on which the ad was really shown, as Google gives them, in all countries.
- **How many in a year.** Google gives an exact total for small lists and a range for long ones.
- **When Google refuses.** The app stops, waits at least an hour and does not try to get around it. It shows the last reading saved, up to 30 days old, with its date; without one, a link to the company's ads on Google's own page.

Code: [`google_ads.py`](../src/ad_library_insights/google_ads.py).

What the two archives publish:

- **Meta.** Reach and audience are read on the detail page of each ad, where Meta shows them for ads delivered in the EU and in the UK. Reach counts accounts once within one ad. The apps are those named on each ad. Meta's [page about the Library](https://transparency.meta.com/researchtools/ad-library-tools) could not be read directly.
- **Where the ads appear on Google.** Google's [guide](https://support.google.com/adspolicy/answer/13733850) names Search, Display, Gmail and YouTube. The Center also has filters for Maps, Shopping and Play.
- **What is counted.** The guide speaks of recipients. The page of each ad explains that one person may have seen it more than once, and its data call the figure impressions. So it counts times shown, and it cannot be set beside the people reached by Meta.
- **Where that figure exists.** Ads shown in the European Economic Area and in Türkiye. Google's guide says "certain countries or regions" without naming them. The area comes from the description of the copy of the archive on BigQuery, as reported by a [third-party article](https://dev.to/ishemah/google-ads-transparency-has-no-api-and-its-bigquery-dataset-stops-at-the-eu-border-3k51); it was not checked on BigQuery itself.
- **When.** The figures come out 90 days after the ad is shown, in ranges such as 1,000 to 2,000.
- **Audience.** The page says whether age, gender, place or other criteria were used, not which ones.

What is counted, when and how the audience is described were read on the pages of the Center in December 2026.

## The studies behind the advice

What was read of each one is stated in [`data/studi.json`](../src/ad_library_insights/data/studi.json), along with its limit.

| Finding | Measured on | Where it stops |
|---|---|---|
| Small brands gain from resembling their category. [Becker, Gijsenberg 2023, International Journal of Research in Marketing](https://ideas.repec.org/a/eee/ijrema/v40y2023i1p128-145.html) | 247 TV ads from 33 brands | TV ads for consumer goods, not Meta ads. |
| A deal alone brings clicks but fewer reactions; with brand personality it does better. [Lee, Hosanagar, Nair 2018, Management Science](https://mackinstitute.wharton.upenn.edu/2018/advertising-content-and-consumer-engagement-on-social-media/) | 106,316 Facebook messages from 782 companies | It measures clicks and reactions, not sales. |
| Headlines written simply get more clicks. [Shulman, Markowitz, Rogers 2024, Science Advances](https://www.hks.harvard.edu/publications/reading-dies-complexity-online-news-consumers-prefer-simple-writing) | Over 30,000 experiments | News headlines, not ads. |
| In videos, showing the product in the most watched moments sells more. [Yang, Zhang, Zhang 2021, MIT Initiative on the Digital Economy](https://ide.mit.edu/wp-content/uploads/2021/07/Research-Brief_07-02-21.pdf) | TikTok influencer videos matched to sales | Influencer videos and impulse purchases. |
| Which ad will work is hard to predict: testing pays. [Hewitt, Broockman, Coppock and others 2024, American Political Science Review](https://alexandercoppock.com/hewitt_etal_2024.pdf) | 617 ads in 146 experiments | Political ads in the United States. |
| With a limited budget, tests can be smaller than the classic ones. [Feit, Berman 2019, Test & Roll](https://arxiv.org/abs/1811.00457) | A formula and three applications, one on online ads | The exact formula covers two ads. |
| In a Meta test two ads can reach different people: check age and gender before choosing. [Burtch and others 2025](https://arxiv.org/abs/2508.21251) | 181,890 A/B tests on Meta | Four of the five authors work at Meta, one of them part-time. |
| Meta treats look-alike ads as variations of one creative: the ads of a test must really differ. [Meta for Business, 16 December 2025](https://www.facebook.com/business/news/demystifying-creative-diversification) | Official page | Meta says so, and Meta sells the ads. |
