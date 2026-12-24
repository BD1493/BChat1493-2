"""Apps Pack 2 server features: Gacha, Stock Market (made-up companies), Room Decorator, Message in a Bottle, Translator proxy, admin settings.
Gacha and the stock market spend real BC Coins, so they share the arcade's daily loss cap (half for teens). Coins have no cash value."""
import math, os, random, re, secrets, time
import requests
from flask import Blueprint, request, jsonify
from db import db
from modules.utils import login_required, admin_required, current_user
from modules.arcade import _body, _today, _day, _guard, _limits

appsx_bp = Blueprint("appsx", __name__)
DEFAULTS = {"gacha_cost": 20, "gacha_pity": 30, "stock_fee_percent": 2, "stock_max_pos": 300, "bottle_daily_send": 3, "bottle_daily_open": 5}
RANGES = {"gacha_cost": (5, 200), "gacha_pity": (10, 100), "stock_fee_percent": (0, 10), "stock_max_pos": (50, 2000), "bottle_daily_send": (1, 10), "bottle_daily_open": (1, 30)}


def _cfg():
    s = db.data.setdefault("economy_settings", {}); out = {}
    for k, v in DEFAULTS.items():
        try: out[k] = int(s.get(k, v))
        except (TypeError, ValueError): out[k] = v
    return out


def _minor(u): return u.get("age_tier") == "minor"


# ======================= Gacha =======================
RAR = {"common": ("Common", 4), "rare": ("Rare", 12), "epic": ("Epic", 40), "legendary": ("Legendary", 150)}  # name, coins refunded for a duplicate
FIGS = [("pup", "Pixel Pup", "🐶", "common"), ("cat", "Byte Cat", "🐱", "common"), ("frog", "Glitch Frog", "🐸", "common"), ("fox", "Neon Fox", "🦊", "common"), ("bunny", "Cyber Bunny", "🐰", "common"),
        ("duck", "Robo Duck", "🦆", "common"), ("panda", "Laser Panda", "🐼", "common"), ("turtle", "Turbo Turtle", "🐢", "common"), ("bear", "Disco Bear", "🐻", "common"), ("owl", "Synth Owl", "🦉", "common"),
        ("wolf", "Plasma Wolf", "🐺", "rare"), ("tiger", "Holo Tiger", "🐯", "rare"), ("koala", "Quantum Koala", "🐨", "rare"), ("unicorn", "Starlight Unicorn", "🦄", "rare"), ("hawk", "Thunder Hawk", "🦅", "rare"), ("lion", "Magma Lion", "🦁", "rare"),
        ("dragon", "Aurora Dragon", "🐉", "epic"), ("phoenix", "Void Phoenix", "🔥", "epic"), ("whale", "Crystal Whale", "🐋", "epic"), ("guardian", "BC Prime Guardian", "🛡️", "legendary")]


def _roll(g, rnd=secrets.randbelow):
    lim = _cfg()["gacha_pity"]
    if g.get("pity", 0) + 1 >= lim: rar = "epic" if rnd(8) else "legendary"          # pity: a guaranteed epic (or better) after a long dry spell
    else:
        r = rnd(100); rar = "common" if r < 70 else "rare" if r < 92 else "epic" if r < 99 else "legendary"
    pool = [f for f in FIGS if f[3] == rar]; return pool[rnd(len(pool))]


def _gacha_state(u):
    g = u.get("gacha") or {"owned": {}, "pity": 0, "pulls": 0}; cap, _ = _limits(u); d = _day(u); c = _cfg()
    return {"cost": c["gacha_cost"], "pity": g.get("pity", 0), "pity_limit": c["gacha_pity"], "pulls": g.get("pulls", 0), "net_today": d["net"], "loss_cap": cap,
            "rates": {"common": 70, "rare": 22, "epic": 7, "legendary": 1}, "refunds": {k: v[1] for k, v in RAR.items()},
            "figures": [{"id": f[0], "name": f[1], "emoji": f[2], "rarity": f[3], "owned": g.get("owned", {}).get(f[0], 0)} for f in FIGS]}


@appsx_bp.route("/api/gacha/state")
def gacha_state():
    u = current_user()
    if not u or u.get("is_temp"): return jsonify({"error": "Log in with a full account."}), 401
    return jsonify(_gacha_state(u))


@appsx_bp.route("/api/gacha/pull", methods=["POST"])
def gacha_pull():
    u, err = _guard()
    if err: return err
    n = _body().get("n", 1)
    if n not in (1, 10): return jsonify({"error": "Pull 1 or 10."}), 400
    cost = _cfg()["gacha_cost"] * n; cap, _ = _limits(u); d = _day(u)
    if u.get("bc_coins", 0) < cost: return jsonify({"error": "Not enough BC Coins."}), 400
    if d["net"] - cost < -cap: return jsonify({"error": f"That would go past today's play limit ({cap} coins of losses). Take a break — it resets tomorrow! Coins have no cash value."}), 429
    g = u.setdefault("gacha", {"owned": {}, "pity": 0, "pulls": 0}); res = []; refund = 0
    with db._lock:
        db.add_coins(u["username"], -cost, f"Gacha ×{n}")
        for _ in range(n):
            f = _roll(g); new = f[0] not in g["owned"]; g["owned"][f[0]] = g["owned"].get(f[0], 0) + 1; r = 0 if new else RAR[f[3]][1]; refund += r
            g["pity"] = 0 if f[3] in ("epic", "legendary") else g.get("pity", 0) + 1; res.append({"id": f[0], "name": f[1], "emoji": f[2], "rarity": f[3], "new": new, "refund": r})
        if refund: db.add_coins(u["username"], refund, "Gacha duplicate refunds")
        g["pulls"] = g.get("pulls", 0) + n; d["net"] += refund - cost
        if len(g["owned"]) == len(FIGS) and "gacha_master" not in u.setdefault("badges", []): u["badges"].append("gacha_master")
        from modules.engage import bump; bump(u, "gacha_pull"); db.save()
    return jsonify({"results": res, "refund": refund, "new_balance": u["bc_coins"], **_gacha_state(u)})


# ======================= Stock market (made-up companies) =======================
TICKERS = {"NEON": ("Neon Industries", 50, .035), "BYTE": ("ByteWorks", 80, .02), "MOON": ("MoonMiners", 20, .06), "PIXL": ("Pixel Foods", 35, .025), "COOK": ("Cookie Corp", 120, .015), "ECHO": ("Echo Records", 60, .03)}
TICK = 300


def _market():
    m = db.data.setdefault("stock_market", {}); now = time.time()
    if not m.get("prices"): m.update(ts=now, prices={k: float(v[1]) for k, v in TICKERS.items()}, hist={k: [float(v[1])] for k, v in TICKERS.items()})
    steps = min(288, int((now - m["ts"]) // TICK))
    for _ in range(steps):
        for k, (nm, base, vol) in TICKERS.items():
            p = m["prices"][k]; p = p * math.exp(vol * random.gauss(0, 1) - .03 * math.log(p / base)); p = min(max(p, base * .25), base * 4); m["prices"][k] = round(p, 4)
            h = m["hist"].setdefault(k, []); h.append(m["prices"][k]); del h[:-96]
    if steps: m["ts"] = m["ts"] + steps * TICK if (now - m["ts"]) < 288 * TICK else now; db.save()
    return m


def _stock_limits(u):
    c = _cfg(); f = 2 if _minor(u) else 1; return c["stock_max_pos"] // f, 200 // f, c["stock_fee_percent"]


@appsx_bp.route("/api/stocks/market")
def stocks_market():
    with db._lock: m = _market()
    out = []
    for k, (nm, base, vol) in TICKERS.items():
        h = m["hist"].get(k, [base]); p = m["prices"][k]; prev = h[-2] if len(h) > 1 else p
        out.append({"sym": k, "name": nm, "price": round(p, 2), "change_pct": round((p / prev - 1) * 100, 2), "hist": [round(x, 2) for x in h[-48:]], "base": base})
    u = current_user(); mp, mt, fee = _stock_limits(u or {})
    return jsonify({"tickers": out, "tick_seconds": TICK, "next_tick_in": max(0, int(TICK - (time.time() - m["ts"]))), "fee_pct": fee, "max_position": mp, "max_trade": mt})


def _portfolio(u, m):
    pos = []; total = 0
    for k, p in (u.get("stocks") or {}).items():
        if k not in TICKERS or p["shares"] <= 0: continue
        val = p["shares"] * m["prices"][k]; total += val; pos.append({"sym": k, "name": TICKERS[k][0], "shares": round(p["shares"], 4), "cost": round(p["cost"], 2), "value": round(val, 2), "pnl": round(val - p["cost"], 2)})
    cap, _ = _limits(u); return {"positions": pos, "total_value": round(total, 2), "net_today": _day(u)["net"], "loss_cap": cap}


@appsx_bp.route("/api/stocks/portfolio")
def stocks_portfolio():
    u = current_user()
    if not u or u.get("is_temp"): return jsonify({"error": "Log in with a full account."}), 401
    with db._lock: m = _market()
    return jsonify(_portfolio(u, m))


@appsx_bp.route("/api/stocks/buy", methods=["POST"])
def stocks_buy():
    u, err = _guard()
    if err: return err
    d = _body(); sym = d.get("sym")
    try: coins = int(d.get("coins"))
    except (TypeError, ValueError): return jsonify({"error": "Enter a whole number of coins."}), 400
    if sym not in TICKERS: return jsonify({"error": "Unknown company."}), 404
    mp, mt, fee = _stock_limits(u); cap, _ = _limits(u); day = _day(u)
    if coins < 10 or coins > mt: return jsonify({"error": f"Each purchase is between 10 and {mt} coins."}), 400
    if u.get("bc_coins", 0) < coins: return jsonify({"error": "Not enough BC Coins."}), 400
    if day["net"] <= -cap: return jsonify({"error": f"You've reached today's play limit ({cap} coins of losses) — new purchases pause until tomorrow. Coins have no cash value."}), 429
    if day["plays"].get("stock", 0) >= 60: return jsonify({"error": "That's a lot of trades today — take a break!"}), 429
    with db._lock:
        m = _market(); pos = u.setdefault("stocks", {}).setdefault(sym, {"shares": 0.0, "cost": 0.0})
        if pos["cost"] + coins > mp: return jsonify({"error": f"A single company is capped at {mp} coins invested."}), 400
        fee_c = math.ceil(coins * fee / 100); shares = (coins - fee_c) / m["prices"][sym]
        db.add_coins(u["username"], -coins, f"Stocks: buy {sym}"); pos["shares"] = round(pos["shares"] + shares, 6); pos["cost"] = round(pos["cost"] + coins, 4)
        day["net"] -= fee_c; day["plays"]["stock"] = day["plays"].get("stock", 0) + 1; from modules.engage import bump; bump(u, "stock_trade"); db.save()
    return jsonify({"success": True, "shares": round(shares, 4), "fee": fee_c, "new_balance": u["bc_coins"], **_portfolio(u, m)})


@appsx_bp.route("/api/stocks/sell", methods=["POST"])
def stocks_sell():
    u, err = _guard()
    if err: return err
    d = _body(); sym = d.get("sym")
    try: frac = float(d.get("fraction", 1))
    except (TypeError, ValueError): return jsonify({"error": "Bad amount."}), 400
    pos = (u.get("stocks") or {}).get(sym)
    if sym not in TICKERS or not pos or pos["shares"] <= 0: return jsonify({"error": "You don't own any of that."}), 400
    if not 0 < frac <= 1: return jsonify({"error": "Sell between 0 and 100%."}), 400
    _, _, fee = _stock_limits(u); day = _day(u)
    with db._lock:
        m = _market(); sh = pos["shares"] * frac; gross = sh * m["prices"][sym]; payout = int(gross * (1 - fee / 100)); basis = pos["cost"] * frac
        pos["shares"] = round(pos["shares"] - sh, 6); pos["cost"] = round(pos["cost"] - basis, 4)
        if pos["shares"] < 1e-6: u["stocks"].pop(sym, None)
        if payout: db.add_coins(u["username"], payout, f"Stocks: sell {sym}")
        day["net"] += int(round(payout - basis)); day["plays"]["stock"] = day["plays"].get("stock", 0) + 1; from modules.engage import bump; bump(u, "stock_trade"); db.save()
    return jsonify({"success": True, "payout": payout, "pnl": round(payout - basis, 2), "new_balance": u["bc_coins"], **_portfolio(u, m)})


# ======================= Room decorator =======================
def _it(n, e, w, h, pack=None): return {"name": n, "emoji": e, "w": w, "h": h, "pack": pack}
ROOM_ITEMS = {"bed": _it("Bed", "🛏️", 2, 2), "sofa": _it("Sofa", "🛋️", 2, 1), "plant": _it("Plant", "🪴", 1, 1), "lamp": _it("Lamp", "💡", 1, 1), "shelf": _it("Bookshelf", "📚", 1, 2), "tv": _it("TV", "📺", 2, 1), "rug": _it("Rug", "🟫", 2, 2),
              "window": _it("Window", "🪟", 1, 1), "clock": _it("Clock", "🕒", 1, 1), "picture": _it("Picture", "🖼️", 1, 1), "cat": _it("Cat", "🐈", 1, 1), "trophy": _it("Trophy", "🏆", 1, 1), "guitar": _it("Guitar", "🎸", 1, 1), "pc": _it("Computer", "💻", 1, 1),
              "fireplace": _it("Fireplace", "🔥", 2, 1, "room_cozy"), "teapot": _it("Tea", "☕", 1, 1, "room_cozy"), "candle": _it("Candle", "🕯️", 1, 1, "room_cozy"), "teddy": _it("Teddy", "🧸", 1, 1, "room_cozy"), "yarn": _it("Yarn", "🧶", 1, 1, "room_cozy"), "lantern": _it("Lantern", "🏮", 1, 1, "room_cozy"),
              "arcade": _it("Arcade cabinet", "🕹️", 1, 2, "room_neon"), "disco": _it("Disco ball", "🪩", 1, 1, "room_neon"), "speaker": _it("Speaker", "🔊", 1, 1, "room_neon"), "vinyl": _it("Vinyl", "💿", 1, 1, "room_neon"), "orb": _it("Crystal orb", "🔮", 1, 1, "room_neon"), "bolt": _it("Neon bolt", "⚡", 2, 1, "room_neon"),
              "rocket": _it("Rocket", "🚀", 1, 2, "room_space"), "planet": _it("Planet", "🪐", 2, 2, "room_space"), "telescope": _it("Telescope", "🔭", 1, 1, "room_space"), "alien": _it("Alien", "👽", 1, 1, "room_space"), "sat": _it("Satellite", "🛰️", 1, 1, "room_space"), "moon": _it("Moon", "🌙", 1, 1, "room_space")}
WALLS = ["#1b2540", "#2a1b40", "#143a2a", "#402a1b", "#2b2f3a", "#3a1b2a"]; FLOORS = ["#3a3f55", "#4a3f2f", "#2f4a3f", "#222222", "#5a4a5a"]; COLS, ROWS, MAXI = 12, 8, 40


def room_validate(layout, owned):
    err, out, occ = [], [], set()
    if not isinstance(layout, dict) or not isinstance(layout.get("items"), list): return None, ["Bad room data."]
    if len(layout["items"]) > MAXI: err.append(f"Up to {MAXI} items.")
    for it in layout["items"][:MAXI]:
        c = ROOM_ITEMS.get(it.get("id")) if isinstance(it, dict) else None
        if not c: err.append("Unknown item."); continue
        if c["pack"] and c["pack"] not in owned: err.append(f"“{c['name']}” needs the {c['pack']} pack."); continue
        x, y = it.get("x"), it.get("y")
        if type(x) is not int or type(y) is not int or x < 0 or y < 0 or x + c["w"] > COLS or y + c["h"] > ROWS: err.append(f"“{c['name']}” is outside the room."); continue
        cells = {(x + a, y + b) for a in range(c["w"]) for b in range(c["h"])}
        if cells & occ: err.append(f"“{c['name']}” overlaps another item."); continue
        occ |= cells; out.append({"id": it["id"], "x": x, "y": y})
    wall, floor = layout.get("wall", 0), layout.get("floor", 0)
    if type(wall) is not int or not 0 <= wall < len(WALLS): wall = 0
    if type(floor) is not int or not 0 <= floor < len(FLOORS): floor = 0
    return ({"items": out, "wall": wall, "floor": floor}, err)


@appsx_bp.route("/api/room/catalog")
def room_catalog():
    u = current_user(); own = set(u.get("app_unlocks", [])) if u else set()
    return jsonify({"items": ROOM_ITEMS, "walls": WALLS, "floors": FLOORS, "cols": COLS, "rows": ROWS, "max": MAXI, "owned": sorted(own)})


@appsx_bp.route("/api/room", methods=["GET", "PUT"])
@login_required
def room_mine():
    u = current_user()
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to keep a room."}), 403
    rooms = db.data.setdefault("rooms", {})
    if request.method == "GET": return jsonify(rooms.get(u["username"]) or {"items": [], "wall": 0, "floor": 0})
    lay, err = room_validate(_body(), set(u.get("app_unlocks", [])))
    if err: return jsonify({"error": err[0], "errors": err}), 400
    lay["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()); rooms[u["username"]] = lay
    from modules.engage import bump; bump(u, "room_save"); db.save(); return jsonify({"success": True})


@appsx_bp.route("/api/room/<name>")
@login_required
def room_visit(name):
    u = current_user()
    if name != u["username"] and not (db.are_friends(u["username"], name) and db.can_dm(u["username"], name)): return jsonify({"error": "You can visit the rooms of your friends."}), 403
    if name not in db.data["users"]: return jsonify({"error": "No such user."}), 404
    return jsonify({"owner": name, **(db.data.setdefault("rooms", {}).get(name) or {"items": [], "wall": 0, "floor": 0})})


# ======================= Message in a bottle (every message is approved by the admin first) =======================
_CONTACT = re.compile(r"(https?://|www\.|[\w.+-]+@[\w-]+\.[\w.]+|\b\d{3}[\s.-]?\d{3}[\s.-]?\d{4}\b|@\w{3,}|discord\.gg|\.com\b|\.net\b|\.org\b)", re.I)


def _bottles(): return db.data.setdefault("bottles", {})


@appsx_bp.route("/api/bottle/send", methods=["POST"])
def bottle_send():
    u, err = _guard()
    if err: return err
    text = re.sub(r"\s+", " ", str(_body().get("text") or "")).strip(); day = _day(u); lim = _cfg()["bottle_daily_send"]
    if not 5 <= len(text) <= 140: return jsonify({"error": "Bottles hold 5 to 140 characters."}), 400
    if _CONTACT.search(text): return jsonify({"error": "Bottles can't include links, emails, phone numbers or @names — keep it anonymous and kind."}), 400
    if re.search(r"(.)\1{7,}", text): return jsonify({"error": "That looks like spam — try a real message."}), 400
    if day["plays"].get("bottle_send", 0) >= lim: return jsonify({"error": f"You've sent {lim} bottles today — the sea needs a rest!"}), 429
    if any(b["text"].lower() == text.lower() for b in _bottles().values()): return jsonify({"error": "That bottle has already been sent."}), 400
    bid = secrets.token_hex(5); _bottles()[bid] = {"id": bid, "text": text, "title": text[:60], "description": text, "owner": u["username"], "tier": u.get("age_tier", "adult"), "status": "pending", "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "reports": [], "seen": 0}
    day["plays"]["bottle_send"] = day["plays"].get("bottle_send", 0) + 1; db.save(); return jsonify({"success": True, "message": "Your bottle is floating off — it will wash up once the admin approves it. 🌊"})


@appsx_bp.route("/api/bottle/open")
def bottle_open():
    u, err = _guard()
    if err: return err
    day = _day(u); lim = _cfg()["bottle_daily_open"]
    if day["plays"].get("bottle_open", 0) >= lim: return jsonify({"error": f"You've opened {lim} bottles today — come back tomorrow!"}), 429
    seen = u.setdefault("bottles_seen", [])
    pool = [b for b in _bottles().values() if b["status"] == "approved" and b["tier"] == u.get("age_tier", "adult") and b["owner"] != u["username"] and b["id"] not in seen]
    if not pool: return jsonify({"empty": True, "message": "The sea is quiet right now — no new bottles for you. 🌊"})
    b = random.choice(pool); seen.append(b["id"]); del seen[:-300]; b["seen"] += 1; day["plays"]["bottle_open"] = day["plays"].get("bottle_open", 0) + 1; db.save()
    return jsonify({"id": b["id"], "text": b["text"], "left": lim - day["plays"]["bottle_open"]})


@appsx_bp.route("/api/bottle/report", methods=["POST"])
@login_required
def bottle_report():
    u = current_user(); bid = _body().get("id"); b = _bottles().get(bid)
    if not b or bid not in u.get("bottles_seen", []): return jsonify({"error": "You can only report bottles you opened."}), 400
    if u["username"] not in b["reports"]: b["reports"].append(u["username"])
    if len(b["reports"]) >= 3 and b["status"] == "approved": b["status"] = "pending"
    db.save(); return jsonify({"success": True})


@appsx_bp.route("/api/bottle/mine")
@login_required
def bottle_mine():
    u = current_user(); return jsonify({"bottles": [{"text": b["text"], "status": b["status"], "created_at": b["created_at"]} for b in _bottles().values() if b["owner"] == u["username"]][-20:]})


# ======================= Translator (MyMemory proxy) =======================
LANGS = {"en", "es", "fr", "de", "it", "pt", "nl", "ru", "ja", "ko", "zh-CN", "ar", "hi", "tr", "pl", "sv", "id", "vi", "uk"}
_tr = {}; _tr_site = {"day": "", "chars": 0}


@appsx_bp.route("/api/apps/translate", methods=["POST"])
@login_required
def translate():
    u = current_user(); d = _body(); text = str(d.get("text") or "").strip(); src, dst = d.get("from"), d.get("to")
    if not text or len(text) > 500: return jsonify({"error": "Type up to 500 characters."}), 400
    if src not in LANGS or dst not in LANGS or src == dst: return jsonify({"error": "Pick two different languages."}), 400
    now = time.time(); hits = [t for t in _tr.get(u["username"], []) if now - t < 3600]
    if len(hits) >= 30: return jsonify({"error": "That's 30 translations this hour — try again later."}), 429
    if _tr_site["day"] != _today(): _tr_site.update(day=_today(), chars=0)
    if _tr_site["chars"] + len(text) > 4500: return jsonify({"error": "The free translation service has reached its daily limit — try again tomorrow."}), 503
    params = {"q": text, "langpair": f"{src}|{dst}"}
    if os.environ.get("MYMEMORY_EMAIL"): params["de"] = os.environ["MYMEMORY_EMAIL"]
    try: r = requests.get("https://api.mymemory.translated.net/get", params=params, timeout=10).json()
    except (requests.RequestException, ValueError): return jsonify({"error": "The translation service is unreachable right now."}), 502
    out = (r.get("responseData") or {}).get("translatedText")
    if str(r.get("responseStatus")) != "200" or not out: return jsonify({"error": "The service couldn't translate that."}), 502
    hits.append(now); _tr[u["username"]] = hits; _tr_site["chars"] += len(text); return jsonify({"text": out, "note": "Machine translation (MyMemory) — double-check anything important."})


# ======================= admin =======================
@appsx_bp.route("/api/admin/appsx", methods=["GET", "PUT"])
@admin_required
def admin_appsx():
    if request.method == "GET": return jsonify({"settings": _cfg(), "ranges": RANGES})
    d = _body(); k = d.get("key")
    if k not in DEFAULTS: return jsonify({"error": "Unknown setting."}), 404
    try: v = int(d.get("value"))
    except (TypeError, ValueError): return jsonify({"error": "Enter a whole number."}), 400
    lo, hi = RANGES[k]
    if not lo <= v <= hi: return jsonify({"error": f"Must be between {lo} and {hi}."}), 400
    db.data.setdefault("economy_settings", {})[k] = v; db.save(); return jsonify({"success": True, "settings": _cfg()})
