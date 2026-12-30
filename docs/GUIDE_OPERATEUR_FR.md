# WallDance — guide de régie

<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ .md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;box-shadow:none}</style>



<!--
GUIDE (hub walldance#t-062, Thomas's request of 26/11 14:50): the full operator manual behind the two-page sheet
docs/FICHE_TECHNICIEN_FR.md, in French, for Nico. Written from the rehearsal build as it stands on 26/11 (cordee-r2
@ 0912d44) and its docs; brought up to release 1 (cordee-r2 @ c823b93) on 27/11, then to cordee-r2 @ 4938d97 with
X4's dancer step (X4f, 27/11), then to cordee-r2 @ 64d4dc7 (docs5a, 27/11: the band keeps the cause's
name, the dancer step refuses a wrong empty-wall picture, Calibrate honours the Exclusion Mask, held points are named), then to cordee-r2 @ d537acc
(docs5c, 27/11: the automatic swipe P6, written for « suggest » released: §5.6's list « Auto: », §8.2), with the app's own
window pictures in docs/img/ (S2, tmp_analysis/r2-1126/gates/shots); updated as the last steps land (see « État du guide » at the end).
N3 (hub walldance#t-067, 28/11): rewritten for a technician alone -- no instruction ends in asking anyone (Thomas, the support): each ends in something Nico does alone (note the time and the line and carry on, the fix, or the fallback icon); the two icons named « WallDance (répétition) » (the build) and « WallDance » (the 08/10 fallback, its labels checked in its own tree 63f4989); §5.6 and §8.2 written for the build 13138ba + the automatic swipe's three patches (gates/sadv/final: suggest by default, advice only, the 15 fps floor), its new sentences checked against that tree and gates/sadv/final/STRINGS.txt; links to the booklet docs/SITUATIONS_FR.md (#<id> of gates/sit1/situations.json); gate: gates/n3/run_gate.sh.
docfix (28/11, the swipe's fix fe28d83 on r2-int): citations re-pointed onto it; §5.6 and §8.2 say what the app does with « suggest »: the operator's own verdict's « Apply … » switches between two frames, the show runs on, in RUN too (Thomas's decision of 28/11 on the review's F1); « Apply … (STANDBY: …) » reloads, STANDBY only; the advice: at the warm-up, never during a piece; §5.4, §5.6 and §8.2 carry the new readiness row « … is still to load … » and the warm-up's 10 s in STANDBY (msg/p7fix/STRINGS_P7FIX.txt).
sapply (29/11, hub walldance#t-068; Thomas: « i want advice + apply button ! »): core/config.py SWIPE_AUTO_APPLY_RELEASED
= True -- a background suggestion keeps its advice line (« …, seen twice: note the time and this line ») and gets its
Apply button back. §5.6 (the four rules' rule 2, « Appliquer une proposition, seul » : when, what happens, the minute of
checks, Ctrl+S, the way back, a failed Apply), §8.2 (the suggestion's row; the « advice only in this build » refusal is
no longer shown: its row is gone), §11, « État du guide ». The fitted input's four toasts (#t-070, « Use it ») joined
§8.2 and the band's « large » row follows its new wording (the gate counts every message). Citations re-pointed onto
the sapply tree (dcaea53 + this unit). The sentences: tmp_analysis/r2-1126/msg/sapply/STRINGS_APPLY.txt.
synth G1 (29/11 evening; Thomas: « more synthetic, a clear logic, factual, no redundancy, the right vocabulary »): title, intro, §1-§5 and §7 rewritten after docs/REDACTION_FR.md (its imposed terms; Procedure = Quand · Faire · C'est bon quand); a message's meaning and action are left to §8, except the ones §8 does not carry (kept here, compact); facts, thresholds, code spans and their citations unchanged; dates and history out of the visible text.
int (29/11 night): the rewrite (made from 99d6a20) brought onto cordee-r2 @ 270b696: 47d1f66 guards the suggestion's
Apply (re-checked at the press, watched 10 s of RUN, an automatic way back); its sentences (msg/sguard/STRINGS_GUARD.txt)
carried in the rewritten shape -- §5.6 the steps only (no button after a look that could not run, the Drops <-> Ghosts
dial, the slower model's re-check and watch, the minute after the 10 s, a way back that fails, a second press or
Dismiss, « that suggestion changed »), §8.2 the meanings (the « not confirmed » and « withdrawn » rows extended, seven
rows added). Citations re-pointed onto 270b696 (gates/docs5c/repoint_doc.py --since 99d6a20 --ref 270b696).
p2 (30/11, hub walldance#t-073; Thomas: « Refais une passe pour éviter trop de verbiage et de redondance et les détails trop poussés, cette doc doit permettre de simplement et rapidement se familiariser avec l'interface », and « c'est plutôt Nico qui va créer un nouveau projet à chaque représentation sur un lieu différent »): rewritten as a quick tour after synth/p2/OUTLINE2.md -- the messages (the old §8) live on their own page docs/MESSAGES_FR.md, which « Section 8 » in the conventions below now means; message variants, card and readiness rows, refusal lists, internals and history left to that page or cut; the venue project is Nico's (New, §3; gui.py _picker_inline_new, core/config_schema.py NEW_PROJECT_CARRIED_KEYS), the project blanks gone; §8 = the fallback in order + the remote assistance (old §8.8 and §9), §9 = the lexicon; each code span keeps its citation.
t-074 (30/11, hub walldance#t-074): the four contradictions the rewrite left, settled by the code on cordee-r2 @ e7b7683.
A failed Apply: the readiness `swipe` row is orange once the previous setting runs again on TensorRT (Dismiss), red
only after a reload Apply while nothing sure runs (core/ops_monitor.py check_swipe, runtime/swipe_controller.py
set_fault); a seamless switch never stops the old model (§5.6; Messages §2 holds the rows). The image de fond: only
Calibrate takes it; its slowly updated copy is saved every minute and resumed at a relaunch (core/foreground.py
LIVE_PLATE_SAVE_S) -- said once in §5.2, §7.4 points at it. Expert mode: the enhancement's five gestures only, the
`faded out` row included (Force on by default since 0d7382c; the app's own line says to tick it) -- §4.8, Messages §5.
A verdict may be applied for 30 min after its swipe, between two pieces too (core/config.py SWIPE_VERDICT_MAX_AGE_S) --
said once in §5.6, the booklet's n° 14 points at it.
Joined with cordee-r2 @ df1d41b on 30/12: the citations on these lines point at the joined tree. §4.4 gains the state
`follow` (docs/OSC_CONTRACT.md §D.1 « Always N points », §D.2; the « ids: » line still says lost for that number).
Conventions, checked by tmp_analysis/r2-1126/gates/guide/run_gate.sh <code-root>:
- A code span = a string exactly as the app shows it. « … » inside a span stands for a value the app fills in.
  Every code span is backed, on the same source line, by a citation comment "src: <path>:<line> «snippet»": the
  snippet is a literal piece of the span, found at that line (paths relative to application/src unless they start
  with launcher/), and every piece of the span between « … » is a string literal of a cited file.
- Section 8 quotes every alert, toast, banner and readiness row the code can show (the gate lists them from the
  code and reports the coverage), and the automatic swipe's own sentences. The guide describes the automatic
  swipe with « suggest » released (core/config.py SWIPE_AUTO_RELEASED = ("off", "suggest")); while a tree
  releases only « off », the messages it cannot show are not counted (the gate names them), and « switch »-only
  ones are never counted while « switch » is not released (gates/docs5c).
- A sentence the app composes from several literals may be backed, beside its source line, by the test that pins
  it whole (application/tests/...): its pieces are then read in that test's literal.
- Markers (N3, 28/11): [à compléter par Thomas …] only -- a blank Thomas fills before printing, never an instruction to ask him;
  [capture d'écran : …] only where no picture of the app can show it (the reason in the report of S2). No phone number, no address, no account name.
11/12 (hub walldance#t-081): brought to the build of 11/12 (r2-1211c = r2-1209c + e768435). Autosave (#t-080):
the golden rule, §3's stop, §4.1, §5.1, §5.2, §5.5, §7.2, §7.4 say the project saves itself (« saved … »,
« NOT saved » -> Ctrl+S), a successful CALIBRATE saves itself (« Saved to project. », Close), « Use it » and the
height guard's height wait, Ctrl+S writes all, the way back is Config version. Defaults (e768435): §5.5 Markers
ticked, §4.4 the point state over OSC, §8.2 « Allow remote control during RUN » ticked at start (Thomas's blank
there answered by his 11/12 default). Stability 1.25 (Thomas, 11/12, the 8/12 takes), the only change to « le reste
du panneau ». Not changed: §5.3's « Keep and save » (the check-list says « Cancel - put back » until further word;
reported, not settled), §5.6's Ctrl+S after a swipe Apply (reported: autosave saves a same-speed pick by itself).
15/12 (hub walldance#t-092): brought to the build of 15/12 (t087-ropes: the rope co-detector, « Ropes » in 3 Live,
ticked by default). The top line names that build. §5.5 step 3 adds « Ropes » ticked; one paragraph under Stability
says what the box does in the régisseur's words (learns the ropes by itself, never replaces the detector, the doubled
point goes to a rope end, swapped ids follow the ropes), the good state of its « ropes: » line, and unticked = the
detector's points alone. Every « ropes: » text and its action is in docs/MESSAGES_FR.md §5 (and §2's FPS row), not
here. New citations point at t087-ropes; the older ones still point at the 11/12 tree (the gate counts them as moved).
-->

**Pour qui.** Le régisseur (Nico), seul en régie, avec la version de répétition du 15/12. Chaque consigne finit par un geste fait seul : l'action, une note au cahier de régie (§6.5) ou le secours (§8.1).

**Lire.** <kbd>`CALIBRATE`</kbd> : le texte de l'écran (lexique au §9). « … » : une valeur écrite par WallDance. **[à compléter par Thomas : …]** : rempli avant l'impression ; vide, appliquer le reste de la phrase. <!-- src: gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» -->

**Ailleurs.** La fiche, imprimée à côté du portable, est l'extrait de ce guide. Chaque message et son action : la page [Messages](MESSAGES_FR.md). Chaque cas, en images : le [livret *Situations*](SITUATIONS_FR.md).

**Sommaire**

1. L'essentiel — p. 1
2. Matériel et branchements — p. 2
3. Lancer, créer le projet du lieu, arrêter — p. 3
4. L'écran — p. 5
5. Le calage, pas à pas — p. 7
6. En jeu — p. 15
7. Entre deux pièces — p. 16
8. Secours et assistance — p. 17
9. Lexique — p. 18

## 1. L'essentiel

### Ce que fait WallDance

Un projecteur IR éclaire le mur ; une caméra le filme en infrarouge. WallDance repère chaque danseur, lui donne un numéro (D1, D2…) et envoie sa position, le point, aux visuels (TouchDesigner) par le réseau (OSC).

### Le rôle du régisseur

Caler (§5), mettre en jeu, surveiller le bandeau d'état (§6), faire l'action de chaque message ; sinon noter et continuer. En images : [la soirée normale](SITUATIONS_FR.md#normal_evening).

### Le calage en un tableau

| | Étape | Où | Faire | C'est bon quand |
|---|---|---|---|---|
| ① | Le cadrage | <kbd>`1 Rig`</kbd> | tracer la zone de détection ; le nombre de danseurs | la zone entoure le mur dansé <!-- src: gui_builder.py:651 «1 Rig» --> |
| ② | Le calibrage à vide | <kbd>`2 Calibrate`</kbd> | mur vide, <kbd>`CALIBRATE`</kbd> | la carte `Scene Calibration` dit `Saved to project.` <!-- src: gui_builder.py:652 «2 Calibrate» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» ; gui.py:3164 «Scene Calibration» ; gui.py:2478 «Saved to project.» --> |
| ③ | Le calibrage danseur | <kbd>`2 Calibrate`</kbd> | pas pour l'instant : la hauteur reste 150. <kbd>`A DANCER, 10 s`</kbd> lancé par erreur : <kbd>`Cancel - put back`</kbd> (la carte garde 150 de toute façon) | au contrôle, `dancer size` non vérifié : normal <!-- src: gui_builder.py:652 «2 Calibrate» ; gui_builder.py:998 «A DANCER, 10 s» @«DANCER_STEP_LABEL = "A DANCER, 10 s"» ; gui.py:1004 «Cancel - put back» ; core/ops_monitor.py:402 «dancer size» @«"dancer size", "ok"» ; core/ops_monitor.py:55 «OK» @«"OK"» --> |
| ④ | Le contrôle | <kbd>`2 Calibrate`</kbd> | lire <kbd>`Check readiness`</kbd> | `READY` <!-- src: gui_builder.py:652 «2 Calibrate» ; gui_builder.py:937 «Check readiness» ; core/ops_monitor.py:59 «READY» @«"READY"» --> |
| ⑤ | La mise en jeu | <kbd>`3 Live`</kbd> | <kbd>`RUN`</kbd>, puis ne plus toucher | bandeau d'état vert (`OK`) <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1170 «RUN» @«label="RUN"» ; core/ops_monitor.py:55 «OK» @«"OK"» --> |

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/run_vert.jpg" width="100%" alt="La fenêtre WallDance en RUN, la ligne de santé verte"><figcaption style="font-size: 0.9em; color: #444;">En RUN, le bandeau d'état vert. Image de banc : [CV] au lieu de [IDS].</figcaption></figure>

### Les règles d'or

1. **Un seul WallDance ouvert** : un seul logiciel tient la caméra.
2. **En jeu, un seul réglage : <kbd>`Max dancers`</kbd>**, et ce qu'un message demande (§6.3). <!-- src: gui_builder.py:1256 «Max dancers» -->
3. **Chaque changement se sauvegarde seul**, quelques secondes après (`saved …` en haut) ; `NOT saved` rouge : <kbd>`Ctrl+S`</kbd>. <!-- src: runtime/autosave.py:75 «saved » ; runtime/autosave.py:300 «NOT saved» ; gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» -->
4. **Jamais un emplacement (1 à 9) cliqué en <kbd>`RUN`</kbd>** : les visuels suivraient l'enregistrement (§6.4). <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» -->

## 2. Matériel et branchements

- **Le portable** (Windows, carte NVIDIA) : WallDance et TouchDesigner **[à compléter par Thomas : le même portable le 7/12 et le 12/12]**. Sur secteur, arrière surélevé, aérations dégagées, capot ouvert, bouton d'alimentation intouché. Aucun autre logiciel de caméra.
- **La caméra** IDS : câble USB3 enfoncé à fond des deux côtés, alimentation branchée **[à compléter par Thomas : la caméra a-t-elle une alimentation à part]**. Objectif 6 mm, filtre infrarouge, montage vertical **[à compléter par Thomas : même caméra, même objectif, même montage]**. La brancher avant WallDance, sinon `[CV]` au lieu de `[IDS]`. <!-- src: gui.py:2063 «[CV]» @«"[CV]"» ; gui.py:2060 «[IDS]» @«"[IDS]"» -->
- **Le projecteur IR** : à moins de 10 cm de l'objectif, vers le mur, allumé avant <kbd>`CALIBRATE`</kbd>. Aucune lampe dans l'image. <!-- src: gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» -->
- **Les ceintures IR** : portées, <kbd>`IR belt`</kbd> coché (<kbd>`3 Live`</kbd>) **[à compléter par Thomas : ceintures portées le 7/12 et le 12/12]**. <!-- src: gui_builder.py:1303 «IR belt» @«label="IR belt"» ; gui_builder.py:653 «3 Live» -->
- **Le réseau** : 7–8/12, le portable en 4G pour l'assistance à distance **[à compléter par Thomas : la 4G du portable ou un routeur 4G]**.

**Avant WallDance, dans l'ordre :** secteur, caméra, projecteur IR, TouchDesigner avec le projet des visuels, la 4G (7–8/12), puis WallDance (§3).

*[capture d'écran : photo du montage, la caméra et le projecteur IR en place]*

## 3. Lancer, créer le projet du lieu, arrêter

| Icône du bureau | Version | Quand |
|---|---|---|
| **« WallDance (répétition) »** | la version de répétition, décrite ici | 7–8/12 et 12/12 |
| **« WallDance »** | le secours : la version du 8 octobre, par `WallDance Launcher` | la version de répétition ne repart pas (§8.1) <!-- src: launcher/gui.py:75 «WallDance Launcher» --> |

### Lancer la version de répétition

1. Double-cliquer **« WallDance (répétition) »**.
2. `WallDance - Select Project` : cliquer le projet du lieu, puis <kbd>`Launch`</kbd>. Pas de projet ici : le créer (ci-dessous). <!-- src: gui.py:2580 «WallDance - Select Project» ; gui.py:2592 «Launch» @«label="Launch"» -->
3. `Model Loading` : attendre qu'elle se ferme. <!-- src: gui.py:2929 «Model Loading» -->

**C'est bon quand :** le badge du haut dit <kbd>`RUN`</kbd> ; le contrôle se lance seul (§5.4). <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/choix_projet.jpg" width="60%" alt="La fenêtre WallDance - Select Project"><figcaption style="font-size: 0.9em; color: #444;">Le choix du projet : le dernier sauvegardé en tête, surligné.</figcaption></figure>

### Créer le projet du lieu

**Quand :** à l'arrivée dans un nouveau lieu.

**Faire :**

1. `WallDance - Select Project` : <kbd>`New`</kbd>. <!-- src: gui.py:2580 «WallDance - Select Project» ; gui.py:2599 «New» @«label="New"» -->
2. `New project name (default settings, last camera setup):` : taper le lieu et la date (lettres, chiffres, tirets). <!-- src: gui.py:2675 «New project name (default settings, last camera setup):» -->
3. <kbd>`Create`</kbd> : le projet s'ouvre. <!-- src: gui.py:2679 «Create» @«label="Create"» -->
4. Faire tout le calage, ① à ⑤ (§5).

**C'est bon quand :** <kbd>`Project:`</kbd> montre le nouveau nom. <!-- src: gui_builder.py:377 «Project:» @«"Project:"» -->

- Le projet part des réglages par défaut (modèle l, entrée 1536), avec la caméra et l'adresse des visuels (OSC) du dernier projet. Zone, masque, calibrage et image de fond : vides ; jusqu'à ②, le bandeau d'état réclame l'image de fond (`empty wall`). <!-- src: core/ops_monitor.py:1456 «empty wall» @«CheckResult("empty wall", rst, f"ready, {rtext}"» -->
- Même lieu, un autre soir : son projet, <kbd>`Launch`</kbd>. Jamais <kbd>`Rename`</kbd> ni <kbd>`Delete`</kbd>. <!-- src: gui.py:2592 «Launch» @«label="Launch"» ; gui.py:2594 «Rename» @«label="Rename"» ; gui.py:2596 «Delete» @«label="Delete"» -->

### Lancer la version de secours (l'icône « WallDance »), pas à pas

**Quand :** la version de répétition ne repart pas après une relance (§8.1). Le suivi revient en cinq minutes environ.

1. Fermer la version de répétition (figée : §7.4). **Laisser TouchDesigner ouvert.**
2. Double-cliquer **« WallDance »** : `WallDance Launcher` démarre le logiciel (`WallDance is running...`). <!-- src: launcher/gui.py:75 «WallDance Launcher» ; launcher/gui.py:236 «WallDance is running...» -->
3. `Update Available` : répondre **non**. <!-- src: launcher/gui.py:410 «Update Available» -->
4. `Local Version Differs` : <kbd>`Keep local version`</kbd> (la fenêtre nomme Thomas : ce clic suffit). <!-- src: launcher/gui.py:196 «Local Version Differs» ; launcher/gui.py:204 «Keep local version» -->
5. Le projet du lieu, <kbd>`Launch`</kbd> ; absent de la liste : <kbd>`New`</kbd>, son nom, <kbd>`Create`</kbd>. <!-- src: gui.py:2592 «Launch» @«label="Launch"» ; gui.py:2599 «New» @«label="New"» ; gui.py:2679 «Create» @«label="Create"» -->
6. Caler ① ② ④ ⑤ (§5) ; le contrôle ne se lance pas seul : <kbd>`Check readiness`</kbd>. <!-- src: gui_builder.py:937 «Check readiness» -->
7. **Laisser la fenêtre du lanceur ouverte** en jeu.
8. Le lanceur s'arrête sur une erreur : fermer sa fenêtre, double-cliquer une fois de plus « WallDance ». Toujours rien : continuer sans suivi ; noter.

Ce secours n'a ni ③, ni <kbd>`Try other settings`</kbd>, ni bandeau d'état, ni `MESSAGE DU SUPPORT`. Un message inconnu : faire ce que dit sa fin, sinon noter. <!-- src: gui_builder.py:949 «Try other settings» @«label="Try other settings"» ; gui_builder.py:530 «MESSAGE DU SUPPORT» -->

### Arrêter WallDance

1. <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>. <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» -->
2. En haut, `saved …` ; `saving...` : attendre ; `NOT saved` : <kbd>`Ctrl+S`</kbd>. <!-- src: runtime/autosave.py:75 «saved » ; runtime/autosave.py:233 «saving...» ; runtime/autosave.py:300 «NOT saved» ; gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» -->
3. Fermer `WallDance Control Panel` par sa croix. <!-- src: gui.py:3545 «WallDance Control Panel» -->

<div style="break-before: page"></div>

## 4. L'écran

Les huit zones de la fenêtre, de §4.1 à §4.7 (zones 5 et 6 : §4.5).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/zones.jpg" width="100%" alt="La fenêtre entière, les huit zones numérotées"><figcaption style="font-size: 0.9em; color: #444;">Les huit zones, encadrées en orange pour ce guide. Image de banc : [CV] au lieu de [IDS].</figcaption></figure>

### 4.1 La barre du haut

- <kbd>`Project:`</kbd> et le projet ; la disquette sauvegarde (<kbd>`Ctrl+S`</kbd>). À côté, la sauvegarde seule, quelques secondes après chaque changement : `saved …` (son heure), `saving...`, `NOT saved` en rouge ([Messages §6](MESSAGES_FR.md#6-le-calibrage-le-projet-lenregistrement-le-disque)). <!-- src: gui_builder.py:377 «Project:» @«"Project:"» ; gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» ; runtime/autosave.py:75 «saved » ; runtime/autosave.py:233 «saving...» ; runtime/autosave.py:300 «NOT saved» -->
- Ne se sauvegardent pas seuls : <kbd>`Use it`</kbd> avant 10 s de <kbd>`RUN`</kbd> avec `FPS:` hors du rouge ; la taille des danseurs que WallDance change seul en jeu. <kbd>`Ctrl+S`</kbd> sauvegarde tout, tel quel. Revenir à une sauvegarde d'avant : entre deux pièces, <kbd>`1 Rig`</kbd>, <kbd>`Config version`</kbd>. <!-- src: gui_builder.py:2092 «Use it» @«FIT_USE_LABEL = "Use it"» ; gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:461 «FPS:» @«"FPS:"» ; gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» ; gui_builder.py:651 «1 Rig» ; gui_builder.py:838 «Config version» @«"Config version"» -->
- <kbd>`RUN`</kbd> (vert) : détection et envoi des points ; <kbd>`STANDBY`</kbd> (jaune) : rien n'est envoyé. <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» -->
- `CAM:` `ON` `[IDS]` : la bonne caméra ; `[CV]` : une autre. `OSC:` `ON` : les points partent. `REMOTE` : l'assistance à distance est là. <!-- src: gui_builder.py:423 «CAM:» @«"CAM:"» ; gui.py:2053 «ON» @«"ON" if camera_running» ; gui.py:2080 «ON» @«"ON" if osc_enabled» ; gui.py:2060 «[IDS]» @«"[IDS]"» ; gui.py:2063 «[CV]» @«"[CV]"» ; gui_builder.py:439 «OSC:» @«"OSC:"» ; gui_builder.py:443 «REMOTE» @«"REMOTE"» -->
- `[TRT]` : moteur de détection normal ; `[PT]` : lent. `FPS:` : images par seconde, vert à 19 et plus, rouge à 10 et moins. <!-- src: gui.py:2284 «[TRT]» @«"[TRT]"» ; gui_builder.py:452 «[PT]» @«"[PT]"» ; gui_builder.py:461 «FPS:» @«"FPS:"» -->

### 4.2 Le rail des phases

<kbd>`1 Rig`</kbd> (le cadrage), <kbd>`2 Calibrate`</kbd> (le calibrage, le contrôle), <kbd>`3 Live`</kbd> (le jeu) : chacun ouvre son panneau à droite. <kbd>`Advanced`</kbd> (réglages experts) : seulement si un message le demande. <!-- src: gui_builder.py:651 «1 Rig» ; gui_builder.py:652 «2 Calibrate» ; gui_builder.py:653 «3 Live» ; gui_builder.py:695 «Advanced» @«label="Advanced"» -->

### 4.3 L'image

- L'image de la caméra, le contour de la zone de détection, les cases masquées assombries.
- Sur chaque danseur : squelette, boîte, numéro, point. Le bord du point : vert, vu ; cyan ou blanc, maintenu ; orange, pas vu à cet instant. Beaucoup d'orange : mauvaises conditions (lumière, taille), noter.
- Au-dessus, les bandeaux `LECTURE - pas en direct` (§6.4) et `MESSAGE DU SUPPORT` (§8.2). <!-- src: gui_builder.py:509 «LECTURE - pas en direct» ; gui_builder.py:530 «MESSAGE DU SUPPORT» -->
- En haut à gauche, les messages, quelques secondes chacun ; une alerte commence par `/!\ `, en rouge. <!-- src: ui/adapter.py:418 «/!» @«{e.message}» -->

### 4.4 Le panneau de droite

- <kbd>`1 Rig`</kbd> ouvre <kbd>`1 - Rig & Frame`</kbd> (§5.1) ; <kbd>`2 Calibrate`</kbd>, <kbd>`2 - Calibrate (empty wall)`</kbd> (§5.2 à §5.4, §5.6) ; <kbd>`3 Live`</kbd>, <kbd>`6 - Go Live`</kbd> (§5.5). <!-- src: gui_builder.py:651 «1 Rig» ; gui_builder.py:772 «1 - Rig & Frame» ; gui_builder.py:652 «2 Calibrate» ; gui_builder.py:892 «2 - Calibrate (empty wall)» ; gui_builder.py:653 «3 Live» ; gui_builder.py:1151 «6 - Go Live» -->
- Dans <kbd>`3 Live`</kbd>, `ids: …` donne l'état de chaque point : `live`, vu ; `held on the foreground`, `held on the belt`, `held on a weak detection`, maintenu ; `coasting`, sur sa lancée ; `lost`, plus de danseur à lui. `(nothing sent)` : <kbd>`STANDBY`</kbd> ou OSC coupé. <!-- src: gui_builder.py:695 «3 Live» ; core/points_report.py:75 «ids: » @«return "ids: "» ; core/points_report.py:14 «live» @«"live": "live"» ; core/points_report.py:15 «held on the foreground» ; core/points_report.py:16 «held on the belt» ; core/points_report.py:17 «held on a weak detection» ; core/points_report.py:18 «coasting» @«"coasting": "coasting"» ; core/points_report.py:19 «lost» @«"lost": "lost"» ; core/points_report.py:62 «(nothing sent)» ; gui_builder.py:1220 «STANDBY» @«label="STANDBY"» -->
- Ces états partent aussi vers TouchDesigner, sur `/walldance/dancer/state` (numéro, état, âge en s) : `live`, `belt`, `fg`, `weak` ; `coasting`, point maintenu après une perte, au plus <kbd>`Hold (s)`</kbd> ; `follow`, point en double : il manque un danseur, son numéro part sur un danseur vu (ou au bout d'une corde), pour envoyer toujours <kbd>`Max dancers`</kbd> points ; `lost`, rien d'envoyé. Case <kbd>`Send /dancer/state`</kbd>, cochée. Les autres messages OSC ne changent pas ; TouchDesigner peut estomper un point maintenu. <!-- src: core/osc_output.py:166 «/walldance/dancer/state» ; core/identity_slots.py:99 «live» @«STATE_LIVE = "live"» ; core/identity_slots.py:100 «belt» @«STATE_BELT = "belt"» ; core/identity_slots.py:102 «fg» @«STATE_FG = "fg"» ; core/identity_slots.py:103 «weak» @«STATE_WEAK = "weak"» ; core/identity_slots.py:101 «coasting» @«STATE_COASTING = "coasting"» ; core/identity_slots.py:104 «lost» @«STATE_LOST = "lost"» ; gui_builder.py:1354 «Hold (s)» @«label="Hold (s)"» ; gui_builder.py:1380 «Send /dancer/state» ; core/pipeline.py:1915 «follow» ; gui_builder.py:1328 «Max dancers» -->
- **Un point maintenu** reste au plus 30 s. Sur un mur vide : regarder ce qui bouge là (rideau, corde).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/panneau_live.jpg" width="42%" alt="Le panneau 3 Live en entier"><figcaption style="font-size: 0.9em; color: #444;">Le panneau 3 Live en STANDBY : ids: finit par (nothing sent).</figcaption></figure>

### 4.5 Le bandeau d'état et les alertes

La bande de couleur sous l'image : le pire problème et l'action à faire (§6.1). Dessous, `Alerts:` garde les alertes qui durent ; `(none)` = aucune. <!-- src: gui_builder.py:1424 «Alerts:» @«"Alerts:"» ; gui_builder.py:1425 «(none)» @«"(none)"» -->

### 4.6 La barre des enregistrements

<kbd>`LIVE`</kbd> (la caméra), <kbd>`REC`</kbd> (enregistrer, §5.2), les emplacements 1 à 9 (gris vide, bleu plein, rouge en enregistrement). **Un clic sur un emplacement lance sa lecture** (§6.4). <kbd>`IMPORT`</kbd>, <kbd>`ISSUE`</kbd> : outils experts, non. <!-- src: gui_builder.py:1470 «LIVE» @«label="LIVE"» ; gui.py:1456 «LIVE» @«"rec_status_text", "LIVE"» ; gui_builder.py:1477 «REC» @«label="REC"» ; gui_builder.py:1497 «IMPORT» @«label="IMPORT"» ; gui_builder.py:1547 «ISSUE» @«label="ISSUE"» -->

### 4.7 La barre du bas

`Dancers:` (les points envoyés), `Bright:` (luminosité), `FPS:`, les temps de calcul : rien à faire. <!-- src: gui_builder.py:575 «Dancers:» @«"Dancers:"» ; gui_builder.py:584 «Bright:» @«"Bright:"» ; gui_builder.py:461 «FPS:» @«"FPS:"» -->

### 4.8 Le clavier

- <kbd>`Ctrl+S`</kbd> sauvegarde le projet ; permis en jeu. <!-- src: gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» -->
- À éviter : S, K, B, T, I, C (l'affichage), P (fige l'image à l'écran ; P la rend). Jamais F8. <kbd>`Ctrl+Shift+E`</kbd> (mode expert) : seulement pour l'amélioration d'image, ses cinq gestes ([Messages §5](MESSAGES_FR.md#5-le-cadrage-limage-les-danseurs)). <!-- src: core/ops_monitor.py:551 «Ctrl+Shift+E» -->

## 5. Le calage, pas à pas

### 5.1 Le cadrage — <kbd>`1 Rig`</kbd> <!-- src: gui_builder.py:651 «1 Rig» -->

**Quand :** au calage ; après tout déplacement de la caméra (puis ② à ④).

**Faire :**

1. <kbd>`1 Rig`</kbd>, bloc <kbd>`Input`</kbd> : `Camera` = la caméra IDS ; <kbd>`Rotate`</kbd> = la rotation du montage (caméra verticale : **[à compléter par Thomas : 90° ou un autre angle]**) ; <kbd>`Mirror`</kbd> décoché. <!-- src: gui_builder.py:651 «1 Rig» ; gui_builder.py:1910 «Input» @«label="Input"» ; gui_builder.py:1911 «Camera» @«"Camera"» ; gui_builder.py:1949 «Rotate» @«"Rotate"» ; gui_builder.py:1943 «Mirror» @«label="Mirror"» -->
2. Mise au point à la bague, sous IR. Aide : l'icône QR du panneau montre l'image sur un téléphone.
3. Bloc <kbd>`Region of Interest`</kbd> : cocher <kbd>`Enable ROI`</kbd>. <!-- src: gui_builder.py:2111 «Region of Interest» @«label="Region of Interest"» ; gui_builder.py:2114 «Enable ROI» -->
4. Double-cliquer l'image (`ROI edit mode: drag on preview`). <!-- src: ui/roi_mask_editor.py:695 «ROI edit mode: drag on preview» -->
5. Tirer un rectangle autour du mur dansé, avec une marge pour les entrées et sorties.
6. Double-cliquer (`ROI edit mode: off`). <!-- src: ui/roi_mask_editor.py:695 «ROI edit mode: off» -->
7. Le masque (<kbd>`Exclusion Mask`</kbd>), seulement où personne ne danse et où WallDance voit quelqu'un (affiche, reflet) : <kbd>`Edit`</kbd>, cliquer les cases, <kbd>`Edit`</kbd>. Dans le doute, rien. <!-- src: gui_builder.py:2065 «Exclusion Mask» @«label="Exclusion Mask"» ; gui_builder.py:2072 «Edit» @«label="Edit"» -->
8. <kbd>`3 Live`</kbd> → <kbd>`Max dancers`</kbd> = le nombre de danseurs sur le mur, au plus (1 à 8). <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1256 «Max dancers» -->
9. En haut : `saved …`. <!-- src: runtime/autosave.py:75 «saved » -->

**C'est bon quand :** le rectangle entoure le mur dansé, rien d'autre de large.

- Zone serrée = danseurs plus grands pour la détection : le premier réglage de la qualité.
- Zone retouchée après le masque : les cases restent aux mêmes endroits du mur. Les vérifier sur l'image.
- **Jamais de masque là où quelqu'un se tient pendant <kbd>`CALIBRATE`</kbd>** : il entrerait dans l'image de fond. <!-- src: gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/rig_zone.jpg" width="100%" alt="Le panneau 1 Rig, la zone tracée sur l'image"><figcaption style="font-size: 0.9em; color: #444;">Le panneau 1 Rig, la zone tracée en orange. Image de banc : un fichier sous Camera.</figcaption></figure>

### 5.2 Le calibrage à vide — <kbd>`2 Calibrate`</kbd> <!-- src: gui_builder.py:652 «2 Calibrate» -->

<kbd>`CALIBRATE`</kbd> règle l'image, puis prend l'image de fond, qui sert à repérer les danseurs. Seul <kbd>`CALIBRATE`</kbd> la prend : WallDance ne la reprend jamais seul ; il l'ajuste lentement aux petits changements de lumière et enregistre cet ajustement chaque minute. <!-- src: gui_builder.py:942 «CALIBRATE» @«label="CALIBRATE"» -->

**Quand :** une fois par éclairage (jour, nuit, lumière du spectacle) ; après tout changement de caméra, de zone ou de projecteur IR.

**Faire :**

1. Projecteur IR allumé ; `CAM:` `ON`. <!-- src: gui_builder.py:423 «CAM:» @«"CAM:"» ; gui.py:2053 «ON» @«"ON" if camera_running» ; gui.py:2080 «ON» @«"ON" if osc_enabled» -->
2. Vider le mur : personne dans l'image, même au bord, même immobile.
3. <kbd>`2 Calibrate`</kbd> : appuyer **une fois** sur <kbd>`CALIBRATE`</kbd>, qui devient <kbd>`CANCEL`</kbd> (un appui de plus annule). <!-- src: gui_builder.py:652 «2 Calibrate» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» ; gui.py:1044 «CANCEL» @«"CANCEL"» -->
4. Attendre 20 à 30 s sans rien toucher.
5. La carte `Scene Calibration` : lire sa dernière ligne, `Wall light:` (ci-dessous). <!-- src: gui.py:3164 «Scene Calibration» ; core/light_verdict.py:84 «Wall light: » -->
6. La carte se sauvegarde seule et dit `Saved to project.` : cliquer <kbd>`Close`</kbd>. <!-- src: gui.py:2478 «Saved to project.» ; gui.py:2480 «Close» @«label="Close"» -->
7. Sans `Saved to project.` (aucun projet ouvert, écriture ratée) : <kbd>`Save to project`</kbd>. <!-- src: gui.py:2478 «Saved to project.» ; gui.py:3184 «Save to project» -->

**C'est bon quand :** `Saved to project.` ; `Wall light:` `ok` ; le contrôle se relance seul (§5.4). <!-- src: gui.py:2478 «Saved to project.» ; core/light_verdict.py:84 «Wall light: » ; core/light_verdict.py:83 «ok» @«"ok": "ok"» -->

- **`Wall light:` `CHECK` ou `RED`** : déplacer le projecteur IR comme dit la consigne, une correction à la fois, puis <kbd>`CALIBRATE`</kbd>. Rouge malgré tout, plus le temps : continuer, noter. En images : [la lumière inégale](SITUATIONS_FR.md#wall_light_uneven). <!-- src: core/light_verdict.py:84 «Wall light: » ; core/light_verdict.py:83 «CHECK» @«"CHECK"» ; core/light_verdict.py:83 «RED» @«"RED"» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» -->
- **`Stopped: someone in view, …`** : <kbd>`CALIBRATE`</kbd> n'a rien changé et dit où (§9). Une personne : la faire sortir. Un objet : le masquer (§5.1). Puis <kbd>`CALIBRATE`</kbd>. En images : [quelqu'un sur le mur](SITUATIONS_FR.md#calibrate_with_dancer). <!-- src: runtime/calibration_flows.py:749 «Stopped: someone in view, » ; core/empty_wall.py:122 «top» @«("top", "middle", "bottom")» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» ; gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» -->
- Les autres lignes de la carte : [Messages §4](MESSAGES_FR.md#4-limage-de-fond-la-lumiere-lexposition).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/calibrate_calcul.jpg" width="45%" alt="Le panneau 2 Calibrate pendant le calcul"><figcaption style="font-size: 0.9em; color: #444;">Pendant le calcul : la ligne bleue, le bouton CANCEL. Image de banc : sans caméra.</figcaption></figure>

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/carte_scene.jpg" width="56%" alt="La carte Scene Calibration et sa ligne Wall light"><figcaption style="font-size: 0.9em; color: #444;">La carte : Wall light dit RED, et sa consigne. Image de banc : « from the take ».</figcaption></figure>

#### L'enregistrement du mur vide

**Quand :** après ②, pour recalibrer plus tard sans vider le mur (§7.2). **Faire :** <kbd>`REC`</kbd> ; cliquer un emplacement libre (gris) ; 15 s de mur vide ; <kbd>`REC`</kbd>. Noter au cahier de régie l'emplacement, l'heure, l'éclairage. <!-- src: gui_builder.py:1477 «REC» @«label="REC"» -->

### 5.3 Le calibrage danseur — <kbd>`A DANCER, 10 s`</kbd> <!-- src: gui_builder.py:998 «A DANCER, 10 s» @«DANCER_STEP_LABEL = "A DANCER, 10 s"» -->

WallDance règle sur un danseur la taille des danseurs et l'amélioration d'image.

**Pour l'instant (11/12) : ne pas faire ③.** La hauteur reste 150 ; l'étape est en refonte (à sa taille mesurée, le suivi perd un danseur, rejeu du 11/12).

**Quand :** après chaque ②, avant ④, sans besoin de <kbd>`RUN`</kbd>. **Jamais en jeu** : le contraste change. <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» -->

**Faire :**

1. Un seul danseur : entier dans l'image, debout, dans l'IR, ceinture portée, au plus loin de la caméra. Personne d'autre. Pendant les 10 s, il se déplace lentement de côté (un pas, un balancement) : immobile, le détecteur qui ne le voit pas ne peut pas le mesurer.
2. <kbd>`2 Calibrate`</kbd> : cliquer <kbd>`A DANCER, 10 s`</kbd>. <!-- src: gui_builder.py:652 «2 Calibrate» ; gui_builder.py:998 «A DANCER, 10 s» @«DANCER_STEP_LABEL = "A DANCER, 10 s"» -->
3. `A dancer, 10 s: 0%` monte pendant 10 s environ. Ne rien toucher. <!-- src: runtime/calibration_flows.py:974 «A dancer, 10 s: 0%» -->
4. La carte `A dancer, 10 s` : <kbd>`Cancel - put back`</kbd>, qui remet tout comme avant. <kbd>`Keep and save`</kbd> ne descend plus la hauteur sous 150 : la carte dit `held at the floor 150`. <!-- src: runtime/calibration_flows.py:1115 «held at the floor » ; gui.py:988 «A dancer, 10 s» @«label="A dancer, 10 s"» ; gui.py:1001 «Keep and save» ; gui.py:1004 «Cancel - put back» -->

**C'est bon quand :** au contrôle, `dancer size` `OK`. <!-- src: core/ops_monitor.py:402 «dancer size» @«"dancer size", "ok"» ; core/ops_monitor.py:55 «OK» @«"OK"» -->

- Sans ③, le contrôle ne dit jamais `READY` : normal pour l'instant (`NOT ALL CHECKED`). <!-- src: core/ops_monitor.py:59 «READY» @«"READY"» -->
- **L'étape refuse** (`A dancer, 10 s: not started, … - …`) : faire ce que dit la fin du message. <!-- src: core/dancer_step.py:781 «A dancer, 10 s: not started, » -->

| La cause | La fin du message |
|---|---|
| `the empty-wall picture is not this wall` ; `the referee refused the empty-wall picture` ; `the empty-wall picture no longer fits the camera (…)` | `CALIBRATE on the empty wall (2 Calibrate) first, then A DANCER, 10 s` <!-- src: core/reference_watch.py:950 «the empty-wall picture is not this wall» ; core/reference_watch.py:951 «the referee refused the empty-wall picture» ; core/dancer_step.py:820 «the empty-wall picture no longer fits the camera (» ; core/dancer_step.py:764 «CALIBRATE on the empty wall (2 Calibrate) first, then A DANCER, 10 s» --> |
| `the camera moved since the empty-wall picture` | `check the zone and the mask (1 Rig), then CALIBRATE on the empty wall (2 Calibrate), then A DANCER, 10 s` <!-- src: core/reference_watch.py:949 «the camera moved since the empty-wall picture» ; core/dancer_step.py:765 «check the zone and the mask (1 Rig), then CALIBRATE on the empty wall (2 Calibrate), then » ; core/dancer_step.py:766 «A DANCER, 10 s» @«"A DANCER, 10 s")» --> |
| `the empty-wall picture is too dark for the foreground` ; `the foreground finds no one with this empty-wall picture` | `light the wall as for the show, then CALIBRATE on the empty wall (2 Calibrate), then A DANCER, 10 s` <!-- src: core/reference_watch.py:952 «the empty-wall picture is too dark for the foreground» ; core/reference_watch.py:953 «the foreground finds no one with this empty-wall picture» ; core/dancer_step.py:767 «light the wall as for the show, then CALIBRATE on the empty wall (2 Calibrate), then » ; core/dancer_step.py:766 «A DANCER, 10 s» @«"A DANCER, 10 s")» --> |

Les autres lignes de l'étape : [Messages §5](MESSAGES_FR.md#5-le-cadrage-limage-les-danseurs). En images : [avant le mur vide](SITUATIONS_FR.md#dancer_step_before_calibrate) ; [deux personnes](SITUATIONS_FR.md#dancer_step_two_people) ; [personne](SITUATIONS_FR.md#dancer_step_nobody).

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/carte_danseur.jpg" width="100%" alt="La carte A dancer, 10 s devant le panneau 2 Calibrate"><figcaption style="font-size: 0.9em; color: #444;">La carte A dancer, 10 s : la ligne Set:, les réglages essayés, « &lt;- kept ». Image de banc.</figcaption></figure>

### 5.4 Le contrôle — <kbd>`Check readiness`</kbd> <!-- src: gui_builder.py:937 «Check readiness» -->

**Quand :** il se lance seul au démarrage, après chaque <kbd>`CALIBRATE`</kbd> et au passage en <kbd>`RUN`</kbd>. Le bouton <kbd>`Check readiness`</kbd> le relance, sans rien arrêter. <!-- src: gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» ; gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:937 «Check readiness» -->

**Faire :**

1. Lire le verdict en tête : `READY` (vert), `NOT ALL CHECKED` (bleu-gris), `CHECK` (orange) ou `NOT READY` (rouge). <!-- src: core/ops_monitor.py:59 «READY» @«"READY"» ; core/ops_monitor.py:59 «NOT ALL CHECKED» @«"NOT ALL CHECKED"» ; core/ops_monitor.py:59 «CHECK» @«"warn": "CHECK"» ; core/light_verdict.py:83 «CHECK» @«"CHECK"» ; core/ops_monitor.py:59 «NOT READY» @«"NOT READY"» -->
2. Chaque ligne non verte : **l'action est à la fin**, après le dernier « - » ou « : ». Le sens : la page [Messages](MESSAGES_FR.md).
3. Faire l'action, puis <kbd>`Check readiness`</kbd>. <!-- src: gui_builder.py:937 «Check readiness» -->

**C'est bon quand :** `READY`. Le contrôle n'empêche rien : <kbd>`RUN`</kbd> reste possible. <!-- src: core/ops_monitor.py:59 «READY» @«"READY"» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/bilan.jpg" width="50%" alt="Le bilan : le verdict en tête et les quinze lignes"><figcaption style="font-size: 0.9em; color: #444;">Le contrôle : le verdict, puis les quinze lignes. Image de banc : [CV], rien n'écoutait l'OSC.</figcaption></figure>

### 5.5 La mise en jeu — <kbd>`RUN`</kbd> <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» -->

**Quand :** après ④.

**Faire :**

1. <kbd>`3 Live`</kbd> : <kbd>`RUN`</kbd>, qui passe au vert. <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->
2. En haut : <kbd>`RUN`</kbd>, `CAM:` `ON` `[IDS]`, `OSC:` `ON`, `[TRT]`. <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:423 «CAM:» @«"CAM:"» ; gui.py:2053 «ON» @«"ON" if camera_running» ; gui.py:2080 «ON» @«"ON" if osc_enabled» ; gui.py:2060 «[IDS]» @«"[IDS]"» ; gui_builder.py:439 «OSC:» @«"OSC:"» ; gui.py:2284 «[TRT]» @«"[TRT]"» -->
3. Dans le panneau : <kbd>`Max dancers`</kbd> = le nombre de danseurs ; <kbd>`Use empty wall`</kbd> coché ; `empty wall: ready` ; <kbd>`Markers`</kbd> coché ; <kbd>`Ropes`</kbd> coché ; <kbd>`Stability`</kbd> à 1.25 (ci-dessous). <!-- src: gui_builder.py:1263 «Max dancers» ; gui_builder.py:1365 «Use empty wall» @«label="Use empty wall"» ; app.py:2240 «empty wall: ready» @«"empty wall: ready"» ; gui_builder.py:1322 «Markers» @«label="Markers"» ; gui_builder.py:1382 «Ropes» @«label="Ropes"» ; gui_builder.py:1273 «Stability» @«label="Stability"» -->

**C'est bon quand :** le bandeau d'état est vert (`OK - all … checks fine (…)`), un point sur chaque danseur. <!-- src: core/ops_monitor.py:1581 «checks fine (» @«f"OK - all {len(rows)} checks fine ({shown})"» -->

<kbd>`Stability`</kbd> : 1.25 dans le projet du spectacle. Ctrl+clic sur le curseur, taper 1.25, Entrée. Le point tremble surtout quand il passe du corps (le détecteur) à la bande réfléchissante du costume ; <kbd>`Stability`</kbd> adoucit ce passage, pour environ 15 ms de retard. Tremble encore : 1.5. Jamais plus de 2 : le point traîne derrière les gestes rapides. <!-- src: gui_builder.py:1273 «Stability» @«label="Stability"» -->

<kbd>`Ropes`</kbd> : les cordes des danseurs, coché d'origine. WallDance apprend seul où elles sont accrochées, à leur balancement, pendant les 20 à 70 premières secondes de danse. Il ne remplace jamais le détecteur. Quand il voit moins de danseurs que <kbd>`Max dancers`</kbd>, il envoie un point en double ; si le bas d'une corde montre le danseur manquant, ce point y va. Deux danseurs échangés reprennent leur numéro. Bon : la ligne `ropes: …` sous la case dit `learning … %`, puis `… ropes` (les cordes vues). Décoché : les points du détecteur seul. Les autres lignes : [Messages §5](MESSAGES_FR.md#5-le-cadrage-limage-les-danseurs). <!-- src: gui_builder.py:1382 «Ropes» @«label="Ropes"» ; gui_builder.py:1309 «Max dancers» @«label="Max dancers"» ; runtime/main_loop.py:1485 «ropes: » @«text = "ropes: "» ; core/rope_source.py:1546 «learning » @«status = f"learning {pct} %"» ; core/rope_source.py:1554 «rope» @«status = f"{n} rope"» -->

Le reste du panneau (<kbd>`Detection`</kbd>, <kbd>`Hold (s)`</kbd>…) : ne pas le changer. <!-- src: gui_builder.py:1182 «Detection» @«add_text("Detection"» ; gui_builder.py:1287 «Hold (s)» @«label="Hold (s)"» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/run_actif.jpg" width="42%" alt="Le panneau 3 Live, RUN actif"><figcaption style="font-size: 0.9em; color: #444;">Le panneau 3 Live, RUN actif en vert.</figcaption></figure>

### 5.6 Essayer d'autres réglages — <kbd>`Try other settings`</kbd> <!-- src: gui_builder.py:949 «Try other settings» @«label="Try other settings"» -->

Le bouton compare le réglage en cours (modèle de détection, taille d'entrée) aux autres, sur les danseurs vus, et **conseille** : rien ne change seul. Facultatif.

**Quand :** à l'échauffement, en <kbd>`RUN`</kbd>, danseurs sur le mur, après <kbd>`CALIBRATE`</kbd>. Jamais en jeu. <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» -->

**Faire :**

1. Laisser danser deux minutes et demie environ.
2. <kbd>`2 Calibrate`</kbd>, bloc `Pre-show check` : <kbd>`Try other settings`</kbd> (qui devient <kbd>`Cancel swipe`</kbd>). L'image ralentit une trentaine de secondes. <!-- src: gui_builder.py:652 «2 Calibrate» ; gui_builder.py:934 «Pre-show check» @«"Pre-show check"» ; gui_builder.py:949 «Try other settings» @«label="Try other settings"» ; gui.py:3338 «Cancel swipe» -->
3. `keep …: it covers … % of the dancers, …` : rien à faire. <!-- src: core/swipe.py:493 «keep » @«f"keep {current.label}: it covers» ; core/swipe.py:493 «: it covers » ; core/swipe.py:493 « % of the dancers, » -->
4. `… covers … % of the dancers, …` et <kbd>`Apply …`</kbd> : un autre réglage voit plus de danseurs. Noter la ligne ; l'appliquer (ci-dessous) ou <kbd>`Dismiss`</kbd>. <!-- src: core/swipe.py:512 « covers » @«f"{pick.candidate.label} covers {100 * pick.coverage:.0f} % of the dancers, "» ; core/swipe.py:493 « % of the dancers, » ; app.py:3678 «Apply » @«"apply_label": f"Apply {winner.label}"» ; gui_builder.py:985 «Dismiss» @«label="Dismiss"» -->

#### Appliquer un réglage — <kbd>`Apply …`</kbd> <!-- src: app.py:3678 «Apply » @«"apply_label": f"Apply {winner.label}"» -->

**Quand :** dans les 30 min qui suivent l'essai, à l'échauffement ou entre deux pièces ; plus vieux, <kbd>`Apply …`</kbd> est refusé (`the swipe is … min old: run it again`) : noter, refaire l'essai au prochain échauffement. Une proposition de l'essai automatique : entre deux pièces, `seen twice` ou plus. Pas sûr : ne pas appliquer. <!-- src: app.py:3779 «Apply » @«"apply_label": f"Apply {winner.label}"» ; runtime/swipe_controller.py:614 «the swipe is » ; runtime/swipe_controller.py:614 « min old: run it again» ; application/tests/test_swipe_auto_apply_held_back.py:33 «seen twice» -->

**Faire :**

1. <kbd>`Apply …`</kbd> (rien après le nom) : cliquer, en <kbd>`RUN`</kbd> aussi. <!-- src: app.py:3678 «Apply » @«"apply_label": f"Apply {winner.label}"» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->
2. `Apply … (STANDBY: a few seconds without tracking)` ou `Apply … (STANDBY)` : <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>, cliquer, attendre `Running …`, puis <kbd>`RUN`</kbd>. <!-- src: app.py:3682 «(STANDBY: a few seconds without tracking)» @«"apply_label": f"Apply {winner.label} (STANDBY: a few seconds without tracking)"» ; app.py:3498 «Apply » ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» ; app.py:3674 « (STANDBY)» @«"apply_label": f"Apply {winner.label} (STANDBY)"» ; gui_builder.py:653 «3 Live» ; app.py:3888 «Running » @«Running {winner.label} (the swipe's pick)» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->
3. Une minute plus tard (modèle plus lent : après ses 10 s de <kbd>`RUN`</kbd> surveillées), bandeau d'état vert et TouchDesigner fluide : <kbd>`Ctrl+S`</kbd>. Sinon : pas de <kbd>`Ctrl+S`</kbd>, relancer WallDance (§7.4), noter. <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» -->

**C'est bon quand :** `switching to … between two frames...`, puis en vert `Running … (the swipe's pick) - Save the project to keep it`. <!-- src: app.py:3796 «between two frames...» @«"applying", f"switching to» ; app.py:3894 «(the swipe's pick) - Save the project to keep it» @«Running» -->

Un <kbd>`Apply`</kbd> raté : au contrôle, ligne `swipe` orange : l'ancien modèle tourne, <kbd>`Dismiss`</kbd>, noter. Ligne `swipe` rouge, seulement après un Apply du point 2 : rien de sûr ne tourne encore, [Messages §2](MESSAGES_FR.md#2-la-vitesse-la-carte-graphique-le-moteur-de-detection). <!-- src: gui_builder.py:1018 «Apply» @«label="Apply"» ; app.py:3779 «Apply » @«"apply_label": f"Apply {winner.label}"» ; core/ops_monitor.py:451 «swipe» @«name = "swipe"» ; gui_builder.py:1027 «Dismiss» @«label="Dismiss"» -->

#### L'essai automatique — la liste <kbd>`Auto:`</kbd> <!-- src: core/swipe_auto.py:66 «Auto: » @«MODE_OFF: "Auto: off"» -->

- <kbd>`Auto: suggest`</kbd>, par défaut (`Automatic swipe: … (the default)`) : en <kbd>`RUN`</kbd>, WallDance essaie l'autre modèle en fond et conseille. <kbd>`Auto: off`</kbd> : rien en fond. <!-- src: core/swipe_auto.py:66 «Auto: suggest» @«MODE_OFF: "Auto: off"» ; app.py:1868 «Automatic swipe: » ; application/tests/test_swipe_auto_lock.py:27 «(the default)» ; gui_builder.py:1170 «RUN» @«label="RUN"» ; core/swipe_auto.py:66 «Auto: off» @«MODE_OFF: "Auto: off"» -->
- **Une proposition** : `A better model may be available - see 'Try other settings' (note the time and the line)`, puis, sous <kbd>`Try other settings`</kbd>, une ligne orange finie par `seen twice: note the time and this line`. Noter l'heure et la ligne entière ; puis <kbd>`Apply …`</kbd>, <kbd>`Dismiss`</kbd> ou rien. <!-- src: application/tests/test_swipe_auto_apply_held_back.py:34 «A better model may be available - see 'Try other settings' (note the time and the line)» ; gui_builder.py:949 «Try other settings» @«label="Try other settings"» ; application/tests/test_swipe_auto_apply_held_back.py:33 «seen twice: note the time and this line» ; app.py:3678 «Apply » @«"apply_label": f"Apply {winner.label}"» ; gui_builder.py:985 «Dismiss» @«label="Dismiss"» -->
- **Une alerte rouge finie par `set Auto to off`**, ou TouchDesigner qui rame : dans <kbd>`2 Calibrate`</kbd>, la liste <kbd>`Auto:`</kbd> → <kbd>`Auto: off`</kbd>, en <kbd>`RUN`</kbd> aussi ; <kbd>`Ctrl+S`</kbd>. Ne rien fermer. Noter. <!-- src: runtime/seamless_switch.py:147 «set Auto to off» @«AUTO_TODO =» ; gui_builder.py:652 «2 Calibrate» ; core/swipe_auto.py:66 «Auto: » @«MODE_OFF: "Auto: off"» ; core/swipe_auto.py:66 «Auto: off» @«MODE_OFF: "Auto: off"» ; gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» -->

Les messages de l'essai : [Messages §2](MESSAGES_FR.md#2-la-vitesse-la-carte-graphique-le-moteur-de-detection). En images : [la proposition](SITUATIONS_FR.md#swipe_suggestion) ; [le mauvais modèle](SITUATIONS_FR.md#wrong_model).

<div style="break-before: page"></div>

## 6. En jeu

### 6.1 Lire le bandeau d'état

La bande de couleur sous l'image, mise à jour chaque seconde : le pire de ce que WallDance surveille, puis l'action.

| Couleur | Mot | Sens |
|---|---|---|
| vert | `OK` | tout va bien <!-- src: core/ops_monitor.py:55 «OK» @«"OK"» --> |
| bleu-gris | `NOT CHECKED` | pas vérifié (normal en <kbd>`STANDBY`</kbd>) <!-- src: core/ops_monitor.py:55 «NOT CHECKED» @«"NOT CHECKED"» ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» --> |
| orange | `WARN` | à surveiller <!-- src: core/ops_monitor.py:55 «WARN» @«"WARN"» --> |
| rouge | `FAIL` | un vrai problème <!-- src: core/ops_monitor.py:55 «FAIL» @«"FAIL"» --> |

- Le texte : le mot, la cause, le fait, puis **l'action, après le dernier « - »**.
- `(+…: …)` à la fin : d'autres problèmes, montrés un à un. <!-- src: core/ops_monitor.py:1590 «(+» @«   (+{len(others)}» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/sante_orange.jpg" width="100%" alt="Le bandeau d'état en orange"><figcaption style="font-size: 0.9em; color: #444;">Bandeau d'état orange : l'OSC coupé, l'action à la fin (Advanced > OSC > Enable OSC).</figcaption></figure>

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/sante_rouge.jpg" width="100%" alt="Le bandeau d'état en rouge"><figcaption style="font-size: 0.9em; color: #444;">Bandeau d'état rouge : la cause, l'action, puis (+4: ...) pour quatre autres problèmes. Image de banc : un enregistrement lu.</figcaption></figure>

### 6.2 La règle en jeu

- **Orange** : continuer. Noter au cahier de régie (§6.5). Agir entre deux pièces.
- **Rouge** : faire l'action seulement si elle n'arrête rien. Sinon : continuer, agir entre deux pièces.
- Chaque message et son action : la page [Messages](MESSAGES_FR.md).
- En images : [danseur sans point](SITUATIONS_FR.md#max_dancers_low) ; [OSC coupé](SITUATIONS_FR.md#osc_off) ; [caméra qui se fige](SITUATIONS_FR.md#camera_stalls).

### 6.3 Interdit en jeu

- Les emplacements 1 à 9, <kbd>`REC`</kbd>, <kbd>`IMPORT`</kbd>. <!-- src: gui_builder.py:1477 «REC» @«label="REC"» ; gui_builder.py:1497 «IMPORT» @«label="IMPORT"» -->
- <kbd>`CALIBRATE`</kbd>, <kbd>`STANDBY`</kbd>, <kbd>`A DANCER, 10 s`</kbd>, <kbd>`Try other settings`</kbd>. <!-- src: gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» ; gui_builder.py:998 «A DANCER, 10 s» @«DANCER_STEP_LABEL = "A DANCER, 10 s"» ; gui_builder.py:949 «Try other settings» @«label="Try other settings"» -->
- <kbd>`Advanced`</kbd>, <kbd>`Project:`</kbd>, <kbd>`Config version`</kbd>, <kbd>`Rebuild TRT`</kbd>. <!-- src: gui_builder.py:695 «Advanced» @«label="Advanced"» ; gui_builder.py:377 «Project:» @«"Project:"» ; gui_builder.py:838 «Config version» @«"Config version"» ; gui_builder.py:491 «Rebuild TRT» -->
- Dans <kbd>`1 Rig`</kbd> : l'image (un double-clic change la zone), <kbd>`Reset`</kbd>, <kbd>`Clear all`</kbd>. <!-- src: gui_builder.py:651 «1 Rig» ; gui_builder.py:2120 «Reset» @«label="Reset"» ; gui_builder.py:2078 «Clear all» @«label="Clear all"» -->
- Le clavier, sauf <kbd>`Ctrl+S`</kbd>. <!-- src: gui_builder.py:396 «Ctrl+S» @«Save config (Ctrl+S)» -->
- **Seul réglage permis : <kbd>`Max dancers`</kbd>**, si un danseur n'a pas de point. Et ce qu'un message demande : <kbd>`LIVE (camera)`</kbd> (§6.4), <kbd>`Enable OSC`</kbd>, <kbd>`Auto: off`</kbd> (§5.6). <!-- src: gui_builder.py:1256 «Max dancers» ; gui_builder.py:522 «LIVE (camera)» ; gui_builder.py:1722 «Enable OSC» ; core/swipe_auto.py:66 «Auto: off» @«MODE_OFF: "Auto: off"» -->

### 6.4 Le bandeau « LECTURE - pas en direct »

- Bandeau rouge `LECTURE - pas en direct` au-dessus de l'image. Un emplacement a été cliqué en <kbd>`RUN`</kbd> : **les visuels suivent l'enregistrement, pas les danseurs**. <!-- src: gui_builder.py:509 «LECTURE - pas en direct» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->
- **Faire, tout de suite :** cliquer <kbd>`LIVE (camera)`</kbd> sur le bandeau. Le bandeau disparaît. <!-- src: gui_builder.py:522 «LIVE (camera)» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/lecture.jpg" width="100%" alt="Le bandeau rouge LECTURE - pas en direct"><figcaption style="font-size: 0.9em; color: #444;">Le bandeau rouge LECTURE - pas en direct au-dessus de l'image, avec son bouton LIVE (camera).</figcaption></figure>

### 6.5 Le cahier de régie

Pour chaque problème et chaque relance : l'heure, le message (premiers mots), ce qui a été fait.

## 7. Entre deux pièces

### 7.1 Quand recalibrer

Refaire ② (§7.2), puis ③ dès que possible, quand :

- la lumière a changé (alerte `The light is … the empty-wall snapshot`) ; <!-- src: core/ops_monitor.py:993 «the empty-wall snapshot» @«f"The light is {light_ratio_text(light_ratio)} the empty-wall snapshot{when}: "» -->
- l'image de fond est périmée (§7.3) ;
- la caméra, la zone ou le projecteur IR ont bougé ;
- une ligne du contrôle dit `Calibrate on the empty wall`. <!-- src: core/ops_monitor.py:320 «Calibrate on the empty wall» -->

### 7.2 Recalibrer entre deux pièces

**Faire :**

1. <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>. <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» -->
2. Vider le mur. Impossible : cliquer l'emplacement de l'enregistrement du mur vide de cet éclairage (§5.2).
3. <kbd>`2 Calibrate`</kbd> → <kbd>`CALIBRATE`</kbd> → attendre `Saved to project.` → <kbd>`Close`</kbd>. <!-- src: gui_builder.py:652 «2 Calibrate» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» ; gui.py:2478 «Saved to project.» ; gui.py:2480 «Close» @«label="Close"» -->
4. Après un enregistrement : <kbd>`LIVE`</kbd>. <!-- src: gui_builder.py:1470 «LIVE» @«label="LIVE"» ; gui.py:1456 «LIVE» @«"rec_status_text", "LIVE"» -->
5. Lire le contrôle (§5.4), puis <kbd>`3 Live`</kbd> → <kbd>`RUN`</kbd>. <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->

**C'est bon quand :** en <kbd>`RUN`</kbd>, le bandeau d'état est vert. <!-- src: gui_builder.py:1170 «RUN» @«label="RUN"» -->

### 7.3 L'image de fond périmée

- La scène a changé (lumière, caméra) : `empty wall` en rouge, alerte `The empty-wall snapshot no longer matches the wall (…)`. En jeu : continuer. Entre deux pièces : §7.2. <!-- src: core/ops_monitor.py:1456 «empty wall» @«CheckResult("empty wall", rst, f"ready, {rtext}"» ; core/ops_monitor.py:1049 «The empty-wall snapshot no longer matches the wall (» @«f"The empty-wall snapshot no longer matches the wall ({plate_stale}): the foreground is not "» -->
- Mur vide depuis 5 s, la consigne devient `the wall is empty now: …` : c'est le moment de <kbd>`CALIBRATE`</kbd>. <!-- src: core/reference_watch.py:605 «the wall is empty now: » @«PROMPT_STANDBY = "the wall is empty now: CALIBRATE» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» -->
- Projet d'un autre mur ouvert : `the empty-wall picture is not this wall`. Faire l'action, `the wall is empty now: STANDBY, then CALIBRATE (2 Calibrate) on it, then Save to project`, ou ouvrir le projet du lieu (§3). <!-- src: core/reference_watch.py:950 «the empty-wall picture is not this wall» ; core/reference_watch.py:604 «the wall is empty now: STANDBY, then CALIBRATE (2 Calibrate) on it, then Save to project» ; core/reference_watch.py:604 «the wall is empty now:» @«PROMPT_RUN =» -->

### 7.4 Relancer WallDance

Une relance reprend le projet sauvegardé avec son image de fond et son ajustement de la dernière minute (§5.2) : périmée avant, elle l'est encore. Perdu : ce qui reste `NOT saved`, et <kbd>`Use it`</kbd> pas encore sauvegardé (§4.1). <!-- src: runtime/autosave.py:300 «NOT saved» ; gui_builder.py:2176 «Use it» @«FIT_USE_LABEL = "Use it"» -->

**Faire :**

1. Si possible : <kbd>`3 Live`</kbd> → <kbd>`STANDBY`</kbd>. <!-- src: gui_builder.py:653 «3 Live» ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» -->
2. Arrêter WallDance (§3). Figé : **Ctrl + Maj + Échap**, la ligne `WallDance Control Panel` (déplier « Python »), **Fin de tâche**. Jamais la ligne de TouchDesigner. <!-- src: gui.py:3545 «WallDance Control Panel» -->
3. Rouvrir « WallDance (répétition) », le **même projet**, <kbd>`Launch`</kbd> : il revient en <kbd>`RUN`</kbd>. <!-- src: gui.py:2592 «Launch» @«label="Launch"» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->
4. Lire le contrôle : `empty wall: ready`, continuer ; sinon <kbd>`CALIBRATE`</kbd> dès que le mur est vide. <!-- src: app.py:2240 «empty wall: ready» @«"empty wall: ready"» ; gui_builder.py:900 «CALIBRATE» @«label="CALIBRATE"» -->

<div style="break-before: page"></div>

## 8. Secours et assistance

### 8.1 Le secours, dans l'ordre

1. **Relancer WallDance** (§7.4).
2. **Le secours** : l'icône « WallDance » (§3, pas à pas). Fermer d'abord « WallDance (répétition) » ; laisser TouchDesigner ouvert.
3. **Rien ne repart** : continuer sans suivi ; les visuels ne reçoivent plus de positions. Ne rien fermer d'autre, jamais TouchDesigner.

### 8.2 L'assistance à distance

**Les 7 et 8/12**

- Thomas n'est pas sur place ; il répond un peu au téléphone le 7/12. Agir sans l'attendre.
- L'assistance à distance regarde le portable de loin, avec l'accord de Nico (`REMOTE` en haut). En <kbd>`STANDBY`</kbd>, elle peut lancer le contrôle, enregistrer, régler ; en <kbd>`RUN`</kbd> aussi, tant que <kbd>`Allow remote control during RUN`</kbd> est cochée. <!-- src: gui_builder.py:443 «REMOTE» @«"REMOTE"» ; gui_builder.py:1159 «STANDBY» @«label="STANDBY"» ; gui_builder.py:1170 «RUN» @«label="RUN"» ; gui_builder.py:1225 «Allow remote control during RUN» -->
- Elle ne peut ni supprimer ni renommer un projet, ni quitter WallDance **[à compléter par Thomas : sauf si la version a été lancée pour le permettre]**.
- <kbd>`Allow remote control during RUN`</kbd> est cochée au lancement. La décocher : en <kbd>`RUN`</kbd>, l'assistance ne peut plus agir. <!-- src: gui_builder.py:1225 «Allow remote control during RUN» ; gui_builder.py:1170 «RUN» @«label="RUN"» -->

**Le message de l'assistance**

- Qui peut envoyer un message les 7–8/12 : **[à compléter par Thomas]**. Pas de message : normal.
- Bande jaune `MESSAGE DU SUPPORT` au-dessus de l'image ; elle n'arrête rien. <!-- src: gui_builder.py:530 «MESSAGE DU SUPPORT» -->
- **Lire, faire ce qu'il dit si c'est possible, cliquer <kbd>`J'ai lu`</kbd>.** Le message suivant vient après le clic. <!-- src: gui_builder.py:531 «J'ai lu» -->

<figure style="break-inside: avoid; page-break-inside: avoid; margin: 0.8em 0;"><img src="img/support.jpg" width="100%" alt="La bande jaune MESSAGE DU SUPPORT"><figcaption style="font-size: 0.9em; color: #444;">La bande jaune MESSAGE DU SUPPORT au-dessus de l'image : l'heure d'arrivée, le bouton J'ai lu, le message.</figcaption></figure>

**La représentation du 12/12**

- Personne ne répond : ni Thomas, ni l'assistance à distance, ni message. Secours humain : **[à compléter par Thomas : une personne joignable le 12/12, ou aucune]**.
- Les numéros (Thomas, le secours humain) : sur la **carte papier** remise avec la fiche.

<div style="break-before: page"></div>

## 9. Lexique

| À l'écran | En français |
|---|---|
| `empty wall` | l'image de fond <!-- src: core/ops_monitor.py:1456 «empty wall» @«CheckResult("empty wall", rst, f"ready, {rtext}"» --> |
| `Wall light` / `IR flood` / <kbd>`IR belt`</kbd> | la lumière du mur / le projecteur IR / la ceinture IR <!-- src: core/light_verdict.py:84 «Wall light» @«Wall light: » ; core/light_verdict.py:200 «IR flood» @«aim the IR flood more toward the » ; gui_builder.py:1303 «IR belt» @«label="IR belt"» --> |
| `top` / `middle` / `bottom` / `left` / `centre` / `right` | haut / milieu / bas / gauche / centre / droite <!-- src: core/empty_wall.py:122 «top» @«("top", "middle", "bottom")» ; core/empty_wall.py:122 «middle» @«("top", "middle", "bottom")» ; core/empty_wall.py:122 «bottom» @«("top", "middle", "bottom")» ; core/empty_wall.py:123 «left» @«("left", "centre", "right")» ; core/empty_wall.py:123 «centre» @«("left", "centre", "right")» ; core/empty_wall.py:123 «right» @«("left", "centre", "right")» --> |
| `dancer size` / `enhancement` | taille des danseurs / amélioration d'image <!-- src: core/ops_monitor.py:402 «dancer size» @«"dancer size", "ok"» ; core/ops_monitor.py:584 «enhancement» @«CheckResult("enhancement", "ok", f"on: {which} ({by})")» --> |
| `output` / `points` | sortie vers les visuels / points envoyés <!-- src: core/ops_monitor.py:1436 «output» @«CheckResult("output", "ok"» ; core/ops_monitor.py:1190 «points» @«POINTS_ROW = "points"» --> |
| `camera stalls` | la caméra se fige <!-- src: core/ops_monitor.py:1199 «camera stalls» --> |
| `restart the app` / `between two pieces` | relancer WallDance / entre deux pièces <!-- src: core/ops_monitor.py:1197 «restart the app» @«RESTART_HOW = "restart the app"» ; core/ops_monitor.py:320 «between two pieces» @«LIGHT_REMEDY = ("between two pieces, in STANDBY, Calibrate» --> |
