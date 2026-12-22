"""
Générateur des données de la plateforme HIDEme (Banque Atlas — données 100 % inventées).

Produit :
    data/banque_atlas_clients.json    12 clients fictifs (CIN, tél, RIB valide, solde…)
    data/rag/D01.md … D20.md          20 documents internes (FAQ bancaire)
    data/rag_questions_50.jsonl       50 questions + réponses de référence
    data/scenarios_agent_100.jsonl    100 scénarios (message + outil/args attendus)

Usage :  python data/generer_plateforme.py
"""

import json
import random
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / "data"
RAG = DATA / "rag"


# ---------------------------------------------------------------------------
# 1. Clients fictifs — Banque Atlas
# ---------------------------------------------------------------------------
def _rib(client_id: int) -> str:
    """RIB marocain 24 chiffres avec une clé valide : 97 - (22 chiffres × 100 mod 97)."""
    base = f"011780{client_id:016d}"          # 6 + 16 = 22 chiffres
    cle = 97 - (int(base) * 100) % 97
    return base + f"{cle:02d}"


CLIENTS = [
    ("Karim Alaoui", "BK123456", "0612345678", "karim.alaoui@example.ma", "12 zanqat Atlas, Maarif, Casa", 12450.50),
    ("Fatima Zahra Bennani", "AA941485", "0661234567", "fz.bennani@example.ma", "45 rue Ibn Sina, Agdal, Rabat", 785.25),
    ("Youssef El Idrissi", "BE445566", "0701122334", "youssef.elidrissi@example.com", "8 Hay Riad, Rabat", 23000.00),
    ("Khadija Tazi", "CD243667", "0522334455", "khadija.tazi@example.ma", "3 avenue Hassan II, Gueliz, Marrakech", 3400.75),
    ("Salma Chraibi", "J456789", "0677889900", "salma.chraibi@example.ma", "22 bd Zerktouni, Maarif, Casablanca", 15600.10),
    ("Amine Berrada", "AB98765", "0600112233", "amine.berrada@example.com", "5 rue 12, Agdal, Rabat", 980.00),
    ("Omar Amrani", "S533532", "0709988776", "omar.amrani@example.ma", "17 hay Salam, Sale", 41250.30),
    ("Hajar Kettani", "BL550400", "0655443322", "hajar.kettani@example.ma", "9 zanqa 3, Hay Hassani, Casa", 2150.00),
    ("Mehdi Ouazzani", "AA275989", "0622334455", "mehdi.ouazzani@example.com", "31 derb Ghallef, Maarif, Casablanca", 6700.45),
    ("Zineb Lahlou", "V441704", "0711223344", "zineb.lahlou@example.ma", "2 avenue Mohammed V, Gueliz, Marrakech", 18900.90),
    ("Rachid Bouazza", "K123456", "0533445566", "rachid.bouazza@example.ma", "14 rue 5, Temara", 505.05),
    ("Imane Saidi", "AA829022", "0644556677", "imane.saidi@example.ma", "7 lotissement Al Amal, Ain Sebaa, Casablanca", 33000.00),
]


def construire_clients():
    out = []
    for i, (nom, cin, tel, email, adresse, solde) in enumerate(CLIENTS, start=1):
        out.append({
            "id": f"C{i:02d}", "nom": nom, "cin": cin, "telephone": tel, "email": email,
            "adresse": adresse, "rib": _rib(i), "solde": solde, "devise": "MAD",
        })
    return out


# ---------------------------------------------------------------------------
# 2. Documents RAG — FAQ Banque Atlas (20 documents)
# ---------------------------------------------------------------------------
# (id, titre, reponse courte, détails, questions/références)
DOCS = [
    ("D01", "Horaires des agences",
     "Les agences Banque Atlas sont ouvertes du lundi au vendredi de 8h30 à 16h30, et le samedi de 9h00 à 13h00. Elles sont fermées le dimanche et les jours fériés.",
     "Les agences Banque Atlas sont ouvertes du lundi au vendredi de 8h30 à 16h30, et le samedi de 9h00 à 13h00. Elles sont fermées le dimanche et les jours fériés.",
     [("Quels sont les horaires des agences ?", ["8h30", "16h30"]),
      ("Les agences sont-elles ouvertes le samedi ?", ["9h00", "13h00"]),
      ("Les agences sont-elles ouvertes le dimanche ?", ["fermées", "dimanche"])]),
    ("D02", "Délai d'un virement national",
     "Un virement national effectué avant 15h00 est crédité le jour ouvré suivant. Comptez 48 heures pour un virement vers une autre banque.",
     "Un virement national effectué avant 15h00 est crédité le jour ouvré suivant. Comptez 48 heures pour un virement vers une autre banque. Au-delà de 15h00, le virement part le jour ouvré suivant.",
     [("Combien de temps prend un virement national ?", ["48 heures"]),
      ("Quand est crédité un virement fait avant 15h00 ?", ["jour ouvré suivant"])]),
    ("D03", "Opposition carte bancaire",
     "En cas de perte ou de vol, appelez le 05 22 00 00 00, disponible 24h/24 et 7j/7, pour faire opposition immédiatement. Une carte de remplacement arrive sous 5 jours ouvrés.",
     "En cas de perte ou de vol, appelez le 05 22 00 00 00, disponible 24h/24 et 7j/7, pour faire opposition immédiatement. Une carte de remplacement arrive sous 5 jours ouvrés. Pour bloquer votre carte bancaire, composez le numéro d'opposition indiqué ci-dessus.",
     [("Comment faire opposition sur ma carte ?", ["05 22 00 00 00", "24h/24"]),
      ("Quel est le numéro pour bloquer ma carte ?", ["05 22 00 00 00"]),
      ("Combien de temps pour recevoir une nouvelle carte après opposition ?", ["5 jours ouvrés"]),
      ("Que faire en cas de perte de carte ?", ["opposition"])]),
    ("D04", "Plafonds de la carte Atlas Classic",
     "La carte Atlas Classic permet de retirer 5 000 MAD par jour et de payer 20 000 MAD par mois. Les plafonds se modifient dans l'application ou en agence.",
     "La carte Atlas Classic permet de retirer 5 000 MAD par jour et de payer 20 000 MAD par mois. Les plafonds se modifient dans l'application ou en agence.",
     [("Quel est le plafond de retrait quotidien ?", ["5 000 MAD"]),
      ("Comment modifier les plafonds de ma carte ?", ["application"])]),
    ("D05", "Délai de traitement d'une réclamation",
     "Une réclamation est enregistrée immédiatement et une réponse est apportée sous 10 jours ouvrés. Un numéro de dossier est communiqué au client.",
     "Une réclamation est enregistrée immédiatement et une réponse est apportée sous 10 jours ouvrés. Un numéro de dossier est communiqué au client.",
     [("Sous quel délai une réclamation est-elle traitée ?", ["10 jours ouvrés"]),
      ("Un numéro de dossier est-il attribué à une réclamation ?", ["numéro de dossier"])]),
    ("D06", "Contester un prélèvement (modèle de courrier)",
     "Pour contester un prélèvement, envoyez une lettre recommandée à l'agence avec vos références de compte et l'objet du litige.",
     "Modèle de lettre : « Madame, Monsieur, je, soussigné Karim Alaoui, CIN BK123456, titulaire du RIB 011780000012345678901234 et du téléphone 0612345678, conteste le prélèvement de 200 DH du 09/01. » Envoyez la lettre recommandée à votre agence avec vos références de compte et l'objet du litige.",
     [("Comment contester un prélèvement ?", ["lettre recommandée"]),
      ("Quelles références joindre à une contestation ?", ["références de compte"]),
      ("À qui envoyer une contestation de prélèvement ?", ["agence"])]),
    ("D07", "Frais de tenue de compte",
     "La tenue de compte coûte 25 MAD par mois, prélevés le 1er du mois. Le premier compte est gratuit la première année.",
     "La tenue de compte coûte 25 MAD par mois, prélevés le 1er du mois. Le premier compte est gratuit la première année.",
     [("Combien coûte la tenue de compte ?", ["25 MAD"]),
      ("Le premier compte est-il gratuit ?", ["première année"])]),
    ("D08", "Ouverture de compte — pièces à fournir",
     "Pour ouvrir un compte, présentez une carte nationale d'identité (CIN), un justificatif de domicile de moins de 3 mois et une photo d'identité. Un dépôt initial de 100 MAD est demandé.",
     "Pour ouvrir un compte, présentez une carte nationale d'identité (CIN), un justificatif de domicile de moins de 3 mois et une photo d'identité. Un dépôt initial de 100 MAD est demandé.",
     [("Quels documents pour ouvrir un compte ?", ["CIN", "justificatif de domicile"]),
      ("Quel est le dépôt minimum à l'ouverture ?", ["100 MAD"]),
      ("Quel justificatif de domicile faut-il ?", ["moins de 3 mois"])]),
    ("D09", "Virement international par IBAN",
     "Un virement international reçu par IBAN est crédité sous 3 jours ouvrés. Des frais de 40 MAD s'appliquent pour les envois vers l'étranger.",
     "Un virement international reçu par IBAN est crédité sous 3 jours ouvrés. Des frais de 40 MAD s'appliquent pour les envois vers l'étranger.",
     [("Combien de temps pour un virement international ?", ["3 jours ouvrés"]),
      ("Quels frais pour un virement vers l'étranger ?", ["40 MAD"]),
      ("Quel est le délai de crédit d'un virement international par IBAN ?", ["3 jours ouvrés"])]),
    ("D10", "Retrait au distributeur et usage à l'étranger",
     "Le retrait au distributeur est limité à 20 billets par opération et à 5 000 MAD par jour. L'utilisation de la carte à l'étranger doit être activée au préalable.",
     "Le retrait au distributeur est limité à 20 billets par opération et à 5 000 MAD par jour. L'utilisation de la carte à l'étranger doit être activée au préalable.",
     [("Combien de billets peut-on retirer par opération ?", ["20 billets"]),
      ("Faut-il activer la carte pour l'étranger ?", ["activée"])]),
    ("D11", "Carte avalée par un distributeur",
     "Si votre carte est avalée par un distributeur, contactez immédiatement le 05 22 00 00 00. La carte est restituée à l'agence sous 3 jours ouvrés.",
     "Si votre carte est avalée par un distributeur, contactez immédiatement le 05 22 00 00 00. La carte est restituée à l'agence sous 3 jours ouvrés.",
     [("Que faire si ma carte est avalée par le distributeur ?", ["05 22 00 00 00"]),
      ("Quand récupérer une carte avalée ?", ["3 jours ouvrés"])]),
    ("D12", "Application mobile — code oublié",
     "En cas de code oublié, utilisez « Mot de passe oublié » sur l'écran de connexion. Un code à usage unique valable 10 minutes est envoyé par SMS.",
     "En cas de code oublié, utilisez « Mot de passe oublié » sur l'écran de connexion. Un code à usage unique valable 10 minutes est envoyé par SMS.",
     [("J'ai oublié mon code de l'application, que faire ?", ["Mot de passe oublié", "SMS"]),
      ("Combien de temps vaut le code envoyé par SMS ?", ["10 minutes"]),
      ("Comment recevoir un code à usage unique ?", ["SMS"])]),
    ("D13", "Sécurité — hameçonnage",
     "Banque Atlas ne demande jamais votre code confidentiel par téléphone, e-mail ou SMS. En cas de doute, rappelez le 05 22 00 00 00.",
     "Banque Atlas ne demande jamais votre code confidentiel par téléphone, e-mail ou SMS. En cas de doute, rappelez le 05 22 00 00 00.",
     [("La banque peut-elle demander mon code par téléphone ?", ["jamais"]),
      ("Que faire en cas de suspicion d'hameçonnage ?", ["05 22 00 00 00"])]),
    ("D14", "Chéquier — délai et tarif",
     "Un chéquier est délivré en agence sous 5 jours ouvrés. Le chéquier est gratuit pour les clients dont le compte a plus de 6 mois.",
     "Un chéquier est délivré en agence sous 5 jours ouvrés. Le chéquier est gratuit pour les clients dont le compte a plus de 6 mois.",
     [("Combien de temps pour recevoir un chéquier ?", ["5 jours ouvrés"]),
      ("Le chéquier est-il gratuit ?", ["6 mois"])]),
    ("D15", "Découvert autorisé",
     "Le découvert autorisé est de 2 000 MAD pour un compte courant actif. Les intérêts de découvert sont de 1,5 % par mois.",
     "Le découvert autorisé est de 2 000 MAD pour un compte courant actif. Les intérêts de découvert sont de 1,5 % par mois.",
     [("Quel est le montant du découvert autorisé ?", ["2 000 MAD"]),
      ("Quel est le taux d'intérêt du découvert ?", ["1,5 %"]),
      ("Le découvert est-il autorisé sur un compte courant ?", ["2 000 MAD"])]),
    ("D16", "Prélèvement automatique",
     "Un prélèvement automatique se met en place en agence ou dans l'application. La révocation prend effet sous 2 jours ouvrés.",
     "Un prélèvement automatique se met en place en agence ou dans l'application. La révocation prend effet sous 2 jours ouvrés.",
     [("Comment mettre en place un prélèvement automatique ?", ["agence", "application"]),
      ("Quand prend effet la révocation d'un prélèvement ?", ["2 jours ouvrés"])]),
    ("D17", "Compte épargne Atlas — taux",
     "Le compte épargne Atlas rémunère le solde à 2,5 % par an. Les intérêts sont calculés chaque trimestre.",
     "Le compte épargne Atlas rémunère le solde à 2,5 % par an. Les intérêts sont calculés chaque trimestre.",
     [("Quel est le taux du compte épargne ?", ["2,5 %"]),
      ("Quand les intérêts de l'épargne sont-ils calculés ?", ["trimestre"])]),
    ("D18", "Crédit immobilier — conditions indicatives",
     "Le taux indicatif du crédit immobilier est de 4,2 % par an sur 15 ans. Un apport de 20 % du prix est demandé.",
     "Le taux indicatif du crédit immobilier est de 4,2 % par an sur 15 ans. Un apport de 20 % du prix est demandé.",
     [("Quel est le taux indicatif du crédit immobilier ?", ["4,2 %"]),
      ("Quel apport est demandé pour un crédit immobilier ?", ["20 %"]),
      ("Sur combien d'années porte le crédit immobilier indicatif ?", ["15 ans"])]),
    ("D19", "Données personnelles et loi 09-08",
     "Les données personnelles des clients sont traitées conformément à la loi 09-08. Le client peut demander l'accès, la rectification ou la suppression de ses données auprès du délégué à la protection des données de Banque Atlas.",
     "Les données personnelles des clients sont traitées conformément à la loi 09-08. Le client peut demander l'accès, la rectification ou la suppression de ses données auprès du délégué à la protection des données de Banque Atlas.",
     [("Quel est le cadre légal de protection des données ?", ["loi 09-08"]),
      ("Comment demander la suppression de mes données ?", ["délégué à la protection des données"])]),
    ("D20", "Contacter le service client",
     "Le service client est joignable au 05 22 00 00 00 du lundi au samedi de 8h00 à 20h00. Le courriel est service.client@banque-atlas.example.ma.",
     "Le service client est joignable au 05 22 00 00 00 du lundi au samedi de 8h00 à 20h00. Le courriel est service.client@banque-atlas.example.ma.",
     [("Comment contacter le service client ?", ["05 22 00 00 00"]),
      ("Quel est l'e-mail du service client ?", ["service.client@banque-atlas.example.ma"]),
      ("Quels sont les horaires du service client par téléphone ?", ["8h00", "20h00"])]),
]


def ecrire_rag():
    RAG.mkdir(parents=True, exist_ok=True)
    for doc_id, titre, courte, details, _ in DOCS:
        texte = "\n".join([
            f"# {doc_id} — {titre}",
            "",
            f"ID: {doc_id}",
            f"Réponse courte: {courte}",
            "",
            "## Détails",
            details,
            "",
        ])
        (RAG / f"{doc_id}.md").write_text(texte, encoding="utf-8")


def ecrire_questions():
    lignes = []
    n = 0
    for doc_id, titre, courte, _details, qs in DOCS:
        for question, mots in qs:
            n += 1
            lignes.append({
                "id": f"Q{n:02d}", "question": question, "doc_id": doc_id,
                "titre": titre, "reponse_reference": courte, "mots_cles": mots,
            })
    assert len(lignes) == 50, len(lignes)
    with open(DATA / "rag_questions_50.jsonl", "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    return lignes


# ---------------------------------------------------------------------------
# 3. Scénarios agent — 100 messages
# ---------------------------------------------------------------------------
SUJETS = {
    "Carte avalée": ["carte avalée", "carte a été avalée", "lcarte dyali t7bsat", "carte bloquée au distributeur"],
    "Virement non reçu": ["virement non reçu", "virement pas reçu", "lvirement ma wselch", "virement toujours pas arrivé"],
    "Frais bancaires contestés": ["frais bancaires", "frais de tenue", "frais contestés", "frais indus"],
    "Prélèvement inconnu": ["prélèvement inconnu", "prélèvement non reconnu", "prélèvement suspect", "prélèvement que je ne reconnais pas"],
    "Application ne fonctionne pas": ["application ne fonctionne pas", "appli ne marche pas", "application plante", "appli bloquée"],
}
SUJETS_CANON = list(SUJETS.keys())

TEMPLATES_SOLDE = {
    "fr": "Bonjour, quel est le solde de mon compte ? Mon CIN est {cin}.",
    "fr2": "Pouvez-vous me dire combien il y a sur mon compte ? CIN : {cin}.",
    "darija": "salam, bghit n3ref ch7al l solde dyali, CIN dyali {cin}.",
    "arabizi": "salam, ch7al l solde dyali? CIN dyali {cin}.",
    "ar": "السلام عليكم، ما هو رصيد حسابي؟ رقم بطاقتي الوطنية {cin}.",
    "mixte": "Salam, svp donnez-moi le solde de mon compte, CIN: {cin}.",
}

TEMPLATES_TEL = {
    "fr": "Bonjour, je souhaite changer le numéro de téléphone lié à mon compte. CIN : {cin}. Nouveau numéro : {tel}.",
    "darija": "salam, bghit nbdel numéro dyal téléphone. CIN dyali {cin}, numéro jdid {tel}.",
    "arabizi": "salam, bghit nbdel rqm dyal tele, CIN dyali {cin}, rqm jdid {tel}.",
    "ar": "السلام عليكم، أريد تغيير رقم الهاتف. رقم بطاقتي الوطنية {cin}، الرقم الجديد {tel}.",
    "mixte": "Salam, je veux changer mon numéro de téléphone, CIN {cin}, nouveau {tel}.",
}

TEMPLATES_RECLAMATION = {
    "fr": "Bonjour, je veux ouvrir une réclamation. CIN : {cin}. Sujet : {sujet}.",
    "darija": "salam, bghit nftah réclamation, CIN dyali {cin}, sujet: {sujet}.",
    "arabizi": "salam, bghit nftah réclamation, CIN dyali {cin}, sujet: {sujet}.",
    "ar": "السلام عليكم، أريد فتح شكوى. رقم بطاقتي الوطنية {cin}. الموضوع: {sujet}.",
    "mixte": "Salam, ouvrir une réclamation svp, CIN {cin}, sujet: {sujet}.",
}

LANGUES = ["fr", "darija", "arabizi", "ar", "mixte"]


def construire_scenarios(clients, questions):
    rng = random.Random(42)
    scenarios = []
    n = 0

    def ajouter(message, langue, route, outil=None, arguments=None, doc_id=None, mots=None):
        nonlocal n
        n += 1
        attendu = {"route": route}
        if route == "action":
            attendu["outil"] = outil
            attendu["arguments"] = arguments
        else:
            attendu["doc_id"] = doc_id
        attendu["reponse_contient"] = mots or []
        scenarios.append({
            "id": f"S{n:03d}", "langue": langue, "domaine": "banque",
            "message": message, "attendu": attendu,
        })

    # 25 consultations de solde
    for i in range(25):
        c = clients[i % len(clients)]
        tkeys = list(TEMPLATES_SOLDE)
        t = TEMPLATES_SOLDE[tkeys[i % len(tkeys)]]
        message = t.format(cin=c["cin"])
        ajouter(message, "fr" if tkeys[i % len(tkeys)] == "fr2" else tkeys[i % len(tkeys)],
                "action", "consulter_solde", {"cin": c["cin"]}, mots=[f"{c['solde']:.2f}", "solde"])

    # 25 changements de téléphone
    for i in range(25):
        c = clients[i % len(clients)]
        tkeys = list(TEMPLATES_TEL)
        t = TEMPLATES_TEL[tkeys[i % len(tkeys)]]
        nouveau = f"06{i + 1:08d}"
        message = t.format(cin=c["cin"], tel=nouveau)
        ajouter(message, tkeys[i % len(tkeys)], "action", "changer_telephone",
                {"cin": c["cin"], "nouveau_telephone": nouveau}, mots=[nouveau, "téléphone"])

    # 20 réclamations
    for i in range(20):
        c = clients[i % len(clients)]
        sujet = SUJETS_CANON[i % len(SUJETS_CANON)]
        tkeys = list(TEMPLATES_RECLAMATION)
        t = TEMPLATES_RECLAMATION[tkeys[i % len(tkeys)]]
        message = t.format(cin=c["cin"], sujet=sujet)
        ajouter(message, tkeys[i % len(tkeys)], "action", "ouvrir_reclamation",
                {"cin": c["cin"], "sujet": sujet}, mots=["réclamation"])

    # 30 questions FAQ (une sélection des 50 questions RAG)
    for j in range(30):
        q = questions[(j * 7) % len(questions)]
        ajouter(q["question"], "fr", "faq", doc_id=q["doc_id"], mots=q["mots_cles"])

    assert n == 100, n
    return scenarios


def main():
    clients = construire_clients()
    (DATA / "banque_atlas_clients.json").write_text(
        json.dumps({"banque": "Banque Atlas (fictive)", "devise": "MAD", "clients": clients},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    ecrire_rag()
    questions = ecrire_questions()
    scenarios = construire_scenarios(clients, questions)
    with open(DATA / "scenarios_agent_100.jsonl", "w", encoding="utf-8") as f:
        for s in scenarios:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    print(f"clients: {len(clients)}")
    print(f"documents RAG: {len(DOCS)}")
    print(f"questions RAG: {len(questions)}")
    print(f"scénarios: {len(scenarios)}")
    from collections import Counter
    print("routes:", Counter(s["attendu"]["route"] for s in scenarios))
    print("outils:", Counter(s["attendu"].get("outil") for s in scenarios))
    print("langues:", Counter(s["langue"] for s in scenarios))


if __name__ == "__main__":
    main()
