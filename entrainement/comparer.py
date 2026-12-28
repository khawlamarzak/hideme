"""
Compare plusieurs réglages de la couche 3 sur les jeux de test. On choisit par les chiffres, pas par l'impression.

Chaque réglage est une liste de modèles, utilisés ensemble (un nom est masqué dès qu'un des modèles le voit).
La mesure porte sur le bouclier complet : règles + listes + modèles + post-traitement. C'est ce que voit le client.

Usage (dans l'image Docker, qui contient torch et les deux modèles de base) :
    python entrainement/comparer.py \
        --reglage "v3.6=Davlan/xlm-roberta-base-ner-hrl,Oelbourki/ner-DarijaBERT-arabizi" \
        --reglage "nouveau seul=modeles/ner-hideme" \
        --reglage "nouveau prudent=modeles/ner-hideme@0.5" \
        --details --json runs/ner/comparaison.json

Colonnes : fuites = données attendues laissées entièrement en clair ; partiel = masquées à moins de 90 % ;
fausses alertes = mots masqués à tort ; ms = temps moyen par message.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
from hideme import bouclier  # noqa: E402
from hideme.evaluation import evaluer, lire_jsonl  # noqa: E402

JEUX = ["jeu_test_noms_sans_indice.jsonl", "jeu_test_noms_inconnus_45.jsonl", "jeu_test_manuel.jsonl", "jeu_test_v0_50.jsonl",
        "jeu_test_presentations_courtes.jsonl"]


def mesurer(lignes, ner):
    """Le bouclier complet sur un jeu. Renvoie le résumé de hideme.evaluation, plus le détail des fausses alertes."""
    fausses, par_texte = [], {}

    def detecteur(texte):
        preds = [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in bouclier.detecter(texte, ner)]
        par_texte[texte] = preds
        return preds

    t0 = time.time()
    r = evaluer(lignes, detecteur)
    r["ms_par_message"] = (time.time() - t0) * 1000 / len(lignes)
    for ligne in lignes:
        for p in par_texte[ligne["texte"]]:
            if not any(p["debut"] < e["fin"] and p["fin"] > e["debut"] for e in ligne["entites"]):
                fausses.append((ligne["id"], p["type"], ligne["texte"][p["debut"]:p["fin"]]))
    r["liste_fausses_alertes"] = fausses
    r["partiel"] = sum(v.get("partiel", 0) for v in r["par_type"].values())
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reglage", action="append", required=True, help='"nom=modele1,modele2" ; "sans modele=" pour aucun')
    ap.add_argument("--seuil", type=float, default=float(os.environ.get("HIDEME_NER_SEUIL", "0.3")))
    ap.add_argument("--jeux", nargs="+", default=JEUX)
    ap.add_argument("--details", action="store_true", help="affiche chaque fuite et chaque fausse alerte")
    ap.add_argument("--controle", action="store_true",
                    help="liste aussi les noms vus dans 150 messages du projet qui n'ont pas servi aux réglages")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    jeux = {j: lire_jsonl(RACINE / "data" / j) for j in args.jeux}
    charges, resultats, tableau = {}, {}, []
    for reglage in args.reglage:
        nom, _, liste = reglage.partition("=")
        modeles = [m for m in liste.split(",") if m]
        if modeles:
            from hideme.detecteurs.ner import DetecteurNER
            for m in modeles:
                if m not in charges:   # "modele@0.5" : un seuil propre à ce modèle
                    chemin, _, seuil = m.partition("@")
                    charges[m] = DetecteurNER(chemin, seuil=float(seuil) if seuil else args.seuil)
                    print(f"chargé : {m} en {charges[m].temps_chargement:.1f} s", flush=True)
        ner = [charges[m] for m in modeles]
        ner = None if not ner else (ner[0] if len(ner) == 1 else ner)
        resultats[nom] = {"modeles": modeles}
        for j, lignes in jeux.items():
            r = mesurer(lignes, ner)
            resultats[nom][j] = r
            nom_ = r["par_type"]["NOM"]
            tableau.append((nom, j, r["attendu"], r["masque"], r["partiel"], r["fuites"], nom_.get("masque", 0),
                            nom_.get("attendu", 0), len(r["liste_fausses_alertes"]), r["ms_par_message"]))
            print(f"  {nom} / {j} : {r['masque']}/{r['attendu']} masquées, {r['fuites']} fuites, "
                  f"{len(r['liste_fausses_alertes'])} fausses alertes, {r['ms_par_message']:.0f} ms", flush=True)
            if args.details:
                for ident, t, v in r["liste_fuites"]:
                    print(f"      FUITE  {ident} {t} {v!r}")
                for ident, t, v in r["liste_fausses_alertes"]:
                    print(f"      FAUSSE {ident} {t} {v!r}")

    if args.controle:
        # 50 questions sur les produits de la banque : aucune ne contient de nom, donc chaque nom vu est une fausse
        # alerte. 100 messages de clients pour l'agent : quelques-uns contiennent un vrai nom, la liste se lit à l'œil.
        controle = [("question", json.loads(l)["question"]) for l in (RACINE / "data" / "rag_questions_50.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        controle += [("scenario", json.loads(l)["message"]) for l in (RACINE / "data" / "scenarios_agent_100.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        for nom in resultats:
            modeles = resultats[nom]["modeles"]
            ner = [charges[m] for m in modeles]
            ner = None if not ner else (ner[0] if len(ner) == 1 else ner)
            vus = [(source, t[e["debut"]:e["fin"]], t) for source, t in controle for e in bouclier.detecter(t, ner) if e["type"] == "NOM"]
            resultats[nom]["controle"] = [(s_, v) for s_, v, _ in vus]
            print(f"\n  {nom} / contrôle : {sum(s_ == 'question' for s_, _, _ in vus)} nom(s) vu(s) dans les 50 questions, "
                  f"{sum(s_ == 'scenario' for s_, _, _ in vus)} dans les 100 scénarios")
            for source, valeur, t in vus:
                print(f"      {source:9} {valeur!r:28} dans {t[:80]!r}")

    print(f"\n{'Réglage':22} {'Jeu':34} {'Attendu':>7} {'Masqué':>7} {'Partiel':>7} {'Fuites':>6} {'Noms':>8} {'F. alertes':>10} {'ms':>5}")
    for n, j, att, mas, par, fui, nm, na, fa, ms in tableau:
        print(f"{n[:22]:22} {j[9:-6][:34]:34} {att:>7} {mas:>7} {par:>7} {fui:>6} {f'{nm}/{na}':>8} {fa:>10} {ms:>5.0f}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(resultats, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print("\nRésultats enregistrés :", args.json)
