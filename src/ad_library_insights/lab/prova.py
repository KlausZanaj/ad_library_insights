"""The next test: how many ads, how much money is at risk, when to stop, how to read the result.

Everything is worked out in "results at break-even": the spend divided by the most one result may
cost. An ad that is exactly at break-even brings one result per unit. Ads differ from each other:
their true yield is drawn from a gamma distribution, and the results of an ad with a given yield
are Poisson. With that, the value of testing K ads and going on with the best, and the chance of
closing at a loss, are measured on seeded draws.

Two assumptions carry the plan and are always shown: the average ad breaks even, and ads differ
by about half of their average (the spread measured on 617 ads in 146 experiments, Hewitt,
Broockman, Coppock et al. 2024, which are political ads). Every result read moves the average
towards the user's own ads: those of earlier tests (``calibrate``) and those of the test itself.

One rule decides what happens after the test, in the plan and in the reading alike: go on with the
best ad when its expected cost is below the most a result may cost. The expected cost is prudent:
it blends the results of the ad with the average ad, so a lucky start does not pass for a winner.
Good earlier tests never speak for an ad: one that has cost more than the limit so far gets no money.
An expected cost below the limit is a good bet, not a certainty: when the chance of staying below it is
under ``RAISE_AT`` the reading says so (``in_steps``), and the money is better raised a little at a time.
"""
from __future__ import annotations

import bisect
import math
import random

from . import precheck

KINDS = ("product", "contact", "subscription")
SPREAD = 0.51
MEAN = 1.0
LOW_MEAN = 0.7                 # the second scenario: the average ad yields 30% less than break-even
STOP_AT = 2.5                  # break-even costs spent with no result at all
TOO_BIG = 5000                 # a budget this many times the cost of a result is a slip of the keyboard
MIN_PER_AD = 2.0               # below this an ad cannot even reach the lower stop
MAX_ADS = 6
DRAWS = 6000
ROUNDS = 4000                  # draws for the chance of being the best
RAISE_AT, DROP_AT = 0.8, 0.1
RAISE_RESULTS = 3              # while the test runs, no money moves on one or two sales
LEVEL = 1.02                   # two ads whose expected costs are this close are level
MIN_PAST_ADS, MIN_PAST_RESULTS = 5, 8
MAX_ROWS = 200
CARTS = 5                      # products in the cart without a sale before the page is to blame
PRIOR_ADS = 30                 # how many ads the general spread weighs: a few of the user's cannot tell it
PRIOR_RESULTS = 8              # how many results the general average weighs


def _positive(value, name: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return number


def max_cost(kind: str = "product", *, market: str = "", ad_fee_pct: float | None = None,
             customer_value: float | None = None, close_rate_pct: float | None = None,
             monthly_margin: float | None = None, months: float | None = None, **product) -> dict:
    """The most one result may cost in Ads Manager, for a sale, a contact or a subscription.

    * product: margin of one order after all costs (``precheck.analyze``);
    * contact: what a new customer leaves, times the share of contacts that become customers;
    * subscription: monthly margin times the months a customer stays; times the share of
      contacts that sign up when the ads collect contacts.
    """
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    if kind == "product":
        found = precheck.analyze(market=market, ad_fee_pct=ad_fee_pct, **product)
        return {"kind": kind, "result": "sale", "value": found["net_margin"], "max_cost": found["cpa_ads"],
                "ad_fee_pct": found["ad_fee_pct"]}
    if kind == "contact":
        value, rate = _positive(customer_value, "customer_value"), _positive(close_rate_pct, "close_rate_pct")
    else:
        value = _positive(monthly_margin, "monthly_margin") * _positive(months, "months")
        rate = 100.0 if close_rate_pct in (None, "") else _positive(close_rate_pct, "close_rate_pct")
    if rate > 100:
        raise ValueError("close_rate_pct cannot be above 100")
    fee = precheck.meta_ad_fee_pct(market, ad_fee_pct)
    return {"kind": kind, "result": "contact" if rate < 100 else "sale", "value": round(value, 2),
            "max_cost": round(value * rate / 100 / (1 + fee / 100), 2), "ad_fee_pct": fee}


# --- the value of a test --------------------------------------------------------------------

def _counts(shape: float, rate: float, units: float) -> list[float]:
    """Probability of 0, 1, 2... results for an ad drawn at random, given its spend in units."""
    keep = rate / (rate + units)
    out = [keep ** shape]
    total = out[0]
    most = 2000 + int(20 * units / rate * shape)          # far beyond the average, however large the spend
    while total < 1 - 1e-10 and len(out) < most:
        n = len(out)
        out.append(out[-1] * (shape + n - 1) / n * (1 - keep))
        total += out[-1]
    return out


def _average(mean: float, weight: float, units: float, results: float) -> float:
    """The average yield after some more ads: what was assumed weighs ``weight`` results."""
    return min(max((mean * weight + results) / (weight + units), 0.2), 3.0)


def _outlook(ads: int, units: float, follow: float, mean: float, spread: float, make: float,
             weight: float = PRIOR_RESULTS, assumed: float | None = None, seed: int = 11) -> dict:
    """Expected gain and chance of a loss, in break-even units. ``make`` is the cost of one ad.

    ``mean`` is the true average yield, ``assumed`` the one the reader starts from. The best ad goes
    on by the rule of ``read``, which weighs the results of the whole test.
    """
    shape = 1 / spread ** 2
    rate = shape / mean
    ladder, total = [], 0.0
    for p in _counts(shape, rate, units):
        total += p
        ladder.append(min(total, 1.0))
    after = [(shape + n) / (rate + units) for n in range(len(ladder))]
    rng = random.Random(seed)
    goes, more, ends = 0, 0.0, []
    for _ in range(DRAWS):
        found = [min(bisect.bisect_left(ladder, rng.random()), len(ladder) - 1) for _ in range(ads)]
        best, end = max(found), sum(found) - ads * units - ads * make
        if _goes_on(best, sum(found), ads, units, assumed or mean, weight, shape):
            goes += 1
            more += (after[best] - 1) * follow
            end += (rng.gammavariate(shape + best, 1 / (rate + units)) - 1) * follow
        ends.append(end)
    ends.sort()
    return {"gain": ads * units * (mean - 1) + more / DRAWS - ads * make,
            "loss": sum(end < 0 for end in ends) / DRAWS, "goes_on": goes / DRAWS,
            "worst": max(0.0, -ends[DRAWS // 20])}       # five tests in a hundred lose more than this


def _goes_on(best: float, results: float, ads: int, units: float, mean: float, weight: float, shape: float) -> bool:
    """Whether an ad with ``best`` results gets the money, when the whole test brought ``results``."""
    average = _average(mean, weight, ads * units, results)
    return best >= units and shape / average + units < shape + best


def plan(cost: float, budget: float, make_cost: float = 0.0, follow: float | None = None,
         mean: float = MEAN, spread: float = SPREAD, own_data: bool = False,
         weight: float = PRIOR_RESULTS) -> dict:
    """How many ads to test with ``budget`` when one result may cost at most ``cost``.

    ``follow`` is what will be spent on the best ad afterwards, only if the test says it is worth
    it (three times the test when not given). The number of ads is the smallest one whose expected
    gain is within five percent of the best: more ads are not free, and Meta advises against
    spreading a budget over many.
    """
    cost, budget = _positive(cost, "max_cost"), _positive(budget, "budget")
    make_cost = float(make_cost or 0)
    follow = budget * 3 if follow in (None, "") else float(follow)
    if not math.isfinite(make_cost) or make_cost < 0 or not math.isfinite(follow) or follow < 0:
        raise ValueError("make_cost and follow cannot be negative")
    units = budget / cost
    limit = min(MAX_ADS, int(units / MIN_PER_AD + 1e-9))
    base = {"max_cost": round(cost, 2), "budget": round(budget, 2), "make_cost": round(make_cost, 2),
            "follow": round(follow, 2), "minimum": round(cost * MIN_PER_AD * 2, 2),
            "assumptions": {"mean": round(mean, 2), "spread": round(spread, 2), "low_mean": round(mean * LOW_MEAN, 2),
                            "own_data": own_data}}
    if limit < 2:
        return {**base, "enough": False}
    options = []
    for ads in range(2, limit + 1):
        found = _outlook(ads, units / ads, follow / cost, mean, spread, make_cost / cost, weight)
        options.append({"ads": ads, "gain": round(found["gain"] * cost), "loss": round(found["loss"], 2),
                        "goes_on": round(found["goes_on"], 2), "worst": round(found["worst"] * cost, -1)})
    best = max(option["gain"] for option in options)
    chosen = next(o for o in options if o["gain"] >= best - max(abs(best) * 0.05, cost * 0.1))
    ads = chosen["ads"]
    low = _outlook(ads, units / ads, follow / cost, mean * LOW_MEAN, spread, make_cost / cost, weight, mean)
    per_ad = budget / ads
    stop = min(cost * STOP_AT, per_ad)
    shape, each = 1 / spread ** 2, per_ad / cost
    needs = next(n for n in range(1, 10 ** 6) if _goes_on(n, n + (ads - 1) * each * mean, ads, each, mean, weight, shape))
    return {**base, "enough": True, "ads": ads, "per_ad": round(per_ad, 2), "stop": round(stop, 2),
            "stop_error": round(math.exp(-stop / cost), 2), "making": round(make_cost * ads, 2),
            "at_risk": round(budget + make_cost * ads, 2), "loss": chosen["loss"], "loss_low": round(low["loss"], 2),
            "goes_on": chosen["goes_on"], "worst": chosen["worst"],
            "needs": needs,                              # results that make it go on when the others do as assumed
            "gain": chosen["gain"], "worth": chosen["gain"] > 0, "options": options}


# --- reading the result ---------------------------------------------------------------------

def _above(shape: float, x: float) -> float:
    """P(G > x) for a gamma variable of that shape and rate one."""
    if x <= 0:
        return 1.0
    log_front = shape * math.log(x) - x - math.lgamma(shape)
    if x < shape + 1:
        term = total = 1 / shape
        n = shape
        while term > total * 1e-12:
            n += 1
            term *= x / n
            total += term
        return max(0.0, min(1.0, 1 - total * math.exp(log_front)))
    b = x + 1 - shape
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - shape)
        b += 2
        d = an * d + b
        d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = b + an / c
        c = c if abs(c) > 1e-300 else 1e-300
        step = d * c
        h *= step
        if abs(step - 1) < 1e-12:
            break
    return max(0.0, min(1.0, math.exp(log_front) * h))


def _pays(row: dict, cost: float) -> bool:
    """The rule of the plan: worth more money when neither the expected cost nor the cost so far is above the limit."""
    return row["expected"] < cost and row["results"] >= row["spend"] / cost


def in_steps(over: bool, rows: list[dict]) -> bool:
    """Whether the money goes to an ad that is a good bet and not a sure one."""
    return bool(over) and any(row["verdict"] == "raise" and row["beats"] < RAISE_AT for row in rows)


def read(rows: list[dict], cost: float, mean: float = MEAN, spread: float = SPREAD,
         planned: float | None = None, missing: int = 0, weight: float = PRIOR_RESULTS) -> dict:
    """What the results of a test allow one to say, ad by ad.

    ``mean`` and ``weight`` are what earlier tests taught (``calibrate``). The results of this test move
    that average too: when all the others fail, the best ad needs more to be believed.
    Rows are ``{"name", "spend", "results"}`` with an optional ``add_to_cart``. ``beats`` is the
    chance that the ad really brings results below the maximum cost, ``best`` the chance that it
    is the best of the group, ``expected`` the prudent cost of its next results. ``planned`` is the
    spend per ad of the plan: an ad that has reached it and does not pay is stopped at once, and when
    every ad has reached it the test is over and nothing waits.
    ``missing`` is how many ads of the plan have no results yet: while there are any it is not over.
    Verdicts: raise, keep, stop, check, wait. "check" is an ad to stop like "stop", whose public
    puts products in the cart and does not buy: the page needs a look. After the test the money of the plan goes to the best
    ad, or to those level with it; one that also pays but is not the best is kept on as it is.
    ``in_steps`` is true when the test is over and an ad that gets the money has less than eight
    chances in ten of staying under the maximum cost: raise it little by little.
    """
    cost = _positive(cost, "max_cost")
    shape, clean = 1 / spread ** 2, []
    stop = round(min(STOP_AT * cost, float(planned or math.inf)), 2)     # as the sheet writes it
    for number, row in enumerate(rows, start=1):
        spend, results = float(row.get("spend") or 0), float(row.get("results") or 0)
        if not (math.isfinite(spend) and math.isfinite(results)) or spend < 0 or results < 0:
            raise ValueError("spend and results cannot be negative")
        if results and not spend:
            raise ValueError("an ad with results needs its spend")
        cart = row.get("add_to_cart")
        clean.append({"name": str(row.get("name") or f"{number}")[:120], "spend": round(spend, 2), "results": results,
                      "add_to_cart": None if cart in (None, "") else float(cart)})
    clean = [row for row in clean if row["spend"] > 0]
    if not clean:
        raise ValueError("no ad with a spend to read")
    if len(clean) > MAX_ROWS:                            # never read a part in silence: the best ad may be in the rest
        raise ValueError(f"at most {MAX_ROWS} ads can be read together: send only those of the test")
    mean = _average(mean, weight, sum(row["spend"] for row in clean) / cost, sum(row["results"] for row in clean))
    rate = shape / mean
    rng = random.Random(11)
    draws = [0] * len(clean)
    after = [(shape + row["results"], rate + row["spend"] / cost) for row in clean]
    rounds = ROUNDS if len(clean) <= 12 else ROUNDS // 4
    for _ in range(rounds):
        values = [rng.gammavariate(a, 1 / b) for a, b in after]
        draws[values.index(max(values))] += 1
    for row, (a, b), won in zip(clean, after, draws):
        units = row["spend"] / cost
        row["cost"] = round(row["spend"] / row["results"], 2) if row["results"] else None
        row["beats"] = round(_above(a, b), 2)
        row["best"] = round(won / rounds, 2) if len(clean) > 1 else None
        row["expected"] = round(cost * b / a, 2)
        if not row["results"] and row["spend"] >= stop:
            row["verdict"] = "check" if (row["add_to_cart"] or 0) >= CARTS else "stop"
        elif row["beats"] >= RAISE_AT and row["results"] >= max(units, RAISE_RESULTS):
            row["verdict"] = "raise"
        elif (row["beats"] <= DROP_AT and units >= MIN_PER_AD) or (planned and row["spend"] >= planned * 0.9 and not _pays(row, cost)):
            row["verdict"] = "stop"
        else:
            row["verdict"] = "wait"
        row["to_stop"] = round(max(0.0, stop - row["spend"]), 2) if not row["results"] else None
    clean.sort(key=lambda row: (row["expected"], -(row["best"] or 0)))
    over = bool(planned) and not missing and all(row["spend"] >= planned * 0.9 or row["verdict"] in ("stop", "check") for row in clean)
    if over:                                             # the rule of the plan: the best goes on if it pays
        running = [row for row in clean if row["verdict"] in ("raise", "wait")]
        pays = [row for row in running if _pays(row, cost)]
        for row in running:
            row["verdict"] = "stop" if row not in pays else "raise" if row["expected"] <= pays[0]["expected"] * LEVEL else "keep"
    clean.sort(key=lambda row: row["verdict"] in ("stop", "check"))
    verdicts = [row["verdict"] for row in clean]
    if missing:
        now = "missing"
    elif "raise" in verdicts:
        now = "raise" if not over else "level" if verdicts.count("raise") > 1 else "over"
    elif {"wait", "keep"} & set(verdicts):
        now = "wait"
    else:                                                # the page is to blame when carts are many and hardly anyone bought
        carts = sum(row["add_to_cart"] or 0 for row in clean)
        now = "check" if carts >= CARTS and sum(row["results"] for row in clean) <= carts * 0.05 else "stop"
    spend, results = sum(r["spend"] for r in clean), sum(r["results"] for r in clean)
    return {"max_cost": round(cost, 2), "ads": clean, "over": over, "in_steps": in_steps(over, clean), "next": now, "missing": missing, "spend": round(spend, 2), "results": results,
            "balance": round(results * cost - spend, 2), "leader": clean[0]["name"], "sure": clean[0]["best"],
            "assumptions": {"mean": round(mean, 2), "spread": round(spread, 2)}}


def calibrate(units: list[tuple[float, float]]) -> dict:
    """Average yield and spread of the user's own ads, from ``(spend / max cost, results)`` pairs.

    The average moves from the general one a little with every result: the general one weighs as much
    as eight. The spread needs at least five ads and eight results, found by the method of moments
    for Poisson counts with unequal exposure, and moves slowly: five ads often look alike by chance,
    and a spread too small would make the results of a new ad count for almost nothing.
    """
    used = [(float(t), float(v)) for t, v in units if t and t > 0]
    results = sum(v for _, v in used)
    total = sum(t for t, _ in used)
    raw = results / total if total else None
    spread = SPREAD
    if len(used) >= MIN_PAST_ADS and results >= MIN_PAST_RESULTS:
        scatter = sum(t * (v / t - raw) ** 2 for t, v in used)
        room = total - sum(t * t for t, _ in used) / total
        variance = max(0.0, (scatter - (len(used) - 1) * raw) / room) if room > 0 else 0.0
        own = len(used) - 1
        spread = math.sqrt((PRIOR_ADS * SPREAD ** 2 + own * variance / raw ** 2) / (PRIOR_ADS + own))
    return {"mean": round(_average(MEAN, PRIOR_RESULTS, total, results), 3), "spread": round(min(max(spread, 0.2), 1.5), 2),
            "weight": round(PRIOR_RESULTS + total, 2), "own_data": bool(used), "ads": len(used), "results": results,
            "past": round(raw, 2) if total else None}              # what they really yielded
