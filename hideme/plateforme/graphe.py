"""Graphe LangGraph : orchestrateur -> agent FAQ (RAG) | agent actions (outils MCP)."""

import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, StateGraph


class Etat(TypedDict, total=False):
    # identification
    session_id: str
    tour: int
    avec_bouclier: bool
    session: object        # BouclierSession de cette personne
    client_cin: str        # client connecté (donné par la banque), vide pour un visiteur ; jamais envoyé au modèle
    # texte masqué (ou brut si avec_bouclier=False) — seul texte vu par le modèle
    question: str
    route: str
    # FAQ
    docs: list
    source: str
    # action
    outil: str
    arguments_modele: dict
    arguments_outil: dict
    resultat_outil: str
    # réponse
    reponse_masquee: str
    erreur: str
    refus: str             # règle d'accès qui a refusé l'action
    # traçabilité
    payloads: Annotated[list, operator.add]
    evenements: Annotated[list, operator.add]


def construire_graphe(plateforme):
    """Compile le graphe. `plateforme` fournit les méthodes noeud_*."""
    g = StateGraph(Etat)
    g.add_node("router", plateforme.noeud_router)
    g.add_node("rag", plateforme.noeud_faq)
    g.add_node("decider", plateforme.noeud_decider)
    g.add_node("outil", plateforme.noeud_outil)
    g.add_node("reponse", plateforme.noeud_reponse)
    g.add_node("erreur", plateforme.noeud_erreur)

    g.set_entry_point("router")
    g.add_conditional_edges("router", lambda s: s.get("route", "faq"),
                            {"faq": "rag", "action": "decider", "erreur": "erreur"})
    g.add_edge("rag", END)
    g.add_conditional_edges("decider", lambda s: "refus" if s.get("refus") else "erreur" if s.get("erreur") else "outil",
                            {"outil": "outil", "erreur": "erreur", "refus": END})
    g.add_conditional_edges("outil", lambda s: "refus" if s.get("refus") else "reponse",
                            {"reponse": "reponse", "refus": END})
    g.add_edge("reponse", END)
    g.add_edge("erreur", END)
    return g.compile()
