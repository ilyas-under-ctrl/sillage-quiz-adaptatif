# Sillage — identité et règles d'interface

**Sillage** (« la trace laissée derrière soi ») : on suit le chemin de ceux qui ont réussi les
concours ENSA et ENSAM, et l'application trace le sien, question après question. Ton : calme,
premium, sérieux sans être froid. Pas de mascotte, pas de confettis à chaque bonne réponse :
la récompense, c'est de voir sa trace avancer.

Ce document s'applique à l'espace élève. L'espace validateur garde son style dense et neutre,
mais reprend le logo, la typographie et les règles de mouvement.

## Marque

- **Nom** : Sillage. Signature courte : « Prépa ENSA · ENSAM ».
- **Logo** : un point (l'élève) suivi d'une trace en courbe qui s'élargit et s'estompe vers
  l'arrière, comme le sillage d'un bateau ou une comète. Une seule couleur d'accent, lisible à
  16 px (favicon) sans la trace fine ; version monochrome pour le sombre.
- **Motif de marque** : la trace (ligne courbe douce) sert de fil conducteur : barre de progression
  du quiz, courbe de niveau, lien entre les unités du parcours. On l'utilise avec retenue : un
  sillage par écran au plus.

## Couleurs (tokens, OKLCH, clair et sombre)

- **Fond** : blanc chaud très légèrement teinté (pas de gris bleuté) ; cartes un cran au-dessus.
- **Encre** : presque noir chaud pour le texte ; texte secondaire à contraste ≥ 4,5:1.
- **Accent unique « Sillage »** : bleu nuit profond tirant vers le pétrole (≈ oklch(0.45 0.12 235)),
  pour les actions principales, la trace et le focus. En sombre : version plus claire.
- **Sémantique** : juste = vert sauge (pas fluo), faux = terracotta (pas rouge vif), à revoir /
  « ce qui a pu se passer » = ambre doux. Toujours doublées d'une icône ou d'un mot, jamais la
  couleur seule.
- Pas de dégradé dans le texte, pas de glassmorphism, pas de grosses ombres. Ombres très douces et
  bordures fines.

## Typographie

- **Titres** : Manrope (déjà chargée), graisses 600–700, `text-wrap: balance`.
- **Texte** : Inter, 15–16 px sur mobile, `text-wrap: pretty`.
- **Chiffres** : `tabular-nums` partout où ils bougent (XP, scores, minuteurs, pourcentages).
- **Maths** : KaTeX, taille légèrement supérieure au texte courant dans l'énoncé ; jamais tronquées
  (défilement horizontal propre si une formule est trop large).

## Mouvement

Le mouvement explique un changement d'état ; il ne décore pas.

- Bibliothèque : `motion` (motion.dev, `motion/react`), plus les transitions CSS simples.
- Durées : 150–250 ms pour les micro-interactions, 300–450 ms pour les changements d'écran ou de
  phase. Courbes douces (ease-out, ressorts amortis sans rebond visible).
- Uniquement `transform` et `opacity` (jamais `transition: all`, pas d'animation de hauteur sauf
  ouverture de panneau mesurée). Seule exception assumée : le dessin de tracés SVG (`pathLength`,
  `strokeDashoffset` — trace de progression, anneaux, coches de verdict), limité à de petits SVG et
  coupé net en mouvement réduit.
- **Moments clés** :
  - passage question → correction : la carte de réponse se retourne en douceur, le résultat glisse
    depuis le bas, la correction apparaît en cascade (40–60 ms de décalage) ;
  - la trace de progression du quiz avance (dessin de la courbe, `pathLength`) ;
  - compteurs d'XP et de score qui défilent jusqu'à leur valeur ;
  - appui sur un bouton : échelle 0,97, jamais en dessous de 0,95 ;
  - fin de session : la trace de la session se dessine, puis les chiffres arrivent.
- `prefers-reduced-motion` : toutes les animations deviennent des fondus courts ou disparaissent.

## Composition

- Mobile d'abord (barre d'onglets en bas), desktop avec navigation latérale.
- Une hiérarchie claire plutôt que des cartes partout ; pas de carte dans une carte.
- Rayons concentriques (enfant ≤ parent), cibles tactiles ≥ 40 px.
- États vides, chargement et erreur soignés et explicites ; jamais un tableau de bord à zéro qui
  ressemble à un succès.
- Français partout, tutoiement côté élève.
