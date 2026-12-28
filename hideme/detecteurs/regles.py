"""
Bouclier HIDEme — couche 1 : les règles (regex + clés de contrôle + mots de contexte).

Cette couche traite les données à FORMAT FIXE :
    IBAN, RIB, CARTE, TEL, CNSS, CIN, PASSEPORT, EMAIL, DATE (de naissance),
    SECRET (code PIN, CVV, code reçu par SMS, mot de passe : un client les tape parfois par erreur),
    et, en option, NUMERO : le filet de sécurité (tout long numéro que rien d'autre n'a reconnu).
Les noms et les adresses (format libre) sont traités par les couches suivantes :
    listes (couche 2) et modèle NER local (couche 3).

Principe :
1. Les règles s'appliquent dans un ordre précis, du plus long au plus court.
   Une fois qu'une zone du texte est prise, les règles suivantes ne peuvent plus la toucher.
   Exemple : les 24 chiffres d'un IBAN ne doivent pas être repris comme un RIB.
2. Pour les formats ambigus (CIN, CNSS, date de naissance), un mot de contexte
   est obligatoire à proximité. Sans contexte, on ne masque pas.
3. Quand une clé de contrôle existe (IBAN, RIB, carte), on la vérifie.
   Une bonne clé = presque sûrement une vraie donnée. Ça réduit les fausses alertes.

API :
    detecter(texte) -> [ {"debut", "fin", "type", "valeur"} ... ]  trié par position
    masquer(texte)  -> (texte_masque, table)   ex. "CIN BK123456" -> "CIN [CIN_1]"
    restaurer(texte_masque, table) -> texte d'origine
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# Mots de contexte (minuscules). Cherchés dans une fenêtre avant / après la valeur.
# ---------------------------------------------------------------------------
CONTEXTES = {
    "CIN": ["cin", "cnie", "carte nationale", "بطاقة", "الوطنية", "identité", "identite", "la carte"],
    "CNSS": ["cnss", "immatriculation", "sécurité sociale", "securite sociale", "الضمان", "amo"],
    "DATE": ["né le", "née le", "ne le", "nee le", "naissance", "mzyoud", "mzyouda",
             "ولدت", "الازدياد", "ازدياد", "born"],
    "RIB": ["rib", "compte", "حساب", "virement", "prélèvement", "prelevement", "تحويل"],
    # Téléphone tapé sans le 0 (« 6 12 34 56 78 ») : 9 chiffres seuls sont ambigus, il faut un mot de contexte.
    "TEL": ["tel", "tél", "phone", "numero", "numéro", "nmra", "rqm", "gsm", "portable", "mobile", "whatsapp", "wtsp",
            "3ayto", "3ayet", "3ayt", "appel", "joindre", "joignable", "contact", "هاتف", "رقم", "نمرة", "واتساب"],
    # Carte tapée avec une faute (la clé de Luhn est fausse) : avec le mot « carte » à côté, on masque quand même.
    "CARTE": ["carte", "visa", "mastercard", "cmi", "card", "بطاقة", "لاكارط"],
    "PASSEPORT": ["passeport", "passport", "pasport", "paspor", "جواز"],
}
# Mots courts qui annoncent une pièce d'identité. Cherchés en MOTS ENTIERS : « id » est aussi dans « sidi »,
# « rapide », « valide ». Ajoutés le 14 décembre 2026 : « avec id BK123456 » sortait en clair.
RE_CONTEXTE_CIN = re.compile(
    r"(?<![^\W_])(?:id|ident|identifiant|identification|l?bita9a|l?bitaqa|l?bita9at|l?bitaqat|l?bita9ti|l?ta3rif|ncin)(?![^\W_])"
    r"|تعريف|هوية", re.IGNORECASE)
# « née à Fès le 12/03/1990 » : le lieu s'intercale entre « née » et « le », aucun mot de CONTEXTES["DATE"] n'y est.
# En mot entier, pour que « l'année à venir » ne compte pas.
RE_CONTEXTE_DATE = re.compile(r"(?<![^\W_])(?:n[ée]e?(?:\(e\))?\s+(?:à|a|au|en|f|fi)\s|tzadi?t|tzad|tzadet|tzadat)", re.IGNORECASE)
FENETRE_AVANT = 40
FENETRE_APRES = 20

# ---------------------------------------------------------------------------
# Expressions régulières
# ---------------------------------------------------------------------------
RE_IBAN = re.compile(r"(?<![A-Za-z0-9])MA\s?\d{2}(?:\s?\d{4}){6}(?![A-Za-z0-9])", re.IGNORECASE)
# IBAN marocain incomplet, trop long ou espacé autrement : « MA » + 2 chiffres + 16 à 28 chiffres. Rien d'autre n'a cette forme.
RE_IBAN_APPROX = re.compile(r"(?<![A-Za-z0-9])MA\s?\d{2}(?:[ .-]?\d){16,28}(?![A-Za-z0-9])", re.IGNORECASE)
# IBAN d'un autre pays (FR76…, ES91…) : majuscules, 15 à 34 caractères. Accepté seulement si la clé ISO est correcte.
RE_IBAN_ETRANGER = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?(?![A-Za-z0-9])")
RE_RIB = re.compile(r"(?<!\d)(?:\d ?){23}\d(?!\d)")
# Un client tape parfois un RIB incomplet (20 à 23 chiffres). Avec le mot "rib" ou "compte" devant, on masque quand même.
RE_RIB_APPROX = re.compile(r"(?<!\d)(?:\d ?){19,23}\d(?!\d)")
RE_CARTE = re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){2}[ -]?\d{1,7}(?!\d)")
RE_TEL = re.compile(
    r"(?<![\d+])(?:\+212|00212|212)[ .-]?(?:\(0\)[ .-]?)?[5-7](?:[ .-]?\d){8}(?!\d)"   # international, "(0)" toléré
    r"|(?<!\d)0[5-7](?:[ .-]?\d){8}(?!\d)"                                             # national, 10 chiffres
)
# Sans le 0 : « 612345678 », « 6 12 34 56 78 ». Mot de contexte obligatoire (CONTEXTES["TEL"]).
RE_TEL_COURT = re.compile(r"(?<![A-Za-z\d+])[5-7](?:[ .-]?\d){8}(?![A-Za-z\d])")
# Numéro étranger (« +33 6 12 34 56 78 », « 0033612345678 ») : l'indicatif suffit.
RE_TEL_INTER = re.compile(r"(?<![\w+])(?:\+|00)[1-9]\d{0,2}[ .-]?(?:\(0\)[ .-]?)?\d(?:[ .-]?\d){6,11}(?!\d)")
RE_PASSEPORT = re.compile(r"(?<![A-Za-z\d])[A-Za-z]{1,2}[ -]?\d{6,8}(?![A-Za-z\d])")
# Secrets : le mot qui annonce (code PIN, CVV, code SMS…), quelques mots de liaison, puis 3 à 8 chiffres.
# « code » tout seul ne suffit pas : « code agence 812 » doit rester lisible.
RE_SECRET_CODE = re.compile(
    r"(?<![^\W\d_])(?:l?code\s+(?:pin|secret|confidentiel|sms|otp|dyali|dyal\s+l?(?:a\s+)?carte|de\s+(?:la\s+)?carte"
    r"|de\s+v[ée]rification|de\s+validation|de\s+s[ée]curit[ée]|de\s+confirmation)"
    r"|pin|cvv2?|cvc2?|cryptogramme|otp|الرمز\s+السري|القن\s+السري|الرقم\s+السري|الكود\s+السري|كود\s+سري)(?![^\W\d_])"
    r"[^\d\n.!?]{0,25}?(?<!\d)(?P<val>\d{3,8})(?!\d)", re.IGNORECASE)
# Mot de passe : « mot de passe : Azerty123! ». Après « : » ou « = », tout mot d'au moins 4 caractères est pris.
# Sans ces signes, on demande un mot qui ressemble à un mot de passe (un chiffre ou un signe dedans),
# pour laisser lisible « mot de passe oublié », « mot de passe bloqué ».
RE_SECRET_MDP = re.compile(
    r"(?<![^\W\d_])(?:mot\s+de\s+passe|mdp|password|passwd|pwd|كلمة\s+(?:السر|المرور))"
    r"(?P<liaison>(?:\s+(?:est|c['’]est|dyali|dyal\w*|howa|hiya|hia|actuel|هي|هو))*\s*[:=]?\s*)(?P<val>\S{4,64})", re.IGNORECASE)
# Filet de sécurité : tout numéro d'au moins 7 chiffres (espaces et tirets tolérés), avec ou sans lettres collées devant.
RE_FILET = re.compile(r"(?<![A-Za-z0-9])(?:[A-Za-z]{1,3}-?)?\d(?:[ -]?\d){6,}(?![A-Za-z0-9])")
# Numéro dicté en toutes lettres : « zéro six, soixante et un, vingt-deux… ». Au moins 6 mots-nombres de suite
# (des groupes de 1 ou 2 chiffres peuvent s'y mêler). « mille » et « cent » n'y sont pas : ce sont des mots de montant.
_NOMBRE = (r"(?:z[eé]ro|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize"
           r"|vingt|trente|quarante|cinquante|soixante|double|triple"
           r"|sifr|wa7e?d|wahe?d|jouj|juj|zouj|tlata|re?b3a|kha?msa|se?tta|se?b3a|tme?nya|te?s3oud|3a?chra"
           r"|صفر|واحد|جوج|زوج|اثنان|ثلاثة|تلاتة|أربعة|اربعة|ربعة|خمسة|ستة|سبعة|ثمانية|تمنية|تسعة|تسعود|عشرة)")
RE_NOMBRE_EN_LETTRES = re.compile(
    rf"(?<![^\W\d_]){_NOMBRE}(?:(?:\s*[-,]\s*|\s+)(?:(?:et|w|و)\s+)?(?:{_NOMBRE}|\d{{1,2}})(?![^\W_])){{5,}}", re.IGNORECASE)
_RE_MONTANT_FINAL = re.compile(r"(?:(?<=\s)|^)(?:\d{1,3}(?: \d{3})+|\d+)$")
_RE_MONNAIE = re.compile(r"\s*(?:dhs?|mad|dirhams?|درهم|دراهم|€|eur|euros?)(?![^\W\d_])", re.IGNORECASE)
# Filet, forme d'un CIN sans mot de contexte : 1 ou 2 lettres collées à 5 ou 6 chiffres (« ana BK123456 »). Avec 7
# chiffres ou plus, RE_FILET le prend déjà. La forme espacée (« BK 123456 ») n'y est pas : « de 15000 » lui ressemble.
# Le premier chiffre peut être un zéro. Jusqu'au 27 décembre 2026 il devait aller de 1 à 9 : « bh083336 » tapé seul,
# et même « CIN dyali ZT083336 », partaient en clair.
RE_FILET_CIN = re.compile(r"(?<![A-Za-z0-9])(?!dh\d)[A-Za-z]{1,2}-?\d{5,6}(?![A-Za-z0-9])", re.IGNORECASE)
# Le message entier est un identifiant écrit avec un espace : « BH 083336 », la réponse à « quel est votre CIN ? ».
# Hors de ce cas la forme espacée reste lisible. Un petit mot en minuscules devant le nombre n'est pas un préfixe de
# CIN (« de 15000 », « b 20000 ») ; « dh » ne l'est jamais.
RE_CIN_SEUL = re.compile(r"\s*(([A-Za-z]{1,2})[ -]\d{5,6})\s*[.!]?\s*")
_PETITS_MOTS = set("a b d f l m n w x y de du le la au en ou et un no nr ne je tu il on ma ta sa si ya wa fi li mn km kg ha ok".split())
RE_CNSS = re.compile(r"(?<![A-Za-z\d])(?:\d ?){7,9}\d(?![A-Za-z\d])")   # 8 à 10 chiffres, espaces tolérés

# Chiffres arabes orientaux (٠١٢٣٤٥٦٧٨٩ et ۰..۹) -> chiffres ASCII. Même longueur, donc mêmes positions.
_CHIFFRES_ARABES = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_CHIFFRES_ARABES.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
RE_CIN = re.compile(r"(?<![A-Za-z\d])[A-Za-z]{1,2}[ -]?\d{5,7}(?![A-Za-z\d])")   # le premier chiffre peut être un zéro
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MOIS = r"(?:janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre)"
RE_DATE = re.compile(
    r"(?<!\d)(?:\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"
    r"|\d{1,2}(?:er)? " + MOIS + r" \d{4})(?!\d)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Clés de contrôle
# ---------------------------------------------------------------------------
def _chiffres(s):
    return re.sub(r"\D", "", s)


def cle_rib_ok(rib24):
    """Clé = 97 - ((22 premiers chiffres x 100) mod 97). Testée sur 4 RIB publics."""
    if len(rib24) != 24:
        return False
    return int(rib24[22:]) == 97 - (int(rib24[:22]) * 100) % 97


def iban_ok(iban):
    """Contrôle ISO 13616 : on déplace les 4 premiers caractères à la fin,
    on remplace les lettres par des nombres (A=10 ... Z=35), le reste mod 97 doit faire 1."""
    iban = re.sub(r"\s", "", iban).upper()
    if len(iban) != 28 or not iban.startswith("MA"):
        return False
    tourne = iban[4:] + iban[:4]
    nombre = "".join(str(ord(c) - 55) if c.isalpha() else c for c in tourne)
    return int(nombre) % 97 == 1


def iban_etranger_ok(iban):
    """Même contrôle ISO 13616, pour un IBAN de n'importe quel pays (15 à 34 caractères)."""
    iban = re.sub(r"\s", "", iban).upper()
    if not 15 <= len(iban) <= 34 or not iban[:2].isalpha() or not iban[2:4].isdigit() or not iban.isalnum():
        return False
    tourne = iban[4:] + iban[:4]
    return int("".join(str(ord(c) - 55) if c.isalpha() else c for c in tourne)) % 97 == 1


def luhn_ok(num):
    """Algorithme de Luhn (cartes bancaires)."""
    total = 0
    for i, c in enumerate(reversed(num)):
        d = int(c)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


# ---------------------------------------------------------------------------
# Détection
# ---------------------------------------------------------------------------
def _contexte_present(texte, debut, fin, mots, motif=None):
    """`mots` : cherchés comme sous-chaînes. `motif` : regex pour les mots trop courts, à lire en mots entiers."""
    avant = texte[max(0, debut - FENETRE_AVANT):debut].lower()
    apres = texte[fin:fin + FENETRE_APRES].lower()
    if any(m in avant or m in apres for m in mots):
        return True
    return motif is not None and bool(motif.search(avant) or motif.search(apres))


def _libre(reserve, debut, fin):
    return all(fin <= d or debut >= f for d, f in reserve)


def detecter(texte_original):
    trouves, reserve = [], []
    # Les regex tournent sur une copie où les chiffres arabes sont devenus des chiffres ASCII.
    # La copie a exactement la même longueur, donc les positions valent pour le texte d'origine.
    texte = texte_original.translate(_CHIFFRES_ARABES)

    def ajouter_zone(debut, fin, type_):
        trouves.append({"debut": debut, "fin": fin, "type": type_, "valeur": texte_original[debut:fin]})
        reserve.append((debut, fin))

    def ajouter(m, type_):
        ajouter_zone(m.start(), m.end(), type_)

    # 1. IBAN marocain (« MA » + 26 chiffres) — la forme suffit. Une clé fausse est une faute de frappe du
    #    client, pas une raison de laisser sortir 26 chiffres de compte (jusqu'à la v3.2 la clé était exigée).
    for m in RE_IBAN.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m, "IBAN")
    # 1 bis. IBAN marocain incomplet ou espacé autrement
    for m in RE_IBAN_APPROX.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m, "IBAN")
    # 1 ter. IBAN d'un autre pays — clé obligatoire
    for m in RE_IBAN_ETRANGER.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and iban_etranger_ok(m.group()):
            ajouter(m, "IBAN")

    # 2. RIB (24 chiffres) — clé correcte OU mot de contexte
    for m in RE_RIB.finditer(texte):
        if not _libre(reserve, m.start(), m.end()):
            continue
        if cle_rib_ok(_chiffres(m.group())) or _contexte_present(texte, m.start(), m.end(), CONTEXTES["RIB"]):
            ajouter(m, "RIB")

    # 2 bis. RIB incomplet ou mal tapé (20 à 24 chiffres) — mot de contexte obligatoire
    for m in RE_RIB_APPROX.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and _contexte_present(texte, m.start(), m.end(), CONTEXTES["RIB"]):
            ajouter(m, "RIB")

    # 3. Carte bancaire (13 à 19 chiffres) — clé de Luhn correcte
    for m in RE_CARTE.finditer(texte):
        num = _chiffres(m.group())
        if _libre(reserve, m.start(), m.end()) and 13 <= len(num) <= 19 and luhn_ok(num):
            ajouter(m, "CARTE")

    # 4. Téléphone — format seul suffit
    for m in RE_TEL.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m, "TEL")

    # 4 bis. Numéro étranger avec indicatif — format seul suffit
    for m in RE_TEL_INTER.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m, "TEL")

    # 4 bis'. Carte tapée avec une faute (clé de Luhn fausse) — mot de contexte obligatoire.
    # Après les téléphones : « 00212653783830 » a 14 chiffres et le mot « carte » est souvent dans la même phrase.
    for m in RE_CARTE.finditer(texte):
        num = _chiffres(m.group())
        if _libre(reserve, m.start(), m.end()) and 13 <= len(num) <= 19 \
                and _contexte_present(texte, m.start(), m.end(), CONTEXTES["CARTE"]):
            ajouter(m, "CARTE")

    # 4 ter. Secrets : code PIN, CVV, code SMS, mot de passe. Seule la valeur est masquée, pas le mot qui l'annonce.
    for m in RE_SECRET_CODE.finditer(texte):
        if _libre(reserve, m.start("val"), m.end("val")):
            ajouter_zone(m.start("val"), m.end("val"), "SECRET")
    for m in RE_SECRET_MDP.finditer(texte):
        val = m.group("val").rstrip(".,;»)\"'")  # « ! » et « ? » restent : un mot de passe finit souvent par là
        signe = ":" in m.group("liaison") or "=" in m.group("liaison")
        ressemble = any(c.isdigit() for c in val) or any(not c.isalnum() for c in val)
        if len(val) >= 4 and (signe or ressemble) and _libre(reserve, m.start("val"), m.start("val") + len(val)):
            ajouter_zone(m.start("val"), m.start("val") + len(val), "SECRET")

    # 5. CNSS (8 à 10 chiffres) — contexte obligatoire
    for m in RE_CNSS.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and _contexte_present(texte, m.start(), m.end(), CONTEXTES["CNSS"]):
            ajouter(m, "CNSS")

    # 5 bis. Téléphone sans le 0 (9 chiffres) — contexte obligatoire. Après le CNSS, qui a aussi 9 chiffres.
    for m in RE_TEL_COURT.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and _contexte_present(texte, m.start(), m.end(), CONTEXTES["TEL"]):
            ajouter(m, "TEL")

    # 5 ter. Passeport (1-2 lettres + 6-8 chiffres) — contexte obligatoire. Avant le CIN, qui lui ressemble.
    for m in RE_PASSEPORT.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and _contexte_present(texte, m.start(), m.end(), CONTEXTES["PASSEPORT"]):
            ajouter(m, "PASSEPORT")

    # 6. CIN (1-2 lettres + 5-7 chiffres) — contexte obligatoire
    for m in RE_CIN.finditer(texte):
        if _libre(reserve, m.start(), m.end()) \
                and _contexte_present(texte, m.start(), m.end(), CONTEXTES["CIN"], RE_CONTEXTE_CIN):
            ajouter(m, "CIN")

    # 7. E-mail
    for m in RE_EMAIL.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m, "EMAIL")

    # 8. Date de naissance — contexte obligatoire (les autres dates restent lisibles)
    for m in RE_DATE.finditer(texte):
        if _libre(reserve, m.start(), m.end()) \
                and _contexte_present(texte, m.start(), m.end(), CONTEXTES["DATE"], RE_CONTEXTE_DATE):
            ajouter(m, "DATE")

    return sorted(trouves, key=lambda e: e["debut"])


def filet(texte_original, reserve):
    """Filet de sécurité : masque en [NUMERO_n] tout numéro d'au moins 7 chiffres que personne n'a reconnu
    (téléphone mal tapé, numéro de dossier, de contrat, de chèque…). Une banque préfère masquer une référence
    de trop que laisser sortir un identifiant. Le masquage est réversible : l'agent peut toujours passer
    [NUMERO_1] à un outil, et le client reçoit la vraie valeur.
    Restent lisibles : les dates (« 2026-12-10 ») et les montants (« 1 250 000 DH »)."""
    texte = texte_original.translate(_CHIFFRES_ARABES)
    dates = [(m.start(), m.end()) for m in RE_DATE.finditer(texte)]
    trouves = []

    def ajouter(a, b):
        trouves.append({"debut": a, "fin": b, "type": "NUMERO", "valeur": texte_original[a:b]})

    # D'abord les numéros dictés : « zero six 61 22 33 44 » part d'un seul bloc, chiffres compris.
    for m in RE_NOMBRE_EN_LETTRES.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m.start(), m.end())
    reserve = list(reserve) + [(e["debut"], e["fin"]) for e in trouves]

    for m in RE_FILET.finditer(texte):
        intouchables = list(reserve) + dates
        if _RE_MONNAIE.match(texte, m.end()):
            # Seul le montant collé à la monnaie reste lisible : « réf 12345678 1 250 000 DH » garde 1 250 000.
            montant = _RE_MONTANT_FINAL.search(m.group())
            intouchables.append((m.start() + montant.start() if montant else m.start(), m.end()))
        # Une zone déjà prise (ou une date) au milieu du numéro ne sauve pas le reste : on masque chaque morceau libre
        # s'il a 7 chiffres, ou s'il est collé sans espace à la zone prise (la fin d'un numéro coupé en deux).
        for a, b in _restes(m.start(), m.end(), intouchables):
            colle = (a > m.start() and texte[a - 1].isalnum() and texte[a].isalnum()) \
                or (b < m.end() and texte[b].isalnum() and texte[b - 1].isalnum())
            while a < b and not texte[a].isalnum():
                a += 1
            while b > a and not texte[b - 1].isalnum():
                b -= 1
            chiffres = sum(c.isdigit() for c in texte[a:b])
            if chiffres >= 7 or (chiffres and colle):
                ajouter(a, b)

    # Un numéro qui a la forme d'un CIN, annoncé par un mot que la couche 1 ne connaît pas, ou par rien du tout.
    pris = list(reserve) + [(e["debut"], e["fin"]) for e in trouves]
    for m in RE_FILET_CIN.finditer(texte):
        if _libre(pris, m.start(), m.end()):
            ajouter(m.start(), m.end())
            pris.append((m.start(), m.end()))
    seul = RE_CIN_SEUL.fullmatch(texte)
    if seul and _libre(pris, seul.start(1), seul.end(1)):
        lettres = seul.group(2)
        if lettres.lower() != "dh" and (lettres.isupper() or lettres.lower() not in _PETITS_MOTS):
            ajouter(seul.start(1), seul.end(1))

    return sorted(trouves, key=lambda e: e["debut"])


def _restes(debut, fin, zones):
    """Les morceaux de [debut, fin[ qui ne touchent aucune des zones."""
    morceaux, pos = [], debut
    for a, b in sorted(zones):
        if b <= pos or a >= fin:
            continue
        if a > pos:
            morceaux.append((pos, a))
        pos = max(pos, b)
    if pos < fin:
        morceaux.append((pos, fin))
    return morceaux


# ---------------------------------------------------------------------------
# Masquage réversible
# ---------------------------------------------------------------------------
def masquer(texte, detections=None):
    """Remplace chaque valeur par [TYPE_n]. Renvoie (texte_masque, table).
    La table {"[CIN_1]": "BK123456", ...} reste dans l'entreprise, jamais envoyée au modèle."""
    detections = detecter(texte) if detections is None else sorted(detections, key=lambda e: e["debut"])
    table, compteurs, morceaux, pos = {}, {}, [], 0
    for e in detections:
        valeur = texte[e["debut"]:e["fin"]]
        etiquette = next((k for k, v in table.items() if v == valeur and k.startswith(f"[{e['type']}_")), None)
        if etiquette is None:
            compteurs[e["type"]] = compteurs.get(e["type"], 0) + 1
            etiquette = f"[{e['type']}_{compteurs[e['type']]}]"
            table[etiquette] = valeur
        morceaux.append(texte[pos:e["debut"]])
        morceaux.append(etiquette)
        pos = e["fin"]
    morceaux.append(texte[pos:])
    return "".join(morceaux), table


RE_ETIQUETTE = re.compile(r"\[([A-Z]+)_(\d+)\]")          # la forme exacte, celle que le bouclier écrit
_RE_CROCHETS = re.compile(r"\\?\[([^\[\]\n]{3,60})\]")    # tout ce qui pourrait être une étiquette recopiée de travers


def _etiquette_lue(contenu):
    """« [NOM_1] » si ce contenu de crochets est une étiquette, même déformée ; sinon None.
    Un modèle externe recopie parfois une étiquette de travers. Vu avec gpt-oss-120b le 13 décembre 2026 :
    « [\u200bCIN_1] » (caractère invisible) et « [ N O M _ 1 ] » (lettres espacées). On tolère donc la casse, les
    espaces, les caractères invisibles et les barres d'échappement Markdown, où qu'ils soient, et le tiret bas
    oublié (« [Nom 4] », vu le même jour). Rien d'autre : « [CIN-1] » ou « [voir CIN_1] » ne sont pas des étiquettes."""
    garde = []
    for c in contenu:
        if c.isascii() and (c.isalnum() or c == "_"):
            garde.append(c)
        elif not (c == "\\" or c.isspace() or unicodedata.category(c) in ("Cf", "Zs", "Zl", "Zp")):
            return None
    m = re.fullmatch(r"([A-Za-z]+)_?(\d+)", "".join(garde))
    return f"[{m.group(1).upper()}_{m.group(2)}]" if m else None


def restaurer(texte_masque, table):
    """Remet les vraies valeurs. Une seule passe : une valeur restaurée n'est jamais relue (si un nom contenait
    « [CIN_1] », il ne serait pas remplacé une seconde fois). Tolère les déformations d'un modèle (voir
    _etiquette_lue). Une étiquette inconnue de la table reste telle quelle."""
    def _valeur(m):
        cle = _etiquette_lue(m.group(1))
        return table.get(cle, m.group(0)) if cle else m.group(0)
    texte = _RE_CROCHETS.sub(_valeur, texte_masque)
    for etiquette, valeur in table.items():  # table fournie de l'extérieur avec des clés d'une autre forme
        if not RE_ETIQUETTE.fullmatch(etiquette):
            texte = texte.replace(etiquette, valeur)
    return texte


if __name__ == "__main__":
    exemple = "Salam, smiti Karim Alaoui, CIN dyali BK123456, bghit nbdel numéro dyal tele l 0612345678, rib dyali 007810000012345678923468."
    masque, table = masquer(exemple)
    print("Original :", exemple)
    print("Masqué   :", masque)
    print("Table    :", table)
    print("Restauré :", restaurer(masque, table))