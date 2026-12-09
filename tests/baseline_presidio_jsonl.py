"""
Baseline : Presidio seul, sur le jeu de test JSONL.

Usage :
    python tests/baseline_presidio_jsonl.py                       # data/jeu_test_v0_50.jsonl, fr et en
    python tests/baseline_presidio_jsonl.py --details             # ligne par ligne
    python tests/baseline_presidio_jsonl.py --fichier data/x.jsonl --langue fr
    python tests/baseline_presidio_jsonl.py --json docs/baseline_presidio_50.json
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hideme.evaluation import lire_jsonl, evaluer, afficher  # noqa: E402

from presidio_analyzer import AnalyzerEngine  # noqa: E402
from presidio_analyzer.nlp_engine import NlpEngineProvider  # noqa: E402

# Correspondance entre les types Presidio et les types HIDEme.
# Presidio n'a pas de CIN, de RIB ni de CNSS : ces types seront forcément ratés ou mal typés.
CORRESPONDANCE = {
    "PERSON": "NOM",
    "PHONE_NUMBER": "TEL",
    "EMAIL_ADDRESS": "EMAIL",
    "CREDIT_CARD": "CARTE",
    "IBAN_CODE": "IBAN",
    "LOCATION": "ADRESSE",
    "DATE_TIME": "DATE",
}


def make_analyzer():
    provider = NlpEngineProvider(nlp_configuration={
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "en", "model_name": "en_core_web_sm"},
                   {"lang_code": "fr", "model_name": "fr_core_news_sm"}],
    })
    return AnalyzerEngine(nlp_engine=provider.create_engine(), supported_languages=["en", "fr"])


def detecteur_presidio(analyzer, langue, seuil=0.4):
    def detecter(texte):
        resultats = analyzer.analyze(text=texte, language=langue, score_threshold=seuil)
        return [{"debut": r.start, "fin": r.end,
                 "type": CORRESPONDANCE.get(r.entity_type, r.entity_type)}
                for r in resultats]
    return detecter


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fichier", default=str(Path(__file__).resolve().parents[1] / "data" / "jeu_test_v0_50.jsonl"))
    ap.add_argument("--langue", choices=["fr", "en", "les deux"], default="les deux")
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--json", default=None, help="enregistrer le résumé dans ce fichier")
    args = ap.parse_args()

    lignes = lire_jsonl(args.fichier)
    analyzer = make_analyzer()
    langues = ["fr", "en"] if args.langue == "les deux" else [args.langue]
    tout = {}
    for langue in langues:
        if args.details:
            print(f"\n===== Presidio, langue = {langue}, détails =====")
        resume = evaluer(lignes, detecteur_presidio(analyzer, langue), afficher_details=args.details)
        afficher(resume, f"Presidio seul, langue = {langue}, {len(lignes)} messages")
        tout[langue] = resume
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(tout, f, ensure_ascii=False, indent=2)
        print("\nRésumé enregistré :", args.json)