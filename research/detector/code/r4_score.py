#!/usr/bin/env python3
"""R4 scorer: the emitted (identity-slot, OSC) points of a replay against the 08/10 truth.

Per take and pooled, on-wall dancer-frames (truth state < 2, off the roof — truth_score's « wall » base):
  point_on    share with an emitted point on her (truth_score's on() rule; in contact (state 1) a point on the shared
              group counts for both dancers, the Cordée KPI rule)
  err         |point - truth centroid| / H on own-group frames (state 0) with a matched point: median, p95
  gaps        per dancer, runs of consecutive frames without a point on her: count over 0.5 s, per minute, longest (s)
  jitter      per emitted slot id, |p(t+1) - 2 p(t) + p(t-1)| over three consecutive frames with that id: median, p95 (px)
  off         emitted points on no present dancer, per frame
  id_changes  changes of the slot id matched to a dancer between matched frames, per dancer-minute; and those within
              10 frames of a contact frame
  r4_score.py <runs dir> <tag> [--stems ...] [--json out]
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import score as SC  # noqa: E402
TS = SC.TS


def score_take(path, stem, shift_k=0.0):
    """shift_k: the emitted point moved up by shift_k x its box height (a box-centre offset correction)"""
    T = SC.truth(stem)
    H = T.h_take
    fps = float(T.meta.get("fps") or 17.0)
    roof_y = TS.ROOF[T.size] + 100
    rows = list(TS.read_jsonl(path))
    on_flags = {}            # dancer -> list of (frame, on, base)
    errs, offs, jit = [], [], []
    slot_hist = {}           # slot id -> {frame: (x, y)}
    match_id = {}            # dancer -> list of (frame, slot id, contact)
    n_frames = 0
    for r in rows:
        f = int(r["frame"])
        present = T.at(f)
        em = (r.get("emitted") or {}).get("tracks", [])
        pts = [(t["centroid"][0], t["centroid"][1] - shift_k * t["bbox"][3], 1.0) for t in em]
        for t, q in zip(em, pts):
            slot_hist.setdefault(int(t["id"]), {})[f] = (q[0], q[1])
        dz = [((p[0], p[1]), b) for _, p, b, _, _ in present]
        m = TS.assign(pts, dz, H)
        n_frames += 1
        offs.append(sum(1 for x, y, _ in pts if not any(TS.on(x, y, pp, bb, H) for pp, bb in dz)))
        for i, (d, p, b, _, _) in enumerate(present):
            base = p[2] < 2 and p[1] >= roof_y
            on = i in m
            if not on and p[2] == 1:
                on = any(TS.on(x, y, (p[0], p[1]), b, H) for x, y, _ in pts)
            on_flags.setdefault(int(d), []).append((f, on, base))
            if i in m:
                x, y, _ = pts[m[i]]
                if p[2] == 0 and base:
                    errs.append(math.hypot(x - p[0], y - p[1]) / H)
                match_id.setdefault(int(d), []).append((f, int(em[m[i]]["id"]), p[2] == 1))
    # gaps: runs of off frames inside unbroken base stretches
    gap_frames = 0.5 * fps
    base_n, on_n = 0, 0
    gaps, longest, longest_where = 0, 0.0, None
    for d, seq in on_flags.items():
        run, prev_f = 0, None
        for f, on, base in seq:
            broken = (not base) or (prev_f is not None and f != prev_f + 1)
            if broken or on:
                if run >= gap_frames:
                    gaps += 1
                if run / fps > longest:
                    longest, longest_where = run / fps, (d, f)
                run = 0
            if base:
                base_n += 1; on_n += on
                if not on:
                    run += 1
            prev_f = f
        if run >= gap_frames:
            gaps += 1
        longest = max(longest, run / fps)
    # jitter
    for sid, h in slot_hist.items():
        fr = sorted(h)
        for a, b, c in zip(fr, fr[1:], fr[2:]):
            if b == a + 1 and c == b + 1:
                (x0, y0), (x1, y1), (x2, y2) = h[a], h[b], h[c]
                jit.append(math.hypot(x2 - 2 * x1 + x0, y2 - 2 * y1 + y0))
    # id changes: own-group frames only (in contact the truth puts both dancers on the group's centroid and the
    # matching may flip between the two points), the matched id smoothed over 10 frames (majority), a change counted
    # when the smoothed id changes; « after contact » when a contact frame of that dancer lies within 20 frames before
    changes, contact_changes, matched = 0, 0, 0
    for d, seq in match_id.items():
        contact_frames = sorted(f for f, _, c in seq if c)
        own = [(f, i) for f, i, c in seq if not c]
        ids = [i for _, i in own]
        sm = []
        for k in range(len(ids)):
            w = ids[max(0, k - 5): k + 5]
            sm.append(max(set(w), key=w.count))
        for k in range(1, len(sm)):
            matched += 1
            if sm[k] != sm[k - 1]:
                changes += 1
                f = own[k][0]
                if any(0 <= f - cf <= 20 for cf in contact_frames):
                    contact_changes += 1
    minutes = max(1e-9, base_n / fps / 60)
    errs = np.array(errs) if errs else np.array([np.nan])
    jit = np.array(jit) if jit else np.array([np.nan])
    return {"frames": n_frames, "dancer_frames": base_n, "fps": fps, "H": H,
            "point_on": on_n / max(1, base_n), "err_med_H": float(np.nanmedian(errs)), "err_p95_H": float(np.nanpercentile(errs, 95)),
            "gaps_over_0.5s": gaps, "gaps_per_min": gaps / minutes, "longest_gap_s": round(longest, 2), "longest_gap_end": longest_where,
            "jitter_med_px": float(np.nanmedian(jit)), "jitter_p95_px": float(np.nanpercentile(jit, 95)),
            "off_per_frame": float(np.mean(offs)) if offs else 0.0,
            "id_changes_per_min": changes / minutes, "id_changes_contact": contact_changes, "id_changes": changes,
            "_errs": errs.tolist(), "_jit": jit.tolist()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs"); ap.add_argument("tag")
    ap.add_argument("--stems", nargs="*", default=SC.LONG4)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    S = {}
    for s in a.stems:
        p = Path(a.runs) / a.tag / f"{s}.{a.tag}.jsonl"
        if p.exists():
            S[s] = score_take(p, s)
    if not S:
        return
    errs = np.concatenate([np.array(v["_errs"]) for v in S.values()])
    jit = np.concatenate([np.array(v["_jit"]) for v in S.values()])
    dfr = sum(v["dancer_frames"] for v in S.values())
    mins = sum(v["dancer_frames"] / v["fps"] / 60 for v in S.values())
    pool = {"dancer_frames": dfr,
            "point_on": sum(v["point_on"] * v["dancer_frames"] for v in S.values()) / dfr,
            "err_med_H": float(np.nanmedian(errs)), "err_p95_H": float(np.nanpercentile(errs, 95)),
            "gaps_over_0.5s": sum(v["gaps_over_0.5s"] for v in S.values()),
            "gaps_per_min": sum(v["gaps_over_0.5s"] for v in S.values()) / mins,
            "longest_gap_s": max(v["longest_gap_s"] for v in S.values()),
            "jitter_med_px": float(np.nanmedian(jit)), "jitter_p95_px": float(np.nanpercentile(jit, 95)),
            "off_per_frame": sum(v["off_per_frame"] * v["frames"] for v in S.values()) / sum(v["frames"] for v in S.values()),
            "id_changes_per_min": sum(v["id_changes"] for v in S.values()) / mins,
            "id_changes_contact": sum(v["id_changes_contact"] for v in S.values())}
    for v in S.values():
        v.pop("_errs"); v.pop("_jit")
    S["_pooled"] = pool
    for k, v in S.items():
        print(f"{(k if k == '_pooled' else SC.short(k)):9s} on {100 * v['point_on']:5.1f}%  err med {v['err_med_H']:.3f} p95 {v['err_p95_H']:.3f} H  "
              f"gaps>0.5s {v['gaps_over_0.5s']:4d} ({v['gaps_per_min']:.2f}/min, longest {v['longest_gap_s']:.1f} s)  "
              f"jitter {v['jitter_med_px']:.1f}/{v['jitter_p95_px']:.1f} px  off {v['off_per_frame']:.3f}/fr  "
              f"id changes {v['id_changes_per_min']:.2f}/min ({v['id_changes_contact']} near contact)")
    if a.json:
        Path(a.json).write_text(json.dumps(S, indent=1))


if __name__ == "__main__":
    main()
