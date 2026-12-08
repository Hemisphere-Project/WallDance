# Writing the technician's documents (French) — rules and vocabulary

<!--
Thomas, 29/11 evening: « the documentation french wording is very wordy, extensive and hard to swallow. Make it more
synthetic with a clear logic approach, more factual, avoid redundancies, and more appropriate vocabulary for the
specific terms (par exemple : « En jeu » plutôt que « Pendant la pièce ») ».
This file is the house style of the published French documents (docs/index.md, FICHE_TECHNICIEN_FR.md,
GUIDE_OPERATEUR_FR.md, SITUATIONS_FR.md, EXERCICES_FR.md, JOURNAL_DE_BORD_FR.md). It is NOT published (mkdocs.yml
allow-list). Every session that edits those documents follows it; a change of term is made here first, then in
every document at once.
-->

## 1. One fact, one place

| Document | Its job | It does NOT |
|---|---|---|
| **La fiche** | the checklist at the régie: start, calage ①–⑤, one action per orange/red message, the fallback | explain |
| **La check-list du 12/12** (`CHECKLIST_1212_FR.md`) | that evening's steps on that wall, in the order of the screen's tabs | explain, restate the fiche's messages (it links to §3) |
| **Le guide** | a quick way into the interface: what each zone is, the calage, en jeu, entre deux pièces, the fallback | list every message, explain internals, tell history |
| **Les messages** (`MESSAGES_FR.md`) | THE reference of every message the app can show: cause, action en jeu / entre deux pièces — looked up, not read | explain procedures (it links to the guide) |
| **Le livret *Situations*** | each case seen on the façade: the screen, the cause, the fix, the screen fixed | restate a procedure: it links to the guide's |
| **Les exercices** | the training hour: order, timing, the answer page | restate the booklet |
| **Le journal de bord** | what was observed, built, decided, session by session | serve as a manual |

- The guide quotes only the strings needed to act (buttons, the expected good state) and links to the Messages page
  for every message and its meaning. A message's meaning and action are written in MESSAGES_FR.md only.
- Detail level: what the régisseur needs to act. Not how the app computes, not every variant of a line, not the
  card's every row: those that need an action, the rest « rien à faire » in one line or nothing.
- A procedure is written once (guide); everywhere else, a link to it.
- « Seul en régie » is said once, in each document's opening lines; not repeated after each instruction.
- History, dates of changes, who decided what and why (« décidé par Thomas le 28/11 », « depuis le 27/11 »,
  « avant, … ») go to the journal, never into the fiche, the guide or the booklet. The guide states the build it
  describes in one line at its top.

## 2. A fixed shape per kind of block

- **Procedure**: `Quand` (one line) · `Faire` (numbered steps, one action each) · `C'est bon quand` (the screen's
  expected state, quoted).
- **Message** (guide §8, fiche §3): one table row or one list item: `Message (début)` · `Cause` (a few words) ·
  `En jeu` · `Entre deux pièces`. When the action is the same at both moments: one cell, « idem ».
- **Booklet page**: `{ #id }` heading · one line: what is at stake · picture « avant » · **À l'écran** · **Cause** ·
  **Faire** · picture « après » · **Une fois réglé**.
- **Journal session**: the five headings, in order (Où on en était · Ce qu'on a observé · Ce qu'on a fait · Ce que
  ça apporte · Limites et ce qui reste); one fact per bullet.

## 3. Sentences

- Instructions in the infinitive (« Cliquer `RUN`. »), one action per sentence. No « vous », no « on » in instructions.
- At most ~20 words per sentence; one idea each. Lists over paragraphs.
- Factual: keep numbers, thresholds, durations, names on screen. Drop adjectives, intensifiers, reassurance
  (« Normal, même si ça fait peur »), rhetorical preambles (« À quoi ça sert. » followed by a paragraph), and
  anything said twice.
- Picture captions: one sentence saying what the picture shows; add « Image de banc. » only when the bench shows
  something a show night would not (e.g. `[CV]` in place of `[IDS]`), in a few words.
- English only inside code spans (the app's own strings). No franglais outside them: not « plate », « swipe »,
  « slot », « release », « build », « check », « toast ». « patch » : seulement pour celui de TouchDesigner.

## 4. Vocabulary — imposed terms

| Retenu | Remplace | Sens |
|---|---|---|
| **en jeu** | pendant la pièce, pendant le spectacle, pendant une pièce | danseurs sur le mur, public présent ; un seul réglage (`Max dancers`) et ce qu'un message demande (`LIVE (camera)`, `Enable OSC`, `Auto: off`) |
| **entre deux pièces** | à la pause, à la prochaine pause, entre deux scènes | le mur peut se vider, rien n'est joué |
| **l'échauffement** | (inchangé) | avant le spectacle, danseurs sur le mur, sans public |
| **le calage** | la mise en place, l'installation, les réglages (la suite ①–⑤) | les cinq étapes avant de jouer |
| **la mise en jeu** | le passage en RUN | ⑤ : `RUN` |
| **le régisseur** | l'opérateur, le technicien (le rôle) | Nico, à la régie |
| **la régie** | le poste, la table | où sont le portable et TouchDesigner |
| **la représentation du 12/12** | le spectacle du 12/12, le premier spectacle | |
| **le cahier de régie** | « noter l'heure et la phrase » | noter : l'heure, le message (premiers mots), ce qui a été fait |
| **le bandeau d'état** | la ligne de santé, la bande de couleur sous l'image | la bande sous l'image (`OK`/`WARN`/`FAIL`) |
| **le contrôle** | le bilan, la vérification, le contrôle avant spectacle | `Check readiness` et ses lignes |
| **l'image de fond** | la photo du mur vide, la « plate », la photo | l'image du mur vide que garde WallDance (`empty wall`) |
| **l'enregistrement du mur vide** | la prise de 15 s du mur vide | les 15 s de mur vide gardées en `REC` |
| **un enregistrement**, **enregistrer** | une prise | ce que `REC` garde ; « enregistrer » ne veut dire que cela |
| **sauvegarder**, **la sauvegarde** | enregistrer (le projet, le réglage) | `Ctrl+S`, `Save to project` |
| **un emplacement (1 à 9)** | un slot, une case, un emplacement de prise | les boutons 1 à 9 de `Recordings` |
| **le cadrage** | le cadre | ① : caméra, zone, masque (`1 Rig`) |
| **la zone de détection** | la zone surveillée, la zone | `Region of Interest` |
| **le masque** | (inchangé) | `Exclusion Mask` : les cases ignorées |
| **le calibrage** | la calibration | `CALIBRATE` (② : mur vide ; ③ : un danseur) |
| **le point** | la boule, le point envoyé | la position d'un danseur, dessinée sur l'image et envoyée aux visuels |
| **un point maintenu** | un point tenu, un danseur tenu | `held` : envoyé sans détection, au plus 30 s |
| **les visuels (TouchDesigner)** | (inchangé) | ce qui reçoit les points |
| **WallDance**, **le logiciel** | l'app, l'application | |
| **relancer WallDance** | (inchangé) | fermer puis rouvrir « WallDance (répétition) » |
| **le secours** | la version de secours, l'ancienne version | l'icône « WallDance » (version du 08/10) |
| **l'assistance à distance** | le support, le support à distance | une session ouverte de loin (bandeau `MESSAGE DU SUPPORT` : texte de l'écran, inchangé) |
| **l'essai d'autres réglages** | le swipe | `Try other settings` |
| **l'essai automatique** | le swipe automatique | la liste `Auto:` |
| **l'amélioration d'image** | (inchangé) | `Enhancement` : contraste (gamma, CLAHE) |
| **le moteur de détection** | (inchangé) | TensorRT / PyTorch |
| **le projecteur IR** | l'IR flood, l'IR (seul) | |

## 5. Interface elements: marked

Every button, tab, checkbox, field, list and key the régisseur clicks or presses is written
`<kbd>`code span`</kbd>`: e.g. <kbd>`RUN`</kbd>, <kbd>`3 Live`</kbd>, <kbd>`Max dancers`</kbd>, <kbd>`Ctrl+S`</kbd>.
The page's `<style>` block (after its title) draws them as buttons, on the site and in the PDF (pandoc). Messages,
status words (`OK`, `FAIL`), readouts (`FPS:`) and window titles stay plain code spans. The code span inside keeps
its citation, as any other. `docs-site/mark_gui.py` marks a document from its list of labels; a new control goes
into that list.

## 6. Projects

Nico creates one project per venue: `New`, the venue and the date as its name, `Create`; it starts from the
default settings plus the last project's camera setup and OSC address, so the whole calage ①–⑤ follows. Same
venue, another evening: its project in the list, `Launch`. Never `Rename` or `Delete`.

## 7. What must never change in a rewrite

- A code span is the app's string, verbatim, « … » for a value the app fills in. Never translate or shorten it
  otherwise. Every line with a code span keeps its citation comment on the same line (each document's header says
  the citation's form).
- Booklet anchors `{ #id }` and the links `SITUATIONS_FR.md#<id>`.
- **[à compléter par Thomas : …]** blanks (filled before printing).
- The two icons' names: « WallDance (répétition) » and « WallDance » (the fallback).
- The facts: a rewrite changes the words, never an instruction, a threshold or a duration. A contradiction found
  between documents is reported, not settled by choosing.
