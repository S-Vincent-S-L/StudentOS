import os
from urllib.parse import urlsplit
from cryptography.fernet import Fernet

def app_origin():
    configured=os.getenv("APP_ORIGIN")
    if not configured:
        host=os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
        configured=f"https://{host}" if host else "http://127.0.0.1:8000"
    return configured.rstrip("/")

def validate():
    origin=urlsplit(app_origin())
    if not origin.hostname or origin.path not in ("","/") or origin.username or origin.query or origin.fragment:
        raise RuntimeError("APP_ORIGIN must be a single origin.")
    if origin.scheme!="https" and (origin.scheme!="http" or origin.hostname not in ("localhost","127.0.0.1")):
        raise RuntimeError("Configure an HTTPS origin or a loopback address.")
    if os.getenv("TOKEN_KEY"):
        Fernet(os.environ["TOKEN_KEY"])
    if os.getenv("APP_ENV")=="production":
        if origin.scheme!="https" or not os.getenv("DATABASE_URL") or not os.getenv("SMTP_HOST") or os.getenv("MAIL_MODE")=="file":
            raise RuntimeError("Production requires HTTPS, PostgreSQL and SMTP delivery.")
