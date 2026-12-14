"""Détecteur de fuites entraîné localement : un retour « Ce qui a pu se passer » donne-t-il la
bonne réponse à l'élève qui a choisi une mauvaise option ?

Modules sans dépendance GPU : ``donnees`` (exemples, étiquettes argent du juge, découpage par
groupes de questions), ``regle`` (référence à règles), ``metriques`` (précision, rappel, F1,
kappa, bootstrap par question). ``modeles`` (TF-IDF, e5 gelé) et ``croise`` (cross-encodeur
affiné) importent scikit-learn / torch à la demande ; ``executer`` enchaîne DEV puis TEST.
"""
