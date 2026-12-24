import os, uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
from db import db
from modules.extensions import socketio
from modules.utils import login_required, current_user, get_or_create_device_id, mp_lock_status
from modules.push import send_push_to_user, is_user_inactive
from modules.economy import complete_task

dashboard_bp = Blueprint("dashboard", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_now = lambda: datetime.now(timezone.utc).isoformat()
_thread = lambda a, b: "::".join(sorted([a, b]))
PERMS = {"mute": False, "delete_messages": False, "ban_users": False, "kick_users": False, "create_subrooms": False}


@dashboard_bp.route("/dashboard")
@login_required
def dashboard_page(): return render_template("dashboard.html", user=current_user())


@dashboard_bp.route("/api/dashboard/profile", methods=["POST"])
@login_required
def update_profile():
    u = current_user(); d = _body()
    if "bio" in d:
        u["bio"] = (d.get("bio") or "").strip()[:500]
        if u["bio"]: complete_task(u["username"], "complete_profile")
    if "allow_profile_comments" in d: u["allow_profile_comments"] = bool(d["allow_profile_comments"])
    if d.get("recovery_phrase"): u["recovery_phrase_hash"] = generate_password_hash(d["recovery_phrase"].strip())
    if d.get("new_password"):
        if not u.get("password_hash") or not check_password_hash(u["password_hash"], d.get("current_password", "")):
            return jsonify({"error": "Current password is incorrect."}), 400
        if len(d["new_password"]) < 8: return jsonify({"error": "New password must be at least 8 characters."}), 400
        u["password_hash"] = generate_password_hash(d["new_password"])
    db.save(); return jsonify({"success": True})


@dashboard_bp.route("/api/dashboard/profile-comment", methods=["POST"])
@login_required
def profile_comment():
    d = _body(); t = db.data["users"].get((d.get("target_username") or "").strip()); text = (d.get("text") or "").strip()
    if not t: return jsonify({"error": "User not found."}), 404
    if not t.get("allow_profile_comments", True): return jsonify({"error": "This user has disabled profile comments."}), 403
    if not text or len(text) > 300: return jsonify({"error": "Comment must be 1-300 characters."}), 400
    t.setdefault("profile_comments", []).append({"author": current_user()["username"], "text": text, "created_at": _now()})
    db.save(); return jsonify({"success": True}), 201


@dashboard_bp.route("/api/dashboard/message", methods=["POST"])
@login_required
def send_dm():
    s = current_user(); d = _body(); key = (d.get("recipient") or "").strip(); text = (d.get("text") or "").strip()
    r = db.data["users"].get(key) or next((u for u in db.data["users"].values() if u.get("email") == key.lower()), None)
    if not r: return jsonify({"error": "Recipient not found."}), 404
    if not text or len(text) > 2000: return jsonify({"error": "Message must be 1-2000 characters."}), 400
    blocks = db.data.get("blocks", {})
    if r["username"] in blocks.get(s["username"], []) or s["username"] in blocks.get(r["username"], []): return jsonify({"error": "You can't message this user."}), 403
    if not db.can_dm(s["username"], r["username"]):
        return jsonify({"error": "Private messaging is only allowed between the same age tier, or family-linked accounts."}), 403
    m = {"id": str(uuid.uuid4()), "from": s["username"], "to": r["username"], "text": text, "sent_at": _now(), "read": False}
    db.data["messages_dm"].setdefault(_thread(s["username"], r["username"]), []).append(m)
    db.data["meta"]["total_messages_sent"] += 1; db.save(); complete_task(s["username"], "first_bm")
    socketio.emit("incoming_dm", {"from": s["username"]}, room=f"user::{r['username']}")
    if is_user_inactive(r["username"]): send_push_to_user(r["username"], f"New message from {s['username']}", text[:120], "/messages")
    return jsonify({"success": True, "message": m}), 201


@dashboard_bp.route("/api/dashboard/messages/<other>")
@login_required
def get_thread(other):
    u = current_user()
    if not db.can_dm(u["username"], other): return jsonify({"error": "Not permitted to view this thread."}), 403
    msgs = db.data["messages_dm"].get(_thread(u["username"], other), [])
    if mp_lock_status(u):
        return jsonify({"messages": [{**m, "text": "🔒✉️ Message hidden — enter your MP password to view.", "locked": True} for m in msgs], "locked": True})
    return jsonify({"messages": msgs, "locked": False})


@dashboard_bp.route("/api/dashboard/mp/status")
@login_required
def mp_status(): u = current_user(); return jsonify({"mp_enabled": bool(u.get("mp_enabled")), "locked": mp_lock_status(u)})


def _trust(u):
    u.setdefault("trusted_device_ids", [])
    did = get_or_create_device_id()
    if did not in u["trusted_device_ids"]: u["trusted_device_ids"].append(did)
    session["mp_unlocked_for"] = u["username"]


@dashboard_bp.route("/api/dashboard/mp/enable", methods=["POST"])
@login_required
def mp_enable():
    u = current_user(); pw = _body().get("password") or ""
    if len(pw) < 6: return jsonify({"error": "MP password must be at least 6 characters."}), 400
    u["mp_enabled"] = True; u["mp_password_hash"] = generate_password_hash(pw); _trust(u); db.save(); return jsonify({"success": True})


@dashboard_bp.route("/api/dashboard/mp/disable", methods=["POST"])
@login_required
def mp_disable():
    u = current_user()
    if not u.get("password_hash") or not check_password_hash(u["password_hash"], _body().get("account_password", "")):
        return jsonify({"error": "Your account password is required to disable MP."}), 400
    u["mp_enabled"] = False; u["mp_password_hash"] = None; u["trusted_device_ids"] = []; session.pop("mp_unlocked_for", None)
    db.save(); return jsonify({"success": True})


@dashboard_bp.route("/api/dashboard/mp/unlock", methods=["POST"])
@login_required
def mp_unlock():
    u = current_user()
    if not u.get("mp_enabled") or not u.get("mp_password_hash"): return jsonify({"error": "Messaging Privacy isn't enabled."}), 400
    if not check_password_hash(u["mp_password_hash"], _body().get("password") or ""):
        db.log_security_event("mp_unlock_failed", request.headers.get("X-Forwarded-For", request.remote_addr), {"username": u["username"]}); db.save()
        return jsonify({"error": "Incorrect MP password."}), 403
    _trust(u); db.save(); return jsonify({"success": True})


@dashboard_bp.route("/api/dashboard/invites")
@login_required
def invites(): return jsonify({"invites": current_user().get("invites", [])})


@dashboard_bp.route("/api/dashboard/saved-rooms")
@login_required
def saved_rooms(): return jsonify({"saved_rooms": {c: db.data["saved_rooms"].get(c) for c in current_user().get("saved_room_codes", [])}})


@dashboard_bp.route("/api/report", methods=["POST"])
@login_required
def report():
    d = _body(); desc = (d.get("description") or "").strip()
    if d.get("type") not in ("user", "bug", "feature"): return jsonify({"error": "Invalid report type."}), 400
    if not desc or len(desc) > 2000: return jsonify({"error": "Description must be 1-2000 characters."}), 400
    db.data["reports"].append({"id": str(uuid.uuid4()), "type": d["type"], "reporter": current_user()["username"],
        "target_username": (d.get("target_username") or "").strip() or None, "description": desc, "status": "open", "created_at": _now()})
    db.save(); return jsonify({"success": True}), 201


def _promote(u, role, by):
    u["role"] = role
    if role == "moderator": db.data["moderators"][u["username"]] = {"permissions": dict(PERMS), "added_by": by, "added_at": _now()}


@dashboard_bp.route("/api/dashboard/redeem-role-key", methods=["POST"])
@login_required
def redeem_role_key():
    u = current_user(); key = (_body().get("key") or "").strip()
    for table, role in (("admin_invite_keys", "admin"), ("moderator_invite_keys", "moderator")):
        inv = db.data[table].get(key)
        if inv and not inv["used"]:
            inv.update({"used": True, "used_by": u["username"], "used_at": _now()}); _promote(u, role, "self-redeemed-key"); db.save()
            return jsonify({"success": True, "role": role})
    if os.environ.get("ADMIN_SIGNUP_KEY") and key == os.environ["ADMIN_SIGNUP_KEY"]:
        _promote(u, "admin", "bootstrap-key"); db.save(); return jsonify({"success": True, "role": "admin"})
    if os.environ.get("MODERATOR_SIGNUP_KEY") and key == os.environ["MODERATOR_SIGNUP_KEY"]:
        _promote(u, "moderator", "bootstrap-key"); db.save(); return jsonify({"success": True, "role": "moderator"})
    return jsonify({"error": "That key is invalid, expired, or already used."}), 400


@dashboard_bp.route("/api/dashboard/role-invites")
@login_required
def role_invites():
    n = current_user()["username"]
    return jsonify({"role_invites": [r for r in db.data["role_invites"] if r["username"] == n and r["status"] == "pending"]})


@dashboard_bp.route("/api/dashboard/role-invites/<iid>/respond", methods=["POST"])
@login_required
def respond_role_invite(iid):
    u = current_user(); inv = next((r for r in db.data["role_invites"] if r["id"] == iid and r["username"] == u["username"]), None)
    if not inv or inv["status"] != "pending": return jsonify({"error": "Invite not found."}), 404
    if _body().get("decision") == "accept":
        inv["status"] = "accepted"
        kr = db.data["moderator_invite_keys" if inv["role"] == "moderator" else "admin_invite_keys"].get(inv["key"])
        if kr and not kr["used"]:
            kr.update({"used": True, "used_by": u["username"], "used_at": _now()}); _promote(u, inv["role"], inv["offered_by"])
    else: inv["status"] = "rejected"
    db.save(); return jsonify({"success": True, "status": inv["status"]})


@dashboard_bp.route("/api/dashboard/group-chats", methods=["GET"])
@login_required
def my_groups():
    n = current_user()["username"]
    return jsonify({"group_chats": [r for r in db.data["private_rooms"].values() if r.get("category") == "group" and (n in r.get("members", []) or r.get("admin") == n)]})


@dashboard_bp.route("/api/dashboard/group-chats", methods=["POST"])
@login_required
def create_group():
    u = current_user(); rid = str(uuid.uuid4())[:8]; code = str(uuid.uuid4())[:8].upper()
    db.data["private_rooms"][rid] = {"id": rid, "name": (_body().get("name") or "New Group").strip()[:60], "type": "text", "category": "group",
        "admin": u["username"], "members": [u["username"]], "pending_admission": [], "join_code": code, "requires_admission": False,
        "messages": [], "muted_users": [], "banned_users": [], "created_at": _now()}
    db.save(); complete_task(u["username"], "create_room"); return jsonify({"success": True, "room_id": rid, "join_code": code}), 201


@dashboard_bp.route("/api/dashboard/group-chats/<rid>", methods=["DELETE"])
@login_required
def delete_group(rid):
    u = current_user(); r = db.data["private_rooms"].get(rid)
    if not r or r.get("category") != "group": return jsonify({"error": "Group chat not found."}), 404
    if r["admin"] != u["username"] and u["role"] != "admin": return jsonify({"error": "Only the group's owner or an admin can delete it."}), 403
    db.data["private_rooms"].pop(rid, None); db.save(); return jsonify({"success": True})
