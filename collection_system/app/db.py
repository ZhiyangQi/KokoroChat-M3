"""SQLite storage. One file: data/eval.db"""
import json
import secrets
import sqlite3
import threading
from datetime import datetime

from .config import DATA_DIR, DB_PATH, JST, MEDIA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, role TEXT NOT NULL, name TEXT, email TEXT,
  token TEXT UNIQUE NOT NULL, active INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS cases(
  id TEXT PRIMARY KEY, client_id TEXT, counselor_id TEXT, scenario_no TEXT, note TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, case_id TEXT NOT NULL, session_no INTEGER NOT NULL,
  scheduled_at TEXT, status TEXT DEFAULT 'scheduled',
  proc_status TEXT DEFAULT 'none', proc_message TEXT, speaker_hint TEXT,
  duration REAL, ready_at TEXT, due_at TEXT,
  select_done_at TEXT, tp_done_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS media(
  session_id TEXT, kind TEXT, path TEXT, orig_name TEXT, uploaded_at TEXT, uploaded_by TEXT,
  PRIMARY KEY(session_id, kind));
CREATE TABLE IF NOT EXISTS utterances(
  session_id TEXT, idx INTEGER, speaker TEXT, start_t REAL, end_t REAL, text TEXT, is_bc INTEGER DEFAULT 0,
  PRIMARY KEY(session_id, idx));
CREATE TABLE IF NOT EXISTS points(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, kind TEXT, utt_idx INTEGER, t REAL, created_at TEXT,
  UNIQUE(session_id, kind, utt_idx));
CREATE TABLE IF NOT EXISTS ratings(
  point_id INTEGER PRIMARY KEY, a1 INTEGER, a2 INTEGER, a3 INTEGER, b1 INTEGER, b2 INTEGER, b3 INTEGER,
  reasons TEXT, reason_other TEXT, comment TEXT, first_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS forms(
  session_id TEXT, role TEXT, data TEXT, updated_at TEXT, submitted_at TEXT,
  PRIMARY KEY(session_id, role));
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, actor TEXT, role TEXT, action TEXT, target TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS outbox(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, to_user TEXT, subject TEXT, body TEXT, created_by TEXT, sent_at TEXT);
"""

_lock = threading.RLock()
_conn = None

TOKEN_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L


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


def new_token(n=10):
    return "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(n))


def conn():
    global _conn
    with _lock:
        if _conn is None:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            MEDIA_DIR.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA foreign_keys=ON")
            _conn.executescript(SCHEMA)
        return _conn


def q(sql, *args):
    with _lock:
        return conn().execute(sql, args).fetchall()


def one(sql, *args):
    with _lock:
        return conn().execute(sql, args).fetchone()


def ex(sql, *args):
    with _lock:
        cur = conn().execute(sql, args)
        return cur.lastrowid


def tx(statements):
    """Run [(sql, args), ...] in one transaction."""
    with _lock:
        c = conn()
        c.execute("BEGIN")
        try:
            for sql, args in statements:
                c.execute(sql, args)
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise


def audit(actor, role, action, target="", detail=None):
    ex("INSERT INTO audit(ts, actor, role, action, target, detail) VALUES(?,?,?,?,?,?)",
       now_iso(), actor, role, action, target,
       json.dumps(detail, ensure_ascii=False) if detail is not None else None)


def notify(to_user, subject, body, created_by="system"):
    """Queue a message. Delivery (email etc.) is not wired up yet; researchers see the queue."""
    ex("INSERT INTO outbox(ts, to_user, subject, body, created_by) VALUES(?,?,?,?,?)",
       now_iso(), to_user, subject, body, created_by)


# ---------------------------------------------------------------- domain helpers
def create_user(uid, role, name="", email=""):
    tok = new_token()
    while one("SELECT 1 FROM users WHERE token=?", tok):
        tok = new_token()
    ex("INSERT INTO users(id, role, name, email, token, created_at) VALUES(?,?,?,?,?,?)",
       uid, role, name, email, tok, now_iso())
    return tok


def create_case(case_id, client_id, counselor_id, scenario_no="", schedule=None):
    """Create a case with sessions S1–S3. schedule: list of 3 ISO datetimes or None."""
    schedule = schedule or [None, None, None]
    stmts = [("INSERT INTO cases(id, client_id, counselor_id, scenario_no, created_at) VALUES(?,?,?,?,?)",
              (case_id, client_id, counselor_id, scenario_no, now_iso()))]
    for n in (1, 2, 3):
        stmts.append(("INSERT INTO sessions(id, case_id, session_no, scheduled_at, updated_at) VALUES(?,?,?,?,?)",
                      (f"{case_id}-S{n}", case_id, n, schedule[n - 1], now_iso())))
    tx(stmts)


def session_row(sid):
    return one("""SELECT s.*, c.client_id, c.counselor_id, c.scenario_no
                  FROM sessions s JOIN cases c ON c.id = s.case_id WHERE s.id=?""", sid)


def rated_count(sid):
    r = one("""SELECT COUNT(*) AS n FROM points p JOIN ratings r ON r.point_id = p.id
               WHERE p.session_id=? AND r.a1 IS NOT NULL AND r.a2 IS NOT NULL AND r.a3 IS NOT NULL
                 AND r.b1 IS NOT NULL AND r.b2 IS NOT NULL AND r.b3 IS NOT NULL
                 AND (p.kind <> 'self' OR (r.reasons IS NOT NULL AND r.reasons <> '[]'))""", sid)
    return r["n"]


def point_counts(sid):
    r = one("""SELECT SUM(kind='fixed') AS fixed, SUM(kind='self') AS self FROM points WHERE session_id=?""", sid)
    return int(r["fixed"] or 0), int(r["self"] or 0)


def form_state(sid, role):
    r = one("SELECT updated_at, submitted_at FROM forms WHERE session_id=? AND role=?", sid, role)
    if not r:
        return "todo"
    return "done" if r["submitted_at"] else "draft"
