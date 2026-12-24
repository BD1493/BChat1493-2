"""BC StreamHub: live TV from public GitHub m3u playlists (iptv-org, Free-TV), Internet Archive movies, curated YouTube movie links,
unified search, and ad-slot settings. We only LINK to third-party streams — nothing is hosted or proxied."""
import hashlib, re, time, uuid
from urllib.parse import urlparse
import requests
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules import uploads
from modules.utils import login_required, admin_required, current_user
from modules.passes import require, has_feature
from modules.media import _fetch_text, _cached, UA

streaming_bp = Blueprint("streaming", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_iso = lambda: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
TRUSTED_HOSTS = ("iptv-org.github.io", "raw.githubusercontent.com")
DEFAULT_SOURCES = [{"id": "free-tv", "name": "Free-TV/IPTV (free-to-air)", "url": "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"},
                   {"id": "iptv-us", "name": "IPTV-org · United States", "url": "https://iptv-org.github.io/iptv/countries/us.m3u"},
                   {"id": "iptv-uk", "name": "IPTV-org · United Kingdom", "url": "https://iptv-org.github.io/iptv/countries/uk.m3u"},
                   {"id": "iptv-ca", "name": "IPTV-org · Canada", "url": "https://iptv-org.github.io/iptv/countries/ca.m3u"},
                   {"id": "iptv-in", "name": "IPTV-org · India", "url": "https://iptv-org.github.io/iptv/countries/in.m3u"},
                   {"id": "iptv-news", "name": "IPTV-org · News", "url": "https://iptv-org.github.io/iptv/categories/news.m3u"},
                   {"id": "iptv-movies", "name": "IPTV-org · Movies", "url": "https://iptv-org.github.io/iptv/categories/movies.m3u"},
                   {"id": "iptv-kids", "name": "IPTV-org · Kids", "url": "https://iptv-org.github.io/iptv/categories/kids.m3u"},
                   {"id": "iptv-sports", "name": "IPTV-org · Sports", "url": "https://iptv-org.github.io/iptv/categories/sports.m3u"},
                   {"id": "iptv-music", "name": "IPTV-org · Music", "url": "https://iptv-org.github.io/iptv/categories/music.m3u"}]
_playlists = {}


def sources():
    return DEFAULT_SOURCES + db.data.get("tv_settings", {}).get("extra_sources", [])


def parse_m3u(text, cap=3000):
    """Parse #EXTINF playlists. Keeps https streams only (browsers block http media on https sites). Deduplicates by URL."""
    out, seen, cur = [], set(), None
    for line in text.replace("\r", "").split("\n"):
        line = line.strip()
        if line.startswith("#EXTINF"):
            attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', line)); name = line.split(",", 1)[-1].strip() if "," in line else attrs.get("tvg-name", "")
            cur = {"name": (name or attrs.get("tvg-name") or "Channel")[:80], "logo": attrs.get("tvg-logo", "") if attrs.get("tvg-logo", "").startswith("https://") else "", "group": (attrs.get("group-title") or "Other").split(";")[0][:40]}
        elif line and not line.startswith("#") and cur is not None:
            if line.startswith("https://") and line not in seen and len(line) < 500:
                seen.add(line); out.append({"id": hashlib.sha1(line.encode()).hexdigest()[:10], "url": line, **cur})
                if len(out) >= cap: break
            cur = None
    return out


def channels(source_id):
    src = next((s for s in sources() if s["id"] == source_id), None)
    if not src: return None
    hit = _playlists.get(source_id)
    if hit and time.time() - hit[0] < 3600: return hit[1]
    host = urlparse(src["url"]).hostname
    if host not in TRUSTED_HOSTS: return []
    try: data = parse_m3u(_fetch_text(src["url"], limit=15_000_000))
    except (ValueError, requests.RequestException): return hit[1] if hit else []
    _playlists[source_id] = (time.time(), data); return data


def _blocked(ch):
    reports = db.data["tv_reports"].get(ch["id"], {})
    return ch["id"] in db.data.get("tv_settings", {}).get("blocked", []) or len(reports.get("users", [])) >= 5


@streaming_bp.route("/streaming")
def streaming_page(): return render_template("streamhub.html", user=current_user())


@streaming_bp.route("/api/tv/sources")
def tv_sources(): return jsonify({"sources": [{"id": s["id"], "name": s["name"]} for s in sources()]})


@streaming_bp.route("/api/tv/channels")
def tv_channels():
    if not db.feature_enabled("streaming"): return jsonify({"error": "StreamHub is switched off."}), 403
    g = require("tv")
    if g: return g
    data = channels(request.args.get("source") or "free-tv")
    if data is None: return jsonify({"error": "Unknown source."}), 404
    q = (request.args.get("q") or "").strip().lower(); grp = request.args.get("group") or ""
    rows = [c for c in data if not _blocked(c) and (not q or q in c["name"].lower()) and (not grp or c["group"] == grp)]
    page = max(1, int(request.args.get("page", 1) or 1)); groups = sorted({c["group"] for c in data})[:60]
    return jsonify({"channels": rows[(page - 1) * 60: page * 60], "total": len(rows), "groups": groups, "has_more": page * 60 < len(rows)})


@streaming_bp.route("/api/tv/report", methods=["POST"])
@login_required
def tv_report():
    cid = str(_body().get("id") or "")[:12]; u = current_user()["username"]
    if not re.fullmatch(r"[0-9a-f]{10}", cid): return jsonify({"error": "Bad channel id."}), 400
    r = db.data["tv_reports"].setdefault(cid, {"users": [], "name": str(_body().get("name") or "")[:80]})
    if u not in r["users"]: r["users"].append(u)
    db.save(); return jsonify({"success": True, "reports": len(r["users"])})


@streaming_bp.route("/api/admin/tv", methods=["GET", "POST"])
@admin_required
def admin_tv():
    s = db.data.setdefault("tv_settings", {"extra_sources": [], "blocked": []})
    if request.method == "POST":
        d = _body(); a = d.get("action")
        if a == "add_source":
            url = (d.get("url") or "").strip(); host = urlparse(url).hostname
            if host not in TRUSTED_HOSTS or not url.startswith("https://") or not (d.get("name") or "").strip(): return jsonify({"error": "Name + an https:// playlist URL on raw.githubusercontent.com or iptv-org.github.io are required."}), 400
            s["extra_sources"].append({"id": "x" + uuid.uuid4().hex[:6], "name": d["name"].strip()[:60], "url": url})
        elif a == "remove_source": s["extra_sources"] = [x for x in s["extra_sources"] if x["id"] != d.get("id")]
        elif a == "block" and re.fullmatch(r"[0-9a-f]{10}", str(d.get("id"))): s["blocked"] = list(set(s["blocked"]) | {d["id"]})
        elif a == "unblock": s["blocked"] = [x for x in s["blocked"] if x != d.get("id")]; db.data["tv_reports"].pop(d.get("id"), None)
        db.save(); return jsonify({"success": True})
    return jsonify({"sources": sources(), "extra": s["extra_sources"], "blocked": s["blocked"], "reports": [{"id": k, "name": v.get("name"), "count": len(v["users"])} for k, v in sorted(db.data["tv_reports"].items(), key=lambda kv: -len(kv[1]["users"]))][:100]})


# ---------------- movies ----------------
COLLECTIONS = {"feature_films": "Feature films", "moviesandfilms": "Movies & films", "SciFi_Horror": "Sci-Fi & Horror", "silent_films": "Silent films", "classic_cartoons": "Classic cartoons", "shortfilms": "Short films"}


@streaming_bp.route("/api/movies/collections")
def movie_collections(): return jsonify({"collections": COLLECTIONS})


@streaming_bp.route("/api/movies/search")
def movies_search():
    if not db.feature_enabled("streaming"): return jsonify({"error": "StreamHub is switched off."}), 403
    g = require("movies")
    if g: return g
    col = request.args.get("collection") if request.args.get("collection") in COLLECTIONS else "feature_films"; q = re.sub(r'["():\\\\\\[\\]{}]', " ", (request.args.get("q") or ""))[:80].strip(); page = max(1, int(request.args.get("page", 1) or 1))
    query = f"mediatype:movies AND collection:({col})" + (f" AND (title:({q}) OR description:({q}))" if q else "")
    try:
        d = _cached(("ia", query, page), 300, lambda: requests.get("https://archive.org/advancedsearch.php", headers=UA, timeout=12, params={"q": query, "fl[]": ["identifier", "title", "year", "downloads"], "sort[]": "downloads desc", "rows": 24, "page": page, "output": "json"}).json())
    except (requests.RequestException, ValueError): return jsonify({"error": "Internet Archive is unreachable right now.", "movies": []}), 502
    docs = d.get("response", {}).get("docs", []); return jsonify({"movies": [{"id": x["identifier"], "title": x.get("title", "")[:120], "year": x.get("year"), "poster": f"https://archive.org/services/img/{x['identifier']}"} for x in docs if re.fullmatch(r"[A-Za-z0-9._-]{3,100}", x.get("identifier", ""))], "has_more": len(docs) == 24})


@streaming_bp.route("/api/movies/<ident>")
def movie_detail(ident):
    g = require("movies")
    if g: return g
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,100}", ident): return jsonify({"error": "Bad id."}), 400
    try: m = _cached(("iam", ident), 600, lambda: requests.get(f"https://archive.org/metadata/{ident}", headers=UA, timeout=12).json())
    except (requests.RequestException, ValueError): return jsonify({"error": "Internet Archive is unreachable right now."}), 502
    files = [f for f in m.get("files", []) if str(f.get("name", "")).lower().endswith(".mp4") and "/" not in f.get("name", "")]
    files.sort(key=lambda f: (f.get("format") != "h.264", int(f.get("size") or 0) if str(f.get("size", "")).isdigit() else 1 << 60))
    if not files: return jsonify({"error": "No playable MP4 found for this item."}), 404
    meta = m.get("metadata", {}); src = f"https://archive.org/download/{ident}/{files[0]['name']}"; u = current_user()
    return jsonify({"id": ident, "title": str(meta.get("title", ident))[:150], "description": str(meta.get("description", ""))[:1500], "year": meta.get("year"), "license": meta.get("licenseurl"), "src": src, "poster": f"https://archive.org/services/img/{ident}",
                    "download": src if has_feature(u, "downloads") else None, "page": f"https://archive.org/details/{ident}"})


@streaming_bp.route("/api/movies/youtube")
def movies_youtube(): return jsonify({"movies": db.data["yt_movies"], "note": "Official channel uploads play in YouTube's own player, with YouTube's ads."})


@streaming_bp.route("/api/admin/yt-movies", methods=["POST"])
@admin_required
def admin_yt_add():
    from modules.media import parse_youtube
    d = _body(); y = parse_youtube(d.get("url")); t = (d.get("title") or "").strip()[:120]
    if not y or not y.get("videoId") or not t: return jsonify({"error": "A title and a YouTube video link are required."}), 400
    db.data["yt_movies"].append({"id": uuid.uuid4().hex[:8], "title": t, "source": (d.get("source") or "")[:60], "video_id": y["videoId"], "year": str(d.get("year") or "")[:4], "kind": d.get("kind") if d.get("kind") in ("movie", "short") else "movie"}); db.save(); return jsonify({"success": True}), 201


@streaming_bp.route("/api/admin/yt-movies/<mid>", methods=["DELETE"])
@admin_required
def admin_yt_del(mid): db.data["yt_movies"] = [m for m in db.data["yt_movies"] if m["id"] != mid]; db.save(); return jsonify({"success": True})


# ---------------- unified search ----------------
@streaming_bp.route("/api/streaming/search")
def unified_search():
    q = (request.args.get("q") or "").strip(); ql = q.lower(); u = current_user(); out = {"tv": [], "movies": [], "youtube": [], "locked": []}
    if len(q) < 2: return jsonify(out)
    out["youtube"] = [m for m in db.data["yt_movies"] if ql in m["title"].lower()][:12]
    if has_feature(u, "tv"):
        for sid, (_, rows) in list(_playlists.items()):
            out["tv"] += [{"name": c["name"], "id": c["id"], "url": c["url"], "group": c["group"], "logo": c["logo"], "source": sid} for c in rows if ql in c["name"].lower() and not _blocked(c)][:20]
        out["tv"] = out["tv"][:30]
    else: out["locked"].append("tv")
    if has_feature(u, "movies"):
        try:
            qq = re.sub(r'["():\\\\\\[\\]{}]', " ", q)[:80]; d = _cached(("ia", "all", qq), 300, lambda: requests.get("https://archive.org/advancedsearch.php", headers=UA, timeout=10, params={"q": f"mediatype:movies AND title:({qq})", "fl[]": ["identifier", "title", "year"], "sort[]": "downloads desc", "rows": 12, "output": "json"}).json())
            out["movies"] = [{"id": x["identifier"], "title": x.get("title", ""), "year": x.get("year"), "poster": f"https://archive.org/services/img/{x['identifier']}"} for x in d.get("response", {}).get("docs", []) if re.fullmatch(r"[A-Za-z0-9._-]{3,100}", x.get("identifier", ""))]
        except (requests.RequestException, ValueError): pass
    else: out["locked"].append("movies")
    return jsonify(out)


# ---------------- ads ----------------
@streaming_bp.route("/api/ads/config")
def ads_config():
    a = db.data.get("ad_settings", {}); u = current_user()
    return jsonify({"enabled": bool(a.get("enabled")) and bool(a.get("client")) and not has_feature(u, "ad_free"), "client": a.get("client"), "slot": a.get("slot"), "ad_free": has_feature(u, "ad_free")})


@streaming_bp.route("/api/admin/ads", methods=["GET", "PUT"])
@admin_required
def admin_ads():
    a = db.data.setdefault("ad_settings", {})
    if request.method == "PUT":
        d = _body(); c, sl = (d.get("client") or "").strip(), (d.get("slot") or "").strip()
        if c and not re.fullmatch(r"ca-pub-\d{10,20}", c): return jsonify({"error": "Client id looks like ca-pub-1234567890123456."}), 400
        if sl and not re.fullmatch(r"\d{5,20}", sl): return jsonify({"error": "Slot id should be digits only."}), 400
        a.update(enabled=bool(d.get("enabled")), client=c, slot=sl); db.save(); return jsonify({"success": True})
    return jsonify(a)
