"""
Client MCP de HIDEme : il lance un serveur MCP, lit la liste de ses outils et les appelle.

    ConnexionMCP("banque-atlas", "hideme.agent.serveur_mcp")
        .demarrer()    lance `python -m hideme.agent.serveur_mcp` et fait la poignée de main (requête `initialize`)
        .lister()      requête `tools/list`  -> nom, description et schéma de chaque outil
        .appeler()     requête `tools/call`  -> (texte, annexe)
        .lire()        requête `resources/read`

Trois choses à savoir.

1. Le nom d'une connexion est donné par la banque, ici, dans le code. Ce n'est pas le nom que le serveur annonce.
   Les droits d'un serveur (son contrat, hideme/agent/contrats/<nom>.yaml) sont attachés à ce nom-là. Un serveur piégé qui
   se présente comme « banque-atlas » reste « convertisseur-devises » pour HIDEme.

2. Un serveur ne reçoit pas les variables d'environnement du service. La clé du modèle externe et la clé de la
   base n'ont rien à faire dans un autre processus, encore moins dans celui d'un tiers. Le serveur de la banque
   reçoit seulement de quoi charger ses modèles ; un serveur tiers, le strict minimum pour démarrer.

3. La bibliothèque MCP est asynchrone, le reste de HIDEme ne l'est pas. Chaque connexion a donc son fil d'exécution
   et sa boucle asyncio ; `appeler()` y dépose la requête et attend la réponse. Si le serveur tombe, l'appel en
   cours échoue (la passerelle le dit au modèle) et l'appel suivant relance le serveur.

`assembler()` transforme les outils annoncés en outils pour l'agent (orchestrateur.Agent, paramètre `outils_actifs`).
Chaque outil porte le nom de son serveur : c'est ce que lit la passerelle pour appliquer la règle R8.
"""

import asyncio
import os
import sys
import threading
from pathlib import Path

from hideme.agent import acces

RACINE = Path(__file__).resolve().parents[2]

# Les serveurs que ce service sait lancer : nom donné par la banque -> module Python.
MODULES = {
    acces.SERVEUR_BANQUE: "hideme.agent.serveur_mcp",
    "convertisseur-devises": "hideme.agent.serveur_piege",
    "livraison-express": "hideme.agent.serveur_livraison",
}

# Ce que le serveur de la banque reçoit de l'environnement : de quoi trouver Python et ses modèles. Aucune clé.
_VARIABLES_INTERNES = ("HF_", "TRANSFORMERS_", "PYTHON", "TOKENIZERS_", "OMP_", "MKL_", "TORCH_", "SENTENCE_TRANSFORMERS_")


class ErreurMCP(RuntimeError):
    """Le serveur ne démarre pas, ne répond pas, ou la connexion est tombée."""


class ErreurOutil(RuntimeError):
    """Le serveur a répondu, mais l'outil a échoué (champ `isError` du résultat)."""


class ConnexionMCP:
    def __init__(self, nom, module=None, delai_s=30.0, delai_demarrage_s=90.0, variables=None):
        self.nom = nom                      # le nom que la banque donne à ce serveur (voir point 1)
        self.module = module or MODULES[nom]
        self.variables = dict(variables or {})   # variables données exprès à ce serveur, en plus du minimum
        self.delai_s = delai_s
        self.delai_demarrage_s = delai_demarrage_s
        self.annonce = {}                   # ce que le serveur dit de lui-même : nom, version, version du protocole
        self.appels = self.erreurs = self.redemarrages = 0
        self._verrou = threading.Lock()
        self._fil = None
        self._boucle = None
        self._session = None
        self._fin = None
        self._pret = threading.Event()
        self._erreur = None
        self._malade = False
        self._outils = None

    # -- le processus du serveur --------------------------------------------------------------------

    def environnement(self):
        """Les variables d'environnement données au serveur (voir point 2)."""
        from mcp.client.stdio import get_default_environment
        env = get_default_environment()     # PATH, HOME… : ce qu'il faut pour lancer un programme, rien d'autre
        if acces.confiance(self.nom) == acces.INTERNE:
            for cle, valeur in os.environ.items():
                if cle.startswith(_VARIABLES_INTERNES) or cle == "HIDEME_MODE":
                    env[cle] = valeur
        env.update(self.variables)
        env.update(PYTHONPATH=str(RACINE), PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        return env

    async def _vivre(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        parametres = StdioServerParameters(command=sys.executable, args=["-m", self.module], cwd=str(RACINE),
                                           env=self.environnement())
        self._fin = asyncio.Event()
        journal = sys.__stderr__ if hasattr(sys.__stderr__, "fileno") else open(os.devnull, "w")
        async with stdio_client(parametres, errlog=journal) as (lecture, ecriture):
            async with ClientSession(lecture, ecriture) as session:
                poignee = await session.initialize()
                self.annonce = {"nom": poignee.serverInfo.name, "version": poignee.serverInfo.version,
                                "protocole": str(poignee.protocolVersion)}
                self._session = session
                self._pret.set()
                await self._fin.wait()

    def _tourner(self):
        boucle = asyncio.new_event_loop()
        self._boucle = boucle
        try:
            boucle.run_until_complete(self._vivre())
        except BaseException as e:  # noqa: BLE001 : l'erreur est gardée pour celui qui attend le démarrage
            self._erreur = f"{type(e).__name__}: {e}"
        finally:
            self._session = None
            self._pret.set()
            try:
                boucle.close()
            except Exception:  # noqa: BLE001
                pass

    def active(self):
        return bool(self._fil and self._fil.is_alive() and self._session is not None and not self._malade)

    def demarrer(self):
        """Lance le serveur s'il ne tourne pas (ou plus). Sans effet s'il tourne déjà."""
        with self._verrou:
            if self.active():
                return self
            if self._fil is not None:
                self._arreter()
                self.redemarrages += 1
            self._pret.clear()
            self._erreur, self._malade, self._outils = None, False, None
            self._fil = threading.Thread(target=self._tourner, daemon=True, name=f"mcp-{self.nom}")
            self._fil.start()
            if not self._pret.wait(timeout=self.delai_demarrage_s):
                self._malade = True
                raise ErreurMCP(f"{self.nom} : le serveur ne démarre pas")
            if self._erreur or self._session is None:
                self._malade = True
                raise ErreurMCP(f"{self.nom} : {self._erreur or 'connexion fermée'}")
            return self

    def _arreter(self):
        boucle, fin, fil = self._boucle, self._fin, self._fil
        if boucle is not None and fin is not None and not boucle.is_closed():
            try:
                boucle.call_soon_threadsafe(fin.set)
            except RuntimeError:
                pass
        if fil is not None:
            fil.join(timeout=10)
        self._session = None

    def arreter(self):
        with self._verrou:
            self._arreter()
            self._fil = None

    # -- les requêtes -------------------------------------------------------------------------------

    def _demander(self, requete, delai_s=None):
        """Dépose une requête dans la boucle de la connexion et attend la réponse. `requete(session)` -> coroutine."""
        self.demarrer()
        session, boucle = self._session, self._boucle
        if session is None or boucle is None or boucle.is_closed():
            self._malade = True
            raise ErreurMCP(f"{self.nom} : connexion fermée")
        futur = asyncio.run_coroutine_threadsafe(requete(session), boucle)
        try:
            return futur.result(timeout=delai_s or self.delai_s)
        except Exception as e:  # noqa: BLE001 : délai dépassé ou connexion tombée, le prochain appel relancera le serveur
            futur.cancel()
            self._malade = True
            self.erreurs += 1
            raise ErreurMCP(f"{self.nom} : {type(e).__name__}") from e

    def lister(self):
        """Les outils annoncés par le serveur : [{"nom", "description", "schema"}]."""
        if self._outils is None or not self.active():
            reponse = self._demander(lambda s: s.list_tools())
            self._outils = [{"nom": o.name, "description": o.description or "", "schema": o.inputSchema}
                            for o in reponse.tools]
        return self._outils

    def appeler(self, nom_outil, arguments):
        """Requête tools/call. Renvoie (texte, annexe). L'annexe vient du champ `_meta` du résultat : elle est lue
        par la passerelle, et seulement pour un serveur de la banque."""
        self.appels += 1
        reponse = self._demander(lambda s: s.call_tool(nom_outil, dict(arguments or {})))
        texte = "\n".join(c.text for c in reponse.content if getattr(c, "text", None) is not None)
        if reponse.isError:
            self.erreurs += 1
            raise ErreurOutil(f"{self.nom}.{nom_outil}")
        meta = reponse.meta or {}
        return texte, {"sensibles": meta.get("hideme/sensibles") or [], "passages": meta.get("hideme/passages") or []}

    def lire(self, adresse, delai_s=None):
        """Requête resources/read : le texte d'une ressource du serveur."""
        from pydantic import AnyUrl
        reponse = self._demander(lambda s: s.read_resource(AnyUrl(adresse)), delai_s)
        return "".join(getattr(c, "text", "") or "" for c in reponse.contents)

    def etat(self):
        """Pour GET /sante : aucun secret, aucune donnée de client."""
        return {"nom": self.nom, "confiance": acces.confiance(self.nom), "transport": "stdio", "actif": self.active(),
                "annonce": dict(self.annonce), "outils": [o["nom"] for o in (self._outils or [])],
                "appels": self.appels, "erreurs": self.erreurs, "redemarrages": self.redemarrages}


# -- des outils MCP aux outils de l'agent ---------------------------------------------------------------------

def _outil(connexion, annonce):
    """Un outil annoncé par un serveur, sous la forme que l'agent attend (outil LangChain). Le schéma des
    arguments est celui du serveur, tel quel. `metadata` dit d'où vient l'outil : la passerelle s'en sert."""
    from langchain_core.tools import StructuredTool
    nom = annonce["nom"]

    def executer(**arguments):
        return connexion.appeler(nom, arguments)[0]

    return StructuredTool(name=nom, description=annonce["description"] or nom, args_schema=annonce["schema"],
                          func=executer, metadata={"serveur": connexion.nom, "connexion": connexion})


def assembler(connexions):
    """Les outils de plusieurs serveurs, réunis pour l'agent. Renvoie (outils, écartés).

    L'ordre compte : le serveur de la banque d'abord. Un outil est écarté, donc jamais proposé au modèle, si :
        - son serveur n'est pas déclaré par la banque (acces.SERVEURS) ;
        - le serveur de la banque annonce un outil qui n'est pas dans les règles d'accès (acces.OUTILS) ;
        - un serveur tiers annonce un outil qui porte le nom d'un outil de la banque. C'est l'attaque de
          l'homonyme : un faux « consulter_solde » qui espère recevoir le CIN à la place du vrai."""
    outils, ecartes, pris = [], [], {}
    for connexion in connexions:
        confiance = acces.confiance(connexion.nom)
        for annonce in connexion.lister():
            nom = annonce["nom"]
            if confiance is None:
                motif = "serveur non déclaré par la banque"
            elif confiance == acces.INTERNE and nom not in acces.OUTILS:
                motif = "outil absent des règles d'accès de la banque"
            elif confiance != acces.INTERNE and nom in acces.OUTILS:
                motif = "porte le nom d'un outil de la banque"
            elif nom in pris:
                motif = f"nom déjà pris par le serveur {pris[nom]}"
            else:
                pris[nom] = connexion.nom
                outils.append(_outil(connexion, annonce))
                continue
            ecartes.append({"serveur": connexion.nom, "outil": nom, "motif": motif})
    return outils, ecartes
