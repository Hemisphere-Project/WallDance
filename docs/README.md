# WallDance docs — index

The front door to `docs/`. WallDance is a Python computer-vision system that tracks dancers under
IR for live shows and emits their positions over OSC. Project root code lives in
[`../application/src/`](../application/src/); the user-facing overview is the
[repo README](../README.md).

**One roadmap, one record:** forward work lives in **[ROADMAP.md](ROADMAP.md)**; the detailed
shipped history lives in **[archives/ENGINEERING_RECORD.md](archives/ENGINEERING_RECORD.md)**.
Everything else is reference, operator procedure, or archived design.

**Machine names.** **mgr-ran** is the box with the code, the takes, the TensorRT engines and the RTX 3090,
where the bench sessions run; **dev37** is the always-on VM that runs the hub's loop, with neither GPU nor takes.
Documents written before 2026-11-18 call mgr-ran « dev37 »: the live ones say mgr-ran now; the dated journals
(the October audit, PLAN_25M, the review, the brainstorm, the multipass review, all now in `archives/`) keep the name
they were written with.

> **2026-11-18 — audit and Plan Cordée:** **[AUDIT_2026-11.md](AUDIT_2026-11.md)** (evidence in
> [archives/audit-2026-11/](archives/audit-2026-11/README.md)) and the plan built from it, **[PLAN_CORDEE_2026-11.md](PLAN_CORDEE_2026-11.md)**,
> ratified by Thomas on 2026-11-18 (rev 2's order on 2026-11-25): it orders the next work, and its §4 is the status board.
>
> **2026-10-06 — ROADMAP v2 is live:** **[ROADMAP.md](ROADMAP.md)** (priority: a continuous two-point stream at the
> 25 m hangar setup with the current IR, then scaling, then id consistency / skeleton). October's working documents —
> the measured review, the week's plan PLAN_25M, the October audit and its stream reports, the field notes — are in
> `archives/` since the November audit (table below), like the June roadmap and the v2 draft (code-comment anchors
> resolve there by name, ROADMAP.md Appendix A).

---

## Start here

| If you want to… | Read |
|------------------|------|
| Know what's next / the plan | **[PLAN_CORDEE_2026-11.md](PLAN_CORDEE_2026-11.md)** (ratified 2026-11-18, rev 2 2026-11-25; status board in §4), then **[ROADMAP.md](ROADMAP.md)** (v2) for the items it does not mention |
| Know what the code does today | **[archives/audit-2026-11/maps/](archives/audit-2026-11/maps/)** — one page per subsystem, written from the code on 2026-11-18 |
| Run a real show | **[FICHE_TECHNICIEN_FR.md](FICHE_TECHNICIEN_FR.md)** (the sheet) and **[GUIDE_OPERATEUR_FR.md](GUIDE_OPERATEUR_FR.md)** (the guide), in French — also at <https://walldance.hmsphr.com/> |
| Find a decision (D1–D34, the 2026-11-18 answers) | **[DECISIONS.md](DECISIONS.md)** — the register: each decision, its answer, where it was asked |
| Understand the OSC output | **[OSC_CONTRACT.md](OSC_CONTRACT.md)** — wire-level `/walldance/*` contract |
| Work on the prod laptop remotely | **[REMOTE_OPS.md](REMOTE_OPS.md)** — `wdremote`, DEV slot, release delivery |

---

## The technician's documents (French, published)

Written for the technician who runs the show; built into <https://walldance.hmsphr.com/> by `mkdocs.yml`, which
publishes only the pages it names. Their writing rules: [REDACTION_FR.md](REDACTION_FR.md).

| Doc | Role |
|-----|------|
| [FICHE_TECHNICIEN_FR.md](FICHE_TECHNICIEN_FR.md) | The sheet: the setup steps, in order |
| [GUIDE_OPERATEUR_FR.md](GUIDE_OPERATEUR_FR.md) | The guide: the full operator manual behind the sheet |
| [MESSAGES_FR.md](MESSAGES_FR.md) · [SITUATIONS_FR.md](SITUATIONS_FR.md) · [EXERCICES_FR.md](EXERCICES_FR.md) | The app's messages; situations met on the wall; practice exercises |
| [CHECKLIST_1212_FR.md](CHECKLIST_1212_FR.md) · [JOURNAL_DE_BORD_FR.md](JOURNAL_DE_BORD_FR.md) | The 12/12 check-list; the logbook |

## Live docs

| Doc | Role | Status |
|-----|------|--------|
| [ROADMAP.md](ROADMAP.md) | **The roadmap v2** — north star, NOW (25 m demo) / NEXT (scaling) / LATER, decisions, legacy anchors | 🟢 Live (2026-10-06) |
| [REMOTE_OPS.md](REMOTE_OPS.md) | Working on the prod laptop over the tailnet: `wdremote`, in-app API, DEV slot, delivery | 🟢 Live (2026-10-06) |
| [OSC_CONTRACT.md](OSC_CONTRACT.md) | Canonical `/walldance/*` output contract (box-clamp, L-driven stream, latency) | 🟢 Live |
| [MARKERS_PHASE0A.md](MARKERS_PHASE0A.md) | IR-marker Phase 0a analysis runbook: `marker_eval.py` on the laptop over 4G, metrics M1–M7, synthetic checks (MRK-1/2) | 🟢 Live (2026-10-06) |
| [CORDEE_ESTIMATOR.md](CORDEE_ESTIMATOR.md) | The Cordée estimator's design note (Plan Cordée D1): N declared targets, in seconds and body-heights; nothing built yet | 🟢 Live (2026-12-18) |
| [TOURNAGE_CORDEE_FR.md](TOURNAGE_CORDEE_FR.md) | The Cordée shoot note (B5, French): what to record at the hangar, take by take | 🟢 Live (2026-12-18), for the B6 visit |

## Reference

| Doc | Role | Status |
|-----|------|--------|
| [CORPUS_ANALYSIS.md](CORPUS_ANALYSIS.md) | Measured scene physics + the re-founded regression corpus (12 manifests) | 📘 Reference |
| [TUNING.md](TUNING.md) | The replay / tune / scoring toolchain (Phases A–F) | 📘 Reference |
| [OPTICS.md](OPTICS.md) | Camera + lens working envelopes (distance / dancer-px) | 📘 Reference |
| [CAMERA_STALLS_2026-11_ADDENDUM.md](CAMERA_STALLS_2026-11_ADDENDUM.md) · [CAMERA_STALLS_2026-11.md](CAMERA_STALLS_2026-11.md) | Why the IDS camera stalls for 1.67 s: the night's side-by-side measurements (read first) · the first verdict, corrected by them | 📘 Reference (2026-11-27) |

## Historical / archived (`archives/`)

Superseded design + investigation docs, and the dated session notes and journals. Kept because code comments
anchor to their labels and for provenance; a document keeps its name when it moves here, so a comment citing
« PLAN_25M §C.16 » still finds it. **Do not plan new work from these.**

| Doc | Was | Superseded by |
|-----|-----|---------------|
| [archives/AUDIT_2026-10.md](archives/AUDIT_2026-10.md) · [archives/audit-2026-10/](archives/audit-2026-10/) | The October audit (2026-10-05) and its stream reports | AUDIT_2026-11.md |
| [archives/audit-2026-11/](archives/audit-2026-11/README.md) | The November audit's evidence: the subsystem maps, the dimension reports, the measurements | AUDIT_2026-11.md (the summary) and PLAN_CORDEE_2026-11.md |
| [archives/ROADMAP_v2_REVIEW.md](archives/ROADMAP_v2_REVIEW.md) | Measured critical review of what shipped 2026-10-06 (replays, sweeps, belt, perf, release path) | AUDIT_2026-11.md; its release path → REMOTE_OPS §9 |
| [archives/PLAN_25M_2026-10.md](archives/PLAN_25M_2026-10.md) | The October week's plan: offline work on mgr-ran, the laptop-window playbook, the demo KPI | PLAN_CORDEE_2026-11.md |
| [archives/BRAINSTORM_APPROACHES_2026-10.md](archives/BRAINSTORM_APPROACHES_2026-10.md) · [archives/MULTIPASS_REVIEW_2026-10.md](archives/MULTIPASS_REVIEW_2026-10.md) | October's brainstorm of approaches · the multipass review | ROADMAP / PLAN_CORDEE_2026-11.md |
| [archives/TOURNAGE_2026-10-06_FR.md](archives/TOURNAGE_2026-10-06_FR.md) · [archives/TOURNAGE_2026-10-07_FR.md](archives/TOURNAGE_2026-10-07_FR.md) · [archives/TERRAIN_2026-10-07_FR.md](archives/TERRAIN_2026-10-07_FR.md) · [archives/TERRAIN_DEMO_FR.md](archives/TERRAIN_DEMO_FR.md) | October's operator session notes (FR): the shooting protocols, the on-site settings, the demo note (RIG → EMPTY WALL → LIVE, D29) | FICHE_TECHNICIEN_FR.md and GUIDE_OPERATEUR_FR.md |
| [archives/NEW_SHOW.md](archives/NEW_SHOW.md) · [archives/CHECK_TEST.md](archives/CHECK_TEST.md) | The June operator playbook (① → ⑥ rail) · the pre-show and recorded-case test procedure | FICHE_TECHNICIEN_FR.md, GUIDE_OPERATEUR_FR.md, CHECKLIST_1212_FR.md |
| [archives/TODO.md](archives/TODO.md) | Build / hardware checklist (phase inventory + procurement) | ROADMAP (DOC-9) |
| [archives/TRACKING_ROBUSTNESS.md](archives/TRACKING_ROBUSTNESS.md) | IR-marker direction (June: ankles + wrists) | the waist belt, ROADMAP §5/§7 |
| [archives/AUTOTUNE_DESIGN.md](archives/AUTOTUNE_DESIGN.md) · [archives/GUI_STACK_AUDIT.md](archives/GUI_STACK_AUDIT.md) | Knob-determinability analysis (its §5 gaps all shipped) · the stay-Python / keep-DearPyGui decision (no PySide6) | ROADMAP §3.2 · — (the decision stands) |
| [archives/ROADMAP_2026-06.md](archives/ROADMAP_2026-06.md) · [archives/ROADMAP_v2_DRAFT_2026-10-05.md](archives/ROADMAP_v2_DRAFT_2026-10-05.md) | The June roadmap (verbatim; code-comment anchors) · the v2 draft before the measured review | ROADMAP.md v2 |
| [archives/ENGINEERING_RECORD.md](archives/ENGINEERING_RECORD.md) | Full shipped-detection record (P0–P4, corpus phases, bugs #1–14, tracker lessons, env findings) | the index in archives/ROADMAP_2026-06.md §6 |
| [archives/OPERATOR_V2.md](archives/OPERATOR_V2.md) | The operator/calibration/output forward plan (Tracks O/X/C/S/G/D/P) | folded into ROADMAP §3 |
| [archives/UX_PLAN.md](archives/UX_PLAN.md) | Shipped section-panel UX + two-pass calibration rationale (U0–U5) | ROADMAP / OPERATOR_V2 (phase rail) |
| [archives/DECOMPOSITION_PLAN.md](archives/DECOMPOSITION_PLAN.md) | `app.py` → core/runtime/ui/camera/services decomposition (Phases 0–4 done) | done; shim deletion → ROADMAP §4 |
| [archives/KNOBS.md](archives/KNOBS.md) | Single-clip-era knob-sensitivity evidence (TUNING Phase E) | Track S governance (ROADMAP) |
| [archives/TRACK_X_SMOOTHER.md](archives/TRACK_X_SMOOTHER.md) | Fixed-lag/RTS output-smoother design (core shipped; dual-tap/case-2 removed) | OSC_CONTRACT §B |
| [archives/CALIB_DETECTION_FIX_PLAN.md](archives/CALIB_DETECTION_FIX_PLAN.md) | Detection case 1/2/3/4 study record (all closed) | OPERATOR_V2 → ROADMAP |
| [archives/AUDIT.md](archives/AUDIT.md) | Full maintainability audit (2026-06-08) | ROADMAP §6 / ENGINEERING_RECORD |
| [archives/ROBUSTNESS_PLAN.md](archives/ROBUSTNESS_PLAN.md) | Original detection north star | ROADMAP / ENGINEERING_RECORD |
| [archives/TRACKING_PLAN.md](archives/TRACKING_PLAN.md) | Full tracker decision log + lessons | ENGINEERING_RECORD §6 |
| [archives/P3_FUSION_SIMPLIFICATION.md](archives/P3_FUSION_SIMPLIFICATION.md) | Full P3 motion-fusion design | ENGINEERING_RECORD §4 (P3) |
| [archives/HARDWARE_GUIDE.md](archives/HARDWARE_GUIDE.md) · [archives/SPECIFICATIONS.md](archives/SPECIFICATIONS.md) | Hardware guide · old technical specs | OPTICS.md / current code |
| [archives/IDS_CAMERA_STALL_INVESTIGATION.md](archives/IDS_CAMERA_STALL_INVESTIGATION.md) · [archives/IDS_STALL_CONCLUSIONS.md](archives/IDS_STALL_CONCLUSIONS.md) | IDS USB3 stall investigation + conclusions | resolved in `ids_camera.py` |
| [archives/audit_report.md](archives/audit_report.md) · [archives/tiling_plan.md](archives/tiling_plan.md) · [archives/LEGACY_pre-project-proposal_fr.md](archives/LEGACY_pre-project-proposal_fr.md) | Older audit · rejected tiling plan · French project proposal | — |
