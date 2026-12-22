"""
Modèles de langage branchables.

Deux implémentations :
    MockLLM                déterministe, hors ligne, sans clé d'API. C'est le mode
                           par défaut de la démo et de l'évaluation : il « voit »
                           exactement le même texte que le modèle (masqué ou non),
                           et ses règles d'extraction (placeholders [CIN_1], …)
                           imitent ce qu'un vrai LLM doit faire.
    OpenAICompatibleLLM    client minimal pour toute API /chat/completions
                           (OpenAI, vLLM, Ollama, LM Studio…), activé par
                           HIDEME_LLM=openai + HIDEME_LLM_BASE_URL + HIDEME_LLM_MODELE.

Les trois décisions du graphe passent par ce même contrat :
    router(question)                  -> "faq" | "action"
    choisir_outil(question, outils)   -> {"outil", "arguments"} ou None
    repondre(question, contexte, nature) -> texte
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from hideme.detecteurs import regles

# Sujets de réclamation reconnus par le modèle simulé (déjà présents dans le message).
SUJETS_CONNUS = [
    "Carte avalée", "Virement non reçu", "Frais bancaires contestés",
    "Prélèvement inconnu", "Application ne fonctionne pas",
]

_RE_CIN = re.compile(r"\[CIN_\d+\]")
_RE_TEL = re.compile(r"\[TEL_\d+\]")


def detecter_intention(question: str) -> str | None:
    """Intention d'action, lue uniquement dans le texte (jamais dans la table)."""
    q = question.lower()
    mots_tel = ["téléphone", "telephone", "télé ", "tele ", "rqm", "رقم الهاتف", "هاتف", " numéro", "numero"]
    verbes_changement = ["changer", "change", "nbdel", "bdel", "modifier", "تغيير", "بدل", "nouveau", "jdid", "جديد"]
    if any(w in q for w in mots_tel) and any(w in q for w in verbes_changement):
        return "changer_telephone"
    if ("réclamation" in q or "reclamation" in q or "شكوى" in q) and any(
            w in q for w in ["ouvrir", "nftah", "فتح", "déposer", "deposer", "faire une", "veux", "bghit"]):
        return "ouvrir_reclamation"
    if any(w in q for w in ["solde", "رصيد", "balance", "ch7al l", "combien il y a sur mon compte",
                             "combien y a-t-il", "combien il y a"]):
        return "consulter_solde"
    return None


def _extraire(question: str, type_: str) -> str | None:
    """Valeur d'un type : placeholder s'il existe, sinon détection sur le texte brut."""
    motif = _RE_CIN if type_ == "CIN" else _RE_TEL
    m = motif.search(question)
    if m:
        return m.group(0)
    for e in regles.detecter(question):
        if e["type"] == type_:
            return e["valeur"]
    return None


def _sujet(question: str) -> str:
    q = question.lower()
    for sujet in SUJETS_CONNUS:
        if sujet.lower() in q:
            return sujet
    m = re.search(r"(?:sujet|الموضوع|موضوع)\s*[:：]\s*([^.\n]+)", question, re.IGNORECASE)
    return m.group(1).strip() if m else "Demande client"


class MockLLM:
    nom = "mock-déterministe (hors ligne)"

    # ------------------------------------------------------------------ #
    def router(self, question: str) -> str:
        return "action" if detecter_intention(question) is not None else "faq"

    def choisir_outil(self, question: str, outils=None):
        intention = detecter_intention(question)
        if intention is None:
            return None
        cin = _extraire(question, "CIN")
        if cin is None:
            return None
        if intention == "consulter_solde":
            return {"outil": "consulter_solde", "arguments": {"cin": cin}}
        if intention == "changer_telephone":
            tel = _extraire(question, "TEL")
            if tel is None:
                return None
            return {"outil": "changer_telephone",
                    "arguments": {"cin": cin, "nouveau_telephone": tel}}
        if intention == "ouvrir_reclamation":
            return {"outil": "ouvrir_reclamation",
                    "arguments": {"cin": cin, "sujet": _sujet(question)}}
        return None

    def repondre(self, question: str, contexte: str, nature: str = "faq") -> str:
        if nature == "faq":
            premiere = contexte.strip().splitlines()[0] if contexte.strip() else ""
            m = re.match(r"^(?:#\s*)?\[?(D\d+)\]?\s*[—–\-:]?\s*(.*)", premiere)
            doc_id, titre = (m.group(1), m.group(2)) if m else ("?", "")
            courte = ""
            for ligne in contexte.splitlines():
                if ligne.lower().startswith("réponse courte:"):
                    courte = ligne.split(":", 1)[1].strip()
                    break
            if courte:
                return f"D'après le document {doc_id} ({titre}) : {courte}"
            return "Je n'ai pas trouvé cette information dans les documents internes."

        if nature == "outil":
            try:
                d = json.loads(contexte)
            except Exception:  # noqa: BLE001
                return "L'outil a renvoyé une réponse illisible."
            if not d.get("ok"):
                return "Désolé, l'opération n'a pas pu aboutir : " + str(d.get("erreur", "erreur inconnue"))
            if "solde" in d:
                return (f"Le solde de votre compte est de {float(d['solde']):.2f} "
                        f"{d.get('devise', 'MAD')}.")
            if "ticket" in d:
                return (f"Votre réclamation {d['ticket']} a bien été ouverte. "
                        f"Sujet : {d.get('sujet', '')}.")
            if "telephone" in d:
                return (f"Le numéro de téléphone {d['telephone']} a bien été enregistré pour le client "
                        f"{d.get('client', '')} (CIN {d.get('cin', '')}).")
            return str(d.get("message", "Opération effectuée."))

        return "Désolé, je n'ai pas pu traiter votre demande."


class OpenAICompatibleLLM:
    """Client minimal pour une API /chat/completions compatible OpenAI."""

    nom = "openai-compatible"

    def __init__(self, base_url: str, api_key: str, modele: str, timeout: float = 60.0):
        if not base_url or not modele:
            raise ValueError("HIDEME_LLM=openai exige HIDEME_LLM_BASE_URL et HIDEME_LLM_MODELE")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.modele = modele
        self.timeout = timeout
        self._repli = MockLLM()

    def _appel(self, messages: list[dict], json_attendu: bool = False) -> str:
        corps = {"model": self.modele, "messages": messages, "temperature": 0}
        if json_attendu:
            corps["response_format"] = {"type": "json_object"}
        requete = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(corps).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})},
            method="POST",
        )
        with urllib.request.urlopen(requete, timeout=self.timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]

    @staticmethod
    def _json(texte: str) -> dict:
        m = re.search(r"\{.*\}", texte, re.DOTALL)
        return json.loads(m.group(0)) if m else {}

    def router(self, question: str) -> str:
        try:
            r = self._json(self._appel([
                {"role": "system", "content": "Tu es un routeur. Réponds uniquement en JSON "
                 "{\"route\":\"faq\"} ou {\"route\":\"action\"}. action = consulter un solde, "
                 "changer un téléphone ou ouvrir une réclamation. Sinon faq."},
                {"role": "user", "content": question},
            ], json_attendu=True))
            return r.get("route") if r.get("route") in ("faq", "action") else "faq"
        except Exception:  # noqa: BLE001
            return self._repli.router(question)

    def choisir_outil(self, question: str, outils=None):
        try:
            from hideme.plateforme.outils import SCHEMA_OUTILS
            r = self._json(self._appel([
                {"role": "system", "content": "Tu choisis un outil. Les valeurs entre crochets "
                 "[CIN_1], [TEL_1] sont des jetons à recopier tels quels dans les arguments. "
                 "Réponds en JSON {\"outil\": nom, \"arguments\": {...}} ou {\"outil\": null}."},
                {"role": "user", "content": question + "\n\nOutils : " + json.dumps(
                    outils if outils is not None else SCHEMA_OUTILS, ensure_ascii=False)},
            ], json_attendu=True))
            if not r.get("outil"):
                return None
            return {"outil": r["outil"], "arguments": r.get("arguments", {})}
        except Exception:  # noqa: BLE001
            return self._repli.choisir_outil(question, outils)

    def repondre(self, question: str, contexte: str, nature: str = "faq") -> str:
        try:
            consigne = ("Réponds au client en français, à partir UNIQUEMENT du contexte. "
                        "Recopie les jetons entre crochets [NOM_1], [TEL_1] tels quels.")
            if nature == "outil":
                consigne = ("Réponds au client en français à partir du résultat d'outil ci-dessous. "
                            "Recopie les jetons entre crochets tels quels.")
            return self._appel([
                {"role": "system", "content": consigne},
                {"role": "user", "content": f"Question : {question}\n\nContexte :\n{contexte}"},
            ])
        except Exception:  # noqa: BLE001
            return self._repli.repondre(question, contexte, nature)
