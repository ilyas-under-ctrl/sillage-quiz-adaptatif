# Classifieur de chapitre : références simples, modèles entraînés et boucle de corrections

Code : `ml/chapitres/` · tests : `ml/tests/test_chapitres.py` · résultats : `ml/sorties/resultats/chapitres_*`

## Question

Chaque question de la banque (1 866) appartient à un des 37 chapitres du programme (`data/referentiel/chapitres.json` : 16 de mathématiques, 14 de physique, 7 de chimie). Aujourd'hui, `pipeline/plongements.py` suggère un chapitre par vote des 7 plus proches voisins sur les plongements multilingual-e5-base, et cette suggestion sert à trier la file des validateurs.

Deux questions :

1. Un modèle entraîné fait-il mieux que ce kNN et que des références simples, mesuré avec le même protocole ?
2. Comment les corrections des validateurs reviennent-elles dans l'entraînement ?

## Données

- **1 866 questions** et 36 chapitres présents sur 37 : C01 (cinétique chimique) n'a aucune question.
- **Étiquettes « argent ».** Le chapitre a été choisi par le modèle d'extraction et n'a pas encore été relu par un humain. Toutes les exactitudes ci-dessous mesurent donc l'**accord avec l'étiquetage du modèle d'extraction**, pas avec une vérité vérifiée.
- **Très déséquilibré.**
  - P09 (lois de Newton) : 220 questions (11,8 %) ; P05 (dipôle RC) : 168 ; M15 (algèbre et calcul) : 134.
  - Moins de 5 questions, évalués mais signalés : C01 (0), C06 (1), C07 (1), P08 (3).
  - Juste au-dessus de 5 : C02, M13 (5 chacun), C03 (7), C04 (9).
  - La chimie ne compte que 43 questions.
- **Distribution complète :** `python -m ml.chapitres.donnees`, ou `distribution` dans `chapitres_details.json`.

## Protocole

- **Groupes.** Ils réunissent :
  - les doublons de `data/embeddings/analyse.json` : 290 paires de similarité ≥ 0,98 sur l'énoncé seul, par exemple la même question dans les épreuves SM et SE ;
  - les questions d'un même exercice, qui partagent un contexte. Le `groupe` est préfixé par le sujet, car 4 identifiants se répètent d'un sujet à l'autre.

  On obtient 887 groupes, dont le plus gros compte 44 questions. Un groupe entier tombe toujours dans le même pli (vérifié par les tests).
- **Validation croisée** à 5 plis groupés et stratifiés (`StratifiedGroupKFold`) : 372 à 374 questions par pli.
- **Hyperparamètres** (C, poids de classe, k, arrêt précoce de l'encodeur affiné). Ils sont choisis sur une validation interne groupée, tirée des seuls plis d'entraînement, sans jamais regarder le pli de test.
- **Deux exactitudes.**
  - « 37 classes » : argmax sur tous les chapitres.
  - « Dans la matière » : la matière est toujours connue dans l'application, on ne garde que ses chapitres. C'est le chiffre utile.

  Macro-F1, top-3, ECE et confusions sont calculés dans la matière. Le macro-F1 est mis en commun sur les prédictions hors pli, sur les 36 chapitres présents.
- **Comparaison appariée avec le kNN** de référence (k = 7, protocole du pipeline, mêmes plis). Deux mesures :
  - la différence d'exactitude pli par pli (moyenne ± écart-type, plis gagnés) ;
  - un test de McNemar exact sur les 1 866 prédictions hors pli.
- **Calibration.** ECE sur 10 bacs de la confiance (probabilité du chapitre prédit), puis après mise à l'échelle par température. La température d'un pli est ajustée sur les prédictions hors pli des quatre autres : pas de fuite.

## Reproduction du kNN documenté

| Protocole | Exactitude |
|---|---|
| `pipeline/plongements.py` : leave-one-out, copies (≥ 0,98) exclues du vote, k = 7, même matière | **73,1 %** (= `analyse.json`, même chapitre prédit pour 100 % des questions) |
| idem, mais le **groupe entier** est exclu du vote (doublons + même exercice) | 63,2 % |
| kNN k = 7, validation croisée groupée 5 plis | 63,8 % ± 3,2 |
| chapitre le plus fréquent (P09) / le plus fréquent de la matière | 11,8 % / 20,0 % |
| même leave-one-out, restreint au **jeu de référence** (90 questions, ENSA 2025 + ENSAM 2013, transcrites par agent) | **58,9 %** (classe majoritaire 18,9 %) |

Le chiffre de `docs/pipeline.md` (58,9 %, contre 18,9 % pour la classe majoritaire) se reproduit **exactement**, mais sur le jeu de référence de 90 questions de la section « Ce que le jeu de référence a déjà montré ». Sur la banque entière (1 866 questions), le même code donne 73,1 % : c'est le chiffre de `analyse.json`. `docs/pipeline.md` n'a pas été modifié.

Les 73,1 % sont flattés : une question vote avec les autres questions de son exercice, qui partagent son contexte et presque toujours son chapitre. Exclure le groupe entier ramène le kNN à 63 %. C'est le niveau honnête de la référence, et celui que reproduit la validation croisée groupée.

## Résultats

Validation croisée groupée 5 plis. Les exactitudes sont en %, avec moyenne ± écart-type sur les plis. Les colonnes « Δ kNN » et « McNemar » comparent chaque modèle au kNN k = 7. Le tableau est trié par exactitude dans la matière.

| Modèle | Texte | Exact. 37 cl. | Exact. matière | Macro-F1 | Top-3 | Maths / Phys. / Chimie | ECE → température | Δ kNN (plis gagnés) | McNemar p |
|---|---|---|---|---|---|---|---|---|---|
| e5-base affiné (Modal) | énoncé d'abord | 76,0 | **76,0 ± 3,6** | **68,5** | 94,7 | 75,6 / 76,1 / 81,4 | 0,129 → 0,040 | +12,2 ± 2,1 (5/5) | 2e-25 |
| TF-IDF + traits LaTeX + LR | complet | 75,0 | 75,8 ± 4,3 | 61,7 | 94,2 | 74,0 / 77,7 / 69,8 | 0,056 → 0,071 | +12,0 ± 2,1 (5/5) | 3e-25 |
| TF-IDF + LR | complet | 74,7 | 75,0 ± 4,2 | 62,0 | 94,4 | 73,0 / 76,9 / 72,1 | 0,055 → 0,044 | +11,2 ± 2,5 (5/5) | 6e-26 |
| **e5-base gelé + LR (retenu)** | complet | 74,5 | 74,6 ± 4,0 | 62,8 | **95,4** | 73,6 / 75,7 / 72,1 | **0,020** → 0,021 | +10,8 ± 2,3 (5/5) | 3e-25 |
| e5-base gelé + LaTeX + LR | complet | 72,9 | 73,5 ± 3,0 | 59,2 | 93,3 | 70,7 / 76,1 / 72,1 | 0,073 → 0,036 | +9,7 ± 2,2 (5/5) | 4e-16 |
| e5-large-instruct gelé + LR | complet | 69,1 | 69,4 ± 2,8 | 63,6 | 94,2 | 69,8 / 68,9 / 72,1 | 0,196 → 0,025 | +5,6 ± 1,6 (5/5) | 6e-06 |
| TF-IDF + LR | énoncé + options | 68,0 | 68,9 ± 2,7 | 57,1 | 90,3 | 71,6 / 66,9 / 62,8 | 0,060 → 0,064 | +5,1 ± 2,7 (5/5) | 4e-05 |
| TF-IDF + LR | énoncé seul | 65,4 | 66,1 ± 1,8 | 53,8 | 90,2 | 72,7 / 60,6 / 60,5 | 0,056 → 0,039 | +2,3 ± 3,0 (3/5) | 0,08 |
| **kNN e5-base, k = 7 (référence)** | complet | — | 63,8 ± 3,2 | 53,4 | 90,2 | 66,9 / 61,1 / 65,1 | 0,093 → 0,110 | — | — |
| kNN e5-base, k choisi | complet | — | 63,2 ± 3,5 | 55,9 | 87,7 | 65,3 / 61,1 / 67,4 | 0,112 → 0,113 | −0,6 ± 5,4 (3/5) | 0,46 |
| kNN e5-large-instruct | complet | — | 59,6 ± 1,8 | 55,3 | 84,9 | 62,8 / 55,9 / 79,1 | 0,176 → 0,038 | −4,2 ± 3,1 (0/5) | 0,0009 |
| Traits LaTeX seuls + LR | complet | 57,1 | 59,4 ± 2,1 | 43,5 | 85,2 | 57,5 / 60,9 / 62,8 | 0,049 → 0,049 | −4,4 ± 4,3 (1/5) | 0,002 |
| Classe majoritaire | — | 11,8 | 20,0 ± 0,1 | 3,5 | 45,2 | 15,9 / 22,5 / 46,5 | 0,002 | −43,8 | 1e-153 |

« — » dans la colonne 37 classes : le kNN ne vote qu'avec des voisins de la même matière, comme dans le pipeline. Il est donc toujours « dans la matière ». Quand moins de 3 chapitres reçoivent des votes, son top-3 est complété par les chapitres les plus fréquents de la matière. Macro-F1 : mis en commun sur les 1 866 prédictions hors pli (la moyenne par pli, dans `chapitres_resultats.csv`, est plus haute car chaque pli ignore les chapitres absents). Fichiers : `chapitres_resultats.csv` (toutes les colonnes) et `chapitres_details.json` (hyperparamètres choisis par pli, F1 par chapitre, bacs de calibration).

**Lecture**

- **Les cinq meilleurs modèles entraînés battent nettement le kNN**, de +9,7 à +12,2 points dans la matière, dans les 5 plis sur 5. e5-large-instruct + LR et TF-IDF sur énoncé + options le battent aussi (+5 à +6 points, 5 plis sur 5, p < 1e-4). TF-IDF sur l'énoncé seul ne le bat pas significativement (p = 0,08), et les traits LaTeX seuls font moins bien que lui.
- **Les quatre premiers ne se distinguent pas entre eux.** McNemar entre l'encodeur affiné et :
  - TF-IDF : p = 0,33 ;
  - e5 gelé + LR : p = 0,19 (+1,3 point) ;
  - TF-IDF + LaTeX : p = 0,92.

  L'écart-type entre plis (3 à 4 points) est plus grand que les écarts entre ces modèles. **Une simple régression logistique sur TF-IDF fait aussi bien que l'encodeur affiné en exactitude.** L'encodeur affiné garde l'avantage en **macro-F1** (68,5 contre 62 environ) : il reconnaît mieux les petits chapitres.
- **Le texte compte plus que le modèle.**
  - Le contexte de l'exercice apporte beaucoup : TF-IDF passe de 66,1 % (énoncé seul) à 68,9 % (+ options) puis à 75,0 % (+ contexte).
  - L'effet est fort en physique, où le contexte décrit le montage (60,6 % → 76,9 %).
  - En mathématiques, l'énoncé seul suffit presque (72,7 %).
- **Les traits LaTeX** seuls font moins bien que le kNN (59,4 % contre 63,8 %), n'ajoutent rien de significatif au TF-IDF (+0,8 point, p = 0,34) et dégradent l'e5 gelé.
- **e5-large-instruct gelé** (1,1 Go, plus grand) fait **moins bien** que e5-base, en LR comme en kNN. Deux raisons possibles : son invite d'instruction n'a pas été réglée, et le pipeline a été écrit pour e5-base. Nous n'avons pas cherché plus loin. e5-large et bge-m3 (2,2 Go chacun) dépassaient la limite de taille fixée ; e5-large-instruct (1,1 Go en fp16) a été encodé sur Modal.

**Modèle retenu : e5-base gelé + régression logistique** (`lr_e5`). Raisons :

- son exactitude n'est pas distinguable de celle des meilleurs ;
- il a le meilleur top-3 (95,4 %) ;
- sa confiance est la mieux calibrée sans retouche (ECE 0,020), ce qui compte puisque la file des validateurs se trie sur cette confiance ;
- il utilise les vecteurs que `pipeline/plongements.py` calcule déjà ;
- il se réentraîne en quelques secondes sur CPU.

L'encodeur affiné serait le choix si le macro-F1 (petits chapitres) devenait prioritaire. Il demande alors un GPU pour chaque réentraînement et une température (T ≈ 1,7) pour calibrer sa confiance. Son point de contrôle complet (`modal_affinage.py --mode final`) n'a pas été produit : ce chemin de code n'a pas été exécuté.

## Calibration et confusions

- **Encodeur affiné : trop sûr de lui.** Plus de deux fois sur trois, ses prédictions affichent ≥ 0,9 de confiance (1 291 questions sur 1 866), pour 87 % de réussite ; entre 0,7 et 0,8, il ne réussit que 55 %. ECE 0,129, ramenée à 0,040 par une température ajustée hors pli (T = 1,68 à 1,78).
- **kNN : la confiance actuelle de la file** (part des votes) a une ECE de 0,093, mesurée en validation croisée groupée (pas dans le leave-one-out du pipeline).
- **e5 gelé + LR : 0,020**, sans retouche.

Paires de chapitres les plus confondues (encodeur affiné, prédictions hors pli, dans la matière) :

| Paire | Erreurs | Commentaire |
|---|---|---|
| P09 Lois de Newton / P12 Aspects énergétiques | 67 | même situation (chute, plan incliné) traitée par les forces ou par l'énergie |
| P09 / P11 Systèmes oscillants | 42 | pendule, ressort : mouvement ou oscillateur |
| M12 Arithmétique / M15 Algèbre et calcul | 32 | M15 est un chapitre « fourre-tout » ajouté à l'extraction |
| P05 Dipôle RC / P07 RLC | 31 | circuits mixtes |
| M02 Dérivation / M15 | 20 | |
| P05 RC / P13 Électricité générale | 19 | |
| P05 RC / P06 RL | 14 | |
| M01 Limites / M15 | 14 | |
| M11 Probabilités / M15 | 13 | |
| M01 Limites / M02 Dérivation | 12 | |

Une grande part de ces « erreurs » sont des questions qui relèvent vraiment de deux chapitres ; avec des étiquettes argent, le désaccord ne dit pas qui a tort. F1 nul pour P08, C06 et C07 (1 à 3 questions) ; M03 (11 questions) est à 0,17 et M06 (16) à 0,37.

## Boucle de corrections

`python -m ml.chapitres.reentrainer` :

1. lit `data/registre/corrections.jsonl`, produit par l'export du registre de validation. Chaque ligne a la forme `{"cle", "champ": "chapitre", "avant", "apres", "date", "validateur"}`. Seules les lignes `champ = "chapitre"` comptent ; pour une même question, la date la plus récente gagne. Codes hors référentiel et clés inconnues : ignorés avec un avertissement. Un « avant » qui ne correspond pas à l'étiquette actuelle : avertissement, la correction s'applique quand même ;
2. applique les corrections aux étiquettes. C01 est représentable, même sans question aujourd'hui ;
3. réentraîne le modèle retenu sur l'entraînement d'une **séparation fixe** (`chapitres_separation.json` : 374 questions de test, groupées et stratifiées, tirées une fois) ;
4. note **avant** (étiquettes d'origine) et **après** (étiquettes corrigées) sur ces mêmes questions de test, avec les étiquettes corrigées ;
5. réajuste sur toutes les questions et écrit le point de contrôle `ml/sorties/modeles/chapitres/lr_e5.joblib` (220 Ko, hors dépôt). Le rapport va dans `chapitres_reentrainement.json`.

**Situation au 14/12/2026.** Le fichier de corrections n'existe pas encore. Le script le signale, entraîne sur les étiquettes d'origine et écrit le point de contrôle. Sur la séparation fixe : exactitude dans la matière 72,5 %, macro-F1 64,4 %, top-3 96,0 % (avant = après).

### Simulation (aucun validateur humain : ce ne sont pas des corrections réelles)

`python -m ml.chapitres.reentrainer --simulation [--bruit uniforme|proche]`

**Mise en place**

- On fausse **20 %** des étiquettes d'entraînement (298 questions sur 1 492), en les remplaçant par un autre chapitre **de la même matière**. Deux bruits :
  - « uniforme » : un chapitre tiré au hasard ;
  - « proche » : le chapitre le plus probable après le bon selon un modèle propre (P09 pris pour P12 plutôt que pour P03). C'est une erreur plausible ; comme ce modèle est de la même famille que celui qui trie la file, c'est aussi le **pire cas** pour ce détecteur.
- Les validateurs relisent par lots de 100. Une question relue retrouve son étiquette d'origine. Deux ordres de relecture :
  - (a) **aléatoire** ;
  - (b) **confiance la plus basse d'abord** : probabilité hors pli que le modèle donne à l'étiquette actuelle, recalculée après chaque lot.
- Ce qui ne change pas :
  - le test (374 questions) n'est jamais faussé ;
  - modèle : e5 gelé + LR, avec C = 10 et une tolérance relâchée (1e-3) pour tenir ~200 réentraînements. Ce n'est pas exactement le modèle retenu (C = 100), d'où 70,6 % sans bruit au lieu de 72,5 % sur le même test ;
  - 3 graines.
- L'axe horizontal compte les questions **relues**, c'est-à-dire le coût pour les validateurs.

| Questions relues | 0 | 100 | 200 | 300 | 400 | 500 | 600 | 800 |
|---|---|---|---|---|---|---|---|---|
| **Bruit uniforme** — erreurs restantes, aléatoire | 298 | 280 | 265 | 244 | 223 | 204 | 184 | 145 |
| erreurs restantes, confiance basse d'abord | 298 | 203 | 113 | **52** | 26 | 14 | 8 | 4 |
| exactitude test, aléatoire | 70,3 | 71,4 | 71,4 | 70,3 | 70,0 | 70,2 | 70,2 | 71,4 |
| exactitude test, confiance basse d'abord | 70,3 | 70,3 | 70,2 | 70,7 | 71,2 | 70,9 | 70,7 | 71,1 |
| **Bruit proche** — erreurs restantes, aléatoire | 298 | 283 | 266 | 241 | 221 | 199 | 178 | 140 |
| erreurs restantes, confiance basse d'abord | 298 | 275 | 236 | 194 | 162 | 121 | 90 | 48 |
| exactitude test, aléatoire | 65,5 | 66,2 | 67,1 | 66,8 | 68,4 | 68,2 | 68,5 | 70,7 |
| exactitude test, confiance basse d'abord | 65,5 | 67,5 | 67,4 | 68,1 | 67,8 | 67,9 | 68,5 | 69,7 |

Sans bruit, le modèle de la simulation fait 70,6 % sur ce test. L'écart-type entre graines est de 0,5 à 3 points. Courbes : `chapitres_simulation_uniforme.png` et `chapitres_simulation_proche.png` ; données : les `.csv` du même nom.

**Ce que montre la simulation**

1. **Trier la file par la confiance du modèle trouve les erreurs bien plus vite.**
   - Bruit uniforme : 300 questions relues (20 % de l'entraînement) suffisent pour corriger 83 % des étiquettes faussées, contre 18 % en ordre aléatoire.
   - Bruit plausible, plus difficile à repérer : 46 % contre 26 % après 400 relectures, 84 % contre 53 % après 800.
2. **L'exactitude ne suit pas aussi nettement.**
   - Le bruit uniforme ne coûte presque rien au modèle (70,3 % contre 70,6 % sans bruit) : il n'y a rien à regagner.
   - Le bruit plausible coûte 5 points ; les deux ordres de relecture en regagnent l'essentiel, mais leurs courbes d'exactitude se chevauchent, avec un écart-type de 2 à 3 points entre graines.

   Notre hypothèse : les erreurs que le modèle repère, il les « corrige » déjà de lui-même. Celles qui le trompent le plus sont celles qu'il a absorbées, donc les dernières de la file. Avec 3 graines et 374 questions de test, cela reste une hypothèse.
3. **Conséquence pratique.** La confiance du modèle est un bon outil pour **trouver** les étiquettes fausses : c'est le rôle de la file. Mesurer le gain en exactitude demandera un vrai jeu de test relu par des humains.

## Brancher le classifieur dans `pipeline/plongements.py`

Ce fichier n'est pas modifié ici. Le remplacement prévu :

1. **Questions nouvelles** (pas d'étiquette). Après le calcul de `vecteurs`, remplacer le vote `voisins(...)` par :

   ```python
   from ml.chapitres import donnees as D, metriques as M, modeles as K, predire as Pr
   point = Pr.charger()                      # ml/sorties/modeles/chapitres/lr_e5.joblib
   P = point["modele"].predict_proba(K.entrees([""] * len(questions), matieres, e5=vecteurs))
   colonnes = np.array([D.matiere_du_chapitre(c) for c in point["codes"]])
   P = M.masquer(P, matieres[:, None] == colonnes[None, :])     # dans la matière connue
   suggestion = [point["codes"][j] for j in P.argmax(1)]
   confiance = P.max(1)                                         # calibrée (ECE 0,02)
   ```

   Les vecteurs du pipeline sont exactement ceux du modèle : cosinus de 1,0000 entre `questions.npz` et un réencodage par `predire.py`. Pour une seule question : `predire.predire(texte, matiere)` renvoie les 3 chapitres les plus probables et leur probabilité.
2. **Questions déjà annotées** (la file de validation). Ne pas utiliser le modèle final : il a appris ces étiquettes et serait d'accord avec elles par mémoire (98,5 % d'accord sur la banque, contre 74,6 % hors pli). Utiliser les probabilités **hors pli** (5 plis groupés, comme `evaluer.py` ; `ml/sorties/cache/chapitres/hors_pli_lr_e5.npy`).
3. **Signal de doute pour la file.** La probabilité hors pli de l'**étiquette annotée** est un meilleur signal que « chapitre suggéré différent » (−0,3 dans `priorite_validation`). Dans la simulation, après 300 relectures (20 % de l'entraînement), elle a trouvé 83 % des erreurs uniformes et 35 % des erreurs plausibles, contre 18 % et 19 % en ordre aléatoire. Elle peut remplacer ce terme binaire.
4. **Après chaque export du registre :** lancer `reentrainer`, puis régénérer les suggestions.

Les points 2 et 4 sont faits par le service IA et la boucle ci-dessous. Les points 1 et 3 ne sont pas faits : `pipeline/plongements.py` et `priorite_validation` ne sont pas modifiés.

## Mise en service et boucle de réentraînement

**Point de contrôle servi.** `python -m ml.chapitres.exporter_service` convertit `lr_e5.joblib` en `data/modeles/chapitres/lr_e5.npz` (≈ 210 Ko, versionné, sans pickle). Ce fichier contient :

- les poids, le biais et les classes. Le service calcule `softmax(W·x + b)` en NumPy, sans scikit-learn ni PyTorch dans l'image, et l'export vérifie que le résultat est identique à `predict_proba` ;
- les probabilités **hors pli** des 1 866 questions d'entraînement : 5 plis groupés, mêmes hyperparamètres, étiquettes corrigées. Elles donnent 74,4 % d'accord, et la suggestion diffère de l'annotation pour 478 questions ;
- la méta : version (`lr_e5-AAAAMMJJTHHMMSSZ`), date, nombre d'étiquettes, corrections, scores avant/après sur la séparation de test fixe, et version précédente.

Le même export écrit `suggestions.json`, que `importer_questions` lit en priorité. La file de validation reçoit ainsi `chapitre_suggere` et `confiance_classement` hors pli. Sans ce fichier, elle reprend le vote kNN de `analyse.json`.

En Docker, `./data/modeles` est monté en lecture seule dans le conteneur `ia`, et `IA_CLASSIFIEUR` désigne le `.npz`. Un nouveau point de contrôle se recharge à chaud, sans reconstruire l'image.

**Contrat du service IA** (`services/ia/app/chapitres.py`). Chaque prédiction est journalisée dans `decisions` avec :

- `politique = classement_chapitre` ;
- `confiance` = probabilité du premier chapitre ;
- dans `details` : version, source, top-3 et chapitre annoté.

| Route | Réponse |
|---|---|
| `GET /chapitres/predire/{cle}?k=3` | `disponible`, `version`, `source` (`hors_pli` pour une question d'entraînement, `modele` sinon), `matiere`, `chapitre_annote`, `chapitre`, `confiance`, `top` (les k premiers chapitres **de la matière** ; la distribution sur les chapitres de la matière somme à 1, probabilités calibrées, ECE 0,020 sans retouche), `decision_id`. Sans plongement ou sans point de contrôle : `disponible: false` et `raison`, sans rien journaliser |
| `GET /chapitres/modele` | version, `date_entrainement`, `etiquettes_entrainement`, `corrections`, `exactitude_test`, `test` (avant/après), `exactitude_hors_pli`, `precedente` |
| `POST /chapitres/recharger` | relit le `.npz` ; mêmes champs, plus `version_avant_rechargement` |
| `GET /classement/{cle}` | forme inchangée (`cle`, `chapitre`, `confiance`, `votes`), plus `source` : le classifieur s'il est disponible, sinon le vote kNN historique (`source: knn`) |

**La boucle**, en une commande, depuis la racine :

```text
.venv-ml\Scripts\python.exe -m ml.chapitres.boucle --ia http://localhost:8200 --importer
```

Elle enchaîne cinq étapes :

1. `manage.py exporter_corrections --champ chapitre` ;
2. `ml.chapitres.reentrainer`, qui produit un nouveau joblib horodaté ;
3. `ml.chapitres.exporter_service` ;
4. `POST /chapitres/recharger`, puis `GET /chapitres/modele` ;
5. `manage.py importer_questions`.

Les questions déjà validées ou rejetées gardent leurs champs. Options d'essai à blanc :

- `--base` : une copie de `db.sqlite3` ;
- `--dossier` : un dossier temporaire, pour que rien de réel ne soit remplacé ;
- `--corrections` : un fichier prêt à l'emploi, qui saute l'étape 1.

**Essai à blanc du 14/12/2026.** Aucune correction humaine de chapitre n'existe encore. Les étapes :

- **Copie de la base** (migrée), avec un service IA temporaire sur le port 8299 et sa propre base : le registre exporte **0 correction**. La version passe de `lr_e5-20261214T031009Z` à `lr_e5-20261214T032938Z`, et l'exactitude de test reste 72,5 % avant comme après.
- **40 corrections SYNTHÉTIQUES** (validateur `ESSAI-SYNTHETIQUE`) : chaque fois, le chapitre hors pli remplace l'annotation, sur 40 désaccords tirés au hasard. Le service recharge `lr_e5-20261214T033008Z` :

| Mesure | Avant | Après |
|---|---|---|
| exactitude | 73,3 % | 76,2 % |
| macro-F1 | 0,642 | 0,663 |

40 étiquettes ont changé, dont 6 dans le test. La hausse est en partie circulaire : ces « corrections » reprennent l'avis du modèle. L'essai montre la mécanique, pas un gain.

Le point de contrôle réel (`ml/sorties/modeles/chapitres/lr_e5.joblib`) et `data/modeles/chapitres/` n'ont pas été touchés.

## Limites

- **Étiquettes argent, des deux côtés.** L'entraînement et le test portent les chapitres du modèle d'extraction. 76 % veut dire « d'accord avec l'extraction 3 fois sur 4 », pas « juste 3 fois sur 4 ». Un échantillon relu par un humain (par exemple 200 questions, stratifiées par chapitre) est nécessaire pour une exactitude vraie. Ce jeu de test fixe devrait remplacer la séparation actuelle dès que les corrections arrivent.
- **Chapitres minuscules.**
  - P08, C06, C07 (1 à 3 questions) ne sont jamais reconnus et C01 n'a aucun exemple : le modèle ne peut pas les proposer tant qu'aucune correction n'y envoie de question.
  - La chimie (43 questions) a une exactitude très incertaine (± 7 points environ).
- **Chapitres qui se recouvrent.** P09/P12/P11 et M15 (« algèbre et calcul », chapitre fourre-tout) concentrent les confusions. Une partie relève de la taxonomie, pas du modèle : autoriser deux chapitres par question, ou préciser la consigne d'annotation, réglerait plus que le modèle.
- **Variance.** 5 plis, environ 370 questions de test par pli : l'écart-type est de 3 à 4 points. Les écarts de moins de 2 points entre les meilleurs modèles ne sont pas significatifs. L'encodeur affiné a été entraîné une seule fois par pli (une graine).
- **Le modèle plus grand n'a pas été réglé** (invite d'e5-large-instruct, longueur maximale) : sa contre-performance ne prouve pas qu'un grand modèle est inutile.
- **La simulation** fausse des étiquettes selon un modèle de bruit choisi par nous, sur un test lui-même argent. Elle montre la mécanique de la boucle, pas le gain qu'apporteront de vraies corrections.

## Reproduire

```text
python -m ml.chapitres.donnees                                     # distribution, groupes, plis
python -m modal run ml/chapitres/modal_affinage.py --mode affiner  # encodeur affiné, 5 plis (GPU L4)
python -m modal run ml/chapitres/modal_affinage.py --mode encoder  # e5-large-instruct gelé
python -m ml.chapitres.evaluer                                     # banc complet (~1 h CPU)
python -m ml.chapitres.reentrainer                                 # corrections → point de contrôle
python -m ml.chapitres.reentrainer --simulation --bruit proche     # simulation (~10 min)
python -m ml.chapitres.predire --cle ensa-2015-maths-q06
python -m ml.chapitres.exporter_service                            # point de contrôle -> data/modeles/chapitres
python -m ml.chapitres.boucle --ia http://localhost:8200 --importer # registre -> réentraînement -> service
python -m pytest ml/tests/test_chapitres.py -q
```

Tout tourne sur CPU sauf les deux commandes Modal (GPU L4, 0,000206 $/s). Le 14/12/2026 :

| Exécution | Secondes GPU | Coût estimé |
|---|---|---|
| essai (1 pli, 1 époque) | 38 | 0,008 $ |
| encodeur affiné, 5 plis en parallèle | 989 | 0,204 $ |
| e5-large-instruct gelé | 23 | 0,005 $ |
| **Total** | **1 050** | **0,22 $** |

Borne haute, qui facture chaque conteneur du lancement à l'extinction : 0,35 $.

Réglages de l'encodeur affiné :

- multilingual-e5-base, moyenne masquée, puis une tête linéaire ;
- entropie croisée pondérée par l'inverse de la fréquence (plafond 10) ;
- AdamW, 3e-5 pour l'encodeur, 1e-3 pour la tête, montée linéaire sur 10 % des pas ;
- lots de 16, 384 jetons, bf16 ;
- texte « énoncé d'abord », pour qu'une troncature coupe le contexte et non la question : 127 questions dépassent 384 jetons ;
- au plus 12 époques, arrêt après 3 sans progrès sur la validation interne. Meilleures époques : 5, 12, 6, 5 et 8.
