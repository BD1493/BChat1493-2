"""Index/static pages, stats API, SEO files, updates feed, license requests, status page."""
import os, base64, uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, jsonify, session, request, Response, url_for, redirect, current_app
from db import db
from modules.utils import current_user, get_client_ip, login_required
from modules.b2_storage import store_encrypted_photo, b2_configured

app_routes = Blueprint("app_routes", __name__)
_counted_ips = set()
_body = lambda: request.get_json(force=True, silent=True) or {}
_now = lambda: datetime.now(timezone.utc).isoformat()


@app_routes.route("/")
def index():
    ip = get_client_ip()
    if ip not in _counted_ips:
        _counted_ips.add(ip); db.data["meta"]["total_visits"] += 1
        db.log_ip_event("visit", ip, {"new_ip": not any(e.get("ip") == ip for e in db.data["ip_log"][-2000:])}); db.save()
    return render_template("index.html", user=current_user())


for _path, _tpl in (("/tos", "tos.html"), ("/about", "about.html"), ("/license", "license.html"), ("/sitemap", "sitemap.html"), ("/status", "status.html")):
    app_routes.add_url_rule(_path, _tpl.split(".")[0] + "_page", (lambda t: lambda: render_template(t, user=current_user()))(_tpl))
for _path, _tpl in (("/downloads", "downloads.html"), ("/updates", "updates.html")):
    app_routes.add_url_rule(_path, _tpl.split(".")[0] + "_page", (lambda t: lambda: render_template(t, user=current_user()))(_tpl))
app_routes.add_url_rule("/apps", "apps_page", login_required(lambda: render_template("apps.html", user=current_user())))
app_routes.add_url_rule("/games", "games_page", login_required(lambda: render_template("games.html", user=current_user())))


@app_routes.route("/messages")
def messages_page():
    if not current_user(): return redirect(url_for("login.login_page"))
    return render_template("messages.html", user=current_user())


@app_routes.route("/banip")
def banip_page():
    ip = get_client_ip(); return render_template("banip.html", ban_record=db.data["banned_ips"].get(ip), ip=ip)


@app_routes.route("/api/status")
def api_status():
    ok = True
    try: _ = db.data["meta"]
    except Exception: ok = False
    return jsonify({"status": "operational" if ok else "degraded", "database": "ok" if ok else "unreachable",
                    "storage_backend": os.environ.get("STORAGE_BACKEND", "file"), "server_time": _now()})


@app_routes.route("/api/tos/accept", methods=["POST"])
def accept_tos():
    """No CAPTCHA here on purpose — it already gates signup/login; requiring it to click 'I agree' only added a failure point."""
    session["tos_accepted"] = True; db.log_ip_event("tos_accepted", get_client_ip(), {"username": session.get("username")}); db.save()
    return jsonify({"success": True})


@app_routes.route("/api/unban-request", methods=["POST"])
def unban_request():
    m = (_body().get("message") or "").strip()
    if not m: return jsonify({"error": "Explain why you're requesting an unban."}), 400
    db.data["unban_requests"].append({"ip": get_client_ip(), "username": session.get("username"), "message": m, "submitted_at": _now(), "status": "pending"})
    db.save(); return jsonify({"success": True})


@app_routes.route("/api/stats")
def stats():
    return jsonify({"active_chatters": sum(1 for s in db.data["sessions"].values() if s.get("presence") == "active"),
        "total_rooms": len(db.data["public_rooms"]) + len(db.data["private_rooms"]), "total_messages": db.data["meta"]["total_messages_sent"],
        "total_visits": db.data["meta"]["total_visits"], "total_accounts": len(db.data["users"])})


@app_routes.route("/api/reviews", methods=["GET", "POST"])
def reviews():
    if request.method == "GET": return jsonify({"reviews": db.data.get("reviews", [])[-50:]})
    u = current_user()
    if not u: return jsonify({"error": "Log in to leave a review."}), 401
    d = _body(); text = (d.get("text") or "").strip()
    if not text or len(text) > 1000: return jsonify({"error": "Review must be 1-1000 characters."}), 400
    db.data.setdefault("reviews", []).append({"username": u["username"], "text": text, "rating": d.get("rating"), "created_at": _now()}); db.save()
    return jsonify({"success": True}), 201


@app_routes.route("/api/users/search")
def search_users():
    q = (request.args.get("q") or "").strip().lower()
    if len(q) < 2: return jsonify({"results": []})
    return jsonify({"results": [{"username": u["username"], "role": u["role"]} for u in db.data["users"].values() if q in u["username"].lower()][:15]})


@app_routes.route("/sitemap.xml")
def sitemap_xml():
    base = os.environ.get("SITE_BASE_URL", request.host_url.rstrip("/"))
    urls = "\n".join(f"  <url><loc>{base}/{p}</loc></url>" for p in ["", "about", "tos", "downloads", "signup", "login", "sitemap", "license", "updates", "forums", "partners", "status", "music", "reading"])
    return Response(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}\n</urlset>', mimetype="application/xml")


@app_routes.route("/robots.txt")
def robots():
    base = os.environ.get("SITE_BASE_URL", request.host_url.rstrip("/"))
    return Response("User-agent: *\nDisallow: /dashboard\nDisallow: /admin\nDisallow: /messages\nDisallow: /api/\nAllow: /\nSitemap: " + base + "/sitemap.xml\n", mimetype="text/plain")


@app_routes.route("/manifest.json")
def manifest(): return current_app.send_static_file("manifest.json")


@app_routes.route("/service-worker.js")
def service_worker():
    r = current_app.send_static_file("service-worker.js"); r.headers["Service-Worker-Allowed"] = "/"; return r


@app_routes.route("/api/updates")
def updates(): return jsonify({"updates": sorted(db.data["updates"], key=lambda u: u["created_at"], reverse=True)})


@app_routes.route("/api/updates/unseen")
def unseen_update():
    ups = sorted(db.data["updates"], key=lambda u: u["created_at"], reverse=True)
    if not ups: return jsonify({"update": None})
    latest = ups[0]; u = current_user()
    seen = latest["id"] in u.get("seen_update_ids", []) if u else latest["id"] == request.cookies.get("bchat_seen_update", "")
    return jsonify({"update": None if seen else latest})


@app_routes.route("/api/updates/<uid>/mark-seen", methods=["POST"])
def mark_seen(uid):
    u = current_user(); resp = jsonify({"success": True})
    if u:
        if uid not in u.setdefault("seen_update_ids", []): u["seen_update_ids"].append(uid); db.save()
    else: resp.set_cookie("bchat_seen_update", uid, max_age=31536000)
    return resp


@app_routes.route("/api/license-requests", methods=["POST"])
def license_request():
    d = _body(); g = lambda k: (d.get(k) or "").strip()
    if not all(g(f) for f in ["full_name", "email", "phone", "address", "reason"]): return jsonify({"error": "Please fill in all required fields."}), 400
    if b2_configured() and not d.get("photo_base64"): return jsonify({"error": "A photo of yourself is required for a license request."}), 400
    rid = uuid.uuid4().hex; key = None
    if d.get("photo_base64"):
        try: key = store_encrypted_photo(f"license-{rid}", base64.b64decode(d["photo_base64"].split(",", 1)[-1]), db._fernet, "license-photos")
        except Exception: pass
    db.data["license_requests"].append({"id": rid, "full_name": g("full_name"), "email": g("email"), "phone": g("phone"), "license_type": d.get("license_type", "other"),
        "address": g("address"), "reason": g("reason"), "notes": g("notes"), "photo_key": key, "status": "pending", "submitted_by": session.get("username"), "submitted_at": _now()})
    db.save(); return jsonify({"success": True}), 201
