"""
Bouclier HIDEme — post-traitement des noms trouvés par la couche 3 (NER).

Trois corrections, décidées après la lecture des détails du 11 décembre 2026
(docs/details_v3_noms_inconnus.txt, docs/details_v3_1_noms_inconnus.txt) :

1. fusionner : en union de deux modèles, le second ne doit pas être ignoré quand il chevauche
   le premier ("Nouhaila" trouvé par l'un, "Nouhaila Lahbabi" par l'autre) : on garde l'union.
2. rogner    : un span qui n'est qu'un mot outil est une fausse alerte ("Smiya", "ici") ; un mot
   outil en bord de span est retiré ("Monsieur Alaoui" -> "Alaoui" reste masqué, c'est l'essentiel).
3. etendre   : un nom trouvé à moitié est une fuite. On ajoute le mot voisin, un seul de chaque côté,
   s'il ressemble à un nom : même casse que le span (Nouhaila -> Lahbabi, JALILA -> LAMKADEM),
   ou mot connu des listes, ou signature en fin de phrase en minuscules (abdelhadi guerraoui.).
   On ne traverse jamais une ponctuation ni une zone déjà masquée.

4. mots ordinaires (27 décembre 2026) : un mot ordinaire connu, écrit en minuscules, n'est pas un nom sur la seule
   parole d'un modèle (« ana deja 3ndi compte », « صيفط ليا الفلوس »). Voir `listes.mot_ordinaire`.

Tout est purement lexical, sans modèle : c'est rapide et facile à expliquer devant un jury.
"""

import re

from hideme.detecteurs import listes

MOTS_EXCLUS = set(listes.MOTS_OUTILS) | listes.TITRES_SET | {listes.norm(m) for m in listes.ENSEIGNES} | set("""
ici smiya smiyti smiti smit smitek smito smitha smiyt cordialement merci bonjour bonsoir salam salut
slm svp stp ana rah daba bghit bghina kat ka ga ghadi ghad dyal dyali carte compte rib cin tel
monsieur madame mme mlle mr m client cliente agence banque bank visa mastercard rdv
cheque chèque cheques chéquier chequier virement solde facture contrat recharge abonnement consommation
mot code pin appli application service reclamation réclamation frais prelevement prélèvement
mobile telephone téléphone portable wifi internet fibre forfait pass ligne puce sim
chofo chof liya lik lina momkin mumkin wach wah ghalet ftou nakhod n9der bghit 3afak 3afakom
m3ak m3akom m3aya m3ana hna 7na khoya khouya khti sa7bi sahbi lalla sidi
bgha bghat bghaw bghiti bghitou kanbghi katbghi kaybghi sift sifet siftat sifti 3ta 3tat 3tani gal galt galo
ja jat jaw mcha mchat dar dart khda khdat 7el t7el n7el y7el 7ellat sedd tsedd bloqua tbloqua tbloquat
zero zéro un une deux trois quatre cinq six sept huit neuf dix onze douze vingt trente quarante cinquante soixante
sifr wa7ed wahed jouj tlata rb3a khamsa setta sb3a tmnya ts3oud 3achra
bnt bint bent weld wld id identifiant
urgent normal grave kart lkart فالكارط الكارط كارط لاكارط الحساب فالحساب
""".split()) | listes._PARLE_DU_NOM
# Verbes courants de la darija en écriture arabe, à la 3e personne : ce qu'a fait la personne qu'on vient de nommer
# (« كريم دار ليا حوالة » : Karim m'a fait un virement). MOTS_EXCLUS a déjà les mêmes en lettres latines (dar, sift, gal…).
VERBES_ARABES = set("""دار دارت دارو صيفط صيفطت صيفطات سيفط عطا عطات عطاني قال قالت قالو جا جات جاو مشا مشات خدا خدات
بغا بغات بغاو""".split())
MOTS_EXCLUS |= VERBES_ARABES


# Un proche désigné par son lien (« khoya », « mrati », « خويا », « الواليدة ») : jamais un nom. Vu le 27 décembre 2026
# avec les vrais modèles : dans « درت وكالة ل خويا », « خويا » (mon frère) sortait en `[NOM_1]`.
_RE_PROCHE = re.compile(listes._PROCHE, re.IGNORECASE)
# « hay tamaris », « f derb lfouqara » : ce qui suit un de ces mots est un quartier, pas une personne. Seuls les mots
# qui n'ont pas d'autre sens y sont : « av » veut aussi dire « avec » (« je suis av karim »).
DESIGNATEURS_DE_QUARTIER = {"hay", "7ay", "hayy", "derb", "douar", "dowar", "douwar", "quartier", "lotissement",
                            "حي", "درب", "دوار", "تجزئة"}


def _exclu(n):
    """Mot outil, ou nom commun avec le préfixe darija « l » (lcarte, lcheque, lcompte), ou mot arabe qui continue la
    phrase (« وبغيت », « وأسكن » : avant le 27 décembre 2026 ils étaient pris pour un nom de famille après un prénom),
    ou proche désigné par son lien."""
    return (n in MOTS_EXCLUS or (len(n) > 3 and n[0] == "l" and n[1:] in MOTS_EXCLUS) or listes.suite_arabe(n)
            or _RE_PROCHE.fullmatch(n) is not None)

_MOT = r"[^\s,.;:!?()\[\]\"'«»<>/|\\،؛]+"
_RE_APRES = re.compile(r"[ \t]+(" + _MOT + ")")
_RE_AVANT = re.compile(r"(" + _MOT + r")[ \t]+$")
_RE_LETTRE = re.compile(r"[^\W\d_]", re.UNICODE)
_RE_LATIN = re.compile(r"[A-Za-zÀ-ÿ]")


def _mots(span_valeur):
    return [m for m in re.split(r"\s+", span_valeur.strip()) if m]


def _normal(mot):
    return listes.norm(mot.strip("'’\""))


def _casse(mot):
    """'maj' si tout en majuscules, 'titre' si initiale majuscule, 'min' si tout en minuscules, sinon None."""
    lettres = [c for c in mot if c.isalpha()]
    if not lettres:
        return None
    if all(c.isupper() for c in lettres):
        return "maj"
    if all(c.islower() for c in lettres):
        return "min"
    if lettres[0].isupper():
        return "titre"
    return None


# ---------------------------------------------------------------------------
# Mots ordinaires : ce qu'un modèle n'a pas le droit de transformer en nom
# ---------------------------------------------------------------------------
_BORDS = ",.;:!?()[]\"«»،؛…"
_RE_JETON = re.compile(r"\S+")


def que_des_mots_ordinaires(texte, debut, fin):
    """Vrai si la zone, élargie aux mots entiers, n'est faite que de mots ordinaires et de mots outils : « Ana bdelt »,
    « ana deja », le « ل » de « ليا ». Un seul mot inconnu suffit à garder la zone (« karim deja », « ana tarkane »)."""
    debut, fin = _aligner(texte, debut, fin)
    jetons = [(debut + m.start(), debut + m.end()) for m in _RE_JETON.finditer(texte[debut:fin])]
    return bool(jetons) and all(_exclu(_normal(texte[d:f].strip(_BORDS))) or listes.mot_ordinaire(texte, d, f) for d, f in jetons)


def fusionner(texte, spans):
    """Union de spans NOM qui se chevauchent ou se touchent (séparés par des blancs seulement)."""
    spans = sorted(spans, key=lambda s: (s["debut"], s["fin"]))
    out = []
    for s in spans:
        if out and out[-1]["type"] == s["type"] and s["debut"] <= out[-1]["fin"] + 1 \
                and texte[out[-1]["fin"]:max(s["debut"], out[-1]["fin"])].strip() == "":
            out[-1]["fin"] = max(out[-1]["fin"], s["fin"])
            out[-1]["valeur"] = texte[out[-1]["debut"]:out[-1]["fin"]]
            out[-1]["score"] = min(out[-1].get("score", 1.0), s.get("score", 1.0))
        else:
            out.append(dict(s))
    return out


def _aligner(texte, debut, fin):
    """Élargit le span aux mots entiers : un modèle découpe parfois un mot (« lche » dans « lcheque »,
    « Lahbab » dans « Lahbabi »). Un nom n'est jamais un morceau de mot."""
    while debut > 0 and (texte[debut - 1].isalnum() or texte[debut - 1] in "'’"):
        debut -= 1
    while fin < len(texte) and (texte[fin].isalnum() or texte[fin] in "'’"):
        fin += 1
    return debut, fin


def rogner(texte, span):
    """Aligne sur les mots entiers, puis retire les mots outils en bord de span.
    Renvoie le span corrigé, ou None s'il ne reste rien."""
    debut, fin = _aligner(texte, span["debut"], span["fin"])
    while True:
        valeur = texte[debut:fin]
        mots = _mots(valeur)
        if not mots:
            return None
        if _exclu(_normal(mots[0])):
            debut = texte.index(mots[0], debut) + len(mots[0])
            while debut < fin and texte[debut].isspace():
                debut += 1
            continue
        if _exclu(_normal(mots[-1])):
            fin = texte.rindex(mots[-1], debut, fin)
            while fin > debut and texte[fin - 1].isspace():
                fin -= 1
            continue
        break
    if fin <= debut:
        return None
    s = dict(span)
    s["debut"], s["fin"], s["valeur"] = debut, fin, texte[debut:fin]
    return s


def couper_avant_la_suite(texte, s):
    """« كريم دار ليا حوالة » : en écriture arabe, un modèle étiquette parfois le nom ET la fin de la phrase (vu le
    27 décembre 2026). Le nom s'arrête avant le premier mot qui continue la phrase : un verbe courant, « بغيت », « رقم »…
    Le premier mot n'est pas regardé : `rogner` s'occupe des bords. Renvoie le span raccourci, ou le même."""
    for m in re.finditer(_MOT, s["valeur"]):
        n = _normal(m.group())
        if m.start() > 0 and (n in VERBES_ARABES or listes.suite_arabe(n)):
            fin = s["debut"] + len(s["valeur"][:m.start()].rstrip())
            return rogner(texte, {**s, "fin": fin, "valeur": texte[s["debut"]:fin]})
    return s


def _que_des_lieux(valeur):
    """« Californie », « Maarif Casablanca » : un modèle NER prend parfois un lieu pour une personne. Une ville ou
    un quartier seul n'est pas une donnée personnelle (règle du projet). On ne jette rien si un des mots est aussi
    un prénom ou un nom connu (« Hassan », « Benslimane » sont des quartiers ET des personnes)."""
    mots = [_normal(m) for m in _mots(valeur)]
    if not mots or any(m in listes.PRENOMS_SET or m in listes.NOMS_SET for m in mots):
        return False
    pos = 0
    while pos < len(valeur):
        m = listes.RE_LIEU_ICI.match(valeur, pos)
        if not m:
            return False
        pos = m.end()
        while pos < len(valeur) and valeur[pos] in " ,-":
            pos += 1
    return True


def _morceau_de_lieu(texte, s):
    """« Agence Sidi Maarouf » : un modèle NER isole parfois « Maarouf » et en fait une personne. Si le mot n'est
    qu'un morceau d'un lieu connu à plusieurs mots, ce n'en est pas une. Même garde que `_que_des_lieux` : on ne
    jette rien si un des mots est aussi un prénom ou un nom connu (« boulevard Moulay Youssef » reste masqué)."""
    mots = [_normal(m) for m in _mots(s["valeur"])]
    if not mots or any(m in listes.PRENOMS_SET or m in listes.NOMS_SET for m in mots):
        return False
    for m in listes.RE_LIEU_ICI.finditer(texte, max(0, s["debut"] - 40), min(len(texte), s["fin"] + 40)):
        if m.start() <= s["debut"] and s["fin"] <= m.end() and m.end() - m.start() > s["fin"] - s["debut"]:
            return True
    return False


def _quartier_designe(texte, s):
    """« hay tamaris » : un modèle NER prend parfois le quartier pour une personne. Vrai si la zone commence par un
    désignateur de quartier, ou le suit directement. Un quartier seul reste lisible (règle du projet) ; rattaché à la
    personne (« sakna f hay tamaris »), les listes l'ont déjà masqué comme adresse avant ce passage."""
    mots = _mots(s["valeur"])
    return bool(mots) and (_normal(mots[0]) in DESIGNATEURS_DE_QUARTIER or _mot_avant(texte, s["debut"]) in DESIGNATEURS_DE_QUARTIER)


# Ce qui montre qu'on parle d'une personne, même si son nom est aussi celui d'un lieu.
_SE_PRESENTE = {"ana", "c", "moi", "m3ak", "m3akom", "si", "انا", "معاك", "معاكم"}
_PARLE = {"m3ak", "m3akom", "m3akoum", "kat3eyyet", "kay3eyyet", "kathder", "kayhder", "معاك", "معاكم", "كيهدر", "كتهدر"}
_RE_VILLE = re.compile(listes.VILLES_RE, re.IGNORECASE)


def _designe_comme_personne(texte, s):
    """« khti tilila ma wslatch liha lcarte » : Tilila est un quartier d'Agadir, et aussi un prénom. Vu le 28 décembre
    2026 : deux modèles donnaient 0,99 à « tilila », et la règle « un lieu seul n'est pas une personne » l'écartait.
    « Ma sœur Tilila » ne peut pourtant être qu'une personne. Vrai dans trois cas :
    - un proche ou un titre précède : « khti tilila », « mme souissi » (pas « sidi », « lalla » : « sidi maarouf » est un lieu) ;
    - la personne parle juste après : « berkane m3akom », « tilila kat3eyyet » ;
    - elle se présente : « ana tilila », « m3ak souissi ». Sauf si le mot est une ville : « ana casa daba » veut dire
      « je suis à Casa », et une ville seule reste lisible (règle du projet)."""
    avant = _mot_avant(texte, s["debut"])
    if avant and (_RE_PROCHE.fullmatch(avant) or (avant in listes.TITRES_SET and avant != "si" and avant not in listes.PARTICULES_LIEU)):
        return True
    apres = _RE_APRES.match(texte, s["fin"])
    if apres and _normal(apres.group(1)) in _PARLE:
        return True
    return (avant in _SE_PRESENTE and not _RE_VILLE.fullmatch(s["valeur"].strip())
            and not any(_RE_VILLE.fullmatch(m) for m in _mots(s["valeur"])))


def _plausible(mot, span_valeur, loin, apres_prenom=False):
    """Le mot voisin peut-il faire partie du nom ?  loin = caractère au-delà du mot, côté opposé au span."""
    n = _normal(mot)
    if _exclu(n) or "@" in mot or len(n) < 2 or mot in listes.PREPOSITIONS_ARABES:
        return False
    lettres = len(_RE_LETTRE.findall(mot))
    chiffres = sum(c.isdigit() for c in mot)
    if lettres < 2 or chiffres > lettres:
        return False
    if n in listes.PRENOMS_SET or n in listes.NOMS_SET:
        return True
    if apres_prenom and lettres >= 3:
        return True  # « salma chekkouri » : prénom connu trouvé, le mot qui suit est pris (même logique que les listes)
    if not _RE_LATIN.search(mot):
        return False  # arabe : pas de casse pour nous guider, on n'étend pas
    c_mot, c_span = _casse(mot), _casse(span_valeur)
    if c_mot in ("maj", "titre") and c_span in ("maj", "titre", None):
        return True
    if c_mot == "min" and c_span == "min":
        # signature ou énumération : le mot est bordé par une ponctuation ou par la fin du texte
        return loin == "" or loin in ".,;!?\n،؛"
    return False


def _mot_avant(texte, pos):
    """Le mot juste avant la position pos (séparé par des blancs seulement), normalisé, ou ''."""
    m = _RE_AVANT.search(texte, 0, pos)
    return _normal(m.group(1)) if m else ""


def _acceptable(mot):
    n = _normal(mot)
    lettres = len(_RE_LETTRE.findall(mot))
    return (not _exclu(n) and "@" not in mot and lettres >= 3 and sum(c.isdigit() for c in mot) <= lettres
            and mot not in listes.PREPOSITIONS_ARABES)


def etendre(texte, span, occupe):
    """Ajoute au plus un mot plausible de chaque côté, sans entrer dans une zone occupée.
    Un indice de nom (« smiti », « je m'appelle », « ana ») juste avant rattache les deux mots qui suivent :
    « smiti marzak khawla » -> si le modèle n'a vu que « khawla », « marzak » est repris."""
    debut, fin = span["debut"], span["fin"]
    cue_avant_span = _mot_avant(texte, debut) in listes.CUES_NOM
    m = _RE_APRES.match(texte, fin)
    if m:
        mot, f2 = m.group(1), m.end(1)
        loin = texte[f2:].lstrip(" \t")[:1]
        dernier = _normal(_mots(texte[debut:fin])[-1])
        # « kamilia chrbi m3akom » : le modèle n'a vu que « kamilia » ; le mot pris entre un nom et « m3akom » en fait partie.
        suivant = _RE_APRES.match(texte, f2)
        annonce_apres = suivant is not None and _normal(suivant.group(1)) in _ANNONCES_APRES
        if (_plausible(mot, texte[debut:fin], loin, apres_prenom=dernier in listes.PRENOMS_SET)
                or ((cue_avant_span or annonce_apres) and len(_mots(texte[debut:fin])) == 1 and _acceptable(mot))) \
                and all(f2 <= d or fin >= f for d, f in occupe) and not listes.mot_ordinaire(texte, m.start(1), f2):
            fin = f2
    m = _RE_AVANT.search(texte, 0, debut)
    if m:
        mot, d2 = m.group(1), m.start(1)
        loin = texte[:d2].rstrip(" \t")[-1:]
        cue_avant_mot = _mot_avant(texte, d2) in listes.CUES_NOM
        if (_plausible(mot, texte[debut:fin], loin) or (cue_avant_mot and _acceptable(mot))) \
                and all(d2 >= f or debut <= d for d, f in occupe) and not listes.mot_ordinaire(texte, d2, m.end(1)):
            debut = d2
    if (debut, fin) == (span["debut"], span["fin"]):
        return span
    s = dict(span)
    s["debut"], s["fin"], s["valeur"] = debut, fin, texte[debut:fin]
    return s


def post_traiter(texte, spans_ner, reserve):
    """Enchaîne fusion -> rognage -> extension -> fusion, puis écarte ce qui touche une zone réservée."""
    occupe = list(reserve)
    out = []
    for s in fusionner(texte, spans_ner):
        s = rogner(texte, s)
        if s is not None and s["type"] == "NOM":
            s = couper_avant_la_suite(texte, s)
        if s is None:
            continue
        if s["type"] == "NOM" and ((_que_des_lieux(s["valeur"]) and not _designe_comme_personne(texte, s))
                                   or _morceau_de_lieu(texte, s) or _quartier_designe(texte, s)):
            continue
        if s["type"] == "NOM":
            s = etendre(texte, s, occupe)
        out.append(s)
    out = fusionner(texte, out)
    return [s for s in out if all(s["fin"] <= d or s["debut"] >= f for d, f in occupe)]


_RE_MOT_LATIN = re.compile(r"(?<!\w)[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\-]*(?!\w)")


def normaliser_casse(texte):
    """Copie du texte, de même longueur, où chaque mot latin qui n'est pas un mot outil prend une initiale
    majuscule et le reste en minuscules. Sert à relancer un modèle NER qui dépend de la casse
    (XLM-R rate « jalila bouziane » et « HAKIMA RAFIK », mais trouve « Jalila Bouziane »)."""
    def _titre(m):
        mot = m.group(0)
        if _exclu(_normal(mot)) or len(mot) < 2:
            return mot
        t = mot[0].upper() + mot[1:].lower()
        return t if len(t) == len(mot) else mot
    return _RE_MOT_LATIN.sub(_titre, texte)


# Mots après lesquels un nom est attendu. Plus large que listes.CUES_NOM : ici on ne décide rien,
# on aide seulement le modèle NER à regarder le mot suivant.
# « c » (« c'est » en style SMS), ajouté le 14 décembre 2026 : « c kamilia chrbi » n'était vu par aucun des deux modèles
# en minuscules, et XLM-R donne 0,99 à « Kamilia ». Essayé avec les vrais modèles sur 15 phrases sans nom (« c bon »,
# « c pas normal », « c urgent »…) : aucune fausse alerte. « hada » et « hadi » ont été essayés aussi et écartés : aucun
# nom gagné, et « hadi lmerra tania » (la deuxième fois) donnait « Tania » à 0,96.
_INDICES_CASSE = set(listes.CUES_NOM) | {"m3ak", "m3akom", "hna", "ici", "c'est", "cest", "signé", "signe", "mr", "mme",
                                         "mlle", "monsieur", "madame", "si", "lalla", "khoya", "khti", "khouya", "sa7bi",
                                         "c"}
_ANNONCES_APRES = {"m3ak", "m3akom", "m3akoum"}
_RE_MOT_ESPACE = re.compile(r"\S+")


def casse_ciblee(texte):
    """Copie du texte, de même longueur, où quelques mots seulement prennent une initiale majuscule :
    - les deux mots qui suivent un indice de nom (« ana tijani » -> « ana Tijani ») ;
    - les deux derniers mots du message après une ponctuation, là où l'on signe (« merci, othmane » -> « Othmane »).
    XLM-R reconnaît « Tijani » et rate « tijani ». Mettre TOUT le texte en Initiales Majuscules (option --casse,
    mesurée le 11 décembre) crée des fausses alertes sur les verbes darija ; ici on ne touche qu'aux endroits où
    un nom est attendu, et jamais aux mots outils."""
    mots = [(m.group(), m.start(), m.end()) for m in _RE_MOT_ESPACE.finditer(texte)]
    cibles = set()
    for i, (mot, _, fin) in enumerate(mots):
        if _normal(mot.strip(",.;:!?")) in _INDICES_CASSE and mot[-1:] not in ",.;!?":
            for j in (i + 1, i + 2):
                if j < len(mots):
                    cibles.add(j)
                    if mots[j][0][-1:] in ",.;:!?":
                        break
    # « kamilia chrbi m3akom » : le nom vient AVANT « m3ak ». Sans mot devant lui, aucun des deux modèles ne le voit en
    # minuscules (essai du 14 décembre 2026). Les deux mots qui précèdent prennent une majuscule ; le modèle décide.
    for i, (mot, _, _) in enumerate(mots):
        if _normal(mot.strip(",.;:!?")) in _ANNONCES_APRES:
            for j in (i - 1, i - 2):
                if j < 0 or mots[j][0][-1:] in ",.;:!?":
                    break
                cibles.add(j)
    n = len(mots)
    for nb in (1, 2):  # signature : un ou deux mots en fin de message, juste après une ponctuation ou un retour à la ligne
        if n >= nb and (n == nb or mots[n - nb - 1][0][-1:] in ",.;:!?" or "\n" in texte[mots[n - nb - 1][2]:mots[n - nb][1]]):
            cibles |= set(range(n - nb, n))
            break
    copie = list(texte)
    for j in cibles:
        mot, debut, _ = mots[j]
        n = _normal(mot.strip(",.;:!?"))
        if mot.islower() and mot[0].isalpha() and len(n) >= 3 and not _exclu(n) and _RE_LATIN.match(mot):
            maj = mot[0].upper()
            if len(maj) == 1:
                copie[debut] = maj
    return "".join(copie)
