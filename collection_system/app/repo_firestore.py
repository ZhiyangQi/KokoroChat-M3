"""Cloud Firestore implementation of the repository (Cloud Run).

Collections
  users/{uid}            cases/{cid}            sessions/{sid}
  transcripts/{sid}      {utts: [...]}          (one document per session, well under 1 MiB)
  points/{auto id}       {session_id, kind, utt_idx, t, a1..b3, reasons, ...}
  forms/{sid}__{role}    audit/{auto id}        outbox/{auto id}

Firestore keeps every write on replicated storage in the region, so a finished request is never lost;
point-in-time recovery and daily backups are switched on in Terraform.
"""
import json
import os

from google.cloud import firestore

from .config import FIRESTORE_DB, GCP_PROJECT
from .repo import session_counts
from .util import new_password, new_token, now_iso, user_sort_key
from .vault import password_fields


def _client():
    token = os.environ.get("EVAL_ACCESS_TOKEN")  # admin scripts run outside Google Cloud with a user token
    if token:
        from google.oauth2.credentials import Credentials
        return firestore.Client(project=GCP_PROJECT or None, database=FIRESTORE_DB, credentials=Credentials(token))
    return firestore.Client(project=GCP_PROJECT or None, database=FIRESTORE_DB)


def _d(snap, **extra):
    if snap is None or not snap.exists:
        return None
    d = snap.to_dict()
    d.update(extra)
    return d


class FirestoreRepo:
    def __init__(self):
        self.db = _client()
        self.users = self.db.collection("users")
        self.cases = self.db.collection("cases")
        self.sessions = self.db.collection("sessions")
        self.transcripts = self.db.collection("transcripts")
        self.points = self.db.collection("points")
        self.forms = self.db.collection("forms")
        self.audits = self.db.collection("audit")
        self.outbox = self.db.collection("outbox")
        self.locks = self.db.collection("locks")
        self.settings = self.db.collection("settings")
        self.messages = self.db.collection("messages")
        self.consents = self.db.collection("consents")  # signed consent forms: kept apart from the research data

    # ------------------------------------------------------------ users
    def user_by_token(self, tok):
        for snap in self.users.where(filter=firestore.FieldFilter("token", "==", tok)).limit(1).stream():
            u = snap.to_dict()
            return u if u.get("active") else None
        return None

    def get_user(self, uid):
        return _d(self.users.document(uid).get())

    def list_users(self):
        return sorted((s.to_dict() for s in self.users.stream()), key=user_sort_key)

    def create_user(self, uid, role, name="", email="", password=None):
        """Returns the plain password (only the hash is stored). Fails if the ID already exists."""
        pw = password or new_password()
        self.users.document(uid).create({"id": uid, "role": role, "name": name, "email": email, "token": new_token(),
                                         **password_fields(pw), "active": True, "failed": 0,
                                         "locked_until": None, "created_at": now_iso()})
        return pw

    def update_user(self, uid, **fields):
        self.users.document(uid).update(fields)

    # ------------------------------------------------------------ cases & sessions
    def get_case(self, cid):
        return _d(self.cases.document(cid).get())

    def list_cases(self):
        return sorted((s.to_dict() for s in self.cases.stream()), key=lambda c: c["id"])

    def create_case(self, cid, client_id, counselor_id, scenario_no="", schedule=None):
        schedule = schedule or [None, None, None]
        b = self.db.batch()
        b.create(self.cases.document(cid), {"id": cid, "client_id": client_id, "counselor_id": counselor_id,
                                            "scenario_no": scenario_no, "note": "", "created_at": now_iso()})
        for n in (1, 2, 3):
            sid = f"{cid}-S{n}"
            b.create(self.sessions.document(sid), {"id": sid, "case_id": cid, "session_no": n,
                                                   "scheduled_at": schedule[n - 1], "status": "scheduled",
                                                   "proc_status": "none", "media": {}, "updated_at": now_iso()})
        b.commit()

    def update_case(self, cid, **fields):
        self.cases.document(cid).update(fields)

    @staticmethod
    def _join(s, c):
        c = c or {}
        s.update(client_id=c.get("client_id"), counselor_id=c.get("counselor_id"), scenario_no=c.get("scenario_no"))
        s.setdefault("media", {})
        return s

    def get_session(self, sid):
        s = _d(self.sessions.document(sid).get())
        return self._join(s, self.get_case(s["case_id"])) if s else None

    def list_sessions(self, client_id=None, counselor_id=None):
        if client_id or counselor_id:
            field, val = ("client_id", client_id) if client_id else ("counselor_id", counselor_id)
            cases = {s.id: s.to_dict() for s in self.cases.where(filter=firestore.FieldFilter(field, "==", val)).stream()}
            if not cases:
                return []
            snaps = []
            ids = list(cases)
            for i in range(0, len(ids), 30):  # 'in' accepts up to 30 values
                snaps += list(self.sessions.where(filter=firestore.FieldFilter("case_id", "in", ids[i:i + 30])).stream())
        else:
            cases = {s.id: s.to_dict() for s in self.cases.stream()}
            snaps = list(self.sessions.stream())
        out = [self._join(s.to_dict(), cases.get(s.to_dict()["case_id"])) for s in snaps]
        return sorted(out, key=lambda s: (s["case_id"], s["session_no"]))

    def update_session(self, sid, **fields):
        fields["updated_at"] = now_iso()
        self.sessions.document(sid).update(fields)

    def set_media(self, sid, kind, info):
        self.sessions.document(sid).update({f"media.{kind}": info, "updated_at": now_iso()})

    # ------------------------------------------------------------ transcript & points
    def get_utterances(self, sid):
        d = _d(self.transcripts.document(sid).get())
        return d["utts"] if d else []

    def replace_processing(self, sid, utts, fixed, fields):
        old = list(self.points.where(filter=firestore.FieldFilter("session_id", "==", sid)).stream())
        b = self.db.batch()
        for s in old:
            b.delete(s.reference)
        b.set(self.transcripts.document(sid), {"utts": utts})
        for f in fixed:
            b.set(self.points.document(), {"session_id": sid, "kind": "fixed", "utt_idx": f["utt_idx"], "t": f["t"],
                                           "created_at": now_iso()})
        fields = dict(fields, updated_at=now_iso())
        b.update(self.sessions.document(sid), fields)
        b.commit()

    @staticmethod
    def _sorted(snaps):
        return sorted((dict(s.to_dict(), id=s.id) for s in snaps), key=lambda p: (p["session_id"], p["t"]))

    def list_points(self, sid):
        return self._sorted(self.points.where(filter=firestore.FieldFilter("session_id", "==", sid)).stream())

    def list_all_points(self):
        return self._sorted(self.points.stream())

    def get_point(self, pid):
        return _d(self.points.document(str(pid)).get(), id=str(pid))

    def add_self_point(self, sid, utt_idx, t, check):
        ref = self.points.document()
        q = self.points.where(filter=firestore.FieldFilter("session_id", "==", sid))

        @firestore.transactional
        def run(tx):
            existing = self._sorted(tx.get(q))
            err = check(existing)
            if err:
                raise ValueError(err)
            doc = {"session_id": sid, "kind": "self", "utt_idx": utt_idx, "t": t, "created_at": now_iso(), "reasons": []}
            tx.create(ref, doc)
            return dict(doc, id=ref.id)

        return run(self.db.transaction())

    def delete_point(self, pid):
        self.points.document(str(pid)).delete()

    def update_point(self, pid, patch):
        ref = self.points.document(str(pid))

        @firestore.transactional
        def run(tx):
            p = ref.get(transaction=tx).to_dict()
            ts = now_iso()
            upd = dict(patch, updated_at=ts)
            if not p.get("first_at"):
                upd["first_at"] = ts
            tx.update(ref, upd)
            p.update(upd)
            return dict(p, id=ref.id)

        return run(self.db.transaction())

    # ------------------------------------------------------------ forms
    def get_form(self, sid, role):
        return _d(self.forms.document(f"{sid}__{role}").get())

    def save_form(self, sid, role, data, submitted_at=None):
        self.forms.document(f"{sid}__{role}").set({"session_id": sid, "role": role, "data": data,
                                                   "updated_at": now_iso(), "submitted_at": submitted_at})

    def reopen_form(self, sid, role):
        ref = self.forms.document(f"{sid}__{role}")
        if ref.get().exists:
            ref.update({"submitted_at": None, "updated_at": now_iso()})

    def list_forms(self, role=None):
        q = self.forms.where(filter=firestore.FieldFilter("role", "==", role)) if role else self.forms
        return sorted((s.to_dict() for s in q.stream()), key=lambda f: (f["session_id"], f["role"]))

    # ------------------------------------------------------------ aggregates for dashboards
    def session_stats(self):
        pts, stats = {}, {}
        fields = ["session_id", "kind", "a1", "a2", "a3", "b1", "b2", "b3", "reasons"]
        for s in self.points.select(fields).stream():
            p = s.to_dict()
            pts.setdefault(p["session_id"], []).append(p)
        for sid, ps in pts.items():
            stats[sid] = session_counts(ps)
        for s in self.forms.select(["session_id", "role", "submitted_at"]).stream():
            f = s.to_dict()
            stats.setdefault(f["session_id"], {})["form_" + f["role"]] = "done" if f.get("submitted_at") else "draft"
        return stats

    # ------------------------------------------------------------ logs
    def audit(self, actor, role, action, target="", detail=None):
        self.audits.add({"ts": now_iso(), "actor": actor, "role": role, "action": action, "target": target,
                         "detail": json.dumps(detail, ensure_ascii=False) if detail is not None else ""})

    def list_audit(self, targets=None, limit=500):
        if targets:
            snaps = self.audits.where(filter=firestore.FieldFilter("target", "in", list(targets)[:30])).stream()
            rows = sorted((dict(s.to_dict(), id=s.id) for s in snaps), key=lambda a: a["ts"], reverse=True)
            return rows[:limit]
        snaps = self.audits.order_by("ts", direction=firestore.Query.DESCENDING).limit(limit).stream()
        return [dict(s.to_dict(), id=s.id) for s in snaps]

    def notify(self, to_user, subject, body, created_by="system"):
        self.outbox.add({"ts": now_iso(), "to_user": to_user, "subject": subject, "body": body,
                         "created_by": created_by, "sent_at": None})

    def list_outbox(self, limit=300):
        snaps = self.outbox.order_by("ts", direction=firestore.Query.DESCENDING).limit(limit).stream()
        return [dict(s.to_dict(), id=s.id) for s in snaps]

    # ------------------------------------------------------------ short named locks (e.g. one recording change at a time)
    def acquire_lock(self, name, ttl_sec=20):
        import time
        ref = self.locks.document(name)
        holder = new_token(8)

        @firestore.transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            if snap.exists and (snap.to_dict() or {}).get("until", 0) > time.time():
                return None
            tx.set(ref, {"holder": holder, "until": time.time() + ttl_sec})
            return holder

        return run(self.db.transaction())

    def clear_lock(self, name):
        self.locks.document(name).delete()

    def release_lock(self, name, holder):
        ref = self.locks.document(name)

        @firestore.transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            if snap.exists and (snap.to_dict() or {}).get("holder") == holder:
                tx.delete(ref)

        run(self.db.transaction())

    # ------------------------------------------------------------ consent forms signed on the site
    def get_consent(self, uid):
        return _d(self.consents.document(uid).get())

    def save_consent(self, uid, doc):
        self.consents.document(uid).set(doc)

    def list_consents(self):
        return sorted((s.to_dict() for s in self.consents.stream()), key=lambda c: c.get("signed_at", ""))

    def delete_consent(self, uid):
        self.consents.document(uid).delete()

    # ------------------------------------------------------------ settings (small shared JSON values)
    def get_setting(self, key, default=None):
        snap = self.settings.document(key).get()
        return (snap.to_dict() or {}).get("value", default) if snap.exists else default

    def list_settings(self, prefix):
        """{key: value} of every setting whose key starts with prefix (the collection is small)."""
        return {s.id: (s.to_dict() or {}).get("value") for s in self.settings.stream() if s.id.startswith(prefix)}

    def set_setting(self, key, value):
        self.settings.document(key).set({"value": value, "updated_at": now_iso()})

    def update_setting(self, key, fn, default=None):
        """Read-modify-write in one transaction: fn(current) returns the new value (or raises to abort).
        fn may run more than once if the transaction is retried, so it must not have side effects."""
        import copy
        ref = self.settings.document(key)

        @firestore.transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            cur = (snap.to_dict() or {}).get("value", default) if snap.exists else default
            new = fn(copy.deepcopy(cur))
            tx.set(ref, {"value": new, "updated_at": now_iso()})
            return new

        return run(self.db.transaction())

    def delete_case(self, cid):
        """Remove a case and its three sessions (only used before any session has taken place)."""
        b = self.db.batch()
        for n in (1, 2, 3):
            b.delete(self.sessions.document(f"{cid}-S{n}"))
        b.delete(self.cases.document(cid))
        b.commit()

    # ------------------------------------------------------------ messages between a client and a counselor
    def add_message(self, case_id, sender, role, text, **extra):
        import time
        doc = {"case_id": case_id, "from": sender, "role": role, "text": text, "at": now_iso(), "ts": time.time(), **extra}
        ref = self.messages.document()
        ref.set(doc)
        return dict(doc, id=ref.id)

    def list_messages(self, case_id):
        snaps = self.messages.where(filter=firestore.FieldFilter("case_id", "==", case_id)).stream()
        return sorted((dict(s.to_dict(), id=s.id) for s in snaps), key=lambda m: (m.get("ts", 0), m["at"]))

    def delete_session_data(self, sid):
        """Transcript, time points and forms of one session (used to remove test data)."""
        b = self.db.batch()
        b.delete(self.transcripts.document(sid))
        for role in ("client", "counselor"):
            b.delete(self.forms.document(f"{sid}__{role}"))
        for s in self.points.where(filter=firestore.FieldFilter("session_id", "==", sid)).stream():
            b.delete(s.reference)
        b.commit()

    def delete_outbox_to(self, uids):
        n = 0
        for s in self.outbox.stream():
            if s.to_dict().get("to_user") in uids:
                s.reference.delete()
                n += 1
        return n

    def delete_messages(self, case_id):
        b = self.db.batch()
        for s in self.messages.where(filter=firestore.FieldFilter("case_id", "==", case_id)).stream():
            b.delete(s.reference)
        b.commit()
