# Foule synthétique — pilote du portail (gate)

Idée : faire répondre plusieurs petits LLM ouverts (plusieurs échantillons
chacun) aux 1 866 questions ENSA/ENSAM, ajuster un modèle IRT sur ces réponses
synthétiques et utiliser `b_foule` comme a priori de difficulté. Risque connu :
de petits modèles sont au plafond en maths de primaire et au hasard sur nos
annales, auquel cas l'ajustement IRT ne porte aucune information. Ce pilote
mesure ce risque **avant** tout gros téléchargement.

## Contenu

| Fichier | Rôle |
|---|---|
| `reponses.py` | extraction de la réponse finale (lettre, `\boxed{}`, fractions LaTeX, nombres mixtes, `×10^k`, %) et correction (QCM par lettre ; numérique avec tolérance **relative**, même convention que `backend/quiz/correction.py`) |
| `invites.py` | invites chinoises (XES3G5M) ou françaises (annales) ; dernière ligne imposée `Réponse finale : X` / `答案：X` |
| `banques.py` | format commun des items, taux de réussite réels XES3G5M (flux sur `train_valid_sequences_quelevel.csv`, cache `ml/sorties/cache/`), tirage de l'échantillon pilote |
| `journal.py` | journal JSONL reprenable, une ligne par (modèle, banque, question, échantillon) |
| `executer.py` | génération (transformers, lots, plafond VRAM, relance forcée courte si aucune réponse, découpe du lot en cas d'OOM) |
| `pilote.py` | indicateurs du portail → `ml/sorties/resultats/foule_pilote.csv` |

```bash
.venv-ml\Scripts\python.exe -m ml.foule.executer --modele Qwen/Qwen3-0.6B --lot 8
.venv-ml\Scripts\python.exe -m ml.foule.executer --modele unsloth/Qwen3-1.7B-bnb-4bit --lot 8
.venv-ml\Scripts\python.exe -m ml.foule.pilote
.venv-ml\Scripts\python.exe -m pytest ml/tests/test_foule.py -q
```

## Échantillon pilote

- **XES3G5M** : 60 questions sans image, ≥ 50 réponses réelles, stratifiées en
  6 tranches fixes de taux de réussite réel (0–0,45–0,6–0,7–0,8–0,9–1), moitié
  QCM (单选) / moitié réponse numérique unique (填空). Le taux réel moyen sur
  la banque éligible est 0,77 : ce sont des maths « 拓展思维 » (olympiade de
  primaire), pas du calcul élémentaire.
- **Annales** : 60 QCM dont la solution rédigée indépendamment est en
  « accord » avec la réponse stockée, sans figure ni dépendance, ≥ 3 options ;
  quotas maths 27 / physique 21 / chimie 12, tourniquet sur la difficulté
  annotée (les niveaux 4–5 sont pris en entier).
- Hors pilote : 583 réponses courtes non numériques ne sont pas
  auto-corrigeables (expressions littérales) et sont comptées à part.

## Résultats

RESULTATS

## Verdict

VERDICT
