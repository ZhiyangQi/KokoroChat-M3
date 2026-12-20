"""SQLite implementation of the repository (local use). Records are stored as JSON documents
so that the data model is the same as on Firestore."""
import json
import sqlite3
import threading

from .config import DATA_DIR, DB_PATH, MEDIA_DIR
from .repo import session_counts
from .util import new_password, new_token, now_iso, user_sort_key
from .vault import password_fields

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, token TEXT UNIQUE NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, case_id TEXT NOT NULL, session_no INTEGER NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transcripts(session_id TEXT PRIMARY KEY, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS points(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, doc TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS points_sid ON points(session_id);
CREATE TABLE IF NOT EXISTS forms(session_id TEXT NOT NULL, role TEXT NOT NULL, doc TEXT NOT NULL, PRIMARY KEY(session_id, role));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, target TEXT, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS locks(name TEXT PRIMARY KEY, holder TEXT NOT NULL, until REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS consents(uid TEXT PRIMARY KEY, doc TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS messages_case ON messages(case_id);
"""


def _j(x):
    return json.dumps(x, ensure_ascii=False)


class SqliteRepo:
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        self._move_old_schema()
        self.lock = threading.RLock()
        self.c = sqlite3.connect(str(DB_PATH), check_same_thread=False, isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript(SCHEMA)

    @staticmethod
    def _move_old_schema():
        """Databases from the first prototype used a different layout: keep them aside and start fresh."""
        if not DB_PATH.exists():
            return
        c = sqlite3.connect(str(DB_PATH))
        cols = [r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()]
        c.close()
        if cols and "doc" not in cols:
            import time
            DB_PATH.rename(DB_PATH.with_name(f"eval.db.old-{int(time.time())}"))

    # ------------------------------------------------------------ low level
    def _q(self, sql, *a):
        with self.lock:
            return self.c.execute(sql, a).fetchall()

    def _one(self, sql, *a):
        with self.lock:
            return self.c.execute(sql, a).fetchone()

    def _ex(self, sql, *a):
        with self.lock:
            return self.c.execute(sql, a).lastrowid

    def _tx(self, fn):
        with self.lock:
            self.c.execute("BEGIN IMMEDIATE")
            try:
                out = fn()
                self.c.execute("COMMIT")
                return out
            except Exception:
                self.c.execute("ROLLBACK")
                raise

    @staticmethod
    def _doc(row, **extra):
        if row is None:
            return None
        d = json.loads(row["doc"])
        d.update(extra)
        return d

    # ------------------------------------------------------------ users
    def user_by_token(self, tok):
        u = self._doc(self._one("SELECT doc FROM users WHERE token=?", tok))
        return u if u and u.get("active") else None

    def get_user(self, uid):
        return self._doc(self._one("SELECT doc FROM users WHERE id=?", uid))

    def list_users(self):
        users = [self._doc(r) for r in self._q("SELECT doc FROM users")]
        return sorted(users, key=user_sort_key)

    def create_user(self, uid, role, name="", email="", password=None):
        """Returns the plain password (only the hash is stored)."""
        pw = password or new_password()
        doc = {"id": uid, "role": role, "name": name, "email": email, "token": new_token(), **password_fields(pw),
               "active": True, "failed": 0, "locked_until": None, "created_at": now_iso()}
        self._ex("INSERT INTO users(id, token, doc) VALUES(?,?,?)", uid, doc["token"], _j(doc))
        return pw

    def update_user(self, uid, **fields):
        def run():
            u = self.get_user(uid)
            u.update(fields)
            self._ex("UPDATE users SET token=?, doc=? WHERE id=?", u["token"], _j(u), uid)
        self._tx(run)

    # ------------------------------------------------------------ cases & sessions
    def get_case(self, cid):
        return self._doc(self._one("SELECT doc FROM cases WHERE id=?", cid))

    def list_cases(self):
        return sorted((self._doc(r) for r in self._q("SELECT doc FROM cases")), key=lambda c: c["id"])

    def create_case(self, cid, client_id, counselor_id, scenario_no="", schedule=None):
        schedule = schedule or [None, None, None]

        def run():
            self._ex("INSERT INTO cases(id, doc) VALUES(?,?)", cid, _j(
                {"id": cid, "client_id": client_id, "counselor_id": counselor_id, "scenario_no": scenario_no,
                 "note": "", "created_at": now_iso()}))
            for n in (1, 2, 3):
                sid = f"{cid}-S{n}"
                self._ex("INSERT INTO sessions(id, case_id, session_no, doc) VALUES(?,?,?,?)", sid, cid, n, _j(
                    {"id": sid, "case_id": cid, "session_no": n, "scheduled_at": schedule[n - 1], "status": "scheduled",
                     "proc_status": "none", "media": {}, "updated_at": now_iso()}))
        self._tx(run)

    def update_case(self, cid, **fields):
        def run():
            c = self.get_case(cid)
            c.update(fields)
            self._ex("UPDATE cases SET doc=? WHERE id=?", _j(c), cid)
        self._tx(run)

    def _join(self, s, cases=None):
        c = (cases or {}).get(s["case_id"]) or self.get_case(s["case_id"]) or {}
        s.update(client_id=c.get("client_id"), counselor_id=c.get("counselor_id"), scenario_no=c.get("scenario_no"))
        s.setdefault("media", {})
        return s

    def get_session(self, sid):
        s = self._doc(self._one("SELECT doc FROM sessions WHERE id=?", sid))
        return self._join(s) if s else None

    def list_sessions(self, client_id=None, counselor_id=None):
        cases = {c["id"]: c for c in self.list_cases()}
        out = []
        for r in self._q("SELECT doc FROM sessions ORDER BY case_id, session_no"):
            s = self._join(self._doc(r), cases)
            if client_id and s["client_id"] != client_id:
                continue
            if counselor_id and s["counselor_id"] != counselor_id:
                continue
            out.append(s)
        return out

    def update_session(self, sid, **fields):
        def run():
            s = self._doc(self._one("SELECT doc FROM sessions WHERE id=?", sid))
            s.update(fields, updated_at=now_iso())
            self._ex("UPDATE sessions SET doc=? WHERE id=?", _j(s), sid)
        self._tx(run)

    def set_media(self, sid, kind, info):
        def run():
            s = self._doc(self._one("SELECT doc FROM sessions WHERE id=?", sid))
            s.setdefault("media", {})[kind] = info
            self._ex("UPDATE sessions SET doc=? WHERE id=?", _j(s), sid)
        self._tx(run)

    # ------------------------------------------------------------ transcript & points
    def get_utterances(self, sid):
        r = self._one("SELECT doc FROM transcripts WHERE session_id=?", sid)
        return json.loads(r["doc"])["utts"] if r else []

    def replace_processing(self, sid, utts, fixed, fields):
        """Atomically: store transcript, drop old points/ratings, add fixed points, update session."""
        def run():
            self._ex("INSERT OR REPLACE INTO transcripts(session_id, doc) VALUES(?,?)", sid, _j({"utts": utts}))
            self._ex("DELETE FROM points WHERE session_id=?", sid)
            for f in fixed:
                self._ex("INSERT INTO points(session_id, doc) VALUES(?,?)", sid, _j(
                    {"session_id": sid, "kind": "fixed", "utt_idx": f["utt_idx"], "t": f["t"], "created_at": now_iso()}))
            s = self._doc(self._one("SELECT doc FROM sessions WHERE id=?", sid))
            s.update(fields, updated_at=now_iso())
            self._ex("UPDATE sessions SET doc=? WHERE id=?", _j(s), sid)
        self._tx(run)

    def _points(self, rows):
        return sorted((self._doc(r, id=str(r["id"])) for r in rows), key=lambda p: (p["session_id"], p["t"]))

    def list_points(self, sid):
        return self._points(self._q("SELECT id, doc FROM points WHERE session_id=?", sid))

    def list_all_points(self):
        return self._points(self._q("SELECT id, doc FROM points"))

    def get_point(self, pid):
        if not str(pid).isdigit():
            return None
        r = self._one("SELECT id, doc FROM points WHERE id=?", int(pid))
        return self._doc(r, id=str(r["id"])) if r else None

    def add_self_point(self, sid, utt_idx, t, check):
        """check(existing_points) -> error message or None; runs inside the transaction."""
        def run():
            err = check(self.list_points(sid))
            if err:
                raise ValueError(err)
            doc = {"session_id": sid, "kind": "self", "utt_idx": utt_idx, "t": t, "created_at": now_iso(), "reasons": []}
            pid = self._ex("INSERT INTO points(session_id, doc) VALUES(?,?)", sid, _j(doc))
            return dict(doc, id=str(pid))
        return self._tx(run)

    def delete_point(self, pid):
        self._ex("DELETE FROM points WHERE id=?", int(pid))

    def update_point(self, pid, patch):
        def run():
            p = self.get_point(pid)
            ts = now_iso()
            p.update(patch, updated_at=ts)
            p.setdefault("first_at", ts)
            p.pop("id", None)
            self._ex("UPDATE points SET doc=? WHERE id=?", _j(p), int(pid))
            return dict(p, id=str(pid))
        return self._tx(run)

    # ------------------------------------------------------------ forms
    def get_form(self, sid, role):
        return self._doc(self._one("SELECT doc FROM forms WHERE session_id=? AND role=?", sid, role))

    def save_form(self, sid, role, data, submitted_at=None):
        doc = {"session_id": sid, "role": role, "data": data, "updated_at": now_iso(), "submitted_at": submitted_at}
        self._ex("INSERT OR REPLACE INTO forms(session_id, role, doc) VALUES(?,?,?)", sid, role, _j(doc))

    def reopen_form(self, sid, role):
        f = self.get_form(sid, role)
        if f:
            self.save_form(sid, role, f["data"], None)

    def list_forms(self, role=None):
        rows = self._q("SELECT doc FROM forms" + (" WHERE role=?" if role else ""), *([role] if role else []))
        return sorted((self._doc(r) for r in rows), key=lambda f: (f["session_id"], f["role"]))

    # ------------------------------------------------------------ aggregates for dashboards
    def session_stats(self):
        pts, stats = {}, {}
        for p in self.list_all_points():
            pts.setdefault(p["session_id"], []).append(p)
        for sid, ps in pts.items():
            stats[sid] = session_counts(ps)
        for f in self.list_forms():
            stats.setdefault(f["session_id"], {})["form_" + f["role"]] = "done" if f.get("submitted_at") else "draft"
        return stats

    # ------------------------------------------------------------ logs
    def audit(self, actor, role, action, target="", detail=None):
        doc = {"ts": now_iso(), "actor": actor, "role": role, "action": action, "target": target,
               "detail": _j(detail) if detail is not None else ""}
        self._ex("INSERT INTO audit(target, doc) VALUES(?,?)", target, _j(doc))

    def list_audit(self, targets=None, limit=500):
        if targets:
            marks = ",".join("?" * len(targets))
            rows = self._q(f"SELECT id, doc FROM audit WHERE target IN ({marks}) ORDER BY id DESC LIMIT ?", *targets, limit)
        else:
            rows = self._q("SELECT id, doc FROM audit ORDER BY id DESC LIMIT ?", limit)
        return [self._doc(r, id=str(r["id"])) for r in rows]

    def notify(self, to_user, subject, body, created_by="system"):
        self._ex("INSERT INTO outbox(doc) VALUES(?)", _j({"ts": now_iso(), "to_user": to_user, "subject": subject,
                                                          "body": body, "created_by": created_by, "sent_at": None}))

    def list_outbox(self, limit=300):
        return [self._doc(r, id=str(r["id"])) for r in self._q("SELECT id, doc FROM outbox ORDER BY id DESC LIMIT ?", limit)]

    # ------------------------------------------------------------ short named locks (e.g. one recording change at a time)
    def acquire_lock(self, name, ttl_sec=20):
        import time
        holder = new_token(8)

        def run():
            row = self.c.execute("SELECT until FROM locks WHERE name=?", (name,)).fetchone()
            if row and row["until"] > time.time():
                return None
            self.c.execute("INSERT OR REPLACE INTO locks(name, holder, until) VALUES(?,?,?)", (name, holder, time.time() + ttl_sec))
            return holder
        return self._tx(run)

    def clear_lock(self, name):
        self._ex("DELETE FROM locks WHERE name=?", name)

    def release_lock(self, name, holder):
        self._ex("DELETE FROM locks WHERE name=? AND holder=?", name, holder)

    # ------------------------------------------------------------ settings (small shared JSON values)
    # consent forms signed on the site (kept apart from the research data)
    def get_consent(self, uid):
        row = self._one("SELECT doc FROM consents WHERE uid=?", uid)
        return json.loads(row["doc"]) if row else None

    def save_consent(self, uid, doc):
        self._ex("INSERT OR REPLACE INTO consents(uid, doc) VALUES(?,?)", uid, _j(doc))

    def list_consents(self):
        return sorted((json.loads(r["doc"]) for r in self._q("SELECT doc FROM consents")), key=lambda c: c.get("signed_at", ""))

    def delete_consent(self, uid):
        self._ex("DELETE FROM consents WHERE uid=?", uid)

    def get_setting(self, key, default=None):
        row = self._one("SELECT doc FROM settings WHERE key=?", key)
        return json.loads(row["doc"]) if row else default

    def list_settings(self, prefix):
        """{key: value} of every setting whose key starts with prefix."""
        return {r["key"]: json.loads(r["doc"]) for r in self._q("SELECT key, doc FROM settings WHERE substr(key, 1, ?) = ?", len(prefix), prefix)}

    def set_setting(self, key, value):
        self._ex("INSERT OR REPLACE INTO settings(key, doc) VALUES(?,?)", key, _j(value))

    def update_setting(self, key, fn, default=None):
        """Read-modify-write in one transaction: fn(current) returns the new value (or raises to abort)."""
        import copy

        def run():
            row = self.c.execute("SELECT doc FROM settings WHERE key=?", (key,)).fetchone()
            new = fn(json.loads(row["doc"]) if row else copy.deepcopy(default))
            self.c.execute("INSERT OR REPLACE INTO settings(key, doc) VALUES(?,?)", (key, _j(new)))
            return new
        return self._tx(run)

    def delete_case(self, cid):
        """Remove a case and its three sessions (only used before any session has taken place)."""
        def run():
            self.c.execute("DELETE FROM sessions WHERE case_id=?", (cid,))
            self.c.execute("DELETE FROM cases WHERE id=?", (cid,))
        self._tx(run)

    # ------------------------------------------------------------ messages between a client and a counselor
    def add_message(self, case_id, sender, role, text, **extra):
        import time
        doc = {"case_id": case_id, "from": sender, "role": role, "text": text, "at": now_iso(), "ts": time.time(), **extra}
        mid = self._ex("INSERT INTO messages(case_id, doc) VALUES(?,?)", case_id, _j(doc))
        return dict(doc, id=str(mid))

    def list_messages(self, case_id):
        return [self._doc(r, id=str(r["id"])) for r in
                self._q("SELECT id, doc FROM messages WHERE case_id=? ORDER BY id", case_id)]

    def delete_session_data(self, sid):
        """Transcript, time points and forms of one session (used to remove test data)."""
        def run():
            for t in ("transcripts", "points", "forms"):
                self.c.execute(f"DELETE FROM {t} WHERE session_id=?", (sid,))
        self._tx(run)

    def delete_outbox_to(self, uids):
        n = 0
        for row in self._q("SELECT id, doc FROM outbox"):
            if json.loads(row["doc"]).get("to_user") in uids:
                self._ex("DELETE FROM outbox WHERE id=?", row["id"])
                n += 1
        return n

    def delete_messages(self, case_id):
        self._ex("DELETE FROM messages WHERE case_id=?", case_id)
