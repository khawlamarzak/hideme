"""
Configuration de HIDEme, lue dans les variables d'environnement (et dans .env en local).

Deux modes :
    production (défaut)  sûr par défaut : clé d'API obligatoire, couche 3 obligatoire, la table de correspondance
                         et les vraies valeurs ne sortent jamais de l'API, pas de page /docs, pas de remise à zéro.
    demo                 pour la soutenance et le développement : tout est visible (table, vraies valeurs, trace),
                         pas de clé, connexion simulée d'un client inventé.

Les règles d'accès (hideme/agent/acces.py) ne dépendent PAS du mode : un outil de compte exige toujours un client
authentifié par la banque, et un CIN écrit dans un message ne prouve jamais rien. Il n'existe aucun réglage pour
les assouplir : jusqu'à la v3.3, la démo acceptait le CIN du message, et un visiteur obtenait le solde de n'importe qui.

Variables :
    HIDEME_MODE=production|demo
    HIDEME_API_KEY               clé attendue dans l'en-tête X-API-Key. En production, si elle manque, une clé
                                 temporaire est créée au démarrage et affichée dans le journal (comme Jupyter).
    HIDEME_RENVOYER_TABLE=0|1    renvoyer la table dans les réponses (défaut : 1 en démo, 0 en production)
    HIDEME_FILET=1|0             filet de sécurité : tout long numéro non reconnu devient [NUMERO_n] (défaut 1)
    HIDEME_AUTORISER_SANS_NER=1  accepter de démarrer en production sans la couche 3 (déconseillé)
    HIDEME_MAX_CARACTERES        taille maximale d'un message (défaut 4000)
    HIDEME_LIMITE_PAR_MINUTE     requêtes par minute et par appelant (défaut 60 ; 0 = pas de limite)
    HIDEME_DUREE_SESSION_S       durée de vie d'une table ou d'une conversation en mémoire (défaut 3600)
    HIDEME_MAX_SESSIONS          nombre maximal de tables / conversations gardées en mémoire (défaut 5000)
    HIDEME_ORIGINES              origines autorisées (CORS), séparées par des virgules (défaut : aucune)
    HIDEME_DELAI_MODELE_S        délai maximal d'un appel au modèle externe (défaut 45)
    HIDEME_ENREGISTRER=0|1       garder les messages, la table et les avis dans une base chiffrée, base.py
                                 (défaut : 1 en démo, 0 en production)
    HIDEME_BASE                  fichier de la base (défaut : runs/hideme.db)
    HIDEME_CLE_BASE              clé de chiffrement Fernet (défaut : créée à côté de la base)
    HIDEME_CONSERVATION_JOURS    durée de garde en jours (défaut 30 ; 0 = sans limite)
    HIDEME_MCP=1|0               1 (défaut) : les outils de la banque sont servis par un serveur MCP, lancé avec le
                                 service (agent/serveur_mcp.py). 0 : l'agent appelle les fonctions directement.
                                 Les règles d'accès sont les mêmes dans les deux cas. Si le serveur MCP ne démarre
                                 pas, le service se replie sur les appels directs et le dit dans /sante.
    HIDEME_ACCORDS=1|0           1 (défaut) : le visa de données, règle R9. Une donnée ne part vers un service tiers,
                                 et une action ne part, qu'après le oui du client (POST /agent/accord). 0 : pas de
                                 demande ; un paramètre « accord » d'un contrat reste alors fermé, comme « jamais ».
    HIDEME_REGISTRE              fichier du registre chaîné des accords (défaut : registre.jsonl, à côté de la base)
Les variables de la couche 3 (HIDEME_NER, HIDEME_NER_MODELE…) et du modèle externe (LLM_FOURNISSEUR…) sont
décrites dans api.py et agent/llm.py.
"""

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def charger_env():
    """Lit le fichier .env à la racine du projet, s'il existe. Ne remplace jamais une variable déjà définie."""
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    except ImportError:
        pass


def _bool(nom, defaut):
    v = os.environ.get(nom)
    return defaut if v is None or v == "" else v.strip().lower() in ("1", "true", "oui", "yes", "on")


def _entier(nom, defaut, minimum=0):
    try:
        return max(minimum, int(os.environ.get(nom, defaut)))
    except ValueError:
        return defaut


@dataclass
class Config:
    mode: str = "production"
    cle_api: str = ""
    cle_generee: bool = False          # vrai si la clé a été créée au démarrage faute de HIDEME_API_KEY
    renvoyer_table: bool = False
    filet: bool = True
    autoriser_sans_ner: bool = False
    max_caracteres: int = 4000
    limite_par_minute: int = 60
    duree_session_s: int = 3600
    max_sessions: int = 5000
    origines: list = field(default_factory=list)
    delai_modele_s: int = 45
    enregistrer: bool = False
    base: str = ""
    cle_base: str = ""
    conservation_jours: int = 30
    mcp: bool = False                  # outils servis par MCP (charger() met 1 par défaut ; les tests restent en direct)
    accords: bool = False              # visa de données, règle R9 (charger() met 1 par défaut)
    registre: str = ""                 # fichier du registre des accords ; vide = en mémoire

    @property
    def demo(self):
        return self.mode == "demo"


def charger():
    charger_env()
    mode = (os.environ.get("HIDEME_MODE") or "production").strip().lower()
    if mode not in ("production", "demo"):
        raise ValueError(f"HIDEME_MODE inconnu : {mode!r} (attendu : production ou demo)")
    demo = mode == "demo"
    cle = (os.environ.get("HIDEME_API_KEY") or "").strip()
    generee = False
    if not cle and not demo:
        cle, generee = secrets.token_urlsafe(24), True
    base = os.environ.get("HIDEME_BASE") or str(Path(__file__).resolve().parents[1] / "runs" / "hideme.db")
    return Config(
        mode=mode,
        cle_api=cle,
        cle_generee=generee,
        renvoyer_table=_bool("HIDEME_RENVOYER_TABLE", demo),
        filet=_bool("HIDEME_FILET", True),
        autoriser_sans_ner=_bool("HIDEME_AUTORISER_SANS_NER", demo),
        max_caracteres=_entier("HIDEME_MAX_CARACTERES", 4000, 1),
        limite_par_minute=_entier("HIDEME_LIMITE_PAR_MINUTE", 60),
        duree_session_s=_entier("HIDEME_DUREE_SESSION_S", 3600, 1),
        max_sessions=_entier("HIDEME_MAX_SESSIONS", 5000, 1),
        origines=[o.strip() for o in (os.environ.get("HIDEME_ORIGINES") or "").split(",") if o.strip()],
        delai_modele_s=_entier("HIDEME_DELAI_MODELE_S", 45, 1),
        enregistrer=_bool("HIDEME_ENREGISTRER", demo),
        base=base,
        cle_base=(os.environ.get("HIDEME_CLE_BASE") or "").strip(),
        conservation_jours=_entier("HIDEME_CONSERVATION_JOURS", 30),
        mcp=_bool("HIDEME_MCP", True),
        accords=_bool("HIDEME_ACCORDS", True),
        registre=os.environ.get("HIDEME_REGISTRE") or str(Path(base).with_name("registre.jsonl")),
    )
