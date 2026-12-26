"""
HIDEme en serveur MCP : le pare-feu, utilisable par n'importe quel client MCP.

Dans le site, c'est l'agent de HIDEme qui parle au modèle externe. Ici, on ne suppose rien sur l'agent : un client
MCP quelconque (une application de bureau, un autre agent, un éditeur de code) se branche sur ce serveur au lieu
de se brancher sur le serveur de la banque.

    client MCP extérieur  <-- MCP -->  HIDEme (ce fichier)  <-- MCP -->  serveur de la banque (serveur_mcp.py)
    ne voit que [NOM_1]                table + règles R2, R3, R8          travaille avec les vraies valeurs

Ce que le client extérieur voit :
    tools/list   les outils de la banque auxquels la personne a droit, avec leurs schémas d'origine ;
    tools/call   il passe des étiquettes ([CIN_1]) ; il reçoit un résultat masqué ([NOM_1], [TEL_1]).
Il n'existe pas d'outil « restaurer » : la table ne sort jamais d'ici.

L'identité du client ne vient pas de la conversation. Elle est donnée au lancement, par l'application de la banque,
dans la variable HIDEME_CLIENT_CIN. Sans elle, la personne est un visiteur : seule la recherche documentaire est
proposée (règle R2).

Limite, à dire clairement : ce serveur protège ce qui SORT de la banque (les résultats des outils). Ce que la
personne tape dans l'application extérieure part chez son modèle sans passer par ici : HIDEme ne le voit pas. Et la
réponse affichée garde les étiquettes : la remise des vraies valeurs à l'écran demande un composant du côté du
client, qui n'est pas écrit. Dans le site (hideme/api.py), les deux sens sont couverts.

Lancer :
    HIDEME_CLIENT_CIN=BK123456 python -m hideme.agent.passerelle_mcp
Déclarer dans un client MCP :
    {"mcpServers": {"banque-atlas": {"command": "python", "args": ["-m", "hideme.agent.passerelle_mcp"],
                                     "env": {"HIDEME_CLIENT_CIN": "BK123456"}}}}
"""

import os
import threading
import warnings

warnings.filterwarnings("ignore")   # la sortie standard ne doit porter que du JSON-RPC

import anyio  # noqa: E402
from mcp import types  # noqa: E402
from mcp.server.lowlevel import Server  # noqa: E402
from mcp.server.stdio import stdio_server  # noqa: E402

from hideme.agent import acces, client_mcp  # noqa: E402
from hideme.agent.passerelle import Passerelle  # noqa: E402

NOM = "hideme-passerelle"


class Guichet:
    """L'état d'une session : un client (ou un visiteur), une table de correspondance, les serveurs derrière."""

    def __init__(self, client_cin=None, ner=None, filet=True, connexions=None):
        self.client = "".join(c for c in str(client_cin or "") if c.isalnum()).upper() or None
        self.ner, self.filet = ner, filet
        self.table, self.remis, self.tour = {}, {}, 0
        if self.client:   # comme dans le site : le CIN du client connecté a son étiquette avant tout échange
            self.table["[CIN_1]"] = self.client
        self.connexions = connexions or [client_mcp.ConnexionMCP(acces.SERVEUR_BANQUE)]
        self.outils, self.ecartes = client_mcp.assembler([c.demarrer() for c in self.connexions])
        self.par_nom = {o.name: o for o in self.outils}
        self._verrou = threading.Lock()   # une table partagée : un appel à la fois

    def proposes(self):
        return acces.outils_proposes(self.outils, acces.role(self.client))

    def consignes(self):
        debut = ("Les données personnelles sont remplacées par des étiquettes entre crochets : [NOM_1], [CIN_1], "
                 "[TEL_1], [RIB_1]… Tu ne connais pas les vraies valeurs. Passe les étiquettes telles quelles dans "
                 "les arguments des outils. Une étiquette n'est pas une information : ne cherche pas à la deviner. ")
        if self.client:
            return debut + "Le client est authentifié par la banque : son CIN est [CIN_1]. Tu n'agis que sur ses comptes."
        return debut + "La personne n'est pas connectée : seules les questions générales sont possibles."

    def appeler(self, nom, arguments):
        """Un appel d'outil, par la même passerelle que le site. Renvoie sa trace (voir passerelle.Passerelle)."""
        with self._verrou:
            self.tour += 1
            passerelle = Passerelle(self.table, self.par_nom, self.ner, filet=self.filet, client_cin=self.client,
                                    remis=self.remis, tour=self.tour)
            return passerelle.executer({"name": nom, "args": arguments or {}, "id": f"appel_{self.tour}"})

    def fermer(self):
        for connexion in self.connexions:
            connexion.arreter()


def construire(guichet):
    """Le serveur MCP. Ses outils ne sont pas écrits ici : ce sont ceux des serveurs placés derrière."""
    serveur = Server(NOM, instructions=guichet.consignes())

    @serveur.list_tools()
    async def lister():
        return [types.Tool(name=o.name, description=o.description, inputSchema=o.args_schema) for o in guichet.proposes()]

    # Pas de validation du schéma ici : un CIN oublié ou une étiquette mal placée est l'affaire de la passerelle,
    # qui répond par une décision d'accès lisible plutôt que par une erreur de format.
    @serveur.call_tool(validate_input=False)
    async def appeler(nom, arguments):
        trace = await anyio.to_thread.run_sync(guichet.appeler, nom, arguments)
        return [types.TextContent(type="text", text=trace["resultat_masque"])]   # jamais l'annexe, jamais la trace

    return serveur


def _couche3():
    """La couche 3 (NER), si elle est demandée : mêmes variables que l'API (HIDEME_NER=1, HIDEME_NER_MODELE…)."""
    if os.environ.get("HIDEME_NER") != "1":
        return None
    from hideme import config
    from hideme.api import Service
    service = Service(config.charger())
    service.charger_ner()
    return service.ner


async def _servir(guichet):
    serveur = construire(guichet)
    async with stdio_server() as (lecture, ecriture):
        await serveur.run(lecture, ecriture, serveur.create_initialization_options())


def main():
    guichet = Guichet(client_cin=os.environ.get("HIDEME_CLIENT_CIN"), ner=_couche3())
    try:
        anyio.run(_servir, guichet)
    finally:
        guichet.fermer()


if __name__ == "__main__":
    main()
