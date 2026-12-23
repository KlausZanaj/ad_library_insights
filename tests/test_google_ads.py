"""Google Ads Transparency Center, read offline: real answers with invented names, ids and copy."""
import asyncio
import json
import threading
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from ad_library_insights import google_ads
from ad_library_insights.google_ads import GoogleAdsClient, registered_domain

FIXTURES = Path(__file__).parent / "fixtures"
COMPLETE, PAGE_1, PAGE_2 = (json.loads((FIXTURES / f"google_list_{name}.json").read_text("utf-8"))
                            for name in ("complete", "partial_page1", "partial_page2"))
NOW = datetime(2026, 12, 22, 20, tzinfo=timezone.utc).timestamp()
CONTROL = {"1": PAGE_1["1"][:1], "4": "100000", "5": "200000", "2": "more"}


class World:
    """A clock that only moves when somebody sleeps, and a service that gives the prepared answers."""

    def __init__(self, folder, *answers):
        self.folder, self.now, self.answers = folder, NOW, list(answers)
        self.bodies, self.headers, self.times, self.slept = [], [], [], []

    def client(self):
        return GoogleAdsClient(self.folder, transport=self.transport, sleep=self.sleep, clock=lambda: self.now)

    async def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds

    def transport(self, url, body, headers):
        assert url.startswith("https://adstransparency.google.com/")
        self.bodies.append(json.loads(parse_qs(body.decode())["f.req"][0]))
        self.headers.append(headers)
        self.times.append(self.now)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        code, extra, content = answer if isinstance(answer, tuple) else (200, {}, answer)
        return code, extra, content if isinstance(content, str) else json.dumps(content)

    def read(self, domain="northwind.example", country="IT", client=None, **options):
        return asyncio.run((client or self.client()).read(domain, country, **options))


@pytest.fixture
def world(tmp_path):
    return lambda *answers: World(tmp_path / "google", *answers)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args):
        raise AssertionError("a test tried to reach Google")
    monkeypatch.setattr(google_ads, "SEARCH_URL", "https://adstransparency.google.com/offline")
    monkeypatch.setattr(google_ads, "_send", refuse)


# --- Domain and country -----------------------------------------------------------------------

@pytest.mark.parametrize("text, domain", [
    ("example.com", "example.com"),
    ("campaigns.example.com", "example.com"),
    ("https://www.Example.com:443/a/b?c=d#e", "example.com"),
    ("  HTTP://user@shop.example.co.uk./x ", "example.co.uk"),
    ("a.b.example.com.au", "example.com.au"),
    ("shop.example.com.br", "example.com.br"),
    ("www.example.mi.it", "example.mi.it"),
    ("shop.example.it", "example.it"),
    ("co.example.it", "example.it"),
    ("www.gov.example.org", "example.org"),
    ("desks.myshopify.com", "desks.myshopify.com"),
    ("www.desks.myshopify.com", "desks.myshopify.com"),
    ("www.caffè.example", "xn--caff-8oa.example"),
])
def test_an_address_becomes_its_registered_domain(text, domain):
    assert registered_domain(text) == domain


@pytest.mark.parametrize("text", ["", None, "desks", "localhost:8000", "192.168.1.1", "http://[::1]/", "http://[",
                                  "co.uk", "www.co.uk", "myshopify.com", "two words.com", "a..com", "-a.com",
                                  "javascript:alert(1)", "../../etc", "x" * 70 + ".com"])
def test_what_is_not_a_site_is_refused_before_any_request(text, world):
    w = world()
    with pytest.raises(ValueError):
        w.read(text)
    assert not w.bodies


def test_one_country_or_all_of_them_but_not_an_area(world):
    w = world(COMPLETE, COMPLETE)
    w.read(country="it")
    w.read(country="ALL")
    assert w.bodies[0]["3"] == {"12": {"1": "northwind.example", "2": True}, "8": [2380]}
    assert "8" not in w.bodies[1]["3"]
    with pytest.raises(ValueError, match="European Union as a whole"):      # it would answer for Austria alone
        w.read(country="EU")
    for refused in ("UK", "XX", "Italy", ""):
        with pytest.raises(ValueError):
            w.read(country=refused)
    assert len(w.bodies) == 2


# --- A complete list -----------------------------------------------------------------------------

def test_a_complete_list(world):
    w = world(COMPLETE)
    result = w.read("https://shop.northwind.example/desks")
    assert (result["outcome"], result["problem"], result["domain"]) == ("ok", None, "northwind.example")
    assert result["total"] == {"min": 7, "max": 7, "exact": True}
    assert result["list"] == {"read": 7, "complete": True, "more": False, "pages": 1, "unreadable": 0, "missing_fields": {}}
    assert result["requests"] == 1 and not result["from_cache"]
    assert result["read_at"] == "2026-12-22T20:00:00+00:00"
    ad = result["ads"][3]
    assert ad == {
        "id": "CR00000000000000000004", "advertiser": "Northwind Desks",
        "advertiser_id": "AR00000000000000000001", "format": "text",
        "first_shown": "2026-10-23", "last_shown": "2026-11-03", "days_shown": 12, "days_span": 12,
        "url": "https://adstransparency.google.com/advertiser/AR00000000000000000001"
               "/creative/CR00000000000000000004?region=IT",
        "image": None,
        "text": {"headlines": ["Oak desk from €49"], "descriptions": ["Sit or stand, all day"],
                 "places": ["Free delivery this week"],
                 "promotions": [{"name": "northwind.example/desks", "currency": "EUR", "amount": 100.0,
                                 "percent": None}]}}
    assert [a["format"] for a in result["ads"]] == ["image", "text", "video", "text", "video", "text", "text"]
    assert result["ads"][0]["image"].startswith("https://") and result["ads"][0]["text"] is None
    assert all(a["days_shown"] <= a["days_span"] for a in result["ads"])
    json.dumps(result)


def test_the_request_is_honest_and_anonymous(world):
    w = world(COMPLETE)
    w.read()
    assert set(w.headers[0]) == {"Content-Type", "X-Same-Domain", "Origin", "Referer"}
    assert w.bodies[0]["2"] == 100


def test_status_and_months_of_a_company_that_stopped(world):
    result = world(COMPLETE).read()
    assert result["status"] == {"state": "stopped", "last_shown": "2026-11-23", "days_since": 29,
                                "running_ads": 0, "at_least": False, "delay_days": 3, "as_of": "2026-12-22"}
    months = {m["month"]: m for m in result["on_air_by_month"]}
    assert list(months)[0] == "2026-01" and list(months)[-1] == "2026-12" and len(months) == 12
    assert {k: m["ads"] for k, m in months.items() if m["ads"]} == {"2026-09": 4, "2026-10": 4, "2026-11": 4}
    assert not any(m["at_least"] for m in months.values())
    assert [m["month"] for m in months.values() if m["in_progress"]] == ["2026-12"]


@pytest.mark.parametrize("today, state", [(date(2026, 11, 23), "running"), (date(2026, 11, 26), "running"),
                                          (date(2026, 11, 27), "stopped")])
def test_the_publication_delay_is_not_taken_for_a_stop(today, state):
    ads = google_ads.parse_page(COMPLETE, "IT").ads
    assert google_ads.status(ads, today, True)["state"] == state


@pytest.mark.parametrize("moment, day", [
    ("2026-07-01T06:59:59", "2026-06-30"), ("2026-07-01T07:00:00", "2026-07-01"),
    ("2026-01-01T07:59:59", "2025-12-31"), ("2026-01-01T08:00:00", "2026-01-01"),
    ("2026-03-08T09:59:59", "2026-03-08"), ("2026-03-09T06:59:59", "2026-03-08"),
    ("2026-11-02T07:59:59", "2026-11-01"), ("2026-11-02T08:00:00", "2026-11-02")])
def test_days_are_counted_in_california(moment, day):
    seconds = datetime.fromisoformat(moment + "+00:00").timestamp()
    assert google_ads.pacific_day(seconds).isoformat() == day


# --- A partial list --------------------------------------------------------------------------------

def test_a_long_list_stops_at_the_first_page_and_says_at_least(world):
    w = world(PAGE_1)
    result = w.read("contoso.example")
    assert len(w.bodies) == 1
    assert result["total"] == {"min": 300, "max": 400, "exact": False}
    assert result["list"]["read"] == 5 and not result["list"]["complete"]
    assert result["status"]["state"] == "running" and result["status"]["at_least"]
    assert all(m["at_least"] for m in result["on_air_by_month"])
    assert result["problem"] is None


def test_more_pages_on_request_continue_from_the_saved_one(world):
    w = world(PAGE_1, PAGE_2)
    w.read("contoso.example")
    result = w.read("contoso.example", max_pages=2)
    assert w.bodies[1]["4"] == "token-of-page-2" and "4" not in w.bodies[0]
    assert result["list"]["read"] == 10 and result["list"]["pages"] == 2 and result["requests"] == 1
    assert w.read("contoso.example", max_pages=2)["from_cache"]


def test_a_second_page_is_read_when_it_completes_the_list(world):
    first = {**PAGE_1, "4": "10", "5": "20"}
    last = {k: v for k, v in PAGE_2.items() if k != "2"} | {"4": "10", "5": "20"}
    result = world(first, last).read()
    assert result["list"]["complete"] and result["list"]["read"] == 10


def test_the_first_page_survives_when_the_second_is_refused(world):
    w = world(PAGE_1, (429, {}, ""))
    result = w.read(max_pages=2)
    assert result["outcome"] == "ok" and result["list"]["read"] == 5 and not result["list"]["complete"]
    assert result["problem"]["kind"] == "refused" and result["problem"]["retry_at"]


# --- Nothing found -----------------------------------------------------------------------------------

def test_an_empty_list_is_checked_against_a_domain_that_has_ads(world):
    w = world({}, CONTROL, {})
    result = w.read()
    assert (result["outcome"], result["problem"], result["ads"]) == ("empty", None, [])
    assert result["total"] == {"min": 0, "max": 0, "exact": True}
    assert result["status"]["state"] == "none"
    assert {(m["ads"], m["at_least"]) for m in result["on_air_by_month"]} == {(0, False)}
    assert w.bodies[1]["3"]["12"]["1"] == google_ads.CONTROL_DOMAIN and result["requests"] == 2
    assert w.read()["from_cache"]
    assert w.read("fabrikam.example")["requests"] == 1      # the check is good for a day


def test_when_everything_is_empty_the_service_changed(world):
    result = world({}, {}).read()
    assert result["outcome"] == "changed" and result["total"] is None
    assert result["status"]["state"] == "unknown" and result["on_air_by_month"] == []


def test_a_zero_that_could_not_be_checked_says_so_and_is_not_kept(world):
    w = world({}, OSError("cable out"), COMPLETE)
    result = w.read()
    assert result["outcome"] == "empty" and result["problem"]["kind"] == "network"
    assert not result["total"]["exact"] and result["status"]["state"] == "unknown"
    assert all(m["at_least"] for m in result["on_air_by_month"])
    assert w.read()["outcome"] == "ok"


# --- Refusals ------------------------------------------------------------------------------------------

ROBOT_PAGE = "<html>Our systems have detected unusual traffic from your network</html>"


@pytest.mark.parametrize("answer", [(429, {}, ""), (403, {}, ""), (503, {}, ""),
                                    (302, {"Location": "https://www.google.com/sorry/index"}, ""),
                                    (200, {}, ROBOT_PAGE)])
def test_a_refusal_stops_everything_and_outlives_the_program(world, answer):
    w = world(answer, COMPLETE)
    result = w.read()
    assert result["outcome"] == "blocked" and result["ads"] == [] and result["total"] is None
    assert result["problem"]["retry_at"] == "2026-12-22T21:00:00+00:00"
    assert w.read("contoso.example")["problem"]["kind"] == "paused"       # another client, another company
    w.now += 3599
    assert w.read()["outcome"] == "blocked"
    assert len(w.bodies) == 1 and w.slept == []
    w.now += 1
    assert w.read()["outcome"] == "ok"


def test_pauses_grow_when_refusals_repeat_and_start_again_after_an_answer(world):
    refused = (429, {}, "")
    w = world(*[refused] * 5, COMPLETE, refused)
    waits = []
    for number in range(5):
        until = datetime.fromisoformat(w.read(f"a{number}.example")["problem"]["retry_at"]).timestamp()
        waits.append(round((until - w.now) / 60))
        w.now = until
    assert waits == [60, 120, 240, 360, 360]
    assert w.read()["outcome"] == "ok"
    again = w.read("contoso.example")["problem"]["retry_at"]
    assert round((datetime.fromisoformat(again).timestamp() - w.now) / 60) == 60


@pytest.mark.parametrize("asked, minutes", [("7200", 120), ("5", 60), ("9999999999", 1440), ("nonsense", 60),
                                            ("Tue, 22 Dec 2026 23:00:00 GMT", 180)])
def test_google_may_ask_for_a_longer_pause(world, asked, minutes):
    result = world((429, {"retry-after": asked}, "")).read()
    assert (datetime.fromisoformat(result["problem"]["retry_at"]).timestamp() - NOW) / 60 == minutes


def test_a_robot_word_inside_an_ad_is_not_a_refusal(world):
    answer = json.loads(json.dumps(COMPLETE))
    answer["1"][0]["12"] = "Captcha Desks"
    assert world(answer).read()["outcome"] == "ok"


# --- Limits ----------------------------------------------------------------------------------------------

def test_requests_are_spaced_out_and_never_more_than_25_an_hour(world):
    w = world(*[COMPLETE] * 40)
    results = [w.read(f"a{number}.example") for number in range(26)]       # a new client every time
    assert [r["outcome"] for r in results] == ["ok"] * 25 + ["blocked"]
    assert results[-1]["problem"]["kind"] == "own_limit"
    assert min(b - a for a, b in zip(w.times, w.times[1:])) >= 2
    w.now = datetime.fromisoformat(results[-1]["problem"]["retry_at"]).timestamp() + 1
    assert w.read("late.example")["outcome"] == "ok"
    assert max(sum(start <= t < start + 3600 for t in w.times) for start in w.times) <= 25


def test_two_programs_share_the_count(world):
    w = world(*[COMPLETE] * 60)
    started, results = threading.Barrier(4), []

    def program(name):
        client = GoogleAdsClient(w.folder, transport=w.transport, sleep=w.sleep, clock=lambda: w.now)
        started.wait()
        for number in range(10):
            results.append(asyncio.run(client.read(f"{name}{number}.example", "IT"))["outcome"])
    threads = [threading.Thread(target=program, args=(name,)) for name in "abcd"]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(results) == 40 and results.count("ok") == len(w.times) == 25


def test_the_state_is_apart_from_meta(tmp_path, monkeypatch):
    monkeypatch.setenv("AD_LIBRARY_INSIGHTS_HOME", str(tmp_path / "home"))
    asyncio.run(GoogleAdsClient(transport=lambda *a: (200, {}, json.dumps(COMPLETE))).read("a.example", "IT"))
    assert [p.name for p in (tmp_path / "home").iterdir()] == ["google"]


@pytest.mark.parametrize("name", ["block.json", "throttle.json"])
def test_an_unreadable_state_means_waiting_not_asking(world, name):
    w = world(COMPLETE)
    w.folder.mkdir(parents=True)
    (w.folder / name).write_text("{broken", encoding="utf-8")
    result = w.read()
    assert result["outcome"] == "blocked" and not w.bodies
    assert result["problem"]["detail"] == "unreadable_state"
    w.now += 3600
    assert w.read()["outcome"] == "ok"


def test_what_cannot_be_counted_is_not_asked(tmp_path):
    (tmp_path / "google").write_text("a file where the folder should be", encoding="utf-8")
    w = World(tmp_path / "google", COMPLETE)
    assert w.read()["problem"]["kind"] == "state_not_saved" and not w.bodies


# --- Faults and changes of format ------------------------------------------------------------------------

@pytest.mark.parametrize("answer, outcome, kind", [
    (OSError("timed out"), "error", "network"),
    ((500, {}, "oops"), "error", "server"),
    ((400, {}, "Trouble converting f.req"), "changed", "changed"),
    ("<html>welcome</html>", "changed", "changed"),
    ("", "changed", "changed"),
    ([1, 2], "changed", "changed"),
    ("null", "changed", "changed"),
    ({"4": "82", "5": "82"}, "changed", "changed"),
    ({"ads": COMPLETE["1"], "4": "7", "5": "7"}, "changed", "changed"),
    ({"1": {"0": 1}, "4": "7", "5": "7"}, "changed", "changed"),
    ({"1": [{"id": "x"}, None, 3], "4": "3", "5": "3"}, "changed", "changed"),
])
def test_a_fault_is_never_a_zero_and_is_never_retried_or_kept(world, answer, outcome, kind):
    w = world(answer, COMPLETE)
    result = w.read()
    assert (result["outcome"], result["problem"]["kind"]) == (outcome, kind)
    assert result["total"] is None and result["status"]["state"] == "unknown" and result["read_at"] is None
    assert len(w.bodies) == 1
    assert w.read()["outcome"] == "ok"


def test_a_bad_ad_is_left_out_and_declared(world):
    answer = json.loads(json.dumps(COMPLETE))
    del answer["1"][1]["7"]
    answer["1"][2]["2"] = "CR1/../../evil"
    answer["4"] = "5"                 # even when the ads that are left fit the total
    result = world(answer).read()
    assert result["list"]["read"] == 5 and result["list"]["unreadable"] == 2
    assert not result["list"]["complete"] and result["on_air_by_month"][-1]["at_least"]


def test_a_field_that_disappears_is_counted_and_the_rest_stays(world):
    answer = json.loads(json.dumps(COMPLETE))
    for row in answer["1"]:
        del row["13"], row["3"]
    del answer["4"], answer["5"]
    result = world(answer).read()
    assert result["outcome"] == "ok" and result["total"] is None and not result["list"]["complete"]
    assert result["list"]["missing_fields"] == {"days_shown": 7, "preview": 7}
    assert all(ad["days_shown"] is None and ad["text"] is None for ad in result["ads"])


@pytest.mark.parametrize("overlay", ["", "%3D", "notbase64!", "%3DH4sIAAAA", "%3DAAAA"])
def test_an_unreadable_preview_is_only_an_ad_without_text(overlay):
    assert google_ads.text_in_preview(f"https://x.example/content.js?a=1&overlay={overlay}&b=2") == {}


def test_a_failed_refresh_keeps_what_was_read(world):
    w = world(COMPLETE, (429, {}, ""))
    w.read()
    w.now += 600
    result = w.read(refresh=True)
    assert result["outcome"] == "ok" and result["list"]["read"] == 7
    assert result["problem"]["kind"] == "refused" and result["read_at"] == "2026-12-22T20:00:00+00:00"
    assert w.read()["problem"] is None and len(w.bodies) == 2


def test_the_saved_list_lasts_a_day(world):
    w = world(COMPLETE, COMPLETE)
    w.read()
    w.now += 23 * 3600
    assert w.read()["from_cache"]
    w.now += 3601
    assert not w.read()["from_cache"]


def test_an_old_list_is_better_than_nothing_when_google_refuses(world):
    w = world(COMPLETE, (302, {"Location": "https://www.google.com/sorry/index"}, ""))
    first = w.read()
    assert first["stale"] is False
    w.now += 3 * 24 * 3600
    result = w.read()
    assert result["outcome"] == "ok" and result["stale"] and result["problem"]["kind"] == "refused"
    assert result["read_at"] == first["read_at"] and result["status"] == first["status"]      # as of the day it was read
    w.now += 28 * 24 * 3600                                                                   # more than a month: nothing to show
    w.answers = [(429, {}, "")]
    assert w.read()["outcome"] == "blocked"


# --- The real transport, against a server on this computer -------------------------------------------------

def test_the_transport_does_not_follow_redirects_or_pose_as_a_browser(monkeypatch):
    monkeypatch.undo()
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((self.path, dict(self.headers)))
            self.rfile.read(int(self.headers["Content-Length"]))
            code = {"/sorry": 302, "/busy": 429}.get(self.path, 200)
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "/elsewhere")
            if code == 429:
                self.send_header("Retry-After", "90")
            self.end_headers()
            self.wfile.write("caffè".encode())

        def log_message(self, *args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        assert google_ads._send(base + "/ok", b"x=1", {})[::2] == (200, "caffè")
        assert google_ads._send(base + "/sorry", b"x=1", {})[0] == 302
        code, headers, _ = google_ads._send(base + "/busy", b"x=1", {})
        assert code == 429 and google_ads._asked_pause(headers, NOW) == 90
    finally:
        server.shutdown()
        server.server_close()
    assert [path for path, _ in seen] == ["/ok", "/sorry", "/busy"]
    assert all(h["User-Agent"].startswith("Python-urllib/") and "Cookie" not in h for _, h in seen)
    with pytest.raises(OSError):
        google_ads._send(base + "/gone", b"x=1", {})


def test_the_site_of_a_company_is_the_one_most_of_its_ads_lead_to():
    def ads(*sites):
        return [{"landing_domain": site} for site in sites]
    assert google_ads.main_site(ads("shop.northwind.example", "northwind.example", "fb.me", "track.adform.net")) == "northwind.example"
    assert google_ads.main_site(ads("fb.me", None, "wa.me", "bad address")) is None
    assert google_ads.main_site(ads("a.example", "b.example", "c.example")) is None      # no site prevails


def test_no_site_is_taken_for_the_company_when_two_tie_or_it_is_a_marketplace():
    lead = lambda *sites: google_ads.main_site([{"landing_domain": site} for site in sites])
    assert lead("a.example", "b.example") is None
    assert lead("amazon.it", "amazon.it") is None and lead("booking.com") is None
    assert lead("shop.a.example", "a.example", "b.example") == "a.example"
