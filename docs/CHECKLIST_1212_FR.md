# WallDance — check-list du 12/12

<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ .md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;box-shadow:none}</style>


<!--
Hub walldance#t-075 (8/12 afternoon): the rehearsals of 8-11/12 and the representation of 12/12 on this façade, each
evening set up as a new venue (Thomas, 8/12: the camera is re-installed every night; « tonight it should be considered
as a brand new situation »), in the order of the screen's tabs. Written for the build deployed on 8/12 (cordee-r2,
commit named in the hub log). The dancer step's « Cancel - put back » is temporary: its fix is under way (the size it
measures for dancers this small loses them).
Conventions as docs/FICHE_TECHNICIEN_FR.md: a code span = a string exactly as the app shows it, backed on the same
line by « src: <path>:<line> «snippet» » (paths relative to application/src); docs/REDACTION_FR.md's terms.
11/12 (hub walldance#t-081): brought to the build of 11/12 (r2-1211c: r2-1209c + the defaults e768435). Autosave
(#t-080): the project saves itself (« saved HH:MM:SS » beside the save icon, « NOT saved » red -> Ctrl+S), so the
Ctrl+S steps go; a successful CALIBRATE saves itself (« Saved to project. », Close; « Save to project » only when
it did not); « Use it » is saved by itself after 10 s of RUN with FPS out of the red, hence no Ctrl+S before (Ctrl+S
writes everything as it runs; the enhancement fix ends with Ctrl+Shift+E as in the fiche, not Ctrl+S). Defaults: Markers on (a project saved with it off stays off: the tick is checked);
Stability 1.25 in the show project (Thomas, 11/12: measured on the 8/12 takes; 1.5 if it still shakes; never above 2).
11/12 later (Thomas): no dancer step at all (#t-085: the step never sets the height below the reach floor 150, so a step run by mistake changes nothing); Stability 1.25 is the default of a New project.
-->

**Pour Nico, seul en régie** — répétitions et représentation du 12/12 sur cette façade ; la caméra est remontée chaque soir. Dans l'ordre de l'écran : <kbd>`1 Rig`</kbd>, <kbd>`2 Calibrate`</kbd>, <kbd>`3 Live`</kbd>. Le détail : [la fiche](FICHE_TECHNICIEN_FR.md). <!-- src: gui_builder.py:651 «1 Rig» ; gui_builder.py:652 «2 Calibrate» ; gui_builder.py:653 «3 Live» -->

**Avant** — portable sur secteur ; caméra fixée ; projecteur IR allumé ; mur vide ; TouchDesigner ouvert avec son patch.

**Sauvegarde** — chaque réglage se sauvegarde seul, quelques secondes après : en haut, à côté de la disquette, `saved …`. `NOT saved` rouge → **<kbd>`Ctrl+S`</kbd>.** <!-- src: runtime/autosave.py:75 «saved » ; runtime/autosave.py:300 «NOT saved» ; gui_builder.py:396 «Ctrl+S» -->

## Lancer

1. Ouvrir « WallDance (répétition) », pas « WallDance » (le secours).
2. Nouveau lieu : <kbd>`New`</kbd>, nom = lieu + date, <kbd>`Create`</kbd>. Même lieu, autre soir : son projet, <kbd>`Launch`</kbd>. <!-- src: gui.py:2599 «New» ; gui_builder.py:312 «Create» ; gui.py:2592 «Launch» -->

## ① <kbd>`1 Rig`</kbd> <!-- src: gui_builder.py:651 «1 Rig» -->

3. Mise au point sous le projecteur IR (<kbd>`Phone monitor`</kbd>). <!-- src: gui_builder.py:868 «Phone monitor» -->
4. <kbd>`Region of Interest`</kbd>, <kbd>`Enable ROI`</kbd>, double-clic sur l'image : tracer le mur dansé + une marge. Autre soir : vérifier qu'elle couvre encore le mur. <!-- src: gui_builder.py:2111 «Region of Interest» ; gui_builder.py:2114 «Enable ROI» -->
5. Masque, seulement où personne ne danse jamais : <kbd>`Exclusion Mask`</kbd>, <kbd>`Edit`</kbd>. Dans le doute, rien. <!-- src: gui_builder.py:2065 «Exclusion Mask» ; gui_builder.py:2072 «Edit» -->
6. En haut : `saved …`. <!-- src: runtime/autosave.py:75 «saved » -->
7. Sous la zone, `Network input … fits your zone: … press 'Use it'` : <kbd>`Use it`</kbd>. Quelques secondes sans suivi. En <kbd>`RUN`</kbd> le bouton reste là, <kbd>`Use it - a few s without tracking`</kbd> : entre deux pièces seulement. Grisé, <kbd>`Use it - no engine on this laptop`</kbd> : laisser. <!-- src: core/fit_input.py:399 «press 'Use it'» ; gui_builder.py:2092 «Use it» ; gui_builder.py:1170 «RUN» ; gui_builder.py:2095 «Use it - a few s without tracking» ; gui_builder.py:2096 «Use it - no engine on this laptop» -->
   - Bon quand : `Network input … runs now - it saves itself after 10 s of RUN with FPS out of the red (FPS red: relaunch the app without saving)`, l'image bouge de nouveau. Pas de <kbd>`Ctrl+S`</kbd> avant 10 s de <kbd>`RUN`</kbd>. <!-- src: app.py:3150 «Network input » ; app.py:635 «runs now - it saves itself after 10 s of RUN with FPS out of the red » ; app.py:636 «(FPS red: relaunch the app without saving)» ; gui_builder.py:396 «Ctrl+S» ; gui_builder.py:1170 «RUN» -->
   - `FPS:` rouge → **relancer WallDance sans sauvegarder, son projet, <kbd>`Launch`</kbd>, sans <kbd>`Use it`</kbd>.** <!-- src: gui_builder.py:461 «FPS:» ; gui.py:2592 «Launch» ; gui_builder.py:2092 «Use it» -->

## ② <kbd>`2 Calibrate`</kbd> <!-- src: gui_builder.py:652 «2 Calibrate» -->

8. Mur vide, personne dans l'image : <kbd>`CALIBRATE`</kbd> (20 à 30 s). Carte `Scene Calibration` : `Saved to project.` (sauvegardée seule), <kbd>`Close`</kbd>. Sans `Saved to project.` : <kbd>`Save to project`</kbd>. <!-- src: gui_builder.py:900 «CALIBRATE» ; gui.py:3164 «Scene Calibration» ; gui.py:2478 «Saved to project.» ; gui.py:2480 «Close» ; gui.py:3184 «Save to project» -->
   - `Stopped: someone in view, …` → **vider le mur, <kbd>`CALIBRATE`</kbd>.** <!-- src: runtime/calibration_flows.py:749 «Stopped: someone in view, » ; gui_builder.py:900 «CALIBRATE» -->
9. Enregistrer le mur vide : <kbd>`REC`</kbd>, un emplacement libre (1 à 9), 15 s, <kbd>`REC`</kbd>. Noter l'emplacement. <!-- src: gui_builder.py:1465 «REC» -->
10. Pas de <kbd>`A DANCER, 10 s`</kbd> : la hauteur reste à 150. Lancé par erreur : la carte garde 150 de toute façon, <kbd>`Cancel - put back`</kbd>. <!-- src: gui_builder.py:998 «A DANCER, 10 s» ; gui.py:1004 «Cancel - put back» -->
11. <kbd>`Check readiness`</kbd>. Bon quand : <!-- src: gui_builder.py:937 «Check readiness» -->
    - `camera` : `link limit 124 MB/s`, sans `below the 15 FPS show floor` ; sinon → **noter, continuer.** <!-- src: core/ops_monitor.py:135 «camera» ; core/ops_monitor.py:163 «link limit » ; core/ops_monitor.py:144 « FPS show floor» -->
    - `osc` vert ; rouge `nothing listening on …` → **ouvrir TouchDesigner, puis <kbd>`Check readiness`</kbd>.** <!-- src: core/ops_monitor.py:278 «osc» ; core/ops_monitor.py:263 «nothing listening on » ; gui_builder.py:937 «Check readiness» -->
    - `enhancement` vert ; sinon → **<kbd>`Ctrl+Shift+E`</kbd>, <kbd>`Advanced`</kbd>, <kbd>`Enhancement`</kbd>, <kbd>`Enable`</kbd>, <kbd>`Ctrl+Shift+E`</kbd>.** <!-- src: core/ops_monitor.py:567 «enhancement» ; gui.py:424 «Ctrl+Shift+E» ; gui_builder.py:695 «Advanced» ; gui_builder.py:703 «Enhancement» ; gui_builder.py:1722 «Enable» -->
    - `ROI` et `plate exposure` pas rouges ; rouge → **reprendre la zone (①), puis <kbd>`CALIBRATE`</kbd>.** <!-- src: core/ops_monitor.py:596 «ROI» ; app.py:3265 «plate exposure» ; gui_builder.py:900 «CALIBRATE» -->
    - `dancer size` non vérifié : normal. <!-- src: core/ops_monitor.py:395 «dancer size» -->

## ③ <kbd>`3 Live`</kbd> <!-- src: gui_builder.py:653 «3 Live» -->

12. <kbd>`Max dancers`</kbd> = le nombre de danseurs sur le mur. <!-- src: gui_builder.py:1263 «Max dancers» -->
13. <kbd>`Markers`</kbd> coché (un projet sauvegardé sans lui le garde décoché). <!-- src: gui_builder.py:1322 «Markers» -->
14. <kbd>`Stability`</kbd> = 1.25 (d'origine dans un projet <kbd>`New`</kbd>). Le point tremble encore : 1.5 ; jamais plus de 2. <!-- src: gui_builder.py:1273 «Stability» ; gui.py:2599 «New» -->
15. <kbd>`RUN`</kbd>, et rester en <kbd>`RUN`</kbd>. <!-- src: gui_builder.py:1170 «RUN» -->

## En jeu

- Bandeau d'état : une ligne à surveiller, `camera stalls`. Orange ou rouge → **noter l'heure ; entre deux pièces, rebrancher à fond le câble USB de la caméra, aux deux bouts ; toujours orange : l'autre câble.** <!-- src: core/ops_monitor.py:1199 «camera stalls» -->
- Le point saute sur une lampe ou une fenêtre → **décocher <kbd>`Markers`</kbd>, noter l'heure.** <!-- src: gui_builder.py:1322 «Markers» -->
- Autre orange : **noter, continuer.** Autre rouge : [la fiche, §3](FICHE_TECHNICIEN_FR.md#3-orange-ou-rouge-quoi-faire).
- Point à bord orange : point maintenu, la danseuse n'est pas vue.

## Enregistrer chaque pièce

<kbd>`REC`</kbd> → `REC ARMED - Select slot` → un emplacement libre (1 à 9) → `SLOT …` rouge. <kbd>`REC`</kbd> à la fin de la pièce. Noter : l'emplacement, la pièce, l'heure. `SLOT …` bleu = une relecture → **<kbd>`LIVE`</kbd>, tout de suite.** <!-- src: gui_builder.py:1465 «REC» ; gui.py:1459 «REC ARMED - Select slot» ; gui.py:1462 «SLOT » ; gui_builder.py:522 «LIVE» -->
