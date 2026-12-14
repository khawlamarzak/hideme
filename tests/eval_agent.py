"""
Évaluation de bout en bout de l'agent : 20 scénarios (data/scenarios_agent.jsonl), un message chacun.

    python tests/eval_agent.py                       # modèle choisi par .env ; sans clé : modèle faux
    python tests/eval_agent.py --faux                # modèle scripté hors ligne
    python tests/eval_agent.py --ner                 # avec la couche 3 (dans Docker)
    python tests/eval_agent.py --pause 8             # secondes entre deux scénarios (plan gratuit Groq : 8 000 tokens/min)
    python tests/eval_agent.py --json docs/eval_agent_groq.json

Pour chaque scénario on mesure :
  bon outil        : l'outil attendu a été appelé (ou aucun outil, si c'est ce qu'on attend : CIN manquant, date manquante)
  arguments        : les arguments restaurés par la passerelle sont les bons (le vrai CIN, pas l'étiquette)
  réponse          : la réponse restaurée contient ce que le client attend (numéro de carte, solde, n° de ticket…)
  fuites           : nombre de vraies valeurs (table + valeurs sensibles de la banque) vues par le modèle externe
  latence          : ms
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from hideme.agent import outils  # noqa: E402
from hideme.agent.orchestrateur import Agent  # noqa: E402


def _contient(reponse, attendu):
    if attendu.lower() in reponse.lower():
        return True
    chiffres = re.sub(r"\D", "", attendu)
    return bool(chiffres) and chiffres in re.sub(r"\D", "", reponse)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--faux", action="store_true")
    ap.add_argument("--ner", nargs="*", default=None)
    ap.add_argument("--pause", type=float, default=0.0)
    ap.add_argument("--fichier", default=str(RACINE / "data" / "scenarios_agent.jsonl"))
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    ner = None
    if args.ner is not None:
        from hideme.detecteurs.ner import DetecteurNER, MODELE_PAR_DEFAUT
        noms = args.ner or [MODELE_PAR_DEFAUT, "Oelbourki/ner-DarijaBERT-arabizi"]
        ner = [DetecteurNER(n, seuil=0.3) for n in noms]
    llm = None
    if args.faux:
        from hideme.agent.llm import LLMFaux
        llm = LLMFaux()
    agent = Agent(llm=llm, ner=ner)
    scenarios = [json.loads(l) for l in open(args.fichier, encoding="utf-8") if l.strip()]
    print(f"Modèle externe : {agent.llm.__class__.__name__} | couche 3 : {'oui' if ner else 'non'} | {len(scenarios)} scénarios\n")
    print(f"{'id':>3} {'langue':7} {'outil':6} {'args':5} {'rép.':5} {'fuites':6} {'ms':>6}  détail")

    lignes, total_fuites, total_ms = [], 0, 0
    for sc in scenarios:
        outils.reinitialiser()
        t0 = time.time()
        try:
            r = agent.repondre(sc["texte"], client_cin=sc.get("client"))   # client connecté, ou visiteur
            erreur = None
        except Exception as e:
            r, erreur = None, str(e)[:120]
        ms = round((time.time() - t0) * 1000)
        total_ms += ms
        if r is None:
            lignes.append(dict(id=sc["id"], langue=sc["langue"], erreur=erreur, bon_outil=False, args_ok=False, reponse_ok=False, fuites=0, ms=ms))
            print(f"{sc['id']:>3} {sc['langue']:7} {'ERR':6} {'':5} {'':5} {'':6} {ms:>6}  {erreur}")
            continue
        appels = [t for t in r["trace"] if t["etape"] == "passerelle"]
        outil_appele = appels[0]["outil"] if appels else None
        bon_outil = True if sc.get("outil_libre") else outil_appele == sc["outil"]
        if appels and appels[0].get("refus") and sc["outil"] is None:
            bon_outil = True   # le modèle a essayé, la passerelle a refusé : le résultat est celui attendu
        args_ok = bon_outil and all(str(appels[0]["args_reels"].get(k, "")).strip().upper() == v.upper()
                                    for k, v in sc["args"].items()) if sc["outil"] else bon_outil
        reponse_ok = all(_contient(r["reponse"], a) for a in sc["reponse_contient"]) \
            and not any(_contient(r["reponse"], x) for x in sc.get("reponse_exclut", []))
        fuites = sorted({v for _, v in agent.fuites_vers_modele(r)})
        total_fuites += len(fuites)
        detail = f"appelé={outil_appele or '-'}" + (f"  attendu={sc['outil'] or '-'}" if not bon_outil else "") \
                 + (f"  fuite={fuites}" if fuites else "") + (f"  réponse≠{sc['reponse_contient']}" if not reponse_ok else "")
        print(f"{sc['id']:>3} {sc['langue']:7} {'ok' if bon_outil else 'KO':6} {'ok' if args_ok else 'KO':5} "
              f"{'ok' if reponse_ok else 'KO':5} {len(fuites):>6} {ms:>6}  {detail}")
        lignes.append(dict(id=sc["id"], langue=sc["langue"], outil_attendu=sc["outil"], outil_appele=outil_appele,
                           bon_outil=bon_outil, args_ok=bool(args_ok), reponse_ok=reponse_ok, fuites=fuites, ms=ms,
                           reponse=r["reponse"], texte_masque=r["texte_masque"]))
        if args.pause:
            time.sleep(args.pause)

    n = len(scenarios)
    ok_outil = sum(l["bon_outil"] for l in lignes)
    ok_args = sum(l["args_ok"] for l in lignes)
    ok_rep = sum(l["reponse_ok"] for l in lignes)
    erreurs = sum(1 for l in lignes if l.get("erreur"))
    print(f"\nBon outil : {ok_outil}/{n} ({ok_outil / n:.0%})   Arguments : {ok_args}/{n}   Réponse : {ok_rep}/{n} ({ok_rep / n:.0%})   "
          f"Fuites vers le modèle : {total_fuites}   Erreurs : {erreurs}   Latence moyenne : {total_ms // n} ms")
    par_langue = {}
    for l in lignes:
        d = par_langue.setdefault(l["langue"], [0, 0, 0])
        d[0] += 1; d[1] += l["bon_outil"]; d[2] += l["reponse_ok"]
    print("Par langue :", "  ".join(f"{k} outil {v[1]}/{v[0]} réponse {v[2]}/{v[0]}" for k, v in par_langue.items()))
    if args.json:
        res = dict(modele=agent.llm.__class__.__name__, ner=bool(ner), scenarios=n, bon_outil=ok_outil, args_ok=ok_args,
                   reponse_ok=ok_rep, fuites=total_fuites, erreurs=erreurs, ms_moyen=total_ms // n, lignes=lignes)
        Path(args.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("Résumé enregistré :", args.json)
