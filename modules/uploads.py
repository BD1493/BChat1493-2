"""Community/admin uploads (books, tracks, shorts, gallery, games) in a SEPARATE Backblaze B2 bucket with its own key
(B2_UPLOADS_*). Files are never public: they're streamed through the server (with Range support) after permission checks."""
import io, os, re, uuid
from flask import Response, request

_E = os.environ.get


def configured(): return all(_E(k) for k in ("B2_UPLOADS_KEY_ID", "B2_UPLOADS_APPLICATION_KEY", "B2_UPLOADS_BUCKET_NAME", "B2_UPLOADS_ENDPOINT_URL"))


def _client():
    import boto3
    ep = _E("B2_UPLOADS_ENDPOINT_URL", ""); ep = ep if ep.startswith("http") else "https://" + ep
    return boto3.client("s3", endpoint_url=ep, aws_access_key_id=_E("B2_UPLOADS_KEY_ID"), aws_secret_access_key=_E("B2_UPLOADS_APPLICATION_KEY"))


def sniff(data, kinds):
    """Check real file type from magic bytes (never trust the filename). Returns (ext, mime) or None."""
    h = data[:16]
    table = {"pdf": ("pdf", "application/pdf", lambda: h.startswith(b"%PDF-")),
             "epub": ("epub", "application/epub+zip", lambda: h.startswith(b"PK\x03\x04") and b"mimetypeapplication/epub+zip" in data[:200]),
             "png": ("png", "image/png", lambda: h.startswith(b"\x89PNG\r\n\x1a\n")), "jpg": ("jpg", "image/jpeg", lambda: h.startswith(b"\xff\xd8\xff")),
             "webp": ("webp", "image/webp", lambda: h[:4] == b"RIFF" and h[8:12] == b"WEBP"),
             "mp3": ("mp3", "audio/mpeg", lambda: h.startswith(b"ID3") or (h[0:1] == b"\xff" and h[1] & 0xE0 == 0xE0)),
             "ogg": ("ogg", "audio/ogg", lambda: h.startswith(b"OggS")), "wav": ("wav", "audio/wav", lambda: h[:4] == b"RIFF" and h[8:12] == b"WAVE"),
             "mp4": ("mp4", "video/mp4", lambda: h[4:8] == b"ftyp"), "webm": ("webm", "video/webm", lambda: h.startswith(b"\x1a\x45\xdf\xa3")),
             "html": ("html", "text/html", lambda: b"<" in data[:2000] and not data[:4] in (b"\x89PNG", b"%PDF"))}
    for k in kinds:
        e = table.get(k)
        if e and e[2](): return e[0], e[1]
    return None


def put(folder, data, ext, mime):
    if not configured(): raise RuntimeError("Upload storage isn't configured (set B2_UPLOADS_* in your secrets).")
    key = f"{folder}/{uuid.uuid4().hex}.{ext}"
    _client().put_object(Bucket=_E("B2_UPLOADS_BUCKET_NAME"), Key=key, Body=data, ContentType=mime); return key


def delete(key):
    if configured() and key:
        try: _client().delete_object(Bucket=_E("B2_UPLOADS_BUCKET_NAME"), Key=key)
        except Exception: pass


def serve(key, mime, filename=None, download=False, csp=None):
    """Stream an object with HTTP Range support (so audio/video can seek). Never public — callers check permissions first."""
    rng = request.headers.get("Range"); kw = {"Bucket": _E("B2_UPLOADS_BUCKET_NAME"), "Key": key}
    m = re.match(r"bytes=(\d*)-(\d*)$", rng or "")
    if m and (m.group(1) or m.group(2)): kw["Range"] = rng
    try: obj = _client().get_object(**kw)
    except Exception: return Response("File unavailable.", status=404)
    h = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"}
    if download: h["Content-Disposition"] = f'attachment; filename="{re.sub(r"[^A-Za-z0-9._-]", "_", filename or "download")}"'
    if csp: h["Content-Security-Policy"] = csp
    if "ContentRange" in obj: h["Content-Range"] = obj["ContentRange"]
    return Response(obj["Body"].iter_chunks(65536), status=206 if "ContentRange" in obj else 200, mimetype=mime, headers={**h, "Content-Length": str(obj["ContentLength"])})
