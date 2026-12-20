"""Encrypted copies of passwords, so that researchers can look a password up on the account page.

Logging in only ever uses the hash (pw_hash). The copy (pw_enc) is encrypted with a key that is not stored in the
database:
  EVAL_DATA_KEY          the key itself (Fernet, urlsafe base64), or
  EVAL_DATA_KEY_SECRET   the name of a Secret Manager secret holding it (Cloud Run), or
  <data>/data_key        created on first use when running locally with SQLite.
Without a key, no copy is stored and the page says so.
"""
import base64
import logging
import os
import time

from cryptography.fernet import Fernet, InvalidToken

from .config import BACKEND, DATA_DIR
from .util import hash_password

log = logging.getLogger(__name__)
_cache = {"f": None, "tried": 0.0}


def secret_value(name):
    """Latest version of a Secret Manager secret (the service account needs secretAccessor on it)."""
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    creds, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    project = os.environ.get("GOOGLE_CLOUD_PROJECT") or project
    r = AuthorizedSession(creds).get(
        f"https://secretmanager.googleapis.com/v1/projects/{project}/secrets/{name}/versions/latest:access", timeout=20)
    r.raise_for_status()
    return base64.b64decode(r.json()["payload"]["data"]).decode().strip()


def _load_key():
    if os.environ.get("EVAL_DATA_KEY"):
        return os.environ["EVAL_DATA_KEY"].strip()
    if os.environ.get("EVAL_DATA_KEY_SECRET"):
        return secret_value(os.environ["EVAL_DATA_KEY_SECRET"])
    if BACKEND == "sqlite":
        path = DATA_DIR / "data_key"
        if not path.exists():
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(Fernet.generate_key().decode())
        return path.read_text().strip()
    return None


def _fernet():
    if _cache["f"] is None and time.time() - _cache["tried"] > 60:  # retry a failed lookup at most once a minute
        _cache["tried"] = time.time()
        try:
            key = _load_key()
            _cache["f"] = Fernet(key.encode()) if key else None
        except Exception:
            log.exception("data key is not available")
    return _cache["f"]


def enabled():
    return _fernet() is not None


def encrypt(text):
    f = _fernet()
    return f.encrypt(text.encode()).decode() if f else None


def decrypt(token):
    f = _fernet()
    if not (f and token):
        return None
    try:
        return f.decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def password_fields(pw):
    """Fields to store for a new password: the hash used to log in, and the encrypted copy (when a key is set)."""
    return {"pw_hash": hash_password(pw), "pw_enc": encrypt(pw)}
