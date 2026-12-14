# Vérification des réponses par calcul formel

`pipeline/verifier_cas.py` donne aux validateurs un signal **indépendant** sur la
réponse stockée de chaque question (corrigé publié ou réponse d'un modèle). Il
n'écrit jamais dans `data/questions` : rien ne passe « valide » sans validation
humaine. Sortie : `data/extraction/verification_cas.json` (un enregistrement par
question et un bilan).

```bash
python pipeline/verifier_cas.py                        # niveau 1, sans modèle
python pipeline/verifier_cas.py --simulation           # + plan du niveau 2, aucun appel
python pipeline/verifier_cas.py --fournisseur gemini   # + niveau 2 (GEMINI_API_KEY)
python -m pytest pipeline/tests/test_verifier_cas.py -q
```

L'analyse du LaTeX demande `antlr4-python3-runtime==4.11` (analyseur LaTeX de SymPy).

## Ce qui est contrôlé

**Niveau 1, déterministe** (toutes matières) :

- `reponse_vs_numerique` : pour une réponse courte, `reponse` (LaTeX analysé par SymPy)
  doit valoir `reponse_numerique`, à `tolerance` près ;
- `options` : pour un QCM, chaque option est évaluée (unités, `{,}`, `\%` et
  `\times 10^{n}` compris). Trois anomalies sont signalées : options de même valeur,
  option mathématique non analysable, membre de gauche incohérent (un `L = …` parmi
  des `S = …`). Un QCM textuel n'est pas une anomalie ;
- `calcul_direct` (mathématiques) : si l'énoncé contient une seule égalité
  « NOM = expression close » (intégrale, nombre complexe…) et demande sa valeur,
  l'expression est recalculée puis comparée à l'option désignée ou à la réponse.
  Les limites et les dérivées sont exclues, car le calcul n'y est pas assez fiable.

**Niveau 2, assisté par un modèle** (mathématiques seulement) :

- le modèle (`--fournisseur gemini|anthropic|openai`, via `pipeline/fournisseurs.py`,
  texte seul) reçoit l'énoncé et les options, **jamais la réponse stockée**. Il écrit
  un court programme SymPy qui affecte `reponse` (et `option` pour un QCM non
  numérique) ;
- le programme est exécuté dans le bac à sable, puis sa valeur est comparée à
  l'option désignée, à `reponse` ou à `reponse_numerique` ;
- la comparaison est exacte au bruit numérique près. Pour des options décimales, la
  tolérance est le quart de l'écart minimal entre options. Une expression en `n` ou
  `x` est comparée en quatre points entiers ;
- les appels sont mis en cache (`data/extraction/cache/verification-cas-*`) et
  journalisés (`journal.jsonl`, étape `verification_cas`), comme pour l'extraction.

**Physique et chimie** : niveau 1 seulement. Le niveau 2 est marqué `non_verifiable`.

Statut d'une question :

| Statut | Signification |
|---|---|
| `verifie` | Un recalcul égale la réponse stockée. |
| `desaccord` | Un recalcul donne une autre valeur. Raisons : `autre_option`, `aucune_option`, `valeur_differente`, `egale_au_corrige_publie`, ou `reponse` ≠ `reponse_numerique`. |
| `non_verifiable` | La question n'est pas réductible à un calcul : vrai/faux logique, réponse en texte ou en intervalle, physique, programme en échec ou refusé. |
| `en_attente` | Seul le niveau 2 pourrait trancher, et il n'a pas été exécuté. |

## Le bac à sable (`pipeline/cas_bac_a_sable.py`)

1. **Analyse `ast` avant toute exécution.** Les règles :
   - seule une liste blanche de nœuds est admise : pas de `class`, `try`, `with`,
     f-string ni `global` ;
   - imports limités à `sympy`, `math` et `fractions` ;
   - aucun nom ni attribut commençant par `_` ;
   - noms interdits : `open`, `exec`, `eval`, `compile`, `getattr`, `__import__`, `os`,
     `sys`, `subprocess`, `socket`, `sympify`, `lambdify`…
   - chaînes littérales limitées à des noms de symboles, car SymPy évalue les chaînes.

   Un programme refusé n'est **pas** exécuté.
2. **Sous-processus `python -I`** :
   - environnement vidé (aucune clé d'API), dossier temporaire vide ;
   - délai de 10 s, puis le processus est tué ;
   - builtins réduits et import restreint ;
   - `parse_expr` de SymPy bridé : pas de parenthèses ni de guillemets dans une chaîne
     évaluée.

   Sous Windows, un *job object* limite la mémoire (1 Go) et interdit tout processus
   enfant. Sous Linux, ce sont les limites `resource`. Si le *job object* ne peut pas
   être créé, le délai reste la seule limite.
   Les modules `sympy`, `math` et `fractions` ne sont fournis que sous forme de copies
   filtrées : noms publics seulement, sans sous-module. `fractions.operator` et
   `sympy.utilities` sont donc inaccessibles.
3. Le sous-processus rend une valeur sérialisée : texte et chaînes décimales de
   30 chiffres. Le parent ne fait jamais `eval` ni `sympify` de cette sortie.

Le filtre `ast` est une défense **au mieux** : Python offre trop de chemins
détournés pour qu'une liste soit complète. La barrière réelle est le sous-processus.
Il borne la durée, la mémoire et les processus enfants, et ne contient aucun secret.
En revanche, il **ne confine pas** l'accès aux fichiers ni au réseau : il tourne avec
les droits de l'utilisateur. Pour faire tourner des programmes en grand nombre ou
depuis un modèle peu fiable, il faut l'exécuter dans un conteneur sans réseau.

## Limites

- Un calcul formel vérifie **le calcul, pas la transcription**. Si l'énoncé ou une
  option a été mal recopié, le recalcul peut « vérifier » une question fausse.
  Comparer l'énoncé à la page reste le travail du validateur.
- Le programme du modèle peut être faux : mauvaise lecture de l'énoncé, mauvaise
  modélisation. Un `desaccord` est un signal à examiner, pas une preuve. Un `verifie`
  obtenu par un modèle qui a aussi produit la réponse (`provenance_reponse = "modele"`)
  est moins indépendant qu'un `verifie` sur un corrigé publié.
- Restent hors de portée : les démonstrations, la logique verbale, les réponses en
  intervalle ou par morceaux, les questions qui exigent la figure, et la physique au
  niveau 2.

## Lien avec la file de validation

`bilan.file_validation` liste d'abord les `desaccord`, puis les questions avec
anomalie. Le validateur les traite en premier, en partant de la raison et des valeurs
de `controles`. Un `verifie` ne dispense pas de la relecture, mais il peut l'alléger
(transcription seulement). `bilan.couverture` mesure la part de la banque que le
calcul formel peut trancher.

Premier passage, niveau 1, sur 90 questions :

- 5 réponses vérifiées par calcul direct, aucun désaccord ;
- 11 réponses courtes cohérentes avec leur `reponse_numerique` ;
- 36 QCM aux options numériques (17 en mathématiques, 19 en physique-chimie), sans
  doublon ;
- 1 anomalie, sur un QCM textuel : l'option `L = \mathbb{C}` d'ensa-2025-maths-q04 ;
- 50 questions de mathématiques éligibles au niveau 2.
