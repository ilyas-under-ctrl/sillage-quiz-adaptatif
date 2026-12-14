#!/usr/bin/env node
// Vérifie les fiches de cours data/cours/<CODE>.md.
//
// Usage : node data/cours/verifier_fiches.mjs [CODE ...]
//
// Contrôles (erreur = code de sortie 1) :
//   1. en-tête YAML : commence par "---", clés chapitre/titre/statut/auteur dans
//      cet ordre, chapitre = nom du fichier et présent dans le référentiel,
//      statut = a_valider ;
//   2. les 5 sections "##" attendues, dans l'ordre, et aucune autre ;
//      5 à 10 puces dans « L'essentiel », 3 à 6 « ### Méthode n — … » ;
//   3. chaque formule $…$ / $$…$$ est rendue par KaTeX (throwOnError, strict) ;
//      pas de « | » dans une formule d'une ligne de tableau (casse la cellule GFM),
//      pas de $ non fermé, pas de HTML, pas d'environnement align ;
//   4. une fiche par chapitre du référentiel, pas de fiche orpheline.
// Avertissements : nombre de mots hors de 400–800.

import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ici = dirname(fileURLToPath(import.meta.url));
const racine = join(ici, "..", "..");
const require = createRequire(join(racine, "frontend", "package.json"));
const katex = require("katex");

const SECTIONS = [
  "L'essentiel",
  "Formules et résultats clés",
  "Méthodes types",
  "Pièges fréquents",
  "Spécial concours",
];
const CLES = ["chapitre", "titre", "statut", "auteur"];

const referentiel = JSON.parse(
  readFileSync(join(racine, "data", "referentiel", "chapitres.json"), "utf8"),
);
const chapitres = new Map();
for (const liste of Object.values(referentiel.matieres)) {
  for (const c of liste) chapitres.set(c.id, c);
}

let erreurs = 0;
let avertissements = 0;
let totalMots = 0;
const err = (f, m) => {
  erreurs++;
  console.log(`  ERREUR ${f} : ${m}`);
};
const avert = (f, m) => {
  avertissements++;
  console.log(`  avert. ${f} : ${m}`);
};

function rendre(f, ligne, tex, display) {
  try {
    katex.renderToString(tex, {
      displayMode: display,
      throwOnError: true,
      strict: "error",
    });
  } catch (e) {
    err(f, `l.${ligne} KaTeX : ${e.message.split("\n")[0]} — ${tex.slice(0, 80)}`);
  }
}

// Découpe une ligne de texte en segments texte / formule, comme remark-math :
// une séquence de n dollars (n = 1 ou 2) s'ouvre et se ferme par une séquence
// de même longueur ; « \$ » est un dollar littéral.
function segments(f, ligne, texte) {
  const out = [];
  let i = 0;
  let buf = "";
  while (i < texte.length) {
    const ch = texte[i];
    if (ch === "\\" && texte[i + 1] === "$") {
      buf += "$";
      i += 2;
      continue;
    }
    if (ch === "`") {
      const fin = texte.indexOf("`", i + 1);
      if (fin === -1) {
        buf += texte.slice(i);
        break;
      }
      buf += texte.slice(i, fin + 1);
      i = fin + 1;
      continue;
    }
    if (ch !== "$") {
      buf += ch;
      i++;
      continue;
    }
    let n = 0;
    while (texte[i + n] === "$") n++;
    if (n > 2) {
      err(f, `l.${ligne} séquence de ${n} « $ »`);
      return out;
    }
    let j = i + n;
    let fin = -1;
    while (j < texte.length) {
      if (texte[j] === "\\") {
        j += 2;
        continue;
      }
      if (texte[j] === "$") {
        let m = 0;
        while (texte[j + m] === "$") m++;
        if (m === n) {
          fin = j;
          break;
        }
        j += m;
        continue;
      }
      j++;
    }
    if (fin === -1) {
      err(f, `l.${ligne} « ${"$".repeat(n)} » non fermé`);
      return out;
    }
    out.push({ type: "texte", val: buf });
    buf = "";
    out.push({ type: "math", val: texte.slice(i + n, fin), n });
    i = fin + n;
  }
  out.push({ type: "texte", val: buf });
  return out;
}

const compterMots = (s) =>
  s
    .replace(/[#*|>`_-]+/g, " ")
    .split(/\s+/)
    .filter((w) => /[\p{L}\p{N}]/u.test(w)).length;

function verifier(code, chemin) {
  const f = `${code}.md`;
  const brut = readFileSync(chemin, "utf8");
  if (brut.charCodeAt(0) === 0xfeff) err(f, "BOM UTF-8 en tête de fichier");
  if (/[\t\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(brut))
    err(f, "caractère de contrôle (tabulation ?) dans le fichier");
  const lignes = brut.replace(/\r\n/g, "\n").split("\n");

  // 1. En-tête
  if (lignes[0] !== "---") {
    err(f, "le fichier doit commencer par « --- »");
    return;
  }
  const finEnTete = lignes.indexOf("---", 1);
  if (finEnTete === -1) {
    err(f, "en-tête YAML non fermé");
    return;
  }
  const entete = {};
  const ordre = [];
  for (const l of lignes.slice(1, finEnTete)) {
    const m = /^([a-z_]+): (.+)$/.exec(l);
    if (!m) {
      err(f, `ligne d'en-tête invalide : « ${l} »`);
      continue;
    }
    entete[m[1]] = m[2].trim();
    ordre.push(m[1]);
  }
  if (ordre.join(",") !== CLES.join(","))
    err(f, `clés d'en-tête ${ordre.join(",")} ≠ ${CLES.join(",")}`);
  if (entete.chapitre !== code) err(f, `chapitre « ${entete.chapitre} » ≠ nom du fichier`);
  if (!chapitres.has(entete.chapitre)) err(f, `chapitre « ${entete.chapitre} » absent du référentiel`);
  if (entete.statut !== "a_valider") err(f, `statut « ${entete.statut} » ≠ a_valider`);
  if (entete.auteur !== "agent-claude") err(f, `auteur « ${entete.auteur} » ≠ agent-claude`);
  if (!entete.titre) err(f, "titre vide");
  else if (chapitres.has(entete.chapitre) && entete.titre !== chapitres.get(entete.chapitre).nom)
    err(f, `titre « ${entete.titre} » ≠ nom du référentiel « ${chapitres.get(entete.chapitre).nom} »`);
  if (/^["'[{>|&*!%@`]/.test(entete.titre ?? "") || /: |#/.test(entete.titre ?? ""))
    err(f, "titre à guillemeter en YAML");

  // 2–3. Corps
  const corps = lignes.slice(finEnTete + 1);
  const titres = [];
  let section = null;
  let puces = 0;
  let methodes = 0;
  let prose = "";
  for (let k = 0; k < corps.length; k++) {
    const num = finEnTete + 2 + k;
    const l = corps[k];
    if (l.trim().startsWith("$$")) {
      // bloc de formule : « $$ » seul sur sa ligne, fermé par « $$ » seul
      if (l.trim() !== "$$") {
        err(f, `l.${num} « $$ » doit être seul sur sa ligne`);
        continue;
      }
      if (/^\s/.test(l)) err(f, `l.${num} bloc $$ indenté (dans une liste ?)`);
      let fin = k + 1;
      while (fin < corps.length && corps[fin].trim() !== "$$") fin++;
      if (fin === corps.length) {
        err(f, `l.${num} bloc $$ non fermé`);
        break;
      }
      const tex = corps.slice(k + 1, fin).join("\n");
      if (/\\begin\{align\*?\}/.test(tex)) err(f, `l.${num} \\begin{align} interdit`);
      rendre(f, num, tex, true);
      prose += " formule ";
      k = fin;
      continue;
    }
    const h2 = /^## (.+)$/.exec(l);
    if (h2) {
      titres.push(h2[1].trim());
      section = h2[1].trim();
      continue;
    }
    if (/^#(?!#)/.test(l) || /^#{4,}/.test(l)) err(f, `l.${num} niveau de titre inattendu`);
    if (section === "L'essentiel" && /^- /.test(l)) puces++;
    if (section === "Méthodes types" && /^### /.test(l)) {
      if (!/^### Méthode \d+ — \S/.test(l)) err(f, `l.${num} titre de méthode : « ### Méthode n — … »`);
      methodes++;
    }
    const segs = segments(f, num, l);
    const estTableau = /^\s*\|/.test(l);
    for (const s of segs) {
      if (s.type === "math") {
        if (/\\begin\{align\*?\}/.test(s.val)) err(f, `l.${num} \\begin{align} interdit`);
        if (estTableau && s.val.includes("|"))
          err(f, `l.${num} « | » dans une formule de tableau (utiliser \\lvert, \\rvert, \\mid)`);
        if (!s.val.trim()) err(f, `l.${num} formule vide`);
        rendre(f, num, s.val, s.n === 2);
        prose += " formule ";
      } else {
        if (/<\/?[a-zA-Z]/.test(s.val)) err(f, `l.${num} HTML ou « < » nu hors formule`);
        prose += ` ${s.val}`;
      }
    }
    prose += "\n";
  }
  if (titres.join(" / ") !== SECTIONS.join(" / "))
    err(f, `sections « ${titres.join(" / ")} » ≠ « ${SECTIONS.join(" / ")} »`);
  if (puces < 5 || puces > 10) err(f, `${puces} puces dans « L'essentiel » (5 à 10 attendues)`);
  if (methodes < 3 || methodes > 6) err(f, `${methodes} méthodes (3 à 6 attendues)`);

  const mots = compterMots(prose);
  totalMots += mots;
  if (mots < 400 || mots > 800) avert(f, `${mots} mots (cible 400–800)`);
  return mots;
}

const demandes = process.argv.slice(2);
const fichiers = readdirSync(ici).filter((n) => n.endsWith(".md"));
const codes = demandes.length ? demandes : [...chapitres.keys()];
if (!demandes.length) {
  for (const n of fichiers) {
    const c = n.slice(0, -3);
    if (!chapitres.has(c)) err(n, "fiche sans chapitre correspondant dans le référentiel");
  }
}
for (const code of codes) {
  if (!fichiers.includes(`${code}.md`)) {
    err(`${code}.md`, "fiche manquante");
    continue;
  }
  const mots = verifier(code, join(ici, `${code}.md`));
  if (mots !== undefined) console.log(`${code}  ${String(mots).padStart(4)} mots`);
}
console.log(
  `\n${codes.length} chapitres, ${totalMots} mots, ${erreurs} erreur(s), ${avertissements} avertissement(s)`,
);
process.exit(erreurs ? 1 : 0);
