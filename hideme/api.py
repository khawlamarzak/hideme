"""
API du bouclier HIDEme (FastAPI).

Routes :
    GET  /            page de démo : un message -> texte masqué + table -> restauration
    GET  /sante       état du service, version du bouclier, modèles NER chargés
    POST /masquer     {"texte": "..."}                  -> {"id", "texte_masque", "table", "entites", "version"}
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
    HIDEME_RENVOYER_TABLE=1|0   renvoyer la table dans /masquer (défaut 1)

Lancer en local (sans NER si torch manque) :
    pip install fastapi "uvicorn[standard]"
    uvicorn hideme.api:app --reload
Lancer avec Docker (NER inclus) : voir Dockerfile.
"""

import importlib.util
import os
import sys
import threading
import time
import uuid
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import Depends, FastAPI, HTTPException  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from hideme import bouclier  # noqa: E402
from hideme.securite import exiger_cle_api  # noqa: E402

VERSION_BOUCLIER = "2.3"
app = FastAPI(title="HIDEme — bouclier de données personnelles", version="0.1")

NER = None
MODELES_NER = []
TABLES = {}          # id -> {"table": {...}, "t": heure de création}
DUREE_TABLE_S = 3600
MAX_TABLES = int(os.environ.get("HIDEME_MAX_TABLES", "500"))
_VERROU_TABLES = threading.Lock()


def _charger_ner():
    global NER, MODELES_NER, VERSION_BOUCLIER
    voulu = os.environ.get("HIDEME_NER")
    if voulu is None:
        # Défaut : ne charger la couche 3 que si torch ET transformers sont installés.
        # (Avant : torch seul suffisait → l'API plantait au démarrage sans transformers.)
        pret = (importlib.util.find_spec("torch") is not None
                and importlib.util.find_spec("transformers") is not None)
        voulu = "1" if pret else "0"
    if voulu != "1":
        return
    try:
        from hideme.detecteurs.ner import DetecteurNER, MODELE_PAR_DEFAUT
        seuil = float(os.environ.get("HIDEME_NER_SEUIL", "0.5"))
        noms = [os.environ.get("HIDEME_NER_MODELE", MODELE_PAR_DEFAUT)]
        if os.environ.get("HIDEME_NER_MODELE2"):
            noms.append(os.environ["HIDEME_NER_MODELE2"])
        detecteurs = []
        for nom in noms:
            d = DetecteurNER(nom, seuil=seuil)
            print(f"[HIDEme] couche 3 chargée : {nom} en {d.temps_chargement:.1f} s", flush=True)
            detecteurs.append(d)
        NER = detecteurs if len(detecteurs) > 1 else detecteurs[0]
        MODELES_NER = noms
        VERSION_BOUCLIER = "3.2 (union)" if len(noms) > 1 else "3.2"
    except Exception as e:  # noqa: BLE001 - l'API doit rester utilisable sans NER
        NER, MODELES_NER = None, []
        print(f"[HIDEme] couche 3 non chargée : {type(e).__name__}: {e}", flush=True)


@app.on_event("startup")
def demarrage():
    _charger_ner()


class Message(BaseModel):
    texte: str


class Restauration(BaseModel):
    texte: str
    id: str | None = None
    table: dict[str, str] | None = None


def _nettoyer_tables():
    limite = time.time() - DUREE_TABLE_S
    for k in [k for k, v in TABLES.items() if v["t"] < limite]:
        del TABLES[k]


@app.get("/sante", dependencies=[Depends(exiger_cle_api)])
def sante():
    return {"ok": True, "version_bouclier": VERSION_BOUCLIER, "ner": NER is not None,
            "modeles_ner": MODELES_NER, "tables_en_memoire": len(TABLES)}


@app.post("/masquer", dependencies=[Depends(exiger_cle_api)])
def masquer(m: Message):
    if not m.texte.strip():
        raise HTTPException(400, "texte vide")
    t0 = time.time()
    entites = bouclier.detecter(m.texte, NER)
    texte_masque, table = bouclier.masquer_avec(m.texte, entites)
    ident = uuid.uuid4().hex[:12]
    with _VERROU_TABLES:
        _nettoyer_tables()
        if len(TABLES) >= MAX_TABLES:              # borne mémoire : on évince la plus ancienne
            plus_ancienne = min(TABLES, key=lambda k: TABLES[k]["t"])
            TABLES.pop(plus_ancienne, None)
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


@app.post("/restaurer", dependencies=[Depends(exiger_cle_api)])
def restaurer(r: Restauration):
    if r.table is not None:
        table = r.table
    elif r.id:
        with _VERROU_TABLES:
            entree = TABLES.get(r.id)
            table = dict(entree["table"]) if entree else None
        if table is None:
            raise HTTPException(404, "identifiant inconnu ou expiré ; fournis `id` ou `table`")
    else:
        raise HTTPException(404, "identifiant inconnu ou expiré ; fournis `id` ou `table`")
    return {"texte": bouclier.restaurer(r.texte, table)}


PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>HIDEme — démo du bouclier</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem;color:#222}
 h1{font-size:1.5rem} textarea{width:100%;height:110px;font-size:1rem;padding:.5rem;box-sizing:border-box}
 .col{display:grid;grid-template-columns:1fr 1fr;gap:1rem} .box{border:1px solid #ddd;border-radius:8px;padding:1rem;background:#fafafa}
 .masque{background:#fff8e1} button{font-size:1rem;padding:.5rem 1rem;margin-right:.5rem} code{background:#eee;padding:.1rem .3rem}
 .tag{display:inline-block;background:#1565c0;color:#fff;border-radius:4px;padding:0 .4rem;margin:.1rem} small{color:#666}
</style></head><body>
<h1>HIDEme — bouclier de données personnelles</h1>
<p><small id="sante">…</small></p>
<p>1. Le client écrit (darija, arabizi, français, arabe) :</p>
<textarea id="texte">Salam, smiti Karim Alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, Casa. 3ayto liya 3la 0612345678, lcarte dyali tsar9at.</textarea>
<p><button onclick="masquer()">Masquer</button> <span id="ms"></span></p>
<div class="col">
 <div class="box masque"><b>2. Ce que le modèle externe reçoit</b><pre id="masque" style="white-space:pre-wrap"></pre><div id="entites"></div></div>
 <div class="box"><b>3. Ce qui reste dans l'entreprise (table)</b><pre id="table" style="white-space:pre-wrap"></pre></div>
</div>
<p>4. Réponse de l'agent (texte masqué, à restaurer) :</p>
<textarea id="reponse">Salam [NOM_1], lcarte dyalk mbloqia daba. Ghadi nsifto wahda jdida l [ADRESSE_1]. Ila kan chi mochkil 3ayto 3la [TEL_1].</textarea>
<p><button onclick="restaurer()">Restaurer</button></p>
<div class="box"><b>5. Ce que le client voit</b><pre id="restaure" style="white-space:pre-wrap"></pre></div>
<script>
let dernierId=null;
fetch('/sante').then(r=>r.json()).then(s=>{document.getElementById('sante').textContent=
 'Bouclier v'+s.version_bouclier+(s.ner?' — couche 3 : '+s.modeles_ner.join(' + '):' — sans couche 3 (NER)');});
async function masquer(){
 const r=await fetch('/masquer',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({texte:document.getElementById('texte').value})});
 const d=await r.json(); dernierId=d.id;
 document.getElementById('masque').textContent=d.texte_masque;
 document.getElementById('table').textContent=JSON.stringify(d.table,null,2);
 document.getElementById('ms').textContent=d.ms+' ms';
 document.getElementById('entites').innerHTML=d.entites.map(e=>'<span class="tag">'+e.type+'</span>').join(' ');
}
async function restaurer(){
 const r=await fetch('/restaurer',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({texte:document.getElementById('reponse').value,id:dernierId})});
 const d=await r.json(); document.getElementById('restaure').textContent=d.texte||JSON.stringify(d);
}
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def accueil():
    return PAGE
