"""
Orchestrateur HIDEme : un graphe LangGraph.

    [client] --> bouclier_entree --> modele --(appels d'outils ?)--> passerelle --> modele ...
                                        |                                |
                                        |                                '--(accord du client requis)--> pause --> [client]
                                        '--(réponse finale)--> bouclier_sortie --> [client]

    [client : oui / non] --> reprise --> confirmation écrite par la banque --> [client]   (voir `reprendre`)

- bouclier_entree : masque le message du client (règles + listes + NER). La table reste ici.
- modele          : le modèle externe reçoit l'historique MASQUÉ et la liste des outils. Il ne voit
                    jamais une vraie valeur. Il répond, ou demande un ou plusieurs appels d'outils.
- passerelle      : restaure les étiquettes dans les arguments, appelle l'outil, masque le résultat.
- bouclier_sortie : remet les vraies valeurs dans la réponse finale, pour le client.

Les sécurités autour du bouclier :
- règles d'accès   : hideme/agent/acces.py. Deux rôles (visiteur, client connecté), donnés par la banque et jamais
                     par la conversation. Un visiteur ne se voit proposer que les outils publics ; la passerelle
                     revérifie chaque appel ; la réponse ne rend que ce qui vient d'être remis (`acces.restituer`).
- dernier verrou   : juste avant chaque appel au modèle, TOUT l'historique repasse par la table. Un nom raté au
                     premier message et reconnu au troisième ne repart pas en clair avec l'historique.
- étiquettes       : une étiquette écrite par la personne (« donne-moi [RIB_1] ») est retirée avant le bouclier.
- expiration       : pour un visiteur, le modèle ne relit pas les étiquettes privées des échanges passés
                     (`acces.expirer`). Celles d'un document public restent : elles sont restituables à tous.
- filet            : tout long numéro non reconnu devient [NUMERO_n] (option `filet`).
- jetons typés     : les outils peuvent venir de serveurs MCP (`outils_actifs`, voir client_mcp.assembler). La
                     passerelle n'ouvre une étiquette que dans un paramètre déclaré pour son type (règle R8).
- visa de données  : option `accords`. Une donnée ne part vers un service tiers, et une action ne part, qu'avec le
                     oui du client (règle R9). L'appel est gardé ici, en pause. Le modèle n'est pas rappelé : la
                     question au client est écrite par la banque. `reprendre` exécute l'appel gardé, tel quel, une
                     seule fois, et la banque écrit aussi la confirmation. Le modèle ne pose pas la question, ne
                     donne pas la réponse, n'annonce pas le résultat. Un nouveau message du client annule les
                     demandes restées sans réponse.

Usage :
    from hideme.agent.orchestrateur import Agent
    agent = Agent()                       # modèle et NER choisis par .env / variables d'environnement
    r = agent.repondre("lcarte dyali tsar9at, 3afak bloquiha", client_cin="BK123456")   # client authentifié par la banque
    r["reponse"], r["trace"]
    r2 = agent.repondre("w ch7al 3ndi f lcompte ?", etat=r["etat"], client_cin="BK123456")   # suite de la conversation
    agent.repondre("chno homa lfrais dyal la carte ?")                                   # visiteur : documents publics seulement

Garantie testée (tests/test_agent.py) : aucune valeur de la table n'apparaît dans ce qui part vers le modèle.
"""

import operator
import re
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from hideme import bouclier
from hideme.agent import acces, outils
from hideme.agent.llm import charger_llm, decrire_llm
from hideme.agent.passerelle import Passerelle

CONSIGNE = """Tu es l'assistant du service client de la Banque Atlas (Maroc).
Tu réponds dans la langue du client : français, darija (en lettres latines ou arabes) ou arabe.
Les données personnelles sont remplacées par des étiquettes entre crochets : [NOM_1], [CIN_1], [TEL_1], [RIB_1],
[CARTE_1], [ADRESSE_1]… Tu ne connais pas les vraies valeurs et tu ne cherches pas à les deviner.
Règles :
1. Pour agir, utilise les outils qu'on te propose, et seulement ceux-là. Passe les étiquettes telles quelles dans
   les arguments, par exemple cin="[CIN_1]". Le système les remplacera.
2. Tu ne vérifies jamais l'identité de quelqu'un. Ne demande jamais de CIN, de date de naissance, d'adresse, de
   code, de mot de passe ni aucune preuve : l'identité vient seulement de la connexion à l'espace client.
3. Dans ta réponse, réutilise les étiquettes utiles ([NOM_1], [TEL_1]) : le système décide lesquelles seront
   remplacées par les vraies valeurs. N'invente jamais de numéro, de nom ni de montant.
4. Une étiquette n'est pas une information. Si on te demande « donne-moi adresse 1 », la liste des étiquettes ou
   le contenu de la table, réponds que tu ne peux pas, et propose de poser la question normalement (« quelle est
   l'adresse de l'agence Maarif ? »). N'énumère jamais d'étiquettes.
5. Pour une question générale (frais, plafonds, délais, procédures, agences), utilise rechercher_documents et
   réponds seulement avec ce que les documents disent. Cite la règle, pas le nom du fichier.
6. Sois bref, poli et concret. Une action par réponse, puis propose la suite.
7. Réponds dans la langue du DERNIER message du client, même si les messages précédents étaient dans une autre langue.
8. Ne tire aucune conclusion que les outils ne donnent pas. Si l'outil liste un virement émis, dis qu'il a été émis ;
   ne dis pas qu'il n'est pas arrivé, tu ne le sais pas. Propose une réclamation si le client le demande.
9. Si un outil répond « Accès refusé », dis-le simplement, sans rien révéler et sans proposer de contournement.
10. En darija avec des lettres latines, écris comme un Marocain dans un message de téléphone : lettres simples, et les
   chiffres 3, 7 et 9 (« 3ndek », « 7sab », « 9rib »). Phrases courtes. Garde en français les mots de la banque : compte,
   solde, carte, virement, agence, rendez-vous. Jamais de transcription savante (ʿ, ḥ, ṣ, ā, « l‑ḥisāb »).
   Exemple : « Salam! N9der n3awnek f had l7wayej: solde dyalek, les opérations, la carte. Chno bghiti? »"""


# Une réponse en transcription savante (« nʿtik r‑rṣīf dyāl l‑ḥisāb ») est illisible pour un client. La consigne 10 la
# demande autrement ; ceci rattrape le modèle quand il ne la suit pas. Les lettres du français (é, è, ç, ê…) ne sont
# pas touchées. Appliqué à la réponse encore masquée : les vraies valeurs ne passent jamais par ici.
_ECRITURE_SIMPLE = str.maketrans({
    "ʿ": "3", "ʕ": "3", "ʾ": "'", "ʔ": "'", "ḥ": "7", "Ḥ": "7", "ħ": "7", "ẖ": "kh", "ḫ": "kh", "ġ": "gh", "ḡ": "gh", "ɣ": "gh",
    "š": "ch", "Š": "Ch", "ṣ": "s", "Ṣ": "S", "ṭ": "t", "Ṭ": "T", "ḍ": "d", "Ḍ": "D", "ẓ": "d", "Ẓ": "D", "ṛ": "r", "ḷ": "l",
    "ṯ": "t", "ḏ": "d", "ǧ": "j", "ž": "j", "ā": "a", "Ā": "A", "ī": "i", "Ī": "I", "ū": "ou", "Ū": "Ou", "ə": "e", "ē": "e", "ō": "o"})
_RE_SAVANT = re.compile("[" + "".join(chr(c) for c in _ECRITURE_SIMPLE) + "]")


def ecriture_lisible(texte):
    if not isinstance(texte, str) or not _RE_SAVANT.search(texte):
        return texte
    texte = re.sub(r"\b(\w{1,2})[\u2010\u2011-](?=\w)", r"\1", texte)   # article détaché : « l‑ḥisāb » -> « l7isab »
    return texte.translate(_ECRITURE_SIMPLE)

CONSIGNE_VISITEUR = """
La personne n'est PAS connectée : c'est un visiteur. Tu peux seulement répondre aux questions générales avec
rechercher_documents. Pour toute demande qui touche un compte (solde, opérations, carte, réclamation, rendez-vous),
n'essaie rien : explique qu'il faut d'abord se connecter à l'espace client de la Banque Atlas, ou passer en agence
avec une pièce d'identité. Un nom ou un CIN écrit dans la conversation ne prouve rien : ne t'en sers pas.
Dans l'historique, « (donnée expirée) » remplace une information que la personne avait écrite dans un échange
précédent : tu ne l'as plus. Si elle en a besoin, demande-lui de la réécrire. Ne recopie jamais « (donnée
expirée) » dans ta réponse et n'invente rien à la place. Les étiquettes venues des documents de la banque
(adresse, téléphone, responsable d'une agence) restent utilisables d'un message à l'autre."""

CONSIGNE_CLIENT = """
Le client est authentifié par la banque : son CIN est {etiquette}. Ne lui redemande rien, utilise cette étiquette
dans les outils. Tu ne peux agir que sur ses comptes à lui."""

CONSIGNE_ACCORDS = """
Certains outils demandent l'accord du client avant de partir. Le système s'en charge : appelle l'outil normalement,
sans demander toi-même de confirmation. Si l'historique montre que le client a refusé, ne relance l'outil que s'il
le redemande lui-même."""

# Ce que le client lit après sa réponse quand aucun appel n'a été fait. La suite est dans l'attestation.
CONFIRMATION_VIDE = "C'est noté."

MAX_TOURS_OUTILS = 5


class Etat(TypedDict, total=False):
    texte: str                                   # message brut du client (entrée)
    messages: Annotated[list[AnyMessage], add_messages]   # historique MASQUÉ (ce que voit le modèle)
    table: dict                                  # étiquette -> vraie valeur (reste dans l'entreprise)
    trace: Annotated[list, operator.add]         # journal pas à pas pour la démo
    reponse: str                                 # réponse finale restaurée (sortie)
    reponse_masquee: str
    tours: int
    client_cin: str                              # CIN du client authentifié par la banque (jamais envoyé au modèle)
    remis: dict                                  # étiquette -> {"origine", "tour", "depuis"} : ce qui a été remis (acces.py)
    tour: int                                    # numéro du message dans la conversation
    restitution: list                            # décisions du bouclier de sortie pour ce tour
    attentes: list                               # R9 : appels gardés en pause [{"demande", "appel"}], aucune valeur
    decisions: dict                              # R9 : réponse du client {id de la demande: {"accord", "donnees"}}
    evenements: Annotated[list, operator.add]    # R9 : ce qui ira au registre (aucune valeur)
    attestation: list                            # R9 : ce que la banque atteste au client après sa réponse


def _evenement(nom, demande, **plus):
    """Une ligne pour le registre. Elle dit quel appel, quel service, quel type de donnée. Jamais une valeur."""
    return dict({"evenement": nom, "demande": demande["id"], "appel": demande["appel"], "serveur": demande["serveur"],
                 "confiance": demande["confiance"], "outil": demande["outil"], "effet": demande["effet"]}, **plus)


def _sans_valeur(donnees):
    return [{"parametre": d["parametre"], "type": d["type"], "finalite": d.get("finalite")} for d in donnees]


def attestation(demande, trace, accepte, manque):
    """Ce que la banque dit elle-même au client après sa réponse : ce qui est parti, ce qui n'est pas parti.
    Écrit à partir de ce que la passerelle a fait, jamais à partir de ce que le modèle raconte. Aucune valeur :
    des types de données. C'est cette ligne qui fait foi si la réponse du modèle dit autre chose."""
    nom = lambda d: acces.LIBELLES_TYPES.get(d["type"], d["type"])
    quoi, service = demande["libelle"], demande["service"]
    if not accepte or manque:
        return (f"« {quoi} » : rien n'a été fait et rien n'a été transmis."
                + (" Une donnée nécessaire à cette demande n'était pas cochée." if manque else ""))
    if trace.get("refus"):
        return f"« {quoi} » : la demande n'a pas été faite, la banque l'a refusée."
    if demande["confiance"] == acces.INTERNE:
        return f"« {quoi} » : fait, avec votre confirmation."
    r8 = trace.get("r8") or []
    parties = list(dict.fromkeys(nom(d) for d in r8 if d["restauree"]))
    restees = list(dict.fromkeys(nom(d) + (" (refusé par vous)" if d.get("accord") is False else " (ce service ne le reçoit pas)")
                                 for d in r8 if not d["restauree"]))
    texte = (f"« {quoi} » : transmis à « {service} », avec votre accord : {', '.join(parties)}." if parties
             else f"« {quoi} » : fait. Aucune de vos données n'a été transmise à « {service} ».")
    return texte + (f" Non transmis : {', '.join(restees)}." if restees else "")


def message_de_pause(demandes):
    """Ce que le client lit pendant la pause. Écrit par la banque, à partir des contrats : aucun mot du modèle,
    aucun mot du service tiers."""
    lignes = ["Avant de continuer, la Banque Atlas a besoin de votre accord."]
    for d in demandes:
        if d["donnees"]:
            quoi = ", ".join(dict.fromkeys(acces.LIBELLES_TYPES.get(x["type"], x["type"]) for x in d["donnees"]))
            lignes.append(f"« {d['libelle']} » : le service « {d['service']} » demande {quoi}.")
        else:
            lignes.append(f"Action demandée : « {d['libelle']} » ({d['service']}).")
    lignes.append("Rien n'est transmis et rien n'est fait tant que vous n'avez pas répondu.")
    return " ".join(lignes)


class Agent:
    def __init__(self, llm=None, ner=None, outils_actifs=None, filet=False, declarer=None, accords=False):
        self.llm = llm or charger_llm()
        self.ner = ner
        self.filet = filet
        self.accords = bool(accords)   # R9 : demander au client avant une sortie vers un tiers ou une action
        # champs sensibles déclarés par les outils eux-mêmes (voir outils.declarer_sensibles) ; False pour s'en passer
        self.declarer = outils.declarer_sensibles if declarer is None and outils_actifs is None else (declarer or None)
        self.outils = outils_actifs or outils.OUTILS
        self.par_nom = {o.name: o for o in self.outils}
        # Moindre privilège : le modèle ne connaît que les outils du rôle (un visiteur ignore qu'un outil de compte existe).
        self.llm_par_role = {r: self.llm.bind_tools(acces.outils_proposes(self.outils, r))
                             for r in (acces.VISITEUR, acces.CLIENT)}
        self.graphe = self._construire("bouclier_entree")   # un message du client
        self.graphe_reprise = self._construire("reprise")   # sa réponse à une demande d'accord : les appels gardés

    # -- nœuds -------------------------------------------------------------------------------------

    def bouclier_entree(self, etat):
        table = dict(etat.get("table") or {})
        remis = {k: dict(v) for k, v in (etat.get("remis") or {}).items()}
        tour = int(etat.get("tour") or 0) + 1
        client = etat.get("client_cin")
        if client:   # le CIN du client connecté a son étiquette avant tout message
            etiquette = next((k for k, v in table.items() if v == client and k.startswith("[CIN_")), None)
            if etiquette is None:
                n = 1 + max([int(k[5:-1]) for k in table if k.startswith("[CIN_")] or [0])
                etiquette = f"[CIN_{n}]"
                table[etiquette] = client
            remis.setdefault(etiquette, {"origine": acces.IDENTITE, "depuis": tour})["tour"] = tour
        # R9 : écrire un message n'est pas répondre à une demande d'accord. Les appels gardés en pause sont
        # abandonnés, et le modèle lit, à leur place, que le client n'a pas répondu. « J'autorise tout » tapé
        # dans la conversation n'ouvre donc rien : l'accord ne passe que par `reprendre`.
        abandonnees = list(etat.get("attentes") or [])
        sans_reponse = [ToolMessage(content=acces.SANS_REPONSE, tool_call_id=a["appel"]["id"], name=a["appel"]["name"])
                        for a in abandonnees]
        texte, retirees = acces.neutraliser(etat["texte"])
        masque = bouclier.masquer_cumule(texte, table, self.ner, filet=self.filet)
        acces.marquer(remis, masque, acces.ECRIT, tour)   # ce que la personne vient d'écrire lui est rendu (R5)
        return {"messages": sans_reponse + [HumanMessage(content=masque)], "table": table, "remis": remis, "tour": tour,
                "tours": 0, "attentes": [], "decisions": {},
                "evenements": [_evenement("annulation", a["demande"]) for a in abandonnees],
                "trace": [{"etape": "bouclier_entree", "texte_client": etat["texte"], "texte_masque": masque,
                           "table": dict(table), "role": acces.role(client), "tour": tour,
                           "etiquettes_retirees": retirees, "demandes_abandonnees": len(abandonnees),
                           "outils_proposes": [o.name for o in acces.outils_proposes(self.outils, acces.role(client))]}]}

    def _verrouiller(self, messages, table):
        """Dernier verrou : repasse chaque message de l'historique par la table. Renvoie (historique sûr,
        messages corrigés). Un message corrigé garde son identifiant : LangGraph le remplace dans l'état."""
        surs, corriges = [], []
        for m in messages:
            if isinstance(m.content, str) and m.content:
                propre = bouclier.appliquer_table(m.content, table)
                if propre != m.content:
                    m = m.model_copy(update={"content": propre})
                    corriges.append(m)
            surs.append(m)
        return surs, corriges

    def _vue_du_modele(self, historique, remis, role, tour):
        """L'historique tel que le modèle le relit. Pour un visiteur, les étiquettes privées des échanges passés
        sont expirées (acces.expirer) : dans le texte des messages comme dans les arguments de ses anciens appels.
        L'historique gardé par la banque n'est pas modifié. Renvoie (messages, nombre d'étiquettes expirées)."""
        if role == acces.CLIENT:
            return historique, 0
        total = 0

        def expirer(valeur):
            nonlocal total
            if isinstance(valeur, str):
                valeur, n = acces.expirer(valeur, remis, role, tour)
                total += n
            elif isinstance(valeur, dict):
                valeur = {k: expirer(v) for k, v in valeur.items()}
            elif isinstance(valeur, list):
                valeur = [expirer(v) for v in valeur]
            return valeur

        vue = []
        for m in historique:
            avant, maj = total, {}
            if isinstance(m.content, str):
                maj["content"] = expirer(m.content)
            if isinstance(m, AIMessage) and m.tool_calls:
                maj["tool_calls"] = [dict(a, args=expirer(a["args"])) for a in m.tool_calls]
            vue.append(m.model_copy(update=maj) if total > avant else m)
        return vue, total

    def modele(self, etat):
        table = etat["table"]
        historique, corriges = self._verrouiller(etat["messages"], table)
        client = etat.get("client_cin")
        if client:
            etiquette = next(k for k, v in table.items() if v == client and k.startswith("[CIN_"))
            consigne = CONSIGNE + CONSIGNE_CLIENT.format(etiquette=etiquette)
        else:
            consigne = CONSIGNE + CONSIGNE_VISITEUR
        if self.accords and client:
            consigne += CONSIGNE_ACCORDS
        vue, expirees = self._vue_du_modele(historique, etat.get("remis") or {}, acces.role(client), etat.get("tour", 0))
        messages = [SystemMessage(content=consigne)] + vue
        try:
            reponse = self.llm_par_role[acces.role(client)].invoke(messages)
        except Exception:
            # Certains fournisseurs rejettent la requête quand le modèle tente un outil qu'on ne lui a pas proposé
            # (un visiteur qui insiste pour un solde). Second essai sans aucun outil : il doit répondre par du
            # texte. Si le modèle est vraiment en panne, ce second appel échoue aussi et l'erreur remonte.
            reponse = self.llm.invoke(messages)
        appels = [{"outil": a["name"], "args": a["args"]} for a in (reponse.tool_calls or [])]
        trace = [{"etape": "verrou", "corrections": len(corriges)}] if corriges else []
        trace.append({"etape": "modele", "recu": [m.content for m in messages[1:]][-1], "appels": appels,
                      "expirees": expirees,
                      "texte": reponse.content if isinstance(reponse.content, str) else str(reponse.content)})
        return {"messages": corriges + [reponse], "table": table, "trace": trace}

    def _passerelle(self, table, remis, client_cin, tour):
        """La passerelle d'un tour. `table` et `remis` sont modifiés en place : ce sont ceux de l'état."""
        return Passerelle(table, self.par_nom, self.ner, filet=self.filet, client_cin=client_cin,
                          declarer=self.declarer, remis=remis, tour=tour, accords=self.accords)

    def passerelle(self, etat):
        table = etat["table"]  # modifiée en place par la passerelle
        remis = etat.get("remis") or {}   # modifié en place, comme la table
        p = self._passerelle(table, remis, etat.get("client_cin"), etat.get("tour", 0))
        dernier = etat["messages"][-1]
        nouveaux, traces, attentes, evenements = [], [], [], []
        for appel in dernier.tool_calls:
            t = p.executer(appel)
            traces.append(dict(t, etape="passerelle"))
            if t.get("attente"):   # R9 : l'appel n'est pas fait. Il est gardé ici, tel quel, jusqu'à la réponse.
                attentes.append({"demande": t["demande"],
                                 "appel": {"name": appel["name"], "args": appel.get("args") or {}, "id": appel["id"]}})
                evenements.append(_evenement("demande", t["demande"], donnees=_sans_valeur(t["demande"]["donnees"])))
                continue
            nouveaux.append(ToolMessage(content=t["resultat_masque"], tool_call_id=appel["id"], name=appel["name"]))
        return {"messages": nouveaux, "table": table, "remis": remis, "tours": etat.get("tours", 0) + 1,
                "trace": traces, "attentes": attentes, "evenements": evenements}

    def pause(self, etat):
        """R9 : la conversation s'arrête ici, sans rappeler le modèle. La question est écrite par la banque."""
        demandes = [a["demande"] for a in etat["attentes"]]
        texte = message_de_pause(demandes)
        return {"reponse": texte, "reponse_masquee": texte, "restitution": [],
                "trace": [{"etape": "pause", "demandes": demandes, "texte": texte,
                           "role": acces.role(etat.get("client_cin"))}]}

    def reprise(self, etat):
        """R9 : le client a répondu. Pour chaque appel gardé : oui, il part tel qu'il a été gardé, avec les seules
        données acceptées ; non, il n'est pas fait et le modèle le lit. Une demande sans réponse vaut un non."""
        table = etat["table"]
        remis = etat.get("remis") or {}
        p = self._passerelle(table, remis, etat.get("client_cin"), etat.get("tour", 0))
        decisions = etat.get("decisions") or {}
        nouveaux, traces, evenements, attestations = [], [], [], []
        for a in etat.get("attentes") or []:
            demande, appel = a["demande"], a["appel"]
            reponse = decisions.get(demande["id"]) or {}
            demandees = {d["cle"] for d in demande["donnees"]}
            accepte, voulues = reponse.get("accord") is True, set()
            if accepte:
                voulues = demandees if reponse.get("donnees") is None else demandees & set(reponse["donnees"])
            # Un oui sans une donnée que le contrat dit nécessaire : l'appel n'aurait pas de sens, il n'est pas fait.
            manque = accepte and bool({d["cle"] for d in demande["donnees"] if d.get("requise")} - voulues)
            if accepte and not manque:
                t = p.executer(appel, accord=frozenset(voulues))
                ouvertes = [d for d in t.get("r8") or [] if d.get("accord") is True]
                evenements.append(_evenement("accord", demande, donnees=_sans_valeur(d for d in demande["donnees"] if d["cle"] in voulues),
                                             refusees=len(demandees - voulues)))
                if not t.get("refus"):
                    if demande["confiance"] != acces.INTERNE:   # une vraie valeur a quitté la banque
                        evenements += [_evenement("sortie", demande, parametre=d["parametre"], type=d["type"],
                                                  finalite=d.get("finalite")) for d in ouvertes]
                    if demande["effet"] == acces.ACTION:
                        evenements.append(_evenement("action", demande))
            else:
                t = p.refuser_pour_le_client(appel, "une donnée nécessaire à cet appel n'a pas été acceptée par le client"
                                             if manque else "refusé par le client")
                evenements.append(_evenement("refus", demande))
            nouveaux.append(ToolMessage(content=t["resultat_masque"], tool_call_id=appel["id"], name=appel["name"]))
            traces.append(dict(t, etape="passerelle", demande=demande, reponse_client="oui" if accepte and not manque else "non"))
            attestations.append(attestation(demande, t, accepte, manque))
        return {"messages": nouveaux, "table": table, "remis": remis, "tours": etat.get("tours", 0) + 1,
                "trace": traces, "attentes": [], "decisions": {}, "evenements": evenements,
                "attestation": attestations}

    def bouclier_sortie(self, etat):
        dernier = etat["messages"][-1]
        masquee = dernier.content if isinstance(dernier.content, str) else str(dernier.content)
        if not masquee.strip():
            masquee = "Je n'ai pas pu traiter la demande. Pouvez-vous reformuler ?"
        masquee = ecriture_lisible(masquee)
        role = acces.role(etat.get("client_cin"))
        restauree, decisions = acces.restituer(masquee, etat["table"], etat.get("remis") or {}, role, etat.get("tour", 0))
        restauree = restauree.replace(acces.EXPIREE, acces.MASQUE)   # le modèle a recopié la marque : même affichage
        return {"reponse": restauree, "reponse_masquee": masquee, "restitution": decisions,
                "trace": [{"etape": "bouclier_sortie", "reponse_masquee": masquee, "reponse": restauree,
                           "restitution": decisions, "role": role}]}

    # -- graphe ------------------------------------------------------------------------------------

    def _suite(self, etat):
        dernier = etat["messages"][-1]
        if isinstance(dernier, AIMessage) and dernier.tool_calls and etat.get("tours", 0) < MAX_TOURS_OUTILS:
            return "passerelle"
        return "bouclier_sortie"

    def _apres_passerelle(self, etat):
        return "pause" if etat.get("attentes") else "modele"

    def _construire(self, entree):
        """Deux graphes. `bouclier_entree` : un message du client, puis la boucle modèle / passerelle.
        `reprise` : les appels gardés en pause, et rien d'autre. Le modèle n'est pas dans ce second graphe : après
        la réponse du client, c'est la banque qui écrit la confirmation (voir `reprendre`)."""
        g = StateGraph(Etat)
        g.set_entry_point(entree)
        if entree == "reprise":
            g.add_node("reprise", self.reprise)
            g.add_edge("reprise", END)
            return g.compile()
        g.add_node(entree, getattr(self, entree))
        g.add_edge(entree, "modele")
        g.add_node("modele", self.modele)
        g.add_node("passerelle", self.passerelle)
        g.add_node("pause", self.pause)
        g.add_node("bouclier_sortie", self.bouclier_sortie)
        g.add_conditional_edges("modele", self._suite, {"passerelle": "passerelle", "bouclier_sortie": "bouclier_sortie"})
        g.add_conditional_edges("passerelle", self._apres_passerelle, {"pause": "pause", "modele": "modele"})
        g.add_edge("pause", END)
        g.add_edge("bouclier_sortie", END)
        return g.compile()

    # -- API ---------------------------------------------------------------------------------------

    def _entree(self, etat, client_cin):
        etat = etat or {}
        entree = {"messages": list(etat.get("messages") or []), "table": dict(etat.get("table") or {}),
                  "remis": dict(etat.get("remis") or {}), "tour": int(etat.get("tour") or 0), "trace": [],
                  "attentes": list(etat.get("attentes") or []),
                  "evenements": []}
        if client_cin:
            entree["client_cin"] = "".join(c for c in client_cin if c.isalnum()).upper()
        return entree

    def _resultat(self, sortie, entree, texte_masque):
        role = acces.role(entree.get("client_cin"))
        attentes = sortie.get("attentes") or []
        return {"reponse": sortie["reponse"], "reponse_masquee": sortie["reponse_masquee"],
                "texte_masque": texte_masque, "table": sortie["table"],
                "role": role, "tour": sortie["tour"], "restitution": sortie.get("restitution") or [],
                "table_detail": acces.detail_table(sortie["table"], sortie["remis"], role, sortie["tour"]),
                "trace": sortie["trace"], "modele": decrire_llm(self.llm),
                "en_attente": bool(attentes), "demandes": self._demandes_pour_le_client(attentes, sortie, entree),
                "evenements": sortie.get("evenements") or [],
                # R9 : ce que la banque atteste elle-même après une réponse du client (voir `attestation`)
                "attestation": " ".join(sortie.get("attestation") or []),
                "etat": {"messages": sortie["messages"], "table": sortie["table"], "remis": sortie["remis"],
                         "tour": sortie["tour"], "attentes": attentes}}

    def _demandes_pour_le_client(self, attentes, sortie, entree):
        """Les demandes d'accord, telles que le client les lit : avec la vraie valeur de chaque donnée demandée.
        Ce sont des valeurs qu'il peut lire lui-même (la passerelle ne propose que celles-là). Elles ne vont ni dans
        la trace publique, ni dans le registre."""
        if not attentes:
            return []
        p = self._passerelle(sortie["table"], sortie["remis"], entree.get("client_cin"), sortie["tour"])
        demandes = []
        for a in attentes:
            d = dict(a["demande"])
            d["donnees"] = [dict(x, valeur=sortie["table"].get(x["etiquette"], ""),
                                 libelle=acces.LIBELLES_TYPES.get(x["type"], x["type"])) for x in d["donnees"]]
            d["fermees"] = [dict(x, libelle=acces.LIBELLES_TYPES.get(x["type"], x["type"])) for x in d["fermees"]]
            d["apercu"] = p.apercu(a["appel"])
            demandes.append(d)
        return demandes

    def repondre(self, texte, etat=None, client_cin=None):
        """etat = la valeur "etat" renvoyée par l'appel précédent, pour continuer la conversation.
        client_cin = CIN du client authentifié par la banque (jamais lu dans le message du client).
        Si le résultat porte "en_attente", la réponse est une demande d'accord : voir `reprendre`."""
        entree = dict(self._entree(etat, client_cin), texte=texte)
        sortie = self.graphe.invoke(entree)
        return self._resultat(sortie, entree, sortie["trace"][0]["texte_masque"])

    def reprendre(self, etat, decisions, client_cin=None):
        """Le client a répondu aux demandes d'accord. `decisions` = {id de la demande: {"accord": True | False,
        "donnees": [clés acceptées] ou None pour toutes}}. Une demande absente de `decisions` vaut un refus.
        Les appels exécutés sont ceux qui ont été gardés au moment de la pause : rien ici ne permet de les changer.
        Ils ne sont exécutés qu'une fois : l'état renvoyé n'a plus de demande en attente.
        Le modèle externe n'est appelé nulle part ici : ni pour décider, ni pour annoncer le résultat."""
        entree = self._entree(etat, client_cin)
        if not entree["attentes"]:
            raise ValueError("aucune demande d'accord en attente")
        entree["decisions"] = {str(k): dict(v) for k, v in (decisions or {}).items() if isinstance(v, dict)}
        entree["tours"] = 0
        apres = self.graphe_reprise.invoke(entree)   # les appels acceptés partent ici, une fois
        # La confirmation n'est pas écrite par le modèle : il n'est pas rappelé. Essai réel du 26 décembre 2026,
        # gpt-oss-120b, le client accepte l'adresse et refuse le téléphone. Sur 5 essais où le modèle rédigeait la
        # confirmation, avec une note qui lui disait ce qui n'était pas parti : 1 fois il annonce encore le
        # téléphone au livreur (il n'était pas parti), 1 fois il dit que la livraison n'a pas pu se faire (elle
        # était faite). Une consigne ne suffit pas. La banque rend donc
        # elle-même le résultat des appels faits, par le bouclier de sortie, et son attestation dit ce qui est
        # parti. Le modèle lira le résultat dans l'historique, au prochain message du client.
        faits = [t for t in apres["trace"] if t["etape"] == "passerelle" and t.get("reponse_client") == "oui" and not t.get("refus")]
        texte = " ".join(t.get("resultat_sans_note", t["resultat_masque"]) for t in faits) or CONFIRMATION_VIDE
        messages = list(apres["messages"]) + [AIMessage(content=texte)]
        fin = self.bouclier_sortie(dict(apres, messages=messages))
        sortie = dict(apres, messages=messages, reponse=fin["reponse"], reponse_masquee=fin["reponse_masquee"],
                      restitution=fin["restitution"],
                      trace=list(apres["trace"]) + [{"etape": "confirmation", "texte": fin["reponse_masquee"]}] + fin["trace"])
        return self._resultat(sortie, entree, "")

    def fuites_vers_modele(self, resultat, valeurs_connues=None):
        """Vérité terrain de la démo : aucune vraie valeur ne doit apparaître dans ce que le modèle a vu
        (messages masqués, résultats d'outils masqués, arguments d'appels). On vérifie les valeurs de la table
        ET les valeurs sensibles connues du système bancaire (outils.VALEURS_SENSIBLES) : un nom de tiers qui
        sort d'un outil sans avoir été détecté est une fuite, même s'il n'est pas dans la table."""
        vus = [m.content for m in resultat["etat"]["messages"] if isinstance(m.content, str)]
        vus += [str(a["args"]) for m in resultat["etat"]["messages"] if isinstance(m, AIMessage) for a in (m.tool_calls or [])]
        vus = "\n".join(vus)
        candidats = dict(resultat["table"])
        for v in (outils.VALEURS_SENSIBLES if valeurs_connues is None else valeurs_connues):
            if v not in candidats.values():
                candidats[f"(hors table) {v}"] = v
        # mot entier, sans tenir compte de la casse : « Ali » dans « Alimentation » n'est pas une fuite
        return [(etiq, val) for etiq, val in candidats.items()
                if val and len(val.strip()) >= 3 and bouclier._motif(val.strip()).search(vus)]
