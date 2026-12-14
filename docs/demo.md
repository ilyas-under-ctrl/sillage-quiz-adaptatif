# Démonstration en 10 minutes

Script de démonstration de Sillage pour Pr. Hosni. Chaque étape renvoie à une ligne de la fiche du projet n°30. Le parcours a deux rôles, l'élève puis le validateur, et se termine sur la baseline.

> **Données simulées.** L'élève de démonstration `demo-eleve` (« Élève de démonstration ») a un historique **produit par un élève virtuel**, pas par une personne. Il sert à montrer les écrans. Ses scores, son gain entre diagnostics et ses erreurs ne sont **pas** des résultats et ne doivent jamais être cités comme tels. Les résultats du projet sont dans [rapport_technique.md](rapport_technique.md).

## 0. Préparer (avant la séance)

### Démarrer la plateforme

**Avec Docker** (base PostgreSQL, service IA, API, interface) :

```bash
cp .env.example .env            # puis remplacer les valeurs « change-me », dont DEMO_MOT_DE_PASSE
docker compose up --build
docker compose exec backend python manage.py creer_parcours_demo
```

**En développement** (SQLite, sans Docker), trois terminaux depuis la racine du dépôt (PowerShell) :

```powershell
# 1. service IA (à démarrer EN PREMIER : voir « Mode dégradé » plus bas)
cd services/ia; ..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8200

# 2. API
cd backend
Copy-Item db.sqlite3 db.sqlite3.bak-avant-demo        # la démonstration écrit dans la base (corrections)
$env:DEMO_MOT_DE_PASSE = "<mot de passe de démonstration>"
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py creer_demo
..\.venv\Scripts\python.exe manage.py synchroniser_ia
..\.venv\Scripts\python.exe manage.py creer_parcours_demo
..\.venv\Scripts\python.exe manage.py runserver 8100

# 3. interface
cd frontend; pnpm dev
```

| Quoi | Docker | Développement |
|---|---|---|
| Interface (élève et validateur) | http://localhost:5180 | http://localhost:5180 (Vite relaie `/api` et `/media` vers 8100) |
| API, documentation Swagger | http://localhost:8100/api/docs/ | http://localhost:8100/api/docs/ |
| Service IA, documentation OpenAPI | http://localhost:8200/docs | http://localhost:8200/docs |

Comptes : `candidat`, `validateur`, `admin` (commande `creer_demo`) et `demo-eleve` (commande `creer_parcours_demo`), tous avec le mot de passe `DEMO_MOT_DE_PASSE`. Connexion : http://localhost:5180/connexion.

### L'élève de démonstration

`python manage.py creer_parcours_demo` (fichier `backend/progression/management/commands/creer_parcours_demo.py`) :

- remet à zéro les données de ce seul compte, puis rejoue trois semaines de travail en maths avec les fonctions de l'application (`quiz.services`, `progression.services`) à des dates passées : accueil fait, diagnostic (première forme) il y a 20 jours, treize leçons et entraînements, des révisions des cartes dues, puis le second diagnostic (l'autre forme) **aujourd'hui** ;
- l'élève virtuel suit la règle de dérive de `services/ia/simulation/apprentissage.py` (niveau différent par chapitre, qui progresse avec l'entraînement), réécrite en Python pur dans la commande ;
- **dates relatives au jour du lancement** : relancer la commande le jour de la démonstration (série, cartes dues, « aujourd'hui »). Elle est idempotente ;
- affiche le mode utilisé et des comptes de contrôle, et refuse (en annulant tout) si un écran resterait vide.

Exemple de sortie (14/12/2026, base de développement, service IA lancé sur le port 8200, « Mode : service IA joignable ») : 25 sessions (2 diagnostics, 6 entraînements, 7 leçons, 10 révisions), 284 réponses simulées dont 189 justes, 18 jours actifs, série de 18 jours, diagnostics forme A puis B à 50 % puis 70 % (gain de Hake 0,400, **simulé**), 2 230 XP (niveau 7), 6 badges, 39 cartes de révision dont 20 dues aujourd'hui, 37 erreurs expliquées, 15 chapitres avec un niveau dans le tableau de bord. Un essai antérieur du même jour (copie de la base, moteur appelé en mémoire) avait donné 283 réponses, 50 % puis 65 % et 14 chapitres : les nombres dépendent du jour, de la base et du mode. Sans service IA (mode dégradé), un essai a donné 286 réponses, 50 % puis 80 % et 43 cartes dues. Avec d'autres graines, le gain simulé peut être négatif : 20 questions par forme, c'est peu.

**Mode dégradé.** Si le service IA ne répond pas, l'application se replie (tirage aléatoire, estimation par taux de réussite, voir `backend/quiz/ia.py`) et la commande l'annonce (« Mode : DÉGRADÉ »). Dans ce mode, le tableau de bord n'a **pas de niveau par chapitre**, donc pas de points forts ni de points faibles, et le journal des décisions reste vide. Démarrer le service IA avant de lancer la commande, puis vérifier que la sortie dit « service IA joignable ».

**À savoir avant de montrer :**

- **Classement.** Le classement de la semaine n'exclut aucun compte : `demo-eleve` y apparaît dès qu'il a des XP dans la semaine en cours (c'est le cas, son second diagnostic est daté d'aujourd'hui). Le dire si l'écran est montré.
- **Calibration.** `calibrer` ignore les réponses de `demo-eleve`. En revanche, le compteur « réponses » des statistiques du validateur et le journal des décisions du service IA comptent ses réponses et ses sessions.
- **Tuteur.** Les indices et le « Pourquoi ? » appellent l'API Anthropic. Sans clé créditée, l'interface affiche « Indices indisponibles » : c'est le cas aujourd'hui. Le bloc « Ce qui a pu se passer » ne dépend pas de l'API, car il est stocké dans la banque.
- **Pages scannées.** Les images des annales ne sont pas versionnées. Sans `python pipeline/render_pages.py` et `python pipeline/recadrer_figures.py`, l'écran côte à côte n'affiche pas la page.
- **Validation.** Aucune des 1 866 questions n'est validée par un humain (toutes « à valider ») ; les quiz les proposent parce que `QUIZ_QUESTIONS_A_VALIDER=1`.

## 1. Élève (≈ 5 min)

Fiche : « quiz adaptatifs (difficulté ajustée en fonction des réponses) », « suivi de l'évolution des scores (tableau de bord, points forts et points faibles) », indicateur « progression des scores entre deux tests diagnostiques ».

1. **Diagnostic (1 min), compte `candidat`.** À la première connexion, l'élève passe par l'accueil http://localhost:5180/bienvenue (objectif quotidien, concours visé, date). Puis http://localhost:5180/quiz/nouveau?mode=diagnostic, Mathématiques. Montrer la forme fixe de 20 questions (A ou B selon l'élève, la seconde sera l'autre forme), le barème du concours +2 / −1 / 0 et « je ne sais pas ». Montrer qu'un diagnostic est un test propre, comme un concours blanc : pas de correction après la réponse, pas de tuteur, pas de XP, on passe directement à la question suivante ; la correction complète n'arrive qu'au bilan. C'est le protocole supposé par la simulation (voir le rapport, section 4). Répondre à deux ou trois questions puis quitter. Un diagnostic abandonné ne compte pas, la forme reste à faire et sa correction reste cachée.
2. **Entraînement adaptatif (1 min 30), compte `demo-eleve`.** Accueil http://localhost:5180/ : niveau, série, objectif du jour, révisions dues, unité recommandée. Puis http://localhost:5180/quiz/nouveau?mode=entrainement, Mathématiques. Le moteur part de l'état de l'élève (sessions précédentes) et choisit dans ses trois chapitres les plus faibles.
   - Sur une question, cliquer **Demander un indice** : trois niveaux qui ne donnent pas la réponse. Sans clé créditée, le message d'indisponibilité s'affiche.
   - Sur un **QCM**, choisir une option fausse : le bloc **« Ce qui a pu se passer »** donne l'erreur probable et un retour ciblé, sans la réponse. Il n'apparaît que sur un QCM dont la réponse est confirmée par la résolution indépendante et dont l'option a un retour. Sinon, passer au QCM suivant.
   - Après la réponse : correction, correction détaillée vérifiée quand elle existe, exercices similaires.
3. **Progrès (1 min 30), compte `demo-eleve`.** http://localhost:5180/progres : niveau et XP, calendrier d'activité (trois semaines), score estimé au concours, **gain entre diagnostics** (gain brut et gain normalisé de Hake, simulés), « Erreurs fréquentes » (catégories d'erreurs derrière les options fausses), badges, puis « Niveau par matière » : niveau par chapitre et carte « Forces et faiblesses » (**Points forts** et **À travailler**). Cette carte est vide si la commande a tourné en mode dégradé.
4. **Parcours (30 s).** http://localhost:5180/parcours/mathematiques : une unité par chapitre, couronnes, leçons terminées, unité recommandée ; ouvrir un chapitre pour l'historique de son niveau et ses annales. Révisions : http://localhost:5180/revisions (cartes de Leitner dues ; une vingtaine pour l'élève de démonstration, pas « quelques-unes » : c'est la dynamique réelle des boîtes après trois semaines d'erreurs).
5. **Banque d'annales (30 s).** http://localhost:5180/banque : filtres par concours, année, matière, chapitre ; « Mes erreurs ». Concours blancs chronométrés : http://localhost:5180/concours-blancs.

## 2. Validateur (≈ 3 min 30)

Fiche, règle 3 : « chaque décision du modèle passe par une interface de validation humaine ; les corrections sont enregistrées dans un registre d'erreurs ». Compte `validateur`.

1. **File de validation (45 s).** http://localhost:5180/validation : les questions triées par priorité (signalements, corrigé publié faux, chapitre mis en doute par le classement automatique, faible confiance d'extraction, désaccord de la résolution indépendante). Filtre des désaccords.
2. **Page scannée et transcription (1 min).** Ouvrir une question (exemple : `ensam-2021-maths-q28`, erreur de la banque déjà repérée à la main ; http://localhost:5180/validation/ensam-2021-maths-q28). À gauche la page d'origine (lien signé, valable 4 h), à droite la transcription modifiable avec l'aperçu des formules. Montrer le **chapitre suggéré** et sa **confiance** : ils viennent du classifieur de chapitres entraîné (e5 gelé + régression logistique, 74,6 % d'accord avec l'annotation contre 63,8 % pour l'ancien vote des voisins), probabilité hors pli et calibrée ; une suggestion différente de l'annotation fait remonter la question dans la file. Le modèle servi se lit sur http://localhost:8200/docs (`GET /chapitres/modele`, `GET /chapitres/predire/{cle}`). Voir [classifieur_chapitres.md](classifieur_chapitres.md).
3. **Correction → registre d'erreurs (45 s).** Corriger un champ (chapitre, réponse ou énoncé) et enregistrer. Puis http://localhost:5180/validation/registre : la correction y figure champ par champ (valeur proposée, valeur corrigée, confiance du système, source de la décision). Ce registre alimente le recalibrage (`python manage.py calibrer`) et, pour les corrections de chapitre, la boucle de réentraînement du classifieur (`python -m ml.chapitres.boucle`), qui n'a encore tourné que sur des corrections **synthétiques** ; aucun modèle génératif n'est affiné. Cette correction est une vraie écriture dans la base : d'où la sauvegarde de l'étape 0.
4. **Journal des décisions du moteur (30 s).** http://localhost:5180/validation/decisions-ia : chaque choix de question avec sa session, sa politique, θ, l'erreur type, le nombre de candidates et son **score de confiance**. Le journal est vide si le service IA était arrêté. Même journal dans l'API du service : http://localhost:8200/docs (`GET /decisions`).
5. **Audit à l'aveugle (45 s).** http://localhost:5180/validation/audit (onglet « Audit »). Il sert une question d'un **échantillon aléatoire** stratifié de la banque (campagne `creer_audit --n 150 --graine 30 --double 40`, déjà tirée le 14/12). D'abord le scan et la transcription **sans** réponse, explication ni chapitre : le relecteur donne sa propre réponse (touches 1 à 6, 0 pour « je ne sais pas », Entrée), qui est figée. Ensuite seulement la réponse stockée est révélée et il juge l'énoncé, la réponse et le chapitre, en corrigeant si besoin (la correction entre au registre). Le serveur refuse de révéler la réponse avant. Résultats : http://localhost:5180/validation/audit/resultats (taux d'erreur repondéré avec intervalle de Wilson, κ entre relecteurs). **Aucune relecture n'a encore été faite** : la page de résultats est vide, et répondre pendant la démonstration écrit une vraie relecture dans la campagne (d'où la sauvegarde de l'étape 0). Voir [audit_banque.md](audit_banque.md).

6. **Statistiques (option).** http://localhost:5180/validation/statistiques et http://localhost:5180/validation/signalements.

## 3. Où montrer la baseline (≈ 1 min)

Fiche : « Baseline : quiz statiques à difficulté fixe, questions tirées aléatoirement » ; règle 1 : baseline d'abord.

- **Dans le produit**, compte `validateur` (les baselines sont refusées aux élèves, réponse 403) : http://localhost:5180/quiz/nouveau?mode=aleatoire (« Baseline : aléatoire », questions tirées au hasard) et `?mode=staircase` (plus difficile après une bonne réponse, plus facile après une erreur). Les comparer à `?mode=entrainement`.
- **Dans les résultats** : la comparaison avec l'aléatoire sur l'indicateur du professeur est faite **en simulation**, sous quatre modèles d'apprentissage. Voir [simulation_apprentissage.md](simulation_apprentissage.md) et le rapport, section 4. Ce sont des gains **simulés sous hypothèses**. Le gain de `demo-eleve` n'est pas une mesure.
- **L'interrupteur de difficulté** : `QUIZ_DIFFICULTE_EN_LIGNE` dans `.env` (`non`, `en_ligne`, `melange` par défaut), lu au démarrage de l'API, donc à changer puis relancer l'API. Avec `melange`, l'entraînement apprend les difficultés à partir des réponses et le journal des décisions (http://localhost:5180/validation/decisions-ia) montre la politique `entrainement_melange` ; avec `non`, l'entraînement revient à `entrainement`, sans apprentissage des b. Diagnostics, adaptatif et concours blancs n'en dépendent pas. Justification, en simulation seulement : [demarrage_froid.md](demarrage_froid.md).
- **Dans le code** : `services/ia/irt_engine/selection.py` (baselines aléatoire et staircase à côté de la sélection par information de Fisher et de l'entraînement).

## 4. Questions fréquentes (≈ 1 min de réserve)

- **Les scores de l'élève de démonstration ?** Simulés, faits pour remplir les écrans ; voir l'encadré du début.
- **Le modèle renvoie-t-il un score de confiance ?** Oui pour chaque décision du moteur (journal des décisions), et pour l'extraction et le classement des questions (file du validateur).
- **Conteneur isolé avec sa base ?** Le moteur IRT : oui (service FastAPI, base SQLite dédiée, voir [architecture.md](architecture.md)). Le tuteur : non, il tourne dans l'API Django.
- **Documentation de l'API ?** Swagger : http://localhost:8100/api/docs/ ; service IA : http://localhost:8200/docs.
