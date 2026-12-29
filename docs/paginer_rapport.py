# -*- coding: utf-8 -*-
"""Relève, dans le PDF du rapport, la page de chaque titre, figure et tableau.

    python docs/paginer_rapport.py docs/RAPPORT_FINAL_HIDEme.pdf

Le besoin : python-docx ne sait pas à quelle page tombe un titre. C'est le logiciel de mise en page
(Word, LibreOffice) qui le décide. On convertit donc le rapport en PDF, on lit ici les pages, et on
les écrit dans docs/rapport_pages.json. Le générateur (docs/generer_rapport_final.py) les reprend
dans la table des matières et dans les listes.

Comment : `pdftotext` (poppler) donne le texte page par page. Le numéro d'une page est celui de son
pied de page (« PFA 2026–2027 · HIDEme · page N ») : les pages liminaires n'en ont pas et sont
ignorées, ce qui évite de prendre la table des matières pour le chapitre lui-même. Un titre est
cherché en début de ligne, une figure et un tableau par leur légende (« Figure 3 : », « Tableau 12 : »).

Le script s'arrête avec une erreur si un titre, une figure ou un tableau du registre est introuvable.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
REGISTRE = RACINE / "runs" / "rapport_registry.json"
SORTIE = RACINE / "docs" / "rapport_pages.json"
RE_PIED = re.compile(r"PFA 2026.2027 · HIDEme · page\s+(\d+)")


def _propre(texte):
    """Espaces insécables et multiples ramenés à un espace : le PDF n'écrit pas toujours les mêmes."""
    return re.sub(r"\s+", " ", texte.replace("\u00a0", " ").replace("\u202f", " ")).strip()


def pages_du_pdf(pdf):
    """[(numéro imprimé, lignes de la page)] pour les seules pages qui portent le pied du rapport."""
    brut = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, check=True).stdout
    pages = []
    for page in brut.decode("utf-8", errors="replace").split("\f"):
        pied = RE_PIED.search(page)
        if pied:
            pages.append((int(pied.group(1)), [_propre(ligne) for ligne in page.splitlines()]))
    return pages


def premiere_page(pages, debut):
    """La première page où une ligne commence par `debut`."""
    debut = _propre(debut)
    for numero, lignes in pages:
        if any(ligne.startswith(debut) for ligne in lignes):
            return numero
    return None


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    registre = json.loads(REGISTRE.read_text(encoding="utf-8"))
    pages = pages_du_pdf(sys.argv[1])
    if not pages:
        sys.exit("Aucune page ne porte le pied de page du rapport : est-ce le bon PDF ?")

    # Un titre long peut être coupé sur deux lignes dans le PDF : ses 45 premiers caractères suffisent.
    resultat = {
        "headings": {titre: premiere_page(pages, titre[:45]) for titre in registre["headings"]},
        "figures": {f["label"]: premiere_page(pages, f["label"] + " :") for f in registre["figures"]},
        "tables": {t["label"]: premiere_page(pages, t["label"] + " :") for t in registre["tables"]},
    }
    manquants = [cle for groupe in resultat.values() for cle, page in groupe.items() if page is None]
    if manquants:
        sys.exit("Introuvables dans le PDF : " + ", ".join(manquants))

    SORTIE.write_text(json.dumps(resultat, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{SORTIE.relative_to(RACINE)} : {len(resultat['headings'])} titres, {len(resultat['figures'])} figures, "
          f"{len(resultat['tables'])} tableaux, {pages[-1][0]} pages numérotées")


if __name__ == "__main__":
    main()
