"""
Banc d'essai de la couche 3 : compare plusieurs modèles NER sur nos jeux de test.

Pour chaque modèle et chaque fichier, deux mesures :
  (a) NER seul, sur les NOM attendus : ce que le modèle sait faire tout seul, et ses fausses alertes ;
  (b) bouclier complet (règles + listes + NER) : ce qui compte vraiment.
Plus le temps par message (objectif : < 300 ms sur CPU).

Usage (sur une machine qui a accès à Hugging Face) :
    pip install -r requirements-ner.txt
    python tests/eval_ner.py --modeles Davlan/bert-base-multilingual-cased-ner-hrl hananour/darija-ner
    python tests/eval_ner.py --modeles urchade/gliner_multi-v2.1 --backend gliner
    python tests/eval_ner.py --modeles AchrafSoltani/MoRoBERTa --seuil 0.4 --adresses --details
    python tests/eval_ner.py --modeles ... --json docs/eval_ner.json

Le premier lancement télécharge chaque modèle (200 Mo à 1 Go). Les suivants sont rapides.
"""

import argparse
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
from hideme.evaluation import lire_jsonl, evaluer, afficher  # noqa: E402
from hideme import bouclier  # noqa: E402
from hideme.detecteurs.ner import DetecteurNER  # noqa: E402


def seulement(lignes, types):
    """Copie des lignes en ne gardant que les entités des types donnés (les pièges restent)."""
    out = []
    for l in lignes:
        c = dict(l)
        c["entites"] = [e for e in l["entites"] if e["type"] in types]
        out.append(c)
    return out


def compact(e):
    return {"debut": e["debut"], "fin": e["fin"], "type": e["type"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modeles", nargs="+", required=True)
    ap.add_argument("--backend", default="transformers", choices=["transformers", "gliner"])
    ap.add_argument("--seuil", type=float, default=0.5)
    ap.add_argument("--adresses", action="store_true", help="laisser le NER proposer aussi des ADRESSE")
    ap.add_argument("--fichiers", nargs="+", default=[str(RACINE / "data" / "jeu_test_v0_50.jsonl"),
                                                     str(RACINE / "data" / "jeu_test_manuel.jsonl")])
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    types_ner = ("NOM", "ADRESSE") if args.adresses else ("NOM",)
    jeux = {Path(f).name: lire_jsonl(f) for f in args.fichiers}
    resultats = {}
    lignes_tableau = []

    for modele in args.modeles:
        print(f"\n################ {modele} ################")
        try:
            ner = DetecteurNER(modele, backend=args.backend, seuil=args.seuil, adresses=args.adresses)
        except Exception as exc:  # modèle introuvable, dépendance manquante...
            print("  ÉCHEC du chargement :", exc)
            resultats[modele] = {"erreur": str(exc)}
            continue
        print(f"  chargé en {ner.temps_chargement:.1f} s")
        resultats[modele] = {"temps_chargement_s": ner.temps_chargement}

        for nom_jeu, lignes in jeux.items():
            # (a) NER seul
            t0 = time.time()
            r_seul = evaluer(seulement(lignes, types_ner), lambda t: [compact(e) for e in ner.detecter(t)],
                             afficher_details=False)
            ms = (time.time() - t0) * 1000 / len(lignes)
            afficher(r_seul, f"{modele} — NER seul sur {types_ner} — {nom_jeu}")
            print(f"Temps moyen : {ms:.0f} ms / message")
            # (b) bouclier complet
            r_tout = evaluer(lignes, lambda t: [compact(e) for e in bouclier.detecter(t, ner)],
                             afficher_details=args.details)
            afficher(r_tout, f"{modele} — bouclier règles + listes + NER — {nom_jeu}")
            resultats[modele][nom_jeu] = {"ner_seul": r_seul, "bouclier_plus_ner": r_tout, "ms_par_message": ms}
            lignes_tableau.append((modele, nom_jeu, r_seul["rappel_strict"], r_seul["faux_positifs_piege"] + r_seul["faux_positifs_autre"],
                                   r_tout["rappel_strict"], r_tout["precision"], r_tout["fuites"], ms))

    print("\n================ RÉSUMÉ ================")
    print(f"{'Modèle':48} {'Jeu':24} {'NER seul':>9} {'FA':>4} {'Bouclier':>9} {'Préc.':>6} {'Fuites':>7} {'ms/msg':>7}")
    for m, j, rs, fa, rt, pt, fu, ms in lignes_tableau:
        print(f"{m[:48]:48} {j[:24]:24} {rs:>8.0%} {fa:>4} {rt:>8.0%} {pt:>5.0%} {fu:>7} {ms:>7.0f}")
    print("NER seul = rappel du NER sur les noms ; FA = fausses alertes du NER seul (pièges + autres).")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(resultats, f, ensure_ascii=False, indent=2, default=str)
        print("\nRésumé enregistré :", args.json)