"""Mémoire à durée limitée, limite de débit, compteurs."""
import time

from hideme.magasin import Compteurs, LimiteDebit, Magasin


def test_magasin_duree_de_vie():
    m = Magasin(duree_s=0.05)
    m.ecrire("a", 1)
    assert m.lire("a") == 1 and len(m) == 1
    time.sleep(0.08)
    assert m.lire("a") is None and len(m) == 0


def test_magasin_taille_maximale():
    m = Magasin(taille_max=2)
    for i, k in enumerate("abc"):
        m.ecrire(k, i)
        time.sleep(0.002)
    assert m.lire("a") is None and m.lire("b") == 1 and m.lire("c") == 2


def test_limite_de_debit():
    l = LimiteDebit(par_minute=2)
    assert [l.permettre("x") == 0 for _ in range(3)] == [True, True, False]
    assert l.permettre("y") == 0                 # un autre appelant n'est pas gêné
    assert LimiteDebit(0).permettre("x") == 0    # 0 = pas de limite


def test_compteurs_sans_donnee_personnelle():
    c = Compteurs()
    c.compter("/masquer", ms=12, entites=["NOM", "NOM", "CIN"])
    c.refuser("cle")
    r = c.resume()
    assert r["donnees_masquees"] == {"NOM": 2, "CIN": 1} and r["total_masque"] == 3
    assert r["refus"] == {"cle": 1} and r["latence"]["/masquer"]["mediane_ms"] == 12
