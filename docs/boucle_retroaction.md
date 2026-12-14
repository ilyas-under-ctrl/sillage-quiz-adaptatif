# La boucle de rétroaction humain + données : preuve par simulation

## 1. Question

La plateforme repose sur une boucle : les difficultés annotées (par un modèle
puis un validateur) servent à choisir les questions ; les réponses des élèves
recalibrent ces difficultés (`python manage.py calibrer`) ; les validateurs
relisent en priorité les questions suspectes (file triée par
`Question.priorite_validation`). Cette note vérifie, **par simulation**, que
chacune des deux moitiés de la boucle améliore le système, et de combien :

- **(a) calibration** : à mesure que les réponses s'accumulent, les difficultés
  recalibrées se rapprochent-elles des vraies, et cela améliore-t-il la mesure
  du niveau et l'entraînement ?
- **(b) validation active** : pour un même nombre de relectures humaines,
  combien de clés de réponse fausses trouve-t-on en suivant la file de
  priorité, l'ordre aléatoire, un ordre fondé sur les réponses
  (« inadéquation » au modèle), ou les deux ?

Code : `services/ia/simulation/boucle_retroaction.py` ; résultats :
`services/ia/results/boucle_calibration.csv`, `boucle_validation.csv` ; figures :
`docs/figures/boucle_calibration.png`, `boucle_validation.png`. Graine 2026.

```
python -m simulation.boucle_retroaction             # depuis services/ia ; ≈ 19 min sur 10 processus
python -m pytest tests/test_boucle_retroaction.py
```

## 2. (a) Recalibrer à partir des réponses

### 2.1 Méthode

| Élément | Valeur |
|---|---|
| Banque | banque synthétique de `simulation_apprentissage.md` (2.1) : 140 questions, 13 chapitres, Rasch avec c = 0,25 ; 5 réplications (banques tirées indépendamment) |
| Annotation | b annoté = b vrai + σ·z, σ = 0,5 ou 1 |
| Collecte | sessions adaptatives de 20 questions (`select_max_information`, top_k = 3), passées par des candidats θ ~ N(0 ; 1) de niveau fixe, **avec les difficultés courantes** |
| Recalibration | après 50, 200, 1 000 et 5 000 sessions cumulées, sur toutes les réponses : `calibrate_rasch` avec a priori centré sur l'annotation, écart-type 1, c fixé, une ligne par candidat. C'est l'appel de `manage.py calibrer` → `POST /calibration` |
| Mesures | RMSE(b̂ − b) sur toutes les questions ; RMSE du niveau estimé (EAP après un CAT de 20 questions) pour 1 000 **nouveaux** candidats, les mêmes à chaque étape ; gain de Hake attendu de la politique d'entraînement par défaut (variante « trois chapitres », N = 40, 1 000 élèves, 4 modèles d'apprentissage, protocole pré-test/post-test de `simulation_apprentissage.md`) |
| Référence | les mêmes mesures avec les difficultés vraies (« oracle ») |

La boucle est fermée : les sessions de l'étape suivante choisissent leurs
questions avec les difficultés recalibrées de l'étape précédente. Pour le gain
de Hake, le moteur reçoit b̂ à la place de l'annotation ; les élèves, leurs aléas
et le pré-test sont les mêmes à toutes les étapes (écarts appariés).

### 2.2 Résultats

Moyenne des 5 réplications (min–max entre crochets pour les RMSE ;
`results/boucle_calibration.csv`).

| σ | Sessions | Réponses par question | Questions ≥ 20 réponses | RMSE b̂ | RMSE b̂ (questions ≥ 20 rép.) | RMSE θ̂ nouveaux candidats | Hake attendu, moyenne 4 modèles |
|---|---|---|---|---|---|---|---|
| 0,5 | 0 | 0 | 0 % | 0,51 [0,47 ; 0,55] | — | 0,573 [0,547 ; 0,608] | 0,1057 |
| 0,5 | 50 | 7 | 11 % | 0,54 [0,49 ; 0,58] | 0,48 | 0,595 [0,572 ; 0,619] | 0,1057 |
| 0,5 | 200 | 29 | 48 % | 0,49 [0,46 ; 0,53] | 0,36 | 0,562 [0,529 ; 0,580] | 0,1063 |
| 0,5 | 1 000 | 143 | 70 % | 0,39 [0,30 ; 0,43] | 0,26 | 0,534 [0,515 ; 0,554] | 0,1063 |
| 0,5 | 5 000 | 714 | 86 % | 0,30 [0,19 ; 0,34] | 0,19 | 0,534 [0,521 ; 0,550] | 0,1074 |
| 1,0 | 0 | 0 | 0 % | 1,02 [0,95 ; 1,09] | — | 0,724 [0,654 ; 0,782] | 0,1029 |
| 1,0 | 50 | 7 | 10 % | 0,91 [0,85 ; 0,99] | 0,64 | 0,653 [0,619 ; 0,707] | 0,1041 |
| 1,0 | 200 | 29 | 46 % | 0,78 [0,72 ; 0,84] | 0,41 | 0,570 [0,549 ; 0,624] | 0,1052 |
| 1,0 | 1 000 | 143 | 68 % | 0,67 [0,63 ; 0,74] | 0,26 | 0,541 [0,530 ; 0,558] | 0,1064 |
| 1,0 | 5 000 | 714 | 79 % | 0,56 [0,46 ; 0,65] | 0,20 | 0,533 [0,516 ; 0,549] | 0,1072 |
| oracle | — | — | — | 0 | 0 | 0,530 | 0,1083 |

Gain de Hake attendu par modèle, 5 000 sessions contre 0 (écart apparié, IC 95 %
bootstrap sur les élèves) :

| σ | Dérive (succès) | Dérive (+ correction) | BKT | PFA |
|---|---|---|---|---|
| 0,5 | 0,105 → 0,107 [+0,001 ; +0,003] | 0,107 → 0,109 [+0,001 ; +0,003] | 0,113 → 0,116 [−0,001 ; +0,007] | 0,098 → 0,098 [−0,000 ; +0,001] |
| 1,0 | 0,100 → 0,106 [+0,005 ; +0,007] | 0,104 → 0,109 [+0,004 ; +0,006] | 0,111 → 0,116 [+0,001 ; +0,009] | 0,097 → 0,098 [+0,000 ; +0,002] |

![Recalibration](figures/boucle_calibration.png)

**Lecture.**

- **La mesure du niveau est ce qui gagne le plus.** Avec une annotation à un
  logit près, l'erreur sur le niveau d'un nouveau candidat passe de 0,72 à 0,57
  dès 200 sessions, puis à 0,53 : la valeur obtenue avec les difficultés
  vraies. Avec σ = 0,5, le gain est plus petit (0,57 → 0,53), mais il rejoint
  aussi l'oracle vers 1 000 sessions.
- **Les difficultés convergent là où il y a des réponses.** Sur les questions
  ayant au moins 20 réponses, l'erreur tombe à ≈ 0,2 logit quel que soit le
  bruit de départ. Sur l'ensemble de la banque, elle plafonne (0,30 et 0,56 à
  5 000 sessions) parce que le CAT pose rarement les questions extrêmes : 14 à
  21 % des questions ont encore moins de 20 réponses. Elles gardent l'annotation,
  ce qui suffit pour la mesure (le CAT ne les choisit pas) mais justifie de les
  faire tourner par l'entraînement ou les formes fixes.
- **Trop peu de données peut dégrader.** Avec une bonne annotation (σ = 0,5) et
  50 sessions (7 réponses par question en moyenne), la recalibration ne fait
  pas mieux que l'annotation : en moyenne, l'erreur des difficultés passe de
  0,51 à 0,54 et celle du niveau de 0,57 à 0,60. Ce n'est pas systématique :
  par réplication, l'erreur des difficultés augmente nettement dans 2 cas sur 5
  et reste stable dans les 3 autres ; l'erreur de niveau augmente dans 4 cas
  sur 5. Explication probable, non testée : l'a priori d'écart-type 1 de
  `/calibration` est plus large que l'erreur réelle de l'annotation, donc les
  premières réponses pèsent trop. Pistes : seuil de `--min-reponses` plus haut
  (≈ 30) ou `b_prior_sd` réglé sur l'écart observé entre annotation et
  calibration.
- **L'entraînement en profite peu, mais dans le bon sens.** Le gain de Hake de la
  politique par défaut monte de 0,103 à 0,107 (σ = 1) et de 0,106 à 0,107
  (σ = 0,5), contre 0,108 avec les difficultés vraies : la recalibration comble
  environ 80 % de l'écart avec σ = 1 et 65 % avec σ = 0,5. Avec σ = 1, l'effet
  est démontré sous les quatre modèles ; il est de l'ordre de 0,005, bien plus petit que l'effet du nombre
  de questions travaillées. C'est cohérent avec `simulation_apprentissage.md`
  (3.4) : la politique d'entraînement est peu sensible au bruit des difficultés.

## 3. (b) Validation active : quelles questions relire d'abord ?

### 3.1 Méthode

**Banque.** Une question simulée par question autonome réelle (sans
`depend_de`), toutes matières : 1 569 questions. Pour chacune, on reprend de
`data/questions` sa confiance d'extraction, la provenance de sa réponse
(`modele` pour 1 145, `corrige` pour 422), son type (QCM ou réponse courte) et
sa difficulté annotée (1 à 5, traduite en b = −2 à 2 comme dans `calibrer.py`).

**Erreurs injectées.** Une clé de réponse est fausse avec la probabilité
logistique(α + s·[4·(0,9 − confiance) + 0,7·[réponse du modèle]]), α étant
ajusté pour que 8 % des clés soient fausses (≈ 124 erreurs). Le paramètre s
fixe la force du lien entre les erreurs et les signaux : **s = 0** (aucun :
erreurs au hasard), **s = 1** (modéré), **s = 2** (fort). Pour une réponse issue
du modèle, le signal « désaccord avec le corrigé publié » (`reponse_corrige`)
apparaît avec 5 % de faux positifs et une sensibilité de 5 % + 22,5 %·s ; on
obtient 56 à 107 signaux selon s, contre 84 dans la vraie banque. Le signal
« chapitre suggéré différent » est tiré au taux réel (438 / 1 569) sans lien
avec les erreurs. La vérification indépendante des solutions n'a encore tourné
sur aucune question : ce signal vaut 0.

**Ordres de relecture comparés.**

| Ordre | Définition |
|---|---|
| priorité de l'API | `Question.priorite_validation` recopiée à l'identique (confiance d'extraction − 1 si désaccord avec le corrigé − 0,3 si autre chapitre suggéré − 0,1 si réponse du modèle − 0,8 si désaccord de vérification), du plus bas au plus haut |
| aléatoire | permutation uniforme |
| inadéquation (données) | corrélation point-bisériale, sur les élèves qui ont vu la question, entre sa note et le niveau EAP estimé sur leurs **autres** réponses (difficultés annotées, a priori N(0 ; 1)) ; de la plus basse à la plus haute |
| priorité + inadéquation | somme des deux scores standardisés, à poids égaux (non réglés) |

**Réponses.** Sessions de 20 questions tirées au hasard dans toute la banque
(entraînement), élèves θ ~ N(0 ; 1), modèle vrai Rasch avec c = 0,25 (QCM) ou 0
(réponse courte), b vrai = b annoté + N(0 ; 0,5). Avec une clé fausse, la
réponse est notée juste si l'élève donne la mauvaise réponse enregistrée : la
probabilité vaut (1 − P)/3 pour un QCM (distracteur au hasard) et 0,15·(1 − P)
pour une réponse courte (erreur fréquente), P étant la probabilité de réussite
réelle. Elle **décroît** avec le niveau : c'est ce qui rend la discrimination
négative. Trois volumes : 10, 30 et 100 réponses par question en moyenne.
20 réplications par cellule ; intervalles = percentiles 2,5–97,5 % entre
réplications.

### 3.2 Résultats

Part des clés fausses trouvées après 200 relectures (13 % de la banque)
[intervalle entre réplications] ; `results/boucle_validation.csv`.

| Lien signaux–erreurs | Réponses par question | aléatoire | priorité de l'API | inadéquation | priorité + inadéquation |
|---|---|---|---|---|---|
| aucun (s = 0) | 10 | 13 % [8 ; 16] | 14 % [9 ; 20] | **24 %** [17 ; 33] | **24 %** [19 ; 31] |
| aucun (s = 0) | 30 | 13 % | 14 % | **64 %** [53 ; 76] | 46 % [42 ; 52] |
| aucun (s = 0) | 100 | 13 % | 14 % | **97 %** [93 ; 99] | 74 % [67 ; 79] |
| modéré (s = 1) | 10 | 13 % [10 ; 17] | 43 % [36 ; 50] | 27 % [21 ; 32] | **48 %** [42 ; 54] |
| modéré (s = 1) | 30 | 13 % | 43 % | 63 % [56 ; 71] | **66 %** [59 ; 74] |
| modéré (s = 1) | 100 | 13 % | 43 % | **97 %** [94 ; 99] | 87 % [81 ; 91] |
| fort (s = 2) | 10 | 12 % [7 ; 18] | 66 % [59 ; 72] | 27 % [24 ; 34] | **67 %** [61 ; 74] |
| fort (s = 2) | 30 | 12 % | 66 % | 65 % [57 ; 75] | **82 %** [78 ; 86] |
| fort (s = 2) | 100 | 12 % | 66 % | **97 %** [94 ; 100] | **96 %** [93 ; 97] |

Relectures nécessaires pour trouver 80 % des clés fausses (lien modéré) :
aléatoire ≈ 1 257 ; priorité de l'API ≈ 970 ; inadéquation 518 / 251 / 111 et
priorité + inadéquation 576 / 328 / 169 avec 10 / 30 / 100 réponses par
question.

![Validation active](figures/boucle_validation.png)

**Lecture.**

- **Sans données de réponses, la file de priorité vaut ce que valent ses
  signaux.** Si les erreurs n'ont aucun lien avec la confiance d'extraction et
  la provenance (s = 0), elle ne fait pas mieux que le hasard (14 % contre 13 %
  après 200 relectures). Avec un lien modéré ou fort, elle trouve 3,3 à 5,4 fois
  plus d'erreurs que le hasard pour le même effort. **Ce résultat dépend
  entièrement de s, que la simulation suppose** ; il faut le mesurer (voir 4).
- **Les réponses des élèves trouvent les clés fausses, même sans signal.** Une
  clé fausse donne une corrélation point-bisériale moyenne de −0,06 à −0,11,
  contre +0,24 à +0,27 pour une clé juste. Dès 30 réponses par question,
  l'ordre « inadéquation » trouve ≈ 64 % des erreurs en 200 relectures, et
  97 % avec 100 réponses, quel que soit s.
- **La boucle complète combine les deux.** Avec peu de réponses (10 par
  question, le début de la plateforme), la priorité a priori domine et la
  combinaison fait au moins aussi bien qu'elle (48 % contre 43 %, 67 % contre
  66 %). Avec beaucoup de réponses, l'inadéquation seule domine ; la
  combinaison à poids égaux est alors un peu en retrait (87 % contre 97 % pour
  s = 1, 100 réponses). Une pondération qui donne plus de poids aux données à
  mesure qu'elles s'accumulent serait la suite logique ; elle n'a pas été
  réglée ici pour ne pas ajuster la règle sur la simulation qui l'évalue.

## 4. Limites et précautions

- **C'est une simulation.** Les deux expériences montrent que la boucle
  fonctionne **si** les hypothèses tiennent : réponses générées par un modèle de
  Rasch unidimensionnel, candidats de niveau fixe pendant la collecte (a),
  erreurs de clé qui font choisir la mauvaise réponse comme un distracteur (b).
  Les mêmes hypothèses s'appliquent à tous les ordres et à toutes les étapes ;
  les comparaisons sont donc équitables, mais leurs valeurs absolues ne sont pas
  des prédictions.
- **(a) Exposition.** La collecte par CAT laisse 14 à 21 % des questions sous
  20 réponses même après 5 000 sessions. La vraie plateforme mélange
  entraînement, révisions et formes fixes : l'exposition y sera plus
  homogène. À l'inverse, la vraie banque compte 830 questions de mathématiques
  au lieu de 140 : il faut ≈ 6 fois plus de sessions pour le même nombre de
  réponses par question (la colonne « réponses par question » est la plus
  transposable).
- **(a) Quantification.** L'annotation réelle est un niveau entier de 1 à 5
  (b = −2 à 2), pas b + σz continu ; l'erreur d'arrondi (≈ 0,3 logit) s'ajoute
  au bruit simulé.
- **(b) Lien signaux–erreurs inconnu.** La valeur de la file de priorité de
  l'API dépend du paramètre s, qui n'est pas mesuré. Pour le mesurer : relire un
  échantillon **aléatoire** de ≈ 150 questions, noter les clés fausses et
  estimer leur lien avec la confiance d'extraction et la provenance. Les
  signaux « autre chapitre suggéré » et « désaccord de vérification » ne sont
  pas reliés aux erreurs dans la simulation (le premier concerne le classement,
  le second n'a pas encore tourné).
- **(b) Mélange des matières.** Les sessions simulées tirent dans toute la
  banque, maths et physique confondues, et le niveau est unidimensionnel. Dans
  la plateforme, l'inadéquation se calculerait par matière.
- **(b) Réponses courtes.** Une clé fausse sur une réponse courte est presque
  toujours notée fausse : sa discrimination est moins négative que pour un QCM
  (−0,08 contre −0,12 en moyenne, lien modéré). Mesuré sur 10 réplications
  (lien modéré, 200 relectures, ordre « inadéquation ») : 56 % des réponses
  courtes à clé fausse trouvées contre 69 % des QCM avec 30 réponses par
  question ; 97 % contre 98 % avec 100 réponses. Un indicateur de difficulté
  anormale (b calibré très au-dessus de l'annotation, que `calibrer.py` renvoie
  déjà en validation) pourrait compléter ; il n'a pas été simulé.
- **Graines et reproductibilité.** Graine 2026 ; chaque réplication a ses
  propres flux aléatoires, donc les résultats ne dépendent pas du nombre de
  processus.

## 5. Ce que cela implique

1. **Garder la recalibration**, mais ne l'appliquer qu'aux questions qui ont
   assez de réponses (≈ 30) ou resserrer l'a priori quand l'annotation est
   bonne : avec 7 réponses par question, elle peut dégrader légèrement la
   mesure.
2. **Ajouter l'inadéquation (corrélation point-bisériale) à la file de
   validation** dès que les questions ont quelques dizaines de réponses : c'est
   le signal le plus fort de la simulation, et il ne dépend pas des hypothèses
   sur l'extraction.
3. **Mesurer le lien entre signaux et erreurs** sur un échantillon aléatoire
   relu, avant de présenter la file de priorité comme efficace.
