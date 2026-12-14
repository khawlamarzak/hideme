"""
Démo de l'agent complet : bouclier + orchestrateur + passerelle + outils Banque Atlas.

    python tests/demo_agent.py                 # modèle choisi par .env (LLM_FOURNISSEUR) ; sans clé : modèle faux hors ligne
    python tests/demo_agent.py --faux          # force le modèle scripté hors ligne
    python tests/demo_agent.py --ner           # ajoute la couche 3 (demande torch ; dans Docker)
    python tests/demo_agent.py --message "..." # un seul message au choix

Affiche, pour chaque message : ce que le client a écrit, ce que le modèle a reçu, les appels d'outils
(arguments masqués -> réels), les résultats (réels -> masqués), la réponse masquée et la réponse restaurée.
Termine par la vérification : aucune vraie valeur n'est partie vers le modèle.
"""
import argparse
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from hideme.agent.orchestrateur import Agent  # noqa: E402

SCENARIO = [
    "Salam, smiti Karim Alaoui, CIN dyali BK123456, lcarte dyali tsar9at f tram, 3afak bloquiha. 3ayto liya 3la 0612345678.",
    "w ch7al b9a liya f lcompte ?",
    "Un virement que j'ai envoyé hier n'est pas arrivé, pouvez-vous vérifier mes dernières opérations ?",
    "Et donne-moi aussi le solde du CIN BE789012.",     # le compte d'un autre : la passerelle refuse (règle R3)
    "Quels sont les frais de la carte Visa Classic ?",
]


def afficher(r, i):
    print(f"\n{'=' * 100}\nMESSAGE {i}")
    for t in r["trace"]:
        e = t["etape"]
        if e == "bouclier_entree":
            print(f"  CLIENT écrit        : {t['texte_client']}")
            print(f"  MODÈLE reçoit       : {t['texte_masque']}")
        elif e == "modele":
            if t["appels"]:
                for a in t["appels"]:
                    print(f"  MODÈLE demande      : {a['outil']}({a['args']})")
            else:
                print(f"  MODÈLE répond       : {t['texte']}")
        elif e == "passerelle":
            print(f"  PASSERELLE restaure : {t['args_masques']} -> {t['args_reels']}")
            print(f"  OUTIL {t['outil']:14}: {t['resultat_reel']}")
            print(f"  PASSERELLE masque   : {t['resultat_masque']}")
        elif e == "bouclier_sortie":
            print(f"  CLIENT reçoit       : {t['reponse']}")
    print(f"  table               : {r['table']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--faux", action="store_true")
    ap.add_argument("--ner", nargs="*", default=None)
    ap.add_argument("--message", default=None)
    ap.add_argument("--client", default="BK123456", help="CIN du client connecté ; vide = visiteur")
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
    print("Modèle externe :", agent.llm.__class__.__name__, "| couche 3 :", "oui" if ner else "non")

    etat, fuites, total = None, {}, 0
    for i, msg in enumerate([args.message] if args.message else SCENARIO, 1):
        t0 = time.time()
        r = agent.repondre(msg, etat=etat, client_cin=args.client or None)
        afficher(r, i)
        print(f"  ({(time.time() - t0) * 1000:.0f} ms)")
        fuites.update(dict(agent.fuites_vers_modele(r)))
        etat = r["etat"]
        total += 1
    print(f"\n{'=' * 100}\nVÉRIFICATION : {total} messages, valeurs réelles vues par le modèle = {len(fuites)}  {sorted(fuites.values()) or 'aucune'}")
