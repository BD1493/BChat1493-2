"""Secrets priority: real env vars > Render Secret File (/etc/secrets/.env) > git-ignored config.py > local .env."""
import os
RENDER_SECRET_FILE_PATH = "/etc/secrets/.env"


def load_all_config():
    from dotenv import load_dotenv
    try:
        import config as c
        for k in dir(c):
            if k.isupper(): os.environ.setdefault(k, str(getattr(c, k)))
    except ImportError:
        pass
    if os.path.exists(RENDER_SECRET_FILE_PATH): load_dotenv(RENDER_SECRET_FILE_PATH, override=False)
    load_dotenv(override=False)
