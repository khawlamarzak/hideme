"""
Transforme les messages écrits à la main (data/messages_manuels.txt) en jeu de test JSONL.

Format du fichier texte, une ligne = un message :

    ## auteur khawla                      <- qui a écrit les lignes qui suivent (claude, khawla, rayane...)
    ## banque darija                      <- en-tête : domaine et langue des lignes qui suivent
    Salam, smiti [NOM:Karim Alaoui], CIN dyali [CIN:BK123456], 3ayto liya 3la [TEL:0612345678]
    Bghit nchouf lcompte, num client {NUM_CLIENT:CL12345678}, ana f {VILLE_SEULE:Casa}
    # une ligne qui commence par # est un commentaire, elle est ignorée

    [TYPE:valeur]  = donnée personnelle, le bouclier DOIT la masquer
    {TYPE:valeur}  = piège, le bouclier NE DOIT PAS la masquer

Types autorisés entre crochets : NOM CIN TEL RIB IBAN CARTE CNSS EMAIL DATE ADRESSE
Types conseillés entre accolades : NUM_CLIENT REF_VIREMENT NUM_RECLAMATION NUM_CHEQUE
    CODE_AGENCE NUM_CONTRAT VILLE_SEULE DATE_RDV MONTANT (d'autres sont acceptés)

Le script calcule les positions, vérifie chaque ligne, et écrit data/jeu_test_manuel.jsonl.

Usage :
    python data/annoter.py
    python data/annoter.py --entree data/mes_messages.txt --sortie data/x.jsonl
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

TYPES_ENTITES = {"NOM", "CIN", "TEL", "RIB", "IBAN", "CARTE", "CNSS", "EMAIL", "DATE", "ADRESSE"}
DOMAINES = {"banque", "telecom", "autre"}
LANGUES = {"fr", "darija", "ar", "mixte"}

RE_MARQUE = re.compile(r"\[([A-Z_]+):([^\]]+)\]|\{([A-Z_]+):([^}]+)\}")
RE_ENTETE = re.compile(r"^##\s*(\w+)\s+(\w+)\s*$")
RE_AUTEUR = re.compile(r"^##\s*auteur\s+(\w+)\s*$", re.IGNORECASE)


def convertir_ligne(brut, numero):
    """Renvoie (texte_propre, entites, pieges, erreurs)."""
    texte, entites, pieges, erreurs, pos = "", [], [], [], 0
    for m in RE_MARQUE.finditer(brut):
        texte += brut[pos:m.start()]
        if m.group(1):  # [TYPE:valeur]
            type_, valeur, cible = m.group(1), m.group(2), entites
            if type_ not in TYPES_ENTITES:
                erreurs.append(f"ligne {numero} : type inconnu entre crochets [{type_}:...] "
                               f"(autorisés : {' '.join(sorted(TYPES_ENTITES))})")
        else:           # {TYPE:valeur}
            type_, valeur, cible = m.group(3), m.group(4), pieges
        valeur = valeur.strip()
        if not valeur:
            erreurs.append(f"ligne {numero} : valeur vide pour {type_}")
        debut = len(texte)
        texte += valeur
        cible.append({"debut": debut, "fin": debut + len(valeur), "type": type_, "valeur": valeur})
        pos = m.end()
    texte += brut[pos:]
    if "[" in texte or "]" in texte or "{" in texte or "}" in texte:
        erreurs.append(f"ligne {numero} : crochet ou accolade mal fermé → « {texte[:60]} »")
    for e in entites + pieges:
        if texte[e["debut"]:e["fin"]] != e["valeur"]:
            erreurs.append(f"ligne {numero} : position incohérente pour {e['type']}")
    return texte, entites, pieges, erreurs


def convertir_fichier(chemin_entree, premier_id=1001):
    lignes, erreurs = [], []
    domaine, langue, auteur = "banque", "darija", "inconnu"
    ident = premier_id
    with open(chemin_entree, encoding="utf-8") as f:
        for numero, brut in enumerate(f, start=1):
            brut = brut.rstrip("\n")
            if not brut.strip() or brut.lstrip().startswith("#") and not brut.lstrip().startswith("##"):
                continue
            m = RE_AUTEUR.match(brut.strip())
            if m:
                auteur = m.group(1).lower()
                continue
            m = RE_ENTETE.match(brut.strip())
            if m:
                domaine, langue = m.group(1).lower(), m.group(2).lower()
                if domaine not in DOMAINES:
                    erreurs.append(f"ligne {numero} : domaine inconnu « {domaine} » (banque, telecom, autre)")
                if langue not in LANGUES:
                    erreurs.append(f"ligne {numero} : langue inconnue « {langue} » (fr, darija, ar, mixte)")
                continue
            texte, entites, pieges, err = convertir_ligne(brut.strip(), numero)
            erreurs += err
            lignes.append({"id": ident, "domaine": domaine, "langue": langue, "texte": texte,
                           "entites": entites, "pieges": pieges, "gabarit": "manuel", "auteur": auteur})
            ident += 1
    return lignes, erreurs


def resume(lignes):
    types = Counter(e["type"] for l in lignes for e in l["entites"])
    pieges = Counter(p["type"] for l in lignes for p in l["pieges"])
    print(f"{len(lignes)} messages  |  domaines : {dict(Counter(l['domaine'] for l in lignes))}"
          f"  |  langues : {dict(Counter(l['langue'] for l in lignes))}")
    print("Entités à masquer :", dict(sorted(types.items())))
    print("Pièges :", dict(sorted(pieges.items())))
    sans = [l["id"] for l in lignes if not l["entites"]]
    if sans:
        print(f"Messages sans donnée personnelle (c'est bien d'en avoir quelques-uns) : {len(sans)}")


if __name__ == "__main__":
    ici = Path(__file__).parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--entree", default=str(ici / "messages_manuels.txt"))
    ap.add_argument("--sortie", default=str(ici / "jeu_test_manuel.jsonl"))
    args = ap.parse_args()

    lignes, erreurs = convertir_fichier(args.entree)
    if erreurs:
        print("ERREURS À CORRIGER :")
        for e in erreurs:
            print("  -", e)
        print("\nRien n'a été écrit. Corrige le fichier texte et relance.")
        raise SystemExit(1)
    with open(args.sortie, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    print("Écrit :", args.sortie)
    resume(lignes)