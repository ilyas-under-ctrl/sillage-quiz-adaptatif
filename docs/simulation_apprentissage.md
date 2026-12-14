# Évaluation par simulation de l'entraînement adaptatif : élèves qui apprennent

## 1. Question

L'indicateur de succès du projet est la **progression des scores entre deux tests
diagnostiques** (formes fixes A et B, gain normalisé de Hake). L'équipe ne fera
pas d'étude sur de vrais élèves ; l'évaluation se fait par simulation.

Le simulateur existant (`services/ia/simulation/simulator.py`) fait passer des
candidats de **niveau fixe** : il mesure la précision de l'estimation (RMSE), pas
l'apprentissage. Il ne peut donc pas dire si la politique d'entraînement du
moteur (`select_training` : chapitre le plus faible, probabilité de réussite
visée 0,7) fait davantage progresser qu'une politique simple.

Questions posées :

1. Sous plusieurs modèles d'apprentissage plausibles, la politique
   d'entraînement du projet produit-elle un gain de Hake supérieur à l'aléatoire,
   au staircase, à un parcours fixe (curriculum) et au CAT de mesure utilisé
   comme entraînement ?
2. Ce classement dépend-il de la probabilité cible et du bruit d'annotation des
   difficultés ?
3. Quand le niveau bouge pendant la session, la règle d'arrêt du CAT de mesure
   (erreur standard ≤ 0,5) fonctionne-t-elle encore ?

Cadre méthodologique : Doroudi, Aleven et Brunskill (2019) et la thèse de
Doroudi (CMU, 2019) montrent qu'un modèle d'élève ajusté peut prédire de gros
gains qui ne se reproduisent pas, et que des modèles d'ajustement équivalent
désignent des politiques optimales différentes. On compare donc les politiques
sous **plusieurs** modèles d'apprentissage (matrice d'évaluation robuste, REM),
contre des baselines heuristiques fortes, et on lit le résultat comme un
**filtre** (une politique qui perd sous un modèle plausible est suspecte), pas
comme une taille d'effet prévue.

## 2. Méthode

Code : `services/ia/simulation/apprentissage.py` (modèles, protocole) et
`services/ia/simulation/run_apprentissage.py` (plan d'expérience, statistiques,
figures). Les fonctions du moteur (`select_random`, `select_staircase`,
`select_max_information`, `select_training`, `estimate_eap`, `chapter_mastery`,
`ItemBank`) sont appelées **sans modification**.

### 2.1 Banque synthétique et formes diagnostiques

| Élément | Valeur |
|---|---|
| Banques | 20 banques tirées indépendamment ; l'élève *i* passe sur la banque *i* mod 20 |
| Taille | 140 questions, 13 chapitres de 10 ou 11 questions |
| Modèle vrai | Rasch avec hasard : P = c + (1 − c)·logistique(θ − b), a = 1, c = 0,25 (QCM à 4 choix) |
| Difficultés vraies | b = 0,5 + μ_k + ε, μ_k ~ N(0 ; 0,4) par chapitre, ε ~ N(0 ; 0,9) |
| Difficultés annotées | b + σ·z, z ~ N(0 ; 1) fixé par question ; σ = 0,5 par défaut, 0 et 1 en sensibilité |
| Formes A et B | 20 questions chacune, disjointes : 7 chapitres y figurent 2 fois, 6 chapitres 1 fois ; questions prises aux quantiles de difficulté vraie du chapitre et réparties en ABBA |
| Entraînement | les 100 questions restantes (≈ 7,7 par chapitre) ; les formes n'y figurent jamais |

Le moteur ne voit que la banque **annotée** (Rasch, b bruité) ; les réponses sont
générées par le modèle d'apprentissage à partir des difficultés **vraies**. Les
formes sont construites sur les difficultés vraies (formes supposées bien
équilibrées) ; l'ordre A/B contrebalancé absorbe l'écart résiduel.

### 2.2 Population d'élèves

Pour tous les modèles : niveau global θ ~ N(0 ; 1), profil par chapitre
δ_k ~ N(0 ; 0,5), multiplicateur de vitesse d'apprentissage
m ~ lognormale(−0,125 ; 0,5), de moyenne 1.

### 2.3 Modèles d'apprentissage (niveau latent par chapitre)

Notations : s = logistique(niveau − b) est la probabilité de réussite **hors
hasard**, P = 0,25 + 0,75·s la probabilité de réussite, y ∈ {0, 1} la réponse,
k le chapitre de la question.

**(a1) Dérive IRT, apprentissage sur réussite** (`derive_succes`) :
θ_k ← θ_k + η·4s(1 − s)·y, avec η = 0,24·m.
Le facteur 4s(1 − s) vaut 1 pour une question à la portée de l'élève et tend vers
0 pour une question trop facile ou trop difficile. Une réussite due au hasard fait
aussi apprendre.

**(a2) Dérive IRT avec correction** (`derive_feedback`) :
θ_k ← θ_k + η·4s(1 − s)·(y + λ(1 − y)), avec η = 0,18·m et λ = 0,5 : la correction
affichée après un échec apprend moitié moins qu'une réussite.

**(b) BKT par chapitre, à difficulté d'item** (`bkt`) : état L_k ∈ {0, 1}
(chapitre maîtrisé ou non) ;
P = 0,25 + 0,75·logistique(τ + 3·(L_k − ½) − b), τ = 0,3θ + N(0 ; 0,3).
Pour b = 0 et τ = 0 : « slip » ≈ 0,14, « guess » ≈ 0,39 (dont 0,25 de hasard).
État initial : P(L_k = 1) = logistique(1,7(θ + δ_k) − 0,3).
Après chaque question du chapitre, L_k passe de 0 à 1 avec la probabilité
T = min(0,074·m ; 0,5), quelles que soient la difficulté et la réponse (BKT
standard) ; pas d'oubli.

**(c) PFA** (`pfa`) :
P = 0,25 + 0,75·logistique(θ + δ_k + γ·S_k + ρ·F_k − b), où S_k et F_k comptent
les réussites et les échecs d'entraînement du chapitre ; γ = 0,145·m, ρ = γ/3.

**Contrôle** (`statique`) : dérive avec η = 0 (aucun apprentissage).

**Calibration.** Les vitesses (η, T, γ) ont été fixées **une seule fois, avant
toute comparaison de politiques**, pour que la politique aléatoire donne un gain
de Hake attendu ≈ 0,10 à N = 40 sous chaque modèle (pilote ponctuel de 600
élèves, hors dépôt ; les valeurs retenues sont dans `CALIBRATED`). Elles n'ont
plus été modifiées ensuite. Dans l'expérience finale, la politique aléatoire
donne un gain attendu de 0,091 à 0,097 à N = 40 selon le modèle. (Un défaut de contrebalancement, corrigé après la
calibration, y ajoutait ≈ 0,007 ; les vitesses n'ont pas été réajustées pour ne
pas régler les modèles après avoir vu un classement.) Les quatre modèles
produisent donc des gains du même ordre sous la politique neutre ; ils ne
diffèrent que par **ce qui** fait apprendre.

**Optimum intégré à chaque modèle.** Le classement des politiques dépend en
partie de ce choix de modélisation :

| Modèle | Ce qui fait apprendre | Probabilité de réussite P la plus « rentable » |
|---|---|---|
| Dérive (succès) | une réussite sur une question à sa portée | P ≈ 0,72 (s ≈ 0,62) |
| Dérive (+ correction) | toute question à sa portée | P ≈ 0,67 (s ≈ 0,56) |
| BKT | toute question d'un chapitre **non maîtrisé** ; la difficulté n'y joue pas | aucune : seul le choix du chapitre compte |
| PFA | surtout les réussites | P → 1 : les questions les plus faciles |

### 2.4 Politiques d'entraînement

| Politique | Définition | θ estimé ? |
|---|---|---|
| aléatoire (baseline 1) | `select_random` | non |
| staircase (baseline 2) | `select_staircase`, 5 niveaux, départ au niveau central | non |
| curriculum | parcours fixe : les N questions sont réparties à parts égales entre les 13 chapitres pris dans l'ordre du programme ; dans un chapitre, questions étalées en difficulté annotée, de la plus facile à la plus difficile | non |
| CAT de mesure | `select_max_information`, top_k = 3 (le CAT diagnostique utilisé comme entraînement) | oui |
| entraînement (projet) | `select_training`, chapitre le plus faible, probabilité visée 0,7, top_k = 3 | oui |

Avec ≈ 8 questions par chapitre, le curriculum prend en pratique la question la
plus facile de chaque chapitre quand son quota est 1 (N = 20), puis la plus
facile et la plus difficile quand il est de 2 ou plus ; cela explique en partie
son rang à N = 20.

Toutes les politiques travaillent sur la sous-banque d'entraînement (formes
exclues). Le θ estimé passé au CAT et à l'entraînement est l'EAP du moteur sur
le pré-test **et** les réponses d'entraînement déjà données ; `chapter_mastery`
(appelé dans `select_training`) n'utilise que l'historique d'entraînement.

### 2.5 Protocole par élève

1. Pré-test sur la forme A (ou B) ; l'ordre des formes est équilibré **à
   l'intérieur de chaque banque**.
2. N questions d'entraînement choisies par la politique ; l'élève répond et
   apprend selon son modèle.
3. Post-test sur l'autre forme, calculé sur un instantané de l'état après 0, 20,
   40 et 60 questions (les politiques ne dépendent pas de N, sauf le curriculum,
   simulé séparément pour chaque N).

Hypothèses de protocole : **les tests ne font pas apprendre** (pas de
correction, pas de compteur PFA) ; le curriculum couvre tous les chapitres quel
que soit N (il ne s'arrête pas au troisième chapitre quand N = 20).

**Indicateurs.** Scores en pourcentage sur 20 questions. Gain brut = post − pré.
Gain de Hake (indicateur officiel), calculé sur les moyennes du groupe :
g = (post̄ − pré̄)/(100 − pré̄). On rapporte :
- le **gain de Hake observé** (réponses tirées, ce que mesurerait la plateforme) ;
- le **gain de Hake attendu**, calculé sur le score attendu sachant l'état latent
  (sans bruit de test), plus précis pour classer les politiques ;
- le taux de réussite pendant l'entraînement.

**Statistiques.** Nombres aléatoires communs : un même élève (mêmes paramètres,
même aléa sur chaque question, même pré-test) passe sous toutes les politiques ;
les écarts entre politiques sont donc appariés. IC à 95 % par bootstrap
percentile sur les élèves (1 000 rééchantillonnages, mêmes indices pour toutes
les politiques). « Groupe de tête » (★) : la meilleure politique et celles dont
l'écart apparié avec elle a un IC qui contient 0. Ces IC sont **conditionnels**
aux 20 banques et au modèle : ils ne couvrent ni l'incertitude sur le modèle
(c'est le rôle de la matrice) ni d'autres banques ; la colonne « banques où
entr. > staircase » indique la stabilité d'une banque à l'autre.

**Plan d'expérience.**

| Bloc | Cellules | Élèves par cellule | N |
|---|---|---|---|
| Matrice principale (σ = 0,5, cible 0,7) | 4 modèles × 5 politiques | 2 000 | 20, 40, 60 |
| Contrôle sans apprentissage | modèle statique × aléatoire | 2 000 | 0 à 60 |
| Sensibilité à la cible | 4 modèles × 5 cibles (0,5 à 0,9) | 1 000 | 20, 40 |
| Sensibilité au bruit d'annotation | 4 modèles × σ ∈ {0 ; 0,5 ; 1} × 4 politiques | 1 000 | 20, 40 |
| CAT de mesure, arrêt à SE ≤ 0,5 | 5 modèles × (apprentissage oui / jumeau sans) | 2 000 | ≤ 40 |

Les cellules de sensibilité à σ = 0,5 et cible 0,7 réutilisent les 1 000 premiers
élèves de la matrice principale. La politique aléatoire ne dépend pas des
difficultés annotées et n'est pas répétée dans le bloc bruit. Graine 2026 ;
chaque élève a ses propres flux aléatoires, donc les résultats ne dépendent ni du
nombre de processus ni du découpage en lots (testé).
**Durée : 555 s** (≈ 9 min 15 s) sur 12 processus.

## 3. Résultats

### 3.1 Contrôles

- Sans apprentissage, le gain de Hake attendu vaut 0,0001 et le gain observé
  0,003 [−0,012 ; 0,018] : le protocole ne crée pas de gain artificiel. L'IC du
  gain observé donne le bruit d'un test-retest à 20 questions sur 2 000 élèves :
  environ ±0,015.
- Score moyen au pré-test : 55 %. Avec la politique aléatoire et N = 60, le
  post-test monte vers 61 %, soit un gain brut de 5,6 à 6,5 points selon le
  modèle.

### 3.2 Matrice d'évaluation robuste (N = 60, σ = 0,5)

Gain de Hake **observé** [IC 95 %], rang dans le modèle, ★ = groupe de tête.

| Politique | Dérive (succès) | Dérive (+ correction) | BKT | PFA |
|---|---|---|---|---|
| aléatoire | 0,136 [0,123 ; 0,150] — rang 5 | 0,147 [0,132 ; 0,161] — rang 5 | 0,126 [0,112 ; 0,140] — rang 5 | 0,135 [0,121 ; 0,150] — rang 4 |
| staircase | 0,141 [0,128 ; 0,155] — rang 4 | 0,157 [0,142 ; 0,171] — rang 4 | 0,133 [0,119 ; 0,146] — rang 3 | 0,133 [0,119 ; 0,148] — rang 5 |
| curriculum | 0,147 [0,134 ; 0,162] — rang 3 | 0,161 [0,146 ; 0,176] — rang 3 | 0,138 [0,124 ; 0,152] — rang 2 | 0,141 [0,127 ; 0,155] — rang 2 ★ |
| CAT de mesure | **0,170** [0,157 ; 0,183] — rang 1 ★ | **0,175** [0,160 ; 0,190] — rang 1 ★ | 0,132 [0,117 ; 0,146] — rang 4 | **0,142** [0,129 ; 0,156] — rang 1 ★ |
| entraînement (0,7) | 0,148 [0,135 ; 0,161] — rang 2 | 0,162 [0,147 ; 0,176] — rang 2 | **0,147** [0,133 ; 0,161] — rang 1 ★ | 0,136 [0,123 ; 0,150] — rang 3 |

Les IC de chaque politique se chevauchent largement : ils contiennent la
variabilité des élèves, commune à toutes les politiques. Les comparaisons se
lisent sur les écarts **appariés** plus bas.

Gain de Hake **attendu** (rang) · taux de réussite pendant l'entraînement :

| Politique | Dérive (succès) | Dérive (+ correction) | BKT | PFA |
|---|---|---|---|---|
| aléatoire | 0,136 (5) · 0,58 | 0,145 (5) · 0,59 | 0,134 (5) · 0,58 | 0,140 (4) · 0,58 |
| staircase | 0,141 (4) · 0,55 | 0,154 (4) · 0,56 | 0,137 (3) · 0,56 | 0,138 (5) · 0,55 |
| curriculum | 0,149 (2) · 0,58 | 0,158 (2) · 0,59 | 0,142 (2) · 0,58 | 0,146 (2) · 0,58 |
| CAT de mesure | 0,168 (1) · 0,63 | 0,172 (1) · 0,64 | 0,136 (4) · 0,61 | 0,148 (1) · 0,63 |
| entraînement (0,7) | 0,146 (3) · 0,58 | 0,155 (3) · 0,60 | 0,156 (1) · 0,56 | 0,143 (3) · 0,59 |

Écarts appariés de la politique d'entraînement (gain observé, IC 95 %) :

| Modèle | N | entr. − staircase | entr. − aléatoire | entr. − meilleure | Meilleure | Banques où entr. > staircase¹ |
|---|---|---|---|---|---|---|
| Dérive (succès) | 20 | [+0,004 ; +0,011] | [+0,005 ; +0,012] | [−0,012 ; −0,005] | CAT de mesure | 17/20 |
| Dérive (succès) | 40 | [+0,004 ; +0,012] | [+0,007 ; +0,014] | [−0,025 ; −0,016] | CAT de mesure | 18/20 |
| Dérive (succès) | 60 | [+0,002 ; +0,011] | [+0,007 ; +0,015] | [−0,026 ; −0,018] | CAT de mesure | 18/20 |
| Dérive (+ correction) | 20 | [−0,001 ; +0,007] | [+0,003 ; +0,010] | [−0,010 ; −0,002] | CAT de mesure | 15/20 |
| Dérive (+ correction) | 40 | [−0,004 ; +0,004] | [+0,005 ; +0,013] | [−0,018 ; −0,009] | CAT de mesure | 13/20 |
| Dérive (+ correction) | 60 | [+0,001 ; +0,009] | [+0,011 ; +0,019] | [−0,017 ; −0,009] | CAT de mesure | 13/20 |
| BKT | 20 | [+0,001 ; +0,010] | [+0,004 ; +0,013] | — | entraînement | 15/20 |
| BKT | 40 | [+0,005 ; +0,015] | [+0,014 ; +0,024] | — | entraînement | 20/20 |
| BKT | 60 | [+0,010 ; +0,019] | [+0,016 ; +0,025] | — | entraînement | 20/20 |
| PFA | 20 | [+0,000 ; +0,006] | [−0,001 ; +0,005] | [−0,007 ; −0,000] | CAT de mesure | 18/20 |
| PFA | 40 | [−0,001 ; +0,008] | [+0,000 ; +0,008] | [−0,009 ; −0,000] | CAT de mesure | 20/20 |
| PFA | 60 | [−0,001 ; +0,007] | [−0,003 ; +0,005] | [−0,010 ; −0,002] | CAT de mesure | 20/20 |

¹ Sur le gain attendu, banque par banque (100 élèves par banque).

![Matrice d'évaluation robuste](figures/simulation_rem.png)

![Gain selon N](figures/simulation_n_questions.png)

**Lecture.**

- **Aucune politique ne gagne sous tous les modèles.** Le CAT de mesure est
  premier sous les deux modèles de dérive et sous PFA ; la politique
  d'entraînement est première sous BKT seulement. C'est le désaccord entre
  modèles décrit par Doroudi et al.
- **Où la politique d'entraînement ne bat PAS les baselines :**
  - **staircase** : pas d'écart démontré sous la dérive avec correction à N = 20
    et N = 40 (IC [−0,004 ; +0,004] à N = 40), ni sous PFA à N = 40 et N = 60 ;
  - **aléatoire** : pas d'écart démontré sous PFA à N = 20 et N = 60
    (IC [−0,003 ; +0,005] à N = 60) ;
  - **curriculum** (parcours fixe) : il fait au moins aussi bien qu'elle sous
    PFA (rang 2 contre 3) et reste à moins de 0,001 d'elle sous les deux dérives
    à N = 60 ; elle le devance d'environ 0,005 à 0,008 à N = 20 et 40 sous les
    dérives (écart non testé par IC apparié) ;
  - **CAT de mesure** : il la bat nettement sous les deux dérives (+0,006 à
    +0,022 selon N) et légèrement sous PFA ;
  - **à la limite** : sous PFA, l'écart avec staircase à N = 20 (IC
    [+0,000 ; +0,006]) et avec l'aléatoire à N = 40 (IC [+0,000 ; +0,008]) touche
    zéro.
- **Où elle gagne :** sous BKT, nettement et dans les 20 banques à N ≥ 40
  (+0,010 à +0,019 sur staircase à N = 60), parce que c'est le seul modèle où
  **viser le chapitre faible** paie (un chapitre déjà maîtrisé n'apprend plus
  rien). Sous la dérive sur réussite, elle bat staircase et aléatoire de 0,002 à
  0,015, de façon stable (17 à 18 banques sur 20).
- **Pourquoi le CAT de mesure gagne sous la dérive** : avec c = 0,25,
  l'information de Fisher est maximale pour b ≈ θ̂ − 0,31, soit une probabilité
  de réussite prédite ≈ 0,68. Le CAT de mesure est donc, de fait, une politique
  « cible 0,68 » sur les 100 questions, alors que la politique d'entraînement
  vise 0,7 **dans un seul chapitre** d'environ 8 questions. Il obtient un taux de
  réussite de 0,63 à 0,64, plus proche de l'optimum des modèles de dérive (0,67
  à 0,72) que la politique d'entraînement (0,58 à 0,60). Ce n'est pas une vertu
  de la mesure, et cela dépend de c (sans hasard, c = 0, le CAT viserait 0,5) :
  c'est la restriction au chapitre faible qui empêche la politique
  d'entraînement d'**atteindre sa cible** (3.3).
- **Ordres de grandeur.** Les écarts entre politiques (0,002 à 0,035 de gain de
  Hake) sont petits devant le gain lui-même (≈ 0,13 à 0,17 à N = 60) : ce qui
  compte d'abord, dans tous les modèles, c'est le **nombre de questions
  travaillées** (figure 2). Pour détecter un écart de 0,01 avec l'indicateur
  officiel (formes de 20 questions, deux groupes indépendants, puissance 80 %),
  il faudrait de l'ordre de 14 000 élèves par groupe, d'après la largeur des IC
  observée ici à 2 000 élèves.

### 3.3 Sensibilité à la probabilité cible (N = 40, 1 000 élèves)

![Sensibilité à la cible](figures/simulation_cible.png)

(Les repères staircase et aléatoire de la figure viennent de la matrice
principale, 2 000 élèves.)

| Cible | Dérive (succès) | Dérive (+ correction) | BKT | PFA | Taux de réussite obtenu |
|---|---|---|---|---|---|
| 0,5 | 0,093 | 0,100 | 0,116 | 0,096 | 0,53 à 0,56 |
| 0,6 | 0,098 | 0,103 | 0,116 | 0,097 | 0,54 à 0,58 |
| 0,7 | 0,100 | 0,104 | 0,113 | 0,098 | 0,55 à 0,59 |
| 0,8 | 0,100 | 0,104 | 0,112 | 0,099 | 0,56 à 0,61 |
| 0,9 | 0,098 | 0,102 | 0,114 | 0,099 | 0,56 à 0,61 |
| *staircase (repère)* | *0,095* | *0,103* | *0,098* | *0,091* | *0,54* |

Gain de Hake attendu ; demi-largeur des IC ≈ 0,005.

- La cible **change à peine le taux de réussite obtenu** : de 0,53 à 0,61 quand
  la cible va de 0,5 à 0,9. Un diagnostic séparé
  (`python -m simulation.run_apprentissage --diagnostic`,
  `results/apprentissage_diagnostic.csv`, 150 élèves, N = 40) montre que, chez
  un élève sans apprentissage, la probabilité **prédite** par le moteur pour la
  question choisie est presque égale à la vraie (0,51 contre 0,52 pour la cible
  0,5 ; 0,57 contre 0,56 pour 0,9) : l'estimation n'est pas en cause (quand
  l'élève apprend, la vraie dépasse la prédite d'environ 0,03, l'estimation
  étant en retard). Ce qui manque, ce sont **les questions** : dans le chapitre
  le plus faible, avec ≈ 8 questions d'entraînement par chapitre et un tirage
  parmi les 3 plus proches de la cible, il n'existe souvent aucune question assez
  facile. Avec une cible de 0,9, 17 à 18 % seulement des questions choisies ont
  une probabilité prédite à moins de 0,1 de la cible (43 à 45 % avec 0,5).
- Conséquence : la cible n'a presque pas d'effet ; les écarts entre cibles
  (≤ 0,007) sont dans les IC. Sous la dérive sur réussite, 0,5 est la moins
  bonne ; sous BKT, 0,5 et 0,6 sont légèrement au-dessus ; sous PFA, la courbe
  monte doucement vers 0,9, comme le modèle le prévoit. Rien ne permet de
  préférer une autre valeur que 0,7 ; la conclusion utile est que **la cible
  n'est pas atteinte**.

### 3.4 Sensibilité au bruit d'annotation (N = 40, 1 000 élèves)

Gain de Hake attendu pour σ = 0 → 0,5 → 1,0 :

| Modèle | staircase | curriculum | CAT de mesure | entraînement |
|---|---|---|---|---|
| Dérive (succès) | 0,096 → 0,095 → 0,094 | 0,096 → 0,096 → 0,097 | 0,124 → 0,120 → 0,112 | 0,101 → 0,100 → 0,098 |
| Dérive (+ correction) | 0,103 → 0,102 → 0,100 | 0,099 → 0,099 → 0,101 | 0,122 → 0,118 → 0,112 | 0,106 → 0,104 → 0,103 |
| BKT | 0,098 → 0,100 → 0,102 | 0,108 → 0,105 → 0,104 | 0,101 → 0,099 → 0,099 | 0,113 → 0,113 → 0,113 |
| PFA | 0,093 → 0,093 → 0,094 | 0,099 → 0,099 → 0,099 | 0,104 → 0,103 → 0,101 | 0,098 → 0,098 → 0,098 |

Un bruit d'annotation d'un logit coûte surtout au CAT de mesure (−0,010 à
−0,012 sous la dérive), dont l'avantage repose sur l'appariement fin des difficultés ; la
politique d'entraînement perd ≤ 0,003. La politique en tête de chaque modèle
reste la même de σ = 0 à σ = 1.

### 3.5 CAT de mesure quand le niveau bouge (arrêt à SE ≤ 0,5, au plus 40 questions)

Le CAT diagnostique (information maximale sur les 140 questions) est simulé sur
des élèves qui apprennent pendant la session, avec le même modèle qu'à
l'entraînement (hypothèse haute : chaque question fait apprendre), et sur leur
**jumeau** sans apprentissage (mêmes paramètres, mêmes aléas). Référence : le θ
Rasch qui donne, sur la banque, le même score attendu que l'état latent (début
ou fin de session) ; cette définition vaut aussi pour le mélange à deux états de
BKT.

| Modèle | Apprend ? | SE ≤ 0,5 atteinte | Questions (médiane) | Dérive de θ pendant la session | Biais vs θ fin | RMSE vs θ fin | Couverture 95 % de θ fin | Couverture 95 % de θ début |
|---|---|---|---|---|---|---|---|---|
| Dérive (succès) | oui | 99,2 % | 23 | +0,24 | −0,29 | 0,58 | 0,91 | 0,93 |
| | non | 99,0 % | 23 | 0 | −0,14 | 0,53 | 0,93 | 0,93 |
| Dérive (+ correction) | oui | 99,3 % | 23 | +0,22 | −0,32 | 0,60 | 0,89 | 0,93 |
| | non | 99,0 % | 23 | 0 | −0,18 | 0,55 | 0,92 | 0,92 |
| BKT | oui | 98,6 % | 23 | +0,23 | −0,41 | 0,70 | 0,83 | 0,90 |
| | non | 98,0 % | 23 | 0 | −0,25 | 0,61 | 0,88 | 0,88 |
| PFA | oui | 99,0 % | 23 | +0,20 | −0,27 | 0,59 | 0,90 | 0,94 |
| | non | 98,9 % | 23 | 0 | −0,14 | 0,55 | 0,93 | 0,93 |
| Statique | non | 98,6 % | 23 | 0 | −0,15 | 0,55 | 0,92 | 0,92 |

- **La règle d'arrêt se déclenche au même moment** (médiane 23 questions,
  ≈ 99 % des sessions avant 40), avec ou sans apprentissage : l'écart-type a
  posteriori de l'EAP ne dépend que des questions posées et suppose un niveau
  fixe ; il ne « voit » pas la dérive.
- **Ce qui change, c'est ce que l'erreur standard promet.** Quand l'élève
  progresse d'environ 0,2 logit pendant la session, l'estimation reste en retard
  (biais supplémentaire ≈ −0,15) et la couverture de l'intervalle ±1,96 SE pour
  le niveau de **fin** de session perd 2 à 5 points (de 0,88 à 0,83 sous BKT).
  L'estimation décrit mieux le niveau de **début** de session (couverture 0,90
  à 0,94).
- Même sans apprentissage, la couverture est déjà sous 95 % (0,88 à 0,93) et le
  biais négatif : rétrécissement vers l'a priori N(0 ; 1) alors que les questions
  sont centrées sur 0,5, profils par chapitre ignorés par un modèle
  unidimensionnel et, pour BKT, un modèle de réponse différent de celui du
  moteur.

## 4. Limites

- **Banque synthétique.** Distribution des difficultés, taille des chapitres
  (≈ 8 questions d'entraînement chacun) et bruit d'annotation sont des
  hypothèses. La conclusion la plus nette (cible non atteinte) dépend directement
  du nombre de questions par chapitre : elle doit être revérifiée sur la vraie
  banque.
- **Les modèles d'apprentissage sont des hypothèses, pas des mesures.** Leurs
  paramètres sont plausibles mais non calibrés sur des données d'élèves ; la
  calibration commune (gain ≈ 0,10 pour l'aléatoire à N = 40) fixe
  arbitrairement l'échelle. Le classement dépend de ce qui fait apprendre dans
  chaque modèle (tableau 2.3). L'oubli, le transfert entre chapitres, la
  motivation (abandon après trop d'échecs) et l'effet de test ne sont pas
  modélisés.
- **Les résultats sont un filtre, pas une taille d'effet.** Une politique qui
  perd sous un modèle plausible est suspecte ; une politique qui gagne sous un
  modèle n'est pas pour autant meilleure en classe. Les gains de Hake simulés
  (0,13 à 0,17) ne prédisent pas le gain réel des élèves de la plateforme.
- **Choix de protocole.** `chapter_mastery` ne reçoit que l'historique
  d'entraînement : au départ, tous les chapitres sont à égalité et
  l'entraînement commence par le chapitre 0, sans exploiter le pré-test chapitre
  par chapitre. Si la plateforme transmet le diagnostic, la politique
  d'entraînement pourrait faire mieux sous BKT.
- **Statistiques.** Les IC portent sur l'échantillonnage des élèves, sachant
  les 20 banques et le modèle. Les sensibilités utilisent 1 000 élèves et
  N ≤ 40.
- **Calibration réelle nécessaire.** Pour aller au-delà du filtre, il faut
  calibrer les difficultés (Rasch) sur de vraies réponses et, si possible,
  ajuster et **comparer** plusieurs modèles d'apprentissage sur des traces
  d'entraînement réelles, en gardant la matrice multi-modèles.

## 5. Ce que cela implique pour les réglages du mode entraînement

*Mise à jour : la piste du point 1 a été simulée (section 7). La politique
d'entraînement par défaut de l'API est désormais la variante « trois chapitres
faibles » ; les résultats ci-dessus restent ceux de la politique d'origine.*

Avec prudence, puisque tout ceci dépend des hypothèses ci-dessus :

1. **Ne pas régler la cible avant d'avoir vérifié qu'elle est atteignable.**
   Avec ≈ 8 questions par chapitre, la contrainte « chapitre le plus faible »
   domine : le taux de réussite reste vers 0,55 à 0,60 quelle que soit la cible.
   La valeur 0,7 n'est ni confirmée ni infirmée. Pistes à tester **en
   simulation** avant tout changement : enrichir la banque dans les chapitres
   faibles, ou passer au chapitre faible suivant quand aucune question n'est
   proche de la cible (par exemple à ±0,1). En production, suivre le taux de
   réussite réel en entraînement : s'il reste loin de la cible, c'est ce
   mécanisme.
2. **Garder le ciblage par chapitre, sans le présenter comme prouvé.** C'est lui
   qui fait gagner la politique sous BKT (le seul modèle où un chapitre maîtrisé
   n'apprend plus rien) ; il ne coûte presque rien sous les autres modèles, sauf
   face au CAT.
3. **Le résultat du CAT de mesure parle de la restriction au chapitre, pas de la
   mesure.** Avec c = 0,25, il vise de fait ≈ 0,68 de réussite sur toute la
   banque et l'obtient mieux que la politique d'entraînement, qui vise 0,7 dans
   un seul chapitre. Il ne faut donc pas en conclure « utiliser le CAT pour
   s'entraîner », mais qu'une politique qui vise le chapitre faible **et**
   atteint vraiment 0,65 à 0,75 de réussite (en élargissant le choix quand le
   chapitre n'a pas de question adaptée) est la candidate naturelle. Elle reste
   à simuler avec la même matrice.
4. **Le volume de pratique pèse plus que la politique, mais c'est en partie
   construit.** Dans tous les modèles, passer de 20 à 60 questions triple le
   gain et les écarts entre politiques sont d'un ordre de grandeur plus petits.
   Les modèles n'ont ni oubli, ni fatigue, ni rendement décroissant hors BKT :
   le gain y est presque linéaire en N par construction. Le sens (pratiquer plus
   aide) est robuste ; l'ampleur ne l'est pas.
5. **Diagnostic.** La règle SE ≤ 0,5 (≈ 23 questions) reste opérante, mais si
   l'élève apprend pendant le test, l'estimation décrit plutôt son niveau de
   début de session et son erreur standard est optimiste. Le protocole simulé
   suppose que les tests A et B ne font pas apprendre (pas de correction
   affichée) : c'est une hypothèse, pas un résultat. Pour que l'indicateur
   officiel mesure l'entraînement et non le test, la plateforme doit la
   respecter, c'est-à-dire ne pas afficher de correction pendant ces tests.
6. **Indicateur officiel.** Avec des formes de 20 questions, une différence de
   0,01 de gain de Hake entre deux politiques n'est pas mesurable sur une
   cohorte réaliste. Le gain de Hake reste un bon indicateur de **progression
   globale**, pas un outil pour départager des politiques.

## 6. Reproduire

Depuis `services/ia` :

```
python -m simulation.run_apprentissage            # ≈ 9 min sur 12 processus
python -m simulation.run_apprentissage --diagnostic   # ≈ 20 s, cible non atteinte
python -m simulation.run_apprentissage --variante     # ≈ 23 min sur 8 processus (section 7)
python -m pytest tests/test_apprentissage.py tests/test_politiques.py
```

Fichiers produits : `services/ia/results/apprentissage_diagnostic.csv`,
`services/ia/results/apprentissage_rem.csv`,
`apprentissage_cible.csv`, `apprentissage_bruit.csv`,
`apprentissage_controle.csv`, `apprentissage_arret.csv`, et
`docs/figures/simulation_rem.png`, `simulation_n_questions.png`,
`simulation_cible.png`. Les figures se tracent avec matplotlib (importé
seulement à ce moment-là).

## 7. Variante « trois chapitres faibles » et banque de forme réelle (26 novembre 2026)

### 7.1 Ce qui a été ajouté

**Politique** `select_training_multi` (`services/ia/app/politiques.py`, exposée
par `POST /selection` sous `politique = "entrainement_multi"`) : les chapitres
qui ont encore des questions sont classés par `chapter_mastery` ; on met en
commun les questions des **trois** plus faibles, chacune avec la probabilité de
réussite prédite au niveau de son chapitre, et on tire parmi les 3 plus proches
de la cible 0,7. Un chapitre épuisé laisse sa place au suivant ; aucune question
n'est reposée. Elle reçoit les mêmes entrées que `select_training` (historique
d'entraînement seulement). Le moteur `irt_engine` n'est pas modifié.

**Réglages fixés avant l'expérience finale**, sur un pilote à graine distincte
(graine 99, 400 élèves, N = 40, 10 banques par type) : 2 ou 3 chapitres, et
« le plus faible d'abord, puis le suivant si aucune question n'est à ±0,05 ou
±0,1 de la cible » contre « pool commun ». Le pool commun à 3 chapitres a été le
meilleur ou à égalité dans les 8 cellules (4 modèles × 2 banques) ; il a été
figé, puis l'expérience finale lancée une seule fois.

**Banque de forme réelle.** Mêmes lois de difficulté que la banque synthétique
(2.1), mais tailles de chapitres de la vraie banque de **mathématiques** :
questions de `data/questions/**/*.json` sans `depend_de`, comptées par
`chapitre` (fonction `chapter_sizes_from_questions`). Résultat : 830 questions,
16 chapitres de 79, 76, 11, 64, 39, 16, 98, 15, 70, 31, 68, 46, 5, 63, 133 et 16
questions. Formes A et B de 20 questions comme en 2.1 (un chapitre n'a deux
places par forme que s'il a au moins 8 questions) ; 790 questions
d'entraînement, soit ≈ 49 par chapitre (≈ 7,7 dans la banque synthétique). Pas
de sous-échantillonnage : une session coûte autant qu'avec 140 questions.
Avec la même règle, toute la banque compte 1 569 questions autonomes (maths 830,
physique 703, chimie 36). Le chiffre de 1 244 cité ailleurs est celui des
candidates de l'API principale (`questions_utilisables` puis hors formes A/B) :
il retire aussi les doublons (`doublon_de`, renseigné dans la base Django mais
pas dans les JSON) et les questions réservées aux formes. Les chapitres de
mathématiques y sont ≈ 20 % plus petits (65, 56, 9, 60, 28, 14, 83, 12, 60, 28,
57, 40, 5, 39, 104, 13 ; ≈ 42 questions d'entraînement en moyenne au lieu de
49) ; l'ordre de grandeur qui compte ici (des dizaines de questions par
chapitre, pas 8) est le même.

**Plan.** Matrice principale de la section 3.2 (σ = 0,5, cible 0,7, N = 20, 40,
60, 2 000 élèves par cellule, 20 banques par type, graine 2026, nombres
aléatoires communs) pour les six politiques, sur les deux banques. Règle de
décision fixée d'avance, cellule par cellule : la variante **gagne** si l'IC
95 % apparié de (variante − entraînement) sur le gain de Hake observé est
au-dessus de 0, **perd** s'il est en dessous, fait **jeu égal** sinon. Elle
devient la politique par défaut seulement si elle gagne ou fait jeu égal
partout et gagne au moins une fois. Durée : 1 399 s sur 8 processus.

**Contrôle de reproductibilité.** Sur la banque synthétique, les cinq politiques
historiques redonnent exactement (à 10⁻⁴ près) les gains de
`results/apprentissage_rem.csv` : le paramètre ajouté au tirage des élèves
(nombre de chapitres) ne change rien à 13 chapitres.

### 7.2 Résultats

Gain de Hake observé à N = 60 [IC 95 %] et écart apparié avec la politique
d'origine (`results/apprentissage_variante.csv`) :

| Banque | Modèle | entraînement (origine) | variante 3 chapitres | variante − origine | Verdict N = 20 / 40 / 60 |
|---|---|---|---|---|---|
| synthétique | Dérive (succès) | 0,148 [0,135 ; 0,161] | 0,151 [0,138 ; 0,165] | [+0,001 ; +0,007] | gagne / gagne / gagne |
| synthétique | Dérive (+ correction) | 0,162 [0,147 ; 0,176] | 0,163 [0,149 ; 0,178] | [−0,002 ; +0,005] | gagne / égal / égal |
| synthétique | BKT | 0,147 [0,133 ; 0,161] | 0,148 [0,134 ; 0,162] | [−0,002 ; +0,005] | égal / égal / égal |
| synthétique | PFA | 0,136 [0,123 ; 0,150] | 0,139 [0,125 ; 0,153] | [−0,001 ; +0,005] | égal / égal / égal |
| forme réelle | Dérive (succès) | 0,140 [0,127 ; 0,154] | 0,156 [0,142 ; 0,170] | [+0,011 ; +0,021] | gagne / gagne / gagne |
| forme réelle | Dérive (+ correction) | 0,143 [0,130 ; 0,155] | 0,152 [0,138 ; 0,164] | [+0,004 ; +0,014] | gagne / gagne / gagne |
| forme réelle | BKT | 0,100 [0,087 ; 0,113] | 0,124 [0,111 ; 0,138] | [+0,019 ; +0,030] | gagne / gagne / gagne |
| forme réelle | PFA | 0,131 [0,117 ; 0,145] | 0,142 [0,127 ; 0,155] | [+0,006 ; +0,016] | égal / gagne / gagne |

Bilan sur les 24 cellules : **15 victoires, 9 jeux égaux, aucune défaite**. Sur
le gain attendu (sans bruit de test), l'écart est positif partout sauf sous BKT
synthétique, où il contient 0.

Rang et comparaison aux baselines (gain observé, N = 60) :

| Banque | Modèle | Rang de la variante (sur 6) | − staircase | − aléatoire | Meilleure autre politique |
|---|---|---|---|---|---|
| synthétique | Dérive (succès) | 2 | [+0,006 ; +0,014] | [+0,011 ; +0,019] | CAT de mesure, devant : [−0,023 ; −0,015] |
| synthétique | Dérive (+ correction) | 2 | [+0,002 ; +0,010] | [+0,013 ; +0,021] | CAT de mesure, devant : [−0,016 ; −0,008] |
| synthétique | BKT | 1 ★ | [+0,011 ; +0,020] | [+0,017 ; +0,027] | entraînement, égal : [−0,002 ; +0,005] |
| synthétique | PFA | 3 | [+0,001 ; +0,009] | [−0,001 ; +0,007] | CAT de mesure, devant : [−0,008 ; −0,000] |
| forme réelle | Dérive (succès) | 2 | [+0,020 ; +0,031] | [+0,026 ; +0,036] | CAT de mesure, devant : [−0,012 ; −0,002] |
| forme réelle | Dérive (+ correction) | 2 | [+0,005 ; +0,016] | [+0,013 ; +0,023] | CAT de mesure, devant : [−0,014 ; −0,003] |
| forme réelle | BKT | 1 ★ | [+0,013 ; +0,024] | [+0,014 ; +0,027] | curriculum, égal : [−0,002 ; +0,010] |
| forme réelle | PFA | 2 ★ | [+0,007 ; +0,017] | [+0,005 ; +0,015] | CAT de mesure, égal : [−0,007 ; +0,003] |

★ = groupe de tête (écart avec la meilleure politique compatible avec 0).

Taux de réussite pendant l'entraînement et nombre de chapitres travaillés
(N = 60) :

| Banque | entraînement (origine) | variante |
|---|---|---|
| synthétique | 0,56 à 0,60 ; ≈ 13 chapitres | 0,57 à 0,61 ; ≈ 13 chapitres |
| forme réelle | 0,62 à 0,71 ; **8 à 11 chapitres** sur 16 | 0,63 à 0,71 ; 12,6 à 13,7 chapitres |

![Variante sur les deux banques](figures/simulation_variante.png)

**Lecture.**

- **La banque synthétique était bien en cause.** Avec ≈ 49 questions
  d'entraînement par chapitre, la politique d'origine atteint sa cible (taux
  de réussite 0,69 à 0,71 sous la dérive et PFA, contre 0,58 à 0,60 sur la
  banque synthétique). La conclusion 3.3 « cible non atteinte » était un
  artefact des ≈ 8 questions par chapitre.
- **Mais la banque réelle révèle le défaut inverse.** Avec de gros chapitres, la
  politique d'origine ne quitte presque plus le chapitre le plus faible : elle
  ne travaille que 8 (BKT) à 11 chapitres en 60 questions. Sous BKT, où
  s'acharner sur un chapitre déjà maîtrisé n'apprend plus rien, elle tombe au
  **dernier rang** (0,100, sous l'aléatoire à 0,104). La variante, qui répartit
  l'effort sur les trois chapitres faibles, corrige ce défaut (0,124, rang 1) et
  gagne sous les quatre modèles.
- **Sur la banque synthétique**, le gain de la variante est petit (≤ 0,007) et
  démontré seulement sous la dérive sur réussite ; ailleurs, jeu égal. Elle ne
  perd nulle part.
- **Elle bat staircase et l'aléatoire** partout, sauf deux jeux égaux avec
  l'aléatoire sous PFA (synthétique N = 60, réelle N = 20) et un avec staircase
  (dérive + correction synthétique, N = 40).
- **Le CAT de mesure reste devant sous les deux dérives** (de 0,002 à 0,023
  selon la banque et N) : il vise ≈ 0,68 de réussite sur toute la banque, sans
  contrainte de chapitre (3.2). La variante réduit l'écart sur la banque réelle
  (0,163 contre 0,156 sous la dérive sur réussite) sans l'annuler.

**Décision.** La règle fixée d'avance est remplie (aucune défaite, 15
victoires) : `politique = "entrainement"` utilise désormais
`select_training_multi` dans l'API. L'ancienne politique reste disponible sous
`"entrainement_chapitre"`, et la variante sous son nom explicite
`"entrainement_multi"` ; toutes les autres valeurs sont inchangées. Le serveur IA
en cours d'exécution doit être redémarré pour prendre en compte ce changement.

**Portée réelle du changement.** L'API principale envoie `"entrainement"` pour
deux modes (`backend/quiz/services.py`) : le mode *entraînement* (candidates :
toute la matière) et le mode *leçon* (candidates : un seul chapitre). Avec un
seul chapitre candidat, la variante choisit exactement comme la politique
d'origine ; le gain simulé ne concerne donc que les sessions d'entraînement sur
plusieurs chapitres.

### 7.3 Limites propres à cette section

- La banque « de forme réelle » n'emprunte à la vraie que les **tailles** de
  chapitres ; les difficultés suivent la même loi que la banque synthétique, et
  seule la matière mathématiques est simulée.
- La règle de décision porte sur la politique d'origine ; elle ne dit pas que la
  variante est optimale (le CAT de mesure reste devant sous la dérive) ni qu'une
  autre valeur de 3 chapitres ne ferait pas mieux : seuls 2 et 3 ont été
  essayés, sur le pilote.
- Les avertissements des sections 3 et 4 valent toujours : modèles
  d'apprentissage hypothétiques, écarts de l'ordre de 0,01 à 0,03 de gain de
  Hake, indétectables avec l'indicateur officiel sur une cohorte réaliste.

## Références

- Doroudi, S., Aleven, V., Brunskill, E. (2019). Where's the Reward? A Review of
  Reinforcement Learning for Instructional Sequencing. *International Journal
  of Artificial Intelligence in Education*, 29, 568–620.
- Doroudi, S. (2019). *Integrating Human and Machine Intelligence for Enhanced
  Curriculum Design.* Thèse de doctorat, Carnegie Mellon University.
- Hake, R. R. (1998). Interactive-engagement versus traditional methods.
  *American Journal of Physics*, 66(1), 64–74.
- Corbett, A. T., Anderson, J. R. (1994). Knowledge tracing. *User Modeling and
  User-Adapted Interaction*, 4, 253–278.
- Pavlik, P. I., Cen, H., Koedinger, K. R. (2009). Performance Factors Analysis.
  *AIED 2009*.
