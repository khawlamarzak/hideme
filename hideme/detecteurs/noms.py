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

Tout est purement lexical, sans modèle : c'est rapide et facile à expliquer devant un jury.
"""

import re

from hideme.detecteurs import listes

MOTS_EXCLUS = set(listes.MOTS_OUTILS) | listes.TITRES_SET | set("""
ici smiya smiyti smiti smit smitek smito smitha smiyt cordialement merci bonjour bonsoir salam salut
slm svp stp ana rah daba bghit bghina kat ka ga ghadi ghad dyal dyali carte compte rib cin tel
monsieur madame mme mlle mr m client cliente agence banque bank visa mastercard rdv
cheque chèque cheques chéquier chequier virement solde facture contrat recharge abonnement consommation
mot code pin appli application service reclamation réclamation frais prelevement prélèvement
mobile telephone téléphone portable wifi internet fibre forfait pass ligne puce sim
chofo chof liya lik lina momkin mumkin wach wah ghalet ftou nakhod n9der bghit 3afak 3afakom
""".split())


def _exclu(n):
    """Mot outil, ou nom commun avec le préfixe darija « l » (lcarte, lcheque, lcompte)."""
    return n in MOTS_EXCLUS or (len(n) > 3 and n[0] == "l" and n[1:] in MOTS_EXCLUS)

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


def _plausible(mot, span_valeur, loin, apres_prenom=False):
    """Le mot voisin peut-il faire partie du nom ?  loin = caractère au-delà du mot, côté opposé au span."""
    n = _normal(mot)
    if _exclu(n) or "@" in mot or len(n) < 2:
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
    return not _exclu(n) and "@" not in mot and lettres >= 3 and sum(c.isdigit() for c in mot) <= lettres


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
        if (_plausible(mot, texte[debut:fin], loin, apres_prenom=dernier in listes.PRENOMS_SET)
                or (cue_avant_span and len(_mots(texte[debut:fin])) == 1 and _acceptable(mot))) \
                and all(f2 <= d or fin >= f for d, f in occupe):
            fin = f2
    m = _RE_AVANT.search(texte, 0, debut)
    if m:
        mot, d2 = m.group(1), m.start(1)
        loin = texte[:d2].rstrip(" \t")[-1:]
        cue_avant_mot = _mot_avant(texte, d2) in listes.CUES_NOM
        if (_plausible(mot, texte[debut:fin], loin) or (cue_avant_mot and _acceptable(mot))) \
                and all(d2 >= f or debut <= d for d, f in occupe):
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
        if s is None:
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
