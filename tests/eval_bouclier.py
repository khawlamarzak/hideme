"""
Mesure du bouclier complet (règles + listes) sur un jeu de test JSONL.

Usage :
    python tests/eval_bouclier.py                               # data/jeu_test_v0_50.jsonl
    python tests/eval_bouclier.py --fichier data/jeu_test_manuel.jsonl --details
    python tests/eval_bouclier.py --json docs/eval_bouclier_v2.json
    python tests/eval_bouclier.py --ner                         # v3 : + modèle NER par défaut (XLM-R), demande torch
    python tests/eval_bouclier.py --ner Oelbourki/ner-DarijaBERT-arabizi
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


def det_bouclier(texte):
    return [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in bouclier.detecter(texte, NER)]


def det_listes_seules(texte):
    return [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in listes.detecter(texte)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fichier", default=str(RACINE / "data" / "jeu_test_v0_50.jsonl"))
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--json", default=None)
    ap.add_argument("--ner", nargs="?", const="defaut", default=None,
                    help="ajoute la couche 3 ; sans valeur = modèle par défaut, sinon un nom de modèle Hugging Face")
    args = ap.parse_args()

    if args.ner:
        from hideme.detecteurs.ner import DetecteurNER, MODELE_PAR_DEFAUT
        nom = MODELE_PAR_DEFAUT if args.ner == "defaut" else args.ner
        NER = DetecteurNER(nom)
        print(f"Couche 3 : {nom} (chargé en {NER.temps_chargement:.1f} s)")
    version = "v3 : règles + listes + NER" if args.ner else "v2 : règles + listes"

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
