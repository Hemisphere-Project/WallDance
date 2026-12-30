# WallDance — decisions register

One page for every numbered decision **D1–D34** and the answers Thomas gave on **2026-11-18**, so a decision
cited in code, a plan or a commit resolves here. This page only gathers: each row names where the decision
was asked and answered, and that source keeps the reasoning. A decision that changes is a new line under
« Later answers », never an edit to the old one.

The **D** numbers were asked in the October audit ([AUDIT_2026-10.md](archives/AUDIT_2026-10.md) §6, D1–D17), the
measured review ([ROADMAP_v2_REVIEW.md](archives/ROADMAP_v2_REVIEW.md) §7, D18–D24) and the 25 m plan
([PLAN_25M_2026-10.md](archives/PLAN_25M_2026-10.md), D26–D34 but D33); [ROADMAP.md](ROADMAP.md) §8 keeps their answers, and
is where D25 and D33 were recorded. They are not the Plan Cordée's step ids: `D1`–`D3` in
[PLAN_CORDEE_2026-11.md](PLAN_CORDEE_2026-11.md) Phase D are steps (the estimator), written `CRD-D1`… there.

## D1–D34

| # | Question | Answer | When · where |
|---|---|---|---|
| D1 | How does code reach prod? | A release branch: the launcher tracks `release` | 2026-10-06 · AUDIT_2026-10 §6 |
| D2 | Prod facts: launcher exe, checkout, unpushed work, packages, engine dates | Gathered by `wdremote inventory` | ROADMAP §8 (« done via `inventory` ») |
| D3 | Dependency baseline: pin prod's stack, or move to TRT 11 | Pin prod's stack (installers' pinned mode, `requirements-prod.txt` frozen from the laptop); upgrade later, deliberately | 2026-10-06 · AUDIT_2026-10 §6 · ROADMAP §1 |
| D4 | Is N known per show? | N is a cap; dancers enter and leave — identity slots handle 0..N | 2026-10-06 · AUDIT_2026-10 §6 |
| D5 | What does TouchDesigner do when an id vanishes? | It drops the video generation → stable ids and a coasting state (`/dancer/state`) | 2026-10-06 · AUDIT_2026-10 §6 |
| D6 | Latency budget | Measured ~140–170 ms effective centroid on fast moves; D18 is the lever | ROADMAP §8 |
| D7 | Exposure ≤ 25 ms for shows? | Only with the IR multiplied (P-1) | ROADMAP §8 |
| D8 | Costume markers | A belt, front and back; cuffs dropped | ROADMAP §8 |
| D9 | Duos and crossings in the show? | Yes; swaps acceptable, measured | ROADMAP §8 |
| D10 | Manual language | French, English UI labels quoted (P-7) — **revised 2026-11-18**: the app's own labels go French (below) | ROADMAP §8 |
| D11 | Repo public? Commit `CLAUDE.md`? | Open — unchanged from the audit | AUDIT_2026-10 §6 · ROADMAP §8 |
| D12 | Why `numpy<2`? | Open — unchanged from the audit (recommendation: drop it if no reason) | AUDIT_2026-10 §6 · ROADMAP §8 |
| D13 | After a crash mid-show | Restart into STANDBY (crash marker shipped) | ROADMAP §8 |
| D14 | `motion_first` in four projects: intended? | Keep the enum | ROADMAP §8 |
| D15 | TODO-me « cleanup menu »: which menu? | Open — unchanged from the audit | AUDIT_2026-10 §6 · ROADMAP §8 |
| D16 | Clean plate: fix the UI text, or build it? | Build it: Calibrate captures the plate | 2026-10-07 · ROADMAP §8 (PLAN_25M §C.12–C.13) |
| D17 | TouchDesigner on the same laptop? | Yes — the performance constraint | ROADMAP §8 |
| D18 | Raw Kalman centroid as the One-Euro input? | Open — built behind a key (OFF); judge by eye on TD | ROADMAP §8 |
| D19 | Belt-grade IR or opportunistic belt? | Open — on the 2026-10-07 night takes (N-11) | ROADMAP §8 |
| D20 | Production lens 8 mm vs 12 mm | Open — needs the venue's wall width and camera spot | ROADMAP §8 |
| D21 | Release in two pushes (`remote-ops`, then `pinned-install`) or one? | One release — folded into D32 | 2026-10-07 · ROADMAP_v2_REVIEW §7 · ROADMAP §8 |
| D22 | `/dancer/state` ON for the TD patch? | Open — yes if the patch uses it (fade while coasting) | ROADMAP §8 |
| D23 | Textured venues | Open — the operator paints exclusion now; calibration proposes before production | ROADMAP §8 |
| D24 | `Stable IDs` | ON | 2026-10-07 · ROADMAP §8 |
| D25 | Priority at the 25 m setup | Continuous N-point presence first; id consistency, swaps and the full skeleton after scaling | 2026-10-06 · ROADMAP §8 |
| D26 | The foreground hook | Built before the demo | 2026-10-07 · ROADMAP §8 |
| D27 | Validated settings | `yolo_first`, confidence 0.15, intermittent confirm, x@1280 | 2026-10-07 · ROADMAP §8 |
| D28 | The 10:33 calibration | Reverted (gamma 0.73 / CLAHE 2.5 / MOG2 8 @ 0.7) | 2026-10-07 · ROADMAP §8 |
| D29 | The operator rail | 1 Rig → 2 Calibrate → 3 Live; Profile and Calib retired to Expert tools; height guard ON | 2026-10-07 · ROADMAP §8 |
| D30 | Smooth L | Removed | 2026-10-07 · ROADMAP §8 |
| D31 | Entry rule default (`entry_min_travel_h`) | Open — keep OFF: inert on the night takes, and it kept a faint still dancer from re-entering | ROADMAP §8 |
| D32 | Release | `remote-ops` and `pinned-install` in one release (`46a0262`), after the gates | 2026-10-07 · ROADMAP §8 |
| D33 | Defaults for a new project | The D27 settings are the code defaults (`config.DETECTION_DEFAULTS`); a stored value is kept; `build_engines` builds x@1280 first; a missing engine is loud | 2026-10-08 · ROADMAP §8 |
| D34 | A camera stall | The hold clocks stop during a stall and OSC keeps sending the last points as coasting (key `camera_stall_hold`, ON; `e3ad7de`) | 2026-10-08 · ROADMAP §8 (PLAN_25M §C.16) |

## The answers of 2026-11-18

Given in the bench session that produced [AUDIT_2026-11.md](AUDIT_2026-11.md) and the Plan Cordée, and in its
first question (E1).

- **Who runs the show.** A trained technician at the laptop, hands-on; no kiosk requirement.
- **N and the light.** The technician declares N with an on-screen selector usable during the show; a light
  change gets a manual « Relight », no automatic follow.
- **What TouchDesigner receives.** A point or none, no state logic; one shared position for two dancers in
  contact is acceptable for now.
- **The tracking core.** A deep rethink is welcome; the plan runs from mgr-ran, its GPU free for tests.
- **The plan.** Plan Cordée rev 1, with Phase R (the rig) folded in, ratified; its base branch is `remote-ops`.
- **E1 · Show mode.** SPECTACLE locks to N, Hold, Stability and Relight.
- **E1 · Language.** The app's own labels go French (revises D10).
- **E1 · Temperature.** The GPU-temperature alert goes above the laptop's normal range, inside which 85 °C sits.

## Later answers

New decisions are appended here, dated, one line each, with where they were asked. The Plan Cordée's own
decisions (rev 2's order, 2026-11-25; the settings swipe, 2026-11-28) stay in
[PLAN_CORDEE_2026-11.md](PLAN_CORDEE_2026-11.md), which cites its sources.

- 2026-12-11 — **D22**: `/dancer/state` is sent by default (`e768435`; OSC_CONTRACT §D.2).
- 2026-12-11 — **D4 revised**: « Max dancers » = N points always sent while one dancer is seen; a jump is
  accepted (`9863eaa`; OSC_CONTRACT §D.1).
