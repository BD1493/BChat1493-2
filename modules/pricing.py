"""Price watcher: every price or fee we control is checked after every admin change. Any change is recorded in a price history and announced in the News
(drops 📉, rises 📈, new shop items 🆕). Quick repeat edits of the same price are merged into one news post. 'Price protection' refunds the difference to people who
bought something shortly before it got cheaper — it runs only as a dry run while the feature is in Admin preview."""
import time
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify
from db import db
from modules.utils import admin_required, current_user
from modules import audit

pricing_bp = Blueprint("pricing", __name__)
DEFAULTS = {"price_news": 1, "protection_days": 7}
KIND_LABEL = {"item": "Shop item", "unlock": "Upgrade", "arcade": "Arcade", "theme": "Theme", "avatar": "Avatar item", "pet": "Pet shop", "setting": "Fees & settings"}
_now_iso = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def settings():
    s = db.data.setdefault("price_settings", {}); out = {}
    for k, v in DEFAULTS.items():
        try: out[k] = int(s.get(k, v))
        except (TypeError, ValueError): out[k] = v
    return out


def snapshot():
    """Every priced thing → {key: {label, value, unit, kind}}."""
    from modules import arcade, engage, appsx
    S = {}
    def put(key, label, value, unit="coins", kind="item"): S[key] = {"label": label, "value": value, "unit": unit, "kind": kind}
    for iid, it in db.data["marketplace_items"].items():
        if isinstance(it.get("price"), (int, float)): put(f"item:{iid}", it.get("name", iid), it["price"], kind="item")
    for k, v in arcade._item_cfg().items(): put(f"unlock:{k}", v["name"], v["price"], kind="unlock")
    for g in arcade.ARCADE:
        c = arcade._cfg(g); put(f"arcade:{g}", f"{c['name']} entry fee", c["fee"], kind="arcade")
        for ik, iv in c["items"].items(): put(f"arcade:{g}:{ik}", f"{c['name']}: {iv['name']}", iv["price"], kind="arcade")
    for k, v in engage.THEMES.items(): put(f"theme:{k}", f"Theme: {v['name']}", engage._price("themes", k, v["price"]), kind="theme")
    for k, v in engage.AV.items():
        p = engage._price("avatar", k, v["price"])
        if v["price"] or p: put(f"avatar:{k}", f"Avatar: {v['name']}", p, kind="avatar")
    for k, v in engage.SPECIES.items():
        p = engage._price("pet", f"species:{k}", v[2])
        if v[2] or p: put(f"pet:species:{k}", f"Pet: {v[0]}", p, kind="pet")
    for k, v in engage.HATS.items(): put(f"pet:hat:{k}", f"Pet hat: {v[0]}", engage._price("pet", f"hat:{k}", v[2]), kind="pet")
    for k, v in engage.FOODS.items(): put(f"pet:food:{k}", f"Pet food: {v[0]}", engage._price("pet", f"food:{k}", v[2]), kind="pet")
    a = appsx._cfg(); put("setting:gacha_cost", "Gacha pull cost", a["gacha_cost"], kind="setting"); put("setting:stock_fee", "Stock market fee", a["stock_fee_percent"], "%", "setting")
    put("setting:collab_fee", "Collaboration session fee", int(db.data.get("economy_settings", {}).get("collab_fee", 10)), kind="setting")
    return S


def _state(): return db.data.setdefault("price_state", {"snap": None, "news": {}})


def ensure_baseline():
    st = _state()
    if st["snap"] is None: st["snap"] = {k: v["value"] for k, v in snapshot().items()}; db.save()


def _pct(old, new): return round((new - old) / old * 100) if old else None


def _news(key, label, new, unit, first_old, protect_line=""):
    from modules.hub import add_news
    if unit == "%": title, body = f"Fee change: {label}", f"{first_old}% → {new}%"
    else:
        drop = new < first_old; title = f"{'📉 Price drop' if drop else '📈 Price rise'}: {label}"
        p = _pct(first_old, new); body = (f"{first_old} → FREE!" if new == 0 else f"{first_old} → {new} BC Coins" + (f" ({'+' if p > 0 else ''}{p}%)" if p is not None else "")) + (protect_line if drop else "")
    st = _state()["news"]; prev = st.get(key)
    if prev and time.time() - prev["t"] < 600:                       # a quick second edit updates the same post instead of spamming the feed
        n = next((x for x in db.data["news"] if x["id"] == prev["id"]), None)
        if n:
            if prev["first"] == new: db.data["news"].remove(n); st.pop(key, None); return
            n.update(title=title[:150], body=body); prev["t"] = time.time(); return
    n = add_news("price", title, body, auto=True); st[key] = {"id": n["id"], "t": time.time(), "first": first_old}


def _protect(key, label, old, new):
    """Price protection: refund the difference to recent buyers. Dry run (log only) while the feature is in Admin preview."""
    from modules import rollout
    mode = rollout.cfg("price_protection")["state"]
    if mode not in ("preview", "beta", "live") or new >= old: return ""
    kind = key.split(":")[0]; days = settings()["protection_days"]; cut = datetime.now(timezone.utc) - timedelta(days=days); rows = []
    if kind == "item":
        iid = key.split(":", 1)[1]
        for p in db.data["pass_purchases"][-20000:]:
            eff = p.get("protected_to", p["price"])
            if p["item_id"] == iid and not p["refunded"] and eff > new and datetime.fromisoformat(p["at"]) >= cut and iid in (db.data["users"].get(p["user"], {}).get("inventory") or {}):
                rows.append((p["user"], eff, lambda p=p: p.__setitem__("protected_to", new)))
    else:
        reason = {"unlock": "Unlocked: ", "theme": "Theme: ", "avatar": "Avatar item: "}.get(kind) or ("Pet hat: " if key.startswith("pet:hat:") else None)
        nm = label if kind == "unlock" else label.split(": ", 1)[-1]
        if reason:
            own = {"unlock": lambda u: key.split(":", 1)[1] in u.get("app_unlocks", []), "theme": lambda u: key.split(":", 1)[1] in u.get("themes_owned", []), "avatar": lambda u: key.split(":", 1)[1] in u.get("avatar_items", []), "pet": lambda u: key.split(":")[2] in (u.get("pet") or {}).get("hats", [])}[kind]
            for e in db.data["coin_ledger"][-30000:]:
                if e["reason"] == reason + nm and e["amount"] < 0 and datetime.fromisoformat(e["created_at"]) >= cut:
                    u = db.data["users"].get(e["username"])
                    eff = u.get("price_protected", {}).get(str(e["id"]), -e["amount"]) if u else 0
                    if u and own(u) and eff > new: rows.append((e["username"], eff, lambda u=u, e=e: u.setdefault("price_protected", {}).__setitem__(str(e["id"]), new)))
    log = db.data.setdefault("price_protection_log", [])
    for user, paid, mark in rows:
        u = db.data["users"][user]; refund = paid - new; applies = mode == "live" or (mode == "beta" and rollout.visible("price_protection", u))
        if applies: db.add_coins(user, refund, f"Price protection: {label} dropped to {new}"); mark()
        log.append({"at": _now_iso(), "user": user, "item": label, "paid": paid, "now": new, "refund": refund, "applied": applies})
    del log[:-500]
    return f" Anyone who bought it in the last {days} days gets the difference back automatically." if mode == "live" else ""


def sync(silent=False):
    st = _state(); cur = snapshot()
    if st["snap"] is None: st["snap"] = {k: v["value"] for k, v in cur.items()}; db.save(); return
    prev = st["snap"]; u = current_user(); by = u["username"] if u else "system"; hist = db.data.setdefault("price_history", {}); changed = 0
    for k, v in cur.items():
        old = prev.get(k)
        if old is None:                                              # something new appeared; only admin-created shop items are announced
            if k.startswith("item:") and settings()["price_news"] and not silent:
                from modules.hub import add_news; add_news("price", f"🆕 New in the shop: {v['label']}", f"{v['value']} BC Coins" if v["value"] else "Free!", auto=True)
            hist.setdefault(k, []).append({"at": _now_iso(), "old": None, "new": v["value"], "by": by, "silent": silent}); changed += 1; continue
        if old == v["value"]: continue
        changed += 1; recent = st["news"].get(k) or {}; first = recent.get("first", old) if time.time() - recent.get("t", 0) < 600 else old
        hist.setdefault(k, []).append({"at": _now_iso(), "old": old, "new": v["value"], "by": by, "silent": silent}); del hist[k][:-30]
        line = _protect(k, v["label"], old, v["value"]) if v["unit"] == "coins" else ""
        if settings()["price_news"] and not silent: _news(k, v["label"], v["value"], v["unit"], first, line)
        audit.log("price.change", k, f"{old} → {v['value']}" + (" (silent)" if silent else ""))
    st["snap"] = {k: v["value"] for k, v in cur.items()}
    if changed: db.save()


@pricing_bp.before_app_request
def _baseline():
    if request.path.startswith("/api/admin/") and request.method != "GET": ensure_baseline()


@pricing_bp.after_app_request
def _after(resp):
    if request.path.startswith("/api/admin/") and request.method != "GET" and resp.status_code < 400 and not request.path.startswith("/api/admin/prices"):
        try: sync(silent=request.headers.get("X-Silent-Price") == "1")
        except Exception: pass
    return resp


@pricing_bp.route("/api/admin/prices")
@admin_required
def prices():
    ensure_baseline(); cur = snapshot(); hist = db.data.get("price_history", {}); rows = [{"key": k, **v, "group": KIND_LABEL[v["kind"]], "history": hist.get(k, [])[-5:]} for k, v in cur.items()]
    from modules import rollout; log = db.data.get("price_protection_log", [])
    return jsonify({"rows": rows, "settings": settings(), "protection": {"state": rollout.cfg("price_protection")["state"], "log": list(reversed(log))[:40], "would_refund": sum(x["refund"] for x in log if not x["applied"]), "refunded": sum(x["refund"] for x in log if x["applied"])},
                    "changes": sorted(([{"key": k, **h} for k, hs in hist.items() for h in hs]), key=lambda x: x["at"], reverse=True)[:40]})


@pricing_bp.route("/api/admin/prices/settings", methods=["PUT"])
@admin_required
def price_settings():
    d = request.get_json(force=True, silent=True) or {}; s = db.data.setdefault("price_settings", {})
    if "price_news" in d: s["price_news"] = 1 if d["price_news"] else 0
    if "protection_days" in d:
        try: n = int(d["protection_days"])
        except (TypeError, ValueError): return jsonify({"error": "Days must be a number."}), 400
        if not 1 <= n <= 60: return jsonify({"error": "Choose between 1 and 60 days."}), 400
        s["protection_days"] = n
    audit.log("price.settings", "", str(d)[:120]); db.save(); return jsonify({"success": True, "settings": settings()})
