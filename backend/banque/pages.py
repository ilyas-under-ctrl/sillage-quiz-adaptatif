"""Liens signés vers les pages complètes des annales (scans, droits non vérifiés).

Seuls les validateurs en ont besoin (comparer la question extraite à sa page
source). Une balise <img> ne transmet pas le jeton JWT : l'autorisation tient
donc dans l'URL elle-même, signée par le serveur et valable quelques heures.
La signature porte sur le chemin : un lien ne débloque que sa propre page.
"""

from urllib.parse import quote

from django.conf import settings
from django.core.signing import BadSignature, TimestampSigner

SEL = "banque.page"
DUREE_PAR_DEFAUT = 4 * 3600  # une séance de validation ; la file est mise en cache côté client


def duree() -> int:
    return int(getattr(settings, "PAGES_LIEN_DUREE", DUREE_PAR_DEFAUT))


def _signataire() -> TimestampSigner:
    return TimestampSigner(salt=SEL)


def url_signee(chemin: str) -> str:
    """« ensa-2015/p01.png » -> « /media/pages/ensa-2015/p01.png?s=<horodatage:signature> »."""
    jeton = _signataire().sign(chemin).removeprefix(chemin + ":")
    return f"/media/pages/{quote(chemin)}?s={quote(jeton, safe='')}"


def signature_valide(chemin: str, jeton: str | None) -> bool:
    """Vrai si le jeton a été émis pour ce chemin et n'a pas expiré."""
    if not jeton:
        return False
    try:
        return _signataire().unsign(f"{chemin}:{jeton}", max_age=duree()) == chemin
    except BadSignature:  # SignatureExpired en hérite
        return False
