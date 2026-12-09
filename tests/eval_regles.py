"""
Mesure du bouclier v1 (règles seules) sur le jeu de test JSONL.

Usage :
    python tests/eval_regles.py                      # règles seules
    python tests/eval_regles.py --details            # ligne par ligne
    python tests/eval_regles.py --avec-presidio      # règles + Presidio (fr) pour NOM et ADRESSE seulement
    python tests/eval_regles.py --json docs/eval_regles_v1.json
"""

import argparse
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
from hideme.evaluation import lire_jsonl, evaluer, afficher  # noqa: E402
from hideme.detecteurs import regles  # noqa: E402


def detecteur_regles(texte):
    return [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in regles.detecter(texte)]


def detecteur_regles_plus_presidio(analyzer, langue="fr"):
    """Règles d'abord. Presidio ensuite, seulement pour PERSON -> NOM et LOCATION -> ADRESSE,
    et seulement hors des zones déjà prises par les règles."""
    def detecter(texte):
        preds = detecteur_regles(texte)
        pris = [(p["debut"], p["fin"]) for p in preds]
        for r in analyzer.analyze(text=texte, language=langue, score_threshold=0.4):
            if r.entity_type not in ("PERSON", "LOCATION"):
                continue
            if all(r.end <= d or r.start >= f for d, f in pris):
                preds.append({"debut": r.start, "fin": r.end,
                              "type": "NOM" if r.entity_type == "PERSON" else "ADRESSE"})
        return preds
    return detecter


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fichier", default=str(RACINE / "data" / "jeu_test_v0_50.jsonl"))
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--avec-presidio", action="store_true")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    lignes = lire_jsonl(args.fichier)
    resultats = {}

    resume = evaluer(lignes, detecteur_regles, afficher_details=args.details)
    afficher(resume, f"Bouclier v1 : règles seules, {len(lignes)} messages")
    resultats["regles"] = resume

    if args.avec_presidio:
        from baseline_presidio_jsonl import make_analyzer
        analyzer = make_analyzer()
        resume2 = evaluer(lignes, detecteur_regles_plus_presidio(analyzer), afficher_details=args.details)
        afficher(resume2, "Règles + Presidio (fr) pour NOM et ADRESSE")
        resultats["regles_plus_presidio"] = resume2

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(resultats, f, ensure_ascii=False, indent=2)
        print("\nRésumé enregistré :", args.json)