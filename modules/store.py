"""Reading extras: Open Library search, Project Gutenberg EPUBs (ePUB.js), and the community Book Store (admin-approved uploads,
sellers set the price in BC Coins, 10% system cut by default, buyers can read/download their purchases)."""
import math, re, time, uuid
from urllib.parse import urlparse, urljoin
import requests
from flask import Blueprint, render_template, request, jsonify, Response
from db import db
from modules import uploads
from modules.utils import login_required, admin_required, current_user
from modules.passes import require, has_feature
from modules.media import _cached, _public_host, UA

store_bp = Blueprint("store", __name__)
_body = lambda: request.get_json(force=True, silent=True) or {}
_iso = lambda: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


@store_bp.route("/bookstore")
def bookstore_page(): return render_template("bookstore.html", user=current_user())


# ---------------- Open Library (no API key needed) ----------------
@store_bp.route("/api/openlibrary/search")
def openlibrary_search():
    g = require("books_read")
    if g: return g
    q = (request.args.get("q") or "").strip()[:100]; page = max(1, int(request.args.get("page", 1) or 1))
    if len(q) < 2: return jsonify({"books": []})
    try: d = _cached(("ol", q, page), 300, lambda: requests.get("https://openlibrary.org/search.json", headers=UA, timeout=12, params={"q": q, "page": page, "limit": 20, "fields": "key,title,author_name,first_publish_year,cover_i,ia,public_scan_b,ebook_access"}).json())
    except (requests.RequestException, ValueError): return jsonify({"error": "Open Library is unreachable right now.", "books": []}), 502
    out = []
    for b in d.get("docs", []):
        ia = next((i for i in (b.get("ia") or []) if re.fullmatch(r"[A-Za-z0-9._-]{3,100}", i)), None)
        out.append({"key": b.get("key"), "title": b.get("title", "")[:140], "authors": (b.get("author_name") or [])[:3], "year": b.get("first_publish_year"), "cover": f"https://covers.openlibrary.org/b/id/{b['cover_i']}-M.jpg" if b.get("cover_i") else None,
                    "read_id": ia if b.get("public_scan_b") else None, "borrow_url": f"https://openlibrary.org{b['key']}" if b.get("key") else None})
    return jsonify({"books": out, "has_more": len(out) == 20})


# ---------------- Gutenberg EPUB (public domain) ----------------
def _fetch_bytes(url, limit=15_000_000):
    for _ in range(4):
        u = urlparse(url)
        if u.scheme != "https" or not u.hostname or not _public_host(u.hostname): raise ValueError("That address isn't allowed.")
        r = requests.get(url, headers=UA, timeout=25, stream=True, allow_redirects=False)
        if r.is_redirect or r.status_code in (301, 302, 303, 307, 308): url = urljoin(url, r.headers.get("Location", "")); continue
        r.raise_for_status(); buf = bytearray()
        for chunk in r.iter_content(65536):
            buf += chunk
            if len(buf) > limit: raise ValueError("That file is too large.")
        return bytes(buf)
    raise ValueError("Too many redirects.")


@store_bp.route("/api/books/gutenberg/<int:bid>/epub")
def gutenberg_epub(bid):
    g = require("books_read")
    if g: return g
    dl = request.args.get("download") == "1"
    if dl:
        g = require("books_download")
        if g: return g
    try:
        meta = requests.get(f"https://gutendex.com/books/{bid}", headers=UA, timeout=15); meta.raise_for_status(); fm = meta.json().get("formats", {})
        url = next((v for k, v in fm.items() if k.startswith("application/epub+zip")), None)
        if not url: return jsonify({"error": "This book has no EPUB — use the text reader."}), 404
        data = _fetch_bytes(url)
    except (ValueError, requests.RequestException) as e: return jsonify({"error": f"Couldn't fetch the EPUB: {e}"}), 502
    h = {"Content-Disposition": f'attachment; filename="gutenberg-{bid}.epub"' if dl else "inline", "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=600"}
    return Response(data, mimetype="application/epub+zip", headers=h)


# ---------------- community Book Store ----------------
def _fee_pct():
    try: return float(db.data.get("economy_settings", {}).get("store_fee_percent", 10))
    except (TypeError, ValueError): return 10.0


def _can_read(u, b):
    return b["price"] == 0 or (u and (u["username"] == b["owner"] or u.get("role") == "admin" or b["id"] in (u.get("store_library") or [])))


def _public(b, u):
    return {"id": b["id"], "title": b["title"], "author": b["author"], "description": b["description"], "price": b["price"], "seller": b["owner"], "format": b["ext"], "sales": b["sales"], "has_cover": bool(b.get("cover_key")), "status": b["status"], "owned": bool(_can_read(u, b))}


@store_bp.route("/api/store/books", methods=["GET", "POST"])
def store_books():
    u = current_user()
    if request.method == "POST":
        if not u or u.get("is_temp"): return jsonify({"error": "Log in with a full account to sell a book."}), 401
        if not db.feature_enabled("bookstore"): return jsonify({"error": "The Book Store is switched off."}), 403
        if not uploads.configured(): return jsonify({"error": "Uploads aren't set up on this server yet."}), 503
        f = request.form; title = (f.get("title") or "").strip()[:150]; file = request.files.get("file")
        if not title or not file: return jsonify({"error": "A title and a PDF or EPUB file are required."}), 400
        if f.get("attest") not in ("1", "true", "on"): return jsonify({"error": "Please confirm you own the rights to share and sell this book."}), 400
        try: price = int(f.get("price") or 0)
        except ValueError: return jsonify({"error": "Price must be a whole number of coins."}), 400
        if not 0 <= price <= 5000: return jsonify({"error": "Price must be between 0 and 5000 coins."}), 400
        data = file.read(25_000_001)
        if len(data) > 25_000_000: return jsonify({"error": "Files must be under 25 MB."}), 400
        kind = uploads.sniff(data, ["pdf", "epub"])
        if not kind: return jsonify({"error": "That doesn't look like a real PDF or EPUB file."}), 400
        if sum(1 for b in db.data["store_books"].values() if b["owner"] == u["username"] and b["status"] == "pending") >= 3: return jsonify({"error": "You have 3 books waiting for review already."}), 429
        cover_key = None; cv = request.files.get("cover")
        if cv:
            cd = cv.read(1_000_001)
            if len(cd) > 1_000_000 or not uploads.sniff(cd, ["png", "jpg", "webp"]): return jsonify({"error": "Cover must be a PNG/JPG/WebP under 1 MB."}), 400
            from modules.hub import _image
            try: cover_key = uploads.put("covers", _image(cd), "jpg", "image/jpeg")
            except Exception: return jsonify({"error": "That cover image couldn't be processed."}), 400
        bid = uuid.uuid4().hex[:8]; admin = u.get("role") == "admin"
        db.data["store_books"][bid] = {"id": bid, "title": title, "author": (f.get("author") or "").strip()[:100], "description": (f.get("description") or "").strip()[:1500], "price": price, "owner": u["username"], "key": uploads.put("books", data, kind[0], kind[1]), "ext": kind[0], "mime": kind[1],
                                      "cover_key": cover_key, "status": "approved" if admin else "pending", "sales": 0, "earned": 0, "attested": True, "created_at": _iso()}
        db.save(); return jsonify({"success": True, "status": db.data["store_books"][bid]["status"]}), 201
    q = (request.args.get("q") or "").strip().lower(); mine = request.args.get("mine") and u
    rows = [b for b in db.data["store_books"].values() if (b["owner"] == u["username"] if mine else b["status"] == "approved") and (not q or q in b["title"].lower() or q in b["author"].lower())]
    rows.sort(key=lambda b: (-b["sales"], b["created_at"])); return jsonify({"books": [_public(b, u) | ({"earned": b["earned"]} if mine else {}) for b in rows][:100], "fee_percent": _fee_pct()})


@store_bp.route("/api/store/books/<bid>/cover")
def store_cover(bid):
    b = db.data["store_books"].get(bid)
    if not b or b["status"] != "approved" or not b.get("cover_key"): return "Not found", 404
    return uploads.serve(b["cover_key"], "image/jpeg")


@store_bp.route("/api/store/books/<bid>/buy", methods=["POST"])
@login_required
def store_buy(bid):
    u = current_user(); b = db.data["store_books"].get(bid)
    if not b or b["status"] != "approved": return jsonify({"error": "That book isn't available."}), 404
    if u.get("is_temp"): return jsonify({"error": "Sign up for a full account to buy books."}), 403
    if b["owner"] == u["username"] or b["id"] in (u.get("store_library") or []): return jsonify({"error": "You already have this book."}), 400
    if b["price"] == 0: u.setdefault("store_library", []).append(bid); db.save(); return jsonify({"success": True, "new_balance": u["bc_coins"]})
    seller = db.data["users"].get(b["owner"])
    with db._lock:
        if u.get("bc_coins", 0) < b["price"]: return jsonify({"error": "Not enough BC Coins."}), 400
        fee = 0 if (seller and seller.get("role") == "admin") else math.ceil(b["price"] * _fee_pct() / 100) if _fee_pct() > 0 else 0
        db.add_coins(u["username"], -b["price"], f"Bought book: {b['title']}")
        if seller: db.add_coins(seller["username"], b["price"] - fee, f"Book sale: {b['title']} (fee {fee})")
        db.data["meta"]["system_coins"] = db.data["meta"].get("system_coins", 0) + fee; b["sales"] += 1; b["earned"] += b["price"] - fee
        u.setdefault("store_library", []).append(bid); db.data["store_sales"].append({"id": uuid.uuid4().hex[:8], "book_id": bid, "buyer": u["username"], "seller": b["owner"], "price": b["price"], "fee": fee, "at": _iso()}); db.data["store_sales"] = db.data["store_sales"][-5000:]; db.save()
    try:
        from modules.push import send_push_to_user; send_push_to_user(b["owner"], f"🛒 {u['username']} bought “{b['title'][:40]}”", f"+{b['price'] - fee} BC Coins", "/bookstore")
    except Exception: pass
    return jsonify({"success": True, "new_balance": u["bc_coins"], "fee": fee})


@store_bp.route("/api/store/books/<bid>/file")
def store_file(bid):
    u = current_user(); b = db.data["store_books"].get(bid)
    if not b: return "Not found", 404
    if b["status"] != "approved" and not (u and (u["username"] == b["owner"] or u.get("role") == "admin")): return "Not found", 404
    if not _can_read(u, b): return "Buy this book to read or download it.", 402
    dl = request.args.get("download") == "1"; return uploads.serve(b["key"], b["mime"], filename=f"{b['title'][:60]}.{b['ext']}", download=dl)


@store_bp.route("/api/store/books/<bid>", methods=["DELETE"])
@login_required
def store_delete(bid):
    u = current_user(); b = db.data["store_books"].get(bid)
    if not b or not (b["owner"] == u["username"] or u.get("role") == "admin"): return jsonify({"error": "Not found."}), 404
    uploads.delete(b["key"]); uploads.delete(b.get("cover_key")); db.data["store_books"].pop(bid); db.save(); return jsonify({"success": True})


@store_bp.route("/api/store/books/<bid>/report", methods=["POST"])
@login_required
def store_report(bid):
    if bid not in db.data["store_books"]: return jsonify({"error": "Not found."}), 404
    db.data["uploads_review"].append({"kind": "book_report", "book_id": bid, "by": current_user()["username"], "reason": (_body().get("reason") or "")[:300], "at": _iso()}); db.save(); return jsonify({"success": True})


@store_bp.route("/api/admin/store")
@admin_required
def admin_store():
    return jsonify({"reports": [r for r in db.data["uploads_review"] if r["kind"] == "book_report"][-100:], "system_coins": db.data["meta"].get("system_coins", 0), "fee_percent": _fee_pct(),
                    "sales": list(reversed(db.data["store_sales"]))[:100], "books": [_public(b, None) | {"owner": b["owner"]} for b in db.data["store_books"].values()]})
