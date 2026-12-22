# How the figures are computed

Each section says what is measured, with which rule, and when the app declines to answer. All of it is plain Python in [`src/ad_library_insights`](../src/ad_library_insights), without machine-learning libraries.

## Level 1: ranking and audience

### One row per idea

Copies of one ad, versions of a dynamic ad, catalogue ads and translations are joined into one concept. Only different videos or pictures count as creatives. When a concept runs as several ads, up to three are opened and their reach is added up; the row says how many were read. Code: [`rating.py`](../src/ad_library_insights/rating.py).

### Rating from 0 to 100

| Part | Measure | Points |
|---|---|---:|
| Scale | People reached per day in the country searched, against the best ad of the search, on a logarithmic scale | 60 |
| Staying power | Days on air, full marks at 90 | 25 |
| Creative investment | Different creatives of the same concept, full marks at 10 | 15 |

Reach is divided by the days on air and never by fewer than 7. Where Meta publishes no reach, scale comes from the position in Meta's own list, which is ordered by impressions, and an ad that was not read never scores above one that was for lack of data. Every rating carries a reliability: high when reach was read, medium when it rests on the position, low otherwise. Three real searches before and after this rule: [valutazione.md](valutazione.md) (in Italian).

### Audience chosen and reached

Ads of one page are compared only when they share the same chosen audience and started within 30 days of each other. A gap is pointed out when it exceeds the one found between ads with the same text, measured on 45 pairs from 22 pages. Below 1,000 people no share is shown. The data does not say why two ads reach different people, and neither does the app. Code: [`lab/pubblico.py`](../src/ad_library_insights/lab/pubblico.py).

### Lifespan, pace and structure

| Screen | Method | When it does not answer |
|---|---|---|
| Lifespan: how long ideas stay on air | Kaplan-Meier survival with confidence band; Weibull shape; chance of lasting on | Less than 90% of the ads loaded, or fewer than 10 concepts |
| Launch pace: is this week unusual? | Last week against the previous eight, with an exact binomial test | Partial list or keyword search |
| Format change: when did video take over? | CUSUM on the order of launches | Same |
| Structure: how many ads carry the account? | Concentration of reach (HHI, Gini); families of similar texts by compression distance | Fewer than 3 concepts with reach |
| Shared audience between two companies | Pianka index on country, age and gender | No reach published |

Code: [`lab/durata.py`](../src/ad_library_insights/lab/durata.py), [`lab/ritmo.py`](../src/ad_library_insights/lab/ritmo.py), [`lab/struttura.py`](../src/ad_library_insights/lab/struttura.py), [`lab/anomalie.py`](../src/ad_library_insights/lab/anomalie.py).

## Level 2: differences

The texts of one company are set against those of one to four competitors, on eleven points: price, offer, deadline, reviews, guarantee, opening question, short text, video, carousel, purchase button, contact button. A difference is called solid when all four conditions hold:

1. Fisher's exact test, with one vote per family of similar texts, so that ten rewrites of one script count once.
2. Holm's correction for the number of points checked, at 5%.
3. A gap of at least 15 points between the company and the average of the competitors.
4. The same direction against every competitor.

Only ads on air in the last 12 months count, unless that leaves a company with fewer than 10 texts; the report then says that older ads are included. A free quiz, guide or consultation is not counted as an offer.

A company needs at least 10 different texts. "Almost nobody does it" means at most 5% of the texts of every company, on at least 40 texts in all. Words are recognised in Italian, English, French, German and Spanish; when more than 20% of the texts are in other languages, the points based on words are not counted. Code: [`lab/differenze.py`](../src/ad_library_insights/lab/differenze.py).

### What the ads promise

Promises such as saving time or feeling safe cannot be read by rules, so an AI assistant reads them if you ask. It gets up to 40 texts per company, shuffled, under neutral codes and with the company names masked. Eight texts appear twice: if the assistant contradicts itself on more than a quarter of them, the reading is discarded. The labels are then counted and tested as above.

## Level 3: the next test

**Highest cost of a result.** For a product, the margin of one order after VAT, shipping, fees and returns. For a contact, what a customer leaves times the share of contacts that become customers. For a subscription, the monthly margin times the months a customer stays. Where Meta adds a fee to the ad bill, as the 3% in Italy, it is taken off.

**How many ads.** Ads differ from each other: their yield is drawn from a gamma distribution and results follow a Poisson distribution. The app computes the expected gain for two to six ads and picks the smallest number within 5% of the best.

**When to stop.** After 2.5 times the highest cost with no result, or at the planned spend of the ad when that is lower. At 2.5 times, an ad that would break even is stopped by mistake about 8 times in 100.

**Risk.** The share of 6,000 simulated tests that close at a loss, counting both the test and the money spent on the best ad afterwards. It is also shown for ads that yield 30% less than expected, together with the loss exceeded in the worst 5 tests out of 100.

**Going on with the best ad.** The plan and the reading of the results follow one rule: put more money on the best ad only when its expected cost is below your limit. The expected cost blends the results of the ad with the average ad, which weighs as much as about four results:

`expected cost = limit × (3.84 + spend ÷ limit) ÷ (3.84 + results)`

With a limit of €29.13, an ad that spent €94 and brought 6 contacts cost €15.67 each so far, and €20.92 is the cost to expect. With 3 contacts each has cost €31.33 so far and the expected cost is €30.10, still above the limit: that ad gets no more money.

**While the test is running.** The app is more cautious, because more data is coming. It says raise when an ad is at least 80% likely to stay under your limit, and stop when it is at most 10% likely and has spent at least twice the limit. With no sale but products in the cart, it says to check the page. Otherwise it says wait. The test is over when every ad has spent at least 90% of its share or has been stopped; from then on nothing waits.

**Two assumptions, always shown.** The average ad breaks even, and ads differ by about half of their average. After five ads and eight results of your own, both are replaced by your figures.

Code: [`lab/prova.py`](../src/ad_library_insights/lab/prova.py).

## The studies behind the advice

What was read of each one is stated in [`data/studi.json`](../src/ad_library_insights/data/studi.json), along with its limit.

| Finding | Measured on | Where it stops |
|---|---|---|
| Small brands gain from resembling their category. [Becker, Gijsenberg 2023, International Journal of Research in Marketing](https://ideas.repec.org/a/eee/ijrema/v40y2023i1p128-145.html) | 247 TV ads from 33 brands | TV ads for consumer goods, not Meta ads. |
| A deal alone brings clicks but fewer reactions; with brand personality it does better. [Lee, Hosanagar, Nair 2018, Management Science](https://mackinstitute.wharton.upenn.edu/2018/advertising-content-and-consumer-engagement-on-social-media/) | 106,316 Facebook messages from 782 companies | It measures clicks and reactions, not sales. |
| Headlines written simply get more clicks. [Shulman, Markowitz, Rogers 2024, Science Advances](https://www.hks.harvard.edu/publications/reading-dies-complexity-online-news-consumers-prefer-simple-writing) | Over 30,000 experiments | News headlines, and the effect is small. |
| In videos, showing the product in the most watched moments sells more. [Yang, Zhang, Zhang 2021, MIT Initiative on the Digital Economy](https://ide.mit.edu/wp-content/uploads/2021/07/Research-Brief_07-02-21.pdf) | TikTok influencer videos matched to sales | Influencer videos and impulse purchases. |
| Which ad will work is hard to predict: testing pays. [Hewitt, Broockman, Coppock and others 2024, American Political Science Review](https://alexandercoppock.com/hewitt_etal_2024.pdf) | 617 ads in 146 experiments | Political ads in the United States. |
| With a limited budget, tests can be smaller than the classic ones. [Feit, Berman 2019, Test & Roll](https://arxiv.org/abs/1811.00457) | A formula and three applications, one on online ads | The exact formula covers two ads. |
| In a Meta test two ads can reach different people: check age and gender before choosing. [Burtch and others 2025](https://arxiv.org/abs/2508.21251) | 181,890 A/B tests on Meta | Three authors work at Meta. |
| Meta treats look-alike ads as variations of one creative: the ads of a test must really differ. [Meta for Business, 16 December 2025](https://www.facebook.com/business/news/demystifying-creative-diversification) | Official page | Meta says so, and Meta sells the ads. |
