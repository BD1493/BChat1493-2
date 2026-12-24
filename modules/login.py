from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify, session, render_template
from werkzeug.security import check_password_hash
from db import db
from modules.extensions import socketio
from modules.utils import get_client_ip, get_client_ua_info, current_user, get_or_create_device_id
from modules.captcha import verify_challenge
from modules import security

login_bp = Blueprint("login", __name__)
_failed = {}


def _brute_force(ip):
    now = datetime.now(timezone.utc).timestamp()
    a = [t for t in _failed.get(ip, []) if now - t < 600] + [now]; _failed[ip] = a
    if len(a) >= 10 and not db.is_ip_banned(ip):
        db.data["banned_ips"][ip] = {"reason": f"Automatic: {len(a)} failed logins in 10 minutes.",
            "banned_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(), "banned_by": "system-auto-brute-force"}
        db.log_security_event("auto_banned_brute_force_login", ip, {"attempt_count": len(a)}); db.save()
        socketio.emit("new_security_log", {"type": "auto_banned_brute_force_login", "ip": ip, "details": {"attempt_count": len(a)},
                      "timestamp": datetime.now(timezone.utc).isoformat()}, room="__admin_live_logs__")


def _find(identifier):
    identifier = identifier.strip()
    if identifier in db.data["users"]: return db.data["users"][identifier]
    return next((u for u in db.data["users"].values() if u.get("email") == identifier.lower()), None)


@login_bp.route("/login")
def login_page(): return render_template("login.html")


@login_bp.route("/api/login", methods=["POST"])
def do_login():
    d = request.get_json(force=True, silent=True) or {}; ip = get_client_ip()
    if not verify_challenge(d.get("captcha_token"), d.get("captcha_answer")):
        return jsonify({"error": "Human verification failed — please try the check again."}), 400
    if db.is_ip_banned(ip): return jsonify({"error": "This IP address is banned."}), 403
    lock = security.login_locked(d.get("identifier") or "")
    if lock: return jsonify({"error": f"Too many wrong passwords for that account. Try again in about {lock} minute{'s' if lock > 1 else ''}.", "locked": True}), 429
    user = _find(d.get("identifier") or "")
    if not user or user.get("is_temp") or not user.get("password_hash") or not check_password_hash(user["password_hash"], d.get("password") or ""):
        db.log_security_event("failed_login", ip, {"identifier": d.get("identifier")}); db.save(); _brute_force(ip); security.note_failed_login(d.get("identifier") or "")
        return jsonify({"error": "Incorrect username/email or password."}), 401
    if db.is_account_banned(user["username"]):
        db.log_ip_event("banned_account_login_attempt", ip, {"username": user["username"]})
        return jsonify({"error": "This account is banned."}), 403
    tf = security.login_totp(user, d.get("totp"))
    if tf == "needed": return jsonify({"error": "Enter the 6-digit code from your authenticator app.", "needs_totp": True}), 401
    if tf == "bad": db.log_security_event("failed_2fa", ip, {"username": user["username"]}); db.save(); _brute_force(ip); return jsonify({"error": "That code isn't right.", "needs_totp": True}), 401
    if user.get("last_login_ip") and user["last_login_ip"] != ip:
        db.log_ip_event("new_ip_for_existing_account", ip, {"username": user["username"], "previous_ip": user["last_login_ip"]})
    if user.get("mp_enabled") and get_or_create_device_id() not in (user.get("trusted_device_ids") or []):
        db.log_ip_event("login_from_untrusted_device", ip, {"username": user["username"]})
    user["last_login_ip"] = ip; session["username"] = user["username"]; security.mark_session()
    db.log_ip_event("login", ip, {"username": user["username"], **get_client_ua_info()}); db.save()
    try:
        from modules.economy import complete_task; complete_task(user["username"], "daily_login")
    except Exception: pass
    return jsonify({"success": True, "username": user["username"], "role": user["role"]})


@login_bp.route("/api/logout", methods=["POST"])
def do_logout():
    u = current_user()
    if u: db.log_ip_event("logout", get_client_ip(), {"username": u["username"]}); db.save()
    session.clear(); return jsonify({"success": True})
