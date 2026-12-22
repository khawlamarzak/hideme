"""
Outils simulés de la Banque Atlas (état en mémoire uniquement, données fictives).

Les outils reçoivent les VRAIES valeurs : c'est la passerelle qui restaure les
arguments juste avant l'appel. Ils renvoient du JSON (texte) que la passerelle
masque avant de le rendre au modèle.
"""

import json
import re
from pathlib import Path

from hideme.plateforme.config import DATA

_RE_TEL = re.compile(r"^(?:\+212|0)[5-7]\d{8}$")


class BanqueAtlas:
    def __init__(self, chemin=None):
        self.chemin = Path(chemin) if chemin else DATA / "banque_atlas_clients.json"
        self.reinitialiser()

    # ------------------------------------------------------------------ #
    def reinitialiser(self) -> str:
        data = json.loads(self.chemin.read_text(encoding="utf-8"))
        self.clients = {c["cin"].upper(): dict(c) for c in data["clients"]}
        self.reclamations: list[dict] = []
        return json.dumps({"ok": True, "message": "Banque Atlas réinitialisée",
                           "clients": len(self.clients)}, ensure_ascii=False)

    def _trouver(self, cin: str):
        if not isinstance(cin, str) or not cin.strip():
            return None
        return self.clients.get(cin.strip().upper())

    def _erreur(self, message: str) -> str:
        return json.dumps({"ok": False, "erreur": message}, ensure_ascii=False)

    # ------------------------------------------------------------------ #
    def consulter_solde(self, cin: str) -> str:
        c = self._trouver(cin)
        if c is None:
            return self._erreur("CIN inconnue")
        return json.dumps({
            "ok": True, "client": c["nom"], "cin": c["cin"], "solde": c["solde"],
            "devise": c["devise"], "rib": c["rib"], "telephone": c["telephone"],
        }, ensure_ascii=False)

    def changer_telephone(self, cin: str, nouveau_telephone: str) -> str:
        c = self._trouver(cin)
        if c is None:
            return self._erreur("CIN inconnue")
        tel = re.sub(r"[\s.\-]", "", str(nouveau_telephone))
        if not _RE_TEL.match(tel):
            return self._erreur("numéro de téléphone invalide")
        c["telephone"] = tel
        return json.dumps({
            "ok": True, "client": c["nom"], "cin": c["cin"], "telephone": tel,
            "message": f"Le numéro de téléphone du client {c['nom']} (CIN {c['cin']}) a été changé en {tel}.",
        }, ensure_ascii=False)

    def ouvrir_reclamation(self, cin: str, sujet: str) -> str:
        c = self._trouver(cin)
        if c is None:
            return self._erreur("CIN inconnue")
        ticket = f"REC-{len(self.reclamations) + 1:04d}"
        self.reclamations.append({"ticket": ticket, "cin": c["cin"], "sujet": sujet})
        return json.dumps({
            "ok": True, "ticket": ticket, "client": c["nom"], "cin": c["cin"], "sujet": sujet,
            "message": f"Réclamation {ticket} ouverte pour {c['nom']} (CIN {c['cin']}). Sujet : {sujet}.",
        }, ensure_ascii=False)


# Schéma des outils montré au modèle (aucune donnée personnelle dedans).
SCHEMA_OUTILS = [
    {"nom": "consulter_solde",
     "description": "Consulter le solde du compte d'un client à partir de sa CIN.",
     "parametres": {"cin": "string (CIN du client)"}},
    {"nom": "changer_telephone",
     "description": "Changer le numéro de téléphone d'un client identifié par sa CIN.",
     "parametres": {"cin": "string (CIN du client)", "nouveau_telephone": "string (nouveau numéro)"}},
    {"nom": "ouvrir_reclamation",
     "description": "Ouvrir une réclamation pour un client identifié par sa CIN.",
     "parametres": {"cin": "string (CIN du client)", "sujet": "string (objet de la réclamation)"}},
]
