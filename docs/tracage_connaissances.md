# Traçage de connaissances : reproduction sur données publiques et démarrage à froid par le texte

**Étude hors application.** Rien de ce qui suit n'est branché dans le produit. Les
données sont des mathématiques de primaire chinoises (XES3G5M) et américaines de
collège (ASSISTments 2009) ; le transfert vers nos questions (concours post-bac,
en français) **n'est pas testé**. Code : `ml/tracage/` (mode d'emploi :
[`ml/tracage/README.md`](../ml/tracage/README.md)) ; résultats bruts :
`ml/sorties/resultats/`.

## 1. Question

Notre banque a des énoncés, mais pas encore d'historique de réponses. Un modèle de
traçage de connaissances qui ne connaît une question que par son identifiant ne
peut rien apprendre sur elle avant qu'elle ait été posée. Deux questions :

1. **Reproduction.** Nos implémentations (bases classiques et modèles profonds)
   retrouvent-elles les chiffres publiés sur un banc d'essai de référence ? Sans
   cela, aucune autre mesure n'est crédible.
2. **Démarrage à froid.** Sur des questions **jamais vues à l'entraînement**,
   un modèle qui lit le **texte** de la question prédit-il mieux la réussite qu'un
   modèle à identifiants qui retombe sur les compétences (KC) de la question ?

## 2. Données et licences

| jeu | contenu | licence / conditions | référence à citer |
|---|---|---|---|
| XES3G5M | 18 066 élèves de CE2 (Chine), 7 652 questions de maths **avec énoncé**, 865 KC, 5,5 M réponses ; plis officiels | MIT ([dépôt](https://github.com/ai4ed/XES3G5M)) | Liu Z., Liu Q., Guo T., Chen J., Huang S., Zhao X., Tang J., Luo W., Weng J. *XES3G5M: A Knowledge Tracing Benchmark Dataset with Auxiliary Information*. NeurIPS 2023, Datasets and Benchmarks Track. |
| ASSISTments 2009-2010 « skill builder » (version *corrected, collapsed*) | 4 217 élèves et 26 688 problèmes au départ ; après nettoyage 3 852 élèves (770 en test), 17 737 problèmes, 123 compétences, 282 610 réponses (mêmes nombres de problèmes et de compétences que pyKT) ; **pas d'énoncés** | conditions de la [page officielle](https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010) | Feng M., Heffernan N., Koedinger K. (2009). *Addressing the assessment challenge with an online system that tutors as it assesses*. User Modeling and User-Adapted Interaction, 19(3), 243-266. |

Les fichiers restent dans `data/externes/` (ignoré par git) et ne sont jamais
redistribués. Les caches dérivés (séquences, plongements de texte) sont dans
`ml/sorties/cache/`, ignoré lui aussi.

Protocole d'évaluation de référence : pyKT (Liu et al., *pyKT: A Python Library to
Benchmark Deep Learning based Knowledge Tracing Models*, NeurIPS 2022, Datasets and
Benchmarks Track).

## 3. Méthode

### 3.1 Préparation

- **XES3G5M** : fichiers `question_level` officiels. Entraînement/validation : les
  sous-séquences de 200 interactions fournies, avec la colonne `fold` officielle ;
  un pli sert de validation, les quatre autres d'entraînement. Test : le fichier
  officiel `test_quelevel.csv` (3 613 élèves absents de l'entraînement, séquences
  complètes).
- **ASSISTments 2009** : lignes sans compétence supprimées, tri par `order_id`,
  élèves de moins de 3 interactions retirés ; 20 % des élèves tirés au hasard
  (graine 42) forment le test, les 80 % restants sont répartis en 5 plis
  (procédure pyKT) ; sous-séquences de 200 pour l'entraînement.
- **Une interaction par question.** Une question à plusieurs KC (« 166_170 »)
  reste une seule interaction, représentée par la moyenne des plongements de ses
  KC. pyKT, lui, « déplie » ces questions en une interaction par KC puis fusionne
  les prédictions (moyenne). C'est un **écart de protocole** pour DKT et SAKT
  (modèles « KC seulement » dans les tableaux publiés).
- **Test par fenêtres glissantes.** Comme le fichier `test_window_sequences` de
  pyKT (vérifié sur ses premières lignes : chaque position au-delà de 200 est
  prédite avec les 199 interactions qui la précèdent), chaque interaction de test
  est prédite une seule fois avec un historique borné. Pour tenir le budget de
  calcul, le pas est de 50 au lieu de 1 : l'historique va de 150 à 199
  interactions au lieu de 199 exactement. La toute première interaction d'une
  séquence (sans historique) n'est jamais notée.
- **Invariants testés** (`ml/tests/test_tracage.py`) : aucun élève à la fois en
  entraînement et en test, aucune question mise de côté présente à
  l'entraînement (démarrage à froid), aucune fuite de la réponse courante (changer
  la réponse en t ne change aucune prédiction ≤ t), indépendance des élèves d'un
  même lot.

### 3.2 Modèles

Interface commune : `logits = modele(q, c, r)`, la prédiction en t n'utilisant que
l'historique < t et la question cible.

| nom | description |
|---|---|
| `constante` | taux de réussite moyen de l'entraînement (référence de calibration et d'exactitude) |
| `item` | difficulté statique de chaque question (côté item d'un 1PL, sans capacité d'élève) |
| `pfa` | Performance Factors Analysis (Pavlik, Cen & Koedinger, 2009) : par KC, biais + poids des succès et des échecs passés (log(1 + n)) |
| `pfa_item` | PFA + difficulté de question (la base « logistique » demandée) |
| `bkt` | Bayesian Knowledge Tracing par KC (P(L0), P(T), P(G) < 0,5, P(S) < 0,5, sans oubli), ajusté par maximum de vraisemblance (gradient) et non par EM |
| `dkt` | DKT (Piech et al., 2015), LSTM sur (KC, réponse), KC seulement |
| `sakt` | SAKT (Pandey & Karypis, 2019), auto-attention, KC seulement |
| `akt` | AKT (Ghosh, Heffernan & Lan, 2020), variante Rasch : `e_q = e_c + μ_q·d_c`, attention à décroissance monotone, structure de l'implémentation pyKT |
| `simplekt` | simpleKT (Liu et al., ICLR 2023) : mêmes plongements Rasch, attention standard |
| `*_texte` | la difficulté μ_q et un vecteur de question sont des **projections linéaires du plongement gelé du texte** ; aucun paramètre propre à la question |
| `*_texte_xes` | idem avec les plongements de contenu fournis par XES3G5M (`qid2content_emb.json`) |
| `*_voisins` | sans réentraîner : la difficulté μ d'une question inconnue est remplacée par la moyenne des μ de ses 10 plus proches voisines (cosinus du texte) parmi les questions vues |

Plongement de texte : `intfloat/multilingual-e5-base` (celui de
`pipeline/plongements.py`), préfixe `passage: `, énoncé + propositions, moyenne
masquée, normalisé, calculé une fois sur GPU.

Entraînement commun : Adam, perte logistique sur les positions notées, arrêt
précoce sur l'AUC de validation, graines fixées. **Hyperparamètres fixés à la
main, non optimisés** (les articles font une recherche bayésienne de plus de 200
combinaisons par pli) : dimension 128, 8 têtes, abandon 0,1 (AKT/simpleKT) ou
0,2 (DKT/SAKT), Adam 1e-3 (DKT, SAKT), 2e-4 avec lots de 32 et autocast bfloat16
(AKT, simpleKT), 2e-2 (bases logistiques), 5e-2 (BKT).

### 3.3 Démarrage à froid

Sur XES3G5M, on tire au hasard 20 % des questions (test froid) et 10 % (validation
froide). **Toutes leurs interactions sont retirées de l'entraînement.** Les élèves
de validation gardent les questions de validation froide, et l'arrêt précoce se
fait sur l'AUC de ces seules questions (choisir sur l'AUC habituelle favoriserait
la mémorisation des identifiants). Au test, les élèves de test gardent tout leur
historique (y compris les questions inédites, comme en production) ; on note à
part les positions dont la question cible est inédite (`test_froid`) et celles
dont la question a été vue (`test_vu`).

Pour que la comparaison soit loyale, les modèles à identifiants sont entraînés en
mettant μ_q à 0 sur 15 % des positions : leur repli « question inconnue »
(μ = 0, prédiction par les seules KC) est donc réellement appris, et non un
plongement jamais entraîné. Trois tirages de questions (graines 0, 1, 2 ; le pli
de validation des élèves change avec la graine). Les questions de XES3G5M sont
souvent des variantes d'un même gabarit : on rapporte aussi l'AUC par tiers de
proximité textuelle (cosinus e5 maximal avec une question vue).

### 3.4 Métriques

AUC (principale), exactitude au seuil 0,5, perte logistique, ECE (15 bacs de
largeur égale). Moyenne ± écart-type sur les plis (cadre standard) ou sur les
tirages de questions (démarrage à froid).

## 4. Résultats

RÉSULTATS À COMPLÉTER

## 5. Limites

LIMITES À COMPLÉTER
