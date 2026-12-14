# Audit de la banque à l'aveugle

Chaque décision du système (transcription de l'énoncé, réponse retenue, chapitre)
doit passer par une validation humaine, et chaque correction entre au registre
d'erreurs qui alimente le réentraînement. Les 1 866 questions sont encore
« à valider ». Deux relecteurs disposent d'une à deux heures chacun : ils ne
reliront pas toute la banque. L'audit sert à mesurer la qualité de toute la
banque à partir d'un échantillon.

## Protocole

### Pourquoi un échantillon aléatoire

On ne peut estimer un taux d'erreur pour toute la banque qu'à partir d'un
tirage aléatoire. La file de validation présente d'abord les questions les plus
douteuses (désaccords, faible confiance) ; un taux d'erreur mesuré sur ces
questions-là surestime celui de la banque, sans qu'on sache de combien.

Le tirage est **stratifié** :

- par **matière** (mathématiques, physique, chimie), à la proportion de chaque
  matière dans la banque, avec au moins 10 questions de chimie ;
- dans chaque matière, par **statut de la résolution indépendante**
  (`verification_solution` : accord, désaccord, incertain, vide). Une
  question tirée par strate au minimum.

Les doublons (`doublon_de`) et les questions rejetées sont exclus. La chimie est
sur-représentée (10 au lieu d'environ 4) : les résultats sont donc
**repondérés** avec les effectifs de chaque strate dans la banque, figés à la
création de la campagne. Le tirage est reproductible : même graine, même
échantillon, même ordre de passage.

### Pourquoi répondre avant de voir la réponse stockée

Un relecteur qui voit la réponse du modèle avant de résoudre tend à l'approuver
(biais d'ancrage, ou d'automatisation). L'écran d'audit montre d'abord le scan
et la transcription, sans réponse, sans explication, sans solution, sans
chapitre ni statut de vérification. Le relecteur donne sa propre réponse, ou
« je ne sais pas ». Cette réponse est enregistrée et ne peut plus être modifiée.
Ensuite seulement, la réponse stockée, l'explication et la correction rédigée
sont révélées. Le serveur applique cet ordre : aucune réponse de l'API ne
contient ces champs pour un élément avant que le relecteur ait répondu, et un
test le vérifie.

Après la révélation, le relecteur juge trois aspects :

| Aspect | Verdicts | Correction possible |
|---|---|---|
| Énoncé fidèle au scan | oui / non | énoncé corrigé |
| Réponse stockée correcte | oui / non / incertain | bonne option, ou réponse et valeur numérique |
| Chapitre correct | oui / non | chapitre corrigé (obligatoire si non) |

Une correction suit le même chemin que dans la file de validation (même
service) : la question est mise à jour et une ligne par champ modifié entre au
registre d'erreurs (`CorrectionValidation`). Le statut de la question n'est pas
modifié : la confirmer ou la rejeter reste une décision de la file.

Les valeurs jugées sont figées au tirage. Si le premier relecteur corrige une
question à double relecture, le second juge toujours la version d'origine.

### Pourquoi une double relecture

Quarante questions de l'échantillon sont relues par les deux relecteurs, chacun
sans voir le verdict de l'autre. L'accord entre eux (kappa de Cohen) indique si
les verdicts sont reproductibles. Un kappa faible signifie que la consigne est
ambiguë : dans ce cas, le taux d'erreur mesuré dépend du relecteur.

## Lancer l'audit

Depuis `backend/` :

```bash
# Créer une campagne. Elle devient la campagne active.
..\.venv\Scripts\python.exe manage.py creer_audit --n 150 --graine 30 --double 40

# Exporter le registre pour le réentraînement : data/registre/corrections.jsonl
..\.venv\Scripts\python.exe manage.py exporter_corrections
..\.venv\Scripts\python.exe manage.py exporter_corrections --champ chapitre
```

Dans l'espace validateur, l'onglet **Audit** sert un élément à la fois :

1. Répondre : touches 1 à 6 pour une option, 0 pour « je ne sais pas »,
   Entrée pour valider.
2. Juger les trois aspects, corriger si besoin, puis Entrée (« Suivant »).

Un élément simple est réservé au premier relecteur qui l'ouvre. Un élément
double est servi aux deux relecteurs. Un élément commencé et non terminé est
servi de nouveau au même relecteur. Le temps passé sur chaque élément est
enregistré.

La page **Résultats** (`/validation/audit/resultats`) se met à jour au fil des
relectures.

L'ordre de passage est tiré au hasard : une campagne arrêtée avant la fin reste
un sous-échantillon aléatoire, simplement plus petit (intervalles plus larges).
Tant qu'une strate n'a aucune question jugée, la page affiche la
« couverture », c'est-à-dire la part de la banque effectivement représentée.

Format de `corrections.jsonl`, une ligne par correction qui a changé une
valeur (les confirmations et les rejets n'y figurent pas) :

```json
{"cle": "ensa-2024-maths-q03", "champ": "chapitre", "avant": "M01", "apres": "M02", "date": "2026-12-14T10:02:11.123456+00:00", "validateur": "validateur"}
```

### Campagne créée le 14 décembre 2026

`creer_audit --n 150 --graine 30 --double 40` sur la banque de développement
(1 602 questions éligibles) :

| Strate | Banque | Part | Tirées | Part | Doubles |
|---|---:|---:|---:|---:|---:|
| chimie / accord | 33 | 2,1 % | 9 | 6,0 % | 2 |
| chimie / vide | 5 | 0,3 % | 1 | 0,7 % | 0 |
| mathématiques / accord | 602 | 37,6 % | 54 | 36,0 % | 15 |
| mathématiques / désaccord | 31 | 1,9 % | 3 | 2,0 % | 1 |
| mathématiques / incertain | 40 | 2,5 % | 4 | 2,7 % | 1 |
| mathématiques / vide | 15 | 0,9 % | 1 | 0,7 % | 0 |
| physique / accord | 550 | 34,3 % | 49 | 32,7 % | 10 |
| physique / désaccord | 36 | 2,2 % | 3 | 2,0 % | 1 |
| physique / incertain | 32 | 2,0 % | 3 | 2,0 % | 2 |
| physique / vide | 258 | 16,1 % | 23 | 15,3 % | 8 |
| **Total** | **1 602** | | **150** | | **40** |

À deux relecteurs, cela fait 190 relectures : environ 95 chacun.

## Calcul des résultats

- **Une question compte une fois.** Pour les taux d'erreur, seule la première
  relecture terminée de chaque question est retenue. La seconde relecture d'une
  question double ne sert qu'au calcul de l'accord.
- **Taux d'erreur d'un aspect** : nombre de « non » divisé par le nombre de
  « oui » et de « non ». Les « incertain » sont comptés à part et exclus du
  dénominateur.
- **Intervalle de confiance** : intervalle de Wilson à 95 %. Il reste valable
  pour de petits effectifs et pour 0 erreur.
- **Taux repondéré (banque)** : somme sur les strates de W_h × p_h, où W_h est
  la part de la strate dans la banque et p_h son taux dans l'échantillon. Son
  intervalle est un intervalle de Wilson calculé sur l'effectif efficace
  n_eff = 1 / Σ (W_h² / n_h). Une strate sans aucune question jugée est
  retirée et le champ `couverture` des résultats indique la part de la banque qui reste
  représentée.
- **Par matière** : la même repondération, limitée aux strates de la matière.
  **Par strate** : taux brut et intervalle de Wilson.
- **Accord entre relecteurs** : sur les questions doubles relues par les deux,
  part d'accord et kappa de Cohen pour chaque aspect. Le kappa n'est pas défini
  (affiché « — ») quand une seule catégorie apparaît, par exemple quand tout
  est « oui ».
- **Réponse à l'aveugle** : part des réponses (hors « je ne sais pas ») égales
  à la réponse stockée. Pour un QCM, on compare l'indice de l'option. Pour une
  réponse numérique, on utilise la correction automatique des élèves (même
  tolérance). Pour une réponse symbolique non reconnue, le relecteur indique
  lui-même si sa réponse est la même.

## Ce que l'on peut affirmer, et ce que l'on ne peut pas

On peut affirmer :

- « Sur un échantillon aléatoire de n questions, le taux d'erreur de la
  réponse stockée est estimé à p, IC à 95 % [a ; b]. » C'est le taux
  repondéré, et l'énoncé vaut pour la banque éligible (hors doublons et
  rejetées) à la date du tirage.
- **0 erreur ne veut pas dire 0 %.** Avec 0 erreur sur n questions, la borne
  haute à 95 % vaut environ 3,7 / n en exact (Clopper-Pearson), soit 2,5 %
  pour n = 150. La borne de Wilson, 3,84 / (n + 3,84), donne la même valeur.
  On écrira donc « moins de 2,5 % d'erreurs (IC à 95 %) », et non « aucune
  erreur ».
- Comparer les strates entre elles, par exemple accord et désaccord, en
  tenant compte de leurs intervalles. Les strates rares (désaccord, incertain)
  comptent 1 à 4 questions chacune : leurs intervalles sont très larges.

On ne peut pas affirmer :

- **Qu'une question non tirée est juste.** L'audit mesure un taux, il ne
  valide pas les 1 452 autres questions éligibles. Elles restent « à valider ».
- **Un taux pour une sous-population étroite**, par exemple un chapitre ou un
  concours d'une année donnée. L'échantillon n'a pas été conçu pour cela et les
  effectifs y sont trop petits.
- **Un taux pour les questions corrigées depuis**, ni pour les doublons ou les
  rejetées, qui sont hors du tirage.
- **Un taux fiable si le kappa est faible** (en dessous de 0,4 environ). Le
  désaccord entre relecteurs est alors du même ordre que le taux d'erreur
  mesuré : il faut d'abord clarifier la consigne.
- **Un taux pour la seule réponse quand beaucoup de relectures sont
  « incertain »** : elles sont exclues du dénominateur. Il faut indiquer leur
  nombre à côté du taux. Un taux très incertain se lit aussi comme une borne :
  au pire, toutes les « incertain » seraient des erreurs.
