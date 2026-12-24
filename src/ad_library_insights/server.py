"""MCP server: competitor ad research on the public Meta Ad Library."""
from __future__ import annotations

import asyncio
import socket
import threading
import webbrowser
from pathlib import Path

from fastmcp import FastMCP

from . import (breakeven, briefs, compare, confronto, consumption, history, mcp_app, media, project, prossima, quaderno,
               report, service, video)
from .client import AdLibraryClient, default_client, normalise_country
from .lab import audit, precheck, ritmo

mcp = FastMCP(
    name="Ad Library Insights",
    instructions=(
        "Research competitor ads in the public Meta Ad Library for any keyword, advertiser "
        "and country. Ads are grouped one per concept and rated on scale (people reached per day, or "
        "impression position where reach is not published), staying power and creative investment, "
        "each rating with a reliability level and a plain verdict, "
        "the best ads can be broken down into hook, promise, proof and CTA, and everything "
        "can be exported to Markdown and CSV. A whole advertiser can be analysed by page: "
        "find_advertiser_pages lists the pages matching a name, analyze_company loads every "
        "active ad of the chosen page. Reach and audience are read from the detail view of the "
        "top-ranked ads only (deep_ads); Meta publishes them for ads delivered in the European "
        "Union or the United Kingdom, so say plainly when an ad has none. No spend or sales data "
        "exists for commercial ads: longevity is a proxy, say so when reporting. Searches are "
        "saved locally and what_changed compares the last two of the same keyword or page. For an "
        "Analysis or Plan, show estimate_consumption first, then prepare_analysis writes the data as "
        "files, one per specialist; a Plan needs the project card (get_project, save_project). "
        "find_differences says what a page does that its competitors do not, counted and tested by code; "
        "plan_test and read_test size the user's next test and read its results: use their figures as they "
        "are, never your own. Single video "
        "ads can be inspected on demand with inspect_video (one ad_id per call). Pages are "
        "cached for six hours and requests are spaced out, so a call can take a few minutes. "
        "Call open_studio to open the Ad Library Studio app."
    ),
)

_client: AdLibraryClient | None = None
_web_url: str | None = None
_web_lock = threading.Lock()


def _ensure_web_url(preferred_port: int = 8765) -> str:
    """Start the local web Studio server once on 127.0.0.1 and return its URL."""
    global _web_url
    with _web_lock:
        if _web_url is not None:
            return _web_url
        import uvicorn
        from .web.app import create_app

        port: int | None = None
        for candidate in range(preferred_port, preferred_port + 20):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", candidate)) != 0:
                    port = candidate
                    break
        if port is None:
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
        server_obj = uvicorn.Server(uvicorn.Config(create_app(_get_client()), host="127.0.0.1", port=port, log_level="warning"))
        threading.Thread(target=server_obj.run, daemon=True).start()
        _web_url = f"http://127.0.0.1:{port}/"
        return _web_url


@mcp.resource(
    mcp_app.APP_URI,
    name="Ad Library Studio",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def studio_app_html() -> str:
    """Self-contained Studio HTML rendered inside MCP App hosts."""
    return mcp_app.build_studio_html()


async def _collect_for_studio(
    *,
    country: str,
    page_id: str = "",
    name: str = "",
    query: str = "",
    deep_ads: int = 10,
    use_cache: bool = True,
) -> dict:
    """Run company or keyword research and return a path-free Studio payload."""
    clean_country = normalise_country(country or "IT")
    clean_deep = max(0, min(int(deep_ads), max(consumption.DEEP_CHOICES)))
    client = _get_client()

    if page_id or name:
        result = await service.research_company(
            client, clean_country, page_id=page_id, name=name, use_cache=use_cache,
        )
        if result.get("outcome") == "choose_page" and result.get("pages"):
            logos = await asyncio.to_thread(
                lambda: [client.media.save(p.get("logo_url"), f"page_{p['page_id']}_logo") for p in result["pages"][:12]]
            )
            pages_out = []
            for idx, p in enumerate(result["pages"]):
                logo = logos[idx] if idx < len(logos) else None
                row = {k: v for k, v in p.items() if k != "logo_url"}
                row["logo"] = Path(logo).name if logo else None
                pages_out.append(row)
            return {
                "ok": False,
                "view": "pages",
                "outcome": "choose_page",
                "country": clean_country,
                "name": name,
                "pages": pages_out,
                "suggested_page_id": result.get("suggested_page_id"),
            }
        mode = "company"
    else:
        result = await service.research(client, query, clean_country, use_cache=use_cache)
        mode = "keyword"

    if not result.get("ads"):
        return {"ok": False, "view": "empty", **{k: v for k, v in result.items() if k != "ads"}}

    await _deepen(result, clean_deep, False, use_cache)
    await asyncio.to_thread(media.save_ad_media, result["ads"][:50], client.media)
    params = {"mode": mode, "country": clean_country, "level": "data", "deep": clean_deep, "frames": False}
    return {"ok": True, "view": "result", "result": mcp_app.compact_result(result, params, url_prefix="")}


def _get_client() -> AdLibraryClient:
    global _client
    if _client is None:
        _client = default_client()
    return _client


def _trim(result: dict, max_results: int) -> dict:
    return {**result, "ads": result["ads"][:max(1, max_results)]}


def _progress_reporter():
    """Forward detail-reading progress to the MCP client, when it listens for it."""
    try:
        from fastmcp.server.dependencies import get_context
        context = get_context()
    except Exception:  # not inside a request, or an older FastMCP
        return None

    def report(event: dict) -> None:
        message = f"{event['done']}/{event['total']} ads read, about {event['eta_seconds']} s left"
        try:
            asyncio.ensure_future(context.report_progress(event["done"], event["total"], message))
        except Exception:
            pass

    return report


async def _deepen(result: dict, deep_ads: int, frames: bool, use_cache: bool) -> dict:
    if deep_ads > 0 and result.get("ads"):
        await service.deepen(_get_client(), result, deep_ads, frames, _progress_reporter(), use_cache)
    if result.get("ads"):       # remembered, so that what_changed has something to compare
        store = history.History()
        if result.get("active_status") != "inactive":      # what changed is told on the active ads
            result["changes"] = history.summary(store.record(history.active_only(result)))
        key = history.subject(result)["key"]
        snaps = store.snapshots(key)
        if result.get("mode") == "company":
            result["ritmo"] = ritmo.analyze(
                result["ads"],
                mode="company",
                loaded_share=service._loaded_share(result),
                snapshots=snaps,
                durata_report=result.get("durata"),
                active_status=service.listed_status(result),
                as_of=service.read_on(result),
            )
        service.refresh_structure(result, snapshots=snaps)
    return result


@mcp.tool(meta=mcp_app.INLINE_META)
async def search_ads(country: str, query: str = "", advertiser: str = "",
                     active_status: str = "active", media_type: str = "all",
                     max_results: int = 25, scroll_rounds: int = 6, wait_seconds: int = 8,
                     use_cache: bool = True, deep_ads: int = 0, frames: bool = False) -> dict:
    """Search the Ad Library and return ads rated and ranked, one per concept.

    Args:
        country: two-letter ISO code of the country the ads are delivered in, EU for the
            European Union and the United Kingdom together, or ALL.
        query: keyword(s): a product, a category, an angle. Optional if advertiser is set.
        advertiser: keep only advertisers whose name contains this text. Used as the
            search term when query is empty.
        active_status: active | inactive | all.
        media_type: all | image | meme | video | none.
        max_results: how many ranked ads to return.
        scroll_rounds: maximum scroll steps to load more ads (0 = first screen only).
        wait_seconds: longest wait for the first ads to appear.
        use_cache: set false to force a fresh fetch.
        deep_ads: read reach and audience for this many of the most shown concepts (0 = none; 10, 20
            or 50 are sensible). About three seconds per ad.
        frames: also save three still frames of each video among those ads.
    """
    try:
        result = await service.research(
            _get_client(), query, country, advertiser, active_status, media_type,
            wait_seconds, scroll_rounds, use_cache)
        await _deepen(result, deep_ads, frames, use_cache)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return _trim(result, max_results)


@mcp.tool(meta=mcp_app.MODEL_AND_APP_META)
async def find_advertiser_pages(name: str, country: str, use_cache: bool = True) -> dict:
    """List the advertiser pages the Ad Library suggests for a name.

    Returns each page with its id, followers and category, most followed first, and
    the likeliest match. When several pages share a name, show them and let the user
    choose before calling analyze_company.
    """
    try:
        return await service.find_pages(_get_client(), name, country, use_cache)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool(meta=mcp_app.INLINE_META)
async def analyze_company(country: str, page_id: str = "", name: str = "", deep_ads: int = 10,
                          frames: bool = False, max_results: int = 25,
                          active_status: str = "active", scroll_rounds: int = 40,
                          use_cache: bool = True) -> dict:
    """Load the ads of one advertiser page, rank them and compute their signals.

    Args:
        country: two-letter ISO code of the country the ads are delivered in, or EU for the
            European Union and the United Kingdom together.
        page_id: numeric id of the page (from find_advertiser_pages).
        name: advertiser name, used when page_id is empty. If several pages match,
            the result has outcome "choose_page" and lists them; nothing is loaded.
        deep_ads: read reach and audience for this many of the most shown concepts (0, 10, 20, 50).
            A concept is one text with every ad that carries it. Up to two ads are opened for
            every concept asked; `deep` in the result says how many concepts were read and
            whether that ceiling stopped the reading.
        frames: also save three still frames of each video among those ads.
        max_results: how many ranked ads to return.
        active_status: active, or all to read the ended ads too: a page that stopped then shows
            what it ran, and how long its ads last can be measured.
        scroll_rounds: maximum scroll steps; 40 covers about 400 ads.

    `signals.loaded_share` says how much of the library's list was read, every ad counted once,
    and `outside_area` how many ads an EU search left out because they ran elsewhere.
    The result carries "signals" (format mix, launches per week, languages, buttons,
    destinations, copy patterns, reach and audience summaries) and, per ad, the rating
    with its parts, reliability and verdict, reach, audience and chosen locations.
    """
    try:
        result = await service.research_company(_get_client(), country, page_id, name,
                                                active_status, scroll_rounds, use_cache=use_cache)
        if "ads" not in result:
            return result
        await _deepen(result, deep_ads, frames, use_cache)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return _trim(result, max_results)


@mcp.tool(meta=mcp_app.INLINE_META)
async def compare_companies(country: str, page_id_a: str, page_id_b: str, deep_ads: int = 10,
                            top_ads: int = 5, use_cache: bool = True) -> dict:
    """Two advertiser pages side by side on the same numbers, computed by code.

    Loads every active ad of both pages in one country and lines up active ads,
    launch pace, formats, copy, reach and audience (for the top `deep_ads` of each),
    platforms, buttons and destinations, with the differences worth noting. It names
    no winner: the Ad Library shows no spend and no sales.

    Args:
        page_id_a, page_id_b: numeric page ids, from find_advertiser_pages.
        deep_ads: read reach and audience for this many of the most shown concepts of each page.
        top_ads: how many of each page's best ads to return.
    """
    if page_id_a.strip() == page_id_b.strip():
        return {"ok": False, "error": "pass two different pages"}
    try:
        sides = []
        for page_id in (page_id_a, page_id_b):
            result = await service.research_company(_get_client(), country, page_id, use_cache=use_cache)
            if not result.get("ads"):
                return {k: v for k, v in result.items() if k != "ads"}
            sides.append(await _deepen(result, deep_ads, False, use_cache))
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, **compare.compare(*sides),
            "top_ads": {key: side["ads"][:max(1, top_ads)] for key, side in zip("ab", sides)}}


@mcp.tool(meta=mcp_app.MODEL_AND_APP_META)
def estimate_consumption(level: str, ads: int = 10, frames: bool = False) -> dict:
    """Rough size of an Analysis or Plan before any data is collected.

    Show this to the user and let them confirm, or lower the number of ads or turn
    stills off, before calling prepare_analysis. It is an estimate: limits depend on
    the plan and model and are not counted in credits, so promise no percentage.

    Args:
        level: data | analysis | plan. Data uses no assistant at all.
        ads: how many top-ranked ads are analysed (10, 20 or 50).
        frames: whether three stills per video of the ten best ads are looked at.
    """
    try:
        return {"ok": True, **consumption.estimate(level, ads, frames)}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool(meta=mcp_app.MODEL_AND_APP_META)
def get_project() -> dict:
    """The user's saved project card (what they sell, what a sale leaves, market, test budget).

    The Plan level is written for this project. If "project" is null, ask the user
    for what save_project needs once and store it with save_project before preparing a plan.
    """
    return {"ok": True, "project": project.load()}


@mcp.tool(meta=mcp_app.MODEL_AND_APP_META)
def save_project(product: str, market: str, price: float | None = None, product_cost: float | None = None,
                 goal: str = "", main_problem: str = "", kind: str = "product",
                 customer_value: float | None = None, close_rate_pct: float | None = None,
                 monthly_margin: float | None = None, months: float | None = None,
                 test_budget: float | None = None, make_cost: float | None = None, follow: float | None = None,
                 vat_pct: float | None = None,
                 shipping_cost: float | None = None, payment_fee_pct: float | None = None,
                 payment_fee_fixed: float | None = None, return_rate_pct: float | None = None,
                 other_costs: float | None = None, ad_fee_pct: float | None = None) -> dict:
    """Store the user's project card on this machine. It is asked once and reused.

    Args:
        product: what the user sells.
        market: two-letter ISO code of the country they sell in.
        kind: product (sold online) | contact (contacts that become customers) | subscription.
        price, product_cost: for a product, selling price and cost per order.
        customer_value, close_rate_pct: for contacts, what a new customer leaves and the share of
            contacts that become customers.
        monthly_margin, months: for a subscription, what a subscriber leaves each month and how long
            they stay; add close_rate_pct when the ads collect contacts.
        test_budget, make_cost, follow: money for the next test, cost of making one ad, and what will
            be spent afterwards on the best ad.
        goal: optional, what they want to reach.
        main_problem: optional, e.g. high cost per purchase, too few creatives, low reach.
        vat_pct: VAT percentage included in price. When missing, the standard rate of the country is used:
            ask for it when the product has a reduced rate, and send 0 when the price is without VAT.
        shipping_cost: optional per-order shipping cost.
        payment_fee_pct: optional payment gateway percentage fee.
        payment_fee_fixed: optional fixed payment fee per order.
        return_rate_pct: optional product return rate percentage.
        other_costs: optional other per-order variable costs.
        ad_fee_pct: optional override for Meta market ad-spend fee percentage.
    """
    existing = project.load() or {}
    payload: dict = {
        "kind": kind,
        "product": product,
        "market": market,
        "goal": goal,
        "main_problem": main_problem,
    }
    optional = {
        "price": price,
        "product_cost": product_cost,
        "customer_value": customer_value,
        "close_rate_pct": close_rate_pct,
        "monthly_margin": monthly_margin,
        "months": months,
        "test_budget": test_budget,
        "make_cost": make_cost,
        "follow": follow,
        "vat_pct": vat_pct,
        "shipping_cost": shipping_cost,
        "payment_fee_pct": payment_fee_pct,
        "payment_fee_fixed": payment_fee_fixed,
        "return_rate_pct": return_rate_pct,
        "other_costs": other_costs,
        "ad_fee_pct": ad_fee_pct,
    }
    for key, val in optional.items():
        if val is not None:
            payload[key] = val
        elif key in existing:
            payload[key] = existing[key]
    card, errors = project.save(payload)
    if errors:
        return {"ok": False, "errors": errors}
    return {"ok": True, "project": card, "numbers": briefs.test_numbers(card, known=quaderno.learned(card=card))}


@mcp.tool
async def prepare_analysis(country: str, level: str = "analysis", page_id: str = "", query: str = "",
                           ads: int = 10, frames: bool = False, language: str = "en",
                           use_cache: bool = True, active_status: str = "active") -> dict:
    """Collect the data for an Analysis or Plan and write it as a pack of files.

    Plain code does the collecting: the ranked ads of a page (page_id) or keyword
    (query), reach and audience of the top `ads`, thumbnails, and with `frames` three
    stills per video. The result is a folder with brief.md (everything in one text,
    for a single pass) and one data file per specialist: overview, copy, creative,
    reach, testing, plus project for a plan and differences when find_differences was
    called for the page before. Read only the files a task needs.

    A plan needs the project card (see get_project): without it this returns
    outcome "project_required" and writes nothing.

    Args:
        level: analysis | plan.
        ads: how many of the most shown concepts are read and go into the pack (10, 20 or
            50). A concept is one text with every ad that carries it. Its most shown ad is
            opened, then its second and third while the ceiling of two ads opened per
            concept asked allows; the pack says for how many concepts the reach was read
            and, next to each figure, how many of its ads were opened.
        frames: also save and list video stills of the ten best ads.
        language: language of the instructions in brief.md (en or it).
        active_status: active | inactive | all (for company pages; "all" loads ended ads for Durata).
    """
    if level not in briefs.LEVELS:
        return {"ok": False, "error": "level must be analysis or plan"}
    card = project.load()
    if level == "plan" and not card:
        return {"ok": False, "outcome": "project_required",
                "note": "Ask the user what they sell, what one sale or customer leaves them, the market and "
                        "the money for the test, store them with save_project, then call this again."}
    try:
        if page_id:
            if active_status not in ("active", "inactive", "all"):
                raise ValueError("active_status must be active, inactive or all")
            result = await service.research_company(_get_client(), country, page_id,
                                                    active_status=active_status, use_cache=use_cache)
        else:
            result = await service.research(_get_client(), query, country,
                                            active_status=active_status, use_cache=use_cache)
        if not result.get("ads"):
            return {k: v for k, v in result.items() if k != "ads"}
        await _deepen(result, ads, frames, use_cache)
        compared = confronto.Companies().report(result["country"], page_id) if page_id.isdigit() else None
        made = briefs.prepare(level, result, ads, frames, card, language, differences=compared,
                              known=quaderno.learned(card=card))
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    made.pop("text")
    return {"ok": True, "subject": result.get("page", {}).get("name") or result.get("query"),
            "country": result["country"], **made,
            "reach_read": result.get("deep", {}).get("with_reach", 0)}


@mcp.tool
async def find_differences(country: str, page_id: str, rival_page_ids: list[str], blind_sheet: bool = True,
                           use_cache: bool = True) -> dict:
    """What a page does in its ads that its competitors do not, counted and tested by code.

    Loads the recent ads (active and ended) of the page and of one to four competitors, one
    page load each, and compares eleven traits of the texts and formats. `rows` with status
    "more" or "less" are solid differences (exact test on families of texts, corrected for
    all the traits checked, 15 points or more against every competitor); "some" differs only
    from the competitors listed in `apart`; "common" is what everyone does, "free" what nobody does. A row with no status is not a difference: do not
    report it as one. Nothing here proves that a trait sells.

    With `blind_sheet` the result also carries `sheet`: the texts shuffled and without names,
    to classify by promise. Classify them without trying to guess who wrote them, then pass
    the labels to count_promises.

    Args:
        rival_page_ids: numeric ids of one to four competitors, from find_advertiser_pages. The
            user chooses them: propose names, do not decide alone.
    """
    try:
        asked = confronto.request({"country": country, "page_id": page_id, "rivals": rival_page_ids})
        store = confronto.Companies()
        found, _ = await confronto.compare(_get_client(), store, asked["country"], asked["page_id"], asked["rivals"],
                                           use_cache=use_cache)
        if not found["measurable"]:
            return {"ok": False, **found}
        sheet = confronto.blind_sheet(store, asked["country"], asked["page_id"])[1] if blind_sheet else None
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, **found, "table": confronto.markdown(found), "sheet": sheet}


@mcp.tool
def count_promises(country: str, page_id: str, labels: dict) -> dict:
    """Count the promises read on the blind sheet of find_differences and test the differences.

    Refused when more than a tenth of the texts is missing, or when the texts that appear twice
    got different answers too often: read them again with more care, do not adjust the labels.

    Args:
        labels: every code of the sheet with one promise, or two of equal weight, for example
            {"T001": ["save_money"], "T002": ["none"]}.
    """
    try:
        found = confronto.add_promises(confronto.Companies(), country, page_id, labels)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": found["measurable"], **found}


@mcp.tool
def plan_test(budget: float | None = None, make_cost: float | None = None, follow: float | None = None,
              ads: list[dict] | None = None, name: str = "", save: bool = False, restart: bool = False) -> dict:
    """The user's next test: how many ads, how much each, when to stop, the money at risk.

    Works on the saved project card (save_project). The number of ads is the smallest whose
    expected gain is within five percent of the best. Report the figures as they are, with their
    two assumptions, and say that they are estimates. "enough": false means that the budget
    cannot compare two ads: give the minimum.

    Args:
        budget, make_cost, follow: replace the figures of the card for this call.
        ads: with save, what each ad tries: {"name": str, "changes": str}.
        save: write the test in the user's notebook, so that read_test can read its results.
        restart: only when the user says that the offer, the price or the page has changed since the
            earlier tests of this product: from now on they no longer count.
    """
    card = project.load()
    if not card:
        return {"ok": False, "outcome": "project_required", "note": "Call save_project first."}
    if restart:
        prossima.restart(card)
    given = {"test_budget": budget, "make_cost": make_cost, "follow": follow}
    card = {**card, **{key: value for key, value in given.items() if value is not None}}
    return prossima.start(card, ads, name) if save else prossima.preview(card)


@mcp.tool
def read_test(test_id: str = "", ads: list[dict] | None = None, csv_path: str = "") -> dict:
    """Read the results of a planned test: raise, wait or stop, ad by ad, with the odds.

    When the test is over, "raise" goes to the best ad and "keep" to one that also pays but is not the best.
    "in_steps" true means that this ad is a good bet and not a sure one: give its chance ("beats") and
    say to raise the spend little by little, checking the cost.

    While "missing" is above 0 some planned ads have no results and the test is not over; send an ad
    that never ran with a spend of 0.

    Called without arguments it lists the saved tests. "beats" is the chance that an ad really
    stays under the most a result may cost, "best" the chance that it is the best of the group.
    The figures are stored and move the general assumptions of plan_test for the same product
    towards the user's own ("learned" in the answer).

    A CSV may hold other campaigns. When its names do not cover the planned ads, nothing is read: the
    answer is error "choose" with the rows; call again with ads set to the rows that belong to the test.
    A row with a spend and no results counts as missing: send 0 when there were none. The answer says
    in test.column where the results of a file come from; with error "column" the file has none.

    Args:
        ads: rows like {"name": str, "spend": number, "results": number, "add_to_cart": number}.
        csv_path: alternatively, an Ads Manager CSV export to read the rows from.
    """
    try:
        if not test_id:
            return prossima.notebook()
        text = Path(csv_path).read_text(encoding="utf-8-sig") if csv_path else ""
        return prossima.finish(test_id, ads, text)
    except (ValueError, TypeError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool(meta=mcp_app.MODEL_AND_APP_META)
def what_changed(country: str = "", query: str = "", page_id: str = "") -> dict:
    """New, stopped and changed ads since the previous search of a keyword or company.

    Every search_ads and analyze_company call is saved on this machine; this compares
    the last two saved searches of the same keyword (query) or page (page_id) in a
    country. For company pages with at least two searches, it also returns `ritmo`
    (STA/LTA launch pace, format CUSUM drift, Little's Law balance). Call with no
    arguments to list what has been searched so far. To look for changes now, run the
    search again with use_cache false, then call this.
    """
    store = history.History()
    if not (query or page_id):
        return {"ok": True, "searches": store.subjects()}
    key = (f"company:{country.strip().upper()}:{page_id.strip()}" if page_id
           else f"keyword:{country.strip().upper()}:{query.strip().casefold()}")
    return {"ok": True, **store.changes(key)}


@mcp.tool
async def scrape_library_url(url: str, max_results: int = 25, scroll_rounds: int = 6,
                             wait_seconds: int = 8, use_cache: bool = True) -> dict:
    """Fetch an Ad Library URL you already have (any filters) and rank its ads."""
    try:
        fetch = await _get_client().fetch(url, wait_seconds, scroll_rounds, use_cache)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return _trim(service.assemble(fetch, query=url, country=""), max_results)


@mcp.tool
async def analyze_top_ads(country: str, query: str = "", advertiser: str = "", top_n: int = 10,
                          active_status: str = "active", use_cache: bool = True) -> dict:
    """Break the top-ranked ads into hook, promise, proof and CTA, with shared patterns.

    Same search arguments as search_ads. The breakdown is rule-based: treat it as a
    first pass to refine by reading the copy.
    """
    try:
        result = await service.research(_get_client(), query, country, advertiser,
                                        active_status, use_cache=use_cache)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not result["ads"]:
        return {k: v for k, v in result.items() if k != "ads"}
    return {"ok": True, "query": result["query"], "country": result["country"],
            "url": result["url"], **service.copy_report(result, top_n)}


@mcp.tool
async def export_report(country: str, output_dir: str, query: str = "", advertiser: str = "",
                        top_n: int = 10, formats: list[str] | None = None,
                        active_status: str = "active", use_cache: bool = True) -> dict:
    """Write a Markdown brief and/or a CSV of the ranked ads to output_dir.

    Args:
        formats: any of "markdown", "csv" (default: both).
    """
    try:
        result = await service.research(_get_client(), query, country, advertiser,
                                        active_status, use_cache=use_cache)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not result["ads"]:
        return {k: v for k, v in result.items() if k != "ads"}
    files = report.write_report(result, service.copy_report(result, top_n), output_dir, top_n,
                                tuple(formats or ("markdown", "csv")))
    return {"ok": True, "files": files, "distinct_ads": result["distinct_ads"],
            "advertisers": len(result["advertisers"])}


@mcp.tool(meta=mcp_app.MODEL_AND_APP_META)
def check_breakeven_cpa(price: float, product_cost: float = 0, shipping_cost: float = 0,
                        payment_fee_pct: float = 0, payment_fee_fixed: float = 0,
                        other_costs: float = 0, multiplier: float = 2.5,
                        ads: list[dict] | None = None, csv_path: str = "") -> dict:
    """Compute break-even CPA and flag ads to cut.

    An ad is flagged "cut" once it has spent `multiplier` times the break-even CPA
    (2-3 is the usual range) with no add to cart and no purchase.

    Args:
        ads: rows like {"name": str, "spend": number, "add_to_cart": number, "purchases": number}.
        csv_path: alternatively, an Ads Manager CSV export to read the rows from.
    """
    try:
        cpa = breakeven.breakeven_cpa(price, product_cost, shipping_cost, payment_fee_pct,
                                      payment_fee_fixed, other_costs)
        rows = breakeven.load_ads_csv(csv_path) if csv_path else (ads or [])
        judged = breakeven.evaluate_ads(rows, cpa, multiplier) if rows else []
    except (ValueError, OSError, RuntimeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "breakeven_cpa": cpa, "cut_threshold": round(cpa * multiplier, 2),
            "multiplier": multiplier, "to_cut": [r["name"] for r in judged if r["verdict"] == "cut"],
            "ads": judged}


@mcp.tool
def check_report(pack_folder: str, report_text: str = "", report_path: str = "") -> dict:
    """Audit a draft Markdown report against the pack manifest without blocking delivery.

    Warning-only deterministic checks: flags unknown ad IDs, too-recent ads cited as
    winners without caveat, mismatched Level 3 project numbers, reach claims when
    NO REACH IN applies, unmeasured survival percentages, or competitor spend/profit claims.
    """
    try:
        return audit.check_report(pack_folder, report_text, report_path=report_path or None)
    except (ValueError, OSError, RuntimeError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool(meta=mcp_app.MODEL_AND_APP_META)
async def inspect_video(ad_id: str, pack_folder: str = "", transcribe: bool = False,
                        whisper_model: str = "base", language: str = "",
                        use_cache: bool = True) -> dict:
    """Deep on-demand visual and optional audio inspection for a single video ad.

    Extracts hook-first timestamps into two contact sheets (hook_sheet.jpg and
    body_sheet.jpg) plus individual frames, exact aspect ratio and duration, and
    optionally local offline Whisper speech transcription when ``.[video]`` extras
    and the local model are installed. Accepts one numeric ad_id per call only.

    Args:
        ad_id: numeric Meta Ad Library ID of a single video ad.
        pack_folder: optional analysis or plan pack folder to pull ad copy and context from.
        transcribe: set true to run optional local offline Whisper speech transcription.
        whisper_model: tiny | base | small | medium (default: base).
        language: optional ISO language code for Whisper (e.g. it, en); empty auto-detects.
        use_cache: set false to re-capture frames and re-run inspection.
    """
    try:
        return await video.inspect_video(
            ad_id,
            pack_folder=pack_folder or None,
            transcribe=transcribe,
            whisper_model=whisper_model,
            language=language or None,
            use_cache=use_cache,
        )
    except (ValueError, OSError, RuntimeError) as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool(meta=mcp_app.PANE_META)
async def open_studio(
    country: str = "IT",
    name: str = "",
    page_id: str = "",
    query: str = "",
    deep_ads: int = 10,
    open_browser: bool = False,
) -> dict:
    """Open the Ad Library Studio app inside the assistant or local browser.

    Called with empty arguments, returns saved subjects, product card and defaults for the
    home screen. With ``page_id``, ``name`` or ``query``, collects data and preloads the
    Studio directly. With ``open_browser=True``, opens the local browser Studio URL.
    """
    try:
        clean_country = normalise_country(country or "IT")
        if open_browser:
            url = _ensure_web_url()
            webbrowser.open(url)
            return {"ok": True, "view": "browser", "studio_url": url}
        if page_id or name or query:
            return await _collect_for_studio(
                country=clean_country, page_id=page_id, name=name, query=query, deep_ads=deep_ads,
            )
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "view": "home",
        "country": clean_country,
        "project": project.load(),
        "deep_choices": list(consumption.DEEP_CHOICES),
        "subjects": history.History().subjects()[:12],
    }


@mcp.tool(meta=mcp_app.APP_ONLY_META)
async def app_studio_action(action: str, payload: dict | None = None) -> dict:
    """App-only backend endpoint called by the embedded ui:// Studio iframe."""
    data = payload if isinstance(payload, dict) else {}
    client = _get_client()
    try:
        if action == "state":
            return {
                "ok": True,
                "project": project.load(),
                "deep_choices": list(consumption.DEEP_CHOICES),
                "subjects": history.History().subjects()[:12],
            }
        if action == "pages":
            clean_name = (data.get("name") or "").strip()
            clean_country = normalise_country(data.get("country") or "IT")
            if not clean_name:
                raise ValueError("name must not be empty")
            found = await service.find_pages(client, clean_name, clean_country)
            logos = await asyncio.to_thread(
                lambda: [client.media.save(p.get("logo_url"), f"page_{p['page_id']}_logo") for p in found["pages"][:12]]
            )
            pages_out = []
            for idx, p in enumerate(found["pages"]):
                logo = logos[idx] if idx < len(logos) else None
                row = {k: v for k, v in p.items() if k != "logo_url"}
                row["logo"] = Path(logo).name if logo else None
                pages_out.append(row)
            return {**found, "pages": pages_out}
        if action in ("company", "keyword"):
            return await _collect_for_studio(
                country=data.get("country") or "IT",
                page_id=str(data.get("page_id") or "") if action == "company" else "",
                name=str(data.get("name") or "") if action == "company" else "",
                query=str(data.get("query") or "") if action == "keyword" else "",
                deep_ads=int(data.get("deep", 10)),
                use_cache=not bool(data.get("fresh")),
            )
        if action == "compare":
            clean_country = normalise_country(data.get("country") or "IT")
            page_id = str(data.get("page_id") or "").strip()
            page_id_b = str(data.get("page_id_b") or "").strip()
            if not page_id.isdigit() or not page_id_b.isdigit() or page_id_b == page_id:
                raise ValueError("page_id and page_id_b must be two different numeric page IDs")
            clean_deep = max(0, min(int(data.get("deep", 10)), max(consumption.DEEP_CHOICES)))
            use_cache = not bool(data.get("fresh"))
            first = await service.research_company(client, clean_country, page_id=page_id, use_cache=use_cache)
            second = await service.research_company(client, clean_country, page_id=page_id_b, use_cache=use_cache)
            for side in (first, second):
                if side.get("ads"):
                    await _deepen(side, clean_deep, False, use_cache)
                    await asyncio.to_thread(media.save_ad_media, side["ads"][:50], client.media)
            both = bool(first.get("ads") and second.get("ads"))
            params = {
                "mode": "compare", "country": clean_country, "level": "data",
                "deep": clean_deep, "frames": False, "page_id": page_id, "page_id_b": page_id_b,
            }
            return {
                "ok": both,
                "mode": "compare",
                "country": clean_country,
                "request": params,
                "sides": [
                    mcp_app.compact_result(first, params, url_prefix=""),
                    mcp_app.compact_result(second, params, url_prefix=""),
                ],
                "comparison": compare.compare(first, second) if both else None,
            }
        if action == "durata":
            clean_country = normalise_country(data.get("country") or "IT")
            page_id = str(data.get("page_id") or "").strip()
            if not page_id.isdigit():
                raise ValueError("page_id must be the numeric id of an advertiser page")
            window_days = int(data.get("window_days", 90))
            if window_days not in (60, 90, 120, 180):
                raise ValueError("window_days must be one of (60, 90, 120, 180)")
            snaps = history.History().snapshots(f"company:{clean_country}:{page_id}")
            return await service.analyze_durata(
                client, clean_country, page_id, window_days=window_days,
                use_cache=not bool(data.get("fresh")), snapshots=snaps,
            )
        if action == "precheck":
            return {"ok": True, **precheck.analyze(
                price=float(data["price"]),
                product_cost=float(data.get("product_cost") or 0),
                market=str(data.get("market") or ""),
                vat_pct=float(data.get("vat_pct") or 0),
                shipping_cost=float(data.get("shipping_cost") or 0),
                payment_fee_pct=float(data.get("payment_fee_pct") or 0),
                payment_fee_fixed=float(data.get("payment_fee_fixed") or 0),
                return_rate_pct=float(data.get("return_rate_pct") or 0),
                other_costs=float(data.get("other_costs") or 0),
                ad_fee_pct=float(data["ad_fee_pct"]) if data.get("ad_fee_pct") not in (None, "") else None,
            )}
        if action == "save_project":
            card, errors = project.save(data)
            return {"ok": not errors, "errors": errors, "project": card}
        if action == "rivals":
            return confronto.choices(confronto.Companies(), history.History(), normalise_country(data.get("country") or ""),
                                     str(data.get("page_id") or ""))
        if action == "differences":
            asked = confronto.request(data)
            found, _ = await confronto.compare(client, confronto.Companies(), asked["country"], asked["page_id"],
                                               asked["rivals"], use_cache=not asked["fresh"])
            return {"ok": True, **found}
        if action == "test_plan":
            return prossima.preview(data.get("card") or {})
        if action == "tests":
            return prossima.notebook()
        if action == "add_test":
            return prossima.start(data.get("card") or {}, data.get("ads") or [], str(data.get("name") or ""))
        if action == "restart_tests":
            return prossima.restart(data.get("card") or {}, test_id=str(data.get("id") or ""))
        if action == "test_results":
            return prossima.finish(str(data.get("id") or ""), data.get("rows") or [], str(data.get("csv") or ""),
                                   column=str(data.get("column") or ""), card=data.get("card"))
        if action == "changes":
            key = str(data.get("key") or "")
            found = history.History().changes(key)
            for grp in ("new", "stopped", "changed"):
                for item in found.get(grp, []):
                    raw_thumb = item.pop("thumbnail_path", None)
                    item["thumbnail"] = Path(raw_thumb).name if raw_thumb else None
            return {"ok": True, **found}
        if action == "media":
            name = str(data.get("name") or "")
            uri = mcp_app.media_data_uri(client.media.directory, name)
            return {"ok": bool(uri), "name": name, "data_uri": uri}
        if action == "video_inspect":
            ad_id = video.validate_ad_id(str(data.get("ad_id") or ""))
            res = await video.inspect_video(
                ad_id, transcribe=False, use_cache=not bool(data.get("fresh")), media_dir=client.media.directory,
            )
            staged = mcp_app.stage_video_sheets(res, ad_id, client.media.directory)
            if not staged.get("ok"):
                return staged
            hook_uri = mcp_app.media_data_uri(client.media.directory, staged["hook_sheet_name"]) if staged.get("hook_sheet_name") else None
            body_uri = mcp_app.media_data_uri(client.media.directory, staged["body_sheet_name"]) if staged.get("body_sheet_name") else None
            return {
                "ok": True,
                "ad_id": staged["ad_id"],
                "duration": staged.get("duration"),
                "width": staged.get("width"),
                "height": staged.get("height"),
                "aspect_ratio": staged.get("aspect_ratio"),
                "hook_sheet": hook_uri,
                "body_sheet": body_uri,
                "from_cache": staged.get("from_cache", False),
            }
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": False, "error": f"unknown action: {action}"}


def run() -> None:
    mcp.run(transport="stdio")
