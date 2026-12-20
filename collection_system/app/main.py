"""Evaluation collection web app.

Roles
  client      クライエント役   : ② post-session form, ① time-point evaluation
  counselor   カウンセラー     : ③ post-session form
  vendor      運営             : staff pages; passwords of all accounts except the researchers' (R01 …)
  researcher  研究者           : staff pages; passwords of all accounts

All accounts are created in advance with scripts/admin.py (C01 … C100, K01 … K30, TC/TK test accounts, V01 …, R01 …).

Runs locally (SQLite + files) or on Cloud Run (Firestore + Cloud Storage); see config.py.
"""
import asyncio
import csv
import io
import json
import re
import time
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from . import items, jobs, live, pipeline, repo, scenarios, schedule, storage, vault
from . import recap as recaps
from .config import COUNSELOR_MAX_CLIENTS, MESSAGE_MAX_CHARS, SCENARIO_TOPIC_CAP, SESSION_BLOCK_MIN, SUPPORT_CONTACT
from .config import ETHICS_NO, CONSENT_TEST_IDS, AUTO_DONE_MIN, CALL_CLOCK_GAP_MIN, RETRY_GAP_MIN, CALL_REMIND_MIN, CALL_TARGET_MIN, SESSION_GAP_DAYS
from .config import (CALL_OPEN_BEFORE_MIN, COOKIE_NAME, COOKIE_SECURE, DEADLINE_HOURS, JST, LIVEKIT_URL, MIN_GAP_SEC,
                     MIN_PER_HALF, N_FIXED, N_SELF, TP_MIN_MIN, TP_SAME_WARN, KPRED_MIN_MIN, KPRED_SESSIONS)
import unicodedata

from .util import (check_password, is_test, new_password, new_token, now, now_iso, parse_dt, planned_accounts,
                   point_complete)

HERE = Path(__file__).resolve().parent
executor = ThreadPoolExecutor(max_workers=1)  # local speech recognition only


def R():
    return repo.get()


@asynccontextmanager
async def lifespan(_app):
    R()
    storage.get()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
# ?v=<hash of our own scripts and styles> on their URLs, so browsers pick up a new version right after a deploy
ASSET_V = __import__("hashlib").md5(b"".join(p.read_bytes() for p in sorted((HERE / "static").glob("*.[cj]s*")))).hexdigest()[:8]
templates = Jinja2Templates(directory=str(HERE / "templates"))

ROLE_HOME = {"client": "/c", "counselor": "/k", "vendor": "/s", "researcher": "/s"}
ROLE_LABEL = {"client": "クライエント役", "counselor": "カウンセラー", "vendor": "運営", "researcher": "研究者"}
STATUS_LABEL = {"scheduled": "予定", "done": "実施済み", "absent": "欠席", "cancelled": "中止"}
PROC_LABEL = {"none": "未アップロード", "uploaded": "受付済み", "processing": "処理中", "ready": "準備完了",
              "needs_transcript": "文字起こし待ち", "error": "エラー",
              "short": "録画が短い・要確認"}
UPLOAD_KINDS = ("video", "audio_client", "audio_counselor", "transcript")
WEEK = "月火水木金土日"


@app.get("/health")  # note: Cloud Run reserves paths ending in "z"
def healthz():
    return {"ok": True}


# ---------------------------------------------------------------- template helpers
def fmt_dt(s, with_year=False):
    d = parse_dt(s) if isinstance(s, str) else s
    if not d:
        return "—"
    d = d.astimezone(JST)
    base = d.strftime("%Y/%m/%d" if with_year else "%m/%d")
    return f"{base}({WEEK[d.weekday()]}) {d.strftime('%H:%M')}"


def fmt_sec(x):
    if not isinstance(x, (int, float)):
        return "—"
    x = int(round(x))
    return f"{x // 60}:{x % 60:02d}" if x < 3600 else f"{x // 3600}:{x % 3600 // 60:02d}:{x % 60:02d}"


templates.env.filters["dt"] = fmt_dt
templates.env.filters["sec"] = fmt_sec
templates.env.globals.update(scenario=scenarios.get, AUTO_DONE_MIN=AUTO_DONE_MIN, ROLE_LABEL=ROLE_LABEL, STATUS_LABEL=STATUS_LABEL, PROC_LABEL=PROC_LABEL, items=items,
                             N_FIXED=N_FIXED, N_SELF=N_SELF, MIN_PER_HALF=MIN_PER_HALF, MIN_GAP_SEC=MIN_GAP_SEC, tp_min=TP_MIN_MIN)


def render(request, name, user=None, **ctx):
    ctx.update(user=user, msg=request.query_params.get("msg"), err=request.query_params.get("err"))
    if user and "support_badge" not in ctx and not support_on():
        ctx["support_badge"] = 0
    if user and "support_badge" not in ctx:
        try:
            ctx["support_badge"] = support_badge(user)
        except Exception:
            ctx["support_badge"] = 0
    return templates.TemplateResponse(request, name, ctx)


# ---------------------------------------------------------------- お問い合わせ (participants ⇄ 運営: vendor + researchers)
SUPPORT_TOPICS = ["ログイン・アカウント", "シナリオ", "日程・メッセージ", "通話・録画", "評価（②・①・③）", "その他"]
STAFF_ROLES = ("vendor", "researcher")


def support_key(uid):
    return f"support:{uid}"


def support_threads():
    return R().get_setting("support_threads", {}) or {}


def support_badge(user):
    """Staff: threads waiting for a reply. Participants: 1 when 運営 has replied since they last looked."""
    threads = support_threads()
    if user["role"] in STAFF_ROLES:
        return sum(1 for t in threads.values() if t.get("last_by") == "user" and not t.get("done"))
    t = threads.get(user["id"]) or {}
    seen = (user.get("msg_seen") or {}).get(support_key(user["id"]), 0)
    return 1 if t.get("last_staff_ts", 0) > seen else 0


def support_post(uid, thread_role, sender, sender_role, text, topic="", unverified=False):
    m = R().add_message(support_key(uid), sender, sender_role, text, topic=topic, unverified=unverified)
    by_staff = sender_role in STAFF_ROLES

    def upd(threads):
        threads = threads or {}
        t = threads.get(uid) or {"uid": uid, "role": thread_role, "n": 0, "first_at": m["at"]}
        t.update(last_at=m["at"], last_text=text[:80], last_by="staff" if by_staff else "user", n=t.get("n", 0) + 1)
        if by_staff:
            t["last_staff_ts"] = m["ts"]
        else:
            t["done"] = False
            if topic:
                t["topic"] = topic
        if unverified:
            t["unverified"] = True
        threads[uid] = t
        return threads
    R().update_setting("support_threads", upd, {})
    return m


def support_view_msgs(msgs, viewer_is_staff):
    out = []
    for m in msgs:
        staff = m.get("role") in STAFF_ROLES
        if staff:
            who = f"運営（{m.get('from')}）" if viewer_is_staff else "運営事務局"
        elif m.get("unverified"):
            who = f"ログイン画面からのお問い合わせ（ID {m.get('from')}・本人確認なし）"
        else:
            who = "あなた" if not viewer_is_staff else f"{ROLE_LABEL.get(m.get('role'), '')} {m.get('from')}"
        out.append({"mine": staff == viewer_is_staff, "who": who, "text": m.get("text", ""), "at": fmt_dt(m.get("at")),
                    "topic": m.get("topic", ""), "unverified": m.get("unverified", False), "staff": staff})
    return out


@app.get("/support", response_class=HTMLResponse)
def support_page(request: Request):
    u = need(request, "client", "counselor", allow_unconsented=True)
    if not support_on():
        return RedirectResponse(ROLE_HOME[u["role"]], status_code=303)
    msgs = R().list_messages(support_key(u["id"]))
    staff_ts = [m.get("ts", 0) for m in msgs if m.get("role") in STAFF_ROLES]
    if staff_ts:
        R().update_user(u["id"], msg_seen=dict(u.get("msg_seen") or {}, **{support_key(u["id"]): max(staff_ts)}))
    return render(request, "support.html", u, msgs=support_view_msgs(msgs, False), topics=SUPPORT_TOPICS,
                  max_chars=MESSAGE_MAX_CHARS, support_badge=0)


@app.post("/support")
def support_send(request: Request, text: str = Form(""), topic: str = Form("")):
    u = need(request, "client", "counselor", allow_unconsented=True)
    if not support_on():
        return back(ROLE_HOME[u["role"]], err="お問い合わせは、チャットツールで運営にご連絡ください")
    text = text.strip()
    if not text:
        return back("/support", err="内容を入力してください")
    if len(text) > MESSAGE_MAX_CHARS:
        return back("/support", err=f"{MESSAGE_MAX_CHARS}字以内で入力してください")
    support_post(u["id"], u["role"], u["id"], u["role"], text, topic if topic in SUPPORT_TOPICS else "その他")
    R().notify("staff", f"お問い合わせ（{u['id']}）", text[:200], created_by=u["id"])
    return back("/support", msg="送信しました。運営からの返信は、このページとマイページに表示されます")


_public_posts = defaultdict(list)


@app.post("/support/public")
def support_public(request: Request, uid: str = Form(""), text: str = Form("")):
    """For people who cannot log in. Identity is not verified, so 運営 answers through their usual contact."""
    if not support_on():
        return back("/", err="ログインできないときは、チャットツールで運営にご連絡ください")
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "").split(",")[0].strip()
    t = time.time()
    _public_posts[ip] = [x for x in _public_posts[ip] if t - x < 3600]
    if len(_public_posts[ip]) >= 5:
        return back("/?help=1", err="送信が多すぎます。しばらくしてからお試しください")
    uid = unicodedata.normalize("NFKC", uid).strip().upper()
    text = text.strip()
    if not re.fullmatch(r"[A-Z0-9_-]{1,20}", uid) or not text or len(text) > 1000:
        return back("/?help=1", err="ID と内容（1,000字以内）を入力してください")
    _public_posts[ip].append(t)
    user = R().get_user(uid)
    key = uid if user else f"不明-{uid}"
    support_post(key, user["role"] if user else "", uid, user["role"] if user else "unknown", text,
                 "ログイン・アカウント", unverified=True)
    R().notify("staff", f"ログイン前のお問い合わせ（{uid}）", text[:200], created_by="public")
    return back("/?help=1", msg="送信しました。運営から、参加のご案内でお使いの連絡先にご連絡します")


@app.get("/s/support", response_class=HTMLResponse)
def staff_support(request: Request, all: int = 0):
    u = need(request, *STAFF_ROLES)
    threads = sorted(support_threads().values(), key=lambda t: t.get("last_at", ""), reverse=True)
    open_ = [t for t in threads if t.get("last_by") == "user" and not t.get("done")]
    shown = threads if all else [t for t in threads if not t.get("done")]
    return render(request, "staff_support.html", u, threads=shown, n_open=len(open_), n_all=len(threads), show_all=all)


@app.get("/s/support/{uid}", response_class=HTMLResponse)
def staff_support_thread(request: Request, uid: str):
    u = need(request, *STAFF_ROLES)
    t = support_threads().get(uid)
    if not t:
        raise HTTPException(404)
    person = R().get_user(uid)
    case = client_case(uid) if person and person["role"] == "client" else None
    cases = counselor_cases(uid) if person and person["role"] == "counselor" else []
    return render(request, "staff_support_thread.html", u, t=t, person=person, case=case, cases=cases,
                  msgs=support_view_msgs(R().list_messages(support_key(uid)), True), max_chars=MESSAGE_MAX_CHARS)


@app.post("/s/support/{uid}/reply")
def staff_support_reply(request: Request, uid: str, text: str = Form(""), done: str = Form("")):
    u = need(request, *STAFF_ROLES)
    t = support_threads().get(uid)
    if not t:
        raise HTTPException(404)
    text = text.strip()
    if not text:
        return back(f"/s/support/{uid}", err="返信を入力してください")
    if t.get("role") not in ("client", "counselor"):
        return back(f"/s/support/{uid}", err="ログイン前のお問い合わせ（本人確認なし）には、サイト上では返信できません。参加のご案内でお使いの連絡先から返信してください")
    support_post(uid, t.get("role"), u["id"], u["role"], text)
    if done:
        R().update_setting("support_threads", lambda th: {**th, uid: {**th[uid], "done": True}}, {})
    R().audit(u["id"], u["role"], "support_reply", uid)
    return back(f"/s/support/{uid}", msg="返信しました。相手のマイページに通知が表示されます")


@app.post("/s/support/{uid}/done")
def staff_support_done(request: Request, uid: str, done: str = Form("1")):
    u = need(request, *STAFF_ROLES)
    if uid not in support_threads():
        raise HTTPException(404)
    R().update_setting("support_threads", lambda th: {**th, uid: {**th[uid], "done": done == "1"}}, {})
    R().audit(u["id"], u["role"], "support_done" if done == "1" else "support_reopen", uid)
    return back(f"/s/support/{uid}", msg="完了にしました" if done == "1" else "未完了に戻しました")


def back(url, msg=None, err=None):
    url, _, frag = url.partition("#")   # the message goes before a #fragment
    if msg:
        url += ("&" if "?" in url else "?") + "msg=" + quote(msg)
    if err:
        url += ("&" if "?" in url else "?") + "err=" + quote(err)
    return RedirectResponse(url + (f"#{frag}" if frag else ""), status_code=303)


def jerr(msg, code=400):
    return JSONResponse({"ok": False, "error": msg}, status_code=code)


# ---------------------------------------------------------------- auth
class LoginRequired(Exception):
    pass


@app.exception_handler(LoginRequired)
async def _login_required(request, exc):
    if request.method == "GET" and not request.url.path.startswith("/api/"):
        return RedirectResponse("/?next=" + quote(request.url.path), status_code=303)
    return RedirectResponse("/", status_code=303)


def safe_next(nxt):
    return nxt if isinstance(nxt, str) and re.fullmatch(r"/(room|c|k|s|a|check|guide)[A-Za-z0-9_/\-]*", nxt or "") else ""


class ConsentRequired(Exception):
    pass


@app.exception_handler(ConsentRequired)
async def _consent_required(request, exc):
    return RedirectResponse("/consent", status_code=303)


class ProfileRequired(Exception):
    pass


@app.exception_handler(ProfileRequired)
async def _profile_required(request, exc):
    return RedirectResponse("/profile", status_code=303)


_fails = defaultdict(list)


def current_user(request):
    tok = request.cookies.get(COOKIE_NAME)
    return R().user_by_token(tok) if tok else None


SEEN_EVERY_MIN = 10  # a participant's last_seen_at is refreshed at most this often (one small write)


def touch_seen(u):
    """Remember when a participant last opened the site (users.last_seen_at), so 運営 can tell whether they have seen
    their dates. Page views are not in the audit log. A failure here must never break the page."""
    if u.get("role") not in ("client", "counselor"):
        return
    try:
        t = now()
        last = parse_dt(u["last_seen_at"]) if u.get("last_seen_at") else None
        if last and (t - last).total_seconds() < SEEN_EVERY_MIN * 60:
            return
        R().update_user(u["id"], last_seen_at=t.isoformat(timespec="seconds"))
    except Exception:
        pass


def last_access(x):
    """When this person last opened the site: the later of last_seen_at and last_login_at (before 2026-11-24 only
    the login time was kept)."""
    try:
        ts = [parse_dt(v) for v in (x.get("last_seen_at"), x.get("last_login_at")) if v]
    except Exception:
        return None
    return max(ts) if ts else None


def need(request, *roles, allow_unconsented=False, allow_noprofile=False):
    u = current_user(request)
    if not u:
        raise LoginRequired()
    if roles and u["role"] not in roles:
        raise HTTPException(403, "この操作の権限がありません")
    touch_seen(u)
    # participants use the site (calls, recordings, answers) only after signing the consent form (when switched on)
    if not allow_unconsented and not u.get("consent_at") and consent_required(u):
        if request.url.path.startswith("/api/"):
            raise HTTPException(403, "研究参加への同意が必要です。マイページを開き直してください")
        raise ConsentRequired()
    # ... and after answering the short questionnaire (gender, age; counselors also qualifications and experience)
    if not allow_unconsented and not allow_noprofile and profile_required(u) and not u.get("profile_at"):
        if request.url.path.startswith("/api/"):
            raise HTTPException(403, "参加者アンケートへの回答が必要です。マイページを開き直してください")
        raise ProfileRequired()
    return u


def login_response(user, nxt=""):
    r = RedirectResponse(safe_next(nxt) or ROLE_HOME[user["role"]], status_code=303)
    r.set_cookie(COOKIE_NAME, user["token"], max_age=60 * 60 * 24 * 120, httponly=True, samesite="lax",
                 secure=COOKIE_SECURE)
    return r


LOCK_AFTER = 10      # failed logins in a row before the account is locked
LOCK_MINUTES = 15


# ---------------------------------------------------------------- questionnaire (after the consent, once)
# Basic attributes for describing the participants of the data set. Only researchers see the answers (staff see
# whether someone has answered); the export has them by research ID. A client's gender limits the scenarios they
# can choose to the ones written for that gender (or either).
GENDERS = ("男性", "女性")
AGE_BANDS = ("18〜19歳", "20代", "30代", "40代", "50代", "60代以上")
QUALS = ("公認心理師", "臨床心理士", "プロフェッショナル心理カウンセラー")


def profile_required(u):
    """Real participant accounts (C, K) answer the questionnaire; test accounts (TC, TK) and staff do not."""
    return bool(u) and u.get("role") in ("client", "counselor") and not is_test(u["id"])


def profile_text(p):
    if not p:
        return ""
    out = [p.get("gender", ""), p.get("age_band", "")]
    if "exp_years" in p:
        out += ["・".join(list(p.get("quals") or []) + ([p["qual_other"]] if p.get("qual_other") else [])) or "資格なし",
                f"経験{p.get('exp_years')}年"]
    return "／".join(x for x in out if x)


@app.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request):
    u = need(request, "client", "counselor", allow_noprofile=True)
    if not profile_required(u):
        return RedirectResponse(ROLE_HOME[u["role"]], status_code=303)
    return render(request, "profile.html", u, p=u.get("profile") or {}, first=not u.get("profile_at"),
                  genders=GENDERS, bands=AGE_BANDS, quals=QUALS)


@app.post("/profile")
async def profile_save(request: Request):
    u = need(request, "client", "counselor", allow_noprofile=True)
    if not profile_required(u):
        return RedirectResponse(ROLE_HOME[u["role"]], status_code=303)
    f = await request.form()
    p = {"gender": str(f.get("gender") or ""), "age_band": str(f.get("age_band") or "")}
    if p["gender"] not in GENDERS or p["age_band"] not in AGE_BANDS:
        return back("/profile", err="性別と年代を選んでください")
    if u["role"] == "counselor":
        other = " ".join(unicodedata.normalize("NFKC", str(f.get("qual_other") or "")).split())[:60]
        years = unicodedata.normalize("NFKC", str(f.get("exp_years") or "")).strip()
        if not years.isdigit() or not 0 <= int(years) <= 60:
            return back("/profile", err="心理相談の経験年数を、0〜60 の数字で入力してください")
        p.update(quals=[q for q in QUALS if q in f.getlist("quals")],
                 qual_other=other, exp_years=int(years))
    first = not u.get("profile_at")
    R().update_user(u["id"], profile=p, profile_at=now_iso())
    R().audit(u["id"], u["role"], "profile", u["id"])  # the answers are not logged
    return back(ROLE_HOME[u["role"]], msg="参加者アンケートにご回答いただき、ありがとうございました" if first else "参加者アンケートの回答を更新しました")


# ---------------------------------------------------------------- research consent, signed on the site
# The texts come from app/data/consent.json (scripts/consent_from_docx.py builds it from the approved Word files).
# Each signature stores the version and hash of the texts; the texts themselves are archived once per hash, so a
# participant's copy always shows what they agreed to. Signed forms are kept in their own collection (not in the
# research data or the data export); 運営 sees only whether and when someone signed.
CONSENT_FILE = HERE / "data" / "consent.json"
_consent_cache = {}
_switches = {}


def switch_on(key, default=False):
    """On/off settings switched with scripts/admin.py (read at most once a minute per instance)."""
    v = _switches.get(key)
    if v is None or time.time() - v[1] > 60:
        try:
            val = bool(R().get_setting(key, default))
        except Exception:
            val = v[0] if v else default
        _switches[key] = v = (val, time.time())
    return v[0]


def consent_on():
    """Participants sign the consent form on the site (off until the documents are approved): consent-page on|off."""
    return switch_on("consent_enabled")


def consent_required(u):
    """Whether this account signs the consent form: real participant accounts (C, K) only — not the test accounts
    (TC, TK; except config.CONSENT_TEST_IDS, kept for checking the form) or staff."""
    return (bool(u) and u.get("role") in ("client", "counselor") and (not is_test(u["id"]) or u["id"] in CONSENT_TEST_IDS)
            and consent_on())


def support_on():
    """お問い合わせ on the site (off: participants contact 運営 through the chat tool): support-page on|off."""
    return switch_on("support_enabled")


def messages_on():
    """Messages between a client and a counselor on the site (off: the pair uses the chat tool 運営 provides)."""
    return switch_on("messages_enabled")


templates.env.globals.update(last_access=last_access, ethics_no=ETHICS_NO, profile_text=profile_text, profile_required=profile_required, asset_v=ASSET_V, consent_on=consent_on, consent_required=consent_required, is_test=is_test, messages_on=messages_on, support_on=support_on, live_enabled=live.enabled)


def consent_doc():
    if not _consent_cache:
        _consent_cache.update(json.loads(CONSENT_FILE.read_text(encoding="utf-8")))
    return _consent_cache


@app.get("/consent", response_class=HTMLResponse)
def consent_page(request: Request):
    u = need(request, "client", "counselor", allow_unconsented=True)
    if not consent_required(u):
        return RedirectResponse(ROLE_HOME[u["role"]], status_code=303)
    if u.get("consent_at"):
        return RedirectResponse("/consent/copy", status_code=303)
    return render(request, "consent.html", u, C=consent_doc(), today=now())


@app.post("/consent")
async def consent_sign(request: Request):
    u = need(request, "client", "counselor", allow_unconsented=True)
    if u.get("consent_at") or not consent_required(u):
        return RedirectResponse(ROLE_HOME[u["role"]], status_code=303)
    form = await request.form()
    C = consent_doc()
    if form.get("sha") != C["sha256"]:
        return back("/consent", err="同意書の内容が更新されました。もう一度お読みのうえ、同意してください")
    if not all(form.get(f"item{i}") == "1" for i in range(len(C["items"]))):
        return back("/consent", err="すべての項目を確認してください")
    name = " ".join(unicodedata.normalize("NFKC", str(form.get("name") or "")).split())[:40]
    if not name:
        return back("/consent", err="氏名を入力してください")
    if R().get_setting(f"consent_doc_{C['sha256']}") is None:  # archive this version of the texts
        R().set_setting(f"consent_doc_{C['sha256']}", json.dumps(C, ensure_ascii=False))  # a string: tables are nested lists
    t = now_iso()
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "").split(",")[0].strip()
    R().save_consent(u["id"], {"uid": u["id"], "role": u["role"], "name": name, "items": C["items"], "version": C["version"],
                               "sha256": C["sha256"], "ethics_no": ETHICS_NO, "signed_at": t, "ip": ip,
                               "user_agent": request.headers.get("user-agent", "")[:300]})
    R().update_user(u["id"], consent_at=t, consent_version=C["version"])
    R().audit(u["id"], u["role"], "consent", u["id"], {"version": C["version"]})  # the name is not logged
    return back(ROLE_HOME[u["role"]], msg="同意を記録しました。同意書の控えは、マイページの下の「同意書の控え」からいつでも確認できます")



def consent_copy(request, viewer, uid):
    rec = R().get_consent(uid)
    if not rec:
        raise HTTPException(404, "同意の記録がありません")
    doc = R().get_setting(f"consent_doc_{rec['sha256']}")
    doc = json.loads(doc) if isinstance(doc, str) else (doc or consent_doc())
    return render(request, "consent_copy.html", viewer, C=doc, rec=rec)


@app.get("/consent/copy", response_class=HTMLResponse)
def consent_copy_own(request: Request):
    u = need(request, "client", "counselor", allow_noprofile=True)
    if not u.get("consent_at"):
        return RedirectResponse("/consent" if consent_required(u) else ROLE_HOME[u["role"]], status_code=303)
    return consent_copy(request, u, u["id"])


@app.get("/a/consent/{uid}", response_class=HTMLResponse)
def consent_copy_staff(request: Request, uid: str):
    u = need(request, "researcher")  # the signed form (with the name) is shown to researchers only
    R().audit(u["id"], u["role"], "view_consent", uid)
    return consent_copy(request, u, uid)


@app.post("/a/consent/{uid}/withdraw")
def consent_withdraw(request: Request, uid: str, reason: str = Form("")):
    """Record a withdrawal of consent (e.g. after receiving the 同意撤回書): the account is disabled."""
    u = need(request, "researcher")
    rec = R().get_consent(uid)
    if not rec or not reason.strip():
        return back(f"/a/consent/{uid}", err="理由（同意撤回書の受領日など）を入力してください")
    t = now_iso()
    R().save_consent(uid, dict(rec, withdrawn_at=t, withdraw_reason=reason.strip()[:200], withdrawn_by=u["id"]))
    R().update_user(uid, consent_withdrawn_at=t, active=False)
    R().audit(u["id"], u["role"], "consent_withdraw", uid, {"reason": reason.strip()[:200]})
    return back(f"/a/consent/{uid}", msg="同意の撤回を記録し、アカウントを無効にしました。データの削除・公開対象からの除外は、研究計画に沿って行ってください")


@app.get("/a/consents.csv")
def consent_csv(request: Request):
    """All signed consents (with names) for transfer to the lab server: researchers only."""
    u = need(request, "researcher")
    rows = [[c["uid"], ROLE_LABEL.get(c.get("role"), ""), c.get("name", ""), c.get("signed_at", ""), c.get("version", ""),
             c.get("sha256", ""), c.get("withdrawn_at") or "", c.get("withdraw_reason") or ""] for c in R().list_consents()]
    R().audit(u["id"], u["role"], "download_consents", "all", {"rows": len(rows)})
    data = _csv(rows, ["ID", "役割", "氏名", "同意日時", "同意書の版", "文書のハッシュ", "撤回日時", "撤回の理由"])
    return Response(data.encode(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="consents_{now().strftime("%Y%m%d_%H%M")}.csv"', "Cache-Control": "no-store"})


# ---------------------------------------------------------------- user guides (public: participants read them before logging in)
@app.get("/guide", response_class=HTMLResponse)
def guide_index(request: Request):
    u = current_user(request)
    if u and u["role"] in ("client", "counselor"):
        return RedirectResponse(f"/guide/{u['role']}", status_code=303)
    return render(request, "guide_index.html", u, contact=SUPPORT_CONTACT)


@app.get("/guide/{role}", response_class=HTMLResponse)
def guide(request: Request, role: str):
    """Participant guides are public; the operations manual (staff) needs a staff login."""
    if role not in ("client", "counselor", "staff"):
        raise HTTPException(404)
    u = need(request, *STAFF_ROLES) if role == "staff" else current_user(request)
    from .schedule import end_date
    return render(request, f"guide_{role}.html", u, contact=SUPPORT_CONTACT, cap=COUNSELOR_MAX_CLIENTS, end=end_date(),
                  block=SESSION_BLOCK_MIN, deadline=DEADLINE_HOURS, topic_cap=SCENARIO_TOPIC_CAP,
                  base=str(request.base_url).rstrip("/"), gap_lo=SESSION_GAP_DAYS[0], gap_hi=SESSION_GAP_DAYS[1],
                  auto_done=AUTO_DONE_MIN, remind_min=CALL_REMIND_MIN, target_min=CALL_TARGET_MIN, recap_sec=RECAP_GATE_SEC,
                  tp_min=TP_MIN_MIN)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    u = current_user(request)
    nxt = safe_next(request.query_params.get("next", ""))
    if u:
        return RedirectResponse(nxt or ROLE_HOME[u["role"]], status_code=303)
    return render(request, "login.html", uid=request.query_params.get("uid", ""), next=nxt,
                  help=request.query_params.get("help") == "1")


def _login_err(msg, uid="", nxt=""):
    q = "&".join(x for x in (f"uid={quote(uid)}" if uid else "", f"next={quote(safe_next(nxt))}" if safe_next(nxt) else "") if x)
    return back("/" + (f"?{q}" if q else ""), err=msg)


@app.post("/login")
def login(request: Request, uid: str = Form(""), password: str = Form(""), next: str = Form("")):
    err = lambda m, uid_="": _login_err(m, uid_, next)  # noqa: E731
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    recent = [t for t in _fails[ip] if t > time.time() - 600]
    _fails[ip] = recent
    if len(recent) >= 30:
        return err("ログインの失敗が多すぎます。10分ほどしてから再度お試しください")
    uid = unicodedata.normalize("NFKC", uid).strip().upper()
    password = unicodedata.normalize("NFKC", password).strip()
    u = R().get_user(uid) if re.fullmatch(r"[A-Z0-9_-]{1,32}", uid) else None
    locked = parse_dt(u.get("locked_until")) if u else None
    if locked and locked > now():
        return err(f"ログインに続けて失敗したため、このIDは {LOCK_MINUTES} 分間ロックされています。しばらくしてからお試しください", uid)
    if not u or not u.get("active") or not check_password(password, u.get("pw_hash")):
        _fails[ip].append(time.time())
        if u:
            failed = int(u.get("failed") or 0) + 1
            if failed >= LOCK_AFTER:
                R().update_user(uid, failed=0, locked_until=(now() + timedelta(minutes=LOCK_MINUTES)).isoformat(timespec="seconds"))
                R().audit(uid, u["role"], "login_locked", uid, {"ip": ip})
            else:
                R().update_user(uid, failed=failed)
        return err("ID またはパスワードが正しくありません", uid)
    t = now_iso()
    R().update_user(uid, failed=0, locked_until=None, last_login_at=t, last_seen_at=t)
    R().audit(u["id"], u["role"], "login", "", {"ip": ip})
    return login_response(u, next)


@app.get("/t/{token}")
def old_link_login(token: str):
    return back("/", err="ログイン方法が変わりました。お知らせした ID とパスワードでログインしてください")


@app.get("/logout")
def logout():
    r = RedirectResponse("/", status_code=303)
    r.delete_cookie(COOKIE_NAME)
    return r


# ---------------------------------------------------------------- shared session logic
def get_session(user, sid):
    s = R().get_session(sid)
    if not s:
        raise HTTPException(404, "セッションが見つかりません")
    if user["role"] == "client" and s["client_id"] != user["id"]:
        raise HTTPException(403, "このセッションにはアクセスできません")
    if user["role"] == "counselor" and s["counselor_id"] != user["id"]:
        raise HTTPException(403, "このセッションにはアクセスできません")
    return s


def form_open(s):
    """② / ③ open only once the session has really taken place (2026-11-25): the call clock ran for AUTO_DONE_MIN
    minutes (so they can be answered right after the call, while ① is being prepared), the session is 実施済み, or ①
    has been opened. A call that broke off after a few minutes opens nothing."""
    if s.get("status") in ("absent", "cancelled"):
        return False
    if s.get("status") == "done" or s.get("proc_status") == "ready":
        return True
    a, b = parse_dt(s.get("call_started_at")), parse_dt(s.get("call_seen_at"))
    return bool(a and b and b - a >= timedelta(minutes=AUTO_DONE_MIN))


def tp_state(s):
    """① state for display: absent / waiting / open / done"""
    if s.get("status") in ("absent", "cancelled"):
        return "absent"
    if s.get("proc_status") != "ready" or not form_open(s):
        return "waiting"
    if s.get("tp_done_at"):
        return "done"
    return "open"


def overdue(s):
    due = parse_dt(s.get("due_at"))
    return bool(due and not s.get("tp_done_at") and now() > due and s.get("proc_status") == "ready")


def prev_session(s, by_id=None):
    if s.get("session_no", 1) <= 1:
        return None
    pid = f"{s['case_id']}-S{s['session_no'] - 1}"
    return by_id.get(pid) if by_id is not None and pid in by_id else R().get_session(pid)


def held(x):
    """The session is over (done, or will not take place): the next one may start."""
    return (x or {}).get("status") in ("done", "absent", "cancelled")


def call_block(s, prev="?", by_id=None):
    """Why the room of this session cannot be entered now ('' = it can). Once the dates are set, each session's room
    is open at any time (so the pair can adjust the start), in order: session 2 after session 1 is over, etc."""
    if not live.enabled():
        return "オンライン通話は使えません"
    if s.get("status") != "scheduled":
        return f"このセッションは「{STATUS_LABEL.get(s.get('status'), '')}」です"
    if not s.get("scheduled_at"):
        return "日程が決まると入室できます"
    prev = prev_session(s, by_id) if prev == "?" else prev
    if prev and not held(prev):
        return f"セッション{prev['session_no']}が終わると入室できます"
    return ""


def call_open(s, by_id=None):
    return not call_block(s, by_id=by_id)


def session_view(s, stats=None, by_id=None):
    if stats is None:
        st = repo.session_counts(R().list_points(s["id"]))
        for role in ("client", "counselor"):
            f = R().get_form(s["id"], role)
            st["form_" + role] = "done" if f and f.get("submitted_at") else ("draft" if f else "todo")
    else:
        st = stats.get(s["id"], {})
    nf, ns = st.get("n_fixed", 0), st.get("n_self", 0)
    return dict(s=s, form_client=st.get("form_client", "todo"), form_counselor=st.get("form_counselor", "todo"),
                form_open=form_open(s), tp=tp_state(s), n_fixed=nf, n_self=ns, n_points=nf + ns,
                n_rated=st.get("n_rated", 0), overdue=overdue(s), call_block=call_block(s, by_id=by_id),
                call_open=not call_block(s, by_id=by_id))


# ---------------------------------------------------------------- client / counselor home
@app.get("/c", response_class=HTMLResponse)
def client_home(request: Request):
    u = need(request, "client")
    claims, _, is_open = scenario_state()
    case = client_case(u["id"])
    av = u.get("availability") or {}
    for x in R().list_sessions(client_id=u["id"]):  # backstop when no browser reported the end of the call
        ensure_live_processing(x, min_age_min=90)
    mine = R().list_sessions(client_id=u["id"])
    by_id = {x["id"]: x for x in mine}
    views = [session_view(s, by_id=by_id) for s in mine]
    for v in views:
        v["recap"] = recap_ready(v["s"], by_id)
    return render(request, "client_home.html", u, sessions=views,
                  my_scenario=scenarios.get(scenarios.claim_of(claims, u["id"])), scenario_open=is_open,
                  sc_pending=scenario_update(u, claims)[1],
                  case=case, weekly=plan_label(case, mine), av_hours=schedule.hours(av.get("slots")),
                  n_unread=unread(u, case["id"]) if case and messages_on() else 0, base=str(request.base_url).rstrip("/"))


@app.get("/k", response_class=HTMLResponse)
def counselor_home(request: Request):
    u = need(request, "counselor")
    cases = defaultdict(list)
    # backstop when no browser reported the end of the call (2026-12-05, same as the client home): counsellors open
    # this page after the call to fill in ③, so a recording whose job gave up is picked up again
    for x in R().list_sessions(counselor_id=u["id"]):
        ensure_live_processing(x, min_age_min=90)
    mine = R().list_sessions(counselor_id=u["id"])
    by_id = {x["id"]: x for x in mine}
    for s in mine:
        cases[s["case_id"]].append({**session_view(s, by_id=by_id), "recap": recap_ready(s, by_id)})
    kpred_rows = []   # ④ for this counsellor's own session 1 sessions only (shown while the switch is on)
    if kpred_on():
        for s in sorted(mine, key=lambda x: x["case_id"]):
            st = kpred_status(s)
            if st != "none":
                kpred_rows.append({"s": s, "state": st, "n": kpred_progress(s) if st == "draft" else 0})
    info = {}
    for c in counselor_cases(u["id"]):
        ss = [x for x in mine if x["case_id"] == c["id"]]
        info[c["id"]] = {"weekly": plan_label(c, ss), "unread": unread(u, c["id"]) if messages_on() else 0,
                         "locked": case_locked(c["id"], ss), "dated": any(x.get("scheduled_at") for x in ss),
                         "editable": any(not session_started(x) for x in ss)}
    return render(request, "counselor_home.html", u, cases=dict(cases), info=info, cap=COUNSELOR_MAX_CLIENTS,
                  base=str(request.base_url).rstrip("/"), kpred_rows=kpred_rows)


# ---------------------------------------------------------------- scenario selection (clients)
def scenario_state():
    """(claims, caps per topic, open?) — claims: {no: {client_id, topic, at}}"""
    r = R()
    return (r.get_setting("scenario_claims", {}) or {}, scenarios.caps(r.get_setting("scenario_caps", {})),
            r.get_setting("scenario_open", True))


def link_scenario_to_cases(client_id, no):
    """Write the chosen scenario number into the client's cases that do not have one yet."""
    for c in R().list_cases():
        if c.get("client_id") == client_id and not c.get("scenario_no"):
            R().update_case(c["id"], scenario_no=no)


@app.get("/c/scenario", response_class=HTMLResponse)
def client_scenarios(request: Request):
    u = need(request, "client")
    claims, caps, is_open = scenario_state()
    mine = scenarios.claim_of(claims, u["id"])
    if mine:
        revised, pending = scenario_update(u, claims)
        return render(request, "scenario_mine.html", u, sc=scenarios.get(mine), rules=scenarios.common_rules(),
                      at=claims[mine].get("at"), revised=revised, pending=pending)
    counts, why = scenarios.availability(claims, caps)
    gender = (u.get("profile") or {}).get("gender", "")
    rows = [dict({k: sc[k] for k in scenarios.LIST_FIELDS}, decade=scenarios.decade(sc), label=sc.get("topic_label") or sc["topic"],
                 why=why[sc["no"]])
            for sc in scenarios.all_scenarios() if scenarios.plays_as(sc, gender)]
    return render(request, "scenario_list.html", u, rows=rows, counts=counts, caps=caps, is_open=is_open, my_gender=gender,
                  topics=scenarios.topics(), decades=scenarios.DECADES, rules=scenarios.common_rules())


@app.post("/c/scenario/ack")
def client_scenario_ack(request: Request):
    """The client confirms having read the revised scenario."""
    u = need(request, "client")
    sc, pending = scenario_update(u)
    if sc and pending:
        R().update_user(u["id"], scenario_ack=sc["updated_at"])
        R().audit(u["id"], u["role"], "scenario_ack", sc["no"], {"updated_at": sc["updated_at"]})
    return back("/c/scenario", msg="ありがとうございます。更新されたシナリオでセッションに参加してください")


@app.get("/c/scenario/{no}", response_class=HTMLResponse)
def client_scenario_detail(request: Request, no: str):
    u = need(request, "client")
    sc = scenarios.get(no)
    if not sc:
        raise HTTPException(404)
    claims, caps, is_open = scenario_state()
    if scenarios.claim_of(claims, u["id"]):
        return back("/c/scenario")
    counts, why = scenarios.availability(claims, caps)
    return render(request, "scenario_detail.html", u, sc=sc, why=why[sc["no"]], is_open=is_open,
                  n_topic=counts.get(sc["topic"], 0), cap=caps.get(sc["topic"]))


@app.post("/api/scenario/{no}/claim")
def client_scenario_claim(request: Request, no: str):
    u = need(request, "client")
    sc = scenarios.get(no)
    if not sc:
        return jerr("シナリオが見つかりません", 404)
    if not scenarios.plays_as(sc, (u.get("profile") or {}).get("gender", "")):
        return jerr("このシナリオは、参加者アンケートで回答した性別では選べません", 409)
    r = R()
    caps = scenarios.caps(r.get_setting("scenario_caps", {}))
    if not r.get_setting("scenario_open", True):
        return jerr("現在、シナリオは選べません", 409)

    def take(claims):
        claims = claims or {}
        if scenarios.claim_of(claims, u["id"]):
            raise ValueError("すでにシナリオを選んでいます")
        if sc["no"] in claims:
            raise ValueError("このシナリオは、ほかの方が先に選びました。別のシナリオを選んでください")
        n = sum(1 for c in claims.values() if c.get("topic") == sc["topic"])
        if n >= caps.get(sc["topic"], 0):
            raise ValueError(f"「{sc['topic']}」は定員に達しました。別の話題のシナリオを選んでください")
        claims[sc["no"]] = {"client_id": u["id"], "topic": sc["topic"], "at": now_iso()}
        return claims

    try:
        r.update_setting("scenario_claims", take, {})
    except ValueError as e:
        return jerr(str(e), 409)
    link_scenario_to_cases(u["id"], sc["no"])
    r.audit(u["id"], u["role"], "scenario_claim", sc["no"], {"topic": sc["topic"]})
    return {"ok": True}


@app.get("/s/scenarios", response_class=HTMLResponse)
def staff_scenarios(request: Request):
    u = need(request, "vendor", "researcher")
    claims, caps, is_open = scenario_state()
    counts, why = scenarios.availability(claims, caps)
    avail = {t: 0 for t in scenarios.topics()}  # scenarios of each topic nobody has chosen yet
    for sc in scenarios.all_scenarios():
        avail[sc["topic"]] += sc["no"] not in claims
    taken = sorted(({"no": no, **c, "sc": scenarios.get(no)} for no, c in claims.items()), key=lambda x: x["at"])
    clients = [x for x in R().list_users() if x["role"] == "client" and x.get("active", True) and not is_test(x["id"])]
    waiting = [x["id"] for x in clients if not scenarios.claim_of(claims, x["id"])]
    return render(request, "staff_scenarios.html", u, topics=scenarios.topics(), counts=counts, caps=caps, avail=avail,
                  is_open=is_open, taken=taken, waiting=waiting, n_clients=len(clients))


@app.get("/s/scenario/{no}", response_class=HTMLResponse)
def staff_scenario_sheet(request: Request, no: str):
    u = need(request, "vendor", "researcher")
    sc = scenarios.get(no)
    if not sc:
        raise HTTPException(404)
    claims = R().get_setting("scenario_claims", {}) or {}
    return render(request, "scenario_staff_view.html", u, sc=sc, claim=claims.get(sc["no"]))


@app.post("/a/scenarios/settings")
async def admin_scenario_settings(request: Request):
    u = need(request, *STAFF_ROLES)
    form = await request.form()
    caps = {}
    for i, t in enumerate(scenarios.topics()):
        v = str(form.get(f"cap{i}", "")).strip()
        if not v.isdigit() or int(v) > 999:
            return back("/s/scenarios", err=f"「{t}」の上限は 0 以上の整数で入力してください")
        caps[t] = int(v)
    R().set_setting("scenario_caps", caps)
    R().set_setting("scenario_open", form.get("open") == "1")
    R().audit(u["id"], u["role"], "scenario_settings", "", {"caps": caps, "open": form.get("open") == "1"})
    return back("/s/scenarios", msg="設定を保存しました")


@app.post("/a/scenarios/{no}/release")
def admin_scenario_release(request: Request, no: str, reason: str = Form("")):
    u = need(request, *STAFF_ROLES)
    if not reason.strip():
        return back("/s/scenarios", err="取り消す理由を入力してください")
    released = {}

    def drop(claims):
        claims = claims or {}
        if no not in claims:
            raise ValueError("このシナリオは選ばれていません")
        released.clear(); released.update(claims.pop(no))
        return claims

    try:
        R().update_setting("scenario_claims", drop, {})
    except ValueError as e:
        return back("/s/scenarios", err=str(e))
    for c in R().list_cases():  # clear the number on the client's cases if it came from this choice
        if c.get("client_id") == released.get("client_id") and c.get("scenario_no") == no:
            R().update_case(c["id"], scenario_no="")
    R().audit(u["id"], u["role"], "scenario_release", no, {"client": released.get("client_id"), "reason": reason.strip()})
    return back("/s/scenarios", msg=f"No.{no}（{released.get('client_id')}）の選択を取り消しました。この人は選び直せます")


# ---------------------------------------------------------------- weekly availability, matching, messages
def client_case(client_id):
    return next((c for c in R().list_cases() if c.get("client_id") == client_id), None)


def counselor_cases(counselor_id):
    return [c for c in R().list_cases() if c.get("counselor_id") == counselor_id]


def case_sessions(case_id):
    out = [R().get_session(f"{case_id}-S{n}") for n in (1, 2, 3)]
    return [x for x in out if x]


def session_started(x):
    """Recorded, or no longer planned: its date can no longer be changed by the counselor."""
    return x.get("status") != "scheduled" or bool(x.get("live_segments")) or x.get("proc_status") not in (None, "none")


def case_locked(case_id, sessions=None):
    """True once any session of the case has taken place (then the counselor cannot give up the case)."""
    return any(session_started(x) for x in (sessions if sessions is not None else case_sessions(case_id)))


def weekly_label(case):
    w = (case or {}).get("weekly")
    return schedule.label(w["weekday"], w["time"]) if w else ""


def plan_label(case, sessions=None):
    """「毎週火曜 19:00〜」while the three sessions follow the weekly pattern, otherwise the dates themselves."""
    if not case:
        return ""
    ss = sorted(sessions if sessions is not None else case_sessions(case["id"]), key=lambda x: x["session_no"])
    ts = [parse_dt(x.get("scheduled_at")) for x in ss]
    if not any(ts):
        return ""
    w = case.get("weekly")
    if w and all(t and t.weekday() == w["weekday"] and t.strftime("%H:%M") == w["time"] for t in ts) and \
            all((b - a).days == 7 for a, b in zip(ts, ts[1:])):
        return schedule.label(w["weekday"], w["time"])
    return "・".join(f"{fmt_dt(t)}" if t else "未定" for t in ts)


def unread(user, case_id, msgs=None):
    seen = (user.get("msg_seen") or {}).get(case_id, 0)
    msgs = R().list_messages(case_id) if msgs is None else msgs
    return sum(1 for m in msgs if m.get("from") != user["id"] and m.get("ts", 0) > seen)


def scenario_update(u, claims=None):
    """(scenario, pending) for a client whose chosen scenario was revised after they chose it; pending = they have not
    yet pressed 「確認しました」 for this revision. (None, False) when nothing changed for them."""
    claims = (R().get_setting("scenario_claims", {}) or {}) if claims is None else claims
    no = scenarios.claim_of(claims, u["id"])
    sc = scenarios.get(no)
    if not sc or not sc.get("updated_at"):
        return None, False
    chosen = parse_dt((claims.get(no) or {}).get("at"))
    if chosen and chosen >= parse_dt(sc["updated_at"]):  # chose it after the revision: read the new text already
        return None, False
    return sc, u.get("scenario_ack") != sc["updated_at"]


def scenario_brief(client_id, claims=None):
    claims = R().get_setting("scenario_claims", {}) if claims is None else claims
    sc = scenarios.get(scenarios.claim_of(claims or {}, client_id))
    # display only: "topic" is the readable label (topic_label overrides the category name, e.g. No.068)
    return {"age_band": sc["age_band"], "topic": sc.get("topic_label") or sc["topic"], "age": sc["age"]} if sc else None


def conflicts(counselor_id, times, skip_case=None):
    """Sessions of this counselor's other cases that start less than SESSION_BLOCK_MIN from one of the new times."""
    clash = []
    for c in counselor_cases(counselor_id):
        if c["id"] == skip_case:
            continue
        for x in case_sessions(c["id"]):
            t = parse_dt(x.get("scheduled_at"))
            if t and x.get("status") == "scheduled" and any(abs((t - n).total_seconds()) < SESSION_BLOCK_MIN * 60 for n in times):
                clash.append(f"{c['client_id']} のセッション{x['session_no']}（{fmt_dt(t)}）")
    return clash


def parse_weekly(weekday, time_, first):
    """Validate the counselor's choice; returns (weekday, 'HH:MM', [3 datetimes]) or raises ValueError."""
    try:
        d = int(weekday)
        first_d = parse_dt(first + "T00:00").date()
    except Exception:
        raise ValueError("曜日・開始時刻・初回の日付を選んでください")
    if not 0 <= d <= 6 or time_ not in schedule.times():
        raise ValueError("曜日・開始時刻を選んでください")
    if first_d.weekday() != d:
        raise ValueError("初回の日付が曜日と合っていません")
    if first_d <= now().date():  # no same-day first sessions (2026-11-23): the client needs time to notice the date
        raise ValueError("当日の日程は選べません。初回は明日以降の日付を選んでください")
    times = schedule.session_times(first_d, time_)
    if times[0] <= now():
        raise ValueError("初回の日時が過ぎています")
    end = schedule.end_date()
    if end and times[2].date() > end:
        raise ValueError(f"3回目が実施期間（{end.month}月{end.day}日まで）に収まる日付を選んでください")
    return d, time_, times


def set_case_times(case_id, d, time_, times, actor):
    for x, t in zip(case_sessions(case_id), times):
        R().update_session(x["id"], scheduled_at=t.isoformat(timespec="seconds"))
    R().update_case(case_id, weekly={"weekday": d, "time": time_, "first": times[0].date().isoformat()},
                    fixed_at=now_iso())
    dates = "、".join(f"{t.month}/{t.day}" for t in times)
    R().add_message(case_id, actor["id"], "system", f"日程が決まりました：{schedule.label(d, time_)}（{dates}）")


@app.get("/c/availability", response_class=HTMLResponse)
def client_availability(request: Request):
    u = need(request, "client")
    av = u.get("availability") or {}
    case = client_case(u["id"])
    return render(request, "availability.html", u, days=schedule.DAYS, times=schedule.times(), slots=av.get("slots", []),
                  note=av.get("note", ""), at=av.get("at"), case=case, weekly=plan_label(case),
                  block=SESSION_BLOCK_MIN)


@app.post("/api/availability")
async def client_availability_save(request: Request):
    u = need(request, "client")
    body = await request.json()
    slots = schedule.clean(body.get("slots"))
    note = str(body.get("note") or "").strip()[:500]
    prev = u.get("availability") or {}
    # since: when the client first registered their time (kept on later edits; used to order the counselors' list)
    since = prev.get("since") or (prev.get("at") if prev.get("slots") else None) or (now_iso() if slots else None)
    R().update_user(u["id"], availability={"slots": slots, "note": note, "at": now_iso(), "since": since})
    R().audit(u["id"], u["role"], "availability", u["id"], {"slots": len(slots)})
    return {"ok": True, "hours": schedule.hours(slots), "starts": len(schedule.valid_starts(slots))}


def claim_block(client, counselor_of_client, me):
    """Why this client cannot be claimed by counselor `me` ('' when they can)."""
    if is_test(client["id"]) != is_test(me):  # test accounts (TC/TK) are paired only with each other
        return "テスト用のアカウント"
    if counselor_of_client:
        return "担当中（あなた）" if counselor_of_client == me else "ほかのカウンセラーが担当"
    if not (client.get("availability") or {}).get("slots"):
        return "参加できる時間が未登録"
    return ""


@app.get("/k/clients", response_class=HTMLResponse)
def counselor_clients(request: Request):
    u = need(request, "counselor")
    taken = {c["client_id"]: c["counselor_id"] for c in R().list_cases()}
    claims = R().get_setting("scenario_claims", {}) or {}
    busy = [t for c in counselor_cases(u["id"]) for x in case_sessions(c["id"])
            if x.get("status") == "scheduled" and (t := parse_dt(x.get("scheduled_at")))]
    def clash(ts):  # would clash with one of this counselor's own sessions
        return any(abs((b - n).total_seconds()) < SESSION_BLOCK_MIN * 60 for b in busy for n in ts)
    today = now().date()
    rows, others = [], []
    for x in R().list_users():
        if x["role"] != "client" or not x.get("active", True) or is_test(x["id"]) != is_test(u["id"]):
            continue
        av = x.get("availability") or {}
        why = claim_block(x, taken.get(x["id"]), u["id"])
        if why:
            others.append({"id": x["id"], "why": why})
            continue
        ts = schedule.earliest(av["slots"], skip=clash)
        since = parse_dt(av.get("since") or av.get("at"))
        since = since.astimezone(JST) if since else None
        rows.append({"id": x["id"], "sc": scenario_brief(x["id"], claims), "ranges": schedule.ranges(av["slots"]),
                     "hours": schedule.hours(av["slots"]), "starts": len(schedule.valid_starts(av["slots"])),
                     "note": av.get("note", ""), "at": av.get("at"), "first": ts[0] if ts else None,
                     "third": ts[2] if ts else None, "since": since,
                     "wait": (today - since.date()).days if since else None})
    # earliest first session first; on the same day, whoever registered their time first
    rows.sort(key=lambda r: (r["first"].date() if r["first"] else date.max, r["since"].isoformat() if r["since"] else "~"))
    mine = counselor_cases(u["id"])
    return render(request, "k_clients.html", u, rows=rows, others=others, days=schedule.DAYS, n_mine=len(mine),
                  cap=COUNSELOR_MAX_CLIENTS)


def pick_page(request, u, client, case=None):
    av = client.get("availability") or {}
    slots = av.get("slots", [])
    mine = []
    for c in counselor_cases(u["id"]):
        if case and c["id"] == case["id"]:
            continue
        mine.append({"client": c["client_id"], "weekly": weekly_label(c) or "日程未定",
                     "slots": schedule.slot_id(c["weekly"]["weekday"], c["weekly"]["time"]) if c.get("weekly") else ""})
    starts = [schedule.slot_id(d, t) for d, t in schedule.valid_starts(slots)]
    dates = {d: [x.isoformat() for x in schedule.next_dates(d)] for d in range(7)}
    return render(request, "k_pick.html", u, client=client, sc=scenario_brief(client["id"]), slots=slots, starts=starts,
                  note=av.get("note", ""), days=schedule.DAYS, times=schedule.times(), dates=dates, mine=mine,
                  case=case, weekly=(case or {}).get("weekly"), block=SESSION_BLOCK_MIN, end=schedule.end_date(),
                  n_mine=len(counselor_cases(u["id"])), cap=COUNSELOR_MAX_CLIENTS)


@app.get("/k/clients/{uid}", response_class=HTMLResponse)
def counselor_client_detail(request: Request, uid: str):
    u = need(request, "counselor")
    client = R().get_user(uid)
    if not client or client["role"] != "client":
        raise HTTPException(404)
    case = client_case(uid)
    if case:
        if case.get("counselor_id") == u["id"]:
            return back(f"/k/case/{case['id']}/schedule")
        return back("/k/clients", err=f"{uid} は、ほかのカウンセラーが担当しています")
    if claim_block(client, None, u["id"]):
        return back("/k/clients", err=f"{uid} はまだ参加できる時間を登録していないため、選べません")
    return pick_page(request, u, client)


@app.post("/k/clients/{uid}/pick")
def counselor_pick(request: Request, uid: str, mode: str = Form("fix"), weekday: str = Form(""), time: str = Form(""),
                   first: str = Form("")):
    u = need(request, "counselor")
    client = R().get_user(uid)
    if not client or client["role"] != "client" or not client.get("active", True):
        raise HTTPException(404)
    if claim_block(client, None, u["id"]):  # only clients who have registered their weekly time can be claimed
        return back("/k/clients", err=f"{uid} はまだ参加できる時間を登録していないため、選べません")
    times = None
    if mode == "fix":
        try:
            d, t, times = parse_weekly(weekday, time, first)
        except ValueError as e:
            return back(f"/k/clients/{uid}", err=str(e))
        clash = conflicts(u["id"], times)
        if clash:
            return back(f"/k/clients/{uid}", err="ご自身の別のセッションと重なります：" + "、".join(clash))
    lock = R().acquire_lock(f"pick_{u['id']}", 20)
    if not lock:
        return back(f"/k/clients/{uid}", err="処理中です。少し待ってからもう一度お試しください")
    try:
        if len(counselor_cases(u["id"])) >= COUNSELOR_MAX_CLIENTS:
            return back("/k", err=f"担当できるのは {COUNSELOR_MAX_CLIENTS} 人までです")
        if client_case(uid):
            return back("/k/clients", err=f"{uid} は、ほかのカウンセラーが先に担当しました")
        sc_no = scenarios.claim_of(R().get_setting("scenario_claims", {}) or {}, uid) or ""
        try:
            R().create_case(uid, uid, u["id"], sc_no, [x.isoformat(timespec="seconds") for x in times] if times else None)
        except Exception:
            return back("/k/clients", err=f"{uid} は、ほかのカウンセラーが先に担当しました")
    finally:
        R().release_lock(f"pick_{u['id']}", lock)
    R().update_case(uid, matched_at=now_iso())
    R().audit(u["id"], u["role"], "pick_client", uid, {"mode": mode})
    R().add_message(uid, u["id"], "system", f"カウンセラー {u['id']} が担当になりました。")
    if times:
        set_case_times(uid, d, t, times, u)
        return back("/k", msg=f"{uid} を担当し、{schedule.label(d, t)} に決めました")
    if messages_on():
        return back(f"/m/{uid}", msg=f"{uid} を担当しました。メッセージで日程を相談してください")
    return back("/k", msg=f"{uid} を担当しました。日程はクライエント役と相談のうえ、「日程を決める」から決めてください")


@app.get("/k/case/{cid}/schedule", response_class=HTMLResponse)
def counselor_case_schedule(request: Request, cid: str, weekly: int = 0):
    """No dates yet (or ?weekly=1 before anything took place): pick a weekly time. Otherwise: change the dates of
    the sessions that have not taken place, each 6–8 days after the previous one."""
    u = need(request, "counselor")
    case = R().get_case(cid)
    if not case or case.get("counselor_id") != u["id"]:
        raise HTTPException(404)
    ss = case_sessions(cid)
    if not any(x.get("scheduled_at") for x in ss) or (weekly and not case_locked(cid, ss)):
        return pick_page(request, u, R().get_user(case["client_id"]), case)
    rows = []
    for x in ss:
        t = parse_dt(x.get("scheduled_at"))
        rows.append({"s": x, "t": t, "date": t.date().isoformat() if t else "", "time": t.strftime("%H:%M") if t else "",
                     "fixed": session_started(x), "base": base_time(x)})
    lo, hi = SESSION_GAP_DAYS
    return render(request, "k_sessions.html", u, case=case, rows=rows, times=schedule.times(), lo=lo, hi=hi,
                  end=schedule.end_date(), can_weekly=not case_locked(cid, ss), tomorrow=(now().date() + timedelta(days=1)).isoformat(),
                  label=plan_label(case, ss))


def base_time(x):
    """When a session actually began (its first recording), else when it is planned."""
    segs = (x or {}).get("live_segments") or []
    return parse_dt(segs[0]["at"]) if segs else parse_dt((x or {}).get("scheduled_at"))


def plan_errors(sessions, new):
    """Check new start times {session_no: datetime} against the rules; returns a list of messages."""
    errs, end = [], schedule.end_date()
    for n, t in sorted(new.items()):
        if t <= now():
            errs.append(f"セッション{n}の日時が過ぎています")
        if end and t.date() > end:
            errs.append(f"セッション{n}は、実施期間（{end.month}月{end.day}日まで）に収まる日にしてください")
    seq = [(x["session_no"], new.get(x["session_no"]) or base_time(x)) for x in sorted(sessions, key=lambda x: x["session_no"])
           if x.get("status") not in ("absent", "cancelled")]
    lo, hi = SESSION_GAP_DAYS
    for (n1, a), (n2, b) in zip(seq, seq[1:]):
        if a and b and (n1 in new or n2 in new):
            gap = (b.date() - a.date()).days
            if not lo <= gap <= hi:
                errs.append(f"セッション{n2}は、セッション{n1}（{a.month}/{a.day}）の{lo}〜{hi}日後にしてください（今は{gap}日後）")
    return errs


@app.post("/k/case/{cid}/sessions")
async def counselor_case_sessions_save(request: Request, cid: str):
    u = need(request, "counselor")
    case = R().get_case(cid)
    if not case or case.get("counselor_id") != u["id"]:
        raise HTTPException(404)
    form = await request.form()
    ss = case_sessions(cid)
    new, changed = {}, {}
    for x in ss:
        if session_started(x):
            continue
        n, d, t = x["session_no"], str(form.get(f"date{x['session_no']}") or ""), str(form.get(f"time{x['session_no']}") or "")
        try:
            when = parse_dt(f"{d}T{t}")
        except ValueError:
            when = None
        if not when or t not in schedule.times():
            return back(f"/k/case/{cid}/schedule", err=f"セッション{n}の日付と開始時刻を選んでください")
        new[n] = when
        if when != parse_dt(x.get("scheduled_at")):
            changed[n] = when
    if not changed:
        return back(f"/k/case/{cid}/schedule", msg="変更はありませんでした")
    today = [n for n, t in sorted(changed.items()) if t.date() == now().date()]  # no moving a session to today
    if today:
        return back(f"/k/case/{cid}/schedule", err="当日の日時には変更できません。明日以降の日付を選んでください（"
                    + "、".join(f"セッション{n}" for n in today) + "）")
    errs = plan_errors(ss, new)
    if errs:
        return back(f"/k/case/{cid}/schedule", err="　".join(errs))
    clash = conflicts(u["id"], list(changed.values()), skip_case=cid)
    if clash:
        return back(f"/k/case/{cid}/schedule", err="ご自身の別のセッションと重なります：" + "、".join(clash))
    for n, when in changed.items():
        sid = f"{cid}-S{n}"
        old = (R().get_session(sid) or {}).get("scheduled_at")
        R().update_session(sid, scheduled_at=when.isoformat(timespec="seconds"))
        R().audit(u["id"], u["role"], "reschedule", sid, {"from": old, "to": when.isoformat(timespec="seconds")})
    text = "、".join(f"セッション{n}を {fmt_dt(t)}" for n, t in sorted(changed.items()))
    R().add_message(cid, u["id"], "system", f"日程を変更しました：{text}")
    return back("/k", msg=f"{case['client_id']} の日程を変更しました（{text}）。クライエント役にもお知らせください")


@app.post("/k/case/{cid}/schedule")
def counselor_case_schedule_save(request: Request, cid: str, weekday: str = Form(""), time: str = Form(""),
                                 first: str = Form("")):
    u = need(request, "counselor")
    case = R().get_case(cid)
    if not case or case.get("counselor_id") != u["id"]:
        raise HTTPException(404)
    if case_locked(cid):
        return back(f"/k/case/{cid}/schedule", err="セッションが始まっているため、回ごとの日程の変更をお使いください")
    try:
        d, t, times = parse_weekly(weekday, time, first)
    except ValueError as e:
        return back(f"/k/case/{cid}/schedule", err=str(e))
    clash = conflicts(u["id"], times, skip_case=cid)
    if clash:
        return back(f"/k/case/{cid}/schedule", err="ご自身の別のセッションと重なります：" + "、".join(clash))
    set_case_times(cid, d, t, times, u)
    R().audit(u["id"], u["role"], "set_weekly", cid, {"weekday": d, "time": t, "first": times[0].date().isoformat()})
    return back("/k", msg=f"{case['client_id']} の日程を {schedule.label(d, t)} に決めました")


@app.post("/k/case/{cid}/release")
def counselor_case_release(request: Request, cid: str):
    u = need(request, "counselor")
    case = R().get_case(cid)
    if not case or case.get("counselor_id") != u["id"]:
        raise HTTPException(404)
    if case_locked(cid) or any(R().get_form(x["id"], r) for x in case_sessions(cid) for r in ("client", "counselor")):
        return back("/k", err="セッションが始まっているため、担当を外せません。運営にご連絡ください")
    R().delete_case(cid)
    R().delete_messages(cid)
    R().audit(u["id"], u["role"], "release_client", cid, {"client": case["client_id"]})
    return back("/k", msg=f"{case['client_id']} の担当を外しました")


def message_case(u, cid):
    case = R().get_case(cid)
    if not case:
        raise HTTPException(404)
    if u["role"] == "client" and case.get("client_id") != u["id"]:
        raise HTTPException(403)
    if u["role"] == "counselor" and case.get("counselor_id") != u["id"]:
        raise HTTPException(403)
    return case


def message_payload(u, case, msgs):
    return [{"id": m["id"], "mine": m.get("from") == u["id"], "from": m.get("from"), "role": m.get("role"),
             "text": m.get("text", ""), "at": fmt_dt(m.get("at")), "ts": m.get("ts", 0)} for m in msgs]


@app.get("/m/{cid}", response_class=HTMLResponse)
def messages_page(request: Request, cid: str):
    u = need(request, "client", "counselor", "vendor", "researcher")
    if not messages_on():
        return RedirectResponse(ROLE_HOME[u["role"]], status_code=303)
    case = message_case(u, cid)
    msgs = R().list_messages(cid)
    if u["role"] in ("client", "counselor") and msgs:
        R().update_user(u["id"], msg_seen=dict(u.get("msg_seen") or {}, **{cid: max(m.get("ts", 0) for m in msgs)}))
    other = case["counselor_id"] if u["role"] == "client" else case["client_id"]
    return render(request, "messages.html", u, case=case, msgs=message_payload(u, case, msgs), other=other,
                  can_send=u["role"] in ("client", "counselor"), weekly=weekly_label(case), max_chars=MESSAGE_MAX_CHARS,
                  home=ROLE_HOME[u["role"]])


@app.get("/api/m/{cid}")
def messages_api(request: Request, cid: str):
    u = need(request, "client", "counselor", "vendor", "researcher")
    if not messages_on():
        return jerr("メッセージは使われていません", 404)
    case = message_case(u, cid)
    msgs = R().list_messages(cid)
    if u["role"] in ("client", "counselor") and msgs and unread(u, cid, msgs):
        R().update_user(u["id"], msg_seen=dict(u.get("msg_seen") or {}, **{cid: max(m.get("ts", 0) for m in msgs)}))
    return {"ok": True, "msgs": message_payload(u, case, msgs)}


@app.post("/api/m/{cid}")
async def messages_send(request: Request, cid: str):
    u = need(request, "client", "counselor")
    if not messages_on():
        return jerr("メッセージは使われていません", 404)
    message_case(u, cid)
    text = str((await request.json()).get("text") or "").strip()
    if not text:
        return jerr("メッセージを入力してください")
    if len(text) > MESSAGE_MAX_CHARS:
        return jerr(f"{MESSAGE_MAX_CHARS}字以内で入力してください")
    m = R().add_message(cid, u["id"], u["role"], text)
    R().update_user(u["id"], msg_seen=dict(u.get("msg_seen") or {}, **{cid: m["ts"]}))
    return {"ok": True}


@app.get("/s/matching", response_class=HTMLResponse)
def staff_matching(request: Request):
    u = need(request, "vendor", "researcher")
    cases = {c["client_id"]: c for c in R().list_cases()}
    claims = R().get_setting("scenario_claims", {}) or {}
    users = R().list_users()
    by_case = defaultdict(list)
    for x in R().list_sessions():
        by_case[x["case_id"]].append(x)
    rows = []
    for x in users:
        if x["role"] != "client" or not x.get("active", True):
            continue
        av = (x.get("availability") or {})
        c = cases.get(x["id"])
        msgs = R().list_messages(c["id"]) if c and messages_on() else []
        since = parse_dt(av.get("since") or av.get("at")) if av.get("slots") else None
        seen = last_access(x)
        matched = parse_dt(c.get("matched_at") or c.get("created_at")) if c and (c.get("matched_at") or c.get("created_at")) else None
        rows.append({"id": x["id"], "sc": scenario_brief(x["id"], claims), "hours": schedule.hours(av.get("slots")),
                     "seen": seen, "unseen": bool(matched and (not seen or seen < matched)),
                     "sc_pending": scenario_update(x, claims)[1],
                     "locked": case_locked(c["id"], by_case.get(c["id"], [])) if c else False,
                     "av_at": av.get("at"), "wait": (now().date() - since.astimezone(JST).date()).days if since and not c else None, "case": c, "weekly": plan_label(c, by_case.get(c["id"], [])) if c else "",
                     "n_msgs": len(msgs), "last_msg": msgs[-1]["at"] if msgs else None, "dc": x.get("device_check")})
    counselors = [{"id": x["id"], "n": sum(1 for c in cases.values() if c.get("counselor_id") == x["id"])}
                  for x in users if x["role"] == "counselor" and x.get("active", True)]
    return render(request, "staff_matching.html", u, rows=rows, counselors=counselors, cap=COUNSELOR_MAX_CLIENTS)


# ---------------------------------------------------------------- ② / ③ forms
def load_form(sid, role):
    f = R().get_form(sid, role)
    return (f["data"] if f else {}), (f.get("submitted_at") if f else None)


@app.get("/c/s/{sid}/form", response_class=HTMLResponse)
def client_form(request: Request, sid: str):
    u = need(request, "client")
    s = get_session(u, sid)
    if not form_open(s):
        return back("/c", err="このアンケートはまだ回答できません")
    data, submitted = load_form(sid, "client")
    return render(request, "form_client.html", u, s=s, data=data, submitted=submitted,
                  form=items.items_for(items.CLIENT_FORM, s["session_no"]))


@app.get("/k/s/{sid}/form", response_class=HTMLResponse)
def counselor_form(request: Request, sid: str):
    u = need(request, "counselor")
    s = get_session(u, sid)
    if not form_open(s):
        return back("/k", err="この記入フォームはまだ開いていません")
    data, submitted = load_form(sid, "counselor")
    prev = []  # own earlier records for this case (allowed by the protocol)
    for n in range(1, s["session_no"]):
        d, sub = load_form(f"{s['case_id']}-S{n}", "counselor")
        if d:
            prev.append({"session_no": n, "data": d, "submitted": sub})
    return render(request, "form_counselor.html", u, s=s, data=data, submitted=submitted, prev=prev,
                  form=items.items_for(items.COUNSELOR_FORM, s["session_no"]))


@app.post("/api/form/{sid}")
async def save_form(request: Request, sid: str):
    u = need(request, "client", "counselor")
    s = get_session(u, sid)
    role = u["role"]
    if not form_open(s):
        raise HTTPException(409, "このフォームは現在回答できません")
    _, submitted = load_form(sid, role)
    if submitted:
        raise HTTPException(409, "提出済みです。修正が必要な場合は担当者に連絡してください")
    body = await request.json()
    form = items.items_for(items.CLIENT_FORM if role == "client" else items.COUNSELOR_FORM, s["session_no"])
    data = {}
    for it in form:
        v = body.get("data", {}).get(it["key"])
        if it["type"] == "scale":
            if isinstance(v, (int, str)) and str(v).isdigit() and 0 <= int(v) <= 5:
                data[it["key"]] = int(v)
        elif isinstance(v, str):
            data[it["key"]] = v[:4000]
    sub_at = None
    if body.get("submit"):
        missing = items.validate_form(form, s["session_no"], data)
        if missing:
            return JSONResponse({"ok": False, "missing": missing}, status_code=400)
        sub_at = now_iso()
    R().save_form(sid, role, data, sub_at)
    if sub_at:
        R().audit(u["id"], role, "form_submit", sid)
        try:
            credit_form_time(s, role)  # the stretch since the last heartbeat
        except Exception:
            pass
    return {"ok": True, "saved_at": now_iso(), "submitted": bool(sub_at)}


# Time on the ② / ③ page (2026-12-06, researcher's request): same rule as ① (tp_tick) — the page sends a heartbeat
# every 30 s while it is visible and the server credits the real time since the last one (at most FORM_TICK_MAX).
# Stored per person on the session as form_time_client / form_time_counselor = {opened_at, active_sec, tick_at};
# each browser writes only its own field. Counting stops once the form is submitted (and goes on if staff reopen it).
FORM_TICK_MAX = 45


def credit_form_time(s, role, start=False):
    ft = dict(s.get(f"form_time_{role}") or {})
    t, last = now(), parse_dt(ft.get("tick_at"))
    sec = float(ft.get("active_sec") or 0)
    if last and not start:
        sec += max(0.0, min((t - last).total_seconds(), FORM_TICK_MAX))
    ft.setdefault("opened_at", t.isoformat(timespec="seconds"))
    ft.update(active_sec=round(sec, 1), tick_at=t.isoformat(timespec="seconds"))
    R().update_session(s["id"], **{f"form_time_{role}": ft})
    return ft


@app.post("/api/form/{sid}/tick")
async def form_tick(request: Request, sid: str):
    """Heartbeat from the ② / ③ page while it is visible; `start` (page opened / shown again) only sets the baseline
    (and the first opening time). The page ignores every error, so this can never get in the way of answering."""
    u = need(request, "client", "counselor")
    s = get_session(u, sid)
    role = u["role"]
    if not form_open(s) or load_form(sid, role)[1]:
        return {"ok": True, "counted": False}
    try:
        body = await request.json()
    except Exception:
        body = {}
    ft = credit_form_time(s, role, start=bool(body.get("start")))
    return {"ok": True, "counted": True, "active_sec": ft["active_sec"]}


def form_spent(s, role):
    """「ページを開いていた時間 約6分・12/05 09:52 に初めて表示」 for the staff session page (empty if not counted)."""
    ft = s.get(f"form_time_{role}") or {}
    if not ft.get("opened_at"):
        return ""
    return f"ページを開いていた時間 約{_mins(ft.get('active_sec') or 0)}・{fmt_dt(parse_dt(ft['opened_at']))} に初めて表示"


def form_cols(s):
    """Export columns: when each person first opened ② / ③ and the seconds the page was visible."""
    out = {}
    for role in ("client", "counselor"):
        ft = s.get(f"form_time_{role}") or {}
        out[f"form_{role}_opened_at"] = ft.get("opened_at") or ""
        out[f"form_{role}_active_sec"] = ft.get("active_sec") if ft.get("opened_at") else ""
    return out


# ---------------------------------------------------------------- ① time-point evaluation
# One pass through the recording: playback stops at the fixed check points (rated there), and the client
# picks + rates self-selected moments on the spot. Submit needs N_SELF self points (MIN_PER_HALF per half)
# and every point rated.
def require_tp(u, sid):
    s = get_session(u, sid)
    st = tp_state(s)
    if st in ("absent", "waiting"):
        raise HTTPException(409, "録画の準備ができていません")
    if st == "done":
        raise HTTPException(409, "提出済みです")
    return s


def min_half(s):
    """Self-chosen points required in each half. A researcher can lower it for one session (session field
    tp_min_per_half, 2026-12-11) when a half has too few counsellor turns to choose from, e.g. after a long silence."""
    v = s.get("tp_min_per_half")
    return int(v) if isinstance(v, (int, float)) and 0 <= v < MIN_PER_HALF else MIN_PER_HALF


templates.env.globals.update(min_half=min_half)


def self_status(s, points=None):
    pts = [p for p in (points if points is not None else R().list_points(s["id"])) if p["kind"] == "self"]
    half = (s.get("duration") or 0) / 2
    first = sum(1 for p in pts if p["t"] < half)
    second = len(pts) - first
    mh = min_half(s)
    ok = len(pts) == N_SELF and first >= mh and second >= mh
    return {"points": pts, "first": first, "second": second, "half": half, "ok": ok}


def rating_of(p):
    d = {k: p.get(k) for k in items.TP_KEYS}
    d.update(reasons=p.get("reasons") or [], reason_other=p.get("reason_other") or "", comment=p.get("comment") or "")
    return d


def tp_points_raw(sid):
    return [{"id": p["id"], "kind": p["kind"], "utt_idx": p["utt_idx"], "t": p["t"], "rating": rating_of(p)}
            for p in R().list_points(sid)]


def point_payload(sid):
    """Points with their dialogue context (used by the researcher's data view)."""
    turns = [x for x in R().get_utterances(sid) if not x["is_bc"]]
    pos = {x["idx"]: i for i, x in enumerate(turns)}
    out = []
    for p in tp_points_raw(sid):
        i = pos[p["utt_idx"]]
        out.append(dict(p, self=p["kind"] == "self", cur=turns[i], prev=turns[i - 1] if i > 0 else None,
                        next=turns[i + 1] if i + 1 < len(turns) else None))
    return out


@app.get("/c/s/{sid}/tp", response_class=HTMLResponse)
def tp_page(request: Request, sid: str):
    u = need(request, "client")
    s = get_session(u, sid)
    if tp_state(s) != "open":
        return back("/c", err="この評価は現在開けません")
    tp_items = {"tp": [{k: i[k] for k in ("key", "group", "label", "neg", "pos")} for i in items.TP_ITEMS],
                "scale7": items.SCALE7, "reasons": items.REASONS, "titles": items.TP_GROUP_TITLES}
    return render(request, "tp.html", u, s=s, tp_items=tp_items)


@app.get("/c/s/{sid}/select")
@app.get("/c/s/{sid}/rate")
def tp_old_urls(sid: str):
    return RedirectResponse(f"/c/s/{sid}/tp", status_code=303)


def video_url(s):
    v = s.get("media", {}).get("video")
    return storage.get().playback_url(s["id"], v["path"]) if v else None


@app.get("/api/tp/{sid}/state")
def tp_state_api(request: Request, sid: str):
    u = need(request, "client")
    s = require_tp(u, sid)
    return {"duration": s.get("duration"), "video": video_url(s), "utterances": R().get_utterances(sid),
            "points": tp_points_raw(sid), "due_at": s.get("due_at"),
            "active_sec": tp_active(s), "min_sec": TP_MIN_MIN * 60, "same_warn": TP_SAME_WARN}


TP_TICK_MAX = 45   # seconds credited per heartbeat at most (the page sends one every 30 s while it is visible)


def tp_active(s, points=None):
    """Seconds the client has spent on the ① page (2026-11-27): summed from the page's heartbeats while it is
    visible, so closing the page keeps what was counted. For ① begun before this was counted, the time between the
    first and the latest rating is credited instead (at most the minimum)."""
    if s.get("tp_active_sec") is not None:
        return float(s["tp_active_sec"])
    pts = points if points is not None else R().list_points(s["id"])
    a = [parse_dt(p.get("first_at")) for p in pts if p.get("first_at")]
    b = [parse_dt(p.get("updated_at")) for p in pts if p.get("updated_at") and p.get("first_at")]
    return min(TP_MIN_MIN * 60, (max(b) - min(a)).total_seconds()) if a and b else 0.0


@app.post("/api/tp/{sid}/tick")
async def tp_tick(request: Request, sid: str):
    """Heartbeat from the ① page while it is visible. The server credits the real time since the last heartbeat
    (at most TP_TICK_MAX), so extra tabs or fast calls add nothing; `start` (page opened / shown again) only resets
    the baseline."""
    u = need(request, "client")
    s = require_tp(u, sid)
    try:
        body = await request.json()
    except Exception:
        body = {}
    t, last = now(), parse_dt(s.get("tp_tick_at"))
    total = tp_active(s)
    if last and not body.get("start"):
        total += max(0.0, min((t - last).total_seconds(), TP_TICK_MAX))
    R().update_session(sid, tp_active_sec=round(total, 1), tp_tick_at=t.isoformat(timespec="seconds"))
    return {"ok": True, "active_sec": round(total, 1), "min_sec": TP_MIN_MIN * 60}


# ---------------------------------------------------------------- ④ counsellor's prediction of the client's state
# Human reference for the models (2026-12-09, researcher's request): on the same ① page (tp_core.js, who='counselor'),
# counsellors rate — for their own session 1 — the client's state (A items a1–a3, −3..+3) at the 10 fixed points.
# Same stop points, navigation and replay range as the client's ①; the client's ratings are never sent to this page.
# Stored apart from the client's data in settings/kpred_<sid> = {points: {point id: {a1, a2, a3, t, utt_idx, first_at,
# updated_at}}, counselor_id, opened_at, active_sec, tick_at, submitted_at} (read-modify-write in one transaction).
# Shown only while the switch settings/kpred_enabled is on (scripts/admin.py kpred-page on|off); researchers can open
# any session's page as a preview that saves nothing.
KPRED_KEYS = ("a1", "a2", "a3")


def kpred_on():
    return switch_on("kpred_enabled")


def kpred_doc(sid):
    return R().get_setting(f"kpred_{sid}", None) or {}


def kpred_fixed(sid):
    return sorted((p for p in R().list_points(sid) if p["kind"] == "fixed"), key=lambda p: p["t"])


def kpred_status(s, doc=None):
    """none (not for this session) / closed (switch off or recording not ready) / todo / draft / done"""
    if s.get("session_no") not in KPRED_SESSIONS or s.get("status") in ("absent", "cancelled"):
        return "none"
    doc = kpred_doc(s["id"]) if doc is None else doc
    if doc.get("submitted_at"):
        return "done"
    if s.get("proc_status") != "ready" or not kpred_on():
        return "closed"
    return "draft" if doc.get("points") else "todo"


def kpred_progress(s, doc=None):
    doc = kpred_doc(s["id"]) if doc is None else doc
    pts = doc.get("points") or {}
    return sum(1 for x in pts.values() if all(x.get(k) is not None for k in KPRED_KEYS))


def require_kpred(u, sid):
    s = get_session(u, sid)
    if u["role"] != "counselor" or s.get("counselor_id") != u["id"]:
        raise HTTPException(403, "この評価は担当のカウンセラーだけが行えます")
    st = kpred_status(s)
    if st in ("none", "closed"):
        raise HTTPException(409, "この評価は現在開けません")
    if st == "done":
        raise HTTPException(409, "提出済みです")
    return s


def kpred_update(sid, fn):
    """Change settings/kpred_<sid> in one transaction; fn(doc) edits the dict in place."""
    def run(cur):
        cur = dict(cur or {})
        fn(cur)
        return cur
    return R().update_setting(f"kpred_{sid}", run, {})


@app.get("/k/s/{sid}/kpred", response_class=HTMLResponse)
def kpred_page(request: Request, sid: str):
    u = need(request, "counselor", "researcher")
    s = get_session(u, sid)
    preview = u["role"] == "researcher"
    if preview:
        if s.get("session_no") not in KPRED_SESSIONS or s.get("proc_status") != "ready":
            return back(f"/s/session/{sid}", err="④ は、録画の準備ができたセッション1でのみ表示できます")
        doc = {}
    else:
        if s.get("counselor_id") != u["id"]:
            raise HTTPException(404)
        st = kpred_status(s)
        if st in ("none", "closed"):
            return back("/k", err="この評価は現在開けません")
        if st == "done":
            return back("/k", msg="④ は提出済みです。ありがとうございました")
        doc = kpred_doc(sid)
    mine = doc.get("points") or {}
    points = [{"id": p["id"], "kind": "fixed", "utt_idx": p["utt_idx"], "t": p["t"],
               "rating": {k: (mine.get(str(p["id"])) or {}).get(k) for k in KPRED_KEYS}}
              for p in kpred_fixed(sid)]   # never the client's own ratings
    kp_items = {"tp": [{k: i[k] for k in ("key", "group", "label", "neg", "pos")} for i in items.TP_ITEMS if i["group"] == "A"],
                "scale7": items.SCALE7, "reasons": [], "titles": {"A": items.KPRED_TITLE_A, "B": ""}}
    return render(request, "kpred.html", u, s=s, preview=preview, kp_items=kp_items, kp_points=points,
                  kp_state={"duration": s.get("duration"), "video": video_url(s), "utterances": R().get_utterances(sid),
                            "active_sec": float(doc.get("active_sec") or 0), "min_sec": 0 if preview else KPRED_MIN_MIN * 60})


@app.post("/api/kpred/{sid}/rate/{pid}")
async def kpred_rate(request: Request, sid: str, pid: str):
    u = need(request, "counselor")
    s = require_kpred(u, sid)
    p = next((x for x in kpred_fixed(sid) if str(x["id"]) == str(pid)), None)
    if not p:
        raise HTTPException(404, "確認ポイントが見つかりません")
    body = await request.json()
    patch = {}
    for k in KPRED_KEYS:
        if k in body:
            v = body[k]
            if v is not None and not (isinstance(v, int) and -3 <= v <= 3):
                raise HTTPException(400, "値が正しくありません")
            patch[k] = v
    t = now_iso()

    def fn(doc):
        if doc.get("submitted_at"):
            raise HTTPException(409, "提出済みです")
        pts = dict(doc.get("points") or {})
        x = dict(pts.get(str(pid)) or {"t": p["t"], "utt_idx": p["utt_idx"], "first_at": t})
        x.update(patch, updated_at=t)
        pts[str(pid)] = x
        doc.update(points=pts, counselor_id=s.get("counselor_id"))
    kpred_update(sid, fn)
    return {"ok": True}


@app.post("/api/kpred/{sid}/tick")
async def kpred_tick(request: Request, sid: str):
    """Heartbeat while the ④ page is visible: the same rule as ① (real time since the last one, at most TP_TICK_MAX)."""
    u = need(request, "counselor")
    require_kpred(u, sid)
    try:
        body = await request.json()
    except Exception:
        body = {}
    t = now()

    def fn(doc):
        last, sec = parse_dt(doc.get("tick_at")), float(doc.get("active_sec") or 0)
        if last and not body.get("start"):
            sec += max(0.0, min((t - last).total_seconds(), TP_TICK_MAX))
        doc.setdefault("opened_at", t.isoformat(timespec="seconds"))
        doc.update(active_sec=round(sec, 1), tick_at=t.isoformat(timespec="seconds"))
    doc = kpred_update(sid, fn)
    return {"ok": True, "active_sec": doc.get("active_sec", 0), "min_sec": KPRED_MIN_MIN * 60}


@app.post("/api/kpred/{sid}/submit")
def kpred_submit(request: Request, sid: str):
    u = need(request, "counselor")
    s = require_kpred(u, sid)
    fixed = kpred_fixed(sid)
    t = now()

    def fn(doc):
        pts = doc.get("points") or {}
        if any(not all((pts.get(str(p["id"])) or {}).get(k) is not None for k in KPRED_KEYS) for p in fixed):
            raise HTTPException(400, "まだ評価していない確認ポイントがあります")
        last, sec = parse_dt(doc.get("tick_at")), float(doc.get("active_sec") or 0)
        if last:
            sec += max(0.0, min((t - last).total_seconds(), TP_TICK_MAX))
        if sec < KPRED_MIN_MIN * 60:
            raise HTTPException(400, f"このページを開いてから{KPRED_MIN_MIN}分たつと提出できます")
        doc.update(active_sec=round(sec, 1), tick_at=t.isoformat(timespec="seconds"), submitted_at=t.isoformat(timespec="seconds"))
    kpred_update(sid, fn)
    R().audit(u["id"], u["role"], "kpred_submit", sid)
    return {"ok": True}


def kpred_text(s):
    """Researcher-only line on the staff session page."""
    doc = kpred_doc(s["id"])
    st = kpred_status(s, doc)
    if st == "none":
        return ""
    n, total = kpred_progress(s, doc), len(kpred_fixed(s["id"])) or N_FIXED
    lab = {"done": "提出済み", "draft": f"途中（{n}/{total}）", "todo": "未着手", "closed": "未公開（スイッチがオフ、または録画の準備前）"}[st]
    if doc.get("opened_at"):
        lab += f"・ページを開いていた時間 約{_mins(doc.get('active_sec') or 0)}"
    return lab


templates.env.globals.update(kpred_on=kpred_on, kpred_text=kpred_text, kpred_status=kpred_status, kpred_progress=kpred_progress)


@app.post("/api/tp/{sid}/self")
async def tp_self(request: Request, sid: str):
    u = need(request, "client")
    s = require_tp(u, sid)
    body = await request.json()
    if body.get("action") == "remove":
        p = R().get_point(str(body.get("point_id")))
        if p and p["session_id"] == sid and p["kind"] == "self":
            R().delete_point(p["id"])
        return {"ok": True}
    idx = int(body.get("utt_idx", -1))
    utt = next((x for x in R().get_utterances(sid) if x["idx"] == idx), None)
    if not utt or utt["speaker"] != "counselor" or utt["is_bc"]:
        return jerr("カウンセラーの発言を選んでください")

    def check(points):
        if any(p["kind"] == "fixed" and p["utt_idx"] == idx for p in points):
            return "この場面は確認ポイントです。別の場面を選んでください"
        mine = [p for p in points if p["kind"] == "self"]
        if any(p["utt_idx"] == idx for p in mine):
            return "すでに選んでいます"
        if len(mine) >= N_SELF:
            return f"選べるのは {N_SELF} か所までです"
        near = [p for p in mine if abs(p["t"] - utt["end"]) < MIN_GAP_SEC]
        if near:
            return f"すでに選んだ場面（{fmt_sec(near[0]['t'])}）に近すぎます。{MIN_GAP_SEC}秒以上離してください"
        return None

    try:
        p = R().add_self_point(sid, idx, utt["end"], check)
    except ValueError as e:
        return jerr(str(e))
    return {"ok": True, "point": {"id": p["id"], "kind": "self", "utt_idx": idx, "t": p["t"], "rating": {"reasons": []}}}


@app.post("/api/tp/point/{pid}")
async def tp_rate(request: Request, pid: str):
    u = need(request, "client")
    p = R().get_point(pid)
    if not p:
        raise HTTPException(404, "この場面は見つかりません")
    require_tp(u, p["session_id"])
    body = await request.json()
    patch = {}
    for k in items.TP_KEYS:
        if k in body:
            v = body[k]
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not -3 <= v <= 3):
                raise HTTPException(400, "値が不正です")
            patch[k] = v
    if p["kind"] == "self":
        if "reasons" in body and isinstance(body["reasons"], list):
            patch["reasons"] = [r for r in body["reasons"] if r in items.REASON_KEYS]
        for k in ("reason_other", "comment"):
            if k in body:
                patch[k] = str(body[k])[:1000]
    p = R().update_point(pid, patch)
    return {"ok": True, "complete": point_complete(p)}


@app.post("/api/tp/{sid}/submit")
def tp_submit(request: Request, sid: str):
    u = need(request, "client")
    s = require_tp(u, sid)
    points = R().list_points(sid)
    if not self_status(s, points)["ok"]:
        mh = min_half(s)
        return jerr(f"自分で選ぶ場面が {N_SELF} か所" + (f"（前半・後半それぞれ {mh} か所以上）" if mh else "") + "になっていません")
    if not all(point_complete(p) for p in points):
        return jerr("未評価の場面があります")
    spent = tp_active(s, points)
    if spent < TP_MIN_MIN * 60:
        return jerr(f"録画をよく見て評価していただくため、評価には{TP_MIN_MIN}分以上かけていただくようお願いしています"
                    f"（いまは約{int(spent // 60)}分です。あと{int((TP_MIN_MIN * 60 - spent) // 60) + 1}分ほどで提出できます）", 409)
    R().update_session(sid, tp_done_at=now_iso())
    R().audit(u["id"], "client", "tp_submit", sid)
    return {"ok": True}


# ---------------------------------------------------------------- media served by this app (local storage only)
def _send_file(path: Path, request: Request, media_type: str):
    size = path.stat().st_size
    rng = request.headers.get("range")
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=3600"}
    m = re.match(r"bytes=(\d*)-(\d*)", rng or "")
    if not m or (not m.group(1) and not m.group(2)):
        return FileResponse(str(path), media_type=media_type, headers=headers)
    if m.group(1):
        start = int(m.group(1))
        end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
    else:
        start, end = max(size - int(m.group(2)), 0), size - 1
    if start >= size or start > end:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    length = end - start + 1

    def gen():
        with open(path, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                left -= len(chunk)
                yield chunk

    headers.update({"Content-Range": f"bytes {start}-{end}/{size}", "Content-Length": str(length)})
    return StreamingResponse(gen(), status_code=206, media_type=media_type, headers=headers)


@app.get("/media/{sid}/video")
def media_video(request: Request, sid: str):
    u = need(request, "client", "counselor", "vendor", "researcher")
    s = get_session(u, sid)   # participants: their own sessions only
    if u["role"] == "client" and s.get("proc_status") != "ready":
        raise HTTPException(409)
    if u["role"] == "counselor" and kpred_status(s) not in ("todo", "draft"):   # ④ only (in the cloud the page gets a signed URL)
        raise HTTPException(409)
    v = s.get("media", {}).get("video")
    st = storage.get()
    if not v:
        raise HTTPException(404)
    if st.kind != "local":
        return RedirectResponse(st.playback_url(sid, v["path"]), status_code=307)
    path = st.local_file(v["path"])
    if not path.exists():
        raise HTTPException(404)
    return _send_file(path, request, "video/mp4")


# ---------------------------------------------------------------- equipment check (anytime, before the sessions)
CHECK_ITEMS = ("browser", "camera", "mic", "speaker", "network")
CHECK_LABEL = {"browser": "ブラウザ", "camera": "カメラ", "mic": "マイク", "speaker": "スピーカー", "network": "通信"}
NET_FIELDS = {"up_kbps": 1e6, "down_kbps": 1e6, "bwe_kbps": 1e6, "rtt_ms": 6e4, "loss_pct": 100, "jitter_ms": 6e4,
              "conn_ms": 6e4, "fw": 1e4}


def clean_net(n):
    """The network measurement sent by check.js (numbers only; anything else is dropped)."""
    if not isinstance(n, dict):
        return None
    out = {k: round(float(v), 1) for k, hi in NET_FIELDS.items()
           if isinstance((v := n.get(k)), (int, float)) and not isinstance(v, bool) and 0 <= v <= hi}
    out["grade"] = n.get("grade") if n.get("grade") in ("ok", "warn", "ng", "na") else "na"
    return out


def clean_cam(c):
    """The camera's real resolution from check.js ({w, h, fps}, numbers only), or None (2026-11-29)."""
    if not isinstance(c, dict):
        return None
    out = {k: int(v) for k, hi in (("w", 7680), ("h", 4320), ("fps", 240))
           if isinstance((v := c.get(k)), (int, float)) and not isinstance(v, bool) and 0 < v <= hi}
    return out if "w" in out and "h" in out else None


def cam_text(c):
    """「1280×720・30fps」 ('' when unknown)."""
    if not c or not c.get("w"):
        return ""
    return f"{c['w']}×{c['h']}" + (f"・{c['fps']}fps" if c.get("fps") else "")


def net_text(n):
    """「上り 2.1 Mbps・下り 1.8 Mbps・遅延 20 ms・ロス 0%」 for a saved measurement ('' when there is none)."""
    if not n or n.get("up_kbps") is None:
        return ""
    mb = lambda k: f"{n[k] / 1000:.1f} Mbps" if n.get(k) is not None else "—"
    bits = [f"上り {mb('up_kbps')}", f"下り {mb('down_kbps')}"]
    if n.get("rtt_ms") is not None:
        bits.append(f"遅延 {n['rtt_ms']:.0f} ms")
    if n.get("loss_pct") is not None:
        bits.append(f"ロス {n['loss_pct']:g}%")
    return "・".join(bits)


def dc_note(dc):
    """Details of a saved equipment check for the staff badges' tooltip: the failed items and the network numbers."""
    if not dc:
        return ""
    bits = ["✕ " + "・".join(CHECK_LABEL[k] for k in CHECK_ITEMS if dc.get(k) == "ng")] if any(
        dc.get(k) == "ng" for k in CHECK_ITEMS) else []
    net = dc.get("net") or {}
    if net.get("grade") == "warn":
        bits.append("通信やや不安定")
    if net_text(net):
        bits.append("通信：" + net_text(net))
    if cam_text(dc.get("cam")):
        bits.append("カメラ：" + cam_text(dc.get("cam")))
    return " ／ ".join(bits)


templates.env.globals.update(net_text=net_text, dc_note=dc_note, cam_text=cam_text)


@app.get("/check", response_class=HTMLResponse)
def check_page(request: Request):
    u = need(request, "client", "counselor", "vendor", "researcher", allow_unconsented=True)
    return render(request, "check.html", u, home=ROLE_HOME[u["role"]], last=u.get("device_check"), live_on=live.enabled())


@app.post("/api/check/token")
def check_token(request: Request):
    """A short-lived room of one's own to test the call server: connecting, then upload/download with a test picture
    sent by one connection and received by a second one (nothing is recorded)."""
    u = need(request, "client", "counselor", "vendor", "researcher", allow_unconsented=True)
    if not live.enabled():
        return jerr("通話サーバーが設定されていません", 409)
    room = f"check-{u['id']}-{new_token(4)}"   # the second token receives the test picture, to measure the download
    return {"ok": True, "url": LIVEKIT_URL, "token": live.token(room, f"{u['id']}-check", "機材チェック"),
            "token_rx": live.token(room, f"{u['id']}-check-rx", "機材チェック（受信）")}


@app.post("/api/check/result")
async def check_result(request: Request):
    u = need(request, "client", "counselor", "vendor", "researcher", allow_unconsented=True)
    b = await request.json()
    res = {k: b.get(k) for k in CHECK_ITEMS if b.get(k) in ("ok", "ng", "skip")}
    rec = {**res, "ok": all(res.get(k) in ("ok", "skip") for k in CHECK_ITEMS) and len(res) == len(CHECK_ITEMS),
           "at": now_iso(), "ua": request.headers.get("user-agent", "")[:200]}
    if (net := clean_net(b.get("net"))) is not None:
        rec["net"] = net
    if (cam := clean_cam(b.get("cam"))) is not None:
        rec["cam"] = cam
    R().update_user(u["id"], device_check=rec)
    R().audit(u["id"], u["role"], "device_check", u["id"], {**res, **({"net": net} if net else {})})
    return {"ok": True, "passed": rec["ok"]}


# ---------------------------------------------------------------- online call (LiveKit)
@app.get("/room/{sid}", response_class=HTMLResponse)
def room_page(request: Request, sid: str):
    u = need(request, "client", "counselor")
    s = get_session(u, sid)
    home = ROLE_HOME[u["role"]]
    why = call_block(s)
    if why:
        return back(home, err=f"このセッションの通話には入室できません（{why}）")
    view, force = recap_gate(u, s)
    return render(request, "room.html", u, s=s, home=home, recording=live.recording_enabled(),
                  recap=view, recap_force=force, recap_sec=RECAP_GATE_SEC,
                  sc_pending=u["role"] == "client" and scenario_update(u)[1],
                  me_label=ROLE_LABEL[u["role"]], other_label="カウンセラー" if u["role"] == "client" else "クライエント役",
                  remind_min=CALL_REMIND_MIN, target_min=CALL_TARGET_MIN, netgate=netgate_on(),
                  prejoin_note=PREJOIN_NOTES.get(s["id"], {}).get(u["role"], ""))


# A note shown at the top of 「入室の前に」 for one session only, set by the researcher (2026-12-11), e.g. general guidance
# for each side after a session went badly (never what the other person wrote).
# {session_id: {"client": text, "counselor": text}}
PREJOIN_NOTES = {}


# Entry rules for session rooms (2026-12-10, researcher's request, after a session was lost to a phone on a weak line):
# room.js refuses to enter from a phone/tablet, with a portrait camera, or (switch netgate_enabled, on by default) when
# its ~15-s line test (netprobe.js) shows the line cannot send the 720p picture. The server repeats the phone check and
# refuses a request whose page reported a failed test or a portrait camera; the test summary goes into the audit log.
MOBILE_UA = re.compile(r"Android|iPhone|iPad|iPod|Mobile", re.I)


def netgate_on():
    return switch_on("netgate_enabled", True)


def is_mobile(request):
    return bool(MOBILE_UA.search(request.headers.get("user-agent", ""))) or request.headers.get("sec-ch-ua-mobile") == "?1"


@app.post("/api/room/{sid}/token")
async def room_token(request: Request, sid: str):
    u = need(request, "client", "counselor")
    s = get_session(u, sid)
    if not call_open(s):
        return jerr("このセッションの通話には入室できません", 409)
    try:
        body = await request.json()
    except Exception:
        body = {}
    body = body if isinstance(body, dict) else {}
    net = body.get("net") if isinstance(body.get("net"), dict) else None
    if live.recording_enabled():
        if is_mobile(request):
            R().audit(u["id"], u["role"], "call_refused", sid, {"why": "mobile"})
            return jerr("スマートフォン・タブレットからは入室できません。パソコンからご参加ください", 403)
        if body.get("portrait") is True:
            R().audit(u["id"], u["role"], "call_refused", sid, {"why": "portrait"})
            return jerr("カメラの映像が縦長のため入室できません。横長の映像になるカメラを選んでください", 409)
        if netgate_on() and net and net.get("pass") is False:
            R().audit(u["id"], u["role"], "call_refused", sid, {"why": "network", "net": net})
            return jerr("通信状態が不十分なため入室できません", 409)
    try:
        await live.ensure_room(sid)
    except Exception as e:
        R().audit(u["id"], u["role"], "call_error", sid, {"error": str(e)[:300]})
        return jerr("通話サーバーに接続できませんでした。少し待ってからもう一度お試しください", 502)
    R().audit(u["id"], u["role"], "call_join", sid, {"net": {k: net.get(k) for k in ("grade", "pass", "up_kbps", "down_kbps", "rtt_ms", "loss_pct")}} if net else None)
    if recap_gate(u, s)[1]:   # first entry after the 30-second 「前回のふりかえり」: later entries are not held up again
        R().update_session(sid, **{f"recap_seen_{u['role']}": now_iso()})
        R().audit(u["id"], u["role"], "recap_seen", sid)
    return {"ok": True, "url": LIVEKIT_URL, "token": live.token(sid, u["id"], ROLE_LABEL[u["role"]])}


# ---------------------------------------------------------------- 「前回のふりかえり」 before sessions 2 and 3
# (2026-11-25) Clients: the AI summary of each earlier session (published automatically; researchers can edit/hide it) plus
# the same fixed questions for everyone (recap.py). Counsellors: their own ③ notes (section C), no AI. Shown any time
# on /recap/<sid>, and on the call page: the first time someone opens the room of session 2 or 3, 「入室する」 stays
# disabled for RECAP_GATE_SEC seconds while it is shown (counted down), and entering still needs a click.
RECAP_GATE_SEC = 30


def prior_sessions(s, by_id=None):
    """Earlier sessions of the same case that took place (実施済み), oldest first."""
    out = []
    for n in range(1, s.get("session_no", 1)):
        pid = f"{s['case_id']}-S{n}"
        p = by_id[pid] if by_id and pid in by_id else R().get_session(pid)
        if p and p.get("status") == "done":
            out.append(p)
    return out


def recap_ready(s, by_id=None):
    """Show 「前回のふりかえり」 for session `s` on the home pages: the session just before it is over and at least one
    earlier session took place (so session 3 shows nothing while session 2 is still to come)."""
    if s.get("session_no", 1) < 2:
        return False
    pid = f"{s['case_id']}-S{s['session_no'] - 1}"
    prev = by_id[pid] if by_id and pid in by_id else R().get_session(pid)
    return bool(prev) and prev.get("status") != "scheduled" and bool(prior_sessions(s, by_id))


def recap_view(u, s, by_id=None):
    """What participant `u` sees before session `s`, or None (session 1, or no earlier session took place)."""
    prior = prior_sessions(s, by_id)
    if not prior:
        return None
    if u["role"] == "client":
        rows = [{"no": p["session_no"], "at": p.get("scheduled_at"),
                 "text": (p.get("recap") or {}).get("text", "") if (p.get("recap") or {}).get("status") == "published" else ""}
                for p in prior]
        return {"role": "client", "items": rows, "questions": recaps.QUESTIONS}
    rows = []
    for p in prior:
        d, _ = load_form(p["id"], "counselor")
        rows.append({"no": p["session_no"], "at": p.get("scheduled_at"), "sid": p["id"],
                     "notes": [(it["label"], d[it["key"]].strip()) for it in items.COUNSELOR_FORM
                               if it.get("section") == "C" and isinstance(d.get(it["key"]), str) and d[it["key"]].strip()]})
    return {"role": "counselor", "items": rows, "empty": not any(x["notes"] for x in rows)}


def recap_gate(u, s):
    """(view, force): force = hold 「入室する」 for RECAP_GATE_SEC seconds (first entry, and there is something to read)."""
    view = recap_view(u, s) if u["role"] in ("client", "counselor") else None
    force = bool(view) and not view.get("empty") and not s.get(f"recap_seen_{u['role']}")
    return view, force


@app.get("/recap/{sid}", response_class=HTMLResponse)
def recap_page(request: Request, sid: str):
    u = need(request, "client", "counselor")
    s = get_session(u, sid)
    view = recap_view(u, s)
    if not view:
        return back(ROLE_HOME[u["role"]], err="前回のセッションがまだないため、ふりかえりはありません")
    R().audit(u["id"], u["role"], "recap_view", sid)
    return render(request, "recap.html", u, s=s, recap=view, home=ROLE_HOME[u["role"]])


def recap_todo(every):
    """Sessions 1–2 that took place whose summary could not be made or is not public (for the researchers' overview)."""
    by_id = {x["id"]: x for x in every}
    out = []
    for x in every:
        if x.get("status") != "done" or x.get("session_no", 1) >= 3 or (x.get("recap") or {}).get("status") == "published":
            continue
        nxt = by_id.get(f"{x['case_id']}-S{x['session_no'] + 1}") or {}
        out.append({"id": x["id"], "state": (x.get("recap") or {}).get("status") or "none", "next": nxt.get("scheduled_at")})
    return sorted(out, key=lambda r: r["next"] or "9")


# ---------------------------------------------------------------- call test (no recording)
TEST_CODE = re.compile(r"^[A-Z]{1,2}\d{1,3}$")


def test_room_free(u):
    """運営/研究者 and test accounts (used by the outside companies' offices) may enter anyone's test room."""
    return u["role"] in ("vendor", "researcher") or is_test(u["id"])


def test_room_code(u, code=""):
    """The test room to use: a real participant always uses their own room (code = their ID); others choose one.
    Returns '' when none is chosen yet; raises ValueError for an unknown ID."""
    code = (code or "").strip().upper()
    if not test_room_free(u):
        return u["id"]                       # real participants: always their own room
    if not code:                             # test accounts start in their own room; 運営/研究者 choose one
        return u["id"] if u["role"] in ("client", "counselor") else ""
    if not TEST_CODE.match(code) or not R().get_user(code):
        raise ValueError("その ID は見つかりません（例：K07、C12）")
    return code


@app.get("/test-call", response_class=HTMLResponse)
def test_call_page(request: Request, room: str = ""):
    u = need(request, "client", "counselor", "vendor", "researcher", allow_unconsented=True)
    try:
        code = test_room_code(u, room)
    except ValueError as e:
        return back("/test-call", err=str(e))
    return render(request, "room.html", u, test=True, code=code, free=test_room_free(u), home=ROLE_HOME[u["role"]],
                  s={"id": f"test-{code}"}, recording=False, sc_pending=False, live_on=live.enabled(),
                  me_label=ROLE_LABEL[u["role"]], other_label="相手", remind_min=9999, target_min=9999,
                  token_url=f"/api/test-call/{code}/token" if code else None, netgate=netgate_on())


@app.post("/api/test-call/{code}/token")
async def test_call_token(request: Request, code: str):
    u = need(request, "client", "counselor", "vendor", "researcher", allow_unconsented=True)
    try:
        room = test_room_code(u, code)
    except ValueError as e:
        return jerr(str(e), 404)
    if room != code.strip().upper():
        return jerr("この部屋には入れません", 403)
    if not live.enabled():
        return jerr("オンライン通話は使えません", 409)
    try:
        await live.ensure_room(f"test-{room}")
    except Exception as e:
        R().audit(u["id"], u["role"], "call_error", f"test-{room}", {"error": str(e)[:300]})
        return jerr("通話サーバーに接続できませんでした。少し待ってからもう一度お試しください", 502)
    R().audit(u["id"], u["role"], "test_call_join", room)
    label = ROLE_LABEL[u["role"]] if not test_room_free(u) else f"運営・事務局（{u['id']}）"
    return {"ok": True, "url": LIVEKIT_URL, "token": live.token(f"test-{room}", u["id"], label)}


VQ_COUNTS = ("n", "n720", "nlow", "lim_bw", "lim_cpu")


@app.post("/api/room/{sid}/video")
async def room_video(request: Request, sid: str):
    """Picture quality while recording (2026-11-29): each browser sends, about once a minute, the camera's real resolution
    and how many of its 15-second samples had the 720p layer going out (= the best the recording can get), had only a
    layer below 640 px, or were held back by the line (bandwidth) or the computer (cpu). Kept per person as
    vq_client / vq_counselor = {cams: ["1280x720@30", …], n, n720, nlow, lim_bw, lim_cpu, min_w, at}; each browser
    writes only its own field. Failures never matter to the call."""
    u = need(request, "client", "counselor")
    s = get_session(u, sid)
    try:
        b = await request.json()
    except Exception:
        b = {}
    b = b if isinstance(b, dict) else {}
    num = lambda v, hi: int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= hi else 0  # noqa: E731
    key = "vq_" + ("client" if u["id"] == s["client_id"] else "counselor")
    cur = dict(s.get(key) or {})
    for k in VQ_COUNTS:
        cur[k] = cur.get(k, 0) + num(b.get(k), 20)
    cam = clean_cam(b.get("cam"))
    if cam:
        txt = f"{cam['w']}x{cam['h']}@{cam.get('fps', 0)}"
        cur["cams"] = [c for c in cur.get("cams", []) if c != txt][-2:] + [txt]
    if (mw := num(b.get("min_w"), 7680)):
        cur["min_w"] = min(cur.get("min_w") or mw, mw)
    cur["at"] = now_iso()
    await run_in_threadpool(R().update_session, sid, **{key: cur})
    return {"ok": True}


def vq_text(v):
    """「カメラ 1280×720・30fps／720p で送信 96%（回線による制限 2%・パソコンの負荷 0%）」 for the staff session page."""
    if not v or not v.get("n"):
        return ""
    cams = "、".join(c.replace("x", "×").replace("@", "・") + "fps" for c in v.get("cams", [])) or "不明"
    pct = lambda k: round(100 * v.get(k, 0) / v["n"])  # noqa: E731
    out = f"カメラ {cams}／720p で送信 {pct('n720')}%"
    if v.get("nlow"):
        out += f"・低画質（幅640未満）{pct('nlow')}%"
    return out + f"（回線による制限 {pct('lim_bw')}%・パソコンの負荷 {pct('lim_cpu')}%、{v['n']}回の記録）"


def vq_cols(s):
    """Export columns: the camera(s) and the share of samples sent at 720p, per person."""
    out = {}
    for role in ("client", "counselor"):
        v = s.get(f"vq_{role}") or {}
        n = v.get("n") or 0
        out[f"vq_{role}_cams"] = " ".join(v.get("cams", []))
        out[f"vq_{role}_720_pct"] = round(100 * v.get("n720", 0) / n, 1) if n else ""
        out[f"vq_{role}_samples"] = n or ""
    return out


templates.env.globals.update(vq_text=vq_text)


@app.post("/api/room/{sid}/sync")
async def room_sync(request: Request, sid: str):
    """Called by the browsers whenever someone joins or leaves (and every 20 s during a call): records while the
    client and the counselor are both in the room, stops as soon as one of them is missing."""
    u = need(request, "client", "counselor")
    s = get_session(u, sid)
    if not live.recording_enabled():
        return {"ok": True, "recording": False, "enabled": False}
    repo, lock = R(), f"rec_{sid}"
    holder = None
    for _ in range(20):  # another browser may be updating the same room right now
        holder = await run_in_threadpool(repo.acquire_lock, lock, 20)
        if holder:
            break
        await asyncio.sleep(0.4)
    if not holder:
        return {"ok": True, "busy": True}
    try:
        r = await live.sync_recording(sid, [s["client_id"], s["counselor_id"]], allow_start=call_open(s))
    except Exception as e:
        repo.audit(u["id"], u["role"], "rec_error", sid, {"error": str(e)[:300]})
        return jerr("録画の状態を確認できませんでした", 502)
    finally:
        await run_in_threadpool(repo.release_lock, lock, holder)
    if r["started"]:
        repo.audit(u["id"], u["role"], "rec_start", sid, {"who": r["started"], "ref": bool(r.get("ref"))})
        cur = repo.get_session(sid) or {}
        segs = [x for x in (cur.get("live_segments") or []) if x.get("tag") != r.get("tag")]
        segs.append({"tag": r.get("tag"), "at": now_iso(), "egress": r.get("egress", {}), "ref": r.get("ref"),
                     "ref_error": r.get("ref_error", "")})
        repo.update_session(sid, live_segments=segs)
    if r["stopped"]:
        repo.audit(u["id"], u["role"], "rec_stop", sid, {"present": r["present"]})
    if not r["recording"] and len(r["present"]) < 2:  # someone left: process once the room stays empty
        ensure_live_processing(repo.get_session(sid), u)
    if r["errors"]:
        repo.audit(u["id"], u["role"], "rec_error", sid, {"errors": r["errors"]})
    since = await run_in_threadpool(call_clock, repo, sid, r["recording"])
    return {"ok": True, "enabled": True, "recording": r["recording"], "present": r["present"],
            "error": bool(r["errors"]), "since": since, "now": now_iso()}


def call_clock(repo, sid, recording):
    """The session clock both people see in the room: it starts when the two are first in the room together
    (= recording starts) and keeps running through short drop-outs. After a pause longer than CALL_CLOCK_GAP_MIN
    (e.g. a test call earlier that day) the next meeting starts a new clock. Returns the start (ISO) or None."""
    s = repo.get_session(sid) or {}
    t = now()
    start, seen = parse_dt(s.get("call_started_at")), parse_dt(s.get("call_seen_at"))
    stale = not start or not seen or t - seen > timedelta(minutes=CALL_CLOCK_GAP_MIN)
    if recording:
        upd = {}
        if stale:
            start = t
            upd["call_started_at"] = t.isoformat(timespec="seconds")
        if stale or t - seen > timedelta(seconds=50):
            upd["call_seen_at"] = t.isoformat(timespec="seconds")
        if upd:
            repo.update_session(sid, **upd)
        return start.isoformat(timespec="seconds")
    return None if stale else start.isoformat(timespec="seconds")


PROC_STALE_MIN = 70   # 「処理中」 for longer than this: the job has died (its time limit is 60 min)


def proc_stale(s):
    """The processing job seems to have stopped (still 「処理中」 long after it was started)."""
    t = parse_dt((s or {}).get("live_job_at"))
    return (s or {}).get("proc_status") == "processing" and bool(t) and now() - t > timedelta(minutes=PROC_STALE_MIN)


templates.env.globals["proc_stale"] = proc_stale

PROC_SLOW_MIN = 25   # 「処理中」 longer than this: the client is told it is taking longer than usual (normally ~10 min)


def proc_trouble(s):
    """What the client's home page says about ① while the recording is not ready (2026-11-30): 'problem' (processing
    failed, stopped, or the recording was too short — 運営 handles it), 'slow' (still processing after PROC_SLOW_MIN),
    'processing', or '' (nothing special)."""
    st = (s or {}).get("proc_status")
    if st in ("error", "short", "needs_transcript") or proc_stale(s):
        return "problem"
    if st == "processing":
        t = parse_dt((s or {}).get("live_job_at"))
        return "slow" if t and now() - t > timedelta(minutes=PROC_SLOW_MIN) else "processing"
    return ""


templates.env.globals.update(proc_trouble=proc_trouble, deadline_hours=DEADLINE_HOURS)


def _mins(sec):
    m = max(0, int(round(sec / 60)))
    return f"{m}分" if m < 60 else f"{m // 60}時間{m % 60}分" if m % 60 else f"{m // 60}時間"


def call_span(s):
    """「09:58〜10:49（51分）」: the shared call clock (both present), for the staff session page (2026-11-30)."""
    a, b = parse_dt(s.get("call_started_at")), parse_dt(s.get("call_seen_at"))
    if not a:
        return "—"
    if b and (now() - b).total_seconds() < CALL_LIVE_SEC:
        return f"{a:%H:%M}〜 通話中（{_mins((now() - a).total_seconds())}経過）"
    return f"{a:%H:%M}〜{b:%H:%M}（{_mins((b - a).total_seconds())}）" if b else f"{a:%H:%M}〜"


def proc_span(s):
    """「10:50〜11:17（27分）」: from the start of the (latest) processing job to ① becoming ready (2026-11-30)."""
    a, b = parse_dt(s.get("live_job_at")), parse_dt(s.get("ready_at"))
    if not a:
        return "—"
    if s.get("proc_status") == "processing":
        return f"{a:%H:%M} から処理中（{_mins((now() - a).total_seconds())}経過）"
    if s.get("proc_status") == "ready" and b and b >= a:
        m = [x for x in ((s.get("live_processed") or {}).get("compose") or []) if x]
        how = f"・合成の方法 {'/'.join(m)}" if m else ""   # C single run (first), A separately, B 2 CPUs (livemedia.COMPOSE_METHODS)
        return f"{a:%H:%M}〜{b:%H:%M}（{_mins((b - a).total_seconds())}{how}）"
    return f"{a:%H:%M} に開始"


templates.env.globals.update(call_span=call_span, proc_span=proc_span, form_spent=form_spent)

CALL_LIVE_SEC = 120   # call_seen_at is refreshed about once a minute while the two are being recorded


def status_label(s):
    """Session status for display. 「実施中」 is not stored: a planned session whose call is going on now, or whose
    recording is being processed after the call (processing then sets 実施済み when it finds a full session)."""
    st = (s or {}).get("status")
    if st == "scheduled":
        seen = parse_dt(s.get("call_seen_at"))
        if seen and now() - seen <= timedelta(seconds=CALL_LIVE_SEC):
            return "実施中"
        if s.get("proc_status") == "processing" and s.get("live_segments") and not proc_stale(s):
            return "実施中"
    return STATUS_LABEL.get(st, st or "")


templates.env.globals["status_label"] = status_label


def live_pending(s):
    """Recording stretches of this session that have not been turned into the ① video yet."""
    done = set(((s or {}).get("live_processed") or {}).get("tags") or [])
    return [x["tag"] for x in ((s or {}).get("live_segments") or []) if x.get("tag") and x["tag"] not in done]


def ensure_live_processing(s, actor=None, wait=True, force=False, min_age_min=0):
    """Start the processing job for a session with unprocessed recordings. The job waits until no recording has
    run for a minute; if the two are talking again it ends quietly and the next leave starts a new one."""
    if not s or not (force or live_pending(s)):
        return False
    segs = s.get("live_segments") or []
    if min_age_min and segs and now() - parse_dt(segs[-1]["at"]) < timedelta(minutes=min_age_min):
        return False
    last = parse_dt(s.get("live_job_at"))
    if not force and last and now() - last < timedelta(minutes=10):  # a job is (probably) still running
        return False
    R().update_session(s["id"], live_job_at=now_iso())
    try:
        ref = jobs.start_live_processing(s["id"], wait=wait)
        R().audit((actor or {}).get("id", "system"), (actor or {}).get("role", "system"), "live_process_start", s["id"],
                  {"job": ref, "wait": wait})
        return True
    except Exception as e:
        R().update_session(s["id"], live_job_at=None)
        R().audit("system", "system", "live_process_error", s["id"], {"error": str(e)[:300]})
        return False


@app.get("/api/room/{sid}/status")
async def room_status(request: Request, sid: str):
    u = need(request, "vendor", "researcher")
    get_session(u, sid)
    st = storage.get()
    files = [dict(f, url=st.file_url(sid, f["name"])) for f in st.list(f"sessions/{sid}/live/")
             if not f["name"].endswith(".json")]
    status = {"participants": [], "recording_tracks": 0}
    if live.enabled():
        try:
            status = await live.room_status(sid)
        except Exception as e:
            status["error"] = str(e)[:200]
    return dict(status, files=files, enabled=live.enabled(), recording=live.recording_enabled())


@app.get("/media/{sid}/file")
def media_file(request: Request, sid: str, name: str):
    u = need(request, "vendor", "researcher")
    get_session(u, sid)
    st = storage.get()
    if not name.startswith(f"sessions/{sid}/"):
        raise HTTPException(400)
    if st.kind != "local":
        return RedirectResponse(st.file_url(sid, name), status_code=307)
    path = st.local_file(name)
    if not path.exists():
        raise HTTPException(404)
    ext = path.suffix.lower()
    return _send_file(path, request, {".webm": "video/webm", ".ogg": "audio/ogg", ".mp4": "video/mp4"}.get(ext, "application/octet-stream"))


# ---------------------------------------------------------------- staff (vendor + researcher)
@app.get("/s", response_class=HTMLResponse)
def staff_home(request: Request):
    u = need(request, "vendor", "researcher")
    stats = R().session_stats()
    every = R().list_sessions()
    by_id = {x["id"]: x for x in every}
    views = [session_view(s, stats, by_id) for s in every]
    active = [v for v in views if v["s"].get("status") not in ("absent", "cancelled")]
    if u["role"] == "researcher":   # ④ counsellor's prediction on session 1: researchers only (2026-12-09)
        kp = R().list_settings("kpred_")
        for v in views:
            s = v["s"]
            doc = kp.get(f"kpred_{s['id']}") or {}
            v["kpred"] = kpred_status(s, doc)
            v["kpred_n"] = kpred_progress(s, doc) if v["kpred"] == "draft" else 0
    summary = {
        "sessions": len(views),
        "form_client": sum(v["form_client"] == "done" for v in active),
        "form_counselor": sum(v["form_counselor"] == "done" for v in active),
        "tp": sum(v["tp"] == "done" for v in active),
        "overdue": sum(v["overdue"] for v in active),
        "attention": sum(v["s"].get("proc_status") in ("error", "needs_transcript", "short") or proc_stale(v["s"])
                         for v in active),
        "active": len(active),
        "kpred_done": sum(v.get("kpred") == "done" for v in views),
        "kpred_total": sum(v.get("kpred") not in (None, "none") for v in views),
    }
    return render(request, "staff_home.html", u, views=views, summary=summary, kpred_switch=kpred_on(),
                  recap_todo=recap_todo(every) if u["role"] == "researcher" else [])


def has_tp_progress(sid):
    return any(p["kind"] == "self" or point_complete(p) or p.get("first_at") for p in R().list_points(sid))


@app.get("/s/session/{sid}", response_class=HTMLResponse)
def staff_session(request: Request, sid: str):
    u = need(request, "vendor", "researcher")
    s = get_session(u, sid)
    logs = R().list_audit([sid, s["case_id"]], limit=100)
    counselors = [x for x in R().list_users() if x["role"] == "counselor" and x.get("active")]
    return render(request, "staff_session.html", u, v=session_view(s), s=s, media=s.get("media", {}), logs=logs, gap_min=RETRY_GAP_MIN,
                  counselors=counselors, has_tp=has_tp_progress(sid), asr=pipeline.asr_backend(), recap_sec=RECAP_GATE_SEC,
                  tp_spent=s.get("tp_active_sec"),   # only what was counted (none for ① done before 2026-11-27)
                  storage_kind=storage.get().kind, live_enabled=live.enabled())


@app.post("/s/session/{sid}/recap")
def staff_recap(request: Request, sid: str, text: str = Form(""), action: str = Form("save")):
    """Researchers check the AI summary against the recording, edit it if needed, and publish it to the client."""
    u = need(request, "researcher")
    s = get_session(u, sid)
    if s.get("session_no", 1) >= 3:
        return back(f"/s/session/{sid}", err="セッション3のあとにはふりかえりはありません")
    rc = dict(s.get("recap") or {})
    text = recaps.clean(text)[:3000]
    if action in ("save", "publish"):
        if not text:
            return back(f"/s/session/{sid}#recap", err="要約が空です")
        rc.update(text=text, edited=text != rc.get("draft"), saved_at=now_iso(), saved_by=u["id"])
        rc.setdefault("draft", "")
        if action == "publish":
            rc.update(status="published", published_at=now_iso(), published_by=u["id"])
        elif rc.get("status") != "published":
            rc["status"] = "draft"
    elif action == "unpublish" and rc:
        rc["status"] = "draft"
    else:
        return back(f"/s/session/{sid}#recap", err="操作がわかりません")
    R().update_session(sid, recap=rc)
    R().audit(u["id"], u["role"], f"recap_{action}", sid, {"edited": rc.get("edited", False)})
    return back(f"/s/session/{sid}#recap", msg={"publish": "公開しました（クライエント役が読めるようになりました）",
                                                "unpublish": "非公開に戻しました", "save": "保存しました"}[action])


@app.post("/s/session/{sid}/recap/remake")
def staff_recap_remake(request: Request, sid: str):
    u = need(request, "researcher")
    s = get_session(u, sid)
    if s.get("session_no", 1) >= 3 or not (s.get("media") or {}).get("transcript"):
        return back(f"/s/session/{sid}#recap", err="文字起こしがないため、要約を作れません")
    try:
        jobs.start_job(["recap", sid, "--force"])
    except Exception as e:
        return back(f"/s/session/{sid}#recap", err=f"要約の作成を始められませんでした：{str(e)[:200]}")
    R().update_session(sid, recap={**(s.get("recap") or {}), "status": "generating", "at": now_iso()})
    R().audit(u["id"], u["role"], "recap_remake", sid)
    return back(f"/s/session/{sid}#recap", msg="AI で要約を作り直しています（できあがると自動で公開されます）。1〜2分後にこのページを再読み込みしてください")


@app.post("/s/session/{sid}/schedule")
def staff_schedule(request: Request, sid: str, scheduled_at: str = Form("")):
    u = need(request, "vendor", "researcher")
    s = get_session(u, sid)
    val = parse_dt(scheduled_at).isoformat(timespec="seconds") if scheduled_at else None
    R().update_session(sid, scheduled_at=val)
    R().audit(u["id"], u["role"], "schedule", sid, {"from": s.get("scheduled_at"), "to": val})
    return back(f"/s/session/{sid}", msg="日時を更新しました")


@app.post("/s/session/{sid}/status")
def staff_status(request: Request, sid: str, status: str = Form(...), reason: str = Form("")):
    u = need(request, "vendor", "researcher")
    s = get_session(u, sid)
    if status not in STATUS_LABEL:
        raise HTTPException(400)
    R().update_session(sid, status=status)
    R().audit(u["id"], u["role"], "status", sid, {"from": s.get("status"), "to": status, "reason": reason})
    return back(f"/s/session/{sid}", msg=f"状態を「{STATUS_LABEL[status]}」にしました")


@app.post("/s/case/{cid}/release")
def staff_case_release(request: Request, cid: str):
    """運営/研究者: undo a matching before any session has taken place. The case and its three sessions are deleted;
    the client keeps the scenario and the registered times and is listed for the counselors again."""
    u = need(request, "vendor", "researcher")
    case = R().get_case(cid)
    if not case:
        raise HTTPException(404)
    if case_locked(cid) or any(R().get_form(x["id"], r) for x in case_sessions(cid) for r in ("client", "counselor")):
        return back("/s/matching", err=f"{case['client_id']} はセッションが始まっているため、マッチングを解除できません（研究者にご相談ください）")
    R().delete_case(cid)
    R().delete_messages(cid)
    R().audit(u["id"], u["role"], "staff_release", cid, {"client": case["client_id"], "counselor": case.get("counselor_id")})
    return back("/s/matching", msg=f"{case['client_id']} と {case.get('counselor_id')} のマッチングを解除しました。"
                f"{case['client_id']} は担当待ちに戻りました（シナリオと参加できる時間はそのままです）")


@app.post("/s/case/{cid}/counselor")
def staff_assign(request: Request, cid: str, counselor_id: str = Form(...), reason: str = Form(""), sid: str = Form("")):
    u = need(request, "vendor", "researcher")
    c = R().get_case(cid)
    k = R().get_user(counselor_id)
    if not c or not k or k["role"] != "counselor":
        raise HTTPException(404)
    R().update_case(cid, counselor_id=counselor_id)
    R().audit(u["id"], u["role"], "assign_counselor", cid, {"from": c["counselor_id"], "to": counselor_id, "reason": reason})
    return back(f"/s/session/{sid}" if sid else "/s", msg="担当カウンセラーを変更しました")


# Upload in three steps so that large recordings never pass through Cloud Run:
#   1. init      → the app returns one upload URL per file (a signed Cloud Storage URL, or this app locally)
#   2. the browser PUTs each file to its URL (with a progress bar)
#   3. complete  → the app records the files and builds the transcript turns and the 10 check points
@app.post("/s/session/{sid}/upload/init")
async def upload_init(request: Request, sid: str):
    u = need(request, "vendor", "researcher")
    get_session(u, sid)
    body = await request.json()
    files = [f for f in body.get("files", []) if f.get("kind") in UPLOAD_KINDS and f.get("name")]
    if not files:
        return jerr("ファイルが選択されていません")
    if has_tp_progress(sid):
        if [f["kind"] for f in files] != ["video"] or not (body.get("reason") or "").strip():
            return jerr("時点評価がすでに始まっているため、録画ファイルの差し替え（理由の記入が必要）のみ可能です")
    st = storage.get()
    return {"ok": True, "targets": {f["kind"]: st.upload_target(sid, f["kind"], f["name"]) for f in files}}


@app.put("/s/session/{sid}/upload_local/{kind}")
async def upload_local(request: Request, sid: str, kind: str, name: str):
    u = need(request, "vendor", "researcher")
    get_session(u, sid)
    st = storage.get()
    if st.kind != "local" or kind not in UPLOAD_KINDS or not name.startswith(f"sessions/{sid}/{kind}."):
        raise HTTPException(400)
    path = st.path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "wb") as f:
        async for c in request.stream():
            f.write(c)
    tmp.replace(path)
    return {"ok": True}


@app.post("/s/session/{sid}/upload/complete")
async def upload_complete(request: Request, sid: str):
    u = need(request, "vendor", "researcher")
    s = get_session(u, sid)
    body = await request.json()
    st = storage.get()
    files = [f for f in body.get("files", []) if f.get("kind") in UPLOAD_KINDS]
    for f in files:
        if not f.get("path", "").startswith(f"sessions/{sid}/{f['kind']}.") or not st.exists(f["path"]):
            return jerr(f"{f.get('name', '')} のアップロードが確認できませんでした。もう一度お試しください")
    reason = (body.get("reason") or "").strip()
    replace = has_tp_progress(sid)
    for f in files:
        R().set_media(sid, f["kind"], {"path": f["path"], "orig_name": f.get("name", ""), "uploaded_at": now_iso(),
                                       "uploaded_by": u["id"], "size": f.get("size")})
    if replace:
        R().audit(u["id"], u["role"], "replace_video", sid, {"file": files[0].get("name"), "reason": reason})
        return {"ok": True, "message": "録画ファイルを差し替えました（文字起こし・評価時点は変更していません）"}
    R().audit(u["id"], u["role"], "upload", sid, {"files": [f["kind"] for f in files], "reason": reason})
    s = R().get_session(sid)
    if "video" not in s.get("media", {}):
        return {"ok": True, "message": "アップロードしました（録画ファイルがまだありません）"}
    fields = {"proc_status": "uploaded", "proc_message": ""}
    if (body.get("counselor_name") or "").strip():
        fields["speaker_hint"] = body["counselor_name"].strip()
    dur = body.get("duration")
    if isinstance(dur, (int, float)) and dur > 0 and any(f["kind"] == "video" for f in files):
        fields["client_duration"] = float(dur)
    R().update_session(sid, **fields)
    if pipeline.needs_background(R().get_session(sid)):
        executor.submit(pipeline.process_session, sid, u["id"])
        return {"ok": True, "message": "アップロードしました。音声認識が終わると、クライエント役が時点評価を始められます"}
    pipeline.process_session(sid, u["id"])
    s = R().get_session(sid)
    if s.get("proc_status") == "ready":
        return {"ok": True, "message": "アップロードと処理が完了しました。クライエント役が時点評価を始められます"}
    return {"ok": True, "message": f"アップロードしました。{s.get('proc_message') or ''}"}


@app.post("/s/session/{sid}/reprocess")
def staff_reprocess(request: Request, sid: str, confirm: str = Form(""), counselor_name: str = Form("")):
    u = need(request, *STAFF_ROLES)
    get_session(u, sid)
    if confirm != "yes":
        return back(f"/s/session/{sid}", err="確認のチェックが必要です")
    if kpred_doc(sid).get("points"):
        return back(f"/s/session/{sid}", err="④（カウンセラーの推測）がすでに始まっているため、再処理できません")
    fields = {"proc_status": "uploaded"}
    if counselor_name.strip():
        fields["speaker_hint"] = counselor_name.strip()
    R().update_session(sid, **fields)
    R().audit(u["id"], u["role"], "reprocess", sid)
    if pipeline.needs_background(R().get_session(sid)):
        executor.submit(pipeline.process_session, sid, u["id"])
    else:
        pipeline.process_session(sid, u["id"])
    return back(f"/s/session/{sid}", msg="再処理しました（この回の時点評価データは削除されました）")


@app.post("/s/session/{sid}/process_live")
def staff_process_live(request: Request, sid: str):
    u = need(request, "vendor", "researcher")
    s = get_session(u, sid)
    if not s.get("live_segments"):
        return back(f"/s/session/{sid}", err="この回には、オンライン通話の録画がありません")
    if any(p.get("first_at") for p in R().list_points(sid)):
        return back(f"/s/session/{sid}", err="① がすでに始まっているため、録画を差し替えられません（必要なら先に ① を再開・削除してください）")
    if kpred_doc(sid).get("points"):
        return back(f"/s/session/{sid}", err="④（カウンセラーの推測）がすでに始まっているため、録画を差し替えられません")
    if not ensure_live_processing(s, u, wait=False, force=True):
        return back(f"/s/session/{sid}", err="処理を開始できませんでした（操作ログを確認してください）")
    return back(f"/s/session/{sid}", msg="録画の処理を開始しました。数分で ① が開けるようになります")


@app.post("/s/session/{sid}/discard")
async def staff_discard_recordings(request: Request, sid: str):
    """Throw away every recording of a session that has not taken place properly (e.g. the connection failed), so
    that the pair can start again from nothing with the same URL. The files stay recoverable for 7 days (bucket soft
    delete). ② / ③ answers are kept. A job still running for this session notices `live_gen` and stops.
    Researchers only (運営 ask a researcher), so a properly recorded session cannot be thrown away by mistake."""
    u = need(request, "researcher")
    s = get_session(u, sid)
    if s.get("status") != "scheduled":
        return back(f"/s/session/{sid}", err="「予定」の回だけ破棄できます（実施済みにした回は、先に状態を「予定」に戻してください）")
    if any(p.get("first_at") for p in R().list_points(sid)):
        return back(f"/s/session/{sid}", err="① がすでに始まっているため、破棄できません")
    if kpred_doc(sid).get("points"):
        return back(f"/s/session/{sid}", err="④（カウンセラーの推測）がすでに始まっているため、破棄できません")
    if live.enabled():
        try:
            people, active = await live.room_activity(sid)
        except Exception:
            people, active = 0, 0
        if people or active:
            return back(f"/s/session/{sid}", err="いま入室している人がいるため、破棄できません（全員が退出してから行ってください）")
    n = storage.get().delete_prefix(f"sessions/{sid}/")
    R().replace_processing(sid, [], [], {
        "live_gen": (s.get("live_gen") or 0) + 1, "live_segments": None, "live_processed": None, "live_note": None,
        "live_job_at": None, "proc_status": "none", "proc_message": None, "media": {}, "client_duration": None,
        "duration": None, "ready_at": None, "due_at": None, "tp_done_at": None, "speaker_hint": "",
        "tp_active_sec": None, "tp_tick_at": None, "call_started_at": None, "call_seen_at": None})
    R().clear_lock(f"proc_{sid}")
    R().audit(u["id"], u["role"], "discard_recordings", sid, {"files": n})
    return back(f"/s/session/{sid}", msg=f"この回の録画を破棄しました（{n} ファイル）。同じ URL から、最初からやり直せます")


REOPEN = {"form_client": "② クライエント役のセッション後アンケート", "form_counselor": "③ カウンセラーの記入",
          "tp": "① 時点評価"}


@app.post("/s/session/{sid}/reopen")
def staff_reopen(request: Request, sid: str, task: str = Form(...), reason: str = Form(...)):
    u = need(request, "vendor", "researcher")
    s = get_session(u, sid)
    if task not in REOPEN or not reason.strip():
        return back(f"/s/session/{sid}", err="対象と理由を入力してください")
    if task.startswith("form_"):
        R().reopen_form(sid, task[5:])
        to = s["client_id"] if task == "form_client" else s["counselor_id"]
    else:
        fields = {"tp_done_at": None}
        due = parse_dt(s.get("due_at"))
        if due and due < now() + timedelta(hours=DEADLINE_HOURS):
            fields["due_at"] = (now() + timedelta(hours=DEADLINE_HOURS)).isoformat(timespec="seconds")
        R().update_session(sid, **fields)
        to = s["client_id"]
    R().audit(u["id"], u["role"], "reopen", sid, {"task": task, "reason": reason})
    R().notify(to, "回答の再開", f"セッション{s['session_no']}の「{REOPEN[task]}」を再度開きました。理由：{reason}", u["id"])
    return back(f"/s/session/{sid}", msg=f"「{REOPEN[task]}」を再度開きました")


@app.post("/s/session/{sid}/remind")
def staff_remind(request: Request, sid: str, to: str = Form(...), message: str = Form("")):
    u = need(request, "vendor", "researcher")
    s = get_session(u, sid)
    target = {"client": s["client_id"], "counselor": s["counselor_id"]}.get(to)
    if not target:
        raise HTTPException(400)
    R().notify(target, "評価のお願い（リマインド）", message or f"セッション{s['session_no']}の評価がまだ完了していません。", u["id"])
    R().audit(u["id"], u["role"], "remind", sid, {"to": target})
    return back(f"/s/session/{sid}", msg=f"{target} へのリマインドを記録しました")


# ---------------------------------------------------------------- accounts
# All accounts exist from the start (scripts/admin.py create-accounts). Staff enter a name for each account for their
# own management; participants never see it, and it is not exported. Staff can look up passwords (hidden until asked),
# except that the researchers' passwords are shown only to researchers.
ACCOUNT_GROUPS = (("client", "クライエント役"), ("counselor", "カウンセラー"), ("staff", "運営・研究者"), ("test", "テスト用"))
NAME_MAX = 40


def account_group(x):
    if is_test(x["id"]):
        return "test"
    return x["role"] if x["role"] in ("client", "counselor") else "staff"


def can_manage(viewer, target):
    """Password lookup / reissue and disabling: researcher accounts only by researchers."""
    return viewer["role"] == "researcher" or target.get("role") != "researcher"


def users_page(request, u, shown=None):
    users = R().list_users()
    locked = {x["id"] for x in users if parse_dt(x.get("locked_until")) and parse_dt(x["locked_until"]) > now()}
    groups = []
    for key, label in ACCOUNT_GROUPS:
        xs = [x for x in users if account_group(x) == key]
        groups.append({"key": key, "label": label, "n": len(xs), "named": sum(bool(x.get("name")) for x in xs),
                       "logged_in": sum(bool(x.get("last_login_at")) for x in xs),
                       "consented": sum(bool(x.get("consent_at")) for x in xs) if key in ("client", "counselor") else None})
    have = {x["id"] for x in users}
    missing = [uid for uid, _ in planned_accounts() if uid not in have]
    return render(request, "admin_users.html", u, users=users, cases=R().list_cases(), base=str(request.base_url).rstrip("/"),
                  locked=locked, groups=groups, group_of={x["id"]: account_group(x) for x in users}, missing=missing,
                  pw_ready=vault.enabled(), shown=shown, stored={x["id"] for x in users if x.get("pw_enc")},
                  manage={x["id"] for x in users if can_manage(u, x)})


@app.get("/a/users", response_class=HTMLResponse)
def admin_users(request: Request):
    u = need(request, *STAFF_ROLES)
    return users_page(request, u)


@app.post("/api/users/{uid}/name")
async def admin_set_name(request: Request, uid: str):
    u = need(request, *STAFF_ROLES)
    if not R().get_user(uid):
        return jerr("アカウントが見つかりません", 404)
    name = " ".join(str((await request.json()).get("name") or "").split())[:NAME_MAX]
    R().update_user(uid, name=name)
    R().audit(u["id"], u["role"], "set_name", uid)  # the name itself is not written to the log
    return {"ok": True, "name": name}


def _passwords(viewer, users):
    return {x["id"]: vault.decrypt(x.get("pw_enc")) for x in users if can_manage(viewer, x)}


@app.post("/api/users/{uid}/password")
def admin_show_password(request: Request, uid: str):
    u = need(request, *STAFF_ROLES)
    x = R().get_user(uid)
    if not x:
        return jerr("アカウントが見つかりません", 404)
    if not can_manage(u, x):
        return jerr("研究者のパスワードは研究者だけが見られます", 403)
    R().audit(u["id"], u["role"], "view_password", uid)
    return {"ok": True, "password": vault.decrypt(x.get("pw_enc"))}


@app.post("/api/users/passwords")
def admin_show_passwords(request: Request):
    u = need(request, *STAFF_ROLES)
    R().audit(u["id"], u["role"], "view_passwords", "all")
    return {"ok": True, "passwords": _passwords(u, R().list_users())}


@app.get("/a/users/credentials.csv")
def admin_credentials_csv(request: Request, group: str = ""):
    """ID, name and password of each account, to prepare the login slips (researchers' passwords: researchers only)."""
    u = need(request, *STAFF_ROLES)
    users = [x for x in R().list_users() if not group or account_group(x) == group]
    pws = _passwords(u, users)
    base = str(request.base_url).rstrip("/")
    rows = [[x["id"], ROLE_LABEL.get(x["role"], x["role"]) + ("（テスト用）" if is_test(x["id"]) else ""), x.get("name") or "",
             ("—" if x["id"] not in pws else pws[x["id"]] or "（未保存：再発行してください）"), base, "有効" if x.get("active") else "無効"] for x in users]
    R().audit(u["id"], u["role"], "download_credentials", group or "all", {"rows": len(rows)})
    stamp = now().strftime("%Y%m%d_%H%M")
    data = _csv(rows, ["ID", "役割", "氏名", "パスワード", "ログインURL", "状態"])
    return Response(data.encode(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="accounts_{group or "all"}_{stamp}.csv"',
                             "Cache-Control": "no-store"})


@app.post("/a/users/{uid}/reset", response_class=HTMLResponse)
def admin_reset_password(request: Request, uid: str):
    u = need(request, *STAFF_ROLES)
    x = R().get_user(uid)
    if not x:
        raise HTTPException(404)
    if not can_manage(u, x):
        raise HTTPException(403, "研究者のパスワードは研究者だけが再発行できます")
    pw = new_password()
    # a new session token also signs the account out on every device
    R().update_user(uid, **vault.password_fields(pw), token=new_token(), failed=0, locked_until=None)
    R().audit(u["id"], u["role"], "reset_password", uid)
    return users_page(request, u, {"id": uid, "password": pw})


@app.post("/a/users/{uid}/consent/delete")
def admin_consent_delete(request: Request, uid: str):
    """運営/研究者: delete a participant's signed consent (e.g. a nickname instead of the real name). The participant
    then has to read and sign the consent form again at the next page they open."""
    u = need(request, *STAFF_ROLES)
    x = R().get_user(uid)
    if not x or x.get("role") not in ("client", "counselor"):
        raise HTTPException(404)
    if x.get("consent_withdrawn_at"):
        return back("/a/users", err=f"{uid} は同意を撤回しているため、削除できません")
    if not x.get("consent_at"):
        return back("/a/users", err=f"{uid} は、まだ同意していません")
    R().delete_consent(uid)
    R().update_user(uid, consent_at=None, consent_version=None)
    R().audit(u["id"], u["role"], "delete_consent", uid)  # the name is not logged
    return back("/a/users", msg=f"{uid} の同意書を削除しました。次にページを開いたとき、同意書の入力画面が表示されます")


@app.post("/a/users/{uid}/unlock")
def admin_unlock(request: Request, uid: str):
    u = need(request, *STAFF_ROLES)
    if not R().get_user(uid):
        raise HTTPException(404)
    R().update_user(uid, failed=0, locked_until=None)
    R().audit(u["id"], u["role"], "unlock_user", uid)
    return back("/a/users", msg=f"{uid} のロックを解除しました")


@app.post("/a/users/{uid}/toggle")
def admin_toggle(request: Request, uid: str):
    u = need(request, *STAFF_ROLES)
    if uid == u["id"]:
        return back("/a/users", err="自分自身は無効にできません")
    x = R().get_user(uid)
    if not x:
        raise HTTPException(404)
    if not can_manage(u, x):
        raise HTTPException(403, "研究者のアカウントは研究者だけが変更できます")
    R().update_user(uid, active=not x.get("active"))
    R().audit(u["id"], u["role"], "toggle_user", uid)
    return back("/a/users", msg=f"{uid} を{'無効' if x.get('active') else '有効'}にしました")


@app.post("/a/cases")
def admin_create_case(request: Request, case_id: str = Form(...), client_id: str = Form(...),
                      counselor_id: str = Form(...), scenario_no: str = Form(""),
                      s1: str = Form(""), s2: str = Form(""), s3: str = Form("")):
    u = need(request, *STAFF_ROLES)
    case_id = unicodedata.normalize("NFKC", case_id).strip().upper()
    client_id = unicodedata.normalize("NFKC", client_id).strip().upper()
    counselor_id = unicodedata.normalize("NFKC", counselor_id).strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{1,32}", case_id) or R().get_case(case_id):
        return back("/a/users", err="ケースIDが不正か、すでに使われています")
    cl, co = R().get_user(client_id), R().get_user(counselor_id)
    if not cl or cl["role"] != "client" or not co or co["role"] != "counselor":
        return back("/a/users", err="クライエント役・カウンセラーのIDを確認してください")
    sched = [parse_dt(x).isoformat(timespec="seconds") if x else None for x in (s1, s2, s3)]
    scenario_no = scenario_no.strip()
    if scenario_no.isdigit():
        scenario_no = scenario_no.zfill(3)
    if not scenario_no:  # the scenario this client chose on the site, if any
        scenario_no = scenarios.claim_of(R().get_setting("scenario_claims", {}) or {}, client_id) or ""
    R().create_case(case_id, client_id, counselor_id, scenario_no, sched)
    if sched[0]:  # show the weekly time on the home pages, as for cases set up by counselors
        t1 = parse_dt(sched[0])
        R().update_case(case_id, weekly={"weekday": t1.weekday(), "time": t1.strftime("%H:%M"), "first": t1.date().isoformat()})
    R().audit(u["id"], u["role"], "create_case", case_id, {"client": client_id, "counselor": counselor_id})
    return back("/a/users", msg=f"ケース {case_id}（3セッション）を作成しました")


@app.get("/a/session/{sid}", response_class=HTMLResponse)
def admin_session_data(request: Request, sid: str):
    u = need(request, *STAFF_ROLES)
    s = get_session(u, sid)
    fc, fc_sub = load_form(sid, "client")
    fk, fk_sub = load_form(sid, "counselor")
    pts = point_payload(sid) if s.get("proc_status") == "ready" else []
    # ④ counsellor's prediction beside the client's own A ratings (researchers only, 2026-12-09)
    kp, kp_text, kp_diff = None, "", []
    if u["role"] == "researcher" and s.get("session_no") in KPRED_SESSIONS and pts:
        doc = kpred_doc(sid)
        kp = {str(k): v for k, v in (doc.get("points") or {}).items()}
        kp_text = kpred_text(s)
        for k in KPRED_KEYS:   # mean of (counsellor's prediction − client's own rating) over the fixed points with both
            d = [kp[str(p["id"])][k] - p["rating"][k] for p in pts if not p["self"] and (kp.get(str(p["id"])) or {}).get(k) is not None
                 and p["rating"].get(k) is not None]
            kp_diff.append((k, round(sum(d) / len(d), 2) if d else None, len(d)))
    return render(request, "admin_session.html", u, s=s, fc=fc, fc_sub=fc_sub, fk=fk, fk_sub=fk_sub, pts=pts,
                  kp=kp, kp_text=kp_text, kp_diff=kp_diff,
                  utts=R().get_utterances(sid), reasons=dict(items.REASONS),
                  client_form=items.items_for(items.CLIENT_FORM, s["session_no"]),
                  counselor_form=items.items_for(items.COUNSELOR_FORM, s["session_no"]))


@app.get("/a/log", response_class=HTMLResponse)
def admin_log(request: Request):
    u = need(request, *STAFF_ROLES)
    return render(request, "admin_log.html", u, logs=R().list_audit(limit=500), outbox=R().list_outbox(300))


def _csv(rows, header):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([r.get(h, "") if isinstance(r, dict) else r[i] for i, h in enumerate(header)])
    return "﻿" + buf.getvalue()  # BOM so Excel opens UTF-8 correctly


@app.get("/a/export.zip")
def admin_export(request: Request):
    u = need(request, "researcher")  # all collected data in one file: researchers only
    r = R()
    sessions = r.list_sessions()
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        users = [dict(x, **{k: ("・".join(v) if isinstance(v, list) else v) for k, v in (x.get("profile") or {}).items()})
                 for x in r.list_users()]
        z.writestr("users.csv", _csv(users, ["id", "role", "active", "created_at", "gender", "age_band", "quals", "qual_other",
                                             "exp_years", "profile_at"]))
        z.writestr("cases.csv", _csv(r.list_cases(), ["id", "client_id", "counselor_id", "scenario_no", "note", "created_at"]))
        z.writestr("sessions.csv", _csv([dict(s, **vq_cols(s), **form_cols(s)) for s in sessions],
                                        ["id", "case_id", "session_no", "client_id", "counselor_id", "scheduled_at",
                                         "status", "proc_status", "duration", "ready_at", "due_at", "tp_done_at",
                                         "tp_active_sec", "vq_client_cams", "vq_client_720_pct", "vq_client_samples",
                                         "vq_counselor_cams", "vq_counselor_720_pct", "vq_counselor_samples",
                                         "form_client_opened_at", "form_client_active_sec",
                                         "form_counselor_opened_at", "form_counselor_active_sec"]))
        utt_rows = []
        for s in sessions:
            for x in r.get_utterances(s["id"]):
                utt_rows.append(dict(x, session_id=s["id"]))
        z.writestr("utterances.csv", _csv(utt_rows, ["session_id", "idx", "speaker", "start", "end", "text", "is_bc"]))
        kp_rows = []   # ④ counsellor's prediction of the client's state at the fixed points (2026-12-09)
        for s in sessions:
            if s.get("session_no") not in KPRED_SESSIONS:
                continue
            doc = r.get_setting(f"kpred_{s['id']}", None) or {}
            for pid, x in sorted((doc.get("points") or {}).items(), key=lambda kv: kv[1].get("t") or 0):
                kp_rows.append(dict(x, session_id=s["id"], point_id=pid, counselor_id=doc.get("counselor_id") or s.get("counselor_id"),
                                    client_id=s.get("client_id"), submitted_at=doc.get("submitted_at") or "",
                                    opened_at=doc.get("opened_at") or "", active_sec=doc.get("active_sec") or ""))
        z.writestr("counselor_predictions.csv", _csv(kp_rows, ["session_id", "point_id", "t", "utt_idx", "counselor_id", "client_id",
                                                               "a1", "a2", "a3", "first_at", "updated_at", "submitted_at",
                                                               "opened_at", "active_sec"]))
        pts = [dict(p, point_id=p["id"], reasons=json.dumps(p.get("reasons") or [], ensure_ascii=False))
               for p in r.list_all_points()]
        z.writestr("timepoint_ratings.csv", _csv(pts, ["session_id", "point_id", "kind", "utt_idx", "t", "a1", "a2", "a3",
                                                       "b1", "b2", "b3", "reasons", "reason_other", "comment",
                                                       "created_at", "first_at", "updated_at"]))
        for role, form in (("client", items.CLIENT_FORM), ("counselor", items.COUNSELOR_FORM)):
            keys = [i["key"] for i in form]
            if role == "client":  # display order differs; export q1 … q17 in number order, free text last
                keys.sort(key=lambda k: (0, int(k[1:])) if re.fullmatch(r"q\d+", k) else (1, 0))
            rows = [[f["session_id"], f.get("submitted_at")] + [f["data"].get(k, "") for k in keys] for f in r.list_forms(role)]
            z.writestr(f"form_{role}.csv", _csv(rows, ["session_id", "submitted_at"] + keys))
        claims = r.get_setting("scenario_claims", {}) or {}
        z.writestr("scenario_choices.csv", _csv(sorted(({"no": no, **c, "title": (scenarios.get(no) or {}).get("title", "")}
                                                       for no, c in claims.items()), key=lambda x: x["no"]),
                                               ["no", "client_id", "topic", "title", "at"]))
        z.writestr("audit.csv", _csv(list(reversed(r.list_audit(limit=100000))), ["ts", "actor", "role", "action", "target", "detail"]))
    r.audit(u["id"], u["role"], "export", "")
    stamp = now().strftime("%Y%m%d_%H%M")
    return Response(mem.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="eval_export_{stamp}.zip"'})
