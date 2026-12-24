"""BC Videos: our own YouTube-style site. Videos/Shorts come from YouTube (Data API v3 search/trending + the official embedded player);
comments, likes and dislikes live ONLY here — nothing is sent to YouTube. No downloading, no ad removal. Quota-aware (default API quota is 10,000 units/day;
a search costs 100), so results are cached and a daily cap stops us from burning the key."""
import os, random, re, time, uuid
from datetime import datetime, timezone
import requests
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.utils import login_required, admin_required, current_user
from modules.media import _cached, UA

bcv_bp = Blueprint("bcv", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_today = lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d")
_iso = lambda: datetime.now(timezone.utc).isoformat()
VID = re.compile(r"^[A-Za-z0-9_-]{11}$")
DEFAULT_TOPICS = ["funny moments", "gaming", "music", "cute animals", "science", "cooking", "sports highlights", "art"]
_hits = {}


def _cfg():
    c = db.data["app_catalog"].setdefault("bcv", {}); c.setdefault("quota_cap", 8000); c.setdefault("topics", list(DEFAULT_TOPICS)); c.setdefault("blocked", []); return c


class QuotaError(Exception): pass


def _spend(units):
    q = db.data["meta"].setdefault("yt_quota", {"date": _today(), "units": 0})
    if q["date"] != _today(): q.update(date=_today(), units=0)
    if q["units"] + units > _cfg()["quota_cap"]: raise QuotaError()
    q["units"] += units


def _yt(path, params, cost):
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key: raise KeyError("no key")
    _spend(cost)
    r = requests.get("https://www.googleapis.com/youtube/v3/" + path, params={**params, "key": key}, headers=UA, timeout=10)
    if r.status_code == 403 and "quota" in (r.text or "").lower(): db.data["meta"]["yt_quota"]["units"] = _cfg()["quota_cap"]; raise QuotaError()
    r.raise_for_status(); return r.json()


def _dur(s):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    return (int(m.group(1) or 0) * 86400 + int(m.group(2) or 0) * 3600 + int(m.group(3) or 0) * 60 + int(m.group(4) or 0)) if m else 0


def _norm(v):
    sn, cd, st, stt = v.get("snippet", {}), v.get("contentDetails", {}), v.get("statistics", {}), v.get("status", {})
    th = sn.get("thumbnails", {}); return {"id": v["id"], "title": (sn.get("title") or "")[:140], "channel": (sn.get("channelTitle") or "")[:80], "thumb": (th.get("medium") or th.get("high") or th.get("default") or {}).get("url"),
                                           "duration": _dur(cd.get("duration")), "views": int(st.get("viewCount") or 0), "published": sn.get("publishedAt"), "embeddable": stt.get("embeddable", True), "description": (sn.get("description") or "")[:1200], "tags": (sn.get("tags") or [])[:10]}


def _details(ids):
    ids = [i for i in ids if VID.match(i or "")][:50]
    if not ids: return []
    d = _yt("videos", {"part": "snippet,contentDetails,statistics,status", "id": ",".join(ids)}, 1)
    out = [_norm(v) for v in d.get("items", [])]; blocked = set(_cfg()["blocked"]); return [v for v in out if v["embeddable"] and v["id"] not in blocked]


def _guard(fn):
    try: return fn(), None
    except KeyError: return None, (jsonify({"error": "BC Videos isn't set up yet (the admin needs to add YOUTUBE_API_KEY).", "setup": True}), 501)
    except QuotaError: return None, (jsonify({"error": "BC Videos has used up today's YouTube allowance — only cached pages work until tomorrow."}), 429)
    except (requests.RequestException, ValueError): return None, (jsonify({"error": "YouTube is unreachable right now."}), 502)


def _rate(user_key, limit, window=600):
    now = time.time(); h = [t for t in _hits.get(user_key, []) if now - t < window]
    if len(h) >= limit: _hits[user_key] = h; return False
    h.append(now); _hits[user_key] = h; return True


@bcv_bp.route("/videos")
def videos_page(): return render_template("videos.html", user=current_user())


@bcv_bp.route("/api/bcv/status")
def status():
    q = db.data["meta"].get("yt_quota", {"units": 0}); return jsonify({"configured": bool(os.environ.get("YOUTUBE_API_KEY")), "quota_left": max(0, _cfg()["quota_cap"] - (q["units"] if q.get("date") == _today() else 0))})


@bcv_bp.route("/api/bcv/trending")
def trending():
    region = re.sub(r"[^A-Z]", "", (request.args.get("region") or "US").upper())[:2] or "US"; cat = re.sub(r"\D", "", request.args.get("category") or "")[:3]
    def go():
        p = {"part": "snippet,contentDetails,statistics,status", "chart": "mostPopular", "regionCode": region, "maxResults": 24, **({"videoCategoryId": cat} if cat else {})}
        blocked = set(_cfg()["blocked"]); return [v for v in (_norm(x) for x in _yt("videos", p, 1).get("items", [])) if v["embeddable"] and v["id"] not in blocked]
    r, e = _guard(lambda: _cached(("bcv_tr", region, cat), 1800, go)); return e or jsonify({"videos": r})


@bcv_bp.route("/api/bcv/search")
def search():
    q = (request.args.get("q") or "").strip()[:100]; tok = re.sub(r"[^A-Za-z0-9_-]", "", request.args.get("page_token") or "")[:60]; shorts = request.args.get("shorts") == "1"; u = current_user()
    if len(q) < 2: return jsonify({"videos": []})
    if not _rate(("u:" + u["username"]) if u else ("ip:" + (request.remote_addr or "?")), 25 if u else 8): return jsonify({"error": "Slow down a little — too many searches. Try again in a few minutes."}), 429
    def go():
        p = {"part": "id", "type": "video", "q": q + (" #shorts" if shorts else ""), "maxResults": 20, "videoEmbeddable": "true", "safeSearch": "strict", "relevanceLanguage": "en", **({"pageToken": tok} if tok else {}), **({"videoDuration": "short"} if shorts else {})}
        s = _yt("search", p, 100); vids = _details([i["id"].get("videoId") for i in s.get("items", []) if i.get("id", {}).get("videoId")])
        if shorts: vids = [v for v in vids if 0 < v["duration"] <= 61]
        return {"videos": vids, "next": s.get("nextPageToken")}
    r, e = _guard(lambda: _cached(("bcv_s", q.lower(), tok, shorts), 3600, go)); return e or jsonify(r)


@bcv_bp.route("/api/bcv/shorts")
def shorts():
    topics = _cfg()["topics"] or DEFAULT_TOPICS; topic = (request.args.get("topic") or "").strip()[:60] or topics[int(time.time() // 3600) % len(topics)]
    def go():
        s = _yt("search", {"part": "id", "type": "video", "q": topic + " #shorts", "maxResults": 25, "videoEmbeddable": "true", "safeSearch": "strict", "videoDuration": "short", "relevanceLanguage": "en"}, 100)
        return [v for v in _details([i["id"].get("videoId") for i in s.get("items", []) if i.get("id", {}).get("videoId")]) if 0 < v["duration"] <= 61]
    r, e = _guard(lambda: _cached(("bcv_sh", topic.lower()), 3600, go)); return e or jsonify({"videos": r, "topic": topic, "topics": topics})


def _counts(vid, u):
    votes = db.data["bcv_votes"].get(vid, {}); return {"likes": sum(1 for x in votes.values() if x == 1), "dislikes": sum(1 for x in votes.values() if x == -1), "my_vote": votes.get(u["username"], 0) if u else 0,
                                                       "comments": sum(1 for c in db.data["bcv_comments"].values() if c["video"] == vid)}


@bcv_bp.route("/api/bcv/video/<vid>")
def video(vid):
    if not VID.match(vid): return jsonify({"error": "Bad video id."}), 400
    if vid in _cfg()["blocked"]: return jsonify({"error": "This video isn't available on BC Videos."}), 404
    r, e = _guard(lambda: _cached(("bcv_v", vid), 3600, lambda: (_details([vid]) or [None])[0]))
    if e: return e
    if not r: return jsonify({"error": "That video isn't available (or can't be embedded)."}), 404
    return jsonify({**r, **_counts(vid, current_user())})


@bcv_bp.route("/api/bcv/video/<vid>/vote", methods=["POST"])
@login_required
def vote(vid):
    u = current_user(); v = _body().get("value")
    if not VID.match(vid) or v not in (1, -1, 0): return jsonify({"error": "Bad request."}), 400
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to like or dislike."}), 403
    votes = db.data["bcv_votes"].setdefault(vid, {})
    if v == 0: votes.pop(u["username"], None)
    else: votes[u["username"]] = v
    db.save(); return jsonify(_counts(vid, u))


def _comment_out(c, u):
    return {"id": c["id"], "user": c["user"], "text": c["text"], "parent": c.get("parent"), "created_at": c["created_at"], "likes": len(c["likes"]), "liked": bool(u) and u["username"] in c["likes"], "mine": bool(u) and (u["username"] == c["user"] or u.get("role") == "admin")}


@bcv_bp.route("/api/bcv/video/<vid>/comments", methods=["GET", "POST"])
def comments(vid):
    u = current_user()
    if not VID.match(vid): return jsonify({"error": "Bad video id."}), 400
    if request.method == "POST":
        if not u: return jsonify({"error": "Log in to comment."}), 401
        if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to comment."}), 403
        d = _body(); text = re.sub(r"\s+", " ", str(d.get("text") or "")).strip()
        if not text or len(text) > 500: return jsonify({"error": "Comments must be 1–500 characters."}), 400
        if re.search(r"https?://|www\.|\b[a-z0-9-]+\.(com|net|org|io|gg|ly|me|tv)\b", text, re.I): return jsonify({"error": "Links aren't allowed in comments."}), 400
        parent = d.get("parent")
        if parent and (parent not in db.data["bcv_comments"] or db.data["bcv_comments"][parent]["video"] != vid or db.data["bcv_comments"][parent].get("parent")): return jsonify({"error": "You can only reply to a top-level comment on this video."}), 400
        if not _rate("cm:" + u["username"], 6, 60): return jsonify({"error": "Easy there — wait a minute before commenting again."}), 429
        cid = uuid.uuid4().hex[:10]; db.data["bcv_comments"][cid] = {"id": cid, "video": vid, "user": u["username"], "text": text, "parent": parent or None, "created_at": _iso(), "likes": [], "reports": []}; from modules.engage import bump; bump(u, "bcv_comment"); db.save()
        return jsonify({"success": True, "comment": _comment_out(db.data["bcv_comments"][cid], u)}), 201
    rows = [c for c in db.data["bcv_comments"].values() if c["video"] == vid]; top = request.args.get("sort") == "top"
    rows.sort(key=lambda c: (len(c["likes"]), c["created_at"]) if top else c["created_at"], reverse=True); return jsonify({"comments": [_comment_out(c, u) for c in rows[:200]], "count": len(rows)})


@bcv_bp.route("/api/bcv/comments/<cid>", methods=["DELETE"])
@login_required
def comment_delete(cid):
    u = current_user(); c = db.data["bcv_comments"].get(cid)
    if not c or not (c["user"] == u["username"] or u.get("role") == "admin"): return jsonify({"error": "Not found."}), 404
    for k in [k for k, x in db.data["bcv_comments"].items() if k == cid or x.get("parent") == cid]: db.data["bcv_comments"].pop(k, None)
    db.save(); return jsonify({"success": True})


@bcv_bp.route("/api/bcv/comments/<cid>/like", methods=["POST"])
@login_required
def comment_like(cid):
    u = current_user(); c = db.data["bcv_comments"].get(cid)
    if not c or u.get("is_temp"): return jsonify({"error": "Not found."}), 404
    (c["likes"].remove if u["username"] in c["likes"] else c["likes"].append)(u["username"]); db.save(); return jsonify({"likes": len(c["likes"]), "liked": u["username"] in c["likes"]})


@bcv_bp.route("/api/bcv/comments/<cid>/report", methods=["POST"])
@login_required
def comment_report(cid):
    u = current_user(); c = db.data["bcv_comments"].get(cid)
    if not c: return jsonify({"error": "Not found."}), 404
    if u["username"] not in c["reports"]: c["reports"].append(u["username"])
    db.save(); return jsonify({"success": True})


@bcv_bp.route("/api/bcv/saved", methods=["GET", "POST", "DELETE"])
@login_required
def saved():
    u = current_user(); s = u.setdefault("bcv_saved", [])
    if request.method == "POST":
        d = _body()
        if not VID.match(d.get("id") or ""): return jsonify({"error": "Bad video id."}), 400
        if not any(x["id"] == d["id"] for x in s) and len(s) < 200: s.append({"id": d["id"], "title": str(d.get("title") or "")[:140], "thumb": d.get("thumb") if str(d.get("thumb") or "").startswith("https://") else None, "channel": str(d.get("channel") or "")[:80]})
        db.save()
    elif request.method == "DELETE": u["bcv_saved"] = [x for x in s if x["id"] != _body().get("id")]; db.save()
    return jsonify({"saved": u["bcv_saved"] if request.method == "DELETE" else s})


@bcv_bp.route("/api/admin/bcv", methods=["GET", "PUT"])
@admin_required
def admin_bcv():
    c = _cfg()
    if request.method == "PUT":
        d = _body()
        if "quota_cap" in d: c["quota_cap"] = max(0, min(int(d["quota_cap"]), 1_000_000))
        if "topics" in d: c["topics"] = [t.strip()[:60] for t in (d["topics"] if isinstance(d["topics"], list) else str(d["topics"]).split(",")) if t.strip()][:20] or list(DEFAULT_TOPICS)
        if d.get("block") and VID.match(d["block"]): c["blocked"] = list(set(c["blocked"]) | {d["block"]})
        if d.get("unblock"): c["blocked"] = [x for x in c["blocked"] if x != d["unblock"]]
        db.save(); return jsonify({"success": True})
    q = db.data["meta"].get("yt_quota", {"units": 0}); reported = [dict(c, likes=len(c["likes"]), reports=len(c["reports"])) for c in db.data["bcv_comments"].values() if c["reports"]]
    return jsonify({**c, "configured": bool(os.environ.get("YOUTUBE_API_KEY")), "units_today": q["units"] if q.get("date") == _today() else 0, "reported": sorted(reported, key=lambda x: -x["reports"])[:50]})
