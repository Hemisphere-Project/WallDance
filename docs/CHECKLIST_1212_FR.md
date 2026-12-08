# WallDance — check-list du 12/12

<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ .md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;box-shadow:none}</style>

<!--
Hub walldance#t-075 (8/12): the representation of 12/12 on the wall of 7/12, in the order of the screen's tabs
(1 Rig, 2 Calibrate, 3 Live), written for build 0a48c48 (cordee-r2) and the project lundi0712262 as saved on 8/12
(link limit 124 MB/s, enhancement on). Thomas reads the same steps to Nico on the phone (his call card).
Conventions as docs/FICHE_TECHNICIEN_FR.md: a code span = a string exactly as the app shows it, backed on the same
line by « src: <path>:<line> «snippet» » (paths relative to application/src); docs/REDACTION_FR.md's terms.
Why each choice (the replays of the 7/12 takes): the hub note walldance 2026-12-08-t-075-card-and-sweep.
-->

**Pour Nico, seul en régie** — représentation du 12/12, sur le mur du 7/12. Dans l'ordre de l'écran : <kbd>`1 Rig`</kbd>, <kbd>`2 Calibrate`</kbd>, <kbd>`3 Live`</kbd>. Pour tout le reste : [la fiche](FICHE_TECHNICIEN_FR.md). <!-- src: gui_builder.py:643 «1 Rig» ; gui_builder.py:644 «2 Calibrate» ; gui_builder.py:645 «3 Live» -->

**Avant** — portable sur secteur ; caméra branchée ; projecteur IR allumé ; mur vide.

## Lancer

1. Ouvrir TouchDesigner et son patch.
2. Ouvrir « WallDance (répétition) », pas « WallDance » (le secours).
3. Projet **lundi0712262**, <kbd>`Launch`</kbd>. Ne pas retracer la zone. Autre mur : la fiche, §1 puis tout le calage. <!-- src: gui.py:2574 «Launch» -->

## ① <kbd>`1 Rig`</kbd> <!-- src: gui_builder.py:643 «1 Rig» -->

4. Sous la zone, la ligne `Network input 1920 x 1056 fits your zone: …` : <kbd>`Use it`</kbd>. Quelques secondes sans suivi. <!-- src: core/fit_input.py:382 «fits your zone: » ; gui_builder.py:2070 «Use it» -->
   - Bon quand : `Network input 1920 x 1056 runs now - Save the project to keep it`, l'image bouge de nouveau, `FPS:` pas rouge. La sauvegarde vient en ②. <!-- src: app.py:2977 « runs now - Save the project to keep it» ; gui_builder.py:453 «FPS:» -->
   - `FPS:` rouge → **relancer WallDance sans sauvegarder, <kbd>`Launch`</kbd>, sans <kbd>`Use it`</kbd>.** <!-- src: gui_builder.py:453 «FPS:» ; gui.py:2574 «Launch» ; gui_builder.py:2070 «Use it» -->
   - Autre taille, ou pas de bouton → **ne rien presser, continuer.**

## ② <kbd>`2 Calibrate`</kbd> <!-- src: gui_builder.py:644 «2 Calibrate» -->

5. Mur vide, personne dans l'image : <kbd>`CALIBRATE`</kbd> (20 à 30 s). <!-- src: gui_builder.py:892 «CALIBRATE» -->
6. Carte `Scene Calibration` : <kbd>`Save to project`</kbd>, attendre `Saved to project.`, <kbd>`Close`</kbd>. <!-- src: gui.py:3144 «Scene Calibration» ; gui.py:3164 «Save to project» ; gui.py:2460 «Saved to project.» ; gui.py:2462 «Close» -->
   - `at exposure+gain limits - scene still dark, add IR` et `Wall light` rouge : normal sur ce mur, continuer. <!-- src: core/calibration.py:525 «at exposure+gain limits - scene still dark, add IR» ; app.py:204 «Wall light» -->
   - `Stopped: someone in view, …` → **vider le mur, <kbd>`CALIBRATE`</kbd>.** <!-- src: runtime/calibration_flows.py:720 «Stopped: someone in view, » ; gui_builder.py:892 «CALIBRATE» -->
7. Pas de <kbd>`A DANCER, 10 s`</kbd> : la taille reste 150 px. <!-- src: gui_builder.py:990 «A DANCER, 10 s» -->
8. <kbd>`Check readiness`</kbd>. Bon quand : <!-- src: gui_builder.py:929 «Check readiness» -->
   - `camera` : `link limit 124 MB/s`, sans `below the 15 FPS show floor` ; sinon → **noter, continuer.** <!-- src: core/ops_monitor.py:135 «camera» ; core/ops_monitor.py:163 «link limit » ; core/ops_monitor.py:144 « FPS show floor» -->
   - `osc` vert ; rouge `nothing listening on …` → **ouvrir TouchDesigner, puis <kbd>`Check readiness`</kbd>.** <!-- src: core/ops_monitor.py:278 «osc» ; core/ops_monitor.py:263 «nothing listening on » ; gui_builder.py:929 «Check readiness» -->
   - `enhancement` vert ; sinon → **<kbd>`Ctrl+Shift+E`</kbd>, <kbd>`Advanced`</kbd>, <kbd>`Enhancement`</kbd>, <kbd>`Enable`</kbd>, <kbd>`Ctrl+S`</kbd>.** <!-- src: core/ops_monitor.py:543 «enhancement» ; core/ops_monitor.py:528 «Ctrl+Shift+E» ; gui_builder.py:687 «Advanced» ; gui_builder.py:1775 «Enhancement» ; gui_builder.py:1782 «Enable» ; gui_builder.py:396 «Ctrl+S» -->
   - `plate exposure` pas rouge ; rouge → **refaire le calibrage à vide.** <!-- src: app.py:3091 «plate exposure» -->
   - Normal sur ce mur : `ROI` orange (`drawn on a …`), `wall light` rouge, `dancer size` non vérifié. <!-- src: core/ops_monitor.py:572 «ROI» ; core/ops_monitor.py:579 «drawn on a » ; app.py:2677 «wall light» ; core/ops_monitor.py:371 «dancer size» -->

## ③ <kbd>`3 Live`</kbd> <!-- src: gui_builder.py:645 «3 Live» -->

9. <kbd>`Max dancers`</kbd> = le nombre de danseurs sur le mur ; dans le doute, 2. <!-- src: gui_builder.py:1253 «Max dancers» -->
10. <kbd>`RUN`</kbd>, et rester en <kbd>`RUN`</kbd>. <!-- src: gui_builder.py:1160 «RUN» -->

## En jeu

- Bandeau d'état : une ligne à surveiller, `camera stalls`. Orange ou rouge → **noter l'heure ; entre deux pièces, rebrancher à fond le câble USB de la caméra, aux deux bouts ; toujours orange : l'autre câble.** <!-- src: core/ops_monitor.py:1372 «camera stalls» -->
- Autre orange : **noter, continuer.** Autre rouge : [la fiche, §3](FICHE_TECHNICIEN_FR.md#3-orange-ou-rouge-quoi-faire).
- Point à bord orange : point maintenu, la danseuse n'est pas vue.

## La générale seulement : un enregistrement

<kbd>`REC`</kbd> → `REC ARMED - Select slot` → un emplacement libre (1 à 9) → `SLOT …` rouge. <kbd>`REC`</kbd> arrête. Noter l'emplacement. `SLOT …` bleu = une relecture → **<kbd>`LIVE`</kbd>, tout de suite.** <!-- src: gui_builder.py:1455 «REC» ; gui.py:1451 «REC ARMED - Select slot» ; gui.py:1454 «SLOT » ; gui_builder.py:1448 «LIVE» -->
