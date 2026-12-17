# Sillage — rapport technique

Projet n°30 (thème 4 : IA dans l'éducation), ENSAM Meknès, filière IA. Encadrant : Pr. Hosni. Équipe : Ilyas BENSAID, Djibril SALL. Branche `produit-complet`, état du 14 décembre 2026.

Ce rapport suit la fiche du projet. Il ne cite que des chiffres déjà présents dans le dépôt, avec le fichier d'où ils viennent.

**Résumé honnête.** La plateforme fonctionne de bout en bout : banque de 1 866 questions extraites des annales, moteur IRT, quiz adaptatifs avec apprentissage en ligne des difficultés, tableau de bord, file de validation humaine avec chapitre suggéré par un classifieur entraîné, kit d'audit à l'aveugle et registre d'erreurs. Aucun élève réel ne l'a encore utilisée et aucune question n'a encore été validée ni auditée par un humain. Tout ce qui concerne la progression des scores vient donc de **simulations**, qui servent de filtre entre politiques et non de mesure d'un effet sur l'apprentissage. Deux essais d'apprentissage automatique donnent un résultat négatif, rapporté tel quel : la difficulté « sans élèves » (section 5) et le détecteur de fuites entraîné (section 7).

---

## 1. Problème et fiche du projet

La fiche demande une plateforme de préparation proposant des quiz adaptatifs (difficulté ajustée aux réponses), une banque d'annales par concours et par matière, et un suivi de l'évolution des scores (tableau de bord, points forts et points faibles). Baseline : quiz statiques à difficulté fixe, questions tirées aléatoirement. Indicateur : maximiser la progression des scores entre deux tests diagnostiques.

| Exigence | Où dans le dépôt | État |
|---|---|---|
| Quiz adaptatifs | `services/ia/irt_engine`, `services/ia/app/politiques.py`, `backend/quiz/services.py` | en place |
| Banque d'annales par concours et matière | `pipeline/`, `data/questions/`, écran « Banque » | 1 866 questions, toutes « à valider » |
| Suivi des scores, points forts et faibles | `GET /api/tableau-de-bord/`, écran « Progrès » | en place |
| Deux tests diagnostiques, progression | formes A et B (`creer_formes`), gain brut et gain de Hake | en place, tests propres (section 4) ; aucune mesure réelle |

**Les règles générales de la fiche, règle par règle.**

| Règle | Ce qui existe | Ce qui manque encore |
|---|---|---|
| 1. Baseline d'abord | politiques `aleatoire` et `staircase` dans le moteur et l'API (réservées à l'équipe) ; chaque politique comparée à l'aléatoire en simulation (section 4) ; le classifieur de chapitres comparé au kNN et à la classe majoritaire, le détecteur de fuites aux références constantes et à une règle (sections 7 et 8) | aucune comparaison sur de vrais élèves |
| 2. Chaque modèle dans un conteneur, avec sa base et un score de confiance | moteur IRT et classifieur de chapitres dans le conteneur `ia` (FastAPI, SQLite dédiée) ; chaque sélection et chaque prédiction de chapitre journalisée avec sa confiance (`GET /decisions`) | le classifieur partage le conteneur et la base du moteur ; la règle d'apprentissage en ligne des difficultés tourne dans l'API Django (`backend/quiz/difficulte_en_ligne.py`) ; **le tuteur tourne dans le conteneur Django** et appelle une API externe ; les modèles du pipeline (extraction, résolution, juge de fuites) tournent hors ligne, sans conteneur |
| 3. Validation humaine, registre d'erreurs qui nourrit le réentraînement | file de validation, écran côte à côte, registre `CorrectionValidation`, export `exporter_corrections` ; kit d'audit à l'aveugle (150 questions tirées) ; boucle registre → réentraînement → rechargement à chaud du classifieur (`ml.chapitres.boucle`) ; recalibrage des difficultés (`calibrer`) | **aucun humain n'a encore relu la banque** : registre vide, audit non commencé ; la boucle de réentraînement n'a tourné que sur une copie, avec 0 correction réelle puis 40 corrections **synthétiques** ; aucun fine-tuning des modèles génératifs |
| 4. Documentation | `README.md`, Swagger `/api/docs/` et `/docs`, `docs/architecture.md` (Mermaid), un document par expérience (`docs/`) | — |

## 2. Données

**Pipeline** (`docs/pipeline.md`). 155 fichiers d'annales (ENSA 2015–2025, ENSAM 2007–2025) rendus en 413 pages et regroupés en 33 tâches ; transcription par un modèle de vision avec le validateur de la banque dans la boucle ; figures recadrées ; plongements `multilingual-e5-base` ; vérification par calcul formel ; résolution indépendante à l'aveugle. Toutes les questions sortent au statut « à valider ».

**Chiffres de la banque** (`README.md`, base `backend/db.sqlite3`). 1 866 questions : 845 maths, 978 physique, 43 chimie ; 906 QCM, 960 réponses courtes. 1 776 extraites par le pipeline (Claude Opus 5.5), 90 transcrites par agent (jeu de référence). 1 244 questions servent à l'entraînement (doublons, questions dépendantes et formes A/B écartés). Formes diagnostiques : 2 × 20 questions en mathématiques et 2 × 20 en physique-chimie.

**Qualité de l'extraction** (`data/extraction/evaluation.json`), mesurée contre le jeu de référence de 90 questions, lui-même transcrit par un agent et **non validé par un humain** : erreur caractère médiane de l'énoncé 0,6 % (moyenne 5,0 %, 13 énoncés au-delà de 10 %), propositions identiques 97,9 %, accord sur la réponse 84,4 %, sur le chapitre 97,8 %. Ce sont des accords entre deux transcriptions, pas des exactitudes.

**Vérifications automatiques.**

- Calcul formel (`README.md`, `docs/verification_cas.md`, `data/extraction/bilan_cas.txt`) : 311 réponses vérifiées, 38 désaccords au total (niveaux 1 et 2).
- Résolution indépendante à l'aveugle par Claude Opus 5.5 (`docs/pipeline.md`, base) sur les 1 324 questions utilisables : 1 185 accords (89,5 % **des 1 324**), 67 désaccords (5,1 %), 72 incertaines (5,4 %). Les 542 autres questions (copies, questions dépendantes) n'ont pas été résolues. C'est la même famille de modèles que l'extraction : un accord n'est pas une exactitude. Sur 5 désaccords relus à la main, 1 seul était une vraie erreur de la banque (`ensam-2021-maths-q28`).
- Croisement : 259 questions confirmées par les deux méthodes, 12 où les deux contredisent la réponse retenue (`README.md`).
- Corrigés publiés : le corrigé manuscrit ENSAM 2013 serait faux sur 10 des 31 questions distinctes, selon l'agent transcripteur (à confirmer).

**Difficulté.** La difficulté de chaque question (niveau entier de 1 à 5) a été **proposée par le modèle d'extraction** en lisant l'énoncé, puis convertie en b = −2 à +2 (`backend/quiz/management/commands/calibrer.py`). Elle n'a été ni mesurée sur des élèves ni validée. La section 5 explique pourquoi la littérature juge cette méthode faible.

## 3. Le moteur adaptatif

**Modèle de réponse** (`services/ia/irt_engine`). Rasch, 2PL et 3PL ; en production a = 1 et c = 0,25 pour un QCM à quatre choix. Estimation du niveau par EAP, avec erreur standard. Calibration des difficultés par EM marginal, avec un a priori centré sur l'annotation (`POST /calibration`).

**Politiques** (`services/ia/app/politiques.py`, `backend/quiz/services.py`).

| Mode | Politique | Règle |
|---|---|---|
| Diagnostic | forme fixe A ou B | 20 questions, ordre fixe, contrebalancé entre élèves |
| Évaluation adaptative | information de Fisher maximale | arrêt à SE ≤ 0,5 ou 30 questions |
| Entraînement | par défaut `entrainement_melange` avec les difficultés apprises en ligne (interrupteur `QUIZ_DIFFICULTE_EN_LIGNE=melange`) ; `entrainement` = `select_training_multi` avec `non` | questions des 3 chapitres les plus faibles, tirage parmi les 3 plus proches d'une réussite prédite de 0,7 ; le mélange classe les chapitres en combinant taux de réussite et maîtrise IRT, avec un poids IRT n̄/(n̄ + 10) qui croît avec les réponses collectées par question (`docs/demarrage_froid.md`, section 2) |
| Leçon | même politique, un seul chapitre | 8 questions |
| Révisions | boîtes de Leitner (1, 2, 4, 8, 16 jours) | questions ratées |
| Baselines (équipe seulement) | `aleatoire`, `staircase` | tirage au hasard ; plus dur après une réussite |

Les questions des formes A et B sont exclues de l'entraînement. Chaque décision de sélection est journalisée par le microservice avec θ, SE et un **score de confiance** (`GET /decisions`, écran « Décisions IA »).

**Modèle de l'apprenant avec mémoire** (`docs/modele_apprenant.md`, `services/ia/app/modele_apprenant.py`). Niveau global G ~ N(0 ; 1), niveau de chapitre resserré vers G, marche aléatoire entre deux réponses. Calculé au début de chaque session d'entraînement à partir des sessions précédentes (`POST /apprenant/etat`) ; les diagnostics, l'adaptatif et les concours blancs ne le reçoivent jamais. En simulation (graine 2027), la hiérarchie réduit la log-loss de 0,018 à 0,022 par rapport à la méthode par chapitre isolé ; l'effet en aval sur le gain de Hake n'est net que sous BKT (+0,034 [+0,026 ; +0,041] de gain attendu, sans oubli) et nul sous PFA. Sous le contrôle sans apprentissage, la dérive par réponse **dégrade** la prédiction (+0,0019 [+0,0011 ; +0,0026]). Le réglage est à refaire sur données réelles.

**Apprentissage en ligne des difficultés** (`docs/demarrage_froid.md`, section 6 ; `backend/quiz/difficulte_en_ligne.py`, `backend/quiz/difficultes.py`). Après chaque réponse comptée, la difficulté de la question est mise à jour par la règle de l'étude (a priori N(b, 2²) sur une grille [−5 ; 5], vraisemblance 3PL au θ de l'élève avant la réponse, moyenne a posteriori). La b de référence (`Question.b`) n'est jamais écrasée : la valeur apprise va dans `b_en_ligne`. Ne comptent que les réponses notées d'entraînement, de leçon, de révision d'un chapitre et des baselines, la première réponse de chaque élève à la question, hors compte `demo-eleve` ; les diagnostics, l'adaptatif et le concours blanc gardent la b de référence et ne la déplacent pas. Un test rejoue 400 réponses simulées dans le code de l'étude et dans celui du produit : mêmes b à 10⁻⁹ près. Interrupteur `QUIZ_DIFFICULTE_EN_LIGNE` : `non` (comportement d'avant), `en_ligne`, `melange` (défaut). `calibrer` reste la remise à plat périodique et remet l'état en ligne à zéro.

**Précision du niveau et difficultés de départ** (`docs/precision_niveau.md`, simulation). Sur un diagnostic de 20 questions, le moteur classe bien les élèves (corrélation 0,76 à 0,81 avec le vrai niveau, quelle que soit la qualité des difficultés), mais avec la table d'origine il **sous-estime** leur niveau (biais −0,5 à −1,3) et son intervalle à 95 % ne contient le vrai niveau que dans 38 à 83 % des cas. Recentrer et resserrer les difficultés de départ par matière, avec a ≈ 0,88 pour l'incertitude restante, réduit l'erreur de 22 à 44 % et ramène la couverture à 86–95 % dans les six situations testées (dont une banque plus facile ou plus difficile que les candidats) ; en adaptatif, mieux dans 4 situations sur 6, pour ≈ 3,5 questions de plus. Disponible derrière l'interrupteur `IRT_DIFFICULTES=corrigee` (défaut `note`, comportement d'origine). Le faux progrès entre deux formes de diagnostic (≈ 0,15 à 0,20 pour des élèves qui n'apprennent rien) ne se corrige pas ainsi : seules des réponses d'élèves peuvent mesurer l'écart réel de difficulté entre A et B.

## 4. Évaluation contre la baseline, sur l'indicateur du professeur

**Pourquoi une simulation.** L'indicateur (progression entre deux diagnostics) ne peut être mesuré qu'avec de vrais élèves, et le projet n'en a pas. Nous avons donc simulé des élèves qui apprennent pendant l'entraînement, sous **quatre modèles d'apprentissage concurrents** (dérive sur réussite, dérive avec correction, BKT, PFA), avec le protocole de la fiche : diagnostic A, N questions d'entraînement choisies par une politique, diagnostic B, gain de Hake (`docs/simulation_apprentissage.md`, `services/ia/results/apprentissage_*.csv`). Suivant Doroudi, Aleven et Brunskill (2019), aucun modèle n'est tenu pour vrai : une politique qui perd sous un modèle plausible est suspecte.

**Contrôle.** Sans apprentissage, le gain observé vaut 0,003 [−0,012 ; 0,018] : le protocole ne crée pas de gain artificiel (section 3.1).

**Résultat principal, banque de forme réelle (tailles de chapitres de la vraie banque de maths), N = 60** (section 7.2) : la politique `entrainement` (le défaut avant l'interrupteur de difficulté en ligne) bat la baseline aléatoire sous les quatre modèles (écarts appariés de [+0,005 ; +0,015] sous PFA à [+0,026 ; +0,036] sous la dérive sur réussite). Sur la banque synthétique, elle fait jeu égal avec l'aléatoire sous PFA ([−0,001 ; +0,007]). Face à l'ancienne politique (un seul chapitre), elle gagne ou fait jeu égal dans les 24 cellules (15 victoires, 0 défaite), règle de décision fixée d'avance. Le CAT de mesure reste devant sous les deux modèles de dérive.

**Ordres de grandeur.** Les gains de Hake simulés sont de 0,13 à 0,17 à N = 60 ; les écarts entre politiques de 0,002 à 0,035. Détecter un écart de 0,01 avec des formes de 20 questions demanderait de l'ordre de 14 000 élèves par groupe (section 3.2). Le volume de pratique pèse plus que la politique, en partie par construction des modèles.

**Pire cas : des difficultés sans information** (`services/ia/results/difficulte_inutile.csv`). Le moteur ne voit que b + σ·z. Écart de gain de Hake attendu de `entrainement` avec l'aléatoire, IC à 95 % :

| Modèle d'apprentissage | σ = 0,5 (bonne annotation) | σ = 10 (presque aucune information) |
|---|---|---|
| dérive sur réussite | +0,011 [+0,008 ; +0,014] | +0,004 [+0,001 ; +0,006] |
| dérive avec correction | +0,009 [+0,008 ; +0,011] | +0,004 [+0,002 ; +0,005] |
| BKT | +0,025 [+0,015 ; +0,035] | +0,003 [−0,006 ; +0,013] |
| PFA | +0,003 [+0,001 ; +0,005] | +0,002 [−0,001 ; +0,004] |

Aucun point estimé n'est négatif, mais à σ = 10 l'avantage n'est plus établi sous BKT et PFA : avec de mauvaises difficultés, l'adaptatif rejoint presque l'aléatoire.

**Démarrage à froid et apprentissage en ligne des difficultés** (`docs/demarrage_froid.md`, `services/ia/results/demarrage_froid.csv`). Même protocole (pré-test, 40 questions d'entraînement, post-test), 6 banques × 120 élèves arrivant à la suite, écart avec l'aléatoire en moyenne sur les quatre modèles et sur cinq cohortes (≈ 5 à 43 réponses collectées par question) :

| σ de l'annotation | Défaut statique | Défaut + b en ligne | Mélange + b en ligne (défaut du produit) |
|---|---|---|---|
| 0,5 | +0,014 | +0,013 | +0,014 |
| 3 | +0,008 | +0,011 | +0,012 |
| 10 | +0,006 | +0,010 | +0,011 |

C'est l'apprentissage des b qui fait remonter l'avantage, pas le classement par taux seul (bras robuste : +0,007 à σ = 10). La remontée est partielle : à σ = 10, après ≈ 43 réponses par question, le défaut + en ligne reste 0,002 sous le défaut statique à σ = 0,5. Seuls les écarts avec l'aléatoire ont un IC ; les écarts entre bras sont des écarts de points, non établis. Avec une bonne annotation, l'apprentissage en ligne **dégrade** les b (RMSE 0,59 contre 0,5 en 5e cohorte), d'où son exclusion des modes de mesure. Le bras « mélange + en ligne » est devenu le défaut du produit (section 3) ; les résultats de N = 60 ci-dessus portent sur `entrainement`, la politique servie quand l'interrupteur vaut `non`.

**Ce que la simulation peut et ne peut pas montrer.** Elle montre que, **si** les élèves apprennent comme l'un de ces quatre modèles, la politique ne perd pas contre l'aléatoire et dans quelles cellules elle gagne. Elle ne mesure aucun apprentissage réel : les modèles et leurs paramètres sont des hypothèses non calibrées ; l'oubli, la motivation et l'effet de test ne sont modélisés que partiellement ; la banque « de forme réelle » n'emprunte à la vraie que la taille des chapitres.

**Les diagnostics sont des tests propres, comme le protocole simulé.** La simulation suppose que les tests A et B ne font pas apprendre (aucune correction affichée ; section 5.5 de `docs/simulation_apprentissage.md`). Le produit applique au diagnostic la règle du concours blanc (`Session.correction_masquee`, `backend/quiz/models.py`) : tant qu'il n'est pas terminé, aucune réponse de l'API ne contient la justesse, la bonne réponse, l'explication, la correction détaillée, le retour sur l'option fausse, les points, les XP ni θ (`repondre`, détail et liste des sessions, tableau de bord) ; ses réponses sont exclues du profil d'erreurs, et le tuteur (indices et « Pourquoi ? ») est refusé. Une réponse courte symbolique reste « à juger » et l'élève se juge au bilan, après avoir vu la réponse attendue. La correction complète arrive au bilan. Un diagnostic abandonné ne compte pas et sa correction reste cachée, puisque la même forme est à refaire. Limite restante : les XP du profil, l'activité du jour et les cartes de révision sont mis à jour à chaque réponse, comme pour le concours blanc ; un élève qui irait les consulter en plein test pourrait en déduire la justesse de sa dernière réponse.

**Boucle de rétroaction** (`docs/boucle_retroaction.md`, simulation). Avec une annotation à un logit près (σ = 1), le recalibrage par les réponses fait passer l'erreur sur les difficultés de 1,02 à 0,56 à 5 000 sessions (0,20 sur les questions ayant au moins 20 réponses). Avec peu de réponses (7 par question), il peut dégrader la mesure. Relire dans l'ordre de priorité trouve 43 % des clés fausses injectées en 200 relectures, contre 13 % au hasard, **sous l'hypothèse** d'un lien modéré entre signaux et erreurs, lien qui n'a pas été mesuré.

## 5. Estimer la difficulté sans élèves : la « classe simulée »

**Ce qui est connu aujourd'hui.** Demander directement à un modèle la difficulté d'une question est la méthode qui a produit nos difficultés de 1 à 5 ; la revue de littérature (`docs/reports/Adaptive quiz literature review.md`) la juge faible. La meilleure piste publiée est une « classe simulée » : un modèle joue des élèves de niveaux différents et l'on mesure leur taux de réussite (Acquaye et al. 2026, arXiv 2601.09953, **préprint**, r ≈ 0,7 à 0,8 sur 631 questions NAEP).

**Notre tentative de reproduction** (`ml/foule/`, `ml/sorties/resultats/foule_naep_resume.csv`, détails dans `foule_classe_naep8.json` et `foule_classe_naep12.json`) porte sur les questions NAEP en texte seul : 151 en 8e année, 73 en 12e année. Deux méthodes : la classe simulée (un modèle joue des élèves de quatre niveaux, 100 élèves par question) et une « foule » de 11 modèles différents qui répondent sans jeu de rôle (variante « brut »). Corrélation entre taux de réussite simulé et taux réel, IC à 95 % :

| Essai | Questions | Pearson | Spearman |
|---|---|---|---|
| NAEP 8, Gemma-2-9b, classe « raisonne » | 151 | +0,27 [+0,12 ; +0,41] | +0,27 [+0,13 ; +0,41] |
| NAEP 8, foule de 11 modèles (brut) | 151 | +0,21 [+0,05 ; +0,35] | +0,17 [+0,01 ; +0,33] |
| NAEP 8, foule brute + Gemma en classe (12 modèles) | 151 | +0,23 [+0,07 ; +0,37] | +0,20 [+0,03 ; +0,35] |
| NAEP 8, meilleur modèle seul (Phi-4-mini, brut) | 151 | +0,30 [+0,16 ; +0,43] | +0,31 [+0,17 ; +0,45] |
| NAEP 8, Qwen3 en classe (trois variantes) | 151 | +0,10 à +0,14 | +0,08 à +0,19 |
| NAEP 12, Gemma-2-9b, classe « raisonne » | 73 | +0,11 [−0,14 ; +0,35] | +0,11 [−0,13 ; +0,34] |
| NAEP 12, Qwen3-4B, classe « raisonne » | 73 | −0,08 [−0,29 ; +0,13] | −0,11 [−0,32 ; +0,12] |

Pour comparaison, la publication donne pour Gemma-2-9B en classe 0,61 (8e année) et 0,74 (12e année) (revue de littérature). **Aucun essai ne reproduit les corrélations publiées** ; le meilleur reste près de 0,3. Notre classe est plus petite (100 élèves contre 300), nos descriptions de niveaux et notre sous-ensemble de questions diffèrent, et le code de l'article n'est pas publié. Sur NAEP 12, Qwen3-4B réussit 90 % des réponses quel que soit le niveau joué : les rôles ne se différencient pas. **Rien de ces essais n'a été appliqué à notre banque.**

**Pilote local antérieur** (`ml/sorties/resultats/foule_pilote.csv`, commit 47fac26) : Qwen3-1.7B (quantifié 4 bits), sans jeu de rôle, sur 60 questions XES3G5M : Spearman +0,41 [0,18 ; 0,61] avec le taux de réussite réel. Sur nos annales, Qwen3-0.6B donne −0,11 [−0,38 ; +0,16] (60 questions, référence : difficulté annotée, elle-même non validée).

**Conséquence pour le produit.** Faute d'une méthode « sans élèves » qui tienne sur des données réelles, les difficultés de départ restent la note du modèle d'extraction, et le produit apprend les vraies difficultés des réponses des élèves (apprentissage en ligne, section 3 ; démarrage à froid, section 4).

## 6. Humain dans la boucle et registre d'erreurs

**Ce qui est en place.** File de validation triée par priorité (signalements d'élèves, corrigé publié contredit, chapitre suggéré différent, faible confiance d'extraction, réponse résolue par le modèle, désaccord de la résolution indépendante). Écran côte à côte : page scannée d'origine (lien signé, 4 h) et transcription modifiable. Chaque correction est enregistrée champ par champ dans le registre d'erreurs (`CorrectionValidation` : valeur proposée, valeur corrigée, confiance du système, source de la décision). Les décisions temps réel du moteur sont journalisées avec leur confiance et contrôlées après coup (écran « Décisions IA », signalements, retour « trop facile / adapté / trop difficile »).

**Ce qui n'est pas encore vrai.**

- **Aucune question n'est validée** : les 1 866 sont « à valider » (base). Par défaut (`QUIZ_QUESTIONS_A_VALIDER=1`), les quiz servent quand même ces questions ; en production, seules les questions validées le seraient.
- **Le registre nourrit un seul réentraînement : celui du classifieur de chapitres** (section 8). `exporter_corrections` écrit `data/registre/corrections.jsonl` ; `python -m ml.chapitres.boucle` réentraîne, exporte et recharge le modèle à chaud dans le service IA. Cette boucle n'a tourné que sur une copie de la base, avec 0 correction réelle puis 40 corrections **synthétiques**. Aucun modèle génératif (extraction, retours, tuteur) n'est affiné : le fine-tuning d'un modèle de retours a été abandonné parce que le détecteur de fuites entraîné est trop faible pour le noter (section 7). Le recalibrage des difficultés (`calibrer`) utilise, lui, les réponses des élèves.
- La valeur de la file de priorité dépend d'un lien entre signaux et erreurs qui n'est pas mesuré ; seul un audit aléatoire le mesurera.
- Les réponses simulées de l'élève de démonstration sont exclues de `calibrer` et de l'apprentissage en ligne des difficultés ; elles restent comptées dans les statistiques de validation, le journal des décisions et le classement hebdomadaire (`docs/demo.md`).

**Audit humain de la banque** (`docs/audit_banque.md`). La file de validation présente d'abord les questions douteuses : un taux d'erreur mesuré sur elle surestime celui de la banque. L'audit tire donc un **échantillon aléatoire stratifié** (matière × statut de la résolution indépendante), repondéré par la taille des strates. Le relecteur voit le scan et la transcription **sans** réponse, explication, chapitre ni statut ; il donne sa propre réponse (ou « je ne sais pas »), qui est figée, puis seulement la réponse stockée est révélée et il juge l'énoncé, la réponse et le chapitre. Le serveur applique cet ordre (un test le vérifie). Les corrections suivent le même chemin que la file et entrent au registre. Résultats : taux d'erreur par aspect avec intervalle de Wilson à 95 %, taux repondéré, κ de Cohen sur les questions doubles.

| Campagne du 14 décembre (`creer_audit --n 150 --graine 30 --double 40`) | |
|---|---|
| Questions éligibles (hors doublons et rejetées) | 1 602 |
| Tirées | 150, dont 40 relues par les deux relecteurs (190 relectures) |
| Relectures faites | **aucune** |

Ce que l'audit permettra d'écrire : « sur un échantillon aléatoire de n questions, le taux d'erreur de la réponse stockée est estimé à p, IC à 95 % [a ; b] ». Avec 0 erreur sur 150, la borne haute serait d'environ 2,5 %, pas 0 %. Il ne validera pas les questions non tirées.

## 7. Retours d'IA et évaluation des fuites

**Retour sur la mauvaise option** (`docs/pipeline.md`, section « Diagnostic des mauvaises options »). Pour chaque mauvaise option d'un QCM dont la réponse est confirmée, Claude Sonnet 5.5 propose l'erreur probable, une catégorie et un retour « Ce qui a pu se passer », agrégé dans la carte « Erreurs fréquentes ». Le risque principal est la **fuite** : un retour qui permet de trouver la bonne option sans faire le raisonnement.

**Mesure.** Deux étalons de 144 retours, chacun étiqueté par **trois annotateurs automatiques indépendants** (trois agents Claude distincts, sans accès au verdict du juge ni aux étiquettes des autres), vote majoritaire (unanimes sur 135/144 et 122/144) : taux de fuite des retours bruts 42 % et 44 % (`docs/pipeline.md`). **Ce ne sont pas des annotateurs humains** : tous les F1 et κ de cette section mesurent un accord avec un vote de modèles, à confirmer par une relecture humaine. Juge retenu (v2 Sonnet), évalué sur l'étalon de test jamais utilisé pour régler la consigne : précision 0,80, rappel 0,71, F1 0,76, κ 0,58. Chaîne complète : 37 % des 1 826 retours jugés fuyants, réécriture, nouveau jugement ; **1 731 retours gardés sur 622 questions**. Avec un rappel de 0,71, environ 21 % des retours jugés « sans fuite » de l'étalon de test fuyaient en réalité.

**Tuteur** (`backend/tuteur/`). Indices en trois niveaux avant la réponse (sans la réponse attendue dans la requête) et « Pourquoi ? » après ; quota par élève, plafond de dépense quotidien, refusé pendant un concours blanc. Il appelle l'API Anthropic (Claude Haiku 5.5) ; **la clé actuelle n'a plus de crédit**, le tuteur renvoie donc un message d'indisponibilité. Ses fuites n'ont pas été mesurées sur un étalon.

**Détecteur de fuites entraîné : résultat négatif** (`docs/detecteur_fuites.md`, `ml/sorties/resultats/fuites_test.csv`). Question : un petit classifieur entraîné sur nos données, gratuit et hors ligne, peut-il remplacer le juge Sonnet ? Entraînement sur les verdicts du juge (1 515 exemples, étiquettes « argent », bruitées), groupes de questions liées exclus de l'entraînement, tous les choix gelés sur l'étalon DEV, évaluation **une seule fois** sur l'étalon TEST (144 retours, 50 questions), IC par bootstrap des questions.

| Modèle (TEST) | F1 | κ | ΔF1 avec le juge Sonnet |
|---|---|---|---|
| Tout « fuite » (référence triviale) | 0,62 [0,52 ; 0,70] | 0,00 | −0,14 [−0,25 ; −0,03] |
| TF-IDF retour + bonne option (**choisi d'avance sur DEV**) | 0,61 [0,50 ; 0,70] | 0,22 [0,05 ; 0,37] | −0,15 [−0,25 ; −0,05] |
| e5 gelé + LR (meilleur **a posteriori**) | 0,66 [0,54 ; 0,75] | 0,33 [0,16 ; 0,47] | −0,10 [−0,22 ; +0,01] |
| Cross-encodeur camembert affiné | 0,56 [0,42 ; 0,67] | 0,27 [0,11 ; 0,42] | −0,20 [−0,33 ; −0,07] |
| Juge Haiku v2 | 0,64 [0,53 ; 0,75] | 0,42 [0,26 ; 0,58] | −0,11 [−0,22 ; +0,02] |
| Juge Sonnet v2 (n = 142) | 0,76 [0,64 ; 0,85] | 0,58 [0,42 ; 0,73] | — |

Le modèle choisi d'avance est au niveau de « tout fuit ». Aucun modèle entraîné n'atteint le juge ; à précision ≥ 0,8, un modèle local ne trouve qu'une fuite sur cinq à une sur trois. Les vraies fuites manquées sont surtout des éliminations d'options, qui demandent de raisonner sur l'ensemble des propositions. Le juge Sonnet reste le contrôle ; le détecteur n'est pas branché. Conséquence : il ne peut pas servir à noter un modèle de retours affiné, et ce projet a été abandonné.

## 8. Expériences d'apprentissage automatique et leur statut

| Piste | Statut | Résultat (source) |
|---|---|---|
| Classement du chapitre par plus proches voisins (e5) | fait ; remplacé dans la file par le classifieur | 73,1 % en leave-one-out (copies exclues, `data/embeddings/analyse.json`), mais flatté par les questions du même exercice ; **63,8 %** en validation croisée groupée (`docs/classifieur_chapitres.md`) |
| Classifieur de chapitres entraîné | fait, servi par le service IA | 74,6 % dans la matière contre 63,8 % pour le kNN ; voir ci-dessous |
| Traçage de connaissances, reproduction (hors application) | fait sur un pli | XES3G5M : AKT 0,8202 d'AUC contre 0,8207 publié, DKT 0,7906 contre 0,7852, SAKT 0,7693 contre 0,7693 ; ASSISTments 2009 : DKT 0,7654 contre 0,7541, SAKT 0,7439 contre 0,7246, avec des écarts de protocole documentés (`ml/sorties/resultats/comparaison_publiee.csv`, `docs/tracage_connaissances.md`) |
| Démarrage à froid du traçage de connaissances par le texte (distinct de l'étude du moteur, section 4) | partiel, en pause | sur les questions jamais vues, le texte n'apporte rien de mesurable : AKT 0,7169, AKT texte 0,7114, AKT voisins 0,7180 ; PFA + item 0,6216, PFA texte 0,6168 (1 ou 2 tirages au lieu des 3 prévus ; `ml/sorties/resultats/demarrage_froid_resume.csv`). Le texte explique au plus ≈ 4 % de la variance résiduelle de difficulté (`sonde_texte.csv`) |
| Taxonomie des astuces | étiquettes brutes seulement | 1 182 questions étiquetées par Claude Haiku 5.5 (`data/astuces/astuces.json`) ; regroupement et classifieur (`ml/astuces/`) non exécutés jusqu'au bout ; rien n'est validé |
| Classe simulée et foule de modèles (difficulté) | fait sur NAEP, résultat négatif | meilleur Pearson ≈ 0,3, loin des 0,6 à 0,8 publiés ; rien appliqué à la banque (section 5) |
| Détecteur de fuites entraîné | fait, résultat négatif | F1 0,61 (choisi sur DEV) contre 0,76 pour le juge Sonnet (section 7) |

Les sections « Résultats » et « Limites » de `docs/tracage_connaissances.md` sont encore à rédiger : les chiffres ci-dessus viennent directement des fichiers de résultats, sur un seul pli, sans intervalle. Ces données sont des mathématiques de primaire chinoises et de collège américaines ; le transfert vers nos annales n'est pas testé.

**Classifieur de chapitres** (`docs/classifieur_chapitres.md`, `ml/sorties/resultats/chapitres_resultats.csv`). 1 866 questions, 36 chapitres présents sur 37, très déséquilibré (P09 : 220 questions ; chimie : 43). Les étiquettes sont celles du modèle d'extraction, **non relues** : les exactitudes mesurent un accord avec l'extraction. Validation croisée à 5 plis groupés (doublons et questions d'un même exercice toujours dans le même pli) et stratifiés ; exactitude dans la matière (toujours connue dans l'application) :

| Modèle | Exactitude | Macro-F1 | Top-3 | ECE | Δ kNN (plis gagnés) |
|---|---|---|---|---|---|
| Classe majoritaire | 20,0 ± 0,1 | 3,5 | 45,2 | 0,002 | −43,8 |
| kNN e5-base, k = 7 (référence du pipeline) | 63,8 ± 3,2 | 53,4 | 90,2 | 0,093 | — |
| TF-IDF + LR | 75,0 ± 4,2 | 62,0 | 94,4 | 0,055 | +11,2 ± 2,5 (5/5) |
| **e5-base gelé + LR (retenu)** | 74,6 ± 4,0 | 62,8 | **95,4** | **0,020** | +10,8 ± 2,3 (5/5) |
| e5-base affiné (GPU) | 76,0 ± 3,6 | 68,5 | 94,7 | 0,129 (0,040 après température) | +12,2 ± 2,1 (5/5) |

Les modèles entraînés battent le kNN dans les 5 plis (McNemar p < 10⁻²⁴ pour les trois du tableau) mais ne se distinguent pas entre eux. Le modèle retenu l'est pour sa confiance bien calibrée sans retouche (ECE 0,020), puisque la file se trie sur elle, et parce qu'il se réentraîne en secondes sur CPU. Les confusions principales sont des chapitres qui se recouvrent (P09 Newton / P12 énergie : 67 erreurs de l'encodeur affiné).

**En service.** Le service IA sert le modèle (`GET /chapitres/predire/{cle}`, `GET /chapitres/modele`, `POST /chapitres/recharger`), journalise chaque prédiction avec sa confiance, et `importer_questions` donne à la file `chapitre_suggere` et `confiance_classement` **hors pli** (une prédiction sur sa propre étiquette serait d'accord par mémoire : 98,5 %). Point de contrôle servi : 72,5 % sur une séparation de test fixe de 374 questions.

**Boucle de réentraînement.** En simulation (20 % d'étiquettes faussées, aucun validateur humain), relire d'abord les questions où le modèle doute retrouve 83 % des erreurs uniformes après 300 relectures, contre 18 % au hasard ; pour des erreurs plausibles, 46 % contre 26 % après 400. Le gain en exactitude, lui, n'est pas net. Essai à blanc de la boucle réelle sur une copie : 0 correction exportée ; puis 40 corrections synthétiques, 73,3 % → 76,2 %, hausse en partie circulaire (ces corrections reprennent l'avis du modèle). Non fait : `pipeline/plongements.py` et le terme de priorité « chapitre suggéré différent » ne sont pas encore remplacés.

Les expériences sur GPU distant (classe simulée) passent par Modal (`ml/foule/modal_app.py`) ; Modal ne sert qu'aux expériences hors ligne, jamais à la plateforme.

## 9. Architecture et conditionnement

Voir `docs/architecture.md` (diagrammes C4 et séquence en Mermaid). Quatre conteneurs (`docker-compose.yml`) : interface React servie par nginx, API Django REST (PostgreSQL en Docker, SQLite en développement), microservice IA FastAPI avec **sa propre base** SQLite (banque synchronisée, journal des décisions) qui sert aussi le classifieur de chapitres (point de contrôle `data/modeles/chapitres/lr_e5.npz`, monté en lecture seule, rechargeable à chaud), base PostgreSQL. `docker compose config -q` valide le fichier de composition (14 décembre) ; les images n'ont pas été reconstruites pour cette mise à jour. Le microservice renvoie un score de confiance avec chaque sélection et chaque estimation et dégrade proprement : si l'IA ne répond pas, l'API tire au hasard et estime le niveau par le taux de réussite, en le signalant (`degrade: true`). Documentation OpenAPI : `/api/docs/` (API) et `/docs` (microservice).

**Écarts aux règles générales, dits simplement.**

- Règle 2 : le moteur adaptatif et le classifieur de chapitres sont isolés de l'API, mais **partagent** le conteneur `ia` et sa base ; la mise à jour en ligne des difficultés est calculée dans l'API ; **le tuteur n'est pas isolé** (application Django `tuteur`, dans le conteneur de l'API, qui appelle une API externe). Les modèles du pipeline (extraction, résolution, diagnostic des options, juge) tournent hors ligne et ne sont pas conteneurisés comme services.
- Règle 3 : voir la section 6 (registre en place mais vide, audit non commencé, boucle de réentraînement essayée seulement sur des corrections synthétiques). Le tableau de la section 1 reprend les quatre règles.

## 10. Limites

- Aucun élève réel, aucune question validée ni auditée par un humain (l'échantillon d'audit est tiré, aucune relecture faite), aucune difficulté mesurée sur des réponses.
- L'apprentissage en ligne des difficultés, devenu le défaut, n'est justifié que par une simulation : écarts entre bras sans IC apparié, rien au-delà de ≈ 43 réponses par question, effet sur les modes de mesure non évalué (d'où leur exclusion).
- Le classifieur de chapitres est entraîné et testé sur les chapitres du modèle d'extraction : 74,6 % est un accord, pas une exactitude. Sa boucle de réentraînement n'a vu aucune correction réelle.
- Les accords (extraction, résolution indépendante, calcul formel) ne sont pas des exactitudes : une erreur partagée par deux passes du même modèle produit un accord.
- Les gains de Hake sont simulés sous des modèles d'apprentissage choisis par nous ; ils ne prédisent pas un gain réel.
- Pendant un diagnostic, les XP du profil et les cartes de révision bougent à chaque réponse (comme en concours blanc) : un élève qui les consulte en plein test peut en déduire la justesse d'une réponse (section 4).
- Les difficultés de départ (1 à 5) viennent d'un jugement direct de modèle, méthode que la littérature et notre propre reproduction NAEP n'appuient pas.
- Le juge de fuites laisse passer environ un retour fuyant sur cinq parmi ceux qu'il accepte, et ses étalons sont des votes de trois agents Claude, pas d'humains. Aucun modèle local ne le remplace.
- Le tuteur est indisponible tant que la clé API n'a pas de crédit.
- Toutes les données externes et les annales posent des questions de droits non vérifiées (les annales et leurs images ne sont pas versionnées).

## 11. Ce que nous affirmons / ce que nous n'affirmons pas

Adapté de la dernière section de la revue de littérature (`docs/reports/Adaptive quiz literature review.md`) à nos résultats réels.

**Nous affirmons :**

- La chaîne fonctionne de bout en bout et se reproduit : des annales scannées aux quiz adaptatifs, avec un journal des coûts (`data/extraction/journal.jsonl`) et des caches.
- En simulation, sous quatre modèles d'apprentissage nommés, la politique d'entraînement par défaut obtient un gain de Hake simulé supérieur ou égal à celui des quiz aléatoires, et l'on sait dans quelles cellules l'écart n'est pas démontré (PFA sur la banque synthétique) et où une autre politique fait mieux (CAT de mesure sous les dérives).
- Sur les 1 324 questions résolues à l'aveugle, 1 185 (89,5 %) sont en **accord** avec la réponse stockée, 67 en désaccord, 72 incertaines ; 542 questions n'ont pas été résolues.
- L'extraction a une erreur caractère médiane de 0,6 % sur 90 questions de référence, elles-mêmes non validées par un humain (moyenne 5,0 %).
- Sur nos étalons de 144 retours, étiquetés par trois agents Claude (pas par des humains), le juge de fuites atteint F1 0,76 et κ 0,58 ; 1 731 retours sur 622 questions ont été gardés après réécriture.
- Un détecteur de fuites entraîné localement ne fait pas mieux que « tout fuit » quand il est choisi d'avance (F1 0,61 contre 0,62), et reste sous le juge (`docs/detecteur_fuites.md`).
- Aucune de nos méthodes « difficulté sans élèves » (classe simulée avec Qwen3 ou Gemma-2-9b, foule de 11 modèles) n'a retrouvé les corrélations publiées sur NAEP ; la meilleure est près de 0,3 (`foule_naep_resume.csv`).
- Un classifieur entraîné (e5 gelé + régression logistique) retrouve le chapitre annoté dans 74,6 % des cas dans la matière, contre 63,8 % pour le kNN, en validation croisée groupée ; sa confiance est calibrée (ECE 0,020).
- En simulation, avec de mauvaises difficultés, apprendre les b en ligne rend une partie de l'avantage adaptatif perdu (de +0,006 à +0,011 contre l'aléatoire à σ = 10) ; avec des difficultés sans information, la politique d'entraînement n'a jamais un point estimé sous l'aléatoire.
- Le kit d'audit garantit, côté serveur, que le relecteur répond avant de voir la réponse stockée.

**Nous n'affirmons pas :**

- Que la plateforme améliore l'apprentissage ou les scores au concours : aucune mesure réelle, et la simulation ne mesure que nos hypothèses.
- Que la difficulté donnée par un modèle égale la difficulté réelle, ni que la méthode de la classe simulée marche sur nos questions (françaises, physique, chimie, concours marocains) : elle n'y a pas été testée, et notre reproduction NAEP échoue.
- Que 89,5 % soit une exactitude, ni qu'il porte sur les 1 866 questions : c'est un accord sur 1 324.
- Que la banque soit validée : aucune question ne l'est, et l'audit n'a pas commencé ; nous n'avons donc aucun taux d'erreur humain.
- Que 74,6 % soit une exactitude de chapitre : c'est un accord avec l'étiquetage du modèle d'extraction.
- Que l'apprentissage en ligne des difficultés améliore l'apprentissage réel, ni que le mélange batte le défaut statique : écarts entre bras non établis, simulation seulement.
- Que la boucle registre → réentraînement ait amélioré un modèle : elle n'a vu que des corrections synthétiques.
- Que la cible de 0,7 soit optimale, ni que la « règle des 85 % » soit un résultat sur des humains.
- Que le traçage profond ou les plongements de texte aident au démarrage à froid sur nos données : sur XES3G5M, le texte n'a rien apporté de mesurable.
- Que la taxonomie des astuces soit validée : ce sont des étiquettes brutes.
- Qu'un fine-tuning de modèle génératif à partir du registre existe : le registre sert au recalibrage, à la relecture et au réentraînement du seul classifieur de chapitres.

## 12. Suites

1. **Faire l'audit** : les deux membres de l'équipe relisent les 150 questions tirées (190 relectures, environ 95 chacun), puis publier le taux d'erreur repondéré avec son intervalle et le κ (section 6). C'est la seule étape qui demande notre temps.
2. Exporter les corrections de chapitre de l'audit et de la file, lancer la boucle de réentraînement sur de vraies corrections, et fixer un jeu de test de chapitres relu par un humain.
3. Brancher le classifieur dans `pipeline/plongements.py` et remplacer le terme « chapitre suggéré différent » de la priorité par la probabilité hors pli de l'étiquette annotée.
4. Différer les XP et les cartes de révision d'une épreuve (diagnostic, concours blanc) jusqu'à sa fin, pour fermer le dernier canal qui trahit la justesse en cours de test.
5. Pilote réel préenregistré : formes A/B contrebalancées, groupe témoin aléatoire, gain brut et de Hake, identifiants de politique et valeur de `QUIZ_DIFFICULTE_EN_LIGNE` journalisés.
6. Recalibrer les difficultés par lots (`calibrer`) dès ≈ 25 à 30 réponses par question ; montrer au validateur la b apprise à côté de la b de référence (proposition de `docs/demarrage_froid.md`, non construite).
7. Fuites : plus d'étalon (et un étalon humain) plutôt qu'un autre modèle ; recréditer la clé API pour le juge et le tuteur.

## Annexe : coûts (journal `data/extraction/journal.jsonl`)

| Étape | Coût |
|---|---|
| Extraction (transcription, rapprochement, réparation) | 33,71 $ |
| Corrections détaillées (résolution indépendante) | 13,35 $ |
| Calcul formel de niveau 2 | 1,33 $ |
| Juge d'équivalence | 0,01 $ |
| Diagnostic des mauvaises options | 2,21 $ |
| Juge de fuites | 1,71 $ |
| Réécriture des retours fuyants | 0,97 $ |
| Étiquettes d'astuces (lot Haiku 0,27 $, pilote Sonnet 0,22 $) | 0,49 $ |
| **Total API Claude** | **53,78 $** |

Hors journal : le tuteur (table `AppelTuteur`) et les GPU Modal, dont chaque exécution note une dépense estimée dans `ml/sorties/foule/logs/` (par exemple 0,15 $ pour Qwen3-4B « strict » sur NAEP 8), sans total consolidé.
