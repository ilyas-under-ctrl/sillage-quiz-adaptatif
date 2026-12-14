# Architecture

## Vue d'ensemble (C4, niveau conteneurs)

```mermaid
flowchart TB
  candidat([Candidat<br>navigateur, téléphone])
  validateur([Validateur / administrateur])

  subgraph plateforme[Sillage — docker compose]
    front[Interface web<br>React + shadcn/ui, nginx]
    api[API principale<br>Django REST, JWT<br>apps : comptes, banque, quiz,<br>progression, tuteur, validation]
    db[(PostgreSQL en Docker<br>SQLite en développement<br>comptes, banque, sessions,<br>progression, registre d'erreurs)]
    ia[Microservice IA<br>FastAPI + irt_engine<br>+ modèle de l'apprenant]
    iadb[(SQLite dédiée<br>banque synchronisée,<br>journal des décisions)]
  end

  anthropic[(API Anthropic<br>Claude Haiku<br>tuteur seulement)]
  pipeline[[Pipeline hors ligne<br>extraction, figures, plongements,<br>calcul formel, corrections,<br>retours sur les options]]
  llm[(Modèles d'IA hors ligne<br>Claude / Gemini / local)]
  donnees[(data/<br>questions JSON, pages,<br>figures, plongements,<br>journal des coûts)]
  ml[[ml/ — expériences hors ligne<br>traçage de connaissances,<br>classe simulée, astuces, fuites]]
  modal[(Modal<br>GPU à la demande)]

  candidat --> front
  validateur --> front
  front -->|/api, /media| api
  api --> db
  api -->|sélection, estimation, état de l'apprenant,<br>calibration, similarité, journal| ia
  api -->|indices, « Pourquoi ? »| anthropic
  ia --> iadb
  pipeline --> llm
  pipeline --> donnees
  donnees -->|importer_questions| api
  donnees -->|plongements .npz,<br>classifieur de chapitre .npz| ia
  ml -.->|lit ; écrit seulement data/modeles| donnees
  ml -.-> modal
```

`ml/` et Modal ne font pas partie de la plateforme : ce sont des expériences hors ligne dont les résultats vont dans `ml/sorties/` et dans la documentation. Rien n'y est branché dans le produit.

## Rôle de chaque conteneur

| Conteneur | Technologie | Responsabilités |
|---|---|---|
| Interface | React 19, TypeScript, shadcn/ui (gabarit satnaing/shadcn-admin), TanStack Router/Query, KaTeX | Connexion, accueil, parcours, quiz, progrès, banque, écrans de validation |
| API principale | Django 5.2, DRF, SimpleJWT, drf-spectacular | Comptes et rôles, banque, règles métier (formes A/B réservées, statuts, doublons), correction des réponses, tableau de bord, progression (XP, série, badges, révisions, erreurs fréquentes, classement), tuteur IA, file de validation, registre d'erreurs. Documentation : `/api/docs/` |
| Base | PostgreSQL 16 (Docker) ; SQLite `backend/db.sqlite3` en développement | Données de l'API principale |
| Microservice IA | FastAPI, NumPy, `irt_engine` (inchangé) | Choix de la question suivante (diagnostic, adaptatif, entraînement sur trois chapitres, baselines), estimation EAP, maîtrise par chapitre, état de l'apprenant entre sessions, calibration Rasch (EM), exercices similaires et chapitre suggéré par plongements. Documentation : `/docs` |
| Base du microservice | SQLite en volume | Paramètres IRT synchronisés, journal de chaque décision temps réel avec son score de confiance |

Le microservice ne connaît pas les règles métier : l'API lui envoie à chaque appel la liste des questions autorisées. Il ne charge pas de réseau de neurones : les plongements sont calculés hors ligne (GPU) et il ne fait que des produits scalaires.

Le **tuteur** n'est pas un conteneur à part : c'est l'application Django `tuteur`, dans le conteneur de l'API, qui appelle l'API Anthropic (Claude Haiku). Quotas, plafond de dépense et journal des appels (`AppelTuteur`) sont dans la base de l'API. Sans clé créditée, il répond par une erreur claire et le reste de la plateforme fonctionne.

## Flux principal : répondre à une question

```mermaid
sequenceDiagram
  participant F as Interface
  participant A as API Django
  participant I as Microservice IA
  Note over A,I: au début d'une session d'entraînement :<br>POST /apprenant/etat (sessions précédentes)
  F->>A: POST /api/sessions/{id}/repondre/ {cle, reponse, temps}
  A->>A: correction (QCM, réponse courte numérique,<br>« je ne sais pas »), barème +2/−1/0
  A->>I: POST /estimation (questions posées, réponses)
  I-->>A: θ, SE, maîtrise par chapitre
  A->>A: XP, activité du jour, série, carte de révision, badges
  A->>I: POST /selection (politique, historique, candidates, a priori)
  I->>I: choix + journal (θ, SE, confiance)
  I-->>A: question suivante ou arrêt (SE ≤ 0,5 ou nombre max.)
  A->>I: GET /similaires/{cle}
  A-->>F: correction, explication, « Ce qui a pu se passer »,<br>exercices similaires, question suivante
```

Si le microservice ne répond pas, l'API passe en mode dégradé (tirage aléatoire, estimation par taux de réussite, pas de niveau par chapitre ni d'état de l'apprenant) et le signale (`degrade: true`) au lieu d'échouer.

## Validation humaine (Human-in-the-Loop)

Deux types de décisions, comme le précise le cahier des charges (section 5.7) :

- **Décisions sur les questions** (transcription, réponse, chapitre, difficulté, doublon) : toutes passent par la file du validateur. La file est triée par priorité : signalements des candidats, désaccord avec le corrigé publié, chapitre suggéré différent de l'annotation, confiance d'extraction basse, réponse résolue par le modèle, désaccord de la résolution indépendante. À ce jour, aucune question n'a été validée : les 1 866 sont « à valider ».
- **Décisions temps réel** (question suivante, niveau estimé) : prises en moins de 500 ms, elles sont journalisées par le microservice avec leur score de confiance et contrôlées après coup (journal consultable dans l'écran « Décisions IA », signalements, retour « trop facile / adapté / trop difficile »).

Chaque correction d'un validateur est enregistrée, champ par champ, dans le registre d'erreurs (`CorrectionValidation`) : valeur proposée par le système, valeur corrigée, confiance du système et source de la décision (extraction, classement, calibration). C'est le jeu de données de réentraînement : il mesure le taux de correction humaine par type de décision. Aujourd'hui, il sert à la relecture et à la réextraction ; le recalibrage des difficultés (`python manage.py calibrer`) utilise les réponses des élèves. Le **classifieur de chapitre** ferme la boucle de bout en bout (`python -m ml.chapitres.boucle`, voir `docs/classifieur_chapitres.md`) :

- l'export du registre alimente le réentraînement ;
- le nouveau point de contrôle versionné (`data/modeles/chapitres/lr_e5.npz`) est rechargé à chaud par le microservice (`POST /chapitres/recharger`) ;
- chaque prédiction (top-3 de la matière, probabilité calibrée) est journalisée dans sa base ;
- la file de validation reçoit la suggestion hors pli.

Aucune correction humaine de chapitre n'existe encore.

## Modèle de données (extrait)

```mermaid
classDiagram
  Utilisateur "1" --> "*" Session
  Utilisateur "1" --> "1" ProfilApprenant
  Utilisateur "1" --> "*" ActiviteJour
  Utilisateur "1" --> "*" CarteRevision
  Session "1" --> "*" Reponse
  Session "1" --> "*" AideQuestion
  Reponse "*" --> "1" Question
  Question "*" --> "1" Chapitre
  Chapitre "*" --> "1" Matiere
  Question "1" --> "*" CorrectionValidation
  Question "1" --> "*" Signalement
  Utilisateur "1" --> "*" ProfilNiveau
  class Question {
    cle, concours, annee, type
    enonce, contexte, options
    bonne_reponse, reponse, reponse_numerique
    solution, verification_solution
    diagnostics_options
    a, b, c, confiance_calibration
    confiance_extraction, chapitre_suggere
    forme (A/B), statut
  }
  class Session {
    mode, matiere, forme
    theta, se, score, score_bareme
    a_priori, xp, retour_adaptation
  }
```
