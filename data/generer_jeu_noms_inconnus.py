"""
Jeu de test « noms inconnus » : des messages dont les noms de famille ne sont PAS dans les listes du bouclier.

But : mesurer ce que la couche 3 (NER) apporte vraiment. Sur ce jeu, les listes ne peuvent pas aider.
- v2.2 (règles + listes) ne trouve un nom que grâce au contexte (« smiti », « ana »…) et à la règle « prénom + mot inconnu ».
- v3 (+ NER) doit trouver les noms sans contexte, comme une signature en fin de message.

Trois familles de messages, à parts égales :
  A. prénom connu + nom inconnu, avec contexte    (« smiti Karim Boukhris »)
  B. prénom inconnu + nom inconnu, avec contexte  (« ana Yassir Ettalbi »)
  C. nom sans aucun contexte : signature en fin de message, ou nom avant prénom
     (« … merci. Ettalbi Soufiane », « BOUKHRIS Hind, bghit … »)

Réutilise les gabarits et les générateurs de generer_jeu_test.py. Toutes les valeurs sont inventées.

Usage :
    python data/generer_jeu_noms_inconnus.py            # 45 messages, graine 7
    python data/generer_jeu_noms_inconnus.py --n 90
"""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import generer_jeu_test as g  # noqa: E402

# Noms de famille marocains plausibles, ABSENTS de hideme/detecteurs/listes.py (vérifié le 11 décembre 2026).
NOMS_INCONNUS = """boukhris ettalbi oubella azergui lamrabet nahil bouchareb sbai ouchen afkir zaoui elmoutaouakil
lgnaoui benabdeljalil ajdir boulahya chahboun dahmani elghorfi fettah ghallab hamouchi idmoussa jebbar
kaddouri khlifi lahbabi mahboub mezgueldi nafii ouahmane rhanem toumi zougari akharaz bensalem bihi
boutahar chekkouri daifi elbaz errami fakhreddine gharib hajri ichou jarmouni kabbouri khoudri lachgar
mejjati moutaouakkil nejjari oukacha rahali sabir sahli zerhouni amezian bouziane chafai dergaoui
elhajjam fadili guerraoui hammani ikhlef jelloul karroum lamkadem marzouk nasser rafik serroukh wahabi""".split()
NOMS_INCONNUS_AR = """بوخريس الطالبي أوبلا أزركي لمرابط نهيل بوشارب السباعي أوشن أفقير الزاوي المتوكل الكناوي
بن عبد الجليل أجدير بولحية شهبون الدحماني الغرفي فتاح غلاب حموشي إدموسى جبار قدوري خليفي لحبابي
محبوب مزكلدي نافع وحمان رحنم التومي الزوكاري أخراز بنسالم بيهي بوطاهر الشقوري ضايفي الباز الرامي
فخر الدين غريب حجري إيشو الجرموني كبوري خودري لشكر المجاطي النجاري أوقشة الرحالي صابر السهلي الزرهوني""".split()
PRENOMS_INCONNUS = ["rachida", "abdelhadi", "hakima", "nouhaila", "yassir", "zakariya", "jalila"]
PRENOMS_INCONNUS_AR = ["رشيدة", "عبد الهادي", "حكيمة", "نهيلة", "ياسر", "زكريا", "جليلة"]


def majuscule(s):
    return " ".join(m[:1].upper() + m[1:] for m in s.split())


def gen_nom_inconnu(rng, langue, famille):
    """famille A : prénom connu + nom inconnu ; B : prénom inconnu + nom inconnu."""
    if langue == "ar":
        p = rng.choice(g.NOMS_ARABE).split()[0] if famille == "A" else rng.choice(PRENOMS_INCONNUS_AR)
        return f"{p} {rng.choice(NOMS_INCONNUS_AR)}"
    nom = rng.choice(NOMS_INCONNUS)
    if famille == "A":
        p = rng.choice(g.PRENOMS_ARABIZI if langue == "darija" and rng.random() < 0.5 else g.PRENOMS_LATIN)
    else:
        p = rng.choice(PRENOMS_INCONNUS)
    forme = rng.random()
    if forme < 0.4:
        return f"{majuscule(p)} {majuscule(nom)}"
    if forme < 0.7:
        return f"{p.lower()} {nom}"
    return f"{p.upper()} {nom.upper()}"


# Famille C : le nom apparaît sans mot de contexte.
GABARITS_C = [
    ("C01", "banque", "fr", "Bonjour, ma carte a été avalée par le guichet de l'agence {CODE_AGENCE} hier soir. Merci de me dire quoi faire. {NOM}"),
    ("C02", "banque", "fr", "Je conteste le prélèvement de {MONTANT} DH du {DATE_RDV}. Cordialement, {NOM}"),
    ("C03", "banque", "darija", "salam, lvirement {REF_VIREMENT} mazal ma wsel, 3afakom chofo liya. {NOM}"),
    ("C04", "banque", "darija", "{NOM}, bghit n3ref ch7al lfrais dyal lcarte visa had l3am, w wach kayn chi promo"),
    ("C05", "banque", "mixte", "Bonjour, {NOM} ici, j'ai un problème avec l'appli, kat3tini erreur mn lbare7. Num client {NUM_CLIENT}"),
    ("C06", "banque", "fr", "Bonjour, pouvez-vous m'envoyer une attestation de RIB ? Merci d'avance. {NOM}, numéro client {NUM_CLIENT}"),
    ("C07", "telecom", "darija", "rqm dyali t9ta3 mn lbare7, 3afakom chofo liya chno kayn. {NOM}, contrat {NUM_CONTRAT}"),
    ("C08", "telecom", "fr", "Le technicien n'est pas venu le {DATE_RDV}. Réclamation {NUM_RECLAMATION}. {NOM}"),
    ("C09", "banque", "ar", "من فضلكم، التحويل رقم {REF_VIREMENT} لم يصل بعد. {NOM}"),
    ("C10", "banque", "ar", "{NOM}. أريد معرفة رصيد حسابي، رقم الزبون {NUM_CLIENT}"),
]


def generer(n, seed):
    rng = random.Random(seed)
    # Gabarits A/B : ceux du générateur de base qui contiennent un {NOM} avec contexte
    base = [gab for gab in g.GABARITS if "{NOM}" in gab[3]]
    tiers = n // 3
    plan = [("A", rng.choice(base)) for _ in range(tiers)] + \
           [("B", rng.choice(base)) for _ in range(tiers)] + \
           [("C", rng.choice(GABARITS_C)) for _ in range(n - 2 * tiers)]
    rng.shuffle(plan)
    lignes = []
    for i, (famille, gab) in enumerate(plan, start=1):
        # on remplace temporairement gen_nom par le générateur de noms inconnus
        g.ENTITES["NOM"] = (lambda fam: (lambda r, langue: gen_nom_inconnu(r, langue, "A" if fam == "A" else "B")))(famille)
        ligne = {"id": 2000 + i, **g.remplir(gab, rng)}
        ligne["famille"] = famille
        g.verifier(ligne)
        lignes.append(ligne)
    g.ENTITES["NOM"] = g.gen_nom
    return lignes


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=45)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--sortie", default=None)
    args = ap.parse_args()
    sortie = Path(args.sortie) if args.sortie else Path(__file__).parent / f"jeu_test_noms_inconnus_{args.n}.jsonl"
    lignes = generer(args.n, args.seed)
    with open(sortie, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    print("Écrit :", sortie)
    g.resume(lignes)
    from collections import Counter
    print("Familles :", dict(Counter(l["famille"] for l in lignes)))
