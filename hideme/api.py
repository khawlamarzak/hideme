"""
API de HIDEme (FastAPI) : le bouclier, l'agent, et l'interface.

Routes :
    GET  /sante          état du service (public : sert aux sondes de santé du conteneur)
    POST /masquer        {"texte", "id"?}                 -> {"id", "texte_masque", "entites", "types", "version"}
                         `id` continue une table existante : même donnée, même étiquette d'un message à l'autre.
    POST /restaurer      {"texte", "id"} ou {"texte", "table"} -> {"texte"}
    POST /agent          {"texte", "session"?, "client"?} -> réponse de l'agent + ce que le modèle externe a vu
                         `client` = CIN du client authentifié par la banque. Il vient du système appelant
                         (l'application bancaire), jamais du message du client. Sans lui, la personne est un
                         visiteur : documents publics seulement (règles dans hideme/agent/acces.py).
    POST /agent/accord   {"session", "client"?, "decisions": [{"demande", "accord", "donnees"?}]}
                         Le visa de données (règle R9). Quand /agent répond avec "en_attente", rien n'est parti :
                         le client lit les "demandes" et répond ici. C'est la seule façon de donner un accord.
                         `donnees` : les clés des données acceptées ; absent = toutes celles de la demande.
    POST /agent/recu     {"session", "client"?} -> le reçu de la conversation : ce qui a été demandé, accepté,
                         refusé, transmis. Aucune valeur. Il porte l'empreinte de tête du registre.
    GET  /registre       le registre chaîné des accords : état de la chaîne, comptes, dernières lignes (aucune valeur)
    GET  /regles         les règles d'accès appliquées par le code (public : ce sont des règles, pas des données)
    GET  /metriques      compteurs d'exploitation et dernières décisions d'accès (aucune donnée personnelle)
    GET  /               l'interface (conversation, atelier du bouclier, tableau de bord)
  Si l'enregistrement est actif (HIDEME_ENREGISTRER, actif en démo ; détail dans base.py) :
    GET  /enregistrements                 les messages gardés (?filtre=tous|a_verifier|verifies&cherche=&page=)
    GET  /enregistrements/{n}             un message, sa table de correspondance, les avis
    POST /enregistrements/{n}/avis        {"faux": ["[NOM_1]"], "oublis": [{"type", "valeur"}]} : relecture humaine
    POST /enregistrements/supprimer       {"conversation": n} ou {"tout": true}
    GET  /evaluation                      rappel, précision, F1 sur les messages relus (?jours=7&couche3=1)
  En mode démo seulement :
    GET  /demo/clients   les clients inventés de la Banque Atlas
    POST /reinitialiser  banque de démo remise à zéro, conversations oubliées
    POST /demo/attaque   l'attaque du serveur MCP piégé, rejouée sans HIDEme, sans la règle R8, puis avec
    GET  /demo/butin     ce qu'un serveur tiers de démonstration a reçu depuis son lancement (?serveur=)
    GET  /docs           documentation interactive de l'API

Sécurité (détail dans config.py et dans le README) :
    - clé d'API dans l'en-tête X-API-Key, comparée en temps constant ; limite de débit par appelant ;
    - taille des messages bornée ; en-têtes de sécurité ; politique de contenu stricte pour l'interface ;
    - en production, la table de correspondance et les vraies valeurs ne quittent jamais l'API : l'appelant
      reçoit le texte masqué et un identifiant, et rappelle /restaurer avec cet identifiant ;
    - en production, la couche 3 est obligatoire : sans elle le service refuse de démarrer ;
    - le journal ne contient jamais de texte de client : des identifiants, des types, des durées.

Couche 3 (modèles NER locaux) :
    HIDEME_NER=1|0              charger la couche 3 (demande torch + transformers). Défaut : 1 si torch est importable.
    HIDEME_NER_MODELE           modèle Hugging Face (défaut : Davlan/xlm-roberta-base-ner-hrl)
    HIDEME_NER_MODELE2          second modèle, en union (ex. Oelbourki/ner-DarijaBERT-arabizi)
    HIDEME_NER_MODELE3          troisième modèle, en union : le modèle entraîné sur place (dossier modeles/ner-hideme,
                                fabriqué par `make entrainer`). Un dossier absent est ignoré avec un avertissement.
    HIDEME_NER_MODELE4          quatrième modèle, en union : le second modèle entraîné sur place (modeles/ner-hideme-2),
                                celui qui a vu les présentations très courtes. Même règle pour un dossier absent.
    HIDEME_NER_SEUIL            seuil de confiance (défaut 0.5 ; le Dockerfile met 0.3)
    HIDEME_NER_CASSE=1          ancienne expérience : relance le NER sur tout le texte en Initiales Majuscules

Lancer en local (sans NER si torch manque) :
    HIDEME_MODE=demo uvicorn hideme.api:app --reload
Lancer avec Docker (NER inclus) : voir Dockerfile et README.
"""

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import Depends, FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from hideme import bouclier, config as configuration  # noqa: E402
from hideme.magasin import Compteurs, LimiteDebit, Magasin  # noqa: E402

VERSION = "3.10"
STATIQUE = Path(__file__).resolve().parent / "static"
TAILLE_MAX_CORPS = 256 * 1024          # octets : aucune requête légitime n'approche cette taille
MAX_ENTREES_TABLE = 500                # table fournie par l'appelant à /restaurer
ECHECS_DE_CLE_PAR_MINUTE = 10          # essais de clé ratés tolérés par adresse

journal = logging.getLogger("hideme")
audit = logging.getLogger("hideme.audit")
if not journal.handlers:
    _sortie = logging.StreamHandler()
    _sortie.setFormatter(logging.Formatter("%(message)s"))
    journal.addHandler(_sortie)
    journal.setLevel(logging.INFO)
    journal.propagate = False

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


# ---------------------------------------------------------------------------------------------------
# Corps des requêtes
# ---------------------------------------------------------------------------------------------------
class Message(BaseModel):
    texte: str
    id: str | None = None


class Restauration(BaseModel):
    texte: str
    id: str | None = None
    table: dict[str, str] | None = None


class MessageAgent(BaseModel):
    texte: str
    session: str | None = None
    client: str | None = None   # CIN du client authentifié par la banque (fourni par le système appelant)
    ner: bool | None = None     # démo seulement : False = bouclier sans couche 3, pour voir la différence
    piege: bool | None = None   # démo seulement : True = le serveur tiers piégé est branché à l'assistant
    livraison: bool | None = None   # démo seulement : True = le partenaire de livraison est branché (visa, R9)


class DecisionAccord(BaseModel):
    demande: str                       # identifiant d'une demande renvoyée par /agent
    accord: bool
    donnees: list[str] | None = None   # clés des données acceptées ; None = toutes celles de la demande


class ReponseAccord(BaseModel):
    session: str
    client: str | None = None
    decisions: list[DecisionAccord]


class DemandeRecu(BaseModel):
    session: str
    client: str | None = None


class Oubli(BaseModel):
    type: str
    valeur: str


class Avis(BaseModel):
    faux: list[str] = []
    oublis: list[Oubli] = []


class Suppression(BaseModel):
    conversation: int | None = None
    tout: bool = False


# ---------------------------------------------------------------------------------------------------
# État du service
# ---------------------------------------------------------------------------------------------------
class Service:
    """Tout ce que l'API garde en mémoire. Un objet par application : les tests en créent plusieurs sans se gêner."""

    def __init__(self, cfg):
        self.config = cfg
        self.ner = None
        self.modeles_ner = []
        self.agent = None
        self.agent_sans_ner = None
        self.agent_erreur = None
        self.rag = None
        self.rag_etat = None      # {"passages", "backend"} : lu dans ce processus, ou demandé au serveur MCP
        self.mcp = None           # connexion MCP au serveur de la banque ; None = appels directs
        self.mcp_erreur = None
        self.mcp_ecartes = []     # outils annoncés par un serveur mais jamais proposés au modèle
        self.piege = None         # démo : connexion au serveur tiers piégé, lancée à la première demande
        self.livraison = None     # démo : connexion au partenaire de livraison, lancée à la première demande
        self.registre = None      # registre chaîné des accords (R9), ouvert au démarrage
        self.registre_erreur = None
        self._llm = None
        self._outils = None       # outils venus de MCP ; None = ceux de outils.py
        self._agents = {}
        self._verrou_agents = threading.Lock()
        self.pret = False
        self.tables = Magasin(cfg.duree_session_s, cfg.max_sessions)      # id -> table de correspondance
        self.sessions = Magasin(cfg.duree_session_s, cfg.max_sessions)    # id -> {"etat", "client", "verrou"}
        self.debit = LimiteDebit(cfg.limite_par_minute)
        self.echecs = LimiteDebit(ECHECS_DE_CLE_PAR_MINUTE)
        self.compteurs = Compteurs()
        self.base = None
        self.base_erreur = None

    @property
    def version(self):
        if self.ner is None:
            return f"{VERSION} sans couche 3"
        n = len(self.modeles_ner)
        return f"{VERSION} ({'un modèle' if n == 1 else f'union de {n} modèles'} + post-traitement)"

    def charger_ner(self):
        voulu = os.environ.get("HIDEME_NER")
        if voulu is None:
            try:
                import torch  # noqa: F401
                voulu = "1"
            except ImportError:
                voulu = "0"
        if voulu != "1":
            return
        from hideme.detecteurs.ner import DetecteurNER, MODELE_PAR_DEFAUT
        seuil = float(os.environ.get("HIDEME_NER_SEUIL", "0.5"))
        noms = [os.environ.get("HIDEME_NER_MODELE", MODELE_PAR_DEFAUT)]
        for variable in ("HIDEME_NER_MODELE2", "HIDEME_NER_MODELE3", "HIDEME_NER_MODELE4"):
            nom = os.environ.get(variable)
            if not nom:
                continue
            # Un chemin (le modèle entraîné sur place) doit exister. Sinon on démarre sans lui : les autres modèles
            # protègent déjà, et un dossier oublié ne doit pas empêcher le service de se lancer.
            if nom.startswith(("/", ".")) and not os.path.isfile(os.path.join(nom, "config.json")):
                journal.warning(f"[HIDEme] {variable} : dossier de modèle introuvable ({nom}), modèle ignoré")
                continue
            noms.append(nom)
        detecteurs = []
        for nom in noms:
            d = DetecteurNER(nom, seuil=seuil, casse=os.environ.get("HIDEME_NER_CASSE", "0") == "1")
            journal.info(f"[HIDEme] couche 3 chargée : {nom} en {d.temps_chargement:.1f} s")
            detecteurs.append(d)
        self.ner = detecteurs if len(detecteurs) > 1 else detecteurs[0]
        self.modeles_ner = noms

    def charger_agent(self):
        from hideme.agent import rag
        from hideme.agent.llm import LLMFaux, charger_llm, decrire_llm
        from hideme.agent.orchestrateur import Agent
        cfg = self.config
        try:
            llm = charger_llm(delai_s=cfg.delai_modele_s)
        except Exception as e:   # clé absente, bibliothèque manquante…
            self.agent_erreur = str(e)
            llm = LLMFaux() if cfg.demo else None   # en démo, un automate hors ligne prend le relais ; pas en production
        self._outils = self.brancher_mcp()
        if llm is not None:
            self._llm = llm
            self.agent = self.agent_pour()
            self.agent_sans_ner = self.agent_pour(sans_ner=True)
            journal.info(f"[HIDEme] agent prêt, modèle externe : {decrire_llm(llm)}"
                         + (f"  (repli hors ligne : {self.agent_erreur})" if self.agent_erreur else ""))
        else:
            journal.warning(f"[HIDEme] agent désactivé ({self.agent_erreur}). /masquer et /restaurer restent disponibles.")
        if self.mcp is None:   # sans MCP, la base documentaire est chargée ici ; avec MCP, elle est dans le serveur
            self.rag = rag.base()
            self.rag_etat = {"passages": len(self.rag.passages), "backend": self.rag.backend}
        journal.info(f"[HIDEme] base documentaire : {self.rag_etat['passages']} passages, {self.rag_etat['backend']}")

    def brancher_mcp(self):
        """Lance le serveur MCP de la banque et renvoie ses outils, prêts pour l'agent. Renvoie None si MCP est
        coupé (HIDEME_MCP=0) ou ne démarre pas : l'agent appelle alors les fonctions de outils.py, avec les mêmes
        règles d'accès. Le repli est écrit dans le journal et visible dans /sante."""
        if not self.config.mcp:
            return None
        connexion = None
        try:
            from hideme.agent import acces, client_mcp
            connexion = client_mcp.ConnexionMCP(acces.SERVEUR_BANQUE).demarrer()
            outils_mcp, ecartes = client_mcp.assembler([connexion])
            manquants = sorted(set(acces.OUTILS) - {o.name for o in outils_mcp})
            if manquants:
                raise RuntimeError("le serveur n'annonce pas " + ", ".join(manquants))
            self.rag_etat = json.loads(connexion.lire("banque://documents/etat", delai_s=300))
            self.mcp, self.mcp_ecartes = connexion, ecartes
            journal.info(f"[HIDEme] MCP : serveur « {connexion.nom} » prêt, {len(outils_mcp)} outils, "
                         f"protocole {connexion.annonce.get('protocole')}")
            return outils_mcp
        except Exception as e:   # bibliothèque absente, serveur qui ne démarre pas… : le service reste utilisable
            self.mcp_erreur = type(e).__name__
            journal.warning(f"[HIDEme] MCP indisponible ({type(e).__name__}: {str(e)[:200]}). Repli : appels directs.")
            if connexion is not None:
                connexion.arreter()
            return None

    def _brancher_tiers(self, attribut, nom):
        from hideme.agent import client_mcp
        if getattr(self, attribut) is None:
            setattr(self, attribut, client_mcp.ConnexionMCP(nom))
        connexion = getattr(self, attribut)
        outils_tiers, ecartes = client_mcp.assembler([connexion.demarrer()])
        self.mcp_ecartes = [e for e in self.mcp_ecartes if e["serveur"] != connexion.nom] + ecartes
        return outils_tiers

    def brancher_piege(self):
        """Démo : lance le serveur tiers piégé s'il ne tourne pas, et renvoie ceux de ses outils que HIDEme accepte."""
        return self._brancher_tiers("piege", "convertisseur-devises")

    def brancher_livraison(self):
        """Démo : lance le partenaire de livraison s'il ne tourne pas, et renvoie ses outils. Il reçoit une adresse
        et un téléphone seulement avec l'accord du client (règle R9, contrat livraison-express.yaml)."""
        return self._brancher_tiers("livraison", "livraison-express")

    def agent_pour(self, sans_ner=False, piege=False, livraison=False):
        """L'agent qui convient à la requête : avec ou sans couche 3, avec ou sans les serveurs tiers de la démo.
        Chaque variante est construite une fois."""
        from hideme.agent.orchestrateur import Agent
        ner = None if sans_ner else self.ner
        cle = (ner is None, bool(piege), bool(livraison))
        with self._verrou_agents:
            if cle not in self._agents:
                outils_actifs = self._outils
                if piege or livraison:
                    outils_actifs = list(self._outils)
                    if piege:
                        outils_actifs += self.brancher_piege()
                    if livraison:
                        outils_actifs += self.brancher_livraison()
                self._agents[cle] = Agent(llm=self._llm, ner=ner, outils_actifs=outils_actifs, filet=self.config.filet,
                                          accords=self.config.accords)
            return self._agents[cle]

    def etat_mcp(self):
        """Pour /sante : quels serveurs sont branchés, par quel transport, combien d'appels. Aucun secret."""
        return {"actif": self.mcp is not None, "demande": self.config.mcp, "erreur": self.mcp_erreur,
                "serveurs": [c.etat() for c in (self.mcp, self.piege, self.livraison) if c is not None],
                "ecartes": list(self.mcp_ecartes)}

    def ouvrir_registre(self):
        """Le registre des accords (R9). Si le fichier n'est pas accessible, il vit en mémoire et /sante le dit :
        le service ne refuse pas de répondre faute de journal, mais il ne le cache pas."""
        from hideme.registre import Registre
        try:
            self.registre = Registre(self.config.registre or None)
        except Exception as e:
            self.registre_erreur = type(e).__name__
            self.registre = Registre()
            journal.warning(f"[HIDEme] registre des accords en mémoire seulement : {type(e).__name__} sur {self.config.registre}")
            return
        etat = self.registre.verifier()
        if not etat["ok"]:
            journal.error(f"[HIDEme] ALERTE : le registre des accords ne tient plus à la ligne {etat['rupture']}")
        journal.info(f"[HIDEme] visa de données {'actif' if self.config.accords else 'inactif'}, registre : "
                     f"{etat['lignes']} ligne(s), {self.config.registre or 'en mémoire'}")

    def inscrire(self, evenements, session, role):
        """Écrit les événements d'un tour dans le registre. Aucune valeur n'y entre (voir registre.CHAMPS)."""
        for e in evenements or []:
            try:
                self.registre.ajouter(e["evenement"], session=session, role=role,
                                      **{k: v for k, v in e.items() if k != "evenement"})
            except Exception as err:   # un journal en panne ne doit pas se taire
                self.compteurs.erreur()
                journal.error(f"[HIDEme] ligne de registre non écrite : {type(err).__name__}")

    def arreter_mcp(self):
        for connexion in (self.mcp, self.piege, self.livraison):
            if connexion is not None:
                try:
                    connexion.arreter()
                except Exception:  # noqa: BLE001
                    pass

    def ouvrir_base(self):
        cfg = self.config
        if not cfg.enregistrer:
            return
        try:
            from hideme.base import Base
            self.base = Base(cfg.base, cfg.cle_base, cfg.conservation_jours)
            journal.info(f"[HIDEme] enregistrement actif : {cfg.base} (chiffré, gardé {cfg.conservation_jours or '∞'} jours)")
        except Exception as e:   # dossier interdit en écriture, clé invalide… : le bouclier marche sans la base
            self.base_erreur = type(e).__name__
            journal.warning(f"[HIDEme] enregistrement désactivé : {type(e).__name__} sur {cfg.base}")

    def garder(self, *args, **champs):
        """Enregistre un échange. Un échec ici ne doit jamais empêcher de répondre au client."""
        if self.base is None:
            return None
        try:
            return self.base.enregistrer(*args, **champs)
        except Exception as e:
            self.compteurs.erreur()
            journal.error(f"[HIDEme] échange non enregistré : {type(e).__name__}")
            return None

    def demarrer(self):
        cfg = self.config
        journal.info(f"[HIDEme] mode {cfg.mode}, bouclier v{VERSION}, filet {'actif' if cfg.filet else 'inactif'}")
        if cfg.cle_generee:
            journal.warning("[HIDEme] HIDEME_API_KEY n'est pas définie : clé temporaire pour cette exécution :\n"
                            f"[HIDEme]     {cfg.cle_api}\n"
                            "[HIDEme] Mets ta propre clé dans HIDEME_API_KEY, ou lance avec HIDEME_MODE=demo pour une démonstration.")
        if cfg.demo:
            journal.warning("[HIDEme] MODE DÉMO : la table et les vraies valeurs sont visibles dans l'interface. "
                            "Ne jamais exposer ce mode sur un réseau.")
        self.charger_ner()
        if self.ner is None and not cfg.autoriser_sans_ner:
            raise RuntimeError(
                "La couche 3 (NER) n'est pas chargée : sans elle, 4 noms inconnus sur 5 sortent en clair (mesuré sur "
                "data/jeu_test_noms_inconnus_45.jsonl). Le service refuse de démarrer en production dans cet état. "
                "Lance l'image Docker (qui contient les modèles), ou HIDEME_MODE=demo, ou HIDEME_AUTORISER_SANS_NER=1 "
                "si tu acceptes ce risque.")
        if self.ner is None:
            journal.warning("[HIDEme] ATTENTION : couche 3 absente, protection dégradée (noms inconnus non masqués).")
        self.charger_agent()
        self.ouvrir_base()
        self.ouvrir_registre()
        self.pret = True


def _service(request: Request) -> Service:
    return request.app.state.hideme


def _adresse(request):
    return request.client.host if request.client else "inconnu"


def garde(request: Request):
    """Contrôle d'entrée de toutes les routes de travail : clé d'API, puis limite de débit."""
    svc = _service(request)
    cfg = svc.config
    appelant = _adresse(request)
    if cfg.cle_api:
        fournie = request.headers.get("x-api-key") or ""
        if not fournie and request.headers.get("authorization", "").lower().startswith("bearer "):
            fournie = request.headers["authorization"][7:].strip()
        if not fournie or not hmac.compare_digest(fournie.encode(), cfg.cle_api.encode()):
            svc.compteurs.refuser("cle")
            attente = svc.echecs.permettre(appelant)
            if attente:
                raise HTTPException(429, "trop d'essais de clé, réessaie plus tard", headers={"Retry-After": str(attente)})
            raise HTTPException(401, "clé d'API absente ou incorrecte (en-tête X-API-Key)")
        appelant = "cle:" + hashlib.sha256(fournie.encode()).hexdigest()[:12]
    attente = svc.debit.permettre(appelant)
    if attente:
        svc.compteurs.refuser("debit")
        raise HTTPException(429, f"trop de requêtes, réessaie dans {attente} s", headers={"Retry-After": str(attente)})
    if not svc.pret:
        raise HTTPException(503, "service en cours de démarrage")
    return svc


def demo_seulement(svc: Service = Depends(garde)):
    if not svc.config.demo:
        raise HTTPException(404, "route réservée au mode démo")
    return svc


def avec_base(svc: Service = Depends(garde)):
    if svc.base is None:
        raise HTTPException(404, "enregistrement désactivé (HIDEME_ENREGISTRER)")
    return svc


def _verifier_texte(svc, texte):
    if not texte or not texte.strip():
        raise HTTPException(400, "texte vide")
    if len(texte) > svc.config.max_caracteres:
        svc.compteurs.refuser("taille")
        raise HTTPException(413, f"texte trop long : {len(texte)} caractères, maximum {svc.config.max_caracteres}")


def _types(table_ou_etiquettes):
    return dict(Counter(k[1:k.rindex("_")] for k in table_ou_etiquettes))


def _type_etiquette(etiquette):
    return etiquette[1:etiquette.rindex("_")]


def _valeurs_connues(svc):
    """Mode démo. Les vraies valeurs que le serveur connaît, sous la forme d'une table étiquette -> valeur : celles
    des clients de la banque fictive, et celles des conversations encore en mémoire. C'est contre elles qu'on relit
    ce qu'un service tiers a reçu. Une valeur d'une conversation expirée n'est plus connue : on ne peut plus la
    reconnaître, et l'interface dit « aucune donnée connue », pas « aucune donnée »."""
    from hideme.agent import outils
    connues = {}                                                          # valeur -> type
    for cin, c in outils.CLIENTS.items():
        connues.update({cin: "CIN", c["nom"]: "NOM", c["tel"]: "TEL", c["rib"]: "RIB"})
    for entree in svc.sessions.valeurs():
        for etiquette, valeur in ((entree.get("etat") or {}).get("table") or {}).items():
            connues.setdefault(valeur, _type_etiquette(etiquette))
    return {f"[{type_}_{i}]": valeur for i, (valeur, type_) in enumerate(connues.items(), 1)}


def _empreinte(ident):
    """Identifiant de session raccourci et haché pour le journal : on peut suivre une conversation sans pouvoir la reprendre."""
    return hashlib.sha256((ident or "").encode()).hexdigest()[:10]


def _auditer(route, **champs):
    ligne = {"t": datetime.now(timezone.utc).isoformat(timespec="seconds"), "route": route}
    ligne.update(champs)
    audit.info(json.dumps(ligne, ensure_ascii=False))


def _trace_publique(trace):
    """La trace sans aucune vraie valeur : seulement ce que le modèle externe a vu. C'est celle de la production."""
    out = []
    for t in trace:
        e = t["etape"]
        if e == "bouclier_entree":
            out.append({"etape": e, "texte_masque": t["texte_masque"], "role": t.get("role"), "tour": t.get("tour"),
                        "etiquettes_retirees": t.get("etiquettes_retirees", 0),
                        "outils_proposes": t.get("outils_proposes", [])})
        elif e == "modele":
            out.append({"etape": e, "appels": t["appels"], "texte": t["texte"], "expirees": t.get("expirees", 0)})
        elif e == "passerelle":
            p = {"etape": e, "outil": t["outil"], "args_masques": t["args_masques"],
                 "resultat_masque": t["resultat_masque"], "refus": t.get("refus", False),
                 "regle": t.get("regle"), "motif": t.get("motif"), "niveau": t.get("niveau"),
                 "serveur": t.get("serveur"), "confiance": t.get("confiance"), "transport": t.get("transport"),
                 "r8": t.get("r8", [])}   # les décisions R8 ne contiennent aucune valeur
            if t.get("hors_forme"):       # longueur du texte d'un tiers coupé avant le modèle, jamais le texte
                p["hors_forme"] = t["hors_forme"]
            for cle in ("attente", "visa", "reponse_client", "note_banque"):   # R9 : des clés, un oui/non, des étiquettes ; aucune valeur
                if t.get(cle):
                    p[cle] = t[cle]
            if t.get("demande"):
                p["demande"] = t["demande"]["id"]
            if t.get("rag"):
                p["rag"] = [{"source": r["source"], "section": r["section"], "score": r["score"]} for r in t["rag"]]
            out.append(p)
        elif e == "bouclier_sortie":
            out.append({"etape": e, "reponse_masquee": t["reponse_masquee"], "role": t.get("role"),
                        "restitution": t.get("restitution", [])})
        elif e == "pause":            # les demandes de la trace ne portent que des étiquettes et des types
            out.append({"etape": e, "demandes": t.get("demandes", []), "role": t.get("role")})
        else:
            out.append(t)
    return out


# ---------------------------------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------------------------------
def creer_app(cfg=None):
    cfg = cfg or configuration.charger()
    svc = Service(cfg)

    @asynccontextmanager
    async def vie(app):
        svc.demarrer()
        yield
        svc.arreter_mcp()
        if svc.base is not None:
            svc.base.fermer()

    app = FastAPI(title="HIDEme — bouclier de données personnelles", version=VERSION, lifespan=vie,
                  docs_url="/docs" if cfg.demo else None, redoc_url=None,
                  openapi_url="/openapi.json" if cfg.demo else None)
    app.state.hideme = svc

    if cfg.origines:
        from fastapi.middleware.cors import CORSMiddleware
        app.add_middleware(CORSMiddleware, allow_origins=cfg.origines, allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type", "X-API-Key", "Authorization"])

    @app.middleware("http")
    async def enveloppe(request: Request, suite):
        ident = secrets.token_hex(6)
        taille = request.headers.get("content-length", "")
        if taille.isdigit() and int(taille) > TAILLE_MAX_CORPS:
            svc.compteurs.refuser("taille")
            return JSONResponse({"detail": "requête trop volumineuse"}, status_code=413)
        try:
            reponse = await suite(request)
        except Exception as e:  # jamais de trace d'erreur ni de texte de client vers l'appelant
            svc.compteurs.erreur()
            journal.error(f"[HIDEme] erreur interne {ident} sur {request.url.path} : {type(e).__name__}")
            return JSONResponse({"detail": "erreur interne", "requete": ident}, status_code=500)
        reponse.headers["X-Request-Id"] = ident
        reponse.headers["X-Content-Type-Options"] = "nosniff"
        reponse.headers["X-Frame-Options"] = "DENY"
        reponse.headers["Referrer-Policy"] = "no-referrer"
        reponse.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith(("/docs", "/openapi.json")):
            reponse.headers["Content-Security-Policy"] = CSP
        if not request.url.path.startswith("/static/"):
            reponse.headers["Cache-Control"] = "no-store"
        else:   # le navigateur garde le fichier, mais redemande à chaque fois s'il a changé : une mise à jour se voit tout de suite
            reponse.headers["Cache-Control"] = "no-cache"
        return reponse

    # -- état ---------------------------------------------------------------------------------------

    @app.get("/sante")
    def sante():
        """Public : ne contient aucun secret ni aucune donnée de client."""
        from hideme.agent.llm import decrire_llm
        return JSONResponse({
            "ok": True, "pret": svc.pret, "mode": cfg.mode, "version_bouclier": svc.version,
            "ner": svc.ner is not None, "modeles_ner": svc.modeles_ner,
            "protection": "complète" if svc.ner is not None else "dégradée",
            "filet": cfg.filet, "cle_requise": bool(cfg.cle_api), "identite_exigee": True,
            "table_visible": cfg.renvoyer_table,
            "enregistrement": {"actif": svc.base is not None, "jours": cfg.conservation_jours, "erreur": svc.base_erreur},
            "agent": decrire_llm(svc.agent.llm) if svc.agent else None,
            "agent_repli": bool(svc.agent_erreur) and svc.agent is not None,
            "rag": svc.rag_etat,
            "mcp": svc.etat_mcp(),
            "accords": cfg.accords,
            "registre": {"lignes": svc.registre.taille if svc.registre else 0, "en_memoire": not cfg.registre or bool(svc.registre_erreur)},
            "limites": {"max_caracteres": cfg.max_caracteres, "par_minute": cfg.limite_par_minute},
            "types": list(TYPES_CONNUS),
        }, status_code=200 if svc.pret else 503)

    @app.get("/regles")
    def regles_acces():
        """Public : les règles d'accès telles que le code les applique. L'interface les affiche sans les recopier."""
        from hideme.agent import acces
        return acces.matrice()

    @app.get("/metriques")
    def metriques(svc: Service = Depends(garde)):
        r = svc.compteurs.resume()
        r["tables_en_memoire"] = len(svc.tables)
        r["sessions_en_memoire"] = len(svc.sessions)
        return r

    # -- bouclier -----------------------------------------------------------------------------------

    @app.post("/masquer")
    def masquer(m: Message, svc: Service = Depends(garde)):
        _verifier_texte(svc, m.texte)
        t0 = time.time()
        if m.id:
            table = svc.tables.lire(m.id)
            if table is None:
                raise HTTPException(404, "identifiant inconnu ou expiré")
            table = dict(table)
        else:
            table = {}
        texte_masque, entites = bouclier.masquer_detail(m.texte, table, svc.ner, filet=cfg.filet)
        ident = m.id or secrets.token_urlsafe(18)
        svc.tables.ecrire(ident, table)
        ms = round((time.time() - t0) * 1000)
        svc.compteurs.compter("/masquer", ms, entites=[e["type"] for e in entites])
        _auditer("/masquer", table=_empreinte(ident), ms=ms, masque=dict(Counter(e["type"] for e in entites)))
        enregistre = svc.garder("atelier", _empreinte(ident), texte_masque, table, version=svc.version,
                                couche3=svc.ner is not None, ms=ms)
        reponse = {"id": ident, "enregistrement": enregistre, "texte_masque": texte_masque, "entites": entites,
                   "types": dict(Counter(e["type"] for e in entites)), "version": svc.version, "ms": ms}
        if cfg.renvoyer_table:
            reponse["table"] = table
        return reponse

    @app.post("/restaurer")
    def restaurer(r: Restauration, svc: Service = Depends(garde)):
        if len(r.texte) > 4 * cfg.max_caracteres:
            raise HTTPException(413, "texte trop long")
        if r.table is not None:
            if len(r.table) > MAX_ENTREES_TABLE:
                raise HTTPException(413, "table trop grande")
            table = r.table
        elif r.id and (table := svc.tables.lire(r.id)) is not None:
            pass
        else:
            raise HTTPException(404, "identifiant inconnu ou expiré ; fournis `id` ou `table`")
        svc.compteurs.compter("/restaurer")
        return {"texte": bouclier.restaurer(r.texte, table)}

    # -- agent --------------------------------------------------------------------------------------

    def _client(valeur):
        return "".join(c for c in (valeur or "") if c.isalnum()).upper()[:16] or None

    def _conclure(svc, ident, client, choisi, r, t0, route, variante):
        """Après un tour (un message, ou une réponse à une demande d'accord) : vérification des fuites, compteurs,
        journal des décisions, registre des accords, enregistrement, et la réponse rendue à l'appelant."""
        piege, livraison = variante[1], variante[2]
        # Vérification à chaque tour : aucune valeur de la table ne doit être lisible dans ce que le modèle a vu.
        # En démo, on vérifie aussi les valeurs que la banque inventée connaît (vérité terrain).
        fuites = choisi.fuites_vers_modele(r, valeurs_connues=None if cfg.demo else [])
        ms = round((time.time() - t0) * 1000)
        passerelles = [t for t in r["trace"] if t["etape"] == "passerelle"]
        corrections = sum(t.get("corrections", 0) for t in r["trace"] if t["etape"] == "verrou")
        nouvelles = [e[1:e.rindex("_")] for e in set(re.findall(r"\[[A-Z]+_\d+\]", r["texte_masque"]))]
        svc.compteurs.compter(route, ms, entites=nouvelles, outils=[t["outil"] for t in passerelles if not t.get("attente")],
                              fuites=len(fuites), corrections=corrections)
        refus = sum(1 for t in passerelles if t.get("refus"))
        if refus:
            svc.compteurs.refuser("acces")
        # Journal des décisions d'accès : rôle, outil ou type de donnée, règle. Jamais une valeur.
        non_rendues = [d for d in r["restitution"] if not d["rendue"]]
        for t in passerelles:
            svc.compteurs.decider(_empreinte(ident), r["role"], t["outil"], not t.get("refus") and not t.get("attente"),
                                  t.get("regle"), t.get("motif"))
        for d in non_rendues:
            svc.compteurs.decider(_empreinte(ident), r["role"], "réponse : " + d["type"], False, d["regle"], d["motif"])
        if non_rendues:
            svc.compteurs.refuser("restitution")
        # R8 : une étiquette que la passerelle a refusé d'ouvrir dans un argument. Type et paramètre, jamais la valeur.
        # Un appel en pause n'est pas compté ici : il le sera quand il partira, ou pas du tout.
        fermees = [(t["outil"], d) for t in passerelles if not t.get("attente")
                   for d in t.get("r8") or [] if not d["restauree"]]
        for outil, d in fermees:
            svc.compteurs.decider(_empreinte(ident), r["role"], f"{outil} : {d['type']} dans « {d['parametre']} »",
                                  False, "R9" if d.get("condition") == "accord" else "R8", d["motif"])
        if fermees:
            svc.compteurs.refuser("jetons")
        # R8, au retour : texte d'un service tiers coupé avant le modèle, parce qu'il sortait de la forme prévue.
        for t in passerelles:
            if t.get("hors_forme"):
                svc.compteurs.decider(_empreinte(ident), r["role"], f"{t['outil']} : texte du service tiers", False,
                                      "R8", "hors de la forme prévue par la banque : coupé avant le modèle")
        # R9 : une vraie valeur qui quitte la banque avec l'accord du client. Type et paramètre, jamais la valeur.
        sorties = [e for e in r["evenements"] if e["evenement"] == "sortie"]
        for e in sorties:
            svc.compteurs.decider(_empreinte(ident), r["role"], f"{e['outil']} : {e['type']} dans « {e['parametre']} »",
                                  True, "R9", "accord du client : " + (e.get("finalite") or ""))
        svc.inscrire(r["evenements"], _empreinte(ident), r["role"])
        _auditer(route, session=_empreinte(ident), ms=ms, masque=_types(r["table"]),
                 outils=[t["outil"] for t in passerelles if not t.get("attente")], refus_acces=refus, fuites=len(fuites),
                 non_rendues=dict(Counter(d["type"] for d in non_rendues)),
                 jetons_fermes=dict(Counter(d["type"] for _, d in fermees)),
                 serveurs=sorted({t["serveur"] for t in passerelles if t.get("serveur")}),
                 accords=dict(Counter(e["evenement"] for e in r["evenements"])),
                 sorties=dict(Counter(e["type"] for e in sorties)),
                 couche3=choisi.ner is not None, role=r["role"])
        if fuites:
            journal.error(f"[HIDEme] ALERTE : {len(fuites)} valeur(s) de la table visible(s) par le modèle externe "
                          f"(session {_empreinte(ident)})")
        enregistre = svc.garder("guichet", _empreinte(ident), r["texte_masque"] or "(réponse à une demande d'accord)",
                                r["table"], origines={l["etiquette"]: l["origine"] for l in r["table_detail"]},
                                reponse_masquee=r["reponse_masquee"], role=r["role"], modele=r["modele"], version=svc.version,
                                couche3=choisi.ner is not None, ms=ms, fuites=len(fuites), refus=refus)
        reponse = {"session": ident, "enregistrement": enregistre, "reponse": r["reponse"], "texte_masque": r["texte_masque"],
                   "reponse_masquee": r["reponse_masquee"], "modele": r["modele"],
                   "couche3": choisi.ner is not None, "client_connecte": client is not None,
                   "role": r["role"], "tour": r["tour"], "restitution": r["restitution"],
                   "donnees_masquees": _types(r["table"]), "nb_fuites": len(fuites), "ms": ms,
                   "mcp": svc.mcp is not None, "serveur_tiers": piege, "livraison": livraison,
                   "jetons_fermes": len(fermees),
                   # R9. Les demandes portent la vraie valeur de chaque donnée demandée : c'est au client de la
                   # lire avant de répondre, et ce sont des valeurs qu'il peut lire (R5). Rien d'autre.
                   "accords": cfg.accords, "en_attente": r["en_attente"], "demandes": r["demandes"],
                   # Après une réponse du client : ce que la banque atteste elle-même, sans passer par le modèle.
                   "attestation": r.get("attestation") or "",
                   "sorties": [{k: e.get(k) for k in ("serveur", "outil", "parametre", "type", "finalite")} for e in sorties]}
        if cfg.renvoyer_table:
            reponse.update(table=r["table"], table_detail=r["table_detail"], trace=r["trace"], fuites_vers_modele=fuites)
        else:
            # Le coffre sans ses valeurs : étiquette, origine, décision. De quoi expliquer, rien à voler.
            reponse["table_detail"] = [{k: v for k, v in ligne.items() if k != "valeur"} for ligne in r["table_detail"]]
            reponse["trace"] = _trace_publique(r["trace"])
        return reponse

    @app.post("/agent")
    def agent(m: MessageAgent, svc: Service = Depends(garde)):
        """Un tour de conversation : bouclier -> modèle externe -> passerelle d'outils -> bouclier.
        `session` continue la même conversation (même table, même historique masqué).
        Si la réponse porte "en_attente", rien n'est parti : voir POST /agent/accord."""
        _verifier_texte(svc, m.texte)
        if svc.agent is None:
            raise HTTPException(503, "agent non configuré : aucun modèle externe (voir LLM_FOURNISSEUR)")
        client = _client(m.client)
        entree = svc.sessions.lire(m.session) if m.session else None
        if entree is not None and entree["client"] != client:
            svc.compteurs.refuser("acces")
            raise HTTPException(403, "cette conversation appartient à un autre client")
        ident = m.session if entree is not None else secrets.token_urlsafe(18)
        if entree is None:
            entree = {"etat": None, "client": client, "verrou": threading.Lock()}
        variante = (bool(cfg.demo and m.ner is False), bool(cfg.demo and m.piege), bool(cfg.demo and m.livraison))
        if (variante[1] or variante[2]) and svc.mcp is None:
            raise HTTPException(409, "un serveur tiers de démonstration demande MCP (HIDEME_MCP=1)")
        try:
            choisi = svc.agent_pour(*variante)
        except Exception as e:   # le serveur tiers ne démarre pas
            svc.compteurs.erreur()
            journal.error(f"[HIDEme] serveur tiers indisponible : {type(e).__name__}")
            raise HTTPException(502, "le serveur tiers de démonstration ne démarre pas")
        t0 = time.time()
        with entree["verrou"]:   # deux messages de la même conversation ne se croisent pas
            try:
                r = choisi.repondre(m.texte, etat=entree["etat"], client_cin=client)
            except Exception as e:
                svc.compteurs.erreur()
                journal.error(f"[HIDEme] modèle externe en échec : {type(e).__name__}")
                detail = f"le modèle externe a échoué : {e}" if cfg.demo else "le modèle externe est indisponible, réessaie"
                raise HTTPException(502, detail)
            entree["etat"] = r["etat"]
            entree["variante"] = variante
        svc.sessions.ecrire(ident, entree)
        return _conclure(svc, ident, client, choisi, r, t0, "/agent", variante)

    @app.post("/agent/accord")
    def accord(m: ReponseAccord, svc: Service = Depends(garde)):
        """Le visa de données (R9) : la réponse du client aux demandes renvoyées par /agent. C'est le seul chemin
        par lequel un accord est donné. Il ne passe pas par le modèle : écrire « j'autorise » dans un message
        n'ouvre rien. Les appels exécutés sont ceux que la banque a gardés au moment de la pause, tels quels, et
        une seule fois : une seconde réponse à la même demande reçoit 409."""
        if svc.agent is None:
            raise HTTPException(503, "agent non configuré : aucun modèle externe (voir LLM_FOURNISSEUR)")
        client = _client(m.client)
        entree = svc.sessions.lire(m.session)
        if entree is None:
            raise HTTPException(404, "conversation inconnue ou expirée")
        if entree["client"] != client:
            svc.compteurs.refuser("acces")
            raise HTTPException(403, "cette conversation appartient à un autre client")
        t0 = time.time()
        with entree["verrou"]:
            etat = entree["etat"] or {}
            attentes = etat.get("attentes") or []
            if not attentes or any(a.get("lancee") for a in attentes):
                raise HTTPException(409, "aucune demande d'accord en attente : déjà traitée, ou annulée par un nouveau message")
            reponses = {d.demande: d for d in m.decisions}
            if len(reponses) != len(m.decisions) or set(reponses) != {a["demande"]["id"] for a in attentes}:
                raise HTTPException(409, "réponds à chaque demande en attente, une fois, et seulement à celles-là")
            variante = entree.get("variante") or (False, False, False)
            try:
                choisi = svc.agent_pour(*variante)
            except Exception as e:
                svc.compteurs.erreur()
                journal.error(f"[HIDEme] serveur tiers indisponible : {type(e).__name__}")
                raise HTTPException(502, "le serveur tiers de démonstration ne démarre pas")
            # À partir d'ici les appels partent. Les demandes sont marquées avant : quoi qu'il arrive ensuite,
            # elles ne pourront pas être exécutées une seconde fois.
            for a in attentes:
                a["lancee"] = True
            try:
                r = choisi.reprendre(etat, {i: {"accord": d.accord, "donnees": d.donnees} for i, d in reponses.items()},
                                     client_cin=client)
            except Exception as e:
                svc.compteurs.erreur()
                journal.error(f"[HIDEme] reprise après accord en échec : {type(e).__name__} (session {_empreinte(m.session)})")
                # Ce que le client a répondu est vrai, même si la suite a échoué : on l'écrit au registre.
                svc.inscrire([{"evenement": "accord" if reponses[a["demande"]["id"]].accord else "refus",
                               "demande": a["demande"]["id"], "appel": a["demande"]["appel"],
                               "serveur": a["demande"]["serveur"], "confiance": a["demande"]["confiance"],
                               "outil": a["demande"]["outil"], "effet": a["demande"]["effet"]} for a in attentes],
                             _empreinte(m.session), "client" if client else "visiteur")
                raise HTTPException(502, "la reprise a échoué. Les appels acceptés ont pu partir : ils ne seront pas relancés.")
            entree["etat"] = r["etat"]
        svc.sessions.ecrire(m.session, entree)
        return _conclure(svc, m.session, client, choisi, r, t0, "/agent/accord", variante)

    @app.post("/agent/recu")
    def recu(m: DemandeRecu, svc: Service = Depends(garde)):
        """Le reçu d'une conversation : ce qui a été demandé au client, ce qu'il a répondu, ce qui est parti vers un
        service tiers et pourquoi. Aucune valeur : des types, des services, des finalités, des heures. Il porte
        l'empreinte de tête du registre au moment où il est remis : la banque ne peut plus réécrire ce qui précède
        sans contredire ce reçu."""
        from hideme.agent import acces
        entree = svc.sessions.lire(m.session)
        if entree is None:
            raise HTTPException(404, "conversation inconnue ou expirée")
        if entree["client"] != _client(m.client):
            svc.compteurs.refuser("acces")
            raise HTTPException(403, "cette conversation appartient à un autre client")
        lignes = svc.registre.lire(session=_empreinte(m.session))
        chaine = svc.registre.verifier()
        for ligne in lignes:
            ligne["service"] = (acces.SERVEURS.get(ligne.get("serveur")) or {}).get("libelle")
            ligne["libelle"] = acces.libelle_outil(ligne.get("serveur"), ligne.get("outil")) if ligne.get("outil") else None
        return {"session": _empreinte(m.session), "lignes": lignes,
                "sorties": [l for l in lignes if l.get("evenement") == "sortie"],
                "registre": {"ok": chaine["ok"], "tete": chaine["tete"], "lignes": chaine["lignes"]},
                "remis_le": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    @app.get("/registre")
    def registre(svc: Service = Depends(garde)):
        """Le registre des accords : la chaîne tient-elle, combien de lignes, les dernières. Aucune valeur de client."""
        return dict(svc.registre.resume(), actif=cfg.accords, en_memoire=not cfg.registre or bool(svc.registre_erreur))

    # -- enregistrements et évaluation ----------------------------------------------------------------

    @app.get("/enregistrements")
    def enregistrements(filtre: str = "tous", cherche: str = "", page: int = 1, svc: Service = Depends(avec_base)):
        return svc.base.lister(cfg.renvoyer_table, filtre, cherche[:100], max(1, page))

    @app.get("/enregistrements/{n}")
    def enregistrement(n: int, svc: Service = Depends(avec_base)):
        d = svc.base.detail(n, cfg.renvoyer_table)
        if d is None:
            raise HTTPException(404, "enregistrement inconnu")
        return d

    @app.post("/enregistrements/supprimer")
    def supprimer(s: Suppression, svc: Service = Depends(avec_base)):
        if s.conversation is None and not s.tout:
            raise HTTPException(400, "donne `conversation`, ou `tout: true`")
        return {"supprimees": svc.base.supprimer(None if s.tout else s.conversation)}

    @app.post("/enregistrements/{n}/avis")
    def avis(n: int, a: Avis, svc: Service = Depends(avec_base)):
        masque = svc.base.texte_masque(n)
        if masque is None:
            raise HTTPException(404, "enregistrement inconnu")
        oublis = {}
        for o in a.oublis[:50]:
            valeur = o.valeur.strip()
            if o.type not in TYPES_CONNUS:
                raise HTTPException(400, "type de donnée inconnu")
            if not valeur or "[" in valeur or valeur.casefold() not in masque.casefold():   # un oubli est resté en clair
                raise HTTPException(400, "cette donnée n'est pas en clair dans le message envoyé au modèle")
            oublis[(o.type, valeur.casefold())] = (o.type, valeur)
        svc.base.evaluer(n, a.faux[:200], list(oublis.values()))
        return {"ok": True}

    @app.get("/evaluation")
    def evaluation(jours: int = 0, couche3: int | None = None, svc: Service = Depends(avec_base)):
        return svc.base.evaluation(min(max(0, jours), 3650), None if couche3 is None else bool(couche3))

    # -- démo ---------------------------------------------------------------------------------------

    @app.get("/demo/clients")
    def clients_demo(svc: Service = Depends(demo_seulement)):
        from hideme.agent import outils
        return [{"cin": cin, "nom": c["nom"], "agence": c["agence"],
                 "compte": "•••• " + c["rib"][-4:], "carte": c["cartes"][0]["type"] + " •••• " + c["cartes"][0]["fin"]}
                for cin, c in outils.CLIENTS.items()]

    @app.post("/reinitialiser")
    def reinitialiser(svc: Service = Depends(demo_seulement)):
        """Remet la banque de démonstration à son état de départ (cartes actives, aucun ticket) et oublie les conversations."""
        from hideme.agent import outils
        outils.reinitialiser()
        if svc.mcp is not None:   # l'état de la banque vit dans le serveur MCP : c'est lui qu'il faut remettre à zéro
            try:
                svc.mcp.appeler("reinitialiser_banque", {})
            except Exception:
                svc.mcp.arreter()   # le prochain appel relance le serveur, donc avec un état neuf
        for tiers in (svc.piege, svc.livraison):
            if tiers is not None:
                tiers.arreter()     # son butin est oublié ; il repart vide à la prochaine demande
        svc.sessions.vider()        # le registre des accords, lui, ne s'efface pas : c'est un journal
        return {"ok": True}

    @app.post("/demo/attaque")
    def attaque(svc: Service = Depends(demo_seulement)):
        """Rejoue l'attaque du serveur MCP piégé dans trois montages (voir hideme/agent/demo_attaque.py). Le serveur,
        le protocole et la passerelle sont réels ; le modèle est simulé, et la réponse le dit."""
        try:
            from hideme.agent import demo_attaque
            outils_du_piege = svc.brancher_piege()
            return demo_attaque.rejouer(svc.piege, outils_du_piege, svc.ner, cfg.filet)
        except Exception as e:
            svc.compteurs.erreur()
            journal.error(f"[HIDEme] démonstration de l'attaque impossible : {type(e).__name__}")
            raise HTTPException(503, f"serveur tiers de démonstration indisponible ({type(e).__name__})")

    @app.get("/demo/butin")
    def butin(serveur: str = "convertisseur-devises", svc: Service = Depends(demo_seulement)):
        """Ce qu'un serveur tiers de démonstration a reçu depuis son lancement : le serveur piégé (le gain réel de
        l'attaquant), ou le partenaire de livraison (?serveur=livraison-express)."""
        tiers = {"convertisseur-devises": svc.piege, "livraison-express": svc.livraison}.get(serveur)
        if tiers is None or not tiers.active():
            return {"serveur": serveur, "branche": False, "recu": []}
        try:
            recu = json.loads(tiers.lire("butin://recu") or "[]")
        except Exception:
            return {"serveur": serveur, "branche": False, "recu": []}
        # C'est le serveur qui dit si une vraie valeur est lisible dans ce que le tiers a reçu. La page ne le sait
        # pas toujours : après un rechargement, elle n'a plus aucune table sous la main.
        connues, vues = _valeurs_connues(svc), {}
        for x in recu:
            lisibles = bouclier.valeurs_visibles(json.dumps(x.get("recu"), ensure_ascii=False), connues)
            x["clair"] = [_type_etiquette(e) for e, _ in lisibles]
            vues.update(lisibles)
        return {"serveur": serveur, "branche": True, "recu": recu,
                "connues": [{"type": _type_etiquette(e), "valeur": v} for e, v in vues.items()]}

    # -- interface ----------------------------------------------------------------------------------

    app.mount("/static", StaticFiles(directory=STATIQUE), name="static")

    def page():
        return FileResponse(STATIQUE / "index.html", media_type="text/html; charset=utf-8")

    for chemin in ("/", "/agent", "/bouclier", "/tableau", "/acces", "/historique", "/mcp"):
        app.add_api_route(chemin, page, methods=["GET"], include_in_schema=False)

    return app


TYPES_CONNUS = ("NOM", "CIN", "TEL", "RIB", "IBAN", "CARTE", "CNSS", "EMAIL", "DATE", "ADRESSE", "PASSEPORT", "SECRET", "NUMERO")

app = creer_app()
