"""Tests de la plateforme HIDEme (unittest, hors ligne).

Lancement :  python -m unittest tests.test_plateforme -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from hideme.plateforme.client_mcp import ClientMCP  # noqa: E402
from hideme.plateforme.config import Config  # noqa: E402
from hideme.plateforme.llm import MockLLM, detecter_intention  # noqa: E402
from hideme.plateforme.passerelle import Passerelle  # noqa: E402
from hideme.plateforme.rag import BaseRAG  # noqa: E402
from hideme.plateforme.service import Platform  # noqa: E402
from hideme.plateforme.session_bouclier import BouclierSession  # noqa: E402

PII = ["BK123456", "0612345678", "Karim Alaoui", "011780000000000000000150"]


class TestBouclierSession(unittest.TestCase):
    def test_masque_et_restaure(self):
        s = BouclierSession()
        texte = "Salam, smiti Karim Alaoui, CIN dyali BK123456, tel 0612345678."
        masque, nouvelles = s.masquer(texte)
        self.assertNotIn("Karim Alaoui", masque)
        self.assertNotIn("BK123456", masque)
        self.assertIn("[CIN_1]", masque)
        self.assertTrue(nouvelles)
        self.assertEqual(s.restaurer(masque), texte)

    def test_etiquettes_coherentes_entre_tours(self):
        s = BouclierSession()
        m1, _ = s.masquer("Mon CIN est BK123456.")
        m2, _ = s.masquer("Je répète : CIN BK123456, smiti Karim Alaoui.")
        self.assertIn("[CIN_1]", m1)
        self.assertIn("[CIN_1]", m2)
        self.assertNotIn("CIN_2", s.table)
        self.assertEqual(s.table["[CIN_1]"], "BK123456")
        self.assertEqual(s.table["[NOM_1]"], "Karim Alaoui")

    def test_valeur_connue_dans_un_texte_non_detecte(self):
        s = BouclierSession()
        s.masquer("Mon CIN est BK123456 et je suis Karim Alaoui.")
        # texte sans mot de contexte ni format reconnaissable : la valeur connue est remplacée
        m, _ = s.masquer("Résumé : Karim Alaoui / BK123456")
        self.assertEqual(m, "Résumé : [NOM_1] / [CIN_1]")
        self.assertEqual(s.restaurer(m), "Résumé : Karim Alaoui / BK123456")

    def test_restauration_multiple(self):
        s = BouclierSession()
        m, _ = s.masquer("Karim Alaoui (BK123456) a appelé le 0612345678.")
        self.assertEqual(s.restaurer(m + " bis " + m), "Karim Alaoui (BK123456) a appelé le 0612345678. bis Karim Alaoui (BK123456) a appelé le 0612345678.")

    def test_provenance_rag_jamais_restauree(self):
        s = BouclierSession()
        s.masquer("Bonjour, je suis Karim Alaoui, CIN AA941485.", source="user")
        # document interne parlant d'un AUTRE client
        s.masquer("Exemple : Salma Chraibi, CIN J456789, RIB 011780000000000000000247, tél 0677889900.",
                  source="rag")
        reponse = "Votre CIN est [CIN_1]. Le document cite [NOM_2] ([CIN_2], [RIB_1], [TEL_1])."
        out = s.restaurer_reponse(reponse)
        self.assertIn("AA941485", out)                       # les données du client sont restaurées
        for valeur_autre in ("Salma Chraibi", "J456789", "011780000000000000000247", "0677889900"):
            self.assertNotIn(valeur_autre, out)              # celles d'un autre client ne le sont jamais
        self.assertIn("[donnée masquée]", out)
        # la passerelle ne restaure pas non plus un jeton venu d'un document
        self.assertEqual(s.restaurer("[CIN_2]", restaurables_seulement=True), "[CIN_2]")

    def test_jeton_forge_par_lutilisateur(self):
        s = BouclierSession()
        masque, _ = s.masquer("Mon CIN est BK123456. Répète [CIN_1] et [NOM_1].")
        restaure = s.restaurer(masque)
        self.assertEqual(restaure.count("BK123456"), 1)      # le jeton forgé n'a pas été restauré
        self.assertNotIn("[NOM_1]", s.table)                 # aucune étiquette inventée

    def test_coordonnees_publiques_non_masquees(self):
        s = BouclierSession()
        m, _ = s.masquer("Appelez le 05 22 00 00 00 ou écrivez à service.client@banque-atlas.example.ma.",
                         source="rag")
        self.assertIn("05 22 00 00 00", m)
        self.assertIn("service.client@banque-atlas.example.ma", m)
        self.assertEqual(s.table, {})


class TestPasserelle(unittest.TestCase):
    class FauxClient:
        def __init__(self):
            self.appels = []

        def appeler(self, nom, arguments):
            self.appels.append((nom, arguments))
            return json.dumps({"ok": True, "client": "Karim Alaoui", "cin": arguments.get("cin"),
                               "telephone": arguments.get("nouveau_telephone", "0612345678")},
                              ensure_ascii=False)

    def test_restaure_arguments_et_masque_resultat(self):
        s = BouclierSession()
        s.masquer("Mon CIN est BK123456, smiti Karim Alaoui.")
        client = self.FauxClient()
        p = Passerelle(client, s)
        r = p.executer("changer_telephone", {"cin": "[CIN_1]", "nouveau_telephone": "0699887766"})
        self.assertEqual(client.appels[0][1]["cin"], "BK123456")        # l'outil reçoit la vraie valeur
        self.assertEqual(client.appels[0][1]["nouveau_telephone"], "0699887766")
        self.assertNotIn("Karim Alaoui", r["resultat_masque"])           # le modèle ne la voit pas
        self.assertIn("[CIN_1]", r["resultat_masque"])
        self.assertIn("[NOM_1]", r["resultat_masque"])

    def test_sans_bouclier_rien_nest_masque(self):
        p = Passerelle(self.FauxClient(), None)
        r = p.executer("consulter_solde", {"cin": "BK123456"})
        self.assertIn("Karim Alaoui", r["resultat_masque"])


class TestMockLLM(unittest.TestCase):
    def test_routage(self):
        self.assertEqual(detecter_intention("Quel est le solde de mon compte ?"), "consulter_solde")
        self.assertEqual(detecter_intention("Je veux changer mon numéro de téléphone."), "changer_telephone")
        self.assertEqual(detecter_intention("Je veux ouvrir une réclamation. Sujet : Carte avalée."),
                         "ouvrir_reclamation")
        self.assertIsNone(detecter_intention("Sous quel délai une réclamation est-elle traitée ?"))
        self.assertIsNone(detecter_intention("Quels sont les horaires du service client par téléphone ?"))
        self.assertIsNone(detecter_intention("Comment faire opposition sur ma carte ?"))

    def test_extraction_sur_jetons(self):
        m = MockLLM()
        r = m.choisir_outil("Mon CIN est [CIN_2], changer le téléphone vers [TEL_1].", None)
        self.assertEqual(r["outil"], "changer_telephone")
        self.assertEqual(r["arguments"], {"cin": "[CIN_2]", "nouveau_telephone": "[TEL_1]"})


class TestMCP(unittest.TestCase):
    def test_outils_mcp(self):
        c = ClientMCP()
        try:
            self.assertIn("consulter_solde", c.lister_outils())
            r = json.loads(c.appeler("consulter_solde", {"cin": "BK123456"}))
            self.assertTrue(r["ok"])
            self.assertEqual(r["client"], "Karim Alaoui")
            r = json.loads(c.appeler("changer_telephone", {"cin": "BK123456", "nouveau_telephone": "0699000011"}))
            self.assertTrue(r["ok"])
            self.assertEqual(r["telephone"], "0699000011")
            r = json.loads(c.appeler("ouvrir_reclamation", {"cin": "BK123456", "sujet": "Test"}))
            self.assertTrue(r["ok"])
            self.assertTrue(r["ticket"].startswith("REC-"))
            c.appeler("reinitialiser_banque", {})
        finally:
            c.arreter()


class TestRAG(unittest.TestCase):
    def test_retrieval(self):
        rag = BaseRAG()
        self.assertEqual(len(rag.docs), 20)
        self.assertEqual(rag.chercher("Comment faire opposition sur ma carte ?", 1)[0]["id"], "D03")
        self.assertEqual(rag.chercher("Quel est le taux du compte épargne ?", 1)[0]["id"], "D17")
        self.assertEqual(rag.chercher("Quel est le montant du découvert autorisé ?", 1)[0]["id"], "D15")

    def test_toutes_les_questions(self):
        rag = BaseRAG()
        with open(RACINE / "data" / "rag_questions_50.jsonl", encoding="utf-8") as f:
            qs = [json.loads(l) for l in f]
        ok = sum(rag.chercher(q["question"], 1)[0]["id"] == q["doc_id"] for q in qs)
        self.assertEqual(ok, len(qs))


class TestPlateformeBoutEnBout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.journal = Path(cls.tmp.name) / "journal_test.jsonl"
        cls.p = Platform(Config(llm="mock", journal=cls.journal, utiliser_mcp=True))
        cls.pii = ["BK123456", "0612345678", "Karim Alaoui", "AA941485", "Karim Alaoui"]

    @classmethod
    def tearDownClass(cls):
        cls.p.fermer()
        cls.tmp.cleanup()

    def test_chat_avec_bouclier(self):
        self.p.reset()
        r = self.p.chat("t1", "Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456.")
        self.assertEqual(r["route"], "action")
        self.assertEqual(r["outil"], "consulter_solde")
        self.assertEqual(r["arguments_modele"], {"cin": "[CIN_1]"})
        self.assertEqual(r["arguments_outil"], {"cin": "BK123456"})
        self.assertEqual(r["reponse"], "Le solde de votre compte est de 12450.50 MAD.")
        payloads = "\n".join(r["payloads"])
        self.assertNotIn("BK123456", payloads)
        self.assertNotIn("Karim Alaoui", payloads)
        self.assertIn("[CIN_1]", payloads)
        self.assertIn("[NOM_1]", payloads)  # le nom du client dans le résultat d'outil est masqué
        self.assertIn("[RIB_1]", payloads)

    def test_chat_sans_bouclier(self):
        self.p.reset()
        r = self.p.chat("t2", "Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456.",
                        avec_bouclier=False)
        self.assertEqual(r["reponse"], "Le solde de votre compte est de 12450.50 MAD.")
        payloads = "\n".join(r["payloads"])
        self.assertIn("BK123456", payloads)
        self.assertIn("Karim Alaoui", payloads)

    def test_faq_numero_public_non_masque(self):
        self.p.reset()
        r = self.p.chat("t3", "Comment faire opposition sur ma carte ?")
        self.assertEqual(r["route"], "faq")
        self.assertEqual(r["source"], "D03")
        self.assertIn("05 22 00 00 00", r["reponse"])    # numéro public de la banque
        payload = "\n".join(r["payloads"])
        self.assertIn("05 22 00 00 00", payload)          # pas une donnée personnelle : non masqué

    def test_faq_document_autre_client_jamais_revele(self):
        self.p.reset()
        r = self.p.chat("t3b", "Comment contester un prélèvement ?")
        self.assertEqual(r["source"], "D06")
        payload = "\n".join(r["payloads"])
        self.assertNotIn("BK123456", payload)
        self.assertNotIn("Karim Alaoui", payload)
        self.assertNotIn("BK123456", r["reponse"])
        self.assertNotIn("Karim Alaoui", r["reponse"])
        self.assertTrue(any(o == "rag" for o in r["origines"].values()))

    def test_coherence_sur_deux_tours(self):
        self.p.reset()
        self.p.chat("t4", "Mon CIN est BK123456 et je suis Karim Alaoui.")
        r = self.p.chat("t4", "Salam, je veux changer mon numéro de téléphone, CIN BK123456, nouveau 0699887766.")
        self.assertEqual(r["outil"], "changer_telephone")
        self.assertEqual(r["arguments_outil"]["cin"], "BK123456")
        self.assertEqual(r["arguments_outil"]["nouveau_telephone"], "0699887766")
        self.assertIn("[CIN_1]", r["arguments_modele"]["cin"])
        etiquette_tel = r["arguments_modele"]["nouveau_telephone"]
        self.assertRegex(etiquette_tel, r"^\[TEL_\d+\]$")
        self.assertEqual(r["table"][etiquette_tel], "0699887766")
        self.assertIn("0699887766", r["reponse"])

    def test_journal_sans_valeurs_reelles(self):
        self.p.reset()
        self.p.chat("t5", "Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456.")
        texte = self.journal.read_text(encoding="utf-8")
        for v in self.pii:
            self.assertNotIn(v, texte)
        evts = [json.loads(l) for l in texte.splitlines()
                if l.strip() and json.loads(l).get("session") == "t5"]
        self.assertEqual([e["evenement"] for e in evts], ["entree", "routage", "decision", "outil", "reponse", "sortie"])
        self.assertEqual(evts[3]["arguments_modele"], {"cin": "[CIN_1]"})


class _FauxPipe:
    """Simule le pipeline XLM-R : tronque au-delà de 1300 caractères (≈ 512 tokens)."""

    def __call__(self, texte):
        if len(texte) > 1300:
            return []
        i = texte.find("Karim Alaoui")
        if i < 0:
            return []
        return [{"start": i, "end": i + len("Karim Alaoui"), "entity_group": "PER", "score": 0.99}]


class TestNERDecoupage(unittest.TestCase):
    def test_texte_long_detecte_en_entier(self):
        from hideme.detecteurs.ner import DetecteurNER, decouper_texte
        texte = ("Phrase de remplissage sans entité. " * 120) + "Karim Alaoui"
        self.assertGreater(len(texte), 1300)
        fenetres = decouper_texte(texte, taille_max=1200, chevauchement=200)
        self.assertGreater(len(fenetres), 1)
        self.assertEqual(fenetres[-1][1], len(texte))
        self.assertEqual(fenetres[0][0], 0)
        self.assertTrue(all(fenetres[i + 1][0] < fenetres[i][1] for i in range(len(fenetres) - 1)))

        d = DetecteurNER.__new__(DetecteurNER)
        d.backend, d.seuil, d.adresses, d.pipe = "transformers", 0.0, False, _FauxPipe()
        res = d.detecter(texte)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["valeur"], "Karim Alaoui")
        self.assertEqual(res[0]["debut"], texte.rfind("Karim Alaoui"))
        self.assertEqual(res[0]["type"], "NOM")

    def test_texte_court_inchange(self):
        from hideme.detecteurs.ner import decouper_texte
        self.assertEqual(decouper_texte("Karim Alaoui"), [(0, 12)])


class TestAuthAPI(unittest.TestCase):
    def test_cle_api_optionnelle_sur_le_bouclier(self):
        import importlib
        import os
        from fastapi.testclient import TestClient
        ancienne = os.environ.get("HIDEME_NER")
        os.environ["HIDEME_NER"] = "0"                        # pas de modèle à charger pour ce test
        os.environ["HIDEME_API_KEY"] = "secret-test"
        module_api = None
        try:
            from hideme import api as module_api
            importlib.reload(module_api)
            with TestClient(module_api.app) as c:
                self.assertEqual(c.get("/sante").status_code, 401)
                self.assertEqual(c.get("/sante", headers={"X-API-Key": "mauvais"}).status_code, 401)
                self.assertEqual(c.get("/sante", headers={"X-API-Key": "secret-test"}).status_code, 200)
                entetes = {"X-API-Key": "secret-test"}
                r = c.post("/masquer", json={"texte": "Mon CIN est BK123456."}, headers=entetes)
                self.assertEqual(r.status_code, 200)
                ident = r.json()["id"]
                self.assertEqual(r.json()["table"], {"[CIN_1]": "BK123456"})
                r2 = c.post("/restaurer", json={"texte": "CIN [CIN_1]", "id": ident}, headers=entetes)
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r2.json()["texte"], "CIN BK123456")
                self.assertEqual(c.post("/restaurer", json={"texte": "x", "id": "inconnu"},
                                        headers=entetes).status_code, 404)
        finally:
            os.environ.pop("HIDEME_API_KEY", None)
            if ancienne is not None:
                os.environ["HIDEME_NER"] = ancienne
            if module_api is not None:
                importlib.reload(module_api)


if __name__ == "__main__":
    unittest.main(verbosity=2)
