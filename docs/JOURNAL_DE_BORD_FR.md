# WallDance — journal de bord

<!--
Journal de bord, tenu à jour après chaque séance de travail (demande de Thomas, 26/11, hub walldance log 2026-11-26).
Règles de forme, vérifiées par tmp_analysis/r2-1126/gates/journal/run_gate.sh <racine du code> :
- Une section « ## Séance … » par séance, la plus récente en haut, avec une date dans le titre.
  Chaque séance a exactement ces cinq titres « ### », dans cet ordre :
  Où on en était · Ce qu'on a observé · Ce qu'on a fait · Ce que ça apporte · Limites et ce qui reste.
  Des sous-titres « #### » sont permis à l'intérieur.
- Chaque nombre visible a sa source dans un commentaire HTML du même bloc (paragraphe, élément de liste,
  titre, ou tableau : le commentaire dans une cellule). Forme : src: <réf> ; <réf> … avec <réf> parmi
    hub log AAAA-MM-JJ            les entrées du journal du hub à cette date
    hub note <fichier>[@<rév>]    une note du hub (projects/walldance/notes/), à la révision du hub donnée
    hub project.md[@<rév>]
    commit <sujet exact>          un commit de cordee-r2, par son sujet
  Une note du hub réécrite au fil de l'eau (le statut du montage) se cite avec @<rév> du hub.
- Le texte visible ne porte ni sha, ni nom de fichier, ni nom de fonction : ils vont dans les commentaires.
- Phrases de 35 mots au plus. « On » plutôt que « nous ». Ne pas nommer les danseurs.
- Jamais deux tirets de suite dans un commentaire HTML.
Réécriture du 29/11 au soir (Thomas : plus synthétique, plus factuel, sans redites, le vocabulaire imposé de
docs/REDACTION_FR.md §4) : une idée par puce, chaque étape réduite à son résultat ; seuls restent les chiffres
qui expliquent une décision (avant/après). Les textes de l'écran sont en code, comme dans le guide.
La « release 1 » s'appelle « la version 1 » dans le texte visible (pas d'anglais hors du code).
-->

Ce journal dit, séance par séance, ce qu'on a observé, fait et décidé dans WallDance, le logiciel qui repère les danseurs sur le mur et envoie leur position aux visuels. Il s'adresse à la compagnie, à Nico, le régisseur, et à Thomas ; le mode d'emploi est le guide de régie. La séance la plus récente est en haut, le glossaire à la fin.

## Séance des 14 et 15 décembre 2026 — les cordes comme second détecteur <!-- src: hub log 2026-12-14 ; hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->

En bref : chaque danseur est suspendu à sa corde, et le bas de la corde montre où il est. WallDance suit maintenant les cordes à côté du détecteur ; dans les duos, il retrouve plus souvent le danseur qu'il perdait. <!-- src: hub log 2026-12-14 ; hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->

### Où on en était

- La représentation du 12/12 s'est bien passée, selon Thomas. <!-- src: hub log 2026-12-14 -->
- Les cordes avaient été étudiées sur les enregistrements, hors du logiciel : chaque danseur est suspendu à la sienne, visible en infrarouge sans marqueur. <!-- src: hub log 2026-12-14 -->
- Le 14 décembre, Thomas les veut dans WallDance comme second détecteur : seulement là où elles aident, jamais à la place du détecteur. <!-- src: hub log 2026-12-14 -->

### Ce qu'on a observé

- **Les duos**, sur les prises du 8 octobre comparées au relevé fait à la main : WallDance perd souvent l'un des deux danseurs quand ils se croisent ou se suspendent côte à côte. Il envoie alors les deux points sur l'autre. <!-- src: hub log 2026-12-14 ; hub log 2026-12-15 -->
- **Les cordes seules** voient les deux danseurs 95 % du temps sur le duo qui se balance (« mur2 6 »). <!-- src: hub log 2026-12-14 ; hub log 2026-12-15 -->

### Ce qu'on a fait

- **La case `Ropes`**, dans `3 Live`, sous `Markers`. WallDance apprend seul où les cordes sont accrochées, à leur balancement, pendant les 20 à 70 premières secondes de danse. Aucun geste du régisseur. <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- WallDance suit ensuite le bas de chaque corde, environ dix fois par seconde. Sans corde visible, il n'apprend rien et ne change rien.
- **Jamais à la place du détecteur.** Quand WallDance voit moins de danseurs que `Max dancers`, il envoie un point en double. Si le bas d'une corde montre un danseur que le détecteur ne voit pas, ce point y va : chacun des deux danseurs a son point.
- **Les numéros suivent les cordes** : deux danseurs suspendus à deux cordes, que WallDance échange, retrouvent chacun le leur.
- **L'image de fond** : celle du calibrage à vide s'il y en a une ; sinon, les cordes font la leur à partir des images de la caméra.
- **Cochée par défaut**, à la demande de Thomas le 14 décembre. Le projet garde la case : un projet sauvegardé avec la case décochée la garde décochée. `Mirror` et `Rotate` font réapprendre les cordes. <!-- src: hub log 2026-12-14 ; hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- **Case décochée** : exactement les points de la version du 12/12. <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- Le guide, la fiche et la page des messages décrivent la case et sa ligne `ropes: …`.

### Ce que ça apporte

Rejoué sur la machine d'analyse avec le vrai logiciel, sur les prises du 8 octobre et la prise 6 du 8 décembre : <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->

- **Les deux danseurs couverts** : 76 % du temps au lieu de 64 sur le duo qui se balance, 79 % au lieu de 76 sur « mur 3 », 81 % au lieu de 80 sur « mur 4 ». Les autres prises : à un point près. <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- **Prise 6 du 8 décembre** : deux positions séparées 67 % du temps, au lieu de 27. <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- **La part des points posés sur un danseur** : inchangée.
- **Les changements de nom**, toutes prises : 93 au lieu de 100. Moins sur « mur 3 » (35 au lieu de 54) et sur « mur 4 » (1 au lieu de 6). <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- **Plus de changements de nom sur trois prises.** Une danseuse seule sur le mur : le point en double se pose sur le bas de sa corde, 40 à 60 px plus loin. La mesure lui compte alors un changement de nom, alors que les deux points restent sur elle. <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- Sur le duo qui se balance, la danseuse retrouvée par la corde reçoit un nom. Elle le perd quand WallDance la retrouve lui-même sous l'autre numéro.

### Limites et ce qui reste

- **Il faut des cordes qui se balancent** : deux danseurs suspendus immobiles ne leur apprennent rien (« mur2 5 »). <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- **Pendant les 20 à 70 premières secondes de danse**, les cordes s'apprennent : elles n'aident pas encore. <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- **Une danseuse seule** peut recevoir son second point près du bas de sa corde, et non sur elle.
- **Le coût**, sur la machine d'analyse (4 cœurs, 2012) : 3 ms de plus par image, 43,5 ms au lieu de 40,5 en médiane. Le temps sous lequel passent 95 % des images augmente de 7 ms. <!-- src: hub log 2026-12-15 ; commit ropes: fewer name changes in the fusion, half the rope finder's steady CPU -->
- À vérifier sur le portable du spectacle, à côté de TouchDesigner, pendant la séance avec Nico.

## Séance du 11 décembre 2026 — les prises du 8 décembre, la sauvegarde seule, les réglages du 12/12 <!-- src: hub log 2026-12-11 ; hub log 2026-12-08 ; commit walldance: the project saves itself after a change, and after a Calibrate ; commit walldance: Markers, the point state over OSC and remote control in RUN are on by default -->

En bref : les prises du 8 décembre, rejouées, donnent le bon nombre de points environ 95 % du temps. La version du 12/12 sauvegarde seule chaque réglage et suit par défaut la bande réfléchissante du costume. <!-- src: hub log 2026-12-11 ; commit walldance: Markers, the point state over OSC and remote control in RUN are on by default -->

### Où on en était

- Le 8 décembre, Nico a monté la soirée seul, comme un nouveau lieu, sur la copie de test du portable. Deux danseuses ont été enregistrées. <!-- src: hub log 2026-12-08 -->
- Un calibrage du soir est resté non sauvegardé jusqu'à une sauvegarde faite à distance. <!-- src: hub log 2026-12-08 -->
- L'assistance à distance a attendu que Nico coche `Allow remote control during RUN` avant de pouvoir agir en jeu. <!-- src: hub log 2026-12-08 -->

### Ce qu'on a observé

- **Le nombre de points** : juste environ 95 % du temps, sur l'ensemble des prises avec danseuses. <!-- src: hub log 2026-12-11 -->
- **La caméra** : 20 images par seconde, aucun gel. <!-- src: hub log 2026-12-08 ; hub log 2026-12-11 -->
- **La bande réfléchissante du costume** porte 50 à 90 % des points. Un projet créé par `New` partait pourtant avec `Markers` décoché. <!-- src: commit walldance: Markers, the point state over OSC and remote control in RUN are on by default -->
- **Deux danseuses proches**, à environ 25 px l'une de l'autre, se fondent en un seul point, jusqu'à 20 s. <!-- src: hub log 2026-12-11 -->
- **Un point maintenu** arrivait à TouchDesigner comme un point vu : 60 % des points en trop des prises 6 et 8. <!-- src: commit walldance: Markers, the point state over OSC and remote control in RUN are on by default -->
- **Le point tremble** encore un peu, surtout quand il passe du corps, vu par le détecteur, à la bande réfléchissante. <!-- src: hub log 2026-12-11 -->

### Ce qu'on a fait

- **La sauvegarde seule** : chaque réglage est sauvegardé 3 s après le dernier changement, au plus 30 s après le premier. En haut, à côté de la disquette : `saved …`, `saving...` ou `NOT saved` en rouge. <!-- src: commit walldance: the project saves itself after a change, and after a Calibrate -->
- **Un calibrage à vide réussi se sauvegarde seul** : la carte dit `Saved to project.`, puis `Close`. Le bouton `Keep this session only` disparaît ; le retour en arrière passe par `Config version`. <!-- src: commit walldance: the project saves itself after a change, and after a Calibrate -->
- **Attendent une confirmation** : `Use it`, sauvegardé après 10 s de `RUN` avec `FPS:` hors du rouge ; la taille des danseurs que WallDance change seul. `Ctrl+S` sauvegarde tout. <!-- src: commit walldance: the project saves itself after a change, and after a Calibrate -->
- **Par défaut** : `Markers` coché ; l'état de chaque point envoyé sur une nouvelle adresse OSC, `/walldance/dancer/state` ; `Allow remote control during RUN` coché au lancement. Les messages OSC existants ne changent pas. <!-- src: commit walldance: Markers, the point state over OSC and remote control in RUN are on by default -->
- **`Stability` à 1.25** dans le projet du spectacle. Mesuré sur les prises du 8 décembre : le tremblement fin divisé par deux, pour environ 15 ms de retard. <!-- src: hub log 2026-12-11 -->
- La check-list du 12/12, la fiche, le guide et la page des messages décrivent cette version. <!-- src: hub log 2026-12-11 -->

### Ce que ça apporte

- Une relance ne perd plus un calibrage ni un réglage oublié.
- TouchDesigner peut distinguer un point maintenu d'un point vu, et l'estomper.
- L'assistance à distance peut agir en jeu sans attendre une case cochée ; Nico peut la décocher.

### Limites et ce qui reste

- Deux danseuses très proches peuvent encore se fondre en un seul point.
- Au-dessus de 2, `Stability` fait traîner le point derrière les gestes rapides. <!-- src: hub log 2026-12-11 -->
- Un projet sauvegardé avec `Markers` décoché le garde décoché : la case se vérifie chaque soir.

## Séance des 7 et 8 décembre 2026 — la répétition, les gels de la caméra, la check-list du 12/12 <!-- src: hub log 2026-12-08 ; hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->

En bref : la répétition du 7 décembre montre que les gels venaient du lien de la caméra, et que la bande réfléchissante du costume est le signal le plus fort de l'image. Le lendemain, la limite de débit corrige les gels ; les vidéos de la répétition, rejouées, fixent les réglages du 12/12. <!-- src: hub log 2026-12-08 -->

### Où on en était

- Le montage de répétition tournait dans la copie de test du portable. Le 7 décembre, de 18 h 10 à 20 h 35, première répétition avec une danseuse sur la façade. <!-- src: hub log 2026-12-08 -->

### Ce qu'on a observé

- **Les gels** : 994 arrêts de la caméra en 2 h 25, de 1,67 s chacun. Elle tournait à son propre débit, 162 MB/s ; la limite de 124 MB/s mesurée au banc n'était pas appliquée. <!-- src: hub log 2026-12-08 -->
- **La danseuse mesure 60 à 90 px** à l'image, en costume ample. Le détecteur de corps l'a vue sur 2 à 12 % des images ; le suivi par le mouvement a porté le point. <!-- src: hub log 2026-12-08 -->
- **La bande réfléchissante du costume** est saturée sous le projecteur IR : c'est le signal le plus fort de l'image. <!-- src: hub log 2026-12-08 -->
- **Les réglages du soir** : la zone du 8 octobre, aux deux tiers de ciel, d'où l'exposition et le gain au maximum. La taille restée à 150, pour environ 70. <!-- src: hub log 2026-12-08 -->
- L'amélioration d'image était coupée : sa ligne rouge a tenu le bandeau d'état rouge toute la soirée et caché `camera stalls`. TouchDesigner n'écoutait pas avant 19 h 22 environ. <!-- src: hub log 2026-12-08 ; hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->

### Ce qu'on a fait

- **La limite de 124 MB/s** est sauvegardée dans les 18 projets du portable, et devient la valeur par défaut de la copie de test. Tests verts sur le portable et sur le banc. <!-- src: hub log 2026-12-08 -->
- **Les six vidéos avec danseuse, rejouées**, un seul changement à la fois. Pour chacune : le point sur elle une fois trouvé, puis le plus long trou. <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->
  - réglages du 7 décembre : 97,2 %, 143 images (environ 10 s). <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->
  - même zone, plus `Use it` (1920 × 1056) : 99,0 %, 41 images (environ 3 s). <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->
  - amélioration d'image allumée : sans effet sur le point. <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->
  - `Max dancers` à 2 avec une seule danseuse : aucun point en trop. <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->
  - taille à 75 px : jusqu'à 53 s sans point. Zone retracée sur la seule façade : pas mieux. <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->
- **Les réglages du 12/12** : le projet et la zone du 7 décembre, `Use it`, l'amélioration d'image allumée et sauvegardée dans le projet, pas de calibrage danseur. <!-- src: hub log 2026-12-08 -->
- **La check-list du 12/12**, sur ce site, dans l'ordre des onglets de l'écran. <!-- src: hub log 2026-12-08 -->

### Ce que ça apporte

- Les gels du 7 décembre ont leur cause et leur réglage, sauvegardé dans chaque projet du portable. <!-- src: hub log 2026-12-08 -->
- Le bandeau d'état peut de nouveau montrer `camera stalls`, la seule ligne à surveiller en jeu. <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->

### Limites et ce qui reste

- Les vidéos rejouées mesurent le point par rapport à la bande réfléchissante, pas au corps entier.
- `Use it` coûte 51,5 ms par image, mesurées le 26 novembre à côté de TouchDesigner. Le patch du 12/12 peut peser plus : `FPS:` rouge, et on relance sans sauvegarder. <!-- src: hub note 2026-12-08-t-075-card-and-sweep.md@2e1d307e6 -->
- En cours : un détecteur de la bande réfléchissante. Il ne sera installé avant le 12/12 que s'il passe ses épreuves et que Thomas le décide. <!-- src: hub log 2026-12-08 -->

## Séance du 28 au 30 novembre 2026 — le conseil et son bouton, l'image ajustée à la zone, les mesures sur le portable <!-- src: hub log 2026-11-28 ; hub log 2026-11-29 ; hub log 2026-11-30 -->

En bref : l'essai automatique devient un conseil, puis reçoit un bouton pour l'appliquer, gardé pour un soir de représentation. Le détecteur reçoit une image à la forme de la zone. Le 30 novembre, le portable enfin libre, tout est mesuré à côté de TouchDesigner : tout tient le minimum de 15 images par seconde. <!-- src: hub log 2026-11-28 ; hub log 2026-11-29 ; hub log 2026-11-30 -->

### Où on en était

- Le montage de répétition était complet ; le portable ne répondait plus depuis le 27 novembre. <!-- src: hub log 2026-11-28 -->
- L'essai automatique était ouvert aux répétitions en `Auto: suggest`, éteint par défaut. Il devait encore être mesuré sur le portable, à côté de TouchDesigner. <!-- src: hub log 2026-11-28 ; commit feat(swipe): the automatic swipe's « suggest » is released for rehearsals [P6] -->
- Les documents de Nico supposaient qu'il pouvait appeler Thomas. Le 12 décembre, il sera seul. <!-- src: hub log 2026-11-28 -->

### Ce qu'on a observé

- **Sur les vidéos de la façade, la meilleure image pour le détecteur reste un rectangle de 1920 × 1056** : un danseur trouvé sur 91,7 % des images. <!-- src: hub log 2026-11-29 -->
- Le carré de 1536 fait 1,2 à 1,3 point de moins. Le carré de 1920 est moins bon, et 42 % plus lent. <!-- src: hub log 2026-11-29 -->
- **Un logiciel de vidéo par IA occupait la carte graphique du portable**, du 29 novembre à 8 h 15 au 30 novembre à 7 h 33. Resté ouvert, il a gardé sa mémoire jusqu'à 8 h 47. <!-- src: hub log 2026-11-29 ; hub log 2026-11-30 -->
- **Le temps d'une image en jeu, à côté de TouchDesigner**, 95 % des images en dessous. Le minimum de 15 images par seconde laisse 66,7 ms par image. <!-- src: hub log 2026-11-30 -->
- Premier passage, le 30 novembre à 7 h 34, le logiciel de vidéo ouvert mais inactif : « l » à 1920 × 1056, 33,9 à 34,8 ms ; « x », 46,0 à 46,6 ms. <!-- src: hub log 2026-11-30 -->
- Le carré de 1536 d'un nouveau projet coûte autant que le rectangle de la façade : 33,5 ms. <!-- src: hub log 2026-11-30 -->
- Logiciel de vidéo fermé, pendant les deux essais automatiques sur le réglage de la façade : 49,0 ms, et 31,8 ms en dehors. <!-- src: hub log 2026-11-30 -->
- Le moteur dynamique, « l » à 1920 × 1056 : 32,1 ms, contre 29,9 avec le moteur d'une seule taille, soit 8 % de plus. Toutes les mesures restent sous le minimum. <!-- src: hub log 2026-11-30 -->
- Les deux essais automatiques ne se sont jamais retirés, et concluent « garder l ». Le rapport mesuré entre « x » et « l » est de 1,07 ; le conseil compte 1,7, il est donc prudent. <!-- src: hub log 2026-11-30 -->
- **Le passage caméra** (30 novembre) : la caméra s'ouvre. Le calibrage danseur est refusé avant le calibrage à vide ; le calibrage s'arrête sur un objet, puis passe une fois l'objet masqué. <!-- src: hub log 2026-11-30 -->
- En `RUN` pendant 4 minutes, les points envoyés correspondent au relevé du suivi à chacun des 24 relevés, sans défaut USB. <!-- src: hub log 2026-11-30 -->
- La ligne sous la zone propose une image de 1920 × 1344, servie par le moteur dynamique du portable ; elle est cachée en `RUN`. <!-- src: hub log 2026-11-30 -->
- **Un défaut trouvé là** : sur l'image de fond d'un autre mur, la ligne `auto swipe` du contrôle conseillait 10 s en `STANDBY`, qui ne chargent rien. Corrigé le jour même : elle dit d'attendre le calibrage. <!-- src: hub log 2026-11-30 ; commit readiness: the « auto swipe » row says its second model waits for CALIBRATE on wrong references [P7] -->

### Ce qu'on a fait

#### 28 novembre : l'essai automatique devient un conseil ; les documents pour Nico seul <!-- src: hub log 2026-11-28 -->

- **`Auto: suggest` devient le choix par défaut.** Une suggestion n'est qu'un conseil : rien ne change sans le régisseur.
- Le conseil peut nommer un modèle plus lent s'il tient 15 images par seconde. Son deuxième modèle ne se charge qu'après 10 s en `STANDBY`, ou sur un mur vide. <!-- src: hub log 2026-11-28 -->
- **La fiche et le guide réécrits pour un régisseur seul** : chaque consigne finit par un geste de Nico, jamais par un appel. Le secours est décrit pas à pas.
- **Le livret « Situations »** : une page par situation vérifiée, avec l'écran en défaut, la cause, le geste et l'écran réparé.
- **Les exercices** : 13 exercices pour une heure d'entraînement, chacun un projet avec une seule erreur à trouver. <!-- src: hub log 2026-11-28 -->
- **L'icône « WallDance (répétition) »** ouvre la copie de test, à côté de l'icône « WallDance », le secours, inchangée.
- Les documents deviennent aussi un petit site web.

#### 29 novembre : le portable répond ; l'image ajustée à la zone <!-- src: hub log 2026-11-29 -->

- **Un point maintenu s'arrête 30 s après la dernière vraie détection du corps**, par défaut. Dans la pièce vide du 27 novembre, le point de 59,8 s aurait fini environ 22 s plus tôt. <!-- src: commit feat(ids): a held point ends 30 s after its last fresh skeleton or belt frame, on by default [F4d] -->
- Sur les quatre longues vidéos de la façade, les points envoyés restent les mêmes, image par image.
- **Le portable répond le 29 au matin.** À 11 h 22, la copie de test reçoit le montage ; le secours ne bouge pas. <!-- src: hub log 2026-11-29 -->
- **Le livret reçoit ses images** : 44 vraies, et 5 cadres là où aucune vidéo ne montre le défaut. <!-- src: hub log 2026-11-29 -->
- **L'image ajustée à la zone** : WallDance propose une image de la forme de la zone. Le régisseur l'accepte avec `Use it`, en `STANDBY` seulement ; rien ne change seul.
- **Un moteur dynamique par modèle** : un seul fichier sert toutes les tailles d'image, avec les mêmes détections. Thomas le choisit pour le 7 décembre, si ses tests passent. <!-- src: hub log 2026-11-29 -->
- **Un nouveau projet part sur « l », en carré de 1536.** Un projet enregistré garde son réglage. <!-- src: hub log 2026-11-29 -->
- Une relecture à l'aveugle demande des corrections : un moteur dynamique en échec finissait sur un moteur lent sous une ligne verte, et une ligne demandait au régisseur de construire un moteur. Tout est corrigé.
- À 19 h 54, la copie de test reçoit ce montage : 2 745 tests réussis sur le portable, aucun échec. <!-- src: hub log 2026-11-29 -->

#### Soir du 29 et nuit du 29 au 30 novembre : un bouton pour appliquer le conseil, gardé <!-- src: hub log 2026-11-29 ; hub log 2026-11-30 -->

- **Thomas, le 29 au soir** : « i want advice + apply button ! ». Le conseil garde ses mots ; à côté, `Apply` et `Dismiss`. <!-- src: hub log 2026-11-29 -->
- Même taille d'image : le changement se fait entre deux images, même en `RUN`. Autre taille : en `STANDBY` seulement.
- **Une relecture à l'aveugle trouve un défaut bloquant** : appliquer un modèle plus lent pouvait passer sous 15 images par seconde en jeu. Rien ne le surveillait, et une sauvegarde le gardait. <!-- src: hub log 2026-11-29 -->
- **Le choix de Thomas : vérifier au clic, et pouvoir revenir.** Au clic, le temps d'une image est recalculé sur les 3 dernières secondes ; trop lent, `Apply` est refusé. <!-- src: hub log 2026-11-29 -->
- Après le changement, WallDance surveille 10 s d'images en jeu. Trop lentes : il revient seul au modèle d'avant, resté chargé, sans rien sauvegarder. <!-- src: hub log 2026-11-29 -->
- Le bouton porte le nom du réglage pour lequel il a été dessiné ; un conseil que les essais ne confirment plus est retiré.
- Une seconde relecture de cette garde : cinq défauts corrigés. Après un retour, le modèle lent est mis de côté : pas de va-et-vient.
- **Sur le portable, le 29 à 23 h 30, un défaut propre à Windows** : son horloge avance par pas de 15,6 ms. Une sauvegarde juste avant le clic passait pour une sauvegarde après ; WallDance compte maintenant les sauvegardes. <!-- src: hub log 2026-11-29 -->
- Vers minuit, la copie de test reçoit ce montage : 2 809 tests réussis, aucun échec. <!-- src: hub log 2026-11-30 -->

#### 30 novembre : les mesures sur le portable, les documents <!-- src: hub log 2026-11-30 -->

- À 8 h 47, à la demande de Thomas, le logiciel de vidéo est fermé ; il ne produisait rien. <!-- src: hub log 2026-11-30 -->
- **Les deux moteurs dynamiques sont construits sur le portable** : « l » en 68 s, « x » en 77 s ; les moteurs déjà là ne bougent pas. <!-- src: hub log 2026-11-30 -->
- Avec la carte graphique libre, 2 814 tests réussis, aucun échec. Puis les mesures à côté de TouchDesigner et le passage caméra (plus haut). <!-- src: hub log 2026-11-30 -->
- **Les documents réécrits**, à la demande de Thomas : plus courts, un seul style, les boutons dessinés comme des boutons. <!-- src: hub log 2026-11-30 -->
- Le guide devient plus de cinq fois plus court ; chaque message a sa ligne dans une page à part, « Messages ». <!-- src: hub log 2026-11-30 -->
- À la demande de Thomas, l'ancien raccourci de la copie de test quitte le bureau du portable. Restent les deux icônes des documents. <!-- src: hub log 2026-11-30 -->

### Ce que ça apporte

- Le conseil de l'essai automatique s'applique d'un clic, même seul en régie. WallDance vérifie au clic, surveille après, et revient seul si les images ralentissent.
- Le détecteur reçoit une image à la forme de la zone, dans chaque lieu, sans construire de moteur sur place.
- À côté de TouchDesigner, le portable tient le minimum de 15 images par seconde, essais automatiques compris. <!-- src: hub log 2026-11-30 -->
- Un point resté sur un mur vide s'arrête plus tôt.
- Nico a une fiche, un guide, une page des messages, un livret illustré et une heure d'exercices, écrits pour un régisseur seul.

### Limites et ce qui reste

- **Pas mesuré : les essais automatiques avec « x » en jeu.** Ce passage a été annulé deux fois : le logiciel de vidéo s'est rouvert un moment, puis quelqu'un a lancé la copie de test depuis le bureau. <!-- src: hub log 2026-11-30 -->
- **Aucune mesure devant une vraie façade** avant la répétition du 7 décembre. <!-- src: hub log 2026-11-30 -->
- **Le logiciel de vidéo par IA** remplissait la carte graphique du portable. Ouvert à côté de WallDance et de TouchDesigner un soir de représentation, il serait un risque : à voir entre Thomas et la compagnie. <!-- src: hub log 2026-11-29 -->
- **`Auto: switch`**, où WallDance changerait de modèle seul, reste fermé. <!-- src: hub log 2026-11-29 -->
- **Une piste de détecteur** (YOLO-World) trouve le danseur sur 96,5 à 96,7 % des images de la façade, contre 92,2 %. Rien ne change avant le 12 décembre. <!-- src: hub log 2026-11-28 -->
- **Reste avant la répétition** : les blancs de la fiche et du guide, que seul Thomas peut remplir, et la date de la séance d'exercices. <!-- src: hub log 2026-11-28 -->

## Séance du 25 au 27 novembre 2026 — la contre-analyse, la version 1 et le montage de répétition <!-- src: hub log 2026-11-25 ; hub log 2026-11-26 ; hub note 2026-11-26-rehearsal-build-status.md@05f992706 -->

En bref : relue de près, la répétition sur façade du 8 octobre montre un détecteur qui ne voit les danseurs qu'une fois sur deux. La première cause est corrigée dans la nuit du 25 au 26. Le montage de répétition est complet le 27 novembre ; essayé sur le portable devant la vraie caméra, il montre sept défauts, corrigés le jour même. La cause des arrêts de caméra est trouvée. <!-- src: hub log 2026-11-25 ; hub log 2026-11-26 ; hub note 2026-11-27-camera-stalls-addendum.md ; hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->

### Où on en était

- Le portable faisait toujours tourner la version du 8 octobre. <!-- src: hub log 2026-11-25 -->
- Le 18 novembre, Thomas avait adopté le « Plan Cordée », issu d'un audit du code ; aucune ligne de code n'avait changé depuis. <!-- src: hub log 2026-11-18 -->
- Les vidéos de la répétition sur façade du 8 octobre, restées sur le portable, n'avaient jamais été analysées. <!-- src: hub log 2026-11-18 ; hub log 2026-11-25 -->
- Le 25 novembre, Nico a allumé le portable : les vidéos ont été copiées à distance sur la machine d'analyse de Thomas. <!-- src: hub log 2026-11-25 -->

### Ce qu'on a observé

#### Sur les vidéos du 8 octobre, relues le 25 novembre <!-- src: hub log 2026-11-25 -->

- **La soirée** : 13 enregistrements, 59 minutes, de 18 h 39 à 22 h 24. Les danseurs sont suspendus à des cordes depuis le toit ; un seul projecteur IR dessine un ovale de lumière au milieu du mur. <!-- src: hub log 2026-11-25 -->
- **Le détecteur voit les danseurs à moitié.** La nuit, il trouve un danseur sur 55 % des images où il est sur le mur (92 % sur le seul enregistrement de jour). Avec deux danseurs, il voit les deux sur 11 à 37 % des images. <!-- src: hub log 2026-11-25 -->
- **Première cause : une image trop petite.** La zone de détection, haute et étroite, était mise dans un carré complété de vide : 45 % de l'image du détecteur. Un danseur haut de 110 pixels lui arrivait à 80. <!-- src: hub note 2026-11-25-rehearsal-0810-counter-analysis.md -->
- Avec une image plus grande, le même détecteur passe de 61 % à 81 % des images, et à 91 % si l'on coupe la zone en deux. <!-- src: hub log 2026-11-25 -->
- **Deuxième cause : un calibrage trompé.** Lancé avec quelqu'un sur le mur, il a vu une personne à chaque essai et a réduit l'amélioration d'image à presque rien. <!-- src: hub note 2026-11-25-rehearsal-0810-counter-analysis.md -->
- L'amélioration d'image vaut 18 points de détection ; le contact entre danseurs en coûte 19, l'ovale brûlé 10. <!-- src: hub log 2026-11-25 -->
- **L'ovale est « brûlé »** : environ 16 % du mur est blanc pur, là où les danseurs travaillent ; un costume clair y devient blanc sur blanc. Le calibrage expose le mur dans son ensemble, sans regarder ses parties claires. <!-- src: hub note 2026-11-25-rehearsal-0810-counter-analysis.md ; hub log 2026-11-25 -->
- **Les points envoyés aux visuels.** La nuit, un point suit le danseur sur 68 à 92 % de ses images selon l'enregistrement ; de 2 à 13 % des points ne sont sur personne. Le plus long trou sans point va de 5 à 63 secondes. <!-- src: hub log 2026-11-25 -->
- Deux points ne font pas deux danseurs suivis : sur un enregistrement, deux points partent sur 94 % des images, mais sont sur les deux danseurs sur 50 % seulement. <!-- src: hub log 2026-11-25 -->
- **Le suivi comble la moitié des manques du détecteur.** Il ne perd un danseur bien détecté que sur 0 à 10 % des images. Ses défauts viennent des points maintenus sans preuve : des points sur personne, puis de longs trous. <!-- src: hub note 2026-11-25-setup-and-detection-roadmap.md -->
- **La caméra est aveugle 11,5 % du temps** : 243 arrêts d'environ 1,7 seconde, un toutes les 15 secondes en moyenne. Leur cause est encore inconnue. <!-- src: hub log 2026-11-25 -->
- **La comparaison à l'image de fond peut voir tout le monde.** Avec une règle qui tient compte des zones blanches, elle trouve le danseur sur 99,7 à 100 % des images, dans cinq des six enregistrements concernés. <!-- src: hub log 2026-11-25 -->
- **Les « blocages » signalés depuis octobre** sont presque tous des mises en veille du portable, capot fermé avec WallDance ouvert. <!-- src: hub log 2026-11-25 -->

### Ce qu'on a fait

#### 25 novembre : la contre-analyse et la feuille de route <!-- src: hub log 2026-11-25 -->

- Deux analyses indépendantes concordent. La seconde, la « contre-analyse », faite par un autre modèle d'IA, a repassé les 13 enregistrements image par image, sans se fier au détecteur. <!-- src: hub log 2026-11-25 -->
- **Thomas adopte sa feuille de route** : d'abord de meilleures images pour le détecteur, puis réparer le calibrage et la comparaison à l'image de fond, puis guider le régisseur. La refonte du suivi vient après. <!-- src: hub log 2026-11-25 -->
- **Les objectifs** : le détecteur voit un danseur sur au moins 85 % de ses images. Chaque danseur a un point au moins 95 % du temps, jamais plus de 1 seconde sans point. Au plus 2 % de points sur personne. <!-- src: hub note 2026-11-25-setup-and-detection-roadmap.md -->
- **Deux décisions de Thomas** : le portable garde au moins 15 images par seconde environ, en laissant de la place à TouchDesigner. WallDance peut demander de déplacer le projecteur IR. <!-- src: hub log 2026-11-25 -->

#### Nuit du 25 au 26 novembre : la version 1 <!-- src: hub log 2026-11-25 ; hub log 2026-11-26 -->

Une session de travail a tourné seule, la nuit ; chaque morceau n'a été gardé que si son test chiffré passait. Le résultat, la version 1, est la première étape de la feuille de route. <!-- src: hub log 2026-11-26 ; hub note 2026-11-26-night-session-wrap.md -->

- **Le détecteur reçoit la zone dans sa vraie forme**, un rectangle, et non plus un carré à moitié vide. Sur les quatre longs enregistrements à deux danseurs : <!-- src: hub log 2026-11-26 -->

| Image donnée au détecteur | Danseur trouvé, part de ses images <!-- src: hub note 2026-11-26-night-session-wrap.md --> |
|---|---|
| Avant : un carré, le gros modèle (« x ») | 50,9 % |
| Grand rectangle, même modèle | 83,3 % |
| Grand rectangle, modèle plus léger (« l ») | 91,0 % |

- **Le portable suit la cadence** : TouchDesigner ouvert, une image est traitée en 35,1 millisecondes au plus dans 95 % des cas, pour une limite de 55. La carte graphique n'a pas dépassé 67 °C. <!-- src: hub note 2026-11-26-night-session-wrap.md -->
- **La comparaison à l'image de fond est réparée** : elle voit quelqu'un sous chacune des 6 263 détections sûres des enregistrements sous l'ovale, et rien sur le mur vide. <!-- src: hub log 2026-11-26 -->
- **Des garde-fous** : les réglages posés par le calibrage passent en mode expert ; une image de fond prise à une autre exposition est refusée. <!-- src: hub log 2026-11-26 -->
- **Le modèle devient un réglage du projet** : le léger gagne sur la façade mais perd sur 10 des 13 scènes d'essai (hangar, murs texturés, extérieur de nuit). <!-- src: hub log 2026-11-26 -->
- **Décision de Thomas, 26 novembre** : la version 1 est acceptée sans le filtre des fausses détections. Il n'apportait presque rien : 0,0222 fausse détection par image, pour un objectif de 0,02. <!-- src: hub log 2026-11-26 -->

#### 26 novembre : cap sur la représentation du 12 décembre <!-- src: hub log 2026-11-26 -->

- **Les dates** : répétition les 7 et 8 décembre, menée par Nico, Thomas joignable par téléphone seulement. Représentation le 12 décembre : Nico seul, Thomas hors réseau, connexion 4G. <!-- src: hub log 2026-11-26 -->
- **Le calendrier visé** : montage complet le 1er décembre, installé sur le portable le 2 ; après la répétition, des corrections seulement. Thomas publie la version de la représentation les 9 et 10 ; elle est gelée le 11. <!-- src: hub note 2026-11-25-setup-and-detection-roadmap.md -->
- Une séance devant un vrai mur, prévue le 4 décembre, reste à définir : aucune vraie situation de répétition n'est possible avant le 7. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@e577566b9 -->
- **La méthode** : de petites pièces, chacune construite par un agent d'IA puis intégrée par une session qui coordonne. Une pièce n'entre que si son test passe ; rien n'entre dans la version de la représentation sans Thomas.

#### 26 novembre : les premières pièces du montage de répétition <!-- src: hub note 2026-11-26-rehearsal-build-status.md@e577566b9 -->

- **Plus de touche accidentelle** : taper du texte ne déclenche plus les raccourcis d'une lettre. Le bandeau `LECTURE - pas en direct` s'affiche quand WallDance lit un enregistrement au lieu de la caméra. <!-- src: commit feat(operator): no shortcut while typing, one RUN/STANDBY, a playback banner [A4] -->
- **Une relance remet la représentation en place** : chaque projet relit sa propre image de fond ; celle en cours est enregistrée chaque minute et relue au démarrage. <!-- src: hub log 2026-11-18 ; commit feat(restart): a restart restores the show: the project's own plate, the live plate saved every minute [A2] -->
- **Un verdict sur la lumière** : WallDance compare la partie la plus claire de la zone à la plus sombre. Au-delà de 4 fois, la ligne `Wall light` passe au rouge et dit quoi faire du projecteur IR. <!-- src: commit feat(readiness): a light verdict from the plate, with one instruction [X2] -->
- **Le calibrage vérifie d'abord que le mur est vide** ; sinon il s'arrête, dit où et remet tout comme avant. Rejoué sur un enregistrement du 8 octobre, il s'arrête au bout de 11 images. <!-- src: commit feat(calibrate): emptiness first, and a cancelled Calibrate puts things back [X3+A6] ; hub log 2026-11-25 -->
- **Le contrôle se lance seul**, au démarrage et après chaque calibrage. Une ligne non vérifiée s'affiche `NOT CHECKED`, jamais en vert ; `READY` n'apparaît que si tout est bon. <!-- src: commit feat(readiness): the check runs at start and after Calibrate, three setup rows, never « skip » as green [H3] -->
- **Le bandeau d'état** porte, en jeu, une seule ligne : le pire problème du moment et sa consigne. Il passe au rouge si une forme reste plus de 3 secondes sans point. <!-- src: commit feat(health): one health line during RUN, the worst state wins [H2] -->
- **L'assistance à distance** : depuis l'ordinateur de Thomas, un relevé toutes les 30 secondes (état, alertes, petite image), pensé pour une 4G lente. Un message de Thomas reste à l'écran jusqu'à ce que Nico clique `J'ai lu`. <!-- src: commit feat(remote): wdwatch, the watch tool for remote support, and a live hit rate [S1a] ; commit feat(remote): the support line, a message on screen until the technician acknowledges it [S1b] -->
- Essai sur le portable le 26 : 10 minutes, 21 relevés, aucun raté. <!-- src: commit fix(wdremote): run and pytest pass through only as the subcommand [S1] ; hub note 2026-11-26-rehearsal-build-status.md@e577566b9 -->
- **L'exposition protège l'ovale** : le calibrage règle la caméra sur les parties les plus claires de la zone. Sur un mur de synthèse, 5,3 % de la zone partait au blanc avec l'ancienne règle, 0 % avec la nouvelle. <!-- src: commit feat(calibrate): the exposure servo protects the highlights of the zone [X1] -->
- **L'image de fond n'absorbe plus un danseur immobile** : sur une immobilité réelle de 35 secondes, 84,5 % du corps y disparaissait ; 0 % maintenant. L'alerte `plate stale` reste affichée jusqu'à une nouvelle image de fond. <!-- src: commit feat(foreground): the plate is honest: « plate stale » stays, a still dancer is not absorbed [F2] -->
- **La fiche de Nico** est commencée : deux pages en français, complétées le 1er décembre, relues par Thomas le 4. <!-- src: commit docs(fiche): the technician's sheet in French, the skeleton [S2] -->
- **Sur le portable**, la copie de test (DEV) reçoit le montage ; le secours ne bouge pas. Les tests du logiciel y passent : 1 238 réussis, aucun échec. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@e577566b9 ; commit fix(wdremote): run and pytest pass through only as the subcommand [S1] -->

#### Soir du 26 et nuit du 26 au 27 novembre <!-- src: hub note 2026-11-26-rehearsal-build-status.md@05f992706 ; hub note 2026-11-26-rehearsal-build-status.md@f89e7065b ; hub note 2026-11-27-camera-stalls-addendum.md ; hub note 2026-11-26-rehearsal-build-status.md@15eda96ad -->

- **L'essai d'autres réglages (`Try other settings`), d'abord refusé.** L'après-midi, une relecture indépendante conclut « pas en l'état » : `Apply` rechargeait le modèle en jeu, et l'essai désignait un réglage moins bon sur 13,9 % des essais. <!-- src: hub log 2026-11-26 -->
- Il entre le soir même, après deux relectures et 8 défauts corrigés, comme conseil : le réglage choisi ne s'applique qu'en `STANDBY`. Un essai prend environ 19 secondes sur le portable. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@05f992706 ; commit feat(operator): no shortcut while typing, one RUN/STANDBY, a playback banner [A4] -->
- **L'image de fond sous surveillance**, règle fixée par Thomas le 26. Au chargement et en jeu, WallDance la compare à ce que voit la caméra et dit si la caméra a bougé ou si c'est un autre mur. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@05f992706 -->
- Test indépendant : 55 cas justes sur 55. WallDance alerte, mais ne reprend jamais l'image de fond lui-même sans l'accord de Thomas. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@05f992706 -->
- **Les arrêts de caméra : la cause trouvée.** À chaque arrêt, le transfert d'une image par le câble USB casse ; le pilote met 1,65 à 1,72 seconde à le réparer. <!-- src: hub note 2026-11-27-camera-stalls-addendum.md -->
- Mesuré côte à côte sur un bureau, 6 minutes chaque fois : caméra seule, 0 arrêt ; WallDance en `RUN`, 39 ; en `STANDBY`, 0. Les arrêts viennent de WallDance, et non du câble ou du lieu. <!-- src: hub note 2026-11-27-camera-stalls-addendum.md ; commit feat(operator): no shortcut while typing, one RUN/STANDBY, a playback banner [A4] -->
- Ralentir le lien de la caméra de 162 à 124 Mo/s les supprime : 0 arrêt contre 46 en alternant. Ce réglage du projet est éteint par défaut. <!-- src: hub note 2026-11-27-camera-stalls-addendum.md ; hub note 2026-11-26-rehearsal-build-status.md@05f992706 -->
- Quand les arrêts deviennent fréquents, la consigne est : entre deux pièces, rebrancher à fond le câble USB aux deux bouts, puis essayer l'autre câble. <!-- src: commit fix(camera): a torn picture is no longer published; the link's throughput limit as a project key; the stall instruction [U2] -->
- **La consigne du bandeau d'état n'est plus jamais coupée** : c'est le détail du constat qui s'abrège. Elle est entière dans 230 cas dessinés sur 230, contre 155 sur 210 avant. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@05f992706 -->
- **L'amélioration d'image légère aveuglait le détecteur sur le portable**, invisible sur la machine d'analyse. Corrigée : 2,0 détections par image au lieu de 0,0, sur les mêmes 60 images. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@05f992706 -->
- **Le maintien pendant un arrêt de caméra : pièce laissée de côté**, car le montage le fait déjà. Rejoué avec les vrais arrêts du 8 octobre, les points perdus juste après un arrêt passent de 42 à 1. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@f89e7065b -->
- **Changer de projet ou de caméra repart à neuf**, comme `Reset`. Avant, l'ancien point était encore envoyé jusqu'à 48 images de plus. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@f89e7065b -->
- Recharger un modèle en `RUN` fige les points 3 secondes : laissé tel quel, à Thomas de décider. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@f89e7065b ; commit feat(operator): no shortcut while typing, one RUN/STANDBY, a playback banner [A4] -->
- **La carte du calibrage garde sa ligne `Wall light`**, et le contrôle ne redemande plus un calibrage juste après un calibrage. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@f89e7065b -->
- **La boucle d'images ne marque plus de pause en jeu** : le grand nettoyage de la mémoire, qui l'arrêtait 100 à 170 millisecondes, ne part plus seul en `RUN`. Aucun en 11 minutes sur le portable. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@f89e7065b -->
- **L'essai automatique entre éteint et verrouillé.** Trois relecteurs à l'aveugle y ont trouvé 14 défauts importants, en trois groupes. Le premier est corrigé : éteint, il ne fait rien tourner. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@15eda96ad -->
- Le deuxième groupe (images lentes quand il recharge un modèle en jeu, un modèle en échec réessayé sans fin) doit être corrigé avant toute mise en service. Le troisième, avant qu'il change de modèle seul. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@15eda96ad -->
- **Un nouveau projet reprenait presque tout du précédent** : 71 réglages sur 79, dont la zone, le masque, le calibrage et l'adresse OSC. Une correction est prête. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@15eda96ad -->
- **Le calibrage danseur et le point maintenu sur une forme réelle** sont prêts. Avec le lien de la caméra et le nouveau projet, cinq décisions attendent Thomas au matin du 27. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@15eda96ad -->

#### 27 novembre : les décisions de Thomas, le montage sur le portable <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->

À 7 h 40, Thomas tranche les cinq décisions : <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->

- **Le point maintenu sur une forme réelle : accepté**, avec son objectif reformulé. Quand le détecteur perd un danseur, son point reste sur une forme réelle et lâche s'il n'y en a plus. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 ; commit feat(slots): a held slot sits on a foreground group [F4] -->
- Les points sur personne tombent à 3,0 % au lieu de 5,8 sur la machine d'analyse, à 3,5 % au lieu de 6,2 sur le portable. Le long point au-dessus du duo passe de 12,9 à 1,0 seconde. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 ; commit feat(slots): a held slot sits on a foreground group [F4] -->
- **Le calibrage danseur (`A DANCER, 10 s`) : accepté.** Un danseur reste 10 secondes sur le mur ; WallDance mesure sa taille et règle l'amélioration d'image sur lui. Entré à 9 h 15, il complète le montage. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 ; commit feat(calibrate): the dancer step, 10 s, and the band [X4] ; hub note 2026-11-25-setup-and-detection-roadmap.md -->
- **Le lien de la caméra à 124 Mo/s : oui**, dans la copie de test du portable ; dans le logiciel, il reste éteint par défaut. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->
- **Le nouveau projet : corrigé.** Il part des réglages par défaut et ne garde du précédent que ceux du lieu : la caméra, l'adresse et le port OSC, la limite du lien de la caméra. <!-- src: commit fix(projects): a new project starts from the defaults and keeps only the place's set-up [A2] -->
- **L'essai automatique en `Auto: suggest`, une fois justifié** : relu toute la journée (plus bas). <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->

**Sur le portable, de 9 h 20 à 11 h 05** (copie de test, vraie caméra) : <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->

- Les quatre enregistrements rejoués donnent la même détection que sur la machine d'analyse, à moins d'un point près. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->
- Avec le lien à 124 Mo/s, aucun arrêt de caméra en 21 minutes de `RUN`, sur trois lancements. Au réglage d'avant, sur ce même bureau : 7 à 9 par minute. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->
- Une fuite de mémoire est trouvée et corrigée : le relevé du suivi gardait chaque image d'un mur vide. <!-- src: commit fix(log): the tracking log no longer keeps every frame of an empty wall in memory [U3] -->
- 2 146 tests réussis, aucun échec. Le calibrage va au bout sur la vraie caméra, jusqu'à l'enregistrement dans le projet. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->

**Sept défauts que seuls la vraie caméra, le vrai écran et Windows pouvaient montrer**, tous corrigés le jour même :

1. Le bandeau d'état perdait le nom de la cause en raccourcissant sa ligne ; il garde maintenant la cause et la consigne. <!-- src: commit health band: the cause keeps its name when the line is shortened [H2] -->
2. Le calibrage danseur démarrait sur l'image de fond d'un autre mur ; il exige maintenant un calibrage à vide, et le bandeau dit `not measured`. <!-- src: commit dancer step: not against an empty-wall picture that is not this wall [X4] -->
3. Un objet pouvait bloquer le calibrage pour toujours. Il ignore maintenant ce qui est masqué ; revers : une personne debout dans une zone masquée ne l'arrête plus. <!-- src: commit Calibrate: the « someone in view » stop honours the Exclusion Mask [X3] -->
4. Un point est parti vers les visuels pendant une minute, alors que l'écran disait « personne » : 59,8 secondes en tout, dans la pièce vide. L'écran compte maintenant les points maintenus (`held`). <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 ; commit status, health, watch: a held point that is sent is counted and named [F4] -->
5. Le bouton du calibrage restait sur `CANCEL` après un arrêt ; il revient à `CALIBRATE`. <!-- src: commit Calibrate page: four leftovers of today's reviews [W1] -->
6. Deux tests étaient faux sous Windows seulement ; WallDance n'était pas en cause. <!-- src: commit tests: the gc policy's two tests pass on the show laptop too [U3] -->
7. L'outil qui copie le montage sur le portable a vidé la copie de test pendant deux minutes, à 9 h 21, sans toucher au secours, aux projets ni aux modèles. Il refuse maintenant ce qui n'est pas WallDance. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 ; commit tools: a deploy can no longer empty the slot [W1] -->

**Les tests n'envoient plus rien aux visuels.** Chaque passage envoyait 15 messages « plus personne sur le mur » au port des visuels. Les deux passages du matin du 27 ont précédé l'arrivée de Nico ; pour les deux de la nuit d'avant, on ne sait pas si les visuels étaient ouverts. <!-- src: hub note 2026-11-27-rehearsal-build-wrap.md@9a6cbdc01 ; commit tests: the suite never sends OSC to a real target [W1] -->

**L'essai automatique : trois relectures à l'aveugle en un jour.**

- Sur une soirée simulée de deux heures, sans personne pour répondre, 47 annonces de la même suggestion ; il n'en reste qu'une. <!-- src: commit fix(swipe): a suggestion is shown once, on two verdicts in a row, and goes when unconfirmed [P6] -->
- Une invitation à appliquer restait jusqu'à 30 minutes à l'écran ; elle est retirée 150 secondes après le premier verdict qui ne la confirme pas. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9a6cbdc01 -->
- **Décision de Thomas, après-midi du 27 novembre** : `Auto: suggest` est ouvert aux répétitions. Par défaut, l'essai automatique reste éteint, et `Auto: switch` verrouillé. <!-- src: commit merge cordee-swipe: « Auto: suggest » released for the rehearsal [P6] ; commit feat(swipe): the automatic swipe's « suggest » is released for rehearsals [P6] --> <!-- À l'ouverture de « Auto: switch », changer cette seule phrase : la date, et ce qui a été ouvert. -->
- Les conditions d'emploi fixées ce jour-là : choisir le mode en `STANDBY`, avant la danse. Ne jamais appliquer une suggestion : la noter au cahier de régie, cliquer `Dismiss`, prévenir Thomas. À une alerte rouge : `Auto: off`. <!-- src: commit feat(swipe): the automatic swipe's « suggest » is released for rehearsals [P6] -->

### Ce que ça apporte

- Sur la façade, le détecteur trouve un danseur neuf fois sur dix au lieu d'une fois sur deux. Le point envoyé aux visuels suit mieux et décroche moins.
- Une personne sur le mur ne fausse plus le calibrage. WallDance dit ce qui ne va pas dans la lumière, et quoi déplacer.
- Une relance remet la représentation en place. En jeu, une seule ligne résume l'état, consigne entière ; rien de non vérifié n'est vert.
- WallDance vérifie l'image de fond qu'il charge ; changer de projet ou de caméra repart à neuf.
- Les arrêts de caméra ont une cause connue, et un réglage qui les supprime.
- À l'échauffement, WallDance conseille un meilleur réglage du détecteur ; rien ne change sans le régisseur.
- Pendant la répétition, Thomas peut suivre le portable à distance et écrire à Nico sur l'écran.
- Le montage complet tourne sur le portable, devant la vraie caméra, avec la même détection que sur la machine d'analyse.

### Limites et ce qui reste

- **Une seule soirée de preuves** : tous les chiffres de détection viennent d'une façade, un soir, avec deux danseurs en costumes clairs. La représentation peut avoir lieu sur une autre façade.
- **Pas de vrai mur avant le 7 décembre** : l'exposition sur un vrai ovale, le calibrage danseur et le contrôle de l'image de fond sur place seront essayés à la répétition. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@e577566b9 -->
- **Un choix ouvert sur l'exposition** : protéger l'ovale assombrit le reste du mur. Avec la lumière du 8 octobre, la luminosité médiane du mur passerait de 65 à 36–41. L'autre option garde l'exposition d'alors et fait reculer le projecteur. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@e577566b9 -->
- **Le bandeau d'état rougit trop souvent** : sur trois enregistrements, 58 des 88 secondes de rouge tombent alors que chaque danseur a son point. <!-- src: commit feat(health): one health line during RUN, the worst state wins [H2] -->
- **Le point maintenu** reste au-dessus de son objectif de 2 %, avec un point sur personne de 6,0 secondes sur un enregistrement. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->
- Décision ouverte pour Thomas : compter le maintien de 30 secondes depuis la dernière vraie détection d'un corps. Dans la pièce vide, cela aurait retiré environ 22 des 59,8 secondes (estimation). <!-- src: hub note 2026-11-27-rehearsal-build-wrap.md@9a6cbdc01 -->
- **L'essai automatique** n'ira pas à la représentation avant une mesure sur le portable, à côté de TouchDesigner. `Auto: switch` attend la correction du troisième groupe de défauts. <!-- src: commit feat(swipe): the automatic swipe's « suggest » is released for rehearsals [P6] -->
- **Les arrêts de caméra** : supprimés à 124 Mo/s sur le bureau et le portable ; reste à le vérifier sur la façade. <!-- src: hub note 2026-11-27-camera-stalls-addendum.md ; hub note 2026-11-26-rehearsal-build-status.md@9074e5c73 -->
- **L'assistance à distance** n'a pas encore été essayée sur une vraie 4G lente. <!-- src: commit fix(wdremote): run and pytest pass through only as the subcommand [S1] -->
- **Le capot** fermé met le portable en veille : WallDance s'arrête. <!-- src: hub log 2026-11-25 -->
- **Un message attendu** : la version du 8 octobre a été fermée de force le 26 novembre à 13 h 02, avec l'accord de Thomas. À sa prochaine ouverture, elle affichera une fois `Previous session crashed` : c'est normal. <!-- src: hub note 2026-11-26-rehearsal-build-status.md@e577566b9 -->
- **Reste à faire avant la répétition** (au 27 novembre) : la troisième passe sur le portable, quand Nico n'y travaille pas. Puis une image du guide à reprendre, et les cinq blancs de la fiche, que seul Thomas peut remplir. <!-- src: hub note 2026-11-27-rehearsal-build-wrap.md@9a6cbdc01 ; hub note 2026-11-26-rehearsal-build-status.md@9a6cbdc01 -->
- Ensuite, publier le montage (commande de Thomas), l'installer et choisir le modèle de chaque projet. Thomas vérifie aussi à l'œil que la comparaison à l'image de fond voit les danseurs que le détecteur rate. <!-- src: hub note 2026-11-26-night-session-wrap.md ; hub project.md ; hub note 2026-11-26-rehearsal-build-status.md@05f992706 -->
- **Repoussé après le 12 décembre** : l'assistant de calage pas à pas, le filtre des fausses détections et la refonte du suivi du Plan Cordée. <!-- src: hub note 2026-11-25-setup-and-detection-roadmap.md -->

## Séance du 18 novembre 2026 — l'audit et le « Plan Cordée » <!-- src: hub log 2026-11-18 -->

En bref : une matinée d'audit de tout le code, d'où sort un plan de travail découpé en tâches.

### Où on en était

- Le projet était en pause depuis le 11 novembre : la visite prévue pour le câble de la caméra n'avait pas eu lieu. <!-- src: hub log 2026-11-11 -->
- Depuis mi-octobre, aucune séance de travail ; le portable tournait la version du 8 octobre. <!-- src: hub log 2026-11-18 -->
- Thomas voulait faire le point et traiter les vidéos d'une répétition récente. <!-- src: hub log 2026-11-16 -->

### Ce qu'on a observé

- 119 constats, dont 61 revérifiés et 53 confirmés. <!-- src: hub log 2026-11-18 -->
- La chorégraphie prévue tombe là où le suivi livré échoue par construction. Dans un enlacement de 5 secondes où le détecteur ne voit qu'une silhouette, le point de la partenaire se perd 3,8 à 4,9 secondes. <!-- src: hub log 2026-11-18 -->
- Avec le maximum de 2 danseurs réglé par défaut, un troisième n'est jamais envoyé, et rien ne prévient. <!-- src: hub log 2026-11-18 -->
- Aucun test automatique ne couvrait ce qui part réellement vers les visuels.

### Ce qu'on a fait

- **Le « Plan Cordée »** : 40 étapes en trois vagues, chacune avec son test ; la première vague compte 24 tâches. Thomas l'adopte le jour même. <!-- src: hub log 2026-11-18 -->
- **Décisions de Thomas** : la représentation est menée par un régisseur formé, au portable. Il déclare le nombre de danseurs à l'écran et relance le réglage de la lumière à la main. TouchDesigner reçoit un point ou rien. Les libellés de WallDance passeront en français.
- Les conditions de la représentation : de 4 à 6 danseurs, des contacts et des croisements, des entrées par le toit ou le sol. Aussi des immobilités de 10 secondes ou plus, et le passage du crépuscule à la nuit. <!-- src: hub log 2026-11-18 -->

### Ce que ça apporte

- Un plan découpé en tâches testables au lieu d'une liste d'idées, et les besoins réels de la représentation, notés de la bouche de Thomas.

### Limites et ce qui reste

- Aucune ligne de code n'a changé ce jour-là ; la relecture du 25 novembre a changé l'ordre des priorités. <!-- src: hub log 2026-11-25 ; hub log 2026-11-18 -->
- Le plan représentait environ 300 heures de sessions, sans budget ni date de représentation connus alors. <!-- src: hub log 2026-11-18 -->

## Séance du 8 octobre 2026 — la version du 8 octobre et la répétition sur façade <!-- src: hub log 2026-10-08 -->

En bref : une version stable installée sur le portable l'après-midi ; le soir, la répétition sur façade, enregistrée mais analysée seulement fin novembre. <!-- src: hub log 2026-10-08 ; hub log 2026-11-25 -->

### Où on en était

- La veille, la démonstration avait été reportée pour cause de pluie. Les enregistrements de nuit du 7 octobre : quatre solos, à environ 28 mètres. <!-- src: hub log 2026-10-07 ; hub log 2026-10-08 -->

### Ce qu'on a observé

- Le calibrage rendait une image noire : son réglage d'exposition lisait une vieille image de la webcam au lieu de la caméra.
- L'objectif est un 6 mm, et non un 8 mm. Le filtre infrarouge, derrière l'objectif, empêche une mise au point nette au loin. <!-- src: hub log 2026-10-08 -->
- Sous la seule lumière des projecteurs IR, le corps est trop sombre pour le détecteur.
- La caméra se fige par moments, environ 1,67 seconde à chaque fois, avec un trou de 23,6 secondes dans un essai. <!-- src: hub log 2026-10-08 -->
- Sur les enregistrements du 7 octobre, la version suit la personne au fond du hangar de 96 à 100 % du temps. <!-- src: hub log 2026-10-08 -->

### Ce qu'on a fait

- Une nouvelle version, publiée vers 14 h 45, est installée dans la copie de test du portable. <!-- src: hub log 2026-10-08 -->
- Les réglages de détection validés deviennent ceux d'un nouveau projet. Le calibrage mesure enfin la bonne caméra.
- Décision : arrêter l'horloge des maintiens pendant les arrêts de caméra. Cette correction n'a pas rejoint la version alors en service.
- Le soir, la répétition sur façade est enregistrée avec la copie de test : 13 enregistrements. <!-- src: hub log 2026-11-25 -->

### Ce que ça apporte

- Une version stable, qui sert encore de secours, et les premiers enregistrements sur façade avec deux danseurs, base de tout le travail de novembre.

### Limites et ce qui reste

- Aucun compte rendu de la répétition elle-même : ni l'avis de la compagnie, ni les notes du régisseur. Tout vient de l'analyse des vidéos, le 25 novembre. <!-- src: hub log 2026-11-25 -->
- Du 8 octobre au 18 novembre, rien n'est documenté, sauf par les journaux du portable : il a surtout rejoué en boucle des extraits de la répétition. <!-- src: hub log 2026-11-25 -->

## Séances des 6 et 7 octobre 2026 — le portable rejoint et copié <!-- src: hub log 2026-10-06 ; hub log 2026-10-07 -->

En bref : le portable devient joignable à distance, son contenu est copié, un premier audit est fait.

### Où on en était

- WallDance était livré depuis le 25 juin 2026 : détection, interface, calibrage, accélération graphique, sortie vers les visuels, test d'endurance de 4 heures. <!-- src: hub log 2026-10-05 -->
- En essai chez le régisseur depuis juillet, avec peu de retours écrits. Avant le 5 octobre 2026, aucune trace des séances. <!-- src: hub log 2026-10-05 -->

### Ce qu'on a observé

- Le code du portable était identique à celui publié : l'audit a lu exactement ce qui tournait.
- L'ancien lanceur pouvait effacer du travail local lors d'une mise à jour.
- Les trous du suivi venaient surtout de la couche de suivi : un seul danseur pouvait recevoir jusqu'à 25 numéros différents dans un enregistrement. <!-- src: hub log 2026-10-06 -->

### Ce qu'on a fait

- Le portable a rejoint un réseau privé sécurisé, joignable à distance. Un nouveau lanceur et une copie de test (DEV) sont installés à côté de la version en service.
- Réglages, journaux et 10 des 12 enregistrements de référence sont copiés pour analyse. <!-- src: hub log 2026-10-06 -->
- Une commande de WallDance à distance : son état, l'image de la caméra, l'enregistrement.
- Des numéros de danseur stables : sur un solo de 4,3 minutes, 15 numéros deviennent 1. <!-- src: hub log 2026-10-06 -->
- Le 7 octobre, la démonstration prévue pour la compagnie est reportée pour cause de pluie. <!-- src: hub log 2026-10-07 -->

### Ce que ça apporte

- Travailler sur le portable sans se déplacer, et rejouer ses vidéos sur la machine d'analyse. Les visuels reçoivent un numéro stable par danseur.

### Limites et ce qui reste

- Pas encore de mesure à deux danseurs dans le dispositif de la démonstration, toujours sans date. <!-- src: hub log 2026-10-08 -->

## Glossaire

- **En jeu** — danseurs sur le mur, public présent. **Entre deux pièces** — rien n'est joué, le mur peut se vider. **L'échauffement** — danseurs sur le mur, sans public.
- **Le régisseur** — Nico, à la régie, où sont le portable et TouchDesigner.
- **Le calage** — les cinq étapes avant de jouer.
- **`RUN`, `STANDBY`** — en `RUN`, WallDance détecte et envoie les points ; en `STANDBY`, il montre l'image sans rien envoyer. <!-- src: commit feat(operator): no shortcut while typing, one RUN/STANDBY, a playback banner [A4] -->
- **Le calibrage** (`CALIBRATE`) — à vide, il apprend le mur vide, règle la caméra et prend l'image de fond. Le calibrage danseur (`A DANCER, 10 s`) mesure un danseur sur le mur. <!-- src: commit feat(calibrate): the dancer step, 10 s, and the band [X4] ; commit feat(calibrate): emptiness first, and a cancelled Calibrate puts things back [X3+A6] -->
- **L'image de fond** — l'image du mur vide gardée par WallDance ; un danseur est ce qui en diffère. `plate stale` : elle ne correspond plus à la scène. <!-- src: commit feat(foreground): the plate is honest: « plate stale » stays, a still dancer is not absorbed [F2] -->
- **Le contrôle** (`Check readiness`) — la liste vérifiée avant de jouer : `READY` si tout est bon, `NOT CHECKED` pour une ligne non vérifiée. <!-- src: commit feat(readiness): the check runs at start and after Calibrate, three setup rows, never « skip » as green [H3] -->
- **Le bandeau d'état** — la bande sous l'image : le pire problème du moment et sa consigne. <!-- src: commit feat(health): one health line during RUN, the worst state wins [H2] -->
- **La zone de détection** (`Region of Interest`) — la partie de l'image surveillée. **Le masque** (`Exclusion Mask`) — les cases ignorées. <!-- src: commit Calibrate: the « someone in view » stop honours the Exclusion Mask [X3] -->
- **Le détecteur, modèle « x » ou « l »** — le réseau de neurones qui repère une silhouette ; « l » est un cran plus léger que « x ».
- **Le suivi** — relie les détections d'une image à l'autre et numérote les danseurs.
- **Le point** — la position d'un danseur envoyée aux visuels ; **maintenu** (`held`) quand il est envoyé sans détection. <!-- src: commit status, health, watch: a held point that is sent is counted and named [F4] -->
- **Les cordes** (`Ropes`) — chaque danseur est suspendu à une corde ; le bas de la corde est là où il est. **Le point en double** — quand WallDance voit moins de danseurs que `Max dancers`, il envoie un même point deux fois.
- **L'amélioration d'image** (`Enhancement`) — le renforcement du contraste avant le détecteur.
- **L'image donnée au détecteur** — sa taille, en largeur × hauteur ; WallDance peut la proposer à la forme de la zone. **Un moteur** — un modèle préparé pour la carte graphique du portable ; un moteur dynamique sert toutes les tailles.
- **L'essai d'autres réglages** (`Try other settings`) — repasse les dernières images avec d'autres modèles et en conseille un. **L'essai automatique** fait de même en arrière-plan : `Auto: off`, `Auto: suggest`, `Auto: switch`. <!-- src: hub log 2026-11-26 ; commit feat(swipe): the automatic swipe's « suggest » is released for rehearsals [P6] -->
- **Les visuels (TouchDesigner)** — reçoivent les points par le réseau (OSC) et fabriquent l'image de la représentation.
- **Le montage de répétition** — la version de WallDance préparée pour la répétition et la représentation ; **la version 1** en est la première étape. <!-- src: hub log 2026-11-26 -->
- **La copie de test (DEV)** — la copie du portable qui reçoit le montage. **Le secours** — la version du 8 octobre. <!-- src: hub log 2026-11-25 -->
- **La machine d'analyse** — l'ordinateur de Thomas où sont rejoués les enregistrements.
- **IR** — infrarouge, la lumière que voit la caméra.
