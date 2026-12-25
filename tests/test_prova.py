"""Level 3: what a result may cost, the size of the next test, and how its results are read."""
import itertools
import json
import math
import random
from pathlib import Path

import pytest

from ad_library_insights import breakeven, briefs, project, prossima, quaderno
from ad_library_insights.lab import prova

GYM = {"kind": "contact", "product": "Gym", "customer_value": 300, "close_rate_pct": 10, "market": "DE",
       "test_budget": 375, "make_cost": 50, "follow": 3000}


# --- what a result may cost -----------------------------------------------------------

def test_max_cost_for_three_kinds_of_business():
    assert prova.max_cost("product", price=100, product_cost=40, market="DE")["max_cost"] == 60
    contact = prova.max_cost("contact", customer_value=300, close_rate_pct=10)
    assert contact["max_cost"] == 30 and contact["result"] == "contact"
    assert prova.max_cost("subscription", monthly_margin=30, months=10)["max_cost"] == 300
    assert prova.max_cost("subscription", monthly_margin=30, months=10, close_rate_pct=20)["max_cost"] == 60
    assert prova.max_cost("contact", customer_value=300, close_rate_pct=10, market="IT")["max_cost"] == 29.13     # Meta's market fee
    for bad in ({"kind": "contact", "customer_value": 300, "close_rate_pct": 120}, {"kind": "other"},
                {"kind": "contact", "customer_value": 0, "close_rate_pct": 10}):
        with pytest.raises(ValueError):
            prova.max_cost(**bad)


# --- the plan -------------------------------------------------------------------------

def test_the_chances_of_results_add_up_and_have_the_right_average():
    shape = 1 / prova.SPREAD ** 2
    chances = prova._counts(shape, shape, 3.0)
    assert sum(chances) == pytest.approx(1, abs=1e-8)
    assert sum(n * p for n, p in enumerate(chances)) == pytest.approx(3.0, abs=1e-5)


def test_expected_gain_agrees_with_a_simulation():
    """The exact sum against ads drawn one by one, with their true yield."""
    ads, units, follow, spread = 4, 3.0, 100.0, 0.5
    shape = 1 / spread ** 2
    found = prova._outlook(ads, units, follow, 1.0, spread, 0.0)
    rng, total, losses, rounds = random.Random(3), 0.0, 0, 40_000
    for _ in range(rounds):
        true = [rng.gammavariate(shape, 1 / shape) for _ in range(ads)]
        got = []
        for value in true:
            n, clock = 0, rng.expovariate(1)
            while clock < value * units:
                n, clock = n + 1, clock + rng.expovariate(1)
            got.append(n)
        best = max(range(ads), key=lambda i: got[i])
        end = sum(got) - ads * units
        average = (prova.PRIOR_RESULTS + sum(got)) / (prova.PRIOR_RESULTS + ads * units)         # the whole test speaks
        if got[best] >= units and (shape + got[best]) / (shape / average + units) > 1:
            end += (true[best] - 1) * follow
        total, losses = total + end, losses + (end < 0)
    assert found["gain"] == pytest.approx(total / rounds, abs=0.6)
    assert found["loss"] == pytest.approx(losses / rounds, abs=0.02)


def test_more_expensive_ads_mean_fewer_ads():
    counts = [prova.plan(30, 375, make, 3000)["ads"] for make in (0, 50, 200)]
    assert counts == sorted(counts, reverse=True) and counts[0] > counts[-1] == 2


def test_the_plan_of_the_gym():
    plan = prova.plan(30, 375, 50, 3000)
    assert plan["ads"] == 4 and plan["per_ad"] == 93.75 and plan["stop"] == 75 and plan["at_risk"] == 575
    assert 0.3 < plan["loss"] < 0.45 < plan["loss_low"]
    assert plan["needs"] == 4 and 0.7 < plan["goes_on"] < 0.85 and plan["worst"] > plan["at_risk"]      # the follow-up can be lost too
    assert plan["stop_error"] == round(math.exp(-2.5), 2)
    assert plan == prova.plan(30, 375, 50, 3000)                       # the same figures at every opening


def test_a_budget_too_small_is_refused_with_the_minimum():
    plan = prova.plan(30, 100)
    assert plan["enough"] is False and plan["minimum"] == 120 and "ads" not in plan
    assert prova.plan(30, 120)["ads"] == 2
    with pytest.raises(ValueError):
        prova.plan(30, 0)
    with pytest.raises(ValueError):
        prova.plan(30, 300, make_cost=-1)


def test_when_the_test_is_not_worth_it_the_plan_says_so():
    assert prova.plan(30, 375, 50, 3000)["worth"] is True
    assert prova.plan(30, 200, 400, 100)["worth"] is False


# --- the reading ----------------------------------------------------------------------

def test_gamma_tail_matches_the_poisson_sum():
    for shape, x in ((3, 2.5), (8, 12.0), (20, 9.0), (1, 0.3)):
        poisson = sum(math.exp(-x) * x ** k / math.factorial(k) for k in range(shape))
        assert prova._above(shape, x) == pytest.approx(poisson, abs=1e-10)


def test_reading_of_three_ads():
    found = prova.read([{"name": "Trainer", "spend": 90, "results": 7}, {"name": "Price", "spend": 90, "results": 2},
                        {"name": "Group", "spend": 75, "results": 0}], 30)
    by = {ad["name"]: ad for ad in found["ads"]}
    assert by["Trainer"]["verdict"] == "raise" and by["Trainer"]["cost"] == 12.86
    assert by["Price"]["verdict"] == "wait" and by["Group"]["verdict"] == "stop"
    assert found["leader"] == "Trainer" and sum(ad["best"] for ad in found["ads"]) == pytest.approx(1, abs=0.02)
    assert found["balance"] == 9 * 30 - 255


def test_the_plan_and_the_reading_follow_one_rule():
    """At the planned spend, the best ad goes on in the reading exactly when the plan supposed it would."""
    for budget in (240, 375, 900):
        plan = prova.plan(30, budget, 50, 3000)
        for top in range(12):
            rows = [{"name": "best", "spend": plan["per_ad"], "results": top}] + [
                {"name": f"n{i}", "spend": plan["per_ad"], "results": 0} for i in range(plan["ads"] - 1)]
            found = prova.read(rows, 30, planned=plan["per_ad"])
            verdicts = {ad["name"]: ad["verdict"] for ad in found["ads"]}
            assert found["over"] and "wait" not in verdicts.values()
            alone = prova._goes_on(top, top, plan["ads"], plan["per_ad"] / 30, 1.0, prova.PRIOR_RESULTS, 1 / prova.SPREAD ** 2)
            assert (verdicts["best"] == "raise") == alone, (budget, top)
            others = plan["per_ad"] / 30                                             # the others do as assumed
            assert prova._goes_on(top, top + (plan["ads"] - 1) * others, plan["ads"], others, 1.0, prova.PRIOR_RESULTS,
                                  1 / prova.SPREAD ** 2) == (top >= plan["needs"])
    early = prova.read([{"name": "a", "spend": 40, "results": 2}, {"name": "b", "spend": 40, "results": 1}], 30, planned=93.75)
    assert not early["over"] and {ad["verdict"] for ad in early["ads"]} == {"wait"}


def test_a_good_bet_is_not_called_a_certainty():
    """Four sales on 95 against a limit of 30: the expected cost is just below it, the chance is under one in two."""
    others = [{"name": f"n{i}", "spend": 95, "results": 3} for i in range(2)]
    close = prova.read([{"name": "a", "spend": 95, "results": 4}, *others], 30, planned=93.75)
    best = close["ads"][0]
    assert close["over"] and best["verdict"] == "raise" and best["expected"] < 30 and best["beats"] < prova.RAISE_AT
    assert close["in_steps"] is True
    sure = prova.read([{"name": "a", "spend": 95, "results": 12}, *others], 30, planned=93.75)
    assert sure["ads"][0]["verdict"] == "raise" and sure["ads"][0]["beats"] >= prova.RAISE_AT and sure["in_steps"] is False
    running = prova.read([{"name": "a", "spend": 40, "results": 2}, *others], 30, planned=93.75)
    assert running["over"] is False and running["in_steps"] is False
    texts = json.loads((Path(prova.__file__).parents[1] / "web/static/strings.json").read_text(encoding="utf-8"))
    assert all("{n}" in texts[lang]["tp.next.steps"] and "{most}" in texts[lang]["tp.next.steps"] for lang in ("it", "en"))


def test_a_test_read_by_an_older_version_says_it_too(tmp_path):
    rows = [{"name": "a", "spend": 95, "results": 4, "verdict": "raise", "beats": 0.46}, {"name": "b", "spend": 95, "results": 1, "verdict": "stop", "beats": 0.1}]
    old = [{"id": "1", "max_cost": 30, "over": True, "next": "over", "results": rows}, {"id": "2", "max_cost": 30, "over": False, "results": []}]
    (tmp_path / "tests.json").write_text(json.dumps(old), encoding="utf-8")
    first, second = quaderno.load(tmp_path)
    assert first["in_steps"] is True and "in_steps" not in second


def test_no_ad_is_left_out_in_silence():
    rows = [{"name": f"n{i}", "spend": 90, "results": 1} for i in range(60)] + [{"name": "winner", "spend": 90, "results": 20}]
    found = prova.read(rows, 30)
    assert len(found["ads"]) == 61 and found["leader"] == "winner"
    with pytest.raises(ValueError, match="at most"):
        prova.read(rows * 4, 30)


def test_after_the_test_an_ad_that_pays_is_never_turned_off():
    level = prova.read([{"name": "a", "spend": 94, "results": 5}, {"name": "b", "spend": 94, "results": 5},
                        {"name": "c", "spend": 94, "results": 0}], 29.13, planned=93.75)
    assert [ad["verdict"] for ad in level["ads"]] == ["raise", "raise", "stop"]          # level: both get the money
    apart = prova.read([{"name": "a", "spend": 94, "results": 8}, {"name": "b", "spend": 94, "results": 5},
                        {"name": "c", "spend": 94, "results": 2}], 29.13, planned=93.75)
    assert [ad["verdict"] for ad in apart["ads"]] == ["raise", "keep", "stop"]
    assert all((ad["expected"] < 29.13) == (ad["verdict"] != "stop") for ad in apart["ads"])


@pytest.mark.parametrize("typed,number", [
    ("3.000", 3000), ("3,000", 3000), ("1.250", 1250), ("1.500,50", 1500.5), ("1,500.50", 1500.5), ("375 €", 375),
    ("€ 93,75", 93.75), ("93.75", 93.75), ("1.250.000", 1250000), ("0.125", 0.125), ("1250.5", 1250.5), ("12,5 %", 12.5),
    (12.5, 12.5), ("abc", None), ("1.2.3", None), ("1.50,2", None), ("", None), (True, None), (float("nan"), None)])
def test_one_reader_for_every_figure(typed, number):
    from ad_library_insights import amounts, breakeven, project
    assert amounts.read(typed) == number
    if isinstance(typed, str) and number is not None:
        assert breakeven._number(typed) == number                                          # the Ads Manager file
        card, errors = project.clean({"kind": "contact", "product": "x", "market": "IT", "customer_value": typed, "close_rate_pct": 10})
        assert not errors and card["customer_value"] == number                             # the sheet


def test_results_are_read_as_typed_and_a_doubt_is_reported(tmp_path):
    from ad_library_insights import prossima
    card = {"kind": "contact", "product": "Course", "market": "IT", "customer_value": "300", "close_rate_pct": "10",
            "test_budget": "2.500", "make_cost": "50 €", "follow": "3.000"}
    seen = prossima.preview(card, tmp_path)
    assert seen["read"]["follow"] == 3000 and seen["plan"]["budget"] == 2500
    test = prossima.start(card, home=tmp_path)["test"]
    found = prossima.finish(test["id"], [{"name": "a", "spend": "1.250", "results": "4"}, {"name": "b", "spend": "93,75 €", "results": "3"}], home=tmp_path)
    ads = {ad["name"]: ad for ad in found["ads"]}
    assert ads["a"]["cost"] == 312.5 and ads["a"]["verdict"] == "stop" and ads["b"]["spend"] == 93.75
    assert prossima.finish(test["id"], [{"name": "a", "spend": "12x", "results": "4"}], home=tmp_path) == {"ok": False, "error": "number", "row": 1}
    assert prossima.finish(test["id"], [{"name": "a", "spend": "", "results": "4"}], home=tmp_path)["error"] == "spend"


def test_the_fee_of_meta_follows_the_country_and_the_date():
    from datetime import date
    from ad_library_insights.lab.precheck import meta_ad_fee_pct as fee
    now = date(2026, 12, 22)
    assert [fee(code, today=now) for code in ("IT", "FR", "ES", "AT", "GB", "TR", "DE")] == [3, 3, 3, 5, 2, 5, 0]
    assert fee("TR", today=date(2027, 1, 1)) == 2.5 and fee("IT", 0) == 0


def test_a_test_is_not_over_while_results_are_missing(tmp_path):
    test = prossima.start(GYM, [{"name": f"Idea {i}"} for i in range(1, 5)], home=tmp_path)["test"]
    half = [{"name": "Idea 1", "spend": "95", "results": "6"}, {"name": "Idea 2", "spend": "95", "results": "2"},
            {"name": "Idea 3", "spend": "", "results": ""}, {"name": "Renamed", "spend": "", "results": ""}]
    found = prossima.finish(test["id"], half, home=tmp_path)
    assert found["over"] is False and found["missing"] == test["ads"] - 2
    assert [row["name"] for row in found["test"]["left"]][:2] == ["Idea 3", "Renamed"]           # nothing typed is lost
    few = prossima.finish(test["id"], half[:2], home=tmp_path)                                     # an assistant that sends two rows
    assert few["over"] is False and few["missing"] == test["ads"] - 2 and few["test"]["left"][0]["name"] == "Idea 3"
    never = [*half[:2], *({"name": f"Idea {i}", "spend": "0"} for i in range(3, test["ads"] + 1))]   # they never ran
    assert prossima.finish(test["id"], never, home=tmp_path)["over"] is True


def test_the_plan_holds_at_the_limits():
    assert project.clean({**GYM, "test_budget": 0})[1] == {"test_budget": "positive"}
    assert project.clean({**GYM, "test_budget": 1_000_000})[1] == {"test_budget": "too_big"}
    big = prova.plan(29.13, 29.13 * 4900)
    assert big["enough"] and big["loss"] < 0.6


def test_a_lucky_start_is_not_a_winner():
    """Two results out of 30 of spend look cheap, but say little: the reading waits."""
    ad = prova.read([{"name": "a", "spend": 30, "results": 2}], 30)["ads"][0]
    assert ad["cost"] == 15 and ad["verdict"] == "wait" and ad["best"] is None


def test_carts_without_sales_are_checked_not_switched_off():
    ad = prova.read([{"name": "a", "spend": 80, "results": 0, "add_to_cart": 6}], 30)["ads"][0]
    assert ad["verdict"] == "check"
    early = prova.read([{"name": "a", "spend": 40, "results": 0}], 30)["ads"][0]
    assert early["verdict"] == "wait" and early["to_stop"] == 35
    for bad in ([], [{"name": "a", "spend": -1, "results": 0}], [{"name": "a", "spend": 0, "results": 3}]):
        with pytest.raises(ValueError):
            prova.read(bad, 30)


def test_calibration_recovers_the_account():
    few = prova.calibrate([(3, 0)] * 3)                                              # few ads move the average, not the spread
    assert few["mean"] == round(8 / 17, 3) and few["spread"] == prova.SPREAD and prova.calibrate([])["own_data"] is False
    rng, shape = random.Random(4), 1 / 0.6 ** 2
    pairs = []
    for _ in range(400):
        value, n, clock = 0.7 * rng.gammavariate(shape, 1 / shape), 0, rng.expovariate(1)
        while clock < value * 6:
            n, clock = n + 1, clock + rng.expovariate(1)
        pairs.append((6, n))
    found = prova.calibrate(pairs)
    assert found["own_data"] and found["mean"] == pytest.approx(0.7, abs=0.06) and found["spread"] == pytest.approx(0.6, abs=0.12)


def test_one_test_of_five_ads_does_not_turn_off_a_good_ad():
    limit = 34.65
    found = prova.calibrate([(2.5, results) for results in (2, 2, 1, 2, 1)])
    assert found["mean"] == 0.78 and 0.45 < found["spread"] < 0.51              # five ads that look alike prove little
    best = prova.read([{"name": "A", "spend": 216.56, "results": 10}, {"name": "B", "spend": 216.56, "results": 3}], limit,
                      found["mean"], found["spread"], 216.56)["ads"][0]
    assert best["name"] == "A" and best["verdict"] == "raise" and best["expected"] < limit
    rng, shape, off, good = random.Random(5), 1 / 0.51 ** 2, 0, 0
    for _ in range(3000):
        past = []
        for _ in range(5):
            past.append((2.5, _poisson(rng, 2.5 * rng.gammavariate(shape, 1 / shape))))
        known, sales = prova.calibrate(past), _poisson(rng, 6.25 * rng.gammavariate(shape, 1 / shape))
        if sales >= 12.5:                                                        # it costs half the limit or less
            good += 1
            off += prova.read([{"name": "A", "spend": 625, "results": sales}], 100, known["mean"], known["spread"], 625)["ads"][0]["verdict"] == "stop"
    assert good > 100 and off == 0


def _poisson(rng, mean):
    n, clock = 0, rng.expovariate(1)
    while clock < mean:
        n, clock = n + 1, clock + rng.expovariate(1)
    return n


def test_good_earlier_tests_never_push_money_on_an_ad_that_does_not_pay(tmp_path):
    lamp = {"kind": "product", "product": "Lamp", "price": 89.9, "product_cost": 38, "market": "IT"}
    def finished(card, results):
        test = prossima.start(card, [{"name": f"A{i}"} for i in range(6)], home=tmp_path)["test"]
        return prossima.finish(test["id"], [{"name": f"A{i}", "spend": test["per_ad"], "results": n} for i, n in enumerate(results)], home=tmp_path)
    finished(lamp, (8, 7, 6, 5, 4))
    assert prossima.preview(lamp, tmp_path)["learned"]["mean"] > 1.5
    second = finished({**lamp, "product": " lamp ", "test_budget": 140}, (0, 0))                 # the same product, typed otherwise
    assert second["over"] and [ad["verdict"] for ad in second["ads"]] == ["stop", "stop"] and second["test"]["known"] > 1.5
    assert prossima.preview({**lamp, "product": "Cream"}, tmp_path)["learned"]["own_data"] is False
    service = finished(GYM, (1, 0, 0, 0))
    assert service["test"]["known"] is None and {ad["verdict"] for ad in service["ads"]} == {"stop"}
    first = quaderno.load(tmp_path)[-1]["id"]
    assert quaderno.drop(first, tmp_path) and not quaderno.drop(first, tmp_path) and len(quaderno.load(tmp_path)) == 2
    assert prossima.preview(lamp, tmp_path)["learned"]["mean"] < 1                                # what is deleted no longer counts
    for mean in (0.6, 1.0, 1.8, 3.0):
        for spend in (60, 90, 200):
            for results in range(0, 9):
                for planned in (None, spend):
                    ad = prova.read([{"name": "A", "spend": spend, "results": results}, {"name": "B", "spend": spend, "results": 3}],
                                    34.65, mean, 0.45, planned)["ads"]
                    assert all(a["results"] and a["spend"] / a["results"] <= 34.65 for a in ad if a["verdict"] in ("raise", "keep"))
    plan = prova.plan(30, 375, 0, 1000, 2.0, 0.45, True)
    assert plan["needs"] >= plan["per_ad"] / 30


def test_every_outcome_gives_a_headline_that_agrees_with_its_rows():
    """All the ways three ads can end, while the test runs and when it is over: 24,360 cases."""
    texts = json.loads((Path(prova.__file__).parents[1] / "web/static/strings.json").read_text(encoding="utf-8"))
    cost, each = 34.65, 86.62
    ads = [(spend, results, cart) for spend in (12, 40, 86.62, 260) for results, cart in ((0, 0), (0, 1), (0, 7), (1, 4), (2, 0), (3, 9), (12, 20))]
    seen = set()
    for mean, spread in ((0.6, 0.48), (1.0, 0.51), (1.9, 0.48)):
        shape = 1 / spread ** 2
        for group in itertools.combinations_with_replacement(ads, 3):
            for missing in (0, 1):
                found = _quick(group, cost, mean, spread, each, missing)
                rows, now = found["ads"], found["next"]
                rate = shape / min(max((mean * 8 + sum(ad[1] for ad in group)) / (8 + sum(ad[0] for ad in group) / cost), 0.2), 3)
                verdicts = {row["verdict"] for row in rows}
                seen.add(now)
                assert (now == "missing") == bool(missing) and not (missing and found["over"])
                if all(spend >= each for spend, _, _ in group) and not missing:
                    assert found["over"]
                if found["over"]:
                    assert "wait" not in verdicts and now in ("over", "level", "check", "stop")
                    assert (now in ("over", "level")) == ("raise" in verdicts)
                if verdicts <= {"stop", "check"} and not missing:
                    carts = sum(cart for _, _, cart in group)
                    nobody_buys = carts >= 5 and sum(results for _, results, _ in group) <= carts * 0.05
                    assert now == ("check" if nobody_buys else "stop")
                if now == "wait":
                    assert "wait" in verdicts and any(spend < each for spend, _, _ in group)
                for row in rows:
                    pays = row["results"] and row["spend"] / row["results"] <= cost
                    assert pays or row["verdict"] not in ("raise", "keep")
                    assert found["over"] or row["verdict"] != "raise" or row["results"] >= 3
                    if row["spend"] >= each and not (pays and row["expected"] < cost):          # its share is spent and it does not pay
                        assert row["verdict"] in ("stop", "check")
                    if not row["results"] and row["spend"] >= each:                    # what the sheet says to do
                        assert row["verdict"] == ("check" if row["add_to_cart"] >= 5 else "stop")
                    assert row["expected"] == round(cost * (rate + row["spend"] / cost) / (shape + row["results"]), 2)
    assert seen == {"missing", "raise", "level", "over", "wait", "check", "stop"}
    for lang in ("it", "en"):
        assert all(f"tp.next.{now}" in texts[lang] for now in seen - {"missing"}) and {"tp.next.over.0", "tp.next.level.0"} <= set(texts[lang])


def _quick(group, cost, mean, spread, each, missing):
    """``prova.read`` without its thousands of draws, which only fill ``best``."""
    rows = [{"name": f"{i}", "spend": spend, "results": results, "add_to_cart": cart} for i, (spend, results, cart) in enumerate(group)]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(prova, "random", type("Fixed", (), {"Random": lambda seed: type("Draw", (), {"gammavariate": lambda self, a, b: a * b})()}))
        patch.setattr(prova, "ROUNDS", 1)
        return prova.read(rows, cost, mean, spread, each, missing)


def test_more_sales_never_make_a_verdict_or_a_plan_worse():
    rank = {"stop": 0, "check": 0, "wait": 1, "keep": 2, "raise": 2}
    others = [{"name": f"o{i}", "spend": 20, "results": 0} for i in range(3)]             # still running
    def verdict(spend, results, mean, spread):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(prova, "ROUNDS", 1)
            found = prova.read([{"name": "A", "spend": spend, "results": results, "add_to_cart": 9}, *others], 34.65, mean, spread, 86.62)
        return rank[next(ad["verdict"] for ad in found["ads"] if ad["name"] == "A")]
    for mean, spread in ((0.4, 0.51), (1.0, 0.51), (1.9, 0.47)):
        spends = (5, 20, 40, 77, 78, 86.62, 120, 300, 600, 2000)
        grid = [[verdict(spend, results, mean, spread) for results in range(0, 80)] for spend in spends]
        assert all(row == sorted(row) for row in grid)                                    # more sales for the same money
        assert all(list(column) == sorted(column, reverse=True) for column in zip(*grid))  # more money for the same sales
    assert verdict(600, 13, 1.0, 0.51) == 0 and verdict(2000, 51, 1.0, 0.51) == 0
    known = [prova.calibrate([(2.5, total // 5 + (i < total % 5)) for i in range(5)]) for total in range(0, 31)]
    assert all(found["own_data"] for found in known) and [found["mean"] for found in known] == sorted(found["mean"] for found in known)
    plans = [prova.plan(34.65, 433.12, mean=found["mean"], spread=found["spread"], own_data=True) for found in known]
    for ads in (2, 3, 4, 5):
        same = [next(option for option in plan["options"] if option["ads"] == ads) for plan in plans]
        assert all(one["gain"] <= two["gain"] + 12 and one["loss"] >= two["loss"] - 0.03 for one, two in zip(same, same[1:]))
        assert same[0]["loss"] > 0.8 > 0.4 > same[-1]["loss"]
    assert [plan["worth"] for plan in plans] == sorted(plan["worth"] for plan in plans)


def test_a_cost_added_later_changes_the_orders_already_given(tmp_path):
    lamp = {"kind": "product", "product": "Lamp", "price": 89.9, "product_cost": 38, "market": "IT"}
    test = prossima.start(lamp, home=tmp_path)["test"]
    rows = [{"name": f"A{i}", "spend": 86.62, "results": n} for i, n in enumerate((5, 1, 1, 0, 0))]
    assert prossima.finish(test["id"], rows, home=tmp_path)["next"] == "over"
    shipped = {**lamp, "shipping_cost": 10}
    seen = prossima.preview(shipped, tmp_path)["tests"][0]
    assert seen["max_cost"] == prossima.preview(shipped, tmp_path)["cost"]["max_cost"] < 25 and seen["next"] == "stop"
    assert quaderno.load(tmp_path)[0]["next"] == "over"                                          # looking changes nothing
    assert prossima.finish(test["id"], rows, home=tmp_path, card=shipped)["next"] == "stop"
    assert prossima.preview(lamp, tmp_path)["tests"][0]["next"] == "over"                        # the cost is taken off again
    dearer = prossima.preview({**lamp, "price": 200}, tmp_path)["tests"][0]
    assert dearer["max_cost"] == 34.65                                                           # nobody knows who would buy at 200
    assert prossima.preview({**lamp, "price": 80}, tmp_path)["tests"][0]["max_cost"] < 34.65
    other = prossima.start(lamp, home=tmp_path)["test"]
    second = prossima.finish(other["id"], rows, home=tmp_path)["ads"][0]["expected"]
    prossima.finish(test["id"], [{**row, "results": row["results"] + 6} for row in rows], home=tmp_path)
    assert quaderno.load(tmp_path)[0]["results"][0]["expected"] < second                         # the earlier test was corrected


def test_the_sheet_and_the_verdicts_start_from_the_same_figures(tmp_path):
    lamp = {"kind": "product", "product": "Lamp", "price": 89.9, "product_cost": 38, "market": "IT"}
    for number, results in enumerate(((3, 0, 0, 1, 0), (2, 2, 1, 2, 1), (8, 7, 6, 5, 4), (0, 0, 0, 0, 0), (9, 0, 0, 0, 0))):
        home = tmp_path / str(number)
        for _ in range(2):                                                                       # also after an earlier test
            test = prossima.start(lamp, home=home)["test"]
            each = [{"name": f"A{i}", "spend": test["per_ad"], "results": n} for i, n in enumerate((results * 2)[:test["ads"]])]
            found = prossima.finish(test["id"], each, home=home)
            sheet = prossima.preview(lamp, home)
            assert found["assumptions"]["mean"] == pytest.approx(sheet["learned"]["mean"], abs=0.011)
            if not sheet["plan"].get("worth", True) or found["next"] == "stop":
                assert sheet["learned"]["mean"] < 1
            if not sheet["plan"]["enough"] or not sheet["plan"]["worth"]:
                break
    # the case of a weak test: three sales on one ad do not speak against four ads that sold once
    weak = prossima.preview(lamp, tmp_path / "0")
    assert weak["tests"][0]["next"] == "stop" and weak["learned"]["past"] == 0.32
    # the user changed the page: the tests stay, and no longer count
    assert prossima.restart(lamp, tmp_path / "0")["set_aside"] == 1
    again = prossima.preview(lamp, tmp_path / "0")
    assert again["learned"]["own_data"] is False and again["plan"]["worth"] and again["tests"][0]["era"] == 1
    assert prossima.restart({**lamp, "product": "Other"}, tmp_path / "0")["set_aside"] == 0
    # set aside by mistake: it counts again, and the later tests are read again with it
    first, new = again["tests"][0]["id"], prossima.start(lamp, home=tmp_path / "0")["test"]
    assert prossima.restart(lamp, tmp_path / "0")["set_aside"] == 1                              # the test in progress is the new one
    rows = [{"name": f"A{i}", "spend": 86.62, "results": 4 if i == 0 else 0} for i in range(new["ads"])]
    alone = prossima.finish(new["id"], rows, home=tmp_path / "0")
    assert alone["learned"]["past"] == 0.32 and alone["test"]["known"] is None and not alone["test"].get("era")
    assert alone["ads"][0]["verdict"] == "stop" and alone["ads"][0]["cost"] < 34.65 < alone["ads"][0]["expected"]
    assert prossima.restart({}, tmp_path / "0", first)["ok"] and not prossima.restart({}, tmp_path / "0", first)["ok"]
    both = prossima.preview(lamp, tmp_path / "0")
    assert both["learned"]["ads"] == 10 and both["tests"][0]["known"] == 0.32
    for price in (89.9, 100, 110, 120, 150, 200):                                                # a higher price forgets nothing
        assert prossima.preview({**lamp, "price": price}, tmp_path / "3")["learned"]["mean"] < 0.5


def test_earlier_tests_are_measured_against_the_cost_of_today(tmp_path):
    lamp = {"kind": "product", "product": "Lamp", "price": 89.9, "product_cost": 38, "market": "IT"}
    def finished(results, carts=0):
        test = prossima.start(lamp, home=tmp_path)["test"]
        return prossima.finish(test["id"], [{"name": f"A{i}", "spend": 86.62, "results": n, "add_to_cart": carts} for i, n in enumerate(results)], home=tmp_path)
    failed = finished((0, 0, 0, 0, 0), 5)
    assert failed["over"] and failed["next"] == "check" and {ad["verdict"] for ad in failed["ads"]} == {"check"}
    finished((2, 2, 1, 2, 1))
    now = prossima.preview(lamp, tmp_path)["learned"]
    dearer = prossima.preview({**lamp, "price": 150}, tmp_path)["learned"]
    cheaper = prossima.preview({**lamp, "price": 60}, tmp_path)["learned"]
    assert now["past"] == 0.32 and now["past"] < now["mean"] < 1                   # what they yielded, and what the app assumes
    assert cheaper["past"] < now["past"] == dearer["past"]                          # nobody knows who would buy at a higher price
    third = finished((4, 1, 1, 1, 1))
    assert third["test"]["known"] == 0.32
    before = quaderno.load(tmp_path)[0]["results"][0]["expected"]
    quaderno.drop(quaderno.load(tmp_path)[2]["id"], tmp_path)                       # the failed one
    again = quaderno.load(tmp_path)[0]
    assert again["known"] == 0.64 and again["results"][0]["expected"] < before


# --- card, notebook and the whole round ----------------------------------------------

def test_card_asks_only_what_the_kind_needs():
    card, errors = project.clean(GYM)
    assert errors == {} and "price" not in card and card["close_rate_pct"] == 10
    assert set(project.clean({"kind": "contact", "product": "Gym", "market": "IT"})[1]) == {"customer_value", "close_rate_pct"}
    assert project.clean({**GYM, "close_rate_pct": 140})[1] == {"close_rate_pct": "above_100"}
    assert project.clean({**GYM, "kind": "lottery"})[1] == {"kind": "unknown"}
    assert project.clean({**GYM, "test_budget": -5})[1] == {"test_budget": "positive"}
    assert project.clean({**GYM, "follow": -100})[1] == {"follow": "negative"} and not project.clean({**GYM, "follow": 0})[1]


def test_preview_saves_nothing_and_start_writes_the_notebook(tmp_path):
    seen = prossima.preview({**GYM, "product": ""}, tmp_path)
    assert seen["ok"] and seen["plan"]["ads"] == 4 and not list(tmp_path.iterdir())
    assert prossima.preview({"kind": "contact"}, tmp_path)["errors"]
    small = prossima.start({**GYM, "test_budget": 60}, home=tmp_path)
    assert small["error"] == "budget_too_small" and quaderno.load(tmp_path) == []
    done = prossima.start(GYM, [{"name": "Trainer", "changes": "A person instead of a price"}], home=tmp_path)
    assert done["ok"] and quaderno.load(tmp_path)[0]["ideas"][0]["name"] == "Trainer"
    assert project.load(tmp_path)["customer_value"] == 300


def test_results_change_the_next_plan(tmp_path):
    ids = [prossima.start(GYM, home=tmp_path)["test"]["id"] for _ in range(2)]
    first = prossima.finish(ids[0], [{"name": f"a{n}", "spend": 90, "results": n} for n in (0, 1, 2, 3)], home=tmp_path)
    assert 0.6 < first["learned"]["mean"] < 1                          # four ads already count a little
    second = prossima.finish(ids[1], [{"name": f"b{n}", "spend": 90, "results": n} for n in (1, 0, 2, 1)], home=tmp_path)
    assert second["learned"]["own_data"] and second["learned"]["mean"] < 0.6
    after = prossima.preview(GYM, tmp_path)["plan"]
    assert after["assumptions"]["own_data"] and after["loss"] > 0.5
    with pytest.raises(ValueError):
        prossima.finish("missing", [{"name": "a", "spend": 1, "results": 0}], home=tmp_path)


def test_csv_of_ads_manager_in_italian_without_the_totals_row():
    text = ("Nome dell'inserzione,Risultati,Importo speso (EUR)\nTrainer,5,\"75,00\"\nPrezzo,2,\"75,50\"\n,7,\"150,50\"\n")
    assert prossima.csv_rows(text)[1] == "Risultati"
    assert prossima.csv_rows(text)[0] == [{"name": "Trainer", "spend": 75.0, "results": 5.0, "add_to_cart": None},
                                       {"name": "Prezzo", "spend": 75.5, "results": 2.0, "add_to_cart": None}]


def test_a_file_with_other_campaigns_does_not_close_the_test(tmp_path):
    names = [f"Idea {i}" for i in range(1, 5)]
    test = prossima.start(GYM, [{"name": name} for name in names], home=tmp_path)["test"]
    head = "Ad name,Results,Amount spent (EUR)\n"
    other = "Retargeting,1,300\nBrand,9,400\nOld carousel,0,95\n"
    asked = prossima.finish(test["id"], csv=head + "idea 1,6,95\nIdea 2,2,95\n" + other, home=tmp_path)
    assert asked["ok"] is False and asked["error"] == "choose"
    assert [row["name"] for row in asked["rows"] if row["planned"]] == ["idea 1", "Idea 2"] and len(asked["rows"]) == 5
    assert quaderno.load(tmp_path)[0]["results"] == []                                          # nothing is read before the answer
    found = prossima.finish(test["id"], [row for row in asked["rows"] if row["planned"]], home=tmp_path)
    assert found["over"] is False and found["missing"] == test["ads"] - 2
    every = head + "".join(f"{name},3,48\n{name},3,47\n" for name in names[:test["ads"]]) + other     # two ad sets for each ad
    done = prossima.finish(test["id"], csv=every, home=tmp_path)
    assert done["over"] and [row["spend"] for row in done["ads"]] == [95.0] * test["ads"] and "Brand" not in str(done["ads"])


def test_the_results_come_from_a_column_that_counts_them(tmp_path):
    def read(head, row, kind):
        path = tmp_path / "x.csv"
        path.write_text(f"Ad name,Amount spent (EUR),{head}\nA,90,{row}\n", encoding="utf-8")
        rows, column = breakeven.read_ads_csv(path, kind)
        return rows[0]["purchases"], column
    assert read("Purchases,Results", ",7", "contact") == (7, "Results")
    assert read("Cost per result,Results,Lead", "12,,7", "contact") == (7, "Lead")
    assert read("Purchases conversion value,Purchases", "269.7,3", "sale") == (3, "Purchases")
    assert read("Results,Purchases", "400,3", "sale") == (3, "Purchases")
    assert read("Purchases,Subscriptions", ",6", "sale") == (6, "Subscriptions")
    assert read("Purchases,Results,Result type", ",6,Website purchases", "sale") == (6, "Results")
    assert read("Acquisti,Risultati", "0,0", "sale") == (0, "Acquisti")
    assert read("Risultati,Tipo di risultato,Lead", "5,Conversazioni,1", "contact") == (5, "Risultati")
    for head, row in (("Purchases conversion value", "269.7"), ("Purchase ROAS,Cost per purchase", "3,30"), ("Clicks", "9"),
                      ("Results,Result indicator", "400,actions:link_click"), ("Risultati,Tipo di risultato", "60,Clic sul link"),
                      ("Purchases,Results", ",400"), ("Results,Result indicator", "9,actions:offsite_conversion.fb_pixel_initiate_checkout")):
        with pytest.raises(breakeven.MissingColumn):
            read(head, row, "sale")
    with pytest.raises(breakeven.MissingColumn):
        read("Leads,Results", ",700", "contact")
    test = prossima.start(GYM, [{"name": "Idea 1"}], home=tmp_path)["test"]
    refused = prossima.finish(test["id"], csv="Ad name,Amount spent (EUR),Form\nIdea 1,95,7\n", home=tmp_path)
    assert refused == {"ok": False, "error": "column", "columns": ["Ad name", "Amount spent (EUR)", "Form"]}


def test_a_spend_without_results_is_not_zero_results(tmp_path):
    test = prossima.start(GYM, [{"name": f"Idea {i}"} for i in range(1, 5)], home=tmp_path)["test"]
    rows = [{"name": f"Idea {i}", "spend": "95", "results": ""} for i in range(1, test["ads"] + 1)]
    assert prossima.finish(test["id"], rows, home=tmp_path) == {"ok": False, "error": "empty"}
    rows[0]["results"] = "4"
    found = prossima.finish(test["id"], rows, home=tmp_path)
    assert found["over"] is False and found["missing"] == test["ads"] - 1
    assert found["test"]["left"][0] == {"name": "Idea 2", "spend": 95.0}                         # what was typed stays
    extra = [*({"name": f"Idea {i}", "spend": "95", "results": "3"} for i in range(1, test["ads"])), {"name": "New", "spend": "95", "results": "2"},
             {"name": f"Idea {test['ads']}", "spend": "", "results": ""}]
    assert prossima.finish(test["id"], extra, home=tmp_path)["missing"] == 1                     # one more ad does not fill the gap


def test_vat_of_the_country_counts_when_the_card_has_none():
    shop = {"product": "Lamp", "price": 89.9, "product_cost": 38, "market": "IT"}
    card, errors = project.clean(shop)
    found = project.result_cost(card)
    assert errors == {} and "vat_pct" not in card and found["vat_pct"] == 22 and found["max_cost"] == 34.65
    assert round(found["price"] - sum(part["value"] for part in found["parts"]), 2) == found["max_cost"]
    assert found["unsaid"] == ["shipping_cost", "payment_fee_pct", "return_rate_pct"]
    assert project.result_cost(project.clean({**shop, "vat_pct": 0})[0])["max_cost"] == 50.39       # a price without VAT
    assert project.result_cost(project.clean({**shop, "vat_pct": 10})[0])["max_cost"] == 42.45      # a reduced rate
    full = project.result_cost(project.clean({**shop, "shipping_cost": 5, "payment_fee_pct": 2, "return_rate_pct": 10, "other_costs": 1})[0])
    assert round(full["price"] - sum(part["value"] for part in full["parts"]), 2) == full["max_cost"] and full["unsaid"] == []
    assert project.result_cost(project.clean({**shop, "market": "US"})[0])["vat_pct"] == 0
    assert project.clean({**shop, "product_cost": 80})[1] == {"product_cost": "no_margin"}
    assert "22 (standard rate" in briefs.project_section(card, "en")


def test_a_damaged_notebook_is_empty_not_fatal(tmp_path):
    (tmp_path / "tests.json").write_text("{broken", encoding="utf-8")
    assert quaderno.load(tmp_path) == [] and quaderno.learned(tmp_path)["own_data"] is False
