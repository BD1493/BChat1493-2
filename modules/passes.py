"""BC passes: coin-priced, time-limited feature unlocks (admin sets price/duration/grants). 24h first-purchase refund."""
import uuid
from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify
from db import db
from modules.utils import login_required, admin_required, current_user

passes_bp = Blueprint("passes", __name__)
FEATURES = {"tv": "Live TV channels", "movies": "Movies", "downloads": "Downloads", "ad_free": "No ads", "books_read": "Read books", "books_download": "Download books",
            "radio": "Radio & music streams", "visualizer": "Neon music visualizer", "together_host": "Host Together sessions", "os": "BC OS experience"}
P = lambda name, desc, price, days, grants, refundable=True: {"name": name, "description": desc, "price": price, "category": "pass", "duration_days": days, "is_game_pass": False, "gated_game_ids": [], "active": True, "grants": grants, "refundable": refundable}
DEFAULT_PASSES = {
    "pass_tv": P("BC TV Pass (30 days)", "Live TV channels (with ads).", 150, 30, ["tv"]),
    "pass_movies": P("BC Movies Pass (30 days)", "Free & public-domain movies (with ads).", 150, 30, ["movies"]),
    "pass_ent": P("BC-Entertainment Pass (30 days, with ads)", "Live TV + Movies, with ads, no downloads.", 250, 30, ["tv", "movies"]),
    "pass_ent_premium": P("BC-Entertainment Pass PREMIUM (30 days)", "Live TV + Movies, no site ads, plus downloads of public-domain films.", 400, 30, ["tv", "movies", "ad_free", "downloads"]),
    "pass_adfree": P("No-Ads Add-on (30 days)", "Hides OUR ad slots across StreamHub (YouTube still shows its own ads in its player).", 100, 30, ["ad_free"]),
    "pass_downloads": P("Downloads Add-on (30 days)", "Download public-domain movies from Internet Archive.", 100, 30, ["downloads"]),
    "pass_books": P("BC Reader Pass (30 days)", "Read Project Gutenberg & Open Library books.", 100, 30, ["books_read"]),
    "pass_books_dl": P("BC Reader Pass + Downloads (30 days)", "Read AND download public-domain books (EPUB).", 200, 30, ["books_read", "books_download"]),
    "pass_radio": P("BC Radio Pass (30 days)", "Radio, Audius and Jamendo streams.", 100, 30, ["radio"]),
    "pass_sound_premium": P("SoundStation Premium (30 days)", "Radio + music streams with the neon visualizer.", 180, 30, ["radio", "visualizer"]),
    "pass_together": P("Host Pass (30 days)", "Host listen/read/watch-together sessions and calls with shared media. Guests join free.", 80, 30, ["together_host"]),
    "pass_os": P("BC OS Experience (lifetime)", "Turn the site into a desktop computer with a terminal, windows and skins.", 1000, None, ["os"], False),
}


def seed():
    from modules.economy import _defaults; _defaults()  # base items first, so adding passes never hides them
    items = db.data["marketplace_items"]; changed = False
    if items.pop("pass_shorts", None): changed = True  # community shorts were replaced by BC Videos (free)
    for it in items.values():
        if it.get("grants") and "shorts" in it["grants"]: it["grants"] = [g for g in it["grants"] if g != "shorts"]; changed = True
    for k, v in DEFAULT_PASSES.items():
        if k not in items: items[k] = dict(v); changed = True
    if changed: db.save()


def _active(user, iid):
    e = (user.get("inventory") or {}).get(iid)
    return bool(e) and (e.get("expires_at") is None or datetime.fromisoformat(e["expires_at"]) > datetime.now(timezone.utc))


def features_of(user):
    if not user: return []
    if user.get("role") == "admin": return list(FEATURES)
    out = set(); items = db.data["marketplace_items"]
    for iid in (user.get("inventory") or {}):
        it = items.get(iid)
        if it and it.get("grants") and _active(user, iid): out.update(it["grants"])
    return sorted(out)


def has_feature(user, feat): return feat in features_of(user)


def record_purchase(user, iid, item):
    prior = any(p["user"] == user["username"] and p["item_id"] == iid for p in db.data["pass_purchases"])
    db.data["pass_purchases"].append({"id": uuid.uuid4().hex[:10], "user": user["username"], "item_id": iid, "name": item["name"], "price": item["price"], "at": datetime.now(timezone.utc).isoformat(), "refunded": False, "first": not prior})
    db.data["pass_purchases"] = db.data["pass_purchases"][-20000:]


def _eligible(user, iid):
    it = db.data["marketplace_items"].get(iid)
    if not it or not it.get("refundable", True) or not it.get("grants"): return None
    for p in reversed(db.data["pass_purchases"]):
        if p["user"] == user["username"] and p["item_id"] == iid:
            if p["first"] and not p["refunded"] and datetime.now(timezone.utc) - datetime.fromisoformat(p["at"]) < timedelta(hours=24) and _active(user, iid): return p
            return None
    return None


@passes_bp.route("/api/me/features")
def my_features(): return jsonify({"features": features_of(current_user()), "labels": FEATURES})


@passes_bp.route("/api/passes")
def list_passes():
    seed(); u = current_user(); out = []
    for iid, it in db.data["marketplace_items"].items():
        if not it.get("grants") or not it.get("active", True): continue
        e = (u.get("inventory") or {}).get(iid) if u else None; p = _eligible(u, iid) if u else None
        out.append({"id": iid, "name": it["name"], "description": it["description"], "price": it["price"], "duration_days": it.get("duration_days"), "grants": it["grants"], "refundable": it.get("refundable", True),
                    "owned_active": bool(u) and _active(u, iid), "expires_at": e.get("expires_at") if e else None, "refund_until": (datetime.fromisoformat(p["at"]) + timedelta(hours=24)).isoformat() if p else None})
    return jsonify({"passes": out, "labels": FEATURES})


@passes_bp.route("/api/passes/<iid>/refund", methods=["POST"])
@login_required
def refund(iid):
    u = current_user(); reason = ((request.get_json(force=True, silent=True) or {}).get("reason") or "").strip()[:300]; p = _eligible(u, iid)
    if not p: return jsonify({"error": "This pass can't be refunded here — refunds are only for your first purchase of it, within 24 hours. If something is still broken, contact the admin (bdmovies1493@gmail.com) and they can fix or refund it manually."}), 400
    recent = [r for r in db.data["refund_log"] if r["user"] == u["username"] and r["auto"] and datetime.now(timezone.utc) - datetime.fromisoformat(r["at"]) < timedelta(days=30)]
    if len(recent) >= 3: return jsonify({"error": "You've used the automatic refund 3 times this month — please contact the admin for help."}), 429
    with db._lock:
        db.add_coins(u["username"], p["price"], f"Refund: {p['name']}"); p["refunded"] = True; (u.get("inventory") or {}).pop(iid, None)
        db.data["refund_log"].append({"id": uuid.uuid4().hex[:8], "user": u["username"], "item_id": iid, "name": p["name"], "amount": p["price"], "reason": reason, "auto": True, "at": datetime.now(timezone.utc).isoformat()}); db.save()
    return jsonify({"success": True, "refunded": p["price"], "new_balance": u["bc_coins"]})


@passes_bp.route("/api/admin/passes/refund", methods=["POST"])
@admin_required
def admin_refund():
    d = request.get_json(force=True, silent=True) or {}; u = db.data["users"].get((d.get("username") or "").strip()); it = db.data["marketplace_items"].get(d.get("item_id"))
    if not u or not it: return jsonify({"error": "User or pass not found."}), 404
    amt = int(d.get("amount", it["price"]));
    with db._lock:
        db.add_coins(u["username"], amt, f"Admin refund: {it['name']}"); (u.get("inventory") or {}).pop(d["item_id"], None) if d.get("revoke", True) else None
        db.data["refund_log"].append({"id": uuid.uuid4().hex[:8], "user": u["username"], "item_id": d["item_id"], "name": it["name"], "amount": amt, "reason": (d.get("reason") or "admin")[:300], "auto": False, "at": datetime.now(timezone.utc).isoformat()}); db.save()
    return jsonify({"success": True})


@passes_bp.route("/api/admin/passes/log")
@admin_required
def admin_log(): return jsonify({"refunds": list(reversed(db.data["refund_log"]))[:200], "purchases": list(reversed(db.data["pass_purchases"]))[:200]})


def require(feature):
    """Gate helper: returns None when allowed, else a (json, status) tuple (401 log in / 402 needs a pass)."""
    u = current_user()
    if not u: return jsonify({"error": "Log in to use this.", "feature": feature, "login": True}), 401
    if not has_feature(u, feature): return jsonify({"error": f"This needs a pass: {FEATURES.get(feature, feature)}.", "feature": feature, "locked": True}), 402
    return None
