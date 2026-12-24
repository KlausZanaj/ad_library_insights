"""MCP App UI resource builder and media staging helpers (SEP-1865)."""
from __future__ import annotations

import base64
import json
import re
import shutil
from pathlib import Path

from .lab.pubblico import everyone

APP_URI = "ui://ad-library-insights/studio.html"
INLINE_META = {"ui": {"resourceUri": APP_URI, "visibility": ["model", "app"]}}
PANE_META = {
    "ui": {"resourceUri": APP_URI, "visibility": ["model", "app"]},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Ad Library Studio"},
            {"type": "global", "title": "Ad Library Studio"},
        ]
    },
}
APP_ONLY_META = {"ui": {"visibility": ["app"]}}
MODEL_AND_APP_META = {"ui": {"visibility": ["model", "app"]}}

STATIC_DIR = Path(__file__).parent / "web" / "static"
MAX_MEDIA_BYTES = 1_500_000
_SAFE_NAME = re.compile(r"^[\w.-]+$")
_SCRIPT_CLOSE = re.compile(r"</(script)", re.IGNORECASE)
_STYLE_CLOSE = re.compile(r"</(style)", re.IGNORECASE)
_CSS_COMMENTS = re.compile(r"/\*.*?\*/", re.S)
_CSS_SPACES = re.compile(r" ?([{};]) ?|([:,]) ")
_WEB_ONLY = re.compile(r"^/\* web only.*?^/\* end web only \*/\n", re.S | re.M)       # the connection screen
_JS_COMMENTS = re.compile(r"^(?:/\*.*?\*/|//[^\n]*)\n", re.S | re.M)      # only comments that fill whole lines
_JS_ENDINGS = re.compile(r"([;{,])\s{2,}// [^'\"`]*$")            # a remark after the code, two spaces or more away
# Both languages under each key once, and a text used twice written once; the page rebuilds one table per language.
_STRINGS_JS = ("(a=>{const r={it:{},en:{}};for(const k in a){[r.it[k],r.en[k]]=(a[a[k]]||a[k]).split('^')}return r})")


def _compact_css(raw: str) -> str:
    stripped = _CSS_COMMENTS.sub("", raw)
    lines = (line.strip() for line in stripped.splitlines() if line.strip())
    # spaces that separate nothing; lines with quoted text are left as they are
    joined = "\n".join(line if '"' in line or "'" in line else _CSS_SPACES.sub(r"\1\2", line) for line in lines)
    return re.sub(r";?\n}", "}", re.sub(r"([{},;])\n(?!})", r"\1", joined))


# Texts of the connection screen and of the drawn menus, which the embedded page never shows.
CONNECTION_TEXTS = re.compile(r"now\.|way\.|link\.(?!meta$|guide$|ads)|tut\.6\.|tut\.link$|scene\.|tp\.drop|ask\.need\.link$|lv\.see\.|wall\.(?:active|ran)$|country\.(?!eu$|reach$|rest$)")


def _paired_strings(strings: dict) -> dict:
    """``{key: "it^en"}``: the same texts without writing every key twice."""
    paired = {key: f"{text}^{strings['en'][key]}" for key, text in strings["it"].items()
              if not CONNECTION_TEXTS.match(key)}
    if any(value.count("^") != 1 for value in paired.values()):
        raise ValueError("a text contains ^, which separates the two languages")
    first: dict[str, str] = {}
    for key, value in paired.items():
        if len(first.setdefault(value, key)) < len(value.encode()) and first[value] != key:
            paired[key] = first[value]                         # the name of the key that already holds this text
    return paired


def _compact_js(raw: str) -> str:
    """Trim comments, blank lines and the spaces that separate nothing, leaving the code as it is."""
    lines = (_JS_ENDINGS.sub(r"\1", line).strip() for line in raw.splitlines() if line.strip())
    code = _tighten(_JS_COMMENTS.sub("", "\n".join(lines)))
    code = code.replace('<button type="button"', "<button")        # the type matters only inside a form, and no form has buttons
    short = _PLAIN_TEXT.sub(r"E(\1)", code)               # the commonest call of the page, some 600 times over
    if short == code:
        return code
    short = re.sub(r"(?<![\w$.])esc(?=\(|=\()", "Q", short)          # the next commonest: no other name here is Q
    strict, helper = "'use strict';", "const E=(k)=>Q(t(k));"
    return strict + helper + short[len(strict):] if short.startswith(strict) else helper + short


_PLAIN_TEXT = re.compile(r"\besc\(t\(('[^'\\]*'|`[^`\\]*`|[^()`,\\]+)\)\)")
_WORD = re.compile(r"[\w$]")
_REGEX_AFTER = re.compile(r"(?:^|[(,=:\[!&|?{};+\n>]|\breturn)\s*$")


def _tighten(code: str) -> str:
    """Drop the spaces outside strings, templates and regular expressions that no word needs."""
    out: list[str] = []
    depth: list[int] = []                                      # open braces inside each ${ } of a template
    at, end = 0, len(code)

    def quoted(start: int, mark: str) -> int:
        """Where a string or the text part of a template ends."""
        spot, group = start, False
        while spot < end:
            char = code[spot]
            if char == "\\":
                spot += 2
                continue
            if mark == "/" and char in "[]":
                group = char == "["
            elif char == mark and not group:
                return spot + 1
            elif mark == "`" and code.startswith("${", spot):
                depth.append(0)
                return spot + 2
            spot += 1
        return end

    while at < end:
        char = code[at]
        stop = 0
        if char in "'\"`":
            stop = quoted(at + 1, char)
        elif char == "/" and _REGEX_AFTER.search("".join(out[-12:])):
            stop = quoted(at + 1, "/")
        elif char == "}" and depth and depth[-1] == 0:
            depth.pop()
            stop = quoted(at + 1, "`")
        if stop:
            out.append(code[at:stop])
            at = stop
            continue
        if depth and char in "{}":
            depth[-1] += 1 if char == "{" else -1
        if char == " ":
            before, after = (out[-1][-1] if out else "\n"), code[at + 1:at + 2]
            if (_WORD.match(before) and _WORD.match(after)) or (before in "+-/" and after in "+-/"):
                out.append(char)
        elif char != "\n" or not out or out[-1][-1] not in "{;,([":
            out.append(char)
        at += 1
    return "".join(out)


def build_studio_html(static_dir: Path | None = None) -> str:
    """Assemble the self-contained MCP App HTML document from web static assets."""
    root = Path(static_dir) if static_dir else STATIC_DIR
    css = _STYLE_CLOSE.sub(r"<\\/\1", _compact_css(_WEB_ONLY.sub("", (root / "app.css").read_text(encoding="utf-8"))))
    strings_raw = json.loads((root / "strings.json").read_text(encoding="utf-8"))
    strings_json = json.dumps(_paired_strings(strings_raw), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    sdk_js = _SCRIPT_CLOSE.sub(r"<\\/\1", (root / "mcp_ext_apps.min.js").read_text(encoding="utf-8"))
    app_js = _SCRIPT_CLOSE.sub(r"<\\/\1", _compact_js(_WEB_ONLY.sub("", (root / "app.js").read_text(encoding="utf-8"))))

    return (
        '<!doctype html>\n'
        '<html lang="it" data-theme="light">\n'
        '<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>Ad Library Insights — Studio</title>\n'
        f'<style>{css}</style>\n'
        '</head>\n'
        '<body class="mcp-host">\n'
        '<header class="topbar">\n'
        '  <div class="topbar-in">\n'
        '    <button type="button" class="brand" data-action="home"><span class="brand-mark" aria-hidden="true">'
        '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2">'
        '<path d="M3 14V9.5M7 14V5.5M11 14V8M15 14V3.5" stroke-linecap="round"/></svg>'
        '</span><span class="brand-text">Ad Library Studio <em class="brand-by">by Klaus</em></span></button>\n'
        '    <nav class="modes" id="modes" aria-label="Mode"></nav>\n'
        '    <span id="conn-pill"></span>\n'
        '    <span id="theme"></span>\n'
        '    <button class="btn quiet small top-tut" id="tut-btn" data-action="tutorial"></button>\n'
        '    <div class="switch" id="lang" role="group"></div>\n'
        '  </div>\n'
        '</header>\n'
        '<div id="wall" aria-hidden="true"></div>\n'
        '<figure id="peek" aria-hidden="true"></figure>\n'
        '<section class="search" id="search"></section>\n'
        '<main class="page" id="results"></main>\n'
        '<div id="overlay"></div>\n'
        f'<script>window.__MCP_APP_MODE__=true;window.__STRINGS__={_STRINGS_JS}({strings_json});</script>\n'
        f'<script>{sdk_js}</script>\n'
        f'<script>{app_js}</script>\n'
        '</body>\n'
        '</html>'
    )


def media_data_uri(media_dir: Path, filename: str) -> str | None:
    """Safely read an image inside ``media_dir`` and return a base64 ``data:`` URI."""
    name = str(filename or "").strip()
    if not name or "/" in name or "\\" in name or not _SAFE_NAME.match(name):
        return None
    base = Path(media_dir).resolve()
    target = (base / name).resolve()
    if target.parent != base or not target.is_file():
        return None
    try:
        raw = target.read_bytes()
    except OSError:
        return None
    if not raw or len(raw) > MAX_MEDIA_BYTES:
        return None
    ext = target.suffix.lower()
    mime = "image/png" if ext == ".png" else "image/webp" if ext == ".webp" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def stage_video_sheets(res: dict, ad_id: str, media_dir: Path) -> dict:
    """Copy hook/body contact sheets into ``media_dir`` and return a path-free summary."""
    if not res.get("ok"):
        return {
            "ok": False,
            "ad_id": ad_id,
            "outcome": res.get("outcome") or "unavailable",
            "note": res.get("note") or "Video unavailable.",
        }

    base = Path(media_dir)
    base.mkdir(parents=True, exist_ok=True)
    staged: dict[str, str | None] = {"hook": None, "body": None}
    for sheet in res.get("contact_sheets") or []:
        kind = sheet.get("kind")
        src = Path(sheet.get("path") or "")
        if kind in staged and src.is_file():
            dst_name = f"vid_{ad_id}_{kind}.jpg"
            dst = base / dst_name
            if src.resolve() != dst.resolve():
                shutil.copyfile(src, dst)
            staged[kind] = dst_name

    return {
        "ok": True,
        "ad_id": res.get("ad_id") or ad_id,
        "duration": res.get("duration"),
        "width": res.get("width"),
        "height": res.get("height"),
        "aspect_ratio": res.get("aspect_ratio"),
        "hook_sheet_name": staged["hook"],
        "body_sheet_name": staged["body"],
        "from_cache": bool(res.get("from_cache")),
    }


def _media_ref(path: str | None, url_prefix: str) -> str | None:
    if not path:
        return None
    name = Path(path).name
    return f"{url_prefix}{name}" if url_prefix else name


def compact_result(result: dict, params: dict | None = None, url_prefix: str = "") -> dict:
    """Path-free studio representation of a research result for MCP App or web UI."""
    shown = {k: v for k, v in result.items() if k not in ("ads", "page")}
    shown["ads"] = []
    shown["people"] = everyone(result.get("ads") or [])
    for ad in result.get("ads", []):
        row = {
            k: v
            for k, v in ad.items()
            if k not in ("image_url", "logo_url", "video_url", "thumbnail_path", "logo_path", "card_details")
        }
        row["thumbnail"] = _media_ref(ad.get("thumbnail_path"), url_prefix)
        row["logo"] = _media_ref(ad.get("logo_path"), url_prefix)
        row["frames"] = [_media_ref(path, url_prefix) for path in ad.get("frames") or []]
        shown["ads"].append(row)
    if result.get("page"):
        page = {k: v for k, v in result["page"].items() if k not in ("logo_url", "logo_path")}
        page["logo"] = _media_ref(result["page"].get("logo_path"), url_prefix)
        shown["page"] = page
    if params is not None:
        shown["request"] = params
    return shown

