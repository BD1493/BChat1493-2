"""BC Coins (internal only, no real money), Tasks (earn), Marketplace (spend), admin tools, feature flags."""
import uuid, math, re
from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify
from db import db
from modules.utils import login_required, admin_required, current_user, feature_required, age_tier_for

economy_bp = Blueprint("economy", __name__)
T = lambda n, d, c, r=False, cd=0: {"name": n, "description": d, "coins": c, "repeatable": r, "cooldown_hours": cd, "active": True}
I = lambda n, d, p, cat, days=None, gp=False: {"name": n, "description": d, "price": p, "category": cat, "duration_days": days, "is_game_pass": gp, "gated_game_ids": [], "active": True}
DEFAULT_TASKS = {
    "complete_profile": T("Complete your profile", "Add a bio.", 15),
    "first_bm": T("Send your first BM", "Message another user.", 10),
    "first_room": T("Join your first room", "Join a private room.", 10),
    "create_room": T("Create a room", "Create a private room or group chat.", 10),
    "first_forum_post": T("Create your first forum post", "Post in any board.", 10),
    "first_game": T("Play a game", "Play any game once.", 5),
    "daily_login": T("Daily login", "Log in today.", 2, True, 20),
    "referral_signup": T("Referral bonus", "Someone signs up with your referral code.", 10, True, 0),
}
DEFAULT_ITEMS = {
    "colorful_username_1w": I("Colorful Username (1 week)", "Gradient username for 7 days.", 50, "cosmetic", 7),
    "colorful_username_1m": I("Colorful Username (1 month)", "Gradient username for 30 days.", 150, "cosmetic", 30),
    "extra_bm_capacity": I("Extra BM Capacity (30 days)", "Raises your daily BM limit.", 40, "communication", 30),
    "large_file_transfer": I("Large File Transfer (30 days)", "Raises your file transfer size cap.", 60, "communication", 30),
    "watch_together_any_link": I("Watch Together: Any Link", "Unlock non-YouTube sources where technically supported.", 80, "feature"),
    "game_pass_7d": I("Game Pass (7 days)", "All premium games for 7 days.", 100, "game_pass", 7, True),
    "game_pass_30d": I("Game Pass (30 days)", "All premium games for 30 days.", 300, "game_pass", 30, True),
}


def _defaults():
    if not db.data["tasks"]: db.data["tasks"] = {k: dict(v) for k, v in DEFAULT_TASKS.items()}
    if not db.data["marketplace_items"]: db.data["marketplace_items"] = {k: dict(v) for k, v in DEFAULT_ITEMS.items()}


def complete_task(username, task_id):
    """Award coins. Idempotent for one-time tasks; honors cooldown for repeatable ones."""
    _defaults(); task, user = db.data["tasks"].get(task_id), db.data["users"].get(username)
    if not task or not user or not task.get("active", True) or not db.feature_enabled("tasks"): return False
    done = user.setdefault("completed_tasks", {}); last = done.get(task_id)
    if last:
        if not task.get("repeatable"): return False
        cd = task.get("cooldown_hours", 0)
        if cd and datetime.now(timezone.utc) - datetime.fromisoformat(last) < timedelta(hours=cd): return False
    done[task_id] = datetime.now(timezone.utc).isoformat()
    db.add_coins(username, task["coins"], f"Task: {task['name']}"); db.save(); return True


def is_item_active(user, item_id):
    e = (user.get("inventory") or {}).get(item_id)
    return bool(e) and (e.get("expires_at") is None or datetime.fromisoformat(e["expires_at"]) > datetime.now(timezone.utc))


def has_active_game_pass(user):
    _defaults()
    items = db.data["marketplace_items"]
    return any(items.get(i, {}).get("is_game_pass") and is_item_active(user, i) for i in (user.get("inventory") or {}))


def can_play_game(user, game_id, premium_ids):
    return game_id not in premium_ids or has_active_game_pass(user) or is_item_active(user, f"game_unlock_{game_id}")


@economy_bp.route("/api/economy/balance")
@login_required
def balance(): return jsonify({"bc_coins": current_user().get("bc_coins", 0)})


@economy_bp.route("/api/economy/ledger")
@login_required
def ledger():
    u = current_user()["username"]; n = max(1, min(int(request.args.get("limit", 100) or 100), 500)); return jsonify({"ledger": [e for e in db.data["coin_ledger"] if e["username"] == u][-n:]})


@economy_bp.route("/api/tasks")
@login_required
@feature_required("tasks")
def list_tasks():
    _defaults(); done = current_user().get("completed_tasks", {})
    return jsonify({"tasks": [{"id": i, **t, "last_completed_at": done.get(i)} for i, t in db.data["tasks"].items() if t.get("active", True)]})


@economy_bp.route("/api/tasks/<task_id>/claim", methods=["POST"])
@login_required
@feature_required("tasks")
def claim_task(task_id):
    ok = complete_task(current_user()["username"], task_id); return jsonify({"success": ok}), (200 if ok else 400)


@economy_bp.route("/api/marketplace/items")
@login_required
@feature_required("marketplace")
def list_items():
    _defaults(); u = current_user()
    return jsonify({"items": [{"id": i, **it, "owned_active": is_item_active(u, i)} for i, it in db.data["marketplace_items"].items() if it.get("active", True)]})


@economy_bp.route("/api/marketplace/purchase", methods=["POST"])
@login_required
@feature_required("marketplace")
def purchase():
    _defaults()
    u = current_user(); iid = (request.get_json(force=True, silent=True) or {}).get("item_id"); item = db.data["marketplace_items"].get(iid)
    if not item or not item.get("active", True): return jsonify({"error": "Item not found."}), 404
    if u.get("bc_coins", 0) < item["price"]: return jsonify({"error": "Not enough BC Coins."}), 400
    db.add_coins(u["username"], -item["price"], f"Purchased: {item['name']}")
    old = (u.get("inventory") or {}).get(iid); base = datetime.now(timezone.utc)
    if old and old.get("expires_at") and datetime.fromisoformat(old["expires_at"]) > base: base = datetime.fromisoformat(old["expires_at"])
    exp = (base + timedelta(days=item["duration_days"])).isoformat() if item.get("duration_days") else None
    u.setdefault("inventory", {})[iid] = {"expires_at": exp, "purchased_at": datetime.now(timezone.utc).isoformat()}
    if item.get("grants"):
        from modules.passes import record_purchase; record_purchase(u, iid, item)
    db.save(); return jsonify({"success": True, "new_balance": u["bc_coins"]})


@economy_bp.route("/api/marketplace/inventory")
@login_required
def inventory():
    u = current_user(); items = db.data["marketplace_items"]
    return jsonify({"inventory": [{"id": i, "name": items.get(i, {}).get("name", i), "active": is_item_active(u, i), **e} for i, e in (u.get("inventory") or {}).items()]})


def _crud(table, fields, label):
    def lst():
        _defaults(); return jsonify({label: db.data[table]})
    def create():
        d = request.get_json(force=True, silent=True) or {}; i = d.get("id") or uuid.uuid4().hex[:10]
        db.data[table][i] = {**{k: d.get(k) for k in fields}, "active": True}; db.save(); return jsonify({"success": True, "id": i}), 201
    def update(i):
        if request.method == "DELETE": db.data[table].pop(i, None); db.save(); return jsonify({"success": True})
        rec = db.data[table].get(i)
        if not rec: return jsonify({"error": "Not found."}), 404
        old_price = rec.get("price"); rec.update({k: v for k, v in (request.get_json(force=True, silent=True) or {}).items() if k in fields + ["active"]})
        # price changes are announced centrally by modules/pricing.py (it sees every admin edit)
        db.save(); return jsonify({"success": True})
    return lst, create, update


for _t, _f, _l, _p in (("tasks", ["name", "description", "coins", "repeatable", "cooldown_hours"], "tasks", "tasks"),
                       ("marketplace_items", ["name", "description", "price", "category", "duration_days", "is_game_pass", "gated_game_ids", "grants", "refundable"], "items", "marketplace-items")):
    _a, _b, _c = _crud(_t, _f, _l)
    economy_bp.add_url_rule(f"/api/admin/{_p}", f"admin_{_p}_list", admin_required(_a), methods=["GET"])
    economy_bp.add_url_rule(f"/api/admin/{_p}", f"admin_{_p}_create", admin_required(_b), methods=["POST"])
    economy_bp.add_url_rule(f"/api/admin/{_p}/<i>", f"admin_{_p}_update", admin_required(_c), methods=["PUT", "DELETE"])


@economy_bp.route("/api/admin/give-coins", methods=["POST"])
@admin_required
def give_coins():
    d = request.get_json(force=True, silent=True) or {}; n = (d.get("username") or "").strip()
    if n not in db.data["users"]: return jsonify({"error": "User not found."}), 404
    db.add_coins(n, int(d.get("amount", 0)), d.get("reason") or "Admin grant"); db.save(); return jsonify({"success": True})


@economy_bp.route("/api/admin/grant-item", methods=["POST"])
@admin_required
def grant_item():
    _defaults()
    d = request.get_json(force=True, silent=True) or {}
    u, it = db.data["users"].get((d.get("username") or "").strip()), db.data["marketplace_items"].get(d.get("item_id"))
    if not u or not it: return jsonify({"error": "User or item not found."}), 404
    exp = (datetime.now(timezone.utc) + timedelta(days=it["duration_days"])).isoformat() if it.get("duration_days") else None
    u.setdefault("inventory", {})[d["item_id"]] = {"expires_at": exp, "granted_by_admin": True}; db.save(); return jsonify({"success": True})


@economy_bp.route("/api/admin/change-age", methods=["POST"])
@admin_required
def change_age():
    d = request.get_json(force=True, silent=True) or {}; u = db.data["users"].get((d.get("username") or "").strip())
    if not u: return jsonify({"error": "User not found."}), 404
    try: tier = age_tier_for(d.get("birthdate", ""))
    except (ValueError, TypeError): return jsonify({"error": "Invalid date."}), 400
    u["birthdate"], u["age_tier"] = d["birthdate"], tier; db.save(); return jsonify({"success": True, "age_tier": tier})


@economy_bp.route("/api/admin/feature-flags", methods=["GET", "POST"])
@admin_required
def feature_flags():
    if request.method == "POST":
        for f, v in ((request.get_json(force=True, silent=True) or {}).get("flags") or {}).items():
            if f in db.data["feature_flags"]: db.data["feature_flags"][f] = bool(v)
        db.save(); return jsonify({"success": True})
    return jsonify({"flags": db.data["feature_flags"]})


# ---------------- coin gifts (BC Coins have no cash value; limits curb alt-account farming) ----------------
def _settings():
    s = db.data.setdefault("economy_settings", {})
    return {"enabled": bool(s.get("enabled", True)), "max_per_transfer": int(s.get("max_per_transfer", 500)), "daily_cap": int(s.get("daily_cap", 1000)),
            "fee_percent": float(s.get("fee_percent", 0)), "min_account_age_hours": int(s.get("min_account_age_hours", 24))}


@economy_bp.route("/api/economy/transfer-settings")
@login_required
def transfer_settings():
    c = _settings(); sent = sum(t["amount"] for t in db.data["coin_transfers"] if t["from"] == current_user()["username"] and t["status"] == "completed" and _age_h(t["created_at"]) < 24)
    return jsonify({**c, "sent_today": sent})


def _age_h(iso): return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 3600


@economy_bp.route("/api/economy/transfer", methods=["POST"])
@login_required
@feature_required("coin_gifts")
def transfer():
    me = current_user(); d = request.get_json(force=True, silent=True) or {}; cfg = _settings()
    to = (d.get("to") or "").strip(); note = re.sub(r"\s+", " ", str(d.get("note") or "")).strip()[:100]
    try: amount = int(d.get("amount"))
    except (TypeError, ValueError): return jsonify({"error": "Enter a whole number of coins."}), 400
    if not cfg["enabled"]: return jsonify({"error": "Coin gifts are switched off right now."}), 403
    if me.get("is_temp"): return jsonify({"error": "Guest accounts can't send or receive coins — sign up for a full account."}), 403
    rec = db.data["users"].get(to)
    if not rec or to == me["username"]: return jsonify({"error": "Pick another user to send coins to."}), 404
    if rec.get("is_temp"): return jsonify({"error": "Guest accounts can't receive coins."}), 403
    if db.is_account_banned(me["username"]) or db.is_account_banned(to): return jsonify({"error": "That account can't be gifted right now."}), 403
    blocks = db.data.get("blocks", {})
    if to in blocks.get(me["username"], []) or me["username"] in blocks.get(to, []): return jsonify({"error": "You can't send coins to this user."}), 403
    if not db.can_dm(me["username"], to): return jsonify({"error": "Coins can only be sent between accounts in the same age tier, or family-linked accounts."}), 403
    if _age_h(me.get("created_at") or datetime.now(timezone.utc).isoformat()) < cfg["min_account_age_hours"]: return jsonify({"error": f"New accounts can send gifts after {cfg['min_account_age_hours']} hours."}), 403
    if amount < 1 or amount > cfg["max_per_transfer"]: return jsonify({"error": f"Gifts must be between 1 and {cfg['max_per_transfer']} coins."}), 400
    fee = math.ceil(amount * cfg["fee_percent"] / 100) if cfg["fee_percent"] > 0 else 0
    with db._lock:
        sent = sum(t["amount"] for t in db.data["coin_transfers"] if t["from"] == me["username"] and t["status"] == "completed" and _age_h(t["created_at"]) < 24)
        if sent + amount > cfg["daily_cap"]: return jsonify({"error": f"Daily gift limit reached ({cfg['daily_cap']} coins per 24h; you've sent {sent})."}), 429
        if me.get("bc_coins", 0) < amount + fee: return jsonify({"error": "Not enough BC Coins" + (f" (a {fee}-coin fee applies)." if fee else ".")}), 400
        tid = uuid.uuid4().hex[:10]
        db.add_coins(me["username"], -(amount + fee), f"Gift to {to}" + (f" — {note}" if note else ""))
        db.add_coins(to, amount, f"Gift from {me['username']}" + (f" — {note}" if note else ""))
        db.data["coin_transfers"].append({"id": tid, "from": me["username"], "to": to, "amount": amount, "fee": fee, "note": note, "status": "completed", "created_at": datetime.now(timezone.utc).isoformat()})
        db.data["coin_transfers"] = db.data["coin_transfers"][-5000:]; db.save()
    try:
        from modules.extensions import socketio
        from modules.push import send_push_to_user, is_user_inactive
        socketio.emit("coin_gift", {"from": me["username"], "amount": amount, "note": note}, room=f"user::{to}")
        if is_user_inactive(to): send_push_to_user(to, f"🎁 {me['username']} sent you {amount} BC Coins", note or "Open B-Chat1493 to see it", "/dashboard")
    except Exception: pass
    return jsonify({"success": True, "id": tid, "new_balance": me["bc_coins"], "fee": fee})


@economy_bp.route("/api/economy/transfers")
@login_required
def my_transfers():
    n = current_user()["username"]
    return jsonify({"transfers": [t for t in reversed(db.data["coin_transfers"]) if n in (t["from"], t["to"])][:50]})


@economy_bp.route("/api/admin/transfers")
@admin_required
def admin_transfers(): return jsonify({"transfers": list(reversed(db.data["coin_transfers"]))[:200], "settings": _settings()})


@economy_bp.route("/api/admin/transfers/<tid>/reverse", methods=["POST"])
@admin_required
def admin_reverse(tid):
    t = next((x for x in db.data["coin_transfers"] if x["id"] == tid), None)
    if not t or t["status"] != "completed": return jsonify({"error": "Transfer not found or already reversed."}), 404
    rec = db.data["users"].get(t["to"]); snd = db.data["users"].get(t["from"])
    if not rec or not snd: return jsonify({"error": "One of the accounts no longer exists."}), 400
    if rec.get("bc_coins", 0) < t["amount"]: return jsonify({"error": "The recipient has already spent those coins — use Give Coins to adjust manually."}), 400
    db.add_coins(t["to"], -t["amount"], f"Gift reversed by admin (from {t['from']})"); db.add_coins(t["from"], t["amount"] + t.get("fee", 0), f"Gift to {t['to']} reversed by admin")
    t["status"] = "reversed"; db.save(); return jsonify({"success": True})


@economy_bp.route("/api/admin/economy-settings", methods=["GET", "PUT"])
@admin_required
def admin_economy_settings():
    if request.method == "PUT":
        d = request.get_json(force=True, silent=True) or {}; s = db.data.setdefault("economy_settings", {})
        for k, cast, lo, hi in (("max_per_transfer", int, 1, 100000), ("daily_cap", int, 1, 1000000), ("fee_percent", float, 0, 50), ("min_account_age_hours", int, 0, 720), ("store_fee_percent", float, 0, 50), ("banner_fee", int, 0, 100000), ("survey_request_fee", int, 0, 100000)):
            if k in d:
                try: s[k] = min(max(cast(d[k]), lo), hi)
                except (TypeError, ValueError): pass
        if "enabled" in d: s["enabled"] = bool(d["enabled"])
        db.save(); return jsonify({"success": True, "settings": _settings()})
    return jsonify({"settings": _settings()})
