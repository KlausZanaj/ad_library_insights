---
name: competitor-analysis
metadata:
  version: "2.0.0"
  category: AdvertisingResearch
description: >-
  Finds what a competitor does differently from the others in its Meta ads,
  counted and tested by code, then reads its copy, creative, reach and testing.
  Use when someone asks what sets a company's ads apart, what its ads have in
  common, what to take from them, or wants the Analysis level of Ad Library
  Insights. Needs the Ad Library Insights MCP server (find_advertiser_pages,
  find_differences, count_promises, estimate_consumption, prepare_analysis,
  check_report). Runs four specialist sub-agents where the client supports them
  and a single pass otherwise. Skip for a plain list of ads (use
  ad-library-research) and for a plan for the user's own product (use
  competitor-plan).
---

# Competitor Analysis

The program collects the data and counts the differences with plain code. This
skill is the reading: what sets the company apart first, then four specialists
look at one slice each, and you join their findings into one answer backed by
evidence. A summary that would fit any advertiser is a failed
analysis.

## Workflow

1.  **Fix the scope.** One company (preferred) or one keyword, and one
    country. For a company, call `find_advertiser_pages`; if several pages
    share the name, show them and let the user pick. Do not guess the page.

2.  **Compare it with its competitors** (companies only). A fact such as "it
    offers discounts" says little when everyone does. Ask the user for one to
    four competitors; propose names when you know the market, but let them
    choose. Call `find_differences`. Then read the promises blind: classify
    every text of the returned sheet, without trying to guess who wrote it,
    and pass the labels to `count_promises`. If it answers `inconsistent` or
    `incomplete`, read the sheet again; never adjust labels to get a result.
    Report only rows with a status. If nothing is solid, say so: "in what can
    be counted, it does what the others do" is an answer. The comparison is
    added to the pack of the next steps by itself.

3.  **Show what it will use and get a yes.** Call `estimate_consumption` with
    level `analysis`, the number of ads (10, 20 or 50) and whether video
    stills are wanted. That number is how many of the most shown concepts
    are read (a concept is one text with every ad that carries it). The
    program opens the most shown ad of each, then the second and third ad of
    the same concepts, up to a ceiling of two ads opened for every concept
    asked. When the ceiling stops the reading the result says so: the reach
    of those concepts is then a floor. With fewer than five concepts read no
    ad can be called scaling or flagged for review: say so and offer the
    next size. Tell the user the number of concepts, the number of
    pictures, the rough size and the band (low, medium, high), and that it is
    an estimate: limits depend on their plan and model and are not counted in
    credits, so promise no percentage. Offer the cheaper setting (fewer ads,
    no stills). Continue only when they confirm.

4.  **Collect.** Call `prepare_analysis` with level `analysis`. It writes a
    pack and returns its folder. Inside: `brief.md`, `overview.md`, one data
    file per specialist, `manifest.json` and, when stills were asked for, the
    pictures in the folder `frames`. Do not paste the files into the
    conversation; pass the folder path on. If the call returns no pack, tell
    the user what it says and stop.

5.  **Read `overview.md` yourself.** It is short. It says how the rating
    works, what each verdict means, the list of ad types, and what limits this
    pack. Three lines change how everything else is read:

    -   `NO REACH IN`: reach in the country searched is not published. The
        analysis then explains what the advertiser runs and for how long, not
        how many people it reaches, and it says so in the answer.
    -   `Reach in`: for how many of the concepts the reach was read.
    -   `do not show the words searched`: a keyword search brought back ads
        that may be off topic.

6.  **Read through four lenses.**

    | Lens | Sub-agent | File | Returns |
    |---|---|---|---|
    | Copy | `ad-copy-analyst` | `copy.md` | findings, and a type per ad from the text |
    | Creative | `ad-creative-analyst` | `creative.md` and the pictures in `frames` | findings, and a type per ad from the pictures |
    | Reach and audience | `ad-reach-analyst` | `reach.md` | findings on scale, audience and localisation |
    | Testing and destinations | `ad-testing-analyst` | `testing.md` | findings on pace, survival and destinations |

    -   **With sub-agents:** start the four in parallel. Give each the pack
        folder and the language to answer in. Each reads `overview.md` and
        its own file only, and returns findings as finding, evidence,
        strength. The four specialist definitions pin sonnet where supported
        so you can focus the stronger coordinator model on synthesis.
    -   **Without sub-agents:** read `brief.md` and follow it. It holds the
        same four passes and the data in one text.

7.  **Join the findings.** Follow the
    [template](references/analysis-template.md).

    -   Lead with what the company does differently, with the two shares, then
        what goes with its most pushed ads, ordered by weight.
    -   What goes together with a wide reach is not its cause. Write "goes
        with", never "because of": the program cannot see budgets or sales.
    -   A fact two specialists confirm (the same hook in the copy that holds
        and in the start still of the most reached video) weighs more than
        one seen through a single lens. Next to each finding write which
        lenses confirm it. A fact seen through one lens stays, marked as such.
    -   Give every ad one type. When copy and creative disagree, the picture
        decides if it was looked at; otherwise keep the type from the text
        and mark it "to confirm".
    -   **Strict grounding:** every finding must cite an ad id returned by a
        specialist or written in the pack; never invent a finding or fill a gap
        without pack evidence. Keep the template's single Strength (high,
        medium, low) and Confirmed by label system—do not add extra scoring
        layers.
    -   **Optional single neutral follow-up on unresolved clashes:** only if
        two specialists squarely contradict each other on the same core ad id
        and the tension is not already explained under `Out-of-pattern ads (Annunci fuori schema)`,
        you may send at most one neutral follow-up to the single specialist
        holding that raw slice, asking it to re-check that ad id in its file
        (never prompt it to "find an error" or agree with another lens, and
        never run a four-way debate). If the clash still stands—or in
        single-pass mode without sub-agents—do not force consensus: say
        which evidence is stronger, cap Strength at Medium (or Low without
        reach), and put the open contradiction under "To test or verify, in
        order".

8.  **Check the answer against the pack before delivering.**

    -   Every number in the answer is written in a file of the pack, with
        the same meaning: people reached in the country searched are not the
        EU total, and a position by impressions is not a number of people.
    -   No conclusion rests on an ad marked `too recent to judge`.
    -   Survival or cut rates appear only if `testing.md` has the table
        under `Survival`. If it says `NOT MEASURABLE`, the answer says that
        it cannot be measured and why.
    -   A count from the table `On air now, by age` is a count of concepts,
        not of ads. That table is a photo of today: "few ads last" or
        "most are cut" is a survival claim and needs the table under
        `Survival`, however few old concepts are on air.
    -   The launch pace counts ads, not creatives and not concepts: do not
        set it against a count of concepts.
    -   A video with a single picture shows one moment of unknown position:
        write what it shows, not how the video opens.
    -   A figure that is the same for every ad (a share of 0% or 100% over
        all the texts, one audience on every ad) describes the advertiser.
        It does not tell strong ads from weak ones, so it never makes a
        finding High: write it as a description and say so.
    -   "No text in a language" is said among the texts whose language was
        recognised, with the number of ads `not recognised` next to it.
    -   "Recent" and "old" are named with their age band and its figures; a
        claim about recent ads leaves out the ones too recent to judge.
    -   The launch pace is quoted with what it was counted on. When
        `the list was read in part`, say that the real pace is higher.
    -   Anything you inferred is called a hypothesis, with the way to check it.
    -   When MCP tools are available, call `check_report` with the pack folder
        and your draft report before delivering: it is warning-only and
        non-blocking, so fix any real unknown ad id, too-recent winner slip,
        unmeasured survival percentage or competitor spend claim it flags.

9.  **State the limits** as the template asks, then stop. Offer the plan
    (`competitor-plan`) only if the user has a product of their own to apply
    this to.

## Rules

-   Every claim carries a number or a quote from the pack, with the ad id.
-   Meta publishes no spend and no sales. Scale and staying power are clues
    that an ad pays, not proof. Never state returns.
-   Reach is people reached in the country searched. Meta publishes it only
    for ads delivered in the EU or the UK. Inside one concept the ads read
    are added up; concepts are never added to each other.
-   An estimate is never written as a figure.
-   If stills were not collected, say that the creative reading rests on
    formats and copy.
-   Do not re-run the search to "check": the pack is the data for this
    analysis. A fresh search is a new, separately confirmed step.
