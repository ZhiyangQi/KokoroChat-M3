"""Data access. The app talks only to `repo`, which is one of:

  SqliteRepo     – a single SQLite file (local use on a laptop)
  FirestoreRepo  – Cloud Firestore (Cloud Run; durable, many users at once)

Records are plain dicts:
  user     {id, role, name, email, token (login cookie), pw_hash, active, failed, locked_until, last_login_at, created_at}
  case     {id, client_id, counselor_id, scenario_no, note, created_at}
  session  {id, case_id, session_no, scheduled_at, status, proc_status, proc_message, speaker_hint,
            duration, client_duration, ready_at, due_at, tp_done_at, updated_at,
            media: {kind: {path, orig_name, uploaded_at, uploaded_by}}}
           + client_id, counselor_id, scenario_no copied from the case when read
  utt      {idx, speaker, start, end, text, is_bc}
  point    {id, session_id, kind ('fixed'|'self'), utt_idx, t, created_at,
            a1..b3, reasons [..], reason_other, comment, first_at, updated_at}
  form     {session_id, role, data {..}, updated_at, submitted_at}
  audit    {id, ts, actor, role, action, target, detail}
  outbox   {id, ts, to_user, subject, body, created_by, sent_at}
"""
from .config import BACKEND

_repo = None


def get():
    global _repo
    if _repo is None:
        if BACKEND == "firestore":
            from .repo_firestore import FirestoreRepo
            _repo = FirestoreRepo()
        else:
            from .repo_sqlite import SqliteRepo
            _repo = SqliteRepo()
    return _repo


def session_counts(points):
    from .util import point_complete
    return {
        "n_fixed": sum(1 for p in points if p["kind"] == "fixed"),
        "n_self": sum(1 for p in points if p["kind"] == "self"),
        "n_rated": sum(1 for p in points if point_complete(p)),
    }
