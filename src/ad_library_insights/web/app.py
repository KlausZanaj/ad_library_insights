"""The local web app: a small server on 127.0.0.1 and one page in the browser.

Everything runs on the user's computer. The server wraps the same research pipeline
the MCP tools use; searches run in the background one at a time and the page polls
for progress. No model is called from here: the Analysis and Plan levels end in a
text the user gives to their own assistant.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import re
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .. import (amounts, __version__, ai_runner, briefs, compare, confronto, consumption, details, google_ads, history, link, mcp_app, media,
               project, prossima, quaderno, rating, service, video)
from ..browser import BrowserMissing
from ..client import AdLibraryClient, normalise_country
from ..lab import precheck, ritmo
from ..storage import DiskCache, Throttle

STATIC = Path(__file__).parent / "static"
GOOGLE_PAGES = 5               # of 100 ads each, only when asked for: every page is a request, and Google may refuse them
TABLE_THUMBNAILS = 150         # thumbnails kept for the ads listed in the table


def _pictured(result: dict) -> list[dict]:
    """The ads whose thumbnail is kept: the first of the table and, for a keyword, one of each advertiser."""
    shown = result["ads"][:TABLE_THUMBNAILS]
    if result.get("mode") != "keyword":
        return shown
    seen, more = {ad.get("advertiser") for ad in shown if ad.get("image_url")}, []
    for ad in result["ads"][TABLE_THUMBNAILS:]:
        if ad.get("image_url") and ad.get("advertiser") not in seen:
            seen.add(ad.get("advertiser"))
            more.append(ad)
    return shown + more


KEYWORD_SCROLLS = 8
DURATA_WINDOWS = (60, 90, 120, 180)
_SAFE_NAME = re.compile(r"^[\w.-]+$")


@dataclass
class Job:
    """One search running in the background."""

    id: str
    params: dict
    status: str = "running"              # running | done | error
    phase: str = "queued"                # queued | waiting | list | details | media
    detail: dict = field(default_factory=dict)
    result: dict | None = None           # what the page shows
    raw: dict | None = None              # the pipeline result, with local file paths
    error: str | None = None

    def view(self) -> dict:
        return {"id": self.id, "status": self.status, "phase": self.phase, "detail": self.detail,
                "params": self.params, "error": self.error, "result": self.result}


def _media_url(path: str | None) -> str | None:
    return f"/media/{Path(path).name}" if path else None


def present(result: dict, params: dict) -> dict:
    """The research result as the page needs it: local pictures as URLs, plus the request."""
    return mcp_app.compact_result(result, params, url_prefix="/media/")


def open_folder(folder: Path) -> None:
    """Show a folder in the file manager of the user's computer."""
    import os
    import subprocess
    import sys

    if sys.platform.startswith("win"):
        os.startfile(str(folder))  # noqa: S606 - a folder the app itself wrote
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])


class Workspace:
    """Holds the client, the jobs and the one-at-a-time rule for page requests."""

    def __init__(self, client: AdLibraryClient | None = None, home: Path | None = None,
                 connection: link.Settings | None = None):
        self.client = client or AdLibraryClient(cache=DiskCache(), throttle=Throttle(), sleep=self._sleep)
        self.home = home
        self.connection = connection or link.Settings()
        self._used_tokens: set[str] = set()          # a confirmation token works once
        self._used_run_tokens: set[str] = set()
        self._connecting = threading.Lock()
        self.history = history.History(Path(home) / "snapshots" if home else None)
        self.companies = confronto.Companies(home)
        self.jobs: dict[str, Job] = {}
        self.ai_jobs: dict[str, dict] = {}
        self.frame_folders: dict[str, Path] = {}     # key given to the page -> stills folder of a pack
        self.opener = open_folder
        self.google = google_ads.GoogleAdsClient(Path(home) / "google" if home else None)
        self.google_pictures: dict[str, str] = {}       # address of the picture of each ad read on Google, by id
        self._lock = asyncio.Lock()
        self._current: Job | None = None

    async def _sleep(self, seconds: float) -> None:
        """Pauses asked by the client; long ones are shown as "waiting" on the page."""
        job = self._current
        if job is None or seconds < 3:
            await asyncio.sleep(seconds)
            return
        before = (job.phase, job.detail)
        job.phase, job.detail = "waiting", {"seconds": round(seconds)}
        try:
            await asyncio.sleep(seconds)
        finally:
            job.phase, job.detail = before

    # --- jobs -------------------------------------------------------------------------

    def start(self, params: dict) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], params=params)
        self.jobs[job.id] = job
        job.task = asyncio.create_task(self._run(job))   # keep a reference so it is not collected
        return job

    async def _collect(self, job: Job, params: dict, page_id: str | None = None,
                       side: int | None = None) -> dict:
        """One search with its reach reading, thumbnails and saved snapshot."""
        mark = {"side": side} if side else {}
        job.phase, job.detail = "list", dict(mark)
        use_cache = not params.get("fresh")
        active_status = params["active_status"]

        def listing(event: dict) -> None:
            if job.phase == "list":
                job.detail = {**mark, **event}

        if page_id:
            result = await service.research_company(self.client, params["country"], page_id=page_id,
                                                    active_status=active_status, use_cache=use_cache,
                                                    on_progress=listing)
            fallback_name = params.get("page_name_b") if side == 2 else params.get("page_name")
            if fallback_name:
                page_meta = result.setdefault("page", {"page_id": str(page_id)})
                if not page_meta.get("name"):
                    page_meta["name"] = fallback_name
                if not result.get("query") or result.get("query") == str(page_id):
                    result["query"] = fallback_name
        else:
            result = await service.research(self.client, params["query"], params["country"],
                                            active_status=active_status,
                                            scroll_rounds=KEYWORD_SCROLLS, use_cache=use_cache, on_progress=listing)
            result["mode"] = "keyword"
        if result.get("ads"):
            # as many concepts that are over as concepts on air: what stopped says as much as what runs
            deep = params["deep"] * (2 if active_status == "all" else 1)
            plan = service.estimate_deep(result, deep, params["frames"])
            job.phase = "details"
            job.detail = {**mark, "done": 0, "total": plan["ads"], "eta_seconds": plan["seconds"]}

            def progress(event: dict) -> None:
                if job.phase == "details":
                    job.detail = {**mark, "done": event["done"], "total": event["total"],
                                  "eta_seconds": event["eta_seconds"]}

            await service.deepen(self.client, result, deep, params["frames"], progress, use_cache)
            job.phase, job.detail = "media", dict(mark)
            await asyncio.to_thread(media.save_ad_media, _pictured(result), self.client.media)
            # what changed is told on the active ads: the ended ones stay in the list for a year
            result["changes"] = history.summary(self.history.record(history.active_only(result)))
            key = history.subject(result)["key"]
            snaps = self.history.snapshots(key)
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
                result["site"] = google_ads.main_site(result["ads"])
            service.refresh_structure(result, snapshots=snaps)
        return result

    async def _run(self, job: Job) -> None:
        params = job.params
        async with self._lock:
            self._current = job
            try:
                if params["mode"] == "compare":
                    first = await self._collect(job, params, params["page_id"], side=1)
                    second = await self._collect(job, params, params["page_id_b"], side=2)
                    any_ads = bool(first.get("ads") or second.get("ads"))
                    not_blocked = first.get("outcome") != "blocked" and second.get("outcome") != "blocked"
                    job.result = {"mode": "compare", "country": params["country"], "request": params,
                                  "sides": [present(first, params), present(second, params)],
                                  "comparison": compare.compare(first, second) if (any_ads and not_blocked) else None}
                elif params["mode"] == "differences":
                    job.result = await self._compare_group(job, params)
                elif params["mode"] == "durata":
                    job.phase, job.detail = "list", {}
                    snaps = self.history.snapshots(f"company:{params['country']}:{params['page_id']}")
                    found = await service.analyze_durata(
                        self.client,
                        params["country"],
                        params["page_id"],
                        window_days=params["window_days"],
                        use_cache=not params.get("fresh"),
                        snapshots=snaps,
                    )
                    job.result = found
                    for source in reversed(list(self.jobs.values())):
                        if (source is not job and source.status == "done" and source.raw
                                and source.params.get("mode") == "company"
                                and source.params.get("country") == params["country"]
                                and (source.params.get("page_id") == params["page_id"]
                                     or (source.raw.get("page") or {}).get("page_id") == params["page_id"])):
                            source.raw["durata"] = found["durata"]
                            had_valid_ritmo = bool((source.raw.get("ritmo") or {}).get("available"))
                            enriched_ritmo = None
                            if had_valid_ritmo:
                                if (found.get("durata") or {}).get("available"):
                                    enriched_ritmo = ritmo.analyze(
                                        source.raw["ads"],
                                        mode="company",
                                        loaded_share=service._loaded_share(source.raw),
                                        snapshots=snaps,
                                        durata_report=found["durata"],
                                        active_status=service.listed_status(source.raw),
                                        as_of=service.read_on(source.raw),
                                    )
                            elif found.get("ritmo"):
                                enriched_ritmo = found["ritmo"]
                            if enriched_ritmo is not None:
                                source.raw["ritmo"] = enriched_ritmo
                            if isinstance(source.result, dict):
                                source.result["durata"] = found["durata"]
                                if enriched_ritmo is not None:
                                    source.result["ritmo"] = enriched_ritmo
                            if had_valid_ritmo or enriched_ritmo is not None:
                                job.result = {
                                    **found,
                                    "ritmo": enriched_ritmo if enriched_ritmo is not None else source.raw["ritmo"],
                                }
                            break
                else:
                    result = await self._collect(
                        job, params, params["page_id"] if params["mode"] == "company" else None)
                    job.raw, job.result = result, present(result, params)
                job.status = "done"
            except Exception as exc:  # shown to the user instead of a dead spinner
                job.status, job.error = "error", f"{type(exc).__name__}: {exc}"
            finally:
                self._current = None

    # --- what a company does differently, and the next test -------------------------------

    async def _compare_group(self, job: Job, params: dict) -> dict:
        """Read the recent ads of a page and of its competitors, one page at a time."""
        def progress(event: dict) -> None:
            job.phase, job.detail = "list", {"side": event["done"] + 1, "of": event["total"]}

        found, _ = await confronto.compare(self.client, self.companies, params["country"], params["page_id"],
                                           params["rivals"], progress, not params.get("fresh"))
        return found

    async def rivals(self, request: Request) -> Response:
        """Competitors that can be chosen without typing, and the last comparison of the page."""
        try:
            country = normalise_country(request.query_params.get("country", ""))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        page_id = request.query_params.get("page_id", "")
        return JSONResponse(await asyncio.to_thread(
            confronto.choices, self.companies, self.history, country, page_id))

    async def create_differences_job(self, request: Request) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            params = {"mode": "differences", **confronto.request(await _json_object(request))}
        except (ValueError, TypeError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse(self.start(params).view(), status_code=202)

    async def run_promises(self, request: Request) -> Response:
        """The blind reading of the promises, by the user's own Claude Code."""
        body, err = await self._verify_page_token(request, "x-run-token", self._used_run_tokens)
        if err is not None:
            return err
        assert body is not None
        if any(j.get("status") == "running" for j in self.ai_jobs.values()):
            return JSONResponse({"error": "already_running"}, status_code=409)
        try:
            country, page_id = normalise_country(body.get("country", "")), str(body.get("page_id") or "")
            _, sheet = confronto.blind_sheet(self.companies, country, page_id)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        entry: dict = {"id": uuid.uuid4().hex[:12], "status": "running", "level": "promises", "promises": None,
                       "error": None, "detail": None}
        self.ai_jobs[entry["id"]] = entry
        entry["_task"] = asyncio.create_task(self._run_promises(entry, country, page_id, sheet))
        return JSONResponse(self._public_ai_job(entry), status_code=202)

    async def read_google(self, request: Request) -> Response:
        """The ads of one site on Google. It never fails the report: what went wrong is in the answer.

        One request, or two when they complete the list: the ads on air are the first of the list, so more
        pages would not change them. ``all`` reads on, ``fresh`` asks again what was read less than a day ago.
        """
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
            country = str(body.get("country") or "ALL")
            found = await self.google.read(str(body.get("domain") or "")[:253], country, GOOGLE_PAGES if body.get("all") else None, bool(body.get("fresh")))
        except (ValueError, TypeError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        self.google_pictures.update({ad["id"]: ad["image"] for ad in found["ads"] if ad.get("image")})
        return JSONResponse(found)

    async def google_picture(self, request: Request) -> Response:
        """The picture of an ad already read on Google, kept on disk like those of Meta: only addresses Google gave are opened."""
        name = request.path_params["name"]
        path = await asyncio.to_thread(self.client.media.save, self.google_pictures.get(name), f"google_{name}") \
            if name in self.google_pictures else None
        if not path:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return FileResponse(path, headers={"Cache-Control": "max-age=86400"})

    async def _run_promises(self, entry: dict, country: str, page_id: str, sheet: str) -> None:
        def read() -> dict:
            with tempfile.TemporaryDirectory() as empty:        # nothing to open: the reading stays blind
                return ai_runner.run_claude_brief(sheet, empty, instruction=(
                    "Classify every text passed via standard input as it asks. Reply with the JSON object only."))
        try:
            done = await asyncio.to_thread(read)
            if not done.get("ok"):
                entry.update(status="error", error=done.get("error") or "command_failed", detail=done.get("detail"))
                return
            entry["promises"] = confronto.add_promises(self.companies, country, page_id, done["markdown"])
            entry["status"] = "done"
        except Exception as exc:
            entry.update(status="error", error="unreadable", detail=f"{type(exc).__name__}: {exc}")

    async def test_plan(self, request: Request) -> Response:
        return await self._test(request, lambda body: prossima.preview(body.get("card") or {}, self.home))

    async def tests(self, request: Request) -> Response:
        if request.method == "GET":
            return JSONResponse(prossima.notebook(self.home))
        return await self._test(request, lambda body: prossima.start(
            body.get("card") or {}, body.get("ads") or [], str(body.get("name") or ""), self.home))

    async def restart_tests(self, request: Request) -> Response:
        return await self._test(request, lambda body: prossima.restart(body.get("card") or {}, self.home, str(body.get("id") or "")))

    async def test_results(self, request: Request) -> Response:
        return await self._test(request, lambda body: prossima.finish(
            request.path_params["test_id"], body.get("rows") or [], str(body.get("csv") or ""), self.home,
            str(body.get("column") or ""), body.get("card")))

    async def drop_test(self, request: Request) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        return JSONResponse({"ok": await asyncio.to_thread(quaderno.drop, request.path_params["test_id"], self.home)})

    async def _test(self, request: Request, work) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            return JSONResponse(await asyncio.to_thread(work, await _json_object(request)))
        except (ValueError, TypeError, AttributeError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    def _pack_extra(self, job: Job) -> dict:
        """What the brief of a company adds to its ads: the last comparison and the lessons of past tests."""
        page_id = str((job.raw.get("page") or {}).get("page_id") or "")
        compared = (self.companies.report(job.raw["country"], page_id)
                    if job.raw.get("mode") == "company" and page_id.isdigit() else None)
        return {"differences": compared, "known": quaderno.learned(self.home, project.load(self.home) or {})}

    # --- request handlers -------------------------------------------------------------

    async def index(self, request: Request) -> Response:
        page = (STATIC / "index.html").read_bytes()
        inline = re.search(rb"<script>(.*?)</script>", page, re.S)         # the theme, set before the page is drawn
        allowed = f" 'sha256-{base64.b64encode(hashlib.sha256(inline[1]).digest()).decode()}'" if inline else ""
        # the ads are written by others: the page runs only its own scripts and talks only to this app
        policy = (f"default-src 'self'; script-src 'self'{allowed}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                  "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        return Response(page, media_type="text/html", headers={"Cache-Control": "no-store", "Content-Security-Policy": policy,
                                                               "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})

    async def media_file(self, request: Request) -> Response:
        name = request.path_params["name"]
        path = self.client.media.directory / name
        if not _SAFE_NAME.match(name) or not path.is_file():
            return JSONResponse({"error": "not_found"}, status_code=404)
        return FileResponse(path, headers={"Cache-Control": "max-age=86400", "X-Content-Type-Options": "nosniff"})

    async def state(self, request: Request) -> Response:
        return JSONResponse({"version": __version__, "project": project.load(self.home),
                             "deep_choices": list(consumption.DEEP_CHOICES)})

    async def estimate(self, request: Request) -> Response:
        """Usage before a search starts. ``ads`` is the number of concepts asked for.

        The ads that will really be opened are known only once the list is loaded, so
        the time is given for the ceiling: at most two ads opened per concept, for the
        concepts asked and as many that are over. The list itself has to be read first.
        """
        query = request.query_params
        frames = query.get("frames") == "1"
        try:
            concepts = max(0, int(query.get("ads", 10)))
            found = consumption.estimate(query.get("level", "data"), concepts, frames)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        ceiling = rating.read_ceiling(2 * concepts)
        found.update(concepts=concepts, ceiling=ceiling, seconds=round(details.LIST_SECONDS) + details.estimate_seconds(
            ceiling, min(concepts, consumption.ADS_WITH_FRAMES) if frames else 0))
        return JSONResponse(found)

    async def pages(self, request: Request) -> Response:
        if not _allowed_origin(request):                      # it starts a search on Meta: only for this app's page
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        name = (request.query_params.get("name") or "").strip()
        try:
            country = normalise_country(request.query_params.get("country", ""))
            if not name:
                raise ValueError("name must not be empty")
            async with self._lock:
                found = await service.find_pages(self.client, name, country)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except BrowserMissing as exc:
            return JSONResponse({"error": f"BrowserMissing: {exc}"}, status_code=503)
        logos = await asyncio.to_thread(
            lambda: [self.client.media.save(p.get("logo_url"), f"page_{p['page_id']}_logo")
                     for p in found["pages"][:12]])
        for page, logo in zip(found["pages"], logos):
            page["logo"] = _media_url(logo)
        for page in found["pages"]:
            page.pop("logo_url", None)
        return JSONResponse(found)

    async def get_project(self, request: Request) -> Response:
        return JSONResponse({"project": project.load(self.home)})

    async def put_project(self, request: Request) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        card, errors = project.save(body, self.home)
        if errors:
            return JSONResponse({"errors": errors, "project": None})   # 200: a refused card is not a failed request
        return JSONResponse({"project": card})

    async def precheck_api(self, request: Request) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
            raw_price = body.get("price")
            if raw_price is None or isinstance(raw_price, bool):
                raise ValueError("price is required")
            raw_ideas = body.get("ideas")
            if isinstance(raw_ideas, bool):
                raise ValueError("ideas must be an integer")
            ideas = precheck.DEFAULT_IDEAS if raw_ideas in (None, "") else int(raw_ideas)
            raw_mult = body.get("multiplier")
            if isinstance(raw_mult, bool):
                raise ValueError("multiplier must be a number")
            multiplier = precheck.DEFAULT_MULTIPLIER if raw_mult in (None, "") else float(raw_mult)
            kwargs = {
                "price": float(raw_price),
                "product_cost": _opt_float(body.get("product_cost"), 0.0, "product_cost"),
                "market": str(body.get("market") or ""),
                "vat_pct": _opt_float(body.get("vat_pct"), 0.0, "vat_pct"),
                "shipping_cost": _opt_float(body.get("shipping_cost"), 0.0, "shipping_cost"),
                "payment_fee_pct": _opt_float(body.get("payment_fee_pct"), 0.0, "payment_fee_pct"),
                "payment_fee_fixed": _opt_float(body.get("payment_fee_fixed"), 0.0, "payment_fee_fixed"),
                "return_rate_pct": _opt_float(body.get("return_rate_pct"), 0.0, "return_rate_pct"),
                "other_costs": _opt_float(body.get("other_costs"), 0.0, "other_costs"),
                "ad_fee_pct": _opt_float(body.get("ad_fee_pct"), None, "ad_fee_pct"),
                "ideas": ideas,
                "multiplier": multiplier,
                "test_budget": _opt_float(body.get("test_budget"), None, "test_budget"),
            }
            found = precheck.analyze(**kwargs)
        except (ValueError, TypeError) as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return JSONResponse({"ok": True, **found})

    async def create_job(self, request: Request) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
            active_status = str(body.get("active_status") or "all").strip().lower()        # active and ended together
            if active_status not in ("active", "all"):
                raise ValueError("active_status must be active or all")
            params = {
                "mode": body.get("mode"),
                "country": normalise_country(body.get("country", "")),
                "level": body.get("level", "data"),
                "deep": max(0, min(int(body.get("deep", 10)), max(consumption.DEEP_CHOICES))),
                "frames": bool(body.get("frames")),
                "query": (body.get("query") or "").strip(),
                "page_id": str(body.get("page_id") or "").strip(),
                "page_id_b": str(body.get("page_id_b") or "").strip(),
                "page_name": str(body.get("page_name") or "").strip()[:160],
                "page_name_b": str(body.get("page_name_b") or "").strip()[:160],
                "active_status": active_status,
                "fresh": bool(body.get("fresh")),      # skip the cache: used to look for changes
            }
            if params["mode"] not in ("keyword", "company", "compare"):
                raise ValueError("mode must be keyword, company or compare")
            if params["level"] not in consumption.LEVELS:
                raise ValueError("unknown level")
            if params["mode"] == "keyword" and not params["query"]:
                raise ValueError("query must not be empty")
            if params["mode"] in ("company", "compare") and not params["page_id"].isdigit():
                raise ValueError("page_id must be the numeric id of an advertiser page")
            if params["mode"] == "compare":
                if not params["page_id_b"].isdigit() or params["page_id_b"] == params["page_id"]:
                    raise ValueError("page_id_b must be the numeric id of a second, different page")
                params["level"] = "data"            # a comparison is code only
        except (ValueError, TypeError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        if params["level"] == "data":
            params["frames"] = False
        return JSONResponse(self.start(params).view(), status_code=202)

    async def create_durata_job(self, request: Request) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
            page_id = str(body.get("page_id") or "").strip()
            if not page_id.isdigit():
                raise ValueError("page_id must be the numeric id of an advertiser page")
            country = normalise_country(body.get("country", ""))
            window_days = int(body.get("window_days", 90))
            if window_days not in DURATA_WINDOWS:
                raise ValueError(f"window_days must be one of {DURATA_WINDOWS}")
            fresh = bool(body.get("fresh"))
        except (ValueError, TypeError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        params = {"mode": "durata", "page_id": page_id, "country": country,
                  "window_days": window_days, "fresh": fresh}
        return JSONResponse(self.start(params).view(), status_code=202)

    async def get_job(self, request: Request) -> Response:
        job = self.jobs.get(request.path_params["job_id"])
        if not job:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return JSONResponse(job.view())

    async def saved_searches(self, request: Request) -> Response:
        return JSONResponse({"subjects": self.history.subjects()})

    async def wall(self, request: Request) -> Response:
        """Ads already saved on this computer, for the opening screen. Nothing is requested from Meta."""
        def read() -> list[dict]:
            latest = [self.history.snapshots(row["key"])[-1:] for row in self.history.subjects()[:12]]
            return history.longest_running([snapshot for found in latest for snapshot in found])
        ads = await asyncio.to_thread(read)
        return JSONResponse({"ads": [{**{k: ad[k] for k in ("name", "days", "active", "taken_at")},
                                      "src": _media_url(ad["file"])} for ad in ads]})

    async def changes(self, request: Request) -> Response:
        found = self.history.changes(request.query_params.get("key", ""))
        for group in ("new", "stopped", "changed"):
            for ad in found.get(group, []):
                ad["thumbnail"] = _media_url(ad.pop("thumbnail_path", None))
        return JSONResponse(found)

    async def ritmo_history(self, request: Request) -> Response:
        return JSONResponse(self.history.ritmo(request.query_params.get("key", "")))

    async def brief(self, request: Request) -> Response:
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        job = self.jobs.get(str(body.get("job_id")))
        if not job or not job.raw or not job.raw.get("ads"):
            return JSONResponse({"error": "not_found"}, status_code=404)
        level = body.get("level", "analysis")
        card = project.load(self.home)
        if level == "plan" and not card:
            return JSONResponse({"error": "project_required"}, status_code=409)
        frames = bool(body.get("frames")) and bool(job.params.get("frames"))    # only if they were collected
        try:
            made = briefs.prepare(level, job.raw, int(body.get("ads", 10)), frames, card,
                                  body.get("lang", "it"),
                                  Path(self.home) / "packs" if self.home else None, **self._pack_extra(job))
        except (ValueError, TypeError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        deep = job.raw.get("deep") or {}
        read = deep["concepts"] if "concepts" in deep else (
            len([ad for ad in job.raw["ads"] if "reach" in ad]) or job.params["deep"])
        made["collected"] = {"ads": read, "frames": bool(job.params.get("frames"))}
        # the page names the pack by its folder only and opens the stills through a key
        made["folder_name"] = Path(made["folder"]).name
        made["frames_key"] = None
        if made.get("frames_folder"):
            made["frames_key"] = uuid.uuid4().hex
            self.frame_folders[made["frames_key"]] = Path(made["frames_folder"])
        return JSONResponse(made)

    async def open_frames(self, request: Request) -> Response:
        """Open the stills folder of a pack this app wrote; nothing else can be opened."""
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
        except ValueError:
            return JSONResponse({"error": "bad_request"}, status_code=400)
        folder = self.frame_folders.get(str(body.get("key") or ""))
        if folder is None or not folder.is_dir():
            return JSONResponse({"error": "not_found"}, status_code=404)
        try:
            self.opener(folder)
        except OSError as exc:
            return JSONResponse({"error": "open_failed", "detail": type(exc).__name__}, status_code=500)
        return JSONResponse({"opened": True, "pictures": sum(1 for p in folder.iterdir() if p.is_file())})


    async def _verify_page_token(
        self, request: Request, header_name: str, seen_tokens: set[str]
    ) -> tuple[dict | None, Response | None]:
        """Validate a single-use token issued by the local 127.0.0.1 page."""
        if not _own_page(request):
            return None, JSONResponse({"error": "forbidden_origin"}, status_code=403)
        if not (request.headers.get("content-type") or "").split(";")[0].strip() == "application/json":
            return None, JSONResponse({"error": "bad_request"}, status_code=400)
        try:
            body = await request.json()
        except ValueError:
            body = None
        token = request.headers.get(header_name, "")
        if not isinstance(body, dict) or not _TOKEN.match(token) or body.get("token") != token:
            return None, JSONResponse({"error": "bad_token"}, status_code=403)
        if token in seen_tokens:
            return None, JSONResponse({"error": "bad_token"}, status_code=403)
        seen_tokens.add(token)
        return body, None

    @staticmethod
    def _public_ai_job(entry: dict) -> dict:
        return {k: v for k, v in entry.items() if k != "_task"}

    async def _run_ai_job(self, entry: dict, brief_text: str, pack_folder: Path, lang: str) -> None:
        try:
            res = await asyncio.to_thread(ai_runner.run_claude_brief, brief_text, pack_folder, lang)
            if res.get("ok"):
                entry["status"] = "done"
                entry["markdown"] = res["markdown"]
                entry["audit"] = res.get("audit")
            else:
                entry["status"] = "error"
                entry["error"] = res.get("error") or "command_failed"
                entry["detail"] = res.get("detail")
        except Exception as exc:
            entry["status"] = "error"
            entry["error"] = "command_failed"
            entry["detail"] = f"{type(exc).__name__}: {exc}"

    async def ai_run(self, request: Request) -> Response:
        """Execute a prepared Level 2/3 brief directly via local Claude Code CLI."""
        body, err = await self._verify_page_token(request, "x-run-token", self._used_run_tokens)
        if err is not None:
            return err
        assert body is not None
        if any(j.get("status") == "running" for j in self.ai_jobs.values()):
            return JSONResponse({"error": "already_running"}, status_code=409)
        job = self.jobs.get(str(body.get("job_id") or ""))
        if not job or not job.raw or not job.raw.get("ads"):
            return JSONResponse({"error": "not_found"}, status_code=404)
        level = body.get("level", "analysis")
        if level not in briefs.LEVELS:
            return JSONResponse({"error": "unknown level"}, status_code=400)
        card = project.load(self.home)
        if level == "plan" and not card:
            return JSONResponse({"error": "project_required"}, status_code=409)
        frames = bool(body.get("frames")) and bool(job.params.get("frames"))
        lang = "en" if body.get("lang") == "en" else "it"
        try:
            made = briefs.prepare(
                level, job.raw, int(body.get("ads", 10)), frames, card, lang,
                Path(self.home) / "packs" if self.home else None, **self._pack_extra(job),
            )
        except (ValueError, TypeError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

        ai_id = uuid.uuid4().hex[:12]
        pack_folder = Path(made["folder"])
        entry: dict = {
            "id": ai_id,
            "status": "running",
            "level": level,
            "folder_name": pack_folder.name,
            "markdown": None,
            "audit": None,
            "error": None,
            "detail": None,
        }
        self.ai_jobs[ai_id] = entry
        entry["_task"] = asyncio.create_task(self._run_ai_job(entry, made["text"], pack_folder, lang))
        return JSONResponse(self._public_ai_job(entry), status_code=202)

    async def get_ai_job(self, request: Request) -> Response:
        entry = self.ai_jobs.get(request.path_params["job_id"])
        if not entry:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return JSONResponse(self._public_ai_job(entry))

    async def video_inspect(self, request: Request) -> Response:
        """Inspect a single video ad on demand and expose hook/body sheets via /media/."""
        if not _allowed_origin(request):
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        try:
            body = await _json_object(request)
            ad_id = video.validate_ad_id(str(body.get("ad_id") or ""))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        try:
            res = await video.inspect_video(
                ad_id,
                transcribe=False,
                use_cache=not bool(body.get("fresh")),
                media_dir=self.client.media.directory,
            )
        except (ValueError, OSError, RuntimeError) as exc:
            return JSONResponse({"ok": False, "outcome": "unavailable", "ad_id": ad_id, "note": str(exc)})
        staged = mcp_app.stage_video_sheets(res, ad_id, self.client.media.directory)
        if not staged.get("ok"):
            return JSONResponse(staged)
        return JSONResponse({
            "ok": True,
            "ad_id": staged["ad_id"],
            "duration": staged.get("duration"),
            "width": staged.get("width"),
            "height": staged.get("height"),
            "aspect_ratio": staged.get("aspect_ratio"),
            "hook_sheet": _media_url(staged.get("hook_sheet_name")),
            "body_sheet": _media_url(staged.get("body_sheet_name")),
            "from_cache": staged.get("from_cache", False),
        })

    async def history_latest(self, request: Request) -> Response:
        """Return the latest live Studio result (if in memory) or latest snapshot metadata."""
        key = (request.query_params.get("key") or "").strip()
        for job in reversed(list(self.jobs.values())):
            if job.status != "done" or not job.result or not job.raw:
                continue
            subj_key = ((job.result.get("changes") or {}).get("key")
                        or history.subject(job.raw)["key"])
            if not key or subj_key == key:
                return JSONResponse({"available": True, "job_id": job.id, "result": job.result})
        subjects = self.history.subjects()
        target = next((s for s in subjects if s["key"] == key), None) if key else (subjects[0] if subjects else None)
        if not target:
            return JSONResponse({"available": False})
        snaps = self.history.snapshots(target["key"])
        latest = snaps[-1] if snaps else None
        return JSONResponse({
            "available": bool(latest),
            "subject": target,
            "changes": self.history.changes(target["key"]) if len(snaps) >= 2 else None,
            "ritmo": self.history.ritmo(target["key"]) if target["mode"] == "company" else None,
            "taken_at": latest.get("taken_at") if latest else None,
        })

    # --- connection to Claude Code ----------------------------------------------------

    async def link_status(self, request: Request) -> Response:
        """What is already in place; no command is run here."""
        return JSONResponse(link.status(self.connection))

    async def link_mcp(self, request: Request) -> Response:
        """The slow check (``claude mcp list``), asked by the page in the background."""
        return JSONResponse(await asyncio.to_thread(link.mcp_status, self.connection))

    async def link_connect(self, request: Request) -> Response:
        """Register the server and copy the skills. Only the page itself may ask, once per token."""
        body, err = await self._verify_page_token(request, "x-link-token", self._used_tokens)
        if err is not None:
            return err
        assert body is not None
        assistant = body.get("assistant") or "claude"
        if assistant not in ("claude", "codex", "antigravity"):
            return JSONResponse({"error": "unknown_assistant"}, status_code=400)
        if not self._connecting.acquire(blocking=False):
            return JSONResponse({"error": "busy"}, status_code=409)
        try:
            if assistant == "claude":
                done = await asyncio.to_thread(link.connect, self.connection, bool(body.get("overwrite_skills")))
            else:
                done = await asyncio.to_thread(link.connect_other, self.connection, assistant)
        finally:
            self._connecting.release()
        return JSONResponse(done, status_code=200 if done.get("ok") else 500)


_TOKEN = re.compile(r"^[0-9a-f]{32,128}$")


async def _json_object(request: Request) -> dict:
    try:
        body = await request.json()
    except (ValueError, TypeError) as exc:
        raise ValueError("body must be valid JSON") from exc
    if not isinstance(body, dict):
        raise ValueError("body must be a JSON object")
    return body


def _opt_float(val, default: float | None, name: str) -> float | None:
    if val in (None, ""):
        return default
    found = amounts.read(val)
    if found is None:
        raise ValueError(f"{name} must be a number")
    return found


def _allowed_origin(request: Request) -> bool:
    """Allow same-origin local browser calls and local non-browser clients without Origin."""
    if (request.headers.get("sec-fetch-site") or "").strip().lower() == "cross-site":
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return True
    host = (request.headers.get("host") or "").strip()
    if not host:
        return False
    _, _, port = host.partition(":")
    if port and not port.isdigit():
        return False
    own = {f"http://{h}" + (f":{port}" if port else "") for h in ("127.0.0.1", "localhost")}
    return origin in own


def _own_page(request: Request) -> bool:
    """True only for a request sent by this app's own page on 127.0.0.1 (Origin and Host both say so)."""
    origin = request.headers.get("origin")
    host = request.headers.get("host", "")
    name, _, port = host.partition(":")
    if name != "127.0.0.1":
        return False
    return origin == "http://127.0.0.1" + (f":{port}" if port else "")


def create_app(client: AdLibraryClient | None = None, home: Path | None = None,
               connection: link.Settings | None = None) -> Starlette:
    """The ASGI app. ``client``, ``home`` and ``connection`` are injectable for offline tests."""
    space = Workspace(client, home, connection)
    app = Starlette(
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])],
        routes=[
        Route("/", space.index),
        Route("/media/{name}", space.media_file),
        Route("/api/state", space.state),
        Route("/api/estimate", space.estimate),
        Route("/api/pages", space.pages),
        Route("/api/project", space.get_project, methods=["GET"]),
        Route("/api/project", space.put_project, methods=["PUT"]),
        Route("/api/precheck", space.precheck_api, methods=["POST"]),
        Route("/api/jobs", space.create_job, methods=["POST"]),
        Route("/api/rivals", space.rivals),
        Route("/api/differences", space.create_differences_job, methods=["POST"]),
        Route("/api/google", space.read_google, methods=["POST"]),
        Route("/google-picture/{name}", space.google_picture),
        Route("/api/ai/promises", space.run_promises, methods=["POST"]),
        Route("/api/tests/plan", space.test_plan, methods=["POST"]),
        Route("/api/tests", space.tests, methods=["GET", "POST"]),
        Route("/api/tests/restart", space.restart_tests, methods=["POST"]),
        Route("/api/tests/{test_id}", space.drop_test, methods=["DELETE"]),
        Route("/api/tests/{test_id}/results", space.test_results, methods=["POST"]),
        Route("/api/durata", space.create_durata_job, methods=["POST"]),
        Route("/api/jobs/{job_id}", space.get_job),
        Route("/api/brief", space.brief, methods=["POST"]),
        Route("/api/ai/run", space.ai_run, methods=["POST"]),
        Route("/api/ai/jobs/{job_id}", space.get_ai_job),
        Route("/api/video/inspect", space.video_inspect, methods=["POST"]),
        Route("/api/frames/open", space.open_frames, methods=["POST"]),
        Route("/api/link/status", space.link_status),
        Route("/api/link/mcp", space.link_mcp),
        Route("/api/link/connect", space.link_connect, methods=["POST"]),
        Route("/api/history", space.saved_searches),
        Route("/api/wall", space.wall),
        Route("/api/history/latest", space.history_latest),
        Route("/api/history/changes", space.changes),
        Route("/api/history/ritmo", space.ritmo_history),
        Mount("/docs/images", StaticFiles(directory=Path(__file__).resolve().parents[3] / "docs" / "images", check_dir=False), name="docs_images"),
        Mount("/static", StaticFiles(directory=STATIC), name="static"),
        ],
    )
    app.state.workspace = space
    return app


def serve(port: int = 8765, open_browser: bool = True) -> None:
    """Run the app on 127.0.0.1 and open it in the default browser."""
    import socket
    import threading
    import webbrowser

    import uvicorn

    for candidate in range(port, port + 20):          # first free port from the preferred one
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", candidate)) != 0:
                port = candidate
                break
    url = f"http://127.0.0.1:{port}/"
    print(f"Ad Library Insights: {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.2, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")
