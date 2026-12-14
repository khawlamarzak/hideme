"""Deux défauts relevés dans la conversation du 13 décembre 2026, côté détection."""
from hideme import bouclier
from hideme.detecteurs import noms


def test_une_adresse_s_arrete_avant_les_deux_points_et_sur_un_mot_entier():
    """Avant : « 45 boulevard Bir Anzarane : responsable Mme Salma Id » partait en une seule adresse, et le modèle
    recevait « [ADRESSE_1]rissi »."""
    texte = "Agence Maarif, 45 boulevard Bir Anzarane : responsable Mme Salma Idrissi, téléphone 0522 98 76 54."
    masque, table = bouclier.masquer(texte, None, filet=True)
    assert masque == "Agence Maarif, [ADRESSE_1] : responsable Mme [NOM_1], téléphone [TEL_1]."
    assert table["[ADRESSE_1]"] == "45 boulevard Bir Anzarane" and table["[NOM_1]"] == "Salma Idrissi"


def test_une_adresse_ne_mange_pas_la_suite_de_la_phrase():
    masque, table = bouclier.masquer("j'habite 45 boulevard Bir Anzarane merci de noter mon adresse", None)
    assert table["[ADRESSE_1]"] == "45 boulevard Bir Anzarane" and masque.endswith("merci de noter mon adresse")
    masque, table = bouclier.masquer("adresse : 7 rue de la Liberté Casablanca tel 0612345678", None)
    assert table["[ADRESSE_1]"] == "7 rue de la Liberté Casablanca" and "[TEL_1]" in masque


def _ner(texte, valeur):
    d = texte.index(valeur)
    return [x["valeur"] for x in noms.post_traiter(texte, [{"type": "NOM", "debut": d, "fin": d + len(valeur), "valeur": valeur, "score": 0.4}], [])]


def test_un_morceau_de_lieu_connu_n_est_pas_une_personne():
    assert _ner("Agence Sidi Maarouf, ouverte de 8 h 15 à 16 h", "Maarouf") == []
    assert _ner("l'agence de Ain Sebaa est fermée", "Sebaa") == []


def test_mais_un_nom_reste_un_nom():
    assert _ner("boulevard Moulay Youssef, Casablanca", "Youssef") == ["Moulay Youssef"]     # aussi un prénom : on masque
    assert _ner("hna maarouf, bghit nsowel", "maarouf") == ["maarouf"]                         # pas dans un lieu
    assert _ner("smiti Tijani Maarouf", "Maarouf") == ["Tijani Maarouf"]
