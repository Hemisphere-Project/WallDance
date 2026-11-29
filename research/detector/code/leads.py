#!/usr/bin/env python3
"""The leads table (results/leads.md + leads.csv) from results/leads.json (the hand-kept list of leads: tag, what it
simplifies or speeds up, status, note) + each run's score.json + results/timings.jsonl. Re-run after any change."""
import csv, json
from pathlib import Path

D = Path("/data/WallDance/tmp_analysis/detector-research")
R = D / "results"
LAPTOP_RATIO = 1.88   # laptop / 3090, FP16 yolo11l @ 1920x1056 engine only (P2 18.8 ms / 26/11 10.0 ms)


def load_score(tag, fname="score.json"):
    p = R / "runs" / tag / fname
    return json.loads(p.read_text()) if p.exists() else None


def timings():
    """per tag: the median over the rounds of its latest sitting (records within 3 h of its last one)"""
    import datetime as dt, statistics as st
    by = {}
    p = R / "timings.jsonl"
    if p.exists():
        for line in p.read_text().splitlines():
            r = json.loads(line)
            r["_t"] = dt.datetime.strptime(r["when"], "%Y-%m-%d %H:%M:%S")
            by.setdefault(r["tag"], []).append(r)
    T = {}
    for tag, rs in by.items():
        last = max(r["_t"] for r in rs)
        rs = [r for r in rs if (last - r["_t"]).total_seconds() < 3 * 3600]
        m = {k: {q: round(st.median(r[k][q] for r in rs), 2) for q in ("p50", "p95")} for k in ("engine", "pipeline")}
        m["gpu_others"] = rs[-1].get("gpu_others", []); m["rounds"] = len(rs); m["when"] = rs[-1]["when"]
        T[tag] = m
    return T


def best_conf(pool, fp_max=0.05):
    """the confidence with the best on-her at <= fp_max false boxes per frame"""
    ok = [(v, c) for c, v in pool["on"].items() if pool["fp"][c] <= fp_max]
    if not ok:
        return None, None
    v, c = max(ok)
    return c, v


def main():
    leads = json.loads((R / "leads.json").read_text())
    T = timings()
    rows = []
    for L in leads:
        S = load_score(L["run"], L.get("score", "score.json")) if L.get("run") else None
        S13 = load_score(L["run13"], L.get("score13", "score_all13.json")) if L.get("run13") else None
        row = {"lead": L["lead"], "what": L.get("what", ""), "sample": L.get("sample", ""), "status": L.get("status", ""),
               "note": L.get("note", "")}
        if S and "_pooled" in S:
            p = S["_pooled"]
            c = L.get("conf") or "0.15"
            row["conf"] = c
            row["on_her"] = round(100 * p["on"][c], 1)
            row["worst_take"] = round(100 * p["worst_on"][c], 1)
            row["fp_per_frame"] = round(p["fp"][c], 4)
            bc, bv = best_conf(p)
            row["best_conf"] = bc
            row["on_her_best"] = round(100 * bv, 1) if bv is not None else None
            for t in ("0.02", "0.05"):
                a = p.get("at_fp", {}).get(t)
                row[f"at_fp{t}"] = f"{100 * a['on']:.1f} (c {a['conf']})" if a else "—"
        if S13 and "_pooled" in S13:
            c = L.get("conf") or "0.15"
            row["on_her_13"] = round(100 * S13["_pooled"]["on"][c], 1)
            row["fp_13"] = round(S13["_pooled"]["fp"][c], 4)
        t = T.get(L.get("timing") or "")
        if t:
            row["engine_ms"] = f"{t['engine']['p50']} / {t['engine']['p95']}"
            row["pipeline_ms"] = f"{t['pipeline']['p50']} / {t['pipeline']['p95']}"
            row["laptop_p95_est"] = round(t["pipeline"]["p95"] * LAPTOP_RATIO, 1)
            row["timed_with"] = "worker.py" if any("python3" in o for o in t.get("gpu_others", [])) else "alone"
        rows.append(row)
    cols = ["lead", "what", "sample", "conf", "on_her", "worst_take", "fp_per_frame", "at_fp0.02", "at_fp0.05", "best_conf", "on_her_best",
            "on_her_13", "fp_13", "engine_ms", "pipeline_ms", "laptop_p95_est", "timed_with", "status", "note"]
    with open(R / "leads.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, cols); w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols})
    hdr = ["lead", "what it simplifies / speeds up", "sample", "on her % (conf)", "worst take", "false boxes / frame",
           "on her at ≤ 0.02 fp/frame", "on her at ≤ 0.05 fp/frame", "13 takes", "engine ms p50/p95", "pipeline ms p50/p95", "laptop p95 est.",
           "status"]
    md = ["| " + " | ".join(hdr) + " |", "|" + "---|" * len(hdr)]
    for r in rows:
        md.append("| " + " | ".join(str(x) for x in [
            r["lead"], r["what"], r.get("sample", ""),
            f"{r['on_her']} ({r['conf']})" if "on_her" in r else "",
            r.get("worst_take", ""), r.get("fp_per_frame", ""),
            r.get("at_fp0.02", ""), r.get("at_fp0.05", ""),
            f"{r['on_her_13']} (fp {r['fp_13']})" if "on_her_13" in r else "",
            r.get("engine_ms", ""), r.get("pipeline_ms", ""),
            f"{r['laptop_p95_est']}" + (" (shared)" if r.get("timed_with") == "worker.py" else "") if "laptop_p95_est" in r else "",
            (r["status"] + (f" — {r['note']}" if r["note"] else ""))]) + " |")
    head = ("# Leads table — walldance#t-064 detector research\n\n"
            "Generated by `code/leads.py` from `results/leads.json`, each run's `score.json` and `results/timings.jsonl`. "
            "On her = share of on-wall dancer-frames with a box on her (tests/truth_score.py rule) at the confidence shown; "
            "false boxes = boxes at that confidence inside the wall on no dancer, per frame. Every millisecond is a "
            "TensorRT engine on the RTX 3090 at batch 1; laptop estimate = pipeline p95 × 1.88.\n\n")
    (R / "leads.md").write_text(head + "\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
