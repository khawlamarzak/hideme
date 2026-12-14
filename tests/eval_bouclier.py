"""
Mesure du bouclier complet (règles + listes) sur un jeu de test JSONL.

Usage :
    python tests/eval_bouclier.py                               # data/jeu_test_v0_50.jsonl
    python tests/eval_bouclier.py --fichier data/jeu_test_manuel.jsonl --details
    python tests/eval_bouclier.py --json docs/eval_bouclier_v2.json
    python tests/eval_bouclier.py --ner                         # v3 : + modèle NER par défaut (XLM-R), demande torch
    python tests/eval_bouclier.py --ner Oelbourki/ner-DarijaBERT-arabizi
    python tests/eval_bouclier.py --ner Davlan/xlm-roberta-base-ner-hrl Oelbourki/ner-DarijaBERT-arabizi --seuil 0.3   # v3.1 union
    python tests/eval_bouclier.py --ner --casse                 # XLM-R seul, texte d'origine + copie à la casse normalisée
    python tests/eval_bouclier.py --filet                       # + filet de sécurité : les références (contrat, virement) sont masquées aussi
"""

import argparse
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
from hideme.evaluation import lire_jsonl, evaluer, afficher  # noqa: E402
from hideme import bouclier  # noqa: E402
from hideme.detecteurs import listes  # noqa: E402


NER = None
FILET = False


def det_bouclier(texte):
    return [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in bouclier.detecter(texte, NER, FILET)]


def det_listes_seules(texte):
    return [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in listes.detecter(texte)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fichier", default=str(RACINE / "data" / "jeu_test_v0_50.jsonl"))
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--json", default=None)
    ap.add_argument("--ner", nargs="*", default=None,
                    help="ajoute la couche 3 ; sans valeur = modèle par défaut ; un nom = ce modèle ; deux noms = union")
    ap.add_argument("--seuil", type=float, default=0.5, help="seuil de confiance du NER")
    ap.add_argument("--casse", action="store_true", help="relance aussi le NER sur le texte à la casse normalisée")
    ap.add_argument("--filet", action="store_true",
                    help="ajoute le filet de sécurité (tout long numéro non reconnu devient NUMERO), comme dans l'API")
    ap.add_argument("--rappel-min", type=float, default=None,
                    help="code de sortie 1 si le rappel de masquage est en dessous (ex. 0.99) : sert à l'intégration continue")
    args = ap.parse_args()
    FILET = args.filet

    if args.ner is not None:
        from hideme.detecteurs.ner import DetecteurNER, MODELE_PAR_DEFAUT
        noms = args.ner or [MODELE_PAR_DEFAUT]
        modeles = []
        for nom in noms:
            d = DetecteurNER(nom, seuil=args.seuil, casse=args.casse)
            print(f"Couche 3 : {nom} (chargé en {d.temps_chargement:.1f} s, seuil {args.seuil}{', casse normalisée' if args.casse else ''})")
            modeles.append(d)
        NER = modeles if len(modeles) > 1 else modeles[0]
    version = ("v3 : règles + listes + NER en union" if args.ner and len(args.ner) > 1
               else "v3 : règles + listes + NER" if args.ner is not None else "v2 : règles + listes")
    if FILET:
        version += " + filet"

    lignes = lire_jsonl(args.fichier)
    res = {}
    res["listes_seules"] = evaluer(lignes, det_listes_seules, afficher_details=args.details)
    afficher(res["listes_seules"], f"Couche 2 seule (listes), {len(lignes)} messages")
    res["bouclier"] = evaluer(lignes, det_bouclier, afficher_details=args.details)
    afficher(res["bouclier"], f"Bouclier {version}, {len(lignes)} messages")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print("\nRésumé enregistré :", args.json)
    if args.rappel_min is not None and res["bouclier"]["rappel_masquage"] < args.rappel_min:
        sys.exit(f"ÉCHEC : rappel de masquage {res['bouclier']['rappel_masquage']:.1%} < {args.rappel_min:.0%}")
