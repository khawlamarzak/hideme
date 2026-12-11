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
    if ner is not None:
        reserve = [(e["debut"], e["fin"]) for e in trouves]
        spans = []
        for modele in (ner if isinstance(ner, (list, tuple)) else [ner]):
            spans += modele.detecter(texte, reserve)  # chaque modèle voit la même réserve : leurs spans peuvent se chevaucher
        trouves += noms.post_traiter(texte, spans, reserve)  # union, mots outils retirés, noms à moitié trouvés complétés
    return sorted(trouves, key=lambda e: e["debut"])


def masquer(texte, ner=None):
    return regles.masquer(texte, detecter(texte, ner))


def masquer_avec(texte, detections):
    """Masque avec des détections déjà calculées (évite de détecter deux fois)."""
    return regles.masquer(texte, detections)


restaurer = regles.restaurer


if __name__ == "__main__":
    exemple = "Salam, smiti krim 3alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, Casa, 3ayto liya 3la 0612345678."
    masque, table = masquer(exemple)
    print("Original :", exemple)
    print("Masqué   :", masque)
    print("Table    :", table)
    print("Restauré :", restaurer(masque, table))
