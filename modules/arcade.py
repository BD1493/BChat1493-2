"""Arcade + Apps economy. Skill games: pay an entry fee, a signed run token is issued, the score is plausibility-checked on submit, rewards are capped per run
and per day. Luck games (Plinko, Wheel, Higher/Lower) are decided ON THE SERVER with fixed house edges, bet limits and a daily loss cap. Client-side games can't be
made fully cheat-proof — so scores are sanity-checked, rewards are capped, and admins can delete scores."""
import base64, math, os, random, re, secrets, time, uuid
from datetime import datetime, timezone, timedelta
from urllib.parse import unquote
import requests
from flask import Blueprint, request, jsonify
from db import db
from modules.utils import login_required, admin_required, current_user, age_tier_for

arcade_bp = Blueprint("arcade", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_now = lambda: datetime.now(timezone.utc)
_today = lambda: _now().strftime("%Y-%m-%d")
G = lambda name, icon, fee, div, cap, rate, items=None: {"name": name, "icon": icon, "fee": fee, "reward_div": div, "reward_cap": cap, "max_rate": rate, "enabled": True, "items": items or {}}
ARCADE = {
    "flappy": G("Neon Flap", "🐦", 5, 10, 30, 6, {"shield": ("Shield (survive 1 hit)", 15)}),
    "runner": G("Dino Dash", "🦖", 5, 120, 30, 60, {"revive": ("Revive", 20), "skin": ("Gold skin", 30)}),
    "brick": G("Brick Breaker", "🧱", 5, 250, 30, 150, {"laser": ("Laser paddle", 15), "sticky": ("Sticky paddle", 10)}),
    "stack": G("Tower Stack", "🏗️", 5, 3, 30, 6, {"shield": ("Perfect-alignment shield (3 drops)", 15)}),
    "neondash": G("Neon Dash", "🟦", 5, 80, 30, 40, {"checkpoint": ("Checkpoint flag", 20)}),
    "jetpack": G("Jetpack Escape", "🚀", 5, 400, 30, 60, {"headstart": ("Head-start shield", 15), "mech": ("Mech suit", 40)}),
    "blockblast": G("Block Blast", "🔳", 5, 150, 30, 200, {"refresh": ("Refresh pieces", 20)}),
    "g2048": G("2048 (coins)", "🔢", 0, 1000, 20, 400, {"undo": ("Undo a move", 20), "delete": ("Delete a block", 50)}),
    "helix": G("Helix Smash", "🌀", 5, 15, 30, 40, {"revive": ("Continue (keep your combo)", 20)}),
    "parkour": G("Neon Parkour", "🏃", 5, 10, 30, 40, {"lowgrav": ("Low-gravity boots", 30), "checkpoint": ("Mid-course checkpoint", 30), "trail": ("Glowing trail", 30)}),
    "hoops": G("Ragdoll Hoops", "🏀", 25, 1, 50, 12, {}),
    "suika": G("Fruit Merge", "🍉", 5, 40, 30, 40, {"shake": ("Shake the box", 15), "delete": ("Delete a small fruit", 15)}),
    "balatro": G("Poker Roguelike", "🃏", 15, 14, 60, 40, {}),
    "survivors": G("Horde Survivors", "🧟", 10, 30, 30, 12, {}),
    "hook": G("Rocket Hook Climber", "🧗", 5, 40, 30, 12, {"boost": ("Emergency rocket boost", 15)}),
    "ninja": G("Cyber Ninja Rope", "🥷", 5, 40, 30, 100, {}),
    "drift": G("Retro Drift Racer", "🏎️", 5, 40, 30, 25, {}),
    "tetris": G("Tetris (leaderboard)", "🧱", 0, 400, 20, 1000, {}),
}
CLAIMS = {"typing": (3, 3, 120), "pomodoro": (25, 4, 1440), "todo": (5, 5, 3), "flashcards": (15, 2, 60), "wotd": (2, 3, 8), "water": (5, 1, 0), "utility": (5, 1, 0), "habit": (5, 1, 0)}
APP_ITEMS = {"pixel_64": ("Pixel Art: 64×64 canvas", 50, "pixel"), "pixel_palettes": ("Pixel Art: neon palettes", 50, "pixel"), "beat_chiptune": ("Beat Maker: 8-bit sound pack", 30, "beat"), "beat_bass": ("Beat Maker: heavy bass pack", 30, "beat"),
             "beat_scifi": ("Beat Maker: sci-fi pack", 30, "beat"), "qr_style": ("QR: colors, dots & logo", 10, "qr"), "qr_nowatermark": ("QR: remove the BC watermark", 40, "qr"), "pomo_themes": ("Study Timer: rare themes", 30, "pomodoro"),
             "recorder_unlimited": ("Recorder: unlimited length", 25, "recorder"), "recorder_mixer": ("Recorder: facecam + mic mixer", 40, "recorder"), "studio_unlimited": ("Studio: unlimited length", 30, "studio"), "studio_pro": ("Studio: pro effects", 40, "studio"),
             "notes_pack": ("Notes: themes + typewriter sounds", 30, "notes"), "calc_skins": ("Calculator: skins + presets", 25, "calc"), "daw_pro": ("Beat Studio: producer pack", 60, "daw"), "speed_pro": ("Speed Reader: pro speeds", 20, "speed"),
             "dev_pro": ("DevLab: pro themes + snippets", 50, "devlab"), "surv_speed": ("Survivors: +10% move speed (permanent)", 60, "survivors"), "surv_damage": ("Survivors: +15% damage (permanent)", 80, "survivors"), "surv_hp": ("Survivors: +20 starting HP (permanent)", 60, "survivors"), "drift_fast": ("Drift Racer: faster car (+15%)", 60, "drift"), "drift_monster": ("Drift Racer: monster truck (wider, grippier)", 80, "drift"), "drift_track2": ("Drift Racer: icy track", 50, "drift"), "ninja_trails": ("Ninja Rope: neon trail colours", 100, "ninja"), "hook_trails": ("Rocket Hook: rope colours + laser trail", 40, "hook"), "video_pro": ("Video Editor: Pro Creator Studio (1080p, music mixing, filters, animated titles)", 75, "video"), "wb_pro": ("Whiteboard: laser pointer + hi-res PNG/SVG export", 20, "whiteboard"), "poster_pro": ("Poster Maker: premium fonts, neon glow, transparent PNG", 30, "poster"), "voxel_pro": ("3D Blocks: glass & metal blocks + bigger grid", 40, "voxel"), "sb3_turbo": ("Scratch Packager: Turbo & Widescreen pass", 35, "sb3"), "sb3_export": ("Scratch Packager: Standalone exporter", 50, "sb3"), "room_cozy": ("Room Decorator: Cozy pack", 30, "room"), "room_neon": ("Room Decorator: Neon pack", 40, "room"), "room_space": ("Room Decorator: Space pack", 50, "room"), "graph_pro": ("Graphing Calculator: 6 functions + value table", 25, "graph"), "meme_pack": ("Meme Maker: extra fonts + stickers", 25, "meme"), "sound_retro": ("Soundboard: retro sound pack", 30, "sound"), "booth_frames": ("Photo Booth: frames + stickers", 30, "booth"), "tier_pro": ("Tier List: custom row names + hi-res export", 20, "tier"), "img_pro": ("Image Compressor: batch of 10 + WebP", 30, "imgsq"), "pdf_pro": ("PDF Tools: up to 20 files", 25, "pdfm"), "tts_pro": ("TTS: teleprompter + ambience", 15, "tts"), "weather_multi": ("Weather: multi-city", 20, "weather"), "convert_batch": ("Image tools: batch mode", 15, "image")}
_runs, _wordle, _trivia = {}, {}, {}
WORDS = []
try:
    _src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "js", "gamelogic.js"), encoding="utf-8").read()
    WORDS = [w for w in re.search(r'WORDS5=\("([^"]+)"\)', _src).group(1).split(" ") if len(w) == 5]
except Exception: WORDS = ["crane", "slate", "ghost", "plant", "brave"]


def _cfg(game):
    base = ARCADE[game]; o = db.data["app_catalog"].get("arcade", {}).get(game, {}); c = {**base, **{k: o[k] for k in ("fee", "reward_div", "reward_cap", "enabled") if k in o}}
    c["items"] = {k: {"name": v[0], "price": int(o.get("items", {}).get(k, v[1]))} for k, v in base["items"].items()}; return c


def _settings():
    s = db.data.setdefault("economy_settings", {})
    return {"gamble_daily_loss_cap": int(s.get("gamble_daily_loss_cap", 300)), "gamble_max_bet": int(s.get("gamble_max_bet", 100)), "arcade_daily_earn_cap": int(s.get("arcade_daily_earn_cap", 150))}


def _minor(u): return u.get("age_tier") == "minor"


def _day(u):
    d = db.data["arcade_daily"].setdefault(u["username"], {"date": _today(), "net": 0, "earned": 0, "plays": {}})
    if d["date"] != _today(): d.update(date=_today(), net=0, earned=0, plays={})
    return d


def _guard():
    u = current_user()
    if not db.feature_enabled("arcade"): return None, (jsonify({"error": "The arcade is switched off right now."}), 403)
    if not u or u.get("is_temp"): return None, (jsonify({"error": "Log in with a full account to play for coins."}), 401)
    return u, None


@arcade_bp.route("/api/arcade/config")
def config():
    u = current_user(); d = _day(u) if u and not u.get("is_temp") else {"net": 0, "earned": 0}; s = _settings(); f = 2 if (u and _minor(u)) else 1
    return jsonify({"games": {k: {kk: vv for kk, vv in _cfg(k).items()} for k in ARCADE}, "gamble": {"loss_cap": s["gamble_daily_loss_cap"] // f, "max_bet": s["gamble_max_bet"] // f, "net_today": d["net"]}, "earn_cap": s["arcade_daily_earn_cap"], "earned_today": d["earned"],
                    "claims": {k: {"reward": v[0], "daily_cap": v[1]} for k, v in CLAIMS.items()}})


# ---------------- skill games: runs, items, scores ----------------
@arcade_bp.route("/api/arcade/start", methods=["POST"])
def start():
    u, err = _guard()
    if err: return err
    g = _body().get("game")
    if g not in ARCADE or not _cfg(g)["enabled"]: return jsonify({"error": "Unknown or disabled game."}), 404
    c = _cfg(g)
    if u.get("bc_coins", 0) < c["fee"]: return jsonify({"error": f"Entry costs {c['fee']} BC Coins."}), 400
    for k in [k for k, v in _runs.items() if time.time() - v["start"] > 3600]: _runs.pop(k, None)
    if sum(1 for r in _runs.values() if r["user"] == u["username"] and not r["done"]) >= 5: return jsonify({"error": "Finish your current runs first."}), 429
    if c["fee"]: db.add_coins(u["username"], -c["fee"], f"Arcade entry: {c['name']}")
    rid = uuid.uuid4().hex[:12]; _runs[rid] = {"user": u["username"], "game": g, "start": time.time(), "spent": {}, "done": False}; db.save()
    return jsonify({"run": rid, "fee": c["fee"], "new_balance": u["bc_coins"], "items": c["items"]})


@arcade_bp.route("/api/arcade/spend", methods=["POST"])
def spend():
    u, err = _guard()
    if err: return err
    d = _body(); r = _runs.get(d.get("run")); item = d.get("item")
    if not r or r["user"] != u["username"] or r["done"]: return jsonify({"error": "That run isn't active."}), 400
    it = _cfg(r["game"])["items"].get(item)
    if not it: return jsonify({"error": "Unknown item."}), 404
    if r["spent"].get(item, 0) >= 5: return jsonify({"error": "You've bought the maximum of that item for this run."}), 400
    if u.get("bc_coins", 0) < it["price"]: return jsonify({"error": f"That costs {it['price']} BC Coins."}), 400
    db.add_coins(u["username"], -it["price"], f"In-game: {it['name']}"); r["spent"][item] = r["spent"].get(item, 0) + 1; db.save(); return jsonify({"success": True, "new_balance": u["bc_coins"]})


@arcade_bp.route("/api/arcade/submit", methods=["POST"])
def submit():
    u, err = _guard()
    if err: return err
    d = _body(); r = _runs.get(d.get("run"))
    if not r or r["user"] != u["username"] or r["done"]: return jsonify({"error": "That run isn't active (or was already submitted)."}), 400
    try: score = int(d.get("score"))
    except (TypeError, ValueError): return jsonify({"error": "Bad score."}), 400
    el = time.time() - r["start"]; c = _cfg(r["game"]); r["done"] = True
    if score < 0 or el < 2 or score > c["max_rate"] * el + 10:
        db.log_security_event("arcade_score_rejected", request.remote_addr or "?", {"user": u["username"], "game": r["game"], "score": score, "seconds": round(el, 1)}); db.save(); return jsonify({"error": "That score doesn't look possible, so it wasn't counted."}), 400
    day = _day(u); s = _settings(); reward = min(score // c["reward_div"] if c["reward_div"] else 0, c["reward_cap"]); reward = max(0, min(reward, s["arcade_daily_earn_cap"] - day["earned"]))
    if reward: db.add_coins(u["username"], reward, f"Arcade reward: {c['name']} (score {score})"); day["earned"] += reward
    rows = db.data["arcade_scores"].setdefault(r["game"], {}); rec = rows.setdefault(u["username"], {"best": 0, "plays": 0}); rec["plays"] = rec.get("plays", 0) + 1
    if score > rec["best"]: rec.update(best=score, at=_now().isoformat())
    from modules.engage import bump; bump(u, "arcade_run"); db.save(); rank = 1 + sum(1 for v in rows.values() if v["best"] > rec["best"]); return jsonify({"success": True, "reward": reward, "best": rec["best"], "rank": rank, "new_balance": u["bc_coins"]})


@arcade_bp.route("/api/arcade/leaderboard/<game>")
def leaderboard(game):
    if game not in ARCADE: return jsonify({"error": "Unknown game."}), 404
    rows = [(n, v["best"]) for n, v in db.data["arcade_scores"].get(game, {}).items() if v["best"] > 0 and not db.is_account_banned(n) and not db.data["users"].get(n, {}).get("hide_leaderboard")]
    rows.sort(key=lambda x: -x[1]); u = current_user(); mine = db.data["arcade_scores"].get(game, {}).get(u["username"]) if u else None
    return jsonify({"leaders": [{"rank": i + 1, "username": n, "score": s} for i, (n, s) in enumerate(rows[:20])], "mine": mine["best"] if mine else None})


@arcade_bp.route("/api/admin/arcade/score", methods=["DELETE"])
@admin_required
def admin_del_score():
    d = _body(); db.data["arcade_scores"].get(d.get("game"), {}).pop(d.get("username"), None); db.save(); return jsonify({"success": True})


# ---------------- luck games (server decides) ----------------
PLINKO = [8, 3, 1.2, 0.6, 0.4, 0.6, 1.2, 3, 8]
WHEEL = [("Nothing", 0, 26, None), ("5 coins", 5, 2, None), ("10 coins", 10, 24, None), ("20 coins", 20, 20, None), ("40 coins", 40, 12, None), ("100 coins JACKPOT", 100, 3, None), ("Lucky Spinner badge", 0, 10, "badge"), ("1-day Entertainment Pass", 0, 3, "pass")]


def _limits(u):
    s = _settings(); f = 2 if _minor(u) else 1; return s["gamble_daily_loss_cap"] // f, s["gamble_max_bet"] // f


def _check_gamble(u, stake):
    cap, mx = _limits(u); d = _day(u)
    if stake < 1 or stake > mx: return jsonify({"error": f"Stakes are between 1 and {mx} coins."}), 400
    if u.get("bc_coins", 0) < stake: return jsonify({"error": "Not enough BC Coins."}), 400
    if d["net"] - stake < -cap: return jsonify({"error": f"You've reached today's play limit ({cap} coins of losses). Take a break — it resets tomorrow! These are just for fun and coins have no cash value."}), 429
    return None


@arcade_bp.route("/api/arcade/plinko", methods=["POST"])
def plinko():
    u, err = _guard()
    if err: return err
    try: bet = int(_body().get("bet"))
    except (TypeError, ValueError): return jsonify({"error": "Enter a whole number bet."}), 400
    e = _check_gamble(u, bet)
    if e: return e
    path = [secrets.randbelow(2) for _ in range(8)]; slot = sum(path); mult = PLINKO[slot]; payout = int(bet * mult); d = _day(u)
    with db._lock:
        db.add_coins(u["username"], -bet, "Plinko bet")
        if payout: db.add_coins(u["username"], payout, f"Plinko win ({mult}×)")
        d["net"] += payout - bet; db.save()
    return jsonify({"path": path, "slot": slot, "mult": mult, "payout": payout, "new_balance": u["bc_coins"], "net_today": d["net"]})


@arcade_bp.route("/api/arcade/wheel", methods=["POST"])
def wheel():
    u, err = _guard()
    if err: return err
    cost = 20; e = _check_gamble(u, cost)
    if e: return e
    total = sum(s[2] for s in WHEEL); roll = secrets.randbelow(total); acc = 0; idx = 0
    for i, s in enumerate(WHEEL):
        acc += s[2]
        if roll < acc: idx = i; break
    label, coins, _, special = WHEEL[idx]; note = label; d = _day(u)
    with db._lock:
        db.add_coins(u["username"], -cost, "Wheel of Fortune spin")
        if special == "badge": u.setdefault("badges", [])
        if special == "badge" and "lucky_spinner" not in u["badges"]: u["badges"].append("lucky_spinner")
        elif special == "badge": coins, note = 10, "Lucky Spinner badge (duplicate → 10 coins)"
        if special == "pass":
            e = (u.get("inventory") or {}).get("pass_ent")
            if e and (e.get("expires_at") is None or datetime.fromisoformat(e["expires_at"]) > _now()): coins, note = 20, "Entertainment Pass (you already have one → 20 coins)"
            else: u.setdefault("inventory", {})["pass_ent"] = {"expires_at": (_now() + timedelta(days=1)).isoformat(), "purchased_at": _now().isoformat(), "granted_by_arcade": True}
        if coins: db.add_coins(u["username"], coins, f"Wheel prize: {note}")
        d["net"] += coins - cost; db.save()
    return jsonify({"index": idx, "label": note, "coins": coins, "segments": [s[0] for s in WHEEL], "new_balance": u["bc_coins"], "net_today": d["net"]})


def _card(): return secrets.randbelow(13) + 1


@arcade_bp.route("/api/arcade/hilo/start", methods=["POST"])
def hilo_start():
    u, err = _guard()
    if err: return err
    if db.data["arcade_hilo"].get(u["username"], {}).get("active"): s = db.data["arcade_hilo"][u["username"]]; return jsonify({"resumed": True, "card": s["card"], "pot": s["pot"], "wins": s["wins"], "bet": s["bet"]})
    try: bet = int(_body().get("bet"))
    except (TypeError, ValueError): return jsonify({"error": "Enter a whole number bet."}), 400
    e = _check_gamble(u, bet)
    if e: return e
    with db._lock: db.add_coins(u["username"], -bet, "Higher/Lower bet"); _day(u)["net"] -= bet; s = db.data["arcade_hilo"][u["username"]] = {"active": True, "bet": bet, "pot": bet, "wins": 0, "card": _card()}; db.save()
    return jsonify({"card": s["card"], "pot": bet, "wins": 0, "bet": bet, "new_balance": u["bc_coins"]})


def _hilo_end(u, s, payout):
    if payout: db.add_coins(u["username"], payout, "Higher/Lower cash-out")
    _day(u)["net"] += payout; s["active"] = False; db.save()


@arcade_bp.route("/api/arcade/hilo/guess", methods=["POST"])
def hilo_guess():
    u, err = _guard()
    if err: return err
    s = db.data["arcade_hilo"].get(u["username"]); g = _body().get("guess")
    if not s or not s.get("active") or g not in ("higher", "lower"): return jsonify({"error": "No active game — place a bet first."}), 400
    prev = s["card"]; nxt = _card(); win = (nxt > prev) if g == "higher" else (nxt < prev); s["card"] = nxt
    if not win: _hilo_end(u, s, 0); return jsonify({"result": "lose", "card": nxt, "previous": prev, "pot": 0, "new_balance": u["bc_coins"]})
    s["wins"] += 1; s["pot"] = s["bet"] * (2 ** s["wins"])
    if s["wins"] >= 4: _hilo_end(u, s, s["pot"]); return jsonify({"result": "max", "card": nxt, "previous": prev, "pot": s["pot"], "payout": s["pot"], "new_balance": u["bc_coins"]})
    db.save(); return jsonify({"result": "win", "card": nxt, "previous": prev, "pot": s["pot"], "wins": s["wins"]})


@arcade_bp.route("/api/arcade/hilo/cashout", methods=["POST"])
def hilo_cashout():
    u, err = _guard()
    if err: return err
    s = db.data["arcade_hilo"].get(u["username"])
    if not s or not s.get("active") or s["wins"] < 1: return jsonify({"error": "Win at least one round before cashing out."}), 400
    p = s["pot"]; _hilo_end(u, s, p); return jsonify({"payout": p, "new_balance": u["bc_coins"]})


# ---------------- server-run Wordle (coins) ----------------
def _score(guess, answer):
    res = ["b"] * 5; left = {}
    for i in range(5):
        if guess[i] == answer[i]: res[i] = "g"
        else: left[answer[i]] = left.get(answer[i], 0) + 1
    for i in range(5):
        if res[i] == "b" and left.get(guess[i], 0) > 0: res[i] = "y"; left[guess[i]] -= 1
    return res


@arcade_bp.route("/api/arcade/wordle/start", methods=["POST"])
def wordle_start():
    u, err = _guard()
    if err: return err
    d = _day(u)
    if d["plays"].get("wordle", 0) >= 10: return jsonify({"error": "That's 10 games today — come back tomorrow!"}), 429
    if u.get("bc_coins", 0) < 5: return jsonify({"error": "Entry costs 5 BC Coins."}), 400
    d["plays"]["wordle"] = d["plays"].get("wordle", 0) + 1; db.add_coins(u["username"], -5, "Word Guess entry"); sid = uuid.uuid4().hex[:10]; _wordle[sid] = {"user": u["username"], "word": random.choice(WORDS), "guesses": [], "hints": [], "done": False, "t": time.time()}; db.save()
    return jsonify({"session": sid, "new_balance": u["bc_coins"]})


@arcade_bp.route("/api/arcade/wordle/guess", methods=["POST"])
def wordle_guess():
    u, err = _guard()
    if err: return err
    d = _body(); s = _wordle.get(d.get("session")); g = str(d.get("word") or "").lower()
    if not s or s["user"] != u["username"] or s["done"]: return jsonify({"error": "That game isn't active."}), 400
    if not re.fullmatch(r"[a-z]{5}", g): return jsonify({"error": "Guess a 5-letter word."}), 400
    sc = _score(g, s["word"]); s["guesses"].append(g); win = g == s["word"]; out = {"score": sc, "guesses": len(s["guesses"])}
    if win or len(s["guesses"]) >= 6:
        s["done"] = True; out["done"] = True
        if win: db.add_coins(u["username"], 20, "Word Guess win"); out["reward"] = 20; _day(u)["earned"] += 0; db.save()
        else: out["answer"] = s["word"]
    out["new_balance"] = u["bc_coins"]; return jsonify(out)


@arcade_bp.route("/api/arcade/wordle/hint", methods=["POST"])
def wordle_hint():
    u, err = _guard()
    if err: return err
    s = _wordle.get(_body().get("session"))
    if not s or s["user"] != u["username"] or s["done"]: return jsonify({"error": "That game isn't active."}), 400
    if u.get("bc_coins", 0) < 5: return jsonify({"error": "A hint costs 5 BC Coins."}), 400
    free = [i for i in range(5) if i not in s["hints"]]
    if not free: return jsonify({"error": "All letters are already revealed."}), 400
    i = random.choice(free); s["hints"].append(i); db.add_coins(u["username"], -5, "Word Guess hint"); db.save(); return jsonify({"position": i, "letter": s["word"][i], "new_balance": u["bc_coins"]})


# ---------------- apps: claims, unlocks, trivia ----------------
def _item_cfg():
    o = db.data["app_catalog"].get("items", {}); return {k: {"name": v[0], "price": int(o.get(k, v[1])), "app": v[2]} for k, v in APP_ITEMS.items()}


@arcade_bp.route("/api/apps/catalog")
def apps_catalog():
    u = current_user(); own = set(u.get("app_unlocks", [])) if u else set()
    return jsonify({"items": [{"id": k, **v, "owned": k in own} for k, v in _item_cfg().items()]})


@arcade_bp.route("/api/apps/unlock", methods=["POST"])
@login_required
def apps_unlock():
    u = current_user(); k = _body().get("item"); it = _item_cfg().get(k)
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to unlock things."}), 403
    if not it: return jsonify({"error": "Unknown item."}), 404
    if k in u.get("app_unlocks", []): return jsonify({"error": "You already own this."}), 400
    if u.get("bc_coins", 0) < it["price"]: return jsonify({"error": f"That costs {it['price']} BC Coins."}), 400
    db.add_coins(u["username"], -it["price"], f"Unlocked: {it['name']}"); u.setdefault("app_unlocks", []).append(k); db.save(); return jsonify({"success": True, "new_balance": u["bc_coins"]})


@arcade_bp.route("/api/apps/claim", methods=["POST"])
@login_required
def apps_claim():
    u = current_user(); k = _body().get("key")
    if u.get("is_temp") or k not in CLAIMS: return jsonify({"error": "Not available."}), 400
    reward, cap, gap = CLAIMS[k]; o = db.data["app_catalog"].get("claims", {}).get(k, {}); reward, cap = int(o.get("reward", reward)), int(o.get("daily_cap", cap))
    rec = db.data["app_claims"].setdefault(u["username"], {}).setdefault(k, {"date": _today(), "count": 0, "last": 0})
    if rec["date"] != _today(): rec.update(date=_today(), count=0)
    if rec["count"] >= cap: return jsonify({"error": "You've claimed the daily maximum for this — back tomorrow!", "capped": True}), 429
    if time.time() - rec["last"] < gap: return jsonify({"error": "Too soon for another claim."}), 429
    rec["count"] += 1; rec["last"] = time.time(); db.add_coins(u["username"], reward, f"App reward: {k}")
    from modules.engage import bump; bump(u, {"todo": "todo_done"}.get(k, k)); db.save(); return jsonify({"success": True, "reward": reward, "claims_left": cap - rec["count"], "new_balance": u["bc_coins"]})


@arcade_bp.route("/api/apps/trivia/start", methods=["POST"])
def trivia_start():
    u, err = _guard()
    if err: return err
    d = _day(u)
    if d["plays"].get("trivia", 0) >= 5: return jsonify({"error": "That's 5 rounds today — come back tomorrow!"}), 429
    if u.get("bc_coins", 0) < 10: return jsonify({"error": "A round costs 10 BC Coins."}), 400
    try: data = requests.get("https://opentdb.com/api.php", params={"amount": 10, "type": "multiple", "encode": "url3986"}, timeout=10).json()
    except (requests.RequestException, ValueError): return jsonify({"error": "The trivia service is unreachable — you weren't charged."}), 502
    if data.get("response_code") != 0 or len(data.get("results", [])) < 10: return jsonify({"error": "The trivia service had no questions — you weren't charged."}), 502
    qs = [{"q": unquote(r["question"]), "a": [unquote(x) for x in r["incorrect_answers"]] + [unquote(r["correct_answer"])], "c": unquote(r["correct_answer"])} for r in data["results"]]
    for q in qs: random.shuffle(q["a"])
    d["plays"]["trivia"] = d["plays"].get("trivia", 0) + 1; db.add_coins(u["username"], -10, "Trivia entry"); sid = uuid.uuid4().hex[:10]; _trivia[sid] = {"user": u["username"], "qs": qs, "done": False}; db.save()
    return jsonify({"session": sid, "questions": [{"q": q["q"], "answers": q["a"]} for q in qs], "new_balance": u["bc_coins"]})


@arcade_bp.route("/api/apps/trivia/finish", methods=["POST"])
def trivia_finish():
    u, err = _guard()
    if err: return err
    d = _body(); s = _trivia.get(d.get("session")); ans = d.get("answers") or []
    if not s or s["user"] != u["username"] or s["done"]: return jsonify({"error": "That round isn't active."}), 400
    s["done"] = True; right = sum(1 for q, a in zip(s["qs"], ans) if a == q["c"]); reward = 25 if right >= 8 else 0
    if reward: db.add_coins(u["username"], reward, f"Trivia win ({right}/10)"); from modules.engage import bump; bump(u, "trivia_win")
    db.save(); return jsonify({"correct": right, "reward": reward, "answers": [q["c"] for q in s["qs"]], "new_balance": u["bc_coins"]})


# ---------------- admin: edit prices / rewards (price changes post to the news feed) ----------------
@arcade_bp.route("/api/admin/catalog", methods=["GET", "PUT"])
@admin_required
def admin_catalog():
    cat = db.data["app_catalog"]
    if request.method == "PUT":
        d = _body(); kind, key = d.get("kind"), d.get("id"); v = d.get("fields") or {}; from modules.hub import add_news
        try:
            if kind == "arcade" and key in ARCADE:
                o = cat.setdefault("arcade", {}).setdefault(key, {}); old = _cfg(key)
                for f in ("fee", "reward_div", "reward_cap"):
                    if f in v: o[f] = max(0, min(int(v[f]), 100000))
                if "enabled" in v: o["enabled"] = bool(v["enabled"])
                for ik, iv in (v.get("items") or {}).items():
                    if ik in ARCADE[key]["items"]: o.setdefault("items", {})[ik] = max(0, min(int(iv), 100000))
                new = _cfg(key)
            elif kind == "items" and key in APP_ITEMS:
                old = _item_cfg()[key]["price"]; cat.setdefault("items", {})[key] = max(0, min(int(v["price"]), 100000))
            elif kind == "claims" and key in CLAIMS:
                o = cat.setdefault("claims", {}).setdefault(key, {})
                for f in ("reward", "daily_cap"):
                    if f in v: o[f] = max(0, min(int(v[f]), 100000))
            elif kind == "settings":
                s = db.data.setdefault("economy_settings", {})
                for f in ("gamble_daily_loss_cap", "gamble_max_bet", "arcade_daily_earn_cap", "collab_fee"):
                    if f in v: s[f] = max(0, min(int(v[f]), 1000000))
            else: return jsonify({"error": "Unknown catalog entry."}), 404
        except (TypeError, ValueError, KeyError): return jsonify({"error": "Invalid number."}), 400
        db.save(); return jsonify({"success": True})
    return jsonify({"arcade": {k: _cfg(k) for k in ARCADE}, "items": _item_cfg(), "claims": {k: {"reward": int(cat.get("claims", {}).get(k, {}).get("reward", v[0])), "daily_cap": int(cat.get("claims", {}).get(k, {}).get("daily_cap", v[1]))} for k, v in CLAIMS.items()}, "settings": _settings() | {"collab_fee": int(db.data.get("economy_settings", {}).get("collab_fee", 10))}})


# ---------------- Connections (server-run word-grouping puzzle) ----------------
import hashlib
def _g(c, w): return (c, w.split())
CONN = [
    [_g("Fruits", "APPLE MANGO PEACH GRAPE"), _g("Planets", "MARS VENUS EARTH SATURN"), _g("Metals", "IRON ZINC TIN LEAD"), _g("Colours", "RED BLUE PINK BROWN")],
    [_g("Big cats", "LION TIGER LEOPARD JAGUAR"), _g("Dog breeds", "POODLE BEAGLE BOXER HUSKY"), _g("Birds of prey", "EAGLE FALCON HAWK OSPREY"), _g("Fish", "SALMON TROUT TUNA COD")],
    [_g("Instruments", "PIANO FLUTE DRUM HARP"), _g("Sports", "TENNIS GOLF RUGBY HOCKEY"), _g("Weather", "RAIN SNOW FOG HAIL"), _g("Furniture", "TABLE CHAIR SOFA DESK")],
    [_g("Kitchen tools", "WHISK LADLE SPATULA GRATER"), _g("Shapes", "CIRCLE SQUARE TRIANGLE OVAL"), _g("Body joints", "ELBOW KNEE ANKLE WRIST"), _g("Months", "JUNE MARCH APRIL JULY")],
    [_g("Pasta", "PENNE LINGUINE RIGATONI FUSILLI"), _g("Cheeses", "CHEDDAR BRIE GOUDA FETA"), _g("Ice cream flavours", "VANILLA CHOCOLATE STRAWBERRY PISTACHIO"), _g("Pizza toppings", "OLIVE PEPPERONI MUSHROOM ONION")],
    [_g("Trees", "PINE OAK MAPLE BIRCH"), _g("Desert things", "DUNE OASIS CACTUS MIRAGE"), _g("Mountain features", "PEAK RIDGE CLIFF SUMMIT"), _g("Ocean features", "REEF TIDE WAVE CORAL")],
    [_g("School subjects", "MATH ART MUSIC HISTORY"), _g("Currencies", "DOLLAR EURO POUND YEN"), _g("Units of time", "SECOND MINUTE HOUR WEEK"), _g("Compass points", "NORTH SOUTH EAST WEST")],
    [_g("Playing cards", "ACE KING QUEEN JACK"), _g("Dances", "SALSA TANGO WALTZ POLKA"), _g("Music genres", "JAZZ ROCK BLUES FUNK"), _g("Greek letters", "ALPHA BETA GAMMA DELTA")],
    [_g("Chess pieces", "PAWN BISHOP ROOK KNIGHT"), _g("Star signs", "ARIES LEO VIRGO LIBRA"), _g("Gemstones", "EMERALD SAPPHIRE DIAMOND TOPAZ"), _g("Kitchen appliances", "OVEN TOASTER BLENDER KETTLE")],
    [_g("Camping gear", "TENT LANTERN COMPASS CANTEEN"), _g("Beach things", "SAND SHELL SURF TOWEL"), _g("Winter sports", "SLED SKI SKATE SNOWBOARD"), _g("Picnic food", "BLANKET BASKET SANDWICH LEMONADE")],
    [_g("Ways to travel", "TRAIN BUS TAXI TRUCK"), _g("Buildings", "CASTLE TOWER CABIN BARN"), _g("Containers", "BOX JAR BOTTLE CAN"), _g("Clothes", "SOCK SCARF GLOVE JACKET")],
    [_g("Ocean animals", "WHALE SHARK DOLPHIN OCTOPUS"), _g("Farm animals", "COW PIG SHEEP GOAT"), _g("Jungle animals", "MONKEY GORILLA TOUCAN PANTHER"), _g("Arctic animals", "PENGUIN WALRUS NARWHAL SEAL")],
]
_conn = {}


def _conn_state(u, sid):
    s = _conn.get(sid)
    if not s or s["user"] != u["username"] or s["done"]: return None
    return s


def _conn_pub(s): return {"mistakes_left": s["mistakes"], "found": [{"category": CONN[s["p"]][g][0], "words": CONN[s["p"]][g][1], "level": g} for g in s["found"]], "words": [w for w in s["words"] if w not in s["used"]]}


@arcade_bp.route("/api/arcade/connections/status")
def conn_status():
    u = current_user(); return jsonify({"daily_available": bool(u) and not u.get("is_temp") and u.get("conn_daily") != _today(), "extra_fee": 5})


@arcade_bp.route("/api/arcade/connections/start", methods=["POST"])
def conn_start():
    u, err = _guard()
    if err: return err
    daily = bool(_body().get("daily")); day = _day(u); idx = int(hashlib.sha1(_today().encode()).hexdigest()[:8], 16) % len(CONN)
    for k in [k for k, v in _conn.items() if time.time() - v["t"] > 7200]: _conn.pop(k, None)
    if daily:
        if u.get("conn_daily") == _today(): return jsonify({"error": "You've already played today's puzzle — try an extra one for 5 coins."}), 400
        u["conn_daily"] = _today()
    else:
        if day["plays"].get("conn_extra", 0) >= 5: return jsonify({"error": "That's 5 extra puzzles today — come back tomorrow!"}), 429
        if u.get("bc_coins", 0) < 5: return jsonify({"error": "An extra puzzle costs 5 BC Coins."}), 400
        idx = (idx + 1 + random.randrange(len(CONN) - 1)) % len(CONN); day["plays"]["conn_extra"] = day["plays"].get("conn_extra", 0) + 1; db.add_coins(u["username"], -5, "Connections: extra puzzle")
    words = [w for g in CONN[idx] for w in g[1]]; random.shuffle(words); sid = uuid.uuid4().hex[:10]
    _conn[sid] = {"user": u["username"], "p": idx, "words": words, "used": set(), "found": [], "mistakes": 4, "hints": 0, "lives": 0, "done": False, "daily": daily, "t": time.time()}; db.save()
    return jsonify({"session": sid, "daily": daily, "new_balance": u["bc_coins"], **_conn_pub(_conn[sid])})


@arcade_bp.route("/api/arcade/connections/guess", methods=["POST"])
def conn_guess():
    u, err = _guard()
    if err: return err
    d = _body(); s = _conn_state(u, d.get("session")); picks = d.get("words")
    if not s: return jsonify({"error": "That puzzle isn't active."}), 400
    if not isinstance(picks, list) or len(picks) != 4 or len(set(picks)) != 4 or any(w not in s["words"] or w in s["used"] for w in picks): return jsonify({"error": "Pick 4 different words that are still in play."}), 400
    groups = CONN[s["p"]]; hit = next((i for i, g in enumerate(groups) if set(picks) == set(g[1])), None)
    if hit is not None:
        s["found"].append(hit); s["used"] |= set(picks); out = {"correct": True, "category": groups[hit][0], "group_words": groups[hit][1], "level": hit}
        if len(s["found"]) == 4:
            s["done"] = True; reward = 15 if s["daily"] else 8; db.add_coins(u["username"], reward, "Connections win"); from modules.engage import bump; bump(u, "arcade_run"); db.save(); out.update(won=True, reward=reward)
        out.update(_conn_pub(s)); out["new_balance"] = u["bc_coins"]; return jsonify(out)
    one_away = any(len(set(picks) & set(g[1])) == 3 for g in groups); s["mistakes"] -= 1; out = {"correct": False, "one_away": one_away}
    if s["mistakes"] <= 0:
        s["done"] = True; out.update(lost=True, solution=[{"category": g[0], "words": g[1], "level": i} for i, g in enumerate(groups) if i not in s["found"]])
    out.update(_conn_pub(s)); out["new_balance"] = u["bc_coins"]; return jsonify(out)


@arcade_bp.route("/api/arcade/connections/hint", methods=["POST"])
def conn_hint():
    u, err = _guard()
    if err: return err
    s = _conn_state(u, _body().get("session"))
    if not s: return jsonify({"error": "That puzzle isn't active."}), 400
    if s["hints"] >= 2: return jsonify({"error": "No more hints for this puzzle."}), 400
    if u.get("bc_coins", 0) < 10: return jsonify({"error": "A hint costs 10 BC Coins."}), 400
    g = next((g for i, g in enumerate(CONN[s["p"]]) if i not in s["found"]), None)
    if not g: return jsonify({"error": "Nothing left to hint."}), 400
    db.add_coins(u["username"], -10, "Connections hint"); s["hints"] += 1; db.save(); return jsonify({"pair": random.sample(g[1], 2), "new_balance": u["bc_coins"]})


@arcade_bp.route("/api/arcade/connections/life", methods=["POST"])
def conn_life():
    u, err = _guard()
    if err: return err
    s = _conn_state(u, _body().get("session"))
    if not s: return jsonify({"error": "That puzzle isn't active."}), 400
    if s["lives"] >= 2: return jsonify({"error": "You've bought the maximum extra lives."}), 400
    if u.get("bc_coins", 0) < 10: return jsonify({"error": "An extra life costs 10 BC Coins."}), 400
    db.add_coins(u["username"], -10, "Connections extra life"); s["lives"] += 1; s["mistakes"] += 1; db.save(); return jsonify({"mistakes_left": s["mistakes"], "new_balance": u["bc_coins"]})
