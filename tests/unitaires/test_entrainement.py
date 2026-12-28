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


def test_une_seule_liste_de_mots_ordinaires():
    """Depuis la version 3.9 le bouclier se sert des mêmes mots que les données d'entraînement : une seule liste, dans
    hideme/detecteurs/, et l'ancien module `mots_courants` y renvoie."""
    import mots_courants
    from hideme.detecteurs import mots_courants as source
    assert mots_courants.TOUS is source.TOUS and mots_courants.DARIJA is source.DARIJA
    assert mots_courants.verbe is source.verbe and mots_courants.phrase is source.phrase


def test_verbe_fabrique():
    from hideme.detecteurs import mots_courants as source
    for mot in ("kat3tini", "mchit", "bdelt", "sowelt", "fhemt", "nsit", "bghiti", "9rina", "ntsabtou"):
        assert source.verbe_fabrique(mot), mot
    for mot in ("tarkane", "yufitran", "khawla", "othmane", "taji", "amal", "bennani"):
        assert not source.verbe_fabrique(mot), mot
    rng = random.Random(4)
    colles = [v for v in (source.verbe(rng) for _ in range(500)) if " " not in v]
    assert sum(source.verbe_fabrique(v) for v in colles) > 0.9 * len(colles)   # ce que le générateur fabrique, la règle le reconnaît
