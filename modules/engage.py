"""Engagement: achievements (trophy case), daily quests + chest, purchasable site themes, avatar & banner studio, virtual pet, community game submissions.
Everything is paid in BC Coins (no cash value). Rewards are small, one-time or capped, and prices are admin-editable (price changes post to the news feed)."""
import random, re, secrets, time, uuid
from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.utils import login_required, admin_required, current_user

engage_bp = Blueprint("engage", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_now = lambda: datetime.now(timezone.utc)
_today = lambda: _now().strftime("%Y-%m-%d")
_iso = lambda: _now().isoformat()


def _cat(): return db.data["app_catalog"].setdefault("engage", {"themes": {}, "avatar": {}, "pet": {}, "ach": {}})


def _price(kind, key, default):
    try: return max(0, int(_cat().get(kind, {}).get(key, default)))
    except (TypeError, ValueError): return default


def _full(u):
    if not u or u.get("is_temp"): return False
    return True


def bump(u, key, n=1):
    """Count an activity (lifetime + today). Called by other modules and by /api/engage/event."""
    try:
        c = u.setdefault("counts", {}); c[key] = c.get(key, 0) + n
        d = u.setdefault("daily_stats", {"date": _today(), "counts": {}})
        if d["date"] != _today(): d["date"], d["counts"] = _today(), {}
        d["counts"][key] = d["counts"].get(key, 0) + n
        if key in ("recorded", "ran_code", "exported_beat"): d["counts"]["create_any"] = d["counts"].get("create_any", 0) + n
        if key == "pet_fed" or key == "pet_played": d["counts"]["pet_care"] = d["counts"].get("pet_care", 0) + n
    except Exception: pass


def _today_counts(u):
    d = u.get("daily_stats") or {}; return d.get("counts", {}) if d.get("date") == _today() else {}


# ====================== achievements ======================
HUBS = ["visit_streaming", "visit_videos", "visit_music", "visit_reading", "visit_bookstore", "visit_creator", "visit_devlab", "visit_games", "visit_apps", "visit_gallery", "visit_news"]
EVENTS = set(HUBS) | {"watched_video", "read_book", "recorded", "exported_beat", "ran_code", "played_music"}
A = lambda i, n, ic, d, r, f: (i, n, ic, d, r, f)
cnt = lambda u, k: (u.get("counts") or {}).get(k, 0)
visited = lambda u: sum(1 for h in HUBS if cnt(u, h) > 0)
ACH = [
    A("explorer", "Explorer", "🧭", "Visit 5 different hubs", 10, lambda u: (visited(u) >= 5, f"{min(visited(u), 5)}/5")),
    A("globetrotter", "Globetrotter", "🌍", "Visit every hub", 25, lambda u: (visited(u) >= len(HUBS), f"{visited(u)}/{len(HUBS)}")),
    A("night_owl", "Night Owl", "🦉", "Watch a video and open 2 books", 25, lambda u: (cnt(u, "watched_video") >= 1 and cnt(u, "read_book") >= 2, f"{min(cnt(u, 'read_book'), 2)}/2 books")),
    A("listener", "Listener", "🎧", "Play a song or radio station", 10, lambda u: (cnt(u, "played_music") >= 1, "")),
    A("multitasker", "Multitasker", "🎬", "Record a clip in Creator Studio", 25, lambda u: (cnt(u, "recorded") >= 1, "")),
    A("producer", "Producer", "🎹", "Export a beat from Beat Studio", 25, lambda u: (cnt(u, "exported_beat") >= 1, "")),
    A("coder", "Coder", "💻", "Run code in DevLab", 15, lambda u: (cnt(u, "ran_code") >= 1, "")),
    A("gamer", "Gamer", "🎮", "Finish an arcade run", 15, lambda u: (u["username"] in {n for g in db.data["arcade_scores"].values() for n in g}, "")),
    A("champion", "Champion", "🏆", "Hold #1 on any arcade leaderboard", 50, lambda u: (any(g and max(g, key=lambda k: g[k]["best"]) == u["username"] and g[u["username"]]["best"] > 0 for g in db.data["arcade_scores"].values()), "")),
    A("quiz_master", "Quiz Master", "🧠", "Win a trivia round", 25, lambda u: (cnt(u, "trivia_win") >= 1, "")),
    A("streaker", "Streaker", "🔥", "Reach a 7-day login streak", 25, lambda u: ((u.get("daily") or {}).get("streak", 0) >= 7, f"{min((u.get('daily') or {}).get('streak', 0), 7)}/7")),
    A("rich", "Coin Collector", "🪙", "Hold 1000 BC Coins", 25, lambda u: (u.get("bc_coins", 0) >= 1000, "")),
    A("generous", "Generous", "🎁", "Send a gift to a friend", 15, lambda u: (any(t["from"] == u["username"] and t["status"] == "completed" for t in db.data["coin_transfers"]), "")),
    A("collector", "Pass Collector", "⭐", "Own 3 different passes over time", 25, lambda u: (len({p["item_id"] for p in db.data["pass_purchases"] if p["user"] == u["username"]}) >= 3, "")),
    A("seller", "Author", "📚", "Sell a book in the Book Store", 50, lambda u: (any(s["seller"] == u["username"] for s in db.data["store_sales"]), "")),
    A("artist", "Artist", "🖼️", "Get a piece approved in the Gallery", 25, lambda u: (any(g["owner"] == u["username"] and g["status"] == "approved" for g in db.data["gallery"]), "")),
    A("commenter", "Commenter", "💬", "Comment on a BC Videos video", 10, lambda u: (cnt(u, "bcv_comment") >= 1, "")),
    A("pet_owner", "Pet Parent", "🐾", "Adopt a virtual pet", 15, lambda u: (bool(u.get("pet")), "")),
    A("stylist", "Stylist", "🎨", "Save your avatar", 10, lambda u: (bool(u.get("avatar")), "")),
    A("quest_master", "Quest Master", "🗡️", "Open 7 daily chests", 50, lambda u: (cnt(u, "chests") >= 7, f"{min(cnt(u, 'chests'), 7)}/7")),
    A("os_user", "Power User", "🖥️", "Unlock BC OS", 25, lambda u: ("pass_os" in (u.get("inventory") or {}), "")),
]


def ach_list(u):
    out = []; done = u.get("achievements") or {}
    for i, n, ic, d, r, f in ACH:
        ok, prog = f(u); out.append({"id": i, "name": n, "icon": ic, "description": d, "reward": _price("ach", i, r), "unlocked": i in done, "ready": ok and i not in done, "progress": prog, "at": done.get(i)})
    return out


def check(u):
    """Award any achievements that are now complete. Returns the newly unlocked ones."""
    new = []; done = u.setdefault("achievements", {})
    for a in ach_list(u):
        if a["ready"]:
            done[a["id"]] = _iso(); db.add_coins(u["username"], a["reward"], f"Achievement: {a['name']}"); new.append({"id": a["id"], "name": a["name"], "icon": a["icon"], "reward": a["reward"]})
    if new: db.save()
    return new


@engage_bp.route("/engage")
def engage_page(): return render_template("engage.html", user=current_user())


@engage_bp.route("/api/engage/event", methods=["POST"])
def event():
    u = current_user()
    if not _full(u) or not db.feature_enabled("engagement"): return jsonify({"new": []})
    k = _body().get("key"); last = u.setdefault("event_last", {}); now = time.time()
    if k in HUBS:
        if cnt(u, k) == 0 or (k == "visit_news" and not _today_counts(u).get("visit_news")): bump(u, k)   # first visit ever; the News page also counts once per day for quests
    elif k in EVENTS and now - last.get(k, 0) >= 20: last[k] = now; bump(u, k)
    return jsonify({"new": check(u)})


@engage_bp.route("/api/engage/achievements")
@login_required
def achievements():
    u = current_user(); new = check(u) if _full(u) else []; lst = ach_list(u); return jsonify({"achievements": lst, "unlocked": sum(1 for a in lst if a["unlocked"]), "total": len(lst), "new": new, "badges": u.get("badges", [])})


# ====================== daily quests + chest ======================
POOL = [("arcade", "Finish 1 arcade run", "arcade_run", 1), ("trivia", "Win a trivia round", "trivia_win", 1), ("music", "Play a song or station", "played_music", 1), ("video", "Watch a video or film", "watched_video", 1), ("read", "Open a book", "read_book", 1),
        ("word", "Look up a word in the dictionary app", "wotd", 1), ("todo", "Tick off a to-do task", "todo_done", 1), ("comment", "Comment on a BC Videos video", "bcv_comment", 1), ("daily", "Claim your daily reward", "daily_claim", 1),
        ("pet", "Feed or play with your pet", "pet_care", 1), ("create", "Record a clip, make a beat or run code", "create_any", 1), ("news", "Visit the News page", "visit_news", 1)]
QUEST_REWARD = 3


def _quests(u):
    rng = random.Random(f"{u['username']}:{_today()}"); picks = rng.sample(POOL, 3); st = u.get("quest_state")
    if not st or st.get("date") != _today(): st = u["quest_state"] = {"date": _today(), "claimed": [], "chest": False}
    c = _today_counts(u)
    return [{"id": p[0], "text": p[1], "key": p[2], "target": p[3], "progress": min(c.get(p[2], 0), p[3]), "done": c.get(p[2], 0) >= p[3], "claimed": p[0] in st["claimed"]} for p in picks], st


@engage_bp.route("/api/engage/quests")
@login_required
def quests():
    u = current_user()
    if not _full(u): return jsonify({"error": "Guests can't do quests."}), 403
    q, st = _quests(u); return jsonify({"quests": q, "reward_each": QUEST_REWARD, "chest_ready": all(x["claimed"] for x in q) and not st["chest"], "chest_opened": st["chest"], "chests_total": cnt(u, "chests")})


@engage_bp.route("/api/engage/quests/<qid>/claim", methods=["POST"])
@login_required
def quest_claim(qid):
    u = current_user()
    if not _full(u): return jsonify({"error": "Guests can't do quests."}), 403
    q, st = _quests(u); x = next((i for i in q if i["id"] == qid), None)
    if not x: return jsonify({"error": "That isn't one of today's quests."}), 404
    if x["claimed"]: return jsonify({"error": "Already claimed."}), 400
    if not x["done"]: return jsonify({"error": "Not finished yet."}), 400
    st["claimed"].append(qid); db.add_coins(u["username"], QUEST_REWARD, f"Quest: {x['text']}"); db.save(); return jsonify({"success": True, "reward": QUEST_REWARD, "new_balance": u["bc_coins"], "chest_ready": len(st["claimed"]) == 3})


@engage_bp.route("/api/engage/chest", methods=["POST"])
@login_required
def chest():
    u = current_user()
    if not _full(u): return jsonify({"error": "Guests can't do quests."}), 403
    q, st = _quests(u)
    if st["chest"]: return jsonify({"error": "You already opened today's chest."}), 400
    if len(st["claimed"]) < 3: return jsonify({"error": "Finish all 3 quests first."}), 400
    r = secrets.randbelow(100); note = ""
    if r < 60: coins = 15 + secrets.randbelow(21)
    elif r < 85: coins = 40 + secrets.randbelow(21)
    elif r < 95:
        e = (u.get("inventory") or {}).get("pass_ent")
        if e and (e.get("expires_at") is None or datetime.fromisoformat(e["expires_at"]) > _now()): coins = 40
        else: coins = 0; u.setdefault("inventory", {})["pass_ent"] = {"expires_at": (_now() + timedelta(days=1)).isoformat(), "purchased_at": _iso(), "granted_by_chest": True}; note = "1-day Entertainment Pass (TV + Movies)!"
    else: coins = 80
    if coins: db.add_coins(u["username"], coins, "Daily chest"); note = note or f"{coins} BC Coins"
    st["chest"] = True; bump(u, "chests"); db.save(); return jsonify({"success": True, "coins": coins, "prize": note, "new_balance": u["bc_coins"], "new": check(u)})


# ====================== themes ======================
T = lambda n, p, v, bg=None, ic="🎨": {"name": n, "price": p, "vars": v, "bg": bg, "icon": ic}
THEMES = {
    "neon_city": T("Cyberpunk Neon", 200, {"--cyan": "#ff3dbb", "--cyan-dim": "rgba(255,61,187,.4)", "--magenta": "#4cf3ff", "--void": "#0a0212", "--panel": "#160a24", "--glass": "rgba(22,8,36,.8)", "--line": "rgba(255,61,187,.25)"}, "linear-gradient(rgba(10,2,18,.55),rgba(10,2,18,.75)),radial-gradient(circle at 20% 0%,#3a0a5e,transparent 55%)", "🌆"),
    "retro95": T("Retro Windows 95", 300, {"--cyan": "#000080", "--cyan-dim": "rgba(0,0,128,.4)", "--magenta": "#008080", "--void": "#008080", "--panel": "#c0c0c0", "--glass": "#c0c0c0", "--line": "#ffffff", "--text": "#000000", "--text-dim": "#404040", "--gold": "#800000", "--glow": "none", "--r": "0px", "--fd": "'Courier New',monospace", "--fb": "'Courier New',monospace"}, "#008080", "💾"),
    "lofi": T("Cozy Lo-Fi", 250, {"--cyan": "#ffb26b", "--cyan-dim": "rgba(255,178,107,.4)", "--magenta": "#d98cb3", "--void": "#1d1a24", "--panel": "#2a2433", "--glass": "rgba(42,36,51,.82)", "--line": "rgba(255,178,107,.2)", "--text": "#f4e9dc", "--text-dim": "#b8a9a0"}, "linear-gradient(rgba(29,26,36,.6),rgba(29,26,36,.8)),radial-gradient(circle at 80% 0%,#4a3560,transparent 50%)", "☕"),
    "matrix": T("Matrix Terminal", 300, {"--cyan": "#39ff14", "--cyan-dim": "rgba(57,255,20,.4)", "--magenta": "#00cc66", "--void": "#000000", "--panel": "#001a00", "--glass": "rgba(0,18,0,.85)", "--line": "rgba(57,255,20,.3)", "--text": "#b6ffb0", "--text-dim": "#4aa84a", "--fd": "'JetBrains Mono',monospace", "--fb": "'JetBrains Mono',monospace"}, "#000", "🧬"),
    "synthwave": T("Sunset Synthwave", 250, {"--cyan": "#ffd166", "--cyan-dim": "rgba(255,209,102,.4)", "--magenta": "#ff3dbb", "--void": "#1a0b2e", "--panel": "#2d1458", "--glass": "rgba(45,20,88,.8)", "--line": "rgba(255,61,187,.3)"}, "linear-gradient(180deg,#1a0b2e,#5b1a6b 55%,#ff6a3d 100%)", "🌅"),
    "aurora": T("Arctic Aurora", 300, {"--cyan": "#7df9ff", "--cyan-dim": "rgba(125,249,255,.4)", "--magenta": "#a78bfa", "--void": "#04121f", "--panel": "#0a2236", "--glass": "rgba(10,34,54,.8)", "--line": "rgba(125,249,255,.22)"}, "linear-gradient(rgba(4,18,31,.55),rgba(4,18,31,.75)),radial-gradient(circle at 70% 0%,#0f6f6a,transparent 55%)", "❄️"),
}


def _themes(u):
    own = set(u.get("themes_owned", [])) if u else set(); return [{"id": k, "name": v["name"], "icon": v["icon"], "price": _price("themes", k, v["price"]), "owned": k in own, "equipped": bool(u) and u.get("theme") == k, "vars": v["vars"], "bg": v["bg"]} for k, v in THEMES.items()]


@engage_bp.route("/api/engage/themes")
def themes_list(): return jsonify({"themes": _themes(current_user())})


@engage_bp.route("/api/me/theme")
def my_theme():
    u = current_user(); t = THEMES.get((u or {}).get("theme")) if u else None
    return jsonify({"id": u.get("theme") if t else None, "vars": t["vars"] if t else None, "bg": t["bg"] if t else None})


@engage_bp.route("/api/engage/themes/buy", methods=["POST"])
@login_required
def theme_buy():
    u = current_user(); k = _body().get("id")
    if k not in THEMES: return jsonify({"error": "Unknown theme."}), 404
    if not _full(u): return jsonify({"error": "Sign up for a full account to unlock themes."}), 403
    if k in u.get("themes_owned", []): return jsonify({"error": "You already own this theme."}), 400
    p = _price("themes", k, THEMES[k]["price"])
    if u.get("bc_coins", 0) < p: return jsonify({"error": f"That costs {p} BC Coins."}), 400
    db.add_coins(u["username"], -p, f"Theme: {THEMES[k]['name']}"); u.setdefault("themes_owned", []).append(k); db.save(); return jsonify({"success": True, "new_balance": u["bc_coins"]})


@engage_bp.route("/api/engage/themes/equip", methods=["POST"])
@login_required
def theme_equip():
    u = current_user(); k = _body().get("id")
    if k is None: u.pop("theme", None)
    elif k in u.get("themes_owned", []) and k in THEMES: u["theme"] = k
    else: return jsonify({"error": "You don't own that theme."}), 400
    db.save(); return jsonify({"success": True})


# ====================== avatar & banner studio ======================
def _items():
    L = []; add = lambda slot, rows: L.extend((f"{slot}:{i}", slot, n, p) for i, n, p in rows)
    add("skin", [("s1", "Light", 0), ("s2", "Fair", 0), ("s3", "Tan", 0), ("s4", "Brown", 0), ("s5", "Deep", 0), ("s6", "Alien green", 0)])
    add("hair", [("h0", "Bald", 0), ("h1", "Short", 0), ("h2", "Long", 0), ("h3", "Spiky", 0), ("h4", "Curly", 0), ("h5", "Buzz", 0)])
    add("eyes", [("e1", "Normal", 0), ("e2", "Happy", 0), ("e3", "Cool", 0), ("e4", "Laser eyes", 500)])
    add("glasses", [("g0", "None", 0), ("g1", "Round glasses", 20), ("g2", "Shades", 40), ("g3", "Neon visor", 150)])
    add("outfit", [("o1", "T-shirt", 0), ("o2", "Hoodie", 30), ("o3", "Suit", 60), ("o4", "Cyber jacket", 150), ("o5", "Space suit", 250)])
    add("hat", [("t0", "None", 0), ("t1", "Cap", 30), ("t2", "Wizard hat", 80), ("t3", "Headphones", 60), ("t4", "Halo", 300), ("t5", "Golden crown", 500)])
    add("bg", [("b1", "Plain", 0), ("b2", "Gradient", 40), ("b3", "Starfield", 80), ("b4", "Animated aurora", 500), ("b5", "Matrix rain", 500)])
    add("banner", [("n1", "Default", 0), ("n2", "Sunset", 50), ("n3", "Circuit", 80), ("n4", "Galaxy", 150), ("n5", "Gold foil", 300)])
    return {i: {"slot": s, "name": n, "price": p} for i, s, n, p in L}


AV = _items(); HAIRC = ["#2b1b12", "#6b3e1f", "#c28a3a", "#e8d07a", "#a62b2b", "#4a4a4a", "#1b6fb8", "#b83fb0"]
DEFAULT_AV = {"skin": "s1", "hair": "h1", "hairColor": HAIRC[0], "eyes": "e1", "glasses": "g0", "outfit": "o1", "hat": "t0", "bg": "b1", "banner": "n1"}
SLOTS = ["skin", "hair", "eyes", "glasses", "outfit", "hat", "bg", "banner"]


def _av_rows(u):
    own = set(u.get("avatar_items", [])) if u else set(); return [{"id": k, "slot": v["slot"], "name": v["name"], "price": _price("avatar", k, v["price"]), "owned": _price("avatar", k, v["price"]) == 0 or k in own} for k, v in AV.items()]


@engage_bp.route("/api/avatar/catalog")
def av_catalog(): u = current_user(); return jsonify({"items": _av_rows(u), "hair_colors": HAIRC, "mine": (u or {}).get("avatar") or DEFAULT_AV})


@engage_bp.route("/api/avatar/buy", methods=["POST"])
@login_required
def av_buy():
    u = current_user(); k = _body().get("item")
    if k not in AV: return jsonify({"error": "Unknown item."}), 404
    if not _full(u): return jsonify({"error": "Sign up for a full account to buy items."}), 403
    p = _price("avatar", k, AV[k]["price"])
    if p == 0 or k in u.get("avatar_items", []): return jsonify({"error": "You already have this."}), 400
    if u.get("bc_coins", 0) < p: return jsonify({"error": f"That costs {p} BC Coins."}), 400
    db.add_coins(u["username"], -p, f"Avatar item: {AV[k]['name']}"); u.setdefault("avatar_items", []).append(k); db.save(); return jsonify({"success": True, "new_balance": u["bc_coins"]})


@engage_bp.route("/api/avatar/save", methods=["POST"])
@login_required
def av_save():
    u = current_user(); d = _body(); cfg = {}; own = set(u.get("avatar_items", []))
    if not _full(u): return jsonify({"error": "Sign up for a full account to save an avatar."}), 403
    for s in SLOTS:
        v = d.get(s, DEFAULT_AV[s]); key = f"{s}:{v}"
        if key not in AV: return jsonify({"error": f"Invalid {s}."}), 400
        if _price("avatar", key, AV[key]["price"]) > 0 and key not in own: return jsonify({"error": f"You don't own “{AV[key]['name']}” yet."}), 400
        cfg[s] = v
    hc = d.get("hairColor", DEFAULT_AV["hairColor"])
    if hc not in HAIRC: return jsonify({"error": "Invalid hair colour."}), 400
    cfg["hairColor"] = hc; u["avatar"] = cfg; db.save(); return jsonify({"success": True, "new": check(u)})


@engage_bp.route("/api/avatar/batch")
def av_batch():
    names = [n for n in (request.args.get("u") or "").split(",") if n][:30]; return jsonify({"avatars": {n: db.data["users"][n].get("avatar") for n in names if n in db.data["users"] and db.data["users"][n].get("avatar") and not db.data["users"][n].get("hide_leaderboard")}})


# ====================== virtual pet ======================
SPECIES = {"blob": ("Pixel Blob", "🟣", 0), "cat": ("Cyber-Cat", "🐱", 100), "robot": ("Robo-Pup", "🤖", 150), "dragon": ("Baby Dragon", "🐉", 200)}
FOODS = {"snack": ("Snack", "🍪", 5, 25, 5), "meal": ("Hearty meal", "🍲", 10, 50, 10), "treat": ("Tasty treat", "🍰", 15, 15, 25)}
HATS = {"party": ("Party hat", "🎉", 20), "shades": ("Sunglasses", "😎", 30), "wizard": ("Wizard hat", "🧙", 40), "crown": ("Crown", "👑", 80), "halo": ("Halo", "😇", 100)}
PLAY_CD, SLEEP_CD = 600, 14400


def _pstate(p):
    now = time.time(); h = max(0, (now - p["updated"]) / 3600); p["full"] = max(0, p["full"] - 4 * h); p["happy"] = max(0, p["happy"] - 3 * h); p["energy"] = max(0, p["energy"] - 2 * h); p["updated"] = now


def _pout(p):
    mood = "sad" if p["happy"] < 30 or p["full"] < 15 else "hungry" if p["full"] < 30 else "tired" if p["energy"] < 20 else "happy" if p["happy"] >= 70 else "okay"
    now = time.time(); sp = SPECIES[p["species"]]
    return {"name": p["name"], "species": p["species"], "species_name": sp[0], "emoji": sp[1], "full": round(p["full"]), "happy": round(p["happy"]), "energy": round(p["energy"]), "mood": mood, "hat": p.get("hat"), "hat_emoji": HATS[p["hat"]][1] if p.get("hat") in HATS else None,
            "hats_owned": p.get("hats", []), "streak": p.get("streak", 0), "badge": bool(p.get("badge")), "play_in": max(0, int(p.get("play_at", 0) + PLAY_CD - now)), "sleep_in": max(0, int(p.get("sleep_at", 0) + SLEEP_CD - now))}


def _pet(u):
    p = u.get("pet")
    if p: _pstate(p)
    return p


def _care(u, p):
    day = _today(); yest = (_now() - timedelta(days=1)).strftime("%Y-%m-%d")
    if p["happy"] >= 50 and p.get("last_day") != day:
        p["streak"] = p.get("streak", 0) + 1 if p.get("last_day") == yest else 1; p["last_day"] = day
        if p["streak"] >= 7 and not p.get("badge"):
            p["badge"] = True; b = u.setdefault("badges", [])
            if "pet_master" not in b: b.append("pet_master")
            db.add_coins(u["username"], 50, "Pet Master badge (7 happy days in a row)")


@engage_bp.route("/api/pet")
def pet_get():
    u = current_user(); p = _pet(u) if _full(u) else None
    cat = {"species": {k: {"name": v[0], "emoji": v[1], "price": _price("pet", "species:" + k, v[2])} for k, v in SPECIES.items()}, "foods": {k: {"name": v[0], "emoji": v[1], "price": _price("pet", "food:" + k, v[2])} for k, v in FOODS.items()}, "hats": {k: {"name": v[0], "emoji": v[1], "price": _price("pet", "hat:" + k, v[2])} for k, v in HATS.items()}}
    return jsonify({"pet": _pout(p) if p else None, "catalog": cat})


def _need_pet():
    u = current_user()
    if not _full(u): return None, None, (jsonify({"error": "Sign up for a full account to have a pet."}), 403)
    p = _pet(u)
    if not p: return u, None, (jsonify({"error": "Adopt a pet first."}), 400)
    return u, p, None


@engage_bp.route("/api/pet/adopt", methods=["POST"])
@login_required
def pet_adopt():
    u = current_user(); d = _body(); sp = d.get("species"); name = re.sub(r"[^\w \-']", "", str(d.get("name") or "")).strip()[:20]
    if not _full(u): return jsonify({"error": "Sign up for a full account to have a pet."}), 403
    if sp not in SPECIES or not name: return jsonify({"error": "Pick a species and give your pet a name."}), 400
    if u.get("pet"): return jsonify({"error": "You already have a pet — release it first to adopt another."}), 400
    price = _price("pet", "species:" + sp, SPECIES[sp][2])
    if u.get("bc_coins", 0) < price: return jsonify({"error": f"Adopting costs {price} BC Coins."}), 400
    if price: db.add_coins(u["username"], -price, f"Adopted a pet: {SPECIES[sp][0]}")
    u["pet"] = {"name": name, "species": sp, "full": 80, "happy": 80, "energy": 80, "updated": time.time(), "hats": [], "streak": 0}; db.save(); return jsonify({"success": True, "pet": _pout(u["pet"]), "new": check(u)})


@engage_bp.route("/api/pet/feed", methods=["POST"])
@login_required
def pet_feed():
    u, p, e = _need_pet()
    if e: return e
    f = FOODS.get(_body().get("food"))
    if not f: return jsonify({"error": "Unknown food."}), 404
    price = _price("pet", "food:" + _body().get("food"), f[2])
    if u.get("bc_coins", 0) < price: return jsonify({"error": f"That costs {price} BC Coins."}), 400
    if p["full"] >= 85: return jsonify({"error": f"{p['name']} is full!"}), 400
    db.add_coins(u["username"], -price, f"Pet food: {f[0]}"); p["full"] = min(100, p["full"] + f[3]); p["happy"] = min(100, p["happy"] + f[4]); _care(u, p); bump(u, "pet_fed"); db.save(); return jsonify({"success": True, "pet": _pout(p), "new_balance": u["bc_coins"]})


@engage_bp.route("/api/pet/play", methods=["POST"])
@login_required
def pet_play():
    u, p, e = _need_pet()
    if e: return e
    if time.time() - p.get("play_at", 0) < PLAY_CD: return jsonify({"error": f"{p['name']} needs a short rest before playing again."}), 429
    if p["energy"] < 15: return jsonify({"error": f"{p['name']} is too tired — let it sleep."}), 400
    p["happy"] = min(100, p["happy"] + 20); p["energy"] = max(0, p["energy"] - 10); p["play_at"] = time.time(); _care(u, p); bump(u, "pet_played"); db.save(); return jsonify({"success": True, "pet": _pout(p)})


@engage_bp.route("/api/pet/sleep", methods=["POST"])
@login_required
def pet_sleep():
    u, p, e = _need_pet()
    if e: return e
    if time.time() - p.get("sleep_at", 0) < SLEEP_CD: return jsonify({"error": f"{p['name']} isn't sleepy yet."}), 429
    p["energy"] = min(100, p["energy"] + 50); p["sleep_at"] = time.time(); db.save(); return jsonify({"success": True, "pet": _pout(p)})


@engage_bp.route("/api/pet/hat", methods=["POST"])
@login_required
def pet_hat():
    u, p, e = _need_pet()
    if e: return e
    d = _body(); h = d.get("hat")
    if h is None: p["hat"] = None; db.save(); return jsonify({"success": True, "pet": _pout(p), "new_balance": u["bc_coins"]})
    if h not in HATS: return jsonify({"error": "Unknown hat."}), 404
    if h not in p.setdefault("hats", []):
        price = _price("pet", "hat:" + h, HATS[h][2])
        if u.get("bc_coins", 0) < price: return jsonify({"error": f"That costs {price} BC Coins."}), 400
        db.add_coins(u["username"], -price, f"Pet hat: {HATS[h][0]}"); p["hats"].append(h)
    p["hat"] = h; db.save(); return jsonify({"success": True, "pet": _pout(p), "new_balance": u["bc_coins"]})


@engage_bp.route("/api/pet/rename", methods=["POST"])
@login_required
def pet_rename():
    u, p, e = _need_pet()
    if e: return e
    name = re.sub(r"[^\w \-']", "", str(_body().get("name") or "")).strip()[:20]
    if not name: return jsonify({"error": "Give your pet a name."}), 400
    p["name"] = name; db.save(); return jsonify({"success": True, "pet": _pout(p)})


@engage_bp.route("/api/pet/release", methods=["POST"])
@login_required
def pet_release():
    u = current_user()
    if not u.get("pet"): return jsonify({"error": "You don't have a pet."}), 400
    u.pop("pet"); db.save(); return jsonify({"success": True})


# ====================== community game submissions ======================
@engage_bp.route("/api/custom-games/submit", methods=["POST"])
@login_required
def game_submit():
    u = current_user(); d = _body(); name = (d.get("name") or "").strip()[:80]; code = d.get("html") or ""
    if not _full(u): return jsonify({"error": "Sign up for a full account to submit a game."}), 403
    if d.get("attest") is not True: return jsonify({"error": "Please confirm you made this game or have the right to share it."}), 400
    if not name or "<" not in code: return jsonify({"error": "A name and a single-file HTML game are required."}), 400
    if len(code.encode()) > 300_000: return jsonify({"error": "Community games must be a single file under 300 KB."}), 400
    if sum(1 for g in db.data["custom_games"].values() if g.get("owner") == u["username"] and g.get("status") == "pending") >= 2: return jsonify({"error": "You already have 2 games waiting for review."}), 429
    if sum(len(g["html"]) for g in db.data["custom_games"].values()) + len(code) > 4_000_000: return jsonify({"error": "Game storage is full right now — try again later."}), 400
    gid = uuid.uuid4().hex[:10]; db.data["custom_games"][gid] = {"name": name, "description": (d.get("description") or "").strip()[:200], "premium": False, "html": code, "owner": u["username"], "status": "pending", "created_at": _iso()}; db.save(); return jsonify({"success": True, "status": "pending"}), 201


@engage_bp.route("/api/custom-games/mine")
@login_required
def games_mine(): n = current_user()["username"]; return jsonify({"games": [{"id": i, "name": g["name"], "status": g.get("status", "approved"), "note": g.get("note", "")} for i, g in db.data["custom_games"].items() if g.get("owner") == n]})


# ====================== admin: prices & rewards ======================
@engage_bp.route("/api/admin/engage", methods=["GET", "PUT"])
@admin_required
def admin_engage():
    c = _cat()
    if request.method == "PUT":
        d = _body(); kind, key = d.get("kind"), str(d.get("id") or ""); from modules.hub import add_news
        try: val = max(0, min(int(d.get("value")), 100000))
        except (TypeError, ValueError): return jsonify({"error": "Enter a whole number."}), 400
        valid = {"themes": key in THEMES, "avatar": key in AV, "ach": key in {a[0] for a in ACH}, "pet": key.split(":")[0] in ("species", "food", "hat") and key.split(":")[-1] in {**SPECIES, **FOODS, **HATS}}
        if not valid.get(kind): return jsonify({"error": "Unknown entry."}), 404
        base = {"themes": lambda: THEMES[key]["price"], "avatar": lambda: AV[key]["price"], "ach": lambda: next(a[4] for a in ACH if a[0] == key), "pet": lambda: {"species": lambda: SPECIES[key.split(":")[1]][2], "food": lambda: FOODS[key.split(":")[1]][2], "hat": lambda: HATS[key.split(":")[1]][2]}[key.split(":")[0]]()}[kind]()
        old = _price(kind, key, base); c.setdefault(kind, {})[key] = val
        db.save(); return jsonify({"success": True})
    return jsonify({"themes": [{"id": k, "name": v["name"], "price": _price("themes", k, v["price"])} for k, v in THEMES.items()], "avatar": [{"id": k, "name": v["name"], "slot": v["slot"], "price": _price("avatar", k, v["price"])} for k, v in AV.items() if v["price"] > 0],
                    "pet": [{"id": f"species:{k}", "name": v[0], "price": _price("pet", f"species:{k}", v[2])} for k, v in SPECIES.items()] + [{"id": f"food:{k}", "name": v[0], "price": _price("pet", f"food:{k}", v[2])} for k, v in FOODS.items()] + [{"id": f"hat:{k}", "name": v[0], "price": _price("pet", f"hat:{k}", v[2])} for k, v in HATS.items()],
                    "ach": [{"id": a[0], "name": a[1], "reward": _price("ach", a[0], a[4])} for a in ACH]})
