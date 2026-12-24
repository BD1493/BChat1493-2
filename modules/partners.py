"""Public partners directory + application intake (owner photo required when photo storage is configured)."""
import base64, uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.b2_storage import store_encrypted_photo, b2_configured

partners_bp = Blueprint("partners", __name__)
REQUIRED = ["full_name", "site_url", "logo_url", "personal_email", "site_name", "country", "site_type", "hosting_provider"]


@partners_bp.route("/partners")
def partners_page(): return render_template("partners.html", partners=list(db.data["partners"].values()))


@partners_bp.route("/api/partners")
def list_partners(): return jsonify({"partners": list(db.data["partners"].values())})


@partners_bp.route("/api/partner-applications", methods=["POST"])
def submit():
    d = request.get_json(force=True, silent=True) or {}; g = lambda k: (d.get(k) or "").strip()
    if not all(g(f) for f in REQUIRED): return jsonify({"error": "Please fill in all required fields."}), 400
    if b2_configured() and not d.get("owner_photo_base64"): return jsonify({"error": "A photo of the site owner is required."}), 400
    aid = uuid.uuid4().hex; key = None
    if d.get("owner_photo_base64"):
        try: key = store_encrypted_photo(f"partner-{aid}", base64.b64decode(d["owner_photo_base64"].split(",", 1)[-1]), db._fernet, "partner-photos")
        except Exception: pass
    db.data["partner_applications"].append({"id": aid, **{k: g(k) for k in REQUIRED}, "work_email": g("work_email"), "personal_phone": g("personal_phone"),
        "work_phone": g("work_phone"), "database_hosting": g("database_hosting"), "is_wordpress": bool(d.get("is_wordpress")),
        "owner_photo_key": key, "status": "pending", "submitted_at": datetime.now(timezone.utc).isoformat()})
    db.save(); return jsonify({"success": True}), 201
