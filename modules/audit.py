"""Admin audit trail: who did what, when. Used by the Rollout Center, Security Center and price tools."""
import time
from flask import Blueprint, jsonify, request
from db import db
from modules.utils import admin_required, current_user

audit_bp = Blueprint("audit", __name__)


def log(action, target="", detail="", by=None):
    try: u = current_user()
    except RuntimeError: u = None   # called from a scheduler outside a web request
    by = by or (u["username"] if u else "system")
    rows = db.data.setdefault("admin_audit", []); rows.append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "by": by, "action": action, "target": str(target)[:80], "detail": str(detail)[:300]}); del rows[:-3000]


@audit_bp.route("/api/admin/audit")
@admin_required
def audit_list():
    q = (request.args.get("q") or "").lower(); rows = db.data.setdefault("admin_audit", [])
    rows = [r for r in rows if not q or q in (r["action"] + r["target"] + r["detail"] + r["by"]).lower()]
    return jsonify({"rows": list(reversed(rows))[:300]})
