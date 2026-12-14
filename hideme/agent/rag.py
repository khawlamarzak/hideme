"""
RAG de la Banque Atlas : la base documentaire interne, interrogée par l'agent.

Le besoin : l'agent doit répondre avec les vraies règles de la banque (frais, délais, procédures), pas avec ce
que le modèle externe croit savoir. Ces documents restent dans l'entreprise. Le modèle externe ne reçoit que
les passages retrouvés, après passage par le bouclier (un document peut contenir un nom ou un téléphone).

Comment ça marche :
    1. indexation : chaque fichier de data/docs_banque/*.md est découpé en passages (un par sous-titre « ## »).
       Chaque passage reçoit un vecteur (embedding) calculé LOCALEMENT par un petit modèle multilingue.
    2. recherche : la question reçoit un vecteur de la même façon ; on garde les passages les plus proches
       (similarité cosinus), complétés par un score de mots-clés pour le darija et l'arabizi que le modèle
       d'embedding connaît mal.
    3. sans torch (Mac Intel + Python 3.13), on retombe sur les mots-clés seuls : la démo tourne quand même.

Modèle d'embedding : intfloat/multilingual-e5-small (118 M de paramètres, 100 langues dont l'arabe et le
français). Il tourne sur CPU, dans le conteneur Docker, et ne contacte aucun service externe.
"""

import re
import threading
import time
from pathlib import Path

DOSSIER_DOCS = Path(__file__).resolve().parents[2] / "data" / "docs_banque"
MODELE_EMBEDDING = "intfloat/multilingual-e5-small"

_RE_MOT = re.compile(r"[^\W_]{2,}", re.UNICODE)
_SYNONYMES = {  # darija / arabizi -> mots des documents (le modèle d'embedding connaît mal l'arabizi)
    "lfrais": "frais", "frais": "frais", "taman": "frais", "prix": "frais", "cout": "frais", "رسوم": "frais",
    "plafond": "plafond", "limite": "plafond", "sqf": "plafond", "سقف": "plafond",
    "s7ab": "retrait", "sahb": "retrait", "retirer": "retrait", "سحب": "retrait", "gab": "gab", "guichet": "guichet",
    "virement": "virement", "tahwil": "virement", "تحويل": "virement", "wsel": "virement", "wslch": "virement",
    "tsar9at": "vol", "tsrqat": "vol", "sr9at": "vol", "سرقت": "vol", "dha3t": "perte", "dha3": "perte", "ضاعت": "perte",
    "bloquer": "opposition", "bloqer": "opposition", "bloquiha": "opposition", "opposition": "opposition",
    "mot": "mot", "passe": "passe", "password": "passe", "code": "passe", "nsit": "oublié", "oublie": "oublié",
    "appli": "application", "application": "application", "تطبيق": "application",
    "wa9t": "horaires", "wqt": "horaires", "horaire": "horaires", "horaires": "horaires", "أوقات": "horaires",
    "wkala": "agence", "agence": "agence", "lagence": "agence", "وكالة": "agence", "rdv": "rendez-vous", "maw3id": "rendez-vous",
    "chikaya": "réclamation", "reclamation": "réclamation", "réclamation": "réclamation", "شكاية": "réclamation",
    "chéquier": "chéquier", "chequier": "chéquier", "cheque": "chèque", "chèque": "chèque", "شيك": "chèque",
    "compte": "compte", "lcompte": "compte", "7sab": "compte", "حساب": "compte", "ouvrir": "ouverture", "n7el": "ouverture",
    "devises": "devises", "euro": "devises", "change": "change", "numéro": "numéro", "numero": "numéro", "nmra": "numéro",
    "téléphone": "téléphone", "telephone": "téléphone", "tele": "téléphone", "rqm": "numéro",
    "carte": "carte", "lcarte": "carte", "visa": "visa", "gold": "gold", "classic": "classic",
    "prélèvement": "prélèvement", "prelevement": "prélèvement", "conteste": "contesté", "rembourse": "rembourse",
}


_VIDES = set("""de du des le la les l un une et ou à a au aux en dans sur pour par avec sans est sont il elle on
nous vous ils je tu me te se ce ces cette cet son sa ses mon ma mes ton ta tes que qui quoi dont où ne pas plus
ما هي هو هل في من على عن إلى الى و أو ان أن dyal dyali li had hadi f fi b l w o ou wach chno ch7al bghit 3afak
svp quel quelle quels quelles est-ce comment combien""".split())


def _mots(texte):
    out = set()
    for m in _RE_MOT.findall(texte.lower()):
        m = _SYNONYMES.get(m, m)
        if m not in _VIDES:
            out.add(m)
    return out


class BaseDocumentaire:
    def __init__(self, dossier=DOSSIER_DOCS, embeddings=True):
        self.passages = []  # {"source", "titre", "section", "texte", "mots"}
        self.modele = None
        self.vecteurs = None
        self.temps_chargement = 0.0
        self._verrou = threading.Lock()   # le modèle d'embedding ne sert qu'une requête à la fois
        self._charger(Path(dossier))
        if embeddings:
            self._charger_embeddings()

    # -- indexation ------------------------------------------------------------------------------

    def _charger(self, dossier):
        for chemin in sorted(dossier.glob("*.md")):
            texte = chemin.read_text(encoding="utf-8")
            titre = chemin.stem.replace("_", " ")
            section = ""
            for bloc in re.split(r"\n(?=#)", texte):
                bloc = bloc.strip()
                if not bloc:
                    continue
                if bloc.startswith("# "):
                    titre = bloc.splitlines()[0][2:].strip()
                    corps = "\n".join(bloc.splitlines()[1:]).strip()
                    if not corps:
                        continue
                elif bloc.startswith("## "):
                    section = bloc.splitlines()[0][3:].strip()
                    corps = "\n".join(bloc.splitlines()[1:]).strip()
                else:
                    corps = bloc
                if corps:
                    self.passages.append({"source": chemin.name, "titre": titre, "section": section, "texte": corps,
                                          "mots": _mots(titre + " " + section + " " + corps)})

    def _idf(self):
        """Poids de chaque mot : rare dans les documents = discriminant (log N / df)."""
        import math
        if not hasattr(self, "_poids"):
            n = len(self.passages)
            df = {}
            for p in self.passages:
                for m in p["mots"]:
                    df[m] = df.get(m, 0) + 1
            self._poids = {m: math.log((n + 1) / (d + 0.5)) for m, d in df.items()}
        return self._poids

    def _charger_embeddings(self):
        try:
            t0 = time.time()
            from sentence_transformers import SentenceTransformer
            self.modele = SentenceTransformer(MODELE_EMBEDDING)
            textes = ["passage: " + p["section"] + ". " + p["texte"] for p in self.passages]
            self.vecteurs = self.modele.encode(textes, normalize_embeddings=True)
            self.temps_chargement = time.time() - t0
        except Exception as e:  # pas de torch / sentence-transformers : mots-clés seuls
            self.modele, self.vecteurs = None, None
            self.erreur = str(e)[:120]

    @property
    def backend(self):
        return f"embeddings {MODELE_EMBEDDING} + mots-clés" if self.modele is not None else "mots-clés seuls (sans torch)"

    # -- recherche -------------------------------------------------------------------------------

    def chercher(self, question, k=3):
        """Renvoie les k meilleurs passages : [{"source", "section", "texte", "score"}]."""
        mots_q = _mots(question)
        poids = self._idf()
        total = sum(poids.get(m, 0.0) for m in mots_q) or 1.0
        scores_mots = [sum(poids[m] for m in mots_q & p["mots"]) / total for p in self.passages]
        if self.modele is not None:
            with self._verrou:
                vq = self.modele.encode(["query: " + question], normalize_embeddings=True)[0]
            cos = self.vecteurs @ vq
            # cosinus (0.7-0.9 sur e5) ramené vers 0-1, plus un bonus mots-clés pour le darija
            scores = [float((c - 0.6) / 0.3) * 0.8 + 0.2 * min(m, 1.0) for c, m in zip(cos, scores_mots)]
        else:
            scores = [min(m, 1.0) for m in scores_mots]
        ordre = sorted(range(len(self.passages)), key=lambda i: -scores[i])[:k]
        out = []
        for i in ordre:
            if scores[i] <= 0.05:
                continue
            p = self.passages[i]
            out.append({"source": p["source"], "section": p["section"], "texte": p["texte"], "score": round(scores[i], 2)})
        return out


_BASE = None
_VERROU_BASE = threading.Lock()
_FIL = threading.local()   # derniers résultats du fil courant : deux requêtes simultanées ne se mélangent pas


def base():
    global _BASE
    with _VERROU_BASE:
        if _BASE is None:
            _BASE = BaseDocumentaire()
    return _BASE


def rechercher(question, k=3):
    _FIL.derniers = base().chercher(question, k)
    return _FIL.derniers


def derniers_resultats():
    """Les passages rendus par le dernier appel à rechercher() dans ce fil (pour la trace de la démo)."""
    return getattr(_FIL, "derniers", [])
