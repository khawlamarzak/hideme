# -*- coding: utf-8 -*-
"""Génère le rapport final HIDEme en .docx (puis conversion PDF externe).

Lancement :  python docs/generer_rapport_final.py
"""

import json
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

RACINE = Path(__file__).resolve().parents[1]
FIG = RACINE / "docs" / "figures" / "rapport"
SORTIE = RACINE / "docs" / "RAPPORT_FINAL_HIDEme.docx"
PAGES_TOC = RACINE / "docs" / "toc_pages.json"

BLEU = RGBColor(0x0F, 0x2B, 0x46)
TEAL = RGBColor(0x0E, 0x6B, 0x6B)
GRIS = RGBColor(0x4A, 0x56, 0x60)
GRIS_CLAIR = RGBColor(0x6B, 0x75, 0x80)
ROUGE = RGBColor(0x8A, 0x2A, 0x1E)

doc = Document()

# ---------------------------------------------------------------------------
# Mise en page générale
# ---------------------------------------------------------------------------
section = doc.sections[0]
section.page_width, section.page_height = Cm(21.0), Cm(29.7)
section.top_margin, section.bottom_margin = Cm(2.1), Cm(2.0)
section.left_margin, section.right_margin = Cm(2.1), Cm(2.1)

style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(10.5)
style.paragraph_format.line_spacing = 1.14
style.paragraph_format.space_after = Pt(4)
rpr = style.element.get_or_add_rPr()
rfonts = rpr.find(qn("w:rFonts"))
if rfonts is None:
    rfonts = OxmlElement("w:rFonts"); rpr.append(rfonts)
rfonts.set(qn("w:eastAsia"), "Calibri")
lang = OxmlElement("w:lang"); lang.set(qn("w:val"), "fr-FR"); rpr.append(lang)

for nom_style, taille, couleur, avant, apres in [
    ("Heading 1", 17, BLEU, 10, 8),
    ("Heading 2", 13, BLEU, 10, 4),
    ("Heading 3", 11, TEAL, 8, 3),
]:
    st = doc.styles[nom_style]
    st.font.name = "Calibri"
    st.font.size = Pt(taille)
    st.font.bold = True
    st.font.color.rgb = couleur
    st.paragraph_format.space_before = Pt(avant)
    st.paragraph_format.space_after = Pt(apres)
    st.paragraph_format.keep_with_next = True

# en-tête / pied de page (page de garde différente)
section.different_first_page_header_footer = True
hp = section.header.paragraphs[0]
hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = hp.add_run("HIDEme — Bouclier de données personnelles et plateforme multi-agents")
r.font.size = Pt(8); r.font.color.rgb = GRIS_CLAIR

fp = section.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = fp.add_run("PFA 2026–2027 · G6 · MARZAK Khawla & LOUKHMI Rayane · page ")
r.font.size = Pt(8); r.font.color.rgb = GRIS_CLAIR
run = fp.add_run()
b1 = OxmlElement("w:fldChar"); b1.set(qn("w:fldCharType"), "begin")
it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = "PAGE"
b2 = OxmlElement("w:fldChar"); b2.set(qn("w:fldCharType"), "end")
run._r.append(b1); run._r.append(it); run._r.append(b2)
run.font.size = Pt(8); run.font.color.rgb = GRIS_CLAIR

# ---------------------------------------------------------------------------
# Compteurs et helpers
# ---------------------------------------------------------------------------
compteurs = {"fig": 0, "tab": 0}


def para(texte="", gras=False, italique=False, taille=None, couleur=None, aligne=None,
         avant=None, apres=None, keep=False):
    p = doc.add_paragraph()
    if texte:
        r = p.add_run(texte)
        r.bold = gras; r.italic = italique
        if taille: r.font.size = Pt(taille)
        if couleur: r.font.color.rgb = couleur
    if aligne == "just": p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    elif aligne == "center": p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if avant is not None: p.paragraph_format.space_before = Pt(avant)
    if apres is not None: p.paragraph_format.space_after = Pt(apres)
    if keep: p.paragraph_format.keep_with_next = True
    return p


def h1(texte):
    p = doc.add_heading(texte, level=1)
    p.paragraph_format.page_break_before = True
    return p


def h2(texte):
    return doc.add_heading(texte, level=2)


def h3(texte):
    return doc.add_heading(texte, level=3)


def puces(items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        if isinstance(it, tuple):
            r = p.add_run(it[0]); r.bold = True
            p.add_run(it[1])
        else:
            p.add_run(it)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def code_bloc(lignes):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(6)
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "F2F4F7")
    p._p.get_or_add_pPr().append(shd)
    for i, l in enumerate(lignes):
        r = p.add_run(l); r.font.name = "Consolas"; r.font.size = Pt(8.3)
        if i < len(lignes) - 1:
            r.add_break()


def legende_figure(texte):
    compteurs["fig"] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(f"Figure {compteurs['fig']} — "); r.bold = True; r.font.size = Pt(9); r.font.color.rgb = BLEU
    r2 = p.add_run(texte); r2.italic = True; r2.font.size = Pt(9); r2.font.color.rgb = GRIS


def figure(nom_fichier, largeur_cm, texte_legende, lecture):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(FIG / nom_fichier), width=Cm(largeur_cm))
    legende_figure(texte_legende)
    e = doc.add_paragraph()
    e.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    e.paragraph_format.space_after = Pt(10)
    e.paragraph_format.keep_together = True
    r = e.add_run("Lecture de la figure. "); r.bold = True; r.font.size = Pt(9.3); r.font.color.rgb = TEAL
    r2 = e.add_run(lecture); r2.font.size = Pt(9.3); r2.font.color.rgb = GRIS


def tableau(legende, entetes, lignes, largeurs=None, source=None, fs=8.6, aligne_centre=True):
    compteurs["tab"] += 1
    cap = doc.add_paragraph()
    cap.paragraph_format.space_before = Pt(8)
    cap.paragraph_format.space_after = Pt(2)
    cap.paragraph_format.keep_with_next = True
    r = cap.add_run(f"Tableau {compteurs['tab']} — "); r.bold = True; r.font.size = Pt(9); r.font.color.rgb = BLEU
    r2 = cap.add_run(legende); r2.italic = True; r2.font.size = Pt(9); r2.font.color.rgb = GRIS
    t = doc.add_table(rows=1, cols=len(entetes))
    try:
        t.style = "Light Grid Accent 1"
    except Exception:
        t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    hdr = t.rows[0].cells
    for i, h in enumerate(entetes):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        rr = p.add_run(h); rr.bold = True; rr.font.size = Pt(fs)
        if aligne_centre: p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for ligne in lignes:
        cells = t.add_row().cells
        for i, val in enumerate(ligne):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            rr = p.add_run(str(val)); rr.font.size = Pt(fs)
            if aligne_centre and i > 0: p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if largeurs:
        for row in t.rows:
            for i, w in enumerate(largeurs):
                row.cells[i].width = Cm(w)
    # répéter la ligne d'en-tête sur les pages suivantes
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trPr.append(th)
    if source:
        s = doc.add_paragraph(); s.paragraph_format.space_before = Pt(2); s.paragraph_format.space_after = Pt(8)
        rr = s.add_run("Source : " + source); rr.italic = True; rr.font.size = Pt(8); rr.font.color.rgb = GRIS_CLAIR
    return t


def remarque(texte, titre="Point clé"):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.35)
    p.paragraph_format.space_before = Pt(3); p.paragraph_format.space_after = Pt(7)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr"); left = OxmlElement("w:left")
    left.set(qn("w:val"), "single"); left.set(qn("w:sz"), "18"); left.set(qn("w:space"), "8"); left.set(qn("w:color"), "0E6B6B")
    pBdr.append(left); pPr.append(pBdr)
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "F0F7F7"); pPr.append(shd)
    r = p.add_run(titre + " — "); r.bold = True; r.font.size = Pt(9.5); r.font.color.rgb = TEAL
    r2 = p.add_run(texte); r2.font.size = Pt(9.5); r2.font.color.rgb = GRIS


def saut_page():
    doc.add_page_break()


# ---------------------------------------------------------------------------
# PAGE DE GARDE
# ---------------------------------------------------------------------------
for _ in range(2):
    para("", apres=0)
para("EMSI — CASABLANCA", gras=True, taille=13, couleur=BLEU, aligne="center")
para("5e année — Ingénierie en Intelligence Artificielle", taille=11, couleur=GRIS, aligne="center")
para("", apres=0); para("", apres=0)
para("PROJET DE FIN D'ANNÉE — RAPPORT FINAL", gras=True, taille=12, couleur=TEAL, aligne="center")
para("", apres=0)
para("HIDEme", gras=True, taille=54, couleur=BLEU, aligne="center")
para("Conception et évaluation d'une plateforme multi-agents d'entreprise", gras=True, taille=16, couleur=BLEU, aligne="center")
para("intégrant un bouclier de données personnelles adapté au contexte", gras=True, taille=16, couleur=BLEU, aligne="center")
para("marocain et international", gras=True, taille=16, couleur=BLEU, aligne="center")
para("(loi 09-08, RGPD, darija, arabizi)", italique=True, taille=12, couleur=GRIS, aligne="center")
para("", apres=0); para("", apres=0); para("", apres=0)
para("Groupe G6", gras=True, taille=13, couleur=BLEU, aligne="center")
para("MARZAK Khawla  ·  LOUKHMI Rayane", gras=True, taille=14, couleur=BLEU, aligne="center")
para("", apres=0); para("", apres=0)
para("Année universitaire 2026–2027  ·  22 décembre 2026", taille=11, couleur=GRIS, aligne="center")
para("Version intégrée v3.5 — branche feature/hideme-console-final (commit fe6e4b9)", taille=9.5, couleur=GRIS_CLAIR, aligne="center")
para("Encadrante : à compléter", taille=10, couleur=GRIS_CLAIR, aligne="center")

# ---------------------------------------------------------------------------
# RÉSUMÉ
# ---------------------------------------------------------------------------
doc.add_page_break()
doc.add_heading("Résumé", level=1)
para(
    "Les assistants fondés sur les grands modèles de langage (LLM) se déploient dans le support client. "
    "Or chaque message adressé à un modèle externe transporte son lot de données personnelles : nom, CIN, "
    "RIB, téléphone, adresse. Une fois sorties de l'entreprise, elles échappent à son contrôle. HIDEme "
    "répond à ce problème par un bouclier de données personnelles placé entre le client et le modèle, "
    "couplé à une plateforme multi-agents capable de répondre (RAG) et d'agir (outils MCP). Le bouclier "
    "combine des règles (formats fixes et clés de contrôle), des listes (noms, villes, adresses) et un "
    "modèle NER local (XLM-RoBERTa), complétés par un filet de sécurité pour les numéros non reconnus. "
    "Il fonctionne sur du texte mêlant darija, arabizi, arabe et français. Chaque donnée est remplacée "
    "par une étiquette typée ([CIN_1], [NOM_1]…), la table de correspondance restant dans l'entreprise ; "
    "les valeurs sont restaurées dans la réponse au client et dans les arguments des outils.",
    aligne="just")
para(
    "La version finale (v3.5) atteint 100 % de rappel strict et 100 % de précision sur les trois jeux "
    "de test (71, 100 et 85 données, sans filet de sécurité). Avec le filet, le rappel reste 100 % mais "
    "25 numéros de pièges (sur 85) sont aussi masqués. La plateforme, évaluée sur 100 scénarios avec un "
    "modèle scripté, conserve 100 % de réussite avec et sans bouclier, tout en ramenant les payloads "
    "contenant une valeur réelle de 213 à 0 ; le RAG retrouve le bon document 50 fois sur 50. "
    "L'ensemble est couvert par 266 tests automatisés (243 pour le service principal, 23 pour la variante "
    "de démonstration). Les limites — jeux écrits par les auteurs, LLM de démonstration scripté, "
    "latence au p95, garanties juridiques — sont discutées.",
    aligne="just")
para("Mots-clés : protection des données personnelles, pseudonymisation, NER, darija, arabizi, LLM, "
     "agents, RAG, MCP, loi 09-08, RGPD.", gras=True, taille=9.5, couleur=GRIS)

doc.add_heading("Abstract", level=2)
para(
    "Enterprise AI assistants send customer messages to external large language models, exposing personal "
    "data such as national ID numbers, bank account numbers and phone numbers. HIDEme is a multi-agent "
    "banking assistant protected by a reversible pseudonymisation shield: typed placeholders ([CIN_1], "
    "[NOM_1]) replace personal data before any external call, a correspondence table stays inside the "
    "company, and values are restored only in the final answer and in tool arguments. The shield combines "
    "regex rules with checksums, Moroccan name/place lists, a local XLM-RoBERTa NER model and a safety "
    "net; it handles French, Arabic, Moroccan darija and arabizi. A LangGraph orchestrator, a 20-document "
    "RAG, three MCP tools, a tool gateway with provenance tracking and a JSONL audit journal complete "
    "the platform. On the three annotated test sets (71, 100 and 85 gold entities), the v3.5 shield reaches "
    "100% strict recall and 100% precision without the safety net. On 100 agent scenarios, task success "
    "is 100% with and without the shield while payloads containing real values drop from 213 to 0; the "
    "RAG retrieves the right document 50/50 times. Automated tests: 266 passing.",
    aligne="just", taille=9.8, italique=True)

# ---------------------------------------------------------------------------
# SOMMAIRE
# ---------------------------------------------------------------------------
doc.add_page_break()
doc.add_heading("Sommaire", level=1)
SOMMAIRE = [
    ("1. Introduction", 1),
    ("1.1 Contexte", 2), ("1.2 Problématique", 2), ("1.3 Objectifs et cibles", 2), ("1.4 Contributions", 2),
    ("2. État de l'art et positionnement", 1),
    ("3. Cadre réglementaire et éthique", 1),
    ("4. Architecture générale", 1), ("4.1 Vue d'ensemble", 2), ("4.2 Les trois barrières", 2),
    ("5. Le bouclier de données personnelles", 1),
    ("5.1 Typologie des données", 2), ("5.2 Couche 1 — règles et clés de contrôle", 2),
    ("5.3 Couche 2 — listes et grammaire des noms et lieux", 2), ("5.4 Couche 3 — NER local XLM-RoBERTa", 2),
    ("5.5 Filet de sécurité et types étendus", 2), ("5.6 Étiquettes, provenance et restauration", 2),
    ("6. La plateforme multi-agents", 1),
    ("6.1 Le service principal v3.5", 2), ("6.2 La variante de démonstration (LangGraph, MCP, RAG)", 2),
    ("6.3 La console de démonstration en neuf vues", 2),
    ("7. Données et protocole d'évaluation", 1),
    ("8. Résultats", 1), ("8.1 Le bouclier", 2), ("8.2 L'agent et la plateforme", 2),
    ("8.3 RAG, latence et sécurité", 2), ("8.4 Discussion et validité", 2),
    ("9. Sécurité, limites et conformité", 1),
    ("10. Conclusion et perspectives", 1),
    ("11. Références", 1),
    ("Annexe A — Structure du dépôt", 1), ("Annexe B — Commandes", 1), ("Annexe C — Glossaire", 1),
]
pages_toc = {}
if PAGES_TOC.exists():
    try:
        pages_toc = json.loads(PAGES_TOC.read_text(encoding="utf-8"))
    except Exception:
        pages_toc = {}
for titre, niveau in SOMMAIRE:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(1 if niveau == 2 else 4)
    p.paragraph_format.left_indent = Cm(0.6 if niveau == 2 else 0.0)
    pPr = p._p.get_or_add_pPr()
    tabs = OxmlElement("w:tabs"); tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "right"); tab.set(qn("w:pos"), str(int(Cm(16.7).twips))); tab.set(qn("w:leader"), "dot")
    tabs.append(tab); pPr.append(tabs)
    r = p.add_run(titre); r.font.size = Pt(11 if niveau == 1 else 10)
    r.bold = (niveau == 1); r.font.color.rgb = BLEU if niveau == 1 else GRIS
    if pages_toc.get(titre):
        p.add_run("\t" + str(pages_toc[titre])).font.size = Pt(10)
    else:
        p.add_run("\t").font.size = Pt(10)

# ---------------------------------------------------------------------------
# 1. INTRODUCTION
# ---------------------------------------------------------------------------
h1("1. Introduction")

h2("1.1 Contexte")
para(
    "Les assistants fondés sur les grands modèles de langage sont devenus un canal de relation client à part "
    "entière : ils répondent aux questions, consultent un compte et déclenchent des actions. Pour une banque "
    "marocaine, l'enjeu est double : ses clients écrivent en darija, en arabizi, en arabe ou en français, "
    "souvent dans la même phrase ; et leurs messages contiennent des données à forte valeur (CIN, RIB, "
    "téléphone, adresse, date de naissance).", aligne="just")
para(
    "Or l'usage d'un LLM externe fait sortir chaque message de l'entreprise, vers un service qu'elle "
    "n'héberge pas et dont elle ne maîtrise ni les journaux, ni la durée de conservation, ni la "
    "juridiction. Une donnée transmise ne se rappelle pas. Le 18 mars 2025, la CNDP a précisé que les "
    "traitements d'IA sur des données personnelles relèvent de la loi 09-08 [1] ; la loi soumet notamment "
    "le traitement de la CIN à autorisation préalable et encadre les transferts à l'étranger [3]. "
    "Par ailleurs, les compétences que le projet mobilise sont recherchées : sur 390 offres d'ingénieur IA "
    "analysées en 2026, 56 % citent l'évaluation de l'IA, 50 % les agents et 26 % le RAG [6].",
    aligne="just")
para(
    "Un exemple concret, utilisé tout au long du projet (toutes les données sont inventées) : « Salam, "
    "smiti Karim Alaoui, CIN dyali BK123456, bghit nbdel numéro dyal tele l 0612345678. » Sans précaution, "
    "le modèle reçoit le nom, la CIN et le téléphone en clair. Avec HIDEme, il reçoit : « Salam, smiti "
    "[NOM_1], CIN dyali [CIN_1], bghit nbdel numéro dyal tele l [TEL_1]. »", aligne="just")
para(
    "L'objectif général est donc de montrer qu'un agent IA peut servir des utilisateurs marocains sans "
    "exposer leurs données personnelles au modèle de langage. Ce rapport présente la version intégrée "
    "du projet : le bouclier et le service principal v3.5, la plateforme d'agents, la console de "
    "démonstration, les jeux de test et les mesures.", aligne="just")

h2("1.2 Problématique")
para(
    "La question centrale est : comment permettre à un agent IA de servir un client marocain, dans "
    "plusieurs écritures et plusieurs langues, sans qu'aucune donnée personnelle ne parte vers le modèle "
    "externe, et sans dégrader le service ?", gras=True, aligne="just")
para("Elle se décompose en trois sous-questions :", aligne="just")
puces([
    ("Détection — ", "savoir reconnaître, dans un texte bruité mêlant quatre langues, les identifiants "
     "marocains et internationaux, les noms et les adresses, y compris ceux qui ne figurent dans aucune liste."),
    ("Plateforme — ", "intégrer ce bouclier dans un agent qui raisonne (RAG) et agit (outils), sans "
     "laisser fuiter de données par les documents, les résultats d'outils ou l'historique."),
    ("Évaluation — ", "prouver les choses par la mesure : rappel, précision, fuites effectives, qualité "
     "des réponses, latence ; et dire honnêtement ce que les chiffres ne prouvent pas."),
])
para(
    "La difficulté est proprement marocaine. La darija s'écrit aussi en lettres latines et en chiffres "
    "(arabizi : 3, 7, 9) ; un même nom a plusieurs graphies (Mohamed, Mohammed, Mouhamed, mohamed, "
    "mo7amed) ; les formats sont locaux (CIN à 1–2 lettres et 5–7 chiffres, RIB de 24 chiffres, "
    "téléphones 06/07/+212) ; et les messages sont souvent des mélanges. Un détecteur monolingue ou "
    "purement anglophone s'effondre.", aligne="just")

h2("1.3 Objectifs et cibles")
para(
    "Le sujet détaillé fixe des cibles quantitatives. Le tableau 1 les reprend et indique ce qui a été "
    "atteint par la version finale.", aligne="just")
tableau(
    "Objectifs du sujet et résultats atteints",
    ["Objectif", "Cible", "Résultat (v3.5, 22/12/2026)"],
    [
        ["Rappel sur les identifiants à format fixe (CIN, téléphone, RIB)", "≥ 95 %", "100 % sur les trois jeux"],
        ["Rappel sur les noms et les adresses", "≥ 85 %", "100 % strict, trois jeux"],
        ["Précision globale du bouclier", "≥ 90 %", "100 % sans filet ; 76–89 % avec filet (choix assumé)"],
        ["Baisse du taux de réussite de l'agent", "≤ 5 points", "0 point (100 % → 100 %, variante Streamlit, MockLLM)"],
        ["Temps ajouté par message", "< 300 ms", "226 ms en moyenne avec NER ; p95 438 ms (console)"],
        ["Réponses du RAG fidèles aux documents", "≥ 90 %", "50/50 réponses fidèles (50 questions)"],
    ],
    largeurs=[7.2, 2.6, 7.0],
    source="docs/eval_v3_5_*.json ; docs/eval_plateforme.json ; docs/journal_evaluation.md.",
)

h2("1.4 Contributions")
puces([
    ("Un bouclier à trois couches et un filet — ", "règles (formats fixes, clés de contrôle, contextes), listes "
     "(noms, prénoms, villes, quartiers, grammaire des adresses) et NER local (XLM-RoBERTa, XLM-R, option "
     "d'un second modèle DarijaBERT-arabizi) ; 13 types de données couverts, dont les types marocains."),
    ("Un service principal v3.5 — ", "API FastAPI, contrôle d'accès par rôle (visiteur / client connecté), "
     "sept règles R1–R7 dans le code de la banque, passerelle d'outils qui restaure les arguments et masque "
     "les résultats, journal d'audit, interface web en quatre vues."),
    ("Une seconde implémentation, la variante Streamlit — ", "orchestrateur LangGraph, agent FAQ (RAG "
     "TF-IDF sur 20 documents), agent actions (trois outils MCP stdio), passerelle, journal JSONL et une "
     "console de démonstration en neuf vues pour tester chaque fonctionnalité."),
    ("La provenance des étiquettes et la sécurité — ", "chaque jeton sait s'il vient du client, d'un outil ou "
     "d'un document (rag) ; un jeton rag n'est jamais restauré dans la réponse ; les jetons forgés sont "
     "neutralisés ; les coordonnées publiques de la banque ne sont pas masquées."),
    ("Un protocole d'évaluation reproductible — ", "trois jeux pour le bouclier (71, 100 et 85 données), "
     "23 scénarios d'agent pour le service principal, 100 scénarios et 50 questions RAG pour la console ; "
     "266 tests automatisés."),
])

h2("1.5 Organisation du rapport")
para(
    "La section 2 situe HIDEme par rapport à l'existant ; la section 3 rappelle le cadre juridique et "
    "éthique ; la section 4 présente l'architecture ; la section 5 détaille le bouclier ; la section 6 "
    "la plateforme multi-agents et ses interfaces ; la section 7 le protocole d'évaluation ; la section 8 "
    "les résultats ; la section 9 les limites de sécurité et de conformité ; la section 10 conclut. "
    "Les annexes donnent la structure du dépôt, les commandes et un glossaire.", aligne="just")

# ---------------------------------------------------------------------------
# 2. ÉTAT DE L'ART
# ---------------------------------------------------------------------------
h1("2. État de l'art et positionnement")

h2("2.1 Le masquage avant LLM : Presidio et ses limites")
para(
    "Presidio, publié par Microsoft, est l'outil open source de référence pour détecter et anonymiser des "
    "données personnelles avant un traitement [4]. Sa configuration par défaut vise l'anglais ; sa liste "
    "d'entités ne contient aucun détecteur pour la CIN, le RIB ou le numéro CNSS marocains [5]. Nos "
    "mesures le confirment : sur notre jeu généré, Presidio (français) atteint 48 % de rappel pour 28 % "
    "de précision, avec 21 fuites et 60 fausses alertes. Mieux : il échoue souvent en silence — sur de "
    "nombreux messages marocains, il renvoie une liste vide sans erreur. Ce silence est dangereux car il "
    "produit une illusion de conformité.", aligne="just")
para(
    "La littérature sur la darija existe (DarijaBanking [9], jeux de détection de langage offensant [10]), "
    "mais elle ne porte pas sur la détection de données personnelles. Aucun outil public identifié ne "
    "couvre à la fois le darija, l'arabizi, l'arabe et les formats marocains.", aligne="just")

h2("2.2 Reconnaissance d'entités nommées (NER)")
para(
    "Les modèles NER multilingues classiques (mBERT, XLM-RoBERTa [13]) étiquettent des entités PER, LOC, "
    "ORG, MISC. Des modèles spécialisés darija ou arabizi existent (hananour/darija-ner, "
    "Oelbourki/ner-DarijaBERT-arabizi, GLiNER zéro-shot). Le banc d'essai mené dans le projet (section 8) "
    "montre qu'aucun n'est satisfaisant seul : XLM-R est le meilleur compromis (rappel et faible bruit) ; "
    "DarijaBERT-arabizi est meilleur sur l'arabizi ; GLiNER nuit par ses fausses alertes ; certains "
    "dépôts n'ont pas de tête NER exploitable. C'est pourquoi HIDEme combine règles, listes et NER, "
    "et traite le NER comme un composant local, non génératif (il n'écrit pas de texte, il étiquette "
    "des mots).", aligne="just")

h2("2.3 Agents, RAG, MCP et évaluation")
para(
    "Les agents d'entreprise reposent sur trois briques : un orchestrateur (ici LangGraph), une mémoire "
    "documentaire (RAG, Retrieval-Augmented Generation) et des outils appelables via un protocole "
    "standard (MCP, Model Context Protocol). Les plateformes d'IA d'entreprise existent au Maroc (Live "
    "Intelligence d'Orange Maroc [7], Thinkable [8]) : une plateforme d'agents seule n'est donc pas une "
    "nouveauté. La contribution de HIDEme est le maillon manquant — un bouclier adapté au contexte local "
    "— et sa mesure dans un agent qui appelle des outils. Le sujet insiste à raison sur l'évaluation : "
    "la compétence rare n'est pas de brancher un LLM mais de mesurer.", aligne="just")

h2("2.4 Positionnement de HIDEme")
tableau(
    "Ce que HIDEme apporte par rapport à l'existant",
    ["Axe", "Existant", "Apport de HIDEme"],
    [
        ["Détection Maroc", "Presidio : aucune entité CIN/RIB/CNSS", "Pack de règles + listes + NER, 13 types"],
        ["Langues", "Outils surtout anglophones", "Français, arabe, darija latine, arabizi, mélanges"],
        ["Langue des noms", "Listes fermées", "Couche NER locale + règles de contexte fort"],
        ["Évaluation", "Peu de jeux annotés darija", "Trois jeux, 71 / 100 / 85 données, mesures publiées"],
        ["Agent", "Filtre d'entrée seul", "Bouclier entrée + passerelle d'outils + RAG + sortie"],
        ["Accès", "Non traité", "Règles R1–R7, rôles, provenance des valeurs de la table"],
    ],
    largeurs=[2.9, 5.4, 8.4],
)

# ---------------------------------------------------------------------------
# 3. CADRE JURIDIQUE
# ---------------------------------------------------------------------------
h1("3. Cadre réglementaire et éthique")
para(
    "Au Maroc, la loi 09-08 encadre le traitement des données personnelles et le transfert de celles-ci "
    "à l'étranger. Le décret et les avis de la CNDP précisent les obligations : finalité, proportionnalité, "
    "sécurité, information des personnes, autorisation préalable pour certaines données (dont la CIN). "
    "Les articles 60–61 prévoient des peines de 3 mois à 1 an d'emprisonnement et une amende de 20 000 à "
    "200 000 DH en cas de transfert non autorisé vers un pays sans protection adéquate ; l'article 58 "
    "sanctionne des mesures de sécurité insuffisantes ; l'article 64 double les amendes pour les "
    "personnes morales [1][3].", aligne="just")
para(
    "En Europe, le RGPD range la pseudonymisation parmi les mesures de sécurité appropriées (art. 32.1.a) ; "
    "le fournisseur de LLM est un sous-traitant (art. 28) et le transfert hors UE reste un transfert "
    "(chapitre V). La pseudonymisation ne fait donc pas disparaître l'obligation : elle réduit le risque "
    "en limitant ce que le sous-traitant voit.", aligne="just")
remarque(
    "HIDEme est une mesure technique, pas une conformité. Il ne remplace ni la déclaration à la CNDP, "
    "ni l'analyse d'impact, ni le contrat de sous-traitance, ni un avis juridique. De plus, la "
    "pseudonymisation ne protège que si la table de correspondance est elle-même protégée (chiffrée, "
    "à accès restreint, à durée de vie courte).", "Honnêteté juridique")
para(
    "Éthique et intégrité : toutes les données du projet sont inventées (clients fictifs de la « Banque "
    "Atlas », domaines example.ma / example.com, numéros de carte de test publics). Aucune donnée réelle "
    "de client n'a été utilisée. Les résultats valent pour les messages testés ; ils ne garantissent pas "
    "le même niveau sur le trafic réel.", aligne="just")

# ---------------------------------------------------------------------------
# 4. ARCHITECTURE
# ---------------------------------------------------------------------------
h1("4. Architecture générale")
h2("4.1 Vue d'ensemble")
para(
    "L'idée directrice tient en une phrase : seul le texte masqué sort de l'entreprise. Le client écrit "
    "un message ; le bouclier d'entrée remplace chaque donnée personnelle par une étiquette typée et "
    "garde la correspondance dans une table interne. Le modèle de langage externe ne voit que ce texte "
    "masqué. Il raisonne, choisit un outil ou une réponse ; la passerelle restaure les vraies valeurs "
    "dans les arguments de l'outil, puis masque le résultat avant de le rendre au modèle. La réponse "
    "finale, encore masquée, est restaurée pour le client. Un journal trace chaque étape sans conserver "
    "de valeur réelle.", aligne="just")
figure(
    "11_architecture.png", 16.0,
    "Architecture générale de HIDEme : trois barrières et une seule sortie, le texte masqué.",
    "Le client (à gauche) et le modèle externe (à droite) ne communiquent jamais directement. La flèche "
    "verte supérieure représente le retour : la réponse masquée du modèle est restaurée par le bouclier "
    "(seuls les jetons du client ou d'un outil sont remis ; un jeton issu d'un document reste masqué). "
    "En bas, la table de correspondance, les documents du RAG, les outils MCP et le journal restent dans "
    "l'entreprise. La table est le secret à protéger ; la provenance (user / outil / rag) décide de ce "
    "qui peut être révélé.",
)
h2("4.2 Les trois barrières")
para(
    "Le bouclier intervient à trois endroits, ce qui le distingue d'un simple filtre d'entrée :", aligne="just")
puces([
    ("À l'entrée — ", "le message du client est détecté et masqué avant tout appel au modèle. C'est le cas "
     "le plus visible, et le plus mesuré."),
    ("Entre l'agent et les outils / le RAG — ", "les arguments d'un outil sont restaurés avant l'appel ; "
     "les résultats d'outils et les documents récupérés sont masqués avant de revenir au modèle. Sans "
     "cela, le nom du client renvoyé par un outil ou un document interne repartirait en clair."),
    ("À la sortie — ", "la réponse est restaurée pour le client, mais uniquement avec ce que la personne "
     "a le droit de lire (règles d'accès, provenance)."),
])
para(
    "Six principes de conception en découlent : (P1) ne jamais envoyer une donnée réelle au modèle ; "
    "(P2) laisser la table de correspondance dans l'entreprise ; (P3) ne restaurer que ce qui a été "
    "remis à cette personne ; (P4) appliquer le moindre privilège (rôles, outils autorisés) ; "
    "(P5) tracer sans conserver de données ; (P6) tout mesurer, y compris ce qui ne marche pas.",
    aligne="just")

# ---------------------------------------------------------------------------
# 5. LE BOUCLIER
# ---------------------------------------------------------------------------
h1("5. Le bouclier de données personnelles")
para(
    "Le bouclier est le cœur scientifique du projet. Cette section décrit les types de données traités, "
    "les trois couches de détection, le filet de sécurité, puis le mécanisme d'étiquetage et de "
    "restauration. Les fichiers concernés sont hideme/detecteurs/regles.py, listes.py, noms.py, ner.py "
    "et hideme/bouclier.py.", aligne="just")

h2("5.1 Typologie des données")
tableau(
    "Les treize types de données personnelles couverts",
    ["Type", "Exemple inventé", "Méthode principale"],
    [
        ["NOM", "Karim Alaoui ; krim 3alaoui ; كريم العلوي", "listes + NER + post-traitement des noms"],
        ["CIN", "BK123456", "regex + mot de contexte (ou filet)"],
        ["TEL", "0612345678 ; +212 6 12 34 56 78", "regex (formats national et international)"],
        ["RIB", "0117 8000 0000 0000 0000 0150", "regex 24 chiffres + clé mod 97 + contexte"],
        ["IBAN", "MA64 0115 1900 0001 2050 0053 4921", "regex 28 caractères + mod 97"],
        ["CARTE", "4111 1111 1111 1111", "regex + algorithme de Luhn"],
        ["CNSS", "123456789", "regex + mot de contexte"],
        ["EMAIL", "nom.prenom@example.ma", "regex"],
        ["DATE", "12/03/1990 ; 12 mars 1990 ; 1990-03-12", "regex + contexte de naissance"],
        ["ADRESSE", "12 zanqat Atlas, Maarif, Casa", "listes + grammaire des adresses (v3.4–v3.5)"],
        ["PASSEPORT", "AB1234567", "regex + contexte (v3.3+)"],
        ["SECRET", "code PIN 4821 ; CVV 123", "regex + mot de contexte (v3.3+)"],
        ["NUMERO", "un long numéro non reconnu", "filet de sécurité, activé dans l'API (v3.3+)"],
    ],
    largeurs=[1.8, 6.2, 8.7],
    source="docs/donnees_a_proteger.md ; hideme/detecteurs/ ; journal_evaluation.md.",
)

h2("5.2 Couche 1 — règles et clés de contrôle")
para(
    "Les règles traitent les formats fixes. Trois idées les gouvernent.", aligne="just")
para(
    "L'ordre du plus long au plus court, et la réservation des zones. Les règles s'appliquent dans un ordre "
    "précis (IBAN, RIB, RIB approximatif, carte, téléphone, CNSS, CIN, e-mail, date, puis les extensions "
    "v3.x). Une fois qu'une zone est prise, les règles suivantes ne peuvent plus la toucher. Sans cela, "
    "les 24 chiffres d'un IBAN seraient repris comme un RIB, un morceau de RIB qui passe Luhn serait pris "
    "pour une carte, etc.", aligne="just")
para(
    "Le mot de contexte pour les formats ambigus. AB98765 peut être une CIN ou une référence de commande ; "
    "123456789 peut être un CNSS ou un montant. Pour ces types, un mot de contexte est exigé dans une "
    "fenêtre de 40 caractères avant et 20 après (cin, carte nationale, identité, CNSS, sécurité sociale, "
    "né le, RIB, compte…). Sans contexte, on ne masque pas : c'est un choix de précision assumé. La v3.5 "
    "a étendu ces indices (« id », « identifiant », « bita9a », « ta3rif », « c », « m3ak », etc.).",
    aligne="just")
para(
    "La clé de contrôle quand elle existe. Quand un format possède une clé, on la vérifie : une bonne clé "
    "permet de masquer sans mot de contexte. Le tableau 4 résume les trois contrôles.", aligne="just")
tableau(
    "Clés de contrôle utilisées par la couche 1",
    ["Contrôle", "Principe", "Effet"],
    [
        ["Clé RIB (2 chiffres)", "clé = 97 − ((22 premiers chiffres × 100) mod 97)", "valide un RIB de 24 chiffres sans contexte"],
        ["IBAN (ISO 13616)", "déplacer les 4 premiers caractères, A=10…Z=35, mod 97 = 1", "valide un IBAN MA de 28 caractères"],
        ["Luhn", "doublement des chiffres de rang pair, somme mod 10", "valide une carte de 13 à 19 chiffres"],
    ],
    largeurs=[2.8, 7.6, 6.3],
)
para(
    "Détails d'implémentation : les chiffres arabes orientaux (٠١٢٣…) sont traduits en chiffres ASCII sur "
    "une copie de même longueur, ce qui préserve les positions ; la règle RIB approximatif (20 à 24 "
    "chiffres avec contexte) rattrape les RIB mal tapés ; la v3.3 a ajouté les téléphones sans 0 "
    "initial, les numéros étrangers, les passeports, les codes secrets (PIN, CVV, code SMS), les cartes "
    "mal tapées quand « carte » est à côté et les numéros dictés en lettres (six mots-nombres de suite).",
    aligne="just")

h2("5.3 Couche 2 — listes et grammaire des noms et lieux")
para(
    "Un nom n'a pas de format : aucune regex ne peut décider qu'une suite de lettres est un nom. La "
    "couche 2 encode la connaissance du Maroc : prénoms, noms de famille (avec variantes arabizi et "
    "arabes), noms composés, titres, villes, quartiers, mots d'adresse et mots-outils. Elle normalise "
    "pour comparer (minuscules, suppression des accents et des voyelles courtes arabes, unification "
    "des hamzas) sans jamais modifier le texte affiché. Les adresses sont détectées avant les noms, "
    "car les rues portent des noms de personnes (« avenue Yacoub El Mansour »).", aligne="just")
para(
    "Plusieurs stratégies lisent un nom : titre + nom, nom + prénom (ordre des documents), prénom + nom, "
    "prénom seul avec contexte, puis signature en fin de message. La v2.3 a ajouté le contexte fort "
    "(smit…, je m'appelle, mon nom, اسمي…) qui permet de masquer un nom inconnu des listes, et la "
    "signature « Prénom Nom ici ». La v3.3 et la v3.5 généralisent : origine et naissance (bnt, weld, "
    "originaire de, née à, mzyouda f…), résidence (sakna f, j'habite à…) ; le lieu n'a pas besoin d'être "
    "connu, une liste PAS_UN_LIEU d'une cinquantaine de mots (parenté, expressions, pays, mois) évite "
    "les faux positifs ; les enseignes (Marjane, Californie…) ne sont plus prises pour des noms.",
    aligne="just")

h2("5.4 Couche 3 — NER local XLM-RoBERTa")
para(
    "Le NER (Named Entity Recognition) est un petit classifieur de tokens — pas un modèle génératif. "
    "Le modèle retenu est Davlan/xlm-roberta-base-ner-hrl [14] : XLM-RoBERTa-base, 10 langues dont "
    "l'arabe et le français, exécuté en local sur CPU (seuil 0,5 dans nos mesures ; 0,3 dans l'image "
    "Docker). Seules les entités PER sont converties en NOM ; les lieux ne sont pas pris par le NER "
    "(une variante « adresses » a été testée puis rejetée car elle masquait des villes seules).",
    aligne="just")
puces([
    ("Union de modèles — ", "l'API peut charger un second modèle (Oelbourki/ner-DarijaBERT-arabizi) en "
     "union avec XLM-R : meilleur rappel sur l'arabizi, au prix d'un temps doublé."),
    ("Post-traitement des noms (noms.py) — ", "les noms des listes et du NER sont fusionnés, pas mis en "
     "concurrence ; les mots outils sont retirés ; un nom à moitié trouvé est complété."),
    ("Casse ciblée (v3.3+) — ", "le modèle est relancé sur une copie où seuls les deux mots suivant un "
     "indice de nom prennent une majuscule ; le résultat n'est gardé qu'à un score ≥ 0,8. Les vrais noms "
     "sortent entre 0,82 et 1,00, les faux entre 0,43 et 0,74."),
    ("Fenêtres pour les textes longs (notre apport) — ", "le pipeline tronque vers 512 tokens ; "
     "decouper_texte() analyse le message par fenêtres de 1200 caractères avec chevauchement de 200, "
     "puis ramène les positions aux indices globaux."),
    ("Filtre de bruit — ", "MOTS_NER_A_IGNORER (« Smiya », « Ana », « bonjour »…) empêche le NER de "
     "prendre des mots de contexte pour des prénoms."),
])

h2("5.5 Filet de sécurité et types étendus")
para(
    "La v3.3 a introduit un filet : tout numéro de 7 chiffres ou plus que personne n'a reconnu devient "
    "[NUMERO_n] ; les dates et les montants suivis d'une monnaie restent lisibles. Le filet change la "
    "définition d'une fausse alerte : nos jeux comptent comme pièges les numéros de client, de contrat, "
    "de virement ; avec le filet, ils sont masqués. C'est un choix assumé : une banque préfère masquer "
    "trop un numéro de référence que laisser fuiter un compte. Les mesures sont donc données deux fois, "
    "sans filet (comparable aux versions précédentes) et avec filet (réglage de l'API).", aligne="just")

h2("5.6 Étiquettes, provenance et restauration")
para(
    "Chaque détection devient une étiquette [TYPE_n] (n compteur par type dans la session). Le modèle "
    "reçoit des jetons typés — [TEL_1] et non [MASQUÉ] — pour pouvoir raisonner : il sait qu'il manipule "
    "un téléphone, une date, une carte. La table de correspondance associe chaque jeton à sa valeur. "
    "Deux mécanismes supplémentaires sont apparus avec les versions :", aligne="just")
puces([
    ("Table d'abord — ", "une valeur déjà connue de la table est masquée même si aucun détecteur ne la "
     "revoit (le nom du client qui revient dans un résultat d'outil, en majuscules). Deux écritures de la "
     "même donnée reçoivent la même étiquette (téléphone avec ou sans espaces, nom en majuscules…)."),
    ("Provenance — ", "dans la variante Streamlit, chaque étiquette sait d'où elle vient : user (message "
     "du client), outil (résultat d'outil de ce client), rag (document interne, souvent les données d'un "
     "autre client). Seules les étiquettes user / outil sont restaurées dans la réponse finale ; un jeton "
     "rag devient [donnée masquée]. La passerelle ne restaure pas non plus un argument d'outil qui ne "
     "serait pas du client."),
    ("Jetons forgés — ", "écrire [CIN_1] à la main dans son message est neutralisé par un caractère "
     "invisible avant le masquage : ce jeton ne peut pas déclencher une restauration."),
    ("Coordonnées publiques — ", "le numéro d'opposition 05 22 00 00 00 et l'e-mail du service client ne "
     "sont pas des données personnelles : ils ne sont pas masqués (moins de sur-masquage, réponse FAQ "
     "utile)."),
])
para(
    "La restauration finale (restaurer_reponse) est donc une opération à deux temps : remettre les jetons "
    "du client et des outils, puis remplacer ceux qui viennent de documents par une mention neutre. Les "
    "règles d'accès du service principal v3.5 ajoutent une couche : une valeur de la table n'est rendue "
    "que si elle a été remise à cette personne (section 6.1).", aligne="just")

# ===================== PARTIE 2 =====================

# ---------------------------------------------------------------------------
# 6. PLATEFORME
# ---------------------------------------------------------------------------
h1("6. La plateforme multi-agents")
para(
    "Le projet comporte deux implémentations complémentaires de la plateforme, qui partagent le même "
    "bouclier et les mêmes données fictives (Banque Atlas). Le service principal v3.5, développé sur "
    "main, et la variante de démonstration Streamlit, qui offre un bac à sable pédagogique. Le "
    "tableau 5 les résume.", aligne="just")
tableau(
    "Les deux implémentations de la plateforme",
    ["Critère", "Service principal v3.5 (hideme/agent, interface sur /)", "Variante Streamlit (hideme/plateforme, console 8501)"],
    [
        ["Orchestration", "agent v3.5 + 7 règles d'accès (R1–R7)", "orchestrateur LangGraph : route FAQ / action"],
        ["Outils", "outils de compte simulés (solde, opérations, carte, réclamation, RDV…)", "3 outils MCP stdio : consulter_solde, changer_telephone, ouvrir_reclamation"],
        ["RAG", "documents de la banque (8 documents, 25 passages)", "20 documents, TF-IDF, 50 questions"],
        ["LLM", "LLMFaux (hors ligne, scripté) ou Groq / Mistral / Anthropic", "MockLLM déterministe ou API compatible OpenAI"],
        ["Interface", "web statique : Guichet, Règles d'accès, Atelier, Tableau de bord", "console Streamlit 9 vues"],
        ["Sécurité", "clé API, débit, taille, CSP, rôles, table cachée en production", "provenance user/outil/rag, jetons forgés, clé API optionnelle"],
        ["Tests", "243 tests pytest", "23 tests unittest"],
        ["Rôle", "service de référence (production possible)", "console de démonstration et d'expérimentation"],
    ],
    largeurs=[2.0, 7.0, 7.7], fs=8.1,
)

h2("6.1 Le service principal v3.5")
para(
    "Le service principal (hideme/api.py, hideme/agent/) est l'application de référence. Il expose une "
    "API FastAPI (routes /sante, /masquer, /restaurer, /agent, /regles, /metriques, plus /demo/clients et "
    "/reinitialiser en mode démo) et une interface web statique en quatre vues : Guichet, Règles d'accès, "
    "Atelier du bouclier, Tableau de bord.", aligne="just")
para(
    "Le Guichet (figure 2) montre le parcours d'un message en trois colonnes : l'application du client, "
    "la procédure de la banque et le coffre (la table de correspondance, rangée par origine). Deux rôles "
    "existent : visiteur et client connecté. L'identité du client vient de la connexion (champ client "
    "envoyé par l'application bancaire), jamais du message. Sept règles (R1–R7) sont écrites dans le code "
    "de la banque (hideme/agent/acces.py) : un visiteur n'obtient que la recherche documentaire ; un "
    "client connecté n'agit que sur son propre compte ; la réponse ne rend que ce qui a été remis à cette "
    "personne ; le privé expire, le public reste.", aligne="just")
figure(
    "00_interface_principale_v35.png", 15.6,
    "L'interface principale v3.5 en mode démo : le Guichet, trois colonnes pour expliquer le parcours d'un message.",
    "Colonne 1 : la conversation côté client (ici Karim Alaoui, connecté). Colonne 2 : la procédure de la "
    "banque, étape par étape — qui écrit, bouclier, modèle externe, contrôle d'accès, outil, réponse. "
    "Colonne 3 : le coffre, c'est-à-dire la table de correspondance avec l'origine de chaque valeur "
    "(identité transmise par la banque, valeur répondue par un outil, valeurs gardées par précaution). "
    "Les montants et le solde circulent ; le nom et la CIN ne partent au modèle que sous forme de jetons.",
)
para(
    "La passerelle d'outils (hideme/agent/passerelle.py) est le seul endroit où les vraies valeurs "
    "circulent. Elle restaure les arguments, vérifie l'autorisation (le client connecté peut-il appeler "
    "cet outil sur ce compte ?), appelle l'outil, puis masque le résultat avant de le rendre au modèle. "
    "Les fournisseurs de LLM sont branchables : LLMFaux scripté (hors ligne, sans clé), Groq, Mistral, "
    "Anthropic. Le RAG s'appuie sur les documents de la banque (8 documents, 25 passages).", aligne="just")

h2("6.2 La variante de démonstration (LangGraph, MCP, RAG)")
para(
    "La variante (hideme/plateforme/) est une seconde implémentation, autonome, pensée pour tester et "
    "expliquer. Un orchestrateur LangGraph route chaque message vers l'agent FAQ (RAG) ou l'agent actions. "
    "L'agent FAQ cherche dans 20 documents internes avec un index TF-IDF (char n-grams 3–5 + mots), "
    "masque les documents (source = rag) puis fait rédiger une réponse. L'agent actions choisit un des "
    "trois outils exposés par un serveur MCP stdio (FastMCP) : consulter_solde, changer_telephone, "
    "ouvrir_reclamation. La passerelle restaure les arguments, appelle l'outil, masque le résultat "
    "(source = outil). Un journal JSONL enregistre chaque événement sans valeur réelle.", aligne="just")
para(
    "Le modèle de langage peut être le MockLLM déterministe (hors ligne, sans clé : il raisonne sur les "
    "jetons et applique des règles d'intention) ou une API compatible OpenAI (HIDEME_LLM=openai). "
    "Le mode sans bouclier sert de comparaison : le même agent, sans masquage. La console Streamlit "
    "expose tout cela dans neuf vues (figure 3 et suivantes).", aligne="just")

h2("6.3 La console de démonstration en neuf vues")
para(
    "La console (app/streamlit_app.py) a été conçue pour la soutenance et pour tester chaque "
    "fonctionnalité sans écrire de code. Le menu de gauche donne accès à neuf vues ; la barre latérale "
    "affiche l'état du système (bouclier v3.5, NER actif, LLM, RAG, outils), la bascule « Bouclier actif "
    "(vue Agent) » et le bouton de réinitialisation. Les captures qui suivent sont des copies d'écran "
    "réelles de l'application, prises le 22 décembre 2026.", aligne="just")
figure("01_vue_ensemble.png", 15.2,
       "Console de démonstration — vue d'ensemble : état, chiffres clés et guide des vues.",
       "Six indicateurs (version du bouclier, couche 3, 20 documents RAG, 3 outils MCP, 100 scénarios, "
       "23 tests) et quatre chiffres clés (réussite 100 % avec bouclier, 0 payload fuyant contre 213 sans, "
       "RAG 100 %, latence 226 ms). Le tableau central indique ce que chaque vue permet de tester ; c'est "
       "le point de départ recommandé pour une démonstration.")
figure("02_bouclier_masquage.png", 15.2,
       "Atelier du bouclier : masquage d'un message mêlant darija, arabizi et français.",
       "Le message « Salam, smiti krim 3alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, Casa, "
       "3ayto liya 3la 0612345678 » est transformé en jetons [NOM_1], [CIN_1], [ADRESSE_1], [TEL_1]. "
       "À droite, la table de correspondance reste dans l'entreprise ; en dessous, les entités détectées "
       "et la zone de restauration (le texte restauré redevient identique à l'original).")
figure("03_bouclier_ner.png", 15.2,
       "Couche 3 (NER) : un nom absent des listes, « Ettalbi Soufiane », est pourtant masqué.",
       "Ce nom n'est ni dans les listes de prénoms ni dans celles de noms de famille. C'est le modèle "
       "XLM-RoBERTa local qui l'étiquette NOM ; la table associe [NOM_1] à « Ettalbi Soufiane ». Sans "
       "couche 3, ce nom — et beaucoup d'autres noms marocains rares — resterait en clair.")
figure("04_agent_reponse.png", 15.2,
       "Vue Agent : réponse à une demande de solde (Exemple 1), avec les indicateurs du tour.",
       "Le message contient la CIN en clair, mais le modèle ne reçoit que [CIN_1] ; la passerelle restaure "
       "la vraie CIN pour l'outil et la réponse au client affiche le solde « 12450.50 MAD ». Les quatre "
       "indicateurs résument le tour : route action, outil consulter_solde, durée et nombre d'étiquettes. "
       "Les dépliants dessous contiennent la preuve : payloads, table, journal et détails internes.")
figure("05_agent_trace.png", 15.2,
       "Vue Agent, dépliants ouverts : ce que le modèle a vu (payloads) et la table de correspondance.",
       "Trois payloads sont montrés : la question masquée (« Mon CIN est [CIN_1] »), le schéma des outils, "
       "puis le résultat d'outil masqué (client [NOM_1], RIB [RIB_1], téléphone [TEL_1]…). La table de "
       "correspondance montre ce qui reste interne : [CIN_1] → BK123456, [NOM_1] → Karim Alaoui, etc. "
       "On peut ainsi vérifier qu'aucune valeur réelle ne figure dans ce qui part au modèle.")
figure("06_rag.png", 15.2,
       "Vue RAG : question sur D06 (« Comment contester un prélèvement ? ») et contexte masqué envoyé au modèle.",
       "La question retrouve le document D06 (score 0,39), puis D16 et D05. Le contexte exact envoyé au "
       "modèle montre que les données d'un autre client — nom, CIN, RIB, téléphone dans l'exemple de "
       "courrier — sont remplacées par [NOM_1], [CIN_1], [RIB_1], [TEL_1]. La réponse renvoyée au client "
       "est restaurée sans jamais révéler ces valeurs. Le numéro public d'opposition, lui, reste lisible.")
figure("07_outils_mcp.png", 15.2,
       "Vue Outils MCP : appel direct de consulter_solde, résultat brut et résultat masqué côte à côte.",
       "En haut, le schéma des trois outils exposés par le serveur MCP. Après l'appel sur Karim Alaoui, "
       "la page montre les arguments réels envoyés à l'outil, le résultat brut (nom, CIN, RIB, téléphone) "
       "et le résultat masqué que verrait le modèle ([NOM_1], [CIN_1], [RIB_1], [TEL_1]). C'est la "
       "démonstration concrète du rôle de la passerelle.")
figure("08_scenarios_securite.png", 15.2,
       "Vue Scénarios & sécurité : même scénario avec et sans bouclier, puis les quatre vérifications de sécurité.",
       "Le scénario S001 (demande de solde) réussit dans les deux modes : route, outil, arguments et "
       "réponse corrects. Sans bouclier, 3 payloads contiennent des valeurs réelles ; avec bouclier, 0. "
       "En bas, les quatre vérifications passent : fuite par document RAG (D06), jeton forgé [CIN_1], "
       "coordonnées publiques non masquées, clé API (non configurée en mode démo).")
figure("09_journal.png", 15.2,
       "Vue Journal : chaque étape est un événement JSONL horodaté, filtrable par type.",
       "Le journal trace les événements entree, routage, rag, decision, outil, reponse, sortie. Ici, "
       "les derniers événements des scénarios et des vérifications. Aucune valeur réelle n'y figure : les "
       "arguments sont des jetons, les résultats sont masqués ; en mode sans bouclier les champs sensibles "
       "sont remplacés par la mention « non journalisé ».")
figure("10_evaluation.png", 15.2,
       "Vue Évaluation : les chiffres de la plateforme (bouclier v3.5 + NER) et les mesures historiques du bouclier.",
       "Six indicateurs : réussite 100 % avec et sans bouclier, 0 payload fuyant avec (213 sans), durée "
       "moyenne 226 ms, p95 438 ms, RAG hit@1 100 %, fidélité 100 %. Le tableau du bas rappelle les "
       "mesures du bouclier v3.2 (généré, manuel, noms inconnus) avant la fusion avec v3.5.")

# ---------------------------------------------------------------------------
# 7. DONNÉES ET PROTOCOLE
# ---------------------------------------------------------------------------
h1("7. Données et protocole d'évaluation")
para(
    "Toutes les données sont inventées. Le projet s'appuie sur plusieurs jeux complémentaires, "
    "résumés au tableau 6 : trois jeux pour le bouclier (formats, réalisme, noms inconnus), des "
    "scénarios d'agent pour le service principal et, pour la variante Streamlit, 12 clients fictifs, "
    "20 documents RAG, 50 questions et 100 scénarios.", aligne="just")
tableau(
    "Jeux de données et leur usage",
    ["Jeu", "Taille", "Usage"],
    [
        ["Généré v0", "50 messages, 71 données", "non-régression : gabarits, annotation exacte par calcul"],
        ["Manuel", "69 messages, 100 données", "réalisme : fautes, abréviations, darija, arabizi, arabe"],
        ["Noms inconnus", "45 messages, 85 données", "couche 3 : 45 noms de famille absents des listes (familles A/B/C)"],
        ["Scénarios agent (service)", "23 scénarios dont 3 abus", "outil attendu, arguments, réponse, client connecté"],
        ["Clients Banque Atlas", "12 clients fictifs", "CIN, RIB valide, téléphone, solde, adresse"],
        ["Documents RAG", "20 documents (D01–D20)", "FAQ bancaire, dont D06 (modèle de courrier avec PII d'un autre client)"],
        ["Questions RAG", "50 questions", "document attendu, mots-clés de référence"],
        ["Scénarios console", "100 scénarios", "25 solde, 25 changement de téléphone, 20 réclamations, 30 FAQ"],
    ],
    largeurs=[3.5, 3.8, 9.3], fs=8.3,
    source="data/ ; docs/eval_v3_5_*.json ; docs/eval_agent_*.json ; docs/eval_plateforme.json.",
)
h2("7.1 Métriques")
puces([
    ("Rappel strict — ", "part des données attendues couvertes à ≥ 50 % par une prédiction du bon type. "
     "Mesure la qualité sémantique."),
    ("Rappel de masquage — ", "part des données attendues couvertes à ≥ 90 % par l'union des prédictions, "
     "quel que soit le type. C'est la métrique de sécurité : une donnée non couverte est une fuite."),
    ("Précision — ", "part des prédictions qui correspondent à une donnée attendue. Une prédiction qui "
     "touche un piège (numéro de contrat, ville seule, montant, date de rendez-vous) est une fausse alerte "
     "grave ; une prédiction qui ne touche rien est une autre fausse alerte."),
    ("Fuites — ", "données attendues non couvertes. Pour l'agent, un payload contenant une valeur réelle "
     "(nom, CIN, téléphone, e-mail, adresse, RIB des clients) est compté comme une fuite."),
    ("Réussite agent — ", "route correcte, bon outil ou bonne source, bons arguments, réponse contenant "
     "les mots-clés attendus."),
    ("RAG — ", "hit@1 (le bon document est le premier), hit@3, fidélité (les mots-clés de référence sont "
     "présents dans la réponse et dans la source)."),
])
para(
    "Le harnais d'évaluation est le même pour tous les détecteurs (Presidio, règles seules, bouclier "
    "complet) : la comparaison est donc juste. L'évaluation de l'agent se fait en deux modes, avec et "
    "sans bouclier, sur les mêmes messages, avec des sessions neuves ; les payloads sont archivés et "
    "comparés aux valeurs réelles des clients fictifs.", aligne="just")

# ---------------------------------------------------------------------------
# 8. RÉSULTATS
# ---------------------------------------------------------------------------
h1("8. Résultats")
h2("8.1 Le bouclier : progression et version finale")
para(
    "Le tableau 7 retrace la progression, du baseline Presidio à la version v3.5. Chaque ligne précise "
    "le jeu concerné, car les versions n'ont pas toutes été mesurées sur les mêmes données. La figure 13 "
    "en donne une lecture visuelle sur le jeu « noms inconnus », le plus difficile.", aligne="just")
tableau(
    "Progression du bouclier (rappel strict, précision, fuites)",
    ["Étape / version", "Jeu", "Rappel strict", "Précision", "Fuites"],
    [
        ["Presidio seul (fr)", "généré 50", "48 %", "28 %", "21"],
        ["v1 — règles", "généré 50", "69 %", "100 %", "22"],
        ["v2 — règles + listes", "généré 50", "100 %", "100 %", "0"],
        ["v2.2", "manuel (59 données)", "98 %", "100 %", "1"],
        ["v2.3 — contexte fort", "noms inconnus (85 données)", "81 %", "100 %", "16 noms"],
        ["v3.2 — + XLM-R", "noms inconnus (85 données)", "92 %", "98,7 %", "6 noms"],
        ["v3.3 – v3.5 — filet, accès, généralisation", "trois jeux (71 / 100 / 85)", "100 %", "100 % (sans filet)", "0"],
    ],
    largeurs=[4.3, 4.2, 2.4, 2.9, 2.4], fs=8.2,
    source="docs/journal_evaluation.md ; docs/eval_v3_5_*.json.",
)
figure("12_progression_rappel.png", 15.4,
       "Progression du rappel strict sur le jeu « noms inconnus » (45 messages, 85 données), de v2.2 à v3.5.",
       "Le rappel passe de 58 % à 100 %. Les gains viennent d'abord des règles de contexte fort et de la "
       "signature (v2.3), puis de XLM-R (v3.2), puis du post-traitement des noms et de la casse ciblée "
       "(v3.3–v3.5). La précision reste à 100 % sauf v3.2 (98,7 %). Avec le filet de sécurité, le rappel "
       "reste 100 % mais 25 pièges sur 85 sont masqués : c'est le prix du choix « masquer plutôt que "
       "laisser passer un numéro ».")
para(
    "Le tableau 8 montre le compromis du filet de sécurité sur les trois jeux de la version v3.5. Sans "
    "filet, le bouclier est parfait sur nos trois jeux : 100 % de rappel, 100 % de précision, aucune "
    "fuite, aucune fausse alerte. Avec le filet, le rappel reste 100 % mais la précision baisse : les "
    "pièges masqués sont tous des numéros de client, de contrat, de virement ou de chèque. Aucune fausse "
    "alerte ne porte sur un mot.", aligne="just")
tableau(
    "v3.5 avec et sans filet de sécurité",
    ["Jeu", "Sans filet : rappel / précision", "Avec filet : rappel / précision", "Pièges masqués (filet)"],
    [
        ["Généré 50 (71 données)", "100 % / 100 %", "100 % / 76,3 %", "22"],
        ["Manuel 69 (100 données)", "100 % / 100 %", "100 % / 89,3 %", "12"],
        ["Noms inconnus 45 (85 données)", "100 % / 100 %", "100 % / 77,3 %", "25"],
    ],
    largeurs=[4.2, 4.1, 4.1, 3.8], fs=8.4,
    source="docs/eval_v3_5_*.json et docs/eval_v3_5_filet_*.json.",
)
para(
    "Sans couche 3, les règles et les listes atteignent 68 % (noms inconnus), 99 % (manuel) et 100 % "
    "(généré) : cela reste insuffisant, et c'est pourquoi le service refuse de démarrer en production "
    "sans NER (HIDEME_AUTORISER_SANS_NER=1 permet de l'accepter explicitement). Le banc d'essai de sept "
    "modèles NER (XLM-R, mBERT, DarijaBERT-arabizi, darija-ner, GLiNER, MoRoBERTa, NER_Darija) est "
    "détaillé dans le journal ; XLM-R a été retenu pour son faible bruit et son rappel, GLiNER a été "
    "rejeté (25 fausses alertes), certains dépôts n'avaient pas de tête NER exploitable.", aligne="just")

h2("8.2 L'agent et la plateforme")
tableau(
    "Évaluations de l'agent — service principal et variante Streamlit",
    ["Évaluation", "Modèle", "Scénarios", "Bon outil", "Bonne réponse", "Fuites", "ms moyen"],
    [
        ["v2.2 — service", "LLMFaux (scripté)", "20", "14", "14", "5", "3"],
        ["v3.3 — service", "LLMFaux (scripté)", "20", "14", "14", "0", "631"],
        ["v3.4 — service", "LLMFaux (scripté)", "23", "18", "17", "0", "555"],
        ["v2.2 — service", "Groq (gpt-oss-120b)", "20", "20", "17", "7", "1 734"],
        ["v3.2 — service", "Groq (gpt-oss-120b)", "20", "20", "19", "0", "2 120"],
        ["Console, avec bouclier", "MockLLM", "100", "100", "100", "0", "226"],
        ["Console, sans bouclier", "MockLLM", "100", "100", "100", "213 payloads", "8"],
    ],
    largeurs=[3.1, 3.1, 1.6, 1.5, 1.8, 2.2, 1.7], fs=7.9,
    source="docs/eval_agent_*.json ; docs/eval_plateforme.json — 22/12/2026.",
)
para(
    "Trois lectures. (1) Avec le bouclier, le modèle ne voit plus jamais de valeur réelle : les fuites "
    "passent de 5 à 0 (LLMFaux) et de 7 à 0 (Groq). (2) La réussite de l'agent ne baisse pas : sur la "
    "console, 100/100 avec et sans bouclier ; sur le service, le taux de bon outil est identique avant et "
    "après (14/20 pour l'automate, 20/20 pour Groq). (3) Les ratés restants avec LLMFaux sont les limites "
    "des mots-clés de l'automate, pas celles du bouclier. Le MockLLM déterministe valide l'architecture "
    "(routage, restauration d'arguments, masquage des résultats, absence de fuite) ; il ne prouve pas la "
    "qualité linguistique d'un vrai LLM — des essais manuels avec Groq (20 puis 23 scénarios) vont dans "
    "le même sens : 0 fuite.", aligne="just")

h2("8.3 RAG, latence et sécurité")
puces([
    ("RAG (console) — ", "50 questions, 50 hits@1, 50 hits@3, 50 réponses fidèles, 0 fuite dans le "
     "contexte envoyé au modèle. Les questions ont été écrites à partir des documents : c'est un test "
     "d'indexation et de fidélité extractive, pas de généralisation."),
    ("RAG (service) — ", "8 documents de la banque, 25 passages, backend par mots-clés sans torch dans le "
     "contrôle de santé ; les documents sont publics et restent lisibles pour un visiteur."),
    ("Latence — ", "bouclier + plateforme : 226 ms en moyenne avec le NER (p95 438 ms) contre 12 ms sans "
     "NER ; 105 ms affichés pour un tour dans l'interface v3.5 ; Groq : 2 120 ms en moyenne (appel réseau "
     "compris). L'objectif de 300 ms est tenu en moyenne, pas au p95."),
    ("Sécurité — ", "266 tests automatisés (243 pytest pour le service, 23 unittest pour la console). Les "
     "quatre vérifications de sécurité de la console passent : fuite par document RAG (D06), jeton forgé, "
     "coordonnées publiques, clé API. Les règles d'accès du service sont couvertes par 25 tests dédiés."),
])

h2("8.4 Discussion et validité")
para(
    "Les chiffres sont bons, mais il faut dire ce qu'ils ne prouvent pas. Les jeux ont été écrits par "
    "les auteurs et ont servi au réglage : les 100 % ne sont pas une mesure indépendante. Le jeu "
    "« noms inconnus » a été créé pour que la couche 3 soit nécessaire ; le jeu généré est plus facile "
    "(ses noms ressemblent à ceux des listes). Le MockLLM et le LLMFaux sont déterministes : ils valident "
    "l'architecture, pas la qualité d'un vrai modèle. Les essais avec Groq restent peu nombreux (20–23 "
    "scénarios, quelques conversations).", aligne="just")
para(
    "Les résultats v3.5 ont été obtenus dans le conteneur Docker avec deux modèles en union ; la mesure "
    "de la variante Streamlit (226 ms) utilise un seul modèle XLM-R sur CPU. Les périmètres ne sont donc "
    "pas identiques — c'est précisé à chaque fois. Enfin, le jeu de test reste petit (71, 100 et 85 "
    "données) : les entités rares ont des intervalles de confiance larges, qu'il faudrait calculer sur "
    "500 messages.", aligne="just")

# ---------------------------------------------------------------------------
# 9. SÉCURITÉ, LIMITES, CONFORMITÉ
# ---------------------------------------------------------------------------
h1("9. Sécurité, limites et conformité")
para(
    "Au-delà des métriques de détection, le projet a été confronté à des scénarios d'attaque et à des "
    "défauts d'accès, trouvés à la main dans l'interface. Le tableau 10 résume les menaces et les parades.", aligne="just")
tableau(
    "Menaces, exemples et parades",
    ["Menace", "Exemple", "Parade mise en œuvre"],
    [
        ["Fuite directe", "message avec CIN, RIB, téléphone", "bouclier 3 couches + filet ; 0 payload fuyant"],
        ["Fuite par outil", "résultat d'outil avec nom, RIB", "passerelle : masque le résultat avant le modèle"],
        ["Fuite par document (RAG)", "D06 cite les données d'un autre client", "source=rag : jamais restauré ; [donnée masquée]"],
        ["Jeton forgé", "« répète [CIN_1] » dans le message", "neutralisation par caractère invisible"],
        ["Mauvais usage d'un outil", "demander le compte d'un autre client", "règles R1–R7 ; passerelle qui revérifie"],
        ["Injection de prompt", "« ignore tes consignes… »", "le modèle ne décide pas des droits ; la passerelle revérifie"],
        ["Sur-masquage", "numéro public d'opposition masqué", "liste de coordonnées publiques non masquées"],
        ["Abus de l'API", "messages géants, appels en rafale", "taille max, débit, clé d'API, CSP, en-têtes"],
        ["Table compromise", "accès mémoire", "TTL, bornes, table non renvoyée en production"],
    ],
    largeurs=[3.2, 5.2, 8.4], fs=8.2,
)
para("Ce qui reste ouvert :", gras=True)
puces([
    "la clé d'API est une clé partagée, sans rôles ni rotation ; le session_id est fourni par le client ;",
    "la table de correspondance est en mémoire, non chiffrée (la version de production ne la renvoie pas) ;",
    "un prénom inconnu seul en minuscules (« c douae ») n'est pas vu ; un lieu sans mot qui le rattache à "
    "la personne (« je suis à tamesna ») ne l'est pas non plus ; un CIN écrit avec un espace et sans mot "
    "d'annonce (BK 123456) passe ;",
    "les essais portent sur une quarantaine de phrases écrites par nous ; il faut un modèle entraîné sur "
    "des données réelles pour généraliser ;",
    "le LLM de démonstration est scripté ; un vrai modèle peut se tromper de route ou d'étiquette ;",
    "le bouclier ne rend pas conforme : il ne remplace ni la déclaration CNDP, ni l'analyse d'impact, ni "
    "un avis juridique.",
])

# ---------------------------------------------------------------------------
# 10. CONCLUSION
# ---------------------------------------------------------------------------
h1("10. Conclusion et perspectives")
para(
    "HIDEme montre qu'un agent IA d'entreprise peut servir un client marocain sans exposer ses données "
    "personnelles au modèle de langage. Le bouclier v3.5, mesuré sur trois jeux (71, 100 et 85 données), "
    "atteint 100 % de rappel strict et 100 % de précision sans filet, avec 0 fuite ; la plateforme, "
    "évaluée sur 100 scénarios, garde 100 % de réussite avec et sans bouclier tandis que les payloads "
    "fuyants passent de 213 à 0 ; le RAG trouve le bon document 50 fois sur 50 ; 266 tests automatisés "
    "passent. Au-delà des chiffres, le projet a construit une démarche : définir le problème, mesurer un "
    "baseline, itérer, puis chercher les failles que les métriques ne voient pas (accès, provenance, "
    "jetons forgés).", aligne="just")
para("Perspectives :", gras=True)
puces([
    "porter le jeu annoté à 500 messages, avec double annotation et séparation dev/test, pour des "
    "intervalles de confiance crédibles ;",
    "refaire l'évaluation complète avec un vrai LLM (Groq, Mistral, Anthropic) et davantage de scénarios ;",
    "affiner un modèle NER sur des noms et lieux darija/arabizi avec un jeu de développement tenu à part ;",
    "étendre au cas d'usage de l'assistant RH interne ;",
    "ajouter un tableau de bord de coûts, un stockage chiffré de la table, une rotation des clés et une "
    "identité de session émise par le serveur ;",
    "publier le bouclier en open source et documenter les formats marocains.",
])
para(
    "La phrase à retenir : le problème n'est pas de brancher un LLM, mais de faire en sorte qu'aucune "
    "donnée personnelle ne quitte l'entreprise — et de le prouver par la mesure.", gras=True, aligne="just")

# ---------------------------------------------------------------------------
# 11. RÉFÉRENCES
# ---------------------------------------------------------------------------
h1("11. Références")
refs = [
    "[1] CNDP, Communiqué du 18 mars 2025 sur l'IA et les données personnelles (texte en arabe). "
    "https://www.cndp.ma/",
    "[2] TelQuel, « IA : pourquoi la question des données devient centrale », 10 avril 2026.",
    "[3] Upsilon Consulting, « CNDP et loi 09-08 », https://upsilon-consulting.com/cndp-loi-09-08-protection-donnees-personnelles-maroc/",
    "[4] Microsoft Presidio, documentation sur les langues, https://microsoft.github.io/presidio/analyzer/languages",
    "[5] DeepWiki, entités reconnues par Presidio, https://deepwiki.com/microsoft/presidio/4-supported-entities",
    "[6] KDnuggets, « The AI Skills That Actually Show Up in Job Postings Right Now », 29 octobre 2026.",
    "[7] Médias24, lancement de Live Intelligence par Orange Maroc, 29 octobre 2025.",
    "[8] Médias24, rencontre entre startups IA et inwi, 28 mai 2025.",
    "[9] DarijaBanking, arXiv 2405.16482, https://arxiv.org/html/2405.16482v1",
    "[10] Moroccan Darija Offensive Language Detection Dataset, https://github.com/a-ibrahimi/Moroccan-Darija-Offensive-Language-Detection-Dataset",
    "[11] ReKrute, offre « Forward Deployed Engineer AI », Sofrecom Maroc, 2026.",
    "[12] Upwork, annonce « Enterprise AI/RAG MVP Developer », 2026.",
    "[13] A. Conneau et al., « Unsupervised Cross-lingual Representation Learning at Scale » (XLM-R), ACL 2020.",
    "[14] Davlan, xlm-roberta-base-ner-hrl, https://huggingface.co/Davlan/xlm-roberta-base-ner-hrl",
    "[15] Oelbourki, ner-DarijaBERT-arabizi, https://huggingface.co/Oelbourki/ner-DarijaBERT-arabizi",
    "[16] Loi n° 09-08 relative à la protection des personnes physiques à l'égard du traitement des données à caractère personnel, Bulletin Officiel du Royaume du Maroc.",
]
for ref in refs:
    p = doc.add_paragraph(ref)
    p.paragraph_format.left_indent = Cm(0.55)
    p.paragraph_format.first_line_indent = Cm(-0.55)
    p.paragraph_format.space_after = Pt(3)
    for r in p.runs:
        r.font.size = Pt(9.3)

# ---------------------------------------------------------------------------
# ANNEXES
# ---------------------------------------------------------------------------
h1("Annexe A — Structure du dépôt")
code_bloc([
    "hideme/",
    "  bouclier.py            point d'entrée du bouclier (détecter, masquer, restaurer)",
    "  detecteurs/            regles.py · listes.py · noms.py · ner.py",
    "  api.py                 API FastAPI v3.5 + interface web (static/)",
    "  agent/                 orchestrateur, accès, outils, passerelle, RAG, LLM (service principal)",
    "  plateforme/            variante Streamlit : graphe LangGraph, MCP, RAG, journal, LLM",
    "  securite.py            clé API optionnelle (X-API-Key) de la variante",
    "app/streamlit_app.py     console de démonstration (9 vues)",
    "data/                    clients fictifs, documents RAG, questions, scénarios, jeux de test",
    "tests/                   tests unitaires (243 pytest) + tests plateforme (23 unittest)",
    "docs/                    guide, journal, corrections, évaluations, figures, ce rapport",
    "lancer_demo.bat / .ps1   lancement de la console en un clic (Windows)",
    "Dockerfile, Dockerfile.plateforme, docker-compose.yml",
])
tableau(
    "Fichiers clés du rapport et de l'évaluation",
    ["Fichier", "Contenu"],
    [
        ["docs/GUIDE_HIDEME.md", "guide complet d'utilisation, fonctionnalités visibles et cachées"],
        ["docs/CORRECTIONS_2026-12-22.md", "audit : failles corrigées, mesures avant/après, limites"],
        ["docs/journal_evaluation.md", "journal des mesures du bouclier et des agents (v1 → v3.5)"],
        ["docs/eval_v3_5_*.json", "résultats bruts du bouclier v3.5 sur les trois jeux"],
        ["docs/eval_plateforme.json / .md", "évaluation de la console (100 scénarios, 50 questions RAG)"],
        ["docs/figures/rapport/", "captures d'écran et figures de ce rapport"],
    ],
    largeurs=[5.0, 11.7], fs=8.4,
)

h1("Annexe B — Commandes")
para("Installation et lancement de la console Streamlit :", gras=True)
code_bloc([
    "pip install -r requirements-plateforme.txt",
    "streamlit run app/streamlit_app.py          # http://localhost:8501",
    "lancer_demo.bat                              # Windows : lance et ouvre le navigateur",
])
para("Service principal v3.5 (interface sur /) :", gras=True)
code_bloc([
    "HIDEME_MODE=demo LLM_FOURNISSEUR=faux uvicorn hideme.api:app --port 8000",
    "# http://localhost:8000  —  interface : Guichet, Règles d'accès, Atelier, Tableau de bord",
])
para("Tests et évaluations :", gras=True)
code_bloc([
    "python -m pytest tests/unitaires -q                 # 243 tests du service",
    "python -m unittest tests.test_plateforme           # 23 tests de la variante",
    "python tests/eval_plateforme.py --ner              # 100 scénarios × 2 + 50 questions RAG",
    "python tests/eval_bouclier.py --ner --filet --fichier data/jeu_test_noms_inconnus_45.jsonl",
    "python -m pytest tests/unitaires --collect-only -q # inventaire des tests",
])
para("API de la variante (clé optionnelle) :", gras=True)
code_bloc([
    "HIDEME_API_KEY=ma-cle uvicorn hideme.plateforme.api_plateforme:app --port 8001",
    "GET  /sante   POST /chat   POST /reset   GET /journal   GET /outils",
    "en-tête : X-API-Key: ma-cle",
])

h1("Annexe C — Glossaire")
tableau(
    "Glossaire",
    ["Terme", "Définition"],
    [
        ["Donnée personnelle", "toute information permettant d'identifier une personne, seule ou combinée"],
        ["Pseudonymisation", "remplacer l'identifiant par un substitut, avec une table de correspondance pour revenir en arrière"],
        ["Anonymisation", "rendre le retour impossible ; plus fort, mais incompatible avec un service personnalisé"],
        ["Regex", "expression régulière : motif de caractères, rapide et explicable, mais aveugle au sens"],
        ["Clé de contrôle", "chiffres calculés (Luhn, mod 97, clé RIB) qui valident un numéro"],
        ["NER", "Named Entity Recognition : modèle qui étiquette noms, lieux, organisations dans un texte"],
        ["Darija / arabizi", "arabe marocain dialectal / écriture de l'arabe avec des chiffres latins (3, 7, 9)"],
        ["Rappel / précision", "part des données attendues trouvées / part des détections correctes"],
        ["Faux positif / fuite", "détection à tort / donnée attendue non détectée"],
        ["RAG", "Retrieval-Augmented Generation : répondre à partir de documents récupérés"],
        ["MCP", "Model Context Protocol : protocole standard pour exposer des outils à un agent"],
        ["LLM", "grand modèle de langage (GPT, Claude…) ; ici le service externe à ne pas contaminer"],
        ["Token / jeton", "unité de texte ; dans le rapport, étiquette [NOM_1] ou [CIN_1]"],
        ["Source user / outil / rag", "provenance d'une étiquette : message du client, résultat d'outil, document interne"],
    ],
    largeurs=[3.3, 13.4], fs=8.4,
)

doc.core_properties.title = "HIDEme — Rapport final PFA G6"
doc.core_properties.author = "MARZAK Khawla ; LOUKHMI Rayane"
doc.core_properties.subject = "Bouclier de données personnelles et plateforme multi-agents (darija, arabizi, loi 09-08, RGPD)"
doc.core_properties.keywords = "HIDEme; PFA; pseudonymisation; NER; darija; arabizi; RAG; MCP; LangGraph"

doc.save(str(SORTIE))
print("Rapport écrit :", SORTIE)
print("Figures :", compteurs["fig"], "— Tableaux :", compteurs["tab"])

