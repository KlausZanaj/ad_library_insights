"""Ads a company publishes on Google, read from the public Ads Transparency Center.

One request answers how many ads a domain has in a country, their format, the first
and last day they were shown and on how many days they really were. Ads are listed by
last day shown, newest first, so a long list cut short holds the latest ads and is not
a sample of the company.

The country only chooses which ads are listed. Their dates and days are the same whatever
country is asked for: an ad published in Italy and still shown in Spain counts as running.

Google does not publish spend, clicks, keywords or the kind of campaign. Nothing read
here can be added to a figure read from Meta.

The endpoint belongs to Google's own page and may change without notice: whatever does
not look as expected is reported as "changed", never as zero. A refusal is final: the
module stops, writes down until when, and does not try to get around it.
"""
from __future__ import annotations

import asyncio
import base64
import calendar
import contextlib
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Awaitable, Callable, NamedTuple

from .client import EU_UK, normalise_country
from .storage import DiskCache, Throttle, _read_json, _write_json, home_dir

BASE = "https://adstransparency.google.com"
SEARCH_URL = BASE + "/anji/_/rpc/SearchService/SearchCreatives?authuser="
PAGE_SIZE = 100                   # above 100 the service answers 200 with an empty object
CACHE_SECONDS = 24 * 3600
KEPT_SECONDS = 30 * 24 * 3600     # an older list is shown, with its date, when a new one cannot be read
MIN_INTERVAL = 2.5
MAX_PER_HOUR = 25                 # our own prudence: the real threshold is not known
LONGEST_WAIT = 30.0               # a longer wait is reported instead of slept through
PAUSES = (3600, 7200, 14400, 21600)   # after a refusal, longer when it happens again
LONGEST_PAUSE = 24 * 3600
TIMEOUT = 20
MAX_BYTES = 20_000_000
PUBLICATION_DELAY_DAYS = 3        # an ad can take 48-72 hours to appear
MONTHS = 12                       # ads not shown for a year are taken down
CONTROL_DOMAIN = "google.com"     # tells a domain without ads from a service that stopped answering
CONTROL_COUNTRY = "IT"

FORMATS = {1: "text", 2: "image", 3: "video"}
USEFUL_FIELDS = {"3": "preview", "4": "format", "12": "advertiser", "13": "days_shown"}

# Google's own code for a country is 2000 plus its ISO number.
_ISO_NUMBERS = """
AD20 AE784 AF4 AG28 AI660 AL8 AM51 AO24 AQ10 AR32 AS16 AT40 AU36 AW533 AZ31 BA70 BB52 BD50 BE56 BF854
BG100 BH48 BI108 BJ204 BM60 BN96 BO68 BQ535 BR76 BS44 BT64 BV74 BW72 BY112 BZ84 CA124 CC166 CD180 CF140
CG178 CH756 CI384 CK184 CL152 CM120 CN156 CO170 CR188 CV132 CW531 CX162 CY196 CZ203 DE276 DJ262 DK208
DM212 DO214 DZ12 EC218 EE233 EG818 EH732 ER232 ES724 ET231 FI246 FJ242 FK238 FM583 FO234 FR250 GA266
GB826 GD308 GE268 GF254 GG831 GH288 GI292 GL304 GM270 GN324 GP312 GQ226 GR300 GS239 GT320 GU316 GW624
GY328 HK344 HM334 HN340 HR191 HT332 HU348 ID360 IE372 IL376 IM833 IN356 IO86 IQ368 IS352 IT380 JE832
JM388 JO400 JP392 KE404 KG417 KH116 KI296 KM174 KN659 KR410 KW414 KY136 KZ398 LA418 LB422 LC662 LI438
LK144 LR430 LS426 LT440 LU442 LV428 LY434 MA504 MC492 MD498 ME499 MF663 MG450 MH584 MK807 ML466 MM104
MN496 MO446 MP580 MQ474 MR478 MS500 MT470 MU480 MV462 MW454 MX484 MY458 MZ508 NA516 NC540 NE562 NF574
NG566 NI558 NL528 NO578 NP524 NR520 NU570 NZ554 OM512 PA591 PE604 PF258 PG598 PH608 PK586 PL616 PM666
PN612 PR630 PS275 PT620 PW585 PY600 QA634 RE638 RO642 RS688 RW646 SA682 SB90 SC690 SD736 SE752 SG702
SH654 SI705 SJ744 SK703 SL694 SM674 SN686 SO706 SR740 SS728 ST678 SV222 SX534 SZ748 TC796 TD148 TF260
TG768 TH764 TJ762 TK772 TL626 TM795 TN788 TO776 TR792 TT780 TV798 TW158 TZ834 UA804 UG800 UM581 US840
UY858 UZ860 VA336 VC670 VE862 VG92 VI850 VN704 VU548 WF876 WS882 XK900 YE887 YT175 ZA710 ZM894 ZW716
"""
COUNTRY_IDS = {item[:2]: 2000 + int(item[2:]) for item in _ISO_NUMBERS.split()}

# Second-level names under which companies register, for every country and for some of them only.
# A short list on purpose: the full public one has thousands of entries and changes every week.
_SHARED_SECOND_LEVEL = set("ac co com edu gob gouv gov mil net org".split())
_SECOND_LEVEL = {
    "au": "asn id", "br": "adv art blog eco emp eng ind inf jus leg med nom tur tv",
    "hu": "info shop sport tm", "il": "k12 muni", "in": "firm gen ind nic res",
    "it": "ag al an ao ap aq ar at av ba bg bi bl bn bo br bs bt bz ca cb ce ch cl cn cr cs ct cz en fc "
          "fe fg fi fm fr ge go gr im is kr lc le li lo lt lu mb mc me mi mn mo ms mt na no nu or pa pc "
          "pd pe pg pi pn po pr pt pu pv pz ra rc re rg ri rm rn ro sa si so sp sr ss sv ta te tn to tp "
          "tr ts tv ud va vb vc ve vi vr vt vv",
    "jp": "ad ed go gr lg ne or", "kr": "go hs ne or pe re sc", "nz": "geek gen govt iwi maori school",
    "pl": "biz info waw", "pt": "nome publ", "ro": "firm info nom store", "rs": "in",
    "th": "go in mi or", "tr": "av bbs bel biz dr gen info k12 name pol tel tv web",
    "tw": "club ebiz game idv", "ua": "in kiev kyiv lviv", "uk": "ltd me nhs plc police sch",
    "za": "law nom school web",
}
# Every customer of these hosts has a name of its own: the shared part belongs to nobody we look for.
_HOSTED = {"azurewebsites.net", "blogspot.com", "firebaseapp.com", "github.io", "herokuapp.com",
           "myshopify.com", "netlify.app", "pages.dev", "vercel.app", "web.app", "webflow.io",
           "wixsite.com", "wordpress.com"}
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


class _Failure(Exception):
    """One request that brought nothing. ``outcome`` is what the reading becomes if it has no ads."""

    outcome = "error"

    def __init__(self, kind: str, detail: str = "", until: float | None = None):
        super().__init__(detail or kind)
        self.kind, self.detail, self.until = kind, detail, until


class _Blocked(_Failure):
    outcome = "blocked"


class _Changed(_Failure):
    outcome = "changed"

    def __init__(self, detail: str):
        super().__init__("changed", detail)


# --- What is asked --------------------------------------------------------------------------

def registered_domain(text: str) -> str:
    """The registered domain behind a site address: ``https://shop.example.co.uk/x`` -> ``example.co.uk``."""
    text = (text or "").strip()
    try:
        host = urllib.parse.urlsplit(text if "://" in text else "//" + text).hostname or ""
        host = host.rstrip(".").encode("idna").decode("ascii").lower()
    except ValueError:                # malformed address, or a name that cannot be a host
        host = ""
    labels = host.split(".")
    if len(labels) < 2 or not all(_LABEL.fullmatch(label) for label in labels) or labels[-1].isdigit():
        raise ValueError("domain must be a site address, for example example.com")
    if labels[0] == "www" and len(labels) > 2:
        labels = labels[1:]
    size, last_two = 2, ".".join(labels[-2:])
    if last_two in _HOSTED or (len(labels[-1]) == 2 and (
            labels[-2] in _SHARED_SECOND_LEVEL or labels[-2] in _SECOND_LEVEL.get(labels[-1], "").split())):
        size = 3
    if len(labels) < size:
        raise ValueError(f"{last_two} is shared by many sites: write the full address")
    return ".".join(labels[-size:])


# Addresses that say nothing about whose site it is: social pages, app stores, shorteners, ad trackers.
_NOT_A_SITE = set("""
facebook.com fb.com fb.me instagram.com messenger.com m.me wa.me whatsapp.com threads.net google.com goo.gl
apple.com youtube.com youtu.be tiktok.com linkedin.com t.me bit.ly linktr.ee lnk.bio adform.net doubleclick.net
adjust.com appsflyer.com onelink.me app.link branch.io amzn.to forms.gle x.com lnkd.in booking.com typeform.com calendly.com
""".split())
_MARKETS = {"amazon", "ebay", "etsy"}        # one site for each country, never the advertiser's own
SITE_SHARE = 0.5              # a site is the company's own when at least half of the ads with a site lead there


def main_site(ads: list[dict]) -> str | None:
    """The company's own site, from where its ads on Meta lead; None when they do not agree on one."""
    seen: dict[str, int] = {}
    for ad in ads:
        try:
            site = registered_domain(ad.get("landing_domain") or "")
        except ValueError:
            continue
        if site not in _NOT_A_SITE and site.split(".")[0] not in _MARKETS:
            seen[site] = seen.get(site, 0) + 1
    if not seen:
        return None
    site = max(seen, key=seen.get)
    alone = list(seen.values()).count(seen[site]) == 1
    return site if alone and seen[site] >= SITE_SHARE * sum(seen.values()) else None


def country_id(country: str) -> int | None:
    """Google's code for a country, or None for ``ALL``.

    ``EU`` is refused. The service takes a list of countries but answers for the first one only: asked
    for the European Union and the United Kingdom it gave the ads of Austria, as if they were the total.
    """
    code = normalise_country(country)
    if code == EU_UK:
        raise ValueError("Google cannot be asked for the European Union as a whole: choose one country, or ALL")
    if code != "ALL" and code not in COUNTRY_IDS:
        raise ValueError(f"{code} is not a country Google lists")
    return COUNTRY_IDS.get(code)


def build_query(domain: str, country: str, page_token: str | None = None, size: int = PAGE_SIZE) -> dict:
    """Body of the list request. The keys are the numbers the service uses for its fields."""
    number = country_id(country)
    wanted: dict = {"12": {"1": domain, "2": True}}
    if number:
        wanted["8"] = [number]
    body = {"2": size, "3": wanted, "7": {"1": 1, "2": 0, "3": number or COUNTRY_IDS[CONTROL_COUNTRY]}}
    if page_token:
        body["4"] = page_token
    return body


# --- What comes back ------------------------------------------------------------------------

def pacific_day(seconds: float) -> date:
    """Calendar day in California, the time zone of every date Google publishes here.

    Counted in UTC or in European time some ads would have been shown on more days than exist.
    Worked out by hand because Windows has no time zone data without an extra package.
    """
    moment = datetime.fromtimestamp(seconds, timezone.utc)

    def sunday(month: int, nth: int, hour: int) -> datetime:
        first = datetime(moment.year, month, 1, hour, tzinfo=timezone.utc)
        return first + timedelta((6 - first.weekday()) % 7 + 7 * (nth - 1))
    summer = sunday(3, 2, 10) <= moment < sunday(11, 1, 9)
    return (moment - timedelta(hours=7 if summer else 8)).date()


class _Page(NamedTuple):
    total: dict | None
    ads: list[dict]
    unreadable: int
    missing: dict[str, int]
    token: str | None


_UNEXPECTED = (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError, OSError)


def parse_page(raw, country: str) -> _Page:
    """One page of the list. Raises when its shape is not the one this module knows."""
    if not isinstance(raw, dict):
        raise _Changed(f"the answer is a {type(raw).__name__}, not an object")
    if not raw:
        return _Page({"min": 0, "max": 0, "exact": True}, [], 0, {}, None)
    total = None
    with contextlib.suppress(*_UNEXPECTED):
        low, high = int(raw.get("4", 0)), int(raw["5"])
        total = {"min": low, "max": high, "exact": low == high}
    rows = raw.get("1", [] if total and not total["max"] else None)
    if not isinstance(rows, list) or (not rows and (total is None or total["max"])):
        raise _Changed(f"no list of ads in the answer, fields found: {sorted(raw)[:8]}")
    ads, unreadable, missing = [], 0, {}
    for row in rows:
        try:
            ads.append(_parse_ad(row, country))
        except _UNEXPECTED:
            unreadable += 1
            continue
        for number, name in USEFUL_FIELDS.items():
            if number not in row:
                missing[name] = missing.get(name, 0) + 1
    if rows and not ads:
        raise _Changed(f"none of the {len(rows)} ads could be read")
    token = raw.get("2")
    return _Page(total, ads, unreadable, missing, token if isinstance(token, str) and token else None)


def _parse_ad(row: dict, country: str) -> dict:
    """An ad without ids or dates is of no use and raises; any other missing field is None."""
    advertiser_id, ad_id = row["1"], row["2"]
    if not (re.fullmatch(r"AR\d{1,30}", advertiser_id) and re.fullmatch(r"CR\d{1,30}", ad_id)):
        raise ValueError("unknown kind of id")
    first, last = (pacific_day(int(row[number]["1"])) for number in ("6", "7"))
    if last < first:
        raise ValueError("dates in the wrong order")
    preview = row.get("3") or {}
    script = (preview.get("1") or {}).get("4") or ""
    picture = re.search(r'src="(https://[^"]+)"', (preview.get("3") or {}).get("2") or "")
    code = normalise_country(country)
    region = "anywhere" if code == "ALL" else code
    return {
        "id": ad_id,
        "advertiser": row.get("12"),
        "advertiser_id": advertiser_id,
        "format": FORMATS.get(row.get("4"), "unknown"),
        "first_shown": first.isoformat(),
        "last_shown": last.isoformat(),
        "days_shown": int(row["13"]) if row.get("13") else None,
        "days_span": (last - first).days + 1,
        "url": f"{BASE}/advertiser/{advertiser_id}/creative/{ad_id}?region={region}",
        "image": picture[1] if picture else None,
        "text": text_in_preview(script) or None,
    }


# --- Copy already inside the address of the preview --------------------------------------------
# Some addresses carry the copy as base64 > gzip > protobuf. Google may drop it at any time, so
# every step gives up quietly: an ad without copy is still a good ad.

def _fields(blob: bytes) -> dict[int, list]:
    """One level of a protobuf message: field number -> values, as int or bytes."""
    position, found = 0, {}

    def number() -> int:
        nonlocal position
        value = shift = 0
        while True:
            byte = blob[position]
            position += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value
            if shift > 63:
                raise ValueError("number too long")
    while position < len(blob):
        key = number()
        kind = key & 7
        if kind == 0:
            value = number()
        elif kind in (1, 2, 5):
            size = number() if kind == 2 else 8 if kind == 1 else 4
            if position + size > len(blob):
                raise ValueError("message cut short")
            value = blob[position:position + size]
            position += size
        else:
            raise ValueError("unknown wire type")
        found.setdefault(key >> 3, []).append(value)
    return found


def _values(blob: bytes, *path: int) -> list:
    current = [blob]
    for number in path:
        following = []
        for item in current:
            if isinstance(item, bytes):
                with contextlib.suppress(ValueError, IndexError):
                    following += _fields(item).get(number, [])
        current = following
    return current


def _strings(blob: bytes, *path: int) -> list[str]:
    texts = (v.decode("utf-8", "replace").strip() for v in _values(blob, *path) if isinstance(v, bytes))
    return [t for t in texts if t and not t.startswith("NonUlc")]      # an internal name of Google's


def _millionths(blob: bytes, *path: int) -> float | None:
    return next((v / 1e6 for v in _values(blob, *path) if isinstance(v, int)), None)


def text_in_preview(url: str) -> dict:
    """Headlines, descriptions, offers and places written in a preview address; {} when there are none."""
    match = re.search(r"[?&]overlay=([^&]+)", url or "")
    if not match:
        return {}
    packed = urllib.parse.unquote(match[1]).lstrip("=")
    try:
        blob = zlib.decompressobj(31).decompress(
            base64.urlsafe_b64decode(packed + "=" * (-len(packed) % 4)), 1_000_000)
    except (ValueError, zlib.error):
        return {}
    found: dict[str, list] = {key: [] for key in ("headlines", "descriptions", "visible_urls", "places",
                                                  "sitelinks", "promotions", "products")}
    slots = {"headline": "headlines", "description": "descriptions", "visurl": "visible_urls"}
    for entry in _values(blob, 9):
        if not isinstance(entry, bytes):
            continue
        slot = slots.get((_strings(entry, 1) or [""])[0])
        if slot:
            found[slot] += _strings(entry, 2, 1)
        for extra in _values(entry, 2, 4):
            if not isinstance(extra, bytes):
                continue
            for path in ((27, 1), (43, 2, 1, 1), (38, 31), (177, 1, 1)):
                found["headlines"] += _strings(extra, *path)
            for path in ((27, 2), (43, 2, 1, 2), (38, 32), (177, 1, 2)):
                found["descriptions"] += _strings(extra, *path)
            for path in ((43, 1, 1), (38, 68), (177, 9, 27)):
                found["places"] += _strings(extra, *path)
            found["sitelinks"] += _strings(extra, 21, 1)
            for offer in _values(extra, 55):
                if isinstance(offer, bytes):
                    found["promotions"].append({
                        "name": next(iter(_strings(offer, 1)), None),
                        "currency": next(iter(_strings(offer, 4, 1)), None),
                        "amount": _millionths(offer, 4, 2), "percent": _millionths(offer, 3)})
        for product in _values(entry, 2, 9, 525000001):
            if isinstance(product, bytes) and _strings(product, 3, 1):
                found["products"].append({
                    "title": _strings(product, 3, 1)[0], "seller": next(iter(_strings(product, 5, 1)), None),
                    "currency": next(iter(_strings(product, 2, 1)), None), "price": _millionths(product, 4, 1)})
    return {key: [v for i, v in enumerate(values) if v not in values[:i]]
            for key, values in found.items() if values}


# --- What it means ---------------------------------------------------------------------------

def status(ads: list[dict], today: date, complete: bool, no_ads: bool = False) -> dict:
    """Whether the company is on air. An ad shown in the last three days counts as running, because
    Google publishes with a delay; for the same reason an ad born in these days may not be listed yet."""
    result = {"state": "none" if no_ads else "unknown", "last_shown": None, "days_since": None,
              "running_ads": 0 if no_ads else None, "at_least": not complete and not no_ads,
              "delay_days": PUBLICATION_DELAY_DAYS,
              "as_of": today.isoformat()}
    if ads:
        days = [max(0, (today - date.fromisoformat(ad["last_shown"])).days) for ad in ads]
        result.update(state="running" if min(days) <= PUBLICATION_DELAY_DAYS else "stopped",
                      last_shown=max(ad["last_shown"] for ad in ads), days_since=min(days),
                      running_ads=sum(d <= PUBLICATION_DELAY_DAYS for d in days))
    return result


def on_air_by_month(ads: list[dict], today: date, complete: bool) -> list[dict]:
    """Ads whose first and last day span each of the last twelve months, oldest month first.

    ``at_least`` marks a count made on part of the ads. An ad can pause between its first and its
    last day, so this counts ads in circulation, not ads seen on every day.
    """
    months = []
    for back in range(MONTHS - 1, -1, -1):
        year, month = divmod(today.year * 12 + today.month - 1 - back, 12)
        start, end = date(year, month + 1, 1), date(year, month + 1, calendar.monthrange(year, month + 1)[1])
        months.append({
            "month": f"{start:%Y-%m}",
            "ads": sum(ad["first_shown"] <= end.isoformat() and ad["last_shown"] >= start.isoformat()
                       for ad in ads),
            "at_least": not complete, "in_progress": back == 0})
    return months


# --- Network ----------------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None                   # a redirect here is the way to the anti-robot page


def _send(url: str, body: bytes, headers: dict) -> tuple[int, dict, str]:
    """One request, under Python's own name and without cookies. Raises OSError when nobody answers."""
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=TIMEOUT) as answer:
            raw = answer.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise OSError("answer too large")
            return answer.status, dict(answer.headers), raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        text = ""
        with contextlib.suppress(OSError, http.client.HTTPException):
            text = error.read(5000).decode("utf-8", "replace")
        return error.code, dict(error.headers or {}), text
    except http.client.HTTPException as error:
        raise OSError(f"{type(error).__name__}: {error}") from None


def _asked_pause(headers: dict, now: float) -> float:
    """Seconds asked for by Retry-After, given as a number or as a date."""
    value = next((str(v).strip() for k, v in headers.items() if k.lower() == "retry-after"), "")
    if value.isdigit():
        return float(value[:9])
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - now)
    except (TypeError, ValueError, IndexError, OverflowError):
        return 0.0


class _Gate:
    """Lets requests out one by one and remembers refusals, for every program sharing the folder."""

    def __init__(self, directory: Path, throttle: Throttle, clock: Callable[[], float]):
        self.directory, self.throttle, self._clock = directory, throttle, clock
        self.block_file = directory / "block.json"

    @contextlib.contextmanager
    def _alone(self):
        """A lock of the operating system: it goes away by itself if the program dies."""
        self.directory.mkdir(parents=True, exist_ok=True)
        with open(self.directory / "gate.lock", "a+b") as handle:
            for attempt in range(200):
                try:
                    _lock(handle)
                    break
                except OSError:
                    if attempt == 199:
                        raise
                    time.sleep(0.02)
            try:
                yield
            finally:
                _unlock(handle)

    def _block(self) -> dict:
        """The refusal on record. An unreadable note counts as a refusal just received."""
        if not self.block_file.exists():
            return {"until": 0.0, "in_a_row": 0, "reason": ""}
        note = _read_json(self.block_file)
        try:
            return {"until": min(float(note["until"]), self._clock() + LONGEST_PAUSE),
                    "in_a_row": int(note["in_a_row"]), "reason": str(note["reason"])}
        except (KeyError, TypeError, ValueError):
            return self._pause(PAUSES[0], 0, "unreadable_state")

    def _pause(self, seconds: float, in_a_row: int, reason: str) -> dict:
        note = {"until": self._clock() + seconds, "in_a_row": in_a_row, "reason": reason}
        _write_json(self.block_file, note)
        return note

    def reserve(self) -> float:
        """Seconds still to wait, or 0 once the request is counted and may leave at once."""
        try:
            with self._alone():
                if self.throttle.state_file.exists() and not isinstance(_read_json(self.throttle.state_file), list):
                    _write_json(self.throttle.state_file, [])       # the count is lost: assume the worst
                    self._pause(PAUSES[0], self._block()["in_a_row"], "unreadable_state")
                block = self._block()
                if block["until"] > self._clock():
                    raise _Blocked("paused", block["reason"], block["until"])
                delay = self.throttle.delay_needed()
                if delay > LONGEST_WAIT:
                    raise _Blocked("own_limit", f"{self.throttle.max_per_hour} requests in the last hour",
                                   self._clock() + delay)
                if not delay:
                    self.throttle.record()
                return delay
        except OSError as error:      # what cannot be counted is not asked
            raise _Failure("state_not_saved", type(error).__name__) from None

    def refused(self, reason: str, asked: float) -> float:
        with self._alone():
            before = self._block()
            again = before["in_a_row"] + (before["until"] <= self._clock())
            seconds = max(PAUSES[min(max(again, 1), len(PAUSES)) - 1], min(asked, LONGEST_PAUSE),
                          before["until"] - self._clock())
            return self._pause(seconds, again, reason)["until"]

    def answered(self) -> None:
        """A good answer closes the series of refusals, unless it left before the last one."""
        with contextlib.suppress(OSError), self._alone():
            if self.block_file.exists() and self._block()["until"] <= self._clock():
                self.block_file.unlink(missing_ok=True)


if os.name == "nt":
    import msvcrt

    def _lock(handle) -> None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(handle) -> None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock(handle) -> None:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(handle) -> None:
        fcntl.flock(handle, fcntl.LOCK_UN)


# --- Reading ----------------------------------------------------------------------------------

class GoogleAdsClient:
    """Cache, throttle and memory of refusals around the list of ads. No request is ever retried.

    Everything is kept in a ``google`` folder of its own, apart from what is stored for Meta. The
    transport, sleeper and clock are injectable so the whole policy can be exercised offline.
    """

    def __init__(self, directory: Path | None = None, cache: DiskCache | None = None,
                 throttle: Throttle | None = None,
                 transport: Callable[[str, bytes, dict], tuple[int, dict, str]] = _send,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 clock: Callable[[], float] = time.time):
        directory = Path(directory) if directory else home_dir() / "google"
        self.cache = cache or DiskCache(directory / "cache", CACHE_SECONDS, clock)
        self._gate = _Gate(directory, throttle or Throttle(
            directory / "throttle.json", MIN_INTERVAL, MAX_PER_HOUR, clock), clock)
        self._transport, self._sleep, self._clock = transport, sleep, clock
        self._one_at_a_time = asyncio.Lock()
        self.requests = 0

    async def read(self, domain: str, country: str, max_pages: int | None = None,
                   refresh: bool = False) -> dict:
        """See ``read_google_ads``."""
        site, code = registered_domain(domain), normalise_country(country)
        country_id(code)
        if max_pages is not None and max_pages < 1:
            raise ValueError("max_pages must be at least 1")
        async with self._one_at_a_time:
            return await self._read(site, code, max_pages, refresh)

    async def _read(self, site: str, code: str, max_pages: int | None, refresh: bool) -> dict:
        key, before, problem = f"list|{site}|{code}", self.requests, None
        saved, old = self.cache.get(key), self.cache.last(key, KEPT_SECONDS)
        try:
            pages = [parse_page(raw, code) for raw in old["pages"]] if old else []
        except (_Changed, KeyError, TypeError):      # written by a version that read other fields
            saved, old, pages = None, None, []
        entry = saved if saved and not refresh else {"read_at": self._clock(), "pages": []}
        kept, pages = pages, pages if entry is saved else []
        while not pages or (pages[-1].token and len(pages) < (max_pages or self._pages_worth(pages[0]))):
            try:
                raw = await self._ask(build_query(site, code, pages[-1].token if pages else None))
                page = parse_page(raw, code)
                if pages and not page.ads:
                    raise _Changed(f"page {len(pages) + 1} of the list came back empty")
                if not page.ads:
                    problem = await self._doubt_about_zero()
            except _Failure as failure:
                problem = failure
                break
            pages.append(page)
            entry = {**entry, "pages": [*entry["pages"], raw]}
            if not problem:
                with contextlib.suppress(OSError):
                    self.cache.put(key, entry)
        stale = not pages and bool(kept)
        if stale:                     # a new reading that failed: what was read earlier is still good, with its date
            entry, pages = old, kept
        return self._result(site, code, pages, entry["read_at"], problem, self.requests - before, stale)

    @staticmethod
    def _pages_worth(first: _Page) -> int:
        """A second page is asked for only when it completes the list."""
        return 2 if first.total and first.total["max"] <= 2 * PAGE_SIZE else 1

    async def _doubt_about_zero(self) -> _Failure | None:
        """No ads and a filter that stopped working look the same: try a domain that always has some."""
        if self.cache.get("control"):
            return None
        try:
            answer = parse_page(await self._ask(build_query(CONTROL_DOMAIN, CONTROL_COUNTRY, size=1)),
                                CONTROL_COUNTRY)
        except _Changed:
            raise
        except _Failure as failure:
            return failure
        if not answer.ads:
            raise _Changed("the control domain came back empty too")
        with contextlib.suppress(OSError):
            self.cache.put("control", {"ok": True})
        return None

    async def _ask(self, body: dict) -> dict:
        while delay := await asyncio.to_thread(self._gate.reserve):
            await self._sleep(delay)
        self.requests += 1
        form = urllib.parse.urlencode({"f.req": json.dumps(body, separators=(",", ":"))}).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded", "X-Same-Domain": "1",
                   "Origin": BASE, "Referer": BASE + "/"}
        try:
            code, answer_headers, text = await asyncio.to_thread(self._transport, SEARCH_URL, form, headers)
        except OSError as error:
            raise _Failure("network", f"{type(error).__name__}: {error}"[:200]) from None
        try:
            answer = json.loads(text)
        except ValueError:
            answer = None
        robot_page = answer is None and re.search(r"/sorry/|unusual traffic|captcha", text[:20_000], re.I)
        if code in (403, 429, 503) or 300 <= code < 400 or robot_page:
            reason = f"HTTP {code}" + (", anti-robot page" if robot_page else "")
            until = self._clock() + PAUSES[0]
            with contextlib.suppress(OSError):
                until = await asyncio.to_thread(
                    self._gate.refused, reason, _asked_pause(answer_headers, self._clock()))
            raise _Blocked("refused", reason, until)
        if code >= 500:
            raise _Failure("server", f"HTTP {code}")
        await asyncio.to_thread(self._gate.answered)
        if code != 200:
            raise _Changed(f"HTTP {code}: the request was not understood")
        if answer is None:
            raise _Changed("the answer is not JSON")
        return answer

    def _result(self, site: str, code: str, pages: list[_Page], read_at: float,
                problem: _Failure | None, requests: int, stale: bool = False) -> dict:
        ads = list({ad["id"]: ad for page in pages for ad in page.ads}.values())
        total = pages[0].total if pages else None
        unreadable = sum(page.unreadable for page in pages)
        empty = bool(pages) and not ads
        doubt = None if stale else problem        # what stopped a new reading says nothing about the earlier one
        if empty and doubt:
            total = {**total, "exact": False}
        complete = bool(pages) and not doubt and not pages[-1].token and not unreadable \
            and total is not None and total["min"] <= len(ads) <= total["max"]
        missing: dict[str, int] = {}
        for page in pages:
            for name, count in page.missing.items():
                missing[name] = missing.get(name, 0) + count
        # The day the list was read, not the day it is shown: a copy from the cache says no more than that.
        today = pacific_day(read_at)
        return {
            "source": "google",
            "outcome": "ok" if ads else "empty" if empty else problem.outcome,
            "problem": {"kind": problem.kind, "detail": problem.detail,
                        "retry_at": _iso(problem.until) if problem.until else None} if problem else None,
            "domain": site,
            "country": code,
            "total": total,
            "dates_cover": "all countries",
            "list": {"read": len(ads), "complete": complete, "more": bool(pages and pages[-1].token), "pages": len(pages), "unreadable": unreadable,
                     "missing_fields": missing},
            "status": status(ads, today, complete, no_ads=empty and not doubt),
            "on_air_by_month": on_air_by_month(ads, today, complete) if pages else [],
            "ads": ads,
            "read_at": _iso(read_at) if pages else None,
            "from_cache": bool(pages) and not requests,
            "stale": stale,
            "requests": requests,
        }


def _iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


async def read_google_ads(domain: str, country: str, max_pages: int | None = None, refresh: bool = False,
                          client: GoogleAdsClient | None = None) -> dict:
    """The ads a site publishes on Google in one country, or in ``ALL`` of them.

    Raises ValueError only for a domain or country that cannot be asked for. Anything else is told by
    ``outcome``: "ok", "empty", "blocked", "error" or "changed". With "ok" a ``problem`` that is not None
    says why the list stops early or was not refreshed; with "empty" it says the zero was not checked.
    ``stale`` marks a list read earlier, up to a month before, shown because a new one could not be read:
    everything in it is as of ``read_at``.

    One request is enough for up to 100 ads and is not repeated for 24 hours. The second page is read by
    itself only when it completes the list; ``max_pages`` asks for more.
    """
    return await (client or GoogleAdsClient()).read(domain, country, max_pages, refresh)
