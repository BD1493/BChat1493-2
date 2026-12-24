"""Internal formal mail (subject+body), separate from casual BM. Address: username@bchat1493.onrender.com (display only)."""
import uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.utils import login_required, current_user, feature_required

inbox_bp = Blueprint("inbox", __name__)


@inbox_bp.route("/inbox")
@login_required
def inbox_page(): return render_template("inbox.html", user=current_user())


@inbox_bp.route("/api/inbox", methods=["GET"])
@login_required
@feature_required("inbox_mail")
def list_mail():
    me = current_user()["username"]; mails = list(db.data["inbox_mail"].values())
    if request.args.get("folder") == "sent": mails = [m for m in mails if m["from"] == me]
    else: mails = [m for m in mails if m["to"] == me and me not in m.get("folder_deleted_by", [])]
    return jsonify({"mail": sorted(mails, key=lambda m: m["created_at"], reverse=True)})


@inbox_bp.route("/api/inbox", methods=["POST"])
@login_required
@feature_required("inbox_mail")
def send_mail():
    me = current_user(); d = request.get_json(force=True, silent=True) or {}
    to = (d.get("to") or "").strip().replace("@bchat1493.onrender.com", ""); subject, body = (d.get("subject") or "").strip(), (d.get("body") or "").strip()
    if to not in db.data["users"]: return jsonify({"error": "Recipient not found."}), 404
    if not db.can_dm(me["username"], to): return jsonify({"error": "Mail is only allowed between the same age tier, or family-linked accounts."}), 403
    if not subject or not body: return jsonify({"error": "Subject and body are required."}), 400
    mid = uuid.uuid4().hex
    db.data["inbox_mail"][mid] = {"id": mid, "from": me["username"], "to": to, "subject": subject[:200], "body": body[:10000], "read": False,
                                  "folder_deleted_by": [], "created_at": datetime.now(timezone.utc).isoformat()}
    db.save()
    from modules.push import send_push_to_user, is_user_inactive
    if is_user_inactive(to): send_push_to_user(to, f"New mail from {me['username']}", subject[:120], "/inbox")
    return jsonify({"success": True}), 201


@inbox_bp.route("/api/inbox/<mid>/read", methods=["POST"])
@login_required
def mark_read(mid):
    m = db.data["inbox_mail"].get(mid)
    if not m or m["to"] != current_user()["username"]: return jsonify({"error": "Not found."}), 404
    m["read"] = True; db.save(); return jsonify({"success": True})


@inbox_bp.route("/api/inbox/<mid>", methods=["DELETE"])
@login_required
def delete_mail(mid):
    me = current_user()["username"]; m = db.data["inbox_mail"].get(mid)
    if not m or me not in (m["from"], m["to"]): return jsonify({"error": "Not found."}), 404
    m.setdefault("folder_deleted_by", [])
    if me not in m["folder_deleted_by"]: m["folder_deleted_by"].append(me)
    db.save(); return jsonify({"success": True})
