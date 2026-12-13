"""
API du bouclier HIDEme (FastAPI).

Routes :
    GET  /            page de démo : un message -> texte masqué + table -> restauration
    GET  /sante       état du service, version du bouclier, modèles NER chargés
    POST /masquer     {"texte": "..."}                  -> {"id", "texte_masque", "table", "entites", "version"}
    POST /agent       {"texte", "session", "ner": true|false} -> réponse de l'agent + trace complète (page : GET /)
    GET  /bouclier    page du bouclier seul (masquer / restaurer)
    POST /reinitialiser  banque de démo remise à zéro, sessions oubliées
    POST /restaurer   {"texte": "...", "id": "..."}      -> {"texte"}     (ou {"texte", "table"})

La table de correspondance ({"[NOM_1]": "Karim Alaoui", ...}) est gardée en mémoire côté serveur,
sous un identifiant. Le client (l'orchestrateur) ne reçoit que l'identifiant et le texte masqué, et
rappelle /restaurer avec l'identifiant. La table est aussi renvoyée dans la réponse de /masquer pour
la démo et le débogage ; en production, on la retire (HIDEME_RENVOYER_TABLE=0).

Configuration par variables d'environnement :
    HIDEME_NER=1|0              charger la couche 3 (demande torch + transformers). Défaut : 1 si torch est importable.
    HIDEME_NER_MODELE           modèle Hugging Face (défaut : Davlan/xlm-roberta-base-ner-hrl)
    HIDEME_NER_MODELE2          second modèle, en union (optionnel, ex. Oelbourki/ner-DarijaBERT-arabizi)
    HIDEME_NER_SEUIL            seuil de confiance du NER (défaut 0.5 ; plus bas = plus de rappel)
    HIDEME_NER_CASSE=1          relance aussi le NER sur une copie du texte à la casse normalisée
    HIDEME_RENVOYER_TABLE=1|0   renvoyer la table dans /masquer (défaut 1)

Lancer en local (sans NER si torch manque) :
    pip install fastapi "uvicorn[standard]"
    uvicorn hideme.api:app --reload
Lancer avec Docker (NER inclus) : voir Dockerfile.
"""

import os
import sys
import time
import uuid
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from hideme import bouclier  # noqa: E402

VERSION_BOUCLIER = "2.2"
app = FastAPI(title="HIDEme — bouclier de données personnelles", version="0.1")

NER = None
MODELES_NER = []
TABLES = {}          # id -> {"table": {...}, "t": heure de création}
DUREE_TABLE_S = 3600
AGENT = None         # orchestrateur LangGraph (chargé au démarrage ; modèle externe choisi par .env)
AGENT_ERREUR = None
SESSIONS = {}        # id -> {"etat": {...}, "t": ...}  conversations de l'agent (historique masqué + table)


def _charger_ner():
    global NER, MODELES_NER, VERSION_BOUCLIER
    voulu = os.environ.get("HIDEME_NER")
    if voulu is None:
        try:
            import torch  # noqa: F401
            voulu = "1"
        except ImportError:
            voulu = "0"
    if voulu != "1":
        return
    from hideme.detecteurs.ner import DetecteurNER, MODELE_PAR_DEFAUT
    seuil = float(os.environ.get("HIDEME_NER_SEUIL", "0.5"))
    noms = [os.environ.get("HIDEME_NER_MODELE", MODELE_PAR_DEFAUT)]
    if os.environ.get("HIDEME_NER_MODELE2"):
        noms.append(os.environ["HIDEME_NER_MODELE2"])
    detecteurs = []
    for nom in noms:
        d = DetecteurNER(nom, seuil=seuil, casse=os.environ.get("HIDEME_NER_CASSE", "0") == "1")
        print(f"[HIDEme] couche 3 chargée : {nom} en {d.temps_chargement:.1f} s", flush=True)
        detecteurs.append(d)
    NER = detecteurs if len(detecteurs) > 1 else detecteurs[0]
    MODELES_NER = noms
    VERSION_BOUCLIER = "3.2 (union + post-traitement)" if len(noms) > 1 else "3.2 (un modèle + post-traitement)"


AGENT_SANS_NER = None   # même modèle, même outils, bouclier sans couche 3 : pour montrer la différence en direct
RAG = None


def _charger_agent():
    global AGENT, AGENT_SANS_NER, AGENT_ERREUR, RAG
    from hideme.agent.orchestrateur import Agent
    from hideme.agent.llm import charger_llm, LLMFaux, decrire_llm
    from hideme.agent import rag
    try:
        llm = charger_llm()
    except Exception as e:  # clé absente, bibliothèque manquante, etc. : on garde une démo qui tourne
        AGENT_ERREUR = str(e)
        llm = LLMFaux()
    AGENT = Agent(llm=llm, ner=NER)
    AGENT_SANS_NER = Agent(llm=llm, ner=None) if NER is not None else AGENT
    RAG = rag.base()
    print(f"[HIDEme] base documentaire : {len(RAG.passages)} passages, {RAG.backend}", flush=True)
    print(f"[HIDEme] agent prêt, modèle externe : {decrire_llm(llm)}"
          + (f"  (repli hors ligne : {AGENT_ERREUR})" if AGENT_ERREUR else ""), flush=True)


@app.on_event("startup")
def demarrage():
    _charger_ner()
    _charger_agent()


class Message(BaseModel):
    texte: str


class Restauration(BaseModel):
    texte: str
    id: str | None = None
    table: dict[str, str] | None = None


class MessageAgent(BaseModel):
    texte: str
    session: str | None = None
    ner: bool | None = None   # False = bouclier sans couche 3 (pour la comparaison en direct) ; None = avec


def _nettoyer_tables():
    limite = time.time() - DUREE_TABLE_S
    for k in [k for k, v in TABLES.items() if v["t"] < limite]:
        del TABLES[k]


@app.get("/sante")
def sante():
    from hideme.agent.llm import decrire_llm
    return {"ok": True, "version_bouclier": VERSION_BOUCLIER, "ner": NER is not None,
            "modeles_ner": MODELES_NER, "tables_en_memoire": len(TABLES),
            "agent": decrire_llm(AGENT.llm) if AGENT else None, "agent_erreur": AGENT_ERREUR,
            "rag": {"passages": len(RAG.passages), "backend": RAG.backend} if RAG else None,
            "sessions_en_memoire": len(SESSIONS)}


@app.post("/agent")
def agent(m: MessageAgent):
    """Un tour de conversation avec l'agent : bouclier -> modèle externe -> passerelle d'outils -> bouclier.
    `session` permet de continuer la même conversation (même table, même historique masqué)."""
    if not m.texte.strip():
        raise HTTPException(400, "texte vide")
    if AGENT is None:
        raise HTTPException(503, "agent non chargé")
    limite = time.time() - DUREE_TABLE_S
    for k in [k for k, v in SESSIONS.items() if v["t"] < limite]:
        del SESSIONS[k]
    etat = SESSIONS[m.session]["etat"] if m.session and m.session in SESSIONS else None
    ident = m.session if etat is not None else uuid.uuid4().hex[:12]
    agent_choisi = AGENT_SANS_NER if m.ner is False else AGENT
    t0 = time.time()
    try:
        r = agent_choisi.repondre(m.texte, etat=etat)
    except Exception as e:
        raise HTTPException(502, f"le modèle externe a échoué : {e}")
    SESSIONS[ident] = {"etat": r["etat"], "t": time.time()}
    fuites = agent_choisi.fuites_vers_modele(r)
    reponse = {"session": ident, "reponse": r["reponse"], "texte_masque": r["texte_masque"],
               "reponse_masquee": r["reponse_masquee"], "trace": r["trace"], "modele": r["modele"],
               "couche3": agent_choisi is AGENT and NER is not None,
               "fuites_vers_modele": fuites, "ms": round((time.time() - t0) * 1000)}
    if os.environ.get("HIDEME_RENVOYER_TABLE", "1") == "1":
        reponse["table"] = r["table"]
    return reponse


@app.post("/masquer")
def masquer(m: Message):
    if not m.texte.strip():
        raise HTTPException(400, "texte vide")
    t0 = time.time()
    entites = bouclier.detecter(m.texte, NER)
    texte_masque, table = bouclier.masquer_avec(m.texte, entites)
    ident = uuid.uuid4().hex[:12]
    _nettoyer_tables()
    TABLES[ident] = {"table": table, "t": time.time()}
    reponse = {
        "id": ident,
        "texte_masque": texte_masque,
        "entites": [{"type": e["type"], "debut": e["debut"], "fin": e["fin"]} for e in entites],
        "version": VERSION_BOUCLIER,
        "ms": round((time.time() - t0) * 1000),
    }
    if os.environ.get("HIDEME_RENVOYER_TABLE", "1") == "1":
        reponse["table"] = table
    return reponse


@app.post("/restaurer")
def restaurer(r: Restauration):
    if r.table is not None:
        table = r.table
    elif r.id and r.id in TABLES:
        table = TABLES[r.id]["table"]
    else:
        raise HTTPException(404, "identifiant inconnu ou expiré ; fournis `id` ou `table`")
    return {"texte": bouclier.restaurer(r.texte, table)}


@app.post("/reinitialiser")
def reinitialiser():
    """Remet la banque de démonstration à son état de départ (cartes actives, aucun ticket) et oublie les sessions."""
    from hideme.agent import outils
    outils.reinitialiser()
    SESSIONS.clear()
    return {"ok": True}


STATIQUE = Path(__file__).resolve().parent / "static"


@app.get("/", response_class=HTMLResponse)
def accueil():
    return (STATIQUE / "index.html").read_text(encoding="utf-8")


@app.get("/agent", response_class=HTMLResponse)
def page_agent():
    return (STATIQUE / "index.html").read_text(encoding="utf-8")


@app.get("/bouclier", response_class=HTMLResponse)
def page_bouclier():
    return (STATIQUE / "bouclier.html").read_text(encoding="utf-8")
