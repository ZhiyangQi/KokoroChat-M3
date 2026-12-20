"""Recording processing: transcript → turns → 10 fixed points.

Sources of a speaker-labelled transcript (first available wins):
  1. an uploaded transcript file (.json / .csv / .vtt / .srt)
  2. speech recognition on per-speaker audio tracks
     (Zoom: "Record a separate audio file for each participant")
Mixed audio alone is not enough: speakers would be unknown.
"""
import csv
import json
import re
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

from . import repo, storage
from .config import ASR_BACKEND, ASR_MODEL, DEADLINE_HOURS, FIXED_MIN_GAP_SEC, N_FIXED
from .util import now, now_iso

# ---------------------------------------------------------------- transcript parsing
_CO = {"counselor", "co", "cou", "カウンセラー", "t", "therapist", "th"}
_CL = {"client", "cl", "クライエント", "クライエント役", "相談者"}


def _speaker(raw, counselor_names):
    s = (raw or "").strip()
    low = s.lower()
    if low in _CO:
        return "counselor"
    if low in _CL:
        return "client"
    for n in counselor_names:
        if n and n in s:
            return "counselor"
    return "client" if s else None


def _ts(v):
    """'00:01:02.345', '01:02,3', '62.3' → seconds."""
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).strip().replace(",", ".")
    if ":" not in v:
        return float(v)
    parts = [float(p) for p in v.split(":")]
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


def parse_transcript(text, ext, counselor_names=()):
    """text: file contents, ext: '.json' / '.csv' / '.vtt' / '.srt'"""
    ext = ext.lower()
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    text = text.lstrip("\ufeff")
    segs = []
    if ext == ".json":
        obj = json.loads(text)
        rows = obj.get("utterances", obj.get("segments", [])) if isinstance(obj, dict) else obj
        for r in rows:
            segs.append({"speaker": _speaker(r.get("speaker"), counselor_names),
                         "start": _ts(r["start"]), "end": _ts(r["end"]), "text": str(r.get("text", "")).strip()})
    elif ext == ".csv":
        for r in csv.DictReader(text.splitlines()):
            segs.append({"speaker": _speaker(r.get("speaker"), counselor_names),
                         "start": _ts(r["start"]), "end": _ts(r["end"]), "text": (r.get("text") or "").strip()})
    elif ext in (".vtt", ".srt"):
        blocks = re.split(r"\n\s*\n", text.replace("\r", ""))
        for b in blocks:
            lines = [l for l in b.split("\n") if l.strip()]
            for i, l in enumerate(lines):
                m = re.match(r"\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", l)
                if m:
                    body = " ".join(lines[i + 1:]).strip()
                    sp = None
                    mm = re.match(r"^(.{1,40}?)[:：]\s*(.*)$", body)
                    if mm:
                        sp, body = mm.group(1), mm.group(2)
                    segs.append({"speaker": _speaker(sp, counselor_names),
                                 "start": _ts(m.group(1)), "end": _ts(m.group(2)), "text": body})
                    break
    else:
        raise ValueError(f"未対応の形式です: {ext}（.json / .csv / .vtt / .srt）")
    segs = [s for s in segs if s["text"]]
    if not segs:
        raise ValueError("発話が見つかりませんでした")
    unknown = sum(1 for s in segs if s["speaker"] is None)
    if unknown:
        raise ValueError(f"話者が判別できない発話が {unknown} 件あります（VTT の場合は「名前: 発話」の形式と、カウンセラーの表示名の指定が必要です）")
    return segs


# ---------------------------------------------------------------- speech recognition
def asr_backend():
    want = ASR_BACKEND
    if want == "none":
        return None
    for name in (["faster-whisper", "mlx-whisper"] if want == "auto" else [want]):
        try:
            if name == "faster-whisper":
                import faster_whisper  # noqa: F401
            elif name == "mlx-whisper":
                import mlx_whisper  # noqa: F401
            return name
        except Exception:
            continue
    return None


def run_asr(audio_path):
    backend = asr_backend()
    if backend == "faster-whisper":
        from faster_whisper import WhisperModel
        model = WhisperModel(ASR_MODEL or "large-v3", device="auto", compute_type="auto")
        segments, _ = model.transcribe(str(audio_path), language="ja", vad_filter=True)
        return [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segments if s.text.strip()]
    if backend == "mlx-whisper":
        import mlx_whisper
        out = mlx_whisper.transcribe(str(audio_path), language="ja",
                                     path_or_hf_repo=ASR_MODEL or "mlx-community/whisper-large-v3-turbo")
        return [{"start": s["start"], "end": s["end"], "text": s["text"].strip()}
                for s in out["segments"] if s["text"].strip()]
    raise RuntimeError("音声認識が利用できません（faster-whisper または mlx-whisper をインストールしてください）")


# ---------------------------------------------------------------- turns
_BC = {"はい", "うん", "ええ", "うんうん", "はいはい", "ええええ", "そうですね", "なるほど", "そうなんですね",
       "そうですか", "へえ", "へー", "ああ", "あー", "はあ", "ふーん", "そっか", "そうか", "ね"}
_PUNCT = re.compile(r"[\s、。，．,.!！?？…・ー〜~「」『』（）()]+")


def _norm(t):
    return _PUNCT.sub("", t)


# Backchannel words (after _norm, which also drops 「ー」: あー → あ, ふーん → ふん). Used only to keep fixed points off
# counsellor turns that say nothing else (2026-11-29): build_turns flags only exact _BC matches, so repeated ones
# (うんうんうんうん, はいうんうん, うんそうですよね) stay counsellor turns, and 41 of the first 200 fixed points were such
# turns. Turn building itself is unchanged, so all sessions keep the same segmentation.
_BC_WORDS = sorted({"うん", "はい", "ええ", "ああ", "あ", "はあ", "へえ", "へ", "ふん", "ほう", "おお", "え", "そう", "そうね",
                    "そうですね", "そうですよね", "ですよね", "ですね", "そうなんですね", "そうなんですか", "そうですか",
                    "そうなんだ", "なるほど", "そっか", "そうか", "ね", "ねえ", "たしかに", "確かに"}, key=len, reverse=True)
_BC_RE = re.compile("^(?:" + "|".join(map(re.escape, _BC_WORDS)) + ")+$")


def bc_only(text):
    """True when the text is nothing but backchannel words (「うんうんうん」「はい、うん」「うん、そうですよね」)."""
    n = _norm(text or "")
    return bool(n) and bool(_BC_RE.match(n))


FIXED_MIN_CHARS = 6   # a fixed point's counsellor turn needs this many characters (without punctuation) …


def substantive(u):
    """… and must not be only backchannel words (ASR fragments like 「し。はい。」 are too short)."""
    return len(_norm(u.get("text") or "")) >= FIXED_MIN_CHARS and not bc_only(u.get("text"))


def build_turns(segs):
    """Merge consecutive segments of the same speaker into turns.
    Short backchannels ("うん", "はい") from the listener inside the other speaker's turn
    are kept but flagged is_bc and do not break the turn."""
    segs = sorted(segs, key=lambda s: (s["start"], s["end"]))
    turns, out = [], []
    for s in segs:
        n = _norm(s["text"])
        if turns and s["speaker"] != turns[-1]["speaker"] and n in _BC:
            last = turns[-1]
            overlaps = s["start"] < last["end"]
            asked = last["text"].rstrip().endswith(("？", "?", "か", "か。", "ね？"))
            if overlaps or not asked:
                out.append(dict(s, is_bc=1))
                continue
        if turns and turns[-1]["speaker"] == s["speaker"]:
            t = turns[-1]
            t["end"] = max(t["end"], s["end"])
            t["text"] = t["text"] + s["text"]
            continue
        t = dict(s, is_bc=0)
        turns.append(t)
        out.append(t)
    out.sort(key=lambda s: (s["start"], s["end"]))
    return out


def choose_fixed_points(utts, duration, n=N_FIXED):
    """utts: list of dict(idx, speaker, start, end, is_bc). Returns idx of counselor turns.
    Targets are evenly spaced (duration*k/(n+1)); each snaps to the nearest counselor turn
    that sits in a client → counselor → client triple (anchor = end of the counselor turn).
    Counselor turns that are only backchannel words or very short (`substantive`) are never chosen when anything else
    is left (2026-11-29)."""
    turns = [u for u in utts if not u["is_bc"]]
    triple = [cur for prev, cur, nxt in zip(turns, turns[1:], turns[2:])
              if prev["speaker"] == "client" and cur["speaker"] == "counselor" and nxt["speaker"] == "client"
              and substantive(cur)]
    any_co = [u for u in turns if u["speaker"] == "counselor"]
    chosen = []
    gap = min(FIXED_MIN_GAP_SEC, 0.5 * duration / (n + 1))
    for k in range(1, n + 1):
        target = duration * k / (n + 1)
        last = chosen[-1]["end"] if chosen else -1e9
        pool = [u for u in triple if u["end"] > last + gap]
        if not pool:
            pool = [u for u in any_co if u["end"] > last and u not in chosen]
            if any(substantive(u) for u in pool):
                pool = [u for u in pool if substantive(u)]
        if not pool:
            break
        best = min(pool, key=lambda u: abs(u["end"] - target))
        chosen.append(best)
    return [u["idx"] for u in chosen]


def probe_duration(path):
    if not shutil.which("ffprobe"):
        return None
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, timeout=60)
        return float(out.stdout.strip())
    except Exception:
        return None


# ---------------------------------------------------------------- main job
def needs_background(session):
    """Speech recognition is slow: run it in a background thread (local use only)."""
    media = session.get("media", {})
    return "transcript" not in media and "audio_client" in media and "audio_counselor" in media and bool(asr_backend())


def process_session(sid, actor="system"):
    r = repo.get()
    st = storage.get()

    def status(state, msg=""):
        r.update_session(sid, proc_status=state, proc_message=msg)

    try:
        status("processing", "文字起こしを準備しています")
        s = r.get_session(sid)
        media = s.get("media", {})
        names = [n.strip() for n in re.split(r"[,、，]", s.get("speaker_hint") or "") if n.strip()]
        if "video" not in media:
            status("error", "録画ファイルがありません")
            return
        if "transcript" in media:
            name = media["transcript"]["path"]
            segs = parse_transcript(st.read_bytes(name), Path(name).suffix, names)
        elif "audio_client" in media and "audio_counselor" in media and asr_backend() and st.kind == "local":
            segs = []
            for kind, sp in (("audio_client", "client"), ("audio_counselor", "counselor")):
                status("processing", f"音声認識中（{'クライエント' if sp == 'client' else 'カウンセラー'}）")
                segs += [dict(x, speaker=sp) for x in run_asr(st.local_file(media[kind]["path"]))]
        else:
            msg = ("話者別の文字起こしがありません。文字起こしファイル、または話者別の音声ファイル2つをアップロードしてください"
                   + ("" if asr_backend() else "（このサーバーでは音声認識は使えません）"))
            status("needs_transcript", msg)
            return

        utts = build_turns(segs)
        for i, u in enumerate(utts):
            u["idx"] = i
        local_video = st.local_file(media["video"]["path"])
        duration = (s.get("client_duration") or (probe_duration(local_video) if local_video else None)
                    or max(u["end"] for u in utts))
        fixed = choose_fixed_points(utts, duration)
        if len(fixed) < N_FIXED:
            status("error", f"固定点を {N_FIXED} 個作れませんでした（{len(fixed)} 個）。発話が少なすぎる可能性があります")
            return
        ready = now()
        due = ready + timedelta(hours=DEADLINE_HOURS)
        by_idx = {u["idx"]: u for u in utts}
        clean = [{k: u[k] for k in ("idx", "speaker", "start", "end", "text", "is_bc")} for u in utts]
        r.replace_processing(sid, clean, [{"utt_idx": i, "t": by_idx[i]["end"]} for i in fixed], {
            "proc_status": "ready", "proc_message": f"{sum(1 for u in utts if not u['is_bc'])} ターン",
            "duration": duration, "ready_at": ready.isoformat(timespec="seconds"),
            "due_at": due.isoformat(timespec="seconds"), "tp_done_at": None})
        r.audit(actor, "system", "process_done", sid, {"turns": len(utts), "fixed": fixed, "duration": duration})
        r.notify(s["client_id"], "時点評価の準備ができました",
                 f"セッション{s['session_no']}の録画の準備ができました。{due.strftime('%m/%d %H:%M')} までに、録画を見ながらの時点評価をお願いします。")
    except Exception as e:  # keep the server alive; show the message on the dashboard
        status("error", str(e)[:300])
        r.audit(actor, "system", "process_error", sid, {"error": str(e)[:500]})
