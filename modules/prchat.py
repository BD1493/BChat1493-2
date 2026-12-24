import json, uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.utils import login_required, current_user

prchat_bp = Blueprint("prchat", __name__)
_now = lambda: datetime.now(timezone.utc).isoformat()
_body = lambda: request.get_json(force=True, silent=True) or {}


def _task(u, t):
    from modules.economy import complete_task; complete_task(u, t)


@prchat_bp.route("/prchat")
@login_required
def prchat_page():
    u = current_user()
    mine = [r for r in db.data["private_rooms"].values() if u["username"] in r.get("members", []) or r.get("admin") == u["username"]]
    return render_template("prchat.html", user=u, my_rooms=mine)


@prchat_bp.route("/api/prchat/create", methods=["POST"])
@login_required
def create():
    u = current_user(); d = _body(); rtype = d.get("type", "text"); rid = str(uuid.uuid4())[:8]; code = str(uuid.uuid4())[:8].upper()
    db.data["private_rooms"][rid] = {"id": rid, "name": (d.get("name") or "New Private Room").strip()[:60], "type": rtype, "admin": u["username"],
        "members": [u["username"]], "pending_admission": [], "join_code": code, "requires_admission": bool(d.get("requires_admission")),
        "messages": [], "muted_users": [], "banned_users": [], "created_at": _now(), "participants": [] if rtype == "vvs" else None}
    db.save(); _task(u["username"], "create_room"); return jsonify({"success": True, "room_id": rid, "join_code": code}), 201


@prchat_bp.route("/api/prchat/join", methods=["POST"])
@login_required
def join():
    u = current_user(); code = (_body().get("join_code") or "").strip().upper()
    room = next((r for r in db.data["private_rooms"].values() if r["join_code"] == code), None)
    if not room: return jsonify({"error": "Invalid join code."}), 404
    if u["username"] in room.get("banned_users", []): return jsonify({"error": "You have been banned from this room."}), 403
    if room.get("requires_admission"):
        if u["username"] not in room["members"] and u["username"] not in room["pending_admission"]:
            room["pending_admission"].append(u["username"]); db.save(); return jsonify({"success": True, "status": "pending_admission"}), 202
        return jsonify({"success": True, "status": "already_pending_or_member"})
    if u["username"] not in room["members"]: room["members"].append(u["username"])
    db.save(); _task(u["username"], "first_room")
    return jsonify({"success": True, "status": "joined", "room_id": room["id"]})


@prchat_bp.route("/api/prchat/<rid>/admit", methods=["POST"])
@login_required
def admit(rid):
    u = current_user(); room = db.data["private_rooms"].get(rid)
    if not room: return jsonify({"error": "Room not found."}), 404
    if room["admin"] != u["username"]: return jsonify({"error": "Only the room admin can admit members."}), 403
    d = _body(); t = (d.get("username") or "").strip()
    if t not in room["pending_admission"]: return jsonify({"error": "That user is not awaiting admission."}), 400
    room["pending_admission"].remove(t)
    if d.get("action") == "admit": room["members"].append(t)
    db.save(); return jsonify({"success": True})


@prchat_bp.route("/api/prchat/<rid>/invite", methods=["POST"])
@login_required
def invite(rid):
    u = current_user(); room = db.data["private_rooms"].get(rid)
    if not room: return jsonify({"error": "Room not found."}), 404
    if u["username"] not in room["members"] and room["admin"] != u["username"]: return jsonify({"error": "Only members can invite others."}), 403
    t = (_body().get("username") or "").strip(); target = db.data["users"].get(t)
    if not target: return jsonify({"error": "User not found."}), 404
    if not db.can_dm(u["username"], t): return jsonify({"error": "You can only invite users in the same age tier, or family-linked accounts."}), 403
    target.setdefault("invites", []).append({"type": "private_room", "room_id": rid, "room_name": room["name"], "join_code": room["join_code"], "invited_by": u["username"], "created_at": _now()})
    db.save(); return jsonify({"success": True}), 201


@prchat_bp.route("/api/prchat/<rid>/leave", methods=["POST"])
@login_required
def leave(rid):
    u = current_user(); room = db.data["private_rooms"].get(rid)
    if not room: return jsonify({"error": "Room not found."}), 404
    if u["username"] in room["members"]: room["members"].remove(u["username"])
    db.save(); return jsonify({"success": True})


@prchat_bp.route("/api/prchat/<rid>/save", methods=["POST"])
@login_required
def save(rid):
    u = current_user(); room = db.data["private_rooms"].get(rid)
    if not room: return jsonify({"error": "Room not found."}), 404
    if room["admin"] != u["username"]: return jsonify({"error": "Only the room admin can save this room."}), 403
    code = str(uuid.uuid4())[:10]
    db.data["saved_rooms"][code] = {"save_code": code, "source": "private", "room_snapshot": room, "saved_by": u["username"], "saved_at": _now()}
    u.setdefault("saved_room_codes", []).append(code); db.save()
    return jsonify({"success": True, "save_code": code, "json": db.data["saved_rooms"][code]}), 201


@prchat_bp.route("/api/prchat/load", methods=["POST"])
@login_required
def load():
    u = current_user(); raw = _body().get("json_blob")
    try:
        payload = raw if isinstance(raw, dict) else json.loads(raw); snap = payload["room_snapshot"]
    except (TypeError, ValueError, KeyError): return jsonify({"error": "That doesn't look like a valid saved-room JSON blob."}), 400
    rid, code = str(uuid.uuid4())[:8], str(uuid.uuid4())[:8].upper()
    restored = dict(snap); restored.update({"id": rid, "join_code": code, "admin": u["username"], "members": [u["username"]],
                                            "recreated_from": payload.get("save_code"), "recreated_at": _now()})
    db.data["private_rooms"][rid] = restored
    for name in snap.get("members", []):
        m = db.data["users"].get(name)
        if m and name != u["username"]:
            m.setdefault("invites", []).append({"type": "room_recreated", "room_id": rid, "room_name": restored.get("name", "Recreated room"),
                "join_code": code, "invited_by": u["username"], "message": f"This room has been recreated by {u['username']}. Join?", "created_at": _now()})
    db.save(); return jsonify({"success": True, "room_id": rid, "join_code": code}), 201
