"""
Évaluation d'un détecteur de données personnelles sur un jeu de test JSONL.

Le détecteur est une simple fonction : texte -> liste de {"debut", "fin", "type"}.
Il peut être Presidio, une regex, un modèle NER, ou le bouclier complet.
Le même code sert donc pour la baseline et pour HIDEme : la comparaison est juste.

Pour chaque entité attendue, on regarde :
- "bon type" : une prédiction du bon type la recouvre à 50 % au moins ;
- "masqué"   : les prédictions (tous types) la recouvrent à 90 % au moins ;
- "partiel"  : recouverte entre 0 et 90 % (affiché OK~ si le type est bon mais la couverture < 90 %) ;
- "raté"     : rien ne la touche. C'est une FUITE.

Pour chaque prédiction, on regarde :
- elle touche une entité attendue : vrai positif (bon type) ou mauvais type ;
- elle touche un piège : "piège masqué" (faux positif grave, l'agent perd le sens) ;
- elle ne touche rien : "autre fausse alerte" (souvent un mot de contexte).

Métriques :
- rappel strict   = bon type / attendu
- rappel masquage = masqué / attendu          (ce qui compte pour les fuites)
- précision       = bon type / nb prédictions
"""

import json
from collections import defaultdict

TYPES = ["NOM", "CIN", "TEL", "RIB", "IBAN", "CARTE", "CNSS", "EMAIL", "DATE", "ADRESSE", "PASSEPORT", "SECRET", "NUMERO"]


def lire_jsonl(chemin):
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _recouvrement(a, b):
    """Nombre de caractères communs entre deux intervalles [debut, fin)."""
    return max(0, min(a["fin"], b["fin"]) - max(a["debut"], b["debut"]))


def _couverture(entite, predictions):
    """Part de l'entité couverte par l'union des prédictions (0 à 1)."""
    longueur = entite["fin"] - entite["debut"]
    couverts = set()
    for p in predictions:
        for i in range(max(p["debut"], entite["debut"]), min(p["fin"], entite["fin"])):
            couverts.add(i)
    return len(couverts) / longueur if longueur else 0.0


def evaluer(lignes, detecteur, afficher_details=False):
    par_type = {t: defaultdict(int) for t in TYPES}
    fausses = {"piege": defaultdict(int), "autre": defaultdict(int)}
    total = defaultdict(int)
    fuites = []

    for ligne in lignes:
        texte = ligne["texte"]
        preds = detecteur(texte)
        total["predictions"] += len(preds)
        touchees = [False] * len(preds)
        if afficher_details:
            extra = " ".join(f"{k}={ligne[k]}" for k in ("langue", "famille", "domaine") if k in ligne)
            print(f"--- {ligne['id']} {extra} : {texte[:70]!r}")

        for e in ligne["entites"]:
            t = e["type"]
            par_type[t]["attendu"] += 1
            chevauchantes = [(i, p) for i, p in enumerate(preds) if _recouvrement(e, p) > 0]
            for i, _ in chevauchantes:
                touchees[i] = True
            longueur = e["fin"] - e["debut"]
            bon_type = any(p["type"] == t and _recouvrement(e, p) >= 0.5 * longueur
                           for _, p in chevauchantes)
            couverture = _couverture(e, [p for _, p in chevauchantes])
            if bon_type:
                par_type[t]["bon_type"] += 1
                total["vrais_positifs"] += 1
            elif chevauchantes:
                total["mauvais_type"] += 1
            if couverture >= 0.9:
                par_type[t]["masque"] += 1
            elif couverture > 0:
                par_type[t]["partiel"] += 1
            else:
                par_type[t]["rate"] += 1
                fuites.append((ligne["id"], t, e["valeur"]))
            if afficher_details:
                etat = ("OK  " if couverture >= 0.9 else "OK~ ") if bon_type \
                    else ("MASQ" if couverture >= 0.9 else ("PART" if couverture else "RATE"))
                vus = ", ".join(sorted({p["type"] for _, p in chevauchantes})) or "-"
                print(f"  {etat} {t:8} {e['valeur']!r:45} vu comme {vus}")

        for i, p in enumerate(preds):
            if touchees[i]:
                continue
            piege = next((g for g in ligne["pieges"] if _recouvrement(g, p) > 0), None)
            if piege:
                fausses["piege"][piege["type"]] += 1
                total["faux_positifs_piege"] += 1
                if afficher_details:
                    print(f"  PIEGE {piege['type']:15} {texte[p['debut']:p['fin']]!r} vu comme {p['type']}")
            else:
                fausses["autre"][p["type"]] += 1
                total["faux_positifs_autre"] += 1
                if afficher_details:
                    print(f"  FAUX  {p['type']:15} {texte[p['debut']:p['fin']]!r}")

    attendu = sum(v["attendu"] for v in par_type.values())
    bon = sum(v["bon_type"] for v in par_type.values())
    masque = sum(v["masque"] for v in par_type.values())
    fp = total["faux_positifs_piege"] + total["faux_positifs_autre"]
    resume = {
        "messages": len(lignes),
        "attendu": attendu,
        "bon_type": bon,
        "masque": masque,
        "fuites": attendu - masque - sum(v["partiel"] for v in par_type.values()),
        "predictions": total["predictions"],
        "faux_positifs_piege": total["faux_positifs_piege"],
        "faux_positifs_autre": total["faux_positifs_autre"],
        "rappel_strict": bon / attendu if attendu else 0.0,
        "rappel_masquage": masque / attendu if attendu else 0.0,
        "precision": bon / total["predictions"] if total["predictions"] else 0.0,
        "par_type": {t: dict(v) for t, v in par_type.items()},
        "fausses_alertes_pieges": dict(fausses["piege"]),
        "fausses_alertes_autres": dict(fausses["autre"]),
        "liste_fuites": fuites,
    }
    return resume


def afficher(resume, titre=""):
    if titre:
        print(f"\n===== {titre} =====")
    print(f"{'Type':8} {'Attendu':>8} {'Bon type':>9} {'Masqué':>7} {'Partiel':>8} {'Raté':>5}")
    for t in TYPES:
        v = resume["par_type"][t]
        if v.get("attendu"):
            print(f"{t:8} {v.get('attendu',0):>8} {v.get('bon_type',0):>9} {v.get('masque',0):>7} "
                  f"{v.get('partiel',0):>8} {v.get('rate',0):>5}")
    r = resume
    print(f"{'TOTAL':8} {r['attendu']:>8} {r['bon_type']:>9} {r['masque']:>7} "
          f"{r['attendu']-r['masque']-r['fuites']:>8} {r['fuites']:>5}")
    print(f"\nRappel strict (bon type)  : {r['rappel_strict']:.0%}")
    print(f"Rappel masquage (couvert) : {r['rappel_masquage']:.0%}")
    print(f"Précision                 : {r['precision']:.0%}   ({r['predictions']} prédictions)")
    print(f"Fausses alertes sur pièges : {r['faux_positifs_piege']}  {r['fausses_alertes_pieges']}")
    print(f"Autres fausses alertes     : {r['faux_positifs_autre']}  {r['fausses_alertes_autres']}")
