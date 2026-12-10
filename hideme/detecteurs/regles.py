"""
Bouclier HIDEme — couche 1 : les règles (regex + clés de contrôle + mots de contexte).

Cette couche traite les données à FORMAT FIXE :
    IBAN, RIB, CARTE, TEL, CNSS, CIN, EMAIL, DATE (de naissance).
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

# ---------------------------------------------------------------------------
# Mots de contexte (minuscules). Cherchés dans une fenêtre avant / après la valeur.
# ---------------------------------------------------------------------------
CONTEXTES = {
    "CIN": ["cin", "cnie", "carte nationale", "بطاقة", "الوطنية", "identité", "identite", "la carte"],
    "CNSS": ["cnss", "immatriculation", "sécurité sociale", "securite sociale", "الضمان", "amo"],
    "DATE": ["né le", "née le", "ne le", "nee le", "naissance", "mzyoud", "mzyouda",
             "ولدت", "الازدياد", "ازدياد", "born"],
    "RIB": ["rib", "compte", "حساب", "virement", "prélèvement", "prelevement", "تحويل"],
}
FENETRE_AVANT = 40
FENETRE_APRES = 20

# ---------------------------------------------------------------------------
# Expressions régulières
# ---------------------------------------------------------------------------
RE_IBAN = re.compile(r"(?<![A-Za-z0-9])MA\s?\d{2}(?:\s?\d{4}){6}(?![A-Za-z0-9])", re.IGNORECASE)
RE_RIB = re.compile(r"(?<!\d)(?:\d ?){23}\d(?!\d)")
# Un client tape parfois un RIB incomplet (20 à 23 chiffres). Avec le mot "rib" ou "compte" devant, on masque quand même.
RE_RIB_APPROX = re.compile(r"(?<!\d)(?:\d ?){19,23}\d(?!\d)")
RE_CARTE = re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){2}[ -]?\d{1,7}(?!\d)")
RE_TEL = re.compile(
    r"(?<![\d+])(?:\+212|00212|212)[ .-]?(?:\(0\)[ .-]?)?[5-7](?:[ .-]?\d){8}(?!\d)"   # international, "(0)" toléré
    r"|(?<!\d)0[5-7](?:[ .-]?\d){8}(?!\d)"                                             # national, 10 chiffres
)
RE_CNSS = re.compile(r"(?<![A-Za-z\d])(?:\d ?){7,9}\d(?![A-Za-z\d])")   # 8 à 10 chiffres, espaces tolérés

# Chiffres arabes orientaux (٠١٢٣٤٥٦٧٨٩ et ۰..۹) -> chiffres ASCII. Même longueur, donc mêmes positions.
_CHIFFRES_ARABES = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_CHIFFRES_ARABES.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
RE_CIN = re.compile(r"(?<![A-Za-z\d])[A-Za-z]{1,2}[ -]?[1-9]\d{4,6}(?![A-Za-z\d])")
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
def _contexte_present(texte, debut, fin, mots):
    avant = texte[max(0, debut - FENETRE_AVANT):debut].lower()
    apres = texte[fin:fin + FENETRE_APRES].lower()
    return any(m in avant or m in apres for m in mots)


def _libre(reserve, debut, fin):
    return all(fin <= d or debut >= f for d, f in reserve)


def detecter(texte_original):
    trouves, reserve = [], []
    # Les regex tournent sur une copie où les chiffres arabes sont devenus des chiffres ASCII.
    # La copie a exactement la même longueur, donc les positions valent pour le texte d'origine.
    texte = texte_original.translate(_CHIFFRES_ARABES)

    def ajouter(m, type_):
        trouves.append({"debut": m.start(), "fin": m.end(), "type": type_,
                        "valeur": texte_original[m.start():m.end()]})
        reserve.append((m.start(), m.end()))

    # 1. IBAN (28 caractères) — clé obligatoire
    for m in RE_IBAN.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and iban_ok(m.group()):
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

    # 3. Carte bancaire (13 à 19 chiffres) — Luhn obligatoire
    for m in RE_CARTE.finditer(texte):
        num = _chiffres(m.group())
        if _libre(reserve, m.start(), m.end()) and 13 <= len(num) <= 19 and luhn_ok(num):
            ajouter(m, "CARTE")

    # 4. Téléphone — format seul suffit
    for m in RE_TEL.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m, "TEL")

    # 5. CNSS (8 à 10 chiffres) — contexte obligatoire
    for m in RE_CNSS.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and _contexte_present(texte, m.start(), m.end(), CONTEXTES["CNSS"]):
            ajouter(m, "CNSS")

    # 6. CIN (1-2 lettres + 5-7 chiffres) — contexte obligatoire
    for m in RE_CIN.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and _contexte_present(texte, m.start(), m.end(), CONTEXTES["CIN"]):
            ajouter(m, "CIN")

    # 7. E-mail
    for m in RE_EMAIL.finditer(texte):
        if _libre(reserve, m.start(), m.end()):
            ajouter(m, "EMAIL")

    # 8. Date de naissance — contexte obligatoire (les autres dates restent lisibles)
    for m in RE_DATE.finditer(texte):
        if _libre(reserve, m.start(), m.end()) and _contexte_present(texte, m.start(), m.end(), CONTEXTES["DATE"]):
            ajouter(m, "DATE")

    return sorted(trouves, key=lambda e: e["debut"])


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


def restaurer(texte_masque, table):
    for etiquette, valeur in table.items():
        texte_masque = texte_masque.replace(etiquette, valeur)
    return texte_masque


if __name__ == "__main__":
    exemple = "Salam, smiti Karim Alaoui, CIN dyali BK123456, bghit nbdel numéro dyal tele l 0612345678, rib dyali 007810000012345678923468."
    masque, table = masquer(exemple)
    print("Original :", exemple)
    print("Masqué   :", masque)
    print("Table    :", table)
    print("Restauré :", restaurer(masque, table))