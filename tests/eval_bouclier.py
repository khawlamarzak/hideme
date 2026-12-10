"""
Mesure du bouclier complet (règles + listes) sur un jeu de test JSONL.

Usage :
    python tests/eval_bouclier.py                               # data/jeu_test_v0_50.jsonl
    python tests/eval_bouclier.py --fichier data/jeu_test_manuel.jsonl --details
    python tests/eval_bouclier.py --json docs/eval_bouclier_v2.json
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


def det_bouclier(texte):
    return [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in bouclier.detecter(texte)]


def det_listes_seules(texte):
    return [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in listes.detecter(texte)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fichier", default=str(RACINE / "data" / "jeu_test_v0_50.jsonl"))
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    lignes = lire_jsonl(args.fichier)
    res = {}
    res["listes_seules"] = evaluer(lignes, det_listes_seules, afficher_details=args.details)
    afficher(res["listes_seules"], f"Couche 2 seule (listes), {len(lignes)} messages")
    res["bouclier"] = evaluer(lignes, det_bouclier, afficher_details=args.details)
    afficher(res["bouclier"], f"Bouclier v2 : règles + listes, {len(lignes)} messages")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print("\nRésumé enregistré :", args.json)