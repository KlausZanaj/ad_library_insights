"""Level 3: what a result may cost, the size of the next test, and how its results are read."""
import math
import random

import pytest

from ad_library_insights import project, prossima, quaderno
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
        if (shape + got[best]) / (shape + units) > 1:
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
    assert plan["needs"] == 4 and 0.8 < plan["goes_on"] < 0.9 and plan["worst"] > plan["at_risk"]      # the follow-up can be lost too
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
            assert (verdicts["best"] == "raise") == (top >= plan["needs"]), (budget, top)
    early = prova.read([{"name": "a", "spend": 40, "results": 2}, {"name": "b", "spend": 40, "results": 1}], 30, planned=93.75)
    assert not early["over"] and {ad["verdict"] for ad in early["ads"]} == {"wait"}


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
    assert prova.calibrate([(3, 3)] * 3)["own_data"] is False
    rng, shape = random.Random(4), 1 / 0.6 ** 2
    pairs = []
    for _ in range(400):
        value, n, clock = 0.7 * rng.gammavariate(shape, 1 / shape), 0, rng.expovariate(1)
        while clock < value * 6:
            n, clock = n + 1, clock + rng.expovariate(1)
        pairs.append((6, n))
    found = prova.calibrate(pairs)
    assert found["own_data"] and found["mean"] == pytest.approx(0.7, abs=0.06) and found["spread"] == pytest.approx(0.6, abs=0.12)


# --- card, notebook and the whole round ----------------------------------------------

def test_card_asks_only_what_the_kind_needs():
    card, errors = project.clean(GYM)
    assert errors == {} and "price" not in card and card["close_rate_pct"] == 10
    assert set(project.clean({"kind": "contact", "product": "Gym", "market": "IT"})[1]) == {"customer_value", "close_rate_pct"}
    assert project.clean({**GYM, "close_rate_pct": 140})[1] == {"close_rate_pct": "below_100"}
    assert project.clean({**GYM, "kind": "lottery"})[1] == {"kind": "unknown"}
    assert project.clean({**GYM, "test_budget": -5})[1] == {"test_budget": "positive"}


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
    assert first["learned"]["own_data"] is False                       # four ads are not enough
    second = prossima.finish(ids[1], [{"name": f"b{n}", "spend": 90, "results": n} for n in (1, 0, 2, 1)], home=tmp_path)
    assert second["learned"]["own_data"] and second["learned"]["mean"] < 0.6
    after = prossima.preview(GYM, tmp_path)["plan"]
    assert after["assumptions"]["own_data"] and after["loss"] > 0.5
    with pytest.raises(ValueError):
        prossima.finish("missing", [{"name": "a", "spend": 1, "results": 0}], home=tmp_path)


def test_csv_of_ads_manager_in_italian_without_the_totals_row():
    text = ("Nome dell'inserzione,Risultati,Importo speso (EUR)\nTrainer,5,\"75,00\"\nPrezzo,2,\"75,50\"\n,7,\"150,50\"\n")
    assert prossima.csv_rows(text) == [{"name": "Trainer", "spend": 75.0, "results": 5.0, "add_to_cart": None},
                                       {"name": "Prezzo", "spend": 75.5, "results": 2.0, "add_to_cart": None}]


def test_a_damaged_notebook_is_empty_not_fatal(tmp_path):
    (tmp_path / "tests.json").write_text("{broken", encoding="utf-8")
    assert quaderno.load(tmp_path) == [] and quaderno.learned(tmp_path)["own_data"] is False
