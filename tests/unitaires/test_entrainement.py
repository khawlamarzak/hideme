"""Les données d'entraînement du modèle de noms : bien étiquetées, et sans aucun nom des jeux de test."""

import random
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "entrainement"))
import generer_donnees as g  # noqa: E402
from hideme.detecteurs import listes  # noqa: E402


def _exemples(n=1500, graine=5):
    rng = random.Random(graine)
    tirage = g.Noms(rng, g.noms_des_jeux_de_test(), g.vocabulaire_des_gabarits())
    return [g.exemple(rng, tirage) for _ in range(n)]


def test_etiquettes_bien_placees():
    for e in _exemples():
        fin_precedente = 0
        for debut, fin, type_ in sorted(e["spans"]):
            assert type_ in ("PER", "LOC", "ORG", "DATE")
            assert fin_precedente <= debut < fin <= len(e["texte"]), e
            valeur = e["texte"][debut:fin]
            assert valeur == valeur.strip() and valeur, e      # ni espace au bord, ni zone vide
            fin_precedente = fin
        assert "{" not in e["texte"] and "|" not in e["texte"], e["texte"]   # aucun gabarit mal rempli


def test_aucun_nom_des_jeux_de_test():
    """Sinon la mesure serait fausse : le modèle aurait vu les réponses."""
    interdits = g.noms_des_jeux_de_test()
    assert {"tarkane", "belghoz", "ouissal"} <= interdits       # le jeu « noms sans indice » est bien lu
    for e in _exemples(3000):
        for debut, fin, type_ in e["spans"]:
            if type_ == "PER":
                for mot in e["texte"][debut:fin].split():
                    assert listes.norm(mot) not in interdits, (mot, e["texte"])


def test_assez_de_messages_sans_nom():
    """Sans eux, le modèle verrait des noms partout (« ana deja », « merci bzaf »)."""
    lot = _exemples()
    sans = sum(not any(s[2] == "PER" for s in e["spans"]) for e in lot) / len(lot)
    assert 0.3 <= sans <= 0.55, sans
    assert len(g.GABARITS) >= 200 and len(g.GABARITS_SANS_NOM) >= 60


def test_les_noms_changent():
    """Le modèle ne doit pas pouvoir apprendre une liste : presque chaque nom est différent."""
    noms = [e["texte"][d:f].lower() for e in _exemples() for d, f, t in e["spans"] if t == "PER"]
    assert len(set(noms)) > 0.85 * len(noms)


def test_mots_ordinaires_jamais_etiquetes():
    """Le défaut du premier essai : « tsar9at », « ila » pris pour des noms. Les mots ordinaires doivent être nombreux,
    variés, et ne jamais porter l'étiquette d'un nom."""
    import mots_courants
    rng = random.Random(2)
    verbes = {mots_courants.verbe(rng) for _ in range(3000)}
    assert len(verbes) > 1500                                   # les verbes de darija sont fabriqués, pas listés
    for _ in range(300):
        assert mots_courants.phrase(rng, rng.choice(["darija", "fr", "ar", "mixte"])).strip()
    seuls = [e for e in _exemples() if not e["spans"]]
    assert any(e["texte"].lower().startswith(("ana ", "c ", "hna ", "je suis ")) for e in seuls)   # à la place d'un nom
