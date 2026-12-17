# Sillage — préparation aux concours ENSA et ENSAM par quiz adaptatifs

Projet n°30 (thème 4 : IA dans l'éducation), ENSAM Meknès, filière IA, Technologies de Données et Systèmes Industriels. Encadrant : Pr. Hosni. Équipe : Ilyas BENSAID, Djibril SALL.

Sillage est une plateforme web qui transforme les annales des concours d'accès en 1re année des ENSA et ENSAM en une banque de questions, propose des quiz adaptatifs fondés sur la théorie de réponse à l'item (IRT) et suit la progression de chaque candidat. Chaque décision automatique est soumise à une validation humaine ; à ce jour, aucune question n'a encore été validée (les 1 866 sont « à valider ») et aucun élève réel n'a utilisé la plateforme.

Rapport technique : [docs/rapport_technique.md](docs/rapport_technique.md). Démonstration en 10 minutes : [docs/demo.md](docs/demo.md).

## Contenu du dépôt

| Dossier | Contenu |
|---|---|
| `services/ia/irt_engine` | Moteur IRT : modèle Rasch / 2PL / 3PL, estimation EAP, sélection (information de Fisher, entraînement, baselines aléatoire et staircase), calibration EM |
| `services/ia/simulation` | Simulateurs : précision de la mesure (niveau fixe), gain d'apprentissage (candidats qui apprennent, quatre modèles d'apprentissage), modèle de l'apprenant, boucle de rétroaction |
| `services/ia/app` | Microservice FastAPI autour du moteur, avec sa base dédiée, le journal des décisions et le modèle de l'apprenant entre sessions |
| `backend/` | API Django REST : comptes, banque, quiz, progression (parcours, XP, révisions, erreurs fréquentes), tuteur IA, validation humaine, registre d'erreurs |
| `frontend/` | Interface React, identité Sillage (gabarit [satnaing/shadcn-admin](https://github.com/satnaing/shadcn-admin), MIT, commit `a156d9b` ; règles visuelles dans `DESIGN.md`) |
| `pipeline/` | Constitution de la banque : rendu des pages, extraction par modèle de vision, figures, plongements, calcul formel, corrections détaillées, diagnostic des mauvaises options, découpage par astuce |
| `ml/` | Expériences hors application : traçage de connaissances (XES3G5M, ASSISTments), foule synthétique et classe simulée (difficulté), taxonomie des astuces, détecteur de fuites, classifieur de chapitres. Seul le classifieur de chapitres est branché dans le produit (point de contrôle exporté dans `data/modeles/chapitres/`, servi par le microservice IA) ; Modal n'y sert qu'aux expériences sur GPU |
| `data/` | Référentiel des chapitres, questions JSON, manifeste des tâches, retours sur les options, étiquettes d'astuces, journal des coûts ; annales et images hors dépôt (droits non vérifiés) |
| `docs/` | Cahier des charges, rapport technique, démonstration, architecture, pipeline, simulations, démarrage à froid, modèle de l'apprenant, traçage de connaissances, classifieur de chapitres, détecteur de fuites, audit de la banque |

## Démarrer

### Avec Docker (une seule commande)

```bash
cp .env.example .env          # puis remplacer les valeurs « change-me »
docker compose up --build
```

- Interface : http://localhost:5180
- API et documentation Swagger : http://localhost:8100/api/docs/
- Microservice IA et documentation : http://localhost:8200/docs

Au démarrage, l'API applique les migrations, importe la banque (`data/questions`), construit les formes diagnostiques A et B, crée les comptes de démonstration (`candidat`, `validateur`, `admin`, mot de passe `DEMO_MOT_DE_PASSE`) et synchronise le microservice IA. Pour un élève de démonstration avec trois semaines d'historique **simulé** : `python manage.py creer_parcours_demo` (voir [docs/demo.md](docs/demo.md)).

Les images des annales ne sont pas versionnées. Pour les régénérer depuis `data/raw` :

```bash
python pipeline/render_pages.py
python pipeline/recadrer_figures.py
```

### En développement (sans Docker)

```bash
python -m venv .venv && .venv/Scripts/pip install -r backend/requirements.txt -r services/ia/requirements.txt
# microservice IA
cd services/ia && ../../.venv/Scripts/python -m uvicorn app.main:app --port 8200
# API
cd backend && ../.venv/Scripts/python manage.py migrate
../.venv/Scripts/python manage.py importer_questions
../.venv/Scripts/python manage.py creer_formes
DEMO_MOT_DE_PASSE=... ../.venv/Scripts/python manage.py creer_demo
../.venv/Scripts/python manage.py synchroniser_ia
../.venv/Scripts/python manage.py runserver 8100
# interface
cd frontend && pnpm install && pnpm dev      # http://localhost:5180
```

En développement, l'API utilise SQLite (`backend/db.sqlite3`) ; dans Docker, PostgreSQL.

## Ce que fait la plateforme

**Candidat.** Test diagnostique à forme fixe (A puis B, contrebalancé), passé comme un concours blanc (aucune correction, XP ni tuteur avant la fin), évaluation adaptative (arrêt à SE ≤ 0,5 ou 30 questions), entraînement ciblé sur les trois chapitres les plus faibles, qui part de l'état de l'apprenant calculé sur ses sessions précédentes (niveau par chapitre rattaché au niveau global) et utilise des difficultés apprises en ligne à partir des réponses (interrupteur `QUIZ_DIFFICULTE_EN_LIGNE`, défaut `melange` ; voir [docs/demarrage_froid.md](docs/demarrage_froid.md)), leçons par chapitre, révisions espacées (Leitner), concours blancs chronométrés sur un vrai sujet, banque d'annales filtrable avec « Mes erreurs ». Correction immédiate avec explication et, quand une résolution indépendante est d'accord avec la réponse retenue, une **correction détaillée** pas à pas ; après une mauvaise option, un retour **« Ce qui a pu se passer »** (erreur probable, sans donner la réponse), agrégé dans la carte « Erreurs fréquentes » ; **tuteur IA** (indices en trois niveaux sans donner la réponse, « Pourquoi ? » après la réponse ; quota par élève, plafond de dépense quotidien, désactivé pendant un concours blanc ; il a besoin d'une clé d'API Anthropic créditée, sinon il affiche un message d'indisponibilité) ; barème du concours (+2 / −1 / 0) et option « je ne sais pas », exercices similaires, signalement d'une erreur, retour « trop facile / adapté / trop difficile ». Tableau de bord : niveau par matière et par chapitre, historique, points forts et faibles, recommandation, gain entre les deux diagnostics (gain brut et gain normalisé de Hake), score estimé. Progression : XP, niveaux, série quotidienne, calendrier d'activité, badges, classement hebdomadaire.

**Validateur.** File des questions à relire, triée par priorité (signalements, corrigé publié faux, chapitre mis en doute par le classement automatique, faible confiance d'extraction, réponse résolue par le modèle). Les désaccords de la résolution indépendante ont leur filtre. Écran côte à côte : page scannée d'origine (lien signé, valable 4 h) et transcription modifiable avec aperçu des formules. Chapitre suggéré par le classifieur du microservice IA, avec sa confiance. Chaque correction entre, champ par champ, dans le registre d'erreurs. **Audit** à l'aveugle d'un échantillon aléatoire de la banque (`/validation/audit` : le relecteur répond avant de voir la réponse stockée ; voir [docs/audit_banque.md](docs/audit_banque.md)). Journal des décisions du moteur avec leur score de confiance, statistiques, recalibrage (`python manage.py calibrer`). Le registre sert au recalibrage, à la relecture et au réentraînement du classifieur de chapitres (`python -m ml.chapitres.boucle`), qui n'a encore tourné que sur des corrections synthétiques ; aucun modèle génératif n'est affiné.

## Pipeline de la banque de questions

Voir [docs/pipeline.md](docs/pipeline.md). En bref : les 155 fichiers d'annales sont rendus en 413 pages et regroupés en 33 tâches ; `pipeline/extraire.py` les transcrit avec un modèle de vision au choix (Gemini, Claude ou toute API compatible OpenAI, y compris un modèle local), avec le validateur de la banque dans la boucle, un cache et un journal des coûts. `pipeline/evaluer_extraction.py` mesure sa qualité sur le jeu de référence.

```bash
python pipeline/extraire.py --toutes --simulation      # plan des appels, sans coût
# 1. mesurer d'abord le modèle sur le jeu de référence (2 tâches, quelques centimes)
python pipeline/extraire.py --fournisseur gemini --taches ensa-2025,ensam-2013-maths --sortie data/extraction/evaluation
python pipeline/evaluer_extraction.py data/extraction/evaluation
# 2. puis tout le reste (les fichiers existants ne sont jamais écrasés sans --ecraser)
python pipeline/extraire.py --fournisseur gemini --toutes
python pipeline/recadrer_figures.py && python pipeline/plongements.py && python pipeline/verifier_cas.py
cd backend && python manage.py importer_questions && python manage.py creer_formes --reinitialiser && python manage.py synchroniser_ia
```

La clé d'API (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY` ou `OPENAI_API_KEY`) se place dans l'environnement, jamais dans le dépôt.

## État actuel

| Élément | État |
|---|---|
| Banque | **1 866 questions** de 155 fichiers d'annales (ENSA 2015–2025 : 400 ; ENSAM 2007–2025 : 1 466 ; 845 maths, 978 physique, 43 chimie ; 906 QCM, 960 réponses courtes), **toutes au statut « à valider »** : aucune n'a encore été relue par un humain. 1 776 extraites par le pipeline (Claude Opus 5.5) et 90 transcrites par agent (jeu de référence, non encore validé par un humain). 1 244 questions servent à l'entraînement (doublons et questions dépendantes écartés). Les quiz servent les questions « à valider » tant que `QUIZ_QUESTIONS_A_VALIDER=1`. |
| Formes diagnostiques | 2 × 20 questions en mathématiques et 2 × 20 en physique-chimie (`creer_formes`), réparties en serpentin par chapitre et difficulté. Un diagnostic est une mesure propre, comme un concours blanc : aucune correction, aucun point, XP ou θ renvoyé par l'API et pas de tuteur avant la fin ; la correction complète arrive au bilan. Reste un canal : les XP du profil et les cartes de révision bougent à chaque réponse (rapport technique, section 4). |
| Corrigés publiés | Selon l'agent transcripteur, le corrigé manuscrit ENSAM 2013 se trompe sur 10 des 31 questions distinctes (les 19 questions communes aux épreuves SM et SE comptées une fois) : à confirmer par un validateur. Le corrigé ENSA 2025 ne résout que Q1 à Q4. |
| Plongements | multilingual-e5-base sur GPU ; 290 paires de doublons (épreuves SM/SE identiques, copies « archive »). Le vote des 7 plus proches voisins retrouve le chapitre dans 73,1 % des cas en leave-one-out (`data/embeddings/analyse.json`), chiffre flatté par les questions d'un même exercice : 63,8 % en validation croisée groupée. |
| Classifieur de chapitres | e5-base gelé + régression logistique : 74,6 % d'accord avec le chapitre annoté (dans la matière, validation croisée groupée) contre 63,8 % pour le kNN, confiance calibrée (ECE 0,020). Servi par le microservice IA (`/chapitres/predire/{cle}`), chaque prédiction journalisée avec sa confiance ; la file reçoit la suggestion hors pli. Étiquettes non relues : c'est un accord, pas une exactitude. Voir [docs/classifieur_chapitres.md](docs/classifieur_chapitres.md). |
| Difficulté | Niveau de 1 à 5 proposé par le modèle d'extraction en lisant l'énoncé, ni mesuré sur des élèves ni validé. Aucune méthode « sans élèves » essayée sur les questions NAEP (classe simulée avec Qwen3 ou Gemma-2-9b, foule de 11 modèles) n'a retrouvé les corrélations publiées ; la meilleure est près de 0,3 (`ml/sorties/resultats/foule_naep_resume.csv`). Rien n'a été appliqué à notre banque. Le produit apprend donc les difficultés en ligne à partir des réponses (rapport technique, sections 3 à 5). |
| Démarrage à froid | En simulation, avec des difficultés peu informatives (σ = 10), l'avantage de l'entraînement sur l'aléatoire tombe à +0,006 ; l'apprentissage en ligne des b le remonte à +0,010 / +0,011, sans tout rattraper. Bras « mélange + en ligne » branché dans le produit, interrupteur `QUIZ_DIFFICULTE_EN_LIGNE` (`non`, `en_ligne`, `melange` par défaut). Voir [docs/demarrage_froid.md](docs/demarrage_froid.md). |
| Calcul formel | niveau 1 sur 1 866 questions (10 réponses vérifiées par calcul direct, 231 réponses courtes cohérentes avec leur valeur numérique et 13 incohérentes, 51 anomalies de QCM) ; niveau 2 sur 505 questions de maths (programmes SymPy écrits par Claude Sonnet 5.5, exécutés dans le bac à sable, 1,33 $) : 308 vérifiées, 26 en désaccord. Au total 311 réponses vérifiées et 38 désaccords. Croisé avec la résolution indépendante : 259 questions confirmées par les deux méthodes ; 12 où les deux contredisent la réponse retenue (à relire en premier). |
| Extraction (coût réel) | Mesure sur le jeu de référence (Haiku, Sonnet, Opus 5.5) : 3,80 $. Extraction des 31 autres tâches avec Opus 5.5 en lots à −50 % : 29,91 $. **Total : 33,71 $** (journal `data/extraction/journal.jsonl`). Qualité mesurée d'Opus 5.5 sur la référence : 0,6 % d'erreur caractère médiane (moyenne 5,0 %), 98 % de propositions identiques, 84 % d'accord sur la réponse (accord, pas exactitude ; `data/extraction/evaluation.json`). |
| Corrections détaillées | 1 324 questions résolues à l'aveugle par Claude Opus 5.5 : 1 185 en accord avec la réponse retenue (89,5 % des 1 324, montrées aux élèves), 67 en désaccord (envoyées en validation), 72 incertaines ; les 542 autres questions (copies, questions dépendantes) n'ont pas été résolues. Une erreur de la banque déjà confirmée à la main (ensam-2021-maths-q28). Coût : 13,35 $. |
| Retours sur les mauvaises options | Diagnostic de chaque mauvaise option des QCM confirmés (Claude Sonnet 5.5). Fuites mesurées sur deux étalons de 144 retours (3 annotateurs automatiques indépendants, des agents Claude distincts, vote majoritaire ; ce n'est pas un étalon humain) : 42 % et 44 % des retours bruts fuyaient. Juge retenu : F1 0,76, κ 0,58 sur l'étalon de test. Après réécriture et second jugement, **1 731 retours gardés sur 622 questions** ; le juge laisse encore passer des fuites (rappel 0,71). Voir [docs/pipeline.md](docs/pipeline.md). Un détecteur de fuites entraîné localement ne remplace pas le juge : F1 0,61 pour le modèle choisi d'avance, au niveau de « tout fuit » (0,62) ([docs/detecteur_fuites.md](docs/detecteur_fuites.md)). |
| Audit humain | Kit prêt : campagne de 150 questions tirées au hasard (stratifiées, 40 en double relecture) sur 1 602 éligibles, réponse à l'aveugle d'abord, taux d'erreur avec intervalle de Wilson et κ. **Aucune relecture faite.** Voir [docs/audit_banque.md](docs/audit_banque.md). |
| Modèle de l'apprenant | Niveau par chapitre rattaché au niveau global, avec mémoire entre sessions (`POST /apprenant/etat`), utilisé par l'entraînement seulement. En simulation, il prédit mieux la réponse suivante ; l'effet sur le gain de Hake n'est net que sous un modèle d'apprentissage sur quatre (BKT). Voir [docs/modele_apprenant.md](docs/modele_apprenant.md). |
| Astuces | Étiquettes brutes « astuce » pour 1 182 questions (Claude Haiku 5.5, `data/astuces/`) ; taxonomie et classifieur (`ml/astuces/`) non exécutés jusqu'au bout ; rien n'est validé. |
| Expériences ML (hors produit) | Traçage de connaissances : AUC publiées retrouvées sur XES3G5M (un pli) ; le texte des questions n'aide pas au démarrage à froid. Foule synthétique : pilote Qwen3-1.7B, Spearman +0,41 [0,18 ; 0,61] sur 60 questions XES3G5M (sans jeu de rôle). Voir [docs/tracage_connaissances.md](docs/tracage_connaissances.md) et le rapport technique, sections 5 et 8. |
| Coût total de l'API Claude | **53,78 $** au journal `data/extraction/journal.jsonl` (extraction 33,71 $, corrections 13,35 $, calcul formel de niveau 2 1,33 $, juge d'équivalence 0,01 $, diagnostic des options 2,21 $, juge de fuites 1,71 $, réécriture des retours 0,97 $, astuces 0,49 $). Hors journal : tuteur (~0,0003 $ par indice) et GPU Modal des expériences. La clé actuelle n'a plus de crédit. |
| Tests | Suites complètes relancées le 14 décembre : API 462 passants + 1 ignoré, microservice IA + moteur + simulation 163, pipeline 121, `ml/` 104 ; interface : `tsc` et `eslint` sans erreur. |
| Simulation | voir [docs/simulation_apprentissage.md](docs/simulation_apprentissage.md) : la politique d'entraînement sur les 3 chapitres les plus faibles gagne ou fait jeu égal dans les 24 cas (15 victoires, 0 défaite) face à l'ancienne ; c'est la politique par défaut. Sur une banque de la taille réelle, l'ancienne (un seul chapitre) arrivait dernière sous BKT. Le CAT de mesure reste meilleur sous les modèles de dérive. Ce sont des gains simulés sous des modèles d'apprentissage choisis, pas une mesure de l'apprentissage. |
| Boucle de rétroaction | voir [docs/boucle_retroaction.md](docs/boucle_retroaction.md) : le recalibrage par les réponses fait passer l'erreur sur les difficultés de 1,02 à 0,56 (0,20 au-delà de 20 réponses par question) ; relire dans l'ordre de priorité trouve 43 % des erreurs injectées en 200 relectures, contre 13 % au hasard (simulation, sous hypothèses explicites). |
| Interface | Identité Sillage : thème clair et sombre (contrastes ≥ 4,5:1 calculés), logo, mouvements discrets (mouvement réduit respecté) ; règles dans `DESIGN.md`. |

## Documentation

- [Rapport technique](docs/rapport_technique.md) (structuré sur la fiche du projet, avec ce que nous affirmons et n'affirmons pas)
- [Démonstration en 10 minutes](docs/demo.md)
- [Cahier des charges v1.1](docs/cdc/cahier_des_charges_v1.1.pdf)
- [Architecture](docs/architecture.md) (C4, séquence, validation humaine, modèle de données)
- [Pipeline de la banque](docs/pipeline.md)
- [Simulation de l'apprentissage](docs/simulation_apprentissage.md)
- [Démarrage à froid et difficultés apprises en ligne](docs/demarrage_froid.md)
- [Précision du niveau et difficultés de départ corrigées](docs/precision_niveau.md) (interrupteur `IRT_DIFFICULTES`)
- [Modèle de l'apprenant](docs/modele_apprenant.md)
- [Classifieur de chapitres](docs/classifieur_chapitres.md) (servi par le microservice IA, boucle de réentraînement)
- [Détecteur de fuites entraîné](docs/detecteur_fuites.md) (résultat négatif)
- [Audit de la banque à l'aveugle](docs/audit_banque.md)
- [Boucle de rétroaction](docs/boucle_retroaction.md)
- [Traçage de connaissances](docs/tracage_connaissances.md) (hors application)
- [Vérification par calcul formel](docs/verification_cas.md)
- [Produit étudiant](docs/produit_etudiant.md)
- [Revue de littérature](docs/reports/Adaptive%20quiz%20literature%20review.md) (en anglais, avec un erratum en tête)
- [Journal de session](docs/session_log.md) (en anglais)
- API : `/api/docs/` (Swagger) ; microservice : `/docs`
