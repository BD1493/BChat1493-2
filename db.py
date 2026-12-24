"""db.py — Fernet-encrypted JSON store. Backends: file / Upstash / Postgres (STORAGE_BACKEND)."""
import os, json, threading, requests
from datetime import datetime, timezone
from cryptography.fernet import Fernet, InvalidToken

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "file").strip().lower()
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
KEY_PATH = os.path.join(DATA_DIR, "secret.key")
DB_PATH = os.path.join(DATA_DIR, "database.json.enc")
UPSTASH_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
UPSTASH_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
_pg = None


def _pg_conn():
    global _pg
    if not DATABASE_URL: raise RuntimeError("STORAGE_BACKEND=postgres but DATABASE_URL is not set.")
    import psycopg2
    if _pg is None or _pg.closed:
        _pg = psycopg2.connect(DATABASE_URL, sslmode="require")
        with _pg.cursor() as c:
            c.execute("CREATE TABLE IF NOT EXISTS bchat1493_kv (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        _pg.commit()
    return _pg


def _pg_get(k):
    with _pg_conn().cursor() as c:
        c.execute("SELECT value FROM bchat1493_kv WHERE key=%s", (k,)); r = c.fetchone()
    return r[0] if r else None


def _pg_set(k, v):
    conn = _pg_conn()
    with conn.cursor() as c:
        c.execute("INSERT INTO bchat1493_kv (key,value,updated_at) VALUES (%s,%s,now()) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=now()", (k, v))
    conn.commit()


def _up(*cmd):
    if not UPSTASH_URL or not UPSTASH_TOKEN: raise RuntimeError("STORAGE_BACKEND=upstash but UPSTASH vars not set.")
    r = requests.post(UPSTASH_URL, headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"}, json=list(cmd), timeout=10)
    r.raise_for_status(); return r.json().get("result")


DEFAULT_SCHEMA = {
    "meta": {"created_at": None, "total_visits": 0, "total_messages_sent": 0, "app_name": "B-Chat1493"},
    "users": {}, "sessions": {}, "public_rooms": {}, "private_rooms": {}, "saved_rooms": {}, "messages_dm": {},
    "reports": [], "moderators": {}, "banned_ips": {}, "banned_accounts": {}, "unban_requests": [],
    "ip_log": [], "security_log": [], "broadcasts": [], "moderator_invite_keys": {}, "admin_invite_keys": {},
    "role_invites": [], "ip_intel_cache": {}, "reviews": [], "moderator_chat": [], "updates": [],
    "app_stats": {}, "game_stats": {}, "license_requests": [], "partners": {}, "partner_applications": [],
    "push_subscriptions": {}, "family_invite_codes": {}, "friend_requests": [], "tasks": {}, "coin_ledger": [],
    "marketplace_items": {}, "forum_boards": {}, "forum_posts": [], "forum_replies": [], "inbox_mail": {}, "blocks": {},
    "songs": {}, "books": {}, "custom_games": {}, "site_knowledge": "",
    "assistant_qa": [], "assistant_unanswered": [], "coin_transfers": [], "economy_settings": {},
    "pass_purchases": [], "refund_log": [], "news": [], "banner_apps": [], "surveys": [], "survey_requests": [], "forms": [], "form_submissions": [], "gallery": [],
    "tv_reports": {}, "bcv_comments": {}, "bcv_votes": {}, "yt_movies": [], "shorts": [], "store_books": {}, "store_sales": [], "community_tracks": {}, "ad_settings": {}, "arcade_scores": {}, "arcade_daily": {}, "arcade_hilo": {}, "app_catalog": {}, "app_claims": {}, "uploads_review": [],
    "feature_flags": {"phone_fallback": True, "family_linking": True, "temp_accounts": True, "forums": True, "marketplace": True, "tasks": True,
        "direct_calls": True, "inbox_mail": True, "games_racing": True, "games_fighting": True, "games_poker": True, "coin_gifts": True, "streaming": True, "bookstore": True, "arcade": True, "apps_hub": True, "os_experience": True, "news_hub": True, "gallery": True, "collab": True, "engagement": True,
        "music": True, "reading": True, "ai_assistant": True},
}
_now = lambda: datetime.now(timezone.utc).isoformat()


class DB:
    def __init__(self):
        self._lock = threading.RLock(); self._fernet = self._key(); self.data = self._load()

    def _key(self):
        ek = os.environ.get("FERNET_KEY", "").strip()
        if ek: return Fernet(ek.encode())
        if STORAGE_BACKEND == "upstash":
            ex = _up("GET", "bchat1493:secret_key")
            if ex: return Fernet(ex.encode())
            k = Fernet.generate_key(); _up("SET", "bchat1493:secret_key", k.decode()); return Fernet(k)
        if STORAGE_BACKEND == "postgres":
            ex = _pg_get("secret_key")
            if ex: return Fernet(ex.encode())
            k = Fernet.generate_key(); _pg_set("secret_key", k.decode()); return Fernet(k)
        if os.path.exists(KEY_PATH): return Fernet(open(KEY_PATH, "rb").read().strip())
        k = Fernet.generate_key(); open(KEY_PATH, "wb").write(k)
        try: os.chmod(KEY_PATH, 0o600)
        except OSError: pass
        return Fernet(k)

    def _read(self):
        if STORAGE_BACKEND == "upstash": b = _up("GET", "bchat1493:database_blob"); return b.encode() if b else None
        if STORAGE_BACKEND == "postgres": b = _pg_get("database_blob"); return b.encode() if b else None
        return (open(DB_PATH, "rb").read() or None) if os.path.exists(DB_PATH) else None

    def _write(self, blob):
        if STORAGE_BACKEND == "upstash": _up("SET", "bchat1493:database_blob", blob.decode()); return
        if STORAGE_BACKEND == "postgres": _pg_set("database_blob", blob.decode()); return
        open(DB_PATH + ".tmp", "wb").write(blob); os.replace(DB_PATH + ".tmp", DB_PATH)

    def _load(self):
        blob = self._read()
        if not blob:
            f = json.loads(json.dumps(DEFAULT_SCHEMA)); f["meta"]["created_at"] = _now(); return f
        try: loaded = json.loads(self._fernet.decrypt(blob).decode())
        except InvalidToken as e: raise RuntimeError("Cannot decrypt stored database — wrong FERNET_KEY or corrupted data.") from e
        for k, v in DEFAULT_SCHEMA.items(): loaded.setdefault(k, json.loads(json.dumps(v)))
        for k, v in DEFAULT_SCHEMA["feature_flags"].items(): loaded["feature_flags"].setdefault(k, v)
        if not loaded["meta"].get("games_flags_v2"):
            for k in ("games_racing", "games_fighting", "games_poker"): loaded["feature_flags"][k] = True
            loaded["meta"]["games_flags_v2"] = True
        return loaded

    def save(self):
        with self._lock: self._write(self._fernet.encrypt(json.dumps(self.data, ensure_ascii=False).encode()))

    def _log(self, key, t, ip, details):
        with self._lock:
            self.data[key].append({"type": t, "ip": ip, "details": details or {}, "timestamp": _now()})
            if len(self.data[key]) > 5000: self.data[key] = self.data[key][-5000:]

    def log_ip_event(self, t, ip, details=None): self._log("ip_log", t, ip, details)
    def log_security_event(self, t, ip, details=None): self._log("security_log", t, ip, details)

    def _banned(self, table, key):
        r = self.data[table].get(key)
        if not r: return False
        return r.get("expires_at") is None or datetime.fromisoformat(r["expires_at"]) > datetime.now(timezone.utc)

    def is_ip_banned(self, ip): return self._banned("banned_ips", ip)
    def is_account_banned(self, u): return self._banned("banned_accounts", u)

    def can_dm(self, a, b):
        """Same age tier, OR a parent-initiated family link between the two."""
        ua, ub = self.data["users"].get(a), self.data["users"].get(b)
        if not ua or not ub: return False
        if b in (ua.get("family_links") or []) or a in (ub.get("family_links") or []): return True
        return ua.get("age_tier") in ("adult", "minor") and ua.get("age_tier") == ub.get("age_tier")

    def are_friends(self, a, b):
        ua = self.data["users"].get(a); return bool(ua) and b in (ua.get("friends") or [])

    def is_family_linked(self, a, b):
        ua = self.data["users"].get(a); return bool(ua) and b in (ua.get("family_links") or [])

    def feature_enabled(self, f): return bool(self.data["feature_flags"].get(f, False))

    def add_coins(self, username, amount, reason):
        with self._lock:
            u = self.data["users"].get(username)
            if not u: return None
            u["bc_coins"] = u.get("bc_coins", 0) + amount
            e = {"id": len(self.data["coin_ledger"]) + 1, "username": username, "amount": amount, "reason": reason,
                 "balance_after": u["bc_coins"], "created_at": _now()}
            self.data["coin_ledger"].append(e); return e


db = DB()
