"""
Données d'entraînement du modèle de noms HIDEme (couche 3).

Le besoin : les deux modèles pré-entraînés ratent les noms écrits en darija, en minuscules, sans mot d'annonce
(« bghit nsift 500 dh l tarkane belghoz », « chokran bzaf. ouissal »). Aucune liste ne peut les contenir tous.

La solution : montrer au modèle des milliers de messages où le nom change à chaque fois. Il ne peut pas retenir les
noms : il doit apprendre la PLACE d'un nom dans la phrase et sa forme.

  - des gabarits écrits à la main (darija, français, arabe, mélange), avec des variantes entre parenthèses ;
  - des noms tirés des listes, d'un lot de noms supplémentaires, ou INVENTÉS syllabe par syllabe ;
  - un message sur deux sans aucun nom, avec des mots courants à la place où un nom pourrait être
    (« ana deja 3ndi compte », « merci bzaf khoya ») : c'est ce qui évite les fausses alertes ;
  - des mots ordinaires glissés partout, verbes de darija compris (mots_courants.py). Sans eux, le modèle apprend
    « mot que je ne connais pas = nom » : c'est le défaut mesuré sur le premier essai (« tsar9at », « ila » masqués) ;
  - des messages très courts (« ana X », « c X », « lah y3tik sa7a, X ») : le même cadre, une fois avec un nom, une
    fois avec un mot ordinaire. Sans eux, le modèle apprend « message court = pas de nom » : c'est le défaut mesuré
    le 27 décembre 2026 (« ana yufitran » noté 0,0003). Voir la partie 4 ;
  - aucun nom des jeux de test (data/jeu_test_*.jsonl) : ils sont lus au démarrage et écartés.

Toutes les valeurs sont inventées. Aucun message réel.

Usage :
    python entrainement/generer_donnees.py                 # runs/ner/train.jsonl (14000) + dev.jsonl (600)
    python entrainement/generer_donnees.py --n 10000 --graine 3
    python entrainement/generer_donnees.py --courts 0 --n 10000 --dossier runs/ner/longs    # sans messages très courts
Format d'une ligne : {"texte": "...", "spans": [[debut, fin, "PER" | "LOC" | "ORG" | "DATE"], ...]}
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mots_courants  # noqa: E402
from hideme.detecteurs import listes, noms as post  # noqa: E402

# ---------------------------------------------------------------------------------------------------
# 1. Noms
# ---------------------------------------------------------------------------------------------------

PRENOMS_PLUS = """abdelouahed abdennour achour adil aicha amal anouar asmae assia aya aziza bachir badia bahija basma
bouchra brahim chaimae charaf chouaib dounia driss el mehdi fadwa faiza farah fatiha fouad ghita habiba hafida
hafsa halima hanane hasna hayat houda houria ibtissam ihssane ikram ilham imad iman jawad jihane kaoutar karima
kenza khalil lahcen laila lamiae latifa loubna majda malika maryam mbarek meriem mina mohcine morad mouad mouna
mounia mustapha nabila nada naima najat najoua nawal nezha nisrine nora noura omaima otmane rabab rabia radouane
rahma raja rajae redouane rihab rim saadia sabah safae sanae saloua samia samira sana siham sihame smail sofia
souad soufiane soumia taoufik touria wafae wiam yasmina younes youness zahra zakia zhor zineb zoubida
jean pierre marie sophie nicolas camille thomas julie mamadou aminata ousmane fatou ibrahima moussa aissatou
john sarah david emma michael laura carlos maria antonio lucia""".split()

NOMS_PLUS = """abbassi aboulhassan achahboun aderdour agourram ait baha ait hammou akesbi alami amrani aouad
aqachmar arrami assaraf atmani azzouzi baddou bahaj bakkali balafrej barakat belabbes belcaid belfqih belghiti
belhaj belkadi bellamine benabbou benali benamar benazzouz benbrahim benchaib bendriss benhaddou benhima
benjelloun benkirane benlamlih benmlih bennis bensaid bensouda bentaleb benyahia berdai berrada bouabdellah
bouali bouanani bouayad boubekri bouchikhi boudali boufous bouhlal boujida boukili boulaich boumehdi bounouar
bourkia boussaid boutaleb chaoui chbani cherkaoui chiguer chraibi dadi daoudi darif debbagh dinia douiri
drissi echchafii el aissaoui el amri el bouhali el fassi el ghazi el haddad el hamdaoui el idrissi el kadiri
el khattabi el malki el mansouri el ouali el yazidi ennaji essalhi ezzahi fathi filali ghannam guessous
hachimi haddou hajji hakam hamdouch harakat hassani hilali ibnou jabri jamai kabbaj kettani khamlichi kharbouch
lahrichi lamrani laraki lazrak loudiyi maazouzi mekouar meskini mernissi mouline naciri ouazzani oulhaj rachidi
rahmouni regragui saadi sefrioui skalli slaoui squalli tahiri tazi tounsi yacoubi zemmouri zniber zouiten
dupont martin durand lefebvre moreau garcia fernandez diallo traore ndiaye sow keita smith johnson""".split("\n")
NOMS_PLUS = [n for ligne in NOMS_PLUS for n in re.findall(r"(?:el |ait )?\S+", ligne)]

_ONSETS = ("b d f g h j k l m n r s t z ch kh gh y w b d k l m n r s t z b d h k l m n r s t z "
           "br dr zr sm tl").split() + ["", "", ""]
_VOYELLES = ["a", "i", "ou", "e", "o", "a", "i", "a", "ou"]
_CODAS = ["", "", "", "", "", "", "", "", "n", "r", "l", "d", "m", "s", "k", "t", "z", "f", "ch"]
_PREFIXES = ["", "", "", "", "", "bou", "ben", "bel", "el", "ou", "ait ", "id", "la", "ta", "am", "az", "ber", "mou",
             "ez", "er", "l", "oul", "ould ", "ben ", "el ", "a", "i", "ti", "ta"]
_SUFFIXES_NOM = ["", "", "i", "i", "i", "oui", "ani", "ini", "aoui", "ane", "ou", "ad", "ar", "an", "ine", "oun", "al",
                 "ach", "y", "ti", "li", "che", "t"]
_SUFFIXES_PRENOM = ["a", "a", "e", "ia", "ine", "at", "i", "oua", "ae", "ane", "al", "il", "id", "ed", "ar", "an", "im", "",
                    "", "ss", "ya", "oun", "ifa", "ima", "t"]
_CONS_AR = list("بتجحخدرزسشصطعغفقكلمنهوي")


def _syllabe(rng):
    return rng.choice(_ONSETS) + rng.choice(_VOYELLES) + rng.choice(_CODAS)


def _propre(mot):
    mot = re.sub(r"(.)\1{2,}", r"\1\1", mot)          # pas trois fois la même lettre
    return re.sub(r"\s+", " ", mot).strip()


def _nom_invente(rng):
    return _propre(rng.choice(_PREFIXES) + "".join(_syllabe(rng) for _ in range(rng.choice([1, 2, 2, 3])))
                   + rng.choice(_SUFFIXES_NOM))


def _prenom_invente(rng):
    return _propre("".join(_syllabe(rng) for _ in range(rng.choice([1, 2, 2]))) + rng.choice(_SUFFIXES_PRENOM))


def _mot_arabe(rng):
    s = ""
    n = rng.choice([3, 3, 4, 4, 5])
    for i in range(n):
        s += rng.choice(_CONS_AR)
        if i < n - 1 and rng.random() < 0.45:
            s += rng.choice("اوي")
    return s


def _arabizi(rng, mot):
    """De temps en temps, l'écriture avec chiffres : 3abdellah, 7amid, la7lou."""
    if rng.random() > 0.08:
        return mot
    for a, b in rng.sample([("ha", "7a"), ("aa", "3a"), ("kh", "5"), ("q", "9"), ("ai", "3i"), ("h", "7")], 6):
        if a in mot:
            return mot.replace(a, b, 1)
    return mot


class Noms:
    """Tire des noms : connus, supplémentaires ou inventés. `interdits` = mots des jeux de test."""

    def __init__(self, rng, interdits, vocabulaire):
        self.rng, self.interdits, self.vocabulaire = rng, interdits, vocabulaire
        ok = lambda m: all(listes.norm(x) not in interdits for x in m.split())  # noqa: E731
        self.prenoms = [m for m in list(listes.PRENOMS) + PRENOMS_PLUS if ok(m)]
        self.noms = [m for m in list(listes.NOMS) + NOMS_PLUS if ok(m) and m not in listes.PARTICULES]
        self.prenoms_ar = [m for m in listes.PRENOMS_AR if ok(m)]
        self.noms_ar = [m for m in listes.NOMS_AR if ok(m)]
        self.composes = [m for m in listes.PRENOMS_COMPOSES if ok(m) and "-" not in m]

    def _valide(self, mot):
        n = listes.norm(mot)
        morceaux = n.split()
        return (4 <= len(n.replace(" ", "")) <= 13 and all(len(m) <= 10 for m in morceaux) and self._permis(mot)
                and all(m not in self.vocabulaire and m not in post.MOTS_EXCLUS and m not in listes.MOTS_OUTILS
                        for m in morceaux if m not in listes.PARTICULES))

    def _permis(self, mot):
        """Aucun mot d'un jeu de test, même après l'écriture avec chiffres (hamza -> 7amza)."""
        return all(listes.norm(m) not in self.interdits for m in mot.split())

    def _connu(self, liste):
        for _ in range(50):
            mot = _arabizi(self.rng, self.rng.choice(liste))
            if self._permis(mot):
                return mot
        return self.rng.choice(liste)

    def _essais(self, fabrique):
        for _ in range(50):
            mot = fabrique()
            if self._valide(mot):
                return mot
        return "tamlouli"

    def prenom(self, arabe=False):
        r = self.rng
        if arabe:
            return r.choice(self.prenoms_ar) if r.random() < 0.6 else self._essais(lambda: _mot_arabe(r) + r.choice(["", "", "ة", "ي"]))
        x = r.random()
        if x < 0.45:
            return self._connu(self.prenoms)
        if x < 0.5 and self.composes:
            return r.choice(self.composes)
        return self._essais(lambda: _arabizi(r, _prenom_invente(r)))

    def famille(self, arabe=False):
        r = self.rng
        if arabe:
            if r.random() < 0.5:
                return r.choice(self.noms_ar)
            return self._essais(lambda: r.choice(["", "", "ال", "بن ", "بو", "ايت ", "أ", "ال"]) + _mot_arabe(r)
                                + r.choice(["", "ي", "ي", "اوي", "ة", "ان"]))
        if r.random() < 0.45:
            return self._connu(self.noms)
        return self._essais(lambda: _arabizi(r, _nom_invente(r)))

    def personne(self, forme, langue, minuscules):
        """forme : P (au hasard), P1 (prénom), PN (nom de famille), PF (prénom et nom)."""
        r = self.rng
        arabe = langue == "ar" and r.random() < 0.92
        if forme == "P":
            forme = r.choices(["PF", "P1", "PN", "INV"], [50, 28, 12, 10])[0]
        if forme == "P1":
            valeur = self.prenom(arabe)
        elif forme == "PN":
            valeur = self.famille(arabe)
        elif forme == "INV":
            valeur = f"{self.famille(arabe)} {self.prenom(arabe)}"
        else:
            valeur = f"{self.prenom(arabe)} {self.famille(arabe)}"
        if arabe:
            return valeur
        if minuscules:
            return valeur.lower()
        poids = [20, 65, 15] if langue == "fr" else [55, 30, 15]
        casse = r.choices(["min", "titre", "maj"], poids)[0]
        if casse == "maj":
            return valeur.upper()
        if casse == "titre":
            return " ".join(m if m in listes.PARTICULES and r.random() < 0.5 else m[:1].upper() + m[1:] for m in valeur.split())
        return valeur


# ---------------------------------------------------------------------------------------------------
# 2. Lieux, organismes, numéros
# ---------------------------------------------------------------------------------------------------

VILLES = """Casablanca Rabat Tanger Marrakech Fès Agadir Salé Meknès Oujda Kénitra Tétouan Safi Mohammedia Khouribga
El Jadida Béni Mellal Nador Taza Settat Larache Khémisset Guelmim Berrechid Tiznit Taroudant Essaouira Ifrane
Azrou Midelt Errachidia Ouarzazate Dakhla Laâyoune Témara Skhirat Bouznika Sefrou Berkane Taourirt""".split("\n")
VILLES = [v for ligne in VILLES for v in re.findall(r"(?:El |Béni )?\S+", ligne)]
VILLES_DARIJA = "casa rbat tanja kech mrakch fas agadir sla meknas wejda qnitra tetouan asfi mohammedia khribga jdida".split()
VILLES_AR = "الدار البيضاء|الرباط|طنجة|مراكش|فاس|أكادير|سلا|مكناس|وجدة|القنيطرة|تطوان|آسفي|المحمدية|الجديدة|بني ملال|الناظور".split("|")
QUARTIERS = ("Maarif|Agdal|Gueliz|Hay Riad|Hay Salam|Derb Sultan|Sidi Maarouf|Ain Sebaa|Hay Mohammadi|Bernoussi|Oulfa|"
             "Bourgogne|Anfa|Souissi|Yacoub El Mansour|Hay Nahda|Tabriquet|Sidi Moumen|Ain Chock|Hay Hassani|Bettana|"
             "Massira|Dcheira|Talborjt|Hay Al Qods").split("|")
QUARTIERS_AR = "المعاريف|أكدال|حي الرياض|حي السلام|درب السلطان|عين السبع|الحي المحمدي|البرنوصي|الألفة|حي النهضة".split("|")
RUES = ("Mohammed V|Hassan II|Zerktouni|Moulay Youssef|Allal Ben Abdellah|Ibn Sina|Al Massira|Moulay Ismail|"
        "Abdelkrim Khattabi|Oqba Ibn Nafii|Ibn Batouta|des FAR|Al Amal|Bir Anzarane|Ghandi").split("|")
ORGS = ("Banque Atlas|CIH|Attijari|BMCE|Barid Bank|Crédit Agricole|Maroc Telecom|IAM|Inwi|Orange|Marjane|Carrefour|"
        "Jumia|CNSS|Wafacash|Cash Plus|Western Union|Lydec|Redal|Amendis|ONCF|Glovo|Netflix|Amazon|RAM").split("|")
ORGS_AR = "البنك الشعبي|التجاري وفا بنك|اتصالات المغرب|إنوي|أورنج|مرجان|البريد بنك|وفاكاش".split("|")


def _chiffres(rng, n):
    return "".join(rng.choice("0123456789") for _ in range(n))


def valeur_simple(rng, nom, langue):
    """Les cases qui ne sont pas des noms. Renvoie (texte, étiquette ou None)."""
    if nom == "V":
        if langue == "ar":
            return rng.choice(VILLES_AR), "LOC"
        v = rng.choice(VILLES_DARIJA if langue in ("darija", "mixte") and rng.random() < 0.6 else VILLES)
        return (v.lower() if langue == "darija" and rng.random() < 0.5 else v), "LOC"
    if nom == "Q":
        q = rng.choice(QUARTIERS_AR if langue == "ar" else QUARTIERS)
        return (q.lower() if langue == "darija" and rng.random() < 0.5 else q), "LOC"
    if nom == "RUE":
        voie = rng.choice(["avenue", "av", "bd", "boulevard", "rue", "charii", "zanqat", "chari3"])
        return f"{voie} {rng.choice(RUES)}", "LOC"
    if nom == "ORG":
        return rng.choice(ORGS_AR if langue == "ar" else ORGS), "ORG"
    if nom == "cin":
        return rng.choice("ABCDEFGHJKLMPQRSTUVWXZ") + rng.choice(["", rng.choice("ABCDEHKLMNR")]) + _chiffres(rng, rng.choice([5, 6])), None
    if nom == "tel":
        p, n = rng.choice(["06", "07", "05"]), _chiffres(rng, 8)
        x = rng.random()
        if x < 0.5:
            return p + n, None
        if x < 0.75:
            return f"{p} {n[:2]} {n[2:4]} {n[4:6]} {n[6:]}", None
        return "+212" + p[1] + n, None
    if nom == "rib":
        return _chiffres(rng, 24), None
    if nom == "mnt":
        return rng.choice(["200", "350", "500", "700", "1000", "1200", "1500", "2000", "3000", "5000", "10000", "45", "99"]), None
    if nom == "date":
        return rng.choice([f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2024, 2026)}",
                           f"{rng.randint(1, 28)} {rng.choice(['janvier', 'mars', 'mai', 'juin', 'octobre', 'décembre'])}"]), "DATE"
    if nom == "ref":
        return rng.choice(["REC-", "CT", "CL", "VIR"]) + _chiffres(rng, rng.choice([6, 8, 9])), None
    if nom == "num":
        return _chiffres(rng, rng.choice([7, 10, 12, 16])), None
    if nom == "verbe":   # « khti raghad kat3eyyet » : après un nom, n'importe quel verbe peut suivre
        return mots_courants.verbe(rng), None
    if nom == "mot":
        return mots_courants.mot(rng, langue), None
    raise ValueError("case inconnue : " + nom)


# ---------------------------------------------------------------------------------------------------
# 3. Gabarits.  {P} une personne   {P1} un prénom   {PN} un nom de famille   {PF} prénom et nom
#               {V} ville  {Q} quartier  {RUE} voie  {ORG} organisme  {cin} {tel} {rib} {mnt} {date} {ref} {num}
#               (a|b|c) = une variante au hasard, qui peut être vide.   ⏎ = retour à la ligne.
# ---------------------------------------------------------------------------------------------------

DARIJA = """
(salam|slm|salam 3likom|ahlan|sba7 lkhir|msa lkhir), smiti {P}(,| w|.) bghit (nchouf|n3ref) (solde|lcompte|ch7al b9a liya)
smiti {P} w (lcarte|lkarta|lcarte bancaire) dyali (tsr9at|tsar9at|da3t liya|tbloquat|t7jzat f lguichet)
ana smiti {P}(,|) (3ndi|kayn 3ndi) mochkil f (lapplication|lcompte|lcarte|lcode)
smiya dyali {P}(,|.) (3afak|3afakom|lah ykhelik) (chofo|choufou|9lbo) liya (lvirement|lcheque|lcompte)
smiti hiya {P} w cin dyali {cin}
ismi {P}(,|) bghit n7el compte jdid
kaygolo liya {P}(,|) kont (3ndkom|f lagence) lbare7
smiyti {PF}, rqm tel dyali {tel}
lcompte msjel b smiyt {PF}
smit (bba|mama|khoya|khti|rajli|mrati|weldi|bnti) {P} w (howa|hiya) li (7el|fta7) lcompte
(salam|slm|bonjour|bjr|ahlan)(,|) (ana|hna|m3ak|m3akom|c|hada|hadi) {P}(,|) (bghit|brit|kanbghi|baghi) (nchouf solde|nbdel lcode|n7el compte|carte jdida|nsowel 3la crédit)
(salam|slm)(,|) {P} m3akom(,|) (3ndi wa7ed so2al|bghit nstafser|kayn mochkil f lcompte)
{P} (hna|m3ak|kayhder m3akom|kat3eyyet|kathder)(,|.) (lcarte ma khdamach|lapplication 7bsat|bghit rdv f lagence)
(lcarte ma khdamach|bghit rdv f lagence|3afakom 3ayto liya)(,|.) (chokran|choukran|merci|merci bzaf|lah y7fdek|lah ykhelik|tahiyati|salam)(,|.|) {P}
(chokran|choukran|merci|merci bzaf|lah y7fdek|tahiyati)(,|.|) {P}
(bghit n3ref ch7al lfrais dyal lcarte|lvirement mazal ma wsel|3afakom chofo liya lcompte|lcode dyal lapplication ma khdamch)(.|,| -) {P}
{PF}(,| -|:|) (bghit|brit) (n3ref ch7al lfrais|nbdel ladresse|nchouf les opérations|ndir opposition 3la lcarte)
{PF}(,|) cin {cin}(,|) (tel|rqm|numero) {tel}
ana {P} li (3eyyet|jit|ktebt likom) (lbare7|nhar tnin|had sba7)(,|) (ba9i ma jawbni 7ed|ma tssel biya 7ed)
(wach 3rftouni|3awd tani ana)(,| ?) {P}(,|) (mol|moul) (lcompte pro|lcrédit|réclamation)
hna {P} mn (charika|lmo9awala|société) (dyal lbni|dyal transport|jdida)(,|) bghina (compte pro|TPE|crédit)
(allo|alo)(,|) {P} (m3akom|hna)(,|) wach (kayn chi jdid f dossier|lcarte wjdat)
m3ak {P} mn {V}(,|) bghit nsowel 3la (crédit|lcompte|lcarte)
(sba7 lkhir|msa lkhir|salam)(,|) {P} (hna|m3akom)(,|) wach (lcompte dyali khdam|lcarte wjdat|wsel lvirement) ?
bghit (nsift|nsifet|ndir virement d|n7ewwel) {mnt} (dh|dhs|drhm) l {P}(| daba| lyoum| 3afak)
(khoya|khti|mama|bba|rajli|mrati|weldi|bnti|sa7bi|sa7bti|3ammi|khali|jari) {P1} (sift|sifet|dar|sayfet) liya (virement|flous|7awala) w ma (wsel|wslatch|wsloch)
lvirement li ja mn 3nd {P} ma (banch|tla3ch) f lcompte
wach (wsel|wslat|tla3) (lvirement|l7awala|lflous|chi virement) (dyal|mn 3nd) {P} (had simana|lyoum|) ?
(bghit nzid|zid liya|zidou liya) {P} (bénéficiaire|f les bénéficiaires|f la liste) (f lapplication|)
(3tit|bghit ndir|drt) procuration l {PF} 3la lcompte dyali
3tit procuration l (bnti|weldi|khoya|mrati) {P1}(,|) wach daba (t9der tjbed|y9der yjbed) lflous ?
lcheque (dyal|li 3tani|li 3tatni) {PF} rje3 (bla provision|impayé)
(hadak|dak|wa7ed) (l'agent|lmowddaf|lconseiller|lcaissier) (smitou|smito|) {P1} (ma 3awnnich|ma bghach y3awnni|kan mzyan m3aya|gal liya nrje3 ghedda)
lmodir dyal lagence(,|) si {PN}(,|) (wa3dni b crédit|gal liya dossier m9boul)
(lalla|madame|mme) {PN} li f lguichet (3awnatni|galt liya nji lyoum)
bghit n7yed {P} mn (lcompte joint|les bénéficiaires|procuration)
(lflous|l7awala|lvirement) li (sift|sifet|sayfet) {P} (wslou|wslat|wsel)(,|) chokran
(mama|bba|jeddi|jedda) {P1} (bghat|bgha) (t7el|y7el) compte(,|) ach (khassha|khasso) (tjib|yjib) ?
rajli {P1} (mat|twafa) lah yr7mo(,|) kifach ndir l lcompte dyalo
(sift|sifto) lflous l rib {rib} dyal {P}
tel dyal (khti|khoya|mama|rajli) {P1} howa {tel}
lcompte dyal {PF} machi dyali(,|) ana ghir (mwekkel|wakil) 3lih
lkra kan(khelles|khlles)ha l moul dar(,|) {PF}(,|) kol chhar b virement
ch7al khass {P1} (ykhelles|tkhelles) bach (ydir|tdir) (carte|compte|crédit) ?
sa7bi {P1} gal liya bli (lfrais tzadou|kayn offre jdida)(,|) wach s7i7 ?
(sift|siftou) liya (code|lcode) f rqm dyal {P}(,|) {tel}
ana w {P} 3ndna compte joint(,|) bghina (nsddouh|nbdlou ladresse)
{P} hna(,|) (lconnexion|lwifi|la fibre) (t9ila|mat9t3a|ma khdamach) (bzaf|) (had liyam|mn lbare7)
bghit n7ewwel (labonnement|lforfait|lpuce) l smiyt {PF}
lpuce msjla 3la {P} machi 3liya(,|) kifach nbdelha ?
(technicien|ltechnicien) (smitou|smito|) {P1} ja w ma sleh walou
rqm {tel} dyal {P}(,|) 3afakom (rechargiwh|3awdo khdmoh)
(salam|slm), ana (mrid|deja client 3ndkom|khdam f lkharij|talib|msafer|mazal ma 7llit compte|ghir bghit nsowel)(,| w) bghit (nchouf solde|carte jdida|n3ref lfrais)
(salam|slm)(,|) hna (bghina|baghin) (nfet7o|n7ello) compte (pro|l charika|joint)
hna (mwdfin|khdamin) f (charika|société|lwizara)(,|) bghina (offre dyal salaire|crédit)
(merci|chokran|choukran) (bzaf|bezaf|khoya|khti|a sidi|lalla|3la lmosa3ada)(,|.|) (lah yr7em lwalidin|tahiyati|lah y7fdek|)
c (urgent|bon|pas normal|grave|trop|fini) (3afakom|svp|merci|)
ana (deja|dima|mazal|ghir|ba9i) (3ndi compte 3ndkom|kantsenna lcarte|ma fhemtch 3lach t9t3o liya)
wach lagence dyal {V} (m7lola|khdama) nhar (sebt|l7ed) ?
(ana|hna) f {V} daba(,|) wach n9der (nakhod lcarte|ndir opération) mn (hna|ay agence) ?
kayn chi (guichet|agence|GAB) f {Q} ?
bghit n7ewwel lcompte mn {V} l {V}
sakna f {Q}(,|) {V}(,|) bghit nbdel ladresse
(khlast|chrit) f {ORG} w t9t3o liya jouj merrat
(facture|lfactura) dyal {ORG} (tal3a bzaf|ma khlastch|t9t3at mn lcompte)
bghit nsift {mnt} dh l (fransa|spania|talian|lkharij)(,|) ch7al lfrais ?
(khoya|khti|mama|rajli) (sift|sifet|sayfet) liya flous w ma wsloch(,|) chno ndir ?
lvirement li ja mn 3nd (charika|lkhedma|la CNSS) ma banch f lcompte
(hadak|dak) (l'agent|lmowddaf) ma bghach y3awnni(,|) bghit ndir réclamation
(zid|zidou) liya (plafond|lplafond) dyal lcarte 3afak
lcheque li 3tani (lpatron|moul dar|lklyan) rje3 bla provision
(mama|bba) (bghat|bgha) (t7el|y7el) compte(,|) ach (khassha|khasso) (tjib|yjib) ?
lmodir dyal lagence wa3dni b crédit(,|) fin wsel ?
ana li 3eyyet lbare7(,|) ba9i ma jawbni 7ed
(sba7 lkhir|msa lkhir|salam)(,|) wach (lcompte dyali khdam daba|lcarte wjdat|wsel lvirement) ?
(allo|alo)(,|) lcarte ma bghatch tkhdem f (lguichet|TPE|internet)
(wakha|safi|mzyan)(,|) ghadi nji ghedda l lagence (nchallah|)
ana mrid w ma n9derch nji(,|) wach momkin ndir procuration ?
(mar7ba|salam)(,|) bghit nsowel 3la crédit dyal (dar|tomobil|lconsommation)
ana (talib|mwddef|retraité|fellah)(,|) wach kayn chi compte bla frais ?
dima kaynin mochkil f lapplication nhar (l7ed|sebt)
lah y3tik sa7a 3la (lkhedma|lmosa3ada) (zwina|)
ch7al (lfrais|taman) dyal (lcarte visa|virement|tenue de compte) ?
(nsit|da3 liya) (lcode pin|lmot de passe|lcode dyal lapplication)(,|) kifach n3awdo ?
lcarte (tsr9at|da3t|tbloquat) (lbare7|had sba7)(,|) 3afakom (bloquiwha|7bsoha) (dghya|)
bghit (nbdel|nbeddel) rqm tel(,|) jdid howa {tel}
cin dyali {cin} w rib {rib}(,|) wach kafi bach (n7el compte|ndir virement) ?
t9t3o liya {mnt} dh bla sbab nhar {date}
réclamation {ref} ba9a ma t7ellat
rqm dyali {tel} t9ta3 mn lbare7
(lconnexion|lwifi|la fibre) (t9ila|mat9t3a) (bzaf|) had liyam(,|) chofo liya 7el
bghit (nrechargi|recharge) {mnt} dh f rqm {tel}
(technicien|ltechnicien) ja w ma sleh walou(,|) 3awdou sifto wa7ed akhor
wach kayn chi (forfait|offre) (jdid|rkhis) dyal internet ?
sakna f {RUE}(,|) {V}
lagence li 7da {ORG} f {Q} msdouda
khoya(,|) lah ykhelik(,|) ghir (jawbni|goul liya) wach (lcompte t7el|lcarte wjdat)
a sidi(,|) rah (3yit|t3eddebt) m3a had (lapplication|lbanka)
(wa7ed|chi) (klyan|client) gal liya bli kayn (offre|promotion) jdida
moul (dar|l7anout|charika) bgha (virement|chèque certifié)(,|) kifach ndir ?
""".strip().split("\n")

FRANCAIS = """
(Bonjour|Bonsoir), je m'appelle {PF}(,| et) (je souhaite|je voudrais) (ouvrir un compte|bloquer ma carte|prendre rendez-vous)
(Bonjour|Bonsoir|Bjr)(,|) {PF} à l'appareil(,|.) (j'appelle pour ma carte bloquée|je vous contacte au sujet d'un virement)
(Bonjour|Bjr|Salut)(,|) (c'est|ici|c) {P}(,|) (j'ai un problème avec l'application|je n'arrive plus à me connecter)
Je suis {PF}, (titulaire du compte|client depuis 2018|gérant de la société)
{PF}(,| -|:) (client depuis 2015|titulaire du compte {num}|demande de relevé annuel|réclamation)
(Je conteste ce prélèvement|Merci de me rappeler|Dans l'attente de votre retour)(.|,) (Cordialement|Bien à vous|Bien cordialement|Salutations|Merci d'avance)(,|.|,⏎|⏎|) {PF}
(Cordialement|Bien à vous|Merci|Respectueusement)(,|.|⏎) {PF}
Je vous écris de la part de {PF}(,|) (hospitalisé en ce moment|actuellement à l'étranger|mon père)
Merci de (créditer|débloquer|vérifier) le compte de {PF} (avant vendredi|rapidement|)
Le virement (de|émis par|reçu de) {PF} n'apparaît (toujours pas|pas sur mon compte)
(Votre conseiller|Votre conseillère|Le guichetier|La directrice d'agence|Votre collègue) {P} m'(a|avait) (promis un rappel|dit de repasser|mal renseigné)
Pouvez-vous ajouter (mon épouse|mon mari|ma fille|mon fils|mon associé) {PF} (sur le compte|comme mandataire|comme bénéficiaire) ?
J'ai (déposé|encaissé|reçu) un chèque (émis par|de|signé par) {PF} (lundi dernier|hier|le {date})
(Mon fils|Ma fille|Mon père|Ma mère|Mon frère) {P1} (souhaite ouvrir un livret|a perdu sa carte|est décédé le mois dernier)
(M.|Mme|Mlle|Monsieur|Madame|Dr) {PN} (m'a reçu hier|suit mon dossier|est mon conseiller)
Dossier suivi par {PF}(,|) agence {V}
Je souhaite faire un virement de {mnt} DH à {PF}(,|) RIB {rib}
Nom : {PN}⏎Prénom : {P1}⏎CIN : {cin}
Nom et prénom : {PF}(,|⏎)Téléphone : {tel}
Bénéficiaire : {PF}(,|) montant : {mnt} DH
Je soussigné {PF}, (titulaire|détenteur) de la CIN {cin}, (demande|sollicite) la clôture de mon compte
procuration (en faveur de|au nom de|pour) {PF}
le compte est au nom de {PF}
de la part de {PF}(,|) pour le dossier (de crédit|n° {ref})
C'est encore {P}(,|) j'ai oublié de préciser (le montant|mon numéro) : {mnt}
{PF} - (demande de chéquier|opposition carte|changement d'adresse)
Je partage ce compte avec {PF}(,|) (elle|il) doit pouvoir signer aussi
La carte de {PF} a été avalée par le guichet de {Q}
(Bonjour|Bonsoir), (je souhaite|je voudrais) (ouvrir un compte|bloquer ma carte|prendre rendez-vous)(.|, merci.)
(Bonjour|Bjr), client depuis (2015|dix ans|longtemps)(,|) je conteste ces frais
(Cordialement|Bien à vous|Merci d'avance)(,|.) (et merci pour votre réactivité|)
Merci de créditer le compte avant (vendredi|la fin du mois)
(Votre conseiller|Votre conseillère|Le guichetier) m'avait promis un rappel(,|) toujours rien
C'est encore moi(,|) j'ai oublié de préciser le montant : {mnt} DH
Pouvez-vous ajouter (mon épouse|mon mari|ma fille) sur le compte ?
Je suis (étudiant|retraité|salarié|vraiment déçu|à l'étranger) et je (cherche une carte sans frais|veux clôturer mon compte)
Je suis à {V} (cette semaine|) et mon agence est à {V}
(Mon fils|Ma fille) souhaite ouvrir un livret jeune(,|) quelles pièces fournir ?
Demande de relevé annuel pour ma déclaration
Quels sont les frais (d'un virement international|de tenue de compte|de la carte Visa) ?
Ma carte a été (avalée|bloquée|refusée) (hier soir|ce matin) (au guichet de {Q}|chez {ORG}|)
Le prélèvement {ORG} de {mnt} DH du {date} est en double
Mon numéro est le {tel}(,|) ma CIN {cin}
Ma réclamation {ref} est toujours ouverte
J'habite {RUE}(,|) {Q}(,|) {V}
L'agence de {Q} est-elle ouverte le samedi ?
Je n'arrive pas à me connecter à l'application depuis (hier|la mise à jour)
Merci beaucoup pour votre aide, bonne journée
""".strip().split("\n")

ARABE = """
السلام عليكم، اسمي {PF}(،| و) (أريد|بغيت) (فتح حساب|تغيير رقم الهاتف|معرفة رصيدي)
(سلام|السلام عليكم)، سميتي {P} (وبغيت|بغيت) (نشوف الحساب|نبدل الكارط|نحل كونط)
(أنا|انا) {PF}(،|) (صاحب الحساب|زبون عندكم|عندي مشكل في التطبيق)
(معاك|معاكم) {P}(،|) (بغيت نسول على الكريدي|الكارط ما خدامش|واش وصل التحويل)
{PF}(،|.) (أريد معرفة رصيد حسابي|رقم بطاقتي الوطنية {cin}|بغيت نبدل العنوان)
(المرجو الاتصال بي|في انتظار ردكم)(،|.) (شكرا|شكرا لكم|تحياتي|مع تحياتي|بارك الله فيكم)(،|.|) {PF}
(شكرا|شكرا لكم|تحياتي)(،|.|) {PF}
(أريد|بغيت) (تحويل|نصيفط) {mnt} درهم (إلى|ل) {PF}
(خويا|ختي|ماما|با|راجلي|مراتي|ولدي|بنتي|صاحبي) {P1} (صيفط|صيفطات|دار) ليا (الفلوس|حوالة|تحويل) وما (وصلوش|وصلاتش)
التحويل (الوارد من|المرسل من طرف|ديال) {PF} لم يظهر في حسابي
(أريد إضافة|زيد ليا) {PF} (إلى قائمة المستفيدين|فالمستفيدين)
(والدي|والدتي|أخي|زوجي|ابني) {PF} (يريد فتح حساب|توفي الشهر الماضي|فقد بطاقته)
الشيك (ديال|الصادر عن) {PF} رجع (بلا رصيد|بدون مؤونة)
(السيد|السيدة|الأستاذ) {PN} (استقبلني أمس|هو مستشاري|وعدني بالاتصال)
الموظف {P1} (ما عاونيش|كان مزيان معايا|قال ليا نرجع غدا)
الحساب (باسم|مسجل باسم) {PF}
درت وكالة ل {PF} على الحساب ديالي
{P} كيهدر معاكم(،|) (الكونيكسيون ثقيلة|الكارط تبلوكات|بغيت موعد)
(السلام عليكم|سلام)، (أريد|بغيت) (معرفة|نعرف) (رصيد حسابي|الرصيد ديالي|شحال بقا ليا)
واش الوكالة ديال {V} خدامة نهار السبت؟
(بطاقتي|الكارط ديالي) (ضاعت|تسرقات|تبلوكات)، (المرجو إيقافها|عافاكم بلوكيوها)
التطبيق (لا يعمل|ما خدامش) منذ (أمس|البارح)
شكرا (لكم|بزاف) على (المساعدة|الخدمة)
(خويا|ماما|راجلي) (صيفط|صيفطات) ليا الفلوس وما وصلوش
أريد (إضافة مستفيد جديد|فتح حساب جديد|موعدا في الوكالة)
(والدتي|والدي) (تريد|يريد) فتح حساب، ما هي الوثائق المطلوبة؟
كم (هي رسوم|تكلفة) (البطاقة|التحويل الدولي)؟
انا (مريض|مسافر|طالب|زبون قديم) وبغيت (نعرف|نسول) على (الكريدي|الحساب)
(بغيت|أريد) (نبدل|تغيير) رقم الهاتف، الرقم الجديد {tel}
رقم بطاقتي الوطنية {cin} (ورقم حسابي|و الريب) {rib}
ساكن في {Q}، {V} وأريد تغيير العنوان
خلصت في {ORG} وتقطعو ليا جوج مرات
بغيت نسول على الكارط واش وصلات
الموظف ما عاونيش، بغيت ندير شكاية
""".strip().split("\n")

MIXTE = """
(Bonjour|Salam|Bjr)(,|) (hna|ana|c|ici) {P}(,|) j'ai un (souci|problème) m3a (lapplication|la carte|le virement)
svp le virement dyal {P} (rah|) mazal ma wsel
(merci d'avance|merci bcp|cordialement)(,|.|) {P}
(ma femme|mon mari|mon frère|ma mère) {P1} (bghat|bgha) carte (dyalha|dyalo)(,|) c'est possible ?
3afak c pour {P}(,|) la carte (dyalha|dyalo) (expirée|bloquée)
(bjr|slt|salam) c {P}(,|) dossier crédit en attente
salam, je veux (bloquer ma carte|ouvrir un compte|faire une réclamation) svp(,|.) smiti {P}
j'ai envoyé {mnt} dh l {P} w ma wslatch
le chèque dyal {PF} t rejeta
(bonjour|salam) ana {PF}(,|) (client|cliente) 3ndkom mn 2019
le bénéficiaire howa {PF}(,|) rib dyalo {rib}
mon conseiller {P1} gal liya nsift les documents par mail
(Bonjour|Salam)(,|) j'ai un (souci|problème) m3a (lapplication|la carte|le virement)
svp le virement rah mazal ma wsel
(ma femme|mon mari) (bghat|bgha) carte (dyalha|dyalo)(,|) c'est possible ?
bjr(,|) dossier crédit en attente depuis 3 semaines(,|) chno jdid ?
salam, je veux (bloquer ma carte|ouvrir un compte) svp
j'ai envoyé {mnt} dh l (fransa|mon frère) w ma wslatch
(bonjour|salam) ana (client|cliente) 3ndkom mn 2019 w bghit crédit
c pas normal(,|) t9t3o liya {mnt} dh pour rien
""".strip().split("\n")

GABARITS = ([("darija", g) for g in DARIJA] + [("fr", g) for g in FRANCAIS] + [("ar", g) for g in ARABE]
            + [("mixte", g) for g in MIXTE])
_RE_CHOIX = re.compile(r"\(([^()]*\|[^()]*)\)")
_RE_CASE = re.compile(r"\{(\w+)\}")
_PERSONNES = {"P", "P1", "PN", "PF"}


def vocabulaire_des_gabarits():
    """Les mots courants des gabarits : un nom inventé ne doit pas tomber dessus (« dar », « compte »)."""
    mots = set(mots_courants.TOUS)
    for _, g in GABARITS + [(langue, g) for langue, cadres in COURTS.items() for g in cadres]:
        for m in re.findall(r"[^\W\d_]+", _RE_CASE.sub(" ", g)):
            mots.add(listes.norm(m))
    return mots


def noms_des_jeux_de_test():
    interdits = set()
    for f in sorted((RACINE / "data").glob("jeu_test_*.jsonl")):
        for ligne in f.read_text(encoding="utf-8").splitlines():
            for e in json.loads(ligne)["entites"]:
                if e["type"] == "NOM":
                    interdits |= {listes.norm(m) for m in re.findall(r"[^\W_]+", e["valeur"])}
    return interdits - listes.PARTICULES


def remplir(rng, tirage, langue, gabarit, budget=None):
    """Un gabarit -> (texte, spans). Les positions sont calculées pendant l'assemblage : jamais de recherche après coup.
    budget : nombre de mots ordinaires à glisser dans le message (None = au hasard, 0 pour un message court)."""
    while _RE_CHOIX.search(gabarit):
        gabarit = _RE_CHOIX.sub(lambda m: rng.choice(m.group(1).split("|")), gabarit, count=1)
    gabarit = gabarit.replace("⏎", "\n")
    minuscules = rng.random() < (0.35 if langue in ("darija", "mixte") else 0.12)
    sans_espace = rng.random() < 0.06
    texte, spans, pos = "", [], 0
    if budget is None:
        budget = rng.choice([1, 1, 2, 3]) if rng.random() < 0.6 else 0   # mots ordinaires à glisser dans ce message

    def ajouter(litteral):
        nonlocal texte, budget
        litteral = re.sub(r" {2,}", " ", litteral)
        litteral = re.sub(r" ([,.،])", r"\1", litteral)
        if "\n" not in litteral:
            morceaux, sortie = litteral.split(" "), []
            for i, m in enumerate(morceaux):
                # Juste après un nom, un mot ordinaire apprend au modèle où le nom s'arrête (« tilila kat3eyyet »).
                apres_nom = i == 1 and morceaux[0] == "" and spans and spans[-1][1] == len(texte)
                if budget and m and i > 0 and rng.random() < (0.15 if apres_nom else 0.05):
                    sortie.append(mots_courants.mot(rng, langue))
                    budget -= 1
                if m.isalpha() and len(m) >= 5 and rng.random() < 0.015:
                    m = mots_courants.faute(rng, m)
                elif langue != "ar" and m.isalpha() and m.islower() and len(m) >= 4 and rng.random() < 0.02:
                    m = m.capitalize()                      # « Solde », « Carte » : une majuscule ne fait pas un nom
                sortie.append(m)
            litteral = " ".join(sortie)
        if minuscules:
            litteral = litteral.lower()
        if sans_espace:
            litteral = litteral.replace(", ", ",")
        if not texte:
            litteral = litteral.lstrip(" ,.")
        texte += litteral

    for m in _RE_CASE.finditer(gabarit):
        ajouter(gabarit[pos:m.start()])
        nom = m.group(1)
        if nom in _PERSONNES:
            valeur, etiquette = tirage.personne(nom, langue, minuscules), "PER"
        else:
            valeur, etiquette = valeur_simple(rng, nom, langue)
        if etiquette:
            spans.append([len(texte), len(texte) + len(valeur), etiquette])
        texte += valeur
        pos = m.end()
    ajouter(gabarit[pos:])
    texte = texte.rstrip(" ")
    if rng.random() < 0.15:
        fin = len(texte.rstrip(" .?!؟"))
        if all(s[1] <= fin for s in spans):
            texte = texte[:fin]
    return majuscules(rng, langue, texte), spans


def majuscules(rng, langue, texte):
    """Parfois tout le message en capitales, parfois une majuscule au premier mot (« Bghit nchouf solde »)."""
    if not texte or langue == "ar":
        return texte
    if rng.random() < 0.04 and len(texte.upper()) == len(texte):
        return texte.upper()
    if texte[0].islower() and rng.random() < (0.3 if langue == "fr" else 0.15):
        return texte[0].upper() + texte[1:]
    return texte


GABARITS_AVEC_NOM = [g for g in GABARITS if any("{" + c + "}" in g[1] for c in _PERSONNES)]
GABARITS_SANS_NOM = [g for g in GABARITS if g not in GABARITS_AVEC_NOM]


# ---------------------------------------------------------------------------------------------------
# 4. Messages très courts.  {X} = un nom OU un mot ordinaire, à la même place.  {X1} = pareil, avec un prénom.
#    {P}, {P1}, {PN}, {PF} = toujours un nom.  {verbe} = un verbe de darija.  {mot} = un mot ordinaire.
#    « 6* » devant un cadre = tiré six fois plus souvent.
# ---------------------------------------------------------------------------------------------------
# Le besoin, mesuré le 27 décembre 2026 : le modèle entraîné donnait 0,0003 à « ana yufitran » et 0,04 à « انا زلتان ».
# Dans ses données, un message de deux mots était toujours fait de mots ordinaires (« ana mrid », « c urgent ») ; un nom
# venait toujours avec une demande derrière. Il avait appris « message court = pas de nom ».
# La solution : les mêmes cadres, remplis une fois par un nom, une fois par un mot ordinaire (« ana sifaw », « ana
# mrid »). Rien d'autre que le mot ne dit lequel des deux c'est : le modèle doit apprendre le vocabulaire.
COURTS = {
    "darija": """
8* (ana|ana|ana|ana|hna|hna|c|c|c|moi|moi|moi c|hada|hadi|m3ak|m3ak|m3akom|rani|ana hada|ana hiya) {X}
4* (salam|slm|salam 3likom|ahlan|bjr|bonjour|allo|alo|mar7ba|sba7 lkhir|msa lkhir|cc|salut)(,|) (ana|ana|c|hna|m3ak|m3akom|hada|hadi|moi) {X}
3* (salam|slm|salam 3likom|ahlan|bjr|bonjour|allo|allo|alo|mar7ba|sba7 lkhir|msa lkhir)(,|) {X}
4* {X} (m3ak|m3ak|m3akom|m3akom|hna|hna|kat3eyyet|kay3eyyet|kayhder|kathder|kayhder m3akom|kathder m3akom|3la lkhet)
2* (allo|alo|salam|slm|bjr)(,|) {X} (m3ak|m3akom|hna|kat3eyyet|kay3eyyet|kayhder m3akom|kathder m3akom)
{X} (hna|m3ak|m3akom|kat3eyyet|kayhder|kathder)(,|.) (wach lcarte wjdat|lcarte ma khdamach|bghit rdv|wach wsel lvirement|3ndi so2al)( ?|)
2* {X}
(ana|c|hna|m3ak|moi|) {P1} (weld|wld|ould|bent|bnt|bint|ben) {PN}
(ana|c|hna|m3ak|moi|) {P1} (weld|wld|ould|bent|bnt|bint) {P1}
(ana|hada|hadi|c|rah|) (weld|bent|bnt|wld) (khti|khoya|3ammi|khali|lblad|nass|l7ouma|jarna|lmodir|moul dar|3ammti|khalti)(| {mot})
(ana|c|hna|m3ak) {X} (mn|men) {V}
(ana|c|hna) {X}(,|) (mol|moul) (lcompte|lcarte|réclamation|dossier|lcrédit)
6* (lah y3tik sa7a|lah y3tik sa7a|lah y7fdek|lah ykhelik|chokran|choukran|chokran bzaf|merci|merci bzaf|tahiyati|bslama|beslama|wakha|safi|barak lah fik|lah yr7em lwalidin|wakha chokran|lah y3tik sa7a 3la lkhedma|lah y3tik sa7a 3la lmosa3ada|chokran 3la lmosa3ada|lah y7fdek a khoya|merci khoya|nchallah)(,|.| -|) {X}
3* (khoya|khti|mama|bba|rajli|mrati|weldi|bnti|sa7bi|sa7bti|3ammi|khali|jari|jarti|jeddi|jedda|lwalid|lwalida) {X1} (ma wslatch liha lcarte|ma wslouch lflous|bgha y7el compte|bghat t7el compte|3ndha mochkil f lcarte|3ndo mochkil f lcompte|t9t3o lih lflous|bghat carte jdida|gal liya nji 3ndkom|galt liya n3eyyet likom|da3t lih lcarte|tsr9at liha lcarte|sift liya flous|ma jawbch|kayn f lkharij|mrid w ma y9derch yji|bgha crédit|khassha rib|ma 3ndouch compte)
2* (khoya|khti|mama|bba|rajli|mrati|weldi|bnti|sa7bi|sa7bti|3ammi|khali|jari) {X1} {verbe} (lcarte|lflous|liya|lcompte|m3akom|)
(khoya|khti|mama|bba|rajli|mrati|weldi|bnti|sa7bi|sa7bti) {X1}
""",
    "fr": """
5* (c'est|c'est|ici|moi c'est|c|je suis|je suis|moi) {X}
2* (Bonjour|Bonsoir|Bjr|Salut|Allo|bonjour|bonsoir|bjr|salut|allo)(,|) (c'est|ici|moi c'est|c|je suis) {X}
2* (Bonjour|Bonsoir|Bjr|Salut|Allo|bonjour|bonsoir|bjr|salut|allo)(,|) {X}
2* {X} à l'appareil
(Bonjour|Bonsoir|bonjour|allo)(,|) {X} à l'appareil
4* (Merci|Cordialement|Cdlt|Bien à vous|Salutations|Merci d'avance|Bonne journée|merci|cordialement|cdlt|bien à vous|merci d'avance|bonne journée|à bientôt)(,|.|⏎| -|) {X}
{X}
(Mon fils|Ma fille|Mon père|Ma mère|Mon frère|Ma sœur|Mon mari|Ma femme|mon fils|ma fille|mon mari|ma femme) {X1} (a perdu sa carte|veut ouvrir un compte|n'a pas reçu son virement|a un problème avec l'application|est à l'étranger|ne peut pas se déplacer)
""",
    "mixte": """
3* (bjr|slt|salam|bonjour|cc|allo)(,|) (c|ana|hna|moi|ici|c'est) {X}( svp|)
3* (c|ana|hna|moi|ici) {X}
2* (merci d'avance|merci bcp|cordialement|cdlt|merci|chokran|bonne journée)(,|.|) {X}
{X} m3akom(,|) (svp|j'ai une question|)
(ma femme|mon mari|mon frère|ma mère|mon père|ma sœur) {X1} (bghat carte|bgha compte|ma wslouch lflous|3ndha un problème|)
""",
    "ar": """
6* (انا|انا|أنا|معاك|معاكم|هادا|هادي|هذا) {X}
3* (سلام|السلام عليكم|ألو|الو|مرحبا|صباح الخير)(،|) (انا|أنا|معاك|معاكم|هادا|هادي) {X}
2* (سلام|السلام عليكم|ألو|الو|مرحبا|صباح الخير)(،|) {X}
3* {X} (معاك|معاكم|معاكم|كيهدر معاكم|كتهدر معاكم|هنا)
(ألو|الو|سلام)(،|) {X} (معاك|معاكم|كيهدر معاكم|كتهدر معاكم)
{X}
4* (شكرا|شكرا لكم|شكرا بزاف|تحياتي|مع تحياتي|بارك الله فيكم|الله يحفظكم|بالسلامة|مع السلامة)(،|.|) {X}
3* (خويا|ختي|ماما|با|راجلي|مراتي|ولدي|بنتي|صاحبي|الوالد|الوالدة) {X1} (ما وصلاتش ليها الكارط|ما وصلوش الفلوس|بغا يحل كونط|بغات تحل كونط|عندها مشكل فالكارط|عندو مشكل فالحساب|تقطعو ليه الفلوس|بغات كارط جديدة|قال ليا نجي عندكم|ضاعت ليه الكارط|صيفط ليا الفلوس|ما جاوبش|كاين فالخارج|مريض وما يقدرش يجي)
(خويا|ختي|ماما|با|راجلي|مراتي|ولدي|بنتي|صاحبي) {X1}
(انا|أنا|) {P1} (ولد|بن|بنت|ابن) {PN}
""",
}
_RE_POIDS = re.compile(r"^(\d+)\* ")


def _cadres(bloc):
    """« 6* cadre » : ce cadre est tiré six fois plus souvent. Les cadres les plus courts pèsent le plus : c'est sur eux
    que le modèle se trompait."""
    out = []
    for ligne in bloc.strip().split("\n"):
        m = _RE_POIDS.match(ligne)
        out += [ligne[m.end():]] * int(m.group(1)) if m else [ligne]
    return out


COURTS = {langue: _cadres(bloc) for langue, bloc in COURTS.items()}
_RE_X = re.compile(r"\{X1?\}")


def _mot_a_la_place_d_un_nom(rng, langue):
    """Un mot ordinaire, parfois deux, parfois rien (« khti ma wslatch liha lcarte »)."""
    x = rng.random()
    if x < 0.12:
        return ""
    m = mots_courants.mot(rng, langue)
    return m + " " + mots_courants.mot(rng, langue) if x < 0.3 else m


def court(rng, tirage, part_nom=0.6):
    """Un message très court -> (texte, spans). Les cadres {X} reçoivent un nom (part_nom) ou un mot ordinaire."""
    langue = rng.choices(["darija", "fr", "ar", "mixte"], [52, 16, 20, 12])[0]
    gabarit = rng.choice(COURTS[langue])
    if rng.random() < part_nom:
        forme = rng.choices(["{P1}", "{PN}", "{PF}", "{P}"], [45, 25, 20, 10])[0]   # souvent un seul mot : « ana sifaw »
        gabarit = gabarit.replace("{X1}", "{P1}").replace("{X}", forme)
    else:
        gabarit = _RE_X.sub(lambda m: _mot_a_la_place_d_un_nom(rng, langue), gabarit)
    return remplir(rng, tirage, langue, gabarit, budget=0)


def exemple(rng, tirage, part_mots_seuls=0.15, part_avec_nom=0.62, part_courts=0.22):
    x = rng.random()
    if x < part_courts:                  # un message très court, avec un nom ou avec un mot ordinaire à sa place
        texte = ""
        while not texte.strip():
            texte, spans = court(rng, tirage)
    elif x < part_courts + part_mots_seuls:   # un message fait seulement de mots ordinaires
        langue = rng.choices(["darija", "fr", "ar", "mixte"], [50, 22, 13, 15])[0]
        return {"texte": majuscules(rng, langue, mots_courants.phrase(rng, langue)), "spans": []}
    else:
        langue, gabarit = rng.choice(GABARITS_AVEC_NOM if rng.random() < part_avec_nom else GABARITS_SANS_NOM)
        texte, spans = remplir(rng, tirage, langue, gabarit)
        if rng.random() < 0.2:   # deux demandes dans le même message : le nom se retrouve au milieu
            proches = [g for g in GABARITS if g[0] == langue]
            t2, s2 = remplir(rng, tirage, langue, rng.choice(proches)[1])
            sep = rng.choice([" ", ". ", "\n", ", ", " w " if langue == "darija" else " "])
            if texte[-1:] in ".?!؟" and sep in (". ", ", "):
                sep = " "
            decalage = len(texte) + len(sep)
            texte, spans = texte + sep + t2, spans + [[d + decalage, f + decalage, e] for d, f, e in s2]
    for d, f, _ in spans:   # garde-fou : une étiquette ne commence ni ne finit par un espace
        assert texte[d:f].strip() == texte[d:f] and f > d, (texte, d, f)
    return {"texte": texte, "spans": spans}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=14000)
    ap.add_argument("--dev", type=int, default=600)
    ap.add_argument("--graine", type=int, default=1)
    ap.add_argument("--dossier", default=str(RACINE / "runs" / "ner"))
    ap.add_argument("--courts", type=float, default=0.22,
                    help="part de messages très courts (partie 4). 0 : des messages longs seulement, comme les données du "
                         "premier modèle (24 décembre 2026)")
    args = ap.parse_args()

    rng = random.Random(args.graine)
    interdits = noms_des_jeux_de_test()
    tirage = Noms(rng, interdits, vocabulaire_des_gabarits())
    dossier = Path(args.dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    vus = {}
    for nom, combien in (("train", args.n), ("dev", args.dev)):
        lignes = []
        while len(lignes) < combien:
            e = exemple(rng, tirage, part_courts=args.courts)
            # Un message avec un nom n'apparaît qu'une fois. Un message sans nom peut revenir trois fois :
            # il y a moins de façons de l'écrire, et le modèle doit en voir assez.
            limite = 1 if any(s[2] == "PER" for s in e["spans"]) else 3
            if vus.get(e["texte"], 0) >= limite:
                continue
            vus[e["texte"]] = vus.get(e["texte"], 0) + 1
            lignes.append(e)
        (dossier / f"{nom}.jsonl").write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in lignes) + "\n", encoding="utf-8")
        avec = sum(any(s[2] == "PER" for s in e["spans"]) for e in lignes)
        distincts = len({e["texte"][s[0]:s[1]].lower() for e in lignes for s in e["spans"] if s[2] == "PER"})
        print(f"{nom} : {len(lignes)} messages, {avec} avec un nom ({100 * avec // len(lignes)} %), {distincts} noms différents")
        petits = [e for e in lignes if len(e["texte"].split()) <= 3]
        print(f"   dont {len(petits)} de trois mots au plus : {sum(any(s[2] == 'PER' for s in e['spans']) for e in petits)} avec un nom, "
              f"{sum(not any(s[2] == 'PER' for s in e['spans']) for e in petits)} sans")
    print(f"{len(GABARITS)} gabarits, {sum(len(set(c)) for c in COURTS.values())} cadres courts, {len(interdits)} mots de noms écartés (jeux de test)")
