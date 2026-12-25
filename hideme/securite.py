"""Contrôle d'accès optionnel des API HIDEme (clé partagée dans l'en-tête X-API-Key).

Comportement :
    - si la variable HIDEME_API_KEY est absente ou vide : l'API répond 503, sauf avec
      HIDEME_MODE=demo (démonstration sur sa propre machine) ;
    - si elle est définie : chaque route protégée exige l'en-tête X-API-Key égal à
      cette valeur, sinon 401.

Ce n'est pas un système d'identité complet (pas de rôles, pas de rotation) : c'est
le minimum pour ne pas exposer la table de correspondance et les appels d'outils
à n'importe qui dès que l'API quitte localhost.
"""

import hmac
import os

from fastapi import Header, HTTPException


def mode_demo() -> bool:
    return os.environ.get("HIDEME_MODE", "production").strip().lower() == "demo"


def exiger_cle_api(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    cle = os.environ.get("HIDEME_API_KEY", "").strip()
    if not cle:
        if mode_demo():
            return None
        raise HTTPException(status_code=503, detail="HIDEME_API_KEY manquante (ou HIDEME_MODE=demo en local).")
    fournie = (x_api_key or "").strip()
    if not hmac.compare_digest(fournie.encode("utf-8"), cle.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Clé API invalide ou absente (en-tête X-API-Key).")
    return None
