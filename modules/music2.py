"""SoundStation extras: Audius + Jamendo streams, community/admin tracks (approved uploads). Everything here needs the Radio pass."""
import re, time, uuid
import requests
from flask import Blueprint, request, jsonify
from db import db
from modules import uploads
from modules.utils import login_required, admin_required, current_user
from modules.passes import require, has_feature
from modules.media import _cached, UA
import os

music2_bp = Blueprint("music2", __name__)
APP = "BChat1493"
_iso = lambda: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def _audius_host():
    def go():
        try: hosts = requests.get("https://api.audius.co", headers=UA, timeout=6).json().get("data") or []; return hosts[0] if hosts else "https://discoveryprovider.audius.co"
        except (requests.RequestException, ValueError): return "https://discoveryprovider.audius.co"
    return _cached("audius_host", 3600, go)


def _audius(path, params):
    host = _audius_host(); r = requests.get(host + path, params={**params, "app_name": APP}, headers=UA, timeout=10); r.raise_for_status()
    return [{"id": t["id"], "title": t.get("title", "")[:100], "artist": (t.get("user") or {}).get("name", ""), "artwork": ((t.get("artwork") or {}).get("150x150")), "genre": t.get("genre"), "duration": t.get("duration"),
             "url": f"{host}/v1/tracks/{t['id']}/stream?app_name={APP}"} for t in r.json().get("data", []) if t.get("id")]


@music2_bp.route("/api/audius/search")
def audius_search():
    g = require("radio")
    if g: return g
    q = (request.args.get("q") or "").strip()[:80]
    try: return jsonify({"tracks": _cached(("au", q), 300, lambda: _audius("/v1/tracks/search", {"query": q, "limit": 20}) if q else _audius("/v1/tracks/trending", {"limit": 20}))})
    except (requests.RequestException, ValueError): return jsonify({"error": "Audius is unreachable right now.", "tracks": []}), 502


@music2_bp.route("/api/audius/trending")
def audius_trending():
    g = require("radio")
    if g: return g
    genre = (request.args.get("genre") or "").strip()[:30]
    try: return jsonify({"tracks": _cached(("aut", genre), 300, lambda: _audius("/v1/tracks/trending", {"limit": 20, **({"genre": genre} if genre else {})}))})
    except (requests.RequestException, ValueError): return jsonify({"error": "Audius is unreachable right now.", "tracks": []}), 502


@music2_bp.route("/api/jamendo/status")
def jamendo_status(): return jsonify({"configured": bool(os.environ.get("JAMENDO_CLIENT_ID"))})


@music2_bp.route("/api/jamendo/search")
def jamendo_search():
    g = require("radio")
    if g: return g
    cid = os.environ.get("JAMENDO_CLIENT_ID")
    if not cid: return jsonify({"error": "Jamendo isn't set up (JAMENDO_CLIENT_ID).", "tracks": []}), 501
    q = (request.args.get("q") or "").strip()[:60]; tag = re.sub(r"[^a-z0-9 -]", "", (request.args.get("tag") or "").lower())[:30]
    params = {"client_id": cid, "format": "json", "limit": 20, "audioformat": "mp32", "order": "popularity_total", **({"search": q} if q else {}), **({"tags": tag} if tag else {})}
    try: d = _cached(("jam", q, tag), 300, lambda: requests.get("https://api.jamendo.com/v3.0/tracks/", params=params, headers=UA, timeout=10).json())
    except (requests.RequestException, ValueError): return jsonify({"error": "Jamendo is unreachable right now.", "tracks": []}), 502
    return jsonify({"tracks": [{"id": str(t["id"]), "title": t.get("name", "")[:100], "artist": t.get("artist_name", ""), "artwork": t.get("image"), "url": t.get("audio"), "license": t.get("license_ccurl")} for t in d.get("results", []) if (t.get("audio") or "").startswith("https://")]})


# ---------------- community + admin tracks ----------------
@music2_bp.route("/api/tracks", methods=["GET", "POST"])
def tracks():
    u = current_user()
    if request.method == "POST":
        if not u or u.get("is_temp"): return jsonify({"error": "Log in with a full account to upload music."}), 401
        if not uploads.configured(): return jsonify({"error": "Uploads aren't set up on this server yet."}), 503
        f = request.form; file = request.files.get("file"); title = (f.get("title") or "").strip()[:100]
        if not file or not title: return jsonify({"error": "A title and an audio file are required."}), 400
        if f.get("attest") not in ("1", "true", "on"): return jsonify({"error": "Please confirm you made this music or have the rights to share it."}), 400
        data = file.read(12_000_001)
        if len(data) > 12_000_000: return jsonify({"error": "Tracks must be under 12 MB."}), 400
        kind = uploads.sniff(data, ["mp3", "ogg", "wav"])
        if not kind: return jsonify({"error": "Use an MP3, OGG or WAV file."}), 400
        if sum(1 for t in db.data["community_tracks"].values() if t["owner"] == u["username"] and t["status"] == "pending") >= 3: return jsonify({"error": "You have 3 tracks waiting for review already."}), 429
        tid = uuid.uuid4().hex[:8]; admin = u.get("role") == "admin"
        db.data["community_tracks"][tid] = {"id": tid, "title": title, "artist": (f.get("artist") or u["username"]).strip()[:80], "tags": [t.strip().lower()[:24] for t in (f.get("tags") or "").split(",") if t.strip()][:6], "key": uploads.put("tracks", data, kind[0], kind[1]), "mime": kind[1],
                                           "owner": u["username"], "status": "approved" if admin else "pending", "plays": 0, "attested": True, "created_at": _iso()}
        db.save(); return jsonify({"success": True, "status": db.data["community_tracks"][tid]["status"]}), 201
    if request.args.get("mine") and u: rows = [t for t in db.data["community_tracks"].values() if t["owner"] == u["username"]]
    else:
        g = require("radio")
        if g: return g
        tag = (request.args.get("tag") or "").lower(); rows = [t for t in db.data["community_tracks"].values() if t["status"] == "approved" and (not tag or tag in t["tags"])]
    rows.sort(key=lambda t: t["created_at"], reverse=True)
    return jsonify({"tracks": [{"id": t["id"], "title": t["title"], "artist": t["artist"], "tags": t["tags"], "owner": t["owner"], "plays": t["plays"], "status": t["status"], "url": f"/api/tracks/{t['id']}/audio"} for t in rows][:100]})


@music2_bp.route("/api/tracks/<tid>/audio")
def track_audio(tid):
    u = current_user(); t = db.data["community_tracks"].get(tid)
    if not t: return "Not found", 404
    own = u and (u["username"] == t["owner"] or u.get("role") == "admin")
    if t["status"] != "approved" and not own: return "Not found", 404
    if not own and not has_feature(u, "radio"): return "Needs a Radio pass.", 402
    if not request.headers.get("Range") or request.headers.get("Range", "").startswith("bytes=0-"): t["plays"] += 1
    return uploads.serve(t["key"], t["mime"])


@music2_bp.route("/api/tracks/<tid>", methods=["DELETE"])
@login_required
def track_delete(tid):
    u = current_user(); t = db.data["community_tracks"].get(tid)
    if not t or not (t["owner"] == u["username"] or u.get("role") == "admin"): return jsonify({"error": "Not found."}), 404
    uploads.delete(t["key"]); db.data["community_tracks"].pop(tid); db.save(); return jsonify({"success": True})
