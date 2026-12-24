"""Rollout Center: the admin decides which features exist for whom, and when.
States: off (nobody) · preview (admin only) · beta (named users / a % of users) · live (everyone in the chosen audience) · retired (off for good; purchases refunded).
Pausing ("take back") keeps what people bought. Retiring refunds it. A feature that isn't live for the viewer disappears from menus, the About page and its URLs/APIs."""
import hashlib, os, time
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, render_template, g
from db import db
from modules.utils import admin_required, current_user
from modules import audit

rollout_bp = Blueprint("rollout", __name__)
GROUPS = ["Watch & listen", "Read & learn", "Create", "Play", "Tools & fun", "Community", "Smart helpers"]


def _f(id, name, icon, group, blurb, paths=(), passes=(), apps=(), default=None):
    return {"id": id, "name": name, "icon": icon, "group": group, "blurb": blurb, "paths": list(paths), "passes": list(passes), "apps": list(apps), "default": default}


REGISTRY = [
    _f("streamhub", "BC StreamHub", "📺", "Watch & listen", "Live TV channels, free movies and curated films in a built-in player.", ["/streaming", "/api/streaming", "/api/tv", "/api/movies", "/api/ads"], ["pass_tv", "pass_movies", "pass_ent", "pass_ent_premium", "pass_adfree", "pass_downloads"]),
    _f("videos", "BC Videos", "▶", "Watch & listen", "A YouTube-style space for trending videos and Shorts, with comments and likes that stay on B-Chat1493.", ["/videos", "/api/bcv"]),
    _f("soundstation", "BC SoundStation", "🎧", "Watch & listen", "Radio stations, free music from Audius and Jamendo, community tracks and a neon visualizer.", ["/music", "/api/radio", "/api/audius", "/api/jamendo", "/api/tracks"], ["pass_radio", "pass_sound_premium"]),
    _f("reading", "BC Reading & Studying", "📖", "Read & learn", "Free books from Project Gutenberg and Open Library with ePUB support and study helpers.", ["/reading", "/api/books", "/api/library"], ["pass_books", "pass_books_dl"]),
    _f("bookstore", "Book Store", "📚", "Read & learn", "Community-written books: authors set the price and B-Chat1493 keeps a small cut.", ["/bookstore", "/api/store", "/api/openlibrary"]),
    _f("creator", "BC Creator Studio", "🎨", "Create", "Record clips, make beats, edit videos, sketch on a whiteboard, design posters and build in 3D blocks.", ["/creator"], [], ["recorder", "studio", "daw", "beat", "video", "whiteboard", "poster", "voxel"]),
    _f("devlab", "BC DevLab", "💻", "Create", "Write code in your browser and package Scratch projects into a single HTML file.", ["/devlab", "/api/devlab"], [], ["devlab", "sb3"]),
    _f("games", "Games & Arcade", "🎮", "Play", "Classic games, arcade games with leaderboards, 3D games, puzzles and community-made games.", ["/games", "/api/arcade", "/api/games", "/api/custom-games"], [], ["survivors", "drift", "ninja", "hook"]),
    _f("chess", "Chess", "♟️", "Play", "Play full-rules chess against a bot or a friend.", ["/chess", "/api/chess"]),
    _f("ludo", "Ludo", "🎲", "Play", "Race your tokens home in Ludo — against bots or friends, 2 to 4 players.", ["/ludo", "/api/ludo"]),
    _f("apps", "Apps", "🧰", "Tools & fun", "Handy tools: converters, graphing, text and image tools, timers, study helpers and more.", ["/apps", "/api/apps"], [], ["pixel", "beat", "qr", "pomodoro", "notes", "calc", "speed", "tts", "weather", "image", "graph", "meme", "sound", "booth", "tier", "imgsq", "pdfm"]),
    _f("translator", "Translator", "🌐", "Tools & fun", "Translate short messages between 19 languages.", ["/api/apps/translate"]),
    _f("gacha", "Gacha Collection", "🎰", "Tools & fun", "Collect neon creatures with BC Coins (a game with published odds and daily limits).", ["/api/gacha"]),
    _f("stocks", "Stock Market", "📊", "Tools & fun", "A pretend market of made-up companies, played with BC Coins.", ["/api/stocks"]),
    _f("rooms", "Room Decorator", "🏠", "Tools & fun", "Decorate your own room and visit your friends' rooms.", ["/api/room"], [], ["room"]),
    _f("bottles", "Message in a Bottle", "🍾", "Community", "Send and find short, kind, anonymous messages (every one is checked by an admin first).", ["/api/bottle"]),
    _f("gallery", "Gallery", "🖼️", "Community", "Share pictures and art with the community (approved by an admin first).", ["/gallery", "/api/gallery"]),
    _f("leaderboards", "Leaderboards", "🏆", "Community", "See the richest users and the top scores.", ["/leaderboard", "/api/leaderboard"]),
    _f("engagement", "Quests, Avatar & Pet", "🏅", "Community", "Daily quests, trophies, site themes, an avatar studio and a virtual pet.", ["/engage", "/api/engage", "/api/avatar", "/api/pet"]),
    _f("os", "BC OS", "🖥️", "Tools & fun", "A desktop-style experience inside your browser.", ["/os"], ["pass_os"]),
    _f("assistant", "Built-in Assistant", "🤖", "Smart helpers", "A helper that answers questions and can be taught by the admin — no outside service needed.", ["/api/ai"]),
    _f("public_ai", "AI Chat", "🧠", "Smart helpers", "Chat with an AI using your own key, or run a small AI on your own computer.", ["/ai", "/api/publicai"]),
    _f("price_protection", "Price protection", "🛡️", "Tools & fun", "If something you bought gets cheaper soon after, you get the difference back.", [], [], [], "preview"),
]
REG = {f["id"]: f for f in REGISTRY}
_PREFIX = sorted([(p, f["id"]) for f in REGISTRY for p in f["paths"]], key=lambda t: -len(t[0]))
EXEMPT = ("/static", "/admin", "/api/admin", "/api/rollout", "/socket.io", "/service-worker.js", "/manifest.json", "/login", "/signup", "/api/login", "/api/signup", "/api/captcha", "/api/temp-account")
APP_FEATURE = {a: f["id"] for f in REGISTRY for a in f["apps"]}


def _now(): return datetime.now(timezone.utc)
def _store(): return db.data.setdefault("rollout", {})


def default_state(fid): return REG[fid]["default"] or ("live" if os.environ.get("ROLLOUT_DEFAULT", "off").lower() == "live" else "off")


def cfg(fid):
    c = _store().get(fid) or {}
    return {"state": c.get("state") or default_state(fid), "audience": c.get("audience", "all"), "beta_users": c.get("beta_users", []), "beta_percent": int(c.get("beta_percent", 0)), "go_live_at": c.get("go_live_at"), "announce": c.get("announce", True), "updated_at": c.get("updated_at"), "updated_by": c.get("updated_by")}


def _set(fid, **kw):
    c = _store().setdefault(fid, {}); c.update(kw); c["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try: u = current_user()
    except RuntimeError: u = None
    c["updated_by"] = u["username"] if u else "schedule"


def _tier(u): return None if not u else ("minor" if u.get("age_tier") == "minor" else "adult")


def _aud_ok(c, u):
    a = c["audience"]
    if a == "all": return True
    t = _tier(u)
    return (a == "adults" and t == "adult") or (a == "teens" and t == "minor")


def _bucket(fid, name): return int(hashlib.sha1((fid + ":" + name).encode()).hexdigest()[:8], 16) % 100


def visible(fid, u=None):
    if fid not in REG: return True
    u = u if u is not None else current_user()
    if u and u.get("role") == "admin": return True
    c = cfg(fid); s = c["state"]
    if s in ("off", "preview", "retired") or not _aud_ok(c, u): return False
    if s == "live": return True
    return bool(u) and (u["username"] in c["beta_users"] or _bucket(fid, u["username"]) < c["beta_percent"])   # beta


def public_live(fid, u=None):
    """For the About page: only what is genuinely live for this viewer (never beta/preview, even to admins)."""
    c = cfg(fid); return c["state"] == "live" and _aud_ok(c, u if u is not None else current_user())


_last = [0.0]


def sweep(force=False):
    """Scheduled go-lives happen here (checked at most every 15 s)."""
    if not force and time.time() - _last[0] < 15: return
    _last[0] = time.time(); changed = False
    for fid, c in list(_store().items()):
        t = c.get("go_live_at")
        if t and fid in REG:
            try: due = datetime.fromisoformat(t.replace("Z", "+00:00")) <= _now()
            except ValueError: c["go_live_at"] = None; continue
            if due: _go_live(fid, scheduled=True); changed = True
    if changed: db.save()


def _go_live(fid, scheduled=False):
    c = cfg(fid); _set(fid, state="live", go_live_at=None); f = REG[fid]
    audit.log("rollout.live", fid, "scheduled" if scheduled else "manual", by="schedule" if scheduled else None)
    if c["announce"]:
        from modules.hub import add_news; link = next((p for p in f["paths"] if not p.startswith("/api")), None)
        add_news("feature", f"🚀 Now live: {f['name']}", f["blurb"], link=link, auto=True)


def _feature_of(path):
    for p, fid in _PREFIX:
        if path == p or path.startswith(p + "/"): return fid
    return None


@rollout_bp.before_app_request
def gate():
    path = request.path
    if path.startswith(EXEMPT): return None
    sweep(); fid = _feature_of(path)
    if not fid or visible(fid): return None
    f = REG[fid]
    if path.startswith("/api/") or request.is_json: return jsonify({"error": f"{f['name']} isn't available yet.", "feature": fid, "unavailable": True}), 403
    return render_template("coming_soon.html", feature=f), 404


@rollout_bp.app_context_processor
def ctx():
    if "feat_vis" not in g: g.feat_vis = {fid for fid in REG if visible(fid)}
    return {"has_feature": lambda fid: fid in g.feat_vis, "visible_features": sorted(g.feat_vis), "about_groups": _about_groups}


def _about_groups():
    u = current_user(); out = []
    for gname in GROUPS:
        items = [f for f in REGISTRY if f["group"] == gname and public_live(f["id"], u)]
        if items: out.append({"group": gname, "items": [{"name": f["name"], "icon": f["icon"], "blurb": f["blurb"]} for f in items]})
    return out


@rollout_bp.route("/api/rollout/visible")
def visible_api():
    return jsonify({"features": sorted(fid for fid in REG if visible(fid))})


# ---------------- retire = refund what people paid ----------------
def _paid_from_ledger(u, reason):
    for e in reversed(db.data["coin_ledger"][-30000:]):
        if e["username"] == u["username"] and e["reason"] == reason and e["amount"] < 0: return -e["amount"]
    return None


def _plan(fid):
    from modules import arcade, engage
    f = REG[fid]; plan = {}   # username -> {"amount", "items": [..]}
    def add(u, amount, label, undo):
        p = plan.setdefault(u["username"], {"amount": 0, "items": [], "undo": []}); p["amount"] += amount; p["items"].append(label); p["undo"].append(undo)
    cat = arcade._item_cfg(); unlock_ids = [k for k, v in cat.items() if v[2] in f["apps"]] if isinstance(next(iter(cat.values()), None), (tuple, list)) else [k for k, v in cat.items() if v.get("app") in f["apps"]]
    for u in db.data["users"].values():
        for pid in f["passes"]:
            e = (u.get("inventory") or {}).get(pid)
            if not e: continue
            exp = e.get("expires_at")
            if exp and datetime.fromisoformat(exp) <= _now(): continue
            rec = next((p for p in reversed(db.data["pass_purchases"]) if p["user"] == u["username"] and p["item_id"] == pid and not p["refunded"]), None)
            price = rec["price"] if rec else (db.data["marketplace_items"].get(pid) or {}).get("price", 0)
            add(u, price, db.data["marketplace_items"].get(pid, {}).get("name", pid), lambda u=u, pid=pid: (u.get("inventory") or {}).pop(pid, None))
        for k in unlock_ids:
            if k in u.get("app_unlocks", []):
                it = cat[k]; name = it[0] if isinstance(it, (tuple, list)) else it["name"]; price = _paid_from_ledger(u, f"Unlocked: {name}") or (it[1] if isinstance(it, (tuple, list)) else it["price"])
                add(u, price, name, lambda u=u, k=k: u["app_unlocks"].remove(k))
        if fid == "engagement":
            for k in list(u.get("themes_owned", [])):
                if k in engage.THEMES: add(u, _paid_from_ledger(u, f"Theme: {engage.THEMES[k]['name']}") or 0, "Theme: " + engage.THEMES[k]["name"], lambda u=u, k=k: (u["themes_owned"].remove(k), u.__setitem__("theme", None) if u.get("theme") == k else None))
            for k in list(u.get("avatar_items", [])):
                if k in engage.AV: add(u, _paid_from_ledger(u, f"Avatar item: {engage.AV[k]['name']}") or 0, "Avatar: " + engage.AV[k]["name"], lambda u=u, k=k: (u["avatar_items"].remove(k), u.pop("avatar", None)))
            p = u.get("pet")
            if p:
                for h in list(p.get("hats", [])):
                    if h in engage.HATS: add(u, _paid_from_ledger(u, f"Pet hat: {engage.HATS[h][0]}") or 0, "Pet hat: " + engage.HATS[h][0], lambda p=p, h=h: (p["hats"].remove(h), p.__setitem__("hat", None) if p.get("hat") == h else None))
        if fid == "stocks":
            for sym, pos in list((u.get("stocks") or {}).items()): add(u, int(round(pos.get("cost", 0))), f"Stock position {sym} (what you invested)", lambda u=u, sym=sym: u["stocks"].pop(sym, None))
    return {k: v for k, v in plan.items() if v["amount"] > 0 or v["items"]}


@rollout_bp.route("/api/admin/rollout")
@admin_required
def admin_list():
    sweep(True); rows = []
    for f in REGISTRY:
        c = cfg(f["id"]); rows.append({**{k: f[k] for k in ("id", "name", "icon", "group", "blurb")}, **c, "has_paths": bool(f["paths"]), "paid": bool(f["passes"] or f["apps"] or f["id"] in ("engagement", "stocks"))})
    return jsonify({"features": rows, "groups": GROUPS, "default_mode": os.environ.get("ROLLOUT_DEFAULT", "off").lower(), "log": [r for r in reversed(db.data.get("admin_audit", [])) if r["action"].startswith("rollout.")][:40]})


@rollout_bp.route("/api/admin/rollout/<fid>", methods=["PUT"])
@admin_required
def admin_set(fid):
    if fid not in REG: return jsonify({"error": "Unknown feature."}), 404
    d = request.get_json(force=True, silent=True) or {}; c = cfg(fid)
    if c["state"] == "retired" and d.get("state") not in (None, "off", "preview"): return jsonify({"error": "A retired feature must be set to Off or Admin preview first."}), 400
    state = d.get("state", c["state"])
    if state not in ("off", "preview", "beta", "live"): return jsonify({"error": "State must be off, preview, beta or live."}), 400
    aud = d.get("audience", c["audience"])
    if aud not in ("all", "adults", "teens"): return jsonify({"error": "Audience must be all, adults or teens."}), 400
    try: pct = max(0, min(100, int(d.get("beta_percent", c["beta_percent"]))))
    except (TypeError, ValueError): return jsonify({"error": "Beta % must be a number."}), 400
    users = d.get("beta_users", c["beta_users"]); users = [str(x).strip() for x in (users.split(",") if isinstance(users, str) else users) if str(x).strip()][:200]
    when = d.get("go_live_at", c["go_live_at"]) or None
    if when:
        try:
            if datetime.fromisoformat(when.replace("Z", "+00:00")).tzinfo is None: return jsonify({"error": "Include a time zone in the schedule."}), 400
        except ValueError: return jsonify({"error": "That schedule date isn't valid."}), 400
    ann = bool(d.get("announce", c["announce"])); was = c["state"]
    _set(fid, state=state if state != "live" or was == "live" else was, audience=aud, beta_users=users, beta_percent=pct, go_live_at=when, announce=ann)
    if state == "live" and was != "live": _go_live(fid)
    elif state != was:
        _set(fid, state=state, go_live_at=when if state != "live" else None); audit.log("rollout." + state, fid, f"was {was}")
        if was == "live" and state in ("off", "preview") and d.get("announce_pause"):
            from modules.hub import add_news; add_news("feature", f"🛠 {REG[fid]['name']} is paused for now", "We've taken it offline for a bit. Everything you bought is kept safe and will be there when it returns.", auto=True)
    else: audit.log("rollout.edit", fid, f"audience={aud} beta={pct}% users={len(users)} schedule={when or '-'}")
    db.save(); return jsonify({"success": True, "feature": cfg(fid)})


@rollout_bp.route("/api/admin/rollout/<fid>/retire-preview")
@admin_required
def retire_preview(fid):
    if fid not in REG: return jsonify({"error": "Unknown feature."}), 404
    plan = _plan(fid); return jsonify({"people": len(plan), "total": sum(p["amount"] for p in plan.values()), "sample": [{"user": u, **{k: p[k] for k in ("amount", "items")}} for u, p in list(plan.items())[:15]],
                                       "note": "Gacha pulls, in-game items already used, and community-book purchases are not refunded." if fid in ("gacha", "games", "bookstore") else ""})


@rollout_bp.route("/api/admin/rollout/<fid>/retire", methods=["POST"])
@admin_required
def retire(fid):
    if fid not in REG: return jsonify({"error": "Unknown feature."}), 404
    if (request.get_json(force=True, silent=True) or {}).get("confirm") != fid: return jsonify({"error": "Type the feature id to confirm."}), 400
    plan = _plan(fid); total = 0
    with db._lock:
        for name, p in plan.items():
            for undo in p["undo"]: undo()
            if p["amount"] > 0: db.add_coins(name, p["amount"], f"Refund: {REG[fid]['name']} was retired"); total += p["amount"]
        _set(fid, state="retired", go_live_at=None)
    audit.log("rollout.retired", fid, f"{len(plan)} people refunded {total} coins")
    from modules.hub import add_news; add_news("feature", f"🧹 {REG[fid]['name']} has been retired", f"It's gone for good. Everyone who paid for it was refunded automatically ({total} BC Coins in total).", auto=True)
    db.save(); return jsonify({"success": True, "people": len(plan), "total": total})


@rollout_bp.route("/api/admin/rollout/bulk", methods=["POST"])
@admin_required
def bulk():
    d = request.get_json(force=True, silent=True) or {}; ids = d.get("ids") or []; state = d.get("state")
    if state not in ("off", "preview", "live") or not all(i in REG for i in ids): return jsonify({"error": "Pick features and a state (off, preview or live)."}), 400
    n = 0
    for fid in ids:
        if cfg(fid)["state"] == "retired": continue
        if state == "live" and cfg(fid)["state"] != "live": _go_live(fid)
        elif state != cfg(fid)["state"]: _set(fid, state=state); audit.log("rollout." + state, fid, "bulk")
        n += 1
    db.save(); return jsonify({"success": True, "changed": n})
