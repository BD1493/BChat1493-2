"""Verification. Veriphone.io = optional pre-filter for fake phone numbers. Brevo sends the real email + SMS codes
(Brevo SMS needs SMS credits + an approved sender). Plain SMTP is kept as an email fallback."""
import os, re, random, requests
from datetime import datetime, timezone

_pc, _ec = {}, {}
_now = lambda: datetime.now(timezone.utc).timestamp()
BREVO = "https://api.brevo.com/v3"
DISPOSABLE = {"mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com", "temp-mail.org", "yopmail.com", "trashmail.com", "sharklasers.com", "throwawaymail.com", "getnada.com", "dispostable.com", "maildrop.cc"}


def _h(): return {"api-key": os.environ.get("BREVO_API_KEY", ""), "accept": "application/json", "content-type": "application/json"}


def email_configured(): return bool(os.environ.get("BREVO_API_KEY") and os.environ.get("BREVO_SENDER_EMAIL")) or bool(os.environ.get("SMTP_HOST"))
def sms_configured(): return bool(os.environ.get("BREVO_API_KEY") and os.environ.get("BREVO_SMS_SENDER"))


def phone_prefilter_ok(phone):
    k = os.environ.get("VERIPHONE_API_KEY", "")
    if not k: return True, "not configured"
    try:
        d = requests.get("https://api.veriphone.io/v2/verify", params={"phone": phone, "key": k}, timeout=5).json()
        return (True, "ok") if d.get("phone_valid") else (False, "That doesn't look like a valid phone number.")
    except (requests.RequestException, ValueError): return True, "unavailable"


def email_prefilter_ok(email):
    if email.rsplit("@", 1)[-1].lower() in DISPOSABLE: return False, "Disposable email addresses aren't allowed — use a real one."
    return True, "ok"


def send_phone_otp(phone):
    if not sms_configured(): return False
    code = f"{random.randint(0, 999999):06d}"
    try:
        r = requests.post(BREVO + "/transactionalSMS/sms", headers=_h(), timeout=10, json={
            "sender": os.environ["BREVO_SMS_SENDER"][:11], "recipient": re.sub(r"\D", "", phone),
            "content": f"Your B-Chat1493 verification code is {code}", "type": "transactional"})
        if r.status_code not in (200, 201): return False
    except requests.RequestException: return False
    _pc[phone] = {"code": code, "exp": _now() + 600}; return True


def verify_phone_otp(phone, code):
    p = _pc.get(phone)
    if not p or p["exp"] < _now() or code != p["code"]: return False
    del _pc[phone]; return True


def send_email_otp(email):
    code = f"{random.randint(0, 999999):06d}"; ok = False
    if os.environ.get("BREVO_API_KEY") and os.environ.get("BREVO_SENDER_EMAIL"):
        try:
            r = requests.post(BREVO + "/smtp/email", headers=_h(), timeout=10, json={
                "sender": {"name": "B-Chat1493", "email": os.environ["BREVO_SENDER_EMAIL"]}, "to": [{"email": email}],
                "subject": "Your B-Chat1493 verification code", "textContent": f"Your B-Chat1493 verification code is: {code}\n\nIt expires in 10 minutes."})
            ok = r.status_code in (200, 201)
        except requests.RequestException: ok = False
    elif os.environ.get("SMTP_HOST"):
        try:
            import smtplib
            from email.mime.text import MIMEText
            m = MIMEText(f"Your B-Chat1493 verification code is: {code}")
            m["Subject"] = "B-Chat1493 verification code"; m["From"] = os.environ.get("SMTP_FROM_ADDRESS", "no-reply@bchat1493.local"); m["To"] = email
            with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", 587))) as s:
                s.starttls(); s.login(os.environ.get("SMTP_USERNAME", ""), os.environ.get("SMTP_PASSWORD", "")); s.send_message(m)
            ok = True
        except Exception: ok = False
    if ok: _ec[email] = {"code": code, "exp": _now() + 600}
    return ok


def verify_email_otp(email, code):
    p = _ec.get(email)
    if not p or p["exp"] < _now() or code != p["code"]: return False
    del _ec[email]; return True
