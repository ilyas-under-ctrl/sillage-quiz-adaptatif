# Démarrage à froid : quel moteur adaptatif le jour un, sans difficultés fiables ?

## 1. Question

Aucun élève n'a encore répondu. Les difficultés de la banque sont une note de 1 à 5
donnée par un modèle de langage, de qualité inconnue. Trois méthodes testées sans
élèves sur des données réelles (NAEP) n'ont pas fait mieux (corrélations de 0,1 à 0,3).
`difficulte_inutile.py` a montré qu'avec des difficultés presque sans information
(σ = 10), l'avantage adaptatif sur le tirage aléatoire disparaît presque. L'hypothèse
était que les « chapitres les plus faibles » se calculent avec des b faux.

Deux leviers sont testés **par simulation** :

- (A) une politique qui choisit les chapitres faibles **sans b** ;
- (B) un apprentissage **en ligne** des difficultés, après chaque réponse.

La question posée : combien de réponses par question faut-il avant que l'avantage
adaptatif revienne ?

Code : `services/ia/simulation/demarrage_froid.py` et `services/ia/app/politiques.py`
(`select_training_robuste`, `DifficulteEnLigne`). Résultats :
`services/ia/results/demarrage_froid.csv`, `demarrage_froid_rmse_b.csv` et
`demarrage_froid_reglage.csv`. Figure : `docs/figures/demarrage_froid.png`.

```
python -m simulation.demarrage_froid --regler   # depuis services/ia ; graine 7, ≈ 3,5 min
python -m simulation.demarrage_froid            # graine 2026, ≈ 19 min sur 3 processus
python -m pytest tests/test_demarrage_froid.py
```

## 2. Méthode

| Élément | Valeur |
|---|---|
| Protocole | Celui de `simulation_apprentissage.md` : pré-test sur une forme, 40 questions d'entraînement, post-test sur l'autre forme. Score attendu, quatre modèles d'apprentissage. Le moteur ne voit que b + σ·z. |
| Arrivée des élèves | 6 banques synthétiques. Chaque banque reçoit **à la suite** 120 élèves, soit 720 par cellule. Ce sont les mêmes élèves, dans le même ordre et avec les mêmes tirages, dans chaque bras. |
| Cohortes | 5 cohortes de 24 élèves par banque. À la cohorte c, la banque a reçu en moyenne 4,8 · (2c − 1) réponses par question d'entraînement, soit 4,8, 14,4, 24, 33,6 et 43,2. |
| σ | 0,5 (bonne annotation), 3 et 10 (presque aucune information). |
| Bras | `aleatoire` (baseline, un seul bras par modèle, car il n'utilise pas b), `multi` (défaut du service, `entrainement_multi`), `robuste`, puis `multi` + b en ligne, `robuste` + b en ligne et `robuste_melange` + b en ligne. |
| Critère | Écart apparié de gain de Hake (moyennes de groupe) avec l'aléatoire, par cohorte. IC à 95 % par bootstrap **des banques**, et non des élèves : dans les bras en ligne, les élèves d'une même banque partagent l'état appris. |

**Politique robuste.** Elle classe les chapitres par taux de réussite resserré :
(justes + m·p̄)/(réponses + m). C'est un a priori Beta de force m = 4, centré sur le
taux global de l'élève dans la session. b n'intervient pas.

- « Je ne sais pas » compte comme un échec.
- Il n'y a pas de correction du hasard. (r − c)/(1 − c) est monotone pour un c commun
  à toute la banque, donc elle ne changerait pas l'ordre des chapitres.
- Dans les 3 chapitres retenus, la règle de la cible (p ≈ 0,7, b courantes) ne change
  pas. Les égalités sont tranchées au hasard : si les b ne distinguent pas les
  questions, le tirage est uniforme dans ces chapitres.
- La politique ne détecte pas des b bruitées. Elle n'en dépend simplement plus pour
  choisir les chapitres.

**Variante mélange.** Elle combine les scores centrés réduits du taux et de la
maîtrise IRT. Le poids IRT vaut n̄/(n̄ + 10), où n̄ est le nombre moyen de réponses
déjà collectées par question candidate. L'a priori inter-sessions (`chapter_prior`)
est accepté. Il sert au niveau de chapitre de la règle de la cible et à la partie IRT
du mélange. Le taux l'ignore, car cet a priori est exprimé en theta (calculé avec b) et
non en réponses justes.

**Apprentissage en ligne.** Chaque question a un postérieur sur une grille de b.

- L'a priori est N(annotation ramenée dans [−4, 4], 2²).
- Chaque réponse multiplie ce postérieur par la vraisemblance 3PL au theta estimé de
  l'élève. À l'entraînement, ce theta est celui d'**avant** la réponse. Au pré-test,
  c'est le theta de tout le pré-test, qui inclut donc la réponse.
- Le moteur utilise la moyenne a posteriori. Le pas se réduit de lui-même, comme un
  Elo à pas décroissant.
- Seules des réponses observées et le theta estimé entrent dans le calcul, jamais le
  vrai b.

**Réglage.** Les constantes ont été réglées sur la graine 7, distincte de la graine 2026
publiée : 3 banques × 40 élèves, deux modèles (dérive, BKT) et une constante à la fois.

| Constante | Valeurs essayées | Retenue |
|---|---|---|
| m | 1, 4, 10 | 4 |
| sd de l'a priori sur b | 0,5, 1, 2 | 2 |
| n de bascule | 10, 30, 100 | 10 |

Le réglage est court et bruité.

- La valeur 2 est au bord de la grille.
- Chaque constante a été réglée avec les autres à leurs valeurs d'alors (4, 30 et 1).
  Le couple retenu (10, 2) n'a pas été relancé sur la graine 7, et `--regler`, qui
  part des constantes actuelles, ne reproduit donc pas exactement
  `demarrage_froid_reglage.csv`.
- n = 10 et n = 100 diffèrent de moins de 0,001.

## 3. Résultats

Écart de gain de Hake avec l'aléatoire, en moyenne sur les quatre modèles, avec son
IC à 95 % (bootstrap des banques). Les colonnes donnent le nombre de réponses
collectées par question.

| σ | Bras | ≈ 5 | ≈ 14 | ≈ 24 | ≈ 34 | ≈ 43 | Moyenne |
|---|---|---|---|---|---|---|---|
| 0,5 | défaut | +0,012 [+0,010 ; +0,016] | +0,017 | +0,017 | +0,012 | +0,014 | **+0,014** |
| 0,5 | robuste | +0,011 [+0,007 ; +0,015] | +0,013 | +0,015 | +0,011 | +0,014 | +0,013 |
| 0,5 | défaut + en ligne | +0,011 | +0,014 | +0,016 | +0,012 | +0,013 | +0,013 |
| 0,5 | robuste + en ligne | +0,009 | +0,017 | +0,014 | +0,013 | +0,015 | +0,014 |
| 0,5 | mélange + en ligne | +0,010 | +0,015 | +0,015 | +0,014 | +0,014 | +0,014 |
| 3 | défaut | +0,004 [+0,000 ; +0,008] | +0,007 | +0,010 | +0,008 | +0,009 | +0,008 |
| 3 | robuste | +0,005 | +0,008 | +0,012 | +0,005 | +0,010 | +0,008 |
| 3 | défaut + en ligne | +0,006 | +0,012 | +0,014 | +0,010 | +0,013 | +0,011 |
| 3 | robuste + en ligne | +0,008 | +0,016 | +0,014 | +0,009 | +0,014 | **+0,012** |
| 3 | mélange + en ligne | +0,008 | +0,013 | +0,016 | +0,011 | +0,012 | **+0,012** |
| 10 | défaut | +0,004 [−0,000 ; +0,008] | +0,006 | +0,009 | +0,006 | +0,006 [+0,003 ; +0,010] | +0,006 |
| 10 | robuste | +0,004 | +0,006 | +0,010 | +0,006 | +0,007 | +0,007 |
| 10 | défaut + en ligne | +0,004 | +0,011 | +0,014 | +0,009 | +0,013 [+0,010 ; +0,016] | +0,010 |
| 10 | robuste + en ligne | +0,006 | +0,011 | +0,012 | +0,009 | +0,011 | +0,010 |
| 10 | mélange + en ligne | +0,008 [+0,005 ; +0,011] | +0,012 | +0,015 | +0,009 | +0,012 | **+0,011** |

Tous les IC sont dans `demarrage_froid.csv`, et le détail par modèle s'y trouve aussi.
Les bras sans apprentissage n'ont pas de tendance : leurs variations d'une cohorte à
l'autre sont du bruit commun aux bras, puisque les élèves sont les mêmes.

![Écart avec l'aléatoire par cohorte](figures/demarrage_froid.png)

**Ce qui fait remonter l'avantage, c'est l'apprentissage des b, pas le classement par
taux.** Ce sont des écarts de points, sans IC apparié entre bras.

- À σ = 10, le défaut statique reste vers +0,006. Avec b en ligne, il gagne +0,004 en
  moyenne sur les cohortes (+0,003 à σ = 3, −0,001 à σ = 0,5).
- **Le retour n'est que partiel.** Il faut comparer à la même cohorte, car le bruit
  d'une cohorte est commun aux bras. À σ = 10, l'écart entre le défaut + en ligne et
  le défaut statique à σ = 0,5 vaut :

  | Réponses par question | ≈ 5 | ≈ 14 | ≈ 24 | ≈ 34 | ≈ 43 |
  |---|---|---|---|---|---|
  | Écart | −0,008 | −0,006 | −0,003 | −0,003 | −0,002 |

- Pour le mélange en ligne, cet écart va de −0,004 à −0,002, sans se refermer.
- À σ = 3, l'écart du défaut + en ligne passe de −0,006 à −0,001.
- Au bout de 43 réponses par question, une banque mal annotée n'a donc pas tout à fait
  rattrapé une bonne annotation.

**Le classement par taux de réussite seul ne rend pas l'avantage** : à σ = 10, le bras
robuste reste à +0,007 contre +0,006 pour le défaut. Le résultat ne soutient donc pas
l'explication de départ, selon laquelle des b fausses coûtent surtout par le choix du
chapitre. Deux hypothèses restent ouvertes, et aucun bras ne les sépare :

- la perte vient de la règle de la cible et du theta estimé, qui utilisent encore b ;
- le taux de réussite sur une session est un signal trop faible pour repérer les
  chapitres faibles.

**Où le robuste perd.** Contre l'aléatoire, aucune borne haute d'IC n'est négative. Le
seul point estimé négatif est celui du défaut, et non du robuste : BKT, σ = 10,
1re cohorte, −0,001. Le robuste perd en revanche contre le défaut correspondant. En
points estimés et en moyenne sur les cohortes, la perte va jusqu'à 0,005 :

- σ = 0,5 : −0,002 en moyenne. Le plus net est BKT, à −0,005 (jusqu'à −0,012 sur une
  cohorte). Avec de bonnes b, la règle de la cible ramène le taux de chaque chapitre
  vers 0,7 : le taux devient aveugle, et la maîtrise IRT est meilleure.
- Le modèle dérive (succès), à σ = 3 et 10 : de −0,002 à −0,003.
- PFA, partout : environ −0,001.
- Le mélange en ligne perd 0,001 à σ = 0,5 (dérive). Il est égal ou meilleur ailleurs.

**Effet de l'apprentissage sur la qualité des b.** RMSE(b̂ − b) sur les questions
d'entraînement, en fin de cohorte :

| σ | Annotation | 1re cohorte | 5e cohorte |
|---|---|---|---|
| 0,5 | 0,5 | 0,91 | 0,59 |
| 3 | 3 | 1,24 | 0,74 |
| 10 | 10 | 1,64 | 0,91 |

Avec une bonne annotation, l'apprentissage **dégrade** les b, et c'est encore vrai à
43 réponses par question (0,59 > 0,5). Cela tient à l'a priori large (sd 2) et au
theta estimé, bruité et pris pour exact.

- En gain d'entraînement, cela ne coûte presque rien : −0,001 contre le défaut
  statique.
- L'effet sur les politiques de **mesure** (CAT, diagnostic) n'a pas été évalué. Elles
  dépendent davantage des b.

## 4. Ce que cela change pour le produit

- **Jour un : activer l'apprentissage en ligne des difficultés pour l'entraînement.**
  C'est le seul levier visible : +0,003 à +0,004 de gain à σ = 3 ou 10, et −0,001 à
  σ = 0,5 (en points estimés).
  - Ne pas l'appliquer aux b des politiques de mesure sans étude, puisqu'il dégrade
    une bonne annotation.
- **Politique : `entrainement_robuste` est une assurance, pas un gain démontré.**
  Le service sert le bras taux seul. Le meilleur bras (mélange + en ligne) n'est pas
  servable tant que l'API ne transmet pas les compteurs.
  Le mélange en ligne est le meilleur bras ou à égalité à σ = 3 et 10, et il est à
  0,001 du défaut à σ = 0,5. Les écarts entre politiques (≤ 0,003) sont bien plus
  petits que l'effet de l'apprentissage des b. Garder `entrainement_multi` par défaut
  reste défendable. Ce document ne change pas le défaut.
- **Quand basculer.** Le mélange bascule seul : son poids IRT vaut ½ à 10 réponses par
  question.
  - L'essentiel de la remontée se fait entre 5 et 25 réponses par question. Il reste
    un écart d'environ 0,002 à 43 réponses.
  - Pour une banque de Q questions, 25 réponses par question font 25·Q/40 sessions de
    40 questions, soit environ 1 000 sessions pour 1 600 questions. Ce calcul suppose
    des réponses réparties sur toute la banque.
  - Au-delà, la recalibration par lots (`calibrer`) prend le relais.
- **Branchement dans le service.** Aujourd'hui, `calibrer` (backend) recalibre par lots
  avec un a priori centré sur l'annotation. `DifficulteEnLigne` est la version en
  continu.
  - Branchement le plus simple, sans toucher au backend : après chaque réponse, mettre
    à jour la question (theta estimé de `/selection`) et persister la moyenne et le
    nombre de réponses dans la base du service. `_items[cle]["b"]` sert alors au choix
    suivant, et `select_training_robuste(n_reponses=...)` reçoit les compteurs.
  - `calibrer` reste la remise à plat périodique, plus exacte.
  - Tant que l'API ne transmet pas les compteurs, `entrainement_robuste` classe par taux
    seul.

## 5. Limites

- **Simulation uniquement.** Les quatre modèles d'apprentissage et la loi des b sont des
  hypothèses. Le bruit d'annotation est gaussien et indépendant de la question. La
  vraie note de 1 à 5 est bornée et peut être biaisée par chapitre.
- **Puissance limitée.** Avec 6 banques × 120 élèves par cellule, les IC sont des
  percentiles sur six grappes, donc optimistes.
  - Seul l'avantage sur l'aléatoire a un IC.
  - Toutes les comparaisons entre bras (en ligne contre statique, robuste contre
    défaut, écart à σ = 0,5) sont des écarts de points, sans IC apparié.
  - Les écarts entre politiques (≤ 0,005) ne sont pas établis.
- **Volume simulé.** Au-delà d'environ 43 réponses par question, rien n'a été simulé.
  Ces « réponses par question » sont une moyenne : les politiques adaptatives
  répartissent très inégalement les réponses entre les questions.
- **Réglage.** Il est court, sur deux modèles, et sd = 2 est au bord de la grille (voir 2).
- **Hypothèses de l'apprentissage en ligne.** La grille de b est bornée à [−5, 5]. Avec
  sd = 2, le point de départ est donc resserré vers 0 : 2 devient 1,74, 0,7 devient
  0,64, et −20 devient −3,0. Ce biais pèse sur les bras en ligne à σ = 0,5. Une grille
  plus large est à essayer. L'incertitude du theta
  n'est pas propagée. Les réponses du post-test ne sont pas utilisées. En production, un élève
  arrive avec des réponses éparses sur plusieurs sessions, et non 60 d'un coup.

## 6. Dans le produit

Le meilleur bras de l'étude (« mélange + en ligne ») est branché, derrière un interrupteur.
Code : `backend/quiz/difficulte_en_ligne.py` (la règle), `backend/quiz/difficultes.py` (quelles
réponses comptent, interrupteur, champs de `/selection`), `services/ia/app/main.py` (`/selection`).

**La règle.** C'est celle de `DifficulteEnLigne`, portée sans NumPy et sans nouvelle constante :
a priori N(clip(b, ±4), 2²) sur la grille [−5, 5] au pas de 0,1, vraisemblance 3PL au theta de
l'élève **avant** la réponse (`Reponse.theta_avant`, le theta servi par la dernière `/selection`),
moyenne a posteriori. Le pas se réduit de lui-même : c'est ce qui fait s'effacer l'apprentissage
en ligne quand les réponses s'accumulent. `test_la_regle_du_produit_rejoue_exactement_celle_de_l_etude`
rejoue 400 réponses simulées (10 % de « je ne sais pas ») dans les deux codes : mêmes b, mêmes
écarts-types et mêmes compteurs à 10⁻⁹ près, après chaque réponse.
`test_le_chemin_du_produit_rejoue_l_etude_reponse_apres_reponse` fait passer 36 réponses de 12
élèves par `services.repondre` (base, transaction, `theta_avant`) : `b_en_ligne` suit
`DifficulteEnLigne` à 10⁻⁶ près (arrondi stocké).

**Ce qui est stocké.** `Question.b` reste la difficulté de **référence** (annotation, ou
calibration par lots) : c'est l'a priori, et l'apprentissage en ligne ne l'écrase jamais. La
valeur apprise va dans `b_en_ligne`, avec `b_a_priori_en_ligne` (la b de référence prise pour
a priori à ce calcul), `nb_maj_en_ligne` (réponses comptées),
`en_ligne_depuis` (dernière remise à zéro) et `nb_reponses_calibrees` (réponses absorbées par la
dernière calibration). La dérive se lit `b_en_ligne − b` ; l'annotation d'origine reste
`difficulte_estimee`. Le postérieur n'est pas stocké : il est recalculé, dans la transaction de
la réponse et sous verrou de la question, à partir des réponses comptées. Une réponse renvoyée
ne compte donc qu'une fois. Si un validateur (ou l'import) change la b de référence, la b
apprise sur l'ancien a priori n'est plus servie (`b_a_priori_en_ligne ≠ b`) et le calcul suivant
repart de la nouvelle b.

**Réponses comptées.** Notées (pas « je ne sais pas », pas d'auto-évaluation en attente :
elle compte une fois jugée), hors compte `demo-eleve`, postérieures à `en_ligne_depuis`, en
entraînement, leçon, révision d'un chapitre ou baselines, et seulement la **première** réponse de
chaque élève à la question : dans l'étude, un élève ne voit une question qu'une fois, et
`calibrer` garde aussi une réponse par élève. Les révisions espacées ne comptent pas (la
question est reposée après que la correction a été vue). Les questions des formes A/B ne
bougent jamais. Les réponses d'avant la migration n'ont pas de `theta_avant` et ne sont pas
rejouées.

**Interrupteur.** `QUIZ_DIFFICULTE_EN_LIGNE` (`.env.example`, `docker-compose.yml`, réglage
Django `DIFFICULTE_EN_LIGNE`), lu à chaque appel :

| Valeur | Mise à jour de b | Politique d'entraînement |
|---|---|---|
| `non` | aucune ; requêtes `/selection` identiques à avant | `entrainement` (`entrainement_multi`) |
| `en_ligne` | oui | `entrainement` avec les b apprises (bras « défaut + en ligne ») |
| `melange` (défaut) | oui | `entrainement_melange` avec les b apprises (bras « mélange + en ligne ») |

**Défaut : `melange`.** Nos difficultés sont une note de 1 à 5 d'un modèle de langage, sans
doute proche du régime σ = 3 à 10, où ce bras est le meilleur ou à égalité (+0,011 à +0,012
contre +0,006 à +0,008 pour le défaut statique). Si l'annotation est en fait bonne (σ = 0,5),
il ne coûte qu'environ 0,001, un écart non établi. Et il bascule seul vers l'IRT (poids
n̄/(n̄ + 10)) à mesure que les réponses arrivent, sans réglage à faire ni bascule à décider.

**Modes de mesure.** Diagnostic, adaptatif et concours blanc gardent le moteur d'avant pour la
sélection et la b de référence, quel que soit l'interrupteur. Leurs réponses ne déplacent pas
b en ligne : l'étude dit que l'en ligne dégrade une bonne annotation et n'a pas mesuré son
effet sur la mesure ; les réponses du diagnostic et du concours blanc sont masquées jusqu'à la
remise de la copie, donc hors de la transaction de la réponse ; et le gain entre deux
diagnostics ne doit pas se lire avec des paramètres que les mêmes réponses font bouger. Elles
nourrissent en revanche la calibration par lots, une fois visibles.

**Synchronisation du service.** Les b apprises **voyagent avec la requête** : pour la politique
d'entraînement, l'API joint à `/selection` `difficultes` (clé → b apprise) et, en `melange`,
`nb_reponses` (clé → `nb_reponses_calibrees + nb_maj_en_ligne`, l'équivalent du compteur de
l'étude ; absente = 0). Le service reconstruit la banque de la requête avec ces b. Il n'y a ni
appel réseau par réponse ni délai de synchronisation. La copie du service (`/banque/synchroniser`)
garde la b de référence, que lisent les mesures, `/estimation` et `/apprenant/etat` (l'a priori
inter-sessions). Le `theta_avant` des sessions d'entraînement est donc estimé avec les b apprises,
celui des révisions d'un chapitre et des baselines avec la b de référence. **Déploiement** :
l'API et le service IA doivent être redéployés ensemble ; un service d'avant refuserait
`entrainement_melange` (422), et l'entraînement retomberait en silence sur le tirage aléatoire
du mode dégradé.

**Calibration par lots.** `calibrer` exclut désormais aussi les réponses encore masquées, et note
l'instant de remise à zéro avant de lire les réponses (une réponse arrivée pendant la calibration
reste comptée en ligne). Elle
absorbe toutes les réponses comptées, donc elle remet à zéro l'état en ligne des questions
calibrées et note leur nombre. L'en ligne repart de la b calibrée avec les seules réponses
suivantes : rien n'est compté deux fois, rien n'est ramené vers l'annotation, et le poids du
mélange ne retombe pas à zéro.

**Remise à zéro.** `python manage.py reinitialiser_difficultes [--cles …]` oublie les b
apprises. `--annotation` ramène aussi la b de référence à l'annotation et resynchronise le
service. Passer l'interrupteur à `non` suffit à revenir au comportement d'avant ; les
`theta_avant` continuent d'être notés, donc le rallumer recalcule à partir de l'historique.

**Pour le validateur (proposition, rien n'est construit).** La fiche de validation d'une question
n'affiche qu'une b (« IRT (a, b, c) »), la b de référence ; la b apprise n'est visible nulle part.
Elle pourrait montrer l'annotation, la b de référence et la b apprise avec son nombre de réponses, et signaler un écart de plus d'un point après au moins 25 réponses,
comme `calibrer` le fait déjà pour la b calibrée. Le validateur jugerait alors une difficulté
contredite par les élèves, au lieu de la découvrir à la calibration suivante.

**Limites.** Le coût du calcul croît avec les réponses depuis la dernière remise à zéro (quelques
centaines de réponses × 101 points) : lancer `calibrer` périodiquement le borne. Si le service IA
est tombé, `/selection` renvoie theta = 0 en mode dégradé, et la réponse suivante est apprise avec
ce theta. Le resserrement de l'a priori au bord de la grille (section 5) est conservé tel quel, pour
rester identique à l'étude.
