import re, secrets, functools
from datetime import date, datetime
from flask import session, request, redirect, url_for, jsonify, g
from user_agents import parse as parse_ua
from db import db

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_AGE = 13
DEVICE_COOKIE_NAME = "bchat_device_id"


def calculate_age(s):
    b = datetime.strptime(s, "%Y-%m-%d").date(); t = date.today()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


def age_tier_for(s): return "adult" if calculate_age(s) >= 18 else "minor"


def get_client_ip():
    x = request.headers.get("X-Forwarded-For", "")
    return x.split(",")[0].strip() if x else (request.remote_addr or "unknown")


def get_client_ua_info():
    raw = request.headers.get("User-Agent", ""); ua = parse_ua(raw)
    return {"raw": raw, "browser": f"{ua.browser.family} {ua.browser.version_string}".strip(),
            "os": f"{ua.os.family} {ua.os.version_string}".strip(), "device": ua.device.family,
            "is_mobile": ua.is_mobile, "is_bot": ua.is_bot}


def get_or_create_device_id():
    e = request.cookies.get(DEVICE_COOKIE_NAME)
    if e: return e
    if not getattr(g, "_new_device_id", None): g._new_device_id = secrets.token_urlsafe(24)
    return g._new_device_id


def mp_lock_status(user):
    if not user or not user.get("mp_enabled"): return False
    if get_or_create_device_id() in (user.get("trusted_device_ids") or []): return False
    return session.get("mp_unlocked_for") != user["username"]


def current_user():
    u = session.get("username"); return db.data["users"].get(u) if u else None


def login_required(view):
    @functools.wraps(view)
    def w(*a, **k):
        if not session.get("username"):
            if request.path.startswith("/api/"): return jsonify({"error": "authentication required"}), 401
            return redirect(url_for("login.login_page", next=request.path))
        return view(*a, **k)
    return w


def admin_required(view):
    @functools.wraps(view)
    def w(*a, **k):
        u = current_user()
        if not u or u.get("role") != "admin":
            if request.path.startswith("/api/"): return jsonify({"error": "admin access required"}), 403
            return redirect(url_for("app_routes.index"))
        return view(*a, **k)
    return w


def moderator_or_admin_required(permission=None):
    def deco(view):
        @functools.wraps(view)
        def w(*a, **k):
            u = current_user()
            if not u: return jsonify({"error": "authentication required"}), 401
            if u.get("role") == "admin": return view(*a, **k)
            if u.get("role") == "moderator":
                p = db.data["moderators"].get(u["username"], {}).get("permissions", {})
                if permission is None or p.get(permission): return view(*a, **k)
            return jsonify({"error": "insufficient permissions"}), 403
        return w
    return deco


def feature_required(flag):
    def deco(view):
        @functools.wraps(view)
        def w(*a, **k):
            if not db.feature_enabled(flag): return jsonify({"error": "This feature is currently disabled."}), 403
            return view(*a, **k)
        return w
    return deco


def ban_check():
    if db.is_ip_banned(get_client_ip()): return redirect(url_for("app_routes.banip_page"))
    u = current_user()
    if u and db.is_account_banned(u["username"]):
        session.clear(); return redirect(url_for("app_routes.banip_page"))
    return None
