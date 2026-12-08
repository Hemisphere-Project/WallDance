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
-->

**Pour Nico, seul en régie** — répétitions et représentation du 12/12 sur cette façade ; la caméra est remontée chaque soir. Dans l'ordre de l'écran : <kbd>`1 Rig`</kbd>, <kbd>`2 Calibrate`</kbd>, <kbd>`3 Live`</kbd>. Le détail : [la fiche](FICHE_TECHNICIEN_FR.md). <!-- src: gui_builder.py:643 «1 Rig» ; gui_builder.py:644 «2 Calibrate» ; gui_builder.py:645 «3 Live» -->

**Avant** — portable sur secteur ; caméra fixée ; projecteur IR allumé ; mur vide ; TouchDesigner ouvert avec son patch.

## Lancer

1. Ouvrir « WallDance (répétition) », pas « WallDance » (le secours).
2. Nouveau lieu : <kbd>`New`</kbd>, nom = lieu + date, <kbd>`Create`</kbd>. Même lieu, autre soir : son projet, <kbd>`Launch`</kbd>. <!-- src: gui.py:2589 «New» ; gui_builder.py:312 «Create» ; gui.py:2582 «Launch» -->

## ① <kbd>`1 Rig`</kbd> <!-- src: gui_builder.py:643 «1 Rig» -->

3. Mise au point sous le projecteur IR (<kbd>`Phone monitor`</kbd>). <!-- src: gui_builder.py:860 «Phone monitor» -->
4. <kbd>`Region of Interest`</kbd>, <kbd>`Enable ROI`</kbd>, double-clic sur l'image : tracer le mur dansé + une marge. Autre soir : vérifier qu'elle couvre encore le mur. <!-- src: gui_builder.py:2103 «Region of Interest» ; gui_builder.py:2106 «Enable ROI» -->
5. Masque, seulement où personne ne danse jamais : <kbd>`Exclusion Mask`</kbd>, <kbd>`Edit`</kbd>. Dans le doute, rien. <!-- src: gui_builder.py:2057 «Exclusion Mask» ; gui_builder.py:2064 «Edit» -->
6. <kbd>`Ctrl+S`</kbd>. <!-- src: gui_builder.py:396 «Ctrl+S» -->
7. Sous la zone, `Network input … fits your zone: … press 'Use it' (STANDBY)` : <kbd>`Use it`</kbd>. Quelques secondes sans suivi. <!-- src: core/fit_input.py:393 «press 'Use it' (STANDBY)» ; gui_builder.py:2084 «Use it» -->
   - Bon quand : `Network input … runs now - Save the project to keep it`, l'image bouge de nouveau, `FPS:` pas rouge. La sauvegarde vient en ②. <!-- src: app.py:3005 « runs now - Save the project to keep it» ; gui_builder.py:453 «FPS:» -->
   - `FPS:` rouge → **relancer WallDance sans sauvegarder, son projet, <kbd>`Launch`</kbd>, sans <kbd>`Use it`</kbd>.** <!-- src: gui_builder.py:453 «FPS:» ; gui.py:2582 «Launch» ; gui_builder.py:2084 «Use it» -->

## ② <kbd>`2 Calibrate`</kbd> <!-- src: gui_builder.py:644 «2 Calibrate» -->

8. Mur vide, personne dans l'image : <kbd>`CALIBRATE`</kbd> (20 à 30 s). Carte `Scene Calibration` : <kbd>`Save to project`</kbd>, attendre `Saved to project.`, <kbd>`Close`</kbd>. <!-- src: gui_builder.py:892 «CALIBRATE» ; gui.py:3152 «Scene Calibration» ; gui.py:3172 «Save to project» ; gui.py:2468 «Saved to project.» ; gui.py:1755 «Close» -->
   - `Stopped: someone in view, …` → **vider le mur, <kbd>`CALIBRATE`</kbd>.** <!-- src: runtime/calibration_flows.py:721 «Stopped: someone in view, » ; gui_builder.py:892 «CALIBRATE» -->
9. Enregistrer le mur vide : <kbd>`REC`</kbd>, un emplacement libre (1 à 9), 15 s, <kbd>`REC`</kbd>. Noter l'emplacement. <!-- src: gui_builder.py:1457 «REC» -->
10. <kbd>`A DANCER, 10 s`</kbd> : un danseur seul, entier, debout, qui se déplace lentement de côté 10 s au fond du mur. Jusqu'à nouvel ordre : <kbd>`Cancel - put back`</kbd>, pas <kbd>`Keep and save`</kbd>. <!-- src: gui_builder.py:990 «A DANCER, 10 s» ; gui.py:1003 «Cancel - put back» ; gui.py:1000 «Keep and save» -->
11. <kbd>`Check readiness`</kbd>. Bon quand : <!-- src: gui_builder.py:929 «Check readiness» -->
    - `camera` : `link limit 124 MB/s`, sans `below the 15 FPS show floor` ; sinon → **noter, continuer.** <!-- src: core/ops_monitor.py:135 «camera» ; core/ops_monitor.py:163 «link limit » ; core/ops_monitor.py:144 « FPS show floor» -->
    - `osc` vert ; rouge `nothing listening on …` → **ouvrir TouchDesigner, puis <kbd>`Check readiness`</kbd>.** <!-- src: core/ops_monitor.py:278 «osc» ; core/ops_monitor.py:263 «nothing listening on » ; gui_builder.py:929 «Check readiness» -->
    - `enhancement` vert ; sinon → **<kbd>`Ctrl+Shift+E`</kbd>, <kbd>`Advanced`</kbd>, <kbd>`Enhancement`</kbd>, <kbd>`Enable`</kbd>, <kbd>`Ctrl+S`</kbd>.** <!-- src: core/ops_monitor.py:567 «enhancement» ; gui.py:423 «Ctrl+Shift+E» ; gui_builder.py:687 «Advanced» ; gui_builder.py:695 «Enhancement» ; gui_builder.py:1714 «Enable» ; gui_builder.py:396 «Ctrl+S» -->
    - `ROI` et `plate exposure` pas rouges ; rouge → **reprendre la zone (①), puis <kbd>`CALIBRATE`</kbd>.** <!-- src: core/ops_monitor.py:596 «ROI» ; app.py:3119 «plate exposure» ; gui_builder.py:892 «CALIBRATE» -->
    - `dancer size` non vérifié : normal. <!-- src: core/ops_monitor.py:395 «dancer size» -->

## ③ <kbd>`3 Live`</kbd> <!-- src: gui_builder.py:645 «3 Live» -->

12. <kbd>`Max dancers`</kbd> = le nombre de danseurs sur le mur. <!-- src: gui_builder.py:1255 «Max dancers» -->
13. <kbd>`Markers`</kbd> coché, puis <kbd>`Ctrl+S`</kbd>. <!-- src: gui_builder.py:1314 «Markers» ; gui_builder.py:396 «Ctrl+S» -->
14. <kbd>`RUN`</kbd>, et rester en <kbd>`RUN`</kbd>. <!-- src: gui_builder.py:1162 «RUN» -->

## En jeu

- Bandeau d'état : une ligne à surveiller, `camera stalls`. Orange ou rouge → **noter l'heure ; entre deux pièces, rebrancher à fond le câble USB de la caméra, aux deux bouts ; toujours orange : l'autre câble.** <!-- src: core/ops_monitor.py:1199 «camera stalls» -->
- Le point saute sur une lampe ou une fenêtre → **décocher <kbd>`Markers`</kbd>, noter l'heure.** <!-- src: gui_builder.py:1314 «Markers» -->
- Autre orange : **noter, continuer.** Autre rouge : [la fiche, §3](FICHE_TECHNICIEN_FR.md#3-orange-ou-rouge-quoi-faire).
- Point à bord orange : point maintenu, la danseuse n'est pas vue.

## Enregistrer chaque pièce

<kbd>`REC`</kbd> → `REC ARMED - Select slot` → un emplacement libre (1 à 9) → `SLOT …` rouge. <kbd>`REC`</kbd> à la fin de la pièce. Noter : l'emplacement, la pièce, l'heure. `SLOT …` bleu = une relecture → **<kbd>`LIVE`</kbd>, tout de suite.** <!-- src: gui_builder.py:1457 «REC» ; gui.py:1458 «REC ARMED - Select slot» ; gui.py:1461 «SLOT » ; gui_builder.py:514 «LIVE» -->
