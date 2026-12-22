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

import time

# Modèle retenu le 11 décembre 2026 après le banc d'essai (docs/journal_evaluation.md) :
# seul modèle sans fuite sur les deux jeux, 1 fausse alerte, ~150-230 ms par message sur CPU.
MODELE_PAR_DEFAUT = "Davlan/xlm-roberta-base-ner-hrl"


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


class DetecteurNER:
    def __init__(self, modele=MODELE_PAR_DEFAUT, backend="transformers", seuil=0.5, adresses=False, etiquettes=None):
        self.modele, self.backend, self.seuil, self.adresses = modele, backend, seuil, adresses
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

    def detecter(self, texte, reserve=None):
        reserve = list(reserve) if reserve else []
        spans = []
        bruts = []
        for d, f in decouper_texte(texte):                 # fenêtres pour les textes longs
            for debut, fin, etiquette, score in self._brut(texte[d:f]):
                bruts.append((debut + d, fin + d, etiquette, score))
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
