"""Reddit-shaped boards at bc/<slug>. Public read; login required to post/reply; votes; one level of reply nesting."""
import re, uuid
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify
from db import db
from modules.utils import login_required, current_user, feature_required

forums_bp = Blueprint("forums", __name__)
SLUG_RE = re.compile(r"^[a-z0-9-]{2,40}$")
_body = lambda: request.get_json(force=True, silent=True) or {}
_now = lambda: datetime.now(timezone.utc).isoformat()


@forums_bp.route("/forums")
def forums_index(): return render_template("forums.html", user=current_user())


@forums_bp.route("/forums/<board_slug>")
def board_page(board_slug): return render_template("forum_board.html", user=current_user(), board_slug=board_slug)


@forums_bp.route("/api/forums/boards")
def list_boards(): return jsonify({"boards": [{"slug": s, **b} for s, b in db.data["forum_boards"].items()]})


@forums_bp.route("/api/forums/boards", methods=["POST"])
@login_required
def create_board():
    if current_user()["role"] not in ("admin", "moderator"): return jsonify({"error": "Only admins/moderators can create boards."}), 403
    d = _body(); slug = (d.get("slug") or "").strip().lower()
    if not SLUG_RE.match(slug): return jsonify({"error": "Slug must be 2-40 lowercase letters/numbers/hyphens."}), 400
    if slug in db.data["forum_boards"]: return jsonify({"error": "That board already exists."}), 409
    db.data["forum_boards"][slug] = {"name": d.get("name", slug), "description": d.get("description", ""), "created_at": _now()}
    db.save(); return jsonify({"success": True, "slug": slug}), 201


@forums_bp.route("/api/forums/boards/<slug>/posts")
def list_posts(slug):
    top = request.args.get("sort") == "top"
    posts = sorted([p for p in db.data["forum_posts"] if p["board_slug"] == slug], key=lambda p: p["score"] if top else p["created_at"], reverse=True)
    return jsonify({"posts": posts})


@forums_bp.route("/api/forums/posts", methods=["POST"])
@login_required
@feature_required("forums")
def create_post():
    u = current_user(); d = _body(); slug = d.get("board_slug"); title, body = (d.get("title") or "").strip(), (d.get("body") or "").strip()
    if slug not in db.data["forum_boards"]: return jsonify({"error": "Board not found."}), 404
    if not title or not body: return jsonify({"error": "Title and body are required."}), 400
    post = {"id": uuid.uuid4().hex, "board_slug": slug, "author": u["username"], "title": title[:200], "body": body[:10000], "score": 0, "votes": {}, "created_at": _now()}
    db.data["forum_posts"].append(post); db.save()
    from modules.economy import complete_task; complete_task(u["username"], "first_forum_post")
    return jsonify({"success": True, "post": post}), 201


@forums_bp.route("/api/forums/posts/<pid>")
def get_post(pid):
    post = next((p for p in db.data["forum_posts"] if p["id"] == pid), None)
    if not post: return jsonify({"error": "Post not found."}), 404
    return jsonify({"post": post, "replies": [r for r in db.data["forum_replies"] if r["post_id"] == pid]})


@forums_bp.route("/api/forums/posts/<pid>/reply", methods=["POST"])
@login_required
@feature_required("forums")
def reply(pid):
    u = current_user(); d = _body(); body = (d.get("body") or "").strip()
    if not any(p["id"] == pid for p in db.data["forum_posts"]): return jsonify({"error": "Post not found."}), 404
    if not body: return jsonify({"error": "Reply cannot be empty."}), 400
    r = {"id": uuid.uuid4().hex, "post_id": pid, "parent_reply_id": d.get("parent_reply_id"), "author": u["username"], "body": body[:5000], "score": 0, "votes": {}, "created_at": _now()}
    db.data["forum_replies"].append(r); db.save(); return jsonify({"success": True, "reply": r}), 201


def _vote(coll, iid, username, direction):
    it = next((i for i in coll if i["id"] == iid), None)
    if not it: return None
    v = it.setdefault("votes", {}); d = 1 if direction > 0 else -1 if direction < 0 else 0
    v[username] = d if v.get(username, 0) != d else 0; it["score"] = sum(v.values()); return it


@forums_bp.route("/api/forums/posts/<pid>/vote", methods=["POST"])
@login_required
def vote_post(pid):
    it = _vote(db.data["forum_posts"], pid, current_user()["username"], int(_body().get("direction", 0)))
    if not it: return jsonify({"error": "Post not found."}), 404
    db.save(); return jsonify({"success": True, "score": it["score"]})


@forums_bp.route("/api/forums/replies/<rid>/vote", methods=["POST"])
@login_required
def vote_reply(rid):
    it = _vote(db.data["forum_replies"], rid, current_user()["username"], int(_body().get("direction", 0)))
    if not it: return jsonify({"error": "Reply not found."}), 404
    db.save(); return jsonify({"success": True, "score": it["score"]})
