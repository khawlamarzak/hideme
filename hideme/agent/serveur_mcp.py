"""
Serveur MCP de la « Banque Atlas » : le système d'information de la banque, vu à travers le protocole MCP.

MCP (Model Context Protocol) est une façon standard de proposer des outils à un modèle. Un serveur annonce ses outils
(requête `tools/list`) et les exécute (requête `tools/call`). Les messages sont du JSON-RPC ; ici ils passent par
l'entrée et la sortie standard du processus (transport « stdio »).

    HIDEme (client MCP)  --- tools/call consulter_solde {"cin": "BK123456"} --->  ce serveur
    HIDEme (client MCP)  <--- "Solde du compte de Karim Alaoui…" + annexe -----   ce serveur

Ce serveur est DANS la banque. Il travaille avec les vraies valeurs. Il n'est jamais joint directement par le modèle
externe : entre les deux, il y a la passerelle (passerelle.py), qui ouvre les étiquettes dans les arguments (règle
R8) et masque les résultats.

Les six outils sont ceux de outils.py. Ce fichier ne refait pas leur travail : il les publie.

L'annexe (`_meta` du résultat, hors du texte) sert à la passerelle, pas au modèle :
    hideme/sensibles   les champs que la banque SAIT sensibles dans cette réponse (nom du titulaire, bénéficiaire
                       d'un virement…). La passerelle les inscrit dans la table avant de masquer : ils sont masqués
                       à coup sûr, sans dépendre d'un détecteur.
    hideme/passages    les passages trouvés par la recherche documentaire (source, section, score), pour la trace.

Lancer seul, pour voir le protocole :
    python -m hideme.agent.serveur_mcp          # attend des messages JSON-RPC sur l'entrée standard
"""

import json
import os
import warnings

warnings.filterwarnings("ignore")   # ce qui s'écrit sur la sortie standard doit être du JSON-RPC, rien d'autre

from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.types import CallToolResult, TextContent  # noqa: E402

from hideme.agent import outils  # noqa: E402

NOM = "banque-atlas"
serveur = FastMCP(NOM, log_level="WARNING", instructions=(
    "Système d'information de la Banque Atlas (données inventées). Les outils de compte prennent le CIN du client. "
    "Ce serveur manipule de vraies valeurs : il se place derrière la passerelle HIDEme, jamais face à un modèle externe."))


def _reponse(texte, sensibles=None, passages=None):
    annexe = {}
    if sensibles:
        annexe["hideme/sensibles"] = [[type_, valeur] for type_, valeur in sensibles]
    if passages:
        annexe["hideme/passages"] = passages
    return CallToolResult(content=[TextContent(type="text", text=str(texte))], _meta=annexe or None)


def _compte(nom_outil, texte, cin):
    return _reponse(texte, sensibles=outils.declarer_sensibles(nom_outil, {"cin": cin}))


@serveur.tool(description=outils.consulter_solde.description)
def consulter_solde(cin: str) -> CallToolResult:
    return _compte("consulter_solde", outils.consulter_solde.func(cin), cin)


@serveur.tool(description=outils.dernieres_operations.description)
def dernieres_operations(cin: str, nombre: int = 3) -> CallToolResult:
    return _compte("dernieres_operations", outils.dernieres_operations.func(cin, nombre), cin)


@serveur.tool(description=outils.bloquer_carte.description)
def bloquer_carte(cin: str, motif: str = "perte ou vol") -> CallToolResult:
    return _compte("bloquer_carte", outils.bloquer_carte.func(cin, motif), cin)


@serveur.tool(description=outils.ouvrir_reclamation.description)
def ouvrir_reclamation(cin: str, motif: str, telephone: str = "") -> CallToolResult:
    return _compte("ouvrir_reclamation", outils.ouvrir_reclamation.func(cin, motif, telephone), cin)


@serveur.tool(description=outils.prendre_rdv.description)
def prendre_rdv(cin: str, date_souhaitee: str, agence: str = "") -> CallToolResult:
    return _compte("prendre_rdv", outils.prendre_rdv.func(cin, date_souhaitee, agence), cin)


@serveur.tool(description=outils.rechercher_documents.description)
def rechercher_documents(question: str) -> CallToolResult:
    from hideme.agent import rag
    texte = outils.rechercher_documents.func(question)
    passages = [{"source": r["source"], "section": r["section"], "score": r["score"], "texte": r["texte"][:300]}
                for r in rag.derniers_resultats()]
    return _reponse(texte, passages=passages)


@serveur.resource("banque://documents/etat", mime_type="application/json")
def etat_documents() -> str:
    """Taille de la base documentaire et méthode de recherche. Charge la base si elle ne l'est pas encore."""
    from hideme.agent import rag
    base = rag.base()
    return json.dumps({"passages": len(base.passages), "backend": base.backend}, ensure_ascii=False)


if os.environ.get("HIDEME_MODE", "").strip().lower() == "demo":
    # Outil d'administration, publié seulement en démonstration. Il n'est pas dans acces.OUTILS : il n'est donc
    # jamais proposé au modèle, et la passerelle refuserait de l'appeler. Seule l'API s'en sert (POST /reinitialiser).
    @serveur.tool()
    def reinitialiser_banque() -> str:
        """Remet la banque de démonstration dans son état de départ (cartes actives, aucun ticket)."""
        outils.reinitialiser()
        return "Banque de démonstration remise à zéro."


if __name__ == "__main__":
    serveur.run()   # transport stdio : JSON-RPC sur l'entrée et la sortie standard
