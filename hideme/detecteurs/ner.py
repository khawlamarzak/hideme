"""
Bouclier HIDEme — couche 3 : modèle NER local.

Rôle : trouver les noms (et éventuellement les adresses) que les règles et les listes ratent,
typiquement un nom de famille inconnu des listes, sans mot de contexte ("Ettalbi Soufiane").

Le modèle tourne en local, sur la machine de l'entreprise. Le texte ne sort pas.
Ce n'est pas un grand modèle de langage : c'est un petit classifieur de mots (type BERT, ~200 Mo).

Deux familles de modèles sont acceptées :
  - backend "transformers" : un modèle de classification de tokens (PER / LOC / ORG / MISC),
      ex. Davlan/bert-base-multilingual-cased-ner-hrl, hananour/darija-ner, AchrafSoltani/MoRoBERTa
  - backend "gliner" : GLiNER, NER "zéro-shot" où l'on décrit les étiquettes en mots,
      ex. urchade/gliner_multi-v2.1 avec les étiquettes ["person", "address"]

API :
    ner = DetecteurNER("Davlan/bert-base-multilingual-cased-ner-hrl")
    ner.detecter(texte, reserve=None) -> [ {"debut", "fin", "type", "valeur", "score"} ... ]

`reserve` = zones déjà prises par les couches 1 et 2 : le NER ne les touche pas.
"""

import os
import re
import threading
import time

# Modèle retenu le 11 décembre 2026 après le banc d'essai (docs/journal_evaluation.md) :
# seul modèle sans fuite sur les deux jeux, 1 fausse alerte, ~150-230 ms par message sur CPU.
MODELE_PAR_DEFAUT = "Davlan/xlm-roberta-base-ner-hrl"
# Sur la copie à casse ciblée, on ne garde que les noms dont le modèle est sûr. Mesuré le 13 décembre 2026 :
# les vrais noms sortent entre 0.82 et 1.00 (« ana Tijani » 0.96, « ana Lachgar » 0.98), les faux entre 0.43 et
# 0.74 (« ana Salarié » 0.74, « ana Bdelt » 0.52, « hna Charika » 0.74).
SEUIL_CASSE_CIBLEE = 0.8
# Le modèle entraîné sur place est très sûr de lui sur les vrais noms. Mesuré le 24 décembre 2026 sur les quatre jeux :
# les 147 vrais noms sortent entre 0,89 et 1,00 ; quatre fausses alertes sur onze sortent sous 0,8 (« nefhem » 0,57,
# « liha » 0,76, « mazal » 0,79). On lui demande donc 0,8, quel que soit le seuil des autres modèles.
SEUIL_ENTRAINE = 0.8


def entraine_sur_place(modele):
    """Vrai pour un modèle fabriqué par entrainement/entrainer.py (le dossier contient entrainement.json)."""
    return os.path.isfile(os.path.join(str(modele), "entrainement.json"))


def _libre(reserve, debut, fin):
    return all(fin <= d or debut >= f for d, f in reserve)


# Mots de contexte que le NER prend parfois pour un prénom (« Smiya » dans
# « Smiya dyal lcompte SALMA MAHBOUB »). Ce ne sont jamais des noms de personnes.
MOTS_NER_A_IGNORER = {"smiya", "smiti", "smito", "smit", "smiy", "smia",
                      "nom", "client", "titulaire", "compte", "salam", "bonjour", "ana", "salam"}


def decouper_texte(texte, taille_max=1200, chevauchement=200):
    """Fenêtres (debut, fin) pour un texte long, avec chevauchement et coupure sur un espace.

    Le pipeline XLM-R tronque au-delà d'environ 512 tokens : sans découpage, les noms
    situés à la fin d'un message long n'étaient jamais détectés. Chaque fenêtre est
    analysée séparément puis les positions sont ramenées aux indices du texte entier.
    """
    n = len(texte)
    if n <= taille_max:
        return [(0, n)]
    fenetres = []
    debut = 0
    while debut < n:
        fin = min(n, debut + taille_max)
        if fin < n:
            coupe = texte.rfind(" ", debut + taille_max // 2, fin)
            if coupe > debut:
                fin = coupe
        fenetres.append((debut, fin))
        if fin >= n:
            break
        debut = max(debut + 1, fin - chevauchement)
    return fenetres


def _type_hideme(etiquette, adresses):
    """PER / PERS / PERSON / person -> NOM ; LOC / address -> ADRESSE (si activé) ; sinon None."""
    e = etiquette.upper()
    e = e.split("-")[-1]  # B-PER -> PER
    if "PER" in e:
        return "NOM"
    if adresses and (e in ("LOC", "LOCATION", "ADDRESS", "ADRESSE", "GPE")):
        return "ADRESSE"
    return None


def _nettoyer(texte, debut, fin):
    """Retire les espaces et la ponctuation en bord de span. Renvoie (debut, fin) ou None si vide."""
    while debut < fin and texte[debut] in " \t\n,.;:!?،؛«»\"'()[]":
        debut += 1
    while fin > debut and texte[fin - 1] in " \t\n,.;:!?،؛«»\"'()[]":
        fin -= 1
    return (debut, fin) if fin > debut else None


def _fragment_de_mot(texte, debut, fin):
    """Vrai si la zone couvre moins de la moitié du ou des mots qu'elle touche.

    Vu le 24 décembre 2026 avec le modèle entraîné sur place : dans « lcarte dyali tsar9at », il n'étiquette que le
    « t » de « tsar9at » (score 0,85). Le reste du bouclier étend ensuite la zone au mot entier, et « tsar9at »
    (volée) est masqué. Un vrai nom, lui, est étiqueté en entier : un fragment trahit une hésitation du modèle."""
    d, f = debut, fin
    while d > 0 and texte[d - 1].isalnum():
        d -= 1
    while f < len(texte) and texte[f].isalnum():
        f += 1
    return (fin - debut) < 0.5 * (f - d)


# Un possessif de darija (« dyali », « dyalha », « ديالي »…) et le mot qui le précède.
RE_POSSESSIF = re.compile(r"(\S+)\s+(?:d[iy]al(?:i|ek|k|o|ou|ha|na|kom|hom)|ديال(?:ي|ك|و|ها|نا|كم|هم))[\s,:]*$", re.IGNORECASE)
_ROLE = (r"(?:l?conseill[eè]re?|l?agent|l?modir|l?directeur|l?directrice|l?mowddaf|l?patron|l?garant|l?associ[ée]e?"
         r"|l?b[ée]n[ée]ficiaire|chrik|chriki|المدير|الموظف|المستشار)")


def _apres_possessif_d_objet(texte, debut):
    """Vrai si la zone suit « <objet> dyali » : « lcarte dyali tsar9at », « lcompte dyali khawi ».

    En darija, ce qui suit dit alors quelque chose de l'objet (volée, vide, bloquée) : ce n'est pas un nom. Vu le
    24 décembre 2026 : le modèle entraîné sur place masquait « tsar9at », « khawi », « trefuza » à cette place.
    Si le mot d'avant est une personne (« khoya dyali ouissal », « lconseiller dyali… »), un nom reste possible :
    la règle ne s'applique pas. « smiya dyali X » est traité avant, par la couche 2."""
    m = RE_POSSESSIF.search(texte[:debut])
    if not m:
        return False
    from hideme.detecteurs import listes
    return not re.fullmatch(listes._PROCHE + "|" + _ROLE, m.group(1), re.IGNORECASE)


# Un mot de possession : « 3andi », « 3ndna », « ma3ndich », « عندي », « j'ai », et rien d'autre jusqu'à la zone.
RE_POSSESSION = re.compile(r"(?:^|[\s,.;:!?،])(?:(?:ma\s?)?3a?nd(?:i|ek|k|o|ou|ha|na|kom|hom)(?:ch)?|(?:ما)?عند(?:ي|ك|و|ها|نا|كم|هم)ش?"
                           r"|j['’ ]?ai|nous\s+avons)[ \t]+$", re.IGNORECASE)


def _apres_possession(texte, debut, fin):
    """Vrai si la zone suit directement un mot de possession et ne porte aucune majuscule : « 3andi amal f service
    dyalkom » (j'ai espoir en votre service), « 3andi mouchkila », « عندي مشكل ».

    Ce qu'on possède est une chose : un espoir, un problème, un compte. Vu le 27 décembre 2026 : le modèle entraîné sur
    place donnait 0,999 à « amal » à cette place, parce qu'Amal est aussi un prénom. Avec une majuscule (« 3andi Amal »),
    le client a désigné quelqu'un : la règle ne s'applique pas. Pour une personne, on dit d'ailleurs qui elle est avant
    son nom (« 3andi khoya karim ») : le nom ne suit plus le mot de possession, et la règle ne le touche pas."""
    return RE_POSSESSION.search(texte[:debut]) is not None and not any(c.isupper() for c in texte[debut:fin])


def _fusionner(texte, spans):
    """Fusionne deux spans voisins du même type séparés par un seul espace ("Ettalbi" + "Soufiane")."""
    spans = sorted(spans, key=lambda s: s["debut"])
    out = []
    for s in spans:
        if out and out[-1]["type"] == s["type"] and 0 <= s["debut"] - out[-1]["fin"] <= 1 \
                and texte[out[-1]["fin"]:s["debut"]].strip() == "":
            out[-1]["fin"] = s["fin"]
            out[-1]["valeur"] = texte[out[-1]["debut"]:s["fin"]]
            out[-1]["score"] = min(out[-1]["score"], s["score"])
        else:
            out.append(dict(s))
    return out


def _surs_et_voisins(bruts, seuil_sur, seuil):
    """Sur la copie à casse modifiée : les spans dont le modèle est sûr, et leur voisin immédiat de même étiquette s'il
    passe le seuil ordinaire. Vu le 14 décembre 2026 : « c Kamilia Chrbi » sort en deux morceaux, « Kamilia » à 0,99 et
    « Chrbi » à 0,65. Sans cette règle le nom de famille restait en clair à côté du prénom masqué."""
    bruts = sorted(bruts, key=lambda b: b[0])
    garde = [b[3] >= seuil_sur for b in bruts]
    for i, b in enumerate(bruts):
        if garde[i] or b[3] < seuil:
            continue
        for j in (i - 1, i + 1):
            if 0 <= j < len(bruts) and bruts[j][3] >= seuil_sur and bruts[j][2].split("-")[-1] == b[2].split("-")[-1] \
                    and 0 <= max(b[0], bruts[j][0]) - min(b[1], bruts[j][1]) <= 1:
                garde[i] = True
    return [b for b, g in zip(bruts, garde) if g]


class DetecteurNER:
    sur_place = False   # vrai seulement pour le modèle entraîné sur place (voir __init__)

    def __init__(self, modele=MODELE_PAR_DEFAUT, backend="transformers", seuil=0.5, adresses=False, etiquettes=None,
                 casse=False, casse_ciblee=None):
        """casse=True : le modèle est aussi lancé sur une copie du texte à la casse normalisée (Initiales
        Majuscules), car les modèles entraînés sur du texte soigné ratent « jalila bouziane » et « HAKIMA RAFIK ».
        casse_ciblee=True : version prudente de la même idée, voir noms.casse_ciblee. Le modèle n'est relancé
        que si la copie diffère du texte, donc seulement quand un nom est attendu quelque part.
        casse_ciblee=None (défaut) : oui pour un modèle du commerce, non pour le modèle entraîné sur place. Celui-ci a
        appris les noms en minuscules : la copie ne lui apporte rien, et elle lui fait voir un nom dans « ana Mrid »
        (mesuré le 24 décembre 2026 : « mrid », « vraiment déçu » masqués à tort avec la copie, pas sans)."""
        self.modele, self.backend, self.seuil, self.adresses, self.casse = modele, backend, seuil, adresses, casse
        sur_place = self.sur_place = backend == "transformers" and entraine_sur_place(modele)
        self.casse_ciblee = (not sur_place) if casse_ciblee is None else casse_ciblee
        if sur_place:
            self.seuil = max(seuil, SEUIL_ENTRAINE)
        # Un seul appel à la fois : les tokenizers rapides de Hugging Face ne supportent pas deux fils en même temps
        # (erreur « Already borrowed »), et l'API traite plusieurs requêtes en parallèle.
        self._verrou = threading.Lock()
        self.temps_chargement = None
        t0 = time.time()
        if backend == "transformers":
            from transformers import pipeline
            self.pipe = pipeline("token-classification", model=modele, aggregation_strategy="simple", device=-1)
        elif backend == "gliner":
            from gliner import GLiNER
            self.model = GLiNER.from_pretrained(modele)
            self.etiquettes = etiquettes or (["person", "address"] if adresses else ["person"])
        else:
            raise ValueError("backend inconnu : " + backend)
        self.temps_chargement = time.time() - t0

    def _brut(self, texte):
        """Renvoie des spans (debut, fin, etiquette, score) avant filtrage."""
        if self.backend == "transformers":
            return [(r["start"], r["end"], r["entity_group"], float(r["score"])) for r in self.pipe(texte)]
        res = self.model.predict_entities(texte, self.etiquettes, threshold=self.seuil)
        return [(r["start"], r["end"], r["label"], float(r["score"])) for r in res]

    def _bruts_decoupes(self, texte):
        """Comme _brut, mais par fenêtres pour les textes longs (le pipeline tronque vers 512 tokens)."""
        bruts = []
        for d, f in decouper_texte(texte):
            for debut, fin, etiquette, score in self._brut(texte[d:f]):
                bruts.append((debut + d, fin + d, etiquette, score))
        return bruts

    def detecter(self, texte, reserve=None):
        reserve = list(reserve) if reserve else []
        from hideme.detecteurs import noms
        copies = []   # (copie du texte, seuil propre à cette copie)
        if self.casse:
            copies.append((noms.normaliser_casse(texte), self.seuil))
        elif self.casse_ciblee:
            copies.append((noms.casse_ciblee(texte), max(self.seuil, SEUIL_CASSE_CIBLEE)))
        with self._verrou:
            bruts = list(self._bruts_decoupes(texte))
            for copie, seuil in copies:
                if copie != texte:  # même longueur : les positions valent pour le texte d'origine
                    bruts += _surs_et_voisins(self._bruts_decoupes(copie), seuil, self.seuil)
        spans = []
        for debut, fin, etiquette, score in bruts:
            if score < self.seuil:
                continue
            type_ = _type_hideme(etiquette, self.adresses)
            if type_ is None:
                continue
            borne = _nettoyer(texte, debut, fin)
            if borne is None:
                continue
            debut, fin = borne
            if texte[debut:fin].strip().lower() in MOTS_NER_A_IGNORER:
                continue
            if noms.que_des_mots_ordinaires(texte, debut, fin):   # « ana deja », « Ana bdelt », le « ل » de « ليا »
                continue
            if _apres_possession(texte, debut, fin):   # « 3andi amal f service dyalkom »
                continue
            if self.sur_place and (_fragment_de_mot(texte, debut, fin) or _apres_possessif_d_objet(texte, debut)):
                continue
            spans.append({"debut": debut, "fin": fin, "type": type_, "valeur": texte[debut:fin], "score": score})
        trouves = []
        for s in _fusionner(texte, spans):
            if _libre(reserve, s["debut"], s["fin"]):
                trouves.append(s)
                reserve.append((s["debut"], s["fin"]))
        return trouves


if __name__ == "__main__":
    import sys
    modele = sys.argv[1] if len(sys.argv) > 1 else MODELE_PAR_DEFAUT
    backend = "gliner" if "gliner" in modele.lower() else "transformers"
    print("Chargement de", modele, "...")
    ner = DetecteurNER(modele, backend=backend, adresses=True)
    print(f"chargé en {ner.temps_chargement:.1f} s")
    for t in ["bonjour, ma carte a été bloquée. merci de la débloquer. Ettalbi Soufiane",
              "salam, smiti oussama boukhris w lcarte dyali tsar9at f tram",
              "السلام عليكم، اسمي أمين الكتاني، بطاقتي البنكية ضاعت",
              "je suis à Casablanca et je n'ai pas de compte chez vous"]:
        t0 = time.time()
        res = ner.detecter(t)
        print(f"{(time.time()-t0)*1000:6.0f} ms  {t}")
        for e in res:
            print(f"           {e['type']:8} {e['valeur']!r}  ({e['score']:.2f})")
