---
name: competitor-plan
metadata:
  version: "2.0.0"
  category: AdvertisingStrategy
description: >-
  Prepares the user's next advertising test on one sheet: how many ads, what
  each one tries, how much to spend, when to stop, the money at risk, and later
  how to read the results. Works for products, contacts and subscriptions, and
  starts from what a competitor does and what nobody does. Use when someone
  asks what to do about a competitor, which ads to test, how much to spend on a
  test, how a test went, or wants the Plan level of Ad Library Insights. Needs
  the Ad Library Insights MCP server (get_project, save_project, plan_test,
  read_test, estimate_consumption, prepare_analysis, check_report). Skip when
  there is no business of the user's to plan for (use competitor-analysis).
---

# Competitor Plan

One sheet the user can carry out tomorrow. The program computes every figure;
you find what is worth trying and write the ads. Nobody can know in advance
which ad will win: the sheet says how to find out without losing more than
planned.

## Workflow

1.  **Get the project card.** Call `get_project`. If it is empty, ask once:
    what they sell; whether it is a product, contacts that become customers,
    or a subscription; what one sale, customer or month leaves them; for
    contacts, how many out of a hundred become customers; the market; the
    money for the test; what making one ad costs. Save it with
    `save_project`. Do not guess a missing figure: a wrong margin makes every
    later number wrong.

2.  **Size the test.** Call `plan_test`. Give its figures as they are: number
    of ads, spend for each, stop, money at risk, chance of a loss in the two
    cases. If `enough` is false, say the minimum and stop here: two ads that
    cannot be compared are money spent to learn nothing. If `worth` is false,
    say that the test is expected to lose more than it can bring back, and
    what would change that (cheaper ads, more to spend on the best one).

3.  **Find what is worth trying.** Fix the competitor as in
    `competitor-analysis` step 1. If the page has not been compared yet, offer
    `find_differences` with one to four competitors chosen by the user. The
    best candidates are the rows with action `try`, and what nobody does.

4.  **Show what it will use and get a yes.** Call `estimate_consumption` with
    level `plan`, give the band, say it is an estimate and promise no
    percentage. Continue only on a yes.

5.  **Collect and read.** Call `prepare_analysis` with level `plan`. Read
    `overview.md`, `project.md` and, when it is there, the file of the
    differences. Open the other files only for the ads you borrow from; for a
    single pass follow `brief.md`.

6.  **Write the ads,** exactly as many as the plan says, with the
    [format](references/plan-template.md). They differ in the reason they give
    to buy, not in a colour or a word: Meta treats look-alike ads as one. No
    sentences, brand names or promises of the competitor. Never invent a fact
    about the user's product: write `[to fill in]` and say what is needed.
    Then reread each one looking for its weakest point and write the fix.

7.  **Check before spending.** The result the user pays for must be counted.
    Say how to verify it with one real trial. The test does not start before.

8.  **Deliver the sheet,** at most 600 words. Call `check_report` with the
    pack folder and the draft, and fix what it flags. If the user agrees, call
    `plan_test` again with `save` and the ads, so that the results can be read
    later.

9.  **When the results are in,** call `read_test` with the rows the user
    gives, or with an Ads Manager export. Report its verdicts as they are:
    `raise`, `keep`, `wait`, `stop`, `check`. When `in_steps` is true, give the
    chance of staying under the maximum cost and say to raise the spend little
    by little. Say the chance that the first ad is really
    the best, and remind the user to check that the ads reached people of
    similar age and gender. Then propose the next test: what the best ad is
    varied on, or a different reason to buy when all were stopped.

    The user may have connected Meta's own ads connector. Use it only to read
    the results of these ads, only after a yes, and never to create, change or
    switch on anything.

## Rules

-   Every figure comes from `plan_test`, `read_test` or the pack. Never add a
    forecast, a score or a chance of success of your own.
-   The two assumptions of the plan are always written next to the odds: the
    average ad breaks even, and ads differ by about half of the average. The
    user's own results for the same product move them: say which ones are in use.
    If the user has changed the offer, the price or the page since then, call
    `plan_test` with `restart`.
-   Meta publishes no spend and no sales for the competitor. Never state what
    the competitor earns, nor that something works because the competitor does
    it.
-   When the competitor sells something bought in another way (a free install
    against a paid order), say what does not carry over.
-   Same audience, button and landing page for all the ads of a test, so that
    only the ad changes.
