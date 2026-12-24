"""app.py — B-Chat1493 entry point."""
# gevent's monkey-patch MUST be the very first thing that runs (before Flask/requests/ssl/socket/threading load).
try:
    from gevent import monkey
    monkey.patch_all()
    _GEVENT = True
except ImportError:
    _GEVENT = False

from modules.config_loader import load_all_config
load_all_config()  # env vars > Render Secret File > config.py > .env

import os, re
from datetime import datetime, timezone, timedelta
from flask import Flask, request, g, jsonify, render_template
from db import db
from modules.extensions import socketio
from modules.utils import ban_check, get_client_ip, DEVICE_COOKIE_NAME
from modules.app_routes import app_routes
from modules.signup import signup_bp
from modules.login import login_bp
from modules.dashboard import dashboard_bp
from modules.pchat import pchat_bp
from modules.prchat import prchat_bp
from modules.admin import admin_bp
from modules.captcha import captcha_bp
from modules.partners import partners_bp
from modules.push import push_bp
from modules.economy import economy_bp
from modules.friends import friends_bp
from modules.forums import forums_bp
from modules.inbox import inbox_bp
from modules.media import media_bp
from modules.assistant import assistant_bp
from modules.passes import passes_bp
from modules.streaming import streaming_bp
from modules.store import store_bp
from modules.music2 import music2_bp
from modules.arcade import arcade_bp
from modules.bcvideos import bcv_bp
from modules.engage import engage_bp
from modules.sb3 import sb3_bp
from modules.appsx import appsx_bp
from modules.rollout import rollout_bp
from modules import security
from modules.security import security_bp
from modules.audit import audit_bp
from modules.pricing import pricing_bp
from modules.hub import hub_bp, startup as hub_startup
from modules.socket_events import register_socket_events, ADMIN_LOG_ROOM

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=30 * 1024 * 1024, SECRET_KEY=os.environ.get("FLASK_SECRET_KEY", "dev-only-insecure-key-change-me"), SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("FLASK_ENV") == "production")
socketio.init_app(app, cors_allowed_origins=os.environ.get("SITE_BASE_URL", "*"),
                  async_mode=os.environ.get("SOCKETIO_ASYNC_MODE") or ("gevent" if _GEVENT else "threading"))
for bp in (app_routes, signup_bp, login_bp, dashboard_bp, pchat_bp, prchat_bp, admin_bp, captcha_bp, partners_bp, push_bp, economy_bp, friends_bp, forums_bp, inbox_bp, media_bp, assistant_bp, passes_bp, hub_bp, streaming_bp, store_bp, music2_bp, arcade_bp, bcv_bp, engage_bp, sb3_bp, appsx_bp, rollout_bp, audit_bp, security_bp, pricing_bp):
    app.register_blueprint(bp)
register_socket_events(socketio)
from modules.pchat import ensure_default_rooms
ensure_default_rooms()  # default lobby + VVS room exist from first boot
hub_startup()  # seeds the pass catalogue, migrates the daily-login task

R = lambda *ps: [re.compile(p, re.I) for p in ps]
THREATS = {
    "sql_injection_attempt": R(r"union\s+select", r"\bor\s+1\s*=\s*1\b", r"drop\s+table", r"insert\s+into", r"xp_cmdshell", r"--\s*$", r"'\s*or\s*'1'\s*=\s*'1", r";\s*--", r"\bexec(\s|\()+\s*sp_"),
    "xss_attempt": R(r"<script", r"onerror\s*=", r"onload\s*=", r"javascript:", r"<img[^>]+onerror", r"document\.cookie"),
    "path_traversal_attempt": R(r"\.\./", r"\.\.\\", r"\betc/passwd\b", r"boot\.ini"),
    "command_injection_attempt": R(r";\s*rm\s+-rf", r"\|\s*nc\s", r"`.*`", r"\$\([^)]*\)", r"&&\s*curl", r"wget\s+http"),
}
SENSITIVE = R(r"\.env$", r"\.git/", r"wp-admin", r"phpmyadmin", r"secret\.key$", r"database\.json", r"config\.py$", r"\.pem$", r"id_rsa", r"\.pyc$", r"__pycache__")
SCANNERS = R(r"nmap", r"sqlmap", r"nikto", r"burpsuite|burp\s*suite", r"skipfish", r"masscan", r"acunetix", r"metasploit", r"dirbuster", r"gobuster", r"wpscan", r"nessus", r"zap\b")
_probes = {}


def _flat(o, depth=0):
    if depth > 6: return []
    if isinstance(o, dict): return [s for v in o.values() for s in _flat(v, depth + 1)]
    if isinstance(o, list): return [s for v in o for s in _flat(v, depth + 1)]
    return [o] if isinstance(o, str) else []


def _threat(t, ip, details):
    db.log_security_event(t, ip, details); db.save(); security.on_threat(t, ip, (details or {}).get("surface"))
    socketio.emit("new_security_log", {"type": t, "ip": ip, "details": details, "timestamp": datetime.now(timezone.utc).isoformat()}, room=ADMIN_LOG_ROOM)


@app.before_request
def gate():
    ip, ua, target = get_client_ip(), request.headers.get("User-Agent", ""), request.full_path or request.path
    # Sensitive-file probes are ACTIVELY BLOCKED (403) and fast-tracked to a 24h IP ban. Uses request.path:
    # full_path always ends in "?", which would defeat the "$" anchors.
    if any(p.search(request.path) for p in SENSITIVE):
        _threat("sensitive_file_probe", ip, {"path": target, "ua": ua})
        _probes[ip] = _probes.get(ip, 0) + 1
        if _probes[ip] >= 2 and not db.is_ip_banned(ip):
            db.data["banned_ips"][ip] = {"reason": "Automatic: repeated sensitive-file probing.", "banned_at": datetime.now(timezone.utc).isoformat(),
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(), "banned_by": "system-auto-sensitive-file-probe"}; db.save()
        return jsonify({"error": "Not found"}), 403
    for t, pats in THREATS.items():
        if any(p.search(target) for p in pats): _threat(t, ip, {"path": target, "ua": ua, "surface": "url"}); break
    if request.method in ("POST", "PUT", "PATCH") and request.is_json:
        body = request.get_json(silent=True)
        if body:
            joined = " ".join(_flat(body))[:4000]
            for t, pats in THREATS.items():
                if any(p.search(joined) for p in pats): _threat(t, ip, {"path": target, "surface": "body"}); break
    if any(p.search(ua) for p in SCANNERS): _threat("known_scanner_tool_detected", ip, {"ua": ua, "path": target})
    if not request.path.startswith("/static/") and request.path != "/banip":   # (the ban page itself must stay reachable, or banned people just get a redirect loop)
        r = ban_check()
        if r is not None: return r


@app.after_request
def headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"   # our own pages may be embedded in BC OS windows; other sites still can't frame us
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=(self), payment=(), usb=(), gamepad=(self)"
    resp.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    if os.environ.get("FLASK_ENV") == "production": resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    nid = getattr(g, "_new_device_id", None)
    if nid and not request.cookies.get(DEVICE_COOKIE_NAME):
        resp.set_cookie(DEVICE_COOKIE_NAME, nid, max_age=63072000, httponly=True, samesite="Lax", secure=os.environ.get("FLASK_ENV") == "production")
    return resp


@app.errorhandler(404)
def nf(e): return (jsonify({"error": "Not found"}), 404) if request.path.startswith("/api/") else (render_template("404.html"), 404)


@app.errorhandler(500)
def err(e): return jsonify({"error": "Internal server error"}), 500


if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_ENV") != "production")
