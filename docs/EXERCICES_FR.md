# Séance d'exercices — la façade du 08/10

<style>/* wd-gui: interface elements, docs/REDACTION_FR.md §5 */ .md-typeset kbd,kbd{font:600 .84em/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#12395e;background:#e6eff9;border:1px solid #8fb1d6;border-radius:4px;box-shadow:0 1px 0 #6f93bd;padding:0 .22em;white-space:nowrap;vertical-align:baseline}.md-typeset kbd code,kbd code{font:inherit;color:inherit;background:none;border:0;padding:0;box-shadow:none}</style>


<!--
p2 (30/11; Thomas: « éviter trop de verbiage et de redondance »; a new project per venue, docs/REDACTION_FR.md §6):
tightened; the exercise projects unchanged (exo-NN-…, built for the training). « Les vrais projets » reads « les
projets des lieux »; « Après la séance » says why the exercises are deleted before the first venue: a « New » starts
from the camera set-up and OSC address of the last project used (application/src/runtime/config_manager.py
_cb_project_blank / _last_used_project_config: the last-project pointer, else the most recently saved project).
-->

Pour Thomas et Nico, avant le 7/12 : une heure, Thomas à distance. Chaque exercice est un **projet à part**
(`exo-NN-…`) : une copie de la façade avec **une seule faute** plantée. Les projets des lieux restent intacts.
Les réponses : les pages du livret [Situations](SITUATIONS_FR.md).

## Avant (5 min)

- Le jour même, construire les exercices sur le portable (« Pour préparer », en bas).
- Nico ouvre l'icône orange **« WallDance (répétition) »** (« WallDance » est le secours). Au démarrage :
  `exo-01-normal_evening` ; ensuite, changer de projet dans la liste « Project: », en haut.
- Dans chaque exercice, l'**emplacement 1** de la barre « Recordings » est la façade (deux danseuses, 47 s en
  boucle) ; l'**emplacement 2**, le mur vide du même soir, pour Calibrate.
- **Toute la séance**, le bandeau d'état orange « a recording is playing » et le bandeau rouge « LECTURE - pas en
  direct » restent affichés : ce sont des enregistrements. Une faute rouge passe devant ; une faute orange (04, 10)
  n'apparaît qu'en fin de bandeau, « (+2: output, ...) », et dans la ligne des ids et « Check readiness ».

## Déroulé d'un exercice

1. Thomas donne le numéro ; Nico ouvre le projet et joue l'emplacement 1.
2. Nico lit l'écran : le bandeau d'état, « Dancers: », la ligne des ids, 2 Calibrate, « Check readiness ».
3. Il dit ce qui ne va pas, et ce que ça coûte en jeu.
4. Il répare seul, selon la page du livret.
5. Il rejoue l'emplacement 1 : l'écran redevient celui de l'exercice 01.

## L'ordre

| N° | Temps | Projet | Ce que Nico doit trouver, puis faire | Réponse |
|---|---|---|---|---|
| 01 | 8 min | `exo-01-normal_evening` | Rien à réparer : retenir l'écran normal (« Dancers: 2 », « D1 live \| D2 live »). | [Le soir normal](SITUATIONS_FR.md#normal_evening) |
| 02 | 3 min | `exo-02-recording_playing` | Un enregistrement joue au lieu de la caméra : LIVE. | [Un enregistrement joue](SITUATIONS_FR.md#recording_playing) |
| 03 | 6 min | `exo-03-plate_dark_other_day` | Presque plus de points, bandeau rouge : refaire l'image de fond (Calibrate sur l'emplacement 2, Save). | [Image de fond d'un autre jour](SITUATIONS_FR.md#plate_dark_other_day) |
| 04 | 4 min | `exo-04-osc_off` | « (nothing sent) », « (+2: output) » : les visuels ne reçoivent rien ; rallumer OSC. | [OSC coupé](SITUATIONS_FR.md#osc_off) |
| 05 | 5 min | `exo-05-mask_hides_dancer` | Tout vert, mais « Dancers: 1 », « D2 lost » : retirer du masque les cases où elle danse. | [Danseuse masquée](SITUATIONS_FR.md#mask_hides_dancer) |
| 06 | 5 min | `exo-06-roi_too_small` | Tout vert, mais « Dancers: 1 », « D2 lost » : zone de détection trop petite ; la retracer, Calibrate. | [Zone trop petite](SITUATIONS_FR.md#roi_too_small) |
| 07 | 3 min | `exo-07-max_dancers_low` | « Dancers: 1 » pour deux : Max dancers à 2. | [Max dancers trop bas](SITUATIONS_FR.md#max_dancers_low) |
| 08 | 5 min | `exo-08-wrong_model` | Presque rien ne le dit : le mauvais modèle ; remettre celui de la façade. | [Mauvais modèle](SITUATIONS_FR.md#wrong_model) |
| 09 | 3 min | `exo-09-enhancement_off` | Bandeau rouge « enhancement » : rallumer l'amélioration d'image. | [Amélioration éteinte](SITUATIONS_FR.md#enhancement_off) |
| 10 | 4 min | `exo-10-no_plate` | Pas d'image de fond : Calibrate sur l'emplacement 2, Save. | [Pas d'image de fond](SITUATIONS_FR.md#no_plate) |
| 11 | 3 min | `exo-11-plate_other_crop` | Image de fond d'un autre cadrage : Calibrate sur l'emplacement 2, Save. | [Autre cadrage](SITUATIONS_FR.md#plate_other_crop) |
| 12 | 3 min | `exo-12-plate_other_exposure` | Image de fond d'une autre exposition : Calibrate, Save. **Caméra branchée seulement.** | [Autre exposition](SITUATIONS_FR.md#plate_other_exposure) |
| 13 | 3 min | `exo-13-plate_other_day_same_light` | Bandeau vert, mais « Check readiness » dit « another day » : Calibrate, Save. | [Image de fond d'hier](SITUATIONS_FR.md#plate_other_day_same_light) |

**Temps court :** sauter 11, 12 et 13 (même réparation que 03). Sans caméra branchée, sauter 12 : il ne montre
rien.

Dans chaque dossier d'exercice, `EXERCICE.txt` (pour Thomas) : la faute plantée, où l'écran la montre, la
réparation en bref.

## Après la séance

- Fermer WallDance : STANDBY, puis la croix de la fenêtre.
- Effacer les exercices (« Pour préparer », dernière ligne). Sinon ils restent dans la liste des projets des deux
  icônes, et le « New » d'un lieu reprendrait le réglage de caméra d'un exercice.

## Pour préparer (Thomas, ou à distance)

Dans le dossier de « WallDance (répétition) » (`C:\WallDance\WallDance-dev`), le jour même, WallDance fermé :

```
application\.venv\Scripts\python.exe extra\exercises.py --dry-run     # ce qui sera fait
application\.venv\Scripts\python.exe extra\exercises.py                # construit les 13 projets (~2 min, ~1,1 Go)
application\.venv\Scripts\python.exe extra\exercises.py --clean        # après : les efface, rien d'autre
```

`--blind` nomme les dossiers `exo-01` … `exo-13` sans le nom de la faute ; `--list` montre ce qui est construit.
L'icône : `application\.venv\Scripts\python.exe extra\windows\make_dev_shortcut.py` (`-WhatIf` d'abord).
