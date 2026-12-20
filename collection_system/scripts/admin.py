"""Administration from the command line (works for local SQLite and for Firestore/Cloud Storage).

  python -m scripts.admin create-accounts            all accounts that do not exist yet (C01–C100, K01–K30,
                                                     TC01–TC05, TK01–TK05, V01–V05, R01–R02; see util.ACCOUNT_PLAN)
      [--known FILE]                                 lines "ID password": keep an encrypted copy of passwords
                                                     issued before (only if they match), so researchers can look them up
  python -m scripts.admin clear-test-data [--yes] [--only TC05,TK05]  remove what the test accounts (TC…, TK…) and the TEST… cases left
                                                     behind: cases, sessions, answers, recordings, messages, inquiries,
                                                     scenario choices, registered times, signed consents, equipment checks,
                                                     questionnaire answers.
                                                     The accounts themselves stay.
                                                     Without --yes it only lists what would be removed.
  python -m scripts.admin consent-page on|off|status  in-system consent form for participants (off until the
                                                     ethics documents are approved; texts in app/data/consent.json)
  python -m scripts.admin messages-page on|off|status messages between a client and a counselor on the site
                                                     (off: the pair uses the chat tool that 運営 provides)
  python -m scripts.admin support-page on|off|status  お問い合わせ on the site (off: participants contact 運営 by chat)
  python -m scripts.admin kpred-page on|off|status    ④ counsellor's prediction on session 1 (off until the researcher opens it)
  python -m scripts.admin netgate on|off|status       line test before entering a session room (ON; off = no test, nobody blocked by it)
  python -m scripts.admin init                       first researcher (R01) and vendor (V01) accounts
  python -m scripts.admin seed-test                  test accounts TC01, TC02 (clients) and TK01 (counselor);
                                                     case TEST01 with the demo recording, case TEST02 without
  python -m scripts.admin create-user ID ROLE [NAME] add one account and print its password
  python -m scripts.admin reset-password ID          issue a new password
  python -m scripts.admin list                       accounts (IDs and roles)
  python -m scripts.admin wipe --yes-delete-everything  delete ALL data and recordings (only before real data collection)

Against Google Cloud, set EVAL_BACKEND=firestore EVAL_STORAGE=gcs EVAL_BUCKET=... GOOGLE_CLOUD_PROJECT=...
(and EVAL_ACCESS_TOKEN=$(gcloud auth print-access-token) when running outside Google Cloud).
"""
import argparse
import os
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import pipeline, repo, storage  # noqa: E402
from app import vault  # noqa: E402
from app.util import check_password, is_test, now, now_iso, planned_accounts  # noqa: E402

def show(rows):
    return "\n".join(f"{uid:<6} {role:<11} パスワード {pw}" for uid, role, pw in rows)


def init():
    r = repo.get()
    rows = []
    for uid, role, name in (("R01", "researcher", ""), ("V01", "vendor", "")):
        if not r.get_user(uid):
            rows.append((uid, role, r.create_user(uid, role, name)))
    print(show(rows) if rows else "R01 / V01 はすでにあります")
    return rows


def create_accounts(known_file=None):
    """Create the planned accounts that are missing. Existing accounts (and their passwords) are kept."""
    r = repo.get()
    if not vault.enabled():
        sys.exit("パスワードを保管する鍵がありません（EVAL_DATA_KEY または EVAL_DATA_KEY_SECRET を設定してください）")
    have = {u["id"]: u for u in r.list_users()}
    made = []
    for uid, role in planned_accounts():
        if uid not in have:
            r.create_user(uid, role, "テスト用" if is_test(uid) else "")
            made.append(uid)
    print(f"作成 {len(made)} 件" + (f"：{made[0]} … {made[-1]}" if made else "") + f"（既存 {len(have)} 件はそのまま）")
    if known_file:
        kept = bad = 0
        for line in Path(known_file).read_text().splitlines():
            parts = line.split()
            if len(parts) != 2:
                continue
            uid, pw = parts[0].upper(), parts[1]
            u = r.get_user(uid)
            if u and check_password(pw, u.get("pw_hash")):
                r.update_user(uid, pw_enc=vault.encrypt(pw))
                kept += 1
            else:
                bad += 1
                print(f"  {uid}: パスワードが一致しないため保管しませんでした（再発行してください）")
        print(f"既存アカウントのパスワードを保管 {kept} 件" + (f"、不一致 {bad} 件" if bad else ""))
    missing = [u["id"] for u in r.list_users() if not u.get("pw_enc")]
    if missing:
        print("パスワードが保管されていないアカウント（サイトで再発行すると保管されます）：" + "、".join(missing))
    return made


def clear_test_data(execute=False, only=None):
    r, st = repo.get(), storage.get()
    test_uids = {u["id"] for u in r.list_users() if is_test(u["id"])}
    if only:  # e.g. --only TC05,TK05: leave the other test accounts (someone may be testing with them) alone
        test_uids &= {x.strip().upper() for x in only.split(",")}
    cases = [c for c in r.list_cases() if (c["id"].startswith("TEST") and not only) or c.get("client_id") in test_uids]
    sids = [f"{c['id']}-S{n}" for c in cases for n in (1, 2, 3)]
    claims = r.get_setting("scenario_claims", {}) or {}
    test_claims = [no for no, c in claims.items() if c.get("client_id") in test_uids]
    threads = r.get_setting("support_threads", {}) or {}
    test_threads = [k for k in threads if k in test_uids]
    files = {sid: len(st.list(f"sessions/{sid}/")) for sid in sids}
    times = [u["id"] for u in r.list_users() if u["id"] in test_uids
             and (u.get("availability") or u.get("msg_seen") or u.get("consent_at") or u.get("consent_withdrawn_at")
                  or u.get("device_check") or u.get("profile_at"))]
    consents = [c["uid"] for c in r.list_consents() if c.get("uid") in test_uids]
    print(f"ケース {len(cases)}：{'、'.join(c['id'] for c in cases) or 'なし'}")
    print(f"セッション {len(sids)}（録画などのファイル {sum(files.values())} 個）")
    print(f"シナリオの選択 {len(test_claims)}：{'、'.join(test_claims) or 'なし'}")
    print(f"お問い合わせ {len(test_threads)}：{'、'.join(test_threads) or 'なし'}")
    print(f"同意の記録 {len(consents)}：{'、'.join(consents) or 'なし'}")
    print(f"登録した時間・既読・同意・機材チェック・参加者アンケートの記録があるテスト用アカウント：{'、'.join(times) or 'なし'}")
    if not execute:
        print("（確認だけしました。削除するには --yes を付けて実行してください）")
        return
    for sid in sids:
        r.delete_session_data(sid)
        if files[sid]:
            st.delete_prefix(f"sessions/{sid}/")
    for c in cases:
        r.delete_messages(c["id"])
        r.delete_case(c["id"])
    for uid in test_uids:
        r.delete_messages(f"support:{uid}")
    for uid in consents:
        r.delete_consent(uid)
    for uid in times:
        extra = {"active": True} if r.get_user(uid).get("consent_withdrawn_at") else {}  # a test withdrawal disabled it
        r.update_user(uid, availability=None, msg_seen={}, consent_at=None, consent_version=None, consent_withdrawn_at=None,
                      device_check=None, profile=None, profile_at=None, **extra)
    if test_claims:
        r.update_setting("scenario_claims", lambda cl: {k: v for k, v in (cl or {}).items() if k not in test_claims}, {})
    if test_threads:
        r.update_setting("support_threads", lambda th: {k: v for k, v in (th or {}).items() if k not in test_threads}, {})
    n_out = r.delete_outbox_to(test_uids)
    r.audit("admin", "researcher", "clear_test_data", ",".join(c["id"] for c in cases), {"sessions": len(sids), "outbox": n_out})
    print(f"削除しました（通知の記録 {n_out} 件も削除。操作ログは残しています）")


def seed_test():
    """Test data that does not use the real numbering (C01…, K01…)."""
    r = repo.get()
    if r.get_case("TEST01"):
        print("テスト用データはすでにあります")
        return []
    rows = [(uid, role, r.create_user(uid, role, "テスト用"))
            for uid, role in (("TC01", "client"), ("TC02", "client"), ("TK01", "counselor")) if not r.get_user(uid)]
    today = now().replace(hour=14, minute=0, second=0, microsecond=0)
    iso = lambda d: d.isoformat(timespec="seconds")
    r.create_case("TEST01", "TC01", "TK01", "",  # scenario: chosen by TC01 on the site
                  [iso(today - timedelta(days=1)), iso(today + timedelta(days=6)), iso(today + timedelta(days=13))])
    r.create_case("TEST02", "TC02", "TK01", "",
                  [iso(now() - timedelta(hours=2)), iso(today + timedelta(days=7)), iso(today + timedelta(days=14))])
    sid = "TEST01-S1"
    st = storage.get()
    for kind, src in (("video", "demo_session.mp4"), ("transcript", "demo_transcript.json")):
        name = storage.object_name(sid, kind, src)
        st.write_bytes(name, (ROOT / "demo" / src).read_bytes())
        r.set_media(sid, kind, {"path": name, "orig_name": src, "uploaded_at": now_iso(), "uploaded_by": "system"})
    pipeline.process_session(sid, "system")
    s = r.get_session(sid)
    print(f"{sid}: {s['proc_status']} {s.get('proc_message') or ''}")
    print(show(rows))
    return rows


def wipe():
    r, st = repo.get(), storage.get()
    if r.__class__.__name__ == "FirestoreRepo":
        for name in ("users", "cases", "sessions", "transcripts", "points", "forms", "audit", "outbox"):
            col = r.db.collection(name)
            while True:
                docs = list(col.limit(400).stream())
                if not docs:
                    break
                b = r.db.batch()
                for d in docs:
                    b.delete(d.reference)
                b.commit()
        if st.kind == "gcs":
            for blob in st.client.list_blobs(st.bucket, prefix="sessions/"):
                blob.delete()
    else:
        import shutil
        from app.config import DATA_DIR
        shutil.rmtree(DATA_DIR, ignore_errors=True)
    print("すべてのデータを削除しました")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    ca = sub.add_parser("create-accounts"); ca.add_argument("--known")
    ct = sub.add_parser("clear-test-data"); ct.add_argument("--yes", action="store_true"); ct.add_argument("--only")
    cp = sub.add_parser("consent-page"); cp.add_argument("state", choices=["on", "off", "status"])
    mp = sub.add_parser("messages-page"); mp.add_argument("state", choices=["on", "off", "status"])
    sp = sub.add_parser("support-page"); sp.add_argument("state", choices=["on", "off", "status"])
    kp = sub.add_parser("kpred-page"); kp.add_argument("state", choices=["on", "off", "status"])
    ng = sub.add_parser("netgate"); ng.add_argument("state", choices=["on", "off", "status"])
    sub.add_parser("seed-test")
    b = sub.add_parser("create-user"); b.add_argument("id"); b.add_argument("role"); b.add_argument("name", nargs="?", default="")
    c = sub.add_parser("reset-password"); c.add_argument("id")
    sub.add_parser("list")
    w = sub.add_parser("wipe"); w.add_argument("--yes-delete-everything", action="store_true")
    args = ap.parse_args()
    r = repo.get()
    if args.cmd == "create-accounts":
        create_accounts(args.known)
    elif args.cmd == "clear-test-data":
        clear_test_data(args.yes, args.only)
    elif args.cmd == "netgate":
        if args.state != "status":
            r.set_setting("netgate_enabled", args.state == "on")
        print("line test before entering a session room:", "ON" if r.get_setting("netgate_enabled", True) else "OFF")
    elif args.cmd == "kpred-page":
        if args.state != "status":
            r.set_setting("kpred_enabled", args.state == "on")
        print("kpred page (④ counsellor's prediction):", "ON" if r.get_setting("kpred_enabled", False) else "OFF")
    elif args.cmd == "support-page":
        if args.state != "status":
            r.set_setting("support_enabled", args.state == "on")
            r.audit("admin", "researcher", "support_page", args.state)
        on = bool(r.get_setting("support_enabled", False))
        print(f"サイト上のお問い合わせ：{'表示する' if on else '表示しない（チャットツールで受け付ける）'}（反映まで最大1分）")
    elif args.cmd == "messages-page":
        if args.state != "status":
            r.set_setting("messages_enabled", args.state == "on")
            r.audit("admin", "researcher", "messages_page", args.state)
        on = bool(r.get_setting("messages_enabled", False))
        print(f"サイト上のメッセージ：{'表示する' if on else '表示しない（チャットツールを使う）'}（反映まで最大1分）")
    elif args.cmd == "consent-page":
        if args.state != "status":
            r.set_setting("consent_enabled", args.state == "on")
            r.audit("admin", "researcher", "consent_page", args.state)
        on = bool(r.get_setting("consent_enabled", False))
        print(f"研究参加の同意（サイト上での署名）：{'表示する' if on else '表示しない'}（反映まで最大1分）")
    elif args.cmd == "init":
        init()
    elif args.cmd == "seed-test":
        seed_test()
    elif args.cmd == "create-user":
        uid = args.id.upper()
        print(show([(uid, args.role, r.create_user(uid, args.role, args.name))]))
    elif args.cmd == "reset-password":
        from app.util import new_password, new_token
        pw = new_password()
        r.update_user(args.id.upper(), **vault.password_fields(pw), token=new_token(), failed=0, locked_until=None)
        print(show([(args.id.upper(), r.get_user(args.id.upper())["role"], pw)]))
    elif args.cmd == "wipe":
        if not args.yes_delete_everything:
            sys.exit("削除するには --yes-delete-everything を付けてください")
        wipe()
    else:
        for u in r.list_users():
            print(f"{u['id']:<6} {u['role']:<11} {'有効' if u.get('active') else '無効'}  "
                  f"{'保管済' if u.get('pw_enc') else '未保管'}  最終ログイン {u.get('last_login_at') or '—'}")


if __name__ == "__main__":
    main()
