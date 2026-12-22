# WallDance — fiche de régie

<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ .md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;box-shadow:none}</style>



<!--
S2 (hub walldance#t-062) — skeleton of 26/11, written from release 1 (cordee-r2 @ c9bcb00). Filled on 1/12 from the
rehearsal build as it stands, rendered to PDF then, read by Thomas on 4/12. Must print on two A4 pages.
Conventions, checked by tmp_analysis/r2-1126/gates/s2/run_gate.sh <code-root>:
- A code span = a string exactly as the app shows it. Every code span is backed, on the same source line, by a
  citation comment "src: <path>:<line> «snippet»" whose snippet is a literal piece of that span, found at that
  line (paths relative to application/src unless they start with launcher/).
- Placeholders are bold brackets that start with the build step that fills them ([X3 : ...]) or name Thomas.
- §3 lists each red or orange state of release 1 with its one action (« screen text → **action** », a list rather
  than a table: half the height on paper); states that share the action share an item.
  Left out on purpose (not in Nico's flow): expert-tool toasts (auto-tune, known-N, dry-run, dials
  re-anchored), project rename/delete/new toasts, the IDS gain/exposure/crop controls (expert mode only, X5),
  and the Calibrate progress lines (neither red nor orange).
27/11 (docs pass, cordee-r2 @ c823b93): citations re-pointed; the stall line (reseat the cable), « no IR light »,
the reference watch (H4), the swipe by hand (P5, Apply in STANDBY only), the drawn marks; the landed steps' placeholders
(X2, X3, F2, A2, A4) filled. Left out for room, the rarest: « net input ... but the square ... runs », « Load a model
before calibrating », « [CV] », « Empty-wall capture failed: », and two duplicates of a state kept (« reconnecting »,
« Using PyTorch (fallback) »); the swipe's own failure rows (its toasts say what to do); the « link limit » variants.
27/11 later (cordee-r2 @ 8023250): citations re-pointed; step ② gains the card's last line « Wall light: … » (the
verdict, « being measured », « no verdict »). Its rare « not judged here (<error>) » form is left out: that line names
its own action. Room kept by trimming « Calibration cancelled », « dancer size » and the new line's own glosses.
27/11 X4e (r2-x4e, the dancer step's code on 789b8ff): step ③ written for « A DANCER, 10 s » (the line, the card,
the « nothing set » forms; optional); ② says the empty-wall check runs with the enhancement on; §3: the new
« ENHANCEMENT OFF - run A DANCER, 10 s ... » label goes to « do ③ », the live size band and the belt glare join
the « too small » line. The X4 placeholder is gone (W1's stay). Citations re-pointed onto that code.
27/11 docs5a (cordee-r2 @ 64d4dc7): citations re-pointed; ② the stop with an object -> the Exclusion Mask, and
its one warning (a person in a masked cell is in the plate), the button back at CALIBRATE, « Saved to project. »;
§3: the arrival-day band (normal, STANDBY then ②), the dancer step's « not started / stopped / not kept » and
« dancer at the network: not measured (...) » -> ② then ③, the detector's held-point alert and row.
27/11 docs5c (cordee-r2 @ d537acc, the automatic swipe P6 merged): citations re-pointed; one line on the list
« Auto: » after the warm-up, written for « suggest » released (off by default; the three rules of 7-8/12).
Room taken from: the warm-up's « 20 s environ », §5's « rien à cocher (pas Allow remote control during RUN) » and
« état, alertes, image » (the guide's §9 keeps them), the glosses « (session à distance) », « (réglé par Thomas) »
and « absent, périmé, autre mur » of the arrival line.
N3 (hub walldance#t-067, 28/11, cordee-r2 @ 13138ba + the automatic swipe's three patches, gates/sadv/final): for a
man alone -- no instruction ends in asking anyone; each ends in the fix, « noter l'heure et la phrase » and carry on,
or the fallback (§4). The two icons named: « WallDance (répétition) » (the build), « WallDance » (the 08/10
fallback, now step by step; its labels checked in its tree 63f4989). W1's laptop blanks became Thomas's
(« [à compléter par Thomas …] », filled before printing); no phone number here: §5 sends to the paper card. The
warm-up's swipe: never Apply alone; « Auto: » rewritten for suggest by default, advice only (STRINGS.txt of
gates/sadv/final). Links to docs/SITUATIONS_FR.md#<id> (gates/sit1/situations.json). Room taken from: the arrival
line's « (normal à l'arrivée) » detail, the warm-up's Apply steps, the old « Auto: » conditions,
§4-§5 written short, ③'s « juge la ceinture ».
docfix (28/11, the swipe's fix fe28d83 on r2-int): citations re-pointed onto it; the warm-up's swipe says what the app
does with « suggest » (Thomas's decision of 28/11, the review's F1): the verdict's « Apply … » switches between two
frames, the show runs on; « … (STANDBY: …) » reloads, STANDBY only; then Ctrl+S. Room taken from ③'s « au plus loin
de la caméra » (now « au fond du mur ») and « (rien de réglé) », and the swipe line's « rien à régler », « du swipe ».
sapply (29/11, hub walldance#t-068; Thomas: « i want advice + apply button ! »): core/config.py SWIPE_AUTO_APPLY_RELEASED
= True -- the automatic swipe's line keeps « note the time and this line » and gets its « Apply … » back: the « Auto »
line says to note it, and to press its Apply only between two pieces, as the warm-up's; the warm-up's Apply ends in one
minute of checks (health line green, TouchDesigner smooth) then Ctrl+S, else relaunch without Ctrl+S (§4). Room taken
from the paragraph gap: the « Auto » line follows the warm-up's after a line break (still two pages). Citations
re-pointed onto the sapply tree (dcaea53 + this unit).
R (29/11 evening; Thomas: « very wordy … more synthetic, a clear logic approach, more factual, no redundancies, the
right vocabulary »): rewritten to docs/REDACTION_FR.md (its imposed terms), same states, same actions, same citations
(merged where lines merged). Title « fiche de régie »; the sections in the order of the evening: §1 Lancer, §2 the
calage ①–⑤ under the guide's §5 names (cadrage, calibrage à vide, calibrage danseur, contrôle, mise en jeu), then
« En jeu » (one line added from the guide's §6.2: orange, continue and note; red, the action only if it stops
nothing), the warm-up's « essai d'autres réglages » and the « essai automatique »; §3 sorted by theme in the order of
the guide's §8 (camera, speed, visuals, empty-wall picture and light, dancers, calibrage and disk), every item one
shape: « `message` — cause → **action** » (the cause links to the booklet when it has a page); §4 Secours. « Noter »
= the cahier de régie, defined once in the first lines (it replaces « noter l'heure et la phrase »). The arrow is kept
for « message → action »; menu paths are written with commas. The « belt glare » state gets its own item (its action
differs). « (Re)lancer TouchDesigner et son patch » reads « (re)lancer les visuels (TouchDesigner) » (no franglais
outside code spans).
int (29/11 night): citations re-pointed onto cordee-r2 @ 270b696 (47d1f66, the guarded Apply, moved lines); six that
sat on a docstring, a comment or another string moved to the label itself (RUN, STANDBY, LIVE, OSC, Enhancement, disk).
No sentence of 270b696 to carry (its « 1 min after → Ctrl+S, else relaunch without Ctrl+S » holds). Back to two pages
(the « En jeu » line had pushed it to three) by three word trims, no item lost: §1's start drops « Icône » and the
project window's title (both in the guide §3), §3's TensorRT item says « relancer (§4) », the fallback's step 5 drops
« (④ : Check readiness) » (④ is named in §2).
p2 (30/11; Thomas: « éviter trop de verbiage et de redondance et les détails trop poussés » ; « c'est plutôt Nico qui
va créer un nouveau projet à chaque représentation sur un lieu différent »): the two project blanks replaced by the
venue rule (docs/REDACTION_FR.md §6): §1 « Nouveau lieu : New, nom = lieu + date, Create, puis tout le calage ; même
lieu, autre soir : son projet, Launch », the fallback's step 4 « le projet du lieu, sinon New » (the 08/10 tree
63f4989 has the same New / Create labels, gui.py:2256/2336 there). Room taken from glosses only, no item lost: ②'s
« il teste le mur vide avec l'amélioration d'image allumée », ③'s « taille et image réglées » and « (tout remettre) »,
④'s « pas vérifiées », §3's « (il efface le moteur) », « de la caméra », the light's « — lumière changée », 12/12's
« (document public) »; two causes moved onto their message as the booklet link (« Stopped: someone in view »,
« below the 15 FPS show floor »); « Stopped » reads « vider le mur, ou masquer l'objet ». Still two pages.
11/12 (hub walldance#t-081, the build r2-1211c): ② the card saves itself (« Saved to project. », Close; « Save to
project » only without it); ① adds Markers ticked and Stability 1.25 (Thomas, 11/12); §3's « Save FAILED » item
takes the autosave's « NOT saved ». ③ left as it was (« Keep and save » or « Cancel - put back »): the check-list
says « Cancel - put back » until further word -- reported, not settled.
15/12 (hub walldance#t-092, the build t087-ropes): ① adds Ropes ticked (default on; a project saved with it off
keeps it off). Its « ropes: » line is never orange or red, so §3 has no item for it: docs/MESSAGES_FR.md §5.
-->

**Pour Nico, seul en régie** — répétition 7–8/12, représentation 12/12. <kbd>`CALIBRATE`</kbd> = texte de l'écran ; **[à compléter par Thomas]** = rempli avant impression ; lien = ce cas en images ([*Situations*](SITUATIONS_FR.md)). **Noter** = au cahier de régie : l'heure, le message (premiers mots), ce qui a été fait. Toujours : l'action, ou noter et continuer, ou le secours (§4). <!-- src: gui_builder.py:900 «CALIBRATE» -->

## 1. Lancer

- Portable sur secteur, arrière surélevé ; projecteur IR allumé près de l'objectif ; aucune lampe dans l'image.
- **« WallDance (répétition) »**. Nouveau lieu : <kbd>`New`</kbd>, nom = lieu + date, <kbd>`Create`</kbd>, puis tout le calage ; même lieu, autre soir : son projet, <kbd>`Launch`</kbd>. Jamais <kbd>`Rename`</kbd> ni <kbd>`Delete`</kbd>. <!-- src: gui.py:2599 «New» ; gui.py:2679 «Create» ; gui.py:2592 «Launch» ; gui.py:2594 «Rename» ; gui.py:2596 «Delete» -->
- `Previous session crashed (…)` rouge — la séance d'avant s'est arrêtée net → **noter, continuer.** <!-- src: services/crash_marker.py:174 «Previous session crashed (» -->

## 2. Le calage ①–⑤

**① Le cadrage — <kbd>`1 Rig`</kbd>** — caméra fixée, mise au point sous le projecteur IR (<kbd>`Phone monitor`</kbd>). Bougée : ② à ⑤. <!-- src: gui_builder.py:651 «1 Rig» ; gui_builder.py:868 «Phone monitor» -->

- Zone de détection : <kbd>`Region of Interest`</kbd>, <kbd>`Enable ROI`</kbd>, double-clic sur l'image, tracer le mur dansé + marge. <!-- src: gui_builder.py:2111 «Region of Interest» ; gui_builder.py:2114 «Enable ROI» -->
- Masque : <kbd>`Exclusion Mask`</kbd>, <kbd>`Edit`</kbd>, seulement où personne ne danse jamais ; dans le doute, rien. <!-- src: gui_builder.py:2065 «Exclusion Mask» ; gui_builder.py:2072 «Edit» -->
- <kbd>`3 Live`</kbd> : <kbd>`Max dancers`</kbd> = le nombre de danseurs sur le mur ; <kbd>`Markers`</kbd> et <kbd>`Ropes`</kbd> cochés ; <kbd>`Stability`</kbd> 1.25. <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1263 «Max dancers» ; gui_builder.py:1322 «Markers» ; gui_builder.py:1382 «Ropes» ; gui_builder.py:1273 «Stability» -->

**② Le calibrage à vide — <kbd>`2 Calibrate`</kbd>** — mur vide, personne dans l'image. <!-- src: gui_builder.py:652 «2 Calibrate» -->

- <kbd>`CALIBRATE`</kbd> : 20 à 30 s ; un 2e appui annule. <!-- src: gui_builder.py:900 «CALIBRATE» -->
- [`Stopped: someone in view, …`](SITUATIONS_FR.md#calibrate_with_dancer) → **vider le mur, ou masquer l'objet (<kbd>`1 Rig`</kbd>, <kbd>`Exclusion Mask`</kbd>, <kbd>`Edit`</kbd>, ses cases, <kbd>`Edit`</kbd>, <kbd>`Ctrl+S`</kbd>), puis <kbd>`CALIBRATE`</kbd>.** Une personne sur une case masquée entre dans l'image de fond. <!-- src: gui_builder.py:900 «CALIBRATE» ; runtime/calibration_flows.py:749 «Stopped: someone in view, » ; gui_builder.py:651 «1 Rig» ; gui_builder.py:2065 «Exclusion Mask» ; gui_builder.py:2072 «Edit» ; gui_builder.py:396 «Ctrl+S» -->
- Carte `Scene Calibration` : `Kept gamma …` ou `Kept the current gamma …` = bon. `YOLO now and then sees a person on the EMPTY wall …` — [objet pris pour quelqu'un](SITUATIONS_FR.md#object_taken_for_person) → **le masquer ou l'ôter, <kbd>`CALIBRATE`</kbd>.** <!-- src: gui.py:3164 «Scene Calibration» ; core/empty_wall.py:228 «Kept gamma » ; core/empty_wall.py:225 «Kept the current gamma » ; core/empty_wall.py:232 «YOLO now and then sees a person on the EMPTY wall» ; gui_builder.py:900 «CALIBRATE» -->
- Dernière ligne, `Wall light: …` : `being measured …` → **attendre, mur vide** ; `no verdict - … - Calibrate on the empty wall` → **<kbd>`CALIBRATE`</kbd>, mur vide** ; un verdict → **comme `wall light` ci-dessous.** <!-- src: core/light_verdict.py:84 «Wall light: » ; app.py:206 «being measured» ; app.py:207 «no verdict - » ; app.py:208 «Calibrate on the empty wall» ; gui_builder.py:900 «CALIBRATE» ; core/ops_monitor.py:748 «wall light» -->
- [`wall light` rouge](SITUATIONS_FR.md#wall_light_uneven), `aim the IR flood more toward …`, `move the IR flood back from the wall …`, `Kept the exposure, the bright spot stays at white` → **si possible, déplacer le projecteur IR, puis ②.** <!-- src: core/ops_monitor.py:748 «wall light» ; core/light_verdict.py:200 «aim the IR flood more toward » ; core/light_verdict.py:205 «move the IR flood back from the wall» ; core/calibration.py:403 «Kept the exposure, the bright spot stays at white» -->
- La carte dit `Saved to project.` : <kbd>`Close`</kbd> ; sinon <kbd>`Save to project`</kbd>. Bon quand : `empty wall: ready (…)`. <!-- src: gui.py:2478 «Saved to project.» ; gui.py:2480 «Close» ; gui.py:3184 «Save to project» ; app.py:2240 «empty wall: ready» -->
- Enregistrement du mur vide : <kbd>`REC`</kbd>, un emplacement libre (1 à 9), 15 s, <kbd>`REC`</kbd>. Noter l'emplacement, l'éclairage. <!-- src: gui_builder.py:1465 «REC» -->

**③ Le calibrage danseur — <kbd>`A DANCER, 10 s`</kbd>** — **pas pour l'instant** (hauteur 150, sans <kbd>`RUN`</kbd>). Lancé par erreur : **<kbd>`Cancel - put back`</kbd>** ; <kbd>`Keep and save`</kbd> garde 150 de toute façon (`held at the floor 150`). Le message `Set: …`, `two people on the wall - nothing set`, `nobody seen …`, `… saw her in …` : sans suite. <!-- src: gui_builder.py:998 «A DANCER, 10 s» ; gui_builder.py:1170 «RUN» ; runtime/calibration_flows.py:1111 «Set: » ; gui.py:1001 «Keep and save» ; gui.py:1004 «Cancel - put back» ; runtime/calibration_flows.py:1115 «held at the floor » ; runtime/calibration_flows.py:1096 «two people on the wall - nothing set» ; runtime/calibration_flows.py:1093 «nobody seen » ; runtime/calibration_flows.py:1089 «saw her in » --><br>**④ Le contrôle — <kbd>`Check readiness`</kbd>** (<kbd>`2 Calibrate`</kbd>) — seul au démarrage et après <kbd>`CALIBRATE`</kbd>. `READY` = tout **[OK]** vert ; `NOT ALL CHECKED` = des `[NOT CHECKED]` bleu-gris (normal : `dancer size` avant ③). <!-- src: gui_builder.py:937 «Check readiness» ; gui_builder.py:900 «CALIBRATE» ; gui_builder.py:652 «2 Calibrate» ; core/ops_monitor.py:59 «READY» ; core/ops_monitor.py:59 «NOT ALL CHECKED» ; core/ops_monitor.py:55 «NOT CHECKED» ; core/ops_monitor.py:395 «dancer size» ; gui.py:3325 «STATUS_WORDS.get(status» ; gui.py:3312 «"skip": NOT_CHECKED_COLOR» --><br>**⑤ La mise en jeu — <kbd>`RUN`</kbd>** — rester en <kbd>`RUN`</kbd>, pas <kbd>`STANDBY`</kbd>. `Go-Live check: …` résume ④. <kbd>`Ctrl+S`</kbd> sauvegarde. <!-- src: gui_builder.py:1170 «RUN» ; gui_builder.py:1159 «STANDBY» ; core/ops_monitor.py:127 «Go-Live check: » ; gui_builder.py:396 «Ctrl+S» -->

**En jeu** — un seul réglage, <kbd>`Max dancers`</kbd>, et ce qu'un message demande (<kbd>`LIVE`</kbd>, <kbd>`Enable OSC`</kbd>, <kbd>`Auto: off`</kbd>) ; aucune lettre au clavier, aucun clic sur un emplacement (1 à 9). <!-- src: gui_builder.py:1263 «Max dancers» ; gui_builder.py:1470 «LIVE» ; gui_builder.py:1722 «Enable OSC» ; core/swipe_auto.py:66 «Auto: off» @«MODE_OFF: "Auto: off"» ; ui/adapter.py:348 «mvKey_P» -->

- Bandeau d'état : `OK` vert = rien ; `WARN` orange, `FAIL` rouge = le pire souci : §3. `(+N: ...)`, `...` : rien. <!-- src: core/ops_monitor.py:55 «OK» ; core/ops_monitor.py:55 «WARN» ; core/ops_monitor.py:55 «FAIL» ; ui/line_fit.py:136 «(+» ; ui/line_fit.py:36 «...» -->
- Orange : continuer, noter. Rouge : l'action du §3 si elle n'arrête rien ; sinon, entre deux pièces.
- Point à bord orange : point maintenu, le danseur n'est pas vu. <!-- src: core/visualization.py:34 «orange: holding» -->
- `LECTURE - pas en direct` — [un enregistrement joue](SITUATIONS_FR.md#recording_playing) → **<kbd>`LIVE`</kbd>, tout de suite.** <!-- src: gui_builder.py:509 «LECTURE - pas en direct» ; gui_builder.py:1470 «LIVE» -->

**Essai d'autres réglages** — échauffement seulement, facultatif. En <kbd>`RUN`</kbd>, après 2 min 30 de danse : <kbd>`Try other settings`</kbd>. `keep …` → **rien.** Autre réglage → **noter ; <kbd>`Dismiss`</kbd>, ou <kbd>`Apply …`</kbd> (sans arrêt) ; `… (STANDBY: …)` : <kbd>`STANDBY`</kbd> d'abord.** 1 min après : bandeau vert, visuels fluides → **<kbd>`Ctrl+S`</kbd>** ; sinon → **relancer sans <kbd>`Ctrl+S`</kbd> (§4).** <!-- src: gui_builder.py:1170 «RUN» ; gui_builder.py:949 «Try other settings» ; core/swipe.py:493 «keep » ; gui_builder.py:985 «Dismiss» ; app.py:3674 «Apply » ; app.py:3682 «(STANDBY: » ; gui_builder.py:1159 «STANDBY» ; gui_builder.py:396 «Ctrl+S» --><br>**Essai automatique** — <kbd>`Auto: suggest`</kbd>, par défaut. [Ligne orange](SITUATIONS_FR.md#swipe_suggestion) finie par `note the time and this line` → **la noter ; son <kbd>`Apply …`</kbd> comme à l'échauffement, jamais en jeu.** Alerte rouge `… set Auto to off`, image ou visuels lents → **<kbd>`Auto:`</kbd> sur <kbd>`Auto: off`</kbd>, <kbd>`Ctrl+S`</kbd> ; ne rien fermer, ne rien reconstruire.** <!-- src: core/swipe_auto.py:66 «Auto: suggest» @«MODE_OFF: "Auto: off"» ; core/swipe_auto.py:269 «note the time and this line» ; app.py:3674 «Apply » ; gui_builder.py:976 «Apply» @«label="Apply"» ; runtime/seamless_switch.py:147 «set Auto to off» @«AUTO_TODO =» ; core/swipe_auto.py:66 «Auto: » @«MODE_OFF: "Auto: off"» ; core/swipe_auto.py:66 «Auto: off» @«MODE_OFF: "Auto: off"» ; gui_builder.py:396 «Ctrl+S» -->

## 3. Orange ou rouge : quoi faire

<!-- Readiness rows: core/ops_monitor.py check_* (rows rendered by gui.py show_readiness_rows); alerts: HealthMonitor.tick, each shown as a red toast "/!\ <message>" (ui/adapter.py:346), light_changed also kept in the Alerts strip (ui/adapter.py:34). -->

- `not open`, `CAM: OFF`, `RECONNECTING`, `Camera down for …` — caméra perdue → **câble USB3, alimentation.** <!-- src: core/ops_monitor.py:134 «not open» ; gui_builder.py:423 «CAM:» ; gui_builder.py:433 «RECONNECTING» ; core/ops_monitor.py:1009 «Camera down for » -->
- `camera stalls: …` orange, `the picture freezes often` rouge — [la caméra se fige](SITUATIONS_FR.md#camera_stalls) → **entre deux pièces : rebrancher à fond le câble USB, aux deux bouts ; toujours orange : l'autre câble.** <!-- src: core/ops_monitor.py:1396 «camera stalls» ; core/ops_monitor.py:1403 «the picture freezes often» -->
- `no IR light reaches the camera …` → **allumer le projecteur IR, vérifier son courant, ôter le bouchon.** <!-- src: core/ops_monitor.py:755 «no IR light reaches the camera» -->
- [`below the 15 FPS show floor`](SITUATIONS_FR.md#fps_under_floor), `FPS dropped to …`, `FPS:` rouge → **secteur branché ; fermer tout sauf WallDance et TouchDesigner.** <!-- src: core/ops_monitor.py:144 «FPS show floor» ; core/ops_monitor.py:888 «FPS dropped to » ; gui_builder.py:461 «FPS:» -->
- `gpu: … at/above 90 C`, `GPU at … C` — trop chaud → **surélever l'arrière, dégager les aérations.** <!-- src: core/ops_monitor.py:544 «at/above» ; core/ops_monitor.py:1030 «GPU at » -->
- `tensorrt:`, `TensorRT OFF - running PyTorch (…)`, `[CPU FALLBACK]`, `Running on CPU`, `frame processing error …` en boucle — détection dégradée → **relancer (§4) ; jamais <kbd>`Rebuild TRT`</kbd>.** <!-- src: core/ops_monitor.py:190 «tensorrt» ; runtime/model_controller.py:488 «TensorRT OFF - running PyTorch (» ; gui_builder.py:456 «[CPU FALLBACK]» ; runtime/main_loop.py:361 «Running on CPU» ; runtime/main_loop.py:474 «frame processing» ; gui_builder.py:491 «Rebuild TRT» -->
- `nothing listening on …`, `OSC send to … failing` — [rien ne part](SITUATIONS_FR.md#visuals_not_listening) → **(re)lancer les visuels (TouchDesigner).** <!-- src: core/ops_monitor.py:263 «nothing listening on » ; core/osc_output.py:66 «OSC send to » -->
- `OSC: OFF`, `osc: disabled`, `output: OSC is off` — [envoi coupé](SITUATIONS_FR.md#osc_off) → **<kbd>`Advanced`</kbd>, <kbd>`OSC`</kbd>, cocher <kbd>`Enable OSC`</kbd>.** <!-- src: gui_builder.py:439 «OSC:» ; core/ops_monitor.py:278 «disabled» ; core/ops_monitor.py:1432 «OSC is off» ; gui_builder.py:695 «Advanced» ; gui_builder.py:1719 «OSC» @«label="OSC"» ; gui_builder.py:1722 «Enable OSC» -->
- `calibration: …`, `empty wall: none`, `other camera crop`, `scene changed`, `stale since …`, `the empty-wall picture is not this wall …` — [normal à l'arrivée](SITUATIONS_FR.md#no_plate) → **mur vide (`the wall is empty now: …`) : <kbd>`STANDBY`</kbd>, ②.** <!-- src: gui_builder.py:1159 «STANDBY» ; core/ops_monitor.py:290 «calibration» ; app.py:2239 «empty wall: none» ; app.py:2241 «other camera crop» ; app.py:2242 «scene changed» ; core/ops_monitor.py:1459 «stale since » ; core/reference_watch.py:234 «the empty-wall picture is not this wall» ; core/reference_watch.py:604 «the wall is empty now: » ; gui.py:3184 «Save to project» -->
- `the camera moved about … px …` — caméra bougée → **<kbd>`STANDBY`</kbd>, vérifier le cadrage (<kbd>`1 Rig`</kbd>), puis ②.** <!-- src: core/reference_watch.py:231 «the camera moved about » ; gui_builder.py:1159 «STANDBY» ; gui_builder.py:651 «1 Rig» -->
- `ROI: off: YOLO watches the whole …`, `ROI: … cut to …`, `plate exposure: … RUN refuses it …` — [autre cadrage, autre exposition](SITUATIONS_FR.md#plate_other_crop) → **si `ROI` : retracer <kbd>`Region of Interest`</kbd> (①) ; puis ②.** <!-- src: core/ops_monitor.py:596 «off: YOLO watches the whole» ; core/ops_monitor.py:613 «cut to » ; core/ops_monitor.py:650 «RUN refuses it» ; gui_builder.py:2111 «Region of Interest» ; core/ops_monitor.py:596 «ROI» -->
- `empty wall: off` — image de fond non utilisée → **<kbd>`3 Live`</kbd> : cocher <kbd>`Use empty wall`</kbd>.** <!-- src: app.py:2238 «empty wall: off» ; gui_builder.py:653 «3 Live» ; gui_builder.py:1365 «Use empty wall» -->
- `The light is …x the empty-wall snapshot …` (reste dans `Alerts:`) → **au prochain mur vide : ②. Sinon, entre deux pièces : <kbd>`STANDBY`</kbd>, cliquer l'emplacement du mur vide de cet éclairage, ②, <kbd>`LIVE`</kbd>, <kbd>`RUN`</kbd>.** <!-- src: gui_builder.py:1159 «STANDBY» ; gui_builder.py:1170 «RUN» ; core/ops_monitor.py:993 «The light is » ; core/ops_monitor.py:993 «the empty-wall snapshot» ; gui_builder.py:1424 «Alerts:» ; gui_builder.py:1470 «LIVE» -->
- `points: … had no point for …` — [sans point](SITUATIONS_FR.md#max_dancers_low) → **danseur : vérifier <kbd>`Max dancers`</kbd> ; ombre, technicien : rien.** <!-- src: core/ops_monitor.py:1190 «points» ; core/ops_monitor.py:1344 «had no point for» ; gui_builder.py:1256 «Max dancers» -->
- `More people than max_persons visible …` — trop de monde → **vérifier <kbd>`Max dancers`</kbd>.** <!-- src: core/ops_monitor.py:933 «More people than max_persons visible» ; gui_builder.py:1263 «Max dancers» -->
- `No dancers tracked for … while RUNNING`, `Nobody seen by the detector for …`, `detector: nobody seen for …` — [rien de vu](SITUATIONS_FR.md#point_on_nobody) → **danseurs au mur : projecteur IR, image ; sinon : voir ce qui bouge sous le point.** <!-- src: core/ops_monitor.py:918 «No dancers tracked for » ; core/ops_monitor.py:911 «while RUNNING» ; core/ops_monitor.py:911 «Nobody seen by the detector » ; core/ops_monitor.py:1202 «detector» ; core/ops_monitor.py:1519 «nobody seen » -->
- `dancer size: not measured …`, `ENHANCEMENT OFF - run A DANCER …`, `… calibration looks stale …` → **③.** <!-- src: app.py:2808 «not measured» ; gui_builder.py:1792 «ENHANCEMENT OFF - run A DANCER» ; core/ops_monitor.py:955 «calibration looks stale» -->
- `A dancer, 10 s: not started, …`, `stopped, …`, `not kept, …` — [image de fond fausse](SITUATIONS_FR.md#dancer_step_before_calibrate) → **②, puis ③.** <!-- src: core/dancer_step.py:781 «A dancer, 10 s: not started, » ; core/dancer_step.py:785 «stopped, » ; core/dancer_step.py:789 «not kept, » -->
- `dancer size: … below the ~100 px …`, `… too small for this input …` (orange, <kbd>`3 Live`</kbd>) — danseurs trop petits → **entre deux pièces : resserrer <kbd>`Region of Interest`</kbd>, ② et ③.** <!-- src: core/ops_monitor.py:418 «dancer size» ; core/ops_monitor.py:418 «below the ~» ; gui_builder.py:653 «3 Live» ; core/dancer_step.py:749 «too small for this input» ; gui_builder.py:2111 «Region of Interest» -->
- `belt glare BLINDS …` — reflet de ceinture → **autre ceinture, ③.** <!-- src: core/dancer_step.py:402 «belt glare BLINDS» -->
- `OFF, but Calibrate chose …` → **<kbd>`Ctrl+Shift+E`</kbd>, <kbd>`Advanced`</kbd>, <kbd>`Enhancement`</kbd>, <kbd>`Enable`</kbd>, <kbd>`Ctrl+Shift+E`</kbd>.** <!-- src: core/ops_monitor.py:568 «OFF, but Calibrate chose» ; core/ops_monitor.py:552 «Ctrl+Shift+E» ; gui_builder.py:695 «Advanced» ; gui_builder.py:1797 «Enhancement» @«label="Enhancement"» ; gui_builder.py:1804 «Enable» -->
- `Calibrate: scene too noisy for MOG2 …` — image bruitée → **éclairer le mur plus également, <kbd>`CALIBRATE`</kbd>.** <!-- src: runtime/calibration_flows.py:472 «Calibrate: scene too noisy for MOG2» ; gui_builder.py:900 «CALIBRATE» -->
- `Calibration cancelled`, `Start the camera or play a recording first` → **<kbd>`LIVE`</kbd>, <kbd>`CALIBRATE`</kbd>.** <!-- src: runtime/calibration_flows.py:260 «Calibration cancelled» ; runtime/calibration_flows.py:276 «Start the camera or play a recording first» ; gui_builder.py:1470 «LIVE» ; gui_builder.py:900 «CALIBRATE» -->
- `Save FAILED: …`, `NOT saved` — projet pas sauvegardé → **refaire <kbd>`Ctrl+S`</kbd> ; sinon noter (le réglage reste actif).** <!-- src: runtime/config_manager.py:469 «Save FAILED: » ; runtime/autosave.py:300 «NOT saved» ; gui_builder.py:396 «Ctrl+S» -->
- `disk:` — disque presque plein → **ne plus enregistrer (<kbd>`REC`</kbd>).** <!-- src: core/ops_monitor.py:532 «disk» @«CheckResult("disk", "warn", detail)» ; gui_builder.py:1465 «REC» -->
- `REMOTE`, `Exposure-limited: … FPS`, `Config: … adjusted on load …`, `link limit … MB/s` — normal → **rien.** <!-- src: gui_builder.py:443 «REMOTE» ; gui.py:2246 «Exposure-limited: » ; runtime/config_manager.py:831 «adjusted on load» ; core/ops_monitor.py:163 «link limit » -->

## 4. Secours

**Relancer WallDance** — fermer (sa croix) ; « WallDance (répétition) », même projet, <kbd>`Launch`</kbd> ; ④, ⑤. Sans `empty wall: ready (…)` : ②. Figé : Ctrl+Maj+Échap, `WallDance Control Panel`, « Fin de tâche » ; jamais TouchDesigner. <!-- src: gui.py:2592 «Launch» ; app.py:2240 «empty wall: ready» ; gui.py:3545 «WallDance Control Panel» --><br>**Secours pas à pas : l'icône « WallDance » (08/10)** — 1) Fermer « WallDance (répétition) » ; TouchDesigner reste ouvert. 2) « WallDance » : `WallDance Launcher` lance WallDance seul. 3) `Update Available` : **Non** ; `Local Version Differs` : <kbd>`Keep local version`</kbd>. 4) Le projet du lieu, <kbd>`Launch`</kbd> ; sinon <kbd>`New`</kbd>, <kbd>`Create`</kbd>. 5) ① ② ④ ⑤. 6) Laisser le lanceur ouvert. Rien ne repart : continuer sans suivi, noter. <!-- src: launcher/gui.py:75 «WallDance Launcher» ; launcher/gui.py:410 «Update Available» ; launcher/gui.py:196 «Local Version Differs» ; launcher/gui.py:204 «Keep local version» ; gui.py:2592 «Launch» ; gui.py:2599 «New» ; gui.py:2679 «Create» -->

**7–8/12** — Thomas absent, un peu au téléphone le 7/12 : ne pas l'attendre. Bandeau jaune `MESSAGE DU SUPPORT` (assistance à distance) : le lire, <kbd>`J'ai lu`</kbd> ; qui peut en envoyer : **[à compléter par Thomas]**. <!-- src: gui_builder.py:530 «MESSAGE DU SUPPORT» ; gui_builder.py:531 «J'ai lu» --><br>**12/12** — personne ne répond : tout est dans cette fiche. Secours humain : **[à compléter par Thomas : une personne, ou aucune]**. Numéros : carte papier remise avec la fiche, jamais ici.
