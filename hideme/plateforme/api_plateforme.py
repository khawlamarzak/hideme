"""
API FastAPI de la plateforme HIDEme (à lancer sur le port 8001).

    uvicorn hideme.plateforme.api_plateforme:app --port 8001

Routes :
    GET  /sante            état (modèle, RAG, MCP, sessions)
    POST /chat             {"session_id", "message", "bouclier": true} -> réponse + trace
    POST /reset            réinitialise sessions et banque simulée
    GET  /journal?n=50     derniers événements du journal (sans valeurs réelles)
    GET  /outils           schéma des 3 outils MCP exposés au modèle
"""

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel

from hideme.plateforme.config import Config
from hideme.plateforme.outils import SCHEMA_OUTILS
from hideme.plateforme.service import Platform
from hideme.securite import exiger_cle_api, mode_demo

app = FastAPI(title="HIDEme — plateforme multi-agents (Banque Atlas)", version="0.1")
_PLATEFORME: Platform | None = None


def obtenir_plateforme() -> Platform:
    global _PLATEFORME
    if _PLATEFORME is None:
        _PLATEFORME = Platform(Config.depuis_env())
    return _PLATEFORME


class ChatEntree(BaseModel):
    session_id: str = "demo"
    message: str
    client: str | None = None      # CIN du client connecté, transmis par l'application de la banque
    bouclier: bool = True
    inclure_trace: bool = True


@app.get("/sante", dependencies=[Depends(exiger_cle_api)])
def sante():
    return obtenir_plateforme().sante()


@app.post("/chat", dependencies=[Depends(exiger_cle_api)])
def chat(e: ChatEntree):
    if not e.bouclier and not mode_demo():
        raise HTTPException(status_code=403, detail="Le bouclier ne peut pas être désactivé hors démo.")
    p = obtenir_plateforme()
    try:
        r = p.chat(e.session_id, e.message, avec_bouclier=e.bouclier, client_cin=e.client)
    except ValueError as err:
        raise HTTPException(status_code=403, detail=str(err)) from err
    if not (e.inclure_trace and mode_demo()):      # la table et les vraies valeurs ne sortent qu'en démo
        return {"reponse": r["reponse"], "route": r["route"], "outil": r["outil"]}
    return r


@app.post("/reset", dependencies=[Depends(exiger_cle_api)])
def reset():
    return obtenir_plateforme().reset()


@app.get("/journal", dependencies=[Depends(exiger_cle_api)])
def journal(n: int = Query(50, ge=1, le=500)):
    return {"evenements": obtenir_plateforme().journal.derniers(n)}


@app.get("/outils", dependencies=[Depends(exiger_cle_api)])
def outils():
    return {"outils": SCHEMA_OUTILS}


@app.on_event("shutdown")
def arreter():
    if _PLATEFORME is not None:
        _PLATEFORME.fermer()
