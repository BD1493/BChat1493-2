"""Encrypted photo storage on Backblaze B2 (S3 API). Resized <~150KB, Fernet-encrypted before upload."""
import io, os, uuid
from PIL import Image
_E = os.environ.get
TARGET = 150 * 1024


def b2_configured(): return all([_E("B2_KEY_ID"), _E("B2_APPLICATION_KEY"), _E("B2_BUCKET_NAME"), _E("B2_ENDPOINT_URL")])


def _client():
    import boto3
    ep = _E("B2_ENDPOINT_URL", ""); ep = ep if ep.startswith("http") else "https://" + ep
    return boto3.client("s3", endpoint_url=ep, aws_access_key_id=_E("B2_KEY_ID"), aws_secret_access_key=_E("B2_APPLICATION_KEY"))


def _compress(data):
    img = Image.open(io.BytesIO(data))
    if img.mode not in ("RGB", "L"): img = img.convert("RGB")
    for q in (85, 70, 55, 40, 25):
        b = io.BytesIO(); img.save(b, "JPEG", quality=q, optimize=True)
        if b.tell() <= TARGET: return b.getvalue()
    w, h = img.size
    for s in (0.75, 0.5, 0.35, 0.25):
        b = io.BytesIO(); img.resize((max(1, int(w*s)), max(1, int(h*s)))).save(b, "JPEG", quality=60, optimize=True)
        if b.tell() <= TARGET: return b.getvalue()
    return b.getvalue()


def store_encrypted_photo(name, raw, fernet, prefix="face-photos"):
    if not b2_configured(): return None
    key = f"{prefix}/{name}-{uuid.uuid4().hex[:8]}.jpg.enc"
    _client().put_object(Bucket=_E("B2_BUCKET_NAME"), Key=key, Body=fernet.encrypt(_compress(raw))); return key


def fetch_and_decrypt_photo(key, fernet):
    if not b2_configured(): raise RuntimeError("B2 storage is not configured.")
    return fernet.decrypt(_client().get_object(Bucket=_E("B2_BUCKET_NAME"), Key=key)["Body"].read())
