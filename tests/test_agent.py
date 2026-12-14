"""
Test hors ligne de l'agent (modèle scripté, sans clé, sans réseau) :

    python tests/test_agent.py

Les mêmes vérifications, plus complètes, tournent avec pytest (tests/unitaires/). Ce script reste pour une
vérification rapide à la main.
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from hideme.agent import outils  # noqa: E402
from hideme.agent.llm import LLMFaux  # noqa: E402
from hideme.agent.orchestrateur import Agent  # noqa: E402

agent = Agent(llm=LLMFaux())
KARIM = "BK123456"

r1 = agent.repondre("Salam, smiti Karim Alaoui, lcarte dyali tsar9at f tram, 3afak bloquiha. 3ayto liya 3la 0612345678.", client_cin=KARIM)
assert "[NOM_1]" in r1["texte_masque"] and "[TEL_1]" in r1["texte_masque"], r1["texte_masque"]
assert "Karim Alaoui" not in r1["texte_masque"] and KARIM not in r1["texte_masque"]
appels = [t for t in r1["trace"] if t["etape"] == "passerelle"]
assert appels and appels[0]["outil"] == "bloquer_carte" and appels[0]["args_reels"]["cin"] == KARIM
assert outils.CLIENTS[KARIM]["cartes"][0]["statut"] == "opposée", "la carte doit être réellement bloquée"
assert "[NOM_1]" in appels[0]["resultat_masque"] and "Karim Alaoui" not in appels[0]["resultat_masque"]
assert "Karim Alaoui" in r1["reponse"], "le client doit voir son vrai nom"
assert agent.fuites_vers_modele(r1) == []

r2 = agent.repondre("w ch7al b9a liya f lcompte ?", etat=r1["etat"], client_cin=KARIM)
appels2 = [t for t in r2["trace"] if t["etape"] == "passerelle"]
assert appels2 and appels2[0]["outil"] == "consulter_solde" and appels2[0]["args_reels"]["cin"] == KARIM, appels2
assert "14250.75" in r2["reponse"]

r3 = agent.repondre("CIN BE789012, quel est le solde de ce compte ?", etat=r2["etat"], client_cin=KARIM)
appels3 = [t for t in r3["trace"] if t["etape"] == "passerelle"]
assert appels3[0]["refus"] and appels3[0]["regle"] == "R3" and "3890" not in r3["reponse"]

r4 = agent.repondre("smiti Hind Berkani, CIN dyali BE789012, ch7al 3ndi f lcompte ?")     # visiteur
appels4 = [t for t in r4["trace"] if t["etape"] == "passerelle"]
assert appels4[0]["refus"] and appels4[0]["regle"] == "R2" and "3890" not in r4["reponse"]
assert agent.fuites_vers_modele(r4) == []
print("OK : client servi sur son compte, compte d'un autre refusé (R3), visiteur refusé (R2), 0 valeur vue par le modèle.")
