"""HIDEme — plateforme multi-agents (Banque Atlas, données fictives).

Composants :
    config.py            réglages (variables d'environnement)
    session_bouclier.py  table de correspondance persistante par conversation
    outils.py            les 3 outils simulés + leur état (Banque Atlas)
    serveur_mcp.py       serveur MCP stdio (FastMCP)
    client_mcp.py        client MCP (thread + asyncio), fallback direct
    passerelle.py        restaure les arguments, masque les résultats
    llm.py               MockLLM déterministe + client OpenAI-compatible optionnel
    rag.py               recherche TF-IDF (char n-grams) sur les 20 documents
    journal.py           journal JSONL de chaque étape
    graphe.py            orchestrateur + agents FAQ / actions (LangGraph)
    service.py           facade Platform : chat(), reset(), sante()
    api_plateforme.py    API FastAPI (port 8001)
"""

__all__ = ["service"]
