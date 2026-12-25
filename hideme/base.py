"""
Base de données de HIDEme (SQLite) : garde ce qui a été écrit, la table de correspondance, et les avis humains
qui servent à évaluer le bouclier.

    conversations     une par conversation du guichet ou par table de l'atelier
    echanges          un message, ce que le modèle externe a reçu, la réponse, la durée
    correspondances   la table de correspondance : étiquette -> vraie valeur, et d'où elle vient
    detections        quelles étiquettes sont dans quel message, avec l'avis humain (« correct » ou « faux »)
    oublis            les données que le bouclier a ratées, signalées par un humain

Une base qui contient la table de correspondance contient tout ce que le bouclier protège. Donc :
    - les textes et les valeurs sont chiffrés (Fernet : AES-128-CBC + HMAC). Le fichier seul est illisible ;
    - la clé vient de HIDEME_CLE_BASE, sinon d'un fichier créé à côté de la base, lisible par son propriétaire
      seulement. Une clé posée à côté de la base protège une copie de la base, pas un vol du dossier entier ;
    - un secret (PIN, CVV, mot de passe) n'est JAMAIS enregistré ; d'une carte, seuls les 4 derniers chiffres ;
    - l'identifiant de session n'est pas gardé, seulement son empreinte : la base ne permet pas de reprendre une conversation ;
    - tout s'efface après `jours` jours, ou à la demande.
Restent en clair : dates, types de données, durées, avis. C'est ce qui permet de compter sans rien déchiffrer.
"""

import math
import os
import re
import sqlite3
import statistics
import threading
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY, empreinte TEXT NOT NULL, source TEXT NOT NULL, role TEXT,
    cree TEXT NOT NULL, dernier TEXT NOT NULL, UNIQUE (source, empreinte));
CREATE TABLE IF NOT EXISTS echanges (
    id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    t TEXT NOT NULL, texte_masque BLOB NOT NULL, reponse_masquee BLOB, modele TEXT, version TEXT,
    couche3 INTEGER NOT NULL, ms INTEGER, fuites INTEGER NOT NULL DEFAULT 0, refus INTEGER NOT NULL DEFAULT 0,
    verifie INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS correspondances (
    conversation INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    etiquette TEXT NOT NULL, type TEXT NOT NULL, valeur BLOB, origine TEXT NOT NULL, t TEXT NOT NULL,
    PRIMARY KEY (conversation, etiquette));
CREATE TABLE IF NOT EXISTS detections (
    echange INTEGER NOT NULL REFERENCES echanges(id) ON DELETE CASCADE,
    etiquette TEXT NOT NULL, type TEXT NOT NULL, avis TEXT, PRIMARY KEY (echange, etiquette));
CREATE TABLE IF NOT EXISTS oublis (
    id INTEGER PRIMARY KEY, echange INTEGER NOT NULL REFERENCES echanges(id) ON DELETE CASCADE,
    type TEXT NOT NULL, valeur BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS i_echanges_conv ON echanges(conversation);
"""
MASQUE = "••••"
RE_ETIQUETTE = re.compile(r"\[([A-Z]+)_\d+\]")
JAMAIS_ENREGISTRE = "(jamais enregistré)"


def _maintenant():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def intervalle(k, n):
    """Intervalle de Wilson à 95 % : ce que k réussites sur n permettent vraiment d'affirmer. None si n = 0."""
    if not n:
        return None
    z, p = 1.96, k / n
    centre, marge = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((centre - marge) / (1 + z * z / n), 4), round(min(1.0, (centre + marge) / (1 + z * z / n)), 4)]


def _taux(k, n):
    return {"valeur": round(k / n, 4) if n else None, "k": k, "n": n, "intervalle": intervalle(k, n)}


class Base:
    def __init__(self, chemin, cle="", jours=30):
        from cryptography.fernet import Fernet
        self.chemin, self.jours = Path(chemin), jours
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        self._coffre = Fernet(cle.encode() if cle else self._cle_locale(Fernet))
        self._verrou = threading.RLock()
        if not self.chemin.exists():
            os.close(os.open(self.chemin, os.O_CREAT | os.O_WRONLY, 0o600))
        self._bd = sqlite3.connect(self.chemin, check_same_thread=False)
        self._bd.row_factory = sqlite3.Row
        self._bd.execute("PRAGMA foreign_keys = ON")
        self._bd.execute("PRAGMA secure_delete = ON")     # une ligne effacée est écrasée, pas seulement oubliée
        self._bd.executescript(SCHEMA)
        self.purger()

    def _cle_locale(self, fernet):
        f = self.chemin.with_suffix(".cle")
        if not f.exists():
            with os.fdopen(os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as sortie:
                sortie.write(fernet.generate_key())
        return f.read_bytes().strip()

    def fermer(self):
        with self._verrou:
            self._bd.close()

    def _chiffrer(self, texte):
        return None if texte is None else self._coffre.encrypt(str(texte).encode())

    def _lire(self, blob):
        from cryptography.fernet import InvalidToken
        if blob is None:
            return None
        try:
            return self._coffre.decrypt(blob).decode()
        except InvalidToken:
            return "(illisible : la clé de la base a changé)"

    # -- écriture -----------------------------------------------------------------------------------

    @staticmethod
    def _a_garder(type_, valeur):
        if type_ == "SECRET":
            return None
        if type_ == "CARTE":
            return f"{MASQUE} {re.sub(r'[^0-9]', '', valeur)[-4:]}"
        return valeur

    def enregistrer(self, source, empreinte, texte_masque, table, origines=None, reponse_masquee=None, role=None,
                    modele=None, version=None, couche3=False, ms=None, fuites=0, refus=0):
        """Un message et l'état de sa table. `origines` : étiquette -> d'où vient la valeur (défaut : « client »).
        Le texte d'origine n'est pas gardé à part : il se relit en remettant les valeurs dans le texte masqué."""
        t, origines = _maintenant(), origines or {}
        with self._verrou, self._bd as bd:
            bd.execute("INSERT INTO conversations (empreinte, source, role, cree, dernier) VALUES (?,?,?,?,?) "
                       "ON CONFLICT (source, empreinte) DO UPDATE SET dernier = excluded.dernier", (empreinte, source, role, t, t))
            conv = bd.execute("SELECT id FROM conversations WHERE source=? AND empreinte=?", (source, empreinte)).fetchone()[0]
            ident = bd.execute(
                "INSERT INTO echanges (conversation, t, texte_masque, reponse_masquee, modele, version, couche3, ms, fuites, refus) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)", (conv, t, self._chiffrer(texte_masque), self._chiffrer(reponse_masquee), modele,
                                               version, int(couche3), ms, fuites, refus)).lastrowid
            for etiquette, valeur in table.items():
                type_ = etiquette[1:etiquette.rindex("_")]
                bd.execute("INSERT OR IGNORE INTO correspondances VALUES (?,?,?,?,?,?)",
                           (conv, etiquette, type_, self._chiffrer(self._a_garder(type_, valeur)), origines.get(etiquette, "client"), t))
            for m in RE_ETIQUETTE.finditer(texte_masque):
                if m.group(0) in table:
                    bd.execute("INSERT OR IGNORE INTO detections (echange, etiquette, type) VALUES (?,?,?)", (ident, m.group(0), m.group(1)))
        return ident

    def evaluer(self, ident, faux=(), oublis=()):
        """L'avis d'un humain sur un message : quelles étiquettes sont des fausses alertes, et ce qui a été raté.
        Tout le reste est jugé correct. Remplace l'avis précédent. Renvoie False si le message n'existe pas."""
        with self._verrou, self._bd as bd:
            if not bd.execute("SELECT 1 FROM echanges WHERE id=?", (ident,)).fetchone():
                return False
            bd.execute("UPDATE detections SET avis='correct' WHERE echange=?", (ident,))
            for etiquette in faux:
                bd.execute("UPDATE detections SET avis='faux' WHERE echange=? AND etiquette=?", (ident, etiquette))
            bd.execute("DELETE FROM oublis WHERE echange=?", (ident,))
            for type_, valeur in oublis:
                bd.execute("INSERT INTO oublis (echange, type, valeur) VALUES (?,?,?)", (ident, type_, self._chiffrer(valeur)))
            bd.execute("UPDATE echanges SET verifie=1 WHERE id=?", (ident,))
        return True

    def supprimer(self, conversation=None):
        """Efface une conversation entière (messages, table, avis), ou toute la base si `conversation` est None."""
        with self._verrou, self._bd as bd:
            if conversation is None:
                return bd.execute("DELETE FROM conversations").rowcount
            return bd.execute("DELETE FROM conversations WHERE id=?", (conversation,)).rowcount

    def purger(self):
        if self.jours > 0:
            limite = (datetime.now(timezone.utc) - timedelta(days=self.jours)).isoformat(timespec="seconds")
            with self._verrou, self._bd as bd:
                bd.execute("DELETE FROM conversations WHERE dernier < ?", (limite,))

    # -- lecture ------------------------------------------------------------------------------------

    def _table(self, conversation):
        return {r["etiquette"]: {"etiquette": r["etiquette"], "type": r["type"], "origine": r["origine"], "t": r["t"],
                                 "valeur": self._lire(r["valeur"]) if r["valeur"] is not None else JAMAIS_ENREGISTRE}
                for r in self._bd.execute("SELECT * FROM correspondances WHERE conversation=? ORDER BY rowid", (conversation,))}

    @staticmethod
    def _restaurer(texte, table):
        def rendre(m):
            ligne = table.get(m.group(0))
            if ligne is None:
                return m.group(0)
            return MASQUE if ligne["valeur"] == JAMAIS_ENREGISTRE else ligne["valeur"]
        return RE_ETIQUETTE.sub(rendre, texte)

    def _ligne(self, r, table, valeurs):
        masque = self._lire(r["texte_masque"])
        return {"id": r["id"], "conversation": r["conversation"], "t": r["t"], "source": r["source"], "role": r["role"],
                "couche3": bool(r["couche3"]), "ms": r["ms"], "fuites": r["fuites"], "refus": r["refus"], "verifie": bool(r["verifie"]),
                "texte_masque": masque, "texte": self._restaurer(masque, table) if valeurs else None}

    def lister(self, valeurs=True, filtre="tous", cherche="", page=1, taille=20):
        """Les messages, du plus récent au plus ancien. Les textes sont chiffrés : la recherche les déchiffre un par un,
        ce qui suffit pour une base de démonstration (quelques milliers de messages)."""
        ou = {"a_verifier": "WHERE e.verifie=0", "verifies": "WHERE e.verifie=1"}.get(filtre, "")
        with self._verrou:
            lignes = self._bd.execute("SELECT e.*, c.source, c.role FROM echanges e JOIN conversations c ON c.id=e.conversation "
                                      f"{ou} ORDER BY e.id DESC").fetchall()
            tables, sortie, cherche = {}, [], cherche.casefold().strip()
            debut = (page - 1) * taille
            if not cherche:
                total, lignes = len(lignes), lignes[debut:debut + taille]
            for r in lignes:
                if r["conversation"] not in tables:
                    tables[r["conversation"]] = self._table(r["conversation"]) if valeurs else {}
                x = self._ligne(r, tables[r["conversation"]], valeurs)
                if cherche and cherche not in (x["texte"] or x["texte_masque"]).casefold() and cherche not in x["texte_masque"].casefold():
                    continue
                sortie.append(x)
            if cherche:
                total, sortie = len(sortie), sortie[debut:debut + taille]
            for x in sortie:
                x["types"] = dict(Counter(d["type"] for d in self._bd.execute("SELECT type FROM detections WHERE echange=?", (x["id"],))))
                x["nb_faux"] = self._bd.execute("SELECT COUNT(*) FROM detections WHERE echange=? AND avis='faux'", (x["id"],)).fetchone()[0]
                x["nb_oublis"] = self._bd.execute("SELECT COUNT(*) FROM oublis WHERE echange=?", (x["id"],)).fetchone()[0]
            return {"total": total, "page": page, "taille": taille, "lignes": sortie}

    def detail(self, ident, valeurs=True):
        with self._verrou:
            r = self._bd.execute("SELECT e.*, c.source, c.role FROM echanges e JOIN conversations c ON c.id=e.conversation WHERE e.id=?",
                                 (ident,)).fetchone()
            if r is None:
                return None
            table = self._table(r["conversation"])
            x = self._ligne(r, table, valeurs)
            reponse = self._lire(r["reponse_masquee"])
            x.update(modele=r["modele"], version=r["version"], reponse_masquee=reponse,
                     detections=[{"etiquette": d["etiquette"], "type": d["type"], "avis": d["avis"],
                                  **({"valeur": table[d["etiquette"]]["valeur"]} if valeurs and d["etiquette"] in table else {})}
                                 for d in self._bd.execute("SELECT * FROM detections WHERE echange=? ORDER BY rowid", (ident,))],
                     oublis=[{"type": o["type"], "valeur": self._lire(o["valeur"])}
                             for o in self._bd.execute("SELECT * FROM oublis WHERE echange=? ORDER BY id", (ident,))],
                     table=[dict(l) if valeurs else {k: v for k, v in l.items() if k != "valeur"} for l in table.values()])
            return x

    def texte_masque(self, ident):
        with self._verrou:
            r = self._bd.execute("SELECT texte_masque FROM echanges WHERE id=?", (ident,)).fetchone()
            return self._lire(r[0]) if r else None

    def evaluation(self, jours=0, couche3=None):
        """Les mesures. Rappel et précision ne portent que sur les messages relus par un humain : sans relecture, rien
        ne permet de savoir ce que le bouclier a raté. Aucun déchiffrement ici."""
        ou, args = ["1=1"], []
        if jours:
            ou.append("t >= ?")
            args.append((datetime.now(timezone.utc) - timedelta(days=jours)).isoformat(timespec="seconds"))
        if couche3 is not None:
            ou.append("couche3 = ?")
            args.append(int(couche3))
        ou = " AND ".join(ou)
        with self._verrou:
            ech = self._bd.execute(f"SELECT id, t, ms, fuites, verifie, couche3 FROM echanges WHERE {ou} ORDER BY id", args).fetchall()
            det = self._bd.execute(f"SELECT echange, type, avis FROM detections WHERE echange IN (SELECT id FROM echanges WHERE {ou})", args).fetchall()
            oub = self._bd.execute(f"SELECT echange, type FROM oublis WHERE echange IN (SELECT id FROM echanges WHERE {ou})", args).fetchall()
            nb_table = self._bd.execute("SELECT COUNT(*) FROM correspondances").fetchone()[0]
        verifies = {e["id"] for e in ech if e["verifie"]}
        types, masquees = defaultdict(lambda: {"correct": 0, "faux": 0, "oubli": 0}), Counter()
        par_echange = Counter()
        for d in det:
            masquees[d["type"]] += 1
            par_echange[d["echange"]] += 1
            if d["echange"] in verifies:
                types[d["type"]]["faux" if d["avis"] == "faux" else "correct"] += 1
        for o in oub:
            types[o["type"]]["oubli"] += 1
        vp, fp, fn = (sum(x[k] for x in types.values()) for k in ("correct", "faux", "oubli"))
        durees = sorted(e["ms"] for e in ech if e["ms"] is not None)
        avec_oubli = {o["echange"] for o in oub}
        return {
            "messages": len(ech), "verifies": len(verifies), "a_verifier": len(ech) - len(verifies),
            "sans_couche3": sum(1 for e in ech if not e["couche3"]),
            "donnees_masquees": sum(masquees.values()), "masquees_par_type": dict(masquees), "valeurs_en_base": nb_table,
            "correct": vp, "faux": fp, "oublis": fn,
            "rappel": _taux(vp, vp + fn), "precision": _taux(vp, vp + fp),
            "f1": round(2 * vp / (2 * vp + fp + fn), 4) if vp + fp + fn else None,
            "messages_sans_oubli": _taux(len(verifies - avec_oubli), len(verifies)),
            "fuites_automatiques": sum(e["fuites"] for e in ech),
            "par_type": {t: {**x, "rappel": _taux(x["correct"], x["correct"] + x["oubli"]),
                             "precision": _taux(x["correct"], x["correct"] + x["faux"])} for t, x in types.items()},
            "duree_mediane_ms": round(statistics.median(durees)) if durees else None,
            "duree_p95_ms": durees[min(len(durees) - 1, int(len(durees) * 0.95))] if durees else None,
            "activite": [[e["t"], par_echange[e["id"]]] for e in ech],
        }
