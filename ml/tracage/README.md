# `ml/tracage` — traçage de connaissances (XES3G5M, ASSISTments 2009)

Étude reproductible : bases (constante, difficulté d'item, PFA, PFA + item, BKT),
modèles profonds (DKT, SAKT, AKT variante Rasch, simpleKT) et variantes qui lisent le
**texte** des questions (plongement gelé). La question centrale est le démarrage à
froid : prédire les réponses à des questions qui n'ont aucun historique.
Rapport : [`docs/tracage_connaissances.md`](../../docs/tracage_connaissances.md).
Rien n'est branché dans l'application.

## Prérequis

- Environnement : `.venv-ml` (torch CUDA, transformers, scikit-learn, pandas).
- Données (non versionnées, jamais redistribuées) :
  - `data/externes/xes3g5m/XES3G5M/` (https://github.com/ai4ed/XES3G5M, licence MIT) ;
  - `data/externes/assistments09/skill_builder_data_corrected_collapsed.csv`
    (https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010).
- Caches et modèles : `ml/sorties/cache/` (séquences, plongements de texte) et
  `ml/sorties/modeles/` (un point de contrôle par modèle) sont ignorés par git ;
  `ml/sorties/resultats/*.csv` (petits) sont versionnés.

Toutes les commandes se lancent depuis la racine du dépôt.

```powershell
$env:HF_HOME = "$PWD\ml\cache_hf"
$py = ".venv-ml\Scripts\python.exe"
```

## Étapes

1. Plongements de texte des questions XES3G5M (e5 sur GPU, ~1 min, et ceux fournis par le jeu) :
   `& $py -m ml.tracage.textes`
2. Tests (invariants des données, fuites, un pas d'entraînement, métriques) :
   `& $py -m pytest ml/tests/test_tracage.py -q`
3. ASSISTments 2009, 5 plis :
   `& $py -m ml.tracage.experiences --jeu assist09 --modeles constante,item,pfa,pfa_item,bkt,dkt,sakt,akt,simplekt --plis 0,1,2,3,4`
4. XES3G5M, cadre standard (plis officiels, test officiel ; ce qui a été lancé) :
   `& $py -m ml.tracage.experiences --jeu xes3g5m --modeles constante,item,pfa,pfa_item,dkt,sakt --plis 0,1,2,3,4 --epoques 15 --patience 3`
   `& $py -m ml.tracage.experiences --jeu xes3g5m --modeles akt,akt_texte,simplekt --plis 0 --epoques 15 --patience 3 --minutes 30`
5. XES3G5M, démarrage à froid (3 tirages de questions mises de côté ; les modèles à
   identifiants écrivent aussi une ligne `<modèle>_voisins`, cf. rapport) :
   `& $py -m ml.tracage.experiences --jeu xes3g5m --cadre froid --modeles pfa_item,pfa_texte,dkt,akt,akt_texte --graines 0,1,2 --epoques 15 --patience 3 --minutes 30`
   `& $py -m ml.tracage.experiences --jeu xes3g5m --cadre froid --modeles akt_texte_xes --graines 0 --epoques 15 --patience 3 --minutes 30`
   Réévaluer un point de contrôle froid avec le repli par voisins :
   `& $py -m ml.tracage.experiences --jeu xes3g5m --cadre froid --modeles pfa_item --graines 0 --reevaluer ml/sorties/modeles/xes3g5m_froid_pfa_item.pt`
6. Sonde CPU (le texte prédit-il la difficulté au-delà des KC ?) :
   `& $py -m ml.tracage.sonde_texte --graines 0,1,2`
7. Tableaux agrégés et comparaison aux chiffres publiés :
   `& $py -m ml.tracage.resume`

Chaque exécution terminée ajoute ses lignes à `ml/sorties/resultats/registre_<jeu>_<cadre>.csv`
et une exécution déjà présente est sautée : on peut interrompre et relancer.
Journaux : `ml/sorties/logs/<jeu>_<cadre>.log`. `--essai 400` fait un essai rapide
(2 époques sur 400 séquences, rien n'est écrit).

## Modules

| fichier | rôle |
|---|---|
| `donnees.py` | chargement, plis, sous-séquences de 200, fenêtres de test, retrait de questions |
| `textes.py` | plongements e5 (`passage: ` + énoncé + options) et plongements officiels XES3G5M |
| `modeles.py` | tous les modèles, interface commune `logits = modele(q, c, r)` |
| `entrainement.py` | Adam, perte logistique, arrêt précoce sur l'AUC de validation |
| `metriques.py` | AUC, exactitude, perte logistique, ECE (15 bacs) |
| `experiences.py` | ligne de commande, registre reprenable, cadre standard et cadre froid |
| `sonde_texte.py` | régression ridge texte → difficulté résiduelle (au-delà des KC), sur CPU |
| `resume.py` | moyennes ± écarts-types, comparaison aux chiffres publiés |
