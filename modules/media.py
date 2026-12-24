"""Radio (radio-browser.info), YouTube Music links, admin song/book/game library, Project Gutenberg reading, site AI assistant."""
import os, re, time, uuid, socket, ipaddress, html as htmllib
from collections import OrderedDict
from urllib.parse import urlparse, urljoin
import requests
from flask import Blueprint, render_template, request, jsonify, Response, session
from db import db
from modules.utils import login_required, admin_required, current_user, get_client_ip

media_bp = Blueprint("media", __name__)
UA = {"User-Agent": "BChat1493/1.0 (+https://bchat1493.onrender.com)"}
_body = lambda: request.get_json(force=True, silent=True) or {}
_cache = {}


def _flag(name): return db.feature_enabled(name)
def _off(): return jsonify({"error": "This feature is currently disabled."}), 403


def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl: return hit[1]
    val = fn(); _cache[key] = (time.time(), val)
    if len(_cache) > 300: _cache.pop(next(iter(_cache)))
    return val


# ---------------- pages ----------------
@media_bp.route("/music")
def music_page(): return render_template("music.html", user=current_user())


@media_bp.route("/reading")
def reading_page(): return render_template("reading.html", user=current_user())


# ---------------- radio (radio-browser.info; includes Icecast/Shoutcast streams) ----------------
RB_HOSTS = ["https://de1.api.radio-browser.info", "https://nl1.api.radio-browser.info", "https://at1.api.radio-browser.info"]


def _rb(path, params=None):
    last = None
    for h in RB_HOSTS:
        try:
            r = requests.get(h + path, params=params, headers=UA, timeout=8); r.raise_for_status(); return r.json()
        except (requests.RequestException, ValueError) as e: last = e
    raise RuntimeError(f"radio-browser unreachable: {last}")


@media_bp.route("/api/radio/search")
def radio_search():
    if not _flag("music"): return _off()
    from modules.passes import require
    g = require("radio")
    if g: return g
    a = request.args; limit = max(1, min(int(a.get("limit", 30) or 30), 50))
    params = {"limit": limit, "hidebroken": "true", "order": "clickcount", "reverse": "true", "is_https": "true"}
    for k, p in (("name", "name"), ("tag", "tag"), ("country", "countrycode")):
        if a.get(k): params[p] = a[k][:60]
    try: rows = _cached(("rs", tuple(sorted(params.items()))), 60, lambda: _rb("/json/stations/search", params))
    except RuntimeError as e: return jsonify({"error": str(e), "stations": []}), 502
    return jsonify({"stations": [{"id": r.get("stationuuid"), "name": (r.get("name") or "").strip(), "url": r.get("url_resolved") or r.get("url"), "favicon": r.get("favicon"),
        "tags": r.get("tags"), "country": r.get("country"), "codec": r.get("codec"), "bitrate": r.get("bitrate")} for r in rows if (r.get("url_resolved") or "").startswith("https")]})


@media_bp.route("/api/radio/tags")
def radio_tags():
    if not _flag("music"): return _off()
    try: rows = _cached("rt", 3600, lambda: _rb("/json/tags", {"order": "stationcount", "reverse": "true", "limit": 60, "hidebroken": "true"}))
    except RuntimeError: rows = []
    return jsonify({"tags": [r["name"] for r in rows if r.get("name") and len(r["name"]) < 24]})


@media_bp.route("/api/radio/click/<sid>", methods=["POST"])
def radio_click(sid):
    if re.fullmatch(r"[0-9a-fA-F-]{36}", sid):  # polite: counts a listen on radio-browser
        try: requests.get(RB_HOSTS[0] + "/json/url/" + sid, headers=UA, timeout=4)
        except requests.RequestException: pass
    return jsonify({"success": True})


# ---------------- YouTube (links always; search only if YOUTUBE_API_KEY is set) ----------------
@media_bp.route("/api/youtube/config")
def yt_config(): return jsonify({"search_available": bool(os.environ.get("YOUTUBE_API_KEY"))})


@media_bp.route("/api/youtube/search")
def yt_search():
    key = os.environ.get("YOUTUBE_API_KEY"); q = (request.args.get("q") or "").strip()[:100]
    if not _flag("music"): return _off()
    if not key: return jsonify({"error": "YouTube search isn't configured (set YOUTUBE_API_KEY). Pasting links still works.", "results": []}), 501
    if not q: return jsonify({"results": []})
    def go():
        r = requests.get("https://www.googleapis.com/youtube/v3/search", timeout=8, params={"part": "snippet", "type": "video", "videoCategoryId": "10", "maxResults": 15, "q": q, "key": key, "safeSearch": "strict", "videoEmbeddable": "true"})
        r.raise_for_status(); return r.json().get("items", [])
    try: items = _cached(("yt", q.lower()), 300, go)
    except requests.RequestException: return jsonify({"error": "YouTube search failed.", "results": []}), 502
    return jsonify({"results": [{"videoId": i["id"]["videoId"], "title": htmllib.unescape(i["snippet"]["title"]), "channel": i["snippet"]["channelTitle"], "thumb": i["snippet"]["thumbnails"].get("medium", {}).get("url")} for i in items if i.get("id", {}).get("videoId")]})


# ---------------- admin-curated library (songs / books / game files / AI knowledge) ----------------
def _tags(v): return [t.strip().lower()[:24] for t in (v if isinstance(v, list) else str(v or "").split(",")) if t.strip()][:8]
def _https(u): return isinstance(u, str) and u.startswith("https://") and len(u) < 600


@media_bp.route("/api/library/songs")
def lib_songs():
    tag = (request.args.get("tag") or "").lower()
    return jsonify({"songs": [s for s in db.data["songs"].values() if not tag or tag in s["tags"]]})


@media_bp.route("/api/library/books")
def lib_books():
    tag = (request.args.get("tag") or "").lower()
    return jsonify({"books": [{k: v for k, v in b.items() if k != "text"} for b in db.data["books"].values() if not tag or tag in b["tags"]]})


@media_bp.route("/api/custom-games")
def custom_games(): return jsonify({"games": [{"id": i, "name": g["name"], "description": g["description"], "premium": g.get("premium", False), "by": g.get("owner")} for i, g in db.data["custom_games"].items() if g.get("status", "approved") == "approved"]})


@media_bp.route("/games/custom/<gid>")
@login_required
def play_custom(gid):
    g = db.data["custom_games"].get(gid)
    if not g: return "Game not found.", 404
    if g.get("status", "approved") != "approved":
        u0 = current_user()
        if not (u0 and (u0.get("role") == "admin" or u0["username"] == g.get("owner"))): return "Game not found.", 404
    if g.get("premium"):
        from modules.economy import has_active_game_pass, is_item_active
        u = current_user()
        if not (has_active_game_pass(u) or is_item_active(u, f"game_unlock_{gid}")): return "This game needs a Game Pass from the Marketplace.", 403
    db.data["game_stats"].setdefault("custom_" + gid, {"plays": 0})["plays"] += 1; db.save()
    # sandbox CSP => opaque origin: the game cannot read our cookies/session or call our APIs as the user.
    return Response(g["html"], mimetype="text/html", headers={"Content-Security-Policy": "sandbox allow-scripts allow-pointer-lock; default-src 'self' https: data: blob: 'unsafe-inline' 'unsafe-eval'"})


@media_bp.route("/api/admin/library")
@admin_required
def admin_library():
    return jsonify({"songs": list(db.data["songs"].values()), "books": [{k: v for k, v in b.items() if k != "text"} | {"has_text": bool(b.get("text"))} for b in db.data["books"].values()],
                    "games": [{"id": i, "name": g["name"], "description": g["description"], "premium": g.get("premium", False), "bytes": len(g["html"])} for i, g in db.data["custom_games"].items()],
                    "ai_provider": __import__("modules.assistant", fromlist=["ai_provider"]).ai_provider()})


@media_bp.route("/api/admin/songs", methods=["POST"])
@admin_required
def add_song():
    d = _body(); kind = d.get("kind"); url = (d.get("url") or "").strip(); title = (d.get("title") or "").strip()[:120]
    if not title or kind not in ("youtube", "stream", "audio"): return jsonify({"error": "Title and a valid type are required."}), 400
    if kind == "youtube":
        yid = parse_youtube(url)
        if not yid: return jsonify({"error": "That doesn't look like a YouTube / YouTube Music link."}), 400
        entry = {"kind": "youtube", "videoId": yid.get("videoId"), "listId": yid.get("listId"), "url": url}
    else:
        if not _https(url): return jsonify({"error": "Stream/audio URLs must start with https:// (http streams are blocked by browsers)."}), 400
        entry = {"kind": kind, "url": url}
    sid = uuid.uuid4().hex[:10]; db.data["songs"][sid] = {"id": sid, "title": title, "artist": (d.get("artist") or "").strip()[:80], "tags": _tags(d.get("tags")), **entry}
    db.save(); return jsonify({"success": True, "id": sid}), 201


@media_bp.route("/api/admin/songs/<sid>", methods=["DELETE"])
@admin_required
def del_song(sid): db.data["songs"].pop(sid, None); db.save(); return jsonify({"success": True})


@media_bp.route("/api/admin/books", methods=["POST"])
@admin_required
def add_book():
    d = _body(); kind = d.get("kind"); title = (d.get("title") or "").strip()[:160]
    if not title or kind not in ("gutenberg", "url", "text"): return jsonify({"error": "Title and a valid source type are required."}), 400
    e = {"kind": kind}
    if kind == "gutenberg":
        try: e["gutenberg_id"] = int(d.get("gutenberg_id"))
        except (TypeError, ValueError): return jsonify({"error": "Enter a numeric Project Gutenberg book id."}), 400
    elif kind == "url":
        if not _https(d.get("url")): return jsonify({"error": "The text file URL must start with https://"}), 400
        e["url"] = d["url"].strip()
    else:
        t = (d.get("text") or "").strip()
        if not t or len(t) > 300_000: return jsonify({"error": "Pasted text must be 1–300,000 characters."}), 400
        e["text"] = t
    bid = uuid.uuid4().hex[:10]; db.data["books"][bid] = {"id": bid, "title": title, "author": (d.get("author") or "").strip()[:80], "tags": _tags(d.get("tags")), **e}
    db.save(); return jsonify({"success": True, "id": bid}), 201


@media_bp.route("/api/admin/books/<bid>", methods=["DELETE"])
@admin_required
def del_book(bid): db.data["books"].pop(bid, None); _books_cache.pop(("c", bid), None); db.save(); return jsonify({"success": True})


@media_bp.route("/api/admin/custom-games", methods=["POST"])
@admin_required
def add_game():
    d = _body(); name = (d.get("name") or "").strip()[:80]; code = d.get("html") or ""
    if not name or "<" not in code: return jsonify({"error": "A name and a single-file HTML game are required."}), 400
    if len(code.encode()) > 1_000_000: return jsonify({"error": "Game file is over 1 MB — inline/compress assets or host big files elsewhere."}), 400
    if sum(len(g["html"]) for g in db.data["custom_games"].values()) + len(code) > 4_000_000: return jsonify({"error": "Custom game storage is full (4 MB total). Delete one first."}), 400
    gid = uuid.uuid4().hex[:10]; db.data["custom_games"][gid] = {"name": name, "description": (d.get("description") or "").strip()[:200], "premium": bool(d.get("premium")), "html": code}
    db.save(); return jsonify({"success": True, "id": gid}), 201


@media_bp.route("/api/admin/custom-games/<gid>", methods=["DELETE"])
@admin_required
def del_game(gid): db.data["custom_games"].pop(gid, None); db.save(); return jsonify({"success": True})



def parse_youtube(url):
    """Accepts youtube.com / music.youtube.com / youtu.be / embed / shorts links, and playlist-only links."""
    try: u = urlparse((url or "").strip())
    except ValueError: return None
    host = (u.hostname or "").lower().removeprefix("www.")
    if host not in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com", "youtu.be"): return None
    from urllib.parse import parse_qs
    q = parse_qs(u.query); vid = None
    if host == "youtu.be": vid = u.path.strip("/").split("/")[0]
    elif q.get("v"): vid = q["v"][0]
    else:
        m = re.match(r"^/(embed|shorts|live)/([\w-]{11})", u.path)
        if m: vid = m.group(2)
    lid = q.get("list", [None])[0]
    if vid and re.fullmatch(r"[\w-]{11}", vid): return {"videoId": vid, "listId": lid}
    if lid and re.fullmatch(r"[\w-]{10,60}", lid): return {"videoId": None, "listId": lid}
    return None


# ---------------- reading: Project Gutenberg (Gutendex) + library books ----------------
_books_cache = OrderedDict()


def _public_host(host):
    try: infos = socket.getaddrinfo(host, None)
    except socket.gaierror: return False
    for i in infos:
        ip = ipaddress.ip_address(i[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified: return False
    return True


def _fetch_text(url, limit=6_000_000):
    """SSRF-safe fetch: https only, public IPs only, redirects re-validated, size-capped."""
    for _ in range(4):
        u = urlparse(url)
        if u.scheme != "https" or not u.hostname or not _public_host(u.hostname): raise ValueError("That address isn't allowed.")
        r = requests.get(url, headers=UA, timeout=20, stream=True, allow_redirects=False)
        if r.is_redirect or r.status_code in (301, 302, 303, 307, 308): url = urljoin(url, r.headers.get("Location", "")); continue
        r.raise_for_status(); buf = bytearray()
        for chunk in r.iter_content(65536):
            buf += chunk
            if len(buf) > limit: raise ValueError("That file is too large.")
        txt = buf.decode("utf-8", errors="replace")
        if "html" in r.headers.get("content-type", "") or txt.lstrip().lower().startswith(("<!doctype", "<html")):
            txt = re.sub(r"(?is)<(script|style).*?</\1>", "", txt); txt = re.sub(r"(?i)<br\s*/?>|</p>", "\n\n", txt); txt = htmllib.unescape(re.sub(r"<[^>]+>", "", txt))
        return txt
    raise ValueError("Too many redirects.")


def paginate(text, size=3200):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    m = re.search(r"\*\*\* ?START OF (THE|THIS) PROJECT GUTENBERG.*?\*\*\*\s*\n", text); text = text[m.end():] if m else text
    e = re.search(r"\*\*\* ?END OF (THE|THIS) PROJECT GUTENBERG", text); text = text[:e.start()] if e else text
    pages, cur = [], ""
    for p in re.split(r"\n\s*\n", text.strip()):
        p = re.sub(r"[ \t]*\n[ \t]*", " ", p).strip()
        if not p: continue
        while len(p) > size:
            cut = p.rfind(" ", 0, size) or size
            if cur: pages.append(cur); cur = ""
            pages.append(p[:cut]); p = p[cut:].lstrip()
        if cur and len(cur) + len(p) + 2 > size: pages.append(cur); cur = p
        else: cur = f"{cur}\n\n{p}" if cur else p
    if cur: pages.append(cur)
    return pages or ["(This book appears to be empty.)"]


def _remember(key, title, pages):
    _books_cache[key] = {"title": title, "pages": pages}
    while len(_books_cache) > 8: _books_cache.popitem(last=False)


def _load_book(source, ident):
    key = (source[0], str(ident))
    if key in _books_cache: return _books_cache[key]
    if source == "gutenberg":
        meta = requests.get(f"https://gutendex.com/books/{int(ident)}", headers=UA, timeout=15); meta.raise_for_status(); meta = meta.json()
        fm = meta.get("formats", {}); url = next((v for k, v in fm.items() if k.startswith("text/plain")), None) or f"https://www.gutenberg.org/cache/epub/{int(ident)}/pg{int(ident)}.txt"
        title = meta.get("title", f"Book {ident}")
        _remember(key, title, paginate(_fetch_text(url)))
    else:
        b = db.data["books"].get(str(ident))
        if not b: raise KeyError("Book not found.")
        if b["kind"] == "text": text = b["text"]
        elif b["kind"] == "url": text = _fetch_text(b["url"])
        else: return _load_book("gutenberg", b["gutenberg_id"])
        _remember(key, b["title"], paginate(text))
    return _books_cache[key]


@media_bp.route("/api/books/search")
def books_search():
    if not _flag("reading"): return _off()
    from modules.passes import require
    g = require("books_read")
    if g: return g
    a = request.args; params = {"languages": (a.get("lang") or "en")[:5], "page": max(1, int(a.get("page", 1) or 1))}
    if a.get("q"): params["search"] = a["q"][:80]
    if a.get("topic"): params["topic"] = a["topic"][:40]
    try: d = _cached(("bs", tuple(sorted(params.items()))), 300, lambda: requests.get("https://gutendex.com/books/", params=params, headers=UA, timeout=15).json())
    except (requests.RequestException, ValueError): return jsonify({"error": "The book catalogue is unavailable right now.", "books": []}), 502
    return jsonify({"has_next": bool(d.get("next")), "books": [{"id": b["id"], "title": b["title"], "authors": [x["name"] for x in b.get("authors", [])], "cover": b.get("formats", {}).get("image/jpeg"), "downloads": b.get("download_count")} for b in d.get("results", [])]})


@media_bp.route("/api/books/<source>/<ident>/page")
def book_page(source, ident):
    if not _flag("reading"): return _off()
    if source not in ("gutenberg", "catalog"): return jsonify({"error": "Unknown source."}), 404
    if source == "gutenberg" and not ident.isdigit(): return jsonify({"error": "Bad book id."}), 400
    if source == "gutenberg":
        from modules.passes import require
        g = require("books_read")
        if g: return g
    try: book = _load_book(source, ident)
    except KeyError as e: return jsonify({"error": str(e)}), 404
    except (ValueError, requests.RequestException) as e: return jsonify({"error": f"Couldn't load that book: {e}"}), 502
    p = max(1, min(int(request.args.get("p", 1) or 1), len(book["pages"])))
    return jsonify({"title": book["title"], "page": p, "pages": len(book["pages"]), "text": book["pages"][p - 1]})


# ---------------- games: premium / on-off access check ----------------
@media_bp.route("/api/games/access/<gid>")
def game_access(gid):
    from modules.socket_events import PREMIUM_GAME_IDS
    flag = {"racing": "games_racing", "fighting": "games_fighting", "poker": "games_poker"}.get(gid)
    if flag and not _flag(flag): return jsonify({"allowed": False, "reason": "disabled"})
    if gid not in PREMIUM_GAME_IDS: return jsonify({"allowed": True, "premium": False})
    u = current_user()
    if not u: return jsonify({"allowed": False, "premium": True, "reason": "login"})
    from modules.economy import can_play_game
    ok = can_play_game(u, gid, PREMIUM_GAME_IDS)
    return jsonify({"allowed": ok, "premium": True, "reason": None if ok else "pass"})
