"""
Bouclier HIDEme — point d'entrée.

Enchaîne les couches :
    1. règles  (formats fixes : CIN, TEL, RIB, IBAN, CARTE, CNSS, EMAIL, DATE)
    2. listes  (NOM, ADRESSE)
    3. NER local (un ou deux modèles en union), puis post-traitement des noms (detecteurs/noms.py)
    4. filet de sécurité (option `filet=True`) : tout long numéro que rien n'a reconnu devient [NUMERO_n]

Chaque couche reçoit les zones déjà prises par la précédente et ne les touche pas.

Usage :
    from hideme.bouclier import masquer, restaurer
    texte_masque, table = masquer("Salam, smiti Karim Alaoui, CIN dyali BK123456")
    # texte_masque -> "Salam, smiti [NOM_1], CIN dyali [CIN_1]"
    # table        -> {"[NOM_1]": "Karim Alaoui", "[CIN_1]": "BK123456"}   reste dans l'entreprise
    restaurer(reponse_masquee, table)
"""

import re
import sys
from pathlib import Path

if __package__ in (None, ""):  # lancé comme script : python hideme/bouclier.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hideme.detecteurs import regles, listes, noms  # noqa: E402


def detecter(texte, ner=None, filet=False):
    """ner : un objet DetecteurNER (couche 3), une liste de plusieurs (union), ou None pour s'en passer.
    filet : ajoute le filet de sécurité (regles.filet). Activé par défaut dans l'API, pas dans les mesures
    historiques, pour que les chiffres du journal restent comparables."""
    trouves = regles.detecter(texte)
    reserve = [(e["debut"], e["fin"]) for e in trouves]
    trouves += listes.detecter(texte, reserve)
    # Les noms des listes et ceux du NER sont fusionnés, pas mis en concurrence : si les listes ont vu « khawla »
    # (prénom seul avec contexte) et le modèle « khawla » aussi, l'union puis l'extension donnent « marzak khawla ».
    autres = [e for e in trouves if e["type"] != "NOM"]
    spans_noms = [e for e in trouves if e["type"] == "NOM"]
    reserve = [(e["debut"], e["fin"]) for e in autres]
    if ner is not None:
        for modele in (ner if isinstance(ner, (list, tuple)) else [ner]):
            spans_noms += modele.detecter(texte, reserve)  # chaque modèle voit la même réserve : leurs spans peuvent se chevaucher
    if spans_noms:
        trouves = autres + noms.post_traiter(texte, spans_noms, reserve)  # union, mots outils retirés, noms à moitié trouvés complétés
    if filet:
        trouves += regles.filet(texte, [(e["debut"], e["fin"]) for e in trouves])
    return sorted(trouves, key=lambda e: e["debut"])


def masquer(texte, ner=None, filet=False):
    return regles.masquer(texte, detecter(texte, ner, filet))


def masquer_avec(texte, detections):
    """Masque avec des détections déjà calculées (évite de détecter deux fois)."""
    return regles.masquer(texte, detections)


# ---------------------------------------------------------------------------
# Conversation : une table qui dure, et la règle « table d'abord »
# ---------------------------------------------------------------------------
def _type(etiquette):
    return etiquette[1:etiquette.rindex("_")]


def _cle(type_, valeur):
    """Deux écritures de la même donnée doivent recevoir la même étiquette : le modèle comprend alors que
    « karim alaoui » (tapé par le client) et « Karim Alaoui » (rendu par un outil) sont la même personne, et que
    « 06 12 34 56 78 » et « +212612345678 » sont le même téléphone."""
    if type_ in ("NOM", "ADRESSE", "EMAIL"):
        return type_, " ".join(valeur.casefold().split())
    if type_ == "TEL":
        c = re.sub(r"\D", "", valeur.translate(regles._CHIFFRES_ARABES))
        c = re.sub(r"^(?:00212|212)(?=\d{9}$)", "0", c)
        return type_, c
    if type_ in ("RIB", "IBAN", "CARTE", "CNSS", "CIN", "PASSEPORT", "NUMERO"):
        return type_, re.sub(r"[^A-Za-z0-9]", "", valeur.translate(regles._CHIFFRES_ARABES)).upper()
    return type_, valeur


def _motif(valeur):
    """La valeur comme mot entier, sans tenir compte de la casse ni du nombre d'espaces.
    Mot entier : « Ali » ne doit pas masquer le début d'« Alimentation »."""
    gauche = r"(?<![^\W_])" if valeur[:1].isalnum() else ""
    droite = r"(?![^\W_])" if valeur[-1:].isalnum() else ""
    return re.compile(gauche + r"\s+".join(re.escape(m) for m in valeur.split()) + droite, re.IGNORECASE)


def _deja_connues(texte, table, detections):
    """Règle « table d'abord » : une valeur déjà connue est masquée même si aucun détecteur ne la revoit
    (le nom du client qui revient dans le résultat d'un outil, en majuscules, ou seulement son nom de famille).
    Les plus longues d'abord. Renvoie les détections à ajouter."""
    occupe = [(e["debut"], e["fin"]) for e in detections]
    ajouts = []

    def prendre(m, type_):
        if m.end() > m.start() and all(m.end() <= d or m.start() >= f for d, f in occupe):
            ajouts.append({"debut": m.start(), "fin": m.end(), "type": type_, "valeur": m.group()})
            occupe.append((m.start(), m.end()))

    connues = sorted(table.items(), key=lambda kv: -len(kv[1]))
    for etiquette, valeur in connues:
        if len(valeur.strip()) >= 3:
            for m in _motif(valeur.strip()).finditer(texte):
                prendre(m, _type(etiquette))
    for etiquette, valeur in connues:  # chaque mot d'un nom connu : « M. ALAOUI », « Alaoui Karim »
        if _type(etiquette) != "NOM":
            continue
        for mot in valeur.split():
            n = noms._normal(mot)
            if len(n) >= 3 and not noms._exclu(n) and n not in listes.PARTICULES:
                for m in _motif(mot).finditer(texte):
                    prendre(m, "NOM")
    return ajouts


def masquer_detail(texte, table, ner=None, detections=None, filet=False):
    """Le travail de masquer_cumule(), avec le détail : renvoie (texte masqué, entités), où chaque entité est
    {"debut", "fin", "type", "etiquette"} dans le texte d'origine. L'API s'en sert pour surligner."""
    if detections is None:
        detections = detecter(texte, ner, filet)
    detections = list(detections) + _deja_connues(texte, table, detections)
    autres = [e for e in detections if e["type"] != "NOM"]
    detections = sorted(autres + noms.fusionner(texte, [e for e in detections if e["type"] == "NOM"]), key=lambda e: e["debut"])
    cle_vers_etiquette = {_cle(_type(k), v): k for k, v in reversed(list(table.items()))}  # la première écriture gagne
    morceaux, entites, pos = [], [], 0
    for e in detections:
        if e["debut"] < pos:   # deux détections qui se chevauchent : la première garde la zone
            continue
        valeur = texte[e["debut"]:e["fin"]]
        cle = _cle(e["type"], valeur)
        etiquette = cle_vers_etiquette.get(cle)
        if etiquette is None:
            n = 1 + max([int(k[len(e["type"]) + 2:-1]) for k in table if k.startswith(f"[{e['type']}_")] or [0])
            etiquette = f"[{e['type']}_{n}]"
            table[etiquette] = valeur
            cle_vers_etiquette[cle] = etiquette
        morceaux += [texte[pos:e["debut"]], etiquette]
        entites.append({"debut": e["debut"], "fin": e["fin"], "type": e["type"], "etiquette": etiquette})
        pos = e["fin"]
    morceaux.append(texte[pos:])
    return "".join(morceaux), entites


def masquer_cumule(texte, table, ner=None, detections=None, filet=False):
    """Comme masquer(), mais continue une table existante : une valeur déjà vue garde son étiquette,
    une valeur nouvelle reçoit le numéro suivant de son type. Sert à la conversation (plusieurs messages,
    une seule table) et à la passerelle d'outils (résultats d'outils masqués avec la même table).
    Modifie `table` en place et renvoie le texte masqué."""
    return masquer_detail(texte, table, ner, detections, filet)[0]


def inscrire(table, type_, valeur):
    """Ajoute une valeur connue d'avance à la table (un champ que le système de la banque sait sensible : le nom du
    titulaire, son téléphone, le bénéficiaire d'un virement). Renvoie son étiquette. Avec la règle « table d'abord »,
    cette valeur sera masquée à coup sûr, sans dépendre d'aucun détecteur."""
    valeur = str(valeur or "").strip()
    if len(valeur) < 3:
        return None
    cle = _cle(type_, valeur)
    for k, v in table.items():
        if _cle(_type(k), v) == cle:
            return k
    n = 1 + max([int(k[len(type_) + 2:-1]) for k in table if k.startswith(f"[{type_}_")] or [0])
    table[f"[{type_}_{n}]"] = valeur
    return f"[{type_}_{n}]"


def appliquer_table(texte, table):
    """Dernier verrou : remplace dans `texte` toute valeur déjà présente dans la table, sans relancer les détecteurs.
    L'orchestrateur le passe sur TOUT ce qui part vers le modèle externe, y compris l'historique : un nom raté au
    premier message et reconnu au troisième ne repart pas en clair avec l'historique."""
    return masquer_cumule(texte, table, detections=[])


def valeurs_visibles(texte, table):
    """Les valeurs de la table encore lisibles dans `texte` (mots entiers). Doit toujours être vide pour un texte
    qui part vers le modèle externe : c'est la vérification que fait l'API à chaque tour."""
    return [(k, v) for k, v in table.items() if len(v.strip()) >= 3 and _motif(v.strip()).search(texte)]


restaurer = regles.restaurer


if __name__ == "__main__":
    exemple = "Salam, smiti krim 3alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, Casa, 3ayto liya 3la 0612345678."
    masque, table = masquer(exemple)
    print("Original :", exemple)
    print("Masqué   :", masque)
    print("Table    :", table)
    print("Restauré :", restaurer(masque, table))
