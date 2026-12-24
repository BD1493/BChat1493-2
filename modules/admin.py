import uuid, secrets, requests
from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, request, jsonify, Response
from db import db
from modules.utils import admin_required, current_user
from modules.b2_storage import fetch_and_decrypt_photo

admin_bp = Blueprint("admin", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_now = lambda: datetime.now(timezone.utc).isoformat()
VPNS = ["nordvpn", "protonvpn", "proton vpn", "expressvpn", "surfshark", "cyberghost", "private internet access", "mullvad", "ipvanish", "windscribe", "tunnelbear", "hide.me", "vyprvpn"]
PERMS = {"mute": False, "delete_messages": False, "ban_users": False, "kick_users": False, "create_subrooms": False}


def _ip_intel(ip):
    r = {"ip": ip, "country": None, "region": None, "city": None, "isp": None, "org": None, "as": None, "is_mobile": False,
         "is_proxy_or_vpn": False, "is_hosting_datacenter": False, "is_known_vpn_provider": False, "source": "unavailable"}
    try:
        x = requests.get("http://ip-api.com/json/" + ip, params={"fields": "status,country,regionName,city,isp,org,as,mobile,proxy,hosting"}, timeout=3)
        p = x.json() if x.ok else {}
        if p.get("status") == "success":
            blob = f"{p.get('isp','')} {p.get('org','')} {p.get('as','')}".lower()
            r.update({"country": p.get("country"), "region": p.get("regionName"), "city": p.get("city"), "isp": p.get("isp"), "org": p.get("org"), "as": p.get("as"),
                      "is_mobile": bool(p.get("mobile")), "is_proxy_or_vpn": bool(p.get("proxy")), "is_hosting_datacenter": bool(p.get("hosting")),
                      "is_known_vpn_provider": any(k in blob for k in VPNS), "source": "ip-api.com"})
    except (requests.RequestException, ValueError): pass
    return r


def _ban(table, key_field):
    d = _body(); key = (d.get(key_field) or "").strip(); h = d.get("duration_hours")
    if table == "banned_accounts" and key not in db.data["users"]: return jsonify({"error": "User not found."}), 404
    db.data[table][key] = {"reason": (d.get("reason") or "").strip(), "banned_at": _now(),
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=float(h))).isoformat() if h else None, "banned_by": current_user()["username"]}
    db.save(); return jsonify({"success": True}), 201


@admin_bp.route("/admin")
@admin_required
def admin_page(): return render_template("admin.html", user=current_user())


@admin_bp.route("/api/admin/broadcast", methods=["POST"])
@admin_required
def broadcast():
    d = _body(); text = (d.get("text") or "").strip()
    if not text: return jsonify({"error": "Broadcast text is required."}), 400
    db.data["broadcasts"].append({"id": str(uuid.uuid4()), "text": text, "created_by": current_user()["username"], "created_at": _now()}); db.save()
    from modules.extensions import socketio
    from modules.push import send_push_to_user
    socketio.emit("site_broadcast", {"text": text})
    for n in (d.get("target_users") or list(db.data["users"].keys())): send_push_to_user(n, "B-Chat1493 announcement", text[:150], "/")
    return jsonify({"success": True}), 201


@admin_bp.route("/api/admin/reports")
@admin_required
def reports(): return jsonify({"reports": db.data["reports"]})


@admin_bp.route("/api/admin/reports/<rid>/resolve", methods=["POST"])
@admin_required
def resolve_report(rid):
    for r in db.data["reports"]:
        if r["id"] == rid: r["status"] = "resolved"; db.save(); return jsonify({"success": True})
    return jsonify({"error": "Report not found."}), 404


@admin_bp.route("/api/admin/logs/ip")
@admin_required
def ip_logs(): return jsonify({"log": db.data["ip_log"][-min(int(request.args.get("limit", 200)), 2000):]})


@admin_bp.route("/api/admin/logs/security")
@admin_required
def sec_logs(): return jsonify({"log": db.data["security_log"][-min(int(request.args.get("limit", 200)), 2000):]})


@admin_bp.route("/api/admin/ip-intel/<ip>")
@admin_required
def ip_intel(ip): return jsonify(_ip_intel(ip))


@admin_bp.route("/api/admin/ban-ip", methods=["POST"])
@admin_required
def ban_ip(): return _ban("banned_ips", "ip")


@admin_bp.route("/api/admin/ban-account", methods=["POST"])
@admin_required
def ban_account(): return _ban("banned_accounts", "username")


@admin_bp.route("/api/admin/unban-ip", methods=["POST"])
@admin_required
def unban_ip(): db.data["banned_ips"].pop((_body().get("ip") or "").strip(), None); db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/unban-account", methods=["POST"])
@admin_required
def unban_account(): db.data["banned_accounts"].pop((_body().get("username") or "").strip(), None); db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/banned-ips")
@admin_required
def banned_ips(): return jsonify({"banned_ips": db.data["banned_ips"]})


@admin_bp.route("/api/admin/unban-requests")
@admin_required
def unban_requests(): return jsonify({"requests": db.data["unban_requests"]})


@admin_bp.route("/api/admin/unban-requests/<int:i>/resolve", methods=["POST"])
@admin_required
def resolve_unban(i):
    try: req = db.data["unban_requests"][i]
    except IndexError: return jsonify({"error": "Request not found."}), 404
    req["status"] = _body().get("decision")
    if req["status"] == "approved": db.data["banned_ips"].pop(req.get("ip"), None); db.data["banned_accounts"].pop(req.get("username"), None)
    db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/database", methods=["GET", "PUT"])
@admin_required
def database():
    if request.method == "GET": return jsonify(db.data)
    d = request.get_json(force=True, silent=True)
    if not isinstance(d, dict): return jsonify({"error": "Payload must be a JSON object."}), 400
    db.data = d; db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/moderators")
@admin_required
def moderators(): return jsonify({"moderators": db.data["moderators"]})


@admin_bp.route("/api/admin/moderators/<name>/permissions", methods=["POST"])
@admin_required
def mod_perms(name):
    m = db.data["moderators"].get(name)
    if not m: return jsonify({"error": "Moderator not found."}), 404
    m["permissions"].update(_body().get("permissions", {})); db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/moderators/<name>", methods=["DELETE"])
@admin_required
def remove_mod(name):
    db.data["moderators"].pop(name, None); u = db.data["users"].get(name)
    if u: u["role"] = "user"
    db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/invite-keys", methods=["GET", "POST"])
@admin_required
def invite_keys():
    if request.method == "GET": return jsonify({"moderator_invite_keys": db.data["moderator_invite_keys"], "admin_invite_keys": db.data["admin_invite_keys"]})
    role = _body().get("role")
    if role not in ("moderator", "admin"): return jsonify({"error": "role must be 'moderator' or 'admin'."}), 400
    key = secrets.token_urlsafe(18)
    db.data["moderator_invite_keys" if role == "moderator" else "admin_invite_keys"][key] = {"used": False, "created_by": current_user()["username"], "created_at": _now(), "used_by": None, "used_at": None}
    db.save(); return jsonify({"success": True, "key": key}), 201


@admin_bp.route("/api/admin/offer-role", methods=["POST"])
@admin_required
def offer_role():
    d = _body(); name = (d.get("username") or "").strip(); role = d.get("role"); msg = (d.get("message") or "").strip()
    if role not in ("moderator", "admin"): return jsonify({"error": "role must be 'moderator' or 'admin'."}), 400
    if name not in db.data["users"]: return jsonify({"error": "User not found."}), 404
    key = secrets.token_urlsafe(18)
    db.data["moderator_invite_keys" if role == "moderator" else "admin_invite_keys"][key] = {"used": False, "created_by": current_user()["username"], "created_at": _now(), "used_by": None, "used_at": None, "for_username": name}
    db.data["role_invites"].append({"id": str(uuid.uuid4()), "username": name, "role": role, "key": key, "message": msg or f"You've been offered the {role} role.",
        "status": "pending", "offered_by": current_user()["username"], "created_at": _now()}); db.save()
    from modules.push import send_push_to_user
    send_push_to_user(name, "You've been offered a role", msg or f"You've been offered the {role} role.", "/dashboard")
    return jsonify({"success": True}), 201


@admin_bp.route("/api/admin/users")
@admin_required
def users(): return jsonify({"users": [{"username": u["username"], "role": u["role"], "email": u.get("email"), "age_tier": u.get("age_tier"), "is_temp": u.get("is_temp")} for u in db.data["users"].values()]})


@admin_bp.route("/api/admin/investigate-user/<name>")
@admin_required
def investigate_user(name):
    u = db.data["users"].get(name)
    if not u: return jsonify({"error": "User not found."}), 404
    hist = [e for e in db.data["ip_log"] if (e.get("details") or {}).get("username") == name]
    ips = sorted({e["ip"] for e in hist} | {u.get("signup_ip"), u.get("last_login_ip")} - {None})
    rooms = sum(1 for r in list(db.data["public_rooms"].values()) + list(db.data["private_rooms"].values()) if name in (r.get("members") or []) or r.get("admin") == name)
    contacts = sorted({(a if b == name else b) for t in db.data["messages_dm"] for a, b in [t.split("::")] if name in (a, b)})
    sent = sum(1 for ms in db.data["messages_dm"].values() for m in ms if m.get("from") == name)
    return jsonify({"username": name, "email": u.get("email"), "gender": u.get("gender"), "birthdate": u.get("birthdate"), "age_tier": u.get("age_tier"),
        "role": u["role"], "created_at": u.get("created_at"), "bio": u.get("bio"), "signup_ip": u.get("signup_ip"), "last_login_ip": u.get("last_login_ip"),
        "other_ips_seen": ips, "room_count": rooms, "dm_contacts": contacts, "friend_count": len(u.get("friends", [])), "friends": u.get("friends", []),
        "family_links": u.get("family_links", []), "dm_messages_sent": sent, "has_face_photo": bool(u.get("face_photo_key")), "banned": db.is_account_banned(name),
        "bc_coins": u.get("bc_coins", 0), "is_temp": u.get("is_temp"), "phone_verified": u.get("phone_verified"), "email_verified": u.get("email_verified"), "ip_history": hist[-100:]})


@admin_bp.route("/api/admin/investigate-ip/<ip>")
@admin_required
def investigate_ip(ip):
    intel = db.data["ip_intel_cache"].get(ip) or _ip_intel(ip)
    if ip not in db.data["ip_intel_cache"]: db.data["ip_intel_cache"][ip] = intel; db.save()
    acc = [u["username"] for u in db.data["users"].values() if u.get("signup_ip") == ip or u.get("last_login_ip") == ip
           or any((e.get("details") or {}).get("username") == u["username"] and e.get("ip") == ip for e in db.data["ip_log"][-3000:])]
    return jsonify({"intel": intel, "associated_accounts": sorted(set(acc))})


def _photo(key):
    try: return Response(fetch_and_decrypt_photo(key, db._fernet), mimetype="image/jpeg")
    except Exception as e: return jsonify({"error": f"Could not retrieve photo: {e}"}), 500


@admin_bp.route("/api/admin/face-photo/<name>")
@admin_required
def face_photo(name):
    u = db.data["users"].get(name)
    return _photo(u["face_photo_key"]) if u and u.get("face_photo_key") else (jsonify({"error": "No photo on file."}), 404)


@admin_bp.route("/api/admin/partner-photo/<aid>")
@admin_required
def partner_photo(aid):
    a = next((x for x in db.data["partner_applications"] if x["id"] == aid), None)
    return _photo(a["owner_photo_key"]) if a and a.get("owner_photo_key") else (jsonify({"error": "No photo on file."}), 404)


@admin_bp.route("/api/admin/license-photo/<rid>")
@admin_required
def license_photo(rid):
    r = next((x for x in db.data["license_requests"] if x["id"] == rid), None)
    return _photo(r["photo_key"]) if r and r.get("photo_key") else (jsonify({"error": "No photo on file."}), 404)


@admin_bp.route("/api/admin/group-chats")
@admin_required
def groups(): return jsonify({"group_chats": [r for r in db.data["private_rooms"].values() if r.get("category") == "group"]})


@admin_bp.route("/api/admin/group-chats/<rid>", methods=["DELETE"])
@admin_required
def delete_group(rid): db.data["private_rooms"].pop(rid, None); db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/updates", methods=["POST"])
@admin_required
def publish_update():
    d = _body(); v, desc = (d.get("version") or "").strip(), (d.get("description") or "").strip()
    if not v or not desc: return jsonify({"error": "Version and description are required."}), 400
    u = {"id": str(uuid.uuid4()), "version": v, "title": (d.get("title") or "").strip(), "description": desc, "images": d.get("images") or [], "created_by": current_user()["username"], "created_at": _now()}
    db.data["updates"].append(u); db.save()
    from modules.push import send_push_to_user
    for n in db.data["users"]: send_push_to_user(n, f"B-Chat1493 v{v} released", desc[:150], "/updates")
    return jsonify({"success": True, "update": u}), 201


@admin_bp.route("/api/admin/updates/<uid>", methods=["DELETE"])
@admin_required
def delete_update(uid): db.data["updates"] = [u for u in db.data["updates"] if u["id"] != uid]; db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/license-requests")
@admin_required
def license_requests(): return jsonify({"requests": db.data["license_requests"]})


@admin_bp.route("/api/admin/license-requests/<rid>/resolve", methods=["POST"])
@admin_required
def resolve_license(rid):
    for r in db.data["license_requests"]:
        if r["id"] == rid: r["status"] = _body().get("decision", "reviewed"); db.save(); return jsonify({"success": True})
    return jsonify({"error": "Request not found."}), 404


@admin_bp.route("/api/admin/partner-applications")
@admin_required
def partner_apps(): return jsonify({"applications": db.data["partner_applications"]})


@admin_bp.route("/api/admin/partner-applications/<aid>/<action>", methods=["POST"])
@admin_required
def partner_action(aid, action):
    a = next((x for x in db.data["partner_applications"] if x["id"] == aid), None)
    if not a or action not in ("approve", "reject"): return jsonify({"error": "Not found."}), 404
    a["status"] = "approved" if action == "approve" else "rejected"
    if action == "approve": db.data["partners"][aid] = {"id": aid, "name": a["site_name"], "url": a["site_url"], "logo_url": a["logo_url"]}
    db.save(); return jsonify({"success": True})


@admin_bp.route("/api/admin/partners/<pid>", methods=["DELETE"])
@admin_required
def remove_partner(pid): db.data["partners"].pop(pid, None); db.save(); return jsonify({"success": True})
