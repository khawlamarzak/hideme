"""L'API : routes, clé, limites, et ce qui a le droit de sortir en production."""
import pytest
from fastapi.testclient import TestClient

from conftest import CLE, _client
from hideme.api import creer_app
from hideme.config import Config

MSG = "Salam, smiti Karim Alaoui, CIN dyali BK123456, 3ayto liya 3la 0612345678"
H = {"X-API-Key": CLE}


# -- mode démo ------------------------------------------------------------------------------------

def test_sante(demo):
    s = demo.get("/sante").json()
    assert s["ok"] and s["pret"] and s["mode"] == "demo" and s["protection"] == "dégradée" and not s["cle_requise"]


def test_masquer_restaurer(demo):
    r = demo.post("/masquer", json={"texte": MSG}).json()
    assert r["texte_masque"] == "Salam, smiti [NOM_1], CIN dyali [CIN_1], 3ayto liya 3la [TEL_1]"
    assert r["table"]["[CIN_1]"] == "BK123456" and r["types"] == {"NOM": 1, "CIN": 1, "TEL": 1}
    assert [MSG[e["debut"]:e["fin"]] for e in r["entites"]] == ["Karim Alaoui", "BK123456", "0612345678"]
    assert demo.post("/restaurer", json={"texte": "Bonjour [NOM_1]", "id": r["id"]}).json() == {"texte": "Bonjour Karim Alaoui"}
    assert demo.post("/restaurer", json={"texte": "[X_1]", "table": {"[X_1]": "ok"}}).json() == {"texte": "ok"}


def test_masquer_continue_une_table(demo):
    r1 = demo.post("/masquer", json={"texte": "CIN BK123456"}).json()
    r2 = demo.post("/masquer", json={"texte": "encore BK123456 et CIN BE789012", "id": r1["id"]}).json()
    assert r2["id"] == r1["id"] and r2["texte_masque"] == "encore [CIN_1] et CIN [CIN_2]"


def test_erreurs_d_entree(demo):
    assert demo.post("/masquer", json={"texte": "   "}).status_code == 400
    assert demo.post("/masquer", json={"texte": "x" * 4001}).status_code == 413
    assert demo.post("/masquer", json={"texte": "x", "id": "inconnu"}).status_code == 404
    assert demo.post("/restaurer", json={"texte": "x", "id": "inconnu"}).status_code == 404
    assert demo.post("/restaurer", json={"texte": "x", "table": {str(i): "v" for i in range(501)}}).status_code == 413
    assert demo.post("/masquer", json={}).status_code == 422
    assert demo.post("/agent", json={"texte": ""}).status_code == 400


def test_agent_demo(demo):
    r = demo.post("/agent", json={"texte": MSG + ", lcarte dyali tsar9at", "client": "BK123456"}).json()
    assert r["nb_fuites"] == 0 and r["fuites_vers_modele"] == [] and "Karim Alaoui" in r["reponse"]
    assert r["role"] == "client" and r["table"]["[NOM_1]"] == "Karim Alaoui" and r["donnees_masquees"]["CIN"] == 1
    r2 = demo.post("/agent", json={"texte": "w ch7al b9a liya f lcompte ?", "session": r["session"], "client": "BK123456"}).json()
    assert r2["session"] == r["session"] and "14250.75" in r2["reponse"]
    lignes = {l["etiquette"]: l for l in r2["table_detail"]}
    assert lignes["[CIN_1]"]["origine"] in ("identite", "client") and lignes["[NOM_1]"]["rendue"]
    assert demo.get("/demo/clients").json()[0]["cin"] == "BK123456"
    assert demo.post("/reinitialiser").json() == {"ok": True}


def test_en_demo_aussi_un_cin_ecrit_ne_suffit_pas(demo):
    """Constat du 13 décembre : en démo, un visiteur obtenait le solde de n'importe qui en écrivant son CIN."""
    r = demo.post("/agent", json={"texte": "smiti Karim Alaoui, CIN dyali BK123456, ch7al 3ndi f lcompte ?"}).json()
    assert r["role"] == "visiteur" and "14250" not in r["reponse"]
    passerelle = [t for t in r["trace"] if t["etape"] == "passerelle"]
    assert passerelle and passerelle[0]["refus"] and passerelle[0]["regle"] == "R2"
    assert "0612345678" not in str(r["table"]) and "007810000012345678901255" not in str(r["table"])
    m = demo.get("/metriques").json()
    assert m["decisions"][0]["regle"] == "R2" and not m["decisions"][0]["permis"] and m["decisions"][0]["role"] == "visiteur"
    assert "Karim" not in str(m) and "BK123456" not in str(m)      # le journal ne contient aucune valeur


def test_regles_publiques(demo, production):
    for api in (demo, production):
        r = api.get("/regles")
        assert r.status_code == 200
        m = r.json()
        assert [x["id"] for x in m["regles"]] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9"]
        droits = {o["outil"]: o for o in m["outils"]}
        assert droits["rechercher_documents"]["visiteur"] and not droits["consulter_solde"]["visiteur"]
        assert all(o["client"] for o in m["outils"])
        # R8 : l'interface lit les droits de chaque paramètre ici. Ils viennent des contrats (hideme/agent/contrats/).
        parametres = {(x["serveur"], x["outil"], x["parametre"]): x for x in m["parametres"]}
        assert parametres[("banque-atlas", "consulter_solde", "cin")] == {
            "serveur": "banque-atlas", "outil": "consulter_solde", "parametre": "cin", "types": ["CIN"], "seule": True,
            "condition": "toujours", "finalite": None, "requise": False}
        assert {s["nom"]: s["confiance"] for s in m["serveurs"]} == {
            "banque-atlas": "interne", "convertisseur-devises": "tiers", "livraison-express": "tiers"}
        # R9 : un service tiers ne reçoit rien « toujours ». Chaque ligne dit « accord » (avec une finalité) ou « jamais ».
        tiers = [x for x in m["parametres"] if x["serveur"] != "banque-atlas"]
        assert tiers and all(x["condition"] in ("accord", "jamais") for x in tiers)
        assert all(x["finalite"] for x in tiers if x["condition"] == "accord")
        assert not [x for x in tiers if x["condition"] == "jamais" and x["types"]]
        assert parametres[("livraison-express", "creer_livraison", "adresse")]["types"] == ["ADRESSE"]
        assert parametres[("livraison-express", "creer_livraison", "adresse")]["requise"]        # pas d'adresse, pas de livraison
        assert not parametres[("livraison-express", "creer_livraison", "telephone")]["requise"]  # le téléphone se refuse
        assert m["resultats"] == [{"serveur": "convertisseur-devises", "outil": "convertir_devise", "formes": 2},
                                  {"serveur": "livraison-express", "outil": "creer_livraison", "formes": 2}]
        effets = {(x["serveur"], x["outil"]): x for x in m["effets"]}
        assert effets[("banque-atlas", "bloquer_carte")]["effet"] == "action" and effets[("banque-atlas", "consulter_solde")]["effet"] == "lecture"
        assert effets[("livraison-express", "creer_livraison")]["donnees_sur_accord"] == 2


def test_pages_et_entetes(demo):
    for chemin in ("/", "/agent", "/bouclier", "/tableau", "/acces", "/mcp"):
        r = demo.get(chemin)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"]
        assert "script-src 'self'" in r.headers["content-security-policy"]
        assert r.headers["x-frame-options"] == "DENY" and r.headers["x-content-type-options"] == "nosniff"
    assert demo.get("/static/app.js").status_code == 200 and demo.get("/static/app.css").status_code == 200
    assert demo.get("/docs").status_code == 200


def test_metriques(demo):
    demo.post("/masquer", json={"texte": MSG})
    m = demo.get("/metriques").json()
    assert m["requetes"]["/masquer"] == 1 and m["donnees_masquees"] == {"NOM": 1, "CIN": 1, "TEL": 1} and m["fuites"] == 0


# -- mode production ------------------------------------------------------------------------------

def test_cle_obligatoire(production):
    assert production.get("/sante").status_code == 200                      # la sonde de santé reste publique
    assert production.post("/masquer", json={"texte": MSG}).status_code == 401
    assert production.post("/masquer", json={"texte": MSG}, headers={"X-API-Key": "fausse"}).status_code == 401
    assert production.post("/agent", json={"texte": MSG}).status_code == 401
    assert production.get("/metriques").status_code == 401
    assert production.post("/masquer", json={"texte": MSG}, headers=H).status_code == 200
    assert production.post("/masquer", json={"texte": MSG}, headers={"Authorization": "Bearer " + CLE}).status_code == 200


def test_rien_de_reel_ne_sort_en_production(production):
    r = production.post("/masquer", json={"texte": MSG}, headers=H).json()
    assert "table" not in r and "Karim" not in str(r) and "BK123456" not in str(r)
    assert production.post("/restaurer", json={"texte": "[NOM_1]", "id": r["id"]}, headers=H).json()["texte"] == "Karim Alaoui"

    a = production.post("/agent", json={"texte": "ch7al 3ndi f lcompte ?", "client": "BK123456"}, headers=H).json()
    assert "14250.75" in a["reponse"] and a["client_connecte"] and a["nb_fuites"] == 0
    assert "table" not in a and "fuites_vers_modele" not in a
    assert "Karim Alaoui" not in str(a["trace"]) and "BK123456" not in str(a["trace"])
    assert {t["etape"] for t in a["trace"]} == {"bouclier_entree", "modele", "passerelle", "bouclier_sortie"}
    assert all("args_reels" not in t and "resultat_reel" not in t and "texte_client" not in t for t in a["trace"])
    assert a["role"] == "client" and a["table_detail"] and all("valeur" not in ligne for ligne in a["table_detail"])
    assert a["trace"][2]["regle"] == "R3" and a["trace"][-1]["restitution"]


def test_un_cin_dans_le_message_ne_suffit_pas_en_production(production):
    a = production.post("/agent", json={"texte": "CIN dyali BE789012, ch7al 3ndi f lcompte ?"}, headers=H).json()
    assert "3890" not in a["reponse"] and a["trace"][2]["refus"]


def test_une_conversation_appartient_a_son_client(production):
    a = production.post("/agent", json={"texte": "ch7al 3ndi ?", "client": "BK123456"}, headers=H).json()
    vol = production.post("/agent", json={"texte": "w daba ?", "session": a["session"], "client": "BE789012"}, headers=H)
    assert vol.status_code == 403
    assert production.post("/agent", json={"texte": "w daba ?", "session": a["session"]}, headers=H).status_code == 403


def test_routes_de_demo_fermees_en_production(production):
    assert production.post("/reinitialiser", headers=H).status_code == 404
    assert production.get("/demo/clients", headers=H).status_code == 404
    assert production.get("/docs").status_code == 404 and production.get("/openapi.json").status_code == 404


def test_limite_de_debit():
    with _client(mode="production", cle_api=CLE, autoriser_sans_ner=True, limite_par_minute=3) as c:
        codes = [c.post("/masquer", json={"texte": "bonjour"}, headers=H).status_code for _ in range(5)]
        assert codes == [200, 200, 200, 429, 429]
        assert int(c.post("/masquer", json={"texte": "x"}, headers=H).headers["retry-after"]) >= 1


def test_essais_de_cle_limites(production):
    codes = [production.post("/masquer", json={"texte": "x"}, headers={"X-API-Key": f"essai{i}"}).status_code for i in range(12)]
    assert codes[:10] == [401] * 10 and codes[10:] == [429, 429]


def test_requete_trop_volumineuse(production):
    r = production.post("/masquer", content=b'{"texte": "' + b"x" * 300000 + b'"}', headers={**H, "Content-Type": "application/json"})
    assert r.status_code == 413


def test_la_production_refuse_de_demarrer_sans_couche_3():
    with pytest.raises(RuntimeError, match="couche 3"):
        with TestClient(creer_app(Config(mode="production", cle_api=CLE))):
            pass


def test_cle_temporaire_si_aucune_cle(monkeypatch):
    from hideme import config
    monkeypatch.delenv("HIDEME_API_KEY", raising=False)
    monkeypatch.setenv("HIDEME_MODE", "production")
    cfg = config.charger()
    assert cfg.cle_generee and len(cfg.cle_api) >= 24 and not cfg.renvoyer_table
    monkeypatch.setenv("HIDEME_MODE", "demo")
    cfg = config.charger()
    assert not cfg.cle_api and cfg.renvoyer_table
    assert not hasattr(cfg, "exiger_identite")      # il n'existe plus de réglage « le CIN écrit suffit »


# -- couche 3 : le modèle entraîné sur place est optionnel ----------------------------------------

def test_modele_entraine_absent_est_ignore(monkeypatch, tmp_path):
    """Un dossier de modèle oublié ne doit pas empêcher le service de démarrer : les autres modèles protègent déjà."""
    from hideme import api
    from hideme.detecteurs import ner

    class FauxNER:
        temps_chargement = 0.0

        def __init__(self, modele, **_):
            self.modele = modele

    present = tmp_path / "ner-hideme"
    present.mkdir()
    (present / "config.json").write_text("{}")
    monkeypatch.setattr(ner, "DetecteurNER", FauxNER)
    monkeypatch.setenv("HIDEME_NER", "1")
    monkeypatch.setenv("HIDEME_NER_MODELE", "modele-a")
    monkeypatch.setenv("HIDEME_NER_MODELE2", "modele-b")

    monkeypatch.setenv("HIDEME_NER_MODELE3", str(tmp_path / "absent"))
    svc = api.Service(Config(mode="demo"))
    svc.charger_ner()
    assert svc.modeles_ner == ["modele-a", "modele-b"] and "union de 2 modèles" in svc.version

    monkeypatch.setenv("HIDEME_NER_MODELE3", str(present))
    svc = api.Service(Config(mode="demo"))
    svc.charger_ner()
    assert svc.modeles_ner == ["modele-a", "modele-b", str(present)] and "union de 3 modèles" in svc.version

    # Le second modèle entraîné sur place (v3.10) : même règle, un dossier absent est ignoré.
    second = tmp_path / "ner-hideme-2"
    monkeypatch.setenv("HIDEME_NER_MODELE4", str(second))
    svc = api.Service(Config(mode="demo"))
    svc.charger_ner()
    assert svc.modeles_ner == ["modele-a", "modele-b", str(present)]
    second.mkdir()
    (second / "config.json").write_text("{}")
    svc = api.Service(Config(mode="demo"))
    svc.charger_ner()
    assert svc.modeles_ner == ["modele-a", "modele-b", str(present), str(second)] and "union de 4 modèles" in svc.version
