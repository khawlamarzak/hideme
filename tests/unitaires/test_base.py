"""La base : ce qui est gardé, ce qui ne l'est jamais, et les mesures calculées sur les avis humains."""
import stat

import pytest

from conftest import CLE, _client
from hideme.base import Base, intervalle

MSG = "Salam, smiti Karim Alaoui, CIN dyali BK123456, carte 4111 1111 1111 1111, code pin 4821"


@pytest.fixture
def demo(tmp_path):
    with _client(mode="demo", renvoyer_table=True, autoriser_sans_ner=True, limite_par_minute=0,
                 enregistrer=True, base=str(tmp_path / "h.db")) as c:
        c.dossier = tmp_path
        yield c


def _dernier(c):
    return c.get("/enregistrements").json()["lignes"][0]


def test_atelier_enregistre_et_relu(demo):
    r = demo.post("/masquer", json={"texte": MSG}).json()
    d = demo.get(f"/enregistrements/{r['enregistrement']}").json()
    assert d["texte_masque"] == r["texte_masque"] and "Karim Alaoui" in d["texte"] and "BK123456" in d["texte"]
    valeurs = {l["type"]: l["valeur"] for l in d["table"]}
    assert valeurs["NOM"] == "Karim Alaoui" and valeurs["CARTE"] == "•••• 1111"
    assert "4821" not in str(d) and "4111" not in str(d)


def test_guichet_enregistre_la_table_et_les_origines(demo):
    demo.post("/agent", json={"texte": "ch7al 3ndi f lcompte ?", "client": "BK123456"})
    x = _dernier(demo)
    d = demo.get(f"/enregistrements/{x['id']}").json()
    assert x["source"] == "guichet" and x["role"] == "client" and d["reponse_masquee"]
    assert {"identite"} <= {l["origine"] for l in d["table"]}
    assert d["detections"] == []          # rien d'écrit par la personne : les valeurs de la banque ne comptent pas


def test_fichier_illisible_sans_la_cle(demo):
    demo.post("/masquer", json={"texte": MSG + " bonjour zoubirka"})
    brut = b"".join(f.read_bytes() for f in demo.dossier.glob("h.db*"))
    for clair in (b"Karim", b"BK123456", b"4821", b"4111", b"zoubirka", b"Salam"):
        assert clair not in brut
    for f in ("h.db", "h.cle"):
        assert stat.S_IMODE((demo.dossier / f).stat().st_mode) == 0o600


def test_avis_et_mesures(demo):
    a = demo.post("/masquer", json={"texte": "CIN dyali BK123456, tel 0612345678, zoubirka"}).json()["enregistrement"]
    demo.post("/masquer", json={"texte": "CIN dyali BK123456"})          # pas relu : ne compte pas
    e = demo.get("/evaluation").json()
    assert e["rappel"]["valeur"] is None and e["a_verifier"] == 2
    assert demo.post(f"/enregistrements/{a}/avis", json={"faux": ["[TEL_1]"], "oublis": [{"type": "NOM", "valeur": "zoubirka"}] * 2}).json() == {"ok": True}
    e = demo.get("/evaluation").json()
    assert (e["correct"], e["faux"], e["oublis"], e["verifies"]) == (1, 1, 1, 1)
    assert e["rappel"]["valeur"] == e["precision"]["valeur"] == e["f1"] == 0.5
    assert e["par_type"]["NOM"]["rappel"]["valeur"] == 0 and e["par_type"]["TEL"]["precision"]["valeur"] == 0
    demo.post(f"/enregistrements/{a}/avis", json={})                     # un nouvel avis remplace l'ancien
    assert demo.get("/evaluation").json()["rappel"]["valeur"] == 1
    assert demo.get("/evaluation?couche3=1").json()["messages"] == 0
    assert demo.get("/enregistrements?filtre=a_verifier").json()["total"] == 1
    assert demo.get("/enregistrements?cherche=ZOUBIRKA").json()["total"] == 1


@pytest.mark.parametrize("oubli", [{"type": "NOM", "valeur": "absent"}, {"type": "X", "valeur": "tel"},
                                   {"type": "NOM", "valeur": "[CIN_1]"}, {"type": "NOM", "valeur": " "}])
def test_oubli_refuse(demo, oubli):
    n = demo.post("/masquer", json={"texte": "CIN dyali BK123456, tel"}).json()["enregistrement"]
    assert demo.post(f"/enregistrements/{n}/avis", json={"oublis": [oubli]}).status_code == 400
    assert demo.post("/enregistrements/999/avis", json={}).status_code == 404


def test_suppression(demo):
    demo.post("/masquer", json={"texte": MSG})
    demo.post("/masquer", json={"texte": MSG})
    assert demo.post("/enregistrements/supprimer", json={}).status_code == 400
    assert demo.post("/enregistrements/supprimer", json={"conversation": _dernier(demo)["conversation"]}).json() == {"supprimees": 1}
    assert demo.get("/enregistrements").json()["total"] == 1
    demo.post("/enregistrements/supprimer", json={"tout": True})
    e = demo.get("/evaluation").json()
    assert e["messages"] == 0 and e["valeurs_en_base"] == 0


def test_garde_apres_redemarrage_puis_purge(tmp_path):
    b = Base(tmp_path / "h.db")
    b.enregistrer("atelier", "x", "Salam [NOM_1]", {"[NOM_1]": "Karim"})
    b.fermer()
    b = Base(tmp_path / "h.db")
    assert b.lister()["lignes"][0]["texte"] == "Salam Karim"
    with b._bd:
        b._bd.execute("UPDATE conversations SET dernier='2020-01-01'")
    b.fermer()
    b = Base(tmp_path / "h.db")
    assert b.lister()["total"] == 0


def test_production_rien_par_defaut_et_aucune_valeur(production, tmp_path):
    h = {"X-API-Key": CLE}
    assert production.get("/enregistrements", headers=h).status_code == 404
    with _client(mode="production", cle_api=CLE, autoriser_sans_ner=True, limite_par_minute=0, enregistrer=True,
                 base=str(tmp_path / "p.db")) as c:
        n = c.post("/masquer", json={"texte": MSG}, headers=h).json()["enregistrement"]
        for chemin in ("/enregistrements", f"/enregistrements/{n}", "/evaluation"):
            assert c.get(chemin).status_code == 401
            assert "Karim" not in c.get(chemin, headers=h).text and "BK123456" not in c.get(chemin, headers=h).text


def test_base_impossible_le_service_marche(tmp_path):
    (tmp_path / "f").write_text("x")
    with _client(mode="demo", renvoyer_table=True, autoriser_sans_ner=True, enregistrer=True, base=str(tmp_path / "f" / "h.db")) as c:
        assert c.get("/sante").json()["enregistrement"]["actif"] is False
        assert c.post("/masquer", json={"texte": MSG}).status_code == 200


def test_intervalle():
    assert intervalle(0, 0) is None
    assert intervalle(10, 10) == [0.7225, 1.0]      # 10 sur 10 ne prouve pas 100 %
