"""
Résume plusieurs fichiers docs/eval_*.json en un tableau.

    python tests/resume_evals.py docs/eval_v3_2_*.json docs/eval_v3_casse_*.json
"""
import json
import sys
from pathlib import Path

print(f"{'fichier':42} {'msgs':>4} {'rappel':>7} {'couvert':>8} {'partiels':>8} {'ratés':>5} {'FA':>3}")
for chemin in sys.argv[1:]:
    r = json.load(open(chemin, encoding="utf-8"))
    b = r.get("bouclier", r)
    partiels = sum(v.get("partiel", 0) for v in b["par_type"].values())
    rates = sum(v.get("rate", 0) for v in b["par_type"].values())
    fa = b["faux_positifs_piege"] + b["faux_positifs_autre"]
    print(f"{Path(chemin).name:42} {b['messages']:>4} {b['rappel_strict']:>7.0%} {b['rappel_masquage']:>8.0%} "
          f"{partiels:>8} {rates:>5} {fa:>3}")
