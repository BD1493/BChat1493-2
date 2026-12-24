import hashlib
import hmac
import os
import random
import time

from flask import Blueprint, jsonify, current_app

captcha_bp = Blueprint("captcha", __name__)
CAPTCHA_TTL_SECONDS = 300


def _secret():
    return current_app.config["SECRET_KEY"].encode()


def _sign(question_id, answer, expires_at):
    msg = f"{question_id}:{answer}:{expires_at}".encode()
    return hmac.new(_secret(), msg, hashlib.sha256).hexdigest()


def generate_challenge():
    a, b = random.randint(1, 12), random.randint(1, 12)
    op = random.choice(["+", "-"])
    answer = a + b if op == "+" else a - b
    question_id = os.urandom(8).hex()
    expires_at = int(time.time()) + CAPTCHA_TTL_SECONDS
    token = f"{question_id}.{expires_at}.{_sign(question_id, answer, expires_at)}"
    return {"question": f"{a} {op} {b} = ?", "token": token}


def verify_challenge(token, submitted_answer):
    if not token or submitted_answer is None:
        return False
    try:
        question_id, expires_at_str, signature = token.split(".")
        expires_at = int(expires_at_str)
        submitted_answer = int(submitted_answer)
    except (ValueError, AttributeError):
        return False
    if time.time() > expires_at:
        return False
    expected_signature = _sign(question_id, submitted_answer, expires_at)
    return hmac.compare_digest(expected_signature, signature)


@captcha_bp.route("/api/captcha/challenge")
def new_challenge():
    return jsonify(generate_challenge())
