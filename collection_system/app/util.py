"""Small shared helpers: Japan time, session tokens, passwords."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime

from .config import JST


def now():
    return datetime.now(JST)


def now_iso():
    return now().isoformat(timespec="seconds")


def parse_dt(s):
    if not s:
        return None
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=JST)
    return dt


def new_token(n=32):
    """Session token kept in the login cookie (not shown to anyone)."""
    return secrets.token_urlsafe(n)


# Passwords: 6 characters, upper + lower case letters and digits. Characters that are easy to confuse
# when read from paper (0/O/o, 1/l/I) are left out.
PW_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
PW_ITER = 200_000


def new_password(n=6):
    while True:
        pw = "".join(secrets.choice(PW_ALPHABET) for _ in range(n))
        if re.search(r"[A-Z]", pw) and re.search(r"[a-z]", pw) and re.search(r"[0-9]", pw):
            return pw


def hash_password(pw):
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, PW_ITER)
    return f"pbkdf2_sha256${PW_ITER}${salt.hex()}${dk.hex()}"


def check_password(pw, stored):
    try:
        algo, it, salt, dk = (stored or "").split("$")
        got = hashlib.pbkdf2_hmac("sha256", (pw or "").encode(), bytes.fromhex(salt), int(it))
        return algo == "pbkdf2_sha256" and hmac.compare_digest(got.hex(), dk)
    except ValueError:
        return False


# All accounts are created in advance (scripts/admin.py create-accounts); there is no sign-up or issuing on the site.
# (role, ID prefix, first number, last number): C01 … C100, K01 … K30, test accounts TC01 …, TK01 …, V01 …, R01 …
ACCOUNT_PLAN = (("client", "C", 1, 100), ("counselor", "K", 1, 30), ("client", "TC", 1, 5), ("counselor", "TK", 1, 5),
                ("vendor", "V", 1, 5), ("researcher", "R", 1, 2))
ROLE_ORDER = {"client": 0, "counselor": 1, "vendor": 2, "researcher": 3}


def planned_accounts():
    return [(f"{prefix}{n:02d}", role) for role, prefix, a, b in ACCOUNT_PLAN for n in range(a, b + 1)]


def is_test(uid):
    """Test accounts (TC01 …, TK01 …): used to try the system; kept apart from the real participants in matching."""
    return bool(re.fullmatch(r"T[CK]\d+", uid or ""))


def id_key(uid):
    """Natural order: C2 < C10 < C100."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", uid or "")]


def user_sort_key(u):
    return ROLE_ORDER.get(u.get("role"), 9), is_test(u["id"]), id_key(u["id"])


RATING_KEYS = ("a1", "a2", "a3", "b1", "b2", "b3")


def point_complete(p):
    """A time point is complete when all six items are rated (+ at least one reason for self-selected points)."""
    return all(p.get(k) is not None for k in RATING_KEYS) and (p.get("kind") != "self" or bool(p.get("reasons")))
