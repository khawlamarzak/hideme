"""
Registre des accords (règle R9) : qui a demandé quoi, ce que le client a répondu, ce qui est sorti de la banque.

Deux propriétés.

1. Aucune valeur. Une ligne dit « une ADRESSE est partie vers livraison-express, dans le paramètre adresse, pour
   livrer le chéquier ». Elle ne dit pas quelle adresse. Les champs permis sont listés dans CHAMPS : un champ
   inconnu est refusé, pour qu'une valeur ne puisse pas entrer par mégarde. La conversation est désignée par une
   empreinte, pas par son identifiant.

2. Chaîné. Chaque ligne porte l'empreinte de la ligne d'avant (`precedent`) et la sienne (`empreinte`, un SHA-256
   de tout le reste). Modifier ou retirer une ligne au milieu casse la chaîne : `verifier()` dit à quelle ligne.

Ce que la chaîne ne prouve pas, à dire clairement. Quelqu'un qui peut écrire dans le fichier peut tout réécrire
depuis le début et recalculer les empreintes : il n'y a pas de clé. La parade est de garder l'empreinte de tête
ailleurs. C'est ce que fait le reçu remis au client (`POST /agent/recu`) : il porte l'empreinte de tête du moment.
Réécrire ce qui précède contredirait un reçu déjà remis. Et couper la fin du fichier pendant que le service est
arrêté ne se voit pas non plus sans cette empreinte gardée ailleurs.

Le fichier est du JSON, une ligne par événement (JSONL), à côté de la base. Sans fichier, le registre vit en
mémoire : c'est le cas des tests.
"""

import hashlib
import json
import threading
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ORIGINE = "0" * 64   # « precedent » de la première ligne

EVENEMENTS = ("demande", "accord", "refus", "annulation", "sortie", "action")
# Tout ce qu'une ligne peut contenir, en plus de n, t, precedent, empreinte. Rien ici ne peut porter une valeur
# de client : des noms d'outils et de paramètres, des types, une phrase du contrat, des empreintes.
CHAMPS = ("session", "role", "demande", "appel", "serveur", "confiance", "outil", "effet", "parametre", "type",
          "finalite", "donnees", "refusees")
_CHAMPS_DONNEE = ("parametre", "type", "finalite")


def _empreinte(ligne):
    brut = json.dumps({k: v for k, v in ligne.items() if k != "empreinte"}, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def _simple(valeur):
    return valeur is None or isinstance(valeur, (str, int, bool))


class Registre:
    def __init__(self, chemin=None):
        self.chemin = Path(chemin) if chemin else None
        self._verrou = threading.RLock()
        self._memoire = []           # utilisé seulement sans fichier
        self._n, self._tete = 0, ORIGINE
        if self.chemin is not None:
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            # Aucune valeur dedans, mais qui a consenti à quoi et quand : lisible par le service seulement,
            # comme la base. Le fichier est créé ici pour que ses droits soient posés avant la première ligne.
            self.chemin.touch(mode=0o600, exist_ok=True)
            try:
                self.chemin.chmod(0o600)
            except OSError:
                pass
            lignes = self._lire_fichier()
            if lignes:   # on reprend la chaîne là où le fichier s'arrête, sans le corriger
                self._n = len(lignes)
                self._tete = str(lignes[-1].get("empreinte") or ORIGINE)

    @property
    def taille(self):
        return self._n

    # -- écrire -----------------------------------------------------------------------------------------

    def ajouter(self, evenement, **champs):
        """Ajoute une ligne à la fin. Renvoie la ligne écrite. Refuse un événement ou un champ inconnu."""
        if evenement not in EVENEMENTS:
            raise ValueError(f"événement inconnu : {evenement}")
        ligne = {"evenement": evenement}
        for cle, valeur in champs.items():
            if cle not in CHAMPS:
                raise ValueError(f"champ refusé dans le registre : {cle}")
            if cle == "donnees":
                valeur = [{k: d.get(k) for k in _CHAMPS_DONNEE} for d in valeur or []]
                if not all(_simple(v) for d in valeur for v in d.values()):
                    raise ValueError("le registre ne garde que des noms, des types et la finalité du contrat")
            elif not _simple(valeur):
                raise ValueError(f"champ refusé dans le registre : {cle}")
            if valeur is not None:
                ligne[cle] = valeur
        with self._verrou:
            ligne["n"] = self._n + 1
            ligne["t"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            ligne["precedent"] = self._tete
            ligne["empreinte"] = _empreinte(ligne)
            if self.chemin is not None:
                with self.chemin.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(ligne, ensure_ascii=False, sort_keys=True) + "\n")
            else:
                self._memoire.append(ligne)
            self._n, self._tete = ligne["n"], ligne["empreinte"]
        return ligne

    # -- lire -------------------------------------------------------------------------------------------

    def _lire_fichier(self):
        if not self.chemin.exists():
            return []
        lignes = []
        for brut in self.chemin.read_text(encoding="utf-8").splitlines():
            if not brut.strip():
                continue
            try:
                ligne = json.loads(brut)
            except ValueError:
                ligne = {"illisible": True}
            lignes.append(ligne if isinstance(ligne, dict) else {"illisible": True})
        return lignes

    def lignes(self):
        """Toutes les lignes, telles qu'elles sont gardées aujourd'hui (relues dans le fichier s'il y en a un)."""
        with self._verrou:
            return self._lire_fichier() if self.chemin is not None else [dict(l) for l in self._memoire]

    def lire(self, session=None, limite=None):
        lignes = [l for l in self.lignes() if session is None or l.get("session") == session]
        return lignes[-limite:] if limite else lignes

    def verifier(self):
        """Recalcule toute la chaîne. Renvoie {"ok", "lignes", "rupture", "tete"} ; `rupture` est le numéro de la
        première ligne qui ne tient pas (modifiée, retirée, ou ajoutée sans suivre la chaîne)."""
        with self._verrou:   # la lecture et la tête attendue sont prises au même instant
            lignes = self.lignes()
            attendu, tete = self._n, self._tete
        precedent, rupture = ORIGINE, None
        for i, ligne in enumerate(lignes, start=1):
            if (ligne.get("illisible") or ligne.get("n") != i or ligne.get("precedent") != precedent
                    or ligne.get("empreinte") != _empreinte(ligne)):
                rupture = i
                break
            precedent = ligne["empreinte"]
        if rupture is None and (len(lignes) != attendu or precedent != tete):
            rupture = min(len(lignes), attendu) + 1    # la fin a été coupée, ou écrite par quelqu'un d'autre
        return {"ok": rupture is None, "lignes": len(lignes), "rupture": rupture, "tete": tete}

    def resume(self, limite=20):
        """Pour l'interface et GET /registre : l'état de la chaîne, les comptes, les dernières lignes."""
        with self._verrou:
            lignes = self.lignes()
            etat = self.verifier()
        return dict(etat, fichier=self.chemin.name if self.chemin is not None else None,
                    par_evenement=dict(Counter(str(l.get("evenement")) for l in lignes)),
                    dernieres=lignes[-limite:][::-1])
