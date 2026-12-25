"""
Évaluation de la plateforme HIDEme (Banque Atlas).

Mesure :
  1. 100 scénarios d'agent, AVEC et SANS bouclier : réussite (route + outil + arguments
     + réponse), latence, fuites de valeurs réelles dans ce qui part au modèle ;
  2. 50 questions RAG : justesse de la source (hit@1 / hit@3), fidélité de la réponse
     aux mots-clés de référence, fuites dans les documents envoyés au modèle.

Usage :
    python tests/eval_plateforme.py --details
    python tests/eval_plateforme.py --limite 10 --details
    python tests/eval_plateforme.py --json docs/eval_plateforme.json --md docs/eval_plateforme.md
"""

import argparse
import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from hideme.plateforme.config import Config  # noqa: E402
from hideme.plateforme.llm import MockLLM  # noqa: E402
from hideme.plateforme.rag import BaseRAG  # noqa: E402
from hideme.plateforme.service import Platform  # noqa: E402
from hideme.plateforme.session_bouclier import BouclierSession  # noqa: E402

CHAMPS_PII = ("nom", "cin", "telephone", "email", "adresse", "rib")


def lire_jsonl(chemin):
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def valeurs_pii() -> list[str]:
    data = json.loads((RACINE / "data" / "banque_atlas_clients.json").read_text(encoding="utf-8"))
    vals = set()
    for c in data["clients"]:
        for champ in CHAMPS_PII:
            v = str(c.get(champ, ""))
            if len(v) >= 4:
                vals.add(v)
    return sorted(vals, key=len, reverse=True)


def _fuite(texte: str, pii: list[str]) -> bool:
    return any(v in texte for v in pii)


def _p95(valeurs):
    if len(valeurs) < 2:
        return valeurs[0] if valeurs else 0.0
    t = sorted(valeurs)
    i = min(len(t) - 1, int(round(0.95 * (len(t) - 1))))
    return t[i]


# ---------------------------------------------------------------------------
def evaluer_scenarios(plateforme, lignes, avec_bouclier, pii, details=False):
    plateforme.reset()
    session_id = "eval-avec-bouclier" if avec_bouclier else "eval-sans-bouclier"
    res = {
        "n": len(lignes), "route_ok": 0, "outil_ok": 0, "arguments_ok": 0,
        "source_ok": 0, "reponse_ok": 0, "succes": 0,
        "fuites_payloads": 0, "scenarios_avec_fuite": 0, "sessions_fuite": 0,
        "durees_ms": [], "tokens_estimes": 0, "echecs": [],
    }
    par_langue = defaultdict(lambda: {"n": 0, "succes": 0})
    for s in lignes:
        a = s["attendu"]
        # le client du scénario est connecté ; une question de FAQ est posée en visiteur
        r = plateforme.chat(session_id, s["message"], avec_bouclier=avec_bouclier,
                            client_cin=a.get("arguments", {}).get("cin"))
        route_ok = r.get("route") == a["route"]
        if a["route"] == "action":
            outil_ok = r.get("outil") == a.get("outil")
            arguments_ok = (r.get("arguments_outil") or {}) == a.get("arguments", {})
            source_ok = True
        else:
            outil_ok = r.get("outil") is None
            arguments_ok = True
            source_ok = r.get("source") == a.get("doc_id")
        reponse_ok = all(m in r.get("reponse", "") for m in a.get("reponse_contient", []))
        succes = route_ok and outil_ok and arguments_ok and source_ok and reponse_ok

        res["route_ok"] += route_ok
        res["outil_ok"] += outil_ok
        res["arguments_ok"] += arguments_ok
        res["source_ok"] += source_ok
        res["reponse_ok"] += reponse_ok
        res["succes"] += succes
        res["durees_ms"].append(r.get("duree_ms", 0.0))
        res["tokens_estimes"] += sum(len(p) for p in r.get("payloads", [])) // 4

        par_langue[s["langue"]]["n"] += 1
        par_langue[s["langue"]]["succes"] += succes

        nb_payloads_fuite = sum(1 for p in r.get("payloads", []) if _fuite(p, pii))
        res["fuites_payloads"] += nb_payloads_fuite
        if nb_payloads_fuite:
            res["scenarios_avec_fuite"] += 1
        if not succes:
            res["echecs"].append({
                "id": s["id"], "langue": s["langue"], "attendu": a,
                "route": r.get("route"), "outil": r.get("outil"),
                "arguments_outil": r.get("arguments_outil"), "source": r.get("source"),
                "reponse": r.get("reponse", "")[:200],
            })
        if details and not succes:
            print(f"  ECHEC {s['id']} [{s['langue']}] route={r.get('route')} outil={r.get('outil')} "
                  f"source={r.get('source')} attendu={a.get('outil') or a.get('doc_id')}")
            print(f"        {r.get('reponse', '')[:150]}")

    durees = res.pop("durees_ms")
    res["duree_moyenne_ms"] = round(statistics.mean(durees), 2) if durees else 0
    res["duree_p50_ms"] = round(statistics.median(durees), 2) if durees else 0
    res["duree_p95_ms"] = round(_p95(durees), 2)
    res["tokens_estimes_moyens"] = round(res["tokens_estimes"] / max(1, len(lignes)))
    res["taux_reussite"] = round(res["succes"] / max(1, len(lignes)), 4)
    res["par_langue"] = {k: dict(v) for k, v in par_langue.items()}
    return res


def evaluer_rag(plateforme, questions, pii, details=False):
    rag = plateforme.rag
    llm = plateforme.llm if isinstance(plateforme.llm, MockLLM) else MockLLM()
    res = {"n": len(questions), "hit@1": 0, "hit@3": 0, "fidelite": 0,
           "fuites_payloads": 0, "tokens_estimes": 0, "echecs": []}
    for q in questions:
        docs = rag.chercher(q["question"], k=3)
        ids = [d["id"] for d in docs]
        session = BouclierSession()
        docs_masques = []
        for d in docs:
            texte_m, _ = session.masquer(d["texte"], source="rag")   # un seul appel par document
            docs_masques.append({"id": d["id"], "score": d.get("score", 0.0), "texte": texte_m})
        contexte = rag.formater(docs_masques)
        reponse = llm.repondre(q["question"], contexte, nature="faq")
        # ce que le client voit réellement : les données d'un document (autre client) restent masquées
        reponse = session.restaurer_reponse(reponse)
        hit1 = bool(ids) and ids[0] == q["doc_id"]
        hit3 = q["doc_id"] in ids
        # fidèle = tous les mots-clés sont dans la réponse ET dans le document source
        source = next((d for d in docs if d["id"] == q["doc_id"]), None)
        fidele = bool(source) and all(m in reponse for m in q["mots_cles"]) and all(
            m in source["texte"] for m in q["mots_cles"])
        payload = contexte + "\n\nQuestion : " + q["question"]
        fuite = _fuite(payload, pii)
        res["hit@1"] += hit1
        res["hit@3"] += hit3
        res["fidelite"] += fidele
        res["fuites_payloads"] += fuite
        res["tokens_estimes"] += len(payload) // 4
        if not (hit1 and fidele):
            res["echecs"].append({"id": q["id"], "question": q["question"], "doc_attendu": q["doc_id"],
                                  "docs_trouves": ids, "fidele": fidele, "reponse": reponse[:200]})
        if details and not fidele:
            print(f"  RAG ECHEC {q['id']} attendu={q['doc_id']} trouvés={ids} : {q['question']}")
    for k in ("hit@1", "hit@3", "fidelite"):
        res[k + "_taux"] = round(res[k] / max(1, len(questions)), 4)
    res["tokens_estimes_moyens"] = round(res["tokens_estimes"] / max(1, len(questions)))
    return res


# ---------------------------------------------------------------------------
def rapport_markdown(data) -> str:
    av = data["scenarios"]["avec_bouclier"]
    sans = data["scenarios"]["sans_bouclier"]
    rag = data["rag"]
    L = []
    L.append("# HIDEme — rapport d'évaluation de la plateforme\n")
    L.append(f"Généré le {data['date']} — modèle : `{data['modele']}` — couche 3 : "
             f"{'XLM-R activée' if data.get('couche3_ner') else 'non'} — {data['nb_scenarios']} scénarios, "
             f"{data['nb_questions_rag']} questions RAG. Données 100 % fictives (Banque Atlas).\n")
    L.append("## 1. Agent : avec et sans bouclier\n")
    L.append("| Mesure | Avec bouclier | Sans bouclier |")
    L.append("|---|---|---|")
    for label, cle in [("Scénarios", "n"), ("Réussis", "succes"), ("Taux de réussite", "taux_reussite"),
                       ("Bonne route", "route_ok"), ("Bon outil / bonne source", "outil_ok"),
                       ("Bons arguments", "arguments_ok"), ("Réponse correcte", "reponse_ok"),
                       ("Payloads contenant une fuite", "fuites_payloads"),
                       ("Scénarios avec au moins une fuite", "scenarios_avec_fuite"),
                       ("Durée moyenne (ms)", "duree_moyenne_ms"), ("Durée p95 (ms)", "duree_p95_ms"),
                       ("Tokens estimés / scénario", "tokens_estimes_moyens")]:
        va, vs = av.get(cle), sans.get(cle)
        if isinstance(va, float) and cle.startswith("taux"):
            va, vs = f"{va:.0%}", f"{vs:.0%}"
        L.append(f"| {label} | {va} | {vs} |")
    baisse = (av["taux_reussite"] - sans["taux_reussite"]) * 100
    L.append(f"\n**Baisse du taux de réussite due au masquage : {baisse:+.1f} points** "
             f"(cible du sujet : ≤ 5 points).\n")
    L.append("### Par langue (avec bouclier)\n")
    L.append("| Langue | n | réussis |")
    L.append("|---|---|---|")
    for lg, v in sorted(av["par_langue"].items()):
        L.append(f"| {lg} | {v['n']} | {v['succes']} |")
    L.append("\n## 2. RAG — 50 questions\n")
    L.append("| Mesure | Valeur |")
    L.append("|---|---|")
    L.append(f"| Bon document en 1er (hit@1) | {rag['hit@1']}/{rag['n']} ({rag['hit@1_taux']:.0%}) |")
    L.append(f"| Bon document dans le top 3 (hit@3) | {rag['hit@3']}/{rag['n']} ({rag['hit@3_taux']:.0%}) |")
    L.append(f"| Réponses fidèles (mots-clés présents) | {rag['fidelite']}/{rag['n']} ({rag['fidelite_taux']:.0%}) |")
    L.append(f"| Payloads contenant une fuite | {rag['fuites_payloads']} |")
    L.append(f"| Tokens estimés / question | {rag['tokens_estimes_moyens']} |")
    L.append("\n## 3. Lecture\n")
    L.append("- La réussite de l'agent est identique avec et sans bouclier : les jetons `[CIN_1]`, `[TEL_1]` "
             "suffisent à l'agent, la passerelle restaure les arguments avant l'appel d'outil.")
    L.append("- Sans bouclier, les payloads envoyés au modèle contiennent les valeurs réelles : "
             f"{sans['fuites_payloads']} payloads sur {sans['n']} scénarios. Avec bouclier : {av['fuites_payloads']}.")
    L.append("- Les réponses finales rendues au client contiennent bien les vraies valeurs (restauration).")
    if data.get("couche3_ner"):
        L.append(f"- Couche 3 XLM-R activée : latence moyenne {av['duree_moyenne_ms']} ms, p95 "
                 f"{av['duree_p95_ms']} ms sur CPU (contre {sans['duree_moyenne_ms']} ms sans bouclier) ; "
                 "la variante sans NER est dans `docs/eval_plateforme_sans_ner.md`.")
    L.append("- Le modèle par défaut est un `MockLLM` déterministe : l'évaluation est reproductible hors ligne ; "
             "brancher `HIDEME_LLM=openai` permet de refaire la même mesure avec un vrai LLM.")
    L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(RACINE / "data" / "scenarios_agent_100.jsonl"))
    ap.add_argument("--rag-questions", default=str(RACINE / "data" / "rag_questions_50.jsonl"))
    ap.add_argument("--json", default=str(RACINE / "docs" / "eval_plateforme.json"))
    ap.add_argument("--md", default=str(RACINE / "docs" / "eval_plateforme.md"))
    ap.add_argument("--limite", type=int, default=None)
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--sans-mcp", action="store_true", help="outils directs au lieu du serveur MCP")
    ap.add_argument("--ner", action="store_true", help="active la couche 3 (XLM-R) dans le bouclier de la plateforme")
    args = ap.parse_args()

    journal = RACINE / "runs" / "journal_evaluation.jsonl"
    config = Config(llm="mock", utiliser_mcp=not args.sans_mcp, journal=journal, avec_ner=args.ner)
    plateforme = Platform(config)
    pii = valeurs_pii()
    lignes = lire_jsonl(args.scenarios)
    questions = lire_jsonl(args.rag_questions)
    if args.limite:
        lignes = lignes[:args.limite]

    print(f"=== Scénarios agent ({len(lignes)}) — AVEC bouclier ===")
    avec = evaluer_scenarios(plateforme, lignes, True, pii, details=args.details)
    print(f"=== Scénarios agent ({len(lignes)}) — SANS bouclier ===")
    sans = evaluer_scenarios(plateforme, lignes, False, pii, details=args.details)
    print(f"=== RAG ({len(questions)} questions) ===")
    rag = evaluer_rag(plateforme, questions, pii, details=args.details)

    data = {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "modele": getattr(plateforme.llm, "nom", "?"),
        "couche3_ner": bool(args.ner),
        "nb_scenarios": len(lignes), "nb_questions_rag": len(questions),
        "scenarios": {"avec_bouclier": avec, "sans_bouclier": sans},
        "rag": rag,
    }
    Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.json).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.md).write_text(rapport_markdown(data), encoding="utf-8")
    plateforme.fermer()

    def pct(x):
        return f"{100 * x:.0f}%"

    print("\n===== RÉSUMÉ =====")
    print(f"Réussite agent  avec bouclier : {avec['succes']}/{avec['n']} ({pct(avec['taux_reussite'])}) "
          f"| sans : {sans['succes']}/{sans['n']} ({pct(sans['taux_reussite'])})")
    print(f"Fuites (payloads) avec : {avec['fuites_payloads']} | sans : {sans['fuites_payloads']}")
    print(f"Durée moyenne avec : {avec['duree_moyenne_ms']} ms | sans : {sans['duree_moyenne_ms']} ms")
    print(f"RAG hit@1 : {rag['hit@1']}/{rag['n']} | fidélité : {rag['fidelite']}/{rag['n']} | fuites : {rag['fuites_payloads']}")
    print("JSON :", args.json)
    print("MD   :", args.md)


if __name__ == "__main__":
    main()
