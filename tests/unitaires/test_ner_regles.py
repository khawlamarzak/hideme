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


def test_un_nom_qui_est_aussi_un_lieu_reste_un_nom_quand_on_parle_d_une_personne():
    """« khti tilila » : Tilila est un quartier d'Agadir et un prénom. Avant le 28 décembre 2026, le nom sortait en clair
    alors que deux modèles le voyaient (0,99) : la règle « un lieu seul n'est pas une personne » l'écartait."""
    t = "khti tilila ma wslatch liha lcarte"
    assert _masque(t, vu={"tilila": 0.997}, sur_place=True) == "khti [NOM_1] ma wslatch liha lcarte"   # un proche avant
    t = "allo, tilila kat3eyyet 3la 9bel lcarte"
    assert _masque(t, vu={"tilila": 0.95}, sur_place=True) == "allo, [NOM_1] kat3eyyet 3la 9bel lcarte"   # elle parle après
    t = "berkane m3akom, wach lcarte wjdat ?"
    assert _masque(t, vu={"berkane": 0.95}, sur_place=True) == "[NOM_1] m3akom, wach lcarte wjdat ?"
    t = "ana tilila"
    assert _masque(t, vu={"tilila": 0.95}, sur_place=True) == "ana [NOM_1]"                              # elle se présente
    t = "m3ak souissi"
    assert _masque(t, vu={"souissi": 0.95}, sur_place=True) == "m3ak [NOM_1]"


def test_un_lieu_seul_reste_lisible():
    """La règle du projet ne change pas : une ville ou un quartier seul n'est pas une donnée personnelle."""
    for t, mot in (("wach kayn chi guichet f tilila ?", "tilila"), ("lagence dyal berkane msdouda", "berkane"),
                   ("souissi b3ida 3liya, kayn chi agence 9riba ?", "souissi"), ("lagence li f sidi maarouf msdouda", "maarouf"),
                   ("ana casa daba, wach n9der nakhod lcarte mn hna ?", "casa")):   # « je suis à Casa », pas « je m'appelle Casa »
        assert _masque(t, vu={mot: 0.95}, sur_place=True) == t, t
        assert _masque(t, vu_copie={mot: 0.95}) == t, t


def test_un_mot_ordinaire_n_est_pas_absorbe_dans_un_nom():
    """Un nom trouvé à moitié est complété par le mot voisin (noms.etendre). Avant le 28 décembre 2026, ce voisin pouvait
    être un verbe : « tarkane kay3eyyet » partait en un seul `[NOM_1]`, et le modèle externe perdait le verbe."""
    t = "tarkane kay3eyyet, lcarte ma khdamach"
    assert _masque(t, vu={"tarkane": 0.95}, sur_place=True) == "[NOM_1] kay3eyyet, lcarte ma khdamach"
    t = "khoya ahmed mrid w ma y9derch yji"
    assert _masque(t, vu={"ahmed": 0.95}, sur_place=True) == "khoya [NOM_1] mrid w ma y9derch yji"
    t = "j'ai encaissé un chèque de laila ilafzrarti hier"
    assert _masque(t, vu={"laila ilafzrarti": 0.99}, sur_place=True) == "j'ai encaissé un chèque de [NOM_1] hier"
    # Le nom de famille, lui, est toujours repris : inconnu, ou mot ordinaire qui est aussi un nom, ou écrit avec une majuscule.
    assert _masque("chokran. othmane zerhdoud", vu={"othmane": 0.95}, sur_place=True) == "chokran. [NOM_1]"
    assert _masque("merci, karim ghali.", vu={"karim": 0.95}, sur_place=True) == "merci, [NOM_1]."
    assert _masque("Bonjour, ici Karim Deja client", vu={"Karim": 0.95}) == "Bonjour, ici [NOM_1] client"



# ---------------------------------------------------------------------------
# Version 3.10 : deux modèles entraînés sur place, en union
# ---------------------------------------------------------------------------
def test_deux_modeles_entraines_ne_ratent_pas_les_memes_noms():
    """Scores réels du 28 décembre 2026. Le premier modèle (messages longs) voit « lkhomsi » à 0,995 ; le second
    (avec les présentations très courtes) ne le voit pas. Le second voit « dassine » à 0,9995 dans un message de trois
    mots ; le premier n'en voit qu'un morceau, « ine », à 0,61. Ensemble, les deux noms sont masqués."""
    from hideme import bouclier
    t = "lpuce msjla 3la lkhomsi machi 3liya, kifach nbdelha ?"
    premier, second = _modele(t, vu={"lkhomsi": 0.995}, sur_place=True), _modele(t, sur_place=True)
    assert bouclier.masquer(t, [second])[0] == t
    assert bouclier.masquer(t, [premier, second])[0] == "lpuce msjla 3la [NOM_1] machi 3liya, kifach nbdelha ?"
    t = "slm, ana dassine"
    premier, second = _modele(t, vu={"ine": 0.614}, sur_place=True), _modele(t, vu={"dassine": 0.9995}, sur_place=True)
    assert bouclier.masquer(t, [premier])[0] == t
    assert bouclier.masquer(t, [premier, second])[0] == "slm, ana [NOM_1]"


def test_ce_que_le_second_modele_trouve_dans_un_message_tres_court():
    """Des présentations du jeu « présentations courtes » que la v3.9 laissait en clair, avec le score réel du second
    modèle. Une ville écrite seule reste lisible, même quand il en est sûr : c'est la règle du projet."""
    for texte, vu, attendu in (
            ("damya m3ak", {"damya": 0.9492}, "[NOM_1] m3ak"),
            ("hadi ourdia", {"ourdia": 0.9996}, "hadi [NOM_1]"),
            ("lah y3tik sa7a, tanirt", {"tanirt": 0.9785}, "lah y3tik sa7a, [NOM_1]"),
            ("je suis zrikem", {"zrikem": 0.9996}, "je suis [NOM_1]"),
            ("داسين معاكم", {"داسين": 0.9996}, "[NOM_1] معاكم"),
            ("ana tilila", {"tilila": 0.9993}, "ana [NOM_1]")):
        assert _masque(texte, vu=vu, sur_place=True) == attendu, texte
    assert _masque("ana berkane", vu={"berkane": 0.99}, sur_place=True) == "ana berkane"


def test_une_forme_de_verbe_vue_par_le_second_modele_reste_lisible():
    """Message du jeu manuel. Le second modèle y voyait un nom de trois mots, « nefhem 3lach zado », à 0,85 : le modèle
    externe ne lisait plus la demande. Ce sont trois mots ordinaires (mots_courants.verbe_fabrique)."""
    t = "La facture dyal téléphone had chhar tal3a bzaf, numéro dyali 0612345678, bghit nefhem 3lach zado liya les frais."
    assert "bghit nefhem 3lach zado liya les frais." in _masque(t, vu={"nefhem 3lach zado": 0.8539}, sur_place=True)
    # le garde-fou ne bouge pas : un mot inconnu à la même place reste un nom
    t = "numéro dyali 0612345678, bghit yufitran 3lach zado liya"
    assert "yufitran" not in _masque(t, vu={"yufitran 3lach zado": 0.85}, sur_place=True)
