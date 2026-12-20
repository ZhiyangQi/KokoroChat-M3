"""From LiveKit recordings to what ① needs: one playback video and a speaker-labelled transcript.

Input per recording stretch ("segment", one per time both people were in the room): one MP4 per person
(participant egress: that person's camera + microphone) and, when available, a room audio recording (room composite,
audio only) used as the common clock. Steps:

  1. align   – where each person's file starts on the segment timeline. With the room audio: cross-correlation of
               each person's audio against it (accurate to ~10 ms; a weak match is kept when LiveKit's file start
               times agree within 0.25 s). Otherwise: LiveKit's file start times.
  2. compose – side-by-side video (counselor left, client right) with both voices mixed, 1280x360 H.264/AAC.
  3. ASR     – each person's own audio track: voice activity detection (Silero VAD) → one utterance per stretch of
               speech → OpenAI transcription per utterance (so speaker labels are exact and times come from the VAD),
               in time order with the conversation just before as context (fewer homophone errors).
Segments are joined in time order. The result is written as the session's video + transcript and then finished by
pipeline.process_session (turns, fixed points, ① opens).
"""
import concurrent.futures as cf
import io
import json
import os
import shlex
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 16000
HERE = Path(__file__).resolve().parent
ASR_MODEL = os.environ.get("EVAL_ASR_MODEL_API", "gpt-transcribe")
ASR_PROMPT = "心理カウンセリングのロールプレイでの会話です。話し言葉のまま、相づちや言い淀みも含めて書き起こしてください。"
HALLUCINATIONS = ("ご視聴ありがとうございました", "チャンネル登録", "おやすみなさい。おやすみなさい")


# ---------------------------------------------------------------- audio helpers
FFMPEG_TIMEOUT = 20 * 60   # seconds for one ffmpeg/ffprobe step; a 60-minute session needs a few minutes
COMPOSE_TIMEOUT = 25 * 60  # the video composition (2026-11-28, was 20; the job's own limit is 60 min)
DECODE_THREADS = 3         # per input video decoder in compose (2026-11-28). With ffmpeg's default (CPUs + 1, about 10
                           # in the job), ffmpeg sometimes spun forever on one CPU when the first recording ended (one session)
                           # hung in 3 of 4 full runs and 4 of 6 short tests; with 3 threads, 14 of 14 runs finished
                           # (as on a 2-CPU machine). Hang seen with ffmpeg 7.1 and 6.1; fix tested with 6.1 (the image).
                           # Do not raise it without re-testing (`worker ffcheck`).
# 2026-11-30: another session still hung with 3 decoder threads, and also when pinned to 2 CPUs (always at the same point).
# Since 2026-11-30 (late morning) the picture and the sound are made in two runs (see compose), on all CPUs; run_watch()
# stops a run whose progress has stood still for STALL_SEC and starts it again; if a method still fails, the next one in
# COMPOSE_ORDER is used (see COMPOSE_METHODS). COMPOSE_CPUS > 0 pins ffmpeg to that many CPUs (0 = all).
# Fallbacks (2026-11-30, the researcher's order C → A → B, then 「失敗」): when a method fails (stalls on every try, runs
# out of time or ffmpeg errors), the next one is used. C is the fastest but hangs at the end on some recordings. (label, picture and sound separately?, CPUs (0 = all), tries, time limit per run)
COMPOSE_CPUS = int(os.environ.get("EVAL_COMPOSE_CPUS") or 0)
COMPOSE_METHODS = {
    "A": (True, COMPOSE_CPUS, 2, 15 * 60),    # separately, all CPUs: 6–8 min for ~50 min of recording
    "C": (False, COMPOSE_CPUS, 1, 15 * 60),   # the old single run, all CPUs: ~5 min, but some recordings hang at the end
    "B": (True, 2, 1, 25 * 60),               # separately, 2 CPUs: ~15–20 min
}
# EVAL_COMPOSE_ORDER (job env, e.g. `gcloud run jobs execute … --update-env-vars EVAL_COMPOSE_ORDER=C`) changes it for one
# run without a deploy; EVAL_COMPOSE_SPLIT=0 = "C" (kept from before).
COMPOSE_ORDER = os.environ.get("EVAL_COMPOSE_ORDER") or ("C" if os.environ.get("EVAL_COMPOSE_SPLIT") == "0" else "CAB")
COMPOSE_BUDGET = 45 * 60   # all methods together (the job's own limit is 60 min; download and transcription come first)
STALL_SEC = 120


class Stalled(RuntimeError):
    pass


def run_watch(cmd, timeout=COMPOSE_TIMEOUT, stall=STALL_SEC, cpus=None):
    """Run ffmpeg like run(), reading its -progress output: raises Stalled when the output time has not moved for
    `stall` seconds, RuntimeError on failure or after `timeout`. `cpus` = run it on that many CPUs only."""
    import threading
    import time
    cmd = cmd[:1] + ["-progress", "pipe:1", "-nostats"] + cmd[1:]
    pre = None
    if cpus:
        keep = set(sorted(os.sched_getaffinity(0))[:cpus])
        pre = lambda: os.sched_setaffinity(0, keep)  # noqa: E731
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, preexec_fn=pre)
    state = {"out": None, "at": time.time()}
    err = []

    def read_progress():
        for ln in p.stdout:
            k, _, v = ln.strip().partition("=")
            if k == "out_time_us" and v != state["out"]:
                state["out"], state["at"] = v, time.time()

    threading.Thread(target=read_progress, daemon=True).start()
    threading.Thread(target=lambda: err.extend(p.stderr), daemon=True).start()
    t0 = time.time()
    while p.poll() is None:
        time.sleep(1)
        now = time.time()
        if now - t0 > timeout:
            p.kill()
            p.wait()
            raise RuntimeError(f"{cmd[0]} took longer than {timeout // 60} minutes and was stopped")
        if now - state["at"] > stall:
            p.kill()
            p.wait()
            raise Stalled(f"{cmd[0]} made no progress for {stall} s (output at {int(state['out'] or 0) / 1e6:.0f} s)")
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {''.join(err)[-800:]}")


def run(cmd, timeout=FFMPEG_TIMEOUT):
    """Run ffmpeg/ffprobe; raises on failure or when it takes longer than `timeout` (a hang must not block the job)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{cmd[0]} took longer than {timeout // 60} minutes and was stopped")
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {p.stderr[-800:]}")
    return p.stdout


def probe(path):
    """{'duration': s, 'audio_start': s, 'video_start': s or None}"""
    j = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time:format=duration",
                        "-of", "json", str(path)]))
    out = {"duration": float(j["format"].get("duration") or 0), "audio_start": 0.0, "video_start": None}
    for s in j.get("streams", []):
        if s.get("codec_type") == "audio":
            out["audio_start"] = float(s.get("start_time") or 0)
        if s.get("codec_type") == "video":
            out["video_start"] = float(s.get("start_time") or 0)
    return out


def load_audio(path):
    """Mono 16 kHz float32 on the file's own timeline (t=0 = start of the file)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
                          "-af", "aresample=async=1:first_pts=0", "-f", "s16le", "-"], capture_output=True, check=True,
                         timeout=FFMPEG_TIMEOUT).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def wav_bytes(x):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


# ---------------------------------------------------------------- 1. alignment
def _envelope(x, hop=160):
    """10 ms RMS envelope (robust to codec differences between the person's file and the room mix)."""
    n = len(x) // hop
    e = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-9)
    e = np.log(e)
    return (e - e.mean()) / (e.std() + 1e-9)


def xcorr_offset(sig, ref, max_lag_s=30.0, window_s=600.0):
    """Where `sig` starts inside `ref` (seconds; negative = sig starts before ref) and a confidence score."""
    hop = 160
    a, b = _envelope(sig[: int(window_s * SR)]), _envelope(ref[: int((window_s + max_lag_s) * SR)])
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    lags = np.concatenate([np.arange(0, len(b)), np.arange(-len(a) + 1, 0)])
    cc = np.concatenate([c[: len(b)], c[n - len(a) + 1:]])
    ok = np.abs(lags) <= max_lag_s * SR / hop
    i = np.argmax(np.where(ok, cc, -np.inf))
    score = (cc[i] - cc[ok].mean()) / (cc[ok].std() + 1e-9)  # z-score of the peak; > 8 = clear match
    # refine with the raw waveform (±30 ms around the envelope peak)
    coarse = lags[i] * hop
    best, best_v = coarse, -np.inf
    seg = sig[SR * 5: SR * 65] if len(sig) > SR * 70 else sig
    off0 = SR * 5 if len(sig) > SR * 70 else 0
    for d in range(-480, 481, 8):
        st = coarse + off0 + d
        if st < 0 or st + len(seg) > len(ref):
            continue
        v = float(np.dot(seg, ref[st: st + len(seg)]))
        if v > best_v:
            best, best_v = coarse + d, v
    return best / SR, float(score)


# ---------------------------------------------------------------- 3. VAD + ASR
class SileroVAD:
    def __init__(self):
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 1; o.inter_op_num_threads = 1
        self.s = ort.InferenceSession(str(HERE / "data" / "silero_vad.onnx"), sess_options=o,
                                      providers=["CPUExecutionProvider"])

    def probs(self, x):
        win, ctx = 512, 64
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros((1, ctx), dtype=np.float32)
        sr = np.array(SR, dtype=np.int64)
        out = np.zeros(len(x) // win, dtype=np.float32)
        for k in range(len(out)):
            chunk = x[k * win:(k + 1) * win].reshape(1, -1)
            inp = np.concatenate([context, chunk], axis=1)
            p, state = self.s.run(None, {"input": inp, "state": state, "sr": sr})
            context = inp[:, -ctx:]
            out[k] = p[0, 0]
        return out  # one value per 32 ms


def speech_regions(x, vad=None, thr=0.5, neg=0.35, min_speech=0.25, min_gap=0.8, pad=(0.3, 0.2)):
    """Utterance-level speech stretches [(start, end)] in seconds; pauses shorter than min_gap stay inside.
    pad = (before, after): the VAD fires ~0.2-0.3 s after a soft onset ("ちょっと…"), so the start gets more room."""
    p = (vad or SileroVAD()).probs(x)
    step = 512 / SR
    regs, on, st = [], False, 0
    for k, v in enumerate(p):
        if not on and v >= thr:
            on, st = True, k
        elif on and v < neg:
            on = False
            regs.append([st * step, k * step])
    if on:
        regs.append([st * step, len(p) * step])
    merged = []
    for a, b in regs:
        if merged and a - merged[-1][1] < min_gap:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    dur = len(x) / SR
    return [(max(0.0, a - pad[0]), min(dur, b + pad[1])) for a, b in merged if b - a >= min_speech]


def openai_key():
    """OPENAI_API_KEY, or the Secret Manager secret named in EVAL_OPENAI_SECRET (Cloud Run job)."""
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    name = os.environ.get("EVAL_OPENAI_SECRET")
    if not name:
        raise RuntimeError("OpenAI API key is not configured")
    from .vault import secret_value
    return secret_value(name)


CTX_CHARS = 160   # how much of the preceding conversation goes into each request
CHUNK_MIN = 12    # at least this many utterances per parallel chunk
SEED = 2          # a chunk first transcribes this many preceding utterances, only to have them as context


def _asr_one(client, x, a, b, context=""):
    """Text of one speech stretch [a, b] (seconds on x's timeline), or "" for silence/hallucination.
    `context` = the conversation just before (both speakers, in order) so homophones resolve the way the talk goes."""
    audio = x[int(a * SR): int(b * SR)]
    if len(audio) < SR * 0.2:
        return ""
    for ctx in ((context, "") if context else ("",)):
        prompt = ASR_PROMPT + (f"\n直前の会話：{ctx[-CTX_CHARS:]}" if ctx else "")
        r = client.audio.transcriptions.create(model=ASR_MODEL, file=("u.wav", wav_bytes(audio), "audio/wav"),
                                               language="ja", prompt=prompt)
        text = (r.text or "").strip()
        if ctx and len(text) >= 6 and text in ctx:  # the model repeated the context instead of listening: retry without
            continue
        break
    if not text or any(h in text for h in HALLUCINATIONS) and (b - a) < 6:
        return ""
    return text


def transcribe_dialogue(audio, regions, offsets, client=None, workers=10, log=print):
    """audio/regions/offsets per role → [{speaker, start, end, text}] on the segment timeline.
    The utterances of both people are transcribed in time order, each with the conversation before it as context.
    For speed the timeline is cut into chunks that run in parallel; each chunk starts by transcribing the last few
    utterances of the previous chunk (context only), so no utterance goes without context."""
    from openai import OpenAI
    client = client or OpenAI(api_key=openai_key(), max_retries=4, timeout=120)
    items = sorted((offsets[r] + a, r, a, b) for r in regions for a, b in regions[r])
    n = len(items)
    k = max(1, min(workers, n // CHUNK_MIN))
    bounds = [(i * n // k, (i + 1) * n // k) for i in range(k)]

    def run_chunk(lo, hi):
        ctx, out = [], []
        for _, r, a, b in items[max(0, lo - SEED):lo]:
            t = _asr_one(client, audio[r], a, b)
            if t:
                ctx.append(t)
        for _, r, a, b in items[lo:hi]:
            t = _asr_one(client, audio[r], a, b, "".join(ctx))
            if t:
                ctx.append(t)
                out.append({"speaker": r, "start": round(a + offsets[r], 2), "end": round(b + offsets[r], 2), "text": t})
        return out

    utts = []
    with cf.ThreadPoolExecutor(k) as ex:
        for part in ex.map(lambda lh: run_chunk(*lh), bounds):
            utts += part
    for r in regions:
        log(f"ASR {r}: {len(regions[r])} regions → {sum(u['speaker'] == r for u in utts)} utterances")
    return sorted(utts, key=lambda u: u["start"])


# ---------------------------------------------------------------- 2. composition
def env_args(name):
    """Extra ffmpeg arguments from the environment (unset = none), for trying settings in the job without a deploy:
    EVAL_FF_GLOBAL_ARGS (after "ffmpeg"), EVAL_FF_IN_ARGS (before each -i), EVAL_FF_OUT_ARGS (before the output)."""
    return shlex.split(os.environ.get(name, ""))


def _retry(cmd, log, what, tries, cpus, timeout):
    """run_watch(), started again when it stalls (`tries` in all); RuntimeError when it never finishes."""
    for k in range(1, tries + 1):
        try:
            return run_watch(cmd, timeout=timeout, cpus=cpus)
        except Stalled as e:
            log(f"compose ({what}): {e} — try {k}/{tries}")
            if k == tries:
                raise RuntimeError(f"ffmpeg ({what}) stopped making progress {tries} times") from e


def compose(parts, out_path, duration, width=1280, height=360, fps=25, ss=0.0, runner=None, log=print):
    """parts: [{'path', 'offset', 'slot': 0|1}] — offset = where the file starts on the output timeline (s).
    Left slot 0 (counselor), right slot 1 (client). Both audio tracks are mixed.
    `ss` (tests only) skips that many seconds of every file; `duration` is then the remaining length.

    The picture and the sound are made by two ffmpeg runs and joined without re-encoding (-c copy, +faststart); each run
    is restarted when it stalls (_retry). With both in one filter graph, ffmpeg (6.1 and 7.1) sometimes spins forever on
    one CPU a few seconds before the end, when the first recording ends (two sessions — one of them every time, even on 2 CPUs),
    while the picture alone and the sound alone always finished: on 8 CPUs three affected sessions took 6–8 min
    (2026-11-30; the combined run on 2 CPUs took 20 min for one session). Same filters and settings as before, so the result is
    the same. EVAL_COMPOSE_SPLIT=0: one combined run (the old way). `runner` (tests): one combined run through it."""
    w2 = width // 2
    inputs = []
    for p in parts:
        inputs += ((["-ss", f"{ss:.3f}"] if ss else []) + ["-threads", str(DECODE_THREADS)] + env_args("EVAL_FF_IN_ARGS")
                   + ["-i", str(p["path"])])
    head = ["ffmpeg", "-v", "error", "-y"] + env_args("EVAL_FF_GLOBAL_ARGS") + inputs
    vflt = [f"color=c=black:s={width}x{height}:r={fps}:d={duration:.3f}[bg]"]
    last = "bg"
    for i, p in enumerate(parts):
        vflt.append(f"[{i}:v]scale={w2}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={w2}:{height}:(ow-iw)/2:(oh-ih)/2,setpts=PTS+{p['offset']:.3f}/TB[v{i}]")
        vflt.append(f"[{last}][v{i}]overlay={p['slot'] * w2}:0:eof_action=pass[o{i}]")
        last = f"o{i}"
    aflt, amix = [], []
    for i, p in enumerate(parts):
        ms = max(0, int(round(p["offset"] * 1000)))
        aflt.append(f"[{i}:a]aresample=async=1:first_pts=0,adelay={ms}|{ms}[a{i}]")
        amix.append(f"[a{i}]")
    aflt.append(f"{''.join(amix)}amix=inputs={len(parts)}:normalize=0:duration=longest,"
                f"apad,atrim=0:{duration:.3f}[aout]")
    venc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p", "-r", str(fps)]
    aenc = ["-c:a", "aac", "-b:a", "96k", "-ac", "1"]
    t = ["-t", f"{duration:.3f}"]
    combined = (head + ["-filter_complex", ";".join(vflt + aflt), "-map", f"[{last}]", "-map", "[aout]"] + t + venc
                + aenc + ["-movflags", "+faststart"] + env_args("EVAL_FF_OUT_ARGS") + [str(out_path)])
    if runner:
        return runner(combined, timeout=COMPOSE_TIMEOUT)
    import time
    out_path = Path(out_path)
    vtmp, atmp = out_path.with_name(out_path.stem + "_v.mp4"), out_path.with_name(out_path.stem + "_a.m4a")
    t0, errors = time.time(), []
    for label in COMPOSE_ORDER:
        split, cpus, tries, limit = COMPOSE_METHODS[label]
        left = COMPOSE_BUDGET - (time.time() - t0)
        if left < 180:
            errors.append(f"{label}: no time left")
            break
        limit = int(min(limit, left))
        try:
            if split:
                _retry(head + ["-filter_complex", ";".join(vflt), "-map", f"[{last}]", "-an"] + t + venc
                       + env_args("EVAL_FF_OUT_ARGS") + [str(vtmp)], log, f"{label} picture", tries, cpus, limit)
                _retry(head + ["-filter_complex", ";".join(aflt), "-map", "[aout]", "-vn"] + t + aenc + [str(atmp)], log,
                       f"{label} sound", tries, cpus, limit)
                run(["ffmpeg", "-v", "error", "-y", "-i", str(vtmp), "-i", str(atmp), "-map", "0:v:0", "-map", "1:a:0",
                     "-c", "copy", "-t", f"{duration:.3f}", "-movflags", "+faststart", str(out_path)])
            else:
                _retry(combined, log, f"{label} picture+sound", tries, cpus, limit)
            if len(errors):
                log(f"compose: done with method {label} after {', '.join(errors)}")
            return label
        except Exception as e:
            errors.append(f"{label} failed")
            log(f"compose: method {label} failed ({str(e)[:200]}) — next: {COMPOSE_ORDER[COMPOSE_ORDER.index(label) + 1:] or 'none'}")
        finally:
            for f in (vtmp, atmp):
                f.unlink(missing_ok=True)
    raise RuntimeError(f"映像の合成に失敗しました（{'・'.join(errors)}）")

def concat(paths, out_path):
    if len(paths) == 1:
        os.replace(paths[0], out_path)
        return
    lst = Path(out_path).with_suffix(".txt")
    lst.write_text("".join(f"file '{p}'\n" for p in paths))
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
         "-movflags", "+faststart", str(out_path)])


# ---------------------------------------------------------------- one segment, end to end
def process_segment(seg, workdir, log=print, client=None):
    """seg: {'files': {'counselor': {'path', 'started_ns'}, 'client': {...}}, 'ref': {'path', 'started_ns'} | None}
    Returns (video_path, duration, utterances on this segment's timeline, alignment info)."""
    workdir = Path(workdir)
    roles = [r for r in ("counselor", "client") if r in seg["files"]]
    audio = {r: load_audio(seg["files"][r]["path"]) for r in roles}
    info = {}
    if seg.get("ref"):
        ref = load_audio(seg["ref"]["path"])
        ref_ns = seg["ref"].get("started_ns") or 0
        for r in roles:
            off, score = xcorr_offset(audio[r], ref)
            info[r] = {"offset": off, "score": round(score, 1), "method": "xcorr"}
            if score < 8:  # weak peak (short or quiet recording): still fine when LiveKit's start times say the same
                f_ns = seg["files"][r].get("started_ns") or 0
                ts = (f_ns - ref_ns) / 1e9 if f_ns and ref_ns else None
                ok = ts is not None and score >= 3 and abs(off - ts) <= 0.25
                info[r]["method"] = "xcorr (checked with file times)" if ok else "bad"
        bad = [r for r in roles if info[r]["method"] == "bad"]
        if bad:
            log(f"alignment: low confidence for {bad}, using file times")
    else:
        bad = roles
    if bad:
        t0 = min(seg["files"][r]["started_ns"] for r in roles)
        for r in roles:
            info[r] = {"offset": (seg["files"][r]["started_ns"] - t0) / 1e9, "method": "timestamps"}
    base = min(info[r]["offset"] for r in roles)
    for r in roles:
        info[r]["offset"] = float(round(info[r]["offset"] - base, 3))
    duration = max(info[r]["offset"] + len(audio[r]) / SR for r in roles)
    log("alignment: " + ", ".join(f"{r} +{info[r]['offset']:.3f}s ({info[r]['method']})" for r in roles))
    with cf.ThreadPoolExecutor(len(roles)) as ex:
        regions = dict(zip(roles, ex.map(lambda r: speech_regions(audio[r], vad=SileroVAD()), roles)))
    with cf.ThreadPoolExecutor(1) as ex:
        fut = ex.submit(transcribe_dialogue, audio, regions, {r: info[r]["offset"] for r in roles}, client, log=log)
        out_path = workdir / f"seg_{seg.get('tag', 'x')}.mp4"
        info["compose"] = compose([{"path": seg["files"][r]["path"], "offset": info[r]["offset"],
                                    "slot": 0 if r == "counselor" else 1} for r in roles], out_path, duration, log=log)
        utts = fut.result()
    return out_path, duration, utts, info
