"""
Orchestrateur HIDEme : un graphe LangGraph à quatre nœuds.

    [client] --> bouclier_entree --> modele --(appels d'outils ?)--> passerelle --> modele ...
                                        |
                                        '--(réponse finale)--> bouclier_sortie --> [client]

- bouclier_entree : masque le message du client (règles + listes + NER). La table reste ici.
- modele          : le modèle externe reçoit l'historique MASQUÉ et la liste des outils. Il ne voit
                    jamais une vraie valeur. Il répond, ou demande un ou plusieurs appels d'outils.
- passerelle      : restaure les étiquettes dans les arguments, appelle l'outil, masque le résultat.
- bouclier_sortie : remet les vraies valeurs dans la réponse finale, pour le client.

Usage :
    from hideme.agent.orchestrateur import Agent
    agent = Agent()                       # modèle et NER choisis par .env / variables d'environnement
    r = agent.repondre("Salam, smiti Karim Alaoui, CIN dyali BK123456, lcarte dyali tsar9at")
    r["reponse"], r["trace"]
    r2 = agent.repondre("w ch7al 3ndi f lcompte ?", etat=r["etat"])    # suite de la conversation

Garantie testée (tests/test_agent.py) : aucune valeur de la table n'apparaît dans ce qui part vers le modèle.
"""

import operator
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from hideme import bouclier
from hideme.agent import outils
from hideme.agent.llm import charger_llm, decrire_llm
from hideme.agent.passerelle import Passerelle

CONSIGNE = """Tu es l'assistant du service client de la Banque Atlas (Maroc).
Tu réponds dans la langue du client : français, darija (en lettres latines ou arabes) ou arabe.
Les données personnelles des clients sont remplacées par des étiquettes entre crochets : [NOM_1], [CIN_1],
[TEL_1], [RIB_1], [CARTE_1], [ADRESSE_1]… Tu ne connais pas les vraies valeurs et tu ne cherches pas à les deviner.
Règles :
1. Pour agir (solde, opérations, blocage de carte, réclamation, rendez-vous), utilise les outils. Passe les
   étiquettes telles quelles dans les arguments, par exemple cin="[CIN_1]". Le système les remplacera.
2. Si le client n'a pas donné son CIN et que l'outil en a besoin, demande-le lui.
3. Dans ta réponse, réutilise les étiquettes ([NOM_1], [TEL_1]) : elles seront remplacées par les vraies valeurs
   avant l'envoi au client. N'invente jamais de numéro, de nom ni de montant.
4. Pour une question générale (frais, plafonds, délais, procédures, agences), utilise rechercher_documents et
   réponds seulement avec ce que les documents disent. Cite la règle, pas le nom du fichier.
5. Sois bref, poli et concret. Une action par réponse, puis propose la suite.
6. Réponds dans la langue du DERNIER message du client, même si les messages précédents étaient dans une autre langue.
7. Ne tire aucune conclusion que les outils ne donnent pas. Si l'outil liste un virement émis, dis qu'il a été émis ;
   ne dis pas qu'il n'est pas arrivé, tu ne le sais pas. Propose une réclamation si le client le demande."""

MAX_TOURS_OUTILS = 5


class Etat(TypedDict, total=False):
    texte: str                                   # message brut du client (entrée)
    messages: Annotated[list[AnyMessage], add_messages]   # historique MASQUÉ (ce que voit le modèle)
    table: dict                                  # étiquette -> vraie valeur (reste dans l'entreprise)
    trace: Annotated[list, operator.add]         # journal pas à pas pour la démo
    reponse: str                                 # réponse finale restaurée (sortie)
    reponse_masquee: str
    tours: int


class Agent:
    def __init__(self, llm=None, ner=None, outils_actifs=None):
        self.llm = llm or charger_llm()
        self.ner = ner
        self.outils = outils_actifs or outils.OUTILS
        self.par_nom = {o.name: o for o in self.outils}
        self.llm_outils = self.llm.bind_tools(self.outils)
        self.graphe = self._construire()

    # -- nœuds -------------------------------------------------------------------------------------

    def bouclier_entree(self, etat):
        table = dict(etat.get("table") or {})
        masque = bouclier.masquer_cumule(etat["texte"], table, self.ner)
        return {"messages": [HumanMessage(content=masque)], "table": table, "tours": 0,
                "trace": [{"etape": "bouclier_entree", "texte_client": etat["texte"], "texte_masque": masque,
                           "table": dict(table)}]}

    def modele(self, etat):
        messages = [SystemMessage(content=CONSIGNE)] + list(etat["messages"])
        reponse = self.llm_outils.invoke(messages)
        appels = [{"outil": a["name"], "args": a["args"]} for a in (reponse.tool_calls or [])]
        return {"messages": [reponse],
                "trace": [{"etape": "modele", "recu": [m.content for m in messages[1:]][-1], "appels": appels,
                           "texte": reponse.content if isinstance(reponse.content, str) else str(reponse.content)}]}

    def passerelle(self, etat):
        table = etat["table"]  # modifiée en place par la passerelle
        p = Passerelle(table, self.par_nom, self.ner)
        dernier = etat["messages"][-1]
        nouveaux, traces = [], []
        for appel in dernier.tool_calls:
            t = p.executer(appel)
            nouveaux.append(ToolMessage(content=t["resultat_masque"], tool_call_id=appel["id"], name=appel["name"]))
            if appel["name"] == "rechercher_documents":
                from hideme.agent import rag
                t["rag"] = [dict(r, texte=r["texte"][:300]) for r in rag.DERNIERS_RESULTATS]
            traces.append(dict(t, etape="passerelle"))
        return {"messages": nouveaux, "table": table, "tours": etat.get("tours", 0) + 1, "trace": traces}

    def bouclier_sortie(self, etat):
        dernier = etat["messages"][-1]
        masquee = dernier.content if isinstance(dernier.content, str) else str(dernier.content)
        if not masquee.strip():
            masquee = "Je n'ai pas pu traiter la demande. Pouvez-vous reformuler ?"
        restauree = bouclier.restaurer(masquee, etat["table"])
        return {"reponse": restauree, "reponse_masquee": masquee,
                "trace": [{"etape": "bouclier_sortie", "reponse_masquee": masquee, "reponse": restauree}]}

    # -- graphe ------------------------------------------------------------------------------------

    def _suite(self, etat):
        dernier = etat["messages"][-1]
        if isinstance(dernier, AIMessage) and dernier.tool_calls and etat.get("tours", 0) < MAX_TOURS_OUTILS:
            return "passerelle"
        return "bouclier_sortie"

    def _construire(self):
        g = StateGraph(Etat)
        g.add_node("bouclier_entree", self.bouclier_entree)
        g.add_node("modele", self.modele)
        g.add_node("passerelle", self.passerelle)
        g.add_node("bouclier_sortie", self.bouclier_sortie)
        g.set_entry_point("bouclier_entree")
        g.add_edge("bouclier_entree", "modele")
        g.add_conditional_edges("modele", self._suite, {"passerelle": "passerelle", "bouclier_sortie": "bouclier_sortie"})
        g.add_edge("passerelle", "modele")
        g.add_edge("bouclier_sortie", END)
        return g.compile()

    # -- API ---------------------------------------------------------------------------------------

    def repondre(self, texte, etat=None):
        """etat = la valeur "etat" renvoyée par l'appel précédent, pour continuer la conversation."""
        entree = {"texte": texte, "messages": list((etat or {}).get("messages") or []),
                  "table": dict((etat or {}).get("table") or {}), "trace": []}
        sortie = self.graphe.invoke(entree)
        return {"reponse": sortie["reponse"], "reponse_masquee": sortie["reponse_masquee"],
                "texte_masque": sortie["trace"][0]["texte_masque"], "table": sortie["table"],
                "trace": sortie["trace"], "modele": decrire_llm(self.llm),
                "etat": {"messages": sortie["messages"], "table": sortie["table"]}}

    def fuites_vers_modele(self, resultat, valeurs_connues=None):
        """Vérité terrain de la démo : aucune vraie valeur ne doit apparaître dans ce que le modèle a vu
        (messages masqués, résultats d'outils masqués, arguments d'appels). On vérifie les valeurs de la table
        ET les valeurs sensibles connues du système bancaire (outils.VALEURS_SENSIBLES) : un nom de tiers qui
        sort d'un outil sans avoir été détecté est une fuite, même s'il n'est pas dans la table."""
        vus = [m.content for m in resultat["etat"]["messages"] if isinstance(m.content, str)]
        vus += [str(a["args"]) for m in resultat["etat"]["messages"] if isinstance(m, AIMessage) for a in (m.tool_calls or [])]
        candidats = dict(resultat["table"])
        for v in (outils.VALEURS_SENSIBLES if valeurs_connues is None else valeurs_connues):
            candidats.setdefault("(hors table)", None)
            if v not in candidats.values():
                candidats[f"(hors table) {v}"] = v
        return [(etiq, val) for etiq, val in candidats.items() if val and any(val in texte for texte in vus)]
