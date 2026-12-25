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
