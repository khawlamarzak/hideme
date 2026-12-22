"""
Serveur MCP HIDEme (stdio) — expose les 3 outils simulés de la Banque Atlas.

Lancement direct (transport stdio, aucun port réseau) :
    python -m hideme.plateforme.serveur_mcp

Outils exposés :
    consulter_solde(cin)
    changer_telephone(cin, nouveau_telephone)
    ouvrir_reclamation(cin, sujet)
    reinitialiser_banque()          (outil d'administration caché, pour les tests)

Le serveur ne connaît pas le bouclier : il reçoit des valeurs réelles, comme un
vrai back-office. C'est la passerelle, côté plateforme, qui restaure les arguments.
"""

from mcp.server.fastmcp import FastMCP

from hideme.plateforme.outils import BanqueAtlas

_banque = BanqueAtlas()
mcp = FastMCP("hideme-banque-atlas")


@mcp.tool()
def consulter_solde(cin: str) -> str:
    """Consulter le solde du compte d'un client à partir de sa CIN."""
    return _banque.consulter_solde(cin)


@mcp.tool()
def changer_telephone(cin: str, nouveau_telephone: str) -> str:
    """Changer le numéro de téléphone d'un client identifié par sa CIN."""
    return _banque.changer_telephone(cin, nouveau_telephone)


@mcp.tool()
def ouvrir_reclamation(cin: str, sujet: str) -> str:
    """Ouvrir une réclamation pour un client identifié par sa CIN."""
    return _banque.ouvrir_reclamation(cin, sujet)


@mcp.tool()
def reinitialiser_banque() -> str:
    """Réinitialiser l'état simulé de la banque (outil d'administration)."""
    return _banque.reinitialiser()


if __name__ == "__main__":
    mcp.run(transport="stdio")
