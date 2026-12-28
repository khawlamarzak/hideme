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


# -- voie nommée, second lieu, écriture arabe (27 décembre 2026) -----------------------------------
# Les noms de lieux et de personnes de ces tests sont inventés : aucun n'est dans les listes.

@pytest.mark.parametrize("texte, attendu", [
    ("casa bourgogne rue des tamaris", "[ADRESSE_1]"),                     # la ville et le quartier écrits avant la voie
    ("casa gauthier rue theophile", "[ADRESSE_1]"),
    ("j'habite rue tamaris, merci", "j'habite [ADRESSE_1], merci"),
    ("RUE DES TAMARIS CASA", "[ADRESSE_1]"),
    ("zen9at tamaris", "[ADRESSE_1]"),
    ("bd tamaris", "[ADRESSE_1]"),
    ("Résidence Tamaris", "[ADRESSE_1]"),
    ("زنقة التمر الأزرق", "[ADRESSE_1]"),
    ("Av Hassan II", "[ADRESSE_1]"),                                       # le numéro du souverain fait partie du nom
    ("avenue Taskourt 14 merci", "[ADRESSE_1] merci"),                     # celui de la maison aussi
])
def test_voie_nommee_sans_numero_ni_mot_d_annonce(texte, attendu):
    assert masque(texte) == attendu


@pytest.mark.parametrize("texte, attendu", [
    ("sakna f douar Imlilène 7da Taskourt.", "sakna f [ADRESSE_1]."),
    ("sakna 7da Taskourt", "sakna 7da [ADRESSE_1]"),
    ("j'habite près de Taskourt", "j'habite près de [ADRESSE_1]"),
    ("j'habite à côté d'Imlilène", "j'habite à côté d'[ADRESSE_1]"),
    ("ساكن في دوار تاسكورت قرب إمليل", "ساكن في [ADRESSE_1]"),
])
def test_lieu_qui_situe_l_adresse(texte, attendu):
    assert masque(texte) == attendu


@pytest.mark.parametrize("texte", [
    "la rue est bloquée", "j'ai trouvé la carte dans la rue", "rue principale", "le bd est bloqué",
    "crédit pour résidence secondaire", "certificat de résidence", "je suis av mon frère",
    "f had derb kayn chefara", "f zen9a kaynin chefara", "le quartier est calme", "في حي شعبي",
    "hay tamaris",                                   # un quartier seul reste lisible (règle du projet)
    "kayn chi GAB f hay mohammadi ?",                # l'adresse d'une agence est publique
    "wach kayna chi agence f bd zerktouni ?",
    "j'habite à côté de l'agence", "j'habite près de Casablanca",
])
def test_voie_ou_quartier_qui_reste_lisible(texte):
    assert masque(texte) == texte


def test_l_etat_de_la_voie_et_le_montant_ne_sont_pas_dans_l_adresse():
    assert masque("bd zerktouni bloqué") == "[ADRESSE_1] bloqué"
    assert masque("rue Tamaris 500 dh") == "[ADRESSE_1] 500 dh"


def test_nom_et_adresse_en_arabe_dans_la_meme_phrase():
    texte = "اسمي زلتان أوبرايم وأسكن في زنقة التمر الأزرق رقم 9 وهاتفي 0677889900"
    resultat, table = bouclier.masquer(texte)
    assert resultat == "اسمي [NOM_1] وأسكن في [ADRESSE_1] وهاتفي [TEL_1]"
    assert table == {"[NOM_1]": "زلتان أوبرايم", "[ADRESSE_1]": "زنقة التمر الأزرق رقم 9", "[TEL_1]": "0677889900"}


@pytest.mark.parametrize("texte, attendu", [
    ("السلام عليكم، سميتي لمياء السعدي وبغيت نشوف الحساب", "السلام عليكم، سميتي [NOM_1] وبغيت نشوف الحساب"),
    ("سميتي زلتان بغيت نبدل الكارط", "سميتي [NOM_1] بغيت نبدل الكارط"),
    ("اسمي زلتان أوبرايم شكرا", "اسمي [NOM_1] شكرا"),
    ("انا مريض وبغيت نسول على الحساب", "انا مريض وبغيت نسول على الحساب"),          # « على » (sur) n'est pas le prénom « علي »
    ("اسمي علي بنعيسى", "اسمي [NOM_1]"),                                             # le prénom, lui, reste masqué
])
def test_mot_arabe_de_la_suite_jamais_dans_le_nom(texte, attendu):
    assert masque(texte) == attendu


@pytest.mark.parametrize("texte, attendu", [
    ("درت وكالة ل زلتان أوبرايم على الحساب ديالي", "درت وكالة ل [NOM_1] على الحساب ديالي"),
    ("dert wakala l zoltan obraim 3la lcompte", "dert wakala l [NOM_1] 3la lcompte"),
    ("procuration au nom de Zoltan Obraim", "procuration au nom de [NOM_1]"),
    ("درت وكالة ل خويا على الحساب", "درت وكالة ل خويا على الحساب"),                # un proche, pas un nom
    ("procuration à durée limitée", "procuration à durée limitée"),
])
def test_nom_de_la_personne_qui_recoit_la_procuration(texte, attendu):
    assert masque(texte) == attendu


def _vu_par_un_modele(texte, valeur):
    """Ce que garde le post-traitement quand un modèle de la couche 3 étiquette `valeur` comme une personne."""
    from hideme.detecteurs import noms
    d = texte.index(valeur)
    vu = [{"type": "NOM", "debut": d, "fin": d + len(valeur), "valeur": valeur, "score": 0.9}]
    return [x["valeur"] for x in noms.post_traiter(texte, vu, [])]


def test_un_quartier_designe_n_est_pas_une_personne():
    """Rendu par les vrais modèles le 27 décembre 2026 : « hay tamaris » sortait en `[NOM_1]`."""
    assert _vu_par_un_modele("hay tamaris", "hay tamaris") == []
    assert _vu_par_un_modele("kayn chi GAB f hay tamaris ?", "tamaris") == []
    assert _vu_par_un_modele("f derb lfouqara kayn chefara", "lfouqara") == []
    assert _vu_par_un_modele("smiti hayat tazi", "hayat tazi") == ["hayat tazi"]      # « hayat » n'est pas « hay »
    assert _vu_par_un_modele("je suis av karim", "karim") == ["karim"]                # « av » veut aussi dire « avec »


def test_un_proche_designe_par_son_lien_n_est_pas_un_nom():
    """Rendu par les vrais modèles le 27 décembre 2026 : dans « درت وكالة ل خويا », « خويا » sortait en `[NOM_1]`."""
    assert _vu_par_un_modele("درت وكالة ل خويا على الحساب", "خويا") == []
    assert _vu_par_un_modele("khoya ouissal sift liya flous", "khoya ouissal") == ["ouissal"]
    assert _vu_par_un_modele("mama kelthoum bghat compte", "mama kelthoum") == ["kelthoum"]
    assert _vu_par_un_modele("خويا كريم دار ليا حوالة", "خويا كريم") == ["كريم"]     # ni le lien, ni le verbe qui suit


def test_le_nom_s_arrete_avant_la_suite_de_la_phrase_arabe():
    """Rendu par les vrais modèles le 27 décembre 2026 : « كريم دار ليا حوالة » sortait en un seul `[NOM_1]`."""
    assert _vu_par_un_modele("خويا كريم دار ليا حوالة", "كريم دار ليا حوالة") == ["كريم"]
    assert _vu_par_un_modele("ولدي لطيفة دار ليا حوالة وما وصلوش", "لطيفة دار ليا حوالة") == ["لطيفة"]
    assert _vu_par_un_modele("سميتي زلتان أوبرايم بغيت نبدل الكارط", "زلتان أوبرايم بغيت نبدل") == ["زلتان أوبرايم"]
    assert _vu_par_un_modele("اسمي عبد الرحمان بنعيسى", "عبد الرحمان بنعيسى") == ["عبد الرحمان بنعيسى"]   # rien à couper


@pytest.mark.parametrize("texte", [
    "la rue est bloquée, je suis à Casablanca",                  # avant le 27 décembre 2026 : « la [ADRESSE_1] »
    "le quartier est calme mais je préfère Rabat",
    "j'ai perdu ma carte dans la rue hier à Casablanca",
    "f had derb kayn chefara f casa",
    "la rue est bloquée à Casablanca",
])
def test_une_phrase_avec_une_voie_et_une_ville_n_est_pas_une_adresse(texte):
    assert masque(texte) == texte


def test_l_adresse_reste_masquee_a_cote_d_une_zone_refusee():
    assert masque("le guichet de Hay Salam, j'habite chari3 Ibn Batouta, Hay Al Qods, Guelmim") \
        == "le guichet de Hay Salam, j'habite [ADRESSE_1]"
    assert masque("rue ibn sina, je suis à Casablanca") == "[ADRESSE_1], je suis à Casablanca"
    assert masque("j'habite 12 rue ibn sina et je travaille à Casablanca") == "j'habite [ADRESSE_1]"   # après « j'habite », on ne doute pas


# ---------------------------------------------------------------------------
# Version 3.9 : les mots ordinaires (hideme/detecteurs/mots_courants.py)
# ---------------------------------------------------------------------------
def _ordinaire(texte, mot):
    from hideme.detecteurs import listes
    d = texte.index(mot)
    return listes.mot_ordinaire(texte, d, d + len(mot))


@pytest.mark.parametrize("texte", [
    "ana vraiment w bghit nchouf lcompte dyali",       # avant le 27 décembre 2026 : « ana [NOM_1] w bghit… »
    "ana content w bghit nchouf lcompte dyali",
    "ana fer7an w bghit nchouf lcompte dyali",
    "ana nsit w bghit nchouf lcompte dyali",
    "salam, m3akom chokran bzaf",
])
def test_une_annonce_faible_ne_fait_pas_un_nom_d_un_mot_ordinaire(texte):
    assert masque(texte) == texte


def test_une_annonce_faible_garde_le_nom_inconnu():
    assert masque("ana tarkane w bghit nchouf lcompte dyali") == "ana [NOM_1] w bghit nchouf lcompte dyali"
    assert masque("salam ana ouissal bghit compte") == "salam ana [NOM_1] bghit compte"
    assert masque("ana amal w bghit nchouf lcompte dyali") == "ana [NOM_1] w bghit nchouf lcompte dyali"   # prénom connu


def test_une_annonce_forte_fait_un_nom_de_n_importe_quel_mot():
    """La règle des mots ordinaires ne touche pas « smiti », « je m'appelle » : là, le client annonce un nom."""
    assert masque("smiti fer7an") == "smiti [NOM_1]"
    assert masque("je m'appelle deja") == "je m'appelle [NOM_1]"


def test_mot_ordinaire():
    assert _ordinaire("ana deja 3ndi compte", "deja")
    assert _ordinaire("ana mchit l lagence", "mchit")              # verbe fabriqué : mchi + t
    assert _ordinaire("ana nsit lcode", "nsit")                    # nsa -> nsit
    assert _ordinaire("صيفط ليا الفلوس", "ليا")
    assert _ordinaire("c l'agence li ghalta", "l'agence")
    # la majuscule qui ne dit rien : début de phrase, message tout en majuscules, nom commun après son article
    assert _ordinaire("Deja 3ndi compte", "Deja") and _ordinaire("merci. Tahiyati", "Tahiyati")
    assert _ordinaire("ANA DEJA 3NDI COMPTE", "DEJA")
    assert _ordinaire("avalée par le Guichet", "Guichet")
    # la majuscule choisie par le client
    assert not _ordinaire("ana Deja 3ndi compte", "Deja") and not _ordinaire("ana DEJA 3ndi compte", "DEJA")
    # un mot inconnu, un prénom des listes, un mot à double sens
    for texte, mot in (("ana yufitran", "yufitran"), ("ana tarkane", "tarkane"), ("3andi amal", "amal"),
                       ("عمر جا", "عمر"), ("ana ghali", "ghali"), ("ya latif", "latif"), ("ana taji", "taji")):
        assert not _ordinaire(texte, mot), mot


def test_aucun_nom_des_listes_n_est_un_mot_ordinaire():
    from hideme.detecteurs import listes
    for nom in sorted(listes.PRENOMS_SET | listes.NOMS_SET):
        assert not listes.mot_ordinaire(nom, 0, len(nom)), nom
