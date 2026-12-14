# Produit étudiant — spécification et contrat d'API

Objectif : une application d'entraînement aux concours ENSA / ENSAM qu'un bachelier ouvre chaque jour, dans l'esprit de Duolingo (parcours, série de jours, objectif quotidien, XP, badges, révisions) et de Coursera (un cours par matière, des modules par chapitre avec une fiche « L'essentiel », des leçons et un test de chapitre), avec des concours blancs sur les vraies annales. Téléphone d'abord.

Ce document est le contrat entre l'API (`backend/`) et l'interface (`frontend/`). Toute réponse JSON ci-dessous est normative : noms de champs, types, valeurs possibles.

## 1. Parcours de l'élève

1. **Inscription → accueil guidé** (onboarding, 3 écrans) : concours visé (ENSA, ENSAM, les deux), date du concours (facultative), objectif quotidien (Tranquille 20 XP, Régulier 50 XP, Sérieux 100 XP, Intense 150 XP). Puis proposition du test diagnostique s'il existe, sinon de la première leçon.
2. **Accueil** : objectif du jour (anneau XP du jour / objectif), série de jours (flamme), compte à rebours du concours, carte « Continuer » (leçon recommandée), cartes « Révisions du jour » (n à revoir) et « Concours blanc », activité de la semaine.
3. **Parcours** (une page par matière : mathématiques, physique-chimie) : chemin vertical d'unités, une unité par chapitre, dans l'ordre du programme. Chaque unité montre ses couronnes (0 à 5), sa maîtrise, son état (à commencer, en cours, maîtrisée) ; l'unité recommandée est mise en avant. Aucune unité n'est verrouillée (on peut réviser n'importe quel chapitre), mais l'ordre conseillé est visible.
4. **Unité (module)** : fiche « L'essentiel » du chapitre (cours résumé, formules, méthodes, pièges), 5 leçons (chacune ~8 questions adaptées au niveau de l'élève dans ce chapitre), un test de chapitre, les annales du chapitre, les statistiques de l'élève sur ce chapitre.
5. **Leçon** : lecteur plein écran, barre de progression, réponse puis feuille de correction (verte ou rouge) avec explication et « Continuer » ; écran de fin : XP gagnés, précision, temps, série, badges débloqués.
6. **Révisions** : les questions ratées reviennent selon une répétition espacée (boîtes de Leitner : 1, 2, 4, 8, 16 jours).
7. **Concours blancs** : catalogue des annales (une carte par épreuve : concours, année, matière, nombre de questions, durée officielle, meilleur score). Mode examen chronométré, barème officiel, bilan avec rang parmi les autres élèves.
8. **Banque** : toutes les questions, filtrables ; favoris.
9. **Progrès** : niveau par matière et par chapitre, historique, carte d'activité (calendrier), XP, gain entre diagnostics, score estimé au concours.
10. **Classement** : XP de la semaine (du lundi au dimanche, fuseau Africa/Casablanca) ; on affiche le prénom (ou le nom d'utilisateur) et l'initiale du nom, jamais l'e-mail.
11. **Profil** : objectif, date et concours visé, thème, suppression du compte.

L'espace validateur (`/validation`) reste réservé aux validateurs, séparé de l'application élève.

## 2. Règles de jeu (calculées côté API)

| Règle | Valeur |
|---|---|
| XP d'une bonne réponse | 10, +5 si `difficulte_estimee` ≥ 4 |
| XP d'une mauvaise réponse ou d'un « je ne sais pas » | 0 |
| Bonus de fin de leçon / test de chapitre / révision | +20 si la session est terminée ; +10 de plus si 100 % de bonnes réponses |
| Bonus de fin de concours blanc | +50 |
| Niveau | `niveau = floor(sqrt(xp_total / 50)) + 1` ; XP du niveau n : `50 * (n-1)^2` |
| Jour actif | au moins une réponse enregistrée ce jour-là (date Africa/Casablanca) |
| Série | nombre de jours actifs consécutifs se terminant aujourd'hui, ou hier si aujourd'hui n'est pas encore actif ; un « gel » (1 par semaine, non cumulable au-delà de 2) comble automatiquement un jour manqué |
| Objectif atteint | XP du jour ≥ `objectif_xp_jour` |
| Couronnes d'une unité | 0 si moins de 3 réponses dans le chapitre ; sinon selon θ du chapitre : < −1,5 → 1 ; < −0,5 → 2 ; < 0,5 → 3 ; < 1,5 → 4 ; sinon 5 |
| Maîtrise (0–100) | `round(100 / (1 + exp(-θ)))` du chapitre ; null si aucune réponse |
| État d'une unité | `a_commencer` (0 réponse), `maitrisee` (≥ 4 couronnes), sinon `en_cours` |
| Unité recommandée | la première, dans l'ordre du programme, qui a au moins 3 questions utilisables et moins de 3 couronnes |
| Leçons d'une unité | 5 ; une leçon est terminée quand une session `lecon` de ce chapitre est terminée ; `lecons_terminees` = min(5, nombre de sessions `lecon` terminées sur ce chapitre) |
| Révisions | après une réponse fausse ou « je ne sais pas » : carte en boîte 1, à revoir le lendemain ; après une bonne réponse sur une carte existante : boîte +1 (max 5), prochaine révision dans 1, 2, 4, 8, 16 jours selon la boîte ; une réponse juste du premier coup ne crée pas de carte |

## 3. Badges (définis dans le code)

| code | nom | condition |
|---|---|---|
| `premier_pas` | Premier pas | 1 réponse |
| `premiere_lecon` | Première leçon | 1 leçon terminée |
| `serie_3` | 3 jours de suite | série ≥ 3 |
| `serie_7` | Une semaine | série ≥ 7 |
| `serie_30` | Un mois | série ≥ 30 |
| `cent_questions` | Cent questions | 100 réponses |
| `sans_faute` | Sans faute | une leçon terminée à 100 % (≥ 5 questions) |
| `objectif_7` | Régulier | objectif quotidien atteint 7 jours |
| `chapitre_maitrise` | Chapitre maîtrisé | une unité à 5 couronnes |
| `concours_blanc` | Conditions réelles | un concours blanc terminé |
| `revision_10` | Mémoire | 10 cartes de révision passées en boîte 5 |

`icone` est un nom d'icône lucide (ex. `"flame"`, `"trophy"`, `"target"`).

## 4. Données

Nouvelle application Django `progression` :

- `ProfilApprenant` (1-1 utilisateur, créé à la demande) : `objectif_xp_jour` (int, défaut 50), `date_concours` (date, null), `concours_cible` ("ENSA", "ENSAM", "" = les deux), `onboarding_fait` (bool), `xp_total` (int), `gels` (int, défaut 1), `semaine_gel` (date du lundi du dernier gel accordé).
- `ActiviteJour` : utilisateur, date, xp, questions, justes, temps_ms ; unique (utilisateur, date).
- `ObtentionBadge` : utilisateur, code, date ; unique (utilisateur, code).
- `CarteRevision` : utilisateur, question, boite (1–5), prochaine (date), vues, derniere_correcte ; unique (utilisateur, question).
- `Favori` : utilisateur, question, date ; unique.

Session : nouveaux modes `lecon` (avec `chapitre`), `revision`, `concours_blanc` (avec `sujet`, ex. `"ensa-2025-maths"`, préfixe des clés de questions). Nouveau champ `Session.sujet` (char, vide par défaut) et `Session.xp` (int, XP gagnés dans la session, bonus compris).

Fiches de cours : fichiers `data/cours/<code chapitre>.md` (Markdown + LaTeX KaTeX), avec un en-tête YAML :

```yaml
---
chapitre: M07
titre: Calcul intégral
statut: a_valider
auteur: agent-claude
---
```

## 5. API (toutes les routes exigent un jeton, sauf mention)

### `GET /api/apprenant/`

```json
{
  "objectif_xp_jour": 50,
  "date_concours": "2027-07-20",
  "jours_avant_concours": 236,
  "concours_cible": "ENSA",
  "onboarding_fait": true,
  "xp_total": 1240,
  "niveau": 5,
  "xp_niveau_actuel": 800,
  "xp_niveau_suivant": 1250,
  "serie": {"actuelle": 4, "record": 9, "aujourdhui_fait": true, "gels": 1},
  "aujourdhui": {"xp": 30, "objectif": 50, "questions": 4, "justes": 3, "objectif_atteint": false},
  "revisions_dues": 6,
  "recommandation": {"matiere": "mathematiques", "chapitre": "M07", "nom": "Calcul intégral", "lecon": 2}
}
```

`recommandation` peut être null. `PATCH /api/apprenant/` accepte `objectif_xp_jour` (20, 50, 100 ou 150), `date_concours` (date ou null), `concours_cible`, `onboarding_fait` ; renvoie le même objet.

### `GET /api/parcours/<matiere>/` (`mathematiques` ou `physique-chimie`)

```json
{
  "matiere": "mathematiques",
  "progression": 34,
  "unites": [
    {"code": "M01", "nom": "Limites et continuité", "matiere": "mathematiques", "ordre": 1,
     "nb_questions": 12, "repondues": 7, "justes": 5, "theta": 0.3, "maitrise": 57, "couronnes": 3,
     "lecons_terminees": 2, "lecons_total": 5, "statut": "en_cours", "recommandee": false,
     "fiche": true}
  ]
}
```

`progression` = moyenne des couronnes / 5 × 100 sur les unités qui ont des questions. Les unités sans aucune question utilisable sont incluses avec `nb_questions: 0` (l'interface les affiche « bientôt »).

### `GET /api/parcours/<matiere>/<chapitre>/`

L'unité ci-dessus, plus :

```json
{
  "...": "champs de l'unité",
  "annales": [{"cle": "ensa-2025-maths-q07", "annee": 2025, "concours": "ENSA", "enonce": "…", "difficulte_estimee": 3, "repondue": true, "correcte": false}],
  "historique": [{"date": "2026-11-20", "theta": -0.2}]
}
```

### `GET /api/chapitres/<code>/fiche/`

`{"code": "M07", "nom": "Calcul intégral", "matiere": "mathematiques", "titre": "…", "statut": "a_valider", "auteur": "agent-claude", "contenu": "<markdown>"}` ; 404 si pas de fiche.

### `POST /api/sessions/` (modes ajoutés)

- `{"mode": "lecon", "matiere": "mathematiques", "chapitre": "M07"}` : ~8 questions (`nb_max` par défaut 8), politique d'entraînement du moteur restreinte au chapitre (cible 70 % de réussite).
- `{"mode": "revision", "matiere": "mathematiques"}` : questions des cartes dues (toutes matières si `matiere` vaut `"toutes"`), au plus 10 ; 404 si aucune carte due.
- `{"mode": "concours_blanc", "sujet": "ensa-2025-maths"}` : toutes les questions utilisables du sujet, dans l'ordre ; `matiere` déduite du sujet.

La réponse est la session habituelle (`SessionSerializer`) avec en plus `sujet`, `duree_minutes` (concours blanc : durée officielle, sinon null) et `xp`.

### `POST /api/sessions/<id>/repondre/` (champ ajouté)

La réponse actuelle reçoit un objet `gamification` (absent si la réponse attend encore l'auto-évaluation) :

```json
"gamification": {
  "xp_gagne": 15,
  "xp_session": 45,
  "xp_total": 1255,
  "niveau": 5,
  "niveau_monte": false,
  "serie": 4,
  "aujourdhui_xp": 45,
  "objectif": 50,
  "objectif_atteint": false,
  "objectif_vient_d_etre_atteint": false,
  "nouveaux_badges": [{"code": "premier_pas", "nom": "Premier pas", "icone": "footprints"}],
  "bonus_fin": 0
}
```

Quand la session se termine sur cette réponse, `bonus_fin` contient le bonus de fin et `xp_gagne` l'inclut.

### `GET /api/sessions/<id>/` (champs ajoutés)

`sujet`, `duree_minutes`, `xp`, et pour un concours blanc terminé `classement`: `{"rang": 3, "sur": 17, "percentile": 82}` (sur les meilleures tentatives de chaque élève pour ce sujet).

### `GET /api/activite/?jours=120`

`[{"date": "2026-11-25", "xp": 45, "questions": 6, "justes": 4, "objectif_atteint": false}]`, jours sans activité omis, du plus ancien au plus récent.

### `GET /api/badges/`

`[{"code": "serie_7", "nom": "Une semaine", "description": "7 jours d'entraînement de suite", "icone": "flame", "obtenu": false, "date": null, "progression": {"actuel": 4, "cible": 7}}]`

### `GET /api/revisions/`

`{"dues": 6, "total": 23, "par_boite": {"1": 8, "2": 6, "3": 5, "4": 3, "5": 1}, "par_matiere": {"mathematiques": 4, "physique-chimie": 2}, "prochaine_date": "2026-11-26"}`

### `GET /api/annales/`

`[{"sujet": "ensa-2025-maths", "concours": "ENSA", "annee": 2025, "matiere": "mathematiques", "matiere_libelle": "Mathématiques", "nb_questions": 20, "duree_minutes": 90, "meilleur_score": 65.0, "meilleur_bareme": 18, "tentatives": 2, "derniere": "2026-11-20"}]`

Durées officielles (minutes) : ENSA maths 90, ENSA physique-chimie 90 ; ENSAM (depuis 2017) maths 120, physique 90 ; anciennes épreuves ENSAM : 120. Un sujet est le préfixe commun des clés (`ensa-2025-maths`, `ensam-2013-maths-sm`…).

### `GET /api/classement/?periode=semaine`

`{"periode": "semaine", "debut": "2026-11-23", "fin": "2026-11-29", "moi": {"rang": 4, "xp": 120}, "lignes": [{"rang": 1, "nom": "Salma B.", "xp": 410, "niveau": 7, "moi": false}]}` : 30 premiers, plus la ligne de l'élève s'il n'y est pas.

### Favoris

`GET /api/favoris/` (liste de questions publiques), `POST /api/favoris/` `{"cle": "…"}` (201, idempotent), `DELETE /api/favoris/<cle>/` (204). Le sérialiseur public des questions reçoit `favori: bool` quand l'utilisateur est connu.

### Tableau de bord

`GET /api/tableau-de-bord/` est conservé ; il reçoit en plus `score_estime` par matière : `{"bareme": 22, "sur": 40, "pourcentage": 55}` (score attendu au barème officiel sur une épreuve de 20 questions de difficulté moyenne, calculé à partir de θ avec le modèle de Rasch et c = 0,25 ; null sans θ).
