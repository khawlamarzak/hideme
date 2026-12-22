"""Facade de la plateforme HIDEme : chat, sessions, graphe, journal."""

from __future__ import annotations

import json
import os
import threading
import time

from hideme.plateforme.client_mcp import ClientMCP, OutilsDirects
from hideme.plateforme.config import Config
from hideme.plateforme.graphe import construire_graphe
from hideme.plateforme.journal import Journal
from hideme.plateforme.llm import MockLLM, OpenAICompatibleLLM
from hideme.plateforme.outils import SCHEMA_OUTILS
from hideme.plateforme.passerelle import Passerelle
from hideme.plateforme.rag import BaseRAG
from hideme.plateforme.session_bouclier import BouclierSession


def _charger_ner():
    from hideme.detecteurs.ner import DetecteurNER, MODELE_PAR_DEFAUT
    seuil = float(os.environ.get("HIDEME_NER_SEUIL", "0.5"))
    return DetecteurNER(MODELE_PAR_DEFAUT, seuil=seuil)


def _journal_args(state: dict, args: dict) -> dict:
    """En mode sans bouclier on ne journalise jamais les arguments réels."""
    if state.get("avec_bouclier"):
        return args
    return {"_": "non journalisé (mode sans bouclier)"}


class Platform:
    def __init__(self, config: Config | None = None, llm=None, rag=None, outils=None):
        self.config = config or Config.depuis_env()
        self.llm = llm or self._construire_llm(self.config)
        self.rag = rag or BaseRAG(self.config.rag_dossier)
        self.journal = Journal(self.config.journal)
        self.outils = outils or (ClientMCP() if self.config.utiliser_mcp else OutilsDirects())
        self.ner = None
        if self.config.avec_ner:
            try:
                self.ner = _charger_ner()
            except Exception as e:  # noqa: BLE001
                print(f"[HIDEme] couche 3 indisponible : {type(e).__name__}: {e}")
        self.sessions: dict[str, BouclierSession] = {}
        self.tours: dict[str, int] = {}
        self._verrou = threading.Lock()
        self.graphe = construire_graphe(self)
        self.creation = time.time()

    # ------------------------------------------------------------------ #
    @staticmethod
    def _construire_llm(config: Config):
        if config.llm == "openai":
            try:
                return OpenAICompatibleLLM(config.base_url, config.api_key, config.modele)
            except Exception as e:  # noqa: BLE001
                print(f"[HIDEme] LLM openai indisponible ({e}) -> MockLLM")
        return MockLLM()

    def _session(self, session_id: str) -> BouclierSession:
        if session_id not in self.sessions:
            self.sessions[session_id] = BouclierSession(self.ner)
        return self.sessions[session_id]

    def _session_etat(self, state: dict):
        if not state.get("avec_bouclier"):
            return None
        return self._session(state["session_id"])

    def _journaliser(self, state: dict, evenement: str, **donnees) -> dict:
        return self.journal.enregistrer(state["session_id"], state["tour"], evenement, **donnees)

    # ------------------------------------------------------------------ #
    # Nœuds LangGraph
    # ------------------------------------------------------------------ #
    def noeud_router(self, state: dict) -> dict:
        question = state["question"]
        try:
            route = self.llm.router(question)
        except Exception as e:  # noqa: BLE001
            rec = self._journaliser(state, "routage", route="erreur", erreur=type(e).__name__)
            return {"route": "erreur", "erreur": f"routage: {e}", "payloads": [question], "evenements": [rec]}
        if route not in ("faq", "action"):
            route = "faq"
        rec = self._journaliser(state, "routage", route=route, modele=getattr(self.llm, "nom", "?"))
        return {"route": route, "payloads": [question], "evenements": [rec]}

    def noeud_faq(self, state: dict) -> dict:
        session = self._session_etat(state)
        docs = self.rag.chercher(state["question"], k=3)
        docs_masques, nouvelles = [], set()
        for d in docs:
            # Un seul appel de détection par document (le texte complet contient déjà le
            # titre et la « Réponse courte ») : avec le NER, cela divise la latence FAQ par 3.
            texte = d["texte"]
            if session is not None:
                # source « rag » : les données d'un autre client trouvées dans un
                # document ne seront jamais restaurées dans la réponse finale.
                texte, nouv = session.masquer(texte, source="rag")
                nouvelles.update(nouv)
            docs_masques.append({"id": d["id"], "score": d.get("score", 0.0), "texte": texte})
        contexte = self.rag.formater(docs_masques)
        reponse = self.llm.repondre(state["question"], contexte, nature="faq")
        source = docs[0]["id"] if docs else ""
        rec = self._journaliser(state, "rag", source=source, documents=[d["id"] for d in docs],
                                scores=[round(d.get("score", 0.0), 3) for d in docs],
                                nouvelles_etiquettes=sorted(nouvelles))
        return {"docs": docs_masques, "source": source, "reponse_masquee": reponse,
                "payloads": [contexte + "\n\nQuestion : " + state["question"]], "evenements": [rec]}

    def noeud_decider(self, state: dict) -> dict:
        try:
            decision = self.llm.choisir_outil(state["question"], SCHEMA_OUTILS)
        except Exception:  # noqa: BLE001
            decision = None
        payload = ("Outils : " + json.dumps(SCHEMA_OUTILS, ensure_ascii=False) +
                   "\n\nQuestion : " + state["question"])
        noms = {o["nom"] for o in SCHEMA_OUTILS}
        if not isinstance(decision, dict) or decision.get("outil") not in noms:
            rec = self._journaliser(state, "decision", outil=None, ok=False)
            return {"erreur": "aucun outil valide choisi",
                    "reponse_masquee": "Désolé, je n'ai pas pu identifier l'action à effectuer.",
                    "payloads": [payload], "evenements": [rec]}
        outil = decision["outil"]
        args = decision.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}
        rec = self._journaliser(state, "decision", outil=outil, arguments_modele=_journal_args(state, args))
        return {"outil": outil, "arguments_modele": args, "payloads": [payload], "evenements": [rec]}

    def noeud_outil(self, state: dict) -> dict:
        session = self._session_etat(state)
        passerelle = Passerelle(self.outils, session)
        try:
            r = passerelle.executer(state["outil"], state.get("arguments_modele") or {})
        except Exception as e:  # noqa: BLE001
            rec = self._journaliser(state, "outil", outil=state["outil"], ok=False, erreur=type(e).__name__)
            return {"erreur": f"outil: {e}", "reponse_masquee": "Désolé, le service est momentanément indisponible.",
                    "payloads": [], "evenements": [rec]}
        visible = state.get("avec_bouclier", False)
        rec = self._journaliser(
            state, "outil", outil=state["outil"], ok=True,
            arguments_modele=_journal_args(state, state.get("arguments_modele") or {}),
            resultat_masque=r["resultat_masque"] if visible else "(non journalisé — mode sans bouclier)",
            nouvelles_etiquettes=r["nouvelles_etiquettes"],
        )
        return {"arguments_outil": r["arguments_reels"], "resultat_outil": r["resultat_masque"],
                "payloads": [], "evenements": [rec]}

    def noeud_reponse(self, state: dict) -> dict:
        contexte = state.get("resultat_outil", "")
        reponse = self.llm.repondre(state["question"], contexte, nature="outil")
        rec = self._journaliser(state, "reponse", longueur=len(reponse), modele=getattr(self.llm, "nom", "?"))
        payload = "Résultat d'outil :\n" + contexte + "\n\nQuestion : " + state["question"]
        return {"reponse_masquee": reponse, "payloads": [payload], "evenements": [rec]}

    def noeud_erreur(self, state: dict) -> dict:
        rec = self._journaliser(state, "erreur", erreur=state.get("erreur", "inconnue"))
        return {"reponse_masquee": "Désolé, je n'ai pas pu traiter votre demande.",
                "payloads": [], "evenements": [rec]}

    # ------------------------------------------------------------------ #
    # API publique
    # ------------------------------------------------------------------ #
    def chat(self, session_id: str, message: str, avec_bouclier: bool = True) -> dict:
        """Un tour de conversation. Renvoie la réponse finale et toute la trace."""
        with self._verrou:
            t0 = time.perf_counter()
            session = self._session(session_id)
            tour = self.tours.get(session_id, 0) + 1
            self.tours[session_id] = tour

            if avec_bouclier:
                question, nouvelles = session.masquer(message)
                rec_entree = self.journal.enregistrer(
                    session_id, tour, "entree", mode="avec_bouclier",
                    question_masquee=question, nb_etiquettes=len(nouvelles), etiquettes=nouvelles)
            else:
                question = message
                nouvelles = []
                rec_entree = self.journal.enregistrer(
                    session_id, tour, "entree", mode="sans_bouclier", longueur=len(message))

            etat = {"session_id": session_id, "tour": tour, "avec_bouclier": avec_bouclier,
                    "question": question, "payloads": [], "evenements": []}
            sortie = self.graphe.invoke(etat)

            reponse_masquee = sortie.get("reponse_masquee", "")
            reponse = session.restaurer_reponse(reponse_masquee) if avec_bouclier else reponse_masquee
            rec_sortie = self.journal.enregistrer(session_id, tour, "sortie",
                                                  longueur=len(reponse), restauree=avec_bouclier)
            evenements = [rec_entree] + list(sortie.get("evenements", [])) + [rec_sortie]
            return {
                "session_id": session_id, "tour": tour, "avec_bouclier": avec_bouclier,
                "question_masquee": question,
                "entites_masquees": nouvelles,
                "reponse": reponse, "reponse_masquee": reponse_masquee,
                "route": sortie.get("route"), "outil": sortie.get("outil"),
                "arguments_modele": sortie.get("arguments_modele"),
                "arguments_outil": sortie.get("arguments_outil"),
                "resultat_outil_masque": sortie.get("resultat_outil"),
                "source": sortie.get("source"),
                "documents": [d["id"] for d in sortie.get("docs", [])],
                "payloads": sortie.get("payloads", []),
                "evenements": evenements,
                "table": session.instantane()["table"] if avec_bouclier else {},
                "origines": session.instantane()["origines"] if avec_bouclier else {},
                "duree_ms": round((time.perf_counter() - t0) * 1000, 2),
                "erreur": sortie.get("erreur"),
            }

    def reset(self) -> dict:
        with self._verrou:
            self.sessions.clear()
            self.tours.clear()
            try:
                self.outils.appeler("reinitialiser_banque", {})
            except Exception:  # noqa: BLE001
                pass
            return {"ok": True}

    def sante(self) -> dict:
        return {
            "ok": True, "llm": getattr(self.llm, "nom", "?"),
            "rag_documents": len(self.rag.docs),
            "outils": type(self.outils).__name__,
            "couche3_ner": self.ner is not None,
            "sessions": len(self.sessions), "journal": str(self.journal.chemin),
        }

    def fermer(self):
        try:
            self.outils.arreter()
        except Exception:  # noqa: BLE001
            pass
