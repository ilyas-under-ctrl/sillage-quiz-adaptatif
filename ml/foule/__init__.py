"""Foule synthétique : de petits LLM ouverts répondent aux questions pour estimer
une difficulté IRT a priori (b_foule) avant toute réponse d'élève.

Modules sans dépendance GPU : ``reponses`` (extraction + correction),
``invites`` (prompts), ``banques`` (chargement des questions, taux réels
XES3G5M, échantillon pilote), ``journal`` (JSONL reprenable).
``executer`` charge les modèles (torch/transformers importés à la demande) ;
``pilote`` calcule les indicateurs du portail (gate).
"""
