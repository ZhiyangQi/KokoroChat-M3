"""Process a session's online-call recordings into the ① video + transcript (runs as a Cloud Run job).

  python -m app.worker process-live <session id>

1. wait until no recording has been running for IDLE_SEC (someone may rejoin) and every file is written
2. group the files into recording stretches by their start-time prefix (sessions/<sid>/live/<YYYYmmdd-HHMMSS>_…)
3. livemedia.process_segment for each stretch, join them, upload video + transcript
4. pipeline.process_session: turns, fixed points, ① opens for the client
"""
import asyncio
import json
import re
import shutil
import tempfile
import time
from pathlib import Path

from . import live, livemedia, pipeline, repo, storage
from datetime import datetime

from .config import AUTO_DONE_MIN, JST, RETRY_GAP_MIN
from .util import now_iso

IDLE_SEC = 60          # no recording may run for this long before processing (people may rejoin)
LOCK_SEC = 65 * 60     # a little longer than the job's own time limit (60 min), so a killed job blocks no longer
WAIT_MAX_SEC = 4 * 60  # both still in the room and recording after this: give up quietly; the next leave starts a new job
# The call is over (fewer than two people) but LiveKit is still writing the files: wait this long instead. A 51-min
# recording took 3.5 min to finish (one session, 2026-12-05); the 4-min wait gave up seconds too early and nobody left
# the room again to start another job.
FINISH_WAIT_MAX_SEC = 6 * 60
TAG = re.compile(r"/live/(\d{8}-\d{6})_(.+)\.(mp4|ogg)$")


def log(sid, msg):
    print(f"[{sid}] {msg}", flush=True)


def segments_from(recs, s):
    """Group LiveKit file records into stretches: [{'tag', 'files': {role: {...}}, 'ref': {...}|None}]."""
    role_of = {s["counselor_id"]: "counselor", s["client_id"]: "client"}
    segs = {}
    for r in recs:
        m = TAG.search(r["filename"] or "")
        if not m or r["status"] != "EGRESS_COMPLETE":
            continue
        tag, who = m.group(1), m.group(2)
        seg = segs.setdefault(tag, {"tag": tag, "files": {}, "ref": None})
        item = {"name": r["filename"], "started_ns": r["started_ns"]}
        if r["kind"] == "room" or who == "room":
            seg["ref"] = item
        elif role_of.get(r["identity"] or who):
            seg["files"][role_of[r["identity"] or who]] = item
    return [segs[t] for t in sorted(segs) if segs[t]["files"]]


class Discarded(Exception):
    """運営 discarded this session's recordings while the job was running: stop without writing anything."""


def stretch_times(seg):
    """(start, end) of a stretch in seconds: start from its tag (JST wall clock), end = start + longest file."""
    start = datetime.strptime(seg["tag"], "%Y%m%d-%H%M%S").replace(tzinfo=JST).timestamp()
    longest = 0.0
    for item in list(seg["files"].values()) + ([seg["ref"]] if seg["ref"] else []):
        try:
            longest = max(longest, livemedia.probe(item["path"])["duration"])
        except Exception:
            pass
    return start, start + longest


def choose_attempt(segs, times, gap_sec=RETRY_GAP_MIN * 60, full_sec=AUTO_DONE_MIN * 60):
    """Split the stretches into attempts wherever nobody recorded for more than `gap_sec` (RETRY_GAP_MIN), and keep only
    one attempt: the latest that reached `full_sec`, else the latest one.
    Returns (stretches to process, stretches left out). Example: a 5-minute try that failed in the morning and a full
    session in the evening → only the evening is processed."""
    attempts = []
    for seg, (a, b) in zip(segs, times):
        if not attempts or a - attempts[-1]["end"] > gap_sec:
            attempts.append({"segs": [], "end": b, "dur": 0.0})
        attempts[-1]["segs"].append(seg)
        attempts[-1]["end"] = max(attempts[-1]["end"], b)
        attempts[-1]["dur"] += b - a
    full = [x for x in attempts if x["dur"] >= full_sec]
    keep = (full or attempts)[-1]["segs"]
    return keep, [s for s in segs if s not in keep]


def drop_missing(recs, sid, st):
    """Keep only recordings whose file is still in the bucket. LiveKit keeps listing the recordings of a room after 運営
    deleted them (「録画を破棄する」, or the reset on 2026-11-25), and downloading those would fail the whole job
    (one session on 2026-11-27). Returns (kept, names of the missing ones)."""
    present = {f["name"] for f in st.list(f"sessions/{sid}/live/")}
    keep = [x for x in recs if x["filename"] in present]
    return keep, [x["filename"].rsplit("/", 1)[-1] for x in recs if x["filename"] not in present]


def records_from_storage(sid, st):
    """The same records as live.room_recordings, rebuilt from the bucket (LiveKit keeps its list only for a while).
    Start times come from LiveKit's manifests (EG_*.json) when present; the room audio corrects them anyway."""
    names = [f["name"] for f in st.list(f"sessions/{sid}/live/")]
    started = {}
    for n in names:
        if n.rsplit("/", 1)[-1].startswith("EG_") and n.endswith(".json"):
            try:
                m = json.loads(st.read_bytes(n))
                for f in m.get("files", []):
                    started[f.get("filename")] = int(m.get("started_at") or 0)
            except Exception:
                pass
    out = []
    for n in names:
        m = TAG.search(n)
        if not m:
            continue
        room = m.group(2) == "room"
        out.append({"egress_id": "", "kind": "room" if room else "participant", "identity": "" if room else m.group(2),
                    "status": "EGRESS_COMPLETE", "filename": n, "started_ns": started.get(n, 0), "ended_ns": 0,
                    "duration_ns": 0, "error": ""})
    return out


def wait_until_idle(sid, log_=log):
    quiet_since, t0 = None, time.time()
    while True:
        people, active = asyncio.run(live.room_activity(sid))
        if active == 0:  # recording stopped (someone left) and LiveKit has written the files
            quiet_since = quiet_since or time.time()
            if time.time() - quiet_since >= IDLE_SEC:
                return True
        else:
            quiet_since = None
        waited = time.time() - t0
        if waited >= FINISH_WAIT_MAX_SEC or (waited >= WAIT_MAX_SEC and people >= 2):
            break
        time.sleep(10)
    log_(sid, "room is still in use — leaving it for the next job")
    return False


SEGMENT_RETRY_WITHIN = 20 * 60   # a segment that fails this soon after the job started is processed once more


def segment_with_retry(seg, work, sid, t_job):
    """livemedia.process_segment, once more if it fails early enough (2026-11-30): a passing problem (the network, the
    speech-recognition service) then does not leave the session 「失敗」. Composition problems are handled inside
    (methods A → C → B), so a late failure is not repeated (the job's own limit is 60 min)."""
    import time
    try:
        return livemedia.process_segment(seg, work, log=lambda m: log(sid, m))
    except Exception as e:
        if time.time() - t_job > SEGMENT_RETRY_WITHIN:
            raise
        log(sid, f"segment {seg.get('tag')} failed ({str(e)[:200]}) — trying it once more")
        repo.get().audit("system", "system", "live_process_retry", sid, {"error": str(e)[:300]})
        return livemedia.process_segment(seg, work, log=lambda m: log(sid, m))


def process_live(sid, wait=True):
    import time
    t_job = time.time()
    r, st = repo.get(), storage.get()
    s = r.get_session(sid)
    if not s:
        raise SystemExit(f"no session {sid}")

    gen = s.get("live_gen") or 0   # 運営's 「録画を破棄」 raises it: then this job must not write anything

    def alive():
        if ((r.get_session(sid) or {}).get("live_gen") or 0) != gen:
            raise Discarded()

    def status(state, msg=""):
        alive()
        r.update_session(sid, proc_status=state, proc_message=msg)

    lock = r.acquire_lock(f"proc_{sid}", LOCK_SEC)
    if not lock:
        log(sid, "already being processed")
        return
    work = Path(tempfile.mkdtemp(prefix=f"live_{sid}_"))
    try:
        if any(p.get("first_at") for p in r.list_points(sid)):
            log(sid, "① already started — not replacing the video")
            r.update_session(sid, live_note="新しい録画がありますが、① がすでに始まっているため差し替えていません")
            return
        before = (s.get("proc_status"), s.get("proc_message", ""))
        status("processing", "セッションの終了を待っています")
        if wait and not wait_until_idle(sid):
            r.update_session(sid, proc_status=before[0] or "none", proc_message=before[1], live_job_at=None)
            return
        try:
            recs = asyncio.run(live.room_recordings(sid))
        except Exception as e:
            log(sid, f"LiveKit list failed: {e}")
            recs = []
        known = {x["filename"] for x in recs}
        recs += [x for x in records_from_storage(sid, st) if x["filename"] not in known]
        recs, gone = drop_missing(recs, sid, st)
        if gone:
            log(sid, f"skipped {len(gone)} recordings that are no longer in storage (deleted earlier): {gone[:6]}")
        segs = segments_from(recs, s)
        if not segs:
            status("error", "この回の録画が見つかりません")
            return
        status("processing", f"録画をまとめています（{len(segs)}区間）")
        for seg in segs:
            for item in list(seg["files"].values()) + ([seg["ref"]] if seg["ref"] else []):
                item["path"] = work / Path(item["name"]).name
                st.download(item["name"], item["path"])
        segs, left_out = choose_attempt(segs, [stretch_times(x) for x in segs])
        if left_out:
            log(sid, f"left out (an earlier try, {RETRY_GAP_MIN}+ minutes before): {[x['tag'] for x in left_out]}")
        parts, utts, offset, methods = [], [], 0.0, []
        for i, seg in enumerate(segs, 1):
            status("processing", f"録画をまとめ、文字起こしをしています（{i}/{len(segs)}）")
            video, dur, u, info = segment_with_retry(seg, work, sid, t_job)
            methods.append(info.get("compose"))
            parts.append(video)
            utts += [dict(x, start=round(x["start"] + offset, 2), end=round(x["end"] + offset, 2)) for x in u]
            offset += dur
            log(sid, f"segment {seg['tag']}: {dur:.1f}s, {len(u)} utterances, {info}")
            for item in list(seg["files"].values()) + ([seg["ref"]] if seg["ref"] else []):
                item["path"].unlink(missing_ok=True)
        alive()
        final = work / "video.mp4"
        livemedia.concat([str(p) for p in parts], str(final))
        alive()
        vname, tname = f"sessions/{sid}/video_live.mp4", f"sessions/{sid}/transcript_live.json"
        st.upload_file(final, vname)
        st.write_bytes(tname, json.dumps({"utterances": utts}, ensure_ascii=False).encode("utf-8"))
        r.set_media(sid, "video", {"path": vname, "name": "video_live.mp4", "size": final.stat().st_size, "at": now_iso()})
        r.set_media(sid, "transcript", {"path": tname, "name": "transcript_live.json", "at": now_iso()})
        # every stretch looked at counts as handled (left-out ones too, so they do not start new jobs again)
        r.update_session(sid, client_duration=round(offset, 2), speaker_hint="",
                         live_processed={"tags": [x["tag"] for x in segs + left_out], "used": [x["tag"] for x in segs],
                                         "left_out": [x["tag"] for x in left_out], "at": now_iso(), "utterances": len(utts),
                                         "compose": methods})
        # too short to be a session (e.g. the connection failed after a few minutes): keep the video for 運営,
        # but do not open ① for the client (a researcher can discard it so the pair can start again)
        if offset < AUTO_DONE_MIN * 60:
            status("short", f"録画が {offset / 60:.0f} 分と短いため、① はまだ開いていません（運営が確認してください）")
            r.audit("system", "system", "live_short", sid, {"minutes": round(offset / 60, 1)})
            log(sid, f"short recording ({offset:.0f}s): ① not opened")
            return
        # a full session has been recorded: mark it 実施済み, which closes its room and opens the next session's
        if offset >= AUTO_DONE_MIN * 60 and (r.get_session(sid) or {}).get("status") == "scheduled":
            r.update_session(sid, status="done")
            r.audit("system", "system", "status", sid, {"from": "scheduled", "to": "done",
                                                        "reason": f"録画 {offset / 60:.0f} 分の処理が終わったため自動で変更"})
        alive()
        pipeline.process_session(sid, actor="live")
        log(sid, f"done: {offset:.1f}s, {len(utts)} utterances")
        try:   # draft of 「前回のふりかえり」 for the client (published by a researcher); never fails the processing
            from .recap import generate_for
            generate_for(sid, log=log)
        except Exception as e:
            log(sid, f"recap failed: {e}")
    except Discarded:
        log(sid, "recordings were discarded by 運営 while processing — stopped without writing")
    except Exception as e:
        try:
            status("error", f"録画の処理に失敗しました：{str(e)[:250]}")
        except Discarded:
            return
        r.audit("system", "system", "live_process_error", sid, {"error": str(e)[:500]})
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
        r.release_lock(f"proc_{sid}", lock)
