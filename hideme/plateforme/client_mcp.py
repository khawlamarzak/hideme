"""Client MCP synchrone (stdio) avec repli direct si MCP est indisponible."""

import asyncio
import os
import sys
import threading

from hideme.plateforme.config import RACINE
from hideme.plateforme.outils import BanqueAtlas


class ClientMCP:
    """Lance `python -m hideme.plateforme.serveur_mcp` dans un thread + une boucle asyncio."""

    def __init__(self, timeout: float = 30.0):
        self.timeout = timeout
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._session = None
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._erreur: str | None = None

    # ------------------------------------------------------------------ #
    async def _main(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        env = dict(os.environ)
        env["PYTHONPATH"] = str(RACINE) + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "hideme.plateforme.serveur_mcp"],
            cwd=str(RACINE), env=env,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                self._session = session
                self._ready.set()
                while not self._stop.is_set():
                    await asyncio.sleep(0.05)

    def _thread_main(self):
        boucle = asyncio.new_event_loop()
        asyncio.set_event_loop(boucle)
        self._loop = boucle
        try:
            boucle.run_until_complete(self._main())
        except BaseException as e:  # noqa: BLE001 - on garde l'erreur pour l'appelant
            self._erreur = f"{type(e).__name__}: {e}"
        finally:
            self._ready.set()
            try:
                boucle.close()
            except Exception:  # noqa: BLE001
                pass

    def demarrer(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._ready.clear()
        self._erreur = None
        self._thread = threading.Thread(target=self._thread_main, daemon=True, name="hideme-mcp")
        self._thread.start()
        if not self._ready.wait(timeout=self.timeout):
            raise RuntimeError("le serveur MCP ne démarre pas (timeout)")
        if self._erreur:
            raise RuntimeError("serveur MCP : " + self._erreur)

    def appeler(self, nom: str, arguments: dict) -> str:
        self.demarrer()
        futur = asyncio.run_coroutine_threadsafe(
            self._session.call_tool(nom, {k: str(v) for k, v in arguments.items()}), self._loop)
        resultat = futur.result(timeout=self.timeout)
        textes = [getattr(c, "text", "") for c in resultat.content if getattr(c, "text", None) is not None]
        texte = "\n".join(textes)
        if getattr(resultat, "isError", False):
            raise RuntimeError(texte or f"outil MCP {nom} en erreur")
        return texte

    def arreter(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def lister_outils(self) -> list[str]:
        self.demarrer()
        futur = asyncio.run_coroutine_threadsafe(self._session.list_tools(), self._loop)
        return [t.name for t in futur.result(timeout=self.timeout).tools]


class OutilsDirects:
    """Même interface que ClientMCP, sans sous-processus (secours / tests)."""

    def __init__(self):
        self.banque = BanqueAtlas()

    def demarrer(self):
        return None

    def appeler(self, nom: str, arguments: dict) -> str:
        if nom == "reinitialiser_banque":
            return self.banque.reinitialiser()
        fonc = getattr(self.banque, nom, None)
        if fonc is None:
            raise RuntimeError(f"outil inconnu : {nom}")
        return fonc(**{k: str(v) for k, v in arguments.items()})

    def arreter(self):
        return None

    def lister_outils(self) -> list[str]:
        return ["consulter_solde", "changer_telephone", "ouvrir_reclamation", "reinitialiser_banque"]
