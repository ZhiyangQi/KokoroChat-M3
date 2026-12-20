"""Background work (Cloud Run job, or a thread when running locally).

  python -m app.worker process-live <session id> [--no-wait]
  python -m app.worker recap <session id> [--force]     (AI summary for 「前回のふりかえり」, recap.py)
  python -m app.worker ffcheck <session id> <counsellor offset s> <duration s> [<skip s>]
      compose that session's video once in /tmp, write nothing, print the ffmpeg version, progress and busiest
      threads every 30 s, and the time taken (EVAL_FF_*_ARGS: see livemedia.env_args)
      (checks ffmpeg in the job image; added 2026-11-28 after ffmpeg 7.1 hung on one session)
"""
import sys


def _thread_cpu(pid, prev):
    """Busiest threads of `pid` since the last call: "name:tid=cpu seconds" (from /proc)."""
    import os
    tick = os.sysconf("SC_CLK_TCK")
    now, out = {}, []
    for tid in os.listdir(f"/proc/{pid}/task"):
        try:
            name = open(f"/proc/{pid}/task/{tid}/comm").read().strip()
            f = open(f"/proc/{pid}/task/{tid}/stat").read().rsplit(")", 1)[1].split()
        except OSError:
            continue
        now[tid] = (int(f[11]) + int(f[12])) / tick
        out.append((now[tid] - prev.get(tid, 0), f"{name}:{tid}"))
    prev.clear()
    prev.update(now)
    return " ".join(f"{n}={d:.0f}" for d, n in sorted(out, reverse=True)[:4] if d >= 1)


def _watch_run(cmd, timeout):
    """Like livemedia.run, but prints ffmpeg's progress and the busiest threads every 30 s."""
    import subprocess, threading, time
    cmd = cmd[:1] + ["-progress", "pipe:1", "-nostats"] + cmd[1:]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    last, err, prev = {}, [], {}
    threading.Thread(target=lambda: [last.__setitem__(*ln.strip().partition("=")[::2]) for ln in p.stdout],
                     daemon=True).start()
    threading.Thread(target=lambda: err.extend(p.stderr), daemon=True).start()
    t0 = next_print = time.time()
    while p.poll() is None and time.time() - t0 < timeout:
        time.sleep(1)
        if p.poll() is None and time.time() >= next_print + 30:
            next_print = time.time()
            print(f"ffcheck t={time.time() - t0:.0f}s out_time={last.get('out_time')} frame={last.get('frame')} "
                  f"speed={last.get('speed')} threads: {_thread_cpu(p.pid, prev)}", flush=True)
    if p.poll() is None:
        p.kill()
        raise RuntimeError(f"ffcheck: still running after {timeout} s")
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed: {''.join(err)[-800:]}")


def ffcheck(sid, offset, duration, ss=0.0):
    import os, shutil, subprocess, tempfile, time
    from pathlib import Path
    from . import livemedia, storage
    st = storage.get()
    print(subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.split("\n")[0])
    cg = open("/sys/fs/cgroup/cpu.max").read().strip() if os.path.exists("/sys/fs/cgroup/cpu.max") else "-"
    print(f"cpu_count={os.cpu_count()} affinity={len(os.sched_getaffinity(0))} cpu.max={cg} ss={ss} "
          f"env: {[(k, v) for k, v in os.environ.items() if k.startswith('EVAL_FF_')]}", flush=True)
    names = sorted(f["name"] for f in st.list(f"sessions/{sid}/live/") if f["name"].endswith(".mp4"))
    who = lambda n: n.rsplit("_", 1)[-1]
    k = next(n for n in names if who(n).startswith(("K", "TK")))
    c = next(n for n in names if who(n).startswith(("C", "TC")))
    work = Path(tempfile.mkdtemp(prefix="ffcheck_"))
    try:
        parts = []
        for slot, (n, off) in enumerate(((k, offset), (c, 0.0))):
            dest = work / who(n)
            st.download(n, dest)
            parts.append({"path": dest, "offset": off, "slot": slot})
        t0 = time.time()
        # the real path (CPU pinning, stall watch, retries); EVAL_FFCHECK_DIAG=1 = progress + busiest threads instead
        diag = _watch_run if os.environ.get("EVAL_FFCHECK_DIAG") else None
        livemedia.compose(parts, work / "out.mp4", duration - ss, ss=ss, runner=diag, log=print)
        print(f"ffcheck {sid}: composed in {time.time() - t0:.0f} s, {(work / 'out.mp4').stat().st_size >> 20} MB")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv):
    if len(argv) >= 2 and argv[0] == "process-live":
        from .live_process import process_live
        process_live(argv[1], wait="--no-wait" not in argv)
    elif len(argv) >= 2 and argv[0] == "recap":
        from .recap import generate_for
        generate_for(argv[1], force="--force" in argv)
    elif len(argv) >= 4 and argv[0] == "ffcheck":
        ffcheck(argv[1], float(argv[2]), float(argv[3]), float(argv[4]) if len(argv) > 4 else 0.0)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
