"""Search/profile/friend requests/blocks + parent-initiated family-link codes."""
import uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.utils import login_required, current_user, feature_required

friends_bp = Blueprint("friends", __name__)
_online = lambda n: any(s.get("username") == n and s.get("presence") == "active" for s in db.data["sessions"].values())
_body = lambda: request.get_json(force=True, silent=True) or {}


@friends_bp.route("/friends")
@login_required
def friends_page(): return render_template("friends.html", user=current_user())


@friends_bp.route("/api/friends")
@login_required
def list_friends():
    return jsonify({"friends": [{"username": n, "online": _online(n)} for n in current_user().get("friends", []) if n in db.data["users"]]})


@friends_bp.route("/api/friends/requests")
@login_required
def list_requests():
    me = current_user()["username"]
    return jsonify({"incoming": [r for r in db.data["friend_requests"] if r["to"] == me and r["status"] == "pending"],
                    "outgoing": [r for r in db.data["friend_requests"] if r["from"] == me and r["status"] == "pending"]})


@friends_bp.route("/api/friends/request", methods=["POST"])
@login_required
def send_request():
    me = current_user(); t = (_body().get("username") or "").strip(); blocks = db.data.get("blocks", {})
    if t not in db.data["users"] or t == me["username"]: return jsonify({"error": "User not found."}), 404
    if t in blocks.get(me["username"], []): return jsonify({"error": "You have blocked this user."}), 403
    if me["username"] in blocks.get(t, []): return jsonify({"error": "Could not send request."}), 403
    if t in me.get("friends", []): return jsonify({"error": "Already friends."}), 400
    if any(r["from"] == me["username"] and r["to"] == t and r["status"] == "pending" for r in db.data["friend_requests"]):
        return jsonify({"error": "Request already sent."}), 400
    db.data["friend_requests"].append({"id": uuid.uuid4().hex, "from": me["username"], "to": t, "status": "pending",
                                       "created_at": datetime.now(timezone.utc).isoformat()})
    db.save(); return jsonify({"success": True}), 201


@friends_bp.route("/api/friends/request/<rid>/respond", methods=["POST"])
@login_required
def respond(rid):
    me = current_user()["username"]
    req = next((r for r in db.data["friend_requests"] if r["id"] == rid and r["to"] == me), None)
    if not req or req["status"] != "pending": return jsonify({"error": "Request not found."}), 404
    if _body().get("decision") == "accept":
        req["status"] = "accepted"; a, b = db.data["users"].get(req["from"]), db.data["users"].get(req["to"])
        if a and b:
            if b["username"] not in a.setdefault("friends", []): a["friends"].append(b["username"])
            if a["username"] not in b.setdefault("friends", []): b["friends"].append(a["username"])
    else: req["status"] = "declined"
    db.save(); return jsonify({"success": True, "status": req["status"]})


@friends_bp.route("/api/friends/<username>", methods=["DELETE"])
@login_required
def unfriend(username):
    me = current_user()
    if username in me.get("friends", []): me["friends"].remove(username)
    o = db.data["users"].get(username)
    if o and me["username"] in o.get("friends", []): o["friends"].remove(me["username"])
    db.save(); return jsonify({"success": True})


@friends_bp.route("/api/block", methods=["POST"])
@login_required
def block():
    me = current_user(); t = (_body().get("username") or "").strip()
    if t not in db.data["users"]: return jsonify({"error": "User not found."}), 404
    lst = db.data.setdefault("blocks", {}).setdefault(me["username"], [])
    if t not in lst: lst.append(t)
    db.save(); return jsonify({"success": True})


@friends_bp.route("/api/block/<username>", methods=["DELETE"])
@login_required
def unblock(username):
    lst = db.data.get("blocks", {}).get(current_user()["username"], [])
    if username in lst: lst.remove(username)
    db.save(); return jsonify({"success": True})


@friends_bp.route("/api/profile/<username>")
@login_required
def profile(username):
    t = db.data["users"].get(username)
    if not t: return jsonify({"error": "User not found."}), 404
    me = current_user()["username"]; ok = t.get("allow_profile_comments", True)
    return jsonify({"username": t["username"], "bio": t.get("bio"), "gender": t.get("gender"), "role": t["role"],
        "is_friend": db.are_friends(me, username), "is_family": db.is_family_linked(me, username), "allow_profile_comments": ok,
        "profile_comments": t.get("profile_comments", []) if ok else [], "online": _online(username)})


@friends_bp.route("/api/family/generate-code", methods=["POST"])
@login_required
@feature_required("family_linking")
def gen_family_code():
    me = current_user()
    if me.get("age_tier") != "adult": return jsonify({"error": "Only adult accounts can generate a family-link code."}), 403
    code = uuid.uuid4().hex[:10].upper()
    db.data["family_invite_codes"][code] = {"created_by": me["username"], "created_at": datetime.now(timezone.utc).isoformat(), "used": False}
    db.save(); return jsonify({"success": True, "code": code}), 201


@friends_bp.route("/api/family/redeem-code", methods=["POST"])
@login_required
@feature_required("family_linking")
def redeem_family_code():
    me = current_user(); code = (_body().get("code") or "").strip().upper(); inv = db.data["family_invite_codes"].get(code)
    if not inv or inv.get("used"): return jsonify({"error": "Invalid or already-used code."}), 400
    parent = db.data["users"].get(inv["created_by"])
    if not parent: return jsonify({"error": "That code's account no longer exists."}), 400
    parent.setdefault("family_links", []).append(me["username"]); me.setdefault("family_links", []).append(parent["username"])
    inv.update({"used": True, "used_by": me["username"], "used_at": datetime.now(timezone.utc).isoformat()})
    db.save(); return jsonify({"success": True, "linked_to": parent["username"]})
