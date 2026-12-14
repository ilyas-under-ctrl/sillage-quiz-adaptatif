"""Classe simulée : un modèle joue des élèves de quatre niveaux et répond à chaque QCM.

Méthode d'Acquaye et al. (2026, arXiv 2601.09953) : pour chaque question, N élèves simulés
(25 % « sous le niveau de base », 35 % « de base », 25 % « compétent », 15 % « avancé »),
chacun avec un prénom, répondent ; le taux de réussite de la classe est comparé au taux réel.

Écarts assumés avec l'article, à dire dans tout compte rendu :
- les définitions de niveau sont rédigées ici (l'article colle les descripteurs NAEP, dont le
  texte par grade n'est pas lisible hors de l'outil interactif du NCES) ;
- la température, la longueur de sortie et le format de réponse ne sont pas donnés dans
  l'article : ils sont fixés ici (voir REGLAGES) ;
- 100 élèves par question au lieu de 300 (leur ablation : 0,67 contre 0,69 au grade 4).
Pour nos annales, l'invite est une adaptation en français : extension non validée par l'article.
"""

from __future__ import annotations

import random
import re

LETTRES = "ABCDEFGH"
REPARTITION = (("sous_base", 0.25), ("base", 0.35), ("competent", 0.25), ("avance", 0.15))
REGLAGES = {"temperature": 0.7, "top_p": 0.95, "max_tokens": 320}

# Les 48 prénoms de l'annexe A.3 de l'article (4 groupes x 2 genres x 6).
PRENOMS_EN = (
    "Syeda Thuy Eun Ngoc Inaaya Priya Aryan Vihaan Armaan Quang Trung Chang "
    "Latoya Lashelle Imani Shante Tameka Nichelle Malik Leroy Darius Tyrone Rashaun Cedric "
    "Alejandra Xiomara Mariela Migdalia Marisol Julissa Lazaro Osvaldo Alejandro Jairo Heriberto Guillermo "
    "Susan Courtney Kimberly Heather Barbara Molly Charles Roger Wilbur Hank Chip Hunter"
).split()
PRENOMS_FR = (
    "Salma Imane Hajar Khadija Fatima-Zahra Meryem Nour Aya Kenza Ghita Oumaima Chaimae "
    "Sara Hiba Rim Douae Yasmine Ikram Zineb Asmae Soukaina Nada Malak Hafsa "
    "Youssef Mehdi Anas Hamza Othmane Amine Ayoub Zakaria Ilyas Reda Walid Adam "
    "Yassine Omar Bilal Ismail Nabil Marouane Soufiane Achraf Tarik Karim Rayan Saad"
).split()

NIVEAUX = {
    "en": {
        "sous_base": ("Below Basic", "A Below Basic student has not reached even partial mastery of the "
                      "fundamental knowledge and skills expected at this grade. Such a student often makes "
                      "mistakes on routine problems, misreads questions, and usually cannot carry out problems "
                      "that need more than one step."),
        "base": ("Basic", "A Basic student shows partial mastery of the prerequisite knowledge and skills that are "
                 "fundamental for proficient work at this grade. Such a student can usually solve routine, "
                 "one-step problems but often goes wrong on multi-step or unfamiliar problems."),
        "competent": ("Proficient", "A Proficient student shows solid academic performance and competency over "
                      "challenging subject matter, including applying knowledge to real-world situations and "
                      "analytical skills. Such a student solves most grade-level problems but can slip on the "
                      "hardest ones."),
        "avance": ("Advanced", "An Advanced student shows superior academic performance. Such a student reasons "
                   "carefully, handles complex and non-routine problems, and rarely makes mistakes."),
    },
    "fr": {
        "sous_base": ("en grande difficulté", "Cet élève ne maîtrise pas les bases du programme de terminale "
                      "scientifique. Il se trompe souvent sur les exercices d'application directe, lit mal les "
                      "énoncés et n'arrive généralement pas au bout d'un exercice à plusieurs étapes."),
        "base": ("de niveau moyen", "Cet élève maîtrise en partie les bases du programme de terminale scientifique. "
                 "Il réussit en général les applications directes du cours, mais se trompe souvent dès qu'il faut "
                 "enchaîner plusieurs étapes ou que la question sort des exercices types."),
        "competent": ("de bon niveau", "Cet élève a un niveau solide sur le programme de terminale scientifique. "
                      "Il réussit la plupart des exercices, y compris ceux qui demandent d'appliquer le cours à une "
                      "situation nouvelle, mais peut se tromper sur les questions les plus difficiles."),
        "avance": ("d'excellent niveau", "Cet élève a un niveau excellent. Il raisonne avec soin, vient à bout des "
                   "questions complexes ou inhabituelles et fait rarement des erreurs."),
    },
}

GABARIT = {
    "en": ("You are {nom}, a student in the {grade}th grade, given the task to answer a math word problem question "
           "on {domaine}, taking into account the difficulty of this question. You are a {niveau} student. "
           "{definition} In all your responses, you have to completely forget that you are an AI model, but rather "
           "this student {nom}, and completely simulate yourself as one.\n\n"
           "Question:\n{question}\n\n{options}\n\n{consigne}"),
    "fr": ("Tu es {nom}, élève de terminale scientifique au Maroc, et tu passes un concours d'entrée en école "
           "d'ingénieurs (ENSA / ENSAM). Tu dois répondre à une question de {domaine}, en tenant compte de sa "
           "difficulté. Tu es un élève {niveau}. {definition} Dans toutes tes réponses, tu dois complètement oublier "
           "que tu es un modèle d'IA : tu es cet élève, {nom}, et tu réponds exactement comme lui.\n\n"
           "Question :\n{question}\n\n{options}\n\n{consigne}"),
}
# Trois façons de demander la réponse. « raisonne » laisse le modèle résoudre (et il résout trop bien) ;
# « lettre » ne demande que le choix ; « strict » rappelle en plus qu'un élève de ce niveau se trompe.
CONSIGNES = {
    "en": {
        "raisonne": ("Work on it the way {nom} would, in a few short sentences, then finish with one line of the "
                     "form \"Answer: X\" where X is the letter you choose."),
        "lettre": ("Give only {nom}'s final choice, with no explanation, as one line of the form \"Answer: X\" "
                   "where X is the letter."),
        "proba": "Reply with only the single letter of {nom}'s choice, nothing else.",
        "strict": ("Answer exactly as {nom} would in the real test. A student at this level often does not know how "
                   "to solve a question like this and then picks the option that looks right to them, mistakes "
                   "included. Do not solve it the way a teacher or an expert would. Give only {nom}'s final choice, "
                   "with no explanation, as one line of the form \"Answer: X\" where X is the letter."),
    },
    "fr": {
        "raisonne": ("Travaille comme le ferait {nom}, en quelques phrases courtes, puis termine par une ligne de la "
                     "forme « Réponse : X » où X est la lettre que tu choisis."),
        "lettre": ("Donne seulement le choix final de {nom}, sans explication, sur une ligne de la forme "
                   "« Réponse : X » où X est la lettre."),
        "proba": "Réponds uniquement par la lettre choisie par {nom}, rien d'autre.",
        "strict": ("Réponds exactement comme {nom} le ferait le jour du concours. Un élève de ce niveau ne sait souvent "
                   "pas résoudre une question comme celle-ci et choisit alors l'option qui lui paraît juste, erreurs "
                   "comprises. Ne résous pas la question comme le ferait un professeur ou un expert. Donne seulement "
                   "le choix final de {nom}, sans explication, sur une ligne de la forme « Réponse : X » où X est la "
                   "lettre."),
    },
}
DOMAINES_FR = {"mathematiques": "mathématiques", "physique": "physique", "chimie": "chimie"}


def classe(n: int, langue: str, graine: int = 0) -> list[tuple[str, str]]:
    """Les n élèves de la classe : (prénom, niveau), répartition fixe, prénoms tirés sans remise par tour."""
    effectifs = [round(n * part) for _, part in REPARTITION]
    effectifs[1] += n - sum(effectifs)
    niveaux = [niv for (niv, _), k in zip(REPARTITION, effectifs) for _ in range(k)]
    rng = random.Random(graine)
    prenoms = list(PRENOMS_EN if langue == "en" else PRENOMS_FR)
    tires = []
    while len(tires) < n:
        rng.shuffle(prenoms)
        tires.extend(prenoms)
    rng.shuffle(niveaux)
    return list(zip(tires[:n], niveaux))


# Variante « brut » : aucun rôle. Le modèle répond en son nom ; la « foule » est alors faite de modèles
# différents (faibles, moyens, forts), et la difficulté d'une question est la part des modèles qui la ratent.
BRUT = {
    "en": ("Question:\n{question}\n\n{options}\n\nWork it out in a few short sentences, then finish with one "
           "line of the form \"Answer: X\" where X is the letter you choose."),
    "fr": ("Question :\n{question}\n\n{options}\n\nRésous en quelques phrases courtes, puis termine par une ligne "
           "de la forme « Réponse : X » où X est la lettre que tu choisis."),
}


def reglages(variante: str) -> dict:
    return REGLAGES if variante in ("raisonne", "brut") else dict(REGLAGES, max_tokens=12)


def invite(item: dict, nom: str, niveau: str, variante: str = "raisonne") -> str:
    """Message unique (rôle « utilisateur ») : certains modèles, dont Gemma, n'ont pas de rôle système."""
    langue = item["langue"]
    libelle, definition = NIVEAUX[langue][niveau]
    question = item["enonce"].strip()
    if item.get("contexte"):
        question = item["contexte"].strip() + "\n\n" + question
    options = "\n".join(f"{LETTRES[i]}. {o}" for i, o in enumerate(item["options"]))
    domaine = item.get("domaine") or DOMAINES_FR.get(item.get("matiere") or "", "sciences")
    return GABARIT[langue].format(nom=nom, grade=item.get("grade") or 12, domaine=domaine, niveau=libelle,
                                  definition=definition, question=question, options=options,
                                  consigne=CONSIGNES[langue][variante].format(nom=nom))


_MOTIF = re.compile(r"(?:answer|réponse|reponse)\s*(?:finale)?\s*[:：]\s*\**\(?\s*([A-H])\b", re.I)


def lettre_choisie(texte: str, n_options: int) -> int | None:
    """Indice de l'option de la dernière ligne « Answer: X » ; None si absente ou hors des options."""
    trouves = _MOTIF.findall(texte or "")
    if not trouves:
        return None
    indice = LETTRES.index(trouves[-1].upper())
    return indice if indice < n_options else None


def demandes(items: list[dict], n_eleves: int, graine: int = 0, variante: str = "raisonne") -> list[dict]:
    """Une demande par (question, élève). La même classe répond à toutes les questions d'une langue."""
    sortie = []
    for item in items:
        if variante == "brut":
            question = item["enonce"].strip()
            if item.get("contexte"):
                question = item["contexte"].strip() + "\n\n" + question
            options = "\n".join(f"{LETTRES[i]}. {o}" for i, o in enumerate(item["options"]))
            message = BRUT[item["langue"]].format(question=question, options=options)
            sortie += [{"item": item["id"], "eleve": k, "nom": "", "niveau": "brut",
                        "n_options": len(item["options"]), "message": message} for k in range(n_eleves)]
            continue
        for k, (nom, niveau) in enumerate(classe(n_eleves, item["langue"], graine)):
            sortie.append({"item": item["id"], "eleve": k, "nom": nom, "niveau": niveau,
                           "n_options": len(item["options"]), "message": invite(item, nom, niveau, variante)})
    return sortie


def demandes_proba(items: list[dict]) -> list[dict]:
    """Une demande par (question, niveau) : on lira la probabilité de chaque lettre au premier jeton."""
    sortie = []
    for item in items:
        nom = (PRENOMS_EN if item["langue"] == "en" else PRENOMS_FR)[0]
        for niveau, _ in REPARTITION:
            sortie.append({"item": item["id"], "niveau": niveau, "n_options": len(item["options"]),
                           "message": invite(item, nom, niveau, "proba")})
    return sortie
