import uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, jsonify, request
from db import db
from modules.utils import login_required, current_user, moderator_or_admin_required

pchat_bp = Blueprint("pchat", __name__)
_now = lambda: datetime.now(timezone.utc).isoformat()


def ensure_default_rooms():
    for rid, name, rtype in (("global-lobby", "Global Lobby", "text"), ("global-vvs", "Global VVS Room", "vvs")):
        if rid not in db.data["public_rooms"]:
            db.data["public_rooms"][rid] = {"id": rid, "name": name, "type": rtype, "messages": [], "created_at": _now(), "created_by": "system",
                "muted_users": [], "banned_users": [], **({"participants": []} if rtype == "vvs" else {})}
    db.save()


@pchat_bp.route("/pchat")
@login_required
def pchat_page():
    ensure_default_rooms(); return render_template("pchat.html", user=current_user(), rooms=list(db.data["public_rooms"].values()))


@pchat_bp.route("/api/pchat/rooms")
@login_required
def list_rooms():
    ensure_default_rooms(); return jsonify({"rooms": list(db.data["public_rooms"].values())})


@pchat_bp.route("/api/pchat/rooms/<rid>/history")
@login_required
def history(rid):
    r = db.data["public_rooms"].get(rid)
    return jsonify({"messages": r["messages"][-200:]}) if r else (jsonify({"error": "Room not found."}), 404)


@pchat_bp.route("/api/pchat/subrooms", methods=["POST"])
@moderator_or_admin_required("create_subrooms")
def create_subroom():
    d = request.get_json(force=True, silent=True) or {}; name = (d.get("name") or "").strip()[:60]; rtype = d.get("type", "text")
    if not name: return jsonify({"error": "Room name is required."}), 400
    rid = str(uuid.uuid4())[:8]
    db.data["public_rooms"][rid] = {"id": rid, "name": name, "type": rtype, "messages": [], "created_at": _now(),
        "created_by": current_user()["username"], "muted_users": [], "banned_users": [], "participants": [] if rtype == "vvs" else None}
    db.save(); return jsonify({"success": True, "room_id": rid}), 201


@pchat_bp.route("/api/pchat/rooms/<rid>/save", methods=["POST"])
@moderator_or_admin_required()
def save_room(rid):
    room = db.data["public_rooms"].get(rid)
    if not room: return jsonify({"error": "Room not found."}), 404
    code = str(uuid.uuid4())[:10]
    db.data["saved_rooms"][code] = {"save_code": code, "source": "public", "room_snapshot": room, "saved_by": current_user()["username"], "saved_at": _now()}
    current_user().setdefault("saved_room_codes", []).append(code); db.save()
    return jsonify({"success": True, "save_code": code, "json": db.data["saved_rooms"][code]}), 201
