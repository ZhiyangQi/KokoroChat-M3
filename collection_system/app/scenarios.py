"""Role-play scenarios (persona sheets) that clients choose from.

data/scenarios.json holds the persona sheets (this repository ships two fictional examples).
Which client chose which scenario is kept in the setting "scenario_claims" ({no: {client_id, topic, at}}),
changed only inside a transaction so that a scenario is never given to two people and topic caps hold.
"""
import functools
import json
from pathlib import Path

from .config import SCENARIO_TOPIC_CAP

DATA = Path(__file__).resolve().parent / "data"
TOPICS = ["家庭内問題（夫婦以外）", "家庭内問題（夫婦）", "職場問題", "進路・キャリア問題", "学校問題", "恋愛問題",
          "人間関係", "心理的問題", "経済的問題", "身体的健康問題"]
BANDS = ["18〜29歳", "30〜49歳", "50歳以上"]
LIST_FIELDS = ("no", "age", "topic", "gender", "gender_label", "gender_flexible", "occupation", "intro")
DECADES = ["10代", "20代", "30代", "40代", "50代", "60代以上"]  # filter on the client's scenario list


def decade(sc):
    """'20代前半' → '20代', '18歳' → '10代', 60s and 70s → '60代以上'. (age_band, the source data's 3 bands, is
    kept in the data for sampling but never shown to participants: it made people think of e.g. a 19-year-old.)"""
    import re
    m = re.match(r"(\d)0代", sc["age"])
    d = int(m.group(1)) if m else (1 if sc["age"].endswith("歳") and sc["age"][:-1].isdigit() and int(sc["age"][:-1]) < 20 else 0)
    return "60代以上" if d >= 6 else f"{d}0代" if d else ""


@functools.lru_cache(maxsize=1)
def _load():
    items = json.load(open(DATA / "scenarios.json", encoding="utf-8"))
    return items, {s["no"]: s for s in items}


def all_scenarios():
    return _load()[0]


def get(no):
    return _load()[1].get(str(no or "").zfill(3)) if no else None


def topics():
    present = {s["topic"] for s in all_scenarios()}
    return [t for t in TOPICS if t in present] + sorted(present - set(TOPICS))


@functools.lru_cache(maxsize=1)
def common_rules():
    """[(heading, [("p", text) | ("ul", [items])])] from the shared rules text."""
    out = []
    for line in (DATA / "scenario_common_rules.txt").read_text(encoding="utf-8").splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        if line.startswith("【") and line.endswith("】"):
            out.append((line[1:-1], []))
        elif out and line.startswith("・"):
            blocks = out[-1][1]
            if not blocks or blocks[-1][0] != "ul":
                blocks.append(("ul", []))
            blocks[-1][1].append(line[1:])
        elif out:
            out[-1][1].append(("p", line))
    return out


def plays_as(s, gender):
    """Can a participant of this gender play the scenario?"""
    return not gender or s["gender_label"] == "男女どちらでも可" or gender in s["gender_label"]


def caps(settings_caps):
    c = {t: SCENARIO_TOPIC_CAP for t in topics()}
    c.update({t: int(v) for t, v in (settings_caps or {}).items() if t in c})
    return c


def availability(claims, topic_caps):
    """Per-topic counts and, for every scenario, why it cannot be chosen ('' when it can)."""
    counts = {t: 0 for t in topics()}
    for c in claims.values():
        counts[c["topic"]] = counts.get(c["topic"], 0) + 1
    why = {}
    for s in all_scenarios():
        if s["no"] in claims:
            why[s["no"]] = "taken"
        elif counts.get(s["topic"], 0) >= topic_caps.get(s["topic"], SCENARIO_TOPIC_CAP):
            why[s["no"]] = "full"
        else:
            why[s["no"]] = ""
    return counts, why


def claim_of(claims, client_id):
    for no, c in claims.items():
        if c.get("client_id") == client_id:
            return no
    return None
