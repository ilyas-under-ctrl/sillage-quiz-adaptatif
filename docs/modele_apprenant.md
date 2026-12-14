# Modèle d'apprenant persistant : niveau par chapitre d'une session à l'autre

**Simulation uniquement.** Tous les résultats ci-dessous viennent d'élèves
virtuels (`services/ia/simulation`). Une validation sur données réelles
demanderait un jeu public de traces horodatées (par exemple ASSISTments) ; il
n'a pas été téléchargé ni utilisé.

## 1. Question

Deux lacunes de la modélisation de l'élève :

1. `POST /selection` (`services/ia/app/main.py`) ne voit que les réponses de la
   **session en cours** (`deja_posees`, `reponses`). La politique
   d'entraînement (`select_training_multi`, trois chapitres les plus faibles)
   repart donc à froid à chaque session : à la première question, les
   chapitres faibles sont inconnus.
2. Le niveau par chapitre de l'API principale (`theta_eap` de
   `backend/progression/regles.py`, a priori N(0 ; 1) par chapitre) ignore le
   niveau global de l'élève et pèse une réponse vieille d'un mois comme celle du
   jour.

Question : un état d'apprenant calculé sur **tout l'historique horodaté**
(niveau global, niveau par chapitre resserré vers le global, dérive dans le
temps) prédit-il mieux la réponse suivante, et sert-il l'entraînement ?

## 2. Modèle (`services/ia/app/modele_apprenant.py`)

Notations : G niveau global, θ_k niveau **actuel** du chapitre k, y ∈ {0, 1}
une réponse (« je ne sais pas » compte comme 0, comme dans l'API principale),
P(y = 1 | θ) = c + (1 − c)·logistique(a(θ − b)) (3PL du moteur).

**A priori hiérarchique.** G ~ N(0 ; 1) et θ_k | G ~ N(G ; τ²). Un chapitre
sans réponse hérite donc du niveau global, avec un écart-type √(sd_G² + τ²).

**Dynamique.** Les réponses passées renseignent le niveau actuel à travers une
marche aléatoire : entre deux réponses successives du chapitre (t_i, t_{i+1}),
et entre la dernière réponse et « maintenant », le niveau a pu bouger d'une
variance

  v_i = q_jour · (t_{i+1} − t_i en jours) + q_reponse.

q_jour représente l'évolution avec le temps (oubli, travail hors plateforme),
q_reponse l'effet de la pratique elle-même. Plus une réponse est ancienne ou
suivie de pratique, moins elle pèse ; un chapitre non revu revient vers le
global (son a priori N(G ; τ²) s'applique au niveau actuel). **Par défaut
q_jour = 0** : le terme par jour reste une option (`Reglages(q_jour=...)`),
car la simulation ne lui trouve aucun gain (section 4) et, à 0,1 par jour, il
effaçait presque l'historique d'un chapitre non revu depuis 30 jours (variance
ajoutée : 3).

**Calcul sur grille, sans approximation gaussienne** (241 points sur
[−12 ; 12], pas 0,1). Le résultat est exact à la discrétisation près : il est
contrôlé contre une intégration numérique directe du modèle hiérarchique et
contre un filtre indépendant sur une grille [−20 ; 20] au pas 0,05 (écarts
≤ 3·10⁻⁴ pour des élèves de θ = −3 à +3 avec 120 réponses ; tests dans
`tests/test_modele_apprenant.py`). Une première version sur [−6 ; 6] tronquait
la loi : les convolutions répétées propageaient l'effet de bord vers
l'intérieur (jusqu'à 0,24 d'erreur sur θ d'un chapitre pour un élève fort).
Aux bords, une vraisemblance est prolongée par sa valeur au bord (une
vraisemblance 3PL tend vers une constante), une densité par 0, sans
renormalisation.

- vraisemblance du chapitre en fonction du niveau actuel, par filtre en avant
  parti d'un a priori plat : λ_k ← P(y_i | θ)·λ_k, puis λ_k ← λ_k ∗ N(0 ; v_i)
  (convolution) avant la réponse suivante et jusqu'à « maintenant » ;
- ce que le chapitre dit du global : m_k(G) = (λ_k ∗ N(0 ; τ²))(G) ;
- global : p(G | tout) ∝ N(G ; 0, 1) · Π_k m_k(G) ;
- chapitre : p(θ_k | tout) ∝ λ_k(θ) · (p(G | tout sauf k) ∗ N(0 ; τ²))(θ)
  (le global « sans k » évite de compter deux fois les réponses du chapitre) ;
- prédiction d'une question : E[P(y = 1 | θ_k)] sous cette loi.

Avec q_jour = q_reponse = 0, c'est le modèle hiérarchique statique (l'ordre
des réponses ne compte pas, testé ; égal à l'intégration directe, testé). Sortie : pour le global et chaque chapitre,
moyenne, écart-type, nombre de réponses et date de la dernière réponse.

**API.**

- `POST /apprenant/etat` : historique horodaté → état (voir le contrat en
  section 6). Les paramètres des questions sont ceux synchronisés par
  `/banque/synchroniser`.
- `POST /selection` accepte un champ **facultatif** `a_priori`
  (`{theta, se, chapitres: {code: {theta, sd}}}`, défaut absent : comportement
  d'origine). Seules les politiques d'entraînement (`entrainement`,
  `entrainement_multi`, `entrainement_chapitre`) l'utilisent : a priori
  N(theta ; se²) pour l'EAP de la session, et a priori de chaque chapitre dans
  `select_training_multi` (argument `chapter_prior`, `app/politiques.py` ; le
  moteur n'est pas modifié). `entrainement_chapitre` avec a priori passe par
  `select_training_multi(n_chapters = 1)`, qui choisit exactement comme
  `select_training` (testé). Les politiques de mesure (`adaptatif`,
  `diagnostic`) et les baselines l'**ignorent** : les diagnostics pré/post
  restent des mesures indépendantes (testé : mêmes question, θ, se et
  confiance avec ou sans a priori). Le journal des décisions note
  `"a_priori": "utilise"` ou `"ignore"` (clé absente sans a priori, pour ne pas
  changer les anciennes entrées). Les écarts-types d'a priori ont un plancher
  de 0,15 (pas de la grille EAP : 0,1).

## 3. Protocole d'évaluation (`services/ia/simulation/evaluer_modele_apprenant.py`)

**Élèves et banque.** Banque de forme réelle de la section 7 de
`docs/simulation_apprentissage.md` (16 chapitres de mathématiques, 790
questions d'entraînement, formes A/B de 20), 10 banques, difficultés annotées
avec un bruit σ = 0,5 : **les estimateurs voient les difficultés annotées,
les élèves répondent selon les vraies**. Les cinq modèles d'apprentissage de
`simulation/apprentissage.py` (section 2.3 de ce document-là, vitesses
inchangées) : `derive_succes`, `derive_feedback`, `bkt`, `pfa`, `statique`
(aucun apprentissage, contrôle).

**Oubli : condition supplémentaire, jamais seule.** Chaque cellule existe
*sans oubli* (modèles d'origine, où le temps ne joue aucun rôle) et *avec
oubli* : entre deux sessions, les gains appris décroissent avec une demi-vie de
14 jours (dérive : θ_k revient vers sa valeur initiale ; PFA : compteurs de
réussites et d'échecs ; BKT : un chapitre appris, non maîtrisé au départ, est
oublié avec la probabilité 1 − 2^(−jours/14)). La demi-vie est arbitraire.

**Parcours (prédiction).** Diagnostic (forme A ou B, ordre équilibré), puis 6
sessions de 15 questions espacées de 1 + Exp(3) jours, une sur deux en
moyenne en *mode leçon* (un chapitre tiré au hasard), puis l'autre forme. Les
questions d'entraînement sont choisies par la politique de production
(`select_training_multi`, à froid à chaque session) ; aucune question n'est
reposée d'une session à l'autre. Les tests ne font pas apprendre. Environ 125
réponses par élève, 400 élèves par cellule (≈ 50 000 réponses).

**Méthodes comparées** (toutes prédisent par la probabilité prédictive
E[P(y = 1 | θ)] ; chacune ne voit que les réponses antérieures) :

| | Méthode | Ce qu'elle voit |
|---|---|---|
| (i) | session à froid | session en cours ; θ_session EAP N(0 ; 1), puis chapitre N(θ_session ; 0,5²) (ce que voit `/selection` aujourd'hui) |
| (ii) | statique par chapitre | tout l'historique du chapitre, N(0 ; 1) (`theta_eap` de l'API principale) |
| (iii) | hiérarchique | tout l'historique, q_jour = q_reponse = 0 |
| (iv-a) | **dynamique, pratique (défaut)** | tout l'historique, q_reponse > 0, q_jour = 0 |
| (iv-b) | dynamique, pratique + temps (option) | tout l'historique, q_reponse > 0, q_jour = 0,1 |

(iv-a) et (iv-b) sont séparés pour ne pas attribuer au temps ce qui vient de
la dérive par réponse.

**Indicateurs.** Log-loss (indicateur principal), AUC, erreur de calibration
ECE (10 classes de largeur 0,1 ; classes de fiabilité dans
`results/modele_apprenant_fiabilite.csv`), log-loss de la **première question
des sessions 2 et suivantes** (là où le démarrage à froid pèse). IC à 95 % des
écarts de log-loss par bootstrap **sur les élèves** (1 000 rééchantillonnages,
appariés : mêmes élèves, mêmes réponses pour toutes les méthodes).

### 3.1 Réglage, graines et ce qui a été regardé

- **Réglage sur la graine 99** (banques et élèves distincts), 50 élèves par
  cellule, en minimisant la log-loss moyenne des 10 cellules (5 modèles × 2
  conditions) à poids égaux ; meilleur réglage de chaque famille. Deux
  premières grilles avaient leur optimum au bord (τ ≤ 0,7 puis ≤ 1,1 ;
  q_reponse ≤ 0,04 puis ≤ 0,16 ; q_jour ≤ 0,03 puis ≤ 0,1) ; une exploration
  à 20 élèves par cellule (graine 99) a fixé la grille finale τ ∈ {0,5 ; 0,9 ;
  1,3 ; 1,8}, q_reponse ∈ {0 ; 0,08 ; 0,16 ; 0,32 ; 0,64 ; 1,28}, q_jour ∈
  {0 ; 0,1 ; 0,3} (`results/modele_apprenant_reglage.csv`). Ce réglage a été
  fait avec la première version du calcul (grille ±6, voir la section 2) ; il
  n'a pas été refait après la correction.
- **La graine 2026 a été regardée pendant le développement** : deux passages
  complets (prédiction et aval), l'un avec la grille de réglage trop étroite,
  l'autre avec les réglages finaux mais la grille ±6. Leurs conclusions
  **n'étaient pas toutes les mêmes** (chiffres non conservés en CSV) : avec
  τ = 0,7 et q_reponse = 0,04, sous `statique`, les variantes dynamiques
  égalaient la hiérarchique ; en aval, l'écart observé sous la dérive avec
  correction sans oubli était −0,009 [−0,018 ; −0,001] et les IC du gain
  attendu contenaient 0 sous la dérive sur réussite, la dérive avec correction
  et PFA sans oubli. Seul le gain sous BKT était stable.
- **Résultats finaux : graine 2027, jamais utilisée avant**, réglages figés
  (`FIGES` dans le script), lancés une seule fois après la correction de la
  grille.

| Famille | τ | q_reponse | q_jour | log-loss (réglage, commune) |
|---|---|---|---|---|
| (iii) hiérarchique | 0,9 | 0 | 0 | 0,6008 |
| (iv-a) dynamique, pratique — **défaut** | 1,3 | 0,64 | 0 | 0,5987 |
| (iv-b) dynamique, pratique + temps — option | 1,3 | 0,64 | 0,1 | 0,5986 |
| *référence : τ = 0,5, sans dérive* | 0,5 | 0 | 0 | 0,6028 |

La surface est très plate près de l'optimum (q_reponse de 0,32 à 1,28 : moins
de 0,0005 d'écart). Réglé sur la seule condition « avec oubli » comme sur la
seule condition « sans oubli », l'optimum a q_jour = 0 ; (iv-b) ne gagnait que
0,0001 sur la moyenne commune. D'où le défaut q_jour = 0.

τ réglé (0,9 à 1,3) est plus grand que l'écart-type des profils de la
population simulée (0,5) : l'apprentissage par chapitre et, sous BKT, l'état
maîtrisé / non maîtrisé (deux niveaux distants de 3) écartent les chapitres
bien plus que le profil initial. q_reponse élevé (écart-type 0,8 par réponse)
traduit l'apprentissage rapide des simulateurs à l'intérieur d'un chapitre : le
modèle oublie vite ses anciennes réponses du chapitre, faute de terme de
tendance (voir les limites).

## 4. Résultats : prédiction de la réponse suivante (graine 2027)

Log-loss sur toutes les réponses (plus bas = meilleur ;
`results/modele_apprenant_prediction.csv`). Les cellules `statique` sont
identiques avec et sans oubli (rien à oublier).

| Modèle | Condition | (i) froid | (ii) statique | (iii) hiér. | (iv-a) défaut | (iv-b) + temps | (iv-a) − (iii) [IC 95 %] |
|---|---|---|---|---|---|---|---|
| Dérive (succès) | sans oubli | 0,6134 | 0,6182 | 0,5962 | 0,5914 | 0,5913 | −0,0048 [−0,0059 ; −0,0038] |
| Dérive (succès) | avec oubli | 0,6188 | 0,6224 | 0,6016 | 0,5988 | 0,5984 | −0,0028 [−0,0037 ; −0,0019] |
| Dérive (+ correction) | sans oubli | 0,6092 | 0,6153 | 0,5948 | 0,5908 | 0,5906 | −0,0040 [−0,0052 ; −0,0029] |
| Dérive (+ correction) | avec oubli | 0,6145 | 0,6188 | 0,5997 | 0,5980 | 0,5976 | −0,0018 [−0,0029 ; −0,0008] |
| BKT | sans oubli | 0,6374 | 0,6351 | 0,6150 | 0,6075 | 0,6078 | −0,0075 [−0,0088 ; −0,0063] |
| BKT | avec oubli | 0,6411 | 0,6376 | 0,6173 | 0,6115 | 0,6118 | −0,0058 [−0,0070 ; −0,0048] |
| PFA | sans oubli | 0,6148 | 0,6200 | 0,5989 | 0,5950 | 0,5949 | −0,0039 [−0,0050 ; −0,0027] |
| PFA | avec oubli | 0,6198 | 0,6237 | 0,6034 | 0,6013 | 0,6009 | −0,0021 [−0,0031 ; −0,0010] |
| **Statique (contrôle)** | les deux | 0,6507 | 0,6510 | **0,6327** | 0,6346 | 0,6343 | **+0,0019 [+0,0011 ; +0,0026]** |

Écart avec la méthode actuelle de l'API principale : (iii) − (ii) de −0,018
(statique) à −0,022 (dérive sur réussite) ; (iv-a) − (ii) de −0,016
(statique) à −0,028 (BKT) ; IC tous sous 0 (figure).

**Première question des sessions 2 et suivantes** (log-loss ; IC appariés sur
les élèves ; ≈ 2 800 premières questions par cellule) :

| Modèle | Condition | (i) / (ii) / (iii) / (iv-a) | (iv-a) − (iii) [IC 95 %] | (iv-a) − (i) [IC 95 %] |
|---|---|---|---|---|
| Dérive (succès) | sans oubli | 0,631 / 0,611 / 0,590 / 0,587 | −0,003 [−0,007 ; +0,000] | −0,045 [−0,056 ; −0,033] |
| Dérive (succès) | avec oubli | 0,642 / 0,623 / 0,602 / 0,603 | +0,001 [−0,003 ; +0,004] | −0,040 [−0,052 ; −0,027] |
| Dérive (+ correction) | sans oubli | 0,625 / 0,606 / 0,584 / 0,580 | −0,003 [−0,007 ; +0,001] | −0,045 [−0,056 ; −0,034] |
| Dérive (+ correction) | avec oubli | 0,635 / 0,618 / 0,599 / 0,600 | +0,001 [−0,003 ; +0,005] | −0,035 [−0,047 ; −0,024] |
| BKT | sans oubli | 0,640 / 0,604 / 0,579 / 0,570 | −0,009 [−0,013 ; −0,005] | −0,070 [−0,082 ; −0,058] |
| BKT | avec oubli | 0,649 / 0,610 / 0,585 / 0,579 | −0,006 [−0,010 ; −0,002] | −0,070 [−0,082 ; −0,057] |
| PFA | sans oubli | 0,620 / 0,600 / 0,581 / 0,576 | −0,004 [−0,008 ; −0,000] | −0,044 [−0,057 ; −0,030] |
| PFA | avec oubli | 0,628 / 0,607 / 0,589 / 0,589 | −0,001 [−0,004 ; +0,003] | −0,039 [−0,053 ; −0,026] |
| Statique | les deux | 0,665 / 0,643 / 0,622 / 0,628 | **+0,006 [+0,002 ; +0,009]** | −0,038 [−0,050 ; −0,025] |

AUC et ECE sur toutes les réponses, (ii) / (iii) / (iv-a) :

| Modèle | AUC sans oubli | AUC avec oubli | ECE sans oubli | ECE avec oubli |
|---|---|---|---|---|
| Dérive (succès) | 0,627 / 0,675 / 0,680 | 0,628 / 0,674 / 0,676 | 0,060 / 0,050 / 0,038 | 0,049 / 0,040 / 0,029 |
| Dérive (+ correction) | 0,620 / 0,662 / 0,665 | 0,622 / 0,662 / 0,662 | 0,069 / 0,050 / 0,040 | 0,059 / 0,042 / 0,034 |
| BKT | 0,621 / 0,666 / 0,677 | 0,623 / 0,668 / 0,677 | 0,037 / 0,031 / 0,015 | 0,032 / 0,024 / 0,008 |
| PFA | 0,622 / 0,668 / 0,672 | 0,624 / 0,670 / 0,671 | 0,058 / 0,047 / 0,036 | 0,049 / 0,039 / 0,030 |
| Statique | 0,620 / 0,660 / 0,656 | (identique) | 0,024 / 0,017 / 0,014 | (identique) |

![Écart de log-loss avec la méthode statique par chapitre](figures/modele_apprenant.png)

**Lecture.**

- **Le gros du gain vient de la hiérarchie**, pas du temps : passer de (ii)
  (chaque chapitre seul, N(0 ; 1)) à (iii) (chapitre resserré vers le global)
  vaut −0,018 à −0,022 de log-loss dans toutes les cellules, contrôle compris.
  C'est en partie attendu : la population simulée est tirée exactement selon
  cette structure (θ ~ N(0 ; 1), δ_k ~ N(0 ; 0,5²)) ; voir les limites.
- **La dérive par réponse (q_reponse) aide sous les quatre modèles
  d'apprentissage** sur l'ensemble des réponses ((iv-a) − (iii) de −0,002 à
  −0,008, IC sous 0), y compris sous BKT et PFA, qui ne sont pas des dérives
  gaussiennes ; le gain est le plus grand sous BKT.
- **Elle perd sous le contrôle sans apprentissage** : +0,0019 [+0,0011 ;
  +0,0026] sur toutes les réponses, +0,006 [+0,002 ; +0,009] sur la première
  question d'une session, et l'AUC baisse (0,660 → 0,656). Quand le niveau ne
  bouge pas, oublier les anciennes réponses jette de l'information.
- **À la première question d'une session**, l'avantage de (iv-a) sur (iii)
  n'est démontré que sous BKT (deux conditions) et PFA sans oubli ; ailleurs,
  jeu égal, avec un point estimé légèrement défavorable sous les deux dérives
  avec oubli. En revanche, (iv-a) gagne nettement sur l'état actuel de
  `/selection`, (i) : −0,035 à −0,070, IC tous sous 0. C'est ce démarrage à
  froid que l'a priori corrige.
- **Le terme par jour (q_jour) n'apporte rien de mesurable**, même avec oubli :
  (iv-b) − (iv-a) vaut de −0,0004 à +0,0004 selon les cellules. L'oubli simulé
  (retour des gains vers le niveau initial) est absorbé par q_reponse et par le
  rappel vers le global. Le terme reste disponible en option, désactivé par
  défaut.
- Sur l'ensemble des réponses, (i) bat (ii) sous les dérives et PFA (elle suit
  l'apprentissage récent) mais perd sous BKT.
- **Calibration** : une variante dynamique a l'ECE la plus basse dans toutes les
  cellules ; (ii) est la moins bien calibrée sauf sous le contrôle (trop
  confiante à partir de peu de réponses par chapitre).

## 5. Résultats : effet en aval sur le gain de Hake (graine 2027)

Pré-test (forme A ou B), 4 sessions d'entraînement de 15 questions sur toute
la matière espacées de 1 + Exp(3) jours, post-test sur l'autre forme (après
oubli éventuel). Trois bras sur **les mêmes élèves et les mêmes aléas** :

- **froid** : politique `entrainement_multi` comme en production ;
- **a priori** : la même, avec l'état (iv-a) calculé au début de chaque
  session sur le pré-test et les sessions précédentes (a priori global pour
  l'EAP de session, a priori de chaque chapitre pour la politique) ;
- **placebo** : mêmes a priori, mais **permutés au hasard entre chapitres** à
  chaque session (même niveau global, mêmes écarts-types, information par
  chapitre détruite). Il sépare l'effet de l'information par chapitre de celui
  d'avoir un a priori quelconque.

500 élèves par cellule ; IC appariés par bootstrap sur les élèves
(`results/modele_apprenant_aval.csv`). Le modèle `statique` n'est plus simulé
en aval : sans apprentissage, post-test et pré-test ne dépendent pas de la
politique et, avec des nombres aléatoires communs, l'écart entre bras est nul
**mécaniquement** (c'est ce qu'avaient donné les passages précédents). Ce
n'était donc pas un contrôle du protocole ; le bras placebo en tient lieu.

Gain de Hake **attendu** (sans bruit de test), écart avec le bras froid :

| Modèle | Condition | Hake froid | a priori − froid [IC 95 %] | placebo − froid [IC 95 %] |
|---|---|---|---|---|
| Dérive (succès) | sans oubli | 0,144 | **+0,011 [+0,007 ; +0,014]** | +0,006 [+0,002 ; +0,009] |
| Dérive (succès) | avec oubli | 0,093 | **+0,008 [+0,005 ; +0,010]** | +0,003 [+0,001 ; +0,006] |
| Dérive (+ correction) | sans oubli | 0,146 | **+0,008 [+0,005 ; +0,010]** | −0,001 [−0,003 ; +0,002] |
| Dérive (+ correction) | avec oubli | 0,094 | **+0,005 [+0,003 ; +0,007]** | −0,001 [−0,003 ; +0,001] |
| BKT | sans oubli | 0,116 | **+0,034 [+0,026 ; +0,041]** | +0,002 [−0,006 ; +0,009] |
| BKT | avec oubli | 0,080 | **+0,021 [+0,014 ; +0,028]** | +0,002 [−0,004 ; +0,009] |
| PFA | sans oubli | 0,129 | +0,002 [−0,001 ; +0,004] | +0,003 [+0,001 ; +0,005] |
| PFA | avec oubli | 0,084 | +0,001 [−0,001 ; +0,003] | +0,002 [+0,000 ; +0,003] |

Gain de Hake **observé** (ce que mesurerait la plateforme) et taux de réussite
à l'entraînement :

| Modèle | Condition | Hake observé froid / a priori / placebo | a priori − froid [IC 95 %] | Réussite froid / a priori / placebo |
|---|---|---|---|---|
| Dérive (succès) | sans oubli | 0,161 / 0,170 / 0,168 | +0,009 [−0,002 ; +0,020] | 0,70 / 0,70 / 0,73 |
| Dérive (succès) | avec oubli | 0,108 / 0,119 / 0,109 | **+0,011 [+0,002 ; +0,021]** | 0,69 / 0,69 / 0,73 |
| Dérive (+ correction) | sans oubli | 0,133 / 0,137 / 0,128 | +0,004 [−0,007 ; +0,015] | 0,71 / 0,71 / 0,74 |
| Dérive (+ correction) | avec oubli | 0,079 / 0,079 / 0,075 | +0,000 [−0,009 ; +0,010] | 0,71 / 0,70 / 0,73 |
| BKT | sans oubli | 0,123 / 0,158 / 0,129 | **+0,035 [+0,024 ; +0,047]** | 0,65 / 0,61 / 0,68 |
| BKT | avec oubli | 0,089 / 0,107 / 0,089 | **+0,019 [+0,008 ; +0,029]** | 0,65 / 0,60 / 0,67 |
| PFA | sans oubli | 0,146 / 0,143 / 0,148 | −0,003 [−0,013 ; +0,007] | 0,70 / 0,69 / 0,73 |
| PFA | avec oubli | 0,098 / 0,098 / 0,103 | +0,000 [−0,008 ; +0,009] | 0,70 / 0,68 / 0,72 |

**Lecture.**

- **Sous les deux dérives et BKT, les a priori aident et le placebo explique au
  plus une partie de l'effet** : l'information par chapitre compte. Sous BKT,
  le placebo ne fait rien (+0,002, IC contenant 0) et les a priori donnent
  +0,02 à +0,03 : à froid, la politique ignore quels chapitres sont déjà
  maîtrisés et y revient à chaque session ; avec les a priori, elle va
  d'emblée vers les chapitres non maîtrisés (taux de réussite 0,65 → 0,61).
  Sous la dérive sur réussite, le placebo produit environ la moitié de l'effet
  (+0,006 contre +0,011) : une part du gain vient de l'a priori global, pas des
  chapitres. L'écart a priori − placebo n'a pas d'IC propre (non calculé).
- **Sous PFA, pas d'effet des a priori** (IC contenant 0) ; le placebo fait
  même un peu mieux (+0,003) : PFA récompense les questions faciles, et le
  placebo fait monter le taux de réussite (0,70 → 0,73).
- Sur le gain **observé**, seul BKT montre un effet net dans les deux
  conditions ; la dérive sur réussite avec oubli de justesse. Les effets de
  +0,005 à +0,011 sont sous le bruit d'un post-test à 20 questions.
- Comparé aux passages de développement sur la graine 2026 (section 3.1), seul
  l'effet sous BKT est stable d'un réglage et d'une graine à l'autre.
- L'ordre de grandeur rejoint celui des autres choix de politique
  (`docs/simulation_apprentissage.md`, 7.2 : 0,01 à 0,03).

## 6. Contrat d'API

`POST /apprenant/etat` — requête :

```json
{
  "historique": [
    {"cle": "M01-Q12", "note": 1, "horodatage": "2026-11-01T09:00:00Z"},
    {"cle": "M01-Q13", "note": 1, "horodatage": "2026-11-01T09:01:00Z"},
    {"cle": "M02-Q03", "note": null, "horodatage": "2026-11-03T09:05:00Z"}
  ],
  "maintenant": "2026-11-26T08:00:00Z",
  "matiere": "mathematiques"
}
```

- `note` : 1, 0 ou `null` (« je ne sais pas », compté comme 0) ; un réel de
  [0 ; 1] est accepté (vraisemblance pondérée), hors de cet intervalle : 422.
  `horodatage` ISO 8601 (sans fuseau : UTC). L'ordre de la liste n'importe pas.
- `maintenant` facultatif (défaut : heure du serveur, UTC). `matiere`
  facultative mais recommandée : un niveau global par matière ; sans elle, les
  matières présentes dans l'historique sont mêlées.
- Les clés inconnues du service (banque non synchronisée, question retirée)
  sont ignorées et comptées dans `ignorees`.

Réponse (calculée sur trois chapitres de questions a = 1, b = 0, c = 0,25,
réglages par défaut) :

```json
{
  "globale": {"theta": 0.0038, "sd": 0.9146, "n": 3},
  "chapitres": {
    "M01": {"theta": 0.6128, "sd": 1.4499, "n": 2, "derniere": "2026-11-01T09:01:00Z"},
    "M02": {"theta": -0.5988, "sd": 1.3736, "n": 1, "derniere": "2026-11-03T09:05:00Z"},
    "M03": {"theta": 0.0038, "sd": 1.5895, "n": 0, "derniere": null}
  },
  "a_priori": {"theta": 0.0038, "se": 0.9146,
               "chapitres": {"M01": {"theta": 0.6128, "sd": 1.4499},
                             "M02": {"theta": -0.5988, "sd": 1.3736},
                             "M03": {"theta": 0.0038, "sd": 1.5895}}},
  "ignorees": 0,
  "maintenant": "2026-11-26T08:00:00Z",
  "reglages": {"tau": 1.3, "q_jour": 0.0, "q_reponse": 0.64, "moyenne0": 0.0, "sd0": 1.0}
}
```

Tous les chapitres de la matière synchronisés sont décrits ; ceux sans réponse
héritent du global.

`POST /selection` : champ facultatif `a_priori`, **le bloc `a_priori` de la
réponse ci-dessus, tel quel** :

```json
{"politique": "entrainement", "session_ref": "s-42", "deja_posees": [], "reponses": [],
 "candidats": ["M01-Q01", "M02-Q04"], "nb_max": 20,
 "a_priori": {"theta": 0.0038, "se": 0.9146, "chapitres": {"M02": {"theta": -0.5988, "sd": 1.3736}}}}
```

- Calculer l'état **une fois, au début de la session**, sur l'historique des
  sessions **précédentes** seulement, et renvoyer le même bloc à chaque appel
  de la session : `/selection` ajoute lui-même `deja_posees` / `reponses`.
  Inclure les réponses de la session dans l'a priori les compterait deux fois.
- `se` et `sd` > 0 (sinon 422) ; plancher interne 0,15 ; `chapitres` peut
  être vide. Un chapitre candidat absent de `chapitres` garde l'ancien a
  priori N(θ_session ; 0,5²).
- Pour les politiques d'entraînement, `theta`, `se` et `confiance` renvoyés
  intègrent l'a priori : à la question 1, ils ne valent plus 0 / 1 / 0.
- Sans `a_priori` (anciens appelants, repli dégradé de l'API principale),
  rien ne change.

## 7. Limites

- **Simulation uniquement.** Aucune donnée réelle : une validation demanderait
  un jeu public de traces horodatées par compétence (ASSISTments, par exemple),
  non téléchargé ici.
- **La hiérarchie gagne en partie par construction** : la population simulée
  est tirée selon N(0 ; 1) + N(0 ; 0,5²) par chapitre, la structure même du
  modèle. BKT (états discrets) est la cellule la moins favorable à cette
  structure ; la hiérarchie y gagne quand même.
- **La dérive par réponse est favorisée par des simulateurs qui apprennent
  tous** pendant l'entraînement ; le contrôle sans apprentissage montre son
  coût quand le niveau ne bouge pas. Sur de vrais élèves, le bon q_reponse
  pourrait être bien plus petit que 0,64 : le réglage est à refaire sur données
  réelles.
- **Réglage fait avant la correction de la grille** (section 3.1) et non
  refait ; la surface étant plate, l'effet attendu est faible, mais il n'est
  pas mesuré.
- **Pas de terme de tendance** : la marche aléatoire ne sait pas que la pratique
  fait progresser en moyenne ; elle compense par une grande variance
  (q_reponse), ce qui rend l'état très sensible aux dernières réponses d'un
  chapitre et donne des écarts-types de chapitre larges (≈ 1,5 sans réponse).
  Un terme de progression par réponse serait l'amélioration naturelle ; il n'a
  pas été essayé.
- **Le terme par jour n'est pas démontré** : sous l'oubli simulé (une seule
  forme, demi-vie de 14 jours arbitraire), il n'aide pas ; il est désactivé par
  défaut. D'autres formes d'oubli (dérive aléatoire du niveau, travail hors
  plateforme) ne sont pas simulées.
- **Données générées par la politique de production à froid** ; les
  prédictions sont évaluées sur cette distribution de questions-là.
- **Incohérence héritée** : dans une session, `/selection` ignore un « je ne
  sais pas » (NaN dans l'EAP du moteur), alors que l'état d'apprenant, comme
  l'API principale, le compte comme une erreur.
- **Effet en aval petit et fragile** : hors BKT, +0,005 à +0,011 de gain
  attendu sous les dérives, rien sous PFA ; une partie vient de l'a priori
  global (placebo) ; sous le bruit de l'indicateur officiel sur une cohorte
  réaliste (`docs/simulation_apprentissage.md`, section 4). Il dépend de (τ,
  q_reponse), réglés sur la log-loss et non sur le gain de Hake : avec un autre
  réglage (graine 2026, première grille), il disparaissait sans oubli. Seul
  l'effet sous BKT est stable.

## 8. Reproduire

Depuis `services/ia` :

```
python -m simulation.evaluer_modele_apprenant --graine 2027 --eleves 400 --aval-eleves 500 --workers 4
python -m pytest
```

Sans `--reglage-eleves`, les réglages figés (`FIGES`) sont utilisés ;
`--reglage-eleves 50` refait le réglage sur la graine 99 (≈ 3 min sur 8
processus) et réécrit `results/modele_apprenant_reglage.csv`. Durée de
l'expérience finale : 926 s sur 4 processus (prédiction 344 s, aval 583 s).
Fichiers produits : `results/modele_apprenant_{prediction,fiabilite,aval}.csv`
et `docs/figures/modele_apprenant.png`.
