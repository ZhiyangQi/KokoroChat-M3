"""「前回のふりかえり」: what the participants see before sessions 2 and 3 (2026-11-25).

- Client role-players: an AI summary of each earlier session, written to them as the person they play, with only what
  was actually said (facts, feelings, what was agreed, what was left for next time; no interpretation or advice), plus
  the same fixed questions for everyone. The summary is made by the processing job once the transcript is ready
  (`generate_for`) and published to the client right away (since 2026-11-25 evening, at the researcher's request: no
  check first; the page says it is AI-made and to read it as a reference). Researchers can still edit, unpublish or
  remake it on the staff session page. The counsellor never sees it.
- Counsellors: their own ③ notes (section C) of the earlier sessions — no AI.

Stored on the summarised session: `recap = {status: published|draft|generating|error, draft, text, model, prompt_v,
at, usage, published_at, published_by ("auto" or a researcher), edited, error}`. `text` is what the client sees;
`draft` is the model's output.
"""
import time

from .config import RECAP_MODEL

PROMPT_V = "2026-11-25"
QUESTIONS = (
    "前回の相談から約1週間、人物の状況や気持ちに変化はありましたか",
    "前回の相談のあと、人物はどんなことを感じたり考えたりしていましたか",
    "今回、人物がいちばん話したいことは何ですか",
)
HEADINGS = ("前回あなたが話したこと（状況・出来事）", "前回話した気持ち", "カウンセラーと話し合ったこと・決めたこと",
            "次回に持ち越した話題")

SYSTEM = f"""あなたは、心理カウンセリングのロールプレイ研究の補助をしています。
クライエント役の参加者は、決められた人物を演じて、同じカウンセラーと約1週間おきに3回のセッションを行います。
あなたの仕事は、次のセッションの前にクライエント役が前回の内容を思い出せるように、前回のセッションの「ふりかえり」を書くことです。

入力は前回のセッションの文字起こしです。自動の音声認識なので、誤認識や抜けを含みます。
「クライエント」はクライエント役が演じる人物の発言、「カウンセラー」はカウンセラーの発言です。

書き方：
- 演じている人物に向けて、「あなたは〜と話しました」のように二人称で書く。
- 実際に話された事実だけを書く。解釈・分析・診断・評価・助言・励ましは書かない。カウンセラーの対応のよしあしにも触れない。
- 人物が話した具体的な設定（家族・職場などの人の呼び方、出来事、時期、回数や数字など）は、次回も同じ設定で話せるように、できるだけ具体的に残す。
- 話されていないことは書かない。推測で補わない。誤認識と思われる語は、文脈から明らかな場合だけ直し、わからない部分は書かない。
- あいさつ、研究・録画・システムについての話は含めない。
- 次の4つの見出しをこの順で使い、それぞれ「・」で始まる箇条書きにする。該当がない見出しは「・特になし」とする。
{chr(10).join("■ " + h for h in HEADINGS)}
- 全体で600字程度までにする。見出しと箇条書き以外は何も書かない。"""


def transcript_text(utterances):
    """「[12:34] クライエント：…」 lines, in time order."""
    out = []
    for u in sorted(utterances, key=lambda x: x.get("start") or 0):
        t = (u.get("text") or "").strip()
        if not t:
            continue
        s = int(u.get("start") or 0)
        who = "クライエント" if u.get("speaker") == "client" else "カウンセラー" if u.get("speaker") == "counselor" else "（不明）"
        out.append(f"[{s // 60:02d}:{s % 60:02d}] {who}：{t}")
    return "\n".join(out)


def clean(text):
    """Keep only headings and bullet lines; normalise bullets."""
    lines = []
    for ln in (text or "").replace("\r", "").split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith(("■", "#")):
            lines.append("■ " + ln.lstrip("■# ").strip())
        else:
            lines.append("・" + ln.lstrip("・-*• ").strip())
    return "\n".join(lines)


def summarize(utterances, client=None, model=RECAP_MODEL):
    """(text, usage dict) for one session's utterances."""
    from openai import OpenAI
    from .livemedia import openai_key
    client = client or OpenAI(api_key=openai_key(), max_retries=4, timeout=300)
    body = transcript_text(utterances)
    if len(body) < 200:
        raise RuntimeError("文字起こしが短すぎます")
    t0 = time.time()
    r = client.chat.completions.create(model=model, messages=[
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "前回のセッションの文字起こし：\n\n" + body}])
    text = clean(r.choices[0].message.content)
    if not all(("■ " + h) in text for h in HEADINGS):
        raise RuntimeError("要約の形式が想定と違います")
    u = getattr(r, "usage", None)
    usage = {"input": getattr(u, "prompt_tokens", None), "output": getattr(u, "completion_tokens", None),
             "sec": round(time.time() - t0, 1)}
    return text, usage


def generate_for(sid, force=False, log=print):
    """Make (or remake) the recap of session `sid` from its transcript and publish it. Sessions 1 and 2 only (nothing follows
    session 3). Without `force`, an existing recap is kept. Returns the stored recap, or None when skipped."""
    import json
    from . import repo, storage
    from .util import now_iso
    r = repo.get()
    s = r.get_session(sid)
    if not s or s.get("session_no", 1) >= 3:
        return None
    if s.get("recap") and not force:
        log(sid, "recap exists: kept")
        return None
    tr = (s.get("media") or {}).get("transcript")
    if not tr:
        raise RuntimeError("文字起こしがありません")
    utts = json.loads(storage.get().read_bytes(tr["path"]).decode("utf-8")).get("utterances") or []
    base = {"model": RECAP_MODEL, "prompt_v": PROMPT_V, "at": now_iso()}
    try:
        text, usage = summarize(utts)
    except Exception as e:
        rec = {**base, "status": "error", "error": str(e)[:300], "draft": "", "text": ""}
        r.update_session(sid, recap=rec)
        r.audit("system", "system", "recap_error", sid, {"error": str(e)[:300]})
        raise
    rec = {**base, "status": "published", "draft": text, "text": text, "usage": usage, "edited": False,
           "published_at": now_iso(), "published_by": "auto"}
    r.update_session(sid, recap=rec)
    r.audit("system", "system", "recap_published", sid, {"model": RECAP_MODEL, **usage})
    log(sid, f"recap published: {len(text)} chars, {usage}")
    return rec
