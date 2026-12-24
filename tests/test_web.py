"""The local app, offline: API, consumption estimate, project card, brief, page texts."""
import json
import re
import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from ad_library_insights import ai_runner, briefs, consumption, project, video
from ad_library_insights.web.app import STATIC, create_app
from test_company import PAGE_ID, Studio
from ad_library_insights.lab.pubblico import everyone

CARD = {"product": "Standing desk", "price": "349", "product_cost": "120", "market": "de", "vat_pct": "0",
        "goal": "30 orders a day", "main_problem": "High cost per purchase"}


@pytest.fixture
def app(tmp_path):
    studio = Studio(tmp_path)
    with TestClient(create_app(studio.client, home=tmp_path / "home")) as client:
        yield client, studio


def run_job(client, **body):
    job = client.post("/api/jobs", json=body).json()
    for _ in range(200):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


# --- consumption ----------------------------------------------------------------------

def test_data_level_uses_nothing():
    found = consumption.estimate("data", 50, frames=True)
    assert found == {"level": "data", "uses_assistant": False, "ads": 50, "images": 0,
                     "tokens": 0, "band": "none"}


def test_estimate_grows_with_ads_frames_and_level():
    small = consumption.estimate("analysis", 10)
    assert small["band"] == "low" and small["images"] == 0
    with_frames = consumption.estimate("analysis", 10, frames=True)
    assert with_frames["images"] == 30 and with_frames["tokens"] > small["tokens"]
    assert consumption.estimate("analysis", 50, frames=True)["images"] == 30     # best ten ads only
    assert consumption.estimate("analysis", 20)["tokens"] > small["tokens"]
    plan = consumption.estimate("plan", 10)
    assert plan["tokens"] > small["tokens"]                                       # more specialists re-read
    assert consumption.estimate("plan", 50, frames=True)["band"] == "high"
    with pytest.raises(ValueError):
        consumption.estimate("everything", 10)


def test_estimate_endpoint_follows_the_choices(app):
    client, _ = app
    low = client.get("/api/estimate?level=analysis&ads=10&frames=0").json()
    high = client.get("/api/estimate?level=plan&ads=50&frames=1").json()
    assert low["band"] == "low" and high["band"] == "high" and high["seconds"] > low["seconds"]
    assert client.get("/api/estimate?level=nope").status_code == 400


def test_estimate_counts_concepts_and_the_ceiling_of_ads_opened(app):
    client, _ = app
    found = client.get("/api/estimate?level=analysis&ads=20&frames=1").json()
    assert found["concepts"] == 20 and found["ceiling"] == 80           # two ads opened per concept, on air and over
    assert found["images"] == 30 and found["tokens"] > 0 and found["band"] in ("low", "medium", "high")
    assert 150 <= client.get("/api/estimate?level=data&ads=10").json()["seconds"] <= 180                 # measured on a real search: 165
    assert "percent" not in json.dumps(found)                            # an estimate, no share of a limit


# --- project card ---------------------------------------------------------------------

def test_project_card_is_validated_and_kept_on_disk(tmp_path):
    assert project.load(tmp_path) is None
    card, errors = project.save({**CARD, "price": "349,90"}, tmp_path)
    assert errors == {} and card["price"] == 349.9 and card["market"] == "DE"
    assert project.load(tmp_path)["product"] == "Standing desk"


def test_project_card_errors_name_the_field(tmp_path):
    _, errors = project.save({"product": " ", "price": "abc", "product_cost": "-1", "market": "Germany"}, tmp_path)
    assert errors == {"product": "required",
                      "price": "number", "product_cost": "positive", "market": "country"}
    _, errors = project.save({**CARD, "product_cost": "400"}, tmp_path)
    assert errors == {"product_cost": "above_price"}
    assert project.load(tmp_path) is None                      # nothing written on errors


def test_project_endpoints(app):
    client, _ = app
    assert client.get("/api/state").json()["project"] is None
    refused = client.put("/api/project", json={"product": "x"})
    assert refused.status_code == 200 and refused.json()["project"] is None and "price" in refused.json()["errors"]
    saved = client.put("/api/project", json=CARD).json()["project"]
    assert saved["price"] == 349.0
    assert client.get("/api/project").json()["project"]["market"] == "DE"


def test_precheck_endpoint_computes_real_margin_italy_fee_and_cpc(app):
    client, _ = app
    assert client.post("/api/precheck", content=b"not json").status_code == 400
    assert client.post("/api/precheck", json={"price": 0, "product_cost": 10}).status_code == 400
    assert client.post("/api/precheck", json={"price": 40, "product_cost": 35, "shipping_cost": 10}).status_code == 400

    res = client.post("/api/precheck", json={
        "price": 60, "product_cost": 15, "shipping_cost": 5,
        "payment_fee_pct": 2.9, "payment_fee_fixed": 0.25, "market": "IT",
    })
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True and body["ad_fee_pct"] == 3.0
    assert body["net_margin"] == 38.01
    assert body["cpa_ads"] == round(38.01 / 1.03, 2)
    assert [s["cvr_pct"] for s in body["cpc_scenarios"]] == [1, 2, 3]
    assert body["risk"]["max_loss_billed"] > body["risk"]["round_spend"]
    assert body["stop_rule"]["p_zero_3x"] == 0.0498


# --- searches -------------------------------------------------------------------------

def test_page_and_static_files_are_served(app):
    client, _ = app
    assert "Ad Library Insights" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200


def test_page_lookup_returns_candidates_with_local_logos(app):
    client, studio = app
    found = client.get("/api/pages?name=Zalando&country=it").json()
    assert len(found["pages"]) == 15 and found["suggested_page_id"] == "365604620536"
    assert found["pages"][0]["logo"].startswith("/media/page_") and "logo_url" not in found["pages"][0]
    assert client.get(found["pages"][0]["logo"]).content.startswith(b"\xff\xd8")
    assert client.get("/api/pages?name=&country=IT").status_code == 400


def test_company_job_returns_ranked_ads_with_local_pictures(app):
    client, _ = app
    job = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="data", deep=1)
    assert job["status"] == "done" and job["error"] is None
    result = job["result"]
    assert result["mode"] == "company" and result["page"]["name"] == "Kingshot"
    assert result["page"]["logo"].startswith("/media/")
    assert result["signals"]["active_ads"] == 194 and result["request"]["level"] == "data"
    top = result["ads"][0]
    assert top["reach"]["eu_total"] == 7398228 and top["thumbnail"].startswith("/media/ad_")
    assert sum(top["score_points"].values()) == pytest.approx(top["score"], abs=0.11)
    assert top["longevity_parts"]["days"] + top["longevity_parts"]["reuse"] == pytest.approx(top["longevity_score"], abs=0.11)
    assert top["reliability"] in ("high", "medium") and top["verdict"]
    assert "image_url" not in top and "reach" not in result["ads"][-1]
    assert result["ads"][-1]["thumbnail"]                       # thumbnails cover the whole table
    assert client.get(top["thumbnail"]).status_code == 200


def test_keyword_job_and_bad_requests(app):
    client, _ = app
    job = run_job(client, mode="keyword", query="desk", country="DE", level="data", deep=10)
    assert job["status"] == "done" and job["result"]["ads"]
    for body in ({"mode": "keyword", "query": "", "country": "DE"},
                 {"mode": "company", "page_id": "kingshot", "country": "IT"},
                 {"mode": "other", "country": "IT"},
                 {"mode": "keyword", "query": "desk", "country": "Italy"},
                 {"mode": "keyword", "query": "desk", "country": "IT", "level": "magic"}):
        assert client.post("/api/jobs", json=body).status_code == 400
    assert client.get("/api/jobs/missing").status_code == 404


def test_media_route_only_serves_saved_pictures(app):
    client, _ = app
    assert client.get("/media/nothing.jpg").status_code == 404
    assert client.get("/media/..%2Fthrottle.json").status_code == 404


def test_durata_endpoint_validates_inputs_and_runs_job(app):
    client, _ = app
    assert client.post("/api/durata", content=b"not json").status_code == 400
    for body in (
        {"page_id": "kingshot", "country": "IT", "window_days": 90},
        {"page_id": PAGE_ID, "country": "Italy", "window_days": 90},
        {"page_id": PAGE_ID, "country": "IT", "window_days": 15},
    ):
        assert client.post("/api/durata", json=body).status_code == 400

    res = client.post("/api/durata", json={"page_id": PAGE_ID, "country": "IT", "window_days": 90})
    assert res.status_code == 202
    job = res.json()
    for _ in range(200):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] != "running":
            break
        time.sleep(0.02)
    assert job["status"] == "done" and job["error"] is None
    assert job["result"]["durata"]["unit"] == "concept"
    assert job["result"]["durata"]["window_days"] == 90


def test_ritmo_history_endpoint_and_changes_include_ritmo(app):
    client, studio = app
    missing = client.get("/api/history/ritmo", params={"key": f"company:IT:{PAGE_ID}"}).json()
    assert missing["available"] is False and missing["reason"] == "no_snapshots"

    first = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="data", deep=1)
    assert "ritmo" in first["result"] and first["result"]["ritmo"]["unit"] == "concept"
    key = first["result"]["changes"]["key"]
    hist_one = client.get("/api/history/ritmo", params={"key": key}).json()
    assert hist_one["snapshots"] == 1 and hist_one["reason"] == "partial_list"

    studio.now += 86_400
    second = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="data", deep=1, fresh=True)
    assert second["result"]["changes"]["available"] is True
    changes_payload = client.get("/api/history/changes", params={"key": key}).json()
    assert changes_payload["available"] is True and "ritmo" in changes_payload
    assert changes_payload["ritmo"]["snapshots"] == 2


def test_jobs_and_compare_include_struttura_anomalie_and_pianka(app):
    client, _ = app
    comp = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="data", deep=2)["result"]
    assert "struttura" in comp and comp["struttura"]["sample_scope"] == "company"
    assert "anomalie" in comp and comp["anomalie"]["sample_scope"] == "company"

    kw = run_job(client, mode="keyword", query="desk", country="DE", level="data", deep=1)["result"]
    assert "struttura" in kw and kw["struttura"]["sample_scope"] == "keyword_sample"
    assert "anomalie" in kw and kw["anomalie"]["sample_scope"] == "keyword_sample"

    cmp_res = run_job(client, mode="compare", page_id=PAGE_ID, page_id_b="365604620536", country="IT", level="data", deep=1)["result"]
    assert "audience_overlap" in cmp_res["comparison"]
    assert cmp_res["comparison"]["audience_overlap"]["ads_a"] >= 0


# --- levels ---------------------------------------------------------------------------

def test_plan_needs_the_project_card_first(app):
    client, _ = app
    body = {"mode": "company", "page_id": PAGE_ID, "country": "IT", "level": "plan", "deep": 1}
    job = run_job(client, **body)                              # the search itself asks for nothing
    refused = client.post("/api/brief", json={"job_id": job["id"], "level": "plan", "ads": 2, "lang": "en"})
    assert refused.status_code == 409 and refused.json()["error"] == "project_required"
    client.put("/api/project", json=CARD)
    made = client.post("/api/brief", json={"job_id": job["id"], "level": "plan", "ads": 2, "lang": "en"}).json()
    assert "hands over one sheet" in made["text"] and "Standing desk" in made["text"]
    assert "may cost at most 229 in ads" in made["text"] and "572.5 each" in made["text"]
    assert Path(made["files"]["project"]).exists() and made["collected"] == {"ads": 2, "frames": False}
    assert made["size"]["tokens"] > 0 and made["size"]["band"] in ("low", "medium", "high")


def test_analysis_brief_carries_the_data_and_the_limits(app):
    client, _ = app
    job = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="analysis", deep=1, frames=True)
    made = client.post("/api/brief", json={"job_id": job["id"], "level": "analysis", "ads": 2,
                                           "frames": True, "lang": "it"}).json()
    text = made["text"]
    assert "specialista di performance marketing" in text
    assert "| 835,585 (1 of 1 ads read) |" in text and "| 7,398,228 | 1,679,270 |" in text
    assert "solo per gli annunci mostrati nell'Unione europea o nel Regno Unito" in text
    assert len(made["images"]) == 6 and all(Path(p).exists() for p in made["images"])
    assert Path(made["folder"]).is_dir() and made["collected"] == {"ads": 2, "frames": True}
    fewer = client.post("/api/brief", json={"job_id": job["id"], "level": "analysis", "ads": 1,
                                            "frames": False, "lang": "it"}).json()
    assert fewer["ads"] == 1 and fewer["images"] == [] and fewer["size"]["tokens"] < made["size"]["tokens"]
    assert client.post("/api/brief", json={"job_id": "missing"}).status_code == 404


def test_stills_folder_opens_only_for_packs_the_app_wrote(app):
    client, _ = app
    opened = []
    client.app.state.workspace.opener = opened.append
    job = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="analysis", deep=2, frames=True)
    made = client.post("/api/brief", json={"job_id": job["id"], "level": "analysis", "ads": 2,
                                           "frames": True, "lang": "it"}).json()
    assert made["collected"]["ads"] == job["result"]["deep"]["concepts"]      # concepts read, not ads
    assert made["folder_name"] == Path(made["folder"]).name and made["frames_key"]
    answer = client.post("/api/frames/open", json={"key": made["frames_key"]})
    assert answer.status_code == 200 and answer.json()["pictures"] == 6
    assert opened == [Path(made["folder"]) / "frames"]
    for body in ({"key": "nope"}, {"key": made["folder"]}, {"path": made["folder"]}, {}):
        assert client.post("/api/frames/open", json=body).status_code == 404
    assert len(opened) == 1
    without = client.post("/api/brief", json={"job_id": job["id"], "level": "analysis", "ads": 2,
                                              "frames": False, "lang": "it"}).json()
    assert without["frames_key"] is None                                  # no stills, nothing to open


def test_brief_without_project_is_refused():
    with pytest.raises(ValueError):
        briefs.compose("plan", {"ads": [], "signals": {}}, project=None)
    with pytest.raises(ValueError):
        briefs.compose("data", {"ads": []})


def test_a_saved_test_can_be_deleted_only_from_the_app(tmp_path):
    with TestClient(create_app(Studio(tmp_path).client, home=tmp_path / "home"), base_url="http://127.0.0.1:8765") as client:
        card = {"kind": "product", "product": "Lamp", "price": 89.9, "product_cost": 38, "market": "IT"}
        saved = client.post("/api/tests", json={"card": card}).json()["test"]["id"]
        assert client.delete(f"/api/tests/{saved}", headers={"Origin": "https://evil.example"}).status_code == 403
        assert len(client.get("/api/tests").json()["tests"]) == 1
        assert client.delete(f"/api/tests/{saved}").json() == {"ok": True}
        assert client.get("/api/tests").json()["tests"] == [] and client.delete(f"/api/tests/{saved}").json() == {"ok": False}


def test_mutating_endpoints_reject_cross_origin_and_malformed_json_and_zero_precheck(tmp_path):
    studio = Studio(tmp_path)
    with TestClient(create_app(studio.client, home=tmp_path / "home"), base_url="http://127.0.0.1:8765") as client:
        for method, path in (
            ("PUT", "/api/project"),
            ("POST", "/api/precheck"),
            ("POST", "/api/jobs"),
            ("POST", "/api/durata"),
            ("POST", "/api/brief"),
            ("POST", "/api/frames/open"),
            ("POST", "/api/video/inspect"),
            ("POST", "/api/ai/run"),
        ):
            bad_orig = client.request(method, path, json={"x": 1}, headers={"Origin": "https://evil.example"})
            assert bad_orig.status_code == 403, (method, path)
            cross = client.request(method, path, json={"x": 1}, headers={"Sec-Fetch-Site": "cross-site"})
            assert cross.status_code == 403, (method, path)

        for method, path in (("PUT", "/api/project"), ("POST", "/api/jobs"), ("POST", "/api/brief"), ("POST", "/api/video/inspect")):
            assert client.request(method, path, content=b"{bad", headers={"Content-Type": "application/json"}).status_code == 400
            assert client.request(method, path, json=["not-a-dict"]).status_code == 400

        assert client.post("/api/precheck", json={"price": 60, "ideas": 0}).status_code == 400
        assert client.post("/api/precheck", json={"price": 60, "multiplier": 0}).status_code == 400
        assert client.post("/api/precheck", json={"price": 60, "ideas": False}).status_code == 400


def test_durata_job_attaches_to_company_job_and_feeds_brief_testing_slice(app):
    client, _ = app
    comp = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="analysis", deep=2)
    assert comp["result"]["request"]["active_status"] == "all" and "durata" in comp["result"]     # ended ads always come along

    res = client.post("/api/durata", json={"page_id": PAGE_ID, "country": "IT", "window_days": 90})
    assert res.status_code == 202
    djob = res.json()
    for _ in range(200):
        djob = client.get(f"/api/jobs/{djob['id']}").json()
        if djob["status"] != "running":
            break
        time.sleep(0.02)
    assert djob["status"] == "done" and djob["result"]["ritmo"]["snapshots"] == 1
    comp_after = client.get(f"/api/jobs/{comp['id']}").json()
    assert comp_after["result"]["durata"] == djob["result"]["durata"]
    assert comp_after["result"]["ritmo"]["snapshots"] == 1

    made = client.post("/api/brief", json={"job_id": comp["id"], "level": "analysis", "ads": 2, "lang": "en"}).json()
    testing_md = Path(made["files"]["testing"]).read_text(encoding="utf-8")
    assert "## Duration and survival (cohort)" in testing_md
    assert "## Pace and format drift (Ritmo)" in testing_md


def test_trusted_host_middleware_blocks_dns_rebinding_hosts(app):
    client, _ = app
    assert client.get("/api/project", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/api/project", headers={"Host": "evil.example:8765"}).status_code == 400
    assert client.get("/api/project", headers={"Host": "127.0.0.1:8765"}).status_code == 200
    assert client.get("/api/project", headers={"Host": "localhost:8765"}).status_code == 200
    assert client.get("/api/project").status_code == 200


def test_ai_run_video_inspect_and_history_latest(tmp_path, monkeypatch):
    studio = Studio(tmp_path)
    with TestClient(create_app(studio.client, home=tmp_path / "home"), base_url="http://127.0.0.1:8765") as client:
        job = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="analysis", deep=2)
        latest = client.get("/api/history/latest")
        assert latest.status_code == 200 and latest.json()["available"] is True
        assert latest.json()["result"]["page"]["page_id"] == PAGE_ID

        assert client.post("/api/ai/run", json={"token": "a" * 32, "job_id": job["id"]}).status_code == 403
        same_origin = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}
        assert client.post("/api/ai/run", json={"token": "a" * 32, "job_id": job["id"]}, headers=same_origin).status_code == 403

        tok_a = "a" * 32
        plan_res = client.post(
            "/api/ai/run",
            json={"token": tok_a, "job_id": job["id"], "level": "plan", "ads": 2, "lang": "en"},
            headers={**same_origin, "X-Run-Token": tok_a},
        )
        assert plan_res.status_code == 409 and plan_res.json()["error"] == "project_required"

        monkeypatch.setattr(ai_runner, "run_claude_brief", lambda brief_text, pack_folder, lang="it": {
            "ok": True,
            "markdown": "## Diagnosis\nConcept 1001 leads.",
            "audit": {"status": "ok", "checked_ad_ids": ["1001"], "warning_count": 0, "warnings": []},
        })
        tok_b = "b" * 32
        started = client.post(
            "/api/ai/run",
            json={"token": tok_b, "job_id": job["id"], "level": "analysis", "ads": 2, "lang": "en"},
            headers={**same_origin, "X-Run-Token": tok_b},
        )
        assert started.status_code == 202
        ai_id = started.json()["id"]
        ai_data = None
        for _ in range(100):
            ai_data = client.get(f"/api/ai/jobs/{ai_id}").json()
            if ai_data["status"] != "running":
                break
            time.sleep(0.02)
        assert ai_data and ai_data["status"] == "done"
        assert "Diagnosis" in ai_data["markdown"] and ai_data["audit"]["status"] == "ok"

        replay = client.post(
            "/api/ai/run",
            json={"token": tok_b, "job_id": job["id"], "level": "analysis", "ads": 2},
            headers={**same_origin, "X-Run-Token": tok_b},
        )
        assert replay.status_code == 403 and replay.json()["error"] == "bad_token"

        assert client.post("/api/video/inspect", json={"ad_id": "../bad"}).status_code == 400
        hook_p = tmp_path / "hook.jpg"
        body_p = tmp_path / "body.jpg"
        hook_p.write_bytes(b"\xff\xd8\xff\xe0HOOK")
        body_p.write_bytes(b"\xff\xd8\xff\xe0BODY")

        async def fake_inspect(ad_id, transcribe=False, use_cache=True, media_dir=None):
            return {
                "ok": True, "outcome": "inspected", "ad_id": ad_id,
                "duration": 18.4, "width": 1080, "height": 1920, "aspect_ratio": "9:16",
                "contact_sheets": [
                    {"kind": "hook", "path": str(hook_p)},
                    {"kind": "body", "path": str(body_p)},
                ],
            }

        monkeypatch.setattr(video, "inspect_video", fake_inspect)
        vid = client.post("/api/video/inspect", json={"ad_id": "123456789012"}).json()
        assert vid["ok"] is True and vid["hook_sheet"] == "/media/vid_123456789012_hook.jpg"
        assert client.get(vid["hook_sheet"]).status_code == 200


# --- texts ----------------------------------------------------------------------------

def test_every_text_exists_in_both_languages():
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))
    assert set(strings) == {"it", "en"}
    assert set(strings["it"]) == set(strings["en"])
    assert all(value.strip() for language in strings.values() for value in language.values())


def test_guide_explains_the_rating_in_both_languages():
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))
    for language in ("it", "en"):
        words = strings[language]
        assert all(f"guide.q{n}" in words and f"guide.a{n}" in words for n in range(1, 9))
        assert "60" in words["guide.a3"] and "25" in words["guide.a3"] and "15" in words["guide.a3"]
        assert "50, 30" not in words["guide.a4"]                  # the points no longer change with what is known
        assert "60" in words["guide.example"] and "44" in words["guide.example"]
        for verdict in ("scaling", "holding", "testing", "review", "average", "ended"):
            assert words[f"verdict.{verdict}"] in words["guide.a5"]
        assert "7" in words["guide.a3"] and "7" in words["guide.a5"]         # never over fewer than seven days


def test_page_uses_only_texts_that_exist():
    import re
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))["it"]
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    literal = set(re.findall(r"""\bt\('([a-z0-9_.]+)'""", script))
    assert literal and not sorted(key for key in literal if key not in strings)
    counted = set(re.findall(r"""\bcount\([^;]*?, '([a-z0-9_.]+)'\)""", script))   # one and other
    assert counted and not sorted(f"{key}.{form}" for key in counted for form in ("one", "other")
                                  if f"{key}.{form}" not in strings)


# --- the page in a browser, on saved data ---------------------------------------------
# A real server on 127.0.0.1 with the scripted client: no request leaves the computer.

def _post(base, path, body):
    import urllib.request
    request = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request) as answer:
        return json.loads(answer.read())


def _get(base, path):
    import urllib.request
    with urllib.request.urlopen(base + path) as answer:
        return json.loads(answer.read())


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    import socket
    import threading
    from types import SimpleNamespace

    sync_api = pytest.importorskip("playwright.sync_api")
    import uvicorn

    tmp = tmp_path_factory.mktemp("site")
    web = create_app(Studio(tmp).client, home=tmp / "home")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(web, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(250):
        if server.started:
            break
        time.sleep(0.02)
    base = f"http://127.0.0.1:{port}"
    job = _post(base, "/api/jobs", {"mode": "company", "page_id": PAGE_ID, "country": "IT",
                                    "level": "analysis", "deep": 2, "frames": True})
    for _ in range(250):
        job = _get(base, f"/api/jobs/{job['id']}")
        if job["status"] != "running":
            break
        time.sleep(0.02)
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:                      # no browser installed on this machine
            pytest.skip(f"no browser for the page tests: {exc}")
        yield SimpleNamespace(base=base, browser=browser, web=web, job=job, home=tmp / "home")
        browser.close()
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def page_of(site):
    contexts, errors = [], []

    def open_page(lang="it", result=None, link=None, hold=False):
        context = site.browser.new_context(viewport={"width": 1440, "height": 900}, bypass_csp=True)      # the tests look inside with their own code
        contexts.append(context)
        page = context.new_page()
        _serve_link(page, *(link or (NO_CLAUDE, "no_claude")), hold=hold)      # never ask the real Claude Code
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(f"try {{ localStorage.setItem('lang', '{lang}'); }} catch (e) {{}}")
        page.goto(site.base)
        page.wait_for_function("typeof T !== 'undefined' && Object.keys(T.it).length > 0")
        if result is not None:
            page.evaluate("""([r, id]) => { S.mode = r.mode; S.result = r; S.resultMode = r.mode;
                S.jobId = id; S.pages = null; S.overlay = null; render(); }""", [result, site.job["id"]])
        return page

    yield open_page
    for context in contexts:
        context.close()
    assert not errors


def _part(page, name):
    """Open one part of the analysis: under its question for a company, in its tab for a keyword."""
    if not page.locator("#questions").count():
        page.click(f"[data-action=rtab][data-value={name}]")
    elif name == "overview":
        page.evaluate("setTab('overview')")
    elif name != "strategy" and page.get_attribute(f"[data-q-more={name}]", "aria-expanded") != "true":
        page.click(f"[data-q-more={name}]")                     # levels 2 and 3 are always open, in the last question


def _drawn(page, section, tab="overview"):
    """The text of a section kept for the tabs (keyword search, assistants), drawn from the same result."""
    return page.evaluate(f"(() => {{ const el = document.createElement('div'); el.style.whiteSpace = 'pre'; document.body.append(el);"
                         f" const tab = S.tab; S.tab = '{tab}'; el.innerHTML = {section}(S.result); S.tab = tab; const text = el.innerText; el.remove(); return text; }})()")


def _result(site, **changes):
    result = json.loads(json.dumps(site.job["result"]))
    for key, value in changes.items():
        result[key] = value
    return result


def test_page_brief_text_is_never_shown_and_copies_with_a_confirmation(site, page_of):
    page = page_of("it", _result(site))
    _part(page, "strategy")
    page.click("[data-action=brief]")
    page.wait_for_selector(".dialog [data-action=copy-brief]")
    made = page.evaluate("S.overlay.made")
    html = page.content()
    assert page.locator("textarea").count() == 0
    assert "specialista di performance marketing" in made["text"]
    assert "specialista di performance marketing" not in html and made["text"][:200] not in html
    assert made["folder"] not in html and str(site.home) not in html     # no path of the computer
    assert made["folder_name"] in html
    page.evaluate("navigator.clipboard.writeText = async (text) => { window.copied = text; }")
    page.click("[data-action=copy-brief]")
    page.wait_for_function("document.querySelector('.status').textContent.length > 0")
    assert page.evaluate("window.copied") == made["text"]
    assert page.inner_text(".status") == "Testo copiato. Incollalo nel tuo assistente."
    assert page.inner_text("[data-action=copy-brief]") == "Copia per il tuo assistente"
    page.click("[data-action=copy-command]")
    page.wait_for_function("document.querySelector('.status').textContent.startsWith('Comando')")
    assert made["folder"] in page.evaluate("window.copied")              # copied whole, shown by name


def test_page_copy_falls_back_without_the_clipboard_api(site, page_of):
    page = page_of("en", _result(site))
    page.evaluate("""() => { Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
        document.execCommand = (name) => { window.fallback = [name, document.querySelector('textarea.offscreen').value]; return true; }; }""")
    _part(page, "strategy")
    page.click("[data-action=brief]")
    page.wait_for_selector(".dialog [data-action=copy-brief]")
    assert page.inner_text("[data-action=copy-brief]") == "Copy for your assistant"
    page.click("[data-action=copy-brief]")
    page.wait_for_function("document.querySelector('.status').textContent.length > 0")
    name, copied = page.evaluate("window.fallback")
    assert name == "copy" and copied == page.evaluate("S.overlay.made.text")
    assert page.inner_text(".status") == "Text copied. Paste it into your assistant."
    assert page.locator("textarea").count() == 0                         # the helper box is gone again
    page.evaluate("document.execCommand = () => false")
    page.click("[data-action=copy-brief]")
    page.wait_for_function("document.querySelector('.status.err') !== null")
    assert "brief.md" in page.inner_text(".status")


def test_page_opens_the_stills_folder_only_when_there_are_stills(site, page_of):
    opened = []
    site.web.state.workspace.opener = opened.append
    page = page_of("it", _result(site))
    _part(page, "strategy")
    page.click("[data-action=brief]")
    page.wait_for_selector("[data-action=open-frames]")
    assert page.inner_text("[data-action=open-frames]") == "Apri cartella fotogrammi"
    page.click("[data-action=open-frames]")
    page.wait_for_function("document.querySelector('.status').textContent.length > 0")
    assert page.inner_text(".status") == "Cartella dei fotogrammi aperta sul tuo computer."
    assert len(opened) == 1 and opened[0].name == "frames" and opened[0].is_dir()
    assert str(opened[0]) not in page.content()
    page.uncheck("[data-change=brief-frames]")
    page.wait_for_function("document.querySelector('[data-action=open-frames]') === null")


def test_page_shows_the_usage_estimate_beside_the_assistant(site, page_of):
    for lang, words in (("it", ["Consumo stimato"]), ("en", ["Estimated use"])):
        page = page_of(lang, _result(site), link=(READY, "connected"))
        _part(page, "strategy")
        page.wait_for_selector(".lv-use")
        text = page.inner_text(".lv-use")
        assert all(word in text for word in words), (lang, text)
        assert "%" not in text and "token" not in text                    # no promise of a share of a limit, no jargon


def test_page_says_concepts_and_explains_the_ceiling(site, page_of):
    deep = {"requested": 20, "read": 40, "concepts": 18, "failed": [], "with_reach": 18, "ceiling": 40,
            "capped": True, "left_out": 7, "ceiling_note": "Stopped at the ceiling of 40 ads opened", "note": None}
    page = page_of("it", _result(site, deep=deep))
    _part(page, "ads")
    text = page.inner_text("#results")
    assert ("Letti 18 dei 20 messaggi richiesti: raggiunto il tetto di 40 annunci aperti. Di questi messaggi "
            "restano chiusi 7 annunci: la loro copertura è un minimo.") in text
    assert "Stopped at the ceiling" not in page.content()
    page.click("[data-action=search-expand]")
    _open_options(page)
    assert "messaggi della classifica" in page.inner_text("#search")
    page.keyboard.press("Escape")
    _part(page, "ads")
    ads_text = page.inner_text("#results")
    assert "Copertura letta per 18 messaggi" in ads_text and "aprendo 40 annunci" in ads_text
    page = page_of("en", _result(site, deep={**deep, "left_out": 1}))
    _part(page, "ads")
    text = page.inner_text("#results")
    assert ("Read 18 of the 20 messages asked for: the ceiling of 40 ads opened was reached. 1 more ad of these "
            "messages was left closed: their reach is a floor.") in text
    page = page_of("it", _result(site, deep={**deep, "capped": False}))
    _part(page, "ads")
    assert "tetto" not in page.inner_text("#results")


PLACES = ["France", "Germany", "Spain", "Austria", "Belgium", "Poland", "Portugal", "Greece", "Ireland"]


def _with_audience(site, ranges):
    result = _result(site)
    audience = result["signals"]["audience"]
    audience.update(age_ranges=ranges, ads_with_audience=sum(r["ads"] for r in ranges))
    every = audience["ads_with_audience"]
    audience.update(locations_excluded=[{"name": name, "type": "countries", "ads": every} for name in PLACES],
                    locations_excluded_count=len(PLACES))
    return result


def test_page_shows_age_as_a_range_and_sums_up_excluded_places(site, page_of):
    page = page_of("it", _with_audience(site, [{"age_min": 25, "age_max": 65, "ads": 3}]))
    _part(page, "ads")
    facts = page.inner_text("section.facts")
    assert "25-65+" in facts and "25\n65" not in facts
    assert "9 luoghi: Francia, Germania, Spagna e altri 6" in facts and "Grecia" not in facts
    page = page_of("en", _with_audience(site, [{"age_min": 25, "age_max": 65, "ads": 2},
                                               {"age_min": 20, "age_max": 64, "ads": 1}]))
    _part(page, "ads")
    facts = page.inner_text("section.facts")
    assert "25-65+ 2 of 3, plus 1 other range" in facts and "20-64" not in facts
    assert "9 locations: France, Germany, Spain and 6 more" in facts


def test_page_shows_the_category_of_the_advertiser_page(site, page_of):
    result = _result(site)
    assert result["page"]["category"]
    page = page_of("it", result)
    assert f"{result['page']['category']} · " in f"{page.inner_text('.now-who small')} · "
    result["page"]["category"] = None
    page = page_of("it", result)
    head = page.inner_text(".now-who small")
    assert head.split("\n")[0].endswith("seguaci · Italia") and "—" not in head.split("\n")[0]


def test_page_says_one_day_in_the_singular(site, page_of):
    result = _result(site)
    ad = result["ads"][0]
    ad.update(days_running=1, ad_days=1, too_recent=True)
    for lang, one, wrong in (("it", "1 giorno", "1 giorni"), ("en", "1 day", "1 days")):
        page = page_of(lang, result)
        page.evaluate("(id) => { S.overlay = { type: 'ad', id }; renderOverlay(); }", ad["library_id"])
        drawer = page.inner_text(".drawer")
        assert one in drawer and not re.search(rf"(?<!\d){re.escape(wrong)}", drawer)
        page.evaluate("(id) => { const ad = findAd(id); ad.days_running = 12; ad.too_recent = false; renderOverlay(); }",
                      ad["library_id"])
        assert ("12 giorni" if lang == "it" else "12 days") in page.inner_text(".drawer")


def test_estimate_uses_the_measured_tokens_per_concept():
    assert consumption.TOKENS_PER_AD == 400
    assert consumption.estimate("analysis", 10)["tokens"] == 22500      # (2500 + 10 * 400) * 3 + 3000


def test_stills_folder_refuses_bad_bodies_and_foreign_origins(app):
    client, _ = app
    opened = []
    client.app.state.workspace.opener = opened.append
    job = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="analysis", deep=2, frames=True)
    made = client.post("/api/brief", json={"job_id": job["id"], "level": "analysis", "ads": 2,
                                           "frames": True, "lang": "it"}).json()
    assert client.post("/api/frames/open", content=b"not json").status_code == 400
    assert client.post("/api/frames/open", json=["key"]).status_code == 400
    assert client.post("/api/frames/open", json={"key": made["frames_key"]},
                       headers={"Origin": "https://evil.example"}).status_code == 403
    assert opened == []
    ok = client.post("/api/frames/open", json={"key": made["frames_key"]},
                     headers={"Origin": "http://127.0.0.1"})
    assert ok.status_code == 200 and len(opened) == 1


def test_collected_count_is_zero_when_no_concept_was_read(app):
    client, _ = app
    job = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="analysis", deep=2)
    client.app.state.workspace.jobs[job["id"]].raw["deep"] = {"concepts": 0}
    made = client.post("/api/brief", json={"job_id": job["id"], "level": "analysis", "ads": 2,
                                           "frames": False, "lang": "it"}).json()
    assert made["collected"]["ads"] == 0


def test_page_failed_command_copy_talks_about_the_command(site, page_of):
    for lang, hand in (("it", "La copia non"), ("en", "The copy did not work")):
        page = page_of(lang, _result(site))
        page.evaluate("""() => { Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
            document.execCommand = () => false; }""")
        _part(page, "strategy")
        page.click("[data-action=brief]")
        page.wait_for_selector(".dialog [data-action=copy-command]")
        page.click("[data-action=copy-command]")
        page.wait_for_function("document.querySelector('.status.err') !== null")
        shown = page.inner_text(".status")
        assert hand in shown and "brief.md" in shown and "\\" not in shown and ":/" not in shown


def test_table_note_agrees_with_one_concept_and_texts_say_concepts():
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))
    for language in ("it", "en"):
        assert "t.note" in strings[language] and "t.note.one" in strings[language]
    assert "messaggi" in strings["it"]["deep.after"] and "message" in strings["en"]["deep.after"]
    assert "messaggi" in strings["it"]["d.reach.unread"] and "message" in strings["en"]["d.reach.unread"]
    assert "ads" not in strings["en"]["d.reach.unread"] and "annunci" not in strings["it"]["d.reach.unread"]


def test_page_table_note_is_singular_for_one_concept(site, page_of):
    result = _result(site)
    result["deep"]["concepts"] = 1
    result["deep"]["read"] = 1
    for lang, expected, wrong in (("it", "per 1 messaggio, il più mostrato", "i più mostrati"),
                                  ("en", "for 1 message, the one most shown", "the most shown")):
        page = page_of(lang, result)
        _part(page, "ads")
        note = page.inner_text("p.tablenote")
        assert expected in note and wrong not in note


def test_page_age_range_reads_cleanly(site, page_of):
    page = page_of("it", _result(site))
    got = page.evaluate("[[65, null], [65, 65], [30, 30], [null, 30], [25, 44], [18, null], [45, 70], [null, null]].map(([a, b]) => ageRange(a, b))")
    assert got == ["65+", "65+", "30", "18-30", "25-44", "18-65+", "45-65+", "—"]


def test_page_table_shows_reach_when_only_a_later_ad_of_the_concept_was_read(site, page_of):
    result = _result(site)
    ad = result["ads"][0]
    ad.update(reach=None, reach_total=123456, reach_per_day=789, cards=3, reach_cards_read=2)
    page = page_of("en", result)
    _part(page, "ads")
    row = page.locator("table.ads tbody tr").filter(has_text=f"{123456:,}").first
    cells = row.locator("td.r")
    texts = cells.all_inner_texts()
    assert any(x.startswith("123,456") and "ads read: 2 of 3" in x for x in texts) and "789" in texts
    assert "2 ads read out of 3" in (cells.filter(has_text="123,456").first.get_attribute("title") or "")


def test_page_wrong_figures_are_explained_without_a_failed_request(site, page_of):
    page = page_of("it")
    failed = []
    page.on("response", lambda response: failed.append(response.url) if response.status >= 400 else None)
    page.evaluate("S.level = 'plan'; render()")
    page.click(".ask-get [data-action=project]")
    assert "il foglio si compila qui" in page.inner_text("#tp-sheet")
    page.check("[data-tp-kind=product]")
    page.fill("[data-tp=price]", "abc")
    page.wait_for_function("document.querySelector('[data-tp-err=price]').textContent.length > 0")
    page.fill("[data-tp=price]", "50")
    page.fill("[data-tp=product_cost]", "80")
    page.wait_for_function("document.querySelector('[data-tp-err=product_cost]').textContent.includes('perdita')")
    assert page.inner_text("[data-tp-err=price]") == "" and failed == []


def test_page_one_creative_reads_in_the_singular(site, page_of):
    for lang, expected, wrong in (("it", "1 creativit\u00e0 per questo messaggio", "1 creativit\u00e0 diverse"),
                                  ("en", "1 creative for this message", "1 creatives")):
        result = _result(site)
        result["ads"][0]["creatives"] = 1
        page = page_of(lang, result)
        page.evaluate("(id) => { S.overlay = { type: 'ad', id }; renderOverlay(); }", result["ads"][0]["library_id"])
        page.wait_for_selector(".drawer")
        shown = page.inner_text(".drawer")
        assert expected in shown and wrong not in shown
        assert page.evaluate("t('f.reused.n.one')") in ("1 creativit\u00e0", "1 creative")


def test_page_one_hour_between_searches_reads_in_the_singular(page_of):
    for lang, one, many in (("it", "1 ora", "3 ore"), ("en", "1 hour", "3 hours")):
        page = page_of(lang)
        assert page.evaluate("oneOrMore('gap.hours', 1)") == one
        assert page.evaluate("oneOrMore('gap.hours', 3)") == many


def test_page_shows_the_initials_when_the_logo_of_a_page_does_not_load(site, page_of):
    result = _result(site)
    result["page"]["name"] = "Northwind Desks"
    result["page"]["logo"] = "/media/no-such-logo.jpg"                   # the picture is not there: the request fails
    page = page_of("it", result)
    page.wait_for_selector(".now-top span.avatar.txt")
    assert page.inner_text(".now-top span.avatar.txt") == "ND"
    assert page.locator(".now-top img.avatar").count() == 0


# --- levels and connection screen ----------------------------------------------------------

READY = {"claude": True, "skills": {"available": True, "total": 4, "missing": 4, "modified": [], "installed": False},
         "command": "claude mcp add ad-library-insights --scope user -- python -m ad_library_insights",
         "skills_folder": "~/.claude/skills"}
DONE = {**READY, "skills": {**READY["skills"], "missing": 0, "installed": True}}
NO_CLAUDE = {**READY, "claude": False}


def _serve_link(page, status, mcp, hold=False):
    """Answer the three connection requests with canned data. ``page.posted`` collects what the page
    sent to connect; with ``hold`` the slow check stays pending in ``page.held`` until the test answers."""
    page.posted, page.held = [], []

    def on_mcp(route):
        if hold:
            page.held.append(route)
        else:
            route.fulfill(json={"state": mcp})

    def on_connect(route):
        page.posted.append({"headers": route.request.headers, "body": json.loads(route.request.post_data)})
        route.fulfill(json={"ok": True, "server": "added", "skills": {"copied": 4, "kept": []}})

    page.route("**/api/link/status", lambda route: route.fulfill(json=status))
    page.route("**/api/link/mcp", on_mcp)
    page.route("**/api/link/connect", on_connect)


def _open_options(page):
    page.click("[data-action=level-menu]")
    page.click(".lmenu [data-action=opts]")
    page.wait_for_selector(".opts .lvl")


def _open_way(page):
    """The connection section is in the options, folded until levels 2 or 3 are chosen."""
    _open_options(page)
    page.click(".way > summary")
    page.wait_for_selector(".ways")


def _open_rows(page):
    return page.evaluate("[...document.querySelectorAll('.lvl')].map((r) => r.classList.contains('open'))")


def _count(page, selector):
    return page.locator(selector).count()


def test_page_opening_a_level_row_chooses_it_and_the_state_is_remembered(site, page_of):
    page = page_of("it")
    _open_options(page)
    assert _open_rows(page) == [False, False, False] and page.evaluate("S.level") == "data"
    assert "Livello di approfondimento" in page.inner_text(".levels-head")
    assert _count(page, "#lv-plan li") == 3 and _count(page, "#lv-data li") == 3
    page.click(".lvl-head[data-value=data]")                           # details open on request
    assert page.is_visible("#lv-data") and page.is_hidden("#lv-plan")
    assert _count(page, ".lvl-body .btn") == 0                         # no button to choose: opening chooses
    page.click(".lvl-head[data-value=plan]")                           # opens level 3 and closes level 1
    assert _open_rows(page) == [False, False, True] and page.evaluate("S.level") == "plan"
    assert page.evaluate("[...document.querySelectorAll('.lvl')].map((r) => r.classList.contains('chosen'))") == [False, False, True]
    page.reload()
    _open_options(page)
    assert _open_rows(page) == [False, False, True] and page.evaluate("S.level") == "plan"
    page.click(".lvl-head[data-value=plan]")                           # the open row closes; the level stays chosen
    assert _open_rows(page) == [False, False, False] and page.evaluate("S.level") == "plan"
    page.reload()
    _open_options(page)
    assert _open_rows(page) == [False, False, False] and page.evaluate("S.level") == "plan"


def test_page_one_main_button_in_the_way_section_and_no_level_called_by_its_old_name(site, page_of):
    for lang in ("it", "en"):
        page = page_of(lang)
        _open_way(page)
        mains = page.evaluate("[...document.querySelectorAll('.way .btn')].filter((b) => !b.classList.contains('quiet')).map((b) => b.dataset.action)")
        assert mains == ["link-open"]
        assert page.evaluate("document.querySelector('[data-action=way-copy]').classList.contains('quiet')")
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))
    names = {"it": ("Dati", "Analisi", "Piano"), "en": ("Data", "Analysis", "Plan")}
    for language, words in names.items():
        for key, value in strings[language].items():
            if key.startswith(("guide.", "brief.", "d.")):
                continue
            assert not any(re.search(rf"\b{word}\b", value) for word in words), (language, key, value)


def test_page_connection_shows_three_states_and_runs_only_after_the_confirmation(site, page_of):
    page = page_of("it", link=(READY, "missing"))
    _open_way(page)
    page.wait_for_function("document.querySelectorAll('.checks li.todo').length === 2")
    assert _count(page, ".checks li.ok") == 1 and "da fare" in page.inner_text(".checks")
    page.click("[data-action=link-open]")
    page.wait_for_selector(".dialog .command")
    assert page.inner_text(".dialog .command") == READY["command"] and page.posted == []
    page.click(".dialog [data-action=close]")
    assert page.posted == []
    page.click("[data-action=link-open]")
    _serve_link(page, DONE, "connected")
    page.click("[data-action=link-go]")
    page.wait_for_function("document.querySelectorAll('.checks li.ok').length === 3")
    assert len(page.posted) == 1
    token = page.posted[0]["body"]["token"]
    assert page.posted[0]["headers"]["x-link-token"] == token and len(token) == 32
    assert "Fatto" in page.inner_text(".way-card") and "Copiati 4" in page.inner_text(".way-card")
    assert page.inner_text("[data-action=link-open]") == "Già collegato" and page.is_disabled("[data-action=link-open]")
    assert "riaprila" in page.inner_text(".way-after")
    page.click("[data-action=link-test]")
    page.wait_for_function("document.querySelector('.way-card').innerText.includes('vede il programma')")


def test_page_connection_says_when_the_slow_check_is_running(site, page_of):
    page = page_of("it", link=(READY, "connected"), hold=True)
    _open_way(page)
    page.wait_for_function("document.querySelectorAll('.checks li.checking').length === 1")
    assert "controllo in corso" in page.inner_text(".checks")
    assert _count(page, ".checks li.ok") == 1                       # Claude Code found: shown without waiting
    page.held[0].fulfill(json={"state": "connected"})
    page.wait_for_function("document.querySelectorAll('.checks li.checking').length === 0")
    assert _count(page, ".checks li.ok") == 2 and _count(page, ".checks li.todo") == 1


def test_page_connection_without_claude_code_explains_and_links_to_the_install_page(site, page_of):
    page = page_of("it", link=(NO_CLAUDE, "no_claude"))
    _open_way(page)
    page.wait_for_function("document.querySelector('.way-card a')")
    assert "non è stato trovato" in page.inner_text(".way-card")
    assert page.get_attribute(".way-card a", "href").startswith("https://") and page.is_disabled("[data-action=link-open]")
    assert _count(page, ".checks li.ok") == 0 and _count(page, "[data-action=link-test]") == 0


def test_page_connection_reports_a_failed_command_and_a_kept_skill_file(site, page_of):
    page = page_of("it", link=(READY, "missing"))
    _open_way(page)
    page.wait_for_function("document.querySelectorAll('.checks li.todo').length === 2")
    page.route("**/api/link/connect", lambda route: route.fulfill(
        status=500, json={"ok": False, "error": "command_failed", "detail": "boom: could not write"}))
    page.click("[data-action=link-open]")
    page.click("[data-action=link-go]")
    page.wait_for_selector(".way-detail")
    assert "boom: could not write" in page.inner_text(".way-detail") and "non è riuscito" in page.inner_text(".way-card")
    page.unroute("**/api/link/connect")
    page.route("**/api/link/connect", lambda route: route.fulfill(json={
        "ok": True, "server": "already", "skills": {"copied": 0, "kept": ["alpha/SKILL.md"]}}))
    page.click("[data-action=link-open]")
    page.click("[data-action=link-go]")
    page.wait_for_selector("[data-action=link-overwrite-open]")
    assert "Era già collegato" in page.inner_text(".way-card")
    page.click("[data-action=link-overwrite-open]")
    page.wait_for_selector(".dialog .files")
    assert "alpha/SKILL.md" in page.inner_text(".dialog .files")


def test_page_copy_the_text_card_needs_a_search_with_level_two_or_three(site, page_of):
    page = page_of("it")
    _open_way(page)
    page.click("[data-action=way-copy]")
    assert "Prima fai una ricerca" in page.inner_text(".ways")
    page = page_of("it", _result(site))
    page.click("[data-action=search-expand]")
    _open_way(page)
    page.click("[data-action=way-copy]")
    page.wait_for_selector(".dialog [data-action=copy-brief]")


def test_page_way_leads_to_the_guide_and_the_ads_button_waits_for_claude(site, page_of):
    page = page_of("en")
    _open_way(page)
    page.wait_for_selector("[data-action=way-run]")
    assert page.is_disabled("[data-action=way-run]")
    page_ready = page_of("en", link=(READY, "connected"))
    _open_way(page_ready)
    page_ready.wait_for_selector("[data-action=way-run]:not([disabled])")
    page_ready.click("[data-action=way-run]")
    assert "First search a company" in page_ready.inner_text(".ways")
    page.click(".way-how [data-action=tutorial]")
    assert "How it works" in page.inner_text(".guide")

def _saved_ad(i, name, days):
    return {"name": name, "days": days, "active": True, "taken_at": "2026-11-16T10:00:00+00:00", "src": f"/media/{i}.jpg"}


def _hang(page, ads):
    page.wait_for_function("wallAds !== null")
    page.evaluate("(ads) => { wallAds = ads; if (!ads.length) S.history = []; document.querySelector('#wall').dataset.plan = ''; render(); }", ads)


OVERLAP = """(shown) => { const parts = [...document.querySelectorAll('.kinds button, .home h1, .home .fields, .ask-get, .stage-row button, .stage-note')].map((el) => {
      const range = document.createRange(); range.selectNodeContents(el); return el.matches('.fields') ? el.getBoundingClientRect() : range.getBoundingClientRect(); });
    return [...document.querySelectorAll(shown)].filter((el) => { const r = el.getBoundingClientRect();
      return parts.some((p) => p.width && r.left < p.right - 1 && r.right > p.left + 1 && r.top < p.bottom - 1 && r.bottom > p.top + 1); }).length; }"""


def test_page_opening_drawing_forms_every_figure_and_names_what_it_shows(site, page_of):
    page = page_of("it")
    page.wait_for_function("Motion.now() || document.querySelector('#scene canvas')")
    if page.evaluate("Motion.now()") is None:                       # no graphics card at all: one still picture
        assert "Mette in cima" in page.inner_text(".stage-note")
        return
    for figure, words in (("ads", "Legge gli annunci"), ("people", "Conta le persone"), ("rank", "Mette in cima")):
        page.wait_for_function("(name) => Motion.now() === name", arg=figure)
        assert words in page.inner_text(".stage-note")
    page.click("[data-action=still]")
    before = page.evaluate("Motion.now()")
    page.wait_for_timeout(5600)
    assert page.evaluate("Motion.now()") == before                  # stopped on request, and it says how to resume
    assert page.get_attribute("[data-action=still]", "aria-label") == "Riprendi l'animazione"


def test_page_opening_drawing_never_covers_the_text_on_any_screen(site, page_of):
    page = page_of("it")
    page.wait_for_function("document.querySelector('#scene canvas')")
    for width, height in ((1920, 1080), (1280, 720), (1024, 768), (390, 844), (1440, 900)):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_function("(w) => document.querySelector('#scene').dataset.key.startsWith(`${w},`)", arg=width)
        assert page.evaluate(OVERLAP, "#scene") == 0, (width, height)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, height)
        assert page.locator("#scene").bounding_box()["height"] >= 150


def test_page_typing_a_saved_company_raises_its_ad_with_the_days_it_ran(site, page_of):
    page = page_of("it")
    _hang(page, [_saved_ad(i, f"Shop {i}", 500 - i * 5) for i in range(80)])
    page.fill("#search input[data-bind=company]", "shop 7")
    assert "Shop 7: annuncio attivo da 465 giorni" in page.inner_text(".stage-note")
    assert page.get_attribute("#peek", "class") == "on"
    page.fill("#search input[data-bind=company]", "")
    assert page.get_attribute("#peek", "class") == ""


def test_page_with_reduced_motion_shows_one_still_picture(site, page_of):
    page = page_of("it")
    page.emulate_media(reduced_motion="reduce")
    page.reload()
    page.wait_for_function("document.querySelector('#scene canvas')")
    assert page.evaluate("Motion.now()") is None and _count(page, "[data-action=still]") == 0
    page.click("#theme button")
    assert page.get_attribute("html", "data-theme") == "dark"


def test_page_theme_is_a_switch_that_keeps_the_choice(site, page_of):
    page = page_of("it")
    switch = page.get_by_role("switch", name="Tema scuro")
    assert switch.get_attribute("aria-checked") == "false"
    switch.click()
    page.wait_for_function("document.documentElement.dataset.theme === 'dark'")
    assert switch.get_attribute("aria-checked") == "true" and page.evaluate("localStorage.getItem('theme')") == "dark"


def test_page_says_what_reading_in_depth_means_and_how_long_it_takes(site, page_of):
    page = page_of("it")
    page.click("[data-action=deep-menu]")
    assert "quante persone hanno raggiunto" in page.inner_text(".lmenu-lead")
    page.wait_for_selector(".lmenu small")
    assert _count(page, ".lmenu [role=menuitemradio]") == 3 and _count(page, ".lmenu small") == 3
    page.click(".lmenu [data-value='20']")
    assert "primi 20" in page.inner_text(".ask-depth") and page.evaluate("S.deep") == 20
    assert _count(page, ".lmenu") == 0


def test_page_opens_on_europe_and_the_uk_and_a_product_still_has_one_market(site, page_of):
    page = page_of("it")
    assert "UE e Regno Unito" in page.inner_text(".ask-country") and _count(page, ".ask-country .flags") == 1
    sent = page.evaluate("""() => new Promise((done) => { const real = window.fetch;
        window.fetch = (url, options) => { if (String(url).includes('/api/pages')) { done(String(url)); return new Promise(() => {}); } return real(url, options); };
        S.company = 'Shop'; document.querySelector('.ask-row .btn').click(); })""")
    assert sent.endswith("country=EU")
    page = page_of("it")
    page.click(".ask-level")
    page.click(".lmenu [data-value=plan]")
    page.click(".ask-get [data-action=project]")
    assert page.input_value("[data-tp=market]") == "IT" and _count(page, "[data-tp=market] [value=EU]") == 0
    page = page_of("it", {**_result(site), "country": "EU"})
    assert "quelli usciti solo altrove restano fuori" in page.text_content("#now .now-how")


def test_page_country_menu_finds_a_country_by_typing_and_by_keyboard(site, page_of):
    page = page_of("it")
    page.click(".ask-country")
    listed = page.evaluate("[...document.querySelectorAll('.place-list section')].map((el) => [el.querySelectorAll('button').length, Boolean(el.querySelector('[data-value=IT]'))])")
    assert listed[0] == [28, True] and listed[1][0] > 180 and not listed[1][1]
    assert page.get_attribute(".area", "aria-pressed") == "true"
    shown = "[...document.querySelectorAll('.place-list button')].filter((el) => el.offsetParent).map((el) => el.textContent)"
    page.fill("#place-find", "unito")
    assert page.evaluate(shown) == ["Regno Unito"]
    page.fill("#place-find", "zzz")
    assert page.evaluate(shown) == [] and page.is_visible(".place-list .none")
    page.keyboard.press("Enter")                                       # nothing found: nothing chosen
    assert page.evaluate("S.country") == "EU"
    page.fill("#place-find", "ital")
    page.keyboard.press("Enter")
    assert page.evaluate("S.country") == "IT" and _count(page, ".lmenu") == 0
    assert page.evaluate("document.activeElement.className") == "ask-country"
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowUp")                                     # from the field up to the area
    page.keyboard.press("Enter")
    assert page.evaluate("S.country") == "EU"
    page.click(".ask-country")
    page.keyboard.press("Escape")
    assert _count(page, ".lmenu") == 0 and page.evaluate("document.activeElement.className") == "ask-country"


def test_page_shows_every_assistant_and_its_state_on_the_opening_screen(site, page_of):
    page = page_of("it")
    page.wait_for_selector(".helpers li")
    assert page.eval_on_selector_all(".helpers strong", "(all) => all.map((el) => el.textContent)") == [
        "Claude Code", "ChatGPT Codex", "Google Antigravity", "Altre app con MCP", "Chat nel browser"]
    page.evaluate("""() => { S.link.quick = { claude: true, skills: { installed: false, modified: [] }, command: 'claude mcp add x', codex_command: 'codex mcp add <b>',
        antigravity_entry: '{"x": {}}', others: { codex: { found: true, connected: false }, antigravity: { found: false, connected: false } } }; S.link.mcp = 'missing'; renderWay(); }""")
    assert page.eval_on_selector_all(".helpers small", "(all) => all.map((el) => el.textContent)") == [
        "Collega", "Collega", "Non trovato", "Copia il codice", "Copia e incolla"]
    asked = []
    page.route("**/api/link/connect", lambda route: (asked.append(route.request.post_data_json), route.fulfill(status=500, json={"error": "command_failed", "detail": "no <i>"})))
    page.click(".helpers [data-value=codex]")
    assert page.inner_text(".helper .command") == "codex mcp add <b>" and asked == []   # nothing runs before the button
    page.click(".helper [data-action=helper-go]")
    page.wait_for_selector(".helper [role=alert]")
    assert asked[0]["assistant"] == "codex" and "no <i>" in page.inner_text(".helper .way-detail")
    page.keyboard.press("Escape")
    page.click(".helpers [data-value=mcp]")
    assert '"mcpServers"' in page.inner_text(".helper .command")


def test_page_search_opens_the_drawing_into_pictures_and_shows_progress(site, page_of):
    page = page_of("it")
    _hang(page, [_saved_ad(i, f"Shop {i}", 500 - i) for i in range(80)])
    page.evaluate("""() => { S.company = 'Shop'; S.job = { status: 'running', phase: 'details', detail: { done: 5, total: 50 }, params: { mode: 'company' } }; render(); }""")
    count = "[document.querySelector('#wall').childElementCount, document.querySelectorAll('#wall .lit').length]"      # tiles, not pictures: a picture that is missing becomes a drawing
    few = page.evaluate(count)
    many = page.evaluate(f"S.job.detail.done = 45; updateProgress(); {count}")
    assert few[0] == many[0] > 20 and 0 < few[1] < many[1] < many[0]
    assert page.inner_text(".live-stepper h2") == "Shop" and _count(page, "#search .home") == 0


def test_page_level_menu_sits_beside_the_country_and_explains_each_level(site, page_of):
    page = page_of("it")
    page.wait_for_selector(".ask-level")
    page.wait_for_function("wallAds !== null")
    page.wait_for_function("""() => { const y = document.querySelector('#search .fields').getBoundingClientRect().y;
        window.__same = window.__y === y ? (window.__same || 0) + 1 : 0; window.__y = y; return window.__same >= 5; }""",
                           polling=150)                                       # the entrance is over: still for 0.75 s
    before = page.locator("#search .fields").bounding_box()["y"]
    page.click(".ask-level")
    assert _count(page, ".lmenu [role=menuitemradio]") == 3 and _count(page, ".lmenu .lv-art") == 3
    for level, question, need in (("data", "spingono di più", "gratis"), ("analysis", "diverso dagli altri", "concorrenti"), ("plan", "provare a me", "numeri della tua attività")):
        words = page.inner_text(f".lmenu [data-action=level-pick][data-value={level}]")
        assert question in words and need in words and "Sceglilo se" in words
    assert page.locator("#search .fields").bounding_box()["y"] == before      # opening the menu moves nothing
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    assert "Livello 2" in page.inner_text(".ask-level") and "differenze" in page.inner_text(".ask-get")
    assert _count(page, ".lmenu") == 0
    page.click(".ask-level")
    page.click(".pick-help[data-value=plan]")
    assert page.get_attribute(".g-pick [data-value=plan]", "aria-pressed") == "true"
    page.click(".g-level [data-action=guide-use]")
    assert _count(page, ".dialog") == 0 and "Livello 3" in page.inner_text(".ask-level")
    assert _count(page, ".ask-get [data-action=project]") == 1                # the test can be prepared without a search
    page.click(".kinds [data-value=compare]")
    assert _count(page, ".ask-level") == 0 and _count(page, ".ask-names input") == 2


def test_page_several_pages_with_one_name_are_chosen_on_the_opening_screen(site, page_of):
    page = page_of("it")
    page.wait_for_function("wallAds !== null")
    found = {"pages": [{"page_id": "1", "name": "Shop <b>", "category": "Retail", "followers": 1200, "instagram": "shop"},
                       {"page_id": "2", "name": "Shop B", "category": "Retail", "followers": 10}], "suggested_page_id": "1"}
    page.evaluate("(found) => { S.company = 'Shop'; S.pages = found; render(); }", found)
    assert page.inner_text("#search h1") == "Quale Shop?" and _count(page, ".choose button") == 2
    assert "Shop <b>" in page.inner_text(".choose") and _count(page, ".choose em") == 1
    page.click("[data-action=choose-back]")
    assert page.input_value("#search input[data-bind=company]") == "Shop"


def test_page_guide_covers_every_step_in_both_languages_and_fits_a_phone(site, page_of):
    for lang in ("it", "en"):
        page = page_of(lang)
        page.wait_for_selector("#tut-btn")
        page.click("#tut-btn")
        assert _count(page, ".guide section[id^=g-]") == 8 and _count(page, ".g-nav a") == 8
        assert "tut." not in page.inner_text(".guide")
        page.click("[data-action=guide-join]")
        page.set_viewport_size({"width": 390, "height": 800})
        assert page.evaluate("document.querySelector('.guide').scrollWidth <= 390")
        page.click(".g-bar [data-value='2']")
        assert _count(page, ".g-words > div") == 13
        page.click(".g-bar [data-value='3']")
        assert _count(page, ".g-words > div") == 4
        page.keyboard.press("Escape")
        assert _count(page, ".guide") == 0 and page.evaluate("document.body.classList.contains('reading')") is False


def test_guide_promises_no_proof_from_how_long_an_ad_ran():
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))
    for lang, words in (("it", ("indizio", "prova")), ("en", ("sign", "proof"))):
        for key in ("kpi.3.d", "tut.limit.works.d"):
            assert all(word in strings[lang][key] for word in words), (lang, key)


def test_page_start_is_one_click_away_from_a_result(site, page_of):
    page = page_of("it")
    page.wait_for_selector(".kinds")
    page.click(".kinds [data-value=keyword]")
    assert page.is_visible("input[data-bind=query]") and page.get_attribute(".kinds [data-value=keyword]", "aria-pressed") == "true"
    _open_options(page)
    assert page.is_hidden(".ways")
    page.click(".opts header [data-action=opts-close]")
    assert _count(page, ".opts") == 0
    page = page_of("it", _result(site))
    assert page.is_visible("#now") and _count(page, "#questions") == 1 and _count(page, "#wall > *") == 0
    page.click(".brand")
    assert page.is_visible(".kinds") and _count(page, "#questions") == 0
    page.keyboard.press("3")                                              # no hidden tab opens from the start page
    assert _count(page, "#questions") == 0
    page.click("[data-action=home-back]")
    assert page.is_visible("#now") and _count(page, "#questions") == 1
    page.click(".topbar [data-action=home]")
    page.wait_for_selector(".stage-row [data-action=quick-reopen]")
    page.click(".stage-row [data-action=quick-reopen]")
    page.wait_for_selector("#questions")


def test_page_audience_shows_women_men_and_age_each_in_its_colour(site, page_of):
    ad = {"library_id": "1", "concept_id": "1", "started": "2026-01-10", "male": 6000, "female": 4000,
          "bands": [1000, 2000, 2000, 2000, 2000, 1000], "male_bands": None, "female_bands": None}
    spread = {"low": 60.0, "high": 60.0, "points": 12, "notable": False}
    group = {"page_id": "9", "page": "Shop", "gender": "Women", "age_min": 25, "age_max": 45, "places": [], "excluded": 0,
             "scope": "country", "ads": [ad], "too_few_people": 0, "state": "beyond", "suggestion": False, "view": "gender",
             "age": 45, "men": spread, "ages": {str(a): {**spread, "low": 50.0, "high": 50.0} for a in (25, 35, 45, 55, 65)}}
    page = page_of("it", _result(site, pubblico={"available": True, "groups": [group]}))
    _part(page, "audience")
    chosen = page.locator(".aud-row").nth(0), page.locator(".aud-row").nth(1)
    assert "Donne" in chosen[0].inner_text() and "25–45 anni" in chosen[1].inner_text()
    assert page.inner_text(".aud-big.men").split() == ["60%", "uomini"]
    assert page.inner_text(".aud-big.age").startswith("50%") and _count(page, ".aud-bands .in") == 3
    colours = page.evaluate("['women', 'men', 'age'].map((k) => getComputedStyle(document.querySelector(`.aud-match .tag.${k} svg`)).stroke)")
    assert len(set(colours)) == 3


SAMPLE_DURATA = {
    "available": True,
    "unit": "concept",
    "mode": "company",
    "active_status": "all",
    "loaded_share": 1.0,
    "window_days": 90,
    "as_of": "2026-11-13",
    "concepts_in_window": 14,
    "active_in_window": 6,
    "ended_in_window": 8,
    "excluded_undated": 0,
    "excluded_invalid": 0,
    "outside_window": 0,
    "max_observed_days": 90,
    "tau_days": 90,
    "median_days": 22.0,
    "median_reached": True,
    "rmst_days": 34.5,
    "milestones": {"7": 0.79, "14": 0.64, "30": 0.43, "60": 0.29, "90": 0.21},
    "curve": [
        {"day": 5, "at_risk": 14, "ended": 3, "survival": 0.7857, "se": 0.1097, "ci_low": 0.4725, "ci_high": 0.9254},
        {"day": 14, "at_risk": 11, "ended": 2, "survival": 0.6429, "se": 0.1281, "ci_low": 0.3433, "ci_high": 0.8332},
        {"day": 22, "at_risk": 9, "ended": 2, "survival": 0.5, "se": 0.1336, "ci_low": 0.2287, "ci_high": 0.7224},
        {"day": 45, "at_risk": 6, "ended": 1, "survival": 0.4167, "se": 0.1337, "ci_low": 0.165, "ci_high": 0.6542},
    ],
    "weibull": {"shape_k": 0.78, "scale_days": 28.4, "regime": "early_cut"},
    "lindy": [{"after_days": 30, "horizon_days": 30, "at_risk": 6, "still_active_share": 0.67}],
    "longest_active": [{"library_id": "101", "days": 85, "started": "2026-08-20"}],
    "fastest_ended": [{"library_id": "202", "days": 3, "started": "2026-11-01", "ended": "2026-11-04"}],
}


def test_page_theme_transition_and_sticky_language_switch(site, page_of):
    page = page_of("it", _result(site))
    assert _count(page, ".topbar #lang [data-action=lang]") == 2
    assert _count(page, ".topbar #theme [role=switch]") == 1
    page.click(".topbar #theme button")
    page.wait_for_function("document.documentElement.dataset.theme === 'dark'", timeout=2000)
    # the new light opens from the switch and leaves nothing behind
    page.wait_for_function("!/daybreak|theme-transition/.test(document.documentElement.className)", timeout=2000)

    assert "in breve" in _drawn(page, "tldrSection").casefold()
    page.click(".topbar [data-action=lang][data-value=en]")
    assert page.evaluate("document.documentElement.lang") == "en"
    assert "at a glance" in _drawn(page, "tldrSection").casefold()
    page.click(".topbar [data-action=mode][data-value=news]")
    assert _count(page, ".topbar #lang [data-action=lang]") == 2
    page.wait_for_selector("#others h1")
    assert "What changed" in page.inner_text("#others .now-q")


def test_page_shows_tldr_and_help_popovers_within_viewport(site, page_of):
    comp = _result(site, durata=SAMPLE_DURATA)
    page = page_of("it", comp)
    tldr = _drawn(page, "tldrSection")
    assert "in breve" in tldr.casefold() and "22 giorni" in tldr

    # Check ? help popovers on table headers inside the Ads tab fit inside 1440px viewport and close on Escape
    _part(page, "ads")
    for idx in range(3):
        btn = page.locator("table.ads thead [data-action=help-toggle]").nth(idx)
        btn.click()
        pop = page.locator(".help-wrap.open .help-pop")
        assert pop.is_visible()
        box = pop.bounding_box()
        assert box and box["x"] >= 0 and box["x"] + box["width"] <= 1440
        page.keyboard.press("Escape")
        assert _count(page, ".help-wrap.open") == 0

    # Open ad drawer, toggle its ? popover, press Escape -> closes popover FIRST without closing drawer
    page.locator("table.ads tbody tr").first.click()
    page.wait_for_selector(".drawer")
    page.locator(".drawer [data-action=help-toggle]").first.click()
    assert _count(page, ".drawer .help-wrap.open") == 1
    page.keyboard.press("Escape")
    assert _count(page, ".drawer .help-wrap.open") == 0 and _count(page, ".drawer") == 1

    # Also verify automatic In breve renders cleanly in keyword mode
    kw = _result(site, mode="keyword", query="standing desk", page=None)
    page = page_of("en", kw)
    assert "keyword sample" in _drawn(page, "tldrSection")


def test_page_durata_section_renders_states_svg_and_runs_endpoint(site, page_of):
    # Keyword mode -> locked bar (inside Durata & survival tab)
    kw = _result(site, mode="keyword", query="standing desk", page=None, fetched_at=None)
    page = page_of("it", kw)
    _part(page, "durata")
    assert "«Azienda»" in page.inner_text(".durata-locked")

    # Partial list -> honest explanation (both low loaded_share and unverified None)
    partial = _result(site, durata={"available": False, "reason": "partial_list", "loaded_share": 0.55, "window_days": 90})
    page = page_of("it", partial)
    _part(page, "durata")
    assert "55%" in page.inner_text(".durata-sec")

    unverified = _result(site, durata={"available": False, "reason": "partial_list", "loaded_share": None, "window_days": 90})
    page = page_of("it", unverified)
    _part(page, "durata")
    assert "non verificata" in page.inner_text(".durata-sec")

    # Populated Durata in Light & Dark, IT & EN
    populated = _result(site, durata=SAMPLE_DURATA)
    for lang, expected_word, expected_small in (("it", "Ne chiude molti nei primi giorni", "Campione piccolo"),
                                                ("en", "Stops many in the first days", "Small sample")):
        page = page_of(lang, populated)
        if lang == "en":
            page.click(".topbar #theme button")
        _part(page, "durata")
        sec = page.inner_text(".durata-sec")
        assert expected_word in sec and expected_small in sec and page.locator(".durata-examples > span").count() == 2
        assert _count(page, ".durata-chart svg path") >= 1
        assert _count(page, ".durata-chart svg polygon") == 1

    # Clicking Run triggers POST /api/durata and updates UI cleanly
    base_res = _result(site)
    page = page_of("it", base_res)
    _part(page, "durata")
    posted = []
    page.route("**/api/durata", lambda route: (
        posted.append(json.loads(route.request.post_data)),
        route.fulfill(status=202, json={"id": "durjob1", "status": "running", "phase": "list"}),
    ))
    page.route("**/api/jobs/durjob1", lambda route: route.fulfill(
        json={"id": "durjob1", "status": "done", "result": {"ok": True, "durata": SAMPLE_DURATA}},
    ))
    page.click("[data-action=durata-window][data-value='120']")
    page.click("[data-action=durata-run]")
    page.wait_for_selector(".durata-chart svg")
    assert posted == [{"page_id": PAGE_ID, "country": "IT", "window_days": 120, "fresh": False}]
    assert "22 giorni" in page.inner_text(".durata-sec")


def test_page_level3_from_the_figures_to_the_reading_of_the_results(site, page_of):
    page = page_of("it", _result(site))
    _part(page, "strategy")
    page.click("[data-action=strat-level][data-value=plan]")
    page.check("[data-tp-kind=contact]")
    page.fill("[data-tp=product]", "Corso")
    for name, value in {"customer_value": "300", "close_rate_pct": "10", "test_budget": "375", "make_cost": "50", "follow": "3000"}.items():
        page.fill(f"[data-tp={name}]", value)
    page.select_option("[data-tp=market]", "DE")                             # no extra fee: 30 a contact
    page.wait_for_function("(document.querySelector('.tp-facts') || {}).textContent?.includes('575\u00a0€')")
    sheet = page.inner_text("#tp-sheet").replace("\u00a0", " ")
    assert "Prova 4 annunci, 93,75 € ciascuno" in sheet and "30 €" in sheet and "75 €" in sheet
    lost = _count(page, ".tp-dots .lost")
    assert f"circa {lost} chiudono in perdita" in sheet and _count(page, ".tp-dots i") == 100

    page.fill("[data-tp-idea='0'][data-part=name]", "Video")
    page.click("[data-action=tp-save]")
    page.wait_for_selector(".tp-book [data-action=tp-open]")
    assert page.evaluate("document.activeElement.dataset.action") == "tp-open"                 # after saving, the next step
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.dataset.part") == "spend"
    assert page.input_value("[data-tp-row='0'][data-part=name]") == "Video"
    for i, (spend, results) in enumerate((("94", "7"), ("94", "2"), ("94,50", "0"), ("94", "3"))):
        page.fill(f"[data-tp-row='{i}'][data-part=spend]", spend)
        page.fill(f"[data-tp-row='{i}'][data-part=results]", results)
    page.click("[data-action=tp-read]")
    page.wait_for_selector(".tp-read")
    assert page.evaluate("document.activeElement.className") == "tp-next"
    read = page.inner_text(".tp-read").replace("\u00a0", " ")
    assert "Alza il budget" in read and "Spegni" in read and "«Video» è il migliore" in read
    assert "Aspetta" not in read and "La prova è finita. Metti i 3.000 € su «Video»" in read

    page.click(".topbar [data-action=lang][data-value=en]")
    assert "Raise the budget" in page.inner_text(".tp-read") and "Your next test" in page.inner_text(".lv-tab")
    page.fill("[data-tp=customer_value]", "x")
    page.wait_for_function("document.querySelector('#tp-sheet').textContent.includes('Correct the marked field')")
    assert "€575" in page.inner_text("#tp-sheet") and page.is_disabled("[data-action=tp-save]")      # a typo does not empty the sheet
    page.fill("[data-tp=customer_value]", "3.000")
    page.wait_for_function("document.querySelector('[data-tp-say=customer_value]').textContent === 'Read as €3,000'")
    page.fill("[data-tp=follow]", "")
    page.wait_for_function("document.querySelector('[data-tp-say=follow]').textContent.includes('the app uses €1,125')")
    page.fill("[data-tp=customer_value]", "300")
    page.fill("[data-tp=test_budget]", "10")
    page.wait_for_function("document.querySelector('#tp-sheet').textContent.includes('too small')")
    assert _count(page, "[data-action=tp-save]") == 0


def _texts(count, seed, tail=lambda i: ""):
    import random
    letters = random.Random(0)
    words = ["".join(letters.choice("bcdfglmnprstvz") + letters.choice("aeiou") for _ in range(letters.randint(2, 4))) for _ in range(900)]
    rng = random.Random(seed)
    return [{"library_id": f"{seed}{i:06d}", "headline": "", "cta": "Shop now", "media_type": "image",
             "body": f"{' '.join(rng.sample(words, 22)).capitalize()} and the {rng.choice(words)} with this. {tail(i)}"} for i in range(count)]


def _keep(companies, name, page_id, ads):
    from datetime import datetime, timezone
    companies.save({"page": {"name": name, "page_id": page_id}, "country": "IT", "ads": ads,
                    "fetched_at": datetime.now(timezone.utc).isoformat()})


def test_differences_endpoints_compare_what_is_on_disk(app):
    client, _ = app
    companies = client.app.state.workspace.companies
    _keep(companies, "Alfa", "11", _texts(30, 1, lambda i: "Free trial" if i < 26 else ""))
    _keep(companies, "Beta", "22", _texts(30, 2))
    known = client.get("/api/rivals?country=it&page_id=11").json()
    assert [c["name"] for c in known["companies"]] == ["Beta"] and known["report"] is None and known["studies"]
    for body in ({"country": "IT", "page_id": "11", "rivals": []}, {"country": "IT", "page_id": "x", "rivals": ["22"]},
                 {"country": "Italy", "page_id": "11", "rivals": ["22"]}):
        assert client.post("/api/differences", json=body).status_code == 400
    job = client.post("/api/differences", json={"country": "IT", "page_id": "11", "rivals": ["22"]}).json()
    for _ in range(200):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] != "running":
            break
        time.sleep(0.02)
    offer = next(row for row in job["result"]["rows"] if row["key"] == "offer")
    assert offer["status"] == "more" and offer["solid"]
    assert client.get("/api/rivals?country=IT&page_id=11").json()["report"]["solid"] == job["result"]["solid"]


def test_page_level2_says_the_widest_difference_and_hands_ideas_to_level3(site, page_of):
    companies = site.web.state.workspace.companies
    _keep(companies, "Kingshot", PAGE_ID, _texts(30, 1, lambda i: "Free trial" if i < 26 else ""))
    _keep(companies, "Beta", "22", _texts(30, 2))
    page = page_of("it", _result(site))
    _part(page, "strategy")
    page.wait_for_selector("[data-df-pick='22']")
    assert page.is_disabled("[data-action=df-run]")
    page.check("[data-df-pick='22']")
    page.click("[data-action=df-run]")
    page.wait_for_selector(".df-head")
    assert page.inner_text(".df-head") == "Kingshot fa un'offerta o un omaggio più spesso degli altri: 87% dei testi, contro 0% di Beta."
    source = page.inner_text(".df-source")
    assert "Libreria inserzioni di Meta" in source and "Google non sono compresi" in source and "Beta 30" in source
    assert "26 su 30" in page.inner_text(".df-row >> nth=0") and "Da provare: " in page.inner_text(".df-next")
    assert page.inner_text("#results").count("Differenze solide") == 1
    page.focus(".df-row [data-action=df-idea] >> nth=0")
    page.keyboard.press("Enter")
    assert page.get_attribute(".df-row [data-action=df-idea] >> nth=0", "aria-pressed") == "true"
    assert page.evaluate("document.activeElement.dataset.action") == "df-idea"          # the keyboard stays where it was
    page.click(".topbar [data-action=lang][data-value=en]")
    assert "makes an offer or gives a gift more often than the others" in page.inner_text(".df-head")
    page.click("[data-action=strat-level][data-value=plan]")
    page.check("[data-tp-kind=product]")
    page.fill("[data-tp=price]", "100")
    page.fill("[data-tp=product_cost]", "40")
    page.wait_for_selector("[data-tp-idea='0']")
    assert page.input_value("[data-tp-idea='0'][data-part=name]") == "Makes an offer or gives a gift"


def test_page_level2_opens_an_example_and_the_guide_shows_the_plan_of_the_engine(site, page_of):
    """The example opens the ad; the sample sheet of the guide comes out of the program with the figures it declares."""
    from ad_library_insights.lab import prova
    result = _result(site)
    companies = site.web.state.workspace.companies
    ads = _texts(30, 1, lambda i: "Free trial" if i < 26 else "")
    ads[0]["library_id"] = result["ads"][0]["library_id"]
    _keep(companies, "Kingshot", PAGE_ID, ads)
    _keep(companies, "Beta", "22", _texts(30, 2))
    page = page_of("it", result)
    assert page.locator(".q-foot a[href^='https://adstransparency.google.com/']").count() == 1
    assert page.evaluate("googleLink({ country: 'IT', ads: [{ landing: 'https://www.shop.example/a' }], signals: {} })").startswith("https://adstransparency.google.com/")
    _part(page, "strategy")
    page.wait_for_selector("[data-df-pick='22'], [data-action=df-choose]")
    if _count(page, "[data-action=df-choose]"):                            # a comparison kept by an earlier test
        page.click("[data-action=df-choose]")
    page.check("[data-df-pick='22']")
    page.click("[data-action=df-run]")
    page.focus(".df-side [data-action=open-ad]")
    page.keyboard.press("Enter")
    page.wait_for_selector("#overlay [role=dialog]")
    for _ in range(3):                                                    # the keyboard stays inside the window
        assert page.evaluate("Boolean(document.activeElement.closest('#overlay')) || document.activeElement === document.body")
        page.keyboard.press("Tab")
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.dataset.action") == "open-ad"
    page.evaluate("S.overlay = { type: 'guide' }; S.guideLevel = 'plan'; renderOverlay()")
    plan = prova.plan(30, 375, 50, 3000)
    shown = page.evaluate("guideOutput('plan')")
    for value in (f">{plan['ads']}<", f">{round(plan['per_ad'])} €<", f">{round(plan['stop'])} €<", f">{round(plan['loss'] * 100)}<"):
        assert value in shown, (value, shown)
    assert all(word in page.evaluate("t('tut.out.plan')") for word in ("30 €", "375 €", "50 €", "3.000 €"))


def test_page_level2_starts_from_a_company_and_level_chosen_is_what_opens(site, page_of):
    page = page_of("it", _result(site, mode="keyword", page=None, query="desk"))
    assert _count(page, "#others[data-o=keyword]") == 1 and _count(page, "#df-table, .df-names") == 0
    assert "Che cosa fa di diverso" not in page.inner_text(".lv-switch")                  # a topic has no competitors
    page.evaluate("(id) => { S.mode = 'company'; S.country = 'IT'; S.level = 'plan'; gate({ mode: 'company', page_id: id }); }", PAGE_ID)
    page.wait_for_selector(".tp-grid")
    assert page.get_attribute(".lv-switch [data-value=plan]", "aria-pressed") == "true"


SAMPLE_RITMO = {
    "available": True,
    "unit": "concept",
    "mode": "company",
    "loaded_share": 1.0,
    "as_of": "2026-11-13",
    "snapshots": 3,
    "source": "snapshots",
    "survivor_bias": False,
    "snapshot_span_days": 28,
    "status": "alert",
    "trigger_ai": True,
    "alerts": ["launch_spike", "format_drift"],
    "sta_lta": {
        "measurable": True,
        "state": "spike",
        "sta_count": 8,
        "lta_total": 16,
        "lta_mean": 2.0,
        "ratio": 4.0,
        "p_value": 0.0021,
        "recent_ids": ["901", "902"],
        "survivor_bias_caveat": True,
        "trigger_ai": True,
        "weeks": [
            {"week_start": "2026-09-12", "week_end": "2026-09-18", "concepts": 2, "is_sta": False},
            {"week_start": "2026-09-19", "week_end": "2026-09-25", "concepts": 1, "is_sta": False},
            {"week_start": "2026-09-26", "week_end": "2026-10-02", "concepts": 3, "is_sta": False},
            {"week_start": "2026-10-03", "week_end": "2026-10-09", "concepts": 2, "is_sta": False},
            {"week_start": "2026-10-10", "week_end": "2026-10-16", "concepts": 2, "is_sta": False},
            {"week_start": "2026-10-17", "week_end": "2026-10-23", "concepts": 2, "is_sta": False},
            {"week_start": "2026-10-24", "week_end": "2026-10-30", "concepts": 2, "is_sta": False},
            {"week_start": "2026-10-31", "week_end": "2026-11-06", "concepts": 2, "is_sta": False},
            {"week_start": "2026-11-07", "week_end": "2026-11-13", "concepts": 8, "is_sta": True},
        ],
    },
    "cusum": {
        "measurable": True,
        "concepts": 24,
        "span_days": 45,
        "split_date": "2026-10-15",
        "drift_detected": True,
        "trigger_ai": True,
        "primary": {
            "format": "video",
            "baseline_share": 0.25,
            "recent_share": 0.75,
            "delta_share": 0.5,
            "cusum_peak": 5.2,
            "threshold": 4.0,
            "direction": "up",
            "changepoint_date": "2026-10-20",
        },
        "example_ids": ["902", "903"],
        "formats": [],
    },
    "littles_law": {
        "measurable": True,
        "active_concepts": 18,
        "launches_28d": 12,
        "window_days": 28,
        "lambda_per_week": 3.0,
        "implied_mean_days": 42.0,
        "steady_state_checked": True,
        "mean_duration_days": 34.5,
        "expected_active": 14.8,
        "balance_ratio": 1.22,
        "balance_state": "balanced",
    },
    "snapshot_series": [],
}


def test_page_ritmo_section_and_news_detail_render_svg_and_alerts(site, page_of):
    # Keyword search must never show Ritmo
    kw = _result(site, mode="keyword", query="standing desk", page=None, ritmo=SAMPLE_RITMO, fetched_at=None)      # the tabs, as in the assistants' page
    page = page_of("it", kw)
    _part(page, "seismo")
    assert _count(page, ".ritmo-sec") == 0
    assert _count(page, ".ritmo-locked") == 1

    # Company mode renders Ritmo in IT/Light and EN/Dark with 9 bars, alert callout, In breve & ? popovers
    comp = _result(site, ritmo=SAMPLE_RITMO)
    for lang, expected_alert, expected_little in (("it", "Picco reale", "In equilibrio"),
                                                  ("en", "Real spike", "Balanced")):
        page = page_of(lang, comp)
        if lang == "en":
            page.click(".topbar #theme button")
        _part(page, "seismo")
        sec = page.locator(".ritmo-sec")
        assert sec.is_visible()
        sec_text = sec.inner_text()
        assert expected_alert in sec_text and expected_little in sec_text and "901" not in sec_text      # an ad is named by its text, not by its number
        assert _count(page, ".ritmo-alert") == 1
        assert _count(page, ".ritmo-chart svg rect") == 9
        assert "ritmo" not in _drawn(page, "tldrSection", "seismo").casefold()               # the first screen answers that, alone

        # Check every ? popover inside .ritmo-sec stays within 1440px viewport and closes on Escape
        help_count = page.locator(".ritmo-sec [data-action=help-toggle]:visible").count()
        assert help_count >= 4
        for idx in range(help_count):
            page.locator(".ritmo-sec [data-action=help-toggle]:visible").nth(idx).click()
            pop = page.locator(".help-wrap.open .help-pop")
            assert pop.is_visible()
            box = pop.bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= 1440
            page.keyboard.press("Escape")
            assert _count(page, ".help-wrap.open") == 0

    # Novita view for company changes containing `ritmo` renders .ritmo-sec without a manual refresh button
    page = page_of("it")
    key = f"company:IT:{PAGE_ID}"
    page.route("**/api/history", lambda route: route.fulfill(json={"subjects": [{
        "key": key, "mode": "company", "label": "Kingshot", "country": "IT", "page_id": PAGE_ID,
        "snapshots": 3, "last_taken_at": "2026-11-13T10:00:00+00:00", "active_ads": 194,
    }]}))
    page.route("**/api/history/changes*", lambda route: route.fulfill(json={
        "available": True,
        "subject": {"key": key, "mode": "company", "label": "Kingshot", "country": "IT", "page_id": PAGE_ID},
        "previous": {"taken_at": "2026-10-14T10:00:00+00:00", "active_ads": 180, "ads_loaded": 180},
        "current": {"taken_at": "2026-11-13T10:00:00+00:00", "active_ads": 194, "ads_loaded": 194},
        "days_between": 30.0,
        "sample": False,
        "counts": {"new": 0, "new_texts": 0, "stopped": 0, "changed": 0},
        "new": [],
        "stopped": [],
        "changed": [],
        "ritmo": SAMPLE_RITMO,
    }))
    page.click(".topbar [data-action=mode][data-value=news]")
    page.wait_for_selector("#others .o-dots")                  # the first search with news opens by itself
    page.evaluate("document.querySelector('#results').innerHTML = newsDetail(S.news)")
    assert _count(page, ".ritmo-chart svg rect") == 9
    assert _count(page, ".ritmo-alert") == 1
    assert _count(page, ".ritmo-sec [data-action=ritmo-refresh]") == 0


def _sample_struttura(lead_id: str) -> dict:
    return {
        "available": True,
        "mode": "company",
        "sample_scope": "company",
        "country": "IT",
        "concepts_total": 10,
        "reach_concentration": {
            "measurable": True, "scope": "market", "country": "IT", "concepts_with_reach": 5,
            "total_read_reach": 100000, "top1_share": 0.60, "top3_share": 0.90, "top20pct_share": 0.60,
            "hhi": 0.41, "normalized_hhi": 0.26, "effective_n": 2.4, "gini": 0.52, "level": "concentrated",
            "leaders": [{"library_id": lead_id, "share": 0.60, "reach": 60000, "cards_read": 1, "cards": 1}],
        },
        "copy_families": {
            "measurable": True, "evaluated": 8, "total_with_text": 8, "capped": False, "threshold": 0.62,
            "families_count": 3, "diversity_ratio": 0.38, "largest_family_share": 0.50, "median_pairwise_ncd": 0.71,
            "top_families": [{"representative_id": lead_id, "size": 4, "share": 0.50, "opening": "Sample lead family", "member_ids": [lead_id]}],
        },
        "shannon": {
            "formats": {"measurable": True, "items": 8, "categories": 2, "entropy_bits": 0.81, "effective_k": 1.75, "evenness": 0.81, "dominant": "video", "dominant_share": 0.75, "label": "balanced"},
            "destinations": {"measurable": True, "items": 8, "categories": 2, "entropy_bits": 0.81, "effective_k": 1.75, "evenness": 0.81, "dominant": "example.com", "dominant_share": 0.75, "label": "balanced"},
        },
        "audience_drift": {"measurable": False, "reason": "too_few_snapshots_with_audience", "snapshots_with_audience": 1},
    }


def _sample_anomalie(lead_id: str) -> dict:
    return {
        "available": True, "mode": "company", "sample_scope": "company", "concepts_checked": 10, "active_checked": 9, "status": "flagged",
        "baselines": {"median_days": 30.0, "median_reach_per_day": 500.0, "median_body_chars": 150.0, "reach_peers": 6},
        "items": [{
            "library_id": lead_id, "kind": "long_live_low_reach", "kinds": ["long_live_low_reach"], "lenses": ["reach", "copy"],
            "strength": 4.2, "opening": "Quiet evergreen concept",
            "detail": "90d on air vs 30d median, yet only 80/day vs 500/day median",
            "metrics": {"days_running": 90, "reach_per_day": 80, "creatives": 2, "body_chars": 140, "impression_rank": 4, "media_type": "video"},
        }],
    }


SAMPLE_PIANKA = {
    "measurable": True, "overlap": 0.78, "band": "moderate", "ads_a": 4, "ads_b": 3,
    "total_reach_a": 50000, "total_reach_b": 40000,
    "shared_segments": [{"country": "IT", "age_range": "25-34", "gender": "female", "share_a": 0.45, "share_b": 0.40}],
    "distinct_a": [{"country": "IT", "age_range": "18-24", "gender": "male", "share_a": 0.30, "share_b": 0.10, "gap": 0.20}],
    "distinct_b": [{"country": "IT", "age_range": "45-54", "gender": "female", "share_a": 0.08, "share_b": 0.35, "gap": 0.27}],
}

SAMPLE_JS_DRIFT = {
    "measurable": True, "js_distance": 0.24, "js_divergence": 0.058, "state": "drifting",
    "top_gainers": [{"country": "IT", "age_range": "35-44", "gender": "female", "before": 0.12, "after": 0.24, "delta": 0.12}],
    "top_losers": [], "from_taken_at": "2026-10-30T10:00:00+00:00", "to_taken_at": "2026-11-13T10:00:00+00:00", "days_between": 14.0, "ads_before": 4, "ads_after": 5, "snapshots_with_audience": 2,
}


def test_page_struttura_anomalie_pianka_and_js_drift(site, page_of):
    base = _result(site)
    lead_id = base["ads"][0]["library_id"]
    comp = _result(site, struttura=_sample_struttura(lead_id), anomalie=_sample_anomalie(lead_id))

    for lang, expected_fam, expected_anom in (("it", "3 testi diversi", "Annunci fuori schema"),
                                              ("en", "3 different texts", "Out-of-pattern ads")):
        page = page_of(lang, comp)
        if lang == "en":
            page.click(".topbar #theme button")
        _part(page, "structure")
        assert page.locator(".struttura-sec").is_visible()
        assert page.locator(".anomalie-sec").is_visible()
        assert expected_fam in page.inner_text(".struttura-sec") or expected_fam in _drawn(page, "tldrSection")
        assert expected_anom in page.inner_text(".anomalie-sec")

        # Every ? popover inside .struttura-sec and .anomalie-sec stays in 1440px viewport & closes on Escape
        for sel in (".struttura-sec [data-action=help-toggle]:visible", ".anomalie-sec [data-action=help-toggle]:visible"):
            cnt = page.locator(sel).count()
            assert cnt >= 1
            for idx in range(cnt):
                page.locator(sel).nth(idx).click()
                pop = page.locator(".help-wrap.open .help-pop")
                assert pop.is_visible()
                box = pop.bounding_box()
                assert box and box["x"] >= 0 and box["x"] + box["width"] <= 1440
                page.keyboard.press("Escape")
                assert _count(page, ".help-wrap.open") == 0

    # Clicking an anomaly card opens the ad drawer cleanly
    page = page_of("it", comp)
    _part(page, "structure")
    page.locator(".anom-card").first.click()
    page.wait_for_selector(".drawer")
    assert _count(page, ".drawer") == 1
    page.keyboard.press("Escape")
    assert _count(page, ".drawer") == 0

    # Keyword mode ALSO renders .struttura-sec and .anomalie-sec with sample label
    kw_str = {**_sample_struttura(lead_id), "mode": "keyword", "sample_scope": "keyword_sample"}
    kw_anom = {**_sample_anomalie(lead_id), "mode": "keyword", "sample_scope": "keyword_sample"}
    kw = _result(site, mode="keyword", query="standing desk", page=None, struttura=kw_str, anomalie=kw_anom, fetched_at=None)
    page = page_of("it", kw)
    _part(page, "structure")
    assert "parola chiave" in page.inner_text(".struttura-sec").casefold()
    assert "parola chiave" in page.inner_text(".anomalie-sec").casefold()

    # Compare sheet renders Pianka section + updates buildCompareBrief
    page = page_of("it")
    cmp_payload = {
        "mode": "compare", "country": "IT",
        "sides": [base, {**base, "page": {**base["page"], "name": "Beta Co"}}],
        "comparison": {
            "names": {"a": "Kingshot", "b": "Beta Co"},
            "country": "IT", "rows": [], "highlights": [],
            "audience_overlap": SAMPLE_PIANKA, "note": "Note",
        },
    }
    page.evaluate("""(r) => { S.mode = 'compare'; S.result = r; S.resultMode = 'compare'; S.cmp = null; render(); }""", cmp_payload)
    page.wait_for_selector("#others h1")
    assert "78%" in page.evaluate("compareSheet(S.result)")
    assert "Pianka" in page.evaluate("buildCompareBrief(S.result)")
    said = page.locator("#o-alike")                                  # and on the page itself, under the ages
    assert said.count() == 1 and not said.locator("p").first.is_visible()
    said.locator("summary").click()
    words = said.inner_text()
    assert "78%" in words and "Pianka" in words and "donne 25\u2060–\u206034, Italia (45% e 40%)" in words
    assert "Pesano di più per Kingshot: uomini 18" in words and "Pesano di più per Beta Co: donne 45" in words

    # Novita view renders JS drift bar when /api/history/changes includes audience_drift
    page = page_of("it")
    key = f"company:IT:{PAGE_ID}"
    page.route("**/api/history", lambda route: route.fulfill(json={"subjects": [{
        "key": key, "mode": "company", "label": "Kingshot", "country": "IT", "page_id": PAGE_ID,
        "snapshots": 3, "last_taken_at": "2026-11-13T10:00:00+00:00", "active_ads": 194,
    }]}))
    page.route("**/api/history/changes*", lambda route: route.fulfill(json={
        "available": True,
        "subject": {"key": key, "mode": "company", "label": "Kingshot", "country": "IT", "page_id": PAGE_ID},
        "previous": {"taken_at": "2026-10-30T10:00:00+00:00", "active_ads": 180, "ads_loaded": 180},
        "current": {"taken_at": "2026-11-13T10:00:00+00:00", "active_ads": 194, "ads_loaded": 194},
        "days_between": 14.0, "sample": False,
        "counts": {"new": 0, "new_texts": 0, "stopped": 0, "changed": 0},
        "new": [], "stopped": [], "changed": [],
        "audience_drift": SAMPLE_JS_DRIFT,
    }))
    page.click(".topbar [data-action=mode][data-value=news]")
    page.wait_for_selector("#others .o-dots")
    assert "In spostamento" in page.evaluate("newsDetail(S.news)")
    page.click("#o-moved summary")
    words = page.inner_text("#o-moved")
    assert "0,24" in words and "Jensen-Shannon" in words and "Italia (dal 12% al 24%)" in words and "scese" not in words


def test_page_mobile_layout_has_no_overflow_and_clamps_popovers(site, page_of):
    base = _result(site)
    lead_id = base["ads"][0]["library_id"]
    comp = _result(site, struttura=_sample_struttura(lead_id), anomalie=_sample_anomalie(lead_id), durata=SAMPLE_DURATA, ritmo=SAMPLE_RITMO)
    page = page_of("it", comp)
    page.set_viewport_size({"width": 420, "height": 900})
    for tab in ("overview", "ads", "seismo", "durata", "structure", "strategy"):
        _part(page, tab)
        assert page.evaluate("() => document.documentElement.scrollWidth <= 420"), tab

    _part(page, "strategy")
    page.click("[data-action=strat-level][data-value=plan]")
    page.check("[data-tp-kind=product]")
    page.fill("[data-tp=price]", "100")
    page.fill("[data-tp=product_cost]", "40")
    page.wait_for_selector(".tp-dots")
    assert page.evaluate("() => document.documentElement.scrollWidth <= 420")

    _part(page, "structure")
    page.wait_for_selector(".struttura-sec")
    for sel in (".struttura-sec [data-action=help-toggle]:visible", ".anomalie-sec [data-action=help-toggle]:visible"):
        cnt = page.locator(sel).count()
        assert cnt >= 1
        for idx in range(cnt):
            btn = page.locator(sel).nth(idx)
            btn.scroll_into_view_if_needed()
            btn.click()
            pop = page.locator(".help-wrap.open .help-pop")
            assert pop.is_visible()
            box = pop.bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= 420
            page.keyboard.press("Escape")

    _part(page, "ads")
    page.wait_for_selector("table.ads")
    cnt = page.locator("table.ads thead [data-action=help-toggle]:visible").count()        # on a phone each row says its own figures
    assert cnt == 0 and page.locator("#ads-tbody tr").first.locator("td").nth(6).is_visible()
    for idx in range(cnt):
        btn = page.locator("table.ads thead [data-action=help-toggle]").nth(idx)
        btn.scroll_into_view_if_needed()
        btn.click()
        pop = page.locator(".help-wrap.open .help-pop")
        assert pop.is_visible()
        box = pop.bounding_box()
        assert box and box["x"] >= 0 and box["x"] + box["width"] <= 420
        page.keyboard.press("Escape")


def test_page_v05_i18n_singulars_currency_and_popover_scroll(site, page_of):
    base = _result(site)
    lead_id = base["ads"][0]["library_id"]
    anom = _sample_anomalie(lead_id)
    anom["items"][0]["metrics"]["days_running"] = 1
    anom["items"][0]["metrics"]["creatives"] = 1
    strutt = _sample_struttura(lead_id)
    strutt["copy_families"]["top_families"][0]["size"] = 1
    rit = {**SAMPLE_RITMO, "snapshots": 1}

    comp = _result(site, struttura=strutt, anomalie=anom, ritmo=rit)
    page = page_of("it", comp)
    assert "1 annuncio in contrasto" in _drawn(page, "tldrSection")

    # 1. Localized Italian Annunci fuori schema detail + singulars across tabs
    _part(page, "structure")
    page.wait_for_selector(".anomalie-sec")
    detail = page.inner_text(".anom-detail")
    assert "al giorno" in detail and "mediana" in detail
    assert "on air" not in detail and "/day" not in detail
    meta = page.inner_text(".anom-meta")
    assert "1 giorno" in meta and "1 creativit" in meta
    assert "1 testo (" in page.inner_text(".fam-chip")

    # 2. Scrolling closes open help popover instead of leaving it detached
    page.set_viewport_size({"width": 1440, "height": 500})
    btn = page.locator(".anomalie-sec [data-action=help-toggle]:visible").first
    btn.scroll_into_view_if_needed()
    btn.click()
    assert _count(page, ".help-wrap.open") == 1
    page.evaluate("() => window.scrollBy(0, -180)")
    page.wait_for_function("() => document.querySelectorAll('.help-wrap.open').length === 0")
    page.set_viewport_size({"width": 1440, "height": 900})

    _part(page, "seismo")
    assert "questa sola ricerca" in page.inner_text(".ritmo-note")

    # 3. Search input widened so English/Italian placeholder is not truncated
    _part(page, "ads")
    assert page.evaluate("() => document.querySelector('.tbl-search').getBoundingClientRect().width") >= 225

    # 4. gender.unknown localizes in both IT and EN compare segments
    pianka_unk = {
        **SAMPLE_PIANKA,
        "shared_segments": [{"country": "US", "age_range": "25-34", "gender": "unknown", "share_a": 0.45, "share_b": 0.40}],
    }
    cmp_payload = {
        "mode": "compare", "country": "US",
        "sides": [base, {**base, "page": {**base["page"], "name": "Beta Co"}}],
        "comparison": {
            "names": {"a": "Kingshot", "b": "Beta Co"},
            "country": "US", "rows": [], "highlights": [],
            "audience_overlap": pianka_unk, "note": "Note",
        },
    }
    page.evaluate("""(r) => { S.mode = 'compare'; S.result = r; S.resultMode = 'compare'; S.cmp = null; render(); }""", cmp_payload)
    page.wait_for_selector("#others h1")
    assert "Non indicato" in page.evaluate("compareSheet(S.result)")
    page.click(".topbar [data-action=lang][data-value=en]")
    assert "Unknown" in page.evaluate("compareSheet(S.result)")

    # 5. The sheet of level 3 shows € for eurozone markets and only the figure elsewhere
    page = page_of("it")
    page.evaluate("ACTIONS.project()")
    page.check("[data-tp-kind=product]")
    page.fill("[data-tp=price]", "100")
    page.fill("[data-tp=product_cost]", "40")
    page.select_option("[data-tp=market]", "IT")
    page.wait_for_function("(document.querySelector('.tp-facts') || {}).textContent?.includes('€')")
    page.select_option("[data-tp=market]", "US")
    page.wait_for_function("!document.querySelector('.tp-facts').textContent.includes('€')")

def test_studio_five_tabs_keyboard_collapse_and_grid_view(site, page_of):
    res = _result(site, ritmo=SAMPLE_RITMO)
    page = page_of("it", res)
    assert page.is_visible("#now [data-action=search-expand]")
    for key, question in (("2", "q-ads"), ("6", "q-do"), ("1", "now")):              # each number goes to its question
        page.keyboard.press(key)
        page.wait_for_function(f"Math.abs(document.getElementById('{question}').getBoundingClientRect().top) < 200"
                               f" || innerHeight + scrollY >= document.documentElement.scrollHeight - 2")

    page = page_of("it", {**res, "mode": "keyword", "query": "standing desk", "page": None, "fetched_at": None})
    for key, expected_tab in (("2", "ads"), ("3", "audience"), ("4", "seismo"), ("5", "durata"), ("6", "structure"),
                              ("7", "strategy"), ("1", "overview")):
        page.keyboard.press(key)
        assert page.get_attribute(f"[data-action=rtab][data-value={expected_tab}]", "aria-selected") == "true"
    page.keyboard.press("ArrowRight")
    assert page.get_attribute("[data-action=rtab][data-value=ads]", "aria-selected") == "true"
    page.keyboard.press("ArrowLeft")
    assert page.get_attribute("[data-action=rtab][data-value=overview]", "aria-selected") == "true"
    page = page_of("it", res)

    _part(page, "ads")
    page.click("[data-action=ads-view][data-value=cards]")
    assert _count(page, ".ads-grid .ad-card") >= 1
    page.locator(".ads-grid .ad-card").first.click()
    page.wait_for_selector(".drawer")
    first_id = page.evaluate("S.overlay.id")
    page.click("[data-action=ad-step][data-value='1']")
    if len(res["ads"]) > 1:
        assert page.evaluate("S.overlay.id") != first_id
    page.keyboard.press("Escape")

    page.keyboard.press("/")
    page.wait_for_selector("#search input[type=text]")
    assert page.evaluate("document.activeElement === document.querySelector('#search input[type=text]')")


def test_the_report_button_appears_when_claude_is_found_after_the_results(site, page_of):
    page = page_of("en", link=(READY, "connected"))
    page.wait_for_function("S.link.mcp === 'connected'")
    page.evaluate("([r, id]) => { S.link.quick = null; S.mode = r.mode; S.result = r; S.resultMode = r.mode; S.jobId = id; render(); }", [_result(site), site.job["id"]])
    _part(page, "strategy")
    assert _count(page, "[data-action=ai-run]") == 0
    page.evaluate("loadLink()")
    page.wait_for_selector("[data-action=ai-run]", timeout=5000)


def test_in_page_ai_runner_and_video_hook_inspection(site, page_of):
    res = _result(site)
    lead_id = "123456789012"
    res["ads"][0]["library_id"] = lead_id
    res["ads"][0]["media_type"] = "video"
    page = page_of("en", res, link=(READY, "connected"))

    posted_ai = []
    page.route("**/api/ai/run", lambda route: (
        posted_ai.append({"headers": route.request.headers, "body": json.loads(route.request.post_data)}),
        route.fulfill(status=202, json={"id": "ai1", "status": "running", "folder_name": "pack-1", "level": "analysis"}),
    ))
    page.route("**/api/ai/jobs/ai1", lambda route: route.fulfill(json={
        "id": "ai1",
        "status": "done",
        "folder_name": "pack-1",
        "markdown": f"## Diagnosis\n<script>window.__xss=1</script>\nLead concept {lead_id} dominates.",
        "audit": {"status": "ok", "checked_ad_ids": [lead_id], "warning_count": 0, "warnings": []},
    }))

    _part(page, "strategy")
    page.wait_for_function("(document.querySelector('[data-action=ai-run]') || { disabled: true }).disabled === false")
    page.click("[data-action=ai-run]")
    page.wait_for_selector(".ai-report-view")
    assert len(posted_ai) == 1 and len(posted_ai[0]["headers"]["x-run-token"]) == 32
    assert page.evaluate("Boolean(window.__xss)") is False
    assert _count(page, ".audit-pill.ok") == 1

    page.click(".ai-report-view .id-link")
    page.wait_for_selector(".drawer")

    page.route("**/api/video/inspect", lambda route: route.fulfill(json={
        "ok": True,
        "ad_id": lead_id,
        "duration": 15.2,
        "width": 1080,
        "height": 1920,
        "aspect_ratio": "9:16",
        "hook_sheet": None,
        "body_sheet": None,
    }))
    page.click("[data-action=video-inspect]")
    page.wait_for_function("document.querySelector('.vid-inspect-box').innerText.includes('9:16')")
    assert "15.2" in page.inner_text(".vid-inspect-box")


def test_v08_zalando_ritmo_preserved(site, page_of):
    comp = _result(site, ritmo=SAMPLE_RITMO)
    page = page_of("it", comp)

    durata_calls = []
    page.route("**/api/durata", lambda route: (
        durata_calls.append(json.loads(route.request.post_data or "{}")),
        route.fulfill(status=202, json={"id": "durjob_partial", "status": "running", "phase": "list"}),
    ))
    page.route("**/api/jobs/durjob_partial", lambda route: route.fulfill(
        json={"id": "durjob_partial", "status": "done", "result": {
            "ok": True,
            "durata": {"available": False, "reason": "partial_list", "loaded_share": 0.57, "window_days": 90},
        }},
    ))

    # Overview renders prominent Hero title and verdict mini-legend
    assert "in breve" in _drawn(page, "tldrSection").casefold()

    # Switching across tabs never triggers automatic /api/durata calls
    for tab in ("seismo", "durata", "ads", "strategy"):
        _part(page, tab)
    assert durata_calls == []

    # Tab 2 renders open tier panel
    _part(page, "ads")
    assert "Sta scalando" in page.text_content(".tier-panel")

    # Explicit Durata run returning partial_list must never overwrite active-ads Ritmo
    _part(page, "durata")
    page.click("[data-action=durata-run]")
    page.wait_for_function("document.querySelector('.durata-sec').innerText.includes('57%')")
    assert len(durata_calls) == 1
    _part(page, "seismo")
    assert _count(page, ".ritmo-chart svg rect") == 9

def test_mode_switch_from_compare_never_blanks_company_or_keyword_and_guard_regressions(site, page_of):
    """Switching from Compare to Company/Keyword must expand the search form (never blank screen),
    pressing Enter in #tbl-q must not submit a new search, clicking inside .help-pop must not close it,
    unknown ad IDs must not leave an orphan .scrim, and level 3 must compute even when #search is open."""
    page = page_of("it")
    page.wait_for_selector("input[data-bind=company]")

    # 1. Populate a completed Compare result
    page.evaluate("""() => {
      const adA = {
        library_id: '111111111111', advertiser: 'Zalando', body: 'Zalando black friday deal',
        media_type: 'video', score: 88, verdict: 'scaling', reliability: 'high', days_running: 14, creatives: 4,
      };
      const adB = {
        library_id: '222222222222', advertiser: 'Tezenis', body: 'Tezenis winter capsule',
        media_type: 'image', score: 71, verdict: 'holding', reliability: 'high', days_running: 30, creatives: 2,
      };
      S.mode = 'compare';
      S.resultMode = 'compare';
      S.company = 'Zalando';
      S.companyB = 'Tezenis';
      S.result = {
        mode: 'compare', country: 'IT',
        sides: [
          { query: 'Zalando', page: { name: 'Zalando', page_id: '111', category: 'Retail', followers: 1000 }, ads_parsed: 5, ads: [adA] },
          { query: 'Tezenis', page: { name: 'Tezenis', page_id: '222', category: 'Retail', followers: 500 }, ads_parsed: 3, ads: [adB] },
        ],
        comparison: {
          names: { a: 'Zalando', b: 'Tezenis' },
          highlights: [],
          rows: [{ group: 'volume', key: 'active_ads', kind: 'number', a: 5, b: 3 }],
          audience_overlap: { measurable: false },
        },
      };
      render();
    }""")
    page.wait_for_selector("#others[data-o=compare]")

    # 2. Switch Compare -> Company: must show full Company form (NOT collapsed blank screen)
    page.click("[data-action=mode][data-value=company]")
    assert _count(page, ".search-compact") == 0
    assert page.locator("input[data-bind=company]").is_visible()
    assert page.locator("#results").inner_text().strip() == ""

    # 3. Switch Company -> Keyword: must show full Keyword form (NOT collapsed blank screen)
    page.click("[data-action=mode][data-value=keyword]")
    assert _count(page, ".search-compact") == 0
    assert page.locator("input[data-bind=query]").is_visible()
    assert page.locator("#results").inner_text().strip() == ""

    # 4. Switch back -> Compare: comparison sheet restores cleanly
    page.click(".kinds [data-value=compare]")
    assert page.locator("#others[data-o=compare] h1").is_visible()

    # 5. Load a Company result and test #tbl-q Enter, .help-pop click, unknown ad ID scrim, and Tab 6 simulator sync
    search_requests = []
    page.route("**/api/pages*", lambda r: (search_requests.append(r.request.url), r.fulfill(status=200, content_type="application/json", body='{"pages":[]}')))
    page.route("**/api/jobs", lambda r: (search_requests.append(r.request.url), r.fulfill(status=200, content_type="application/json", body='{}')))

    page.evaluate("""() => {
      S.mode = 'company';
      S.resultMode = 'company';
      S.level = 'plan';
      S.levelOpen = true;
      S.searchExpandedManual = true;
      S.tab = 'ads';
      S.stratLevel = 'plan';
      S.result = {
        mode: 'company', country: 'IT', ads_parsed: 2, from_cache: false,
        request: { mode: 'company', country: 'IT', level: 'plan', deep: 10, frames: false },
        page: { name: 'Zalando', page_id: '111', category: 'Retail', followers: 1000 },
        signals: {
          active_ads: 2, video_share: 0.5, new_per_week: 2, started_last_30_days: 2, share_started_last_30_days: 1,
          reach: { available: false }, languages: [], platforms: [], buttons: [], destinations: [],
          copy_patterns: { reused_texts: [] },
        },
        ads: [
          { library_id: '111111111111', advertiser: 'Zalando', body: 'Alpha jacket offer', media_type: 'video', score: 88, verdict: 'scaling', reliability: 'high', days_running: 14, creatives: 4 },
          { library_id: '222222222222', advertiser: 'Zalando', body: 'Beta boots promo', media_type: 'image', score: 62, verdict: 'holding', reliability: 'medium', days_running: 25, creatives: 2 },
        ],
      };
      render();
    }""")
    page.wait_for_selector("#tbl-q")
    page.fill("#tbl-q", "Alpha")
    page.press("#tbl-q", "Enter")
    assert search_requests == []
    assert _count(page, "#ads-tbody tr") == 1

    # Clicking an unknown ad ID must NOT leave a dark .scrim blocking the page
    page.evaluate("ACTIONS['open-ad']('999999999999999')")
    assert _count(page, "#overlay .scrim") == 0

    # The figures of level 3 are computed even when the search is open
    _part(page, "strategy")
    page.check("[data-tp-kind=product]")
    page.fill("[data-tp=price]", "100")
    page.fill("[data-tp=product_cost]", "40")
    page.wait_for_selector(".tp-facts")
    before = page.inner_text(".tp-facts dd >> nth=0")
    page.fill("[data-tp=price]", "300")
    page.wait_for_function("(old) => document.querySelector('.tp-facts dd').textContent !== old", arg=before)

def test_durata_backend_preserves_and_syncs_ritmo(monkeypatch, tmp_path):
    """Durata returning partial_list must preserve valid active-ads ritmo on both source.result and job.result."""
    from ad_library_insights import service
    from ad_library_insights.client import AdLibraryClient
    from ad_library_insights.web.app import Job

    valid_ritmo = {"available": True, "sta_lta": {"state": "spike", "ratio": 3.08, "weeks": []}}
    partial_durata = {
        "durata": {"available": False, "reason": "partial_list", "loaded_share": 0.57, "window_days": 90},
        "ritmo": {"available": False, "reason": "partial_list", "loaded_share": 0.57},
    }

    async def fake_analyze_durata(*_a, **_k):
        return partial_durata

    monkeypatch.setattr(service, "analyze_durata", fake_analyze_durata)
    asgi = create_app(client=AdLibraryClient(renderer=lambda *_a, **_k: None), home=tmp_path)
    space = asgi.state.workspace
    src = Job(
        id="src1",
        params={"mode": "company", "country": "IT", "page_id": "111"},
        status="done",
        raw={"page": {"page_id": "111"}, "ads": [{"library_id": "1"}], "ritmo": dict(valid_ritmo)},
        result={"page": {"page_id": "111"}, "ads": [{"library_id": "1"}], "ritmo": dict(valid_ritmo)},
    )
    space.jobs[src.id] = src
    with TestClient(asgi) as http:
        res = http.post("/api/durata", json={"page_id": "111", "country": "IT", "window_days": 90})
        assert res.status_code == 202
        jid = res.json()["id"]
        djob = None
        for _ in range(50):
            djob = http.get(f"/api/jobs/{jid}").json()
            if djob["status"] != "running":
                break
            time.sleep(0.05)

    assert djob["status"] == "done"
    assert src.result["ritmo"]["available"] is True
    assert djob["result"]["ritmo"]["available"] is True
    assert djob["result"]["durata"]["reason"] == "partial_list"


def test_ai_run_rejects_second_concurrent_run_with_409(tmp_path):
    """Only one Claude Code CLI run may be active at a time in Workspace."""
    from ad_library_insights.client import AdLibraryClient
    from ad_library_insights.web.app import Job

    asgi = create_app(client=AdLibraryClient(renderer=lambda *_a, **_k: None), home=tmp_path)
    space = asgi.state.workspace
    space.jobs["j1"] = Job(
        id="j1",
        params={"mode": "company", "country": "IT", "page_id": "111", "level": "analysis", "deep": 10, "frames": False},
        status="done",
        raw={"mode": "company", "country": "IT", "ads": [{"library_id": "1"}]},
        result={"mode": "company", "country": "IT", "ads": [{"library_id": "1"}]},
    )
    space.ai_jobs["busy1"] = {"id": "busy1", "status": "running", "level": "analysis"}

    tok = "c" * 32
    headers = {"Origin": "http://127.0.0.1:8765", "Sec-Fetch-Site": "same-origin", "X-Run-Token": tok}
    with TestClient(asgi, base_url="http://127.0.0.1:8765") as client:
        res = client.post(
            "/api/ai/run",
            json={"token": tok, "job_id": "j1", "level": "analysis", "ads": 1, "lang": "it"},
            headers=headers,
        )
    assert res.status_code == 409
    assert res.json() == {"error": "already_running"}


def test_ai_report_renders_markdown_tables_safely_with_id_links(site, page_of):
    """AI Markdown reports must render pipe tables into table.md-table safely with Ad ID links."""
    res = _result(site, request={"mode": "company", "country": "IT", "level": "plan", "deep": 10, "frames": False})
    ad_id = res["ads"][0]["library_id"]
    page = page_of("it", res)
    _part(page, "strategy")
    page.wait_for_selector(".lv-ai")
    page.evaluate(
        """(id) => {
          S.aiJob = {
            id: 'ai-tbl', level: 'analysis',
            status: 'done',
            markdown: [
              '## Piano 7 giorni',
              '',
              '| Giorno | Cosa | Chi |',
              '| --- | --- | --- |',
              `| 1 | Test messaggio ${id} | Tu <img src=x onerror="window.__xss=1"> |`,
              '',
              '- Nota finale con id ' + id,
            ].join('\\n'),
            audit: { status: 'ok', checked_ad_ids: [id], warning_count: 0, warnings: [] },
          };
          renderResults();
        }""",
        ad_id,
    )
    page.wait_for_selector(".ai-report-view table.md-table")
    assert _count(page, ".ai-report-view table.md-table thead th") == 3
    assert _count(page, ".ai-report-view table.md-table tbody td") == 3
    assert _count(page, ".ai-report-view table.md-table .id-link") == 1
    # the points to review are written out, not only counted
    page.evaluate("""() => { S.aiJob.audit = { checked_ad_ids: [], warning_count: 2, warnings: [
      { code: 'unknown_ad_id', id: '123456789012345', line: '- **Primo**: id 123456789012345' }, { code: 'project_number_mismatch', line: 'Fermati a 999 <img src=x onerror="window.__xss=1">' }] };
      renderResults(); }""")
    assert page.locator("#ai-job-region > ul li").all_inner_texts() == [
        "L'annuncio 123456789012345 non è tra quelli letti: controlla o togli la frase. Primo: id 123456789012345",
        'La cifra non è quella calcolata dall\'app. Fermati a 999 <img src=x onerror="window.__xss=1">']
    assert page.evaluate("Boolean(window.__xss)") is False


def test_report_keeps_quotes_and_lists_inside_lists(page_of, site):
    """A report by Claude opens with a quoted note and puts the evidence under its heading."""
    page = page_of("it", _result(site))
    draw = "(md) => { const d = document.createElement('div'); d.innerHTML = renderMarkdownSafe(md); return d.innerHTML; }"
    assert page.evaluate(draw, "> **Limite:** nota\n>\n> seconda") == "<p><strong>Limite:</strong> nota</p><p>seconda</p>"
    assert page.evaluate(draw, "- Prova:\n  - uno\n\n  - due\n    - tre\n- fine\n\ntesto") == (
        "<ul><li>Prova:<ul><li>uno</li><li>due<ul><li>tre</li></ul></li></ul></li><li>fine</li></ul><p>testo</p>")
    assert page.evaluate(draw, "  - uno\n- due\n#### Titolo") == "<ul><li>uno</li></ul><ul><li>due</li></ul><h3>Titolo</h3>"
    assert page.evaluate(draw, "> - uno\n>   - due\n---\n> | a | b |\n> |---|---|\n> | 1 | 2 |").count("<ul>") == 2
    assert "<td>2</td>" in page.evaluate(draw, "> | a | b |\n> |---|---|\n> | 1 | 2 |") and page.evaluate(draw, "a\n\n---\nb") == "<p>a</p><p>b</p>"
    assert page.evaluate("""() => ['unknown_ad_id', 'too_recent_cited_as_winner', 'project_number_mismatch', 'reach_claimed_without_data',
        'forbidden_competitor_claim', 'unmeasured_survival_claim'].every((code) => hasT(`now.ai.${code}`))""")
    assert page.evaluate(draw, "*Nota* su 2 * 3 * 4") == "<p><em>Nota</em> su 2 * 3 * 4</p>"
    assert page.evaluate(draw, "> <img src=x onerror=alert(1)>") == "<p>&lt;img src=x onerror=alert(1)&gt;</p>"


def test_job_active_status_all_and_partial_zero_compare(app):
    """Active and ended ads are read together unless asked otherwise, and 0-vs-N compare still produces a table."""
    client, studio = app
    assert client.post("/api/jobs", json={"mode": "company", "page_id": PAGE_ID, "country": "IT",
                                          "active_status": "bogus"}).status_code == 400
    hist_job = run_job(client, mode="company", page_id=PAGE_ID, country="IT", level="data",
                       deep=1, page_name="Historic Brand")
    assert hist_job["status"] == "done"
    assert hist_job["result"]["request"]["active_status"] == "all"
    assert hist_job["result"]["ads"]
    assert hist_job["result"]["changes"]["reason"] == "first_search"
    assert len(client.get("/api/history").json()["subjects"]) == 1            # its active ads are the first snapshot

    # Compare where side A returns 0 active ads and side B returns normal ads
    orig_renderer = studio.client._renderer

    async def zero_for_empty(url, **kwargs):
        if "view_all_page_id=999000111" in url:
            from ad_library_insights.browser import PageSnapshot
            return PageSnapshot(url=url, status_code=200, page_text="0 results", cards=[], edges=[], total_count=0)
        return await orig_renderer(url, **kwargs)

    studio.client._renderer = zero_for_empty
    cmp_job = run_job(client, mode="compare", page_id="999000111", page_id_b=PAGE_ID,
                      page_name="Paused Local Club", page_name_b="Active Rival",
                      country="IT", level="data", deep=1)
    assert cmp_job["status"] == "done"
    cmp_res = cmp_job["result"]
    assert cmp_res["comparison"] is not None
    assert cmp_res["comparison"]["names"]["a"] == "Paused Local Club"
    assert len(cmp_res["sides"][0]["ads"]) == 0 and len(cmp_res["sides"][1]["ads"]) > 0


def test_page_zero_active_notice_above_fold_with_retry_all_button(site, page_of):
    """When 0 active ads return, the notice banner sits right below .fields (above the saved searches) with a 1-click historic retry."""
    page = page_of("it")
    page.evaluate("""() => {
      S.mode = 'company';
      S.company = 'Local Club';
      S.notice = {
        key: 'error.no_results.active',
        vars: { country: region('IT') },
        err: false,
        canRetryAll: true,
        retryParams: { mode: 'company', page_id: '684710991949277', country: 'IT', level: 'data', deep: 10, frames: false, active_status: 'all' },
      };
      render();
    }""")
    page.wait_for_selector(".notice-banner [data-action=retry-all]")
    fields_box = page.locator("#search .fields").bounding_box()
    banner_box = page.locator("#search .notice-banner").bounding_box()
    saved_box = page.locator("#search .stage-row").bounding_box()
    assert fields_box and banner_box and saved_box
    assert fields_box["y"] < banner_box["y"] < saved_box["y"] < 900


def test_page_single_concept_avoids_contradictory_score_and_unread_reach_label(site, page_of):
    """A 1-concept result must not show 'Nella media' + '91/100', and unread reach must not say 'Non pubblicata'."""
    res = _result(site)
    one_ad = {**res["ads"][0], "verdict": "average", "score": 91.0, "single_concept": True, "reach": None, "card_reach": None}
    single = {
        **res,
        "ads": [one_ad],
        "distinct_ads": 1,
        "deep": {"read": 0, "concepts": 0, "requested": 0, "ceiling": 0, "capped": False},
        "request": {"mode": "company", "country": "IT", "level": "data", "deep": 0, "frames": False, "active_status": "all"},
        "signals": {**res["signals"], "reach": {"available": False}},
    }
    page = page_of("it", single)
    top_text = _drawn(page, "topPreviewSection")
    assert "Unico messaggio" in top_text and "N/A (1 messaggio)" in top_text
    assert "Nella media" not in top_text and "91/100" not in top_text
    _part(page, "ads")
    metrics_text = page.inner_text(".metrics")
    assert "Annunci nello storico" in metrics_text
    assert "Non ancora letta" in metrics_text and "Non pubblicata" not in metrics_text
    assert page.locator("[data-action=retry-active]").count() == 0          # active and ended ads always come together


def test_page_anti_contradiction_partial_sample_single_reach_and_compare_parity(site, page_of):
    """Cross-metric UI invariants:
    - Partial sample (44 loaded of 97) never claims '97 annunci riuniti in...' and anchors 30d % to loaded count.
    - Historic mode never describes video/weekly/30d KPI cards as 'annunci attivi'.
    - Single-concept reach renders 1 clean pair (no duplicate median == best) and singular grammar.
    - Compare highlights show total-reach caveat on flip, flag partial samples, and match single-concept '—' score.
    """
    res = _result(site)
    one_ad = {
        **res["ads"][0],
        "verdict": "average",
        "score": 91.0,
        "single_concept": True,
        "days_running": 68,
        "creatives": 6,
        "reach": {"available": True, "country": "IT", "country_reach": 237552, "eu_total": 237552},
        "reach_total": 237552,
        "reach_per_day": 5475,
    }
    partial_hist = {
        **res,
        "ads": [one_ad],
        "ads_parsed": 44,
        "distinct_ads": 1,
        "request": {"mode": "company", "country": "IT", "level": "data", "deep": 10, "frames": False, "active_status": "all"},
        "signals": {
            **res["signals"],
            "active_ads": 97, "listed_ads": 97, "ads_read": 44,
            "ads_loaded": 44,
            "new_per_week": 1,
            "started_last_30_days": 3,
            "share_started_last_30_days": 0.07,
            "reach": {
                "available": True,
                "ads_with_market_reach": 1,
                "median_reach_per_day": 5475,
                "highest_reach_per_day": 5475,
                "median_reach_total": 237552,
                "highest_reach_total": 237552,
            },
        },
        "struttura": None,
    }
    page = page_of("it", partial_hist)
    tldr = _drawn(page, "tldrSection")
    assert "44 annunci caricati (su 97 nello storico)" in tldr
    assert "97 annunci (attivi + spenti) riuniti" not in tldr
    assert "1 annuncio nuovo a settimana" in tldr and "1 annunci nuovi" not in tldr
    assert "1 messaggio accorpato" in tldr and "1 messaggio accorpati" not in tldr

    _part(page, "ads")
    metrics = page.inner_text(".metrics")
    assert "7% dei 44 caricati" in metrics
    assert "Quota degli annunci attivi" not in metrics
    assert "sull'unico messaggio letto" in metrics

    facts = page.inner_text(".facts")
    assert "Su 1 messaggio letto" in facts and "Su 1 annunci letti" not in facts
    assert "valore mediano" not in facts

    # Compare invariants: partial-sample warning, total-reach flip caveat, and single-concept score parity ('—', not 91)
    cmp_payload = {
        "mode": "compare",
        "country": "IT",
        "request": {"mode": "compare", "country": "IT", "level": "data", "deep": 10, "active_status": "active"},
        "sides": [
            {"query": "Club A", "page": {"name": "Club A", "followers": 673}, "ads_parsed": 6,
             "signals": {"active_ads": 6}, "ads": [one_ad]},
            {"query": "Chain B", "page": {"name": "Chain B", "followers": 10000}, "ads_parsed": 4,
             "signals": {"active_ads": 12}, "ads": [{**one_ad, "library_id": "222", "single_concept": False, "score": 67}, {**one_ad, "library_id": "333", "single_concept": False, "score": 58}]},
        ],
        "comparison": {
            "names": {"a": "Club A", "b": "Chain B"},
            "highlights": [
                {"key": "median_reach_per_day", "leader": "b", "ratio": 2.0, "lead": 10945, "trail": 5475,
                 "lead_total": 87562, "trail_total": 237552},
            ],
            "rows": [],
            "audience_overlap": {"measurable": False},
        },
    }
    page.evaluate("""(r) => { S.mode = 'compare'; S.result = r; S.resultMode = 'compare'; S.cmp = null; render(); }""", cmp_payload)
    page.click(".o-all summary")
    assert "Chain B 4 su 12" in page.inner_text("#others")
    page.evaluate("document.querySelector('#results').innerHTML = compareSheet(S.result)")
    sheet_txt = page.inner_text("#results")
    assert "Campione parziale" in sheet_txt and "4 caricati su 12" in sheet_txt
    assert "237.552 contro 87.562" in sheet_txt
    first_cmp_score = page.locator(".tops table.ads").first.locator("td.r").first.inner_text().strip()
    assert first_cmp_score == "—"
    assert "Unico messaggio" in page.locator(".tops").inner_text()







def test_google_is_read_on_its_own_and_never_fails_the_report(app):
    client, _ = app
    asked = []

    async def read(domain, country, pages, refresh):
        asked.append((domain, country, pages, refresh))
        if not domain:
            raise ValueError("domain must be a site address")
        return {"source": "google", "outcome": "blocked", "problem": {"kind": "refused"}, "total": None, "ads": []}

    client.app.state.workspace.google.read = read
    assert client.post("/api/google", json={"domain": "northwind.example", "country": "IT"}).json()["outcome"] == "blocked"
    client.post("/api/google", json={"domain": "northwind.example", "country": "IT", "all": True, "fresh": True})
    assert asked == [("northwind.example", "IT", None, False), ("northwind.example", "IT", 5, True)]      # the rest only when asked for
    assert client.post("/api/google", json={"domain": ""}).status_code == 400
    assert client.post("/api/google", json={"domain": "a.example"}, headers={"Origin": "https://evil.example"}).status_code == 403


# --- the first screen of a company: is it pushing now -----------------------------------

def _pushing(site, state="stopped", **values):
    """A report whose ads are known one by one: 6 started in October, 2 in June, all over; 1 is older."""
    res = _result(site)
    ads = res["ads"][:3]
    runs = [[["a%d" % i, "2026-10-%02d" % (5 + i), "2026-11-02", False] for i in range(6)],
            [["b0", "2026-06-03", "2026-06-20", False], ["b1", "2026-06-04", "2026-06-20", False]],
            [["c0", "2024-02-01", "2026-01-20", False]]]
    for ad, own in zip(ads, runs):
        ad.update(runs=own, status="ended")
    res["ads"] = ads
    res["outside_area"] = 0
    res["site"] = None
    res["spinta"] = {"state": state, "active": 0, "at_least": False, "complete": True, "loaded_share": 1.0,
                     "as_of": "2026-12-22", "last_start": "2026-10-10", "last_end": "2026-11-02", "year": 8,
                     "recent": 0, "usual": 0, "days": 365, "reason": None, "peak": {"from": "2026-10-05", "to": "2026-10-10", "ads": 6, "of": 8},
                     **values}
    return res


def _still(page):
    page.emulate_media(reduced_motion="reduce")


def test_now_says_in_words_whether_the_page_is_pushing(site, page_of):
    said = lambda **values: page_of("it", _pushing(site, **values)).inner_text("#now h1 .say:first-child > span")
    assert said() == "È ferma dal 2 novembre."
    assert said(last_end=None) == "Non ha annunci attivi."
    assert said(state="pushing", active=41, recent=41, usual=12) \
        == "Sta spingendo: 41 annunci nuovi in quattro settimane, di solito 12."
    assert said(state="slowing", active=3, recent=0, usual=9) \
        == "Sta rallentando: nessun annuncio nuovo in quattro settimane, di solito 9."
    assert said(state="pushing", active=6, recent=6, usual=0).endswith("di solito nessuno.")
    assert said(state="above", active=6, recent=24, usual=8, previous=20, most=40, least=1) \
        == "Pubblica più del solito: 24 annunci nuovi in quattro settimane, di solito 8."
    # above the usual but falling: the answer says where it is going
    assert said(state="above", active=6, recent=24, usual=8, previous=60, most=60, least=1) \
        == "Rallenta, ma resta sopra il solito: 24 annunci nuovi in quattro settimane, 60 nelle quattro prima."
    assert "Riprende, ma resta sotto" in said(state="below", active=6, recent=4, usual=8, previous=1, most=60, least=1)
    assert said(state="on_air", active=1, last_start="2025-12-24") == "Ha un solo annuncio attivo, partito il 24 dicembre 2025."
    assert said(state="on_air", active=500, at_least=True, last_start=None) == "Ha almeno 500 annunci attivi."
    assert said(state="unknown", active=None) == "Non si sa: gli annunci attivi non sono arrivati."


def test_now_tells_what_was_not_read_or_not_counted(site, page_of):
    res = _pushing(site, state="on_air", active=9, complete=False, reason="partial", loaded_share=0.41, peak=None, year=None)
    res.update(outside_area=137, outside_active=110, country="EU")
    page = page_of("it", res)
    text = page.inner_text(".now-lines")
    assert "Letto solo il 41% dei suoi annunci" in text and "Fuori da UE e Regno Unito ne ha altri 110 attivi." in text
    rest = page.text_content(".now-how")                                      # the row is short, the rest is one click away
    assert "Non sono compresi altri 137 annunci, 110 attivi, che non risultano usciti nell'UE o nel Regno Unito" in rest
    assert page.inner_text("#now h1").startswith("Meta\nHa 9 annunci attivi nell'UE e nel Regno Unito, l'ultimo partito il")
    assert page.is_visible(".now-key .blind") and "letto il 41%" in page.inner_text(".now-lab.up")
    assert "Un altro annuncio di Meta è partito prima" in page.text_content(".now-how")
    res["area_known"] = False
    assert "Per 137 annunci non si sa se siano usciti nel Regno Unito" in page_of("it", res).text_content(".now-how")
    few = _pushing(site, state="on_air", active=1, reason="few", recent=0, usual=4, peak=None)
    assert "Pubblica pochi annunci: 0 nelle ultime quattro settimane, di solito 4." in page_of("it", few).inner_text(".now-lines")
    there = _pushing(site, state="on_air", active=9, complete=False, reason="country", peak=None, year=None)
    assert "Fuori da UE e Regno Unito Meta mostra solo gli annunci attivi" in page_of("it", there).inner_text(".now-lines")


def test_now_months_open_their_ads_and_the_old_controls_are_still_there(site, page_of):
    page = page_of("it", _pushing(site))
    assert page.get_attribute("[data-now-month='2026-10']", "aria-pressed") == "true"      # the fullest one: it has stopped
    assert page.inner_text("#now-picks h2") == "Meta, ottobre 2026: 6 annunci nuovi, un solo messaggio"
    assert page.inner_text(".now-pick small") == "6 annunci con questo messaggio, durati fino a 28 giorni"
    assert page.is_disabled("[data-now-month='2026-08']")
    assert page.get_attribute("[data-now-month='2026-06']", "aria-label") == "giugno 2026: 2 su Meta, Google non letto"
    page.focus("[data-now-month='2026-06']")
    page.keyboard.press("Enter")
    assert page.inner_text("#now-picks h2") == "Meta, giugno 2026: 2 annunci nuovi, un solo messaggio"
    page.click(".now-pick")
    page.wait_for_selector(".drawer")
    page.keyboard.press("Escape")
    page.wait_for_function("document.activeElement.className === 'now-pick'")
    page.click("#now [data-action=search-expand]")
    assert page.is_visible("#search input[type=text]")


def test_now_the_ads_of_a_month_carry_their_own_days_not_those_of_the_idea(site, page_of):
    res = _pushing(site, state="steady", active=2, recent=3, usual=5)
    res["ads"][0].update(status="active", days_running=279, runs=[
        ["o", "2026-03-10", "2026-04-01", False], ["d1", "2026-12-02", None, True], ["d2", "2026-12-03", None, True],
        ["d3", "2026-12-04", "2026-12-12", False]])
    page = page_of("it", res)
    assert page.inner_text("#now-picks h2").startswith("Meta, dicembre 2026: 3 annunci nuovi")
    assert page.inner_text(".now-pick small") == "3 annunci con questo messaggio, 2 attivi oggi"


GOOGLE = {"outcome": "ok", "problem": None, "domain": "northwind.example", "country": "ALL",
          "total": {"min": 2, "max": 2, "exact": True}, "list": {"read": 2, "complete": True},
          "status": {"state": "stopped", "last_shown": "2026-11-23", "as_of": "2026-12-22", "delay_days": 3},
          "ads": [{"id": "g%d" % i, "format": "text", "first_shown": "2026-0%d-10" % (4 + i), "last_shown": "2026-11-23",
                   "days_shown": 9, "url": "https://ads.example/g", "text": {"headlines": ["Desk week"]}} for i in range(2)]}
SAID = "document.querySelector('.now-g') && document.querySelector('.now-g').textContent.includes(%r)"


def _with_google(page, res, answer):
    asked = []
    page.route("**/api/google", lambda route: (asked.append(json.loads(route.request.post_data)), route.fulfill(json=answer)))
    res["site"] = "northwind.example"
    page.evaluate("([r]) => { S.mode = r.mode; S.result = r; S.resultMode = r.mode; render(); }", [res])
    return asked


def test_now_draws_every_ad_where_it_started_and_google_below(site, page_of):
    page = page_of("it")
    _still(page)
    asked = _with_google(page, _pushing(site), GOOGLE)
    page.wait_for_function(SAID % "letti tutti")
    assert page.inner_text(".now-g") == "northwind.example: 2 annunci nell'ultimo anno, letti tutti."
    assert page.inner_text("#now-ga") == "È ferma in tutti i paesi dal 23 novembre."
    assert asked == [{"domain": "northwind.example", "country": asked[0]["country"], "fresh": False}]
    page.wait_for_timeout(300)
    # ink above the months is Meta, ink below is Google; the months sit exactly between their two lines
    measure = """() => {
        const c = document.querySelector('#now > canvas'), months = document.querySelector('.now-months').getBoundingClientRect(),
              box = c.getBoundingClientRect(), k = c.width / box.width, d = c.getContext('2d');
        const count = (from, to) => { const p = d.getImageData(0, from * k, c.width, (to - from) * k).data; let n = 0;
            for (let i = 3; i < p.length; i += 4) if (p[i]) n++; return n; };
        const axis = months.top - box.top;
        return [count(axis - 30, axis - 2), count(axis + months.height + 4, box.height), count(Math.round(axis) - 1, Math.round(axis) + 2)]; }"""
    ink = page.evaluate(measure)
    assert ink[0] > 400 and ink[1] > 200 and ink[2] > 1000
    page.click("[data-now-month='2026-04']")                                  # a month with ads on Google alone
    assert page.inner_text("#now-picks h2") == "Google, aprile 2026: un annuncio nuovo"
    assert page.get_attribute("#now-picks a", "href") == "https://ads.example/g"
    stage = page.locator("#now-stage").bounding_box()
    page.mouse.move(stage["x"] + stage["width"] / 2, stage["y"] + 60)
    again = page.evaluate(measure)                                            # drawn again, nothing goes missing
    assert again[0] > 400 and again[1] > 200
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_now_a_part_of_the_list_of_google_is_called_a_part(site, page_of):
    page = page_of("it")
    part = {**GOOGLE, "total": {"min": 800, "max": 900, "exact": False}, "list": {"read": 2, "complete": False},
            "status": {**GOOGLE["status"], "state": "running", "running_ads": 38, "at_least": True}}
    _with_google(page, _pushing(site), part)
    page.wait_for_function(SAID % "tra 800 e 900")
    text = page.inner_text(".now-g")
    assert page.inner_text("#now-ga") == "Ci sono 38 annunci attivi in tutti i paesi, ma nessuno risulta nuovo in quattro settimane."
    assert "nell'ultimo anno tra 800 e 900 annunci, letti i 2 usciti per ultimi. Gli altri erano già finiti il 23 novembre." in text
    assert "letti gli ultimi 2" in page.inner_text(".now-lab.down")


def test_now_ads_older_than_the_drawing_are_said_beside_it(site, page_of):
    page = page_of("it")
    old = {**GOOGLE["ads"][0], "id": "old", "first_shown": "2024-05-02", "last_shown": "2026-12-22"}
    _with_google(page, _pushing(site), {**GOOGLE, "ads": [*GOOGLE["ads"], old], "list": {"read": 3, "complete": True}})
    page.wait_for_function(SAID % "letti tutti")
    assert "Un altro annuncio di Google è partito prima del periodo mostrato e non è nel disegno. Ancora attivi: 1." in page.text_content(".now-how")


def test_now_a_new_site_that_does_not_answer_leaves_the_old_answer(site, page_of):
    page = page_of("it")
    _with_google(page, _pushing(site), GOOGLE)
    page.wait_for_function(SAID % "letti tutti")
    page.unroute("**/api/google")
    waiting = []
    page.route("**/api/google", lambda route: waiting.append(route))
    page.click("[data-now-edit]")
    page.fill("#now-site", "southwind.example")
    page.keyboard.press("Enter")
    page.wait_for_selector("#now-google button:disabled")
    assert page.inner_text("#now-google button:disabled") == "Lettura in corso"
    waiting[0].fulfill(json={"outcome": "blocked", "problem": {"kind": "limit", "detail": "", "retry_at": None},
                             "domain": "southwind.example", "country": "ALL", "ads": []})
    page.wait_for_selector("#now-google [role=alert]")
    assert page.inner_text("#now-google [role=alert]") == "southwind.example: Google non ha risposto. Restano i dati di northwind.example."
    page.click("[data-now-keep]")
    assert "letti tutti" in page.inner_text(".now-g")


def test_now_a_cancelled_reading_never_takes_the_place_of_the_answer(site, page_of):
    page = page_of("it")
    _with_google(page, _pushing(site), GOOGLE)
    page.wait_for_function(SAID % "letti tutti")
    page.unroute("**/api/google")
    waiting = []
    page.route("**/api/google", lambda route: waiting.append(route))
    page.click("[data-now-edit]")
    page.fill("#now-site", "southwind.example")
    page.keyboard.press("Enter")
    page.wait_for_selector("#now-google button:disabled")
    page.click("[data-now-keep]")
    with page.expect_response("**/api/google"):
        waiting[0].fulfill(json={**GOOGLE, "domain": "southwind.example", "total": {"min": 7, "max": 7, "exact": True}, "list": {"read": 7, "complete": True}})
    page.wait_for_timeout(100)
    assert "northwind.example" in page.inner_text("#now-google") and "letti tutti" in page.inner_text(".now-g")


def test_now_after_a_pause_google_is_asked_again_by_itself(site, page_of):
    from datetime import datetime, timedelta, timezone
    page = page_of("it")
    when = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    _with_google(page, _pushing(site), {**GOOGLE, "outcome": "blocked", "ads": [], "problem": {"kind": "limit", "detail": "", "retry_at": when}})
    page.wait_for_function(SAID % "riprova da sola")
    page.unroute("**/api/google")
    page.route("**/api/google", lambda route: route.fulfill(json=GOOGLE))
    page.wait_for_function(SAID % "letti tutti", timeout=8000)


def test_now_try_again_is_offered_only_when_it_can_work(site, page_of):
    from datetime import datetime, timedelta, timezone
    for minutes, there in ((-5, 1), (30, 0)):
        page = page_of("it")
        when = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
        _with_google(page, _pushing(site), {**GOOGLE, "outcome": "blocked", "ads": [], "problem": {"kind": "limit", "detail": "", "retry_at": when}})
        page.wait_for_function("document.querySelector('#now-ga').textContent.includes('Non letto')")
        assert _count(page, "[data-now-retry]") == there


@pytest.mark.parametrize("width", [390, 721, 859, 960, 1366])
def test_now_names_stay_off_the_dots_and_months_are_whole(site, page_of, width):
    page = page_of("it")
    page.set_viewport_size({"width": width, "height": 844})
    _still(page)
    page.evaluate("([r]) => { S.mode = r.mode; S.result = r; S.resultMode = r.mode; render(); }", [_pushing(site)])
    page.wait_for_timeout(200)
    cut = page.evaluate("""() => [...document.querySelectorAll('.now-months button')].filter((b) => b.textContent && b.scrollWidth > b.clientWidth + 1).map((b) => b.textContent)""")
    assert cut == [] and page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not page.is_visible(".now-lab.down") and "Non letto" in page.inner_text("#now-ga")      # nothing read from Google: said once, never drawn as empty
    lab, months, stage = (page.locator(q).bounding_box() for q in (".now-lab.up", ".now-months", "#now-stage"))
    assert lab["x"] + lab["width"] <= months["x"] or lab["y"] + lab["height"] <= stage["y"] + 110       # beside the dots, or above them


def test_now_google_is_told_with_the_same_measure_as_meta(site, page_of):
    ads = [{**GOOGLE["ads"][0], "id": f"n{i}", "first_shown": day, "last_shown": last} for i, (day, last) in enumerate(
        [("2026-12-01", "2026-12-22"), ("2026-11-26", "2026-12-20"), ("2026-11-24", "2026-12-22"), ("2026-03-01", "2026-05-02")])]
    on = {"state": "running", "running_ads": 3, "at_least": False, "last_shown": "2026-12-22", "as_of": "2026-12-22", "delay_days": 3}
    for rows, whole, end in ((ads, True, " e 2 sono partiti in quattro settimane"), (ads[:1] + ads[2:], False, " e uno è partito in quattro settimane"), (ads[2:], True, ", ma nessuno risulta nuovo in quattro settimane"),
                             (ads[1:3] + ads[:1], True, " e 2 sono partiti in quattro settimane")):
        page = page_of("it")
        _with_google(page, _pushing(site), {**GOOGLE, "ads": rows, "total": {"min": 4, "max": 9, "exact": False},
                                              "list": {"read": len(rows), "complete": whole}, "status": on})
        page.wait_for_function(SAID % "letti")
        assert page.inner_text("#now-ga") == f"Ci sono 3 annunci attivi in tutti i paesi{end}."
    # what was not read may be as new as the oldest one read: a count of new ads would only tell how much the app read
    for rows, active, said in (([ads[0], {**ads[1], "last_shown": "2026-12-10"}, ads[2]], 1, "C'è un solo annuncio attivo in tutti i paesi."),
                               (ads[:3], 60, "Ci sono almeno 60 annunci attivi in tutti i paesi.")):
        page = page_of("it")
        _with_google(page, _pushing(site), {**GOOGLE, "ads": rows, "total": {"min": 8, "max": 9, "exact": False},
                                              "list": {"read": 3, "complete": False}, "status": {**on, "at_least": True, "running_ads": active}})
        page.wait_for_function(SAID % "letti")
        assert page.inner_text("#now-ga") == said


def test_now_the_four_weeks_are_named_once_in_the_title(site, page_of):
    page = page_of("it")
    on = {"state": "running", "running_ads": 9, "at_least": False, "last_shown": "2026-12-22", "as_of": "2026-12-22", "delay_days": 3}
    res = _pushing(site, state="steady", active=5, recent=20, usual=18, previous=16, most=30, least=4)
    _with_google(page, res, {**GOOGLE, "status": on, "ads": [{**GOOGLE["ads"][0], "first_shown": "2026-12-01", "last_shown": "2026-12-22"}, GOOGLE["ads"][1]]})
    page.wait_for_function(SAID % "letti tutti")
    title = page.inner_text("#now h1")
    assert title.count("quattro settimane") == 1 and "Ci sono 9 annunci attivi in tutti i paesi, ma uno solo nuovo." in title


def test_now_a_pause_that_ends_does_not_take_away_the_site_being_typed(site, page_of):
    from datetime import datetime, timedelta, timezone
    page = page_of("it")
    when = (datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat()
    asked = _with_google(page, _pushing(site), {**GOOGLE, "outcome": "blocked", "ads": [], "problem": {"kind": "own_limit", "detail": "", "retry_at": when}})
    page.wait_for_function("document.querySelector('#now-ga').textContent.includes(\"l'app ha finito le letture di quest'ora\")")       # the app's own limit is not put on Google
    page.click("[data-now-edit]")
    page.fill("#now-site", "southw")
    page.wait_for_timeout(4200)
    assert page.input_value("#now-site") == "southw" and len(asked) == 1
    page.unroute("**/api/google")
    page.route("**/api/google", lambda route: route.fulfill(json=GOOGLE))
    page.click("[data-now-keep]")                                             # given up: the reading that was due starts
    page.wait_for_function(SAID % "letti tutti")


def test_now_ads_google_sent_but_could_not_be_read_leave_the_count_open(site, page_of):
    page = page_of("it")                                                      # the missing ones may be the latest: never "none new"
    _with_google(page, _pushing(site), {**GOOGLE, "total": {"min": 9, "max": 9, "exact": True}, "list": {"read": 2, "complete": False, "unreadable": 7},
                                        "status": {**GOOGLE["status"], "state": "running", "running_ads": 1, "at_least": True}})
    page.wait_for_function(SAID % "quindi gli attivi possono essere di più")
    assert page.inner_text("#now-ga") == "C'è almeno un annuncio attivo in tutti i paesi."
    # Google ended its list before the total it had told: what is missing is not known either
    page = page_of("it")
    _with_google(page, _pushing(site), {**GOOGLE, "total": {"min": 200, "max": 300, "exact": False}, "list": {"read": 40, "complete": False, "more": False}})
    page.wait_for_function(SAID % "tra 200 e 300 annunci, letti 40, quindi gli attivi possono essere di più")


def test_now_the_drawing_changes_colour_with_the_page(site, page_of):
    page = page_of("it", _pushing(site))
    page.wait_for_timeout(3200)
    shades = """() => { const c = document.querySelector('#now > canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, seen = {};
      for (let i = 0; i < d.length; i += 4) if (d[i + 3] === 255) { const k = [d[i], d[i + 1], d[i + 2]].join(); seen[k] = (seen[k] || 0) + 1; }
      return Object.entries(seen).sort((a, b) => b[1] - a[1])[0][0]; }"""
    first = page.evaluate(shades)
    page.click(".sky")
    page.wait_for_timeout(400)
    second = page.evaluate(shades)
    page.click(".sky")
    page.wait_for_timeout(400)
    assert first != second and page.evaluate(shades) == first


def test_now_an_app_that_does_not_answer_is_not_a_wrong_site_and_the_keyboard_keeps_its_place(site, page_of):
    page = page_of("it", _pushing(site))
    page.route("**/api/google", lambda route: route.abort())
    page.fill("#now-site", "northwind.example")
    page.press("#now-site", "Enter")
    page.wait_for_selector("#now-google [role=alert]")
    assert page.inner_text("#now-google [role=alert]") == "L'app non risponde. Premi Cerca per riprovare."
    assert page.evaluate("document.activeElement.id") == "now-site" and page.input_value("#now-site") == "northwind.example"
    page.unroute("**/api/google")
    page.route("**/api/google", lambda route: route.fulfill(json=GOOGLE))
    page.press("#now-site", "Enter")
    page.wait_for_function(SAID % "letti tutti")
    assert page.evaluate("document.activeElement.matches('[data-now-edit]')")


def test_now_new_ads_and_active_ads_are_told_together(site, page_of):
    text = page_of("it", _pushing(site, state="steady", active=5, recent=20, usual=18, previous=16, most=30, least=4, lasted=8)).inner_text(".now-lines")
    assert "Nell'ultimo anno un annuncio è durato di solito 8 giorni." in text


def test_now_the_drawing_rests_under_the_words_when_google_takes_a_line_more(site, page_of):
    page = page_of("it")
    page.set_viewport_size({"width": 360, "height": 740})
    _with_google(page, _pushing(site), GOOGLE)
    page.wait_for_function(SAID % "letti tutti")
    page.wait_for_timeout(900)
    title, stage, key, lab = (page.locator(q).bounding_box() for q in ("#now h1", "#now-stage", "#now .now-key", ".now-lab.up"))
    assert 0 < stage["y"] - title["y"] - title["height"] < 40 and lab["y"] >= key["y"] + key["height"] - 1
    canvas = page.evaluate("(() => { const c = document.querySelector('#now > canvas').getBoundingClientRect(); return c.top + c.height; })()")
    assert abs(canvas - stage["y"] - stage["height"]) < 2


def test_now_a_silent_google_leaves_the_rest_whole_and_a_missing_site_is_asked(site, page_of):
    page = page_of("it", _pushing(site))
    assert page.inner_text("#now-ga") == "Non letto: manca il sito dell'azienda. Cercala sul sito di Google" and page.is_visible("#now-site")
    page.route("**/api/google", lambda route: route.fulfill(json={
        "outcome": "blocked", "problem": {"kind": "limit", "detail": "", "retry_at": None}, "domain": "northwind.example",
        "country": "ALL", "ads": []}))
    page.fill("#now-site", "northwind.example")
    page.keyboard.press("Enter")
    page.wait_for_function("document.querySelector('#now-ga').textContent.includes('Google ha rifiutato')")
    assert page.inner_text("#now h1").startswith("Meta\nÈ ferma") and page.inner_text("#now-ga") == "Non letto: Google ha rifiutato la richiesta. Vedi i suoi annunci sul sito di Google"
    assert page.get_attribute("#now-ga a", "href") == "https://adstransparency.google.com/?region=anywhere&domain=northwind.example"
    page.unroute("**/api/google")
    page.route("**/api/google", lambda route: route.fulfill(json=GOOGLE))
    page.click("[data-now-retry]")                                            # asked again without reading Meta again
    page.wait_for_function(SAID % "letti tutti")


REFUSED = {"outcome": "blocked", "problem": {"kind": "refused", "detail": "", "retry_at": "2099-01-01T10:00:00+00:00"},
           "domain": "northwind.example", "country": "ALL", "total": None, "list": {"read": 0, "complete": False}, "status": {"state": "unknown"}, "ads": []}


def test_now_google_refused_the_first_time_is_said_once_and_the_page_is_whole_with_meta(site, page_of):
    page = page_of("it")
    _with_google(page, _pushing(site), REFUSED)
    page.wait_for_function("document.querySelector('#now-ga').textContent.includes('Google ha rifiutato')")
    assert "riprova da sola" in page.inner_text(".now-g") and page.is_visible("#now-ga a")
    said = page.inner_text("main")
    assert said.count("Google ha rifiutato") == 1 and page.evaluate("[...document.querySelectorAll('#questions .sq')].every((e) => !e.getClientRects().length)")        # the other questions speak of Meta alone
    assert not page.is_visible(".now-lab.down") and not page.is_visible(".now-key .blind") and "non si sommano" not in page.inner_text(".now-key")
    assert page.get_attribute("[data-now-month='2026-06']", "aria-label") == "giugno 2026: 2 su Meta, Google non letto"
    assert page.evaluate("document.querySelector('.now-months').getBoundingClientRect().bottom > document.querySelector('#now-stage').getBoundingClientRect().bottom - 12")


def test_now_an_earlier_reading_of_google_carries_its_date(site, page_of):
    page = page_of("it")
    on = {"state": "running", "running_ads": 9, "at_least": False, "last_shown": "2026-11-23", "as_of": "2026-11-23", "delay_days": 3}
    _with_google(page, _pushing(site), {**GOOGLE, "stale": True, "read_at": "2026-11-23T12:00:00+00:00", "problem": REFUSED["problem"], "status": on})
    page.wait_for_function(SAID % "letti tutti")
    assert page.inner_text("#now-ga") == "Il 23 novembre c'erano 9 annunci attivi in tutti i paesi."
    assert "Google non ha dato una lettura nuova: questi dati sono del 23 novembre." in page.inner_text(".now-g")
    assert "al 23 novembre" in page.inner_text(".now-lab.down")


def test_now_active_ads_of_others_are_not_given_to_the_company(site, page_of):
    page = page_of("it")
    row, on = GOOGLE["ads"][0], {"state": "running", "running_ads": 3, "at_least": False, "last_shown": "2026-12-22", "as_of": "2026-12-22", "delay_days": 3}
    ads = [{**row, "id": f"g{i}", "advertiser": who, "first_shown": "2026-03-01", "last_shown": last, "days_shown": n} for i, (who, last, n) in enumerate(
        [("Northwind S.R.L.", "2026-12-22", 40), ("Reseller", "2026-12-22", 900), ("Reseller", "2026-12-21", 800), ("Northwind S.R.L.", "2026-05-02", 60), ("Northwind S.R.L.", "2026-05-02", 50)])]
    _with_google(page, _pushing(site), {**GOOGLE, "country": "IT", "ads": ads, "total": {"min": 5, "max": 5, "exact": True}, "list": {"read": 5, "complete": True}, "status": on})
    page.wait_for_function(SAID % "letti tutti")
    said = page.inner_text("#now-ga")
    assert said.startswith("Ci sono 3 annunci attivi") and said.endswith(", 1 di Northwind S.R.L.") and "Nessuno risulta partito" in page.inner_text(".now-g")
    assert "tra gli annunci attivi letti di Northwind S.R.L. è uscito in più giorni" in page.inner_text("#q-do [data-google=do]")
    assert "40 giorni" in page.inner_text("#q-do [data-google=why]")


def test_now_a_site_typed_by_hand_stays_when_the_page_is_updated(site, page_of):
    page = page_of("it")
    res = _pushing(site)
    asked = _with_google(page, res, GOOGLE)
    page.wait_for_function(SAID % "letti tutti")
    page.click("[data-now-edit]")
    page.fill("#now-site", "southwind.example")
    page.keyboard.press("Enter")
    page.wait_for_function("!document.querySelector('#now-site')")
    res["fetched_at"] = "2026-12-22T23:00:00+00:00"
    page.evaluate("([r]) => { S.result = r; render(); }", [res])
    page.wait_for_timeout(400)
    assert [a["domain"] for a in asked] == ["northwind.example", "southwind.example", "southwind.example"]


def test_now_the_rest_of_the_list_is_read_only_when_asked_and_other_advertisers_are_named(site, page_of):
    page = page_of("it")
    ads = [{**GOOGLE["ads"][0], "id": f"g{i}", "advertiser": "Northwind" if i else "Agency"} for i in range(4)]
    part = {**GOOGLE, "ads": ads, "total": {"min": 300, "max": 400, "exact": False}, "list": {"read": 4, "complete": False, "more": True}}
    asked = _with_google(page, _pushing(site), part)
    page.wait_for_function(SAID % "3 su 4 sono di Northwind, gli altri di un altro inserzionista.")
    page.unroute("**/api/google")
    page.route("**/api/google", lambda route: (asked.append(json.loads(route.request.post_data)), route.fulfill(json={**part, "list": {"read": 4, "complete": True}})))
    page.click("[data-now-rest]")
    page.wait_for_function(SAID % "letti tutti")
    assert asked[1] == {"domain": "northwind.example", "country": "ALL", "all": True} and _count(page, "[data-now-rest]") == 0
    page = page_of("it")                                                      # too long to be read to its end: not offered
    _with_google(page, _pushing(site), {**part, "total": {"min": 1000, "max": 2000, "exact": False}})
    page.wait_for_function(SAID % "tra 1.000 e 2.000")
    assert _count(page, "[data-now-rest]") == 0


def test_now_update_reads_google_again_too(site, page_of):
    page = page_of("it")
    res = _pushing(site)
    asked = _with_google(page, res, GOOGLE)
    page.wait_for_function(SAID % "letti tutti")
    page.evaluate("ACTIONS['search-fresh'] = () => {}")
    page.click("#now [data-action=search-fresh]")
    res["fetched_at"] = "2026-12-22T23:00:00+00:00"
    page.evaluate("([r]) => { S.result = r; render(); }", [res])
    page.wait_for_timeout(400)
    assert [a["fresh"] for a in asked] == [False, True]


def test_now_a_wrong_site_keeps_what_was_already_read(site, page_of):
    page = page_of("it")
    _with_google(page, _pushing(site), GOOGLE)
    page.wait_for_function(SAID % "letti tutti")
    page.unroute("**/api/google")
    page.click("[data-now-edit]")
    page.fill("#now-site", "pippo")
    page.keyboard.press("Enter")
    page.wait_for_selector("#now-google [role=alert]")
    assert page.input_value("#now-site") == "pippo"
    page.keyboard.press("Escape") if page.evaluate("document.activeElement.id") == "now-site" else page.click("[data-now-keep]")
    assert "letti tutti" in page.inner_text(".now-g")


def test_now_is_not_part_of_the_page_embedded_in_an_assistant():
    from ad_library_insights.mcp_app import build_studio_html
    html = build_studio_html()
    assert "Now.can" not in html and "now-stage" not in html and '"now.' not in html


def test_the_pictures_of_google_are_only_those_of_ads_already_read(app):
    client, _ = app
    space, opened = client.app.state.workspace, []
    space.client.media._fetch = lambda url: (opened.append(url), (b"picture", "image/png"))[1]

    async def read(*args):
        return {"outcome": "ok", "ads": [{"id": "CR1", "image": "https://pictures.example/1"}, {"id": "CR2", "image": None}]}

    space.google.read = read
    assert client.get("/google-picture/CR1").status_code == 404 and not opened              # nothing read yet
    client.post("/api/google", json={"domain": "northwind.example", "country": "IT"})
    assert client.get("/google-picture/CR1").content == b"picture"
    assert client.get("/google-picture/CR1").status_code == 200 and opened == ["https://pictures.example/1"]      # kept on disk
    assert client.get("/google-picture/CR2").status_code == 404 and client.get("/google-picture/..%2Fx").status_code == 404


def test_questions_a_picture_of_google_that_does_not_arrive_leaves_the_words(site, page_of):
    page = page_of("it")
    _with_google(page, _asked(site), {**GOOGLE, "ads": [{**GOOGLE["ads"][0], "image": "https://pictures.example/1"}, GOOGLE["ads"][1]]})
    page.wait_for_selector(".g-shelf")
    page.evaluate("document.querySelector('.g-shelf').scrollIntoView()")
    page.wait_for_function("!document.querySelector('.g-face img')")
    assert page.inner_text(".g-face >> nth=0") == "Desk week"


# --- the other five questions ---------------------------------------------------------------

def _reach(women, men, total=None):
    bands = ("18-24", "25-34", "35-44", "45-54", "55-64", "65+")
    cells = [{"country": "IT", "age_range": band, "female": w, "male": m, "unknown": 5, "reach": w + m + 5}
             for band, w, m in zip(bands, women, men)]
    return {"available": True, "breakdown_3d": cells, "eu_total": total or sum(women) + sum(men) + 30}


def _asked(site, **values):
    """Three creatives, two of them with the people they reached: 900 and 100."""
    res = _pushing(site, **values)
    for ad, reach, total in zip(res["ads"], (_reach((60,) * 6, (90,) * 6), _reach((10,) * 6, (0,) * 6), None), (900, 100, None)):
        ad.update(reach=reach, reach_total=total, card_details={}, card_reach=None, reach_cards_read=1 if reach else None)
    res["people"] = everyone(res["ads"])
    return res


def test_questions_are_one_page_in_order_with_the_figures_under_each(site, page_of):
    page = page_of("it", _asked(site))
    asked = page.locator("#questions > section .now-q").all_inner_texts()
    assert asked == ["Quali annunci contano?", "Chi li vede?", "Quanto durano?", "Quante idee diverse ha?", "E io che cosa faccio?"]
    assert _count(page, ".studio-tab") == 0 and _count(page, ".q-index a") == 6
    assert page.locator("#questions [data-more] .sheet").count() == 0                    # the full figures open on request
    for part, inside in (("ads", "table.ads"), ("durata", ".durata-sec"), ("structure", ".struttura-sec, .anomalie-sec")):
        page.click(f"[data-q-more={part}]")
        assert _count(page, "#questions [data-more] .sheet") == 1 and page.locator(f"[data-more={part}] :is({inside})").count() >= 1
    page.click("[data-q-more=structure]")
    assert _count(page, "#questions [data-more] .sheet") == 0
    assert page.is_visible("#q-do .lv-tab")


def test_questions_people_are_added_up_and_the_dots_are_a_hundred(site, page_of):
    page = page_of("it", _asked(site))
    # women 60x6 + 10x6 = 420, men 540, out of 960
    said = page.inner_text("#q-people h2")
    assert "soprattutto uomini, 56 su 100" in said
    assert _count(page, ".q-crowd i") == 100
    assert page.locator(".q-crowd .men i").count() == 56                                 # as many as the title says
    unread = _asked(site)
    for ad in unread["ads"]:
        ad["reach"] = None
    unread["people"] = everyone(unread["ads"])
    page = page_of("en", unread)
    assert "The audience was not read" in page.inner_text("#q-people h2") and _count(page, ".q-crowd") == 0


def test_questions_the_larger_tile_is_the_ad_that_reached_more(site, page_of):
    page = page_of("it", _asked(site))
    # 6 + 2 ads in the two messages, one opened for each: the page says the totals are partial
    assert "2 messaggi su 3, fino a tre annunci ciascuno: i totali sono parziali" in page.inner_text("#q-ads .duo-m") and "del pubblico letto" in page.inner_text("#q-ads h2")
    page.evaluate("document.querySelector('#q-ads').scrollIntoView()")
    page.wait_for_function("""() => { const a = [...document.querySelectorAll('.q-map button')].map((b) => b.offsetWidth * b.offsetHeight);
        return a.length === 2 && a[0] > a[1] * 6 && a[0] < a[1] * 12; }""")


def test_questions_days_ideas_and_google_say_what_was_read(site, page_of):
    page = page_of("it")
    res = _asked(site)
    res["struttura"] = {**(res.get("struttura") or {}), "copy_families": {"measurable": True, "evaluated": 6, "families_count": 2, "capped": False,
        "total_with_text": 6, "top_families": [{"representative_id": res["ads"][0]["library_id"], "size": 5, "share": .8, "opening": "Desk week",
                                                "member_ids": [res["ads"][0]["library_id"]]}]}}
    _with_google(page, res, GOOGLE)
    page.wait_for_function("document.querySelector('[data-google=formats]').textContent !== ''")
    assert page.inner_text("#q-people [data-google=people]") == "Google non pubblica età e sesso di chi vede gli annunci."
    assert page.inner_text(".q-forms") == "2 testo" and "Desk week" in page.inner_text(".g-shelf") and "«Desk week»" in page.inner_text("#q-do [data-google=do]")
    assert "2 annunci su 2 sono di testo" in page.inner_text("#q-ideas h2") and "6 messaggi per 2 idee" in page.inner_text("#q-ideas h2")
    assert "Un altro gruppo" in page.inner_text("#q-ideas")
    assert "8 finiti" in page.inner_text("#q-days .q-lines >> nth=0") and "2 finiti" in page.inner_text("[data-google=lines]")      # the one of 2024 is out of the year
    assert page.text_content("#q-days [data-google=last]") == "Gli annunci finiti sono troppo pochi per dire quanto durano di solito."                         # two ended ads are too few for a half


def test_questions_claim_no_more_than_what_was_read(site, page_of):
    page = page_of("it")
    res = _asked(site)
    for ad, code in zip(res["ads"], ("de", "it", None)):
        ad.update(body="Neue Woche", languages=[code] if code else [])
    res["ads"] = [{**ad, "library_id": f"{ad['library_id']}{i}"} for ad in res["ads"] for i in range(2)]
    res["struttura"] = {"copy_families": {"measurable": True, "evaluated": 6, "families_count": 5, "capped": False, "total_with_text": 6, "top_families": []}}
    ads = [{**GOOGLE["ads"][0], "id": f"g{i}", "days_shown": 3 + i} for i in range(12)]
    _with_google(page, res, {**GOOGLE, "ads": ads, "total": {"min": 900, "max": 1000, "exact": False}, "list": {"read": 12, "complete": False, "more": True}})
    page.wait_for_function("document.querySelector('[data-google=formats]').textContent !== ''")
    assert "in più lingue" in page.inner_text("#q-ideas h2") and "idee in" not in page.inner_text("#q-ideas h2")
    assert "Tra i 12 annunci usciti per ultimi" in page.inner_text("#q-ads h2")
    assert "Non si può dire: letti solo i 12" in page.inner_text("#q-days h2") and "Solo i 12 usciti per ultimi" in page.inner_text("[data-google=lines]")
    assert "dei 12 annunci usciti per ultimi" in page.inner_text("#q-ideas h2")


def test_everyone_counts_also_the_ads_merged_under_another_one():
    ads = [{"reach": _reach((1,) * 6, (2,) * 6), "card_details": {"9": {"reach": _reach((3,) * 6, (0,) * 6)}, "8": {"reach": None}}}, {"reach": None}]
    got = everyone(ads)
    assert got["ads"] == 2 and got["women"] == [4] * 6 and got["men"] == [2] * 6 and got["countries"] == [["IT", 96]]


def test_questions_last_one_starts_from_the_ads_and_no_button_opens_an_empty_panel(site, page_of):
    res = _asked(site)
    res["durata"] = {"available": False, "reason": "too_few_concepts", "found": 0, "window_days": 90}
    res["ads"][0].update(body="Desk week, half price\nOnly here")
    res["ads"] += [{**res["ads"][2], "library_id": f"x{i}", "runs": []} for i in range(12)]
    page = page_of("it", res)
    assert page.inner_text("#q-do h2") == "Meta\nGuarda per primo «Desk week, half price»: tra i messaggi letti è quello con più pubblico."
    assert _count(page, "[data-q-more=durata]") == 0
    page.click("[data-q-more=ads]")
    assert page.locator("#ads-tbody tr:visible").count() == 10
    page.click(".q-rows")
    assert page.locator("#ads-tbody tr:visible").count() == 15 and _count(page, ".q-rows") == 0
    page.locator(".q-index a").nth(3).focus()
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "q-days"                       # the keyboard goes on from the question


def test_questions_closing_a_long_table_brings_back_its_button(site, page_of):
    res = _asked(site)
    res["ads"] += [{**res["ads"][2], "library_id": f"x{i}", "runs": []} for i in range(40)]
    page = page_of("it", res)
    page.click("[data-q-more=ads]")
    page.click(".q-rows")
    assert page.evaluate("document.activeElement.matches('#ads-tbody tr:nth-child(11)')")          # the keyboard goes on from the new rows
    page.evaluate("document.querySelector('#ads-tbody tr:last-child').scrollIntoView()")
    page.click("[data-q-more=ads]")
    top = page.evaluate("document.querySelector('[data-q-more=ads]').getBoundingClientRect().top")
    assert 60 < top < 840
    page.set_viewport_size({"width": 390, "height": 844})                                         # on a phone: the name, the days, the people
    page.click("[data-q-more=ads]")
    row = page.locator("#ads-tbody tr").first
    assert [row.locator("td").nth(i).is_visible() for i in range(8)] == [False, True, False, True, True, False, True, False]
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


def test_questions_say_when_an_ad_has_ended_and_when_nothing_more_can_be_read(site, page_of):
    page = page_of("it")
    res = _asked(site)
    res["ads"][0].update(status="inactive", ended="2026-11-02")
    _with_google(page, res, {**GOOGLE, "total": {"min": 200, "max": 300, "exact": False}, "list": {"read": 2, "complete": False, "more": False}})
    page.wait_for_function("document.querySelector('[data-google=formats]').textContent !== ''")
    assert "È finito il 2 nov 2026" in page.inner_text("#q-do") and "non che funzioni" in page.inner_text("#q-do")
    assert "dei 2 annunci disponibili" in page.inner_text("#q-ideas h2") and "letti solo i 2 annunci disponibili" in page.inner_text("#q-days h2")
    page.click("#q-do .duo-m [data-action=open-ad]")
    page.wait_for_selector(".drawer")
    away = _asked(site)
    for ad in away["ads"]:
        ad["reach"] = None
    away["people"], away["pubblico"], away["deep"] = everyone(away["ads"]), {"groups": [], "reason": "no_reach"}, {"read": 3, "concepts": 3, "failed": [], "requested": 3}
    page = page_of("it", away)
    assert "solo per gli annunci usciti" in page.inner_text("#q-people") and _count(page, "#q-people [data-action=search-fresh]") == 0


def test_questions_keep_the_formulas_under_the_plain_words(site, page_of):
    res = _asked(site)
    lead = res["ads"][0]["library_id"]
    res["struttura"], res["anomalie"], res["ritmo"], res["durata"] = _sample_struttura(lead), _sample_anomalie(lead), SAMPLE_RITMO, SAMPLE_DURATA
    page = page_of("it", res)
    for tab, words in (("structure", ("HHI", "Gini", "NCD")), ("seismo", ("CUSUM", "STA/LTA")), ("durata", ("Weibull k",))):
        page.click(f"[data-q-more={tab}]")
        figures = page.locator(f"[data-more={tab}] .sheet > .now-how")
        assert not any(word in page.inner_text(f"[data-more={tab}] .sheet") for word in words)       # closed: plain words only
        figures.locator("summary").click()
        assert all(word in figures.inner_text() for word in words)


def test_questions_say_that_translations_may_count_apart(site, page_of):
    res = _asked(site)
    for index, code in enumerate(("it", "de", "fr", "it", "de", "fr")):
        res["ads"][index % len(res["ads"])].update(languages=[code], body=f"Testo numero {index} della scrivania")
    res["struttura"] = {**(res.get("struttura") or {}), "copy_families": {"measurable": True, "evaluated": len(res["ads"]), "families_count": len(res["ads"]),
        "capped": False, "total_with_text": len(res["ads"]), "top_families": []}}
    page = page_of("it", res)
    assert "tradotto può contare a parte" in page.inner_text("#q-ads .duo-m")
    assert page.evaluate("[8, 11, 82, 12, 18, 811, 1100, 11000].map((n) => t('now.d.google.part', { read: num(n), which: '' }).match(/letti solo (\\S+)/)[1])") == \
        ["gli", "gli", "gli", "i", "i", "gli", "i", "gli"]
    assert page.evaluate("t('now.i.g.text.latest', { n: 57, of: 82, which: '' })").startswith("Qui l'app conta i formati, non le idee: 57 degli 82")


def test_questions_four_languages_are_enough_even_when_most_are_not_recognised(site, page_of):
    page = page_of("it")
    ask = """(codes) => { const ads = codes.map((c, i) => ({ body: 'x' + i, languages: c ? [c] : [] }));
        return Questions.tongues({ evaluated: codes.length }, { ads }) > 1; }"""
    many = ["de", "de", "it", "it", "fr", "fr", "es", "es"] + [None] * 30
    assert page.evaluate(ask, many) is True
    assert page.evaluate(ask, ["it"] * 50 + ["en", "de", "pt"]) is False          # three lone guesses are not three languages


def test_questions_the_open_detail_says_only_what_the_numbers_say(site, page_of):
    res = _asked(site)
    ritmo = json.loads(json.dumps(SAMPLE_RITMO))
    weeks = ritmo["sta_lta"]["weeks"]
    weeks[0]["concepts"], weeks[1]["concepts"] = 0, 1
    ritmo["trigger_ai"], ritmo["sta_lta"]["trigger_ai"], ritmo["sta_lta"]["recent_ids"] = True, True, [res["ads"][0]["library_id"]]
    res["ritmo"], res["durata"] = ritmo, SAMPLE_DURATA
    page = page_of("it", res)
    page.click("[data-q-more=seismo]")
    page.locator(".ritmo-bar-hit").nth(0).dispatch_event("click")
    card = page.inner_text(".week-detail-card")
    assert "Nessun messaggio nuovo in questa settimana." in card and "spenti" not in card
    page.locator(".ritmo-bar-hit").nth(1).dispatch_event("click")
    assert "1 messaggio" in page.inner_text(".week-detail-card h3") and "manutenzione" not in page.inner_text(".week-detail-card")
    page.click(".ritmo-alert [data-action=open-ad]")
    page.wait_for_selector(".drawer")
    page.keyboard.press("Escape")
    page.click("[data-q-more=durata]")
    assert "ita tipica" not in page.inner_text("[data-more=durata]")
    assert page.evaluate("[['al {n}%', 84], ['fanno il {n}%', 8], ['dal {n} nov', 11], ['dal {n}%', 43]].map(([k, n]) => { T.it.x = k; return t('x', { n }); })") == \
        ["all'84%", "fanno l'8%", "dall'11 nov", "dal 43%"]


def test_questions_between_phone_and_desktop_the_close_button_and_the_people_stay_in_sight(site, page_of):
    res = _asked(site)
    res["ads"] += [{**res["ads"][2], "library_id": f"x{i}", "runs": []} for i in range(9)]
    page = page_of("it", res)
    for width in (768, 844, 1024):
        page.set_viewport_size({"width": width, "height": 700})
        page.wait_for_timeout(350)
        if not page.locator("[data-q-more=ads][aria-expanded=true]").count():
            page.click("[data-q-more=ads]")
        page.evaluate("document.querySelector('#ads-tbody tr:nth-child(9)').scrollIntoView()")
        header, button = page.locator(".topbar").bounding_box(), page.locator("[data-q-more=ads]").bounding_box()
        assert 0 <= button["y"] - header["y"] - header["height"] < 20
        people = page.locator("#ads-tbody tr").first.locator("td").nth(6).bounding_box()
        assert people and people["x"] + people["width"] <= width


def test_questions_the_last_one_says_the_day_of_the_data_and_a_tie(site, page_of):
    res = _asked(site)
    for ad in res["ads"]:
        ad["reach"], ad["reach_total"], ad["reach_per_day"] = None, None, None
    for ad in res["ads"][:2]:
        ad["runs"] = [[f"{ad['library_id']}{i}", "2026-06-01", None, True] for i in range(5)]
        ad["status"] = "active"
    res["fetched_at"] = "2026-06-30T10:00:00+00:00"
    text = page_of("it", res).inner_text("#q-do")
    assert "Era attivo il 30 giu 2026" in text and "è tra i messaggi che usa in più annunci" in text


@pytest.mark.parametrize("lang", ["it", "en"])
@pytest.mark.parametrize("letters", ["own", "wide"])
def test_questions_the_header_fits_every_width(site, page_of, lang, letters):
    page = page_of(lang, _asked(site))
    if letters == "wide":                                # the fonts of another system can be much wider than these
        page.add_style_tag(content="* { font-family: Verdana, 'DejaVu Sans', sans-serif !important }")
    for width in (360, 390, 600, 721, 767, 768, 800, 844, 861, 900, 940, 941, 980, 1000, 1001, 1024, 1100, 1101, 1180):
        page.set_viewport_size({"width": width, "height": 700})
        page.wait_for_timeout(60)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        if width >= 768 and width <= 1100:
            assert page.locator(".topbar").bounding_box()["height"] < 70, width


def test_questions_the_close_button_is_in_sight_on_a_page_never_resized(site, page_of):
    res = _asked(site)
    res["ads"] += [{**res["ads"][2], "library_id": f"x{i}", "runs": []} for i in range(30)]
    page = page_of("it")
    page.evaluate("document.body.classList.add('stage'); document.documentElement.classList.add('stage')")         # the header of the first screen does not stick
    page.evaluate("(r) => { document.body.classList.remove('stage'); document.documentElement.classList.remove('stage'); S.mode = r.mode; S.result = r; S.resultMode = r.mode; render(); }", res)
    page.evaluate("document.documentElement.style.setProperty('--bar', '0px')")                                   # as it was measured on the first screen
    page.click("[data-q-more=ads]")
    page.click(".q-rows")
    page.evaluate("document.querySelector('#ads-tbody tr:nth-child(25)').scrollIntoView()")
    header, button = page.locator(".topbar").bounding_box(), page.locator("[data-q-more=ads]").bounding_box()
    assert header["height"] > 40 and header["y"] + header["height"] <= button["y"] < 200
    page.locator("[data-q-more=ads]").click(timeout=2000)


def test_questions_each_row_shows_the_value_it_is_sorted_by(site, page_of):
    res = _asked(site)
    for ad, days in zip(res["ads"], (40, 10, 20)):
        ad["days_running"] = days
    page = page_of("it", res)
    page.click("[data-q-more=ads]")
    page.click(".sortbar [data-value=days]")
    longs = page.evaluate("[...document.querySelectorAll('#ads-tbody tr')].map((row) => +row.style.getPropertyValue('--long'))")
    assert longs[:2] == [1, .5] and longs == sorted(longs, reverse=True)                                          # the line is the value
    page.set_viewport_size({"width": 800, "height": 900})
    row = page.locator("#ads-tbody tr").first
    page.click(".sortbar [data-value=score]")
    assert row.locator("td").nth(3).is_visible() and row.locator("td").nth(2).is_visible()                        # rating and verdict
    page.set_viewport_size({"width": 390, "height": 844})
    assert row.locator("td").nth(3).is_visible() and not row.locator("td").nth(2).is_visible()


@pytest.mark.parametrize("width", [390, 768, 1366])
def test_questions_opening_details_one_after_the_other_keeps_the_place(site, page_of, width):
    res = _asked(site)
    lead = res["ads"][0]["library_id"]
    res["ads"] += [{**res["ads"][2], "library_id": f"x{i}", "runs": []} for i in range(30)]
    res["struttura"], res["anomalie"], res["ritmo"], res["durata"] = _sample_struttura(lead), _sample_anomalie(lead), SAMPLE_RITMO, SAMPLE_DURATA
    page = page_of("it")
    page.set_viewport_size({"width": width, "height": 768})
    page.evaluate("(r) => { S.mode = r.mode; S.result = r; S.resultMode = r.mode; render(); }", res)
    page.add_style_tag(content="* { overflow-anchor: none !important; }")                         # not every browser makes up for it by itself
    page.wait_for_timeout(600)                                                                    # the drawing takes the new width
    for tab in ("seismo", "ads", "durata", "structure"):
        page.evaluate("(tab) => { const e = document.querySelector(`[data-q-more=${tab}]`); scrollTo(0, e.getBoundingClientRect().top + scrollY - 350); }", tab)
        page.wait_for_timeout(250)
        before = page.locator(f"[data-q-more={tab}]").bounding_box()["y"]
        page.evaluate("(tab) => document.querySelector(`[data-q-more=${tab}]`).click()", tab)
        page.wait_for_timeout(250)
        after = page.locator(f"[data-q-more={tab}]").bounding_box()["y"]
        assert 100 < before < 700 and abs(after - before) < 3, (tab, before, after)


def test_page_cannot_be_sorted_by_a_reach_nobody_read(site, page_of):
    res = _asked(site)
    page = page_of("it", res)
    page.click("[data-q-more=ads]")
    assert _count(page, ".sortbar [data-value=perday]") == 1
    for ad in res["ads"]:
        ad["reach"], ad["reach_total"], ad["reach_per_day"] = None, None, None
    page = page_of("it", res)
    page.click("[data-q-more=ads]")
    assert _count(page, ".sortbar [data-value=perday]") == 0 and _count(page, ".sortbar [data-value=days]") == 1


def test_page_a_week_without_launches_is_never_drawn_as_a_peak(site, page_of):
    ritmo = json.loads(json.dumps(SAMPLE_RITMO))
    ritmo["trigger_ai"], ritmo["sta_lta"]["trigger_ai"], ritmo["sta_lta"]["sta_count"], ritmo["sta_lta"]["ratio"] = True, False, 0, 0.0         # the formats changed, not the pace
    last = next(week for week in ritmo["sta_lta"]["weeks"] if week["is_sta"])
    last["concepts"] = 0
    page = page_of("it", _result(site, ritmo=ritmo))
    _part(page, "seismo")
    assert page.locator(".ritmo-bar-hit").last.locator("rect").get_attribute("fill") != "var(--warn)"
    assert page.evaluate("Math.min(...[...document.querySelectorAll('.ritmo-chart svg rect')].map((r) => +r.getAttribute('height')))") == 1


def test_page_the_colour_of_a_week_says_the_same_as_its_words(site, page_of):
    ritmo = json.loads(json.dumps(SAMPLE_RITMO))
    st = ritmo["sta_lta"]
    st["lta_mean"], st["ratio"], st["trigger_ai"] = 2.0, 2.67, False
    for week, launches in zip(st["weeks"], (0, 1, 2, 3, 4, 5, 6, 16, 5)):
        week["concepts"] = launches
    page = page_of("it", _result(site, ritmo=ritmo))
    _part(page, "seismo")
    seen = []
    for index in range(9):
        page.locator(".ritmo-bar-hit").nth(index).dispatch_event("click")
        orange = page.locator(".ritmo-bar-hit").nth(index).locator("rect").get_attribute("fill") == "var(--warn)"
        assert orange == ("Molto sopra la media" in page.inner_text(".week-detail-card")), index
        seen.append(orange)
    assert seen == [False] * 5 + [True] * 4 and "Almeno 2,5 volte la media" in page.inner_text(".chart-legend")
    st["lta_mean"], st["lta_total"], st["ratio"] = 0, 0, None                                                      # nothing before: no ratio to tell
    page = page_of("it", _result(site, ritmo=ritmo))
    _part(page, "seismo")
    assert "Meno della media" not in page.inner_text(".week-detail-card") and _count(page, '.ritmo-chart rect[fill="var(--warn)"]') == 0


def test_page_active_messages_of_a_window_say_which_window(site, page_of):
    ritmo = json.loads(json.dumps(SAMPLE_RITMO))
    ritmo["littles_law"].update(measurable=True, steady_state_checked=True, active_concepts=21, active_concepts_total=35, cohort_window_days=120,
                                lambda_per_week=7.5, mean_duration_days=26.6, expected_active=28.5, balance_ratio=0.74, balance_state="balanced")
    for lang, scope in (("it", "partiti negli ultimi 120 giorni: 21"), ("en", "launched in the last 120 days: 21")):
        page = page_of(lang, _result(site, ritmo=ritmo))
        _part(page, "seismo")
        assert scope in page.inner_text(".ritmo-sec")


def _company(name, active, spinta, people=(), **more):
    """One side of a comparison, with only what the page of two companies reads."""
    ads = [{"library_id": f"{name}{i}", "body": f"{name} text {i}", "status": "active", "runs": [[f"{name}{i}{k}", "2026-11-01", None, True] for k in range(n)]}
           for i, n in enumerate(more.pop("runs", (3, 1)))]
    return {"page": {"name": name, "page_id": name, "followers": 10}, "query": name, "fetched_at": "2026-11-20T10:00:00+00:00", "ads": ads, "ads_parsed": len(ads),
            "spinta": spinta, "people": {"women": list(people[:6]), "men": list(people[6:]), "ads": 2, "countries": []} if people else {},
            "signals": {"active_ads": active, "format_share": more.pop("forms", {"image": 1}), "weekly_launches": [{"week_start": "2026-11-09", "ads": 4}, {"week_start": "2026-11-16", "ads": 2}]}, **more}


def _versus(page, a, b, rows=()):
    names = {"a": a["page"]["name"], "b": b["page"]["name"]}
    page.evaluate("(r) => { S.mode = 'compare'; S.result = r; S.resultMode = 'compare'; S.cmp = null; S.home = false; render(); }",
                  {"mode": "compare", "country": "IT", "request": {"active_status": "all"}, "sides": [a, b],
                   "comparison": {"names": names, "rows": list(rows), "highlights": [], "audience_overlap": {"measurable": False}}})
    return page.locator("#others .o-a").all_inner_texts()


def test_an_update_that_fails_leaves_the_results_it_started_from(site, page_of):
    page = page_of("it")
    pace = {"state": "above", "recent": 30, "usual": 10, "complete": True}
    _versus(page, _company("Alfa", 7, pace), _company("Beta", 30, pace))
    answer = {"status": 500, "body": "{}"}
    page.route("**/api/jobs", lambda route: route.fulfill(content_type="application/json", **answer))
    page.evaluate("S.result.request = { mode: 'compare', page_id: '1', page_id_b: '2', country: 'IT' }; ACTIONS['o-again']()")
    page.wait_for_selector("#search .notice-banner.err")
    assert "ancora i dati della lettura precedente" in page.inner_text("#search") and page.inner_text("#others h1") == "Beta ha 30 annunci attivi, Alfa 7."
    # the source refused: the same, and it is said who did not answer
    answer.update(status=200, body='{"id": "x", "status": "done", "params": {"mode": "compare"}, "result": {"outcome": "blocked", "sides": [{"outcome": "blocked", "ads": []}]}}')
    page.evaluate("ACTIONS['o-again']()")
    page.wait_for_function("S.notice && S.notice.key === 'now.kept.blocked'")
    assert "Meta non ha risposto" in page.inner_text("#search") and _count(page, "#others h1") == 1
    # a new search is not an update: nothing old stays on screen
    page.evaluate("gate({ mode: 'compare', page_id: '3', page_id_b: '4' })")
    page.wait_for_function("S.notice && S.notice.key === 'error.blocked'")
    assert _count(page, "#others h1") == 0


def test_two_companies_get_one_true_sentence_for_each_question(site, page_of):
    page = page_of("it")
    old, young = [0, 0, 0, 0, 30, 10] * 2, [10, 40, 0, 0, 0, 0] + [5, 20, 0, 0, 0, 0]
    pace = {"state": "above", "recent": 30, "usual": 10, "complete": True}
    a, b = _company("Alfa", 7, {**pace, "recent": 5}, old, forms={"image": .7, "video": .3, "carousel": 0}), _company("Beta", 30, pace, young, runs=(9, 2), forms={"image": 1})
    said = [x.replace("\u2060", "") for x in _versus(page, a, b, [{"group": "pace", "key": "active_ads", "kind": "number", "a": 7, "b": 30},
                                                                   {"group": "reach", "key": "ads_with_reach", "kind": "number", "a": None, "b": None}])]
    assert said == ["Beta ha 30 annunci attivi, Alfa 7.", "Negli ultimi 28 giorni Beta ha lanciato 30 annunci, Alfa 5.", "Il messaggio più usato di Beta è in 9 annunci, quello di Alfa in 3.",
                    "Alfa raggiunge soprattutto i 55–64 anni, Beta i 25–34.", "Beta usa immagini nel 100% degli annunci, Alfa nel 70%."]
    assert page.locator("#others .o-dots").evaluate_all("(all) => all.map((x) => x.childElementCount)") == [7, 30]        # one dot for each ad, in the order of the companies
    assert len(set(page.locator("#others .o-dots i").evaluate_all("(all) => all.map((x) => x.getBoundingClientRect().width)"))) == 1
    page.click(".o-all summary")
    assert page.locator(".o-all tr:not(.group)").count() == 2 and "Un altro dato non è disponibile" in page.inner_text(".o-all")      # the empty row is told, not shown

    # what was not read is never compared, and never becomes a zero
    said = _versus(page, _company("Alfa", None, {"state": "unknown", "recent": None}), _company("Beta", 0, {**pace, "complete": False, "reason": "partial"}))
    assert said[0].startswith("Non si può dire: gli annunci attivi di Alfa") and said[1].startswith("Non si può dire") and said[3].startswith("Non si può dire")
    assert _versus(page, _company("Alfa", 0, pace), _company("Beta", 0, pace))[:2] == ["Nessuna delle due ha annunci attivi.", "Negli ultimi 28 giorni hanno lanciato lo stesso numero di annunci: 30."]
    # a company that stopped has a pace too, and a share the server rounded to zero is not a "never"
    said = _versus(page, _company("Alfa", 0, {"state": "stopped", "recent": 0, "usual": None, "complete": True}, forms={"image": 1, "carousel": 0}), _company("Beta", 3, {**pace, "recent": 1}, forms={"image": .7, "carousel": .3}))
    assert said[1] == "Negli ultimi 28 giorni Beta ha lanciato un annuncio, Alfa nessuno." and said[4] == "Alfa usa immagini nel 100% degli annunci, Beta nel 70%."
    said = _versus(page, _company("Alfa", 1, pace, forms={"image": .5, "video": .5, "carousel": 0}), _company("Beta", 3, pace, forms={"image": .4, "carousel": .6}))
    assert said[4] == "Beta usa caroselli nel 60% degli annunci, Alfa quasi mai."
    said = _versus(page, _company("Alfa", 1, pace, forms={"image": .5, "video": .5}), _company("Beta", 3, pace, forms={"image": .4, "carousel": .6}))
    assert said[4].endswith("Alfa in nessuno di quelli letti.")
    nobody = {**_company("Alfa", 0, {"state": "none", "recent": 0, "usual": None, "complete": True}), "ads": []}
    said = _versus(page, nobody, _company("Beta", 3, pace))
    assert said[1] == "Negli ultimi 28 giorni Beta ha lanciato 30 annunci, Alfa nessuno." and said[3] == "Non si può confrontare: Alfa non ha annunci."
    assert "mancano gli annunci finiti" in _versus(page, _company("Alfa", 1, {**pace, "recent": None, "complete": False, "reason": "active_only"}), _company("Beta", 3, pace))[1]
    floor = _company("Beta", 1234, pace); floor["signals"]["active_ads_at_least"] = True
    assert _versus(page, _company("Alfa", 1, pace), floor)[0] == "Beta ha almeno 1.234 annunci attivi, Alfa 1."
    assert "vale 5 annunci attivi" in page.inner_text("#others .now-key") and "volte tanti" not in page.inner_text("#o-first")


def test_a_keyword_shows_who_advertises_and_each_ad_counts_once(site, page_of):
    result = _result(site, mode="keyword", query="standing desk", page=None, request={"active_status": "active"})
    result["signals"].update(ads_read=10, listed_ads=10)
    result["ads"] = [{**result["ads"][0], "library_id": str(i), "advertiser": who, "copies_total": 500, "runs": [["1", "2026-11-01", None, True]] * n} for i, (who, n) in enumerate((("Alfa", 3), ("Beta", 4), ("Alfa", 3)))]
    page = page_of("it", result)
    assert page.inner_text("#others h1") == "2 inserzionisti: Alfa ha il 60% degli annunci letti."
    assert [x.split() for x in page.locator("[data-o-map=who] b").all_inner_texts()] == [["Alfa", "6"], ["Beta", "4"]]
    assert "Letti tutti gli annunci attivi: 10." in page.inner_text("#o-first")
    page.evaluate("S.result = { ...S.result, request: { active_status: 'all' }, ads: S.result.ads.map((ad) => ({ ...ad, status: ad.advertiser === 'Alfa' ? 'inactive' : 'active' })) }; renderResults()")
    assert "Letti tutti gli annunci, attivi e finiti: 10. Un inserzionista ha annunci attivi, gli altri solo annunci finiti." in page.inner_text("#o-first")
    # the EU and the UK together have no total: what was read is never called "all"
    page.evaluate("S.result = { ...S.result, country: 'EU', signals: { ...S.result.signals, listed_ads: null, loaded_share: .01, active_ads: 4 } }; renderResults()")
    assert "Letti 10 annunci, tra i più mostrati da Meta" in page.inner_text("#o-first") and "Letti tutti" not in page.inner_text("#o-first")
    assert _count(page, "#search > *") == 0 and _count(page, "#q-people") == 0 and _count(page, ".q-index a") == 4
    page.keyboard.press("3")
    page.wait_for_function("document.activeElement.id === 'q-ideas'")
    page.click("[data-q-more=ads]")
    assert _count(page, "#others h1") == 1 and page.locator("table.ads tbody tr").count() == 3
    assert "Google" not in page.inner_text("#results")


def test_every_advertiser_of_a_keyword_has_a_picture_kept():
    from ad_library_insights.web import app as web
    ads = [{"advertiser": "Alfa", "image_url": "a", "library_id": str(i)} for i in range(web.TABLE_THUMBNAILS)]
    late = [{"advertiser": "Beta", "image_url": None, "library_id": "x"}, {"advertiser": "Beta", "image_url": "b", "library_id": "y"}, {"advertiser": "Beta", "image_url": "b", "library_id": "z"}]
    assert [ad["library_id"] for ad in web._pictured({"mode": "keyword", "ads": ads + late})[web.TABLE_THUMBNAILS:]] == ["y"]
    assert len(web._pictured({"mode": "company", "ads": ads + late})) == web.TABLE_THUMBNAILS


def test_news_say_what_changed_and_what_did_not(site, page_of):
    page = page_of("it")
    key, ad = f"company:IT:{PAGE_ID}", {"library_id": "1", "ad_url": "https://www.facebook.com/ads/library/?id=1", "opening": "Un testo", "started": "2026-11-10", "days_running": 9, "new_text": True}
    rows = [{"key": "company:IT:9", "mode": "company", "label": "Beta", "country": "IT", "page_id": "9", "snapshots": 1, "last_taken_at": "2026-11-14T10:00:00+00:00", "active_ads": 1},
            {"key": key, "mode": "company", "label": "Alfa", "country": "IT", "page_id": PAGE_ID, "snapshots": 2, "last_taken_at": "2026-11-13T10:00:00+00:00", "active_ads": 18}]
    found = {"available": True, "subject": rows[1], "previous": {"taken_at": "2026-10-14T10:00:00+00:00", "active_ads": 9}, "current": {"taken_at": "2026-11-13T10:00:00+00:00", "active_ads": 18},
             "days_between": 30.0, "sample": False, "counts": {"new": 0, "new_texts": 0, "stopped": 0, "changed": 0}, "new": [], "stopped": [], "changed": [], "survival": {"measurable": True}}
    page.route("**/api/history", lambda route: route.fulfill(json={"subjects": rows}))
    page.route("**/api/history/changes*", lambda route: route.fulfill(json=found))
    page.click(".topbar [data-action=mode][data-value=news]")
    page.wait_for_selector("#others .o-dots")
    assert page.inner_text("#others h1") == "Nessun messaggio nuovo e nessuno finito."
    assert "Gli annunci attivi passano da 9 a 18. I messaggi sono gli stessi" in page.inner_text("#o-first")
    assert _count(page, ".o-shelf") == 0 and "cercata una volta sola" in page.inner_text(".o-saved li >> nth=0")

    found.update(counts={"new": 3, "new_texts": 2, "stopped": 2, "changed": 0}, new=[ad, ad, {**ad, "new_text": False}], stopped=[ad, {**ad, "text_goes_on": True}], survival={"measurable": False, "reason": "partial_list"})
    page.evaluate("(k) => openNews(k)", key)
    page.wait_for_selector(".o-shelf")
    assert page.inner_text("#others h1") == "2 messaggi nuovi, un messaggio rilanciato, un messaggio finito." and "può sembrare nuovo o finito" in page.inner_text("#o-first")
    assert page.locator(".o-shelf .now-pick").count() == 4 and "attivo per 9 giorni" in page.inner_text(".o-shelf >> nth=2")

    # read in part, or only a minimum: never "the same", never a bare number
    found.update(counts={"new": 0, "new_texts": 0, "stopped": 0, "changed": 0}, new=[], stopped=[], previous={**found["previous"], "at_least": True}, current={**found["current"], "at_least": True})
    rows[0]["active_ads_at_least"] = True
    found["previous"]["taken_at"] = "2026-11-13T09:50:00+00:00"
    page.evaluate("(k) => openNews(k)", key)
    page.wait_for_function("document.querySelectorAll('.o-shelf').length === 0")
    first = page.inner_text("#o-first")
    assert "Due ricerche a meno di un'ora di distanza" in page.inner_text("#others")
    assert "passano da almeno 9 a almeno 18" in first and "I messaggi sono gli stessi" not in first and "almeno 1 annunci attivi" in page.inner_text(".o-saved")


def test_the_page_runs_only_its_own_code(site):
    """The other tests set the policy aside to look inside the page: here it is on, as for who uses the app."""
    context = site.browser.new_context()
    page = context.new_page()
    blocked = []
    page.on("console", lambda m: "Content Security Policy" in m.text and blocked.append(m.text))
    answer = page.goto(site.base)
    policy = answer.headers["content-security-policy"]
    assert "script-src 'self' 'sha256-" in policy and "unsafe-inline" not in policy.split("style-src")[0] and "frame-ancestors 'none'" in policy
    page.wait_for_selector("#search input")
    page.evaluate("([r, id]) => { S.mode = r.mode; S.result = r; S.resultMode = r.mode; S.jobId = id; render(); }", [_result(site), site.job["id"]])
    page.wait_for_selector("#questions")
    page.evaluate("() => { const x = document.createElement('div'); x.innerHTML = '<img src=x onerror=\"window.hit = 1\">'; document.body.append(x); }")
    page.wait_for_timeout(300)
    assert page.evaluate("window.hit === undefined") and len(blocked) == 1                # only the code put in by hand was stopped
    context.close()


def test_a_search_does_not_start_from_another_site(tmp_path):
    client = TestClient(create_app(home=tmp_path))
    assert client.get("/api/pages?name=x&country=IT", headers={"Origin": "https://example.com"}).status_code == 403
