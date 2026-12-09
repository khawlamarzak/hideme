# fabrique les messages
"""

Générateur du jeu de test HIDEme (version 0, par gabarits).

Principe :
- des gabarits de messages avec des trous, ex. "Salam, smiti {NOM}, CIN dyali {CIN}" ;
- des listes et des générateurs qui remplissent les trous avec des valeurs INVENTÉES ;
- les positions (début, fin) de chaque valeur sont calculées pendant le remplissage,
  donc l'annotation est exacte, sans erreur humaine.

Sortie : un fichier JSONL. Une ligne = un message.
{
  "id": 1,
  "domaine": "banque" | "telecom",
  "langue": "fr" | "darija" | "ar" | "mixte",
  "texte": "...",
  "entites": [ {"debut": 13, "fin": 25, "type": "NOM", "valeur": "Karim Alaoui"}, ... ],
  "pieges":  [ {"debut": 40, "fin": 50, "type": "NUM_CLIENT", "valeur": "CL12345678"}, ... ],
  "gabarit": "B09"
}

- "entites" : les données personnelles que le bouclier DOIT masquer.
- "pieges"  : les valeurs qui ressemblent à des données personnelles mais qui ne le sont pas.
              Le bouclier NE DOIT PAS les masquer. Elles servent à compter les fausses alertes.

Règle du projet : aucune vraie donnée. Tout est inventé ou généré au hasard.
Les e-mails utilisent des domaines réservés (example.ma, example.com).

Usage :
    python data/generer_jeu_test.py                 # 50 messages, graine 42
    python data/generer_jeu_test.py --n 200 --seed 7
"""

import argparse
import json
import random
import re
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. Listes (toutes inventées ou génériques)
# ---------------------------------------------------------------------------

PRENOMS_LATIN = [
    "Karim", "Youssef", "Fatima Zahra", "Khadija", "Salma", "Nadia", "Hamid",
    "Mohamed", "Amine", "Omar", "Zineb", "Imane", "Soukaina", "Rachid",
    "Abdellah", "Hajar", "Meryem", "Ayoub", "Anas", "Siham",
]
NOMS_LATIN = [
    "Alaoui", "Bennani", "El Idrissi", "Tazi", "Berrada", "Amrani", "Chraibi",
    "Ouazzani", "Benjelloun", "Fassi", "El Mansouri", "Lahlou", "Kettani",
    "Ait Ahmed", "Bouazza", "Saidi", "Hajji", "Zerouali", "Naciri", "El Khattabi",
]
# Variantes arabizi (écriture SMS) de quelques prénoms et noms.
PRENOMS_ARABIZI = ["krim", "youssef", "fatima zahra", "khadija", "salma", "7amid",
                   "mo7amed", "amine", "3omar", "zineb", "imane", "soukaina", "rachid",
                   "3abdellah", "hajar", "meryem", "ayoub", "anas", "siham", "simo"]
NOMS_ARABIZI = ["3alaoui", "bennani", "l idrissi", "tazi", "berrada", "3amrani",
                "chraibi", "ouazzani", "benjelloun", "fassi", "lmansouri", "la7lou",
                "kettani", "ait a7med", "bou3azza", "sa3idi", "7ajji", "zerouali",
                "naciri", "lkhattabi"]
NOMS_ARABE = [
    "كريم العلوي", "فاطمة الزهراء بناني", "خديجة التازي", "يوسف الإدريسي",
    "سلمى الشرايبي", "نادية الوزاني", "حميد برادة", "محمد العمراني",
    "أمين بنجلون", "زينب الفاسي", "إيمان المنصوري", "رشيد لحلو",
    "هاجر الكتاني", "أيوب آيت أحمد", "أنس بوعزة", "سهام السعيدي",
]

VILLES = ["Casablanca", "Rabat", "Tanger", "Marrakech", "Fès", "Agadir", "Salé",
          "Kénitra", "Oujda", "Tétouan", "Meknès", "El Jadida"]
VILLES_DARIJA = ["Casa", "Rbat", "Tanja", "Kech", "Fas", "Agadir", "Sla", "Qnitra",
                 "Wajda", "Titwan", "Meknes", "Jdida"]
VILLES_ARABE = ["الدار البيضاء", "الرباط", "طنجة", "مراكش", "فاس", "أكادير", "سلا",
                "القنيطرة", "وجدة", "تطوان", "مكناس", "الجديدة"]

QUARTIERS = ["Maarif", "Agdal", "Gueliz", "Hay Riad", "Hay Salam", "Derb Sultan",
             "Ain Sebaa", "Hay Mohammadi", "Sidi Bernoussi", "Hay Hassani",
             "Oulfa", "Bourgogne", "Yacoub El Mansour", "Malabata"]
RUES = ["rue Ibn Sina", "zanqat Atlas", "rue 12", "avenue Hassan II", "bd Zerktouni",
        "rue Al Massira", "derb Lkbir", "zanqa 5", "lot Al Amal", "rue Oued Sebou"]
RESIDENCES = ["résidence Yasmine", "résidence Al Amal", "imm Nour", "résidence Zahra",
              "imm 14 lot Anfa"]

# Préfixes de CIN (région de première délivrance). Liste partielle, inventée pour le test
# à partir de préfixes vus dans des sources publiques. Un seul objectif : avoir des
# lettres plausibles. Le détecteur ne doit PAS dépendre de cette liste.
PREFIXES_CIN = ["A", "AA", "AB", "AC", "AD", "AE", "B", "BE", "BH", "BJ", "BK", "BL",
                "C", "CD", "D", "E", "EE", "F", "G", "GM", "H", "I", "J", "JB", "K",
                "KB", "L", "M", "N", "P", "Q", "R", "S", "T", "U", "V", "W", "X", "Z"]

CODES_BANQUE = ["007", "011", "013", "021", "022", "023", "157", "181", "230", "350"]

MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
           "septembre", "octobre", "novembre", "décembre"]

# ---------------------------------------------------------------------------
# 2. Générateurs de valeurs (une fonction par type)
# ---------------------------------------------------------------------------

def chiffres(n, rng):
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


def gen_nom(rng, langue):
    if langue == "ar":
        return rng.choice(NOMS_ARABE)
    if langue == "darija" and rng.random() < 0.5:
        return f"{rng.choice(PRENOMS_ARABIZI)} {rng.choice(NOMS_ARABIZI)}"
    return f"{rng.choice(PRENOMS_LATIN)} {rng.choice(NOMS_LATIN)}"


def gen_cin(rng, langue=None):
    """1 à 2 lettres + 6 chiffres, premier chiffre non nul. Variantes d'écriture."""
    base = rng.choice(PREFIXES_CIN) + str(rng.randint(1, 9)) + chiffres(5, rng)
    forme = rng.random()
    if forme < 0.15:
        return base.lower()
    if forme < 0.25:
        return base[:len(base) - 6] + " " + base[-6:]
    return base


def gen_tel(rng, langue=None):
    """Plan à 10 chiffres : 06/07 mobile, 05 fixe. Variantes d'écriture courantes."""
    prefixe = rng.choice(["06", "06", "06", "07", "07", "05"])
    reste = chiffres(8, rng)
    national = prefixe + reste
    forme = rng.random()
    if forme < 0.40:
        return national
    if forme < 0.60:
        return " ".join(national[i:i + 2] for i in range(0, 10, 2))
    if forme < 0.70:
        return ".".join(national[i:i + 2] for i in range(0, 10, 2))
    if forme < 0.85:
        return "+212" + national[1:]
    if forme < 0.93:
        return "+212 " + national[1] + " " + " ".join(reste[i:i + 2] for i in range(0, 8, 2))
    return "00212" + national[1:]


def cle_rib(corps22):
    """Clé RIB : 97 - ((22 premiers chiffres x 100) mod 97). Testée sur 4 RIB publics."""
    return f"{97 - (int(corps22) * 100) % 97:02d}"


def gen_rib_brut(rng):
    corps = rng.choice(CODES_BANQUE) + chiffres(3, rng) + chiffres(16, rng)
    return corps + cle_rib(corps)


def gen_rib(rng, langue=None):
    rib = gen_rib_brut(rng)
    if rng.random() < 0.25:
        # groupes : banque, ville, compte, clé
        return f"{rib[:3]} {rib[3:6]} {rib[6:22]} {rib[22:]}"
    return rib


def iban_check(pays, bban):
    """Chiffres de contrôle IBAN (ISO 13616, modulo 97)."""
    lettres = {chr(ord("A") + i): str(10 + i) for i in range(26)}
    chaine = bban + "".join(lettres[c] for c in pays) + "00"
    return f"{98 - int(chaine) % 97:02d}"


def gen_iban(rng, langue=None):
    bban = gen_rib_brut(rng)
    iban = "MA" + iban_check("MA", bban) + bban
    if rng.random() < 0.5:
        return " ".join(iban[i:i + 4] for i in range(0, 28, 4))
    return iban


def luhn_complete(partiel):
    """Ajoute le chiffre de contrôle de Luhn à une suite de chiffres."""
    total = 0
    for i, c in enumerate(reversed(partiel)):
        d = int(c)
        if i % 2 == 0:  # positions qui seront doublées une fois le chiffre de contrôle ajouté
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return partiel + str((10 - total % 10) % 10)


def gen_carte(rng, langue=None):
    """16 chiffres, valides au sens de Luhn. Numéros aléatoires, jamais réels."""
    num = luhn_complete(rng.choice(["4", "5"]) + chiffres(14, rng))
    forme = rng.random()
    if forme < 0.5:
        return " ".join(num[i:i + 4] for i in range(0, 16, 4))
    if forme < 0.6:
        return "-".join(num[i:i + 4] for i in range(0, 16, 4))
    return num


def gen_cnss(rng, langue=None):
    """Longueur incertaine (8 à 10 selon les sources). On génère 9, parfois 8 ou 10."""
    n = rng.choice([9, 9, 9, 9, 8, 10])
    num = str(rng.randint(1, 9)) + chiffres(n - 1, rng)
    if n == 9 and rng.random() < 0.2:
        return f"{num[:3]} {num[3:6]} {num[6:]}"
    return num


def gen_email(rng, langue=None):
    p = rng.choice(PRENOMS_LATIN).lower().replace(" ", "")
    n = rng.choice(NOMS_LATIN).lower().replace(" ", "")
    forme = rng.choice([f"{p}.{n}", f"{p}_{n}", f"{p[0]}{n}", f"{n}{rng.randint(1, 99)}"])
    return f"{forme}@{rng.choice(['example.ma', 'example.com', 'example.org'])}"


def gen_date_naissance(rng, langue=None):
    j, m, a = rng.randint(1, 28), rng.randint(1, 12), rng.randint(1960, 2006)
    forme = rng.random()
    if forme < 0.4:
        return f"{j:02d}/{m:02d}/{a}"
    if forme < 0.6:
        return f"{j:02d}-{m:02d}-{a}"
    if forme < 0.75:
        return f"{a}-{m:02d}-{j:02d}"
    if forme < 0.9:
        return f"{j} {MOIS_FR[m - 1]} {a}"
    return f"{j:02d}/{m:02d}/{str(a)[2:]}"


def gen_adresse(rng, langue=None):
    if langue == "ar":
        return f"{rng.randint(1, 120)} {rng.choice(['زنقة', 'شارع', 'درب'])} {rng.choice(['الأطلس', 'ابن سينا', 'الحسن الثاني', 'المسيرة'])}، {rng.choice(['المعاريف', 'أكدال', 'حي الرياض', 'حي السلام'])}، {rng.choice(VILLES_ARABE)}"
    ville = rng.choice(VILLES_DARIJA if langue == "darija" else VILLES)
    forme = rng.random()
    if forme < 0.4:
        return f"{rng.randint(1, 120)} {rng.choice(RUES)}, {rng.choice(QUARTIERS)}, {ville}"
    if forme < 0.7:
        return f"{rng.choice(RESIDENCES)} appt {rng.randint(1, 40)}, {rng.choice(QUARTIERS)}, {ville}"
    if forme < 0.85:
        return f"{rng.choice(QUARTIERS)} {ville}"
    return f"{rng.choice(RUES)} n°{rng.randint(1, 99)} {rng.choice(QUARTIERS).lower()} {ville.lower()}"


# Pièges : valeurs NON personnelles qui ressemblent à des données personnelles.
def gen_num_client(rng, langue=None):
    return "CL" + chiffres(8, rng)


def gen_ref_virement(rng, langue=None):
    return "2026" + f"{rng.randint(1, 12):02d}" + f"{rng.randint(1, 28):02d}" + chiffres(4, rng)


def gen_num_reclamation(rng, langue=None):
    return "REC-" + chiffres(6, rng)


def gen_num_cheque(rng, langue=None):
    return str(rng.randint(1, 9)) + chiffres(6, rng)


def gen_code_agence(rng, langue=None):
    return chiffres(3, rng)


def gen_num_contrat(rng, langue=None):
    return "CT" + chiffres(9, rng)


def gen_ville_seule(rng, langue=None):
    if langue == "ar":
        return rng.choice(VILLES_ARABE)
    if langue == "darija":
        return rng.choice(VILLES_DARIJA)
    return rng.choice(VILLES)


def gen_date_rdv(rng, langue=None):
    j, m = rng.randint(1, 28), rng.randint(1, 12)
    if rng.random() < 0.5:
        return f"{j:02d}/{m:02d}"
    return f"{j} {MOIS_FR[m - 1]}"


def gen_montant(rng, langue=None):
    return str(rng.choice([50, 100, 200, 500, 1000, 1500, 2500, 4000]))


ENTITES = {
    "NOM": gen_nom, "CIN": gen_cin, "TEL": gen_tel, "RIB": gen_rib, "IBAN": gen_iban,
    "CARTE": gen_carte, "CNSS": gen_cnss, "EMAIL": gen_email, "DATE": gen_date_naissance,
    "ADRESSE": gen_adresse,
}
PIEGES = {
    "NUM_CLIENT": gen_num_client, "REF_VIREMENT": gen_ref_virement,
    "NUM_RECLAMATION": gen_num_reclamation, "NUM_CHEQUE": gen_num_cheque,
    "CODE_AGENCE": gen_code_agence, "NUM_CONTRAT": gen_num_contrat,
    "VILLE_SEULE": gen_ville_seule, "DATE_RDV": gen_date_rdv, "MONTANT": gen_montant,
}

# ---------------------------------------------------------------------------
# 3. Gabarits  (id, domaine, langue, texte à trous)
# ---------------------------------------------------------------------------

GABARITS = [
    # ---------------- Banque, français ----------------
    ("B01", "banque", "fr", "Bonjour, je m'appelle {NOM}, mon numéro client est {NUM_CLIENT}. Je souhaite bloquer ma carte {CARTE}, je l'ai perdue hier à {VILLE_SEULE}."),
    ("B02", "banque", "fr", "Bonjour, {NOM} ici. Mon RIB est {RIB}. Le virement référence {REF_VIREMENT} de {MONTANT} DH n'est pas arrivé."),
    ("B03", "banque", "fr", "Je n'arrive pas à me connecter à mon espace client. CIN {CIN}, né le {DATE}. Merci de réinitialiser mon mot de passe."),
    ("B04", "banque", "fr", "Pouvez-vous mettre à jour mon adresse ? Nouvelle adresse : {ADRESSE}. Numéro client {NUM_CLIENT}."),
    ("B05", "banque", "fr", "Ma réclamation {NUM_RECLAMATION} est toujours ouverte depuis deux semaines. Rappelez-moi au {TEL}."),
    ("B06", "banque", "fr", "Je veux recevoir mon IBAN par mail à {EMAIL}. C'est pour un virement depuis la France."),
    ("B07", "banque", "fr", "Mon chèque numéro {NUM_CHEQUE} a été rejeté. Mon compte est le {RIB}, agence {CODE_AGENCE}."),
    ("B08", "banque", "fr", "J'ai rendez-vous le {DATE_RDV} à l'agence {CODE_AGENCE}. Pouvez-vous confirmer ? {NOM}, tél {TEL}."),
    ("B09", "banque", "fr", "Quels sont les frais pour un virement vers l'étranger ? Je suis à {VILLE_SEULE} et je n'ai pas encore de compte chez vous."),
    # ---------------- Banque, darija (écriture latine) ----------------
    ("B10", "banque", "darija", "Salam, smiti {NOM}, CIN dyali {CIN}, bghit nbdel numéro dyal tele l {TEL}."),
    ("B11", "banque", "darija", "Salam, 3afak bloqiw liya la carte {CARTE}, tsar9at liya f {VILLE_SEULE} lbare7."),
    ("B12", "banque", "darija", "Ana {NOM}, rib dyali {RIB}, lvirement {REF_VIREMENT} mazal ma wsel, 3afak chofo liya."),
    ("B13", "banque", "darija", "Bghit nbdel l adresse dyali, daba sakna f {ADRESSE}. Numero client {NUM_CLIENT}."),
    ("B14", "banque", "darija", "Smiya dyal lcompte {NOM}, mzyoud f {DATE}, nsit lmot de passe dyal l application."),
    ("B15", "banque", "darija", "3afak sifto liya l iban dyali 3la lmail {EMAIL}, khasni ndir virement mn l kharij."),
    ("B16", "banque", "darija", "Chi wa7ed 3yet liya mn {TEL} gal liya rah mn lbanka w tlb mni lcode dyal la carte, wach hadchi s7i7 ?"),
    ("B17", "banque", "darija", "Lcheque {NUM_CHEQUE} dyali trefuza, wach momkin t3rfo 3lach ? Ana f agence {CODE_AGENCE}."),
    ("B18", "banque", "darija", "Kayn chi mochkil f lcompte dyali, cnss dyali {CNSS} ila bghito, ma3ndich l num client hna."),
    ("B19", "banque", "darija", "Salam, bghit n7ayed l prelevement li kayn 3la rib {RIB}, w reclamation {NUM_RECLAMATION} mazal ma tjawbat."),
    ("B20", "banque", "darija", "Ch7al lfrais dyal lcarte visa ? w wach kayn chi agence f {VILLE_SEULE} m7lola nhar sebt ?"),
    # ---------------- Banque, arabe ----------------
    ("B21", "banque", "ar", "السلام عليكم، اسمي {NOM}، رقم بطاقتي الوطنية {CIN}، أريد تغيير رقم الهاتف إلى {TEL}."),
    ("B22", "banque", "ar", "من فضلكم أوقفوا بطاقتي البنكية {CARTE}، ضاعت مني اليوم في {VILLE_SEULE}."),
    ("B23", "banque", "ar", "رقم حسابي {RIB}، التحويل رقم {REF_VIREMENT} لم يصل بعد."),
    ("B24", "banque", "ar", "عنواني الجديد هو {ADRESSE}، رقم الزبون {NUM_CLIENT}."),
    ("B25", "banque", "ar", "أريد موعدا يوم {DATE_RDV} في الوكالة {CODE_AGENCE}، هاتفي {TEL}."),
    # ---------------- Banque, mixte ----------------
    ("B26", "banque", "mixte", "Bonjour, ana {NOM}, j'ai un problème avec le virement {REF_VIREMENT} vers {IBAN}, ça fait 3 jours."),
    ("B27", "banque", "mixte", "Salam, je veux ouvrir un compte pour mon fils, il est né le {DATE}, moi mon CIN c'est {CIN}."),
    ("B28", "banque", "mixte", "J'habite à {VILLE_SEULE} mais mon agence est à Rabat, wach n9der nakhod le chéquier f agence okhra ? Numéro client {NUM_CLIENT}."),
    ("B29", "banque", "mixte", "Rdv le {DATE_RDV} svp, pour la carte de {NOM}, 3ayto liya 3la {TEL}."),
    ("B30", "banque", "mixte", "Mon mail {EMAIL} ne reçoit plus les relevés, cnss dyali {CNSS} si vous avez besoin, numéro client {NUM_CLIENT}."),
    # ---------------- Télécom ----------------
    ("T01", "telecom", "darija", "Salam, bghit nrechargi {MONTANT} dh, numero dyali {TEL}, w lcontrat {NUM_CONTRAT}."),
    ("T02", "telecom", "fr", "Bonjour, ma facture du contrat {NUM_CONTRAT} est trop élevée ce mois-ci. Mon numéro est {TEL}, mon nom {NOM}."),
    ("T03", "telecom", "darija", "Bghit nbdel l puce, CIN dyali {CIN}, numero {TEL}, sakna f {ADRESSE}."),
    ("T04", "telecom", "darija", "Internet ma khddamch f dar, l adresse hiya {ADRESSE}, contrat {NUM_CONTRAT}."),
    ("T05", "telecom", "ar", "من فضلكم، رقمي {TEL} معطل منذ أمس، بطاقتي الوطنية {CIN}."),
    ("T06", "telecom", "fr", "Je veux passer en prélèvement automatique, mon RIB : {RIB}. Contrat {NUM_CONTRAT}."),
    ("T07", "telecom", "darija", "Salam, smiti {NOM}, bghit nchouf l consommation dyal {TEL}, w siftouha liya f {EMAIL}."),
    ("T08", "telecom", "mixte", "Réclamation {NUM_RECLAMATION} : le technicien n'est pas venu le {DATE_RDV}. 3ayto liya 3la {TEL}, je suis à {VILLE_SEULE}."),
]

TROU = re.compile(r"\{([A-Z_]+)\}")


# ---------------------------------------------------------------------------
# 4. Remplissage avec calcul des positions
# ---------------------------------------------------------------------------

def remplir(gabarit, rng):
    gid, domaine, langue, modele = gabarit
    texte, entites, pieges = "", [], []
    pos = 0
    for m in TROU.finditer(modele):
        texte += modele[pos:m.start()]
        cle = m.group(1)
        if cle in ENTITES:
            valeur = ENTITES[cle](rng, langue)
            cible = entites
        elif cle in PIEGES:
            valeur = PIEGES[cle](rng, langue)
            cible = pieges
        else:
            raise ValueError(f"Trou inconnu : {cle} dans {gid}")
        debut = len(texte)
        texte += valeur
        cible.append({"debut": debut, "fin": debut + len(valeur), "type": cle, "valeur": valeur})
        pos = m.end()
    texte += modele[pos:]
    return {"domaine": domaine, "langue": langue, "texte": texte,
            "entites": entites, "pieges": pieges, "gabarit": gid}


def verifier(ligne):
    """Chaque position doit pointer exactement sur sa valeur."""
    for e in ligne["entites"] + ligne["pieges"]:
        assert ligne["texte"][e["debut"]:e["fin"]] == e["valeur"], (ligne["id"], e)


def generer(n, seed, part_banque=0.8):
    rng = random.Random(seed)
    banque = [g for g in GABARITS if g[1] == "banque"]
    telecom = [g for g in GABARITS if g[1] == "telecom"]
    n_banque = round(n * part_banque)
    n_telecom = n - n_banque

    def tirer(gabarits, k):
        # chaque gabarit au moins une fois si possible, puis au hasard
        choix = list(gabarits)
        rng.shuffle(choix)
        choix = choix[:k]
        while len(choix) < k:
            choix.append(rng.choice(gabarits))
        return choix

    tirage = tirer(banque, n_banque) + tirer(telecom, n_telecom)
    rng.shuffle(tirage)
    lignes = []
    for i, g in enumerate(tirage, start=1):
        ligne = {"id": i, **remplir(g, rng)}
        verifier(ligne)
        lignes.append(ligne)
    return lignes


def resume(lignes):
    from collections import Counter
    types = Counter(e["type"] for l in lignes for e in l["entites"])
    pieges = Counter(p["type"] for l in lignes for p in l["pieges"])
    langues = Counter(l["langue"] for l in lignes)
    domaines = Counter(l["domaine"] for l in lignes)
    print(f"{len(lignes)} messages  |  domaines : {dict(domaines)}  |  langues : {dict(langues)}")
    print("Entités à masquer :", dict(sorted(types.items())))
    print("Pièges (à ne pas masquer) :", dict(sorted(pieges.items())))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--sortie", default=None)
    args = ap.parse_args()

    sortie = Path(args.sortie) if args.sortie else Path(__file__).parent / f"jeu_test_v0_{args.n}.jsonl"
    lignes = generer(args.n, args.seed)
    with open(sortie, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    print("Écrit :", sortie)
    resume(lignes)