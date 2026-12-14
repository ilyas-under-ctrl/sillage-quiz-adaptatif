"""Traçage de connaissances (knowledge tracing) : étude reproductible sur XES3G5M et ASSISTments 2009.

Modules :
- donnees : chargement, découpage en séquences, plis officiels, fenêtres de test, démarrage à froid ;
- textes : plongements de texte des questions (multilingual-e5, et ceux fournis par XES3G5M) ;
- modeles : bases (item, PFA, PFA+item, BKT) et modèles profonds (DKT, SAKT, AKT, simpleKT) ;
- metriques : AUC, exactitude, perte logistique, ECE ;
- entrainement : boucle commune avec arrêt précoce sur l'AUC de validation ;
- experiences : point d'entrée en ligne de commande (registre de résultats reprenable) ;
- resume : tableaux agrégés (moyenne ± écart-type) et comparaison aux chiffres publiés.

Rien ici n'est branché dans l'application.
"""
