"""News hub (news, updates, banners, surveys, forms), daily login streaks, richest leaderboard, gallery, upload review queue."""
import io, re, uuid
from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.utils import login_required, admin_required, current_user
from modules import uploads

hub_bp = Blueprint("hub", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_now = lambda: datetime.now(timezone.utc)
_iso = lambda: _now().isoformat()
_id = lambda: uuid.uuid4().hex[:8]


def _cfg():
    s = db.data.setdefault("economy_settings", {})
    return {"banner_fee": int(s.get("banner_fee", 0)), "survey_request_fee": int(s.get("survey_request_fee", 100)), "daily_rewards": s.get("daily_rewards") or [2, 3, 4, 5, 6, 8, 15]}


def add_news(kind, title, body="", pinned=False, link=None, auto=False):
    n = {"id": _id(), "kind": kind, "title": str(title)[:150], "body": str(body)[:3000], "link": link, "pinned": bool(pinned), "auto": auto, "created_at": _iso()}
    db.data["news"].append(n); db.data["news"] = db.data["news"][-500:]; return n


def startup():
    from modules.passes import seed; seed()
    if not db.data["meta"].get("daily_v2"):  # the old auto daily-login task is replaced by the streak system
        t = db.data["tasks"].get("daily_login")
        if t: t["active"] = False
        db.data["meta"]["daily_v2"] = True; db.save()


for _p, _t in (("/news", "news.html"), ("/gallery", "gallery.html"), ("/leaderboard", "leaderboard.html"), ("/creator", "creator.html"), ("/devlab", "devlab.html"), ("/os", "os.html")):
    hub_bp.add_url_rule(_p, _t.split(".")[0] + "_page", (lambda t: lambda: render_template(t, user=current_user()))(_t))


# ---------------- news ----------------
@hub_bp.route("/api/news")
def news_feed():
    kind = request.args.get("kind"); items = list(db.data["news"])
    items += [{"id": u["id"], "kind": "update", "title": f"v{u['version']} {u.get('title','')}".strip(), "body": u["description"], "link": "/updates", "pinned": False, "created_at": u["created_at"], "images": u.get("images", [])} for u in db.data["updates"]]
    if kind: items = [i for i in items if i["kind"] == kind]
    items.sort(key=lambda i: (not i.get("pinned"), i["created_at"]), reverse=False); items.sort(key=lambda i: i["created_at"], reverse=True); items.sort(key=lambda i: not i.get("pinned"))
    return jsonify({"news": items[:100]})


@hub_bp.route("/api/news/unseen")
@login_required
def news_unseen():
    u = current_user(); seen = set(u.get("seen_news", [])); items = [n for n in db.data["news"] if n["id"] not in seen and not n.get("auto")]
    items.sort(key=lambda n: n["created_at"], reverse=True); return jsonify({"news": items[:3], "count": len(items)})


@hub_bp.route("/api/news/seen", methods=["POST"])
@login_required
def news_seen():
    u = current_user(); ids = [str(i) for i in (_body().get("ids") or [])][:50]; s = u.setdefault("seen_news", [])
    for i in ids:
        if i not in s: s.append(i)
    u["seen_news"] = s[-300:]; db.save(); return jsonify({"success": True})


@hub_bp.route("/api/admin/news", methods=["POST"])
@admin_required
def admin_news():
    d = _body(); t = (d.get("title") or "").strip()
    if not t: return jsonify({"error": "A title is required."}), 400
    link = d.get("link") or None
    if link and not (link.startswith("/") or link.startswith("https://")): return jsonify({"error": "Links must start with / or https://"}), 400
    n = add_news(d.get("kind") if d.get("kind") in ("news", "update", "new", "price", "banner", "survey") else "news", t, d.get("body", ""), d.get("pinned"), link); db.save(); return jsonify({"success": True, "id": n["id"]}), 201


@hub_bp.route("/api/admin/news/<nid>", methods=["DELETE"])
@admin_required
def admin_news_del(nid): db.data["news"] = [n for n in db.data["news"] if n["id"] != nid]; db.save(); return jsonify({"success": True})


# ---------------- banners (featured books / published work) ----------------
@hub_bp.route("/api/banner")
def banners():
    now = _now(); return jsonify({"banners": [{"id": b["id"], "title": b["title"], "description": b["description"], "link": b["link"]} for b in db.data["banner_apps"] if b["status"] == "approved" and b.get("expires_at") and datetime.fromisoformat(b["expires_at"]) > now]})


@hub_bp.route("/api/banner/apply", methods=["POST"])
@login_required
def banner_apply():
    u = current_user(); d = _body(); g = lambda k, n: (d.get(k) or "").strip()[:n]
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to apply."}), 403
    if not g("title", 100) or not g("description", 300) or not g("reason", 500): return jsonify({"error": "Title, description and a reason are required."}), 400
    link = g("link", 300)
    if not link.startswith("https://"): return jsonify({"error": "Your link must start with https://"}), 400
    if sum(1 for b in db.data["banner_apps"] if b["owner"] == u["username"] and b["status"] == "pending") >= 2: return jsonify({"error": "You already have 2 applications waiting."}), 429
    fee = _cfg()["banner_fee"]
    if fee and u.get("bc_coins", 0) < fee: return jsonify({"error": f"The application fee is {fee} coins."}), 400
    if fee: db.add_coins(u["username"], -fee, "Banner application fee")
    db.data["banner_apps"].append({"id": _id(), "owner": u["username"], "title": g("title", 100), "description": g("description", 300), "link": link, "reason": g("reason", 500), "days": max(1, min(int(d.get("days") or 7), 30)), "fee": fee, "status": "pending", "created_at": _iso()})
    db.save(); return jsonify({"success": True}), 201


@hub_bp.route("/api/banner/mine")
@login_required
def banner_mine(): return jsonify({"applications": [b for b in db.data["banner_apps"] if b["owner"] == current_user()["username"]]})


@hub_bp.route("/api/admin/banner-apps")
@admin_required
def admin_banner_apps(): return jsonify({"applications": list(reversed(db.data["banner_apps"]))})


@hub_bp.route("/api/admin/banner-apps/<bid>/decide", methods=["POST"])
@admin_required
def admin_banner_decide(bid):
    d = _body(); b = next((x for x in db.data["banner_apps"] if x["id"] == bid), None)
    if not b or b["status"] != "pending": return jsonify({"error": "Not found or already decided."}), 404
    if d.get("approve"):
        days = max(1, min(int(d.get("days") or b["days"]), 90)); b.update(status="approved", starts_at=_iso(), expires_at=(_now() + timedelta(days=days)).isoformat(), note=(d.get("note") or "")[:300])
        add_news("banner", f"Featured: {b['title']}", b["description"], False, b["link"])
    else:
        b.update(status="rejected", note=(d.get("note") or "")[:300])
        if b.get("fee"): db.add_coins(b["owner"], b["fee"], "Banner application refunded")
    db.save()
    try:
        from modules.push import send_push_to_user; send_push_to_user(b["owner"], "Your banner application", f"{'Approved' if d.get('approve') else 'Rejected'}: {b['title']}", "/news")
    except Exception: pass
    return jsonify({"success": True})


@hub_bp.route("/api/admin/banner", methods=["POST"])
@admin_required
def admin_banner_add():
    d = _body(); link = (d.get("link") or "").strip()
    if not (d.get("title") or "").strip() or not link.startswith(("https://", "/")): return jsonify({"error": "Title and a link (https:// or /) are required."}), 400
    db.data["banner_apps"].append({"id": _id(), "owner": "admin", "title": d["title"][:100], "description": (d.get("description") or "")[:300], "link": link, "reason": "admin", "days": 0, "fee": 0, "status": "approved", "created_at": _iso(), "expires_at": (_now() + timedelta(days=max(1, min(int(d.get("days") or 30), 365)))).isoformat()})
    db.save(); return jsonify({"success": True}), 201


@hub_bp.route("/api/admin/banner-apps/<bid>", methods=["DELETE"])
@admin_required
def admin_banner_del(bid): db.data["banner_apps"] = [b for b in db.data["banner_apps"] if b["id"] != bid]; db.save(); return jsonify({"success": True})


# ---------------- surveys ----------------
def _clean_questions(qs):
    out = []
    for i, q in enumerate((qs or [])[:15]):
        t = str(q.get("text") or "").strip()[:200]; ty = q.get("type")
        if not t or ty not in ("choice", "multi", "scale", "text"): continue
        opts = [str(o).strip()[:80] for o in (q.get("options") or []) if str(o).strip()][:10]
        if ty in ("choice", "multi") and len(opts) < 2: continue
        out.append({"id": str(i), "type": ty, "text": t, "options": opts if ty in ("choice", "multi") else []})
    return out


def _aggregate(s):
    res = []
    for q in s["questions"]:
        vals = [r["answers"].get(q["id"]) for r in s.get("responses", []) if r["answers"].get(q["id"]) not in (None, "", [])]
        if q["type"] in ("choice", "multi"):
            c = {o: 0 for o in q["options"]}
            for v in vals:
                for x in (v if isinstance(v, list) else [v]):
                    if x in c: c[x] += 1
            res.append({"id": q["id"], "text": q["text"], "type": q["type"], "counts": c, "n": len(vals)})
        elif q["type"] == "scale":
            nums = [int(v) for v in vals if str(v).isdigit()]; res.append({"id": q["id"], "text": q["text"], "type": "scale", "avg": round(sum(nums) / len(nums), 2) if nums else None, "n": len(nums)})
        else: res.append({"id": q["id"], "text": q["text"], "type": "text", "answers": [str(v)[:500] for v in vals][-50:], "n": len(vals)})
    return res


def _make_survey(title, desc, questions, reward=0, owner="admin", days=None):
    s = {"id": _id(), "title": title[:120], "description": desc[:500], "questions": questions, "reward": max(0, min(int(reward or 0), 50)), "owner": owner, "status": "open", "created_at": _iso(), "closes_at": (_now() + timedelta(days=days)).isoformat() if days else None, "responses": []}
    db.data["surveys"].append(s); add_news("survey", f"New survey: {s['title']}", s["description"], False, "/news#surveys"); return s


@hub_bp.route("/api/surveys")
def surveys_open():
    u = current_user(); now = _now(); out = []
    for s in db.data["surveys"]:
        if s["status"] != "open" or (s.get("closes_at") and datetime.fromisoformat(s["closes_at"]) < now): continue
        out.append({"id": s["id"], "title": s["title"], "description": s["description"], "questions": s["questions"], "reward": s["reward"], "answered": bool(u) and any(r["user"] == u["username"] for r in s["responses"])})
    return jsonify({"surveys": out})


@hub_bp.route("/api/surveys/<sid>/answer", methods=["POST"])
@login_required
def survey_answer(sid):
    u = current_user(); s = next((x for x in db.data["surveys"] if x["id"] == sid and x["status"] == "open"), None); a = _body().get("answers") or {}
    if not s: return jsonify({"error": "This survey isn't open."}), 404
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to answer surveys."}), 403
    if any(r["user"] == u["username"] for r in s["responses"]): return jsonify({"error": "You've already answered this survey."}), 400
    clean = {}
    for q in s["questions"]:
        v = a.get(q["id"])
        if q["type"] == "choice" and v in q["options"]: clean[q["id"]] = v
        elif q["type"] == "multi" and isinstance(v, list): clean[q["id"]] = [x for x in v if x in q["options"]]
        elif q["type"] == "scale" and str(v).isdigit() and 1 <= int(v) <= 5: clean[q["id"]] = int(v)
        elif q["type"] == "text" and isinstance(v, str) and v.strip(): clean[q["id"]] = v.strip()[:500]
    if not clean: return jsonify({"error": "Please answer at least one question."}), 400
    s["responses"].append({"user": u["username"], "answers": clean, "at": _iso()})
    if s["reward"]: db.add_coins(u["username"], s["reward"], f"Survey reward: {s['title']}")
    db.save(); return jsonify({"success": True, "reward": s["reward"]})


@hub_bp.route("/api/admin/surveys", methods=["GET", "POST"])
@admin_required
def admin_surveys():
    if request.method == "POST":
        d = _body(); qs = _clean_questions(d.get("questions"))
        if not (d.get("title") or "").strip() or not qs: return jsonify({"error": "A title and at least one valid question are required."}), 400
        s = _make_survey(d["title"], d.get("description") or "", qs, d.get("reward"), "admin", int(d["days"]) if d.get("days") else None); db.save(); return jsonify({"success": True, "id": s["id"]}), 201
    return jsonify({"surveys": [{k: v for k, v in s.items() if k != "responses"} | {"responses": len(s["responses"]), "results": _aggregate(s)} for s in reversed(db.data["surveys"])]})


@hub_bp.route("/api/admin/surveys/<sid>", methods=["DELETE", "PUT"])
@admin_required
def admin_survey_edit(sid):
    s = next((x for x in db.data["surveys"] if x["id"] == sid), None)
    if not s: return jsonify({"error": "Not found."}), 404
    if request.method == "DELETE": db.data["surveys"].remove(s)
    else: s["status"] = "closed" if _body().get("close") else "open"
    db.save(); return jsonify({"success": True})


@hub_bp.route("/api/survey-requests", methods=["POST"])
@login_required
def survey_request():
    u = current_user(); d = _body(); qs = _clean_questions(d.get("questions")); title = (d.get("title") or "").strip()[:120]; reason = (d.get("reason") or "").strip()[:500]; fee = _cfg()["survey_request_fee"]
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account first."}), 403
    if not title or not reason or not qs: return jsonify({"error": "A title, a reason and at least one valid question are required."}), 400
    if sum(1 for r in db.data["survey_requests"] if r["owner"] == u["username"] and r["status"] == "pending") >= 2: return jsonify({"error": "You already have 2 requests waiting."}), 429
    if u.get("bc_coins", 0) < fee: return jsonify({"error": f"A survey request costs {fee} BC Coins."}), 400
    db.add_coins(u["username"], -fee, f"Survey request: {title}"); db.data["survey_requests"].append({"id": _id(), "owner": u["username"], "title": title, "reason": reason, "questions": qs, "fee": fee, "status": "pending", "created_at": _iso()}); db.save(); return jsonify({"success": True, "fee": fee}), 201


@hub_bp.route("/api/survey-requests/mine")
@login_required
def survey_requests_mine():
    n = current_user()["username"]; out = []
    for r in db.data["survey_requests"]:
        if r["owner"] != n: continue
        item = dict(r)
        if r.get("survey_id"):
            s = next((x for x in db.data["surveys"] if x["id"] == r["survey_id"]), None)
            if s: item["results"] = _aggregate(s); item["responses"] = len(s["responses"])
        out.append(item)
    return jsonify({"requests": out, "fee": _cfg()["survey_request_fee"]})


@hub_bp.route("/api/admin/survey-requests")
@admin_required
def admin_survey_requests(): return jsonify({"requests": list(reversed(db.data["survey_requests"]))})


@hub_bp.route("/api/admin/survey-requests/<rid>/decide", methods=["POST"])
@admin_required
def admin_survey_decide(rid):
    d = _body(); r = next((x for x in db.data["survey_requests"] if x["id"] == rid), None)
    if not r or r["status"] != "pending": return jsonify({"error": "Not found or already decided."}), 404
    if d.get("approve"): s = _make_survey(r["title"], f"Community survey by {r['owner']}", r["questions"], 0, r["owner"], 14); r.update(status="approved", survey_id=s["id"])
    else: r["status"] = "rejected"; db.add_coins(r["owner"], r["fee"], f"Survey request refunded: {r['title']}")
    r["note"] = (d.get("note") or "")[:300]; db.save(); return jsonify({"success": True})


# ---------------- custom forms ----------------
def _clean_fields(fs):
    out = []
    for i, f in enumerate((fs or [])[:20]):
        label = str(f.get("label") or "").strip()[:150]; ty = f.get("type")
        if not label or ty not in ("text", "textarea", "choice", "checkbox"): continue
        out.append({"id": str(i), "label": label, "type": ty, "required": bool(f.get("required")), "options": [str(o).strip()[:80] for o in (f.get("options") or []) if str(o).strip()][:10] if ty == "choice" else []})
    return out


@hub_bp.route("/api/forms")
def forms_list(): return jsonify({"forms": [{"id": f["id"], "title": f["title"], "description": f["description"], "fields": f["fields"]} for f in db.data["forms"] if f.get("open", True)]})


@hub_bp.route("/api/forms/<fid>/submit", methods=["POST"])
@login_required
def form_submit(fid):
    u = current_user(); f = next((x for x in db.data["forms"] if x["id"] == fid and x.get("open", True)), None); v = _body().get("values") or {}
    if not f: return jsonify({"error": "That form isn't open."}), 404
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to submit forms."}), 403
    if not f.get("multiple") and any(s["form_id"] == fid and s["user"] == u["username"] for s in db.data["form_submissions"]): return jsonify({"error": "You've already submitted this form."}), 400
    clean = {}
    for fl in f["fields"]:
        x = v.get(fl["id"])
        if fl["type"] == "checkbox": x = bool(x)
        elif fl["type"] == "choice": x = x if x in fl["options"] else None
        else: x = (str(x).strip()[:2000] if x else None)
        if fl["required"] and not x: return jsonify({"error": f"“{fl['label']}” is required."}), 400
        clean[fl["id"]] = x
    db.data["form_submissions"].append({"id": _id(), "form_id": fid, "user": u["username"], "values": clean, "at": _iso()}); db.save(); return jsonify({"success": True}), 201


@hub_bp.route("/api/admin/forms", methods=["GET", "POST"])
@admin_required
def admin_forms():
    if request.method == "POST":
        d = _body(); fs = _clean_fields(d.get("fields"))
        if not (d.get("title") or "").strip() or not fs: return jsonify({"error": "A title and at least one valid field are required."}), 400
        db.data["forms"].append({"id": _id(), "title": d["title"][:120], "description": (d.get("description") or "")[:500], "fields": fs, "open": True, "multiple": bool(d.get("multiple")), "created_at": _iso()}); db.save(); return jsonify({"success": True}), 201
    return jsonify({"forms": [dict(f, submissions=sum(1 for s in db.data["form_submissions"] if s["form_id"] == f["id"])) for f in reversed(db.data["forms"])]})


@hub_bp.route("/api/admin/forms/<fid>", methods=["DELETE", "PUT"])
@admin_required
def admin_form_edit(fid):
    f = next((x for x in db.data["forms"] if x["id"] == fid), None)
    if not f: return jsonify({"error": "Not found."}), 404
    if request.method == "DELETE": db.data["forms"].remove(f); db.data["form_submissions"] = [s for s in db.data["form_submissions"] if s["form_id"] != fid]
    else: f["open"] = not _body().get("close")
    db.save(); return jsonify({"success": True})


@hub_bp.route("/api/admin/forms/<fid>/submissions")
@admin_required
def admin_form_subs(fid): return jsonify({"submissions": [s for s in db.data["form_submissions"] if s["form_id"] == fid]})


# ---------------- daily login streak ----------------
def _today(): return _now().strftime("%Y-%m-%d")


@hub_bp.route("/api/daily/status")
@login_required
def daily_status():
    u = current_user(); d = u.get("daily") or {"last": None, "streak": 0}; rw = _cfg()["daily_rewards"]; yest = (_now() - timedelta(days=1)).strftime("%Y-%m-%d")
    streak = d["streak"] if d["last"] in (_today(), yest) else 0; can = d["last"] != _today() and not u.get("is_temp")
    return jsonify({"can_claim": can, "streak": streak, "next_reward": rw[streak % len(rw)] if can else None, "rewards": rw})


@hub_bp.route("/api/daily/claim", methods=["POST"])
@login_required
def daily_claim():
    u = current_user()
    if u.get("is_temp"): return jsonify({"error": "Guest accounts can't claim daily rewards."}), 403
    d = u.setdefault("daily", {"last": None, "streak": 0}); today = _today(); yest = (_now() - timedelta(days=1)).strftime("%Y-%m-%d"); rw = _cfg()["daily_rewards"]
    if d["last"] == today: return jsonify({"error": "You already claimed today — come back tomorrow!"}), 400
    d["streak"] = d["streak"] + 1 if d["last"] == yest else 1; d["last"] = today; amount = rw[(d["streak"] - 1) % len(rw)]
    db.add_coins(u["username"], amount, f"Daily login (day {d['streak']})"); from modules.engage import bump; bump(u, "daily_claim"); db.save(); return jsonify({"success": True, "amount": amount, "streak": d["streak"], "new_balance": u["bc_coins"]})


# ---------------- leaderboard (richest) ----------------
@hub_bp.route("/api/leaderboard/richest")
def richest():
    rows = [u for u in db.data["users"].values() if not u.get("is_temp") and u.get("role") != "admin" and not u.get("hide_leaderboard") and not db.is_account_banned(u["username"])]
    rows.sort(key=lambda u: -u.get("bc_coins", 0)); me = current_user()
    return jsonify({"leaders": [{"rank": i + 1, "username": u["username"], "coins": u.get("bc_coins", 0)} for i, u in enumerate(rows[:25])], "my_rank": next((i + 1 for i, u in enumerate(rows) if me and u["username"] == me["username"]), None)})


@hub_bp.route("/api/me/leaderboard-visibility", methods=["POST"])
@login_required
def leaderboard_visibility(): current_user()["hide_leaderboard"] = bool(_body().get("hidden")); db.save(); return jsonify({"success": True})


# ---------------- gallery (images, admin-approved) ----------------
def _image(data):
    from PIL import Image
    im = Image.open(io.BytesIO(data)); im.load(); im = im.convert("RGB"); im.thumbnail((1600, 1600)); out = io.BytesIO(); im.save(out, "JPEG", quality=85, optimize=True); return out.getvalue()


@hub_bp.route("/api/gallery", methods=["GET", "POST"])
def gallery():
    u = current_user()
    if request.method == "POST":
        if not u or u.get("is_temp"): return jsonify({"error": "Log in with a full account to share your work."}), 401
        if not db.feature_enabled("gallery"): return jsonify({"error": "The gallery is switched off."}), 403
        if not uploads.configured(): return jsonify({"error": "Uploads aren't set up on this server yet."}), 503
        f = request.files.get("file"); title = (request.form.get("title") or "").strip()[:100]
        if not f or not title: return jsonify({"error": "A title and an image are required."}), 400
        data = f.read(4_000_001)
        if len(data) > 4_000_000 or not uploads.sniff(data, ["png", "jpg", "webp"]): return jsonify({"error": "Use a PNG, JPG or WebP image under 4 MB."}), 400
        if sum(1 for g in db.data["gallery"] if g["owner"] == u["username"] and g["status"] == "pending") >= 3: return jsonify({"error": "You have 3 pieces waiting for review already."}), 429
        try: key = uploads.put("gallery", _image(data), "jpg", "image/jpeg")
        except Exception: return jsonify({"error": "That image couldn't be processed."}), 400
        db.data["gallery"].append({"id": _id(), "owner": u["username"], "title": title, "description": (request.form.get("description") or "").strip()[:500], "key": key, "likes": [], "status": "pending", "created_at": _iso()}); db.save(); return jsonify({"success": True, "status": "pending"}), 201
    mine = request.args.get("mine") and u
    items = [g for g in db.data["gallery"] if (g["owner"] == u["username"] if mine else g["status"] == "approved")]
    return jsonify({"items": [{"id": g["id"], "title": g["title"], "description": g["description"], "owner": g["owner"], "likes": len(g["likes"]), "liked": bool(u) and u["username"] in g["likes"], "status": g["status"]} for g in reversed(items)][:120]})


@hub_bp.route("/api/gallery/<gid>/image")
def gallery_image(gid):
    g = next((x for x in db.data["gallery"] if x["id"] == gid), None); u = current_user()
    if not g or (g["status"] != "approved" and not (u and (u["username"] == g["owner"] or u.get("role") == "admin"))): return "Not found", 404
    return uploads.serve(g["key"], "image/jpeg")


@hub_bp.route("/api/gallery/<gid>/like", methods=["POST"])
@login_required
def gallery_like(gid):
    u = current_user(); g = next((x for x in db.data["gallery"] if x["id"] == gid and x["status"] == "approved"), None)
    if not g: return jsonify({"error": "Not found."}), 404
    (g["likes"].remove if u["username"] in g["likes"] else g["likes"].append)(u["username"]); db.save(); return jsonify({"likes": len(g["likes"]), "liked": u["username"] in g["likes"]})


@hub_bp.route("/api/gallery/<gid>", methods=["DELETE"])
@login_required
def gallery_delete(gid):
    u = current_user(); g = next((x for x in db.data["gallery"] if x["id"] == gid), None)
    if not g or not (g["owner"] == u["username"] or u.get("role") == "admin"): return jsonify({"error": "Not found."}), 404
    uploads.delete(g["key"]); db.data["gallery"].remove(g); db.save(); return jsonify({"success": True})


# ---------------- admin: one review queue for every kind of community upload ----------------
KINDS = {"gallery": ("gallery", "list"), "book": ("store_books", "dict"), "track": ("community_tracks", "dict"), "game": ("custom_games", "dict"), "bottle": ("bottles", "dict")}


def _rows(kind):
    t, shape = KINDS[kind]; data = db.data.setdefault(t, [] if shape == "list" else {}); return list(data) if shape == "list" else [dict(v, id=k) for k, v in data.items()]


@hub_bp.route("/api/admin/review")
@admin_required
def review_list():
    out = []
    for kind in KINDS:
        for r in _rows(kind):
            if r.get("status") == "pending": out.append({"kind": kind, "id": r["id"], "title": r.get("title") or r.get("name"), "owner": r.get("owner"), "description": r.get("description", ""), "created_at": r.get("created_at"), "price": r.get("price")})
    return jsonify({"pending": out, "storage": uploads.configured()})


@hub_bp.route("/api/admin/review/<kind>/<rid>", methods=["POST"])
@admin_required
def review_decide(kind, rid):
    if kind not in KINDS: return jsonify({"error": "Unknown kind."}), 404
    t, shape = KINDS[kind]; rec = next((r for r in db.data[t] if r["id"] == rid), None) if shape == "list" else db.data[t].get(rid)
    if not rec or rec.get("status") != "pending": return jsonify({"error": "Not found or already decided."}), 404
    d = _body(); ok = bool(d.get("approve")); rec["status"] = "approved" if ok else "rejected"; rec["note"] = (d.get("note") or "")[:300]; rec["reviewed_at"] = _iso()
    if not ok:
        for k in ("key", "cover_key", "file_key"): uploads.delete(rec.get(k))
        if kind == "game": db.data["custom_games"].pop(rid, None)
    db.save()
    try:
        from modules.push import send_push_to_user
        if rec.get("owner"): send_push_to_user(rec["owner"], "Your upload was " + ("approved 🎉" if ok else "not approved"), str(rec.get("title") or rec.get("name") or "")[:80], "/gallery")
    except Exception: pass
    return jsonify({"success": True})
