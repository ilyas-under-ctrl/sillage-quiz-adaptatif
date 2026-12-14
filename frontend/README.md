# Frontend — Prépa ENSA · ENSAM

Interface web (en français) de la plateforme de quiz adaptatifs sur les annales
des concours ENSA et ENSAM : connexion, tableau de bord, quiz (diagnostic,
adaptatif, entraînement, chapitre, baselines), banque de questions et espace de
validation humaine.

Vite + React 19 + TypeScript, shadcn/ui, Tailwind CSS v4, TanStack Router
(routes fichiers dans `src/routes`), TanStack Query, zustand, recharts, KaTeX.

## Lancer en développement

Prérequis : Node 20+ et pnpm ; l'API Django doit tourner sur
`http://127.0.0.1:8100` (et le service IA sur 8200).

```bash
pnpm install
pnpm dev          # http://localhost:5180
```

Le serveur Vite redirige `/api` et `/media` vers `http://127.0.0.1:8100`.

## Production

```bash
VITE_API_URL=https://api.exemple.ma pnpm build   # dist/
```

`VITE_API_URL` est la base de l'API (vide = même origine). Voir `.env.example`.

## Vérifications

```bash
pnpm lint
pnpm build        # tsc -b puis vite build
```

## Crédits

Mise en page (barre latérale, en-tête, thème clair/sombre, pages
d'authentification) issue du gabarit
[satnaing/shadcn-admin](https://github.com/satnaing/shadcn-admin), commit
`a156d9b`, sous licence MIT (voir `LICENSE`). Les pages de démonstration, Clerk
et les données factices du gabarit ont été retirées.
