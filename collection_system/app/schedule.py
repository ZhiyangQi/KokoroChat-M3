"""Weekly availability grid and weekly session times.

A slot is "d-HHMM": d = 0 (Mon) … 6 (Sun), HHMM = start of a 30-minute block, e.g. "1-1930" = Tuesday 19:30–20:00.
Clients mark the slots in which they can talk with a counselor online. A start time is offered to the counselor
when the client is free for SESSION_BLOCK_MIN minutes from it. The three sessions are on the same weekday and
time, one week apart.
"""
from datetime import date, datetime, timedelta

from .config import AVAIL_FROM_HOUR, AVAIL_TO_HOUR, JST, SCHEDULE_END_DATE, SESSION_BLOCK_MIN

DAYS = "月火水木金土日"
STEP = 30


def times():
    """['07:00', '07:30', …, '22:30']"""
    out, m = [], AVAIL_FROM_HOUR * 60
    while m < AVAIL_TO_HOUR * 60:
        out.append(f"{m // 60:02d}:{m % 60:02d}")
        m += STEP
    return out


def slot_id(d, hhmm):
    return f"{d}-{hhmm.replace(':', '')}"


ALL = {slot_id(d, t) for d in range(7) for t in times()}


def clean(slots):
    return sorted({s for s in (slots or []) if s in ALL}, key=lambda s: (int(s[0]), s[2:]))


def _mins(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[-2:])


def _hhmm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def valid_starts(slots):
    """Start times with SESSION_BLOCK_MIN free minutes: [(weekday, 'HH:MM')]."""
    have, need = set(slots or []), SESSION_BLOCK_MIN // STEP
    out = []
    for d in range(7):
        for t in times():
            m = _mins(t)
            if all(slot_id(d, _hhmm(m + k * STEP)) in have for k in range(need)):
                out.append((d, t))
    return out


def ranges(slots):
    """{weekday: ['19:00–22:00', …]} merged from consecutive slots."""
    by_day = {}
    for s in clean(slots):
        d, m = int(s[0]), _mins(s[2:])
        r = by_day.setdefault(d, [])
        if r and r[-1][1] == m:
            r[-1][1] = m + STEP
        else:
            r.append([m, m + STEP])
    return {d: [f"{_hhmm(a)}–{_hhmm(b)}" for a, b in r] for d, r in sorted(by_day.items())}


def hours(slots):
    return len(clean(slots)) * STEP / 60


def end_date():
    return date.fromisoformat(SCHEDULE_END_DATE) if SCHEDULE_END_DATE else None


def last_session(first):
    return first + timedelta(weeks=2)


def next_dates(weekday, n=12, after=None):
    """First-session dates (from tomorrow) on this weekday whose third session is still within the period."""
    d = (after or datetime.now(JST).date()) + timedelta(days=1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    out = [d + timedelta(weeks=i) for i in range(n)]
    end = end_date()
    return [x for x in out if not end or last_session(x) <= end]


def session_times(first, hhmm):
    """ISO datetimes of sessions 1–3: first date at hhmm, then +7 and +14 days."""
    f = first if isinstance(first, date) else date.fromisoformat(first)
    h, m = int(hhmm[:2]), int(hhmm[3:5])
    return [datetime(f.year, f.month, f.day, h, m, tzinfo=JST) + timedelta(weeks=i) for i in range(3)]


def earliest(slots, skip=None, after=None):
    """Earliest first session these slots allow, as the 3 session datetimes (or None when nothing fits the period).
    skip(times) -> True passes over a start (e.g. it clashes with the counselor's own sessions)."""
    best = None
    for d, t in valid_starts(slots):
        for first in next_dates(d, after=after):
            ts = session_times(first, t)
            if skip and skip(ts):
                continue
            if best is None or ts[0] < best[0]:
                best = ts
            break
    return best


def label(weekday, hhmm):
    return f"毎週{DAYS[weekday]}曜 {hhmm}〜"
