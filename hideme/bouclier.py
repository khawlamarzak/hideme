"""
Bouclier HIDEme — point d'entrée.

Enchaîne les couches :
    1. règles  (formats fixes : CIN, TEL, RIB, IBAN, CARTE, CNSS, EMAIL, DATE)
    2. listes  (NOM, ADRESSE)
    3. NER local (un ou deux modèles en union), puis post-traitement des noms (detecteurs/noms.py)

Chaque couche reçoit les zones déjà prises par la précédente et ne les touche pas.

Usage :
    from hideme.bouclier import masquer, restaurer
    texte_masque, table = masquer("Salam, smiti Karim Alaoui, CIN dyali BK123456")
    # texte_masque -> "Salam, smiti [NOM_1], CIN dyali [CIN_1]"
    # table        -> {"[NOM_1]": "Karim Alaoui", "[CIN_1]": "BK123456"}   reste dans l'entreprise
    restaurer(reponse_masquee, table)
"""

import sys
from pathlib import Path

if __package__ in (None, ""):  # lancé comme script : python hideme/bouclier.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hideme.detecteurs import regles, listes, noms  # noqa: E402


def detecter(texte, ner=None):
    """ner : un objet DetecteurNER (couche 3), une liste de plusieurs (union), ou None pour s'en passer."""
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
    return sorted(trouves, key=lambda e: e["debut"])


def masquer(texte, ner=None):
    return regles.masquer(texte, detecter(texte, ner))


def masquer_avec(texte, detections):
    """Masque avec des détections déjà calculées (évite de détecter deux fois)."""
    return regles.masquer(texte, detections)


def masquer_cumule(texte, table, ner=None, detections=None):
    """Comme masquer(), mais continue une table existante : une valeur déjà vue garde son étiquette,
    une valeur nouvelle reçoit le numéro suivant de son type. Sert à la conversation (plusieurs messages,
    une seule table) et à la passerelle d'outils (résultats d'outils masqués avec la même table).
    Modifie `table` en place et renvoie le texte masqué."""
    if detections is None:
        detections = detecter(texte, ner)
    # Règle « table d'abord » : une valeur déjà connue est masquée même si aucun détecteur ne la revoit
    # (ex. le nom du client qui revient dans le résultat d'un outil). Les plus longues d'abord.
    for etiquette, valeur in sorted(table.items(), key=lambda kv: -len(kv[1])):
        if len(valeur) < 3:
            continue
        pos = texte.find(valeur)
        while pos != -1:
            fin = pos + len(valeur)
            if all(fin <= e["debut"] or pos >= e["fin"] for e in detections):
                detections.append({"debut": pos, "fin": fin, "type": etiquette[1:etiquette.rindex("_")], "valeur": valeur})
            pos = texte.find(valeur, fin)
    detections = sorted(detections, key=lambda e: e["debut"])
    valeur_vers_etiquette = {v: k for k, v in table.items()}
    morceaux, pos = [], 0
    for e in detections:
        valeur = texte[e["debut"]:e["fin"]]
        etiquette = valeur_vers_etiquette.get(valeur)
        if etiquette is None or not etiquette.startswith(f"[{e['type']}_"):
            n = 1 + max([int(k[len(e["type"]) + 2:-1]) for k in table if k.startswith(f"[{e['type']}_")] or [0])
            etiquette = f"[{e['type']}_{n}]"
            table[etiquette] = valeur
            valeur_vers_etiquette[valeur] = etiquette
        morceaux += [texte[pos:e["debut"]], etiquette]
        pos = e["fin"]
    morceaux.append(texte[pos:])
    return "".join(morceaux)


restaurer = regles.restaurer


if __name__ == "__main__":
    exemple = "Salam, smiti krim 3alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, Casa, 3ayto liya 3la 0612345678."
    masque, table = masquer(exemple)
    print("Original :", exemple)
    print("Masqué   :", masque)
    print("Table    :", table)
    print("Restauré :", restaurer(masque, table))
