"""
Outils de la « Banque Atlas » : une banque inventée, avec des clients inventés.

La base documentaire (RAG) est dans rag.py et data/docs_banque/.

Ce sont les fonctions que l'agent peut appeler. Elles représentent le système d'information de la
banque (cœur bancaire, CRM, base documentaire). Ici tout est en mémoire et inventé.

RÈGLE : aucune vraie donnée personnelle dans ce fichier. Tous les noms, CIN, téléphones, RIB sont inventés.

L'agent (le modèle externe) ne voit jamais les vraies valeurs : la passerelle (passerelle.py) restaure les
étiquettes [CIN_1] -> BK123456 juste avant d'appeler ces fonctions, et masque leurs résultats juste après.
"""

import copy
import threading
from datetime import date

from langchain_core.tools import tool

_VERROU = threading.Lock()   # la banque de démo est en mémoire : une écriture à la fois

# ---------------------------------------------------------------------------------------------------
# Base clients (inventée)
# ---------------------------------------------------------------------------------------------------

CLIENTS = {
    "BK123456": {"nom": "Karim Alaoui", "tel": "0612345678", "solde": 14250.75, "agence": "Maarif",
                 "cartes": [{"fin": "4417", "type": "Visa Classic", "statut": "active"}],
                 "rib": "007810000012345678901255"},
    "BE789012": {"nom": "Hind Berkani", "tel": "0661234567", "solde": 3890.00, "agence": "Anfa",
                 "cartes": [{"fin": "9021", "type": "Mastercard Gold", "statut": "active"},
                            {"fin": "3350", "type": "Visa Electron", "statut": "opposée"}],
                 "rib": "011780000098765432109866"},
    "AA941485": {"nom": "Zakaria Toumi", "tel": "0638885393", "solde": 520.40, "agence": "Agdal",
                 "cartes": [{"fin": "7788", "type": "Visa Classic", "statut": "active"}],
                 "rib": "022810000055555555555506"},
}

# (date, libellé, montant, tiers). « tiers » = les personnes nommées dans le libellé. Un vrai cœur bancaire garde le
# donneur d'ordre et le bénéficiaire dans des champs à part : il SAIT que ce sont des noms, il n'a pas à le deviner.
OPERATIONS = {
    "BK123456": [
        ("2026-12-10", "Virement reçu de Nadia Berrada", +1200.00, [("NOM", "Nadia Berrada")]),
        ("2026-12-09", "Paiement carte 4417 — Marjane Californie", -642.30, []),
        ("2026-12-08", "Prélèvement Maroc Telecom, contrat 0612345678", -199.00, []),
        ("2026-12-05", "Retrait GAB Maarif", -500.00, []),
    ],
    "BE789012": [
        ("2026-12-11", "Virement émis vers Youssef Berkani, RIB 013524273167232686563510", -800.00,
         [("NOM", "Youssef Berkani"), ("RIB", "013524273167232686563510")]),
        ("2026-12-07", "Salaire — Société Atlas Textile", +6500.00, []),
    ],
    "AA941485": [
        ("2026-12-11", "Paiement carte 7788 — Glovo", -85.00, []),
        ("2026-12-10", "Virement reçu de Salma Toumi", +300.00, [("NOM", "Salma Toumi")]),
    ],
}

RECLAMATIONS = []  # tickets créés pendant la session
RENDEZ_VOUS = []

_ETAT_INITIAL = copy.deepcopy(CLIENTS)


def reinitialiser():
    """Remet la banque dans son état de départ (cartes actives, aucun ticket). Pour les évaluations."""
    with _VERROU:
        for cin, c in _ETAT_INITIAL.items():
            CLIENTS[cin] = copy.deepcopy(c)
        RECLAMATIONS.clear()
        RENDEZ_VOUS.clear()


def _client(cin):
    cin = (cin or "").replace(" ", "").upper()
    return cin, CLIENTS.get(cin)


# ---------------------------------------------------------------------------------------------------
# Outils exposés à l'agent
# ---------------------------------------------------------------------------------------------------

@tool
def consulter_solde(cin: str) -> str:
    """Donne le solde du compte d'un client, à partir de son numéro de CIN."""
    cin, c = _client(cin)
    if not c:
        return f"Aucun client avec le CIN {cin}."
    return f"Solde du compte de {c['nom']} (CIN {cin}) : {c['solde']:.2f} DH. Agence : {c['agence']}."


@tool
def dernieres_operations(cin: str, nombre: int = 3) -> str:
    """Liste les dernières opérations du compte d'un client (virements, paiements, retraits)."""
    cin, c = _client(cin)
    if not c:
        return f"Aucun client avec le CIN {cin}."
    lignes = [f"{d} : {lib} : {m:+.2f} DH" for d, lib, m, _ in OPERATIONS.get(cin, [])[:nombre]]
    return f"Dernières opérations de {c['nom']} :\n" + "\n".join(lignes)


@tool
def bloquer_carte(cin: str, motif: str = "perte ou vol") -> str:
    """Met en opposition (bloque) la carte active d'un client. À utiliser en cas de perte, vol ou fraude."""
    cin, c = _client(cin)
    if not c:
        return f"Aucun client avec le CIN {cin}."
    with _VERROU:
        actives = [k for k in c["cartes"] if k["statut"] == "active"]
        if not actives:
            return f"Aucune carte active pour {c['nom']}."
        k = actives[0]
        k["statut"] = "opposée"
    return (f"Carte {k['type']} se terminant par {k['fin']} mise en opposition pour {c['nom']} (motif : {motif}). "
            f"Une nouvelle carte sera disponible à l'agence {c['agence']} sous 5 jours ouvrés.")


@tool
def ouvrir_reclamation(cin: str, motif: str, telephone: str = "") -> str:
    """Ouvre un ticket de réclamation pour un client (virement non reçu, prélèvement contesté, etc.)."""
    cin, c = _client(cin)
    if not c:
        return f"Aucun client avec le CIN {cin}."
    with _VERROU:
        numero = f"REC-{date.today():%Y%m%d}-{len(RECLAMATIONS) + 1:03d}"
        RECLAMATIONS.append({"numero": numero, "cin": cin, "motif": motif, "tel": telephone or c["tel"]})
    return (f"Réclamation {numero} ouverte pour {c['nom']}. Motif : {motif}. "
            f"Le service client rappellera le {telephone or c['tel']} sous 48 h.")


@tool
def prendre_rdv(cin: str, date_souhaitee: str, agence: str = "") -> str:
    """Prend un rendez-vous en agence pour un client à une date donnée."""
    cin, c = _client(cin)
    if not c:
        return f"Aucun client avec le CIN {cin}."
    agence = agence or c["agence"]
    with _VERROU:
        RENDEZ_VOUS.append({"cin": cin, "date": date_souhaitee, "agence": agence})
    return f"Rendez-vous confirmé pour {c['nom']} le {date_souhaitee} à l'agence {agence}, à 10 h."


@tool
def rechercher_documents(question: str) -> str:
    """Cherche dans la base documentaire interne de la banque (frais, plafonds, délais, procédures, agences).
    Donne la question en français ou en darija ; renvoie les passages les plus proches, avec leur source."""
    from hideme.agent import rag
    resultats = rag.rechercher(question, k=3)
    if not resultats:
        return "Aucun document trouvé sur ce sujet."
    return "\n\n".join(f"[{r['source']} — {r['section']}] {r['texte']}" for r in resultats)


def declarer_sensibles(nom_outil, args):
    """Les champs que la banque sait sensibles dans la réponse d'un outil : [(type, valeur), ...].
    La passerelle les inscrit dans la table AVANT de masquer le résultat : ils sont alors masqués à coup sûr
    (règle « table d'abord »), même si la couche 3 est absente ou se trompe. Les détecteurs restent là pour
    le texte libre, que personne ne peut déclarer d'avance."""
    cin, c = _client((args or {}).get("cin"))
    if not c:
        return []
    champs = [("CIN", cin), ("NOM", c["nom"]), ("TEL", c["tel"]), ("RIB", c["rib"])]
    if nom_outil == "dernieres_operations":
        for _, _, _, tiers in OPERATIONS.get(cin, []):
            champs += tiers
    return champs


# Vérité terrain pour les tests : toutes les valeurs personnelles que les outils peuvent laisser sortir.
# Aucune ne doit jamais atteindre le modèle externe (tests/test_agent.py, tests/demo_agent.py).
VALEURS_SENSIBLES = set()
for _cin, _c in CLIENTS.items():
    VALEURS_SENSIBLES |= {_cin, _c["nom"], _c["tel"], _c["rib"]}
VALEURS_SENSIBLES |= {"Nadia Berrada", "Youssef Berkani", "Salma Toumi", "013524273167232686563510",
                      # dans la base documentaire (agences_et_horaires.md) : coordonnées inventées, mais nominatives
                      "Salma Idrissi", "Youssef Benjelloun", "Hind Chraibi", "0522 98 76 54", "0522 23 45 67", "0522 58 12 34"}

OUTILS = [consulter_solde, dernieres_operations, bloquer_carte, ouvrir_reclamation, prendre_rdv, rechercher_documents]
PAR_NOM = {o.name: o for o in OUTILS}
