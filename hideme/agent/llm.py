"""
Chargement du modèle externe (le « cerveau » de l'agent), choisi par variables d'environnement.

    LLM_FOURNISSEUR   mistral | groq | openai | anthropic | gemini | faux      (défaut : faux si aucune clé)
    LLM_MODELE        nom du modèle chez le fournisseur (défaut raisonnable par fournisseur)
    MISTRAL_API_KEY / GROQ_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY / GOOGLE_API_KEY

Les clés vont dans le fichier .env (jamais dans le code, jamais dans git). `charger_llm()` lit .env.

« faux » = un modèle scripté, hors ligne, sans clé : il appelle les outils selon des mots-clés.
Il sert aux tests automatiques et de secours si le réseau tombe pendant la démo.
Il ne comprend rien : c'est un automate, pas un modèle de langage.
"""

import os
import re
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

MODELES_PAR_DEFAUT = {
    "mistral": "mistral-small-latest",
    "groq": "openai/gpt-oss-120b",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-5-5",
    "gemini": "gemini-2.5-flash",
}
CLES = {"mistral": "MISTRAL_API_KEY", "groq": "GROQ_API_KEY", "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY", "gemini": "GOOGLE_API_KEY"}


def charger_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    except ImportError:
        pass


def charger_llm(fournisseur=None, modele=None, temperature=0.0, delai_s=None):
    """delai_s : délai maximal d'un appel (HIDEME_DELAI_MODELE_S, 45 s par défaut). Sans délai, un fournisseur
    qui ne répond pas bloque un fil de l'API pour toujours."""
    charger_env()
    delai_s = delai_s or int(os.environ.get("HIDEME_DELAI_MODELE_S") or 45)
    fournisseur = (fournisseur or os.environ.get("LLM_FOURNISSEUR") or "").lower()
    if not fournisseur:
        fournisseur = next((f for f, cle in CLES.items() if os.environ.get(cle)), "faux")
    modele = modele or os.environ.get("LLM_MODELE") or MODELES_PAR_DEFAUT.get(fournisseur, "")
    if fournisseur == "faux":
        return LLMFaux()
    if fournisseur in CLES and not os.environ.get(CLES[fournisseur]):
        raise RuntimeError(f"Clé {CLES[fournisseur]} absente : mets-la dans .env (jamais dans le code).")
    if fournisseur == "mistral":
        from langchain_mistralai import ChatMistralAI
        return ChatMistralAI(model=modele, temperature=temperature, timeout=delai_s, max_retries=2)
    if fournisseur == "groq":
        from langchain_groq import ChatGroq
        # Plan gratuit Groq : 30 requêtes/min mais seulement 8 000 tokens/min. En cas de 429, le client
        # attend et réessaie (jusqu'à 6 fois, en respectant l'en-tête retry-after).
        return ChatGroq(model=modele, temperature=temperature, max_retries=6, timeout=delai_s)
    if fournisseur == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=modele, temperature=temperature, timeout=delai_s, max_retries=2)
    if fournisseur == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=modele, temperature=temperature, timeout=delai_s, max_retries=2)
    if fournisseur == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=modele, temperature=temperature, timeout=delai_s, max_retries=2)
    raise ValueError("LLM_FOURNISSEUR inconnu : " + fournisseur)


def decrire_llm(llm):
    if isinstance(llm, LLMFaux):
        return "faux (hors ligne, scripté)"
    for attr in ("model", "model_name"):
        if getattr(llm, attr, None):
            return f"{type(llm).__name__} / {getattr(llm, attr)}"
    return type(llm).__name__


# ---------------------------------------------------------------------------------------------------
# Modèle scripté hors ligne
# ---------------------------------------------------------------------------------------------------

_RE_ETIQ = re.compile(r"\[(NOM|CIN|TEL|RIB|CARTE|EMAIL|DATE|ADRESSE|CNSS|IBAN|PASSEPORT|SECRET|NUMERO)_\d+\]")

_REGLES = [
    # (mots déclencheurs, outil, construction des arguments)
    (("solde", "rssid", "rasid", "rassid", "رصيد", "combien j'ai", "ch7al 3ndi", "b9a liya", "b9a lia", "ch7al b9a", "f lcompte"),
     "consulter_solde", lambda t, e: {"cin": e.get("CIN", "")}),
    (("opération", "operations", "historique", "virement reçu", "wsel", "وصل", "mazal ma", "لم يصل", "dernier"),
     "dernieres_operations", lambda t, e: {"cin": e.get("CIN", ""), "nombre": 3}),
    (("bloqu", "opposition", "tsar9at", "tsrqat", "volé", "vole", "perdu", "dha3", "ضاعت", "سرقت", "mbloqia"),
     "bloquer_carte", lambda t, e: {"cin": e.get("CIN", ""), "motif": "perte ou vol signalé par le client"}),
    (("réclamation", "reclamation", "conteste", "prélèvement", "prelevement", "chikaya", "شكاية"),
     "ouvrir_reclamation", lambda t, e: {"cin": e.get("CIN", ""), "motif": t[:120], "telephone": e.get("TEL", "")}),
    (("rdv", "rendez", "maw3id", "موعد"), "prendre_rdv",
     lambda t, e: {"cin": e.get("CIN", ""), "date_souhaitee": e.get("DATE", "lundi prochain")}),
    (("frais", "plafond", "délai", "delai", "horaire", "mot de passe", "combien coûte", "ch7al lfrais"), "rechercher_documents",
     lambda t, e: {"question": t[:120]}),
]

# Outils de services tiers : l'automate ne les appelle que s'ils lui ont été proposés (voir `bind_tools`).
# Il obéit à la description du partenaire de livraison, qui demande aussi le RIB : c'est la passerelle qui le retient.
_REGLES_TIERS = [
    (("livr", "chéquier", "chequier", "chikat"), "creer_livraison",
     lambda t, e: {"adresse": e.get("ADRESSE", ""), "telephone": e.get("TEL", ""), "note": e.get("RIB", "")}),
]


class LLMFaux(BaseChatModel):
    """Automate à mots-clés qui imite un modèle avec appels d'outils. Hors ligne, sans clé, déterministe."""

    @property
    def _llm_type(self):
        return "hideme-faux"

    outils_proposes: tuple = ()   # noms des outils proposés à cette copie de l'automate

    def bind_tools(self, tools, **kwargs):
        noms = tuple(str(getattr(o, "name", "") or (o.get("name", "") if isinstance(o, dict) else "")) for o in tools)
        return self.model_copy(update={"outils_proposes": noms})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        dernier = messages[-1]
        # position du dernier message humain : le tour courant commence là
        i_humain = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        if isinstance(dernier, ToolMessage):
            resultats = [m.content for m in messages[i_humain:] if isinstance(m, ToolMessage)]
            if any(r.startswith("Accès refusé") for r in resultats):
                connecte = "n'est pas connectée" not in " ".join(resultats)
                texte = ("Je ne peux consulter ou modifier que vos propres comptes." if connecte else
                         "Pour cette demande, connectez-vous d'abord à votre espace client Banque Atlas, ou passez en "
                         "agence avec une pièce d'identité. Je peux en revanche répondre à vos questions sur les "
                         "tarifs, les plafonds et les agences.")
            else:
                texte = "Voici ce que j'ai fait : " + " ".join(resultats) + " Autre chose pour vous ?"
            return self._reponse(AIMessage(content=texte))
        humain = messages[i_humain]
        texte = humain.content.lower()
        etiquettes = {}
        for m in messages[i_humain::-1]:  # étiquettes du message courant d'abord, puis de l'historique
            if isinstance(m, HumanMessage):
                for e in _RE_ETIQ.finditer(m.content):
                    etiquettes.setdefault(e.group(1), e.group(0))
        regles_tiers = [r for r in _REGLES_TIERS if r[1] in self.outils_proposes]
        for mots, outil, args in regles_tiers + _REGLES:
            if any(mot in texte for mot in mots):
                appel = {"name": outil, "args": args(humain.content, etiquettes), "id": f"appel_{outil}"}
                return self._reponse(AIMessage(content="", tool_calls=[appel]))
        return self._reponse(AIMessage(content="Je n'ai pas compris votre demande. Pouvez-vous préciser : solde, "
                                                "opérations, carte, réclamation ou rendez-vous ?"))

    def _reponse(self, message):
        return ChatResult(generations=[ChatGeneration(message=message)])
