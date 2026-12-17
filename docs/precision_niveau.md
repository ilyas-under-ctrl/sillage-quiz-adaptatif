# Le moteur mesure-t-il bien le niveau de l'élève ? Difficultés de départ corrigées

Étude du 17 décembre 2026. Script : `services/ia/simulation/difficultes_depart.py` ; résultats :
`services/ia/results/difficultes_depart.csv` et `difficultes_depart_faux_progres.csv`. Interrupteur dans le
produit : `IRT_DIFFICULTES` (`backend/banque/difficultes_depart.py`).

## 1. La question

Le moteur IRT estime le niveau θ de l'élève à partir de ses réponses et des difficultés b des
questions. Ces b n'ont jamais été mesurées : elles viennent de la note 1 à 5 donnée par le modèle
d'extraction, convertie par la table b = {1 : −2, 2 : −1, 3 : 0, 4 : 1, 5 : 2}, avec a = 1. Or nos essais
sur NAEP montrent qu'une note de modèle ne corrèle qu'à ≈ 0,3 avec la vraie difficulté (rapport
technique, section 5), et la banque est notée très « facile » : 74 % de notes 1 ou 2, 3 % de notes 4 ou 5.

Les études précédentes mesuraient le **gain d'apprentissage** ; celle-ci mesure la **justesse du niveau
estimé** et de son erreur standard (le score de confiance).

## 2. Cadre

- Élèves virtuels de niveau connu, θ ~ N(0 ; 1) ; 1 000 par situation.
- Banque de 800 questions tirée de la composition réelle (note de l'IA, nombre d'options) ; vraie
  a ~ lognormale(0 ; 0,3), vraie b ~ N(δ ; 1) ; c = 1/nombre d'options, 0 pour une réponse courte.
- La note de l'IA est un signal de corrélation ρ avec la vraie b, ramené aux proportions réelles des
  notes 1 à 5. ρ = 0,8 (bonne note) et ρ = 0,3 (ce que nous avons mesuré sur NAEP).
- δ décale la vraie banque par rapport aux candidats : δ = 0 (banque à leur niveau), −0,5 (plus facile),
  +0,5 (plus difficile). Recentrer suppose δ = 0 ; les cas δ ≠ 0 vérifient que la correction tient
  quand cette hypothèse est fausse.
- Moteur du projet (`irt_engine`) : EAP, a priori N(0 ; 1). Deux modes : **diagnostic** (forme fixe de
  20 QCM) et **adaptatif** (information de Fisher, tirage parmi les 5 meilleures, arrêt à SE ≤ 0,5 ou
  30 questions). Mêmes élèves, mêmes réponses aléatoires pour chaque variante.

## 3. Variantes comparées

Aucune ne connaît ρ ni δ.

| Variante | b de départ | a |
|---|---|---|
| exactes (référence inaccessible) | vraies b | 1 |
| production (`note`) | table −2 … +2 | 1 |
| recentrée | table, moins sa moyenne dans la banque | 1 |
| resserrée | table recentrée, standardisée, × R = 0,5 | 1 |
| **incertaine (`corrigee`)** | comme resserrée | 1/√(1 + π(1 − R²)/8) ≈ 0,88 |

La dernière intègre l'incertitude qui reste sur b sachant la note (approximation probit de la
logistique moyennée sur b) : le moteur ne se croit plus plus précis qu'il n'est.

## 4. Résultats

### Diagnostic (20 QCM) : erreur sur le niveau (RMSE) et couverture de l'intervalle à 95 %

| ρ | δ | exactes | production | **corrigée** |
|---|---|---|---|---|
| 0,8 | −0,5 | 0,59 (95 %) | 0,79 (83 %) | **0,62 (94 %)** |
| 0,8 | 0 | 0,60 (95 %) | 1,05 (63 %) | **0,62 (95 %)** |
| 0,8 | +0,5 | 0,63 (95 %) | 1,32 (44 %) | **0,77 (88 %)** |
| 0,3 | −0,5 | 0,59 (95 %) | 0,87 (79 %) | **0,61 (95 %)** |
| 0,3 | 0 | 0,60 (95 %) | 1,15 (59 %) | **0,64 (94 %)** |
| 0,3 | +0,5 | 0,63 (95 %) | 1,44 (38 %) | **0,82 (86 %)** |

La corrélation entre niveau estimé et vrai niveau ne bouge pas (0,76 à 0,81 pour toutes les variantes) :
le **classement** des élèves était déjà bon ; c'est le **niveau absolu** (biais de −0,5 à −1,3 en
production : le moteur sous-estime les élèves parce que l'IA juge les questions trop faciles) et
l'**honnêteté de l'erreur standard** qui sont corrigés. Gain : −22 à −44 % d’erreur dans les six cas.

### Adaptatif (arrêt à SE ≤ 0,5)

| ρ | δ | production | **corrigée** | questions posées (prod. → corr.) |
|---|---|---|---|---|
| 0,8 | −0,5 | **0,57 (91 %)** | 0,69 (83 %) | 14,1 → 17,4 |
| 0,8 | 0 | 0,73 (81 %) | **0,52 (94 %)** | 14,2 → 17,6 |
| 0,8 | +0,5 | 1,01 (60 %) | **0,55 (92 %)** | 14,4 → 17,9 |
| 0,3 | −0,5 | **0,71 (83 %)** | 0,78 (77 %) | 14,6 → 18,0 |
| 0,3 | 0 | 0,71 (83 %) | **0,55 (92 %)** | 14,5 → 18,0 |
| 0,3 | +0,5 | 0,96 (65 %) | **0,63 (87 %)** | 14,7 → 18,2 |

Mieux dans 4 situations sur 6. Quand la banque est en réalité plus facile que les candidats (δ = −0,5),
l'erreur de la table (tout juger facile) allait par hasard dans le bon sens et la production fait mieux.
L'adaptatif pose ≈ 3,5 questions de plus : un moteur honnête sur son incertitude a besoin de plus de
réponses pour atteindre SE ≤ 0,5.

### Faux progrès entre deux diagnostics (élèves qui n'apprennent rien, δ = 0)

Deux formes de 20 QCM tirées au hasard ; écart moyen θ_B − θ_A par paire de formes (30 paires).

| ρ | exactes | production | corrigée |
|---|---|---|---|
| 0,8 | 0,05 (p90 0,11) | 0,15 (p90 0,27) | 0,15 (p90 0,28) |
| 0,3 | 0,05 (p90 0,11) | 0,20 (p90 0,39) | 0,18 (p90 0,37) |

**Aucune correction des b de départ ne règle ce point** : il vient de ce que les deux formes n'ont pas la
même vraie difficulté, ce que seules des réponses d'élèves peuvent mesurer. Le contrebalancement A→B /
B→A du produit l'annule en moyenne sur un groupe, pas pour un élève. Pour un élève, l'intervalle à 95 %
de son progrès contient zéro dans 97 à 99 % des cas : le progrès individuel n'est significatif que
s'il dépasse son incertitude.

## 5. Ce que nous retenons

1. Le moteur **classe** bien les élèves (corrélation ≈ 0,8 sur 20 questions), quelle que soit la
   qualité des difficultés.
2. En production, il **sous-estime** leur niveau et **surestime sa précision** ; la variante corrigée
   ramène l'erreur près du cas idéal sur les diagnostics et rend l'erreur standard presque honnête.
3. Pour l'adaptatif, l'avantage est majoritaire mais pas systématique, pour ≈ 3,5 questions de plus.
4. Le faux progrès entre formes reste : c'est un argument de plus pour l'apprentissage des difficultés à
   partir des réponses (rapport technique, section 4).

## 6. Limites

- Simulation : vrais θ et vraies b normaux sur la même échelle, a lognormale, réponses selon le 3PL ;
  ce sont nos hypothèses, pas des mesures.
- R = 0,5 est choisi a priori (entre ρ = 0,3 mesuré et ρ = 0,8 optimiste), pas optimisé sur ces
  résultats ; la correction est évaluée aux deux extrêmes.
- Les formes du produit sont réparties par chapitre et par note (`creer_formes`), pas tirées au hasard ;
  le faux progrès réel est sans doute un peu plus faible que celui du tableau.
- Les écarts entre variantes n'ont pas d'intervalle de confiance (une banque tirée par situation).

## 7. Dans le produit

Interrupteur `IRT_DIFFICULTES` (`.env`, `docker-compose.yml`) :

- `note` (défaut) : table d'origine, a = 1 ;
- `corrigee` : par matière, b recentrées, standardisées, × 0,5 ; a ≈ 0,88.

Seules les questions dont la difficulté n'a jamais été mesurée (aucune réponse, jamais calibrées) sont
concernées ; elles reçoivent leurs paramètres à chaque `importer_questions`, donc au démarrage de l'API.
`calibrer` centre son a priori sur la difficulté de départ de la variante active et remet a = 1 aux
questions calibrées (leur b est mesurée). `reinitialiser_difficultes --annotation` suit aussi la
variante active. Changer de variante : modifier `.env`, puis `docker compose up -d backend`.

## 8. Reproduire

```bash
cd services/ia
python -m simulation.difficultes_depart --questions ../../data/questions --out results
```

Graines fixes : la même commande redonne les mêmes fichiers.
