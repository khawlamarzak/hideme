"""Les règles propres au modèle entraîné sur place (couche 3). Elles se testent sans charger de modèle."""

from hideme.detecteurs import ner


def test_modele_entraine_reconnu_a_son_fichier(tmp_path):
    assert not ner.entraine_sur_place("Davlan/xlm-roberta-base-ner-hrl")
    assert not ner.entraine_sur_place(tmp_path)
    (tmp_path / "entrainement.json").write_text("{}")
    assert ner.entraine_sur_place(tmp_path)


def test_un_fragment_de_mot_n_est_pas_un_nom():
    """« lcarte dyali tsar9at » : le modèle n'étiquetait que le « t ». Un vrai nom est étiqueté en entier."""
    t = "lcarte dyali tsar9at."
    assert ner._fragment_de_mot(t, 13, 14)                       # « t » sur « tsar9at »
    assert not ner._fragment_de_mot(t, 13, 20)                   # le mot entier
    t = "bghit nsift l tarkane belghoz"
    assert not ner._fragment_de_mot(t, t.index("tarkane"), len(t))
    assert not ner._fragment_de_mot(t, t.index("tarkane"), t.index("tarkane") + 5)   # plus de la moitié du mot


def test_apres_un_possessif_d_objet():
    """Après « <objet> dyali », le mot décrit l'objet. Après « <personne> dyali », un nom reste possible."""
    def apres(texte, mot):
        return ner._apres_possessif_d_objet(texte, texte.index(mot))

    for texte, mot in (("lcarte dyali tsar9at lbare7", "tsar9at"), ("lcompte dyali khawi", "khawi"),
                       ("Lcheque 8143455 dyali trefuza", "trefuza"), ("telephone dyalha da3", "da3"),
                       ("الكارط ديالي تسرقات", "تسرقات")):
        assert apres(texte, mot), texte
    for texte, mot in (("khoya dyali ouissal sift liya", "ouissal"), ("lconseiller dyali tarkane gal liya", "tarkane"),
                       ("mama dyali kelthoum bghat compte", "kelthoum"), ("bghit nsift 500 dh l tarkane", "tarkane"),
                       ("lcompte dyal tarkane", "tarkane"), ("dyali tarkane", "tarkane")):
        assert not apres(texte, mot), texte


# ---------------------------------------------------------------------------
# Version 3.9 : un mot ordinaire n'est pas un nom sur la seule parole d'un modèle
# ---------------------------------------------------------------------------
def _modele(origine, vu=None, vu_copie=None, sur_place=False):
    """Un DetecteurNER sans modèle. Il « étiquette » comme personne les morceaux donnés, avec leur score : `vu` sur le
    texte d'origine, `vu_copie` sur la copie à casse ciblée. Les morceaux et les scores des tests sont ceux que les
    vrais modèles ont rendus le 27 décembre 2026."""
    import threading
    d = ner.DetecteurNER.__new__(ner.DetecteurNER)
    d.modele, d.backend, d.adresses, d.casse = "faux", "transformers", False, False
    d.sur_place, d.casse_ciblee, d.seuil = sur_place, not sur_place, (0.8 if sur_place else 0.3)
    d._verrou = threading.Lock()

    def bruts(texte):
        quoi = (vu or {}) if texte == origine else (vu_copie or {})
        return [(texte.lower().index(m.lower()), texte.lower().index(m.lower()) + len(m), "PER", s) for m, s in quoi.items()]
    d._bruts_decoupes = bruts
    return d


def _masque(texte, **kw):
    from hideme import bouclier
    return bouclier.masquer(texte, [_modele(texte, **kw)])[0]


def test_un_mot_ordinaire_vu_par_un_modele_reste_lisible():
    """Les quatre mots signalés le 27 décembre 2026 et leur famille. Avant : `[NOM_1]` à la place de chacun."""
    t = "ana deja 3ndi compte 3ndkom, bghit ghir carte jdida"
    assert _masque(t, vu_copie={"ana deja": 0.923}) == t                 # XLM-R, sur la copie « ana Deja 3ndi… »
    t = "chokran 3la lmosa3ada, tahiyati"
    assert _masque(t, vu_copie={"tahiyati": 0.903}) == t
    t = "ana talib, wach kayn chi compte bla frais ?"
    assert _masque(t, vu_copie={"talib": 0.985}) == t
    t = "خويا ماسين صيفط ليا الفلوس وما وصلوش"
    m = _masque(t, vu={"ل": 0.581, "وش": 0.501})                         # XLM-R : un morceau de « ليا », un de « وصلوش »
    assert "ليا" in m and "وصلوش" in m
    t = "Ana bdelt dar, nouvelle adresse dyali résidence Al Amal"
    assert "Ana bdelt dar" in _masque(t, vu={"Ana bdelt": 0.918}, vu_copie={"Ana bdelt": 0.984})
    t = "cnss dyali 152 427 868 ila bghito, ma3ndich l num client hna."
    assert "ila bghito" in _masque(t, vu={"ila bghito": 0.969}, sur_place=True)   # le modèle entraîné sur place
    t = "La carte a été avalée par le Guichet de Hay Mohammadi"
    assert "le Guichet" in _masque(t, vu={"Guichet": 0.597})             # nom commun après son article


def test_un_nom_inconnu_a_la_meme_place_reste_masque():
    """Le garde-fou : la règle ne regarde que le vocabulaire. Un mot qu'elle ne connaît pas reste un nom."""
    assert _masque("ana yufitran", vu_copie={"ana yufitran": 0.99}) == "ana [NOM_1]"
    assert _masque("c tarkane", vu_copie={"tarkane": 0.97}) == "c [NOM_1]"
    assert _masque("chokran 3la lmosa3ada, tarkane", vu_copie={"tarkane": 0.9}) == "chokran 3la lmosa3ada, [NOM_1]"
    assert _masque("خويا ماسين صيفط ليا الفلوس", vu={"ماسين": 0.987}) == "خويا [NOM_1] صيفط ليا الفلوس"
    # un mot ordinaire à côté d'un nom ne sauve pas le nom
    assert "karim" not in _masque("merci, karim deja", vu={"karim deja": 0.9})


def test_un_mot_ordinaire_qui_est_aussi_un_nom_reste_masque():
    """Dans le doute, masquer : prénom connu des listes, mot à double sens, majuscule choisie par le client."""
    assert _masque("ana ghali", vu_copie={"ana ghali": 0.95}) == "ana [NOM_1]"            # cher, et Ghali
    assert _masque("merci, salah", vu_copie={"salah": 0.9}) == "merci, [NOM_1]"            # sala + h, et Salah
    assert _masque("le dossier est chez Content", vu={"Content": 0.9}) == "le dossier est chez [NOM_1]"
    assert _masque("merci. signé FELLAH", vu={"FELLAH": 0.9}) == "merci. signé [NOM_1]"    # majuscules au milieu


def test_apres_un_mot_de_possession():
    """« 3andi amal » : j'ai espoir. Rendu par le modèle entraîné le 27 décembre 2026 : « amal » à 0,999."""
    t = "3andi amal f service dyalkom, mn fdlkom chofo liya lcheque 4471120 3lach rj3 impayé"
    assert "3andi amal f service" in _masque(t, vu={"amal": 0.999}, sur_place=True)
    t = "3andi mouchkila f service dyalkom"
    assert _masque(t, vu={"mouchkila": 0.998}, sur_place=True) == t
    assert _masque("عندي أمل فهاد البنك", vu={"أمل": 0.99}, sur_place=True) == "عندي أمل فهاد البنك"
    assert _masque("ma3ndich amal", vu={"amal": 0.99}) == "ma3ndich amal"
    # une personne : on dit qui elle est avant son nom, ou on met une majuscule
    assert _masque("3andi khoya karim f dar", vu={"karim": 0.99}, sur_place=True) == "3andi khoya [NOM_1] f dar"
    assert _masque("3andi Amal f dar", vu={"Amal": 0.99}, sur_place=True) == "3andi [NOM_1] f dar"
    assert not ner._apres_possession("lcompte dyal amal", 13, 17)
    assert ner._apres_possession("j'ai espoir", 5, 11) and ner._apres_possession("nous avons confiance", 11, 20)
