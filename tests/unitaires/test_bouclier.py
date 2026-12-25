"""Le bouclier entier (sans couche 3) : listes, jeux de test, table de conversation."""
import json
from pathlib import Path

import pytest

from hideme import bouclier
from hideme.evaluation import evaluer, lire_jsonl

DONNEES = Path(__file__).resolve().parents[2] / "data"
JEUX = ["jeu_test_v0_50.jsonl", "jeu_test_manuel.jsonl", "jeu_test_noms_inconnus_45.jsonl"]


def masque(texte, **kw):
    return bouclier.masquer(texte, **kw)[0]


# -- noms et adresses (couche 2) ------------------------------------------------------------------

@pytest.mark.parametrize("texte, attendu", [
    ("Salam, smiti Karim Alaoui w bghit", "Salam, smiti [NOM_1] w bghit"),
    ("smiti tijani belkora w bghit n7el compte", "smiti [NOM_1] w bghit n7el compte"),       # nom inconnu, indice fort
    ("je m'appelle Jean-Pierre Dupont, merci", "je m'appelle [NOM_1], merci"),
    ("اسمي عبد الرحمان بنعيسى و بغيت", "اسمي [NOM_1] و بغيت"),
    ("merci bcp, othmane", "merci bcp, [NOM_1]"),                                           # signature
    ("Bonjour.\nCordialement, Salma Tijani", "Bonjour.\nCordialement, [NOM_1]"),
    ("m3ak soukaina, lcarte tbloquat", "m3ak [NOM_1], lcarte tbloquat"),
    ("j'habite au 25 rue Ibn Sina, Rabat", "j'habite au [ADRESSE_1]"),
])
def test_noms_et_adresses(texte, attendu):
    assert masque(texte) == attendu


@pytest.mark.parametrize("texte", [
    "je suis à Casablanca et je n'ai pas de compte",      # une ville seule n'identifie personne
    "smiti f lcompte ghalta",                              # « smiti » suivi d'un mot outil
    "wach kayn chi amal?",                                 # « amal » = espoir, pas un prénom ici
    "salam ana bghit nchouf solde dyali 3afak",
    "wach momkin nbdel le plafond dyal la carte Visa Gold ?",
])
def test_pas_de_fausse_alerte(texte):
    assert masque(texte) == texte


# -- origine et lieu de naissance (14 décembre 2026) -----------------------------------------------

def test_message_de_l_atelier_du_14_decembre():
    """Le message tapé dans l'atelier : le nom, le CIN annoncé par « id » et la ville d'origine sortaient en clair."""
    t = ("Salam, c  kamilia chrbi  avec id   BK123456 bnt  asfi 3ayto liya 3la 0612345678lcarte dyali t, "
         "sar9at w nsit lcode pin 4821.")
    attendu = ("Salam, c  [NOM_1]  avec id   [CIN_1] bnt  [ADRESSE_1] 3ayto liya 3la [TEL_1]lcarte dyali t, "
               "sar9at w nsit lcode pin [SECRET_1].")
    for filet in (False, True):
        m, table = bouclier.masquer(t, filet=filet)
        assert m == attendu
        assert table == {"[NOM_1]": "kamilia chrbi", "[CIN_1]": "BK123456", "[ADRESSE_1]": "asfi",
                         "[TEL_1]": "0612345678", "[SECRET_1]": "4821"}


@pytest.mark.parametrize("texte, attendu", [
    ("ana weld casa w bghit n7el compte", "ana weld [ADRESSE_1] w bghit n7el compte"),
    ("ana bent  Asfi", "ana bent  [ADRESSE_1]"),
    ("hna wlad derb sultan, casa", "hna wlad [ADRESSE_1]"),                          # quartier puis ville : un seul lieu
    ("je suis originaire de Safi", "je suis originaire de [ADRESSE_1]"),
    ("native d'Essaouira, je vis ailleurs", "native d'[ADRESSE_1], je vis ailleurs"),
    ("née à Fès le 12/03/1990", "née à [ADRESSE_1] le [DATE_1]"),
    ("lieu de naissance : Tétouan", "lieu de naissance : [ADRESSE_1]"),
    ("mzyouda f tanja", "mzyouda f [ADRESSE_1]"),
    ("asli men mrakch", "asli men [ADRESSE_1]"),
    ("انا بنت آسفي", "انا بنت [ADRESSE_1]"),
    ("مزداد في فاس", "مزداد في [ADRESSE_1]"),
    ("من مواليد مدينة وجدة", "من مواليد مدينة [ADRESSE_1]"),
])
def test_origine_et_lieu_de_naissance(texte, attendu):
    assert masque(texte) == attendu


@pytest.mark.parametrize("texte", [
    "bghit nfta7 compte l weldi",                          # « weldi » = mon fils
    "l bnt dyali 3andha 15 3am",
    "weld 3ammi sift liya flous",                          # « weld » suivi d'autre chose qu'un lieu
    "jit men asfi lbare7",                                 # « men » seul : un déplacement, pas une origine
    "virement de Casablanca vers Safi",
    "l'agence de Safi est fermée",
    "mzyoud f lkhedma",
    "je ne suis pas à Rabat",
])
def test_ville_sans_mot_d_origine_reste_lisible(texte):
    assert masque(texte) == texte


@pytest.mark.parametrize("ecriture", ["asfi", "Asfi", "mrakch", "meknas", "knitra", "wjda", "swira", "tmara", "l3youn",
                                      "dar lbida", "bni mellal", "khribga", "tetwan", "chaouen", "warzazat"])
def test_villes_ecrites_en_darija(ecriture):
    assert masque(f"ana weld {ecriture}") == "ana weld [ADRESSE_1]"
    assert masque(f"sakna f 12 zanqat nakhil {ecriture}") == "sakna f [ADRESSE_1]"


# -- un lieu absent des listes -------------------------------------------------------------------

@pytest.mark.parametrize("texte, attendu", [
    ("ana bnt tamesna w bghit n7el compte", "ana bnt [ADRESSE_1] w bghit n7el compte"),
    ("ana weld missour khdam f casa", "ana weld [ADRESSE_1] khdam f casa"),
    ("je suis originaire de bouarfa", "je suis originaire de [ADRESSE_1]"),
    ("née à imouzzer le 12/03/1990", "née à [ADRESSE_1] le [DATE_1]"),
    ("sakna f tamesna", "sakna f [ADRESSE_1]"),
    ("j'habite à tit mellil", "j'habite à [ADRESSE_1]"),
    ("smiti hind w sakna f lqliaa", "smiti [NOM_1] w sakna f [ADRESSE_1]"),
    ("mzyouda f had soualem", "mzyouda f [ADRESSE_1]"),            # « had » : jour de souk dans un nom de bourg
    ("weld sidi yahya", "weld [ADRESSE_1]"),                        # particule de lieu + prénom = un lieu
    ("weld derb lfouqara", "weld [ADRESSE_1]"),
    ("c kamilia chrbi avec id BK123456 bnt  tamesna", "c [NOM_1] avec id [CIN_1] bnt  [ADRESSE_1]"),
])
def test_lieu_absent_des_listes(texte, attendu):
    """Après un mot d'origine, de naissance ou de résidence, le mot qui suit est un lieu, connu ou non."""
    assert masque(texte) == attendu


@pytest.mark.parametrize("texte", [
    "weld 3ammi sift liya flous",                    # la parenté
    "ana bnt nass",
    "bnt khalti 3ndha compte 3ndkom",
    "sakna m3a waldiya",
    "sakna f dar dyal baba",
    "sakna bou7di",                                  # pas de préposition : pas un lieu
    "sakna f lkharij",
    "sakna f chi blassa b3ida",
    "sakna f had l7ay",                              # « had » = ce
    "né à domicile",
    "mzyoud f mars 1990",
    "j'habite à côté de l'agence",
    "j'habite au 3ème étage",
    "habite en france depuis 2010",
    "j'habite à Fès mais je travaille ailleurs",     # une grande ville connue, seule : la règle du projet ne change pas
    "sakna f casa",
    "je suis à tamesna aujourd'hui",                 # aucun mot qui rattache le lieu à la personne
    "l'agence de missour est fermée",
    "bghit nbdel adresse dyali",
])
def test_ce_qui_suit_n_est_pas_un_lieu(texte):
    assert masque(texte) == texte


def test_filiation_et_prenom():
    assert masque("ana bnt fatima") == "ana bnt [NOM_1]"
    assert masque("weld karim alaoui sift liya") == "weld [NOM_1] sift liya"


# -- les jeux de test du projet -------------------------------------------------------------------

@pytest.mark.parametrize("jeu", JEUX)
def test_aller_retour_sur_tout_le_jeu(jeu):
    """Masquer puis restaurer rend exactement le message d'origine, avec et sans filet."""
    for ligne in lire_jsonl(DONNEES / jeu):
        for filet in (False, True):
            m, table = bouclier.masquer(ligne["texte"], filet=filet)
            assert bouclier.restaurer(m, table) == ligne["texte"]
            assert not bouclier.valeurs_visibles(m, table)


def _mesurer(jeu, filet=False):
    det = lambda t: [{"debut": e["debut"], "fin": e["fin"], "type": e["type"]} for e in bouclier.detecter(t, filet=filet)]
    return evaluer(lire_jsonl(DONNEES / jeu), det)


def test_non_regression_sans_ner():
    """Seuils mesurés le 13 décembre 2026 sans la couche 3. Avec elle (Docker) : 100 % sur les trois jeux."""
    r = _mesurer("jeu_test_v0_50.jsonl")
    assert r["rappel_masquage"] == 1.0 and r["faux_positifs_piege"] == 0 and r["faux_positifs_autre"] == 0
    r = _mesurer("jeu_test_manuel.jsonl")
    assert r["rappel_masquage"] >= 0.99 and r["faux_positifs_piege"] == 0 and r["faux_positifs_autre"] == 0
    r = _mesurer("jeu_test_noms_inconnus_45.jsonl")
    assert r["rappel_masquage"] >= 0.67 and r["faux_positifs_piege"] == 0 and r["faux_positifs_autre"] == 0


@pytest.mark.parametrize("jeu", JEUX)
def test_formats_fixes_jamais_rates(jeu):
    r = _mesurer(jeu)
    for t in ("CIN", "TEL", "RIB", "IBAN", "CARTE", "CNSS", "EMAIL", "DATE"):
        assert r["par_type"][t].get("rate", 0) == 0, (jeu, t)


@pytest.mark.parametrize("jeu", JEUX)
def test_le_filet_ne_perd_rien(jeu):
    """Le filet ajoute des masquages (références), il n'en retire aucun."""
    sans, avec = _mesurer(jeu), _mesurer(jeu, filet=True)
    assert avec["rappel_masquage"] >= sans["rappel_masquage"]
    assert avec["bon_type"] == sans["bon_type"]


# -- conversation : une table qui dure ------------------------------------------------------------

def test_meme_valeur_meme_etiquette():
    table = {}
    assert bouclier.masquer_cumule("smiti karim alaoui, tel 06 12 34 56 78", table) == "smiti [NOM_1], tel [TEL_1]"
    # autre casse, autre écriture du téléphone : mêmes étiquettes
    assert bouclier.masquer_cumule("Solde de Karim Alaoui, tel +212612345678", table) == "Solde de [NOM_1], tel [TEL_1]"
    assert table == {"[NOM_1]": "karim alaoui", "[TEL_1]": "06 12 34 56 78"}


def test_table_d_abord_mots_entiers():
    table = {"[NOM_1]": "Ali Alaoui"}
    assert bouclier.masquer_cumule("Alimentation générale, société Alaouites", table) == "Alimentation générale, société Alaouites"
    assert bouclier.masquer_cumule("M. ALAOUI est passé", table) == "M. [NOM_2] est passé"   # un morceau du nom connu
    assert table["[NOM_2]"] == "ALAOUI"


def test_inscrire_rend_le_masquage_certain():
    table = {}
    etiquette = bouclier.inscrire(table, "NOM", "Nouhaila Ouchen")       # inconnue des listes
    assert bouclier.inscrire(table, "NOM", "nouhaila  ouchen") == etiquette
    assert bouclier.masquer_cumule("virement de Nouhaila Ouchen reçu", table) == f"virement de {etiquette} reçu"


def test_appliquer_table_ne_detecte_rien_de_nouveau():
    table = {"[NOM_1]": "ouchen brahim"}
    assert bouclier.appliquer_table("hna ouchen brahim, CIN BK123456", table) == "hna [NOM_1], CIN BK123456"
    assert list(table) == ["[NOM_1]"]


def test_valeurs_visibles():
    table = {"[NOM_1]": "Karim Alaoui", "[CIN_1]": "BK123456"}
    assert bouclier.valeurs_visibles("le client [NOM_1], cin [CIN_1]", table) == []
    assert bouclier.valeurs_visibles("le client karim alaoui", table) == [("[NOM_1]", "Karim Alaoui")]


def test_les_jeux_sont_lisibles():
    for jeu in JEUX:
        for ligne in (DONNEES / jeu).read_text(encoding="utf-8").splitlines():
            d = json.loads(ligne)
            for e in d["entites"]:
                assert d["texte"][e["debut"]:e["fin"]] == e["valeur"]


def test_prenom_annonce_en_style_sms():
    assert bouclier.masquer("slt c mehdi j'ai oublié mon mot de passe")[0].startswith("slt c [NOM_1]")
    assert bouclier.masquer("bonjour ici othmane, je veux un rdv")[0] == "bonjour ici [NOM_1], je veux un rdv"
    # « c » doit être un mot entier : « avec nour » (la lumière) n'est pas une présentation.
    assert "[NOM" not in bouclier.masquer("avec nour on verra demain")[0]


def test_casse_ciblee_apres_c():
    """« c » annonce un nom, même inconnu des listes : la copie donnée au modèle prend deux majuscules, rien d'autre.
    « hada » et « hadi » n'en sont pas (essai du 14 décembre 2026 : « hadi lmerra tania » devenait un nom)."""
    from hideme.detecteurs import noms
    assert noms.casse_ciblee("Salam, c  nouhaila ouchen  avec id BK123456") == "Salam, c  Nouhaila Ouchen  avec id BK123456"
    assert noms.casse_ciblee("hadi lmerra tania kansift flous") == "hadi lmerra tania kansift flous"
    assert noms.casse_ciblee("avec nouhaila on verra demain matin") == "avec nouhaila on verra demain matin"
    # le nom AVANT « m3akom » : sans mot devant lui, aucun modèle ne le voit en minuscules
    assert noms.casse_ciblee("salam kamilia chrbi m3akom, lcarte dyali tsar9at lbare7 f tram") \
        == "salam Kamilia Chrbi m3akom, lcarte dyali tsar9at lbare7 f tram"
    assert noms.casse_ciblee("lcarte dyali m3akom") == "lcarte dyali m3akom"


def test_nom_avant_m3akom_complete():
    """Rendu par les vrais modèles le 14 décembre 2026 : « kamilia » seul. Le mot entre lui et « m3akom » est repris."""
    from hideme.detecteurs import noms
    t = "salam kamilia chrbi m3akom, lcarte dyali tsar9at"
    vu = [{"type": "NOM", "debut": 6, "fin": 13, "valeur": "kamilia", "score": 0.9}]
    assert [x["valeur"] for x in noms.post_traiter(t, vu, [])] == ["kamilia chrbi"]
    t = "salam kamilia bghit rdv m3akom"            # un mot outil entre les deux : rien à reprendre
    assert [x["valeur"] for x in noms.post_traiter(t, vu, [])] == ["kamilia"]


def test_voisin_d_un_nom_sur():
    """Sur la copie, un morceau moins sûr collé à un nom sûr est gardé (« Kamilia » 0,99 + « Chrbi » 0,65)."""
    from hideme.detecteurs.ner import _surs_et_voisins
    assert _surs_et_voisins([(10, 17, "PER", 0.99), (18, 23, "PER", 0.65)], 0.8, 0.3) == [(10, 17, "PER", 0.99), (18, 23, "PER", 0.65)]
    assert _surs_et_voisins([(5, 9, "PER", 0.47), (12, 16, "PER", 0.96)], 0.8, 0.3) == [(12, 16, "PER", 0.96)]   # pas collés
    assert _surs_et_voisins([(10, 17, "PER", 0.99), (18, 23, "LOC", 0.65)], 0.8, 0.3) == [(10, 17, "PER", 0.99)]  # autre étiquette
    assert _surs_et_voisins([(10, 17, "PER", 0.99), (18, 23, "PER", 0.2)], 0.8, 0.3) == [(10, 17, "PER", 0.99)]   # sous le seuil
    assert _surs_et_voisins([(0, 2, "PER", 0.43), (5, 8, "PER", 0.65)], 0.8, 0.3) == []


@pytest.mark.parametrize("deforme", [
    "[CIN_1]", "[ CIN_1 ]", "[cin_1]", "[\u200bCIN_1]", "[CIN_1\u200b]", "[CIN\u200b_1]",
    "\\[CIN\\_1\\]", "[\ufeffCIN_1\u00a0]", "[\u202fCIN_1]",
    "[Cin 1]", "[CIN 1]", "[cin1]",
    "[ C I N _ 1 ]", "[C\u200bI\u200bN\u200b_\u200b1]",
])
def test_restaurer_tolere_les_etiquettes_deformees_par_le_modele(deforme):
    table = {"[CIN_1]": "BK123456"}
    assert bouclier.restaurer(f"Votre CIN {deforme} est enregistré.", table) == "Votre CIN BK123456 est enregistré."


def test_restaurer_laisse_une_etiquette_inconnue():
    assert bouclier.restaurer("voir [CIN_9] et [note_2]", {"[CIN_1]": "BK123456"}) == "voir [CIN_9] et [note_2]"
    # Des crochets qui ne sont pas une étiquette ne sont jamais touchés, même si la table connaît « CIN_1 ».
    for texte in ["[voir CIN_1]", "[CIN-1]", "liste[1] et [a, b]", "[CIN_1 ou CIN_2]"]:
        assert bouclier.restaurer(texte, {"[CIN_1]": "BK123456"}) == texte


def test_restaurer_une_seule_passe():
    # Une valeur qui contient elle-même une étiquette n'est pas relue.
    table = {"[NOM_1]": "[CIN_1]", "[CIN_1]": "BK123456"}
    assert bouclier.restaurer("[NOM_1] / [CIN_1]", table) == "[CIN_1] / BK123456"


# -- se présenter, avec un nom absent des listes (24 décembre 2026) --------------------------------

@pytest.mark.parametrize("annonce", [
    "smiti c {}", "smiti hiya {}", "smiti howa {}", "smiti dyali {}", "smiti hya c {}", "smiti rah {}", "smiti : {}", "smiti={}",
    "SMITI C {}", "smiya dyali hiya {}", "ismi {}", "smit bnti {}", "smiya dyal mrati {}", "kaygolo liya {}", "moi c {}",
    "mon prénom est {}", "mon prenom c {}", "mon nom de famille est {}", "on m'appelle {}", "ma fille s'appelle {}",
    "le nom de mon mari est {}", "Nom:{}", "prénom : {}", "my name's {}", "salam m3akom {}", "salam c {} m3ak",
    "salam ana {} bghit nchouf solde",
])
@pytest.mark.parametrize("nom", ["tarkane", "Zerhdoud"])
def test_nom_inconnu_annonce(annonce, nom):
    assert nom not in masque(annonce.format(nom))


def test_nom_annonce_s_arrete_avant_la_suite():
    assert masque("smiti c douae lcarte dyali tsar9at") == "smiti c [NOM_1] lcarte dyali tsar9at"
    assert masque("اسمي هو تركان") == "اسمي هو [NOM_1]"


@pytest.mark.parametrize("texte", [
    "smiti ghalta f lcarte", "smiti machi s7i7a", "smiti hiya li ghalta", "mon nom est mal écrit sur la carte",
    "mon nom c'est pas ça", "comment s'appelle ce service ?", "le nom de la banque est affiché", "سميتي غالطة فالكارط",
    "c bon merci", "c mochkil m3akom", "bghit nhder m3akom lyoum", "salam ana mrid bghit nchouf solde",
    "salam ana client 3ndkom bghit carte", "ana deja 3ndi compte",
])
def test_parler_de_son_nom_n_est_pas_donner_son_nom(texte):
    assert masque(texte) == texte
