"""Couche 1 : formats fixes, clés de contrôle, mots de contexte, secrets, filet."""
import pytest

from hideme.detecteurs import regles


def types(texte, filet=False):
    d = regles.detecter(texte)
    if filet:
        d += regles.filet(texte, [(e["debut"], e["fin"]) for e in d])
    return sorted((e["type"], e["valeur"]) for e in d)


# -- clés de contrôle -----------------------------------------------------------------------------

def test_cle_rib():
    assert regles.cle_rib_ok("007810000012345678901255")
    assert not regles.cle_rib_ok("007810000012345678901256")
    assert not regles.cle_rib_ok("0078100000123456789012")


def test_cle_iban():
    assert regles.iban_ok("MA64 0115 1900 0001 2050 0053 4921")
    assert not regles.iban_ok("MA65 0115 1900 0001 2050 0053 4921")
    assert not regles.iban_ok("FR7630006000011234567890189")


def test_luhn():
    assert regles.luhn_ok("4111111111111111")
    assert not regles.luhn_ok("4111111111111112")


# -- un cas par type ------------------------------------------------------------------------------

@pytest.mark.parametrize("texte, attendu", [
    ("mon cin est BK123456", ("CIN", "BK123456")),
    ("cin: bk 123456", ("CIN", "bk 123456")),
    ("رقم البطاقة الوطنية BK123456", ("CIN", "BK123456")),
    ("c kamilia avec id   BK123456 bnt asfi", ("CIN", "BK123456")),                       # « id » annonce un CIN
    ("mon identifiant : bk123456", ("CIN", "bk123456")),
    ("lbita9a dyali J456789", ("CIN", "J456789")),
    ("née à Fès le 12/03/1990", ("DATE", "12/03/1990")),                                 # le lieu entre « née » et « le »
    ("appelle moi sur 06-12-34-56-78", ("TEL", "06-12-34-56-78")),
    ("Mon numéro: +212 6 12 34 56 78", ("TEL", "+212 6 12 34 56 78")),
    ("mon whatsapp 212612345678", ("TEL", "212612345678")),
    ("رقم هاتفي ٠٦١٢٣٤٥٦٧٨", ("TEL", "٠٦١٢٣٤٥٦٧٨")),
    ("appelez moi au +33 6 12 34 56 78", ("TEL", "+33 6 12 34 56 78")),
    ("ou bien sur mon numero 6 12 34 56 78", ("TEL", "6 12 34 56 78")),
    ("email: karim.alaoui@gmail.com", ("EMAIL", "karim.alaoui@gmail.com")),
    ("Je suis né le 12/03/1990", ("DATE", "12/03/1990")),
    ("ma carte 4111 1111 1111 1111 est bloquée", ("CARTE", "4111 1111 1111 1111")),
    ("ma carte 4111111111111112 ne marche pas", ("CARTE", "4111111111111112")),          # faute de frappe : clé fausse
    ("rib dyali 007810000012345678901255", ("RIB", "007810000012345678901255")),
    ("IBAN MA64 0115 1900 0001 2050 0053 4921", ("IBAN", "MA64 0115 1900 0001 2050 0053 4921")),
    ("numéro cnss 123456789", ("CNSS", "123456789")),
    ("Mon passeport est AB1234567", ("PASSEPORT", "AB1234567")),
    ("mon code PIN 4821", ("SECRET", "4821")),
    ("le code sms que j'ai reçu est 458921", ("SECRET", "458921")),
    ("cvv 123", ("SECRET", "123")),
    ("lcode dyal lcarte 9911", ("SECRET", "9911")),
    ("mot de passe: Azerty123!", ("SECRET", "Azerty123!")),
    ("mon mdp est soleil2024", ("SECRET", "soleil2024")),
])
def test_detecte(texte, attendu):
    assert attendu in types(texte)


# -- ce qui doit rester lisible -------------------------------------------------------------------

@pytest.mark.parametrize("texte", [
    "le montant est de 12345678 DH sur le compte",
    "la réf de commande 1234567890",
    "code agence 812",
    "j'ai oublié mon mot de passe svp",
    "mot de passe oublié",
    "le mot de passe doit contenir 8 caractères",
    "rdv le 12/03/2027 à 10 h",
    "AB98765 est ma référence de commande",
    "0612 est le début",
    "agence Sidi Maarouf, commande AB98765",          # « id » dans « sidi » n'annonce pas un CIN
    "paiement rapide et valide, facture AB98765",
    "l'année à venir, le 12/03/2027",                  # « née à » dans « année à » n'annonce pas une naissance
])
def test_reste_lisible(texte):
    assert types(texte) == []


def test_un_telephone_n_est_pas_une_carte():
    """« 00212653783830 » a 14 chiffres et le mot « carte » est dans la phrase : c'est quand même un téléphone."""
    assert ("TEL", "00212653783830") in types("ma carte est bloquée, appelez le 00212653783830")


def test_iban_ne_devient_pas_rib():
    assert [t for t, _ in types("IBAN MA64 0115 1900 0001 2050 0053 4921")] == ["IBAN"]


# -- filet de sécurité ----------------------------------------------------------------------------

def test_filet_masque_les_longs_numeros():
    t = "réf 202610268084, contrat CT805009788, chèque 8143455"
    assert [x for x, _ in types(t, filet=True)] == ["NUMERO"] * 3


@pytest.mark.parametrize("texte", [
    "opération du 2026-12-10",
    "montant 1 250 000 DH",
    "solde 14250.75 DH",
    "code agence 812, 3 essais",
    "né le 12.03.1990",
])
def test_filet_laisse_dates_et_montants(texte):
    assert not any(t == "NUMERO" for t, _ in types(texte, filet=True))


@pytest.mark.parametrize("texte, valeur", [
    ("ana BK123456 w bghit nchouf solde", "BK123456"),      # aucun mot d'annonce
    ("numéro national : j456789", "j456789"),               # un mot que la couche 1 ne connaît pas
    ("raqm dyali BK-123456", "BK-123456"),
    ("AB98765 est ma référence de commande", "AB98765"),    # une référence de trop plutôt qu'un identifiant en clair
])
def test_filet_prend_la_forme_d_un_cin_sans_contexte(texte, valeur):
    assert types(texte) == []
    assert types(texte, filet=True) == [("NUMERO", valeur)]


@pytest.mark.parametrize("texte", [
    "virement de 15000 dh vers le 25000",     # « de 15000 » : la forme espacée n'est pas prise
    "dh15000 reçus",
    "vol AT1234, porte B12",
    "le T4 de 2026",
])
def test_filet_forme_cin_reste_etroite(texte):
    assert types(texte, filet=True) == []


# -- identifiant dont le numéro commence par un zéro (27 décembre 2026) ----------------------------

@pytest.mark.parametrize("texte, valeur", [
    ("CIN dyali ZT083336", "ZT083336"),
    ("ma carte nationale c'est zt 083336", "zt 083336"),
    ("cin : K036096", "K036096"),
    ("رقم بطاقتي الوطنية T07742", "T07742"),
])
def test_cin_dont_le_numero_commence_par_zero(texte, valeur):
    assert types(texte) == [("CIN", valeur)]


@pytest.mark.parametrize("texte, valeur", [
    ("bh083336", "bh083336"),                               # tapé seul, en réponse à « quel est votre CIN ? »
    ("ana ZT083336 w bghit nchouf solde", "ZT083336"),
    ("ZT-083336", "ZT-083336"),
    ("BH 083336", "BH 083336"),                             # avec un espace : pris quand c'est tout le message
    ("bh 083336.", "bh 083336"),
])
def test_filet_identifiant_qui_commence_par_zero(texte, valeur):
    assert types(texte) == []
    assert types(texte, filet=True) == [("NUMERO", valeur)]


@pytest.mark.parametrize("texte", [
    "de 15000", "b 20000", "le 05000",        # un petit mot devant un nombre n'est pas un préfixe de CIN
    "DH 15000", "dh 05000",                   # ni la monnaie
    "j ai payé 05000 dh", "virement de 05000 dh", "code 01234",
    "ana zt 083336 w bghit",                  # limite connue : la forme espacée au milieu d'une phrase, sans mot d'annonce
])
def test_filet_forme_espacee_reste_lisible(texte):
    assert types(texte, filet=True) == []


def test_filet_ne_touche_pas_ce_qui_est_deja_pris():
    t = "tel 0612345678 et rib 007810000012345678901255"
    assert [x for x, _ in types(t, filet=True)] == ["RIB", "TEL"]


# -- masquer / restaurer --------------------------------------------------------------------------

def test_aller_retour():
    t = "CIN BK123456, tel 0612345678, encore BK123456"
    masque, table = regles.masquer(t)
    assert masque == "CIN [CIN_1], tel [TEL_1], encore [CIN_1]"
    assert regles.restaurer(masque, table) == t


def test_restaurer_une_seule_passe():
    """Une valeur restaurée n'est pas relue : pas de remplacement en chaîne."""
    assert regles.restaurer("[NOM_1]", {"[NOM_1]": "x [CIN_1]", "[CIN_1]": "BK1"}) == "x [CIN_1]"


def test_restaurer_tolere_les_deformations_du_modele():
    table = {"[NOM_1]": "Karim", "[CIN_10]": "B", "[CIN_1]": "A"}
    assert regles.restaurer("[nom_1] [ CIN_1 ] [CIN_10] [TEL_9]", table) == "Karim A B [TEL_9]"


# -- trouvés par les messages d'essai du 13 décembre -------------------------------------------------

def test_iban_marocain_mal_tape_est_masque_quand_meme():
    # Clé fausse : avant la v3.3, les 26 chiffres partaient en clair.
    assert types("IBAN MA64 0111 7800 0001 2345 6789 0123") == [("IBAN", "MA64 0111 7800 0001 2345 6789 0123")]
    # Incomplet (25 caractères au lieu de 28)
    assert types("mon iban MA64011178000001234567890 merci") == [("IBAN", "MA64011178000001234567890")]


def test_iban_etranger_avec_cle():
    assert regles.iban_etranger_ok("FR76 3000 6000 0112 3456 7890 189")
    assert types("IBAN FR76 3000 6000 0112 3456 7890 189 svp") == [("IBAN", "FR76 3000 6000 0112 3456 7890 189")]
    # Clé fausse : pas un IBAN, mais le filet ne le laisse pas sortir.
    assert [t for t, _ in types("IBAN FR76 3000 6000 0112 3456 7890 188 svp", filet=True)] == ["NUMERO"]


def test_filet_masque_le_reste_d_un_numero_a_moitie_reconnu():
    texte = "IBAN MA64 0111 7800 0001"
    # Une autre couche a pris « MA64 » pour autre chose : les chiffres qui suivent restent masqués.
    d = regles.filet(texte, [(5, 9)])
    assert [e["valeur"] for e in d] == ["0111 7800 0001"]
    # Collé à la zone prise : même trois chiffres sont la fin d'un numéro coupé.
    assert [e["valeur"] for e in regles.filet("dossier AB1234567890", [(8, 17)])] == ["890"]


def test_filet_date_ou_montant_voisin_ne_sauve_pas_le_numero():
    assert types("le 2026-12-10 12345678 est arrivé", filet=True) == [("NUMERO", "12345678")]
    assert types("ref 12345678 1 250 000 DH", filet=True) == [("NUMERO", "12345678")]
    assert types("virement de 1 250 000 DH le 12/03/2026, contrat 2024-55", filet=True) == []


@pytest.mark.parametrize("texte, valeur", [
    ("num dyali howa zero six soixante et un vingt-deux trente-trois quarante-quatre",
     "zero six soixante et un vingt-deux trente-trois quarante-quatre"),
    ("num dyali zero six 61 22 33 44", "zero six 61 22 33 44"),
    ("رقم هاتفي صفر ستة واحد جوج تلاتة ربعة خمسة ستة سبعة تمنية", "صفر ستة واحد جوج تلاتة ربعة خمسة ستة سبعة تمنية"),
])
def test_numero_dicte_en_lettres(texte, valeur):
    assert types(texte, filet=True) == [("NUMERO", valeur)]


def test_montant_en_lettres_reste_lisible():
    assert types("ça coûte deux mille cinq cents dirhams, un ou deux jours", filet=True) == []
    assert types("j'ai un ou deux soucis, trois fois cette semaine", filet=True) == []
