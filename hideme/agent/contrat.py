"""
Contrats de données : ce que chaque service a le droit de recevoir, écrit dans un fichier que l'on peut relire.

Un fichier YAML par serveur, dans hideme/agent/contrats/. Il porte le nom que la banque donne au serveur
(« livraison-express.yaml »), jamais celui que le serveur annonce. Pour chaque paramètre de chaque outil :

    types       les types de données que le paramètre peut recevoir ([ADRESSE], [TEL]…), ou « libre »
    forme       seule : l'argument entier est UNE étiquette de ce type ; texte : étiquettes dans un texte libre
    condition   toujours : ouverte sans rien demander (serveur de la banque seulement)
                accord   : ouverte seulement si le client dit oui, pour cet appel-là (règle R9)
                jamais   : jamais ouverte, quoi que le modèle ou le service demande
    finalite    pourquoi le service reçoit cette donnée. C'est la phrase que le client lit avant de dire oui.
    requise     true : sans cette donnée, l'appel n'a pas de sens (pas d'adresse, pas de livraison). Si le client
                la refuse, l'appel n'est pas fait. Une donnée non requise se refuse sans perdre le service.

Et pour chaque outil d'un service tiers :

    effet       lecture, ou action. Une action attend la confirmation du client.
    resultat    les formes (expressions régulières) que sa réponse peut prendre. Le reste est coupé (règle R8).

Le chargement est strict. Une clé inconnue, un type inconnu, une condition oubliée pour un tiers : le service
refuse de démarrer. Un contrat mal écrit ne doit jamais devenir, en silence, un contrat plus large.
Ce qui n'est pas écrit dans un contrat n'est jamais ouvert : c'est la règle par défaut (hideme/agent/acces.py).
"""

import re
from pathlib import Path

import yaml

DOSSIER = Path(__file__).resolve().parent / "contrats"

INTERNE, TIERS = "interne", "tiers"
TOUJOURS, ACCORD, JAMAIS = "toujours", "accord", "jamais"
LECTURE, ACTION = "lecture", "action"

# Jamais ouverts dans un appel d'outil, quel que soit le contrat : un secret, un numéro de carte entier (R6).
JAMAIS_OUVERTS = ("SECRET", "CARTE")

_RE_NOM = re.compile(r"[a-z0-9][a-z0-9-]{1,40}")
_RE_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}")
LONGUEUR_MAX_FORME = 300      # une forme de résultat reste une expression courte, relue par un humain
LONGUEUR_MAX_PHRASE = 160     # libellé, finalité : une phrase, pas un paragraphe


class ContratInvalide(ValueError):
    """Le fichier ne dit pas clairement ce que le service a le droit de recevoir."""


class _Lecteur(yaml.SafeLoader):
    """Lecteur YAML qui refuse une clé écrite deux fois. Par défaut, la seconde remplace la première en silence :
    une ligne « adresse » recopiée plus bas avec une autre condition changerait le contrat sans que personne le voie."""


def _table_sans_doublon(lecteur, noeud, deep=False):
    vues = set()
    for cle_noeud, _ in noeud.value:
        cle = lecteur.construct_object(cle_noeud, deep=deep)
        if cle in vues:
            raise ContratInvalide(f"clé écrite deux fois : « {cle} » (ligne {cle_noeud.start_mark.line + 1})")
        vues.add(cle)
    return yaml.SafeLoader.construct_mapping(lecteur, noeud, deep)


_Lecteur.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _table_sans_doublon)


def _types_connus():
    from hideme.evaluation import TYPES
    return tuple(TYPES)


def _cles(objet, permises, ou):
    if not isinstance(objet, dict):
        raise ContratInvalide(f"{ou} : une table « clé: valeur » est attendue")
    inconnues = sorted(str(k) for k in objet if k not in permises)
    if inconnues:
        raise ContratInvalide(f"{ou} : clé inconnue « {inconnues[0]} » (permises : {', '.join(sorted(permises))})")


def _phrase(valeur, ou):
    if not isinstance(valeur, str) or not valeur.strip() or len(valeur) > LONGUEUR_MAX_PHRASE or "\n" in valeur:
        raise ContratInvalide(f"{ou} : une phrase courte, sur une ligne, est attendue")
    return valeur.strip()


def _parametre(brut, confiance, ou):
    _cles(brut, {"types", "forme", "condition", "finalite", "requise"}, ou)
    condition = brut.get("condition")
    requise = brut.get("requise", False)
    if not isinstance(requise, bool):
        raise ContratInvalide(f"{ou} : « requise » vaut true ou false")
    if condition is None:
        if confiance != INTERNE:
            raise ContratInvalide(f"{ou} : pour un service tiers, la condition est obligatoire (accord ou jamais)")
        condition = TOUJOURS
    if condition not in (TOUJOURS, ACCORD, JAMAIS):
        raise ContratInvalide(f"{ou} : condition inconnue « {condition} » (toujours, accord, jamais)")
    if condition == TOUJOURS and confiance != INTERNE:
        raise ContratInvalide(f"{ou} : un service tiers ne reçoit jamais une donnée sans accord (accord ou jamais)")
    if condition == JAMAIS:
        if brut.get("types") or brut.get("forme") or brut.get("finalite") or requise:
            raise ContratInvalide(f"{ou} : avec « jamais », rien d'autre à écrire (ni types, ni forme, ni finalité)")
        return {"types": frozenset(), "seule": False, "condition": JAMAIS, "finalite": None, "requise": False}
    if requise and condition != ACCORD:
        raise ContratInvalide(f"{ou} : « requise » ne se dit que d'une donnée soumise à l'accord du client")
    types = brut.get("types")
    connus = _types_connus()
    if types == "libre":   # tout, sauf ce qui n'est jamais ouvert
        if confiance != INTERNE:
            raise ContratInvalide(f"{ou} : « libre » est réservé au serveur de la banque ; pour un tiers, nomme les types")
        types = [t for t in connus if t not in JAMAIS_OUVERTS]
    if not isinstance(types, list) or not types:
        raise ContratInvalide(f"{ou} : « types » doit être une liste non vide, ou « libre »")
    for type_ in types:
        if type_ not in connus:
            raise ContratInvalide(f"{ou} : type inconnu « {type_} »")
        if type_ in JAMAIS_OUVERTS:
            raise ContratInvalide(f"{ou} : le type {type_} n'est jamais ouvert dans un appel d'outil")
    forme = brut.get("forme")
    if forme not in ("seule", "texte"):
        raise ContratInvalide(f"{ou} : « forme » doit être « seule » ou « texte »")
    finalite = brut.get("finalite")
    if condition == ACCORD:
        finalite = _phrase(finalite, f"{ou}, finalité (obligatoire avec « accord »)")
    elif finalite is not None:
        finalite = _phrase(finalite, f"{ou}, finalité")
    return {"types": frozenset(types), "seule": forme == "seule", "condition": condition, "finalite": finalite,
            "requise": requise}


def _outil(brut, confiance, ou):
    _cles(brut, {"libelle", "effet", "parametres", "resultat"}, ou)
    outil = {"libelle": None, "effet": None, "parametres": {}, "resultat": ()}
    if "libelle" in brut:
        outil["libelle"] = _phrase(brut["libelle"], f"{ou}, libellé")
    if confiance == INTERNE:
        # Pour un outil de la banque, l'effet et le libellé sont dans les règles d'accès (acces.OUTILS), et son
        # résultat n'est pas filtré. Les écrire ici ferait deux vérités.
        for cle in ("effet", "resultat", "libelle"):
            if cle in brut:
                raise ContratInvalide(f"{ou} : « {cle} » ne s'écrit pas pour un outil de la banque (voir acces.OUTILS)")
    else:
        if brut.get("effet") not in (LECTURE, ACTION):
            raise ContratInvalide(f"{ou} : pour un service tiers, « effet » est obligatoire (lecture ou action)")
        outil["effet"] = brut["effet"]
        if outil["libelle"] is None:
            raise ContratInvalide(f"{ou} : pour un service tiers, « libelle » est obligatoire (le client le lira)")
        formes = brut.get("resultat") or []
        if not isinstance(formes, list):
            raise ContratInvalide(f"{ou} : « resultat » doit être une liste de formes")
        for forme in formes:
            if not isinstance(forme, str) or not forme or len(forme) > LONGUEUR_MAX_FORME:
                raise ContratInvalide(f"{ou} : forme de résultat vide ou trop longue")
            try:
                re.compile(forme)
            except re.error as e:
                raise ContratInvalide(f"{ou} : forme de résultat illisible ({e})") from None
        outil["resultat"] = tuple(formes)
    parametres = brut.get("parametres") or {}
    if not isinstance(parametres, dict):
        raise ContratInvalide(f"{ou} : « parametres » doit être une table")
    for nom, p in parametres.items():
        if not isinstance(nom, str) or not _RE_IDENT.fullmatch(nom):
            raise ContratInvalide(f"{ou} : nom de paramètre illisible « {nom} »")
        outil["parametres"][nom] = _parametre(p, confiance, f"{ou}, paramètre « {nom} »")
    return outil


def lire(chemin):
    """Lit et vérifie un contrat. Renvoie
    {"serveur", "confiance", "libelle", "fichier", "outils": {nom: {"libelle", "effet", "parametres", "resultat"}}}."""
    chemin = Path(chemin)
    ou = chemin.name
    try:
        brut = yaml.load(chemin.read_text(encoding="utf-8"), Loader=_Lecteur)  # noqa: S506 : _Lecteur hérite de SafeLoader
    except yaml.YAMLError as e:
        raise ContratInvalide(f"{ou} : YAML illisible ({str(e).splitlines()[0]})") from None
    except ContratInvalide as e:
        raise ContratInvalide(f"{ou} : {e}") from None
    _cles(brut, {"serveur", "confiance", "libelle", "outils"}, ou)
    serveur = brut.get("serveur")
    if not isinstance(serveur, str) or not _RE_NOM.fullmatch(serveur):
        raise ContratInvalide(f"{ou} : nom de serveur illisible")
    if chemin.stem != serveur:
        raise ContratInvalide(f"{ou} : le fichier doit porter le nom du serveur ({serveur}.yaml)")
    confiance = brut.get("confiance")
    if confiance not in (INTERNE, TIERS):
        raise ContratInvalide(f"{ou} : « confiance » doit être « interne » ou « tiers »")
    contrat = {"serveur": serveur, "confiance": confiance, "libelle": _phrase(brut.get("libelle"), f"{ou}, libellé"),
               "fichier": chemin.name, "outils": {}}
    outils = brut.get("outils") or {}
    if not isinstance(outils, dict):
        raise ContratInvalide(f"{ou} : « outils » doit être une table")
    for nom, o in outils.items():
        if not isinstance(nom, str) or not _RE_IDENT.fullmatch(nom):
            raise ContratInvalide(f"{ou} : nom d'outil illisible « {nom} »")
        contrat["outils"][nom] = _outil(o, confiance, f"{ou}, outil « {nom} »")
    return contrat


def charger(dossier=DOSSIER):
    """Tous les contrats du dossier : {nom du serveur: contrat}. Un seul fichier invalide arrête tout."""
    contrats = {}
    for chemin in sorted(Path(dossier).glob("*.yaml")):
        contrat = lire(chemin)
        contrats[contrat["serveur"]] = contrat
    internes = [c["serveur"] for c in contrats.values() if c["confiance"] == INTERNE]
    if len(internes) > 1:
        raise ContratInvalide(f"plusieurs serveurs « interne » : {', '.join(internes)} (un seul est la banque)")
    return contrats
