# Séance d'exercices — la façade du 08/10

Pour Thomas et Nico, avant le 7/12 : une heure, Thomas à distance. Chaque exercice est un **projet à part**
(`exo-NN-…`), une copie de la façade avec **une seule faute** plantée. Les vrais projets ne sont pas touchés.
Les réponses sont les pages du livret [Situations](SITUATIONS_FR.md).

## Avant (5 min)

- Sur l'ordinateur, **le jour même**, les exercices sont construits (voir « Pour préparer » en bas).
- Nico ouvre l'icône orange **« WallDance (répétition) »**, la nouvelle version, celle du 7/12 et du 12/12
  (l'icône « WallDance » est l'ancienne, le secours). Au démarrage il choisit `exo-01-normal_evening` ;
  ensuite il change de projet dans la liste « Project: » en haut.
- Dans chaque exercice, la **case 1** de la barre « Recordings » est la façade (deux danseuses, 47 s qui
  tournent en boucle) ; la **case 2** est le mur vide du même soir, pour Calibrate.
- **Toute la séance**, la ligne orange « a recording is playing » et le bandeau rouge « LECTURE - pas en
  direct » sont là : c'est normal, on joue des prises. Il faut lire **à côté** : une faute rouge passe
  devant, mais une faute seulement orange (04, 10) n'apparaît plus qu'à la fin de la bande, « (+2: output,
  ...) » ; la ligne des ids et « Check readiness » la disent aussi.

## Un exercice, toujours pareil

1. Thomas donne le numéro ; Nico ouvre le projet et joue la case 1.
2. Nico lit l'écran : la bande du haut, « Dancers: », la ligne des ids, 2 Calibrate, « Check readiness ».
3. Il dit ce qui ne va pas, et ce que ça coûte au spectacle.
4. Il répare seul, comme le dit la page du livret.
5. Il rejoue la case 1 : l'écran doit redevenir celui de l'exercice 01.

## L'ordre

| N° | Temps | Projet | Ce que Nico doit trouver, puis faire | Réponse |
|---|---|---|---|---|
| 01 | 8 min | `exo-01-normal_evening` | Rien à réparer : retenir l'écran normal (« Dancers: 2 », « D1 live \| D2 live »). | [Le soir normal](SITUATIONS_FR.md#normal_evening) |
| 02 | 3 min | `exo-02-recording_playing` | Une prise joue au lieu de la caméra : au spectacle, LIVE. | [Une prise joue](SITUATIONS_FR.md#recording_playing) |
| 03 | 6 min | `exo-03-plate_dark_other_day` | Presque plus de points, bande rouge : refaire le mur vide (Calibrate sur la case 2, Save). | [Mur vide d'un autre jour](SITUATIONS_FR.md#plate_dark_other_day) |
| 04 | 4 min | `exo-04-osc_off` | Ids « (nothing sent) », « (+2: output) » : les visuels ne reçoivent rien ; rallumer OSC. | [OSC coupé](SITUATIONS_FR.md#osc_off) |
| 05 | 5 min | `exo-05-mask_hides_dancer` | Tout est vert mais « Dancers: 1 », « D2 lost » : enlever les cases du masque où elle danse. | [Zone masquée](SITUATIONS_FR.md#mask_hides_dancer) |
| 06 | 5 min | `exo-06-roi_too_small` | Tout est vert mais « Dancers: 1 », « D2 lost » : la zone est trop petite ; la redessiner, Calibrate. | [Zone trop petite](SITUATIONS_FR.md#roi_too_small) |
| 07 | 3 min | `exo-07-max_dancers_low` | « Dancers: 1 » pour deux : Max dancers à 2. | [Max dancers](SITUATIONS_FR.md#max_dancers_low) |
| 08 | 5 min | `exo-08-wrong_model` | Presque rien ne le dit : le mauvais modèle ; remettre celui de la façade. | [Mauvais modèle](SITUATIONS_FR.md#wrong_model) |
| 09 | 3 min | `exo-09-enhancement_off` | Bande rouge « enhancement » : rallumer l'amélioration d'image. | [Amélioration coupée](SITUATIONS_FR.md#enhancement_off) |
| 10 | 4 min | `exo-10-no_plate` | Pas d'image du mur vide : Calibrate sur la case 2, Save. | [Pas de mur vide](SITUATIONS_FR.md#no_plate) |
| 11 | 3 min | `exo-11-plate_other_crop` | Mur vide d'un autre cadrage : Calibrate sur la case 2, Save. | [Autre cadrage](SITUATIONS_FR.md#plate_other_crop) |
| 12 | 3 min | `exo-12-plate_other_exposure` | Mur vide pris à une autre exposition : Calibrate, Save. **Caméra branchée seulement.** | [Autre exposition](SITUATIONS_FR.md#plate_other_exposure) |
| 13 | 3 min | `exo-13-plate_other_day_same_light` | Bande verte, mais « Check readiness » dit « another day » : Calibrate, Save. | [Mur vide d'hier](SITUATIONS_FR.md#plate_other_day_same_light) |

**Si le temps manque :** 11, 12 et 13 se réparent comme 03 : on peut les sauter. Sans la caméra branchée, le
12 ne montre rien : le sauter.

Dans chaque dossier d'exercice, `EXERCICE.txt` dit la faute plantée (pour Thomas), où l'écran la montre et la
réparation en bref.

## Après la séance

- Quitter l'app (STANDBY, puis fermer la fenêtre).
- Effacer les exercices (« Pour préparer », dernière ligne) : sinon ils restent dans la liste des projets des
  deux icônes, jusqu'au soir du spectacle.

## Pour préparer (Thomas, ou à distance)

Dans le dossier de la version de répétition (`C:\WallDance\WallDance-dev`), le jour même, aucune app ouverte :

```
application\.venv\Scripts\python.exe extra\exercises.py --dry-run     # ce qui sera fait
application\.venv\Scripts\python.exe extra\exercises.py                # construit les 13 projets (~2 min, ~1,1 Go)
application\.venv\Scripts\python.exe extra\exercises.py --clean        # après : les efface, rien d'autre
```

`--blind` nomme les dossiers `exo-01` … `exo-13` sans le nom de la faute ; `--list` montre ce qui est construit.
L'icône : `application\.venv\Scripts\python.exe extra\windows\make_dev_shortcut.py` (`-WhatIf` d'abord).
