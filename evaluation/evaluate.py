#!/usr/bin/env python3
"""Evaluate predictions of the clients' moment-level ratings in KokoroChat-M3.

Metrics (as in the paper):
  rho_w       within-session Spearman correlation: for each session and item, Spearman's rho between the predicted and
              the actual ratings at the session's ~20 moments; averaged over the six items within a session, then over
              sessions. A session whose prediction for an item is constant gets rho = 0 for that item; a session whose
              actual ratings for an item are constant is skipped for that item.
  rho_w (A), rho_w (B)
              the same over the A items (a1-a3, client's state) and the B items (b1-b3, reaction to the counselor).
  detrended rho_w
              rho_w after removing, within each session, the linear trend over time (time_sec) from both the
              predicted and the actual ratings of each item.
  MAE         mean absolute error on the original -3..+3 scale, over all moments and items.

Predictions: a JSON Lines file, one line per moment:
  {"session_id": "C01-S1", "utterance_id": 52, "a1": 1, "a2": 0.5, "a3": 1, "b1": 2, "b2": 1, "b3": 1}
Values may be real numbers. A moment without a prediction (or an item without a value) counts as 0, as for invalid
model outputs in the paper; the number of such moments is reported.

Usage:
  python evaluate.py --data DATA_DIR --pred predictions.jsonl [--fold 0 ...] [--per-session out.json]
  python evaluate.py --data DATA_DIR --pred a.jsonl --compare b.jsonl     # paired Wilcoxon test over sessions
  python evaluate.py --data DATA_DIR --baseline position --out position.jsonl
DATA_DIR is the data/ folder of https://huggingface.co/datasets/ZhiyangQi/KokoroChat-M3 (moment_ratings.jsonl,
dialogues.jsonl and folds.json are used). Requires numpy and scipy; the baselines also need scikit-learn.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

ITEMS = ["a1", "a2", "a3", "b1", "b2", "b3"]
TOL = 1e-6   # a prediction or rating whose standard deviation within a session is below this counts as constant


def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_data(data_dir, folds=None):
    """Moments sorted by session and time, with their ratings, time, relative time and fold."""
    data_dir = Path(data_dir)
    ratings = load_jsonl(data_dir / "moment_ratings.jsonl")
    duration = {d["session_id"]: d["duration_sec"] for d in load_jsonl(data_dir / "dialogues.jsonl")}
    split = json.load(open(data_dir / "folds.json", encoding="utf-8"))["folds"]
    fold_of = {k: int(f) for f, v in split.items() for k in v["counselors"]}
    rows = [r for r in ratings if folds is None or fold_of[r["counselor_id"]] in folds]
    rows.sort(key=lambda r: (r["session_id"], r["time_sec"]))
    return {
        "key": [(r["session_id"], r["utterance_id"]) for r in rows],
        "session": np.array([r["session_id"] for r in rows]),
        "time": np.array([r["time_sec"] for r in rows], float),
        "rel_time": np.array([r["time_sec"] / duration[r["session_id"]] for r in rows], float),
        "fold": np.array([fold_of[r["counselor_id"]] for r in rows]),
        "y": np.array([[r[k] for k in ITEMS] for r in rows], float),
    }


def load_predictions(path, keys):
    pred = {}
    for p in load_jsonl(path):
        k = (p["session_id"], int(p["utterance_id"]))
        if k in pred:
            sys.exit(f"{path}: more than one prediction for {k}")
        pred[k] = p
    known = set(keys)
    unknown = [k for k in pred if k not in known]
    out = np.zeros((len(keys), len(ITEMS)))
    missing = 0
    for i, k in enumerate(keys):
        p = pred.get(k)
        vals = [p.get(it) if p else None for it in ITEMS]
        if any(v is None for v in vals):
            missing += 1
        out[i] = [0.0 if v is None else float(v) for v in vals]
    return out, missing, unknown


def detrend(v, t):
    a = np.column_stack([t, np.ones_like(t)])
    coef, *_ = np.linalg.lstsq(a, v, rcond=None)
    return v - a @ coef


def rho_matrix(pred, data, detrended=False):
    """sessions x items matrix of within-session Spearman correlations (NaN where the actual ratings are constant)"""
    sessions = sorted(set(data["session"]))
    r = np.full((len(sessions), len(ITEMS)), np.nan)
    for i, s in enumerate(sessions):
        m = data["session"] == s
        for j in range(len(ITEMS)):
            y, p = data["y"][m, j], pred[m, j]
            if detrended:
                y, p = detrend(y, data["time"][m]), detrend(p, data["time"][m])
            if np.std(y) <= TOL:
                continue
            r[i, j] = 0.0 if np.std(p) <= TOL else stats.spearmanr(p, y).correlation
    return sessions, r


def evaluate(pred, data):
    sessions, r = rho_matrix(pred, data)
    _, rd = rho_matrix(pred, data, detrended=True)
    per_session = np.nanmean(r, 1)
    per_session_detr = np.nanmean(rd, 1)
    return {
        "rho_w": float(np.nanmean(per_session)),
        "rho_w_A": float(np.nanmean(np.nanmean(r[:, :3], 1))),
        "rho_w_B": float(np.nanmean(np.nanmean(r[:, 3:], 1))),
        "rho_w_detrended": float(np.nanmean(per_session_detr)),
        "MAE": float(np.abs(pred - data["y"]).mean()),
        "sessions": len(sessions),
        "moments": int(len(data["y"])),
        "per_session": {s: {"rho_w": float(a), "rho_w_detrended": float(b)}
                        for s, a, b in zip(sessions, per_session, per_session_detr)},
    }


def baseline(kind, data):
    """Cross-validated baseline over the folds in folds.json: each fold is predicted from the other folds.
    mean:     the mean rating of each item in the training folds.
    position: ridge regression of each item on the moment's relative time in the session (time_sec / duration_sec),
              trained on ratings centred within each training session, plus the training mean."""
    from sklearn.linear_model import RidgeCV
    from sklearn.preprocessing import StandardScaler
    y, pred = data["y"], np.zeros_like(data["y"])
    x = data["rel_time"][:, None]
    for f in sorted(set(data["fold"])):
        tr, te = data["fold"] != f, data["fold"] == f
        mu = y[tr].mean(0)
        if kind == "mean":
            pred[te] = mu
            continue
        yc = y[tr].copy()
        for s in set(data["session"][tr]):
            m = data["session"][tr] == s
            yc[m] -= yc[m].mean(0)
        sc = StandardScaler().fit(x[tr])
        model = RidgeCV(alphas=np.logspace(-2, 4, 25), alpha_per_target=True).fit(sc.transform(x[tr]), yc)
        pred[te] = model.predict(sc.transform(x[te])) + mu
    return pred


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True, help="the data/ folder of the KokoroChat-M3 dataset")
    ap.add_argument("--pred", help="predictions (JSON Lines)")
    ap.add_argument("--compare", help="second predictions file: paired Wilcoxon signed-rank test over sessions")
    ap.add_argument("--fold", type=int, nargs="+", choices=[0, 1, 2], help="evaluate only these folds (default: all)")
    ap.add_argument("--per-session", help="write per-session rho_w to this JSON file")
    ap.add_argument("--baseline", choices=["mean", "position"], help="write cross-validated baseline predictions")
    ap.add_argument("--out", help="output file for --baseline")
    a = ap.parse_args()

    if a.baseline:
        if not a.out:
            ap.error("--baseline needs --out")
        data = load_data(a.data)          # baselines are trained with all folds, then evaluated on any subset
        pred = baseline(a.baseline, data)
        with open(a.out, "w", encoding="utf-8") as f:
            for (sid, uid), p in zip(data["key"], pred):
                f.write(json.dumps({"session_id": sid, "utterance_id": uid,
                                    **{k: float(v) for k, v in zip(ITEMS, p)}}) + "\n")
        print(f"wrote {len(pred)} predictions to {a.out}")
        return
    if not a.pred:
        ap.error("give --pred (or --baseline)")

    data = load_data(a.data, set(a.fold) if a.fold else None)
    results = []
    for path in [a.pred] + ([a.compare] if a.compare else []):
        pred, missing, unknown = load_predictions(path, data["key"])
        r = evaluate(pred, data)
        results.append(r)
        print(f"{path}: {r['sessions']} sessions, {r['moments']} moments"
              f"{f', {missing} without a full prediction (counted as 0)' if missing else ''}"
              f"{f', {len(unknown)} predictions for moments not evaluated (ignored)' if unknown else ''}")
        print(f"  rho_w {r['rho_w']:.3f} (A {r['rho_w_A']:.3f}, B {r['rho_w_B']:.3f})   "
              f"detrended rho_w {r['rho_w_detrended']:.3f}   MAE {r['MAE']:.3f}")
    if a.compare:
        x, y = results
        for m in ("rho_w", "rho_w_detrended"):
            d = [(x["per_session"][s][m], y["per_session"][s][m]) for s in x["per_session"]]
            d = np.array([v for v in d if np.isfinite(v).all()])
            if np.all(d[:, 0] == d[:, 1]):
                print(f"  {m}: the same in all {len(d)} sessions, no test")
                continue
            p = stats.wilcoxon(d[:, 0], d[:, 1]).pvalue
            print(f"  Wilcoxon over {len(d)} sessions, {m}: p = {p:.4f}")
    if a.per_session:
        json.dump(results[0]["per_session"], open(a.per_session, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
