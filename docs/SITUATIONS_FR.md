# WallDance — Situations

<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ .md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;box-shadow:none}</style>


<!--
N1 (hub walldance#t-065, 28/11): the technician's booklet « Situations », in French, for Nico alone with the app on a
show night (Thomas away). One page per situation of the verified catalogue (tmp_analysis/r2-1126/gates/sit1:
CATALOGUE.md + situations.json, 28 situations, each fault reproduced by running cordee-r2 @ 13138ba on the 08/10
façade takes, l @ 1920 x 1056), in the catalogue's ranking. The build Nico runs is 13138ba plus the automatic
swipe's three patches of 28/11 (gates/sadv/final: « suggest » by default, a background suggestion is advice only,
no Apply button on it -- its Apply released again on 29/11, see sapply below): the swipe page quotes their sentences
from gates/sadv/final/STRINGS.txt.
Conventions:
- A code span = a string exactly as the app shows it (English). « … » inside a span = a value the app fills in.
  Every line with a code span carries a citation comment: `application/src/<file>:<line> «snippet»`, the snippet a
  literal piece of a span of that line, found in a string literal at that line of the tree the booklet ships in
  (written on 13138ba; re-pointed on 28/11 onto fe28d83, which carries the swipe's three patches and its fix);
  `STRINGS.txt (block N)` for a sentence of the three swipe patches (gates/sadv/final/STRINGS.txt).
- Each page heading carries `{ #<situation id> }` (attr_list on the website): the exercises link
  SITUATIONS_FR.md#<id>. The ids are the catalogue's.
- Pictures: docs/img/situations/<id>_avant.png / <id>_apres.png, taken later from the final build by the capture
  kit (gates/shots3) from the plan in tmp_analysis/r2-1126/n1/shots.json.
- Every instruction ends in something Nico does alone: note the time and the line and carry on, apply the fix, or
  switch to the fallback. The booklet must not contradict GUIDE_OPERATEUR_FR.md and FICHE_TECHNICIEN_FR.md.
docfix (28/11): citations re-pointed; « 14. Le mauvais modèle » answers its open question from the code: from x @ 1280 on
the façade's tall zone, the operator's swipe tries the 1920 x 1056 inputs (core/swipe_runner.py plan_candidates: both
models at the largest suitable input with an engine, while the dancer is under 200 px in the network), so it can name
l @ 1920 x 1056; its Apply is then another input size (runtime/seamless_switch.py SIZE_CHANGE_SEAMLESS = False): the
reload, STANDBY only, refused in RUN. The same-input « Apply … » switches between two frames in RUN (Thomas, 28/11).
The swipe page names the readiness row « … is still to load … » (msg/p7fix/STRINGS_P7FIX.txt).
sapply (29/11, hub walldance#t-068, Thomas: « i want advice + apply button ! »): core/config.py
SWIPE_AUTO_APPLY_RELEASED = True -- a background suggestion keeps its advice line (« …, seen twice: note the time and
this line ») and gets its Apply button back. The swipe page says when applying is sensible (seen twice, between two
pieces or at the warm-up, never in the middle of a piece), what happens (same input: between two frames; another size:
STANDBY only), the minute of checks after, Ctrl+S, and the way back (relaunch without Ctrl+S, the fallback). The
« advice only in this build » refusal is gone from the page (no longer shown). The sentences: msg/sapply/STRINGS_APPLY.txt.
Citations re-pointed onto the sapply tree (dcaea53 + this unit).
synth (29/11 evening, Thomas: « very wordy, extensive and hard to swallow … more synthetic, clear logic, factual, no
redundancies, the right terms »): rewritten to docs/REDACTION_FR.md (page shape: stake · avant · À l'écran · Cause ·
Faire · après · Une fois réglé; the imposed vocabulary). Procedures the guide holds are links to the guide's sections
of the new outline (synth/OUTLINE_GUIDE.md): recalibrating §7.2 (« recalibrer », defined once at the top), relaunching
§7.4, the fallback §8.8, the swipe's Apply and Auto: off §5.6; « en jeu : noter, continuer » said once at the top.
int (29/11 night): onto cordee-r2 @ 270b696 (47d1f66, the guarded Apply): the swipe page says, briefly, what the guide's
§5.6 holds -- the button gone after a look that could not run, the Drops <-> Ghosts dial, the slower model re-checked
at the press and watched 10 s, the minute after those 10 s, a way back that fails, a second press or Dismiss,
« that suggestion changed » (msg/sguard/STRINGS_GUARD.txt). Citations re-pointed onto 270b696.
Measurements cut to one « Mesuré » line per page; the full green health line quoted once (« Un soir normal »), then
`OK`; cases 17 and 18 point to n° 16's card instead of quoting it again. Anchors, pictures (alt short, caption one
sentence), and every on-screen line that identifies a case kept, verbatim, with its citation.
p2 (30/11; Thomas: « éviter trop de verbiage et de redondance et les détails trop poussés, cette doc doit permettre de
simplement et rapidement se familiariser avec l'interface »): same pages, same shape, shorter. Cut: every « Mesuré »
line and the legend's note on it; the bench's numbers that explain the engine rather than the gesture (the recordings'
names, « 85 à 89 s sur 90 », « 3 à 8 s sur 90 », « un arrêt de 4 s », « une fois en 40 s », the bench frame rate in the
legend, n° 4's bench card values « Kept gamma 0.80 / CLAHE 1.5 » and « Person height: 57 px (measured from 31
detections) », the zone sizes in n° 5's captions, the gamma in n° 9's caption); internal explanations (why a page has
no picture: gone from n° 10, 13, 20 and the swipe page, n° 12 keeps « caméra branchée seulement »; the 8/10 evening's
history in n° 11 and 15; « entre deux images, la danseuse bouge
plus »; how the swipe line's percentages read, said shorter; « vérifié par un test du logiciel »); repeated
reassurance (« aucun suivi perdu », « la pièce se joue aussi bien », « c'est connu »); the top's « Toujours une des
trois » folded into « En jeu ». Every page anchor, every picture, every other code span and its citation kept. Links into the guide follow synth/p2/OUTLINE2.md: « §6.1 » ->
#6-en-jeu, « §8.8 le secours » -> #8-secours-et-assistance; §6.2, §7.2, §7.4, §5.6 keep their anchors. The venue rule
(docs/REDACTION_FR.md §6, a new project per venue): n° 19 « un projet neuf (chaque nouveau lieu) », n° 21 « même
lieu, un autre soir ».
-->

**Pour le régisseur, seul en régie** (répétition des 7–8/12, représentation du 12/12) : une page par cas vu sur la façade du 8/10, avec cette version.

> <kbd>`CALIBRATE`</kbd> : le texte de l'écran, mot pour mot ; dans `… had no point for … s …`, « … » = un nombre, une heure ou un endroit écrit par WallDance. <!-- application/src/gui_builder.py:892 «CALIBRATE» ; application/src/core/ops_monitor.py:1320 «had no point for» -->

**En jeu** ([guide §6.2](GUIDE_OPERATEUR_FR.md#62-la-regle-en-jeu)) — « rien » = noter au cahier de régie (l'heure, le message, ce qui a été fait) et continuer. Orange : noter, agir entre deux pièces. Rouge : la consigne seulement si elle n'arrête rien ; sinon, comme l'orange. Seul réglage permis : <kbd>`Max dancers`</kbd>, et ce qu'un message demande (<kbd>`LIVE (camera)`</kbd>, <kbd>`Enable OSC`</kbd>, <kbd>`Auto: off`</kbd>). Plus de suivi : [le secours](GUIDE_OPERATEUR_FR.md#8-secours-et-assistance). <!-- application/src/gui_builder.py:1253 «Max dancers» ; application/src/gui_builder.py:514 «LIVE (camera)» ; application/src/gui_builder.py:1700 «Enable OSC» ; application/src/core/swipe_auto.py:66 «Auto: off» -->

**Recalibrer** ([guide §7.2](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces)) : sur le mur vide, ou sur l'enregistrement du mur vide de cet éclairage ; environ 30 s sans points pour les visuels (<kbd>`CALIBRATE`</kbd> : 20 à 30 s). <!-- application/src/gui_builder.py:892 «CALIBRATE» -->

**Sommaire** — [Un soir normal](#normal_evening) · [Les cinq choses à regarder](#cinq_choses)

- **Sans bruit** : [1. Image de fond plus sombre](#plate_dark_other_day) · [2. OSC coupé](#osc_off) · [3. Visuels qui n'écoutent pas](#visuals_not_listening) · [4. Danseuse masquée](#mask_hides_dancer) · [5. Zone trop petite](#roi_too_small) · [6. Max dancers bas](#max_dancers_low) · [7. Enregistrement lu](#recording_playing)
- **La façade** : [8. Lumière inégale](#wall_light_uneven) · [9. Quelqu'un au calibrage](#calibrate_with_dancer) · [10. Un objet](#object_taken_for_person) · [11. Autre cadrage](#plate_other_crop) · [12. Autre exposition](#plate_other_exposure) · [13. Caméra figée](#camera_stalls)
- **Les réglages** : [14. Mauvais modèle](#wrong_model) · [15. Amélioration éteinte](#enhancement_off) · [16. Calibrage danseur : deux personnes](#dancer_step_two_people) · [17. Calibrage danseur : personne](#dancer_step_nobody) · [18. Calibrage danseur trop tôt](#dancer_step_before_calibrate) · [19. Pas d'image de fond](#no_plate) · [20. Moins de 15 images/s](#fps_under_floor) · [21. Image de fond d'un autre jour](#plate_other_day_same_light) · [22. Max dancers haut](#max_dancers_high)
- **À la fin** : [Ctrl+S oublié](#ctrl_s_forgotten) · [L'essai automatique](#swipe_suggestion) · [Deux messages rares](#osc_send_failing)

<div style="break-before: page"></div>

## Un soir normal { #normal_evening }

*L'écran normal, et ses écarts brefs.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/normal_evening_apres.jpg" width="100%" alt="Un soir normal."><figcaption style="font-size: 0.9em; color: #444;">Bandeau d'état vert, Dancers: 2.</figcaption></figure>

**À l'écran**

- Bandeau d'état : `OK - all 7 checks fine (camera, output, points, empty wall, frames, engine, ...)`. <!-- application/src/core/ops_monitor.py:1552 «checks fine (» -->
- <kbd>`3 Live`</kbd> : `ids: D1 live | D2 live   belt: ready`. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/core/points_report.py:75 «ids: » ; application/src/core/points_report.py:14 «live» -->
- En bas : `Dancers:` `2` (points envoyés) ; `FPS:` vers 17. <!-- application/src/gui_builder.py:567 «Dancers:» ; application/src/gui_builder.py:581 «FPS:» -->
- <kbd>`2 Calibrate`</kbd> : `empty wall: ready (10-08 21:36, 1260x1824)`. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/app.py:2095 «empty wall: ready» -->
- `Alerts:` vide. <!-- application/src/gui_builder.py:1402 «Alerts:» -->

**Écarts brefs, normaux**

- La 1re seconde, bleu-gris : `NOT CHECKED - points: not checked: no frame yet`. <!-- application/src/core/ops_monitor.py:55 «NOT CHECKED» ; application/src/core/ops_monitor.py:1310 «not checked: » ; application/src/core/ops_monitor.py:1244 «no frame yet» -->
- Rouge 1 à 2 s, jusqu'à 3 fois en 90 s : `FAIL - points: a body on the wall has had no point for 3 s (centre) - if it is a dancer: check Max dancers (3 Live)`. <!-- application/src/core/ops_monitor.py:1318 «a body on the wall has» ; application/src/core/ops_monitor.py:1320 «had no point for» ; application/src/core/ops_monitor.py:1167 «check Max dancers (3 Live)» -->
- Par moments, `Dancers:` `2 (1 held)` : un point maintenu. <!-- application/src/gui_builder.py:567 «Dancers:» ; application/src/core/points_report.py:81 « held)» -->
- Un instant, dans `ids:` : `held on the foreground 0.1s` ou `coasting 0.2s`. <!-- application/src/core/points_report.py:75 «ids:» ; application/src/core/points_report.py:15 «held on the foreground» ; application/src/core/points_report.py:18 «coasting» -->
- `D2 lost` tant que la deuxième danseuse n'est pas sur le mur. <!-- application/src/core/points_report.py:19 «lost» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/normal_evening_avant.jpg" width="100%" alt="Le rouge bref."><figcaption style="font-size: 0.9em; color: #444;">Le rouge bref d'un soir normal.</figcaption></figure>

**Faire** — rien. Agir seulement si le rouge dure 10 s ou plus, ou si `Dancers:` reste sous le nombre de danseuses sur le mur : n° 4, 5 ou 6. <!-- application/src/gui_builder.py:567 «Dancers:» -->

<div style="break-before: page"></div>

## Les cinq choses à regarder { #cinq_choses }

*Les n° 3, 4, 5 et 20 gardent le bandeau d'état vert, le n° 14 presque : seules ces cinq choses les montrent.*

1. **Le bandeau d'état** ([guide §6](GUIDE_OPERATEUR_FR.md#6-en-jeu)) : `OK` vert, rien à faire ; `WARN` orange, `FAIL` rouge : l'action est à la fin du texte, et sur la page du cas. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/core/ops_monitor.py:55 «WARN» ; application/src/core/ops_monitor.py:55 «FAIL» -->
2. **`Dancers:`** = le nombre de danseuses sur le mur. Moins pendant plus de 10 s : n° 4, 5, 6. <!-- application/src/gui_builder.py:567 «Dancers:» -->
3. **`ids:`** (<kbd>`3 Live`</kbd>) : chaque danseuse sur le mur est `live`. `lost` pour une danseuse qui danse : n° 4, 5, 6. `(nothing sent)` : rien ne part aux visuels (n° 2). <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/core/points_report.py:14 «live» ; application/src/core/points_report.py:19 «lost» ; application/src/core/points_report.py:62 «(nothing sent)» ; application/src/core/points_report.py:75 «ids:» -->
4. **L'écran des visuels** (TouchDesigner) : les points suivent les danseuses. WallDance ne sait pas si les visuels écoutent (n° 3).
5. **Le contrôle** (<kbd>`2 Calibrate`</kbd>, <kbd>`Check readiness`</kbd>), au démarrage et après chaque <kbd>`CALIBRATE`</kbd> : `osc` (n° 3), `camera` (n° 20), `references` (n° 14, 21), `wall light` (n° 8). Sur la façade, `wall light` est rouge : l'en-tête peut dire `NOT READY` pour cette seule ligne. Un soir normal, `references` finit par `runs yolo11l-pose @ 1920x1056`. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:929 «Check readiness» ; application/src/gui_builder.py:892 «CALIBRATE» ; application/src/core/ops_monitor.py:278 «osc» ; application/src/core/ops_monitor.py:143 «camera» ; application/src/core/ops_monitor.py:1692 «references» ; application/src/core/ops_monitor.py:724 «wall light» ; application/src/core/ops_monitor.py:59 «NOT READY» ; application/src/core/ops_monitor.py:1684 «runs » -->

<div style="break-before: page"></div>

## 1. L'image de fond est d'un autre jour, plus sombre { #plate_dark_other_day }

*Le plus grave : presque plus aucun point.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/plate_dark_other_day_avant.jpg" width="100%" alt="Avant : bandeau d'état rouge."><figcaption style="font-size: 0.9em; color: #444;">Avant : bandeau d'état rouge, Dancers: 0.</figcaption></figure>

**À l'écran**

- Bandeau d'état rouge dès la 1re seconde : `FAIL - empty wall: the empty-wall picture is too dark for the foreground (its brightest part 13 DN, 2.1 x its noise, needs 3 x) - light the wall as for the show, then CALIBRATE on the empty wall (2 Calibrate), then Save to project` <!-- application/src/core/reference_watch.py:663 «the empty-wall picture is too dark for the foreground (its brightest part» ; application/src/core/reference_watch.py:626 «light the wall as for the show, then CALIBRATE on the empty wall (» -->
- 5 s après, dans `Alerts:` et en message rouge : `The light is >= 4x the empty-wall snapshot (10-14 10:02): between two pieces, in STANDBY, Calibrate on the empty wall (live with the stage cleared, or on this lighting's empty take, then back to LIVE) and Save - never play a take in RUN` <!-- application/src/gui_builder.py:1402 «Alerts:» ; application/src/core/ops_monitor.py:969 «The light is » ; application/src/core/ops_monitor.py:320 «, in STANDBY, Calibrate on the empty wall (live with the stage cleared, or» ; application/src/core/ops_monitor.py:321 «never play a take in RUN» -->
- `Dancers:` `0`, deux danseuses sur le mur. <!-- application/src/gui_builder.py:567 «Dancers:» -->
- Piège : <kbd>`2 Calibrate`</kbd> dit encore `empty wall: ready (10-14 10:02, 1260x1824)`. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/app.py:2095 «empty wall: ready» -->

**Cause** — image de fond d'un autre jour, plus sombre : WallDance ne sépare plus les danseuses du mur.

**Faire** — en jeu : rien. Au calage ou entre deux pièces : [recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/plate_dark_other_day_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert, Dancers: 2.</figcaption></figure>

**Une fois réglé**

- `OK` ; `ids: D1 live | D2 live   belt: ready` ; `Dancers:` `2` ; `empty wall: ready (…)` à la date et l'heure du jour. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/core/points_report.py:75 «ids: » ; application/src/gui_builder.py:567 «Dancers:» ; application/src/app.py:2095 «empty wall: ready» -->

<div style="break-before: page"></div>

## 2. L'envoi OSC est coupé { #osc_off }

*Seulement orange, mais les visuels ne reçoivent rien.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/osc_off_avant.jpg" width="100%" alt="Avant : bandeau d'état orange."><figcaption style="font-size: 0.9em; color: #444;">Avant : bandeau d'état orange, (nothing sent).</figcaption></figure>

**À l'écran**

- Bandeau d'état orange : `WARN - output: OSC is off: the visuals get no point - Advanced > OSC > Enable OSC` <!-- application/src/core/ops_monitor.py:1408 «OSC is off: the visuals get no point - » ; application/src/core/ops_monitor.py:271 «Advanced > OSC > Enable OSC» -->
- `ids: D1 live | D2 live   belt: ready   (nothing sent)` : danseuses suivies, rien n'est envoyé. <!-- application/src/core/points_report.py:75 «ids: » ; application/src/core/points_report.py:62 «(nothing sent)» -->
- Le contrôle, orange : `osc: disabled: the visuals get no point - Advanced > OSC > Enable OSC` <!-- application/src/core/ops_monitor.py:278 «disabled: the visuals get no point - » -->

**Cause** — l'envoi OSC coupé, puis sauvegardé ainsi.

**Faire** — tout de suite, même en <kbd>`RUN`</kbd> : <kbd>`Advanced`</kbd> (en haut à droite) → <kbd>`OSC`</kbd> → cocher <kbd>`Enable OSC`</kbd> ; puis <kbd>`Ctrl+S`</kbd>. <!-- application/src/gui_builder.py:1160 «RUN» ; application/src/gui_builder.py:687 «Advanced» ; application/src/gui_builder.py:1697 «OSC» ; application/src/gui_builder.py:1700 «Enable OSC» ; application/src/gui_builder.py:396 «Ctrl+S» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/osc_off_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert.</figcaption></figure>

**Une fois réglé**

- `OK` ; `ids: D1 live | D2 live   belt: ready` : les visuels reçoivent aussitôt. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/core/points_report.py:75 «ids: » -->
- Le contrôle, vert : `osc: probe sent to 127.0.0.1:9000 (UDP - listener cannot be confirmed)`. <!-- application/src/core/ops_monitor.py:265 «probe sent to » ; application/src/core/ops_monitor.py:266 «(UDP - listener cannot be confirmed)» -->

<div style="break-before: page"></div>

## 3. Les visuels (TouchDesigner) n'écoutent pas { #visuals_not_listening }

*Silencieux : le bandeau d'état reste vert.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/visuals_not_listening_avant.jpg" width="45%" alt="Avant : ligne osc rouge."><figcaption style="font-size: 0.9em; color: #444;">Avant : le contrôle, osc rouge.</figcaption></figure>

**À l'écran**

- Bandeau d'état vert (`OK`). <!-- application/src/core/ops_monitor.py:55 «OK» -->
- Seul le contrôle le dit (démarrage, après <kbd>`CALIBRATE`</kbd>, <kbd>`Check readiness`</kbd>), en rouge : `osc: host reachable but nothing listening on 127.0.0.1:9000` <!-- application/src/gui_builder.py:892 «CALIBRATE» ; application/src/gui_builder.py:929 «Check readiness» ; application/src/core/ops_monitor.py:263 «host reachable but nothing listening on » -->
- Aucun point ne bouge sur l'écran des visuels.

**Cause** — TouchDesigner n'est pas lancé, s'est arrêté, ou écoute sur un autre port que 9000.

**Faire** — tout de suite : (re)lancer TouchDesigner et son patch, entrée OSC sur le port 9000 ; puis <kbd>`2 Calibrate`</kbd> → <kbd>`Check readiness`</kbd> : la ligne `osc` repasse au vert. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:929 «Check readiness» ; application/src/core/ops_monitor.py:278 «osc» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/visuals_not_listening_apres.jpg" width="45%" alt="Après : ligne osc verte."><figcaption style="font-size: 0.9em; color: #444;">Après : le contrôle, osc vert.</figcaption></figure>

**Une fois réglé**

- `osc: probe sent to 127.0.0.1:9000 (UDP - listener cannot be confirmed)` (vert) ; les points bougent sur l'écran des visuels. <!-- application/src/core/ops_monitor.py:265 «probe sent to » ; application/src/core/ops_monitor.py:266 «(UDP - listener cannot be confirmed)» -->

<div style="break-before: page"></div>

## 4. Une danseuse dans une zone masquée { #mask_hides_dancer }

*Silencieux : ni rouge, ni orange, ni alerte.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/mask_hides_dancer_avant.jpg" width="100%" alt="Avant : Dancers: 1."><figcaption style="font-size: 0.9em; color: #444;">Avant : la danseuse dans les cases masquées (rose), sans point.</figcaption></figure>

**À l'écran**

- Bandeau d'état vert (`OK`). <!-- application/src/core/ops_monitor.py:55 «OK» -->
- `ids: D1 live | D2 lost   belt: ready` ; `Dancers:` `1`, deux danseuses sur le mur. <!-- application/src/core/points_report.py:75 «ids: » ; application/src/core/points_report.py:19 «lost» ; application/src/gui_builder.py:567 «Dancers:» -->
- <kbd>`1 Rig`</kbd> : des cases rouges de l'<kbd>`Exclusion Mask`</kbd> (cases ignorées) là où elle danse. <!-- application/src/gui_builder.py:643 «1 Rig» ; application/src/gui_builder.py:2043 «Exclusion Mask» -->

**Cause** — des cases masquées (pour cacher un objet) sous une danseuse : elle n'a aucun point.

**Faire** — en jeu : rien. Entre deux pièces (20 s sans points) :

1. <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1149 «STANDBY» -->
2. <kbd>`1 Rig`</kbd> → <kbd>`Exclusion Mask`</kbd> → <kbd>`Edit`</kbd>. <!-- application/src/gui_builder.py:643 «1 Rig» ; application/src/gui_builder.py:2043 «Exclusion Mask» ; application/src/gui_builder.py:2050 «Edit» -->
3. Cliquer chaque case rouge où elle danse (la case se libère) ; garder seulement celles de l'objet.
4. <kbd>`Edit`</kbd> (fini), puis <kbd>`Ctrl+S`</kbd>. <!-- application/src/gui_builder.py:2050 «Edit» ; application/src/gui_builder.py:396 «Ctrl+S» -->
5. <kbd>`3 Live`</kbd> → <kbd>`RUN`</kbd>. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1160 «RUN» -->

Même piège au calibrage : une personne dans des cases masquées n'arrête pas <kbd>`CALIBRATE`</kbd>, qui règle tout avec elle. Masque corrigé : [recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces). <!-- application/src/gui_builder.py:892 «CALIBRATE» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/mask_hides_dancer_apres.jpg" width="100%" alt="Après : Dancers: 2."><figcaption style="font-size: 0.9em; color: #444;">Après : Dancers: 2.</figcaption></figure>

**Une fois réglé**

- `ids: D1 live | D2 live   belt: ready` ; `Dancers:` `2`. <!-- application/src/core/points_report.py:75 «ids: » ; application/src/gui_builder.py:567 «Dancers:» -->

<div style="break-before: page"></div>

## 5. La zone de détection est trop petite { #roi_too_small }

*Silencieux : le bandeau d'état reste vert.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/roi_too_small_avant.jpg" width="75%" alt="Avant : Dancers: 1."><figcaption style="font-size: 0.9em; color: #444;">Avant : la zone trop courte, la danseuse du bas dehors.</figcaption></figure>

**À l'écran**

- Bandeau d'état vert (`OK`). <!-- application/src/core/ops_monitor.py:55 «OK» -->
- `ids: D1 live | D2 lost   belt: ready` ; `Dancers:` `1`. <!-- application/src/core/points_report.py:75 «ids: » ; application/src/core/points_report.py:19 «lost» ; application/src/gui_builder.py:567 «Dancers:» -->
- <kbd>`1 Rig`</kbd> : le rectangle de la zone ne couvre pas tout le mur dansé ; une danseuse est dehors. <!-- application/src/gui_builder.py:643 «1 Rig» -->
- Le contrôle : `wall light: the bottom of the zone is at least 51x brighter than the left (red above 4x): aim the IR flood more toward the top, away from the bottom, then Calibrate on the empty wall again`. **Ne pas bouger le projecteur IR** : c'est la zone trop petite qui fait dire cela. <!-- application/src/core/light_verdict.py:200 «aim the IR flood more toward the » ; application/src/core/ops_monitor.py:724 «wall light» -->

**Cause** — zone tracée trop serrée, ou caméra bougée : hors zone, personne n'est vu.

**Faire** — en jeu : rien. Entre deux pièces (1 min environ) :

1. <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1149 «STANDBY» -->
2. <kbd>`1 Rig`</kbd> → <kbd>`Region of Interest`</kbd> : double-cliquer l'image, tirer un rectangle autour de tout le mur dansé, avec une marge ; double-cliquer à nouveau. <!-- application/src/gui_builder.py:643 «1 Rig» ; application/src/gui_builder.py:2089 «Region of Interest» -->
3. [Recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/roi_too_small_apres.jpg" width="75%" alt="Après : Dancers: 2."><figcaption style="font-size: 0.9em; color: #444;">Après : la zone sur tout le mur dansé, Dancers: 2.</figcaption></figure>

**Une fois réglé**

- `ids: D1 live | D2 live   belt: ready` ; `Dancers:` `2` ; `wall light` redevient celle de la façade (n° 8). <!-- application/src/core/points_report.py:75 «ids: » ; application/src/gui_builder.py:567 «Dancers:» ; application/src/core/ops_monitor.py:724 «wall light» -->

<div style="break-before: page"></div>

## 6. Max dancers trop bas : 1 pour 2 danseuses { #max_dancers_low }

*Une danseuse sans point ; la correction est permise en jeu.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/max_dancers_low_avant.jpg" width="100%" alt="Avant : bandeau d'état rouge."><figcaption style="font-size: 0.9em; color: #444;">Avant : bandeau d'état rouge, Max dancers 1.</figcaption></figure>

**À l'écran**

- 4 s après l'entrée de la deuxième danseuse, rouge : `FAIL - points: a body on the wall has had no point for 4 s (centre) - if it is a dancer: check Max dancers (3 Live)` <!-- application/src/core/ops_monitor.py:1318 «a body on the wall has» ; application/src/core/ops_monitor.py:1320 «had no point for» ; application/src/core/ops_monitor.py:1167 «check Max dancers (3 Live)» -->
- `ids: D1 live   belt: ready` : un seul numéro. <!-- application/src/core/points_report.py:75 «ids: » -->

**Cause** — <kbd>`Max dancers`</kbd> resté à 1 (une pièce solo) : une seule danseuse suivie ; aucune ligne du contrôle ne le dit. <!-- application/src/gui_builder.py:1253 «Max dancers» -->

**Faire** — tout de suite, même en jeu : <kbd>`3 Live`</kbd> → <kbd>`Max dancers`</kbd> = le nombre de danseuses de la pièce (ici 2) ; <kbd>`Ctrl+S`</kbd>. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1253 «Max dancers» ; application/src/gui_builder.py:396 «Ctrl+S» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/max_dancers_low_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert, D1 live | D2 live.</figcaption></figure>

**Une fois réglé**

- Le deuxième point arrive aussitôt : `OK` ; `ids: D1 live | D2 live   belt: ready`. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/core/points_report.py:75 «ids: » -->

<div style="break-before: page"></div>

## 7. Un enregistrement est lu à la place de la caméra { #recording_playing }

*Les visuels suivent les danseuses d'un autre soir, pas celles du mur.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/recording_playing_avant.jpg" width="75%" alt="Avant : bandeau LECTURE."><figcaption style="font-size: 0.9em; color: #444;">Avant : bandeau rouge LECTURE - pas en direct.</figcaption></figure>

**À l'écran**

- Au-dessus de l'image, en rouge : `LECTURE - pas en direct`. <!-- application/src/gui_builder.py:501 «LECTURE - pas en direct» -->
- Bandeau d'état orange : `WARN - camera: a recording is playing, not the camera - LIVE (Recordings bar)   (+1: camera stalls)` <!-- application/src/core/ops_monitor.py:1396 «is playing, not the camera - LIVE (Recordings bar)» -->

**Cause** — un emplacement (1 à 9) a été cliqué en <kbd>`RUN`</kbd>. <!-- application/src/gui_builder.py:1160 «RUN» -->

**Faire** — tout de suite : <kbd>`LIVE (camera)`</kbd> sur le bandeau rouge (ou <kbd>`LIVE`</kbd> dans la barre des enregistrements). <!-- application/src/gui_builder.py:514 «LIVE (camera)» ; application/src/gui_builder.py:1448 «LIVE» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/recording_playing_apres.jpg" width="75%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : plus de bandeau rouge.</figcaption></figure>

**Une fois réglé**

- Le bandeau rouge disparaît ; `OK`. <!-- application/src/core/ops_monitor.py:55 «OK» -->

<div style="break-before: page"></div>

## 8. La lumière du mur est inégale { #wall_light_uneven }

*Rouge au contrôle sur la façade du 8/10, sans empêcher de jouer.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/wall_light_uneven_avant.jpg" width="45%" alt="Avant : wall light rouge."><figcaption style="font-size: 0.9em; color: #444;">Avant : le contrôle, wall light rouge.</figcaption></figure>

**À l'écran**

- Le contrôle, en rouge (jamais au bandeau d'état) : `wall light: the light is a spot in the middle of the zone, at least 9.2x brighter than the bottom left (red above 4x): move the IR flood back from the wall (or widen its beam) so it covers the whole zone, then Calibrate on the empty wall again` <!-- application/src/core/light_verdict.py:203 «light is a spot in the middle of the zone, » ; application/src/core/light_verdict.py:205 «IR flood back from the wall (or widen its beam) so it covers the whole zone, » -->

**Cause** — le projecteur IR fait une tache claire au milieu du mur.

**Faire** — au calage seulement : si possible, reculer le projecteur IR du mur ou ouvrir son faisceau ; puis, mur vide, <kbd>`2 Calibrate`</kbd> → <kbd>`CALIBRATE`</kbd>, <kbd>`Save to project`</kbd>. Impossible : continuer, tant que le bandeau d'état est vert et que `Dancers:` compte juste. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:892 «CALIBRATE» ; application/src/gui.py:3164 «Save to project» ; application/src/gui_builder.py:567 «Dancers:» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/wall_light_uneven_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert, D1 live | D2 live.</figcaption></figure>

**Une fois réglé** (ou sans réglage)

- `OK` ; `ids: D1 live | D2 live   belt: ready`. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/core/points_report.py:75 «ids: » -->

<div style="break-before: page"></div>

## 9. Calibrage avec quelqu'un sur le mur { #calibrate_with_dancer }

*<kbd>`CALIBRATE`</kbd> s'arrête sans rien changer : les anciens réglages restent.* <!-- application/src/gui_builder.py:892 «CALIBRATE» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/calibrate_with_dancer_avant.jpg" width="100%" alt="Avant : Someone is in view."><figcaption style="font-size: 0.9em; color: #444;">Avant : une danseuse au milieu du mur, CALIBRATE arrêté.</figcaption></figure>

**À l'écran**

- <kbd>`CALIBRATE`</kbd> commence par `Checking that the wall is empty...`. <!-- application/src/gui_builder.py:892 «CALIBRATE» ; application/src/runtime/calibration_flows.py:678 «Checking that the wall is empty...» -->
- Dans la 1re seconde : `Someone is in view, centre of the wall (x 524, y 611): Calibrate stopped and changed nothing. If it is a person: clear the wall. If it is an object: exclude it (1 Rig > Exclusion Mask) or move the Region of Interest off it. Then press Calibrate again.` <!-- application/src/runtime/calibration_flows.py:711 «Someone is in view, » ; application/src/runtime/calibration_flows.py:712 «If it is a person: clear the wall. If it is an object: » ; application/src/core/empty_wall.py:61 «Rig > Exclusion Mask) or move the Region of Interest off it» ; application/src/runtime/calibration_flows.py:713 «Then press Calibrate again.» -->

**Cause** — quelqu'un sur le mur (une danseuse qui s'échauffe).

**Faire** — au calage ou entre deux pièces : vider le mur ; <kbd>`2 Calibrate`</kbd> → <kbd>`CALIBRATE`</kbd> à nouveau (20 à 30 s) ; sur la carte `Scene Calibration`, <kbd>`Save to project`</kbd>. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:892 «CALIBRATE» ; application/src/gui.py:3144 «Scene Calibration» ; application/src/gui.py:3164 «Save to project» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/calibrate_with_dancer_apres.jpg" width="45%" alt="Après : la carte Scene Calibration."><figcaption style="font-size: 0.9em; color: #444;">Après : la carte Scene Calibration.</figcaption></figure>

**Une fois réglé**

- `Calibrating scene - keep the stage clear` (mur toujours vide), puis la carte, par exemple `Kept gamma 1.28 / CLAHE 2.5`. <!-- application/src/runtime/calibration_flows.py:328 «Calibrating scene - keep the stage clear» ; application/src/core/empty_wall.py:228 «Kept gamma » -->

<div style="break-before: page"></div>

## 10. Un objet pris pour quelqu'un arrête le calibrage { #object_taken_for_person }

*<kbd>`CALIBRATE`</kbd> ne finit pas tant que l'objet est là ; en <kbd>`RUN`</kbd>, il pourrait prendre un point.* <!-- application/src/gui_builder.py:892 «CALIBRATE» ; application/src/gui_builder.py:1160 «RUN» -->

**À l'écran**

- Mur vide, et pourtant : `Someone is in view, bottom left of the wall (x 405, y 1623): Calibrate stopped and changed nothing. If it is a person: clear the wall. If it is an object: exclude it (1 Rig > Exclusion Mask) or move the Region of Interest off it. Then press Calibrate again.` <!-- application/src/runtime/calibration_flows.py:711 «Someone is in view, » ; application/src/runtime/calibration_flows.py:712 «If it is a person: clear the wall. If it is an object: » ; application/src/core/empty_wall.py:61 «Rig > Exclusion Mask) or move the Region of Interest off it» ; application/src/runtime/calibration_flows.py:713 «Then press Calibrate again.» -->

**Cause** — un objet (une statue, une échelle, un manteau) ressemble à une personne pour la détection.

**Faire** — au calage ou entre deux pièces (1 min environ) :

1. Enlever l'objet. Impossible : <kbd>`1 Rig`</kbd> → <kbd>`Exclusion Mask`</kbd> → <kbd>`Edit`</kbd>, cliquer **seulement** ses cases (elles deviennent rouges), <kbd>`Edit`</kbd> à nouveau. <!-- application/src/gui_builder.py:643 «1 Rig» ; application/src/gui_builder.py:2043 «Exclusion Mask» ; application/src/gui_builder.py:2050 «Edit» -->
2. <kbd>`Ctrl+S`</kbd>. <!-- application/src/gui_builder.py:396 «Ctrl+S» -->
3. <kbd>`2 Calibrate`</kbd> → <kbd>`CALIBRATE`</kbd>, puis <kbd>`Save to project`</kbd>. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:892 «CALIBRATE» ; application/src/gui.py:3164 «Save to project» -->

Masquer le moins possible : une danseuse sur ces cases n'aura pas de point (n° 4).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/calibrate_with_dancer_apres.jpg" width="45%" alt="Après : la carte Scene Calibration."><figcaption style="font-size: 0.9em; color: #444;">Après : la carte du n° 9 (chiffres propres à chaque mur).</figcaption></figure>

**Une fois réglé**

- La carte `Scene Calibration`, par exemple `Kept gamma 1.42 / CLAHE 2.5`. <!-- application/src/gui.py:3144 «Scene Calibration» ; application/src/core/empty_wall.py:228 «Kept gamma » -->

<div style="break-before: page"></div>

## 11. L'image de fond est d'un autre cadrage { #plate_other_crop }

*Image de fond refusée : plus de points maintenus, plus de surveillance des corps sans point.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/plate_other_crop_avant.jpg" width="100%" alt="Avant : bandeau d'état rouge."><figcaption style="font-size: 0.9em; color: #444;">Avant : bandeau d'état rouge, other camera crop.</figcaption></figure>

**À l'écran**

- Bandeau d'état rouge dès la 1re seconde : `FAIL - empty wall: from another camera crop - when the wall is empty: CALIBRATE (2 Calibrate), then Save to project   (+2: plate exposure, points)` <!-- application/src/core/ops_monitor.py:1446 «from another camera crop - » ; application/src/core/ops_monitor.py:1172 «when the wall is empty: CALIBRATE (» -->
- <kbd>`2 Calibrate`</kbd> : `empty wall: other camera crop - Calibrate on the empty wall (10-08 20:06, 1296x1776)` <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/app.py:2096 «empty wall: other camera crop - Calibrate on the empty wall» -->
- Le contrôle, rouge : `plate exposure: taken on a 1296x1776 picture, the camera gives 1260x1824 - RUN refuses it: Calibrate on the empty wall` <!-- application/src/core/ops_monitor.py:621 «picture, the camera gives » ; application/src/core/ops_monitor.py:626 «- RUN refuses it: Calibrate on the empty wall» -->

**Cause** — le cadrage de la caméra a changé après l'image de fond.

**Faire** — en jeu : rien. Au calage ou entre deux pièces : [recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/plate_other_crop_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert, empty wall: ready.</figcaption></figure>

**Une fois réglé**

- `OK` ; `empty wall: ready (…, 1260x1824)`. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/app.py:2095 «empty wall: ready» -->

<div style="break-before: page"></div>

## 12. L'image de fond est d'une autre exposition { #plate_other_exposure }

*Comme le n° 11 : image de fond refusée.*

*Pas d'image : ce cas ne se voit que caméra branchée.*

**À l'écran**

- Bandeau d'état rouge : `FAIL - plate exposure: plate taken at 25.0 ms, the camera is at 12.0 ms - RUN refuses it: Calibrate on the empty wall   (+1: points)` <!-- application/src/core/foreground.py:76 «ms, the camera is at » ; application/src/core/ops_monitor.py:626 «- RUN refuses it: Calibrate on the empty wall» -->
- Une seconde après : `FAIL - empty wall: no longer matches the wall (...) - when the wall is empty: CALIBRATE (2 Calibrate), then Save to project   (+2: ...)` <!-- application/src/core/ops_monitor.py:1448 «no longer matches the wall» ; application/src/core/ops_monitor.py:1172 «when the wall is empty: CALIBRATE (» -->
- <kbd>`2 Calibrate`</kbd> : `empty wall: scene changed - Calibrate on the empty wall (10-08 21:36, 1260x1824)` <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/app.py:2097 «empty wall: scene changed - Calibrate on the empty wall» -->

**Cause** — l'exposition de la caméra a changé après l'image de fond (à la main, ou par un <kbd>`CALIBRATE`</kbd> sous une autre lumière). <!-- application/src/gui_builder.py:892 «CALIBRATE» -->

**Faire** — en jeu : rien. Au calage ou entre deux pièces : [recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/plate_other_exposure_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert, empty wall: ready.</figcaption></figure>

**Une fois réglé**

- `OK` ; `empty wall: ready (…, 1260x1824)`. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/app.py:2095 «empty wall: ready» -->

<div style="break-before: page"></div>

## 13. La caméra se fige (USB) { #camera_stalls }

*Chaque arrêt : 2 à 6 s sans point frais ; les points reviennent seuls.*

**À l'écran**

- Pendant un arrêt, l'image se fige ; bandeau d'état bleu-gris : `NOT CHECKED - points: not checked: no new frame processed` <!-- application/src/core/ops_monitor.py:55 «NOT CHECKED» ; application/src/core/ops_monitor.py:1312 «not checked: no new frame processed» -->
- Après le deuxième arrêt, orange : `WARN - camera stalls: 2.0 a minute (2 in the last 0.4 min of camera) - at the next break: reseat the camera's USB cable at both ends, then try the other cable` <!-- application/src/core/ops_monitor.py:1377 «min of camera)» ; application/src/core/ops_monitor.py:1171 «reseat the camera's USB cable at both ends, then try the other cable» -->
- L'orange reste environ 1 min 30 après le dernier arrêt. Plus souvent (6 par minute) : rouge, `the picture freezes often`. <!-- application/src/core/ops_monitor.py:1379 «the picture freezes often» -->

**Cause** — un câble USB3 mal enfoncé ou trop long, un hub, le port du portable.

**Faire** — en jeu : rien. Entre deux pièces : rebrancher à fond le câble USB de la caméra, aux deux bouts ; toujours orange ou rouge : mettre l'autre câble.

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/camera_stalls_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert.</figcaption></figure>

**Une fois réglé**

- Bandeau d'état `OK`. <!-- application/src/core/ops_monitor.py:55 «OK» -->

<div style="break-before: page"></div>

## 14. Le mauvais modèle pour la façade { #wrong_model }

*Presque silencieux : le point saute, le bandeau d'état reste presque toujours vert.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/wrong_model_avant.jpg" width="45%" alt="Avant : le contrôle, modèle x."><figcaption style="font-size: 0.9em; color: #444;">Avant : le contrôle, runs yolo11x-pose @ 1280.</figcaption></figure>

**À l'écran**

- Le contrôle, ligne `references` : elle finit par `runs yolo11x-pose @ 1280` au lieu de `runs yolo11l-pose @ 1920x1056`. <!-- application/src/core/ops_monitor.py:1684 «runs » ; application/src/core/ops_monitor.py:1692 «references» -->
- La ligne `net input`, **verte** : `net input: square 1280, 46 % padding for the 965x1771 ROI`. Quand <kbd>`Use it`</kbd> est proposé sous la zone, elle finit par la même taille : `… fits your zone: 'Use it' under the zone (1 Rig)`. <!-- application/src/core/ops_monitor.py:234 «% padding for the » ; application/src/core/fit_input.py:425 « fits your zone: 'Use it' under the zone (1 Rig)» ; application/src/core/ops_monitor.py:246 «net input» -->
- De temps en temps, rouge : `FAIL - points: a body on the wall has had no point for 4 s (centre) - if it is a dancer: check Max dancers (3 Live)`. <!-- application/src/core/ops_monitor.py:1318 «a body on the wall has» ; application/src/core/ops_monitor.py:1320 «had no point for» ; application/src/core/ops_monitor.py:1167 «check Max dancers (3 Live)» -->

**Cause** — le modèle « x » à 1280 (un réglage changé) au lieu de « l » à 1920 x 1056.

**Faire** — à l'échauffement, en <kbd>`RUN`</kbd>, danseuses sur le mur depuis 2 min 30 : <kbd>`2 Calibrate`</kbd> → <kbd>`Try other settings`</kbd> ([guide §5.6](GUIDE_OPERATEUR_FR.md#56-essayer-dautres-reglages-try-other-settings)). <!-- application/src/gui_builder.py:1160 «RUN» ; application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:941 «Try other settings» -->

- Il propose par exemple `l @ 1920 x 1056 covers … % of the dancers, …` (ou « x » à 1920 x 1056 : mêmes gestes), avec `Apply l @ 1920 x 1056 (STANDBY: a few seconds without tracking)`, refusé en <kbd>`RUN`</kbd> : <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>, ce bouton, attendre `Running l @ 1920 x 1056 (the swipe's pick) - Save the project to keep it`, <kbd>`RUN`</kbd>, <kbd>`Ctrl+S`</kbd>. <!-- application/src/core/swipe.py:512 « covers » ; application/src/core/swipe.py:512 « % of the dancers, » ; application/src/app.py:3508 «(STANDBY: a few seconds without tracking)» ; application/src/gui_builder.py:1160 «RUN» ; application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1149 «STANDBY» ; application/src/app.py:3767 «(the swipe's pick) - Save the project to keep it» ; application/src/gui_builder.py:396 «Ctrl+S» -->
- Un <kbd>`Apply …`</kbd> sans `(STANDBY …)` : le cliquer, même en <kbd>`RUN`</kbd> (le changement se fait entre deux images) ; puis <kbd>`Ctrl+S`</kbd>. <!-- application/src/app.py:3508 «(STANDBY» ; application/src/app.py:3500 «Apply » ; application/src/gui_builder.py:1160 «RUN» ; application/src/gui_builder.py:396 «Ctrl+S» -->
- `keep …`, ou pas le temps : noter, avec la ligne `references` ; WallDance suit, moins bien. <!-- application/src/core/swipe.py:493 «keep » ; application/src/core/ops_monitor.py:1684 «references» -->
- En jeu : rien. Entre deux pièces : mêmes gestes, si l'essai a moins de 30 min ([guide §5.6, Appliquer](GUIDE_OPERATEUR_FR.md#appliquer-un-reglage-apply)).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/wrong_model_apres.jpg" width="45%" alt="Après : le contrôle, modèle l."><figcaption style="font-size: 0.9em; color: #444;">Après : le contrôle, net input 1920x1056 (rectangle).</figcaption></figure>

**Une fois réglé**

- `OK` ; le contrôle : `runs yolo11l-pose @ 1920x1056`. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/core/ops_monitor.py:1684 «runs » -->

### La taille du danseur { #dancer_too_small }

Avec ce modèle, après <kbd>`A DANCER, 10 s`</kbd>, `dancer size` passe à l'orange : `dancer size: dancers ~104 px -> ~75 px in YOLO's input at 1280, below the ~100 px YOLO needs: …` ; l'étape peut aussi dire `belt glare BLINDS …`. Même consigne : <kbd>`Try other settings`</kbd>. Réglé : `dancer size: dancers ~101 px -> ~110 px in YOLO's input at 1920x1056` (vert). <!-- application/src/gui_builder.py:990 «A DANCER, 10 s» ; application/src/core/ops_monitor.py:394 «dancer size» ; application/src/core/ops_monitor.py:394 «px YOLO needs:» ; application/src/core/dancer_step.py:357 «belt glare BLINDS» ; application/src/gui_builder.py:941 «Try other settings» ; application/src/core/ops_monitor.py:376 «px in YOLO's input at » -->

<div style="break-before: page"></div>

## 15. L'amélioration d'image est éteinte { #enhancement_off }

*Rouge, sans perte de points sur la façade.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/enhancement_off_avant.jpg" width="100%" alt="Avant : bandeau d'état rouge."><figcaption style="font-size: 0.9em; color: #444;">Avant : bandeau d'état rouge, enhancement: OFF.</figcaption></figure>

**À l'écran**

- Bandeau d'état rouge : `FAIL - enhancement: OFF, but Calibrate chose gamma 1.21 / CLAHE 2.5 for this project (2026-10-08 21:36): turn it on - Ctrl+Shift+E, Advanced > Enhancement > Enable` <!-- application/src/core/ops_monitor.py:544 «OFF, but Calibrate chose » ; application/src/core/ops_monitor.py:528 «Ctrl+Shift+E, Advanced > Enhancement > Enable» -->

**Cause** — l'amélioration d'image éteinte après <kbd>`CALIBRATE`</kbd>. <!-- application/src/gui_builder.py:892 «CALIBRATE» -->

**Faire** — en jeu : rien. Au calage ou entre deux pièces :

1. <kbd>`Ctrl+Shift+E`</kbd> (le mode expert s'ouvre). <!-- application/src/core/ops_monitor.py:528 «Ctrl+Shift+E» -->
2. <kbd>`Advanced`</kbd> → <kbd>`Enhancement`</kbd> → cocher <kbd>`Enable`</kbd>. <!-- application/src/gui_builder.py:687 «Advanced» ; application/src/gui_builder.py:1775 «Enhancement» ; application/src/gui_builder.py:1782 «Enable» -->
3. <kbd>`Ctrl+Shift+E`</kbd> (le mode expert se ferme), puis <kbd>`Ctrl+S`</kbd>. <!-- application/src/core/ops_monitor.py:528 «Ctrl+Shift+E» ; application/src/gui_builder.py:396 «Ctrl+S» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/enhancement_off_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert.</figcaption></figure>

**Une fois réglé**

- Bandeau d'état `OK`. <!-- application/src/core/ops_monitor.py:55 «OK» -->

<div style="break-before: page"></div>

## 16. Calibrage danseur avec deux personnes sur le mur { #dancer_step_two_people }

*L'étape n'a rien réglé : l'ancienne taille reste.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/dancer_step_two_people_avant.jpg" width="100%" alt="Avant : le message de l'étape."><figcaption style="font-size: 0.9em; color: #444;">Avant : le message « two people on the wall ».</figcaption></figure>

**À l'écran**

- À la fin des 10 s de <kbd>`A DANCER, 10 s`</kbd> : `A dancer, 10 s: two people on the wall - nothing set. ONE dancer alone on the wall, then A DANCER, 10 s again.` <!-- application/src/gui_builder.py:990 «A DANCER, 10 s» ; application/src/runtime/calibration_flows.py:1067 «two people on the wall - nothing set. ONE dancer alone on the wall, then» -->

**Cause** — les deux danseuses sont restées sur le mur.

**Faire** — au calage ou entre deux pièces (10 s) : une seule danseuse sur le mur, tout le corps éclairé, immobile, au plus loin de la caméra ; <kbd>`2 Calibrate`</kbd> → <kbd>`A DANCER, 10 s`</kbd> ; sur sa carte, <kbd>`Keep and save`</kbd>. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:990 «A DANCER, 10 s» ; application/src/gui.py:993 «Keep and save» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/dancer_step_two_people_apres.jpg" width="60%" alt="Après : la carte de l'étape."><figcaption style="font-size: 0.9em; color: #444;">Après : la carte, Set: person height ….</figcaption></figure>

**Une fois réglé**

- La carte : `Set: person height 101 px (~110 px at the network, 1920x1056); enhancement ON, gamma 1.07 / CLAHE 2.5; belt glare: fine. …` <!-- application/src/runtime/calibration_flows.py:1072 «px at the network, » ; application/src/core/dancer_step.py:363 «belt glare: fine» -->

<div style="break-before: page"></div>

## 17. Calibrage danseur avec personne sur le mur { #dancer_step_nobody }

*Rien n'est réglé : l'ancienne taille reste.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/dancer_step_nobody_avant.jpg" width="100%" alt="Avant : le message de l'étape."><figcaption style="font-size: 0.9em; color: #444;">Avant : le message « nobody seen on the wall ».</figcaption></figure>

**À l'écran**

- À la fin des 10 s : `A dancer, 10 s: nobody seen on the wall - nothing set. One dancer standing on the wall, then A DANCER, 10 s again.` <!-- application/src/runtime/calibration_flows.py:1064 «nobody seen on the wall - nothing set. One dancer standing on the wall, then» -->

**Cause** — le bouton a été pressé avant que la danseuse soit en place.

**Faire** — au calage ou entre deux pièces (10 s) : une danseuse debout sur le mur, seule ; <kbd>`2 Calibrate`</kbd> → <kbd>`A DANCER, 10 s`</kbd> ; sur sa carte, <kbd>`Keep and save`</kbd>. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:990 «A DANCER, 10 s» ; application/src/gui.py:993 «Keep and save» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/dancer_step_nobody_apres.jpg" width="60%" alt="Après : la carte de l'étape."><figcaption style="font-size: 0.9em; color: #444;">Après : la carte, Set: person height ….</figcaption></figure>

**Une fois réglé**

- La carte du [n° 16](#dancer_step_two_people).

<div style="break-before: page"></div>

## 18. Calibrage danseur avant le calibrage à vide { #dancer_step_before_calibrate }

*Petit défaut : l'amélioration d'image reste celle d'avant.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/dancer_step_before_calibrate_avant.jpg" width="60%" alt="Avant : la carte de l'étape."><figcaption style="font-size: 0.9em; color: #444;">Avant : la carte, avec la parenthèse.</figcaption></figure>

**À l'écran**

- La carte règle la taille, mais dit entre parenthèses : `Set: person height 101 px (~109 px at the network, 1920x1056); enhancement ON, gamma 1.21 / CLAHE 2.5 (the one running: no clean empty-wall check to go higher); belt glare: fine. …` <!-- application/src/runtime/calibration_flows.py:1072 «px at the network, » ; application/src/runtime/calibration_flows.py:1078 «(the one running: no clean empty-wall check to go higher)» ; application/src/core/dancer_step.py:363 «belt glare: fine» -->

**Cause** — les étapes dans le désordre : <kbd>`A DANCER, 10 s`</kbd> avant <kbd>`CALIBRATE`</kbd>. <!-- application/src/gui_builder.py:990 «A DANCER, 10 s» ; application/src/gui_builder.py:892 «CALIBRATE» -->

**Faire** — au calage ou entre deux pièces (40 s environ) :

1. <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1149 «STANDBY» -->
2. Mur vide : <kbd>`2 Calibrate`</kbd> → <kbd>`CALIBRATE`</kbd>, puis <kbd>`Save to project`</kbd>. <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/gui_builder.py:892 «CALIBRATE» ; application/src/gui.py:3164 «Save to project» -->
3. Une danseuse seule : <kbd>`A DANCER, 10 s`</kbd>, puis <kbd>`Keep and save`</kbd> sur sa carte. <!-- application/src/gui_builder.py:990 «A DANCER, 10 s» ; application/src/gui.py:993 «Keep and save» -->
4. <kbd>`3 Live`</kbd> → <kbd>`RUN`</kbd>. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1160 «RUN» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/dancer_step_before_calibrate_apres.jpg" width="60%" alt="Après : la carte de l'étape."><figcaption style="font-size: 0.9em; color: #444;">Après : la carte, sans la parenthèse.</figcaption></figure>

**Une fois réglé**

- La carte du [n° 16](#dancer_step_two_people), sans la parenthèse.

<div style="break-before: page"></div>

## 19. Pas d'image de fond { #no_plate }

*Normal au premier calage d'un lieu. Seulement orange : la détection suit, sans points maintenus.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/no_plate_avant.jpg" width="100%" alt="Avant : bandeau d'état orange."><figcaption style="font-size: 0.9em; color: #444;">Avant : bandeau d'état orange, empty wall: none.</figcaption></figure>

**À l'écran**

- Bandeau d'état orange : `WARN - empty wall: none - when the wall is empty: CALIBRATE (2 Calibrate), then Save to project   (+1: points)` <!-- application/src/core/ops_monitor.py:1172 «when the wall is empty: CALIBRATE (» -->
- <kbd>`2 Calibrate`</kbd> : `empty wall: none - Calibrate on the empty wall` <!-- application/src/gui_builder.py:644 «2 Calibrate» ; application/src/app.py:2094 «empty wall: none - Calibrate on the empty wall» -->

**Cause** — un projet neuf (chaque nouveau lieu), ou le fichier de l'image perdu : <kbd>`CALIBRATE`</kbd> jamais fait sur le mur vide. <!-- application/src/gui_builder.py:892 «CALIBRATE» -->

**Faire** — en jeu : rien. Au calage ou entre deux pièces : [recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/no_plate_apres.jpg" width="100%" alt="Après : bandeau d'état vert."><figcaption style="font-size: 0.9em; color: #444;">Après : bandeau d'état vert, empty wall: ready.</figcaption></figure>

**Une fois réglé**

- `OK` ; `empty wall: ready (…, 1260x1824)`. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/app.py:2095 «empty wall: ready» -->

<div style="break-before: page"></div>

## 20. Moins de 15 images par seconde { #fps_under_floor }

*Silencieux au bandeau d'état ; le point suit moins bien.*

**À l'écran**

- Bandeau d'état vert (`OK`) ; en bas, `FPS:` `12.0`. <!-- application/src/core/ops_monitor.py:55 «OK» ; application/src/gui_builder.py:581 «FPS:» -->
- Le contrôle, orange : `camera: ids @ 12.0 FPS - below the 15 FPS show floor` <!-- application/src/core/ops_monitor.py:144 «FPS show floor» -->

**Cause** — une exposition trop longue, le câble USB, un portable qui ralentit.

**Faire** — en jeu : rien. Au calage ou entre deux pièces :

1. Le portable sur secteur ; fermer tout sauf WallDance et TouchDesigner.
2. Le câble USB3 de la caméra enfoncé aux deux bouts.
3. [Recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces) (<kbd>`CALIBRATE`</kbd> choisit à nouveau l'exposition) ; au contrôle, lire la ligne `camera`. <!-- application/src/gui_builder.py:892 «CALIBRATE» ; application/src/core/ops_monitor.py:143 «camera» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/fps_under_floor_apres.jpg" width="45%" alt="Après : ligne camera verte."><figcaption style="font-size: 0.9em; color: #444;">Après : le contrôle, camera vert à 17.2 FPS (image de banc : un enregistrement lu).</figcaption></figure>

**Une fois réglé**

- Le contrôle : `camera: ids @ 20.0 FPS` (vert ; sur le portable, vers 17). <!-- application/src/core/ops_monitor.py:136 « FPS» -->

<div style="break-before: page"></div>

## 21. L'image de fond est d'un autre jour, même lumière { #plate_other_day_same_light }

*Normal au retour dans un lieu, un autre soir ; le bandeau d'état reste vert.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/plate_other_day_same_light_avant.jpg" width="45%" alt="Avant : references orange."><figcaption style="font-size: 0.9em; color: #444;">Avant : le contrôle, references orange.</figcaption></figure>

**À l'écran**

- Bandeau d'état vert (`OK`). <!-- application/src/core/ops_monitor.py:55 «OK» -->
- Le contrôle, orange : `references: empty wall taken 2026-10-08 21:36 (… days ago); Calibrate 2026-10-08 21:36 (its model not recorded); runs yolo11l-pose @ 1920x1056: the empty-wall picture is from another day (2026-10-08) - STANDBY, then CALIBRATE on the empty wall (2 Calibrate), then Save to project` <!-- application/src/core/ops_monitor.py:1668 «empty wall taken » ; application/src/core/ops_monitor.py:1679 «(its model not recorded)» ; application/src/core/ops_monitor.py:1684 «runs » ; application/src/core/ops_monitor.py:1671 «the empty-wall picture is from another day (» -->

**Cause** — le projet du lieu garde l'image de fond du dernier soir. Même lumière : rien de perdu. Plus sombre : n° 1.

**Faire** — en jeu : rien. Au calage, mur vide (30 s) : [recalibrer](GUIDE_OPERATEUR_FR.md#72-recalibrer-entre-deux-pieces).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/plate_other_day_same_light_apres.jpg" width="45%" alt="Après : references verte."><figcaption style="font-size: 0.9em; color: #444;">Après : le contrôle, references vert.</figcaption></figure>

**Une fois réglé**

- Le contrôle, vert : `references: empty wall taken … (… min ago); Calibrate …; runs yolo11l-pose @ 1920x1056`. <!-- application/src/core/ops_monitor.py:1668 «empty wall taken » ; application/src/core/ops_monitor.py:1684 «runs » -->

<div style="break-before: page"></div>

## 22. Max dancers trop haut : 3 pour 2 danseuses { #max_dancers_high }

*Le bandeau d'état reste vert, mais TouchDesigner reçoit un point de trop.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/max_dancers_high_avant.jpg" width="100%" alt="Avant : D3 lost."><figcaption style="font-size: 0.9em; color: #444;">Avant : D1 live | D2 live | D3 lost.</figcaption></figure>

**À l'écran**

- Bandeau d'état vert ; la ligne `ids:` a un numéro de trop : `ids: D1 live | D2 live | D3 lost   belt: ready` <!-- application/src/core/points_report.py:75 «ids: » ; application/src/core/points_report.py:19 «lost» ; application/src/core/points_report.py:75 «ids:» -->
- Dans TouchDesigner : trois points pour deux danseuses. Le numéro de trop (ici 3) part aussi, posé sur une danseuse déjà vue. <!-- application/src/core/pipeline.py:1915 «follow» ; docs/OSC_CONTRACT.md §D.1 -->

**Cause** — <kbd>`Max dancers`</kbd> dépasse le nombre de danseuses. <!-- application/src/gui_builder.py:1253 «Max dancers» -->

**Faire** — à tout moment, même en jeu : <kbd>`3 Live`</kbd> → <kbd>`Max dancers`</kbd> = le nombre de danseuses (ici 2) ; <kbd>`Ctrl+S`</kbd>. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1253 «Max dancers» ; application/src/gui_builder.py:396 «Ctrl+S» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/max_dancers_high_apres.jpg" width="100%" alt="Après : D1, D2."><figcaption style="font-size: 0.9em; color: #444;">Après : D1 live | D2 live.</figcaption></figure>

**Une fois réglé**

- `ids: D1 live | D2 live   belt: ready`. <!-- application/src/core/points_report.py:75 «ids: » -->

<div style="break-before: page"></div>

## Ctrl+S oublié après le calibrage { #ctrl_s_forgotten }

*Une relance reprend l'ancien réglage.*

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/ctrl_s_forgotten_avant.jpg" width="45%" alt="Avant : Save to project."><figcaption style="font-size: 0.9em; color: #444;">Avant : la carte et son bouton Save to project.</figcaption></figure>

**À l'écran**

- Après <kbd>`CALIBRATE`</kbd>, la carte `Scene Calibration` se sauvegarde seule et dit `Saved to project.`. Un bouton <kbd>`Save to project`</kbd> à la place : rien n'est sauvegardé (aucun projet ouvert, écriture ratée). Sans ce clic (ou <kbd>`Ctrl+S`</kbd>), le réglage ne vaut que jusqu'à la fermeture de WallDance. <!-- application/src/gui_builder.py:942 «CALIBRATE» ; application/src/gui.py:3216 «Scene Calibration» ; application/src/gui.py:2530 «Saved to project.» ; application/src/gui.py:3236 «Save to project» ; application/src/gui_builder.py:397 «Ctrl+S» -->
- Après une relance : au contrôle, `references` donne l'heure de l'ancienne image de fond. <!-- application/src/core/ops_monitor.py:1692 «references» -->

**Cause** — le nouveau réglage n'a pas été sauvegardé dans le projet.

**Faire** — chaque fois :

1. Sur la carte : `Saved to project.` → <kbd>`Close`</kbd>. Sinon <kbd>`Save to project`</kbd>, puis <kbd>`Close`</kbd>. <!-- application/src/gui.py:2530 «Saved to project.» ; application/src/gui.py:2532 «Close» ; application/src/gui.py:3236 «Save to project» -->
2. Après tout autre changement, en haut : `saved …`. `NOT saved` en rouge : <kbd>`Ctrl+S`</kbd>. <!-- application/src/runtime/autosave.py:76 «saved » ; application/src/runtime/autosave.py:301 «NOT saved» ; application/src/gui_builder.py:397 «Ctrl+S» -->
3. Oublié, WallDance relancé : refaire <kbd>`CALIBRATE`</kbd> sur le mur vide (n° 21), jusqu'à `Saved to project.`. <!-- application/src/gui_builder.py:942 «CALIBRATE» ; application/src/gui.py:2530 «Saved to project.» -->
4. `Save FAILED: …` : refaire <kbd>`Ctrl+S`</kbd> ; sinon noter (le réglage reste actif jusqu'à la fermeture). <!-- application/src/runtime/config_manager.py:429 «Save FAILED: » ; application/src/gui_builder.py:396 «Ctrl+S» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/ctrl_s_forgotten_apres.jpg" width="45%" alt="Après : Saved to project."><figcaption style="font-size: 0.9em; color: #444;">Après : la carte, Saved to project.</figcaption></figure>

**Une fois réglé**

- `Saved to project.` en vert sur la carte. <!-- application/src/gui.py:2460 «Saved to project.» -->

<div style="break-before: page"></div>

## L'essai automatique (Auto:) { #swipe_suggestion }

*Un conseil, avec un bouton pour l'appliquer ; WallDance ne change jamais rien de lui-même.*

**À l'écran**

- Par défaut, sous <kbd>`Try other settings`</kbd> (<kbd>`2 Calibrate`</kbd>), la liste <kbd>`Auto:`</kbd> est sur <kbd>`Auto: suggest`</kbd>. À l'ouverture du projet : `Automatic swipe: suggest (the default)` ou `Automatic swipe: suggest (from the project)`. <!-- application/src/core/swipe_auto.py:66 «Auto: suggest» ; application/src/gui_builder.py:941 «Try other settings» ; application/src/gui_builder.py:644 «2 Calibrate» ; application/src/app.py:1723 «Automatic swipe: » ; application/src/core/swipe_auto.py:66 «Auto:» --> <!-- STRINGS.txt (blocks 1, 5) -->
- Au contrôle, une ligne verte `auto swipe` : `the automatic swipe keeps a second model loaded: about … MB` ; au démarrage et après <kbd>`CALIBRATE`</kbd>, `the automatic swipe's second model (…) is still to load (…)`. <!-- application/src/core/ops_monitor.py:480 «auto swipe» ; application/src/core/ops_monitor.py:480 «the automatic swipe keeps a second model loaded» ; application/src/gui_builder.py:892 «CALIBRATE» ; application/src/core/ops_monitor.py:475 «the automatic swipe's second model (» ; application/src/core/ops_monitor.py:475 «) is still to load (» -->
- Une fois, un message : `A better model may be available - see 'Try other settings' (note the time and the line)` <!-- STRINGS.txt (block 17) -->
- Sous <kbd>`Try other settings`</kbd>, une ligne comme `x @ 1920 x 1056 covers 97 % of the dancers, l @ 1920 x 1056 88 % (a frame would take about 52 ms against 35; the floor is 15 fps (67 ms)), seen twice: note the time and this line` <!-- application/src/gui_builder.py:941 «Try other settings» --> <!-- STRINGS.txt (block 15) -->
- Dessous, <kbd>`Apply x @ 1920 x 1056`</kbd> (ou `Apply … (STANDBY: a few seconds without tracking)`) et <kbd>`Dismiss`</kbd>. <!-- application/src/app.py:3500 «Apply » ; application/src/app.py:3508 «(STANDBY: a few seconds without tracking)» ; application/src/gui_builder.py:977 «Dismiss» -->
- Plus tard, la même ligne avec `seen 3 times: note the time and this line`, ou `- not confirmed at the last look (…)` (sans bouton <kbd>`Apply`</kbd>), ou `suggestion withdrawn: …`. <!-- application/src/core/swipe_auto.py:283 «not confirmed at the last look (» ; application/src/gui_builder.py:968 «Apply» ; application/src/runtime/swipe_background.py:1625 «suggestion withdrawn: » --> <!-- STRINGS.txt (blocks 16, 21) -->
- Pas de bouton <kbd>`Apply`</kbd> non plus après un essai qui n'a pas pu se faire (`the live frames run late (…)`, `the automatic swipe waits for an empty wall to load …`), ni après un geste sur <kbd>`Drops <-> Ghosts`</kbd> (`suggestion withdrawn: …`, `the confidence changed since the suggestion`). <!-- application/src/gui_builder.py:968 «Apply» ; application/src/runtime/swipe_background.py:126 «the live frames run late (» ; application/src/runtime/swipe_background.py:101 «the automatic swipe waits for an empty wall to load » ; application/src/gui_builder.py:1173 «Drops <-> Ghosts» ; application/src/runtime/swipe_background.py:1625 «suggestion withdrawn: » ; application/src/runtime/swipe_background.py:135 «the confidence changed since the suggestion» -->

**Cause** — en <kbd>`RUN`</kbd>, danseuses sur le mur, WallDance essaie en fond l'autre modèle ; il a vu plus de danseuses, deux fois de suite. La ligne : le modèle proposé et sa part des danseuses, celle du modèle en cours, le temps d'une image (plancher : 15 images par seconde). <!-- application/src/gui_builder.py:1160 «RUN» -->

**Faire**

- **Toujours** : noter la ligne. La pièce continue avec le modèle en cours ; <kbd>`Dismiss`</kbd> inutile. <!-- application/src/gui_builder.py:977 «Dismiss» -->
- **Appliquer, au choix** ([guide §5.6](GUIDE_OPERATEUR_FR.md#56-essayer-dautres-reglages-try-other-settings)) : la ligne dit `seen twice` (ou plus) ; entre deux pièces ou à l'échauffement, jamais en jeu. Pas sûr : ne pas appliquer. <!-- STRINGS.txt (block 15) -->
  - <kbd>`Apply x @ 1920 x 1056`</kbd>, rien après le nom : en <kbd>`RUN`</kbd> aussi, changement entre deux images, puis en vert `Running … (the swipe's pick) - Save the project to keep it`. <!-- application/src/app.py:3500 «Apply » ; application/src/gui_builder.py:1160 «RUN» ; application/src/app.py:3720 «(the swipe's pick) - Save the project to keep it» -->
  - Modèle plus lent (`a frame would take about …`) : revérifié au clic ; trop lent, `Apply refused: …`, rien ne change. Sinon WallDance surveille 10 s de <kbd>`RUN`</kbd> (`running …, the swipe's pick - its frames are checked for …`) : pas de <kbd>`Ctrl+S`</kbd> pendant ce temps. S'il le faut, il revient seul au modèle d'avant (`back to …`) : noter ; si la ligne finit par `Save the project again (it was saved with …)`, <kbd>`Ctrl+S`</kbd>. <!-- application/src/gui_builder.py:396 «Ctrl+S» ; application/src/app.py:4085 «Save the project again (it was saved with » ; application/src/core/swipe_auto.py:254 «a frame would take about » ; application/src/runtime/swipe_background.py:142 «Apply refused: » ; application/src/gui_builder.py:1160 «RUN» ; application/src/app.py:4031 «, the swipe's pick - its frames are checked for » ; application/src/app.py:4085 «back to » -->
  - `Apply … (STANDBY: a few seconds without tracking)` (autre taille d'entrée) : quelques secondes sans suivi ni envoi ; en <kbd>`STANDBY`</kbd> seulement (refusé en <kbd>`RUN`</kbd>). <!-- application/src/app.py:3508 «(STANDBY: a few seconds without tracking)» ; application/src/gui_builder.py:1160 «RUN» ; application/src/gui_builder.py:1149 «STANDBY» -->
  - Puis **une minute** (modèle plus lent : après les 10 s) : vert et TouchDesigner fluide → <kbd>`Ctrl+S`</kbd>. Orange, rouge (`FPS:` en rouge), saccades → pas de <kbd>`Ctrl+S`</kbd> ; entre deux pièces, [relancer WallDance](GUIDE_OPERATEUR_FR.md#74-relancer-walldance) ; suivi perdu : [le secours](GUIDE_OPERATEUR_FR.md#8-secours-et-assistance). <!-- application/src/gui_builder.py:396 «Ctrl+S» ; application/src/gui_builder.py:453 «FPS:» -->
  - Un <kbd>`Apply`</kbd> qui échoue ne coupe rien (ligne rouge `… still runs …`) : <kbd>`Dismiss`</kbd>, noter. <!-- application/src/gui_builder.py:968 «Apply» ; application/src/app.py:3751 «still runs» ; application/src/gui_builder.py:977 «Dismiss» -->
  - Alerte rouge `… relaunch the app between two pieces, without Save` : entre deux pièces, relancer WallDance sans <kbd>`Ctrl+S`</kbd>. <!-- application/src/runtime/swipe_background.py:150 «relaunch the app between two pieces, without Save» ; application/src/gui_builder.py:396 «Ctrl+S» -->
  - Deuxième clic, ou <kbd>`Dismiss`</kbd>, pendant un changement : rien ne l'arrête ; attendre sa ligne. `… that suggestion changed …` : rien n'a changé ; relire la ligne. <!-- application/src/gui_builder.py:977 «Dismiss» ; application/src/app.py:3581 «that suggestion changed» -->
- **<kbd>`Auto: off`</kbd>**, à tout moment, même en <kbd>`RUN`</kbd> (alerte rouge de l'essai automatique, image ou visuels qui saccadent, ou par choix) : la liste <kbd>`Auto:`</kbd> → <kbd>`Auto: off`</kbd>, puis <kbd>`Ctrl+S`</kbd>. Ne rien fermer d'autre (jamais TouchDesigner), ne rien reconstruire. <!-- application/src/core/swipe_auto.py:66 «Auto: off» ; application/src/gui_builder.py:1160 «RUN» ; application/src/core/swipe_auto.py:66 «Auto:» ; application/src/gui_builder.py:396 «Ctrl+S» -->
- **Deuxième modèle chargé avant de jouer** : <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>, 10 s, puis <kbd>`Check readiness`</kbd>. Sinon il se charge au premier mur vide en jeu. <!-- application/src/gui_builder.py:645 «3 Live» ; application/src/gui_builder.py:1149 «STANDBY» ; application/src/gui_builder.py:929 «Check readiness» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/situations/swipe_suggestion_apres.jpg" width="40%" alt="Après : Auto: off."><figcaption style="font-size: 0.9em; color: #444;">Après : Auto: off.</figcaption></figure>

**Une fois réglé** (<kbd>`Auto: off`</kbd>) <!-- application/src/core/swipe_auto.py:66 «Auto: off» -->

- Plus d'essai en fond, le deuxième modèle est libéré, la ligne `auto swipe` quitte le contrôle ; le suivi continue avec le modèle en cours. <!-- application/src/core/ops_monitor.py:480 «auto swipe» -->

<div style="break-before: page"></div>

## Deux messages rares, pas reproduits au banc { #osc_send_failing }

*Pas d'image ; consigne de la fiche.*

- `OSC send to … failing`, ou bandeau d'état rouge `OSC sends to … fail (… dropped) - start TouchDesigner and its patch` : les points ne partent plus → **tout de suite : (re)lancer TouchDesigner et son patch ; noter.** <!-- application/src/core/osc_output.py:66 «OSC send to » ; application/src/core/ops_monitor.py:1410 «OSC sends to » ; application/src/core/ops_monitor.py:1411 «TouchDesigner and its patch» -->

### Un point qui reste là où il n'y a personne { #point_on_nobody }

- `Nobody seen by the detector for …`, ou au bandeau d'état `detector: nobody seen for …`, alors qu'un point part encore (`1 point sent: D1 held on the foreground`) → **danseuses sur le mur : projecteur IR allumé ? image normale ? Personne : regarder ce qui bouge à cet endroit (un rideau, une corde) ; noter.** Un point `held on the foreground` de moins d'une seconde est normal ([Un soir normal](#normal_evening)). <!-- application/src/core/ops_monitor.py:887 «Nobody seen by the detector » ; application/src/core/ops_monitor.py:1495 «nobody seen » ; application/src/core/points_report.py:59 « sent: » ; application/src/core/points_report.py:15 «held on the foreground» -->
