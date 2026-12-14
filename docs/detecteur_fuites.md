# Détecteur de fuites entraîné localement

Code : `ml/fuites/` · tests : `ml/tests/test_fuites.py` · résultats : `ml/sorties/resultats/fuites_*` ·
journaux : `ml/sorties/logs/fuites_*.log` · meilleur cross-encodeur : `ml/sorties/modeles/fuites/` (non versionné).

```bash
.venv-ml\Scripts\python.exe -m ml.fuites.executer --phase dev    # entraîne, choisit tout sur DEV, gèle la configuration
.venv-ml\Scripts\python.exe -m ml.fuites.executer --phase test   # évalue une seule fois sur TEST
.venv-ml\Scripts\python.exe -m pytest ml/tests/test_fuites.py -q
```

## Question

Quand un élève choisit une mauvaise option, l'application affiche un retour court (« Ce qui a pu se
passer »). Ce retour **fuit** si, après l'avoir lu, l'élève peut désigner la bonne option sans faire le
raisonnement restant : il désigne l'option, il en donne la valeur finale, ou il donne une étape après
laquelle la réponse est immédiate (grille `RUBRIQUE` de `pipeline/diagnostiquer_distracteurs.py`).
Aujourd'hui, ce contrôle est fait par un juge LLM (Claude Sonnet, consigne v2). La question posée ici :
un petit classifieur entraîné sur nos propres données, exécuté hors ligne et gratuitement, fait-il
aussi bien ?

**Réponse courte : non.** Le modèle choisi d'avance sur DEV (TF-IDF retour + bonne option, meilleure AP
DEV) obtient sur TEST un F1 de 0,61 et un κ de 0,22. C'est le niveau de la référence triviale « tout
fuit » (F1 0,62), alors que le juge Sonnet atteint un F1 de 0,76 et un κ de 0,58.

Le meilleur des cinq modèles entraînés **après coup, sur TEST**, est e5 gelé + régression logistique :
F1 0,66, κ 0,33. Ce choix a posteriori est optimiste, car ce modèle était le plus faible sur DEV. Son
écart de F1 avec Sonnet a un intervalle de confiance qui touche à peine zéro ; pour tous les autres
modèles, l'écart est significatif.

Face au juge Haiku (F1 0,64, κ 0,42), le meilleur modèle a posteriori est un peu au-dessus en F1 et en
dessous en κ.

## Données

Un exemple réunit l'énoncé (avec son contexte), les propositions, la bonne option, l'option fausse
choisie et le retour, associés à une étiquette « fuite » (vrai ou faux). Le chargement réutilise les
fonctions du pipeline (`etats`, `verdicts`, `charger_questions`), sans appel d'API.

| Source | Rôle | Exemples | Questions | Taux de fuite |
|---|---|---|---|---|
| Juge Sonnet v2 sur les retours v1 (étiquettes « argent ») | entraînement et validation | 1 812 jugés sur 1 826 | 632 | 37 % |
| Juge Sonnet v2 sur les retours v2 réécrits (argent) | entraînement et validation | 666 | — | 13 % |
| Étalon DEV (3 annotateurs automatiques : agents Claude distincts, pas des humains, vote majoritaire) | réglages | 144 | 49 | 42 % |
| Étalon TEST (3 annotateurs automatiques : agents Claude distincts, pas des humains, vote majoritaire) | évaluation finale, une seule fois | 144 | 50 | 44 % |

**Découpage par question, et même au-delà.** Les annales reprennent parfois la même question (on
compte 290 paires quasi identiques dans `data/embeddings/analyse.json`, de similarité au moins 0,98), et
les questions d'un même exercice partagent leur contexte. Les questions sont donc réunies en groupes :
ce sont les composantes connexes formées par les doublons et les questions d'un même exercice. Tout
groupe qui contient une question de DEV ou de TEST est retiré de l'entraînement. Cela retire 190
questions (décompte direct) : les 99 de l'étalon, plus 91 qui leur sont liées par un doublon ou par un
exercice commun.

La validation (15 %) est tirée elle aussi groupe par groupe. Il reste :

- **entraînement** : 1 515 exemples, dont 1 118 v1 et 397 v2, sur 375 questions, avec 30 % de fuites ;
- **validation** : 268 exemples sur 67 questions, avec 31 % de fuites.

Un test vérifie qu'aucun groupe n'est partagé (`test_vraies_decoupes_sans_question_partagee`).

**Bruit des étiquettes.** Les étiquettes d'entraînement sont les verdicts du juge, pas la vérité.
Contre l'étalon, ce juge n'atteint qu'un F1 de 0,70 sur DEV (κ 0,52) et de 0,76 sur TEST (κ 0,58).
Environ un verdict sur cinq est donc faux, surtout des fuites manquées (rappel de 0,63 à 0,71). Un
modèle qui imiterait parfaitement le juge serait plafonné à son niveau ; un modèle entraîné sur ce
bruit ne peut pas espérer le dépasser, sauf par chance.

Il y a aussi un **décalage de distribution**. Les retours v2, réécrits pour ne pas fuir, ont un style
différent et seulement 13 % de fuites, alors que l'étalon ne contient que des retours v1. Le choix
« v1 seul » ou « v1 + v2 » est donc traité comme un réglage, décidé sur DEV pour chaque modèle.

## Modèles, du plus simple au plus riche

| Modèle | Description |
|---|---|
| (a) `majoritaire_sans_fuite`, `toujours_fuite` | Constantes. |
| (b) `regle_texte_bonne` | Le retour contient-il la bonne option ? Normalisation LaTeX (`\dfrac`, `\left`, `{,}`, `\mathrm`, espaces), correspondance bornée (« 4 » ne correspond pas dans « 14 »), occurrence ignorée si elle est incluse dans une recopie de l'option choisie, plus l'heuristique de phrases du pipeline. Seul réglage, sur DEV : la longueur minimale de l'option, retenue à 1. Une variante sur la valeur numérique a été essayée sur DEV : elle baissait la précision et a été écartée. |
| (c) `tfidf_retour` | TF-IDF sur n-grammes de caractères (2 à 5) et de mots (1 et 2) du retour, suivi d'une régression logistique pondérée par classe. |
| (c) `tfidf_retour_bonne` | Idem, plus le TF-IDF de la bonne option et deux similarités cosinus (retour~bonne, retour~choisie). Elles sont nécessaires parce qu'un modèle linéaire sur sacs de mots ne voit pas sinon que le retour recopie la bonne option. |
| (d) `e5_gele_lr` | `multilingual-e5-base` gelé encode séparément le retour, la bonne option et l'option choisie. Les traits sont [r, b, r⊙b, r⊙c, cos(r,b), cos(r,c)], suivis d'une régression logistique. |
| (e) `cross_encodeur` | `almanach/camembert-base` entièrement affiné, avec une tête linéaire sur la moyenne des états. Segment 1 (jamais tronqué) : bonne réponse, option choisie, retour. Segment 2 : propositions puis énoncé, tronqué à 384 jetons. Perte BCE pondérée (pos_weight = négatifs/positifs), AdamW à 3e-5, précision mixte, lots de 8 × 2. Jusqu'à 12 époques, arrêt précoce (patience 4) sur l'AP de la validation argent. |
| (f) `cross_encodeur_plus_or_dev` | Le modèle (e), affiné en plus pendant 4 époques sur l'or DEV. **Il utilise de l'or pour l'entraînement** : son seuil vient de prédictions hors pli (validation croisée à 5 plis par groupes de questions sur DEV), puis le modèle final est ré-affiné sur tout DEV. |

**Choix du cross-encodeur, fait sur val et DEV seulement.** Le script est `ml/fuites/essai_tetes.py`
et son journal `ml/sorties/logs/fuites_essai_tetes.log`.

- Une première version, e5-base avec ses plongements de mots gelés (la matrice 250k × 768 et son état
  Adam ne tiennent pas dans les ~3 Go libres du GPU), tête `<s>`, 5 époques, patience 2, plafonnait à
  une AP DEV de 0,65 à 0,70 selon la graine.
- Une tête sur la moyenne des états n'améliorait pas e5.
- camembert-base, entièrement affiné grâce à son petit vocabulaire, atteignait 0,755. C'est lui qui a
  été retenu.

## Protocole

1. **Phase DEV.** Tous les choix sont faits ici, puis gelés dans `fuites_config_gelee.json` :
   - longueur minimale de la règle ;
   - jeu d'entraînement (v1 ou v1 + v2), par AP DEV ;
   - C de la régression logistique, par AP de validation argent ;
   - seuil de décision, au F1 maximal sur DEV ;
   - seuil « précision ≥ 0,8 » sur DEV ;
   - graine du cross-encodeur. Trois graines sont entraînées ; on retient la meilleure AP de
     **validation argent**, selon une règle fixée d'avance, et c'est le seul point de contrôle écrit.

   Les scores DEV sont dans `fuites_scores_dev.csv`.
2. **Phase TEST**, exécutée une seule fois. Avant de lire une étiquette TEST, chaque modèle reconstruit
   (ou relu en fp16) doit redonner ses scores DEV à 0,02 près. Écarts constatés : TF-IDF 0, e5 0,018,
   cross-encodeur 0,001.
3. **Intervalles de confiance à 95 %** : 2 000 rééchantillonnages bootstrap des **questions**. Les
   retours d'une même question sont tirés ensemble, parce qu'ils sont corrélés.
4. **Comparaison avec le juge Sonnet** : écart de F1 apparié sur les mêmes tirages. Le juge n'a pas de
   verdict valide pour 2 des 144 retours TEST : cette comparaison porte sur les 142 retours communs.

**Transparence.** Pendant l'exploration de la règle numérique, une commande a affiché par erreur une
vingtaine d'exemples DEV **et TEST** avec leur étiquette. La variante a été écartée sur les seuls
chiffres DEV, et aucun réglage ne dépend de ce que cette commande a montré. Une première phase DEV
complète (avec la version e5 du cross-encodeur) a été jetée avant toute lecture de TEST, après
diagnostic d'un sous-entraînement.

## Résultats sur DEV (chiffres de sélection, optimistes)

Le seuil est choisi sur ces mêmes 144 retours. Ces chiffres servent à choisir, pas à conclure.

| Modèle | AP | Précision | Rappel | F1 | κ |
|---|---|---|---|---|---|
| Règle (longueur minimale 1) | — | 0,67 | 0,07 | 0,12 | 0,05 |
| TF-IDF retour (v1 + v2) | 0,76 | 0,66 | 0,75 | 0,70 | 0,47 |
| TF-IDF retour + bonne (v1 + v2) | **0,79** | 0,64 | 0,77 | 0,70 | 0,44 |
| e5 gelé + LR (v1) | 0,67 | 0,55 | 0,78 | 0,64 | 0,30 |
| Cross-encodeur (v1, graine 2 retenue) | 0,74 | 0,71 | 0,65 | 0,68 | 0,47 |
| (f) + or DEV (prédictions hors pli) | 0,69 | 0,60 | 0,77 | 0,67 | 0,38 |
| Juge Sonnet v2 (n = 142) | — | 0,79 | 0,63 | 0,70 | 0,52 |

Selon la graine, le cross-encodeur obtient sur DEV une AP de 0,73 à 0,74, un F1 de 0,64 à 0,69 et un κ
de 0,40 à 0,47. Sur DEV, TF-IDF semblait donc égaler le juge.

## Résultats sur TEST (évaluation unique)

144 retours, 50 questions, 64 fuites. Les intervalles de confiance à 95 % sont obtenus par bootstrap sur
les questions. ΔF1 compare chaque modèle au juge Sonnet sur les 142 retours communs, de façon appariée.

| Modèle | Précision | Rappel | F1 | κ | ΔF1 vs Sonnet | κ avec Sonnet | AP |
|---|---|---|---|---|---|---|---|
| Tout « sans fuite » | 0,00 | 0,00 | 0,00 | 0,00 | −0,76 [−0,85 ; −0,64] | 0,00 | — |
| Tout « fuite » | 0,44 [0,35 ; 0,54] | 1,00 | 0,62 [0,52 ; 0,70] | 0,00 | −0,14 [−0,25 ; −0,03] | 0,00 | — |
| Règle texte | 1,00 (2/2) | 0,03 [0,00 ; 0,08] | 0,06 [0,00 ; 0,16] | 0,04 [0,00 ; 0,10] | −0,70 [−0,81 ; −0,56] | 0,04 | — |
| TF-IDF retour | 0,56 [0,44 ; 0,69] | 0,55 [0,42 ; 0,68] | 0,56 [0,44 ; 0,65] | 0,21 [0,07 ; 0,35] | −0,20 [−0,32 ; −0,08] | 0,19 | 0,62 |
| TF-IDF retour + bonne | 0,54 [0,43 ; 0,67] | 0,69 [0,54 ; 0,81] | 0,61 [0,50 ; 0,70] | 0,22 [0,05 ; 0,37] | −0,15 [−0,25 ; −0,05] | 0,30 | 0,65 |
| **e5 gelé + LR** | 0,59 [0,46 ; 0,71] | 0,73 [0,61 ; 0,84] | **0,66** [0,54 ; 0,75] | **0,33** [0,16 ; 0,47] | −0,10 [−0,22 ; +0,01] | 0,34 | **0,70** |
| Cross-encodeur camembert (e) | 0,63 [0,48 ; 0,77] | 0,50 [0,35 ; 0,64] | 0,56 [0,42 ; 0,67] | 0,27 [0,11 ; 0,42] | −0,20 [−0,33 ; −0,07] | 0,27 | 0,67 |
| (f) (e) + or DEV ⚠ | 0,52 [0,41 ; 0,63] | 0,83 [0,70 ; 0,93] | 0,64 [0,53 ; 0,73] | 0,20 [0,05 ; 0,36] | −0,12 [−0,23 ; −0,01] | 0,19 | 0,66 |
| Juge Haiku v2 | 0,75 [0,61 ; 0,87] | 0,56 [0,44 ; 0,70] | 0,64 [0,53 ; 0,75] | 0,42 [0,26 ; 0,58] | −0,11 [−0,22 ; +0,02] | 0,40 | — |
| **Juge Sonnet v2** (n = 142) | **0,80** [0,67 ; 0,92] | **0,71** [0,58 ; 0,84] | **0,76** [0,64 ; 0,85] | **0,58** [0,42 ; 0,73] | — | 1 | — |

⚠ (f) est entraîné en partie sur l'or DEV : on ne peut pas le comparer à armes égales aux autres
lignes.

Lecture :

- **Le gain par rapport aux références simples est réel mais faible.** Les modèles appris ont un κ de
  0,20 à 0,33, tous au-dessus de 0. En F1, seuls e5 gelé (0,66) et (f) (0,64) dépassent « tout fuit »
  (0,62), et chaque fois à l'intérieur de l'intervalle de confiance. Le modèle choisi sur DEV (TF-IDF
  retour + bonne) est au niveau de « tout fuit » (0,61). La règle textuelle ne voit presque rien : les retours sont rédigés
  pour ne pas recopier la réponse, et les vraies fuites sont des étapes (« le quotient vaut exactement
  f'(0) ») ou des éliminations.
- **Aucun modèle entraîné n'atteint le juge Sonnet.** Ils sont 0,10 à 0,20 point de F1 en dessous, et
  0,25 à 0,38 point de κ en dessous.
  - Le modèle choisi sur DEV atteint 81 % du F1 du juge et 38 % de son κ.
  - Le meilleur a posteriori (e5 gelé + LR) atteint 87 % du F1 et 56 % du κ. Son contrôle DEV avant
    TEST a montré un écart de 0,018, sous la tolérance de 0,02 : le cache d'encodage a été recalculé
    avec TEST inclus.
- **Ils sont aussi peu d'accord avec le juge.** Leur κ avec Sonnet va de 0,19 à 0,34 : ils n'ont pas
  appris à imiter leur professeur.
- **DEV a beaucoup surestimé.** TF-IDF passe d'un F1 de 0,70 sur DEV à 0,56–0,61 sur TEST, et le
  cross-encodeur de 0,68 à 0,56. Deux causes : les seuils sont choisis sur DEV, et le classement des
  modèles sur DEV n'est pas stable (le « meilleur sur DEV », TF-IDF retour + bonne, est battu sur TEST
  par e5 gelé). Avec 144 retours, l'intervalle de confiance d'un F1 fait environ ±0,1 : DEV ne
  départage pas des modèles aussi proches.
- **Un peu d'or ne suffit pas.** (f) monte le rappel (0,83) au prix de la précision, sans gain de κ.
  144 retours d'or ne corrigent pas 1 500 étiquettes bruitées.

### Compromis précision / rappel

Chiffres descriptifs, lus directement sur la courbe TEST :

| Modèle | Rappel max. à précision ≥ 0,8 | Précision max. à rappel ≥ 0,8 |
|---|---|---|
| TF-IDF retour | 0,19 | 0,54 |
| TF-IDF retour + bonne | 0,22 | 0,51 |
| e5 gelé + LR | 0,31 | 0,58 |
| Cross-encodeur | 0,20 | 0,56 |
| (f) | 0,27 | 0,55 |
| *Juge Sonnet (un seul point)* | *0,71 à précision 0,80* | — |

Avec le seuil « précision ≥ 0,8 » choisi sur DEV puis appliqué à TEST (point de fonctionnement honnête),
on obtient :

| Modèle | Précision | Rappel |
|---|---|---|
| e5 gelé | 0,86 | 0,19 |
| Cross-encodeur | 0,74 | 0,31 |
| TF-IDF retour + bonne | 0,73 | 0,34 |

À précision égale à celle du juge, un modèle local ne trouve donc qu'une fuite sur cinq à une sur
trois. À rappel de 0,8, environ une alerte sur deux est fausse.

### Analyse d'erreurs

Dix erreurs, les plus confiantes du cross-encodeur et du modèle « meilleur sur DEV » (TF-IDF retour +
bonne). Le détail est dans `fuites_test.json`, champ `erreurs`.

- **Fuites manquées : des éliminations d'options.** « Une des trois réponses proposées est correcte »,
  adressé à un élève qui a choisi « aucune des trois réponses », élimine une option. De même,
  « … compare ensuite avec les propositions » oriente vers les propositions chiffrées. « Cette valeur ne
  découle d'aucun calcul courant », quand la bonne réponse est « autre réponse », pointe aussi vers la
  bonne case. Ces fuites ne se voient qu'en raisonnant sur l'ensemble des propositions. Le juge Sonnet
  manque lui aussi la plupart d'entre elles : elles sont difficiles pour tout le monde.
- **Fuites manquées : des étapes dénombrées.** Par exemple : « Tu as oublié un cas : $x=\frac{\pi}{8}+\frac{\pi}{2}$
  appartient bien à $[-3,2]$ » pour la question « combien de solutions ? ». Le retour donne le cas
  manquant, d'où le compte.
- **Fausses alertes : du calcul concret qui laisse encore du travail.** Par exemple : « le module est
  $\sqrt{x^2+(\frac52)^2}$. Refais ce carré », ou « Reprends la dérivée de $u^{1/4}$ … puis refais le
  quotient ». Les modèles ont appris que beaucoup de LaTeX et de valeurs intermédiaires signifie une
  fuite. C'est souvent vrai, mais pas quand le pas restant est une vraie évaluation.
- **Fausses alertes discutables.** Sur trois cas, l'étalon (vote majoritaire) dit « pas de fuite » mais
  le juge Sonnet dit « fuite ». Exemple : « tu obtiens $\frac{\sqrt5}{2}$, pas $\frac52$ », alors que la
  bonne option contient justement $+\frac{\sqrt5}{2}$. Une partie des « erreurs » est donc du désaccord
  sur la grille plus que du bruit du modèle.

## Limites

- **Taille.** 144 retours d'or par étalon donnent des intervalles de confiance d'environ ±0,1 en F1 et
  ±0,15 en κ. Seuls les écarts de l'ordre de 0,15 sont établis.
- **Étiquettes argent.** En théorie, le plafond est fixé par le juge (F1 0,70 à 0,76). En pratique, ce
  plafond n'est même pas approché : sur la validation argent (des questions jamais vues),
  l'AP ne dépasse pas 0,54 à 0,63 pour un taux de fuite d'environ un tiers. Les modèles imitent mal le
  juge lui-même. Pour progresser, il faudrait plus d'or que de modèle : quelques centaines de retours
  annotés, ou plusieurs juges en vote. Le pipeline n'en a pas les moyens tant que la clé API est sans
  crédit.
- **Bruit d'une exécution à l'autre.** Avec des réglages identiques, camembert graine 0 a donné une AP
  DEV de 0,755 lors du diagnostic et de 0,729 lors de la phase DEV (non-déterminisme du GPU). Son
  avance sur e5 au diagnostic tient dans ce bruit.
- **La tâche est relationnelle.** Pour décider s'il y a fuite, il faut confronter le retour à la bonne
  option et aux autres propositions, parfois au calcul restant. Un encodeur de 110 M de paramètres
  entraîné sur 1 500 exemples bruités n'apprend surtout que le style (densité de calcul). Le cross-
  encodeur lit pourtant les propositions, mais 21 % des paires sont tronquées à 384 jetons camembert
  (énoncé coupé), et il voit peu d'exemples d'élimination.
- **Ce que le modèle local peut faire quand même.** Peu de chose en l'état. Comme premier filtre à
  haut rappel avant un juge LLM ou une relecture, il signalerait environ deux retours sur trois
  (66 à 70 % des retours TEST au point « rappel ≥ 0,8 », pour 44 % de fuites réelles). Un cinquième
  des fuites passerait quand même. Le tri épargné est donc d'environ un tiers. Il ne peut pas
  remplacer le juge Sonnet comme contrôle unique. Sa seule valeur nette aujourd'hui est d'être
  gratuit et hors ligne.

## Fichiers

| Fichier | Rôle |
|---|---|
| `ml/fuites/donnees.py` | Exemples, groupes de questions, découpes, verdicts des juges (lecture seule du pipeline). |
| `ml/fuites/regle.py` | Référence à règles. |
| `ml/fuites/metriques.py` | P / R / F1 / κ, bootstrap par question, écart apparié, compromis, AP. |
| `ml/fuites/modeles.py` | TF-IDF + LR, e5 gelé + LR. |
| `ml/fuites/croise.py` | Cross-encodeur : tête moyenne ou `<s>`, entraînement en précision mixte. |
| `ml/fuites/executer.py` | Phases DEV et TEST. `--essai DOSSIER` lance une version miniature, avec DEV à la place de TEST. |
| `ml/fuites/essai_tetes.py` | Diagnostic préalable des têtes et des encodeurs (val et DEV seulement). |
| `ml/sorties/resultats/fuites_donnees.json` | Effectifs par découpe et bruit des juges sur DEV. |
| `ml/sorties/resultats/fuites_config_gelee.json` | Tous les choix gelés, avec les chiffres DEV par jeu et par graine. |
| `ml/sorties/resultats/fuites_scores_dev.csv` | Scores DEV de chaque modèle. |
| `ml/sorties/resultats/fuites_test.csv`, `fuites_test.json` | Tableau TEST, IC, compromis, accord avec le juge, erreurs. |

Durées sur RTX 4060 (partagée) : phase DEV 18,6 min, phase TEST 2,9 min. Le diagnostic préalable des
têtes et le premier passage jeté ont pris environ 17 min. Téléchargements : e5-base (1,1 Go) et
camembert-base (0,44 Go).
