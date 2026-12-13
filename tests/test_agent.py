"""
Tests de l'agent avec le modèle scripté hors ligne (aucune clé, aucun réseau).

    python tests/test_agent.py

Ce qui est vérifié :
  1. le modèle externe ne voit aucune valeur de la table (noms, CIN, téléphones) ;
  2. la passerelle restaure bien les vraies valeurs avant d'appeler l'outil (la carte est réellement bloquée) ;
  3. le client reçoit la réponse avec les vraies valeurs ;
  4. la conversation garde la même table d'un message à l'autre (le CIN du 1er message sert au 2e).
Les fuites « hors table » (nom d'un tiers dans un résultat d'outil, non détecté sans couche 3) sont affichées,
pas bloquantes ici : elles se mesurent avec la couche 3 dans Docker (tests/demo_agent.py --ner).
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from hideme.agent import outils  # noqa: E402
from hideme.agent.llm import LLMFaux  # noqa: E402
from hideme.agent.orchestrateur import Agent  # noqa: E402

agent = Agent(llm=LLMFaux())

r1 = agent.repondre("Salam, smiti Karim Alaoui, CIN dyali BK123456, lcarte dyali tsar9at f tram, 3afak bloquiha. 3ayto liya 3la 0612345678.")
assert "[NOM_1]" in r1["texte_masque"] and "[CIN_1]" in r1["texte_masque"] and "[TEL_1]" in r1["texte_masque"], r1["texte_masque"]
assert "Karim Alaoui" not in r1["texte_masque"] and "BK123456" not in r1["texte_masque"]
appels = [t for t in r1["trace"] if t["etape"] == "passerelle"]
assert appels and appels[0]["outil"] == "bloquer_carte"
assert appels[0]["args_masques"]["cin"] == "[CIN_1]" and appels[0]["args_reels"]["cin"] == "BK123456"
assert outils.CLIENTS["BK123456"]["cartes"][0]["statut"] == "opposée", "la carte doit être réellement bloquée"
assert "[NOM_1]" in appels[0]["resultat_masque"] and "Karim Alaoui" not in appels[0]["resultat_masque"]
assert "Karim Alaoui" in r1["reponse"], "le client doit voir son vrai nom"
fuites_table = [f for f in agent.fuites_vers_modele(r1) if not f[0].startswith("(hors table)")]
assert fuites_table == [], fuites_table

r2 = agent.repondre("w ch7al b9a liya f lcompte ?", etat=r1["etat"])
appels2 = [t for t in r2["trace"] if t["etape"] == "passerelle"]
assert appels2 and appels2[0]["outil"] == "consulter_solde" and appels2[0]["args_reels"]["cin"] == "BK123456", appels2
assert "14250.75" in r2["reponse"]
assert r2["table"]["[CIN_1]"] == "BK123456"

r3 = agent.repondre("Bonjour, je m'appelle Hind Berkani, CIN BE789012, pouvez-vous vérifier mes dernières opérations ?", etat=r2["etat"])
assert "[NOM_2]" in r3["texte_masque"] and "[CIN_2]" in r3["texte_masque"]
hors_table = [f for f in agent.fuites_vers_modele(r3) if f[0].startswith("(hors table)")]
print("fuites hors table sans couche 3 (attendues sans NER, à remesurer dans Docker) :", hors_table)
fuites_table = [f for f in agent.fuites_vers_modele(r3) if not f[0].startswith("(hors table)")]
assert fuites_table == [], fuites_table
print("OK : 3 tours, 0 valeur de la table vue par le modèle, outils appelés avec les vraies valeurs, client servi.")
