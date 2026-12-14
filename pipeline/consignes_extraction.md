# Consignes d'extraction des questions d'annales

Ce document est la consigne unique de transcription. Il sert à la fois :

- aux agents qui ont transcrit le corpus initial (une tâche de `data/manifest/taches_extraction.json` par agent) ;
- de prompt au transcripteur automatique (`pipeline/extraire.py`, modèle de vision au choix) ;
- de référence au validateur humain.

Tout ce qui sort de l'extraction a le statut `a_valider` : rien n'est utilisé comme « vrai » avant validation humaine.

## Entrées

Une tâche donne :

- `pages` : les images des pages du sujet (`data/pages/<fichier source>/pNN.png`) ;
- `corriges` : les images des corrigés publiés, s'il y en a ;
- `sorties` : les fichiers JSON à écrire ;
- `notes` : les particularités de la session (doublons, photos manquantes, version arabe…).

Lire **toutes** les pages du sujet et des corrigés avant d'écrire.

`sources` associe chaque image à son fichier d'origine et à son numéro de page : c'est là qu'on lit `source.fichier` et `source.page` (le numéro « att… » d'une photo n'est pas un numéro de page).

Un corrigé publié ne couvre pas forcément tout le sujet (certains ne résolvent que quelques questions, le reste étant l'énoncé recopié ou de la publicité). Ne marquer `provenance_reponse = "corrige"` que pour les questions **effectivement résolues** par le corrigé.

## Sortie : un fichier par épreuve

```json
{
  "sujet": {
    "concours": "ENSA",
    "annee": 2023,
    "matiere": "mathematiques",
    "fichiers": ["ensa-2023-image-02-att8325.jpg", "..."],
    "tache": "ensa-2023",
    "remarque": "Transcription par agent, à valider.",
    "ignorees": [{"question_originale": "Q12", "raison": "démonstration (réponse ouverte)"}],
    "manquantes": [{"question_originale": "Q9", "raison": "page absente des photos"}]
  },
  "questions": [ ... ]
}
```

`sujet.matiere` vaut `mathematiques`, `physique-chimie` (ENSA) ou `physique` (ENSAM).

## Format d'une question

Le format complet et ses contrôles sont dans `data/outils/valider_questions.py`. Règles de remplissage :

| Champ | Règle |
|---|---|
| `id` | `<concours>-<année>-<épreuve>-q<NN>`, en minuscules, NN = numéro officiel sur 2 chiffres. Épreuve : `maths`, `pc` (ENSA physique-chimie), `physique` (ENSAM récent), `maths-sm`, `maths-se`, `physique-sm`, `physique-se` (anciens ENSAM). Ex. `ensa-2023-pc-q27`. |
| `concours`, `annee` | Ceux de la session. |
| `matiere` | `mathematiques`, `physique` ou `chimie`, **par question** (une épreuve ENSA de physique-chimie mélange les deux). |
| `chapitre` | Identifiant de `data/referentiel/chapitres.json` qui correspond le mieux. Si aucun ne convient vraiment, prendre le plus proche et l'écrire dans `notes`. |
| `filiere` | `null` pour l'ENSA et l'ENSAM depuis 2017 ; `SM` ou `SE` pour les anciens sujets ENSAM. |
| `origine` | `annale`. |
| `source` | `{"fichier": <nom du fichier dans data/raw>, "page": <numéro de page dans ce fichier>, "question_originale": "Q7"}`. |
| `groupe`, `contexte` | Pour les questions d'un même exercice : `groupe` = `<id de l'épreuve>-ex<N>` et `contexte` = l'énoncé commun complet, **recopié dans chaque question du groupe** (une question doit pouvoir être affichée seule). Sinon `null`. |
| `depend_de` | `id` de la question dont la réponse est nécessaire pour répondre, sinon `null`. |
| `enonce` | Le texte propre à la question, en LaTeX. |
| `type` | `qcm` ou `reponse_courte`. |
| `options` | QCM : les propositions dans l'ordre A, B, C, D… **sans** la lettre. Réponse courte : `[]`. Si deux propositions sont identiques dans le sujet, ajouter « (A) » / « (B) » pour les distinguer et le noter. |
| `bonne_reponse` | QCM : indice de la bonne option, à partir de 0. Réponse courte : `null`. |
| `reponse`, `reponse_numerique`, `tolerance`, `unite` | Réponse courte uniquement : réponse attendue en LaTeX, valeur numérique si elle existe (sinon `null`), tolérance relative (`0.01` par défaut), unité ou `null`. |
| `provenance_reponse` | `corrige` si la réponse vient d'un corrigé publié, `modele` si tu l'as résolue toi-même. |
| `reponse_corrige` | Uniquement quand le corrigé publié est faux : sa réponse telle quelle (voir plus bas). |
| `explication` | Correction courte (2 à 6 lignes) en LaTeX. Reformuler le corrigé s'il existe ; sinon rédiger la résolution. |
| `difficulte_estimee` | 1 (application directe) à 5 (très difficile), pour un bachelier bien préparé. |
| `figure` | Si la question ou son contexte a besoin d'un schéma, d'un graphe ou d'un tableau dessiné : `{"page": "data/pages/<fichier>/pNN.png", "bbox": [x0, y0, x1, y1], "description": "..."}` avec la boîte en **fractions** de la largeur et de la hauteur de la page (0 = bord gauche/haut, 1 = bord droit/bas). Prendre une marge généreuse. Sinon `null`. |
| `confiance_extraction` | De 0 à 1 : ta confiance dans la transcription (lisibilité, formules). |
| `langue` | `fr`. Transcrire la version française quand le sujet est bilingue. |
| `forme` | `null`. |
| `statut` | `a_valider`. |
| `annotateur` | `agent-claude` (ou le nom du modèle utilisé par `extraire.py`). |
| `notes` | Doutes, réponse incertaine, coquille du sujet, chapitre approché… Vide sinon. |

## Liens entre questions

`depend_de` peut désigner n'importe quelle question de la même épreuve, y compris d'un autre exercice. Une question dépendante reste transcrite, mais elle ne sera pas proposée seule.

## Lecture de graphe

Pour une question qui demande de lire un graphe, écrire dans `notes` les valeurs lues (« lu : T ≈ 4 ms »). Pour un QCM, choisir la proposition la plus proche. Pour une réponse courte, mettre `tolerance` à 0.05.

## LaTeX

- Mathématiques entre `$...$` (en ligne) ou `$$...$$` (bloc). Le rendu est fait par KaTeX : pas de `\begin{tabular}`, pas de macros personnelles.
- Pas de HTML. Un retour à la ligne (liste à puces dans une proposition, par exemple) s'écrit `\n` dans la chaîne JSON.
- Unités et nombres : `$3{,}2\times10^{-3}\ \mathrm{mol\cdot L^{-1}}$`.
- Garder la notation du sujet (ex. `\mathbb{R}`, `\ln`, `\overrightarrow{AB}`).

## Ce qu'on garde, ce qu'on ignore

- On garde toute question à réponse **fermée** : QCM, ou valeur / expression / ensemble unique qu'on peut comparer.
- On ignore (et on liste dans `ignorees`) : démonstrations (« montrer que », « établir », « justifier »), tracés, questions dont la réponse est un raisonnement.
- On ignore les questions de culture générale sur le concours lui-même s'il y en a, en les listant.
- Une page manquante ou illisible se signale dans `manquantes` ; ne jamais inventer un énoncé.

## Résoudre sans corrigé

Quand aucun corrigé ne couvre la question, la résoudre avec soin (vérifier le calcul une seconde fois, par une autre méthode si possible). Si un doute subsiste, garder la meilleure réponse, baisser `confiance_extraction` à 0,6 au plus et écrire `réponse incertaine : ...` dans `notes`.

Les corrigés publiés (surtout manuscrits) contiennent des erreurs. Si, après une seconde vérification, le corrigé est **faux** :

- mettre la **bonne** réponse dans `bonne_reponse` / `reponse`, avec `provenance_reponse = "modele"` ;
- recopier la réponse du corrigé dans `reponse_corrige` (texte LaTeX, ou lettre de l'option pour un QCM) ;
- écrire `désaccord corrigé : ...` dans `notes` en expliquant l'erreur.

Ces questions passent en tête de la file du validateur. Un corrigé d'une autre filière peut servir pour une question identique.

## Numérotation

Quand le sujet ne numérote pas ses questions, les numéroter Q01, Q02… dans l'ordre d'apparition, en comptant chaque item Vrai/Faux ou sous-question comme une question. Le noter dans `sujet.remarque`.

## Chapitres hors programme

Énigmes, suites logiques et calcul mental : `M15` ; logique et raisonnement : `M14`.

## Vérification

Après écriture, lancer pour chaque fichier :

```
python data/outils/valider_questions.py data/questions/<concours>/<fichier>.json
```

et corriger jusqu'à 0 erreur.
