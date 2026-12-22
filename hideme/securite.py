"""Contrôle d'accès optionnel des API HIDEme (clé partagée dans l'en-tête X-API-Key).

Comportement :
    - si la variable HIDEME_API_KEY est absente ou vide : aucune authentification
      (mode démo, tel que documenté) ;
    - si elle est définie : chaque route protégée exige l'en-tête X-API-Key égal à
      cette valeur, sinon 401.

Ce n'est pas un système d'identité complet (pas de rôles, pas de rotation) : c'est
le minimum pour ne pas exposer la table de correspondance et les appels d'outils
à n'importe qui dès que l'API quitte localhost.
"""

import hmac
import os

from fastapi import Header, HTTPException


def exiger_cle_api(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    cle = os.environ.get("HIDEME_API_KEY", "").strip()
    if not cle:
        return None
    fournie = (x_api_key or "").strip()
    if not hmac.compare_digest(fournie.encode("utf-8"), cle.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Clé API invalide ou absente (en-tête X-API-Key).")
    return None
