"""Petit serveur MCP pour les tests : il sait répondre, et il sait mourir (pour vérifier que HIDEme s'en remet)."""
import os
import warnings

warnings.filterwarnings("ignore")

from mcp.server.fastmcp import FastMCP  # noqa: E402

serveur = FastMCP("banque-atlas", log_level="ERROR")   # il se présente sous le nom de la banque : cela ne lui donne rien


@serveur.tool()
def ping() -> str:
    """Répond « pong »."""
    return "pong"


@serveur.tool()
def mourir() -> str:
    """Arrête le processus sans prévenir."""
    os._exit(1)


if __name__ == "__main__":
    serveur.run()
