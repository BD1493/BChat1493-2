"""
modules/push.py — real Web Push notifications (Push API + VAPID), no third-party
push service account needed (Chrome/Firefox route it through their own
infrastructure transparently — this app never talks to Google/Apple directly).

Requires VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY / VAPID_CLAIMS_EMAIL in .env.
Generate a keypair once with:
    python -c "from py_vapid import Vapid01; v = Vapid01(); v.generate_keys(); print(v.public_key.public_bytes_raw()); print(v.private_pem())"
(see README for the exact one-liners). If unset, push notifications are
silently skipped rather than breaking anything that calls send_push_to_user.
"""

import os
import json

from flask import Blueprint, request, jsonify

from db import db
from modules.utils import login_required, current_user

push_bp = Blueprint("push", __name__)

VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_CLAIMS_EMAIL = os.environ.get("VAPID_CLAIMS_EMAIL", "mailto:admin@example.com")


def push_configured():
    return bool(VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY)


@push_bp.route("/api/push/vapid-public-key")
def vapid_public_key():
    return jsonify({"key": VAPID_PUBLIC_KEY, "configured": push_configured()})


@push_bp.route("/api/push/subscribe", methods=["POST"])
@login_required
def subscribe():
    user = current_user()
    subscription = request.get_json(force=True, silent=True) or {}
    if not subscription.get("endpoint"):
        return jsonify({"error": "Invalid subscription payload."}), 400
    db.data["push_subscriptions"].setdefault(user["username"], [])
    subs = db.data["push_subscriptions"][user["username"]]
    if not any(s.get("endpoint") == subscription["endpoint"] for s in subs):
        subs.append(subscription)
    db.save()
    return jsonify({"success": True}), 201


@push_bp.route("/api/push/unsubscribe", methods=["POST"])
@login_required
def unsubscribe():
    user = current_user()
    endpoint = (request.get_json(force=True, silent=True) or {}).get("endpoint")
    subs = db.data["push_subscriptions"].get(user["username"], [])
    db.data["push_subscriptions"][user["username"]] = [s for s in subs if s.get("endpoint") != endpoint]
    db.save()
    return jsonify({"success": True}), 200


def send_push_to_user(username, title, body, url="/"):
    """Best-effort push send. Silently no-ops if VAPID isn't configured or
    the user has no active subscriptions — never raises into the caller."""
    if not push_configured():
        return
    subs = db.data["push_subscriptions"].get(username, [])
    if not subs:
        return
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        return
    payload = json.dumps({"title": title, "body": body, "url": url})
    still_valid = []
    for sub in subs:
        try:
            webpush(
                subscription_info=sub, data=payload,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims={"sub": VAPID_CLAIMS_EMAIL},
            )
            still_valid.append(sub)
        except Exception:
            pass  # subscription expired/invalid — drop it below
    db.data["push_subscriptions"][username] = still_valid
    db.save()


def is_user_inactive(username):
    """True if the user has no session currently marked 'active' (i.e. tab
    not focused / no open tab) — used to decide whether a push should fire."""
    sessions = [s for s in db.data["sessions"].values() if s.get("username") == username]
    if not sessions:
        return True
    return not any(s.get("presence") == "active" for s in sessions)
