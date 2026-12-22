# Tournage Cordée — ce qu'il faut enregistrer, et comment

<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ .md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;box-shadow:none}</style>

<!--
Hub walldance#t-034 (Plan Cordée B5, docs/PLAN_CORDEE_2026-11.md §Phase B): the note the B6 visit (hub walldance#t-035,
with its dark reading ①) is run from. §3 and §5-§8 each serve one production regime of docs/AUDIT_2026-11.md §3; their
takes are the « Footage that would confirm or refute it » lists of docs/archives/audit-2026-11/regime-*.md, cut to one visit:
- contact-and-crossings -> §5 (3, 5, 10 s embraces, two lifts, six crossings, one release at 0.5 h);
- long-stillness -> §6 (30 s holds, partner far / near / in front, upright / inverted / curled, belts on then off);
- n-greater-than-2 -> §8 (the six-minute script, TouchDesigner running, one at the top and one at the bottom);
  replays at other Max dancers values need no new take (recordings are raw: Max dancers is re-set at replay);
- vertical-entries -> §7 (roof descent at ~0.3 h/s, 10 s pause with the legs only inside, floor exit, A beside B
  at 0.5 / 1 / 1.5 h); the ROI extended above the wall is a replay variant: §0 frames a margin above and below;
- dusk-light-drift -> §3. Its two takes (an empty wall across the fade; dancers across the fade) need the same
  fade, and one evening has one: §3 interleaves them (1 min of empty wall every 5 min, Calibrate at the start
  only). A second evening can shoot them apart. The hangar is indoors (log 2026-10-07: the extra light was the
  hangar's lights): without daylight on the wall, §3 waits for an evening on the façade.
§9 is the dark reading of the hub's IR sizing note (walldance notes/2026-10-09-t-015-ir-sizing.md, « Which
assumption moves the count »): hangar lights off, today's two PIR130s at the lens, auto exposure and gain off, show
exposure (≤ 25 ms), max gain, settings photographed, an empty-wall take, a dancer still ~5 s at the centre and at
one corner. Count = units × 20 / measured DN, the empty wall's DN subtracted. It runs in a project of its own, so
the 30 dB it sets is never saved into the shoot's project (every setting saves itself: runtime/autosave.py).
Who is on the wall comes from the sheet (§11), never from WallDance: a count derived from the detector's output
grades a missed dancer as absent. The scorer (B2) and baseline T1 (B7) read the sheet.
Not published (mkdocs.yml allow-list): a working document for one visit, like TOURNAGE_2026-10-06_FR.md.
Conventions as docs/FICHE_TECHNICIEN_FR.md: a code span = a string exactly as the app shows it, backed on the same
line by « src: <path>:<line> «snippet» » (paths relative to application/src, cited at cordee-r2 3dab955);
docs/REDACTION_FR.md's terms. « h » above = one body height; the French text says « hauteur de corps ».
Disk: ~1 GB per recorded minute (TOURNAGE_2026-10-06_FR.md §0); the evening is ~100 min of recordings.
-->

**Pour** Thomas, le régisseur et les danseurs — une visite au hangar, environ 4 h. **Logiciel** : « WallDance (répétition) ».

**But** — enregistrer les cinq situations du spectacle où le suivi perd des danseurs : le contact, l'immobilité, plus de deux danseurs, les entrées par le haut et par le bas, le crépuscule. Puis la lecture dans le noir, qui fixe le nombre de projecteurs IR à commander. Seule compte la qualité des enregistrements : le suivi à l'écran peut se tromper, tout est rejoué ensuite.

**L'éclairage de jeu** — celui où les danseurs répètent la pièce au hangar, projecteurs IR compris. Le même pour tous les enregistrements avec danseurs de la nuit. Le décrire sur la feuille.

## 0. Matériel

1. Les deux projecteurs IR (PIR130) collés à l'objectif : moins de 10 cm de son centre.
2. Une ceinture réfléchissante sur chaque danseur, devant et derrière.
3. Cadrage, objectif et mise au point du spectacle. Tout le mur dans l'image, avec une marge au-dessus du haut et sous le bas. Aucune lampe dans l'image.
4. Portable sur secteur, mode Performance, arrière surélevé.
5. Disque : environ 1 Go par minute enregistrée, environ 100 Go pour la soirée. Au moins 150 Go libres.
6. La feuille (§11), imprimée en trois exemplaires, et un stylo.
7. Une lettre par danseur (A, B, C…). Sa tenue, sur la feuille.

## 1. Lancer

1. Ouvrir « WallDance (répétition) ».
2. Nouveau projet : <kbd>`New`</kbd>, nom = « cordee-hangar- » + la date, <kbd>`Create`</kbd>. <!-- src: gui.py:2645 «New» ; gui.py:2725 «Create» -->
3. <kbd>`1 Rig`</kbd> : mise au point sous le projecteur IR. <!-- src: gui_builder.py:693 «1 Rig» -->
4. <kbd>`Rig sheet`</kbd> : objectif, projecteurs (modèle, nombre, distance à l'objectif), distance caméra → mur. <!-- src: gui_builder.py:852 «Rig sheet» -->
5. <kbd>`Region of Interest`</kbd>, <kbd>`Enable ROI`</kbd> : le mur dansé et une petite marge. <!-- src: gui_builder.py:2194 «Region of Interest» ; gui_builder.py:2197 «Enable ROI» -->
6. <kbd>`3 Live`</kbd> : <kbd>`Markers`</kbd> coché, <kbd>`RUN`</kbd>. <!-- src: gui_builder.py:695 «3 Live» ; gui_builder.py:1370 «Markers» ; gui_builder.py:1212 «RUN» -->

## 2. Enregistrer — la règle

- <kbd>`REC`</kbd> → `REC ARMED - Select slot` → l'emplacement prévu → `SLOT …` rouge. <kbd>`REC`</kbd> à la fin. <!-- src: gui_builder.py:1542 «REC» ; gui.py:1503 «REC ARMED - Select slot» ; gui.py:1506 «SLOT » -->
- Avant chaque enregistrement : <kbd>`Max dancers`</kbd> = le nombre de danseurs qui vont monter au mur. <!-- src: gui_builder.py:1309 «Max dancers» -->
- Chaque enregistrement avec danseurs commence par 10 s de mur vide ; les danseurs entrent ensuite.
- Toutes les 5 minutes : `SLOT …` toujours rouge ; sinon <kbd>`REC`</kbd>, même emplacement, noter l'heure. <!-- src: gui.py:1506 «SLOT » ; gui_builder.py:1542 «REC» -->
- `SLOT …` bleu = une relecture → <kbd>`LIVE`</kbd>, tout de suite. <!-- src: gui.py:1506 «SLOT » ; gui_builder.py:1535 «LIVE» -->
- Raté : le refaire dans le même emplacement. Le précédent reste dans l'historique de l'emplacement.
- `camera stalls` orange ou rouge : continuer, noter l'heure. <!-- src: core/ops_monitor.py:1492 «camera stalls» -->
- Feuille, pour chaque enregistrement : l'emplacement, l'heure de début, les danseurs présents. Puis chaque épisode dans l'ordre : l'heure, ce qui est fait, qui est à gauche après.

| Emplacement | Enregistrement | § |
|---|---|---|
| 1 | Mur vide, chaque éclairage | 4 |
| 2 | Crépuscule | 3 |
| 3 | Contact | 5 |
| 4 | Immobilité, avec ceintures | 6 |
| 5 | Immobilité, sans ceintures | 6 |
| 6 | Entrées par le haut et par le bas | 7 |
| 7 | Trois danseurs | 8 |
| 8 | Tous les danseurs, jusqu'à six | 8 |

## 3. Le crépuscule — emplacement 2, 30 à 60 min

**Quand** — le jour éclaire encore le mur. Pas de jour sur le mur : sauter ce §, l'écrire sur la feuille ; il attend une soirée sur la façade.

1. Mur vide, personne dans l'image : <kbd>`2 Calibrate`</kbd>, <kbd>`CALIBRATE`</kbd>. `Saved to project.`, <kbd>`Close`</kbd>. <!-- src: gui_builder.py:694 «2 Calibrate» ; gui_builder.py:942 «CALIBRATE» ; gui.py:2524 «Saved to project.» ; gui.py:2526 «Close» -->
2. Ensuite, plus aucun réglage jusqu'à la fin : ni <kbd>`CALIBRATE`</kbd>, ni caméra, ni lumière. <!-- src: gui_builder.py:942 «CALIBRATE» -->
3. <kbd>`Max dancers`</kbd> = 3. <kbd>`REC`</kbd>, emplacement 2. Un seul enregistrement, sans arrêt, jusqu'à la nuit noire. <!-- src: gui_builder.py:1309 «Max dancers» ; gui_builder.py:1542 «REC» -->
4. Répéter : 1 min de mur vide ; puis 4 min à trois danseurs, avec un arrêt immobile de 10 s ou plus, une entrée par le haut, un contact.
5. Nuit noire : 2 min de mur vide, <kbd>`REC`</kbd>. <!-- src: gui_builder.py:1542 «REC» -->
6. Feuille : l'heure de chaque minute de mur vide.

## 4. Le mur vide, dans chaque éclairage — emplacement 1

**Quand** — nuit noire, avant les danseurs.

1. Éclairage de jeu, mur vide, personne dans l'image : <kbd>`2 Calibrate`</kbd>, <kbd>`CALIBRATE`</kbd>. `Saved to project.`, <kbd>`Close`</kbd>. <!-- src: gui_builder.py:694 «2 Calibrate» ; gui_builder.py:942 «CALIBRATE» ; gui.py:2524 «Saved to project.» ; gui.py:2526 «Close» -->
2. Pour chaque éclairage du lieu (éclairage de jeu, projecteurs IR seuls, lumière de travail, lumières du hangar, plein feux) : l'allumer, <kbd>`REC`</kbd>, emplacement 1, 15 s, <kbd>`REC`</kbd>. Noter l'éclairage. <!-- src: gui_builder.py:1542 «REC» -->
3. Pas de <kbd>`CALIBRATE`</kbd> entre deux éclairages. <!-- src: gui_builder.py:942 «CALIBRATE» -->
4. Revenir à l'éclairage de jeu.
5. Plus tard, une lumière change : 15 s de mur vide, emplacement 1, avant de continuer.

## 5. Le contact — emplacement 3, deux danseurs, 3 à 4 min

Dans l'ordre :

1. Trois étreintes : 3 s, 5 s, 10 s, comptées par les danseurs.
2. Deux portés : un danseur porté à l'horizontale ; un danseur blotti contre l'autre.
3. Six croisements : trois où l'un est caché environ 1 s, trois où il l'est 2 à 3 s. Une fois sur deux ils traversent, une fois sur deux ils font demi-tour.
4. Une séparation : 5 s à une demi-hauteur de corps l'un de l'autre.

Feuille : chaque épisode, et qui est à gauche après.

## 6. L'immobilité — emplacements 4 et 5, deux danseurs, environ 6 min chacun

A s'immobilise 30 s, trois fois à l'endroit le plus sombre du mur, puis trois fois au centre :

1. B loin : plus de deux hauteurs de corps ;
2. B près : moins d'une hauteur de corps ;
3. B passe devant A.

À chaque arrêt, A change de posture : droit, tête en bas, recroquevillé. Emplacement 4 avec les ceintures ; emplacement 5, la même chose sans ceintures.

## 7. Les entrées par le haut et par le bas — emplacement 6, environ 6 min

1. Un danseur descend du haut sur sa corde, lentement : un tiers de hauteur de corps par seconde. Arrêt de 10 s, seules les jambes dans la zone de détection. Descente à mi-mur, sortie par le haut.
2. Le même passage deux fois : pieds en premier ; puis tête en bas ou à l'horizontale.
3. Le même danseur descend jusqu'en bas et passe sous le bord du bas. Arrêt de 10 s, à moitié sorti. Il remonte.
4. Deux danseurs : B suspendu juste sous le bord du haut. A descend à côté de B : à une demi, puis une, puis une hauteur de corps et demie de lui.

<kbd>`Max dancers`</kbd> = 1 pour 1 à 3, puis 2 pour 4. <!-- src: gui_builder.py:1309 «Max dancers» -->

Feuille, pour chaque passage : l'heure ; le premier membre dans l'image, le corps entier dans l'image, le corps sorti, dans l'ordre.

## 8. Trois danseurs et plus — emplacements 7 et 8, environ 6 min chacun

**Quand** — emplacement 7 à trois danseurs ; emplacement 8 avec tous les danseurs de la soirée, jusqu'à six, s'ils sont plus de trois.

TouchDesigner ouvert, son patch en marche.

1. Tous au mur, à plus de deux hauteurs de corps les uns des autres : 1 min.
2. Tous groupés, à moins d'une hauteur de corps : 30 s.
3. Un danseur immobile 15 s ou plus ; les autres bougent.
4. Deux sortent et reviennent : un par le haut, un par le bas.
5. Deux descendent côte à côte.
6. Un danseur tout en haut et un tout en bas, en même temps : 10 s. Puis deux côte à côte en haut : 10 s.

Feuille : chaque sortie et chaque retour (l'heure, la lettre) ; le nombre de danseurs au mur à chaque changement.

## 9. La lecture dans le noir — un projet à part, environ 15 min

**Quand** — nuit noire, après tous les autres enregistrements.

1. Lumières du hangar éteintes, aucune autre lumière. Les deux PIR130 allumés, collés à l'objectif.
2. Nouveau projet : <kbd>`New`</kbd>, nom = « noir-hangar- » + la date, <kbd>`Create`</kbd>. <!-- src: gui.py:2645 «New» ; gui.py:2725 «Create» -->
3. <kbd>`Ctrl+Shift+E`</kbd>. <kbd>`1 Rig`</kbd>, <kbd>`Input`</kbd> : l'engrenage, à droite de `Camera`. <!-- src: gui.py:424 «Ctrl+Shift+E» ; gui_builder.py:693 «1 Rig» ; gui_builder.py:1975 «Input» ; gui_builder.py:1976 «Camera» -->
4. <kbd>`IDS Gain (dB; max 30 dB = x31.6)`</kbd> : 30.0. <!-- src: gui_builder.py:2062 «IDS Gain (dB; max 30 dB = x31.6)» -->
5. <kbd>`IDS Exposure (µs)`</kbd> : 25000. Toucher un curseur arrête son réglage automatique. <!-- src: gui_builder.py:2076 «IDS Exposure (» -->
6. Photographier l'écran, les deux valeurs lisibles.
7. Mur vide : <kbd>`REC`</kbd>, emplacement 1, 15 s, <kbd>`REC`</kbd>. <!-- src: gui_builder.py:1542 «REC» -->
8. <kbd>`REC`</kbd>, emplacement 2 : un danseur immobile au centre du mur, 5 s ; puis immobile dans un coin, 5 s. <kbd>`REC`</kbd>. Noter le coin. <!-- src: gui_builder.py:1542 «REC» -->
9. <kbd>`Ctrl+Shift+E`</kbd>. Revenir au projet du tournage : son nom, <kbd>`Launch`</kbd>. <!-- src: gui.py:424 «Ctrl+Shift+E» ; gui.py:2638 «Launch» -->

## 10. À la fin

1. Ne rien supprimer ni déplacer dans les dossiers des deux projets.
2. Portable allumé et connecté : les enregistrements sont récupérés à distance.
3. Les noms des deux projets sur la première feuille. Photographier chaque feuille.

## 11. La feuille

Date · lieu · distance caméra → mur · projecteurs (modèle, nombre, distance à l'objectif) · éclairage de jeu · heure du coucher du soleil.

Tenues : A … · B … · C … · D … · E … · F …

| Empl. | Début | Éclairage | Au mur | Épisodes, dans l'ordre : heure, quoi, qui à gauche après |
|---|---|---|---|---|
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
