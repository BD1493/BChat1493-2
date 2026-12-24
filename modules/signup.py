"""Registration. 13+ only. Adults verify phone+email and upload a face photo; minors may optionally verify for coins."""
import os, re, base64
from datetime import datetime, timezone
from flask import current_app, Blueprint, request, jsonify, session, render_template
from werkzeug.security import generate_password_hash
from db import db
from modules.utils import USERNAME_RE, EMAIL_RE, MIN_AGE, age_tier_for, calculate_age, get_client_ip
from modules.captcha import verify_challenge
from modules.b2_storage import store_encrypted_photo, b2_configured
from modules.verification import (phone_prefilter_ok, email_prefilter_ok, send_phone_otp, verify_phone_otp,
                                  send_email_otp, verify_email_otp, sms_configured, email_configured)

signup_bp = Blueprint("signup", __name__)


@signup_bp.route("/signup")
def signup_page(): return render_template("signup.html")


@signup_bp.route("/api/signup/verification-availability")
def verification_availability():
    return jsonify({"email_verification_available": email_configured(),
                    "phone_verification_available": sms_configured(), "photo_upload_available": b2_configured()})


@signup_bp.route("/api/signup/request-email-code", methods=["POST"])
def request_email_code():
    email = ((request.get_json(force=True, silent=True) or {}).get("email") or "").strip().lower()
    if not EMAIL_RE.match(email): return jsonify({"error": "Enter a valid email address."}), 400
    ok, reason = email_prefilter_ok(email)
    if not ok: return jsonify({"error": reason}), 400
    sent = send_email_otp(email)
    return jsonify({"sent": sent, "note": None if sent else "Email verification is unavailable right now."})


@signup_bp.route("/api/signup/request-phone-code", methods=["POST"])
def request_phone_code():
    phone = ((request.get_json(force=True, silent=True) or {}).get("phone") or "").strip()
    if not phone: return jsonify({"error": "Enter a phone number."}), 400
    ok, reason = phone_prefilter_ok(phone)
    if not ok: return jsonify({"error": reason}), 400
    sent = send_phone_otp(phone); n = _phone_tries[_pk(phone)] = _phone_tries.get(_pk(phone), 0) + 1
    if sent: return jsonify({"sent": True, "note": None, "tries": n})
    if not db.feature_enabled("phone_fallback"): return jsonify({"sent": False, "note": "Phone verification is unavailable right now."})
    return jsonify({"sent": False, "can_skip": True, "skip_token": _skip_token("send_failed"), "note": "We couldn't send a text right now — you can continue without phone verification and add it later."})


_phone_tries = {}
def _pk(phone): return re.sub(r"\D", "", phone)[-12:]
def _ser(): from itsdangerous import URLSafeTimedSerializer; return URLSafeTimedSerializer(current_app.secret_key, salt="phone-skip")
def _skip_token(reason): return _ser().dumps({"reason": reason})
def _skip_ok(tok):
    try: return _ser().loads(tok or "", max_age=1800).get("reason")
    except Exception: return None


@signup_bp.route("/api/signup/phone-skip", methods=["POST"])
def phone_skip():
    """'I never got my code' — allowed after the code has been sent at least twice, so adults are never locked out by a broken SMS provider."""
    d = request.get_json(force=True, silent=True) or {}
    if not db.feature_enabled("phone_fallback"): return jsonify({"error": "Phone verification is required right now."}), 400
    if not sms_configured(): return jsonify({"skip_token": _skip_token("not_configured")})
    if _phone_tries.get(_pk(d.get("phone") or ""), 0) < 2: return jsonify({"error": "Press “Send code” again first — sometimes the text is slow."}), 400
    return jsonify({"skip_token": _skip_token("no_code")})


@signup_bp.route("/api/signup", methods=["POST"])
def do_signup():
    d = request.get_json(force=True, silent=True) or {}
    g = lambda k: (d.get(k) or "").strip()
    first, last, email, username, birthdate = g("first_name"), g("last_name"), g("email").lower(), g("username"), g("birthdate")
    password, confirm = d.get("password") or "", d.get("confirm_password") or ""
    if not verify_challenge(d.get("captcha_token"), d.get("captcha_answer")):
        return jsonify({"error": "Human verification failed — please try the check again."}), 400
    if not first or not last: return jsonify({"error": "First and last name are required."}), 400
    if not USERNAME_RE.match(username): return jsonify({"error": "Username must be 3-20 characters: letters, numbers, underscore."}), 400
    if username in db.data["users"]: return jsonify({"error": "That username is already taken."}), 409
    if email and any(u.get("email") == email for u in db.data["users"].values()):
        return jsonify({"error": "An account already exists with that email."}), 409
    try: age = calculate_age(birthdate)
    except (ValueError, TypeError): return jsonify({"error": "Enter a valid birthdate."}), 400
    if age < MIN_AGE: return jsonify({"error": f"You must be at least {MIN_AGE} years old to use B-Chat1493."}), 400
    if age > 130: return jsonify({"error": "Enter a valid birthdate."}), 400
    if len(password) < 8: return jsonify({"error": "Password must be at least 8 characters."}), 400
    if password != confirm: return jsonify({"error": "Passwords do not match."}), 400
    if not g("recovery_phrase"): return jsonify({"error": "A recovery phrase is required."}), 400

    tier = age_tier_for(birthdate); adult = tier == "adult"; phone = g("phone")
    email_ok = verify_email_otp(email, g("email_code")) if g("email_code") else False
    phone_ok = verify_phone_otp(phone, g("phone_code")) if (phone and g("phone_code")) else False
    if adult and not email: return jsonify({"error": "An email address is required for adult accounts."}), 400
    if adult and email_configured() and not email_ok: return jsonify({"error": "Email verification is required for adult accounts."}), 400
    skip_reason = _skip_ok(d.get("phone_skip_token")) if (adult and sms_configured() and not phone_ok and db.feature_enabled("phone_fallback")) else None
    if adult and sms_configured() and not phone_ok and not skip_reason: return jsonify({"error": "Phone verification is required for adult accounts."}), 400

    photo = None
    if adult and b2_configured():
        if not d.get("face_photo_base64"): return jsonify({"error": "A face photo is required for adult accounts."}), 400
        try: photo = base64.b64decode(d["face_photo_base64"].split(",", 1)[-1])
        except Exception: return jsonify({"error": "Could not read the uploaded photo."}), 400

    role, used = "user", None
    ak, mk = g("admin_key"), g("moderator_key")
    if ak:
        inv = db.data["admin_invite_keys"].get(ak)
        if inv and not inv["used"]: role, used = "admin", ("admin_invite_keys", ak)
        elif os.environ.get("ADMIN_SIGNUP_KEY") and ak == os.environ["ADMIN_SIGNUP_KEY"]: role = "admin"
    if role == "user" and mk:
        inv = db.data["moderator_invite_keys"].get(mk)
        if inv and not inv["used"]: role, used = "moderator", ("moderator_invite_keys", mk)
        elif os.environ.get("MODERATOR_SIGNUP_KEY") and mk == os.environ["MODERATOR_SIGNUP_KEY"]: role = "moderator"

    now = datetime.now(timezone.utc).isoformat(); ip = get_client_ip()
    user = {"username": username, "first_name": first, "last_name": last, "email": email or None,
        "password_hash": generate_password_hash(password), "recovery_phrase_hash": generate_password_hash(g("recovery_phrase")),
        "birthdate": birthdate, "age_tier": tier, "gender": g("gender"), "bio": g("bio"), "allow_profile_comments": True,
        "role": role, "created_at": now, "signup_ip": ip, "last_login_ip": ip, "saved_room_codes": [], "invites": [],
        "profile_comments": [], "mp_enabled": False, "mp_password_hash": None, "trusted_device_ids": [],
        "face_photo_key": None, "seen_update_ids": [], "phone": phone or None, "phone_verified": phone_ok, "phone_skipped": skip_reason,
        "email_verified": email_ok, "bc_coins": 0, "friends": [], "family_links": [], "is_temp": False,
        "inventory": {}, "completed_tasks": {}}
    db.data["users"][username] = user
    if photo:
        try: user["face_photo_key"] = store_encrypted_photo(username, photo, db._fernet)
        except Exception: pass
    if used: db.data[used[0]][used[1]].update({"used": True, "used_by": username, "used_at": now})
    if role == "moderator":
        db.data["moderators"][username] = {"permissions": {"mute": False, "delete_messages": False, "ban_users": False,
            "kick_users": False, "create_subrooms": False}, "added_by": "self-signup", "added_at": now}
    if not adult:
        if email_ok: db.add_coins(username, 10, "Verified email at signup")
        if phone_ok: db.add_coins(username, 10, "Verified phone at signup")
    fc = g("family_code").upper()
    if fc and db.feature_enabled("family_linking"):
        inv = db.data["family_invite_codes"].get(fc)
        if inv and not inv.get("used") and db.data["users"].get(inv["created_by"]):
            parent = db.data["users"][inv["created_by"]]
            parent.setdefault("family_links", []).append(username); user["family_links"].append(parent["username"])
            inv.update({"used": True, "used_by": username, "used_at": now})
    ref = g("referral_code")
    if ref and ref in db.data["users"] and ref != username:
        from modules.economy import complete_task
        db.add_coins(username, 10, f"Referred by {ref}"); complete_task(ref, "referral_signup")
    db.log_ip_event("account_created", ip, {"username": username, "role": role, "age_tier": tier})
    db.save(); session["username"] = username; __import__("modules.security", fromlist=["x"]).mark_session()
    return jsonify({"success": True, "username": username, "role": role}), 201


@signup_bp.route("/api/temp-account", methods=["POST"])
def create_temp_account():
    """Guest account: name + username only. Age tier is self-declared; low-trust by design."""
    if not db.feature_enabled("temp_accounts"): return jsonify({"error": "Guest accounts are disabled."}), 403
    d = request.get_json(force=True, silent=True) or {}
    name, username = (d.get("display_name") or "").strip()[:40], (d.get("username") or "").strip()
    if not name or not USERNAME_RE.match(username): return jsonify({"error": "A name and a valid username are required."}), 400
    if username in db.data["users"]: return jsonify({"error": "That username is taken."}), 409
    ip = get_client_ip()
    db.data["users"][username] = {"username": username, "first_name": name, "last_name": "", "email": None,
        "password_hash": None, "recovery_phrase_hash": None, "birthdate": None,
        "age_tier": "adult" if d.get("is_adult_declared") else "minor", "gender": "", "bio": "",
        "allow_profile_comments": False, "role": "user", "created_at": datetime.now(timezone.utc).isoformat(),
        "signup_ip": ip, "last_login_ip": ip, "saved_room_codes": [], "invites": [], "profile_comments": [],
        "mp_enabled": False, "mp_password_hash": None, "trusted_device_ids": [], "face_photo_key": None,
        "seen_update_ids": [], "phone": None, "phone_verified": False, "email_verified": False, "bc_coins": 0,
        "friends": [], "family_links": [], "is_temp": True, "inventory": {}, "completed_tasks": {}}
    db.log_ip_event("temp_account_created", ip, {"username": username}); db.save()
    session["username"] = username; __import__("modules.security", fromlist=["x"]).mark_session()
    return jsonify({"success": True, "username": username}), 201
