# Pipeline de constitution de la banque de questions

Des annales scannées (PDF et photos) aux questions utilisables par le moteur adaptatif, avec une validation humaine à chaque décision automatique.

```mermaid
flowchart LR
  A[data/raw<br>155 fichiers PDF / JPG] --> B[1. render_pages.py<br>pages PNG]
  B --> C[2. construire_taches.py<br>33 tâches]
  C --> D[3. extraire.py<br>modèle de vision]
  D -->|validateur dans la boucle| E[data/questions/*.json<br>statut a_valider]
  E --> F[4. recadrer_figures.py]
  E --> G[5. plongements.py<br>similarité · doublons · chapitre]
  E --> H[6. verifier_cas.py<br>calcul formel]
  F & G & H --> I[importer_questions<br>base de la plateforme]
  I --> J[Validation humaine<br>file triée par priorité]
  J -->|corrections| K[(Registre d'erreurs)]
  K -.->|recalibrage, nouvelle extraction| D
```

## Étapes

| # | Script | Entrée → sortie | Ce qui est automatique | Ce qui est validé par un humain |
|---|---|---|---|---|
| 1 | `pipeline/render_pages.py` | `data/raw` → `data/pages/<fichier>/pNN.png` | rendu des pages à 1600 px | — |
| 2 | `pipeline/construire_taches.py` | noms de fichiers → `data/manifest/taches_extraction.json` | regroupement des pages par session, association des corrigés | regroupement décidé une fois à la main (planche contact) |
| 3 | `pipeline/extraire.py` | pages → `data/questions/**/*.json` | transcription LaTeX, découpage en questions, chapitre, difficulté, réponse, rapprochement avec le corrigé, réparation par le validateur | tout : chaque question sort au statut `a_valider` |
| 4 | `pipeline/recadrer_figures.py` | boîtes des figures → `data/figures/*.png` | découpe | la boîte (visible dans l'écran de validation) |
| 5 | `pipeline/plongements.py` | questions → `data/embeddings/` | vecteurs (multilingual-e5-base, GPU), exercices similaires, doublons, chapitre suggéré + confiance (vote kNN ; dans la file, remplacé par le classifieur entraîné quand `data/modeles/chapitres/suggestions.json` existe, voir [classifieur_chapitres.md](classifieur_chapitres.md)) | le chapitre quand la suggestion diffère de l'annotation |
| 6 | `pipeline/verifier_cas.py` | questions → `data/extraction/verification_cas.json` | vérification des réponses par calcul formel (SymPy) ; niveau 2 : programme écrit par un modèle, en lot (`--lot`) | les désaccords |
| 6 bis | `pipeline/rediger_solutions.py` | questions → `data/solutions/solutions.json` | correction détaillée par résolution **à l'aveugle** (le modèle ne voit pas la réponse stockée), comparée à la réponse stockée : accord, désaccord, incertain | les désaccords ; seule une correction en accord est montrée aux élèves |
| 7 | `python manage.py importer_questions` | JSON → base | import idempotent, protège les questions déjà validées | — |

La consigne de transcription (`pipeline/consignes_extraction.md`) est unique : elle sert de prompt au modèle et de référence au validateur.

## Le modèle de vision est interchangeable

`pipeline/fournisseurs.py` appelle trois familles d'API (Claude par le SDK officiel `anthropic`, dans `pipeline/fournisseur_claude.py` : cache de prompt, lots à −50 %, plafond de dépense) :

- `--fournisseur gemini` (clé `GEMINI_API_KEY`, Google AI Studio) ;
- `--fournisseur anthropic` (clé `ANTHROPIC_API_KEY`) ;
- `--fournisseur openai` : toute API compatible OpenAI (`OPENAI_BASE_URL`, `OPENAI_API_KEY`) : OpenAI, OpenRouter, ou un modèle local servi par Ollama / vLLM / LM Studio (par exemple Qwen2.5-VL sur la carte graphique, sans coût par appel).

Chaque appel est mis en cache (`data/extraction/cache/`) : relancer ne coûte rien. Les jetons et la durée de chaque appel sont écrits dans `data/extraction/journal.jsonl`, ce qui donne le coût réel de l'extraction.

```bash
python pipeline/extraire.py --liste
python pipeline/extraire.py --toutes --simulation                  # plan des appels, aucun coût
python pipeline/extraire.py --fournisseur gemini --toutes      # les fichiers existants ne sont jamais écrasés sans --ecraser
```

Garde-fous : un fichier de questions existant n'est jamais remplacé sans `--ecraser` ; le chemin de sortie proposé par le modèle doit faire partie des sorties prévues par la tâche ; une réponse tronquée (limite de sortie du modèle) fait redécouper le lot en deux.

## Mesurer la qualité de l'extraction

Deux épreuves (ENSA 2025 maths + physique-chimie, ENSAM 2013 maths SM + SE, soit 90 questions) ont été transcrites et résolues par un agent (Claude) qui a lu chaque page, en suivant la même consigne ; elles forment le **jeu de référence**. Tant qu'un humain ne l'a pas validé, comparer un modèle à ce jeu mesure un accord entre deux transcriptions, pas une exactitude : la validation humaine du jeu de référence est la première étape à faire. On relance le pipeline sur ces mêmes tâches vers un autre dossier et on compare :

```bash
python pipeline/extraire.py --fournisseur gemini --taches ensa-2025,ensam-2013-maths --sortie data/extraction/evaluation
python pipeline/evaluer_extraction.py data/extraction/evaluation
```

Mesures : couverture (questions retrouvées), taux d'erreur caractère (CER) de l'énoncé, propositions identiques, accord sur la réponse, sur le chapitre et sur le type. Le résultat est écrit dans `data/extraction/evaluation.json`. C'est la réponse chiffrée à « peut-on faire confiance à la transcription automatique ? », et ce qui justifie la validation humaine.

## Ce que le jeu de référence a déjà montré

- **Les corrigés publiés se trompent.** Sur ENSAM 2013 (corrigé manuscrit), l'agent transcripteur juge le corrigé faux sur 10 des 31 questions distinctes (à confirmer par un validateur). La bonne réponse est stockée, la réponse publiée est gardée dans `reponse_corrige` et ces questions passent en tête de la file du validateur.
- **Un corrigé ne couvre pas toujours le sujet.** Le corrigé ENSA 2025 ne résout que Q1 à Q4 : 34 des 38 autres réponses ont été résolues par le modèle et sont marquées comme telles (`provenance_reponse = "modele"`).
- **Doublons entre filières.** Les épreuves SM et SE de l'ENSAM 2013 partagent 19 questions identiques ; les plongements les détectent (similarité ≥ 0,98 sur l'énoncé seul) et une seule copie est proposée aux candidats.
- **Classement automatique du chapitre.** Sur ce jeu de référence de 90 questions, le vote des 7 plus proches voisins retrouve le chapitre annoté dans 58,9 % des cas (validation leave-one-out, copies exclues), contre 18,9 % pour le chapitre le plus fréquent. Sur la banque entière, le même code donne 73,1 % (`data/embeddings/analyse.json`), chiffre flatté parce qu'une question vote avec celles de son propre exercice ; en validation croisée groupée (exercice et doublons dans le même pli), le niveau honnête du kNN est **63,8 %**, et des modèles entraînés atteignent environ 75 % (74,6 % pour le modèle retenu, e5 gelé + régression logistique, qui remplace le kNN dans la file via `data/modeles/chapitres/suggestions.json`). Toutes ces valeurs sont des accords avec le chapitre du modèle d'extraction, non relu. Voir [classifieur_chapitres.md](classifieur_chapitres.md). C'est un signal pour ordonner la file du validateur, pas un étiquetage fiable.

## Corrections détaillées et résolution indépendante

`pipeline/rediger_solutions.py` fait résoudre chaque question utilisable (1 324 : ni copie, ni question dépendante) par Claude Opus 5.5 **sans lui montrer la réponse stockée** (énoncé, contexte, propositions, figure). La réponse trouvée est comparée à la réponse stockée : même option pour un QCM ; pour une réponse courte, calcul formel (SymPy, tolérance de la question), puis valeur numérique, puis, si les deux réponses ne sont pas comparables automatiquement (intervalles, ensembles, phrases), un juge d'équivalence (Claude Haiku 5.5) qui dit seulement si les deux réponses finales expriment le même résultat, sans résoudre.

| Résultat | Questions | Ce qu'on en fait |
|---|---|---|
| accord | 1 185 (89,5 %) | la correction est montrée à l'élève après sa réponse |
| désaccord | 67 (5,1 %) | la question remonte dans la file de validation (filtre « Désaccord avec la résolution indépendante ») |
| incertain | 72 (5,4 %) | réponse non comparable ou modèle peu sûr de lui : pas de correction montrée |

Coût réel : 13,35 $ pour les corrections (lots à −50 %, ~890 jetons de sortie par question), 0,01 $ pour le juge (journal `data/extraction/journal.jsonl`). Un pilote de 50 questions (0,44 $) a servi à mesurer le coût avant le lancement complet.

Lecture honnête : c'est la même famille de modèles que l'extraction, donc on mesure un **accord** entre deux passes indépendantes, pas une exactitude. Sur 5 désaccords relus à la main en mathématiques : 1 vraie erreur de la banque (ensam-2021-maths-q28 : la réponse est 1821, option E, pas D), 1 erreur du solveur (il suppose une continuité que l'énoncé ne donne pas), 2 questions privées du contexte de leur exercice à l'extraction, 1 énoncé ambigu. Sur 3 verdicts « différentes » du juge relus, les 3 étaient des expressions équivalentes : ce verdict ne crée donc pas de désaccord, la question reste « incertaine ».

```bash
python pipeline/rediger_solutions.py --plan
python pipeline/rediger_solutions.py --lot soumettre --pilote 50 --budget 3   # mesurer d'abord
python pipeline/rediger_solutions.py --lot soumettre --budget 20
python pipeline/rediger_solutions.py --lot recuperer
python pipeline/rediger_solutions.py --juger --budget 0.5
python pipeline/rediger_solutions.py --bilan                                  # écrit data/solutions/solutions.json
python backend/manage.py importer_questions                                   # applique les corrections
```

La vérification par calcul formel de niveau 2 (`verifier_cas.py`, programmes SymPy écrits par Claude Sonnet 5.5 puis exécutés dans le bac à sable) passe aussi en lot : `--fournisseur anthropic --modele claude-sonnet-5-5 --lot soumettre|recuperer`, puis une exécution normale relit le cache. 505 programmes ont coûté 1,33 $.

## Données et droits

Les annales (`data/raw`), leurs pages (`data/pages`) et les figures (`data/figures`) ne sont pas versionnées : les droits de réutilisation ne sont pas vérifiés. Elles se régénèrent avec `render_pages.py` puis `recadrer_figures.py`.

## Diagnostic des mauvaises options et contrôle des fuites

`pipeline/diagnostiquer_distracteurs.py` explique chaque mauvaise option d'un QCM dont la réponse est confirmée par la résolution indépendante : l'erreur probable, une catégorie (calcul, signe, formule, unité, lecture de l'énoncé, notion, hypothèse, approximation, raisonnement, autre) et un retour adressé à l'élève, montré après une mauvaise réponse (« Ce qui a pu se passer ») et agrégé dans la carte « Erreurs fréquentes ».

**Choix du modèle (pilote de 50 questions, mêmes questions).** Claude Haiku 5.5 donnait souvent la réponse (« évalue (x−1)/(x−2) en x = −1 ») ; Claude Sonnet 5.5 guide davantage. Sonnet a été retenu (2,03 $ pour 634 QCM).

**Le problème réel : les fuites.** Un retour « fuit » s'il permet de trouver la bonne option sans faire le raisonnement restant (il désigne l'option, donne la valeur finale, ou une étape après laquelle la réponse est immédiate). Pour le mesurer, deux jeux étalons ont été construits : 144 retours du pilote (développement) et 144 retours de 50 autres questions (test), chacun étiqueté par trois annotateurs automatiques indépendants (trois agents Claude distincts, sans accès au verdict du juge ni aux étiquettes des autres) avec la même consigne, vote majoritaire. Ce ne sont pas des annotateurs humains : l'étalon mesure un accord entre modèles, à confirmer par une relecture humaine (unanimes sur 135/144 et 122/144). Taux de fuite mesuré : **42 % et 44 %**.

**Le juge automatique, évalué sur l'étalon de test (jamais utilisé pour régler une consigne) :**

| Juge | Précision | Rappel | F1 | κ de Cohen |
|---|---|---|---|---|
| v1 Haiku, consigne courte (sur le développement) | 0,68 | 0,68 | 0,68 | 0,46 |
| v2 Haiku, consigne de l'étalon | 0,75 | 0,56 | 0,64 | 0,42 |
| **v2 Sonnet, consigne de l'étalon** | **0,80** | **0,71** | **0,76** | **0,58** |

La consigne explicite améliore Sonnet mais pas Haiku. Le juge v2 Sonnet a été retenu.

**Chaîne complète.** Juge sur les 1 826 retours (37 % jugés fuyants) → réécriture des seuls retours fuyants avec la consigne et des exemples contrastés → nouveau jugement : 578 réécritures sans fuite remplacent l'original, 88 fuient encore et sont retirés. **1 731 retours gardés sur 622 questions.** Coût : diagnostic 2,03 $, juge 0,89 $, réécriture 0,97 $, second jugement 0,42 $.

**Limite.** Avec un rappel de 0,71, des fuites passent encore : sur l'étalon de test, environ 21 % des retours jugés « sans fuite » fuyaient en réalité. Améliorer le rappel (vote de plusieurs juges, ou le détecteur entraîné prévu dans `ml/`) est la suite logique.

Deux erreurs de lecture venaient de nous et sont corrigées à la lecture du cache : une case vide laissée pour la bonne option (12 questions) et des options renumérotées 0..m−1 au lieu de leurs indices (13 questions).
