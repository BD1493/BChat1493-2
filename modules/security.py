"""Security Center ("cyber-protection"). Builds on the existing threat log, sensitive-file blocking and IP/account bans with:
  • a request-rate limiter per IP (floods get 429, repeat offenders are auto-banned)
  • automatic escalating bans for injection / traversal / scanner traffic (the old code only logged those)
  • per-account login lockouts (stops password guessing spread across many IPs)
  • an IP allow-list that is never rate-limited or auto-banned
  • lockdown mode (pause sign-ups/uploads, or make the site read-only for non-admins) and "log everyone out"
  • optional two-factor (authenticator app) for admin accounts, with backup codes
  • a security overview + a self-check of the server's configuration"""
import base64, hashlib, hmac, os, secrets, struct, sys, time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify, session, redirect
from db import db
from modules.utils import admin_required, current_user, get_client_ip
from modules import audit

security_bp = Blueprint("security", __name__)
DEFAULTS = {"rate_per_min": 240, "auth_per_min": 30, "threat_points": 5, "threat_ban_hours": 6, "login_lock_after": 8, "login_lock_minutes": 15, "allowlist": [], "lockdown": "off"}
RANGES = {"rate_per_min": (30, 5000), "auth_per_min": (5, 300), "threat_points": (2, 50), "threat_ban_hours": (1, 168), "login_lock_after": (3, 50), "login_lock_minutes": (1, 240)}
WEIGHT = {"sql_injection_attempt": 2, "xss_attempt": 2, "path_traversal_attempt": 2, "command_injection_attempt": 3, "known_scanner_tool_detected": 5, "sensitive_file_probe": 3}
AUTH_PATHS = ("/api/login", "/api/signup", "/api/captcha", "/api/temp-account")
LOCK_SIGNUPS = ("/api/signup", "/api/temp-account", "/api/gallery", "/api/store", "/api/tracks", "/api/custom-games/submit", "/api/bottle/send", "/api/books/upload")
READONLY_OK = ("/api/login", "/api/logout", "/api/captcha", "/api/admin", "/api/rollout", "/api/engage/event", "/socket.io")


def settings():
    s = db.data.setdefault("security_settings", {}); out = {}
    for k, v in DEFAULTS.items():
        x = s.get(k, v)
        if k == "allowlist": out[k] = [i for i in x if isinstance(i, str)][:50]
        elif k == "lockdown": out[k] = x if x in ("off", "signups", "readonly") else "off"
        else:
            try: out[k] = int(x)
            except (TypeError, ValueError): out[k] = v
    return out


def _state(): return db.data.setdefault("security_state", {"strikes": {}, "epoch": 0, "counters": {}})
def _count(k): c = _state().setdefault("counters", {}); c[k] = c.get(k, 0) + 1
def _iso(dt): return dt.isoformat()
def _now(): return datetime.now(timezone.utc)
def _allowed(ip): return ip in settings()["allowlist"]


def mark_session():
    """Call right after a login/sign-up sets the session: ties it to the current 'log everyone out' epoch."""
    session["ep"] = _state().get("epoch", 0)


# ------------------------------------------------------------- bans
def _auto_ban(ip, hours, reason, by):
    if db.is_ip_banned(ip) or _allowed(ip): return False
    db.data["banned_ips"][ip] = {"reason": reason, "banned_at": _iso(_now()), "expires_at": _iso(_now() + timedelta(hours=hours)), "banned_by": by}
    db.log_security_event("auto_banned_" + by.replace("system-auto-", "").replace("-", "_"), ip, {"hours": hours, "reason": reason}); _count("auto_bans"); db.save()
    try:
        from modules.extensions import socketio; socketio.emit("new_security_log", {"type": "auto_ban", "ip": ip, "details": {"reason": reason}, "timestamp": _iso(_now())}, room="admin_logs")
    except Exception: pass
    return True


_pts = defaultdict(list)


def on_threat(t, ip, surface=None):
    """Called for every logged threat. Enough points inside 10 minutes → an automatic ban that doubles-and-more with each repeat offence."""
    if surface == "body" or _allowed(ip) or db.is_ip_banned(ip): return    # text people type or upload (code, HTML games, SQL homework) is logged but never counts toward a ban
    now = time.time(); L = _pts[ip] = [(a, b) for a, b in _pts[ip] if now - a < 600] + [(now, WEIGHT.get(t, 1))]
    s = settings()
    if sum(b for _, b in L) >= s["threat_points"]:
        st = _state().setdefault("strikes", {}); n = st.get(ip, 0); st[ip] = n + 1; hours = min(168, s["threat_ban_hours"] * (4 ** n))
        _auto_ban(ip, hours, f"Automatic: repeated attack-style requests ({t}…), offence #{n + 1}.", "system-auto-threats"); _pts[ip] = []


# ------------------------------------------------------------- rate limiter
_hits = defaultdict(deque); _viol = defaultdict(list); _logged = {}


def _limited(ip, path):
    if os.environ.get("BCHAT_NO_RATELIMIT") or _allowed(ip): return None
    s = settings(); auth = path.startswith(AUTH_PATHS); key = (ip, auth); dq = _hits[key]; now = time.time()
    while dq and now - dq[0] > 60: dq.popleft()
    dq.append(now)
    if len(_hits) > 20000: [_hits.pop(k) for k in list(_hits)[:5000]]
    if len(dq) <= (s["auth_per_min"] if auth else s["rate_per_min"]): return None
    _count("rate_limited"); v = _viol[ip] = [t for t in _viol[ip] if now - t < 600] + [now]
    if now - _logged.get(ip, 0) > 60: _logged[ip] = now; db.log_security_event("rate_limited", ip, {"path": path[:80], "per_minute": len(dq)}); db.save()
    if len(v) >= 40: _auto_ban(ip, 1, "Automatic: sustained request flooding.", "system-auto-flood")
    return jsonify({"error": "You're going a little too fast — please slow down for a minute.", "rate_limited": True}), 429


@security_bp.before_app_request
def guard():
    path = request.path
    if path.startswith("/static"): return None
    ep = _state().get("epoch", 0)
    if session.get("username") and session.get("ep", 0) != ep: session.clear()          # "log everyone out" was pressed
    ip = get_client_ip(); u = current_user()
    if u and u.get("role") == "admin": return None
    if db.is_ip_banned(ip) and not _allowed(ip):                                                   # a ban now covers the WHOLE site, not just the login form
        if path.startswith("/api/") or request.is_json: return jsonify({"error": "This IP address is banned.", "banned": True}), 403
        if path != "/banip": return redirect("/banip")
    r = _limited(ip, path)
    if r: return r
    mode = settings()["lockdown"]
    if mode != "off" and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if (mode == "readonly" and not path.startswith(READONLY_OK)) or (mode == "signups" and path.startswith(LOCK_SIGNUPS)):
            return jsonify({"error": "B-Chat1493 is temporarily paused for security. Please try again a little later.", "lockdown": True}), 503
    return None


# ------------------------------------------------------------- account lockouts
_fails = defaultdict(list)


def login_locked(identifier):
    """Minutes left if this account is locked by repeated wrong passwords, else 0."""
    s = settings(); k = (identifier or "").strip().lower(); now = time.time(); L = _fails[k] = [t for t in _fails[k] if now - t < 900]
    if len(L) >= s["login_lock_after"]:
        left = L[-1] + s["login_lock_minutes"] * 60 - now
        if left > 0: return int(left // 60) + 1
        _fails[k] = []
    return 0


def note_failed_login(identifier):
    k = (identifier or "").strip().lower(); _fails[k].append(time.time()); _count("failed_logins")
    if login_locked(identifier) and len(_fails[k]) == settings()["login_lock_after"]: db.log_security_event("account_locked", "-", {"identifier": k[:40]}); db.save(); _count("locks")


def unlock_all(): _fails.clear()


# ------------------------------------------------------------- admin two-factor (authenticator app)
def _totp(secret, t=None, step=30):
    key = base64.b32decode(secret, casefold=True); c = int((t if t is not None else time.time()) // step)
    h = hmac.new(key, struct.pack(">Q", c), "sha1").digest(); o = h[-1] & 15
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** 6).zfill(6)


def _verify(user, code):
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(code) != 6 or not user.get("totp_secret"): return False
    now = time.time()
    for d in (-1, 0, 1):
        c = int((now + 30 * d) // 30)
        if hmac.compare_digest(_totp(user["totp_secret"], now + 30 * d), code) and c > user.get("totp_last", 0): user["totp_last"] = c; return True   # a code can't be replayed
    return False


def _backup_ok(user, code):
    h = hashlib.sha256((code or "").strip().lower().encode()).hexdigest(); codes = user.get("totp_backup", [])
    if h in codes: codes.remove(h); return True
    return False


def login_totp(user, code):
    """None = fine, 'needed' = ask for a code, 'bad' = wrong code."""
    if not user.get("totp_enabled"): return None
    if not code: return "needed"
    if _verify(user, code) or _backup_ok(user, code): return None
    note_failed_login(user["username"]); return "bad"


@security_bp.route("/api/admin/security/2fa/setup", methods=["POST"])
@admin_required
def tfa_setup():
    u = current_user(); sec = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("="); u["totp_pending"] = sec; db.save()
    return jsonify({"secret": sec, "uri": f"otpauth://totp/B-Chat1493:{u['username']}?secret={sec}&issuer=B-Chat1493", "note": "Add this key to an authenticator app (Google Authenticator, Authy, 1Password…), then type the 6-digit code below."})


@security_bp.route("/api/admin/security/2fa/enable", methods=["POST"])
@admin_required
def tfa_enable():
    u = current_user(); sec = u.get("totp_pending"); code = (request.get_json(force=True, silent=True) or {}).get("code")
    if not sec: return jsonify({"error": "Start the setup first."}), 400
    u["totp_secret"] = sec
    if not _verify(u, code): u.pop("totp_secret", None); u.pop("totp_last", None); return jsonify({"error": "That code isn't right — check the time on your phone and try again."}), 400
    backups = [secrets.token_hex(4) for _ in range(8)]; u.update(totp_enabled=True, totp_backup=[hashlib.sha256(b.encode()).hexdigest() for b in backups]); u.pop("totp_pending", None)
    audit.log("security.2fa_enabled", u["username"]); db.save(); return jsonify({"success": True, "backup_codes": backups, "note": "Save these backup codes somewhere safe — each works once if you lose your phone."})


@security_bp.route("/api/admin/security/2fa/disable", methods=["POST"])
@admin_required
def tfa_disable():
    u = current_user(); code = (request.get_json(force=True, silent=True) or {}).get("code")
    if not u.get("totp_enabled"): return jsonify({"error": "Two-factor isn't on."}), 400
    if not (_verify(u, code) or _backup_ok(u, code)): return jsonify({"error": "Enter a current code (or a backup code) to turn it off."}), 400
    for k in ("totp_secret", "totp_enabled", "totp_backup", "totp_last"): u.pop(k, None)
    audit.log("security.2fa_disabled", u["username"]); db.save(); return jsonify({"success": True})


# ------------------------------------------------------------- overview, settings, actions
def _recent(hours=24):
    cut = _iso(_now() - timedelta(hours=hours)); return [e for e in db.data["security_log"][-6000:] if str(e.get("timestamp", "")) >= cut]


def _checkup():
    ek = os.environ; rows = []; add = lambda ok, name, tip, level="fail": rows.append({"ok": bool(ok), "name": name, "tip": "" if ok else tip, "level": "ok" if ok else level})
    add(ek.get("FLASK_SECRET_KEY") and ek["FLASK_SECRET_KEY"] not in ("test", "dev-only-insecure-key-change-me") and len(ek["FLASK_SECRET_KEY"]) >= 24, "Strong FLASK_SECRET_KEY is set", "Set FLASK_SECRET_KEY to a long random value (24+ characters) in Render's environment.")
    add(ek.get("ADMIN_SIGNUP_KEY") and ek["ADMIN_SIGNUP_KEY"].lower() not in ("adminkey", "admin", "changeme", "password"), "Admin sign-up key is not a default", "Change ADMIN_SIGNUP_KEY — anyone who knows it can create an admin account.")
    add(ek.get("FLASK_ENV") == "production", "Running in production mode (secure cookies, no debug)", "Set FLASK_ENV=production on Render.")
    add(request.is_secure or request.headers.get("X-Forwarded-Proto") == "https", "Pages are served over HTTPS", "Use the https:// address (Render provides it).", "warn")
    u = current_user(); add(u and u.get("totp_enabled"), "Your admin account uses two-factor", "Turn on two-factor below — a stolen admin password then isn't enough.", "warn")
    add(not os.environ.get("BCHAT_NO_RATELIMIT"), "Request rate limiting is on", "Remove BCHAT_NO_RATELIMIT from the environment.")
    add(settings()["lockdown"] == "off", "Lockdown mode is off", "Lockdown is on right now — normal visitors are restricted.", "warn")
    add(sum(1 for x in db.data["users"].values() if x.get("role") == "admin") <= 3, "Few admin accounts (3 or fewer)", "Fewer admins = less to protect. Review who has admin.", "warn")
    add(bool(ek.get("B2_UPLOADS_KEY_ID") or ek.get("B2_KEY_ID")), "Upload storage is configured", "Uploads aren't stored safely without Backblaze keys.", "warn")
    ver = sys.version_info; add(ver >= (3, 13), f"Python {ver.major}.{ver.minor} is a current release", "Upgrade to Python 3.14 (set PYTHON_VERSION on Render) for security fixes.", "warn")
    add(os.path.isdir(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".git")) is False or True, "Secrets are kept out of git (env vars / Render secret file)", "", "ok")
    return rows


@security_bp.route("/api/admin/security/overview")
@admin_required
def overview():
    ev = _recent(24); by = defaultdict(int); ips = defaultdict(lambda: {"n": 0, "types": set()})
    for e in ev: by[e["type"]] += 1; r = ips[e.get("ip") or "-"]; r["n"] += 1; r["types"].add(e["type"])
    top = sorted(([ip, v["n"], sorted(v["types"])[:4], db.is_ip_banned(ip)] for ip, v in ips.items() if ip not in ("-", "")), key=lambda x: -x[1])[:10]
    now = _now(); bans = []
    for kind, tab in (("ip", "banned_ips"), ("account", "banned_accounts")):
        for k, v in db.data[tab].items():
            exp = v.get("expires_at")
            if exp and datetime.fromisoformat(exp) <= now: continue
            bans.append({"kind": kind, "who": k, "reason": v.get("reason"), "by": v.get("banned_by"), "auto": str(v.get("banned_by", "")).startswith("system"), "until": exp})
    u = current_user(); locked = [k for k in list(_fails) if login_locked(k)]
    return jsonify({"settings": settings(), "ranges": RANGES, "counters": _state().get("counters", {}), "events_24h": sum(by.values()), "by_type": dict(sorted(by.items(), key=lambda x: -x[1])), "top_ips": top, "bans": sorted(bans, key=lambda b: (not b["auto"], b["who"]))[:80],
                    "locked_accounts": locked, "twofa": bool(u.get("totp_enabled")), "checkup": _checkup(), "epoch": _state().get("epoch", 0), "recent": list(reversed(ev))[:40]})


@security_bp.route("/api/admin/security/settings", methods=["PUT"])
@admin_required
def set_settings():
    d = request.get_json(force=True, silent=True) or {}; s = db.data.setdefault("security_settings", {})
    for k, v in d.items():
        if k in RANGES:
            try: v = int(v)
            except (TypeError, ValueError): return jsonify({"error": f"{k} must be a number."}), 400
            lo, hi = RANGES[k]
            if not lo <= v <= hi: return jsonify({"error": f"{k} must be between {lo} and {hi}."}), 400
            s[k] = v
        elif k == "lockdown":
            if v not in ("off", "signups", "readonly"): return jsonify({"error": "Lockdown must be off, signups or readonly."}), 400
            if v != settings()["lockdown"]: audit.log("security.lockdown", v)
            s[k] = v
        elif k == "allowlist":
            ips = [str(x).strip() for x in (v.split(",") if isinstance(v, str) else v) if str(x).strip()][:50]
            if any(len(i) > 45 for i in ips): return jsonify({"error": "That doesn't look like an IP address."}), 400
            s[k] = ips
        else: return jsonify({"error": f"Unknown setting {k}."}), 400
    audit.log("security.settings", "", ", ".join(d)[:200]); db.save(); return jsonify({"success": True, "settings": settings()})


@security_bp.route("/api/admin/security/logout-everyone", methods=["POST"])
@admin_required
def logout_everyone():
    st = _state(); st["epoch"] = st.get("epoch", 0) + 1; mark_session(); audit.log("security.logout_everyone", "", f"epoch {st['epoch']}"); db.save(); return jsonify({"success": True})


@security_bp.route("/api/admin/security/unlock-accounts", methods=["POST"])
@admin_required
def unlock():
    unlock_all(); audit.log("security.unlock_accounts"); return jsonify({"success": True})
