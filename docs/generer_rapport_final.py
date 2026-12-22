# -*- coding: utf-8 -*-
"""Génère le rapport final HIDEme au format du template PFA IADATA.

    python docs/generer_rapport_final.py

Le document est construit à partir du template officiel
(D:\\EMSI-RelatedGeneralFiles-S9\\PFA\\Template-PFA-IADATA.docx) : sa page de garde
(illustrations, logo, couleurs) est conservée, le texte de couverture est remplacé,
puis le corps du rapport est ajouté avec les consignes de l'annexe B :
Times New Roman 12, justifié, interligne 1,5, marges 2,5 cm, pagination à partir
de l'introduction, table des matières, listes des figures et des tableaux.
"""

import json
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

RACINE = Path(__file__).resolve().parents[1]
FIG = RACINE / "docs" / "figures" / "rapport"
SORTIE = RACINE / "docs" / "RAPPORT_FINAL_HIDEme.docx"
TEMPLATE = Path(r"D:\EMSI-RelatedGeneralFiles-S9\PFA\Template-PFA-IADATA.docx")
PAGES = RACINE / "docs" / "rapport_pages.json"
REGISTRE = RACINE / "runs" / "rapport_registry.json"

NOIR = RGBColor(0, 0, 0)
GRIS = RGBColor(0x33, 0x33, 0x33)
GRIS_CLAIR = RGBColor(0x55, 0x55, 0x55)

# ---------------------------------------------------------------------------
# 1. Base : le template, réduit à sa page de garde
# ---------------------------------------------------------------------------
if not TEMPLATE.exists():
    raise FileNotFoundError("Template introuvable : " + str(TEMPLATE))
doc = Document(str(TEMPLATE))
_body = doc.element.body
_children = list(_body)
_cover_end = next(i for i, e in enumerate(_children)
                  if e.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None)
_final_sect = _children[-1]
for _e in _children[_cover_end + 1:]:
    if _e is not _final_sect:
        _body.remove(_e)


def _remplacer(par, ancien, nouveau, taille=None):
    fait = False
    for r in par.runs:
        if ancien in r.text:
            r.text = r.text.replace(ancien, nouveau)
            fait = True
            if taille:
                r.font.size = Pt(taille)
    if not fait and par.runs:
        par.runs[0].text = nouveau
        if taille:
            par.runs[0].font.size = Pt(taille)


for _p in doc.paragraphs[:15]:
    _t = _p.text
    if "Titre du Rapport du PFA" in _t:
        _remplacer(_p, _t, "HIDEme : bouclier de données\npersonnelles et plateforme\nmulti-agents pour la banque", 26)
    elif _t.strip() == "Prénom & Nom":
        _remplacer(_p, _t, "MARZAK Khawla  ·  LOUKHMI Rayane", 16)
    elif _t.strip() == "Prénom & NOM":
        _remplacer(_p, _t, "Encadrante : à compléter", 12)
    elif "Année universitaire" in _t:
        _remplacer(_p, _t, "Année universitaire : 2026 / 2027")

# ---------------------------------------------------------------------------
# 2. Styles conformes à l'annexe B du template
# ---------------------------------------------------------------------------
def _police(style, nom, taille, gras=None, couleur=NOIR):
    style.font.name = nom
    style.font.size = Pt(taille)
    if gras is not None:
        style.font.bold = gras
    style.font.italic = False
    style.font.underline = False
    style.font.color.rgb = couleur
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts"); rpr.append(rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(a), nom)


_normal = doc.styles["Normal"]
_police(_normal, "Times New Roman", 12)
_normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
_normal.paragraph_format.line_spacing = 1.5
_normal.paragraph_format.space_before = Pt(6)
_normal.paragraph_format.space_after = Pt(6)
_normal.paragraph_format.first_line_indent = Cm(0.8)
for nom in ("Body Text",):
    try:
        _police(doc.styles[nom], "Times New Roman", 12)
        _s = doc.styles[nom]
        _s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        _s.paragraph_format.line_spacing = 1.5
        _s.paragraph_format.space_before = Pt(6)
        _s.paragraph_format.space_after = Pt(6)
        _s.paragraph_format.first_line_indent = Cm(0.8)
    except Exception:
        pass

for nom, taille, avant, apres in [("Heading 1", 18, 18, 12), ("Heading 2", 14, 14, 6), ("Heading 3", 12, 10, 4)]:
    try:
        _s = doc.styles[nom]
    except Exception:
        continue
    _police(_s, "Times New Roman", taille, True)
    _s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _s.paragraph_format.line_spacing = 1.15
    _s.paragraph_format.space_before = Pt(avant)
    _s.paragraph_format.space_after = Pt(apres)
    _s.paragraph_format.keep_with_next = True
    _s.paragraph_format.left_indent = Cm(0)
    _s.paragraph_format.right_indent = Cm(0)
    _s.paragraph_format.first_line_indent = Cm(0)

for nom in ("List Bullet", "List Number"):
    try:
        _s = doc.styles[nom]
    except Exception:
        continue
    _police(_s, "Times New Roman", 12)
    _s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    _s.paragraph_format.line_spacing = 1.5
    _s.paragraph_format.space_before = Pt(0)
    _s.paragraph_format.space_after = Pt(2)
    _s.paragraph_format.left_indent = Cm(1.0)
    _s.paragraph_format.first_line_indent = Cm(-0.45)

# ---------------------------------------------------------------------------
# 3. Registres (pour les listes et le sommaire paginé)
# ---------------------------------------------------------------------------
PAGES_DATA = {}
if PAGES.exists():
    try:
        PAGES_DATA = json.loads(PAGES.read_text(encoding="utf-8"))
    except Exception:
        PAGES_DATA = {}
REG_PREC = {"headings": [], "figures": [], "tables": []}
if REGISTRE.exists():
    try:
        REG_PREC = json.loads(REGISTRE.read_text(encoding="utf-8"))
    except Exception:
        pass

REG = {"headings": [], "figures": [], "tables": []}

SOMMAIRE = [
    ("Introduction générale", 1),
    ("Chapitre 1 : Présentation du cadre du projet", 1),
    ("1.1 Contexte et problématique", 2),
    ("1.2 Étude de l'existant", 2),
    ("1.3 Cadre réglementaire et éthique", 2),
    ("1.4 Solution proposée", 2),
    ("1.5 Démarche et planning prévisionnel", 2),
    ("Chapitre 2 : Spécification des besoins", 1),
    ("2.1 Acteurs et rôles", 2),
    ("2.2 Besoins fonctionnels", 2),
    ("2.3 Besoins non fonctionnels", 2),
    ("2.4 Cas d'utilisation", 2),
    ("2.5 Exigences de performance", 2),
    ("Chapitre 3 : Conception du système", 1),
    ("3.1 Architecture générale", 2),
    ("3.2 Conception du bouclier", 2),
    ("3.3 Conception de la plateforme multi-agents", 2),
    ("3.4 Modèle de données et formats d'échange", 2),
    ("3.5 Choix technologiques", 2),
    ("Chapitre 4 : Réalisation du système", 1),
    ("4.1 Environnement de développement", 2),
    ("4.2 Réalisation du bouclier", 2),
    ("4.3 Réalisation des interfaces", 2),
    ("4.4 Tests et validation", 2),
    ("4.5 Déploiement", 2),
    ("Chapitre 5 : Évaluation et résultats", 1),
    ("5.1 Jeux de données et protocole", 2),
    ("5.2 Résultats du bouclier", 2),
    ("5.3 Résultats de l'agent et de la plateforme", 2),
    ("5.4 RAG, latence et sécurité", 2),
    ("5.5 Discussion et validité", 2),
    ("Conclusion générale", 1),
    ("Bibliographie et Nétographie", 1),
    ("Annexe A : Structure du dépôt", 1),
    ("Annexe B : Commandes d'installation et d'exécution", 1),
    ("Annexe C : Glossaire", 1),
]

# ---------------------------------------------------------------------------
# 4. Helpers de mise en forme
# ---------------------------------------------------------------------------
def para(texte="", gras=False, italique=False, taille=None, couleur=None, aligne=None,
         avant=None, apres=None, keep=False, style=None, indent_premiere=None):
    p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0) if indent_premiere is None and style is None else (
        Cm(indent_premiere) if indent_premiere is not None else p.paragraph_format.first_line_indent)
    if texte:
        r = p.add_run(texte)
        r.bold = gras; r.italic = italique
        if taille: r.font.size = Pt(taille)
        if couleur: r.font.color.rgb = couleur
    if aligne == "just": p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    elif aligne == "center": p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif aligne == "left": p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if avant is not None: p.paragraph_format.space_before = Pt(avant)
    if apres is not None: p.paragraph_format.space_after = Pt(apres)
    if keep: p.paragraph_format.keep_with_next = True
    return p


def parag(texte):
    """Paragraphe de corps classique (Times 12, justifié, alinéa 0,8 cm)."""
    p = doc.add_paragraph()
    p.add_run(texte)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return p


def h1(texte, saut=False, dans_sommaire=True):
    p = doc.add_heading(texte, level=1)
    if saut:
        p.paragraph_format.page_break_before = True
    if dans_sommaire:
        REG["headings"].append(texte)
    return p


def h2(texte, dans_sommaire=True):
    p = doc.add_heading(texte, level=2)
    if dans_sommaire:
        REG["headings"].append(texte)
    return p


def h3(texte):
    return doc.add_heading(texte, level=3)


def _ponctuer_puce(texte, dernier):
    s = texte.rstrip()
    if dernier:
        if s and s[-1] not in ".!?":
            s += "."
    else:
        if s.endswith("."):
            s = s[:-1] + ","
        elif s.endswith((",", ";", "…", ":")):
            pass
        else:
            s += ","
    return s


def puces(items):
    for i, it in enumerate(items):
        dernier = (i == len(items) - 1)
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-0.45)
        p.paragraph_format.space_after = Pt(2)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.add_run("•\t")
        if isinstance(it, tuple):
            r = p.add_run(it[0]); r.bold = True
            p.add_run(_ponctuer_puce(it[1], dernier))
        else:
            p.add_run(_ponctuer_puce(it, dernier))


def code_bloc(lignes, taille=9.0):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "F2F2F2"); pPr.append(shd)
    for i, l in enumerate(lignes):
        r = p.add_run(l); r.font.name = "Consolas"; r.font.size = Pt(taille)
        if i < len(lignes) - 1:
            r.add_break()


def encadre(titre, texte):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.left_indent = Cm(0.3)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr"); left = OxmlElement("w:left")
    left.set(qn("w:val"), "single"); left.set(qn("w:sz"), "12"); left.set(qn("w:space"), "8"); left.set(qn("w:color"), "555555")
    pBdr.append(left); pPr.append(pBdr)
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "F2F2F2"); pPr.append(shd)
    r = p.add_run(titre + " — "); r.bold = True; r.font.size = Pt(11)
    r2 = p.add_run(texte); r2.font.size = Pt(11)


def objectifs(items):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run("Objectifs du chapitre"); r.bold = True; r.font.size = Pt(12); r.font.color.rgb = GRIS
    puces(items)


def legende_figure(texte):
    n = len(REG["figures"]) + 1
    REG["figures"].append({"label": f"Figure {n}", "titre": texte})
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(f"Figure {n} : "); r.bold = True; r.font.size = Pt(10)
    r2 = p.add_run(texte); r2.italic = True; r2.font.size = Pt(10)


def figure(nom_fichier, largeur_cm, texte_legende, lecture):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(FIG / nom_fichier), width=Cm(largeur_cm))
    legende_figure(texte_legende)
    e = doc.add_paragraph()
    e.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    e.paragraph_format.first_line_indent = Cm(0)
    e.paragraph_format.space_after = Pt(10)
    e.paragraph_format.keep_together = True
    r = e.add_run("Lecture de la figure. "); r.bold = True; r.font.size = Pt(10); r.font.color.rgb = GRIS
    r2 = e.add_run(lecture); r2.font.size = Pt(10); r2.font.color.rgb = GRIS


def tableau(legende, entetes, lignes, largeurs=None, source=None, fs=9.0):
    n = len(REG["tables"]) + 1
    REG["tables"].append({"label": f"Tableau {n}", "titre": legende})
    cap = doc.add_paragraph()
    cap.paragraph_format.first_line_indent = Cm(0)
    cap.paragraph_format.space_before = Pt(8)
    cap.paragraph_format.space_after = Pt(2)
    cap.paragraph_format.keep_with_next = True
    r = cap.add_run(f"Tableau {n} : "); r.bold = True; r.font.size = Pt(10)
    r2 = cap.add_run(legende); r2.italic = True; r2.font.size = Pt(10)
    t = doc.add_table(rows=1, cols=len(entetes))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    # bordures fines (le template ne fournit pas de style de tableau)
    _tblPr = t._tbl.tblPr
    _borders = OxmlElement("w:tblBorders")
    for _bord in ("top", "left", "bottom", "right", "insideH", "insideV"):
        _el = OxmlElement("w:" + _bord)
        _el.set(qn("w:val"), "single"); _el.set(qn("w:sz"), "4")
        _el.set(qn("w:space"), "0"); _el.set(qn("w:color"), "808080")
        _borders.append(_el)
    _tblPr.append(_borders)
    hdr = t.rows[0].cells
    for i, h in enumerate(entetes):
        hdr[i].text = ""
        pp = hdr[i].paragraphs[0]
        pp.paragraph_format.first_line_indent = Cm(0)
        pp.paragraph_format.line_spacing = 1.0
        pp.paragraph_format.space_after = Pt(0)
        pp.alignment = WD_ALIGN_PARAGRAPH.CENTER if i > 0 else WD_ALIGN_PARAGRAPH.LEFT
        rr = pp.add_run(h); rr.bold = True; rr.font.size = Pt(fs)
        shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "E7E7E7")
        hdr[i]._tc.get_or_add_tcPr().append(shd)
    for ligne in lignes:
        cells = t.add_row().cells
        for i, val in enumerate(ligne):
            cells[i].text = ""
            pp = cells[i].paragraphs[0]
            pp.paragraph_format.first_line_indent = Cm(0)
            pp.paragraph_format.line_spacing = 1.0
            pp.paragraph_format.space_after = Pt(0)
            pp.alignment = WD_ALIGN_PARAGRAPH.CENTER if i > 0 else WD_ALIGN_PARAGRAPH.LEFT
            rr = pp.add_run(str(val)); rr.font.size = Pt(fs)
    if largeurs:
        for row in t.rows:
            for i, w in enumerate(largeurs):
                row.cells[i].width = Cm(w)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trPr.append(th)
    if source:
        s = doc.add_paragraph()
        s.paragraph_format.first_line_indent = Cm(0)
        s.paragraph_format.space_before = Pt(2); s.paragraph_format.space_after = Pt(8)
        rr = s.add_run("Source : " + source); rr.italic = True; rr.font.size = Pt(9); rr.font.color.rgb = GRIS_CLAIR


def entree_liste(titre, page, niveau=1):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.left_indent = Cm(0.7 if niveau == 2 else 0.0)
    pPr = p._p.get_or_add_pPr()
    tabs = OxmlElement("w:tabs"); tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "right"); tab.set(qn("w:pos"), str(int(Cm(16.0).twips))); tab.set(qn("w:leader"), "dot")
    tabs.append(tab); pPr.append(tabs)
    r = p.add_run(titre); r.font.size = Pt(12 if niveau == 1 else 11)
    r.bold = (niveau == 1)
    if page:
        p.add_run("\t" + str(page)).font.size = Pt(11 if niveau == 1 else 10)
    else:
        p.add_run("\t").font.size = Pt(11)


def _champ_page(par):
    run = par.add_run()
    b1 = OxmlElement("w:fldChar"); b1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = "PAGE"
    b2 = OxmlElement("w:fldChar"); b2.set(qn("w:fldCharType"), "end")
    run._r.append(b1); run._r.append(it); run._r.append(b2)
    run.font.size = Pt(9); run.font.name = "Times New Roman"


# ---------------------------------------------------------------------------
# 5. Pages liminaires (section 1 : sans pagination)
# ---------------------------------------------------------------------------
def _vider(par):
    for r in list(par.runs):
        r._r.getparent().remove(r._r)


# --- Dédicaces
h1("Dédicaces", dans_sommaire=False)
para("", apres=40)
for ligne in [
    "À nos parents,",
    "pour leur soutien inconditionnel et leurs encouragements tout au long de nos études.",
    "",
    "À nos familles et à nos amis,",
    "pour leur présence et leur confiance.",
    "",
    "À tous ceux qui croient qu'une technologie n'a de valeur",
    "que si elle protège ceux qu'elle sert.",
]:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(ligne); r.italic = True; r.font.size = Pt(13)

doc.add_page_break()
# --- Remerciements
h1("Remerciements", dans_sommaire=False)
parag("Nous adressons nos sincères remerciements à notre encadrante pédagogique, pour sa "
      "disponibilité, ses remarques exigeantes et ses conseils qui ont guidé ce projet du cadrage "
      "jusqu'à l'évaluation.")
parag("Nous remercions l'ensemble du corps enseignant de l'EMSI Casablanca pour la qualité de la "
      "formation reçue et pour l'ouverture dont il a fait preuve à l'égard de ce sujet.")
parag("Nous remercions également nos familles et nos amis pour leur soutien indéfectible et leurs "
      "encouragements pendant ces mois de travail.")
parag("Enfin, nous remercions toutes les personnes qui ont contribué, de près ou de loin, à "
      "l'aboutissement de ce travail.")

doc.add_page_break()
# --- Table des matières
h1("Table des matières", dans_sommaire=False)
_pages_titres = PAGES_DATA.get("headings", {})
for _titre, _niveau in SOMMAIRE:
    entree_liste(_titre, _pages_titres.get(_titre), _niveau)

doc.add_page_break()
# --- Liste des figures
h1("Liste des figures", dans_sommaire=False)
_pages_fig = PAGES_DATA.get("figures", {})
_TITRES_COURTS = {
    "Figure 1": "Architecture générale de HIDEme : trois barrières, une seule sortie",
    "Figure 2": "Interface principale v3.5 : le Guichet en trois colonnes",
    "Figure 3": "Console de démonstration : vue d'ensemble",
    "Figure 4": "Atelier du bouclier : masquage d'un message mêlant darija, arabizi et français",
    "Figure 5": "Couche 3 (NER) : un nom absent des listes est masqué",
    "Figure 6": "Vue Agent : réponse à une demande de solde",
    "Figure 7": "Vue Agent : payloads, table de correspondance et trace",
    "Figure 8": "Vue RAG : question sur D06 et contexte masqué envoyé au modèle",
    "Figure 9": "Vue Outils MCP : résultat brut et résultat masqué",
    "Figure 10": "Vue Scénarios & sécurité : avec et sans bouclier, quatre vérifications",
    "Figure 11": "Vue Journal : événements JSONL horodatés et filtrables",
    "Figure 12": "Vue Évaluation : chiffres de la plateforme et mesures historiques",
    "Figure 13": "Progression du rappel strict sur les noms inconnus (v2.2 → v3.5)",
}
if REG_PREC.get("figures"):
    for _f in REG_PREC["figures"]:
        _titre_court = _TITRES_COURTS.get(_f["label"], _f["titre"])
        entree_liste(f"{_f['label']} : {_titre_court}", _pages_fig.get(_f["label"]), 2)
else:
    para("La liste des figures sera générée à la construction finale du rapport.", taille=10)

doc.add_page_break()
# --- Liste des tableaux
h1("Liste des tableaux", dans_sommaire=False)
_pages_tab = PAGES_DATA.get("tables", {})
if REG_PREC.get("tables"):
    for _t in REG_PREC["tables"]:
        entree_liste(f"{_t['label']} : {_t['titre']}", _pages_tab.get(_t["label"]), 2)
else:
    para("La liste des tableaux sera générée à la construction finale du rapport.", taille=10)

# ---------------------------------------------------------------------------
# 6. Séparation en-tête/pied : la pagination commence à l'introduction
# ---------------------------------------------------------------------------
doc.add_section(WD_SECTION.NEW_PAGE)
_section_liminaire = doc.sections[1]
_section_corps = doc.sections[2]
for _sec in (_section_liminaire, _section_corps):
    _sec.page_width, _sec.page_height = Cm(21.0), Cm(29.7)
    _sec.left_margin, _sec.right_margin = Cm(2.5), Cm(2.5)
    _sec.top_margin, _sec.bottom_margin = Cm(2.5), Cm(2.5)

# pages liminaires : ni en-tête ni pied apparents
_section_liminaire.header.is_linked_to_previous = False
_section_liminaire.footer.is_linked_to_previous = False
for _p in list(_section_liminaire.header.paragraphs) + list(_section_liminaire.footer.paragraphs):
    _vider(_p)

# corps : en-tête projet + pied avec numéro de page
_section_corps.header.is_linked_to_previous = False
_section_corps.footer.is_linked_to_previous = False
_hp = _section_corps.header.paragraphs[0]
_vider(_hp)
_hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
_hr = _hp.add_run("HIDEme — Bouclier de données personnelles et plateforme multi-agents")
_hr.font.size = Pt(9); _hr.font.name = "Times New Roman"; _hr.font.color.rgb = GRIS_CLAIR
# ligne sous l'en-tête
_pPr = _hp._p.get_or_add_pPr()
_bdr = OxmlElement("w:pBdr"); _bot = OxmlElement("w:bottom")
_bot.set(qn("w:val"), "single"); _bot.set(qn("w:sz"), "4"); _bot.set(qn("w:space"), "4"); _bot.set(qn("w:color"), "555555")
_bdr.append(_bot); _pPr.append(_bdr)

_fp = _section_corps.footer.paragraphs[0]
_vider(_fp)
_fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
_fr = _fp.add_run("PFA 2026–2027 · HIDEme · page ")
_fr.font.size = Pt(9); _fr.font.name = "Times New Roman"; _fr.font.color.rgb = GRIS_CLAIR
_champ_page(_fp)

# la numérotation du corps repart à 1
_sectPr = _section_corps._sectPr
_pg = OxmlElement("w:pgNumType"); _pg.set(qn("w:start"), "1")
_cols = _sectPr.find(qn("w:cols"))
if _cols is not None:
    _cols.addprevious(_pg)
else:
    _sectPr.append(_pg)

# ---------------------------------------------------------------------------
# 7. INTRODUCTION GÉNÉRALE
# ---------------------------------------------------------------------------
h1("Introduction générale", saut=False)
parag("Les assistants fondés sur les grands modèles de langage sont devenus un canal de relation client "
      "à part entière : ils répondent aux questions, consultent un compte et déclenchent des actions. "
      "Pour une banque marocaine, l'enjeu est double : ses clients écrivent en darija, en arabizi, en "
      "arabe ou en français, souvent dans la même phrase ; et leurs messages contiennent des données à "
      "forte valeur (CIN, RIB, téléphone, adresse, date de naissance).")
parag("Or l'usage d'un LLM externe fait sortir chaque message de l'entreprise, vers un service qu'elle "
      "n'héberge pas et dont elle ne maîtrise ni les journaux, ni la durée de conservation, ni la "
      "juridiction. Une donnée transmise ne se rappelle pas. Le 18 mars 2025, la CNDP a précisé que les "
      "traitements d'IA sur des données personnelles relèvent de la loi 09-08 [1] ; la loi soumet "
      "notamment le traitement de la CIN à autorisation préalable et encadre les transferts à "
      "l'étranger [3]. Par ailleurs, les compétences que le projet mobilise sont recherchées : sur "
      "390 offres d'ingénieur IA analysées en 2026, 56 % citent l'évaluation de l'IA, 50 % les agents "
      "et 26 % le RAG [6].")
parag("Un exemple concret, utilisé tout au long du projet (toutes les données sont inventées) : "
      "« Salam, smiti Karim Alaoui, CIN dyali BK123456, bghit nbdel numéro dyal tele l 0612345678. » "
      "Sans précaution, le modèle reçoit le nom, la CIN et le téléphone en clair. Avec HIDEme, il "
      "reçoit : « Salam, smiti [NOM_1], CIN dyali [CIN_1], bghit nbdel numéro dyal tele l [TEL_1]. »")
parag("La question centrale de ce projet est donc la suivante : comment permettre à un agent IA de "
      "servir un client marocain, dans plusieurs écritures et plusieurs langues, sans qu'aucune "
      "donnée personnelle ne parte vers le modèle externe, et sans dégrader le service ? Nous y "
      "répondons par HIDEme, une plateforme multi-agents protégée par un bouclier de données "
      "personnelles. Nos contributions sont les suivantes :")
puces([
    ("Un bouclier à trois couches et un filet — ", "règles (formats fixes, clés de contrôle, contextes), "
     "listes (noms, prénoms, villes, quartiers, grammaire des adresses) et NER local (XLM-RoBERTa) ; "
     "13 types de données couverts, dont les types marocains."),
    ("Un service principal v3.5 — ", "API FastAPI, contrôle d'accès par rôle (visiteur / client connecté), "
     "sept règles R1–R7 dans le code de la banque, passerelle d'outils, journal d'audit, interface web."),
    ("Une variante de démonstration — ", "orchestrateur LangGraph, RAG TF-IDF sur 20 documents, trois "
     "outils MCP stdio, passerelle, journal JSONL et console Streamlit en neuf vues."),
    ("La provenance des étiquettes — ", "chaque jeton sait s'il vient du client, d'un outil ou d'un "
     "document (rag) ; un jeton rag n'est jamais restauré dans la réponse ; les jetons forgés sont "
     "neutralisés."),
    ("Une évaluation reproductible — ", "trois jeux pour le bouclier (71, 100 et 85 données), "
     "23 scénarios d'agent pour le service, 100 scénarios et 50 questions RAG pour la console, "
     "266 tests automatisés."),
])
parag("Le rapport est organisé en cinq chapitres. Le chapitre 1 présente le cadre du projet, l'état de "
      "l'art et la démarche suivie. Le chapitre 2 formalise les besoins et les cas d'utilisation. Le "
      "chapitre 3 décrit la conception du bouclier et de la plateforme. Le chapitre 4 rend compte de "
      "la réalisation et des interfaces. Le chapitre 5 présente le protocole d'évaluation et les "
      "résultats. Une conclusion générale, la bibliographie et trois annexes complètent le rapport.")

# ---------------------------------------------------------------------------
# 8. CHAPITRE 1 — PRÉSENTATION DU CADRE DU PROJET
# ---------------------------------------------------------------------------
h1("Chapitre 1 : Présentation du cadre du projet", saut=True)
objectifs([
    "situer le problème et le besoin auxquels répond HIDEme ;",
    "dresser l'état de l'art du masquage de données et des agents ;",
    "rappeler le cadre réglementaire et éthique ;",
    "présenter la solution proposée et la démarche de travail.",
])
h2("Introduction", dans_sommaire=False)
parag("Ce premier chapitre pose le cadre du projet. Nous y décrivons le contexte et la problématique, "
      "puis nous comparons les outils existants avant de présenter notre solution et notre démarche "
      "de travail.")

h2("1.1 Contexte et problématique")
parag("Le support client bancaire est un flux de messages courts, fréquents et chargés de données "
      "personnelles. Le client y écrit son nom, sa CIN, son numéro de téléphone, parfois son RIB, pour "
      "demander un solde, signaler une carte perdue ou contester une opération. Envoyer ces messages "
      "tels quels à un LLM externe revient à transférer des données personnelles à un sous-traitant "
      "sans en maîtriser la conservation ni le lieu.")
parag("La parade connue est la pseudonymisation réversible : le modèle reçoit un texte où chaque "
      "donnée est remplacée par une étiquette typée ([NOM_1], [CIN_1]…), et l'entreprise garde la "
      "table de correspondance. Cela n'a l'air simple qu'en apparence : il faut d'abord savoir "
      "reconnaître la donnée dans un texte mêlant darija, arabizi, arabe et français, avec des "
      "formats locaux (CIN à 1–2 lettres et 5–7 chiffres, RIB de 24 chiffres, téléphones 06/07/+212).")
parag("Trois difficultés propres au Maroc rendent la détection difficile : les messages mélangent "
      "plusieurs langues et plusieurs écritures ; les formats sont locaux ; un même nom s'écrit de "
      "plusieurs façons (Mohamed, Mohammed, Mouhamed, mohamed, mo7amed). Un détecteur monolingue ou "
      "purement anglophone s'effondre.")

h2("1.2 Étude de l'existant")
parag("Presidio, l'outil open source de référence pour détecter et anonymiser les données personnelles "
      "avant un traitement [4], vise l'anglais par défaut et ne contient aucun détecteur pour la CIN, "
      "le RIB ou le CNSS marocains [5]. Notre mesure le confirme : sur notre jeu généré, Presidio "
      "(français) atteint 48 % de rappel pour 28 % de précision, avec 21 fuites et 60 fausses alertes. "
      "Mieux : il échoue souvent en silence — sur de nombreux messages marocains, il renvoie une "
      "liste vide sans erreur. Ce silence produit une illusion de conformité.")
parag("La littérature sur la darija existe (DarijaBanking [9], jeux de détection de langage offensif "
      "[10]), mais elle ne porte pas sur la détection de données personnelles. Pour les noms, les "
      "modèles NER multilingues (mBERT, XLM-RoBERTa [13]) côtoient des modèles spécialisés darija ou "
      "arabizi (DarijaBERT-arabizi [15], GLiNER). Notre banc d'essai (chapitre 5) montre qu'aucun "
      "n'est satisfaisant seul : XLM-R est le meilleur compromis, GLiNER nuit par ses fausses alertes, "
      "certains dépôts n'ont pas de tête NER exploitable.")
parag("Enfin, les plateformes d'IA d'entreprise existent au Maroc (Live Intelligence d'Orange Maroc "
      "[7], Thinkable [8]) : une plateforme d'agents seule n'est donc pas une nouveauté. La "
      "contribution de HIDEme est le maillon manquant — un bouclier adapté au contexte local — et sa "
      "mesure dans un agent qui appelle des outils. Le tableau 1 résume notre positionnement.")
tableau(
    "Ce que HIDEme apporte par rapport à l'existant",
    ["Axe", "Existant", "Apport de HIDEme"],
    [
        ["Détection Maroc", "Presidio : aucune entité CIN/RIB/CNSS", "Pack de règles + listes + NER, 13 types"],
        ["Langues", "Outils surtout anglophones", "Français, arabe, darija latine, arabizi, mélanges"],
        ["Noms inconnus", "Listes fermées", "Couche NER locale + règles de contexte fort"],
        ["Évaluation", "Peu de jeux annotés darija", "Trois jeux : 71, 100 et 85 données attendues"],
        ["Agent", "Filtre d'entrée seul", "Bouclier entrée + passerelle d'outils + RAG + sortie"],
        ["Accès", "Non traité", "Règles R1–R7, rôles, provenance des valeurs de la table"],
    ],
    largeurs=[2.9, 5.3, 7.8], fs=9.0,
    source="notre étude de l'existant et les mesures du chapitre 5.",
)

h2("1.3 Cadre réglementaire et éthique")
parag("Au Maroc, la loi 09-08 encadre le traitement des données personnelles et le transfert de "
      "celles-ci à l'étranger. Le décret et les avis de la CNDP précisent les obligations : finalité, "
      "proportionnalité, sécurité, information des personnes, autorisation préalable pour certaines "
      "données (dont la CIN). Les articles 60–61 prévoient des peines de 3 mois à 1 an "
      "d'emprisonnement et une amende de 20 000 à 200 000 DH en cas de transfert non autorisé vers un "
      "pays sans protection adéquate ; l'article 58 sanctionne des mesures de sécurité insuffisantes ; "
      "l'article 64 double les amendes pour les personnes morales [1][3].")
parag("En Europe, le RGPD range la pseudonymisation parmi les mesures de sécurité appropriées "
      "(art. 32.1.a) ; le fournisseur de LLM est un sous-traitant (art. 28) et le transfert hors UE "
      "reste un transfert (chapitre V). La pseudonymisation ne fait donc pas disparaître l'obligation : "
      "elle réduit le risque en limitant ce que le sous-traitant voit.")
encadre("Honnêteté juridique",
        "HIDEme est une mesure technique, pas une conformité. Il ne remplace ni la déclaration à la "
        "CNDP, ni l'analyse d'impact, ni le contrat de sous-traitance, ni un avis juridique. De plus, "
        "la pseudonymisation ne protège que si la table de correspondance est elle-même protégée "
        "(chiffrée, à accès restreint, à durée de vie courte).")
parag("Éthique et intégrité : toutes les données du projet sont inventées (clients fictifs de la "
      "« Banque Atlas », domaines example.ma / example.com, numéros de carte de test publics). "
      "Aucune donnée réelle de client n'a été utilisée. Les résultats valent pour les messages "
      "testés ; ils ne garantissent pas le même niveau sur le trafic réel.")

h2("1.4 Solution proposée")
parag("HIDEme est une plateforme d'assistance bancaire dont le bouclier remplace les données "
      "personnelles par des jetons typés avant chaque appel au modèle. Trois barrières sont posées : "
      "à l'entrée (le message du client), entre l'agent et les outils ou les documents (les arguments "
      "sont restaurés, les résultats et documents sont masqués), et à la sortie (la réponse est "
      "restaurée pour le seul client). La table de correspondance reste dans l'entreprise ; la "
      "provenance de chaque jeton décide de ce qui peut être révélé.")
parag("La solution combine un service principal (bouclier v3.5, API, contrôle d'accès, interface web) "
      "et une variante de démonstration (LangGraph, MCP, RAG, console Streamlit) destinée à tester "
      "chaque fonctionnalité. Les deux partagent le même bouclier et les mêmes données fictives.")

h2("1.5 Démarche et planning prévisionnel")
parag("Le projet a été mené par itérations courtes, chacune guidée par la mesure : construire une "
      "version, l'évaluer sur les jeux existants, chercher les failles que les métriques ne voient "
      "pas, corriger, recommencer. Sept versions se sont succédé (v1 à v3.5) : règles, listes, "
      "contexte, couche 3, filet de sécurité, contrôle d'accès, généralisation. Chaque étape a son "
      "propre jeu de mesures, conservé dans docs/journal_evaluation.md.")
tableau(
    "Planning prévisionnel du projet (12 semaines)",
    ["Période", "Phase", "Livrable principal"],
    [
        ["Semaines 1–2", "Cadrage, revue de l'existant, baseline Presidio", "Sujet validé, mesures du baseline"],
        ["Semaines 3–4", "Jeu de test : génération, messages manuels, annotation", "JSONL annoté + guide d'annotation"],
        ["Semaines 5–6", "Bouclier v1 (règles) et v2 (listes)", "Harnais d'évaluation commun"],
        ["Semaines 7–8", "Couche 3 NER (XLM-R) et jeu noms inconnus", "Banc d'essai de 7 modèles, choix argumenté"],
        ["Semaines 9–10", "Plateforme : orchestrateur, RAG, MCP, passerelle, journal", "Service v3.5 et variante Streamlit"],
        ["Semaine 11", "Console, API, Docker, tests, audit de sécurité", "266 tests, rapport d'évaluation"],
        ["Semaine 12", "Rapport, figures, répétition de la soutenance", "Rapport final et démonstration"],
    ],
    largeurs=[2.3, 6.3, 7.4], fs=8.8,
    source="feuille de route initiale du projet, mise à jour avec les mesures effectivement réalisées.",
)
h2("Conclusion", dans_sommaire=False)
parag("Ce chapitre a situé le problème, montré que l'existant ne couvre pas les données marocaines, "
      "rappelé le cadre juridique et présenté la solution ainsi que la démarche. Le chapitre suivant "
      "formalise les besoins auxquels la plateforme doit répondre.")

# ---------------------------------------------------------------------------
# 9. CHAPITRE 2 — SPÉCIFICATION DES BESOINS
# ---------------------------------------------------------------------------
h1("Chapitre 2 : Spécification des besoins", saut=True)
objectifs([
    "identifier les acteurs et leurs responsabilités ;",
    "lister les besoins fonctionnels et non fonctionnels ;",
    "décrire les cas d'utilisation principaux ;",
    "fixer les exigences de performance à vérifier.",
])
h2("Introduction", dans_sommaire=False)
parag("Ce chapitre formalise ce que le système doit faire, pour qui et avec quelles contraintes. Nous y "
      "présentons les acteurs, les besoins fonctionnels et non fonctionnels, les cas d'utilisation, "
      "les exigences de performance fixées par le sujet et les hypothèses de travail.")

h2("2.1 Acteurs et rôles")
tableau(
    "Acteurs et responsabilités",
    ["Acteur", "Responsabilité"],
    [
        ["Client (visiteur ou connecté)", "écrit un message, lit la réponse ; un visiteur n'a droit qu'aux documents publics"],
        ["Application bancaire", "authentifie le client ; transmet son identité (CIN) au service, jamais via le message"],
        ["Agent IA (orchestrateur)", "route la demande vers l'agent FAQ ou l'agent actions ; appelle le modèle et les outils"],
        ["Modèle de langage externe", "reçoit uniquement du texte masqué ; propose une réponse ou un appel d'outil ; ne décide d'aucun droit"],
        ["Outils internes (MCP)", "consultent ou modifient les données du compte ; reçoivent les vraies valeurs via la passerelle"],
        ["Base documentaire (RAG)", "fournit les documents internes ou publics ; leur contenu est masqué avant le modèle"],
        ["Exploitant / évaluateur", "lit le journal et les métriques, rejoue les scénarios, vérifie les tests"],
    ],
    largeurs=[4.6, 11.4], fs=9.0,
)

h2("2.2 Besoins fonctionnels")
parag("Les besoins fonctionnels (BF) expriment ce que la plateforme doit faire :")
puces([
    ("BF1 — Masquer : ", "remplacer les données personnelles de 13 types par des jetons typés, dans "
     "le français, l'arabe, la darija et l'arabizi."),
    ("BF2 — Restaurer : ", "remettre les vraies valeurs dans la réponse au client, uniquement pour les "
     "jetons qui lui appartiennent."),
    ("BF3 — Gérer une session : ", "conserver une table de correspondance cohérente entre les tours "
     "(même valeur = même étiquette) et sa provenance (user / outil / rag)."),
    ("BF4 — Router : ", "choisir entre l'agent FAQ (RAG) et l'agent actions (outils)."),
    ("BF5 — Répondre par le RAG : ", "retrouver le bon document interne et répondre à partir de son "
     "contenu masqué."),
    ("BF6 — Agir par les outils : ", "consulter un solde, changer un téléphone, ouvrir une réclamation "
     "(et, dans le service v3.5, les autres outils de compte)."),
    ("BF7 — Passerelle : ", "restaurer les arguments d'outil avant l'appel, masquer son résultat avant "
     "de le rendre au modèle."),
    ("BF8 — Contrôler l'accès : ", "appliquer les règles R1–R7 selon le rôle et n'autoriser que le "
     "compte du client connecté."),
    ("BF9 — Tracer : ", "écrire un journal JSONL de chaque étape, sans aucune valeur réelle."),
    ("BF10 — Démontrer : ", "offrir une console qui montre à l'écran le texte masqué, la table, les "
     "payloads et le journal."),
    ("BF11 — Évaluer : ", "mesurer rappel, précision, fuites, réussite, latence et fidélité du RAG, "
     "avec et sans bouclier."),
    ("BF12 — Tester : ", "fournir une suite de tests automatisés reproductibles."),
])

h2("2.3 Besoins non fonctionnels")
puces([
    ("BNF1 — Confidentialité : ", "aucune valeur réelle ne doit figurer dans un payload envoyé au "
     "modèle ; la table reste dans l'entreprise."),
    ("BNF2 — Performance : ", "temps ajouté par message inférieur à 300 ms en moyenne (cible du sujet)."),
    ("BNF3 — Précision : ", "précision globale du bouclier supérieure ou égale à 90 %."),
    ("BNF4 — Rappel : ", "rappel des identifiants ≥ 95 %, des noms et adresses ≥ 85 %."),
    ("BNF5 — Robustesse : ", "fonctionner sur les écritures mêlées et les majuscules/minuscules ; "
     "résister à un jeton forgé et à une donnée venue d'un document."),
    ("BNF6 — Explicabilité : ", "chaque étape doit être lisible dans l'interface et traçable dans le journal."),
    ("BNF7 — Modularité : ", "remplacer le LLM, le modèle NER ou le backend d'outils sans réécrire la plateforme."),
    ("BNF8 — Portabilité : ", "tourner en local (Windows) ou dans Docker, avec ou sans NER selon les moyens."),
    ("BNF9 — Maintenabilité : ", "code découpé en modules courts, tests et guide d'utilisation."),
    ("BNF10 — Conformité : ", "s'inscrire dans la loi 09-08 et le RGPD, sans prétendre remplacer une analyse juridique."),
])

h2("2.4 Cas d'utilisation")
parag("Le tableau 4 donne les cas d'utilisation principaux ; le tableau 5 détaille le scénario nominal "
      "et les exceptions de la demande de solde.")
tableau(
    "Cas d'utilisation principaux",
    ["ID", "Acteur", "Objectif", "Résultat attendu"],
    [
        ["UC-01", "Client connecté", "Demander son solde", "Réponse contenant le solde, sans donnée réelle partie au modèle"],
        ["UC-02", "Visiteur / client", "Poser une question FAQ", "Réponse issue d'un document public, fidèle à sa source"],
        ["UC-03", "Client connecté", "Changer son numéro de téléphone", "Confirmation avec le nouveau numéro restauré"],
        ["UC-04", "Client connecté", "Ouvrir une réclamation", "Ticket créé, sujet conservé"],
        ["UC-05", "Client connecté", "Demander une opposition de carte", "Carte bloquée, réponse claire"],
        ["UC-06", "Exploitant", "Consulter le journal et les métriques", "Événements filtrés, aucune valeur réelle"],
        ["UC-07", "Évaluateur", "Rejouer un scénario avec/sans bouclier", "Réussite, payloads fuyants, comparaison"],
    ],
    largeurs=[1.3, 2.5, 4.5, 7.7], fs=8.8,
)
tableau(
    "Description détaillée du cas d'utilisation « Demander son solde » (UC-01)",
    ["Rubrique", "Contenu"],
    [
        ["Cas n°", "UC-01 — Demander son solde"],
        ["Acteurs", "Client connecté ; agent IA ; modèle externe ; outil consulter_solde ; passerelle"],
        ["Objectif", "Connaître le solde de son propre compte"],
        ["Préconditions", "Le client est authentifié par l'application bancaire ; la couche 3 est chargée"],
        ["Postconditions", "Le client lit une réponse contenant le solde ; le journal a tracé les étapes ; aucune valeur réelle n'a quitté l'entreprise vers le modèle"],
        ["Scénario nominal",
         "1. Le client demande son solde en indiquant sa CIN. 2. Le bouclier masque la CIN et le nom. "
         "3. L'orchestrateur route vers l'action. 4. Le modèle choisit consulter_solde([CIN_1]). "
         "5. La passerelle vérifie l'accès et restaure la CIN. 6. L'outil renvoie le solde. "
         "7. La passerelle masque le résultat. 8. Le modèle rédige la réponse. "
         "9. Le bouclier restaure les seules valeurs autorisées."],
        ["Exceptions", "CIN inconnue ou non autorisée : refus, aucun outil appelé. Couche 3 absente en production : le service refuse de démarrer."],
    ],
    largeurs=[3.4, 12.6], fs=8.8,
)

h2("2.5 Exigences de performance")
parag("Le sujet fixe des cibles quantitatives. Le tableau 6 les reprend avec le moyen de vérification "
      "utilisé au chapitre 5.")
tableau(
    "Exigences de performance et cibles du sujet",
    ["Exigence", "Cible", "Moyen de vérification"],
    [
        ["Rappel sur les identifiants à format fixe (CIN, téléphone, RIB)", "≥ 95 %", "tests/eval_bouclier.py, trois jeux"],
        ["Rappel sur les noms et adresses", "≥ 85 %", "tests/eval_bouclier.py, trois jeux"],
        ["Précision globale du bouclier", "≥ 90 %", "tests/eval_bouclier.py, trois jeux"],
        ["Baisse du taux de réussite de l'agent", "≤ 5 points", "tests/eval_plateforme.py, 100 scénarios"],
        ["Temps ajouté par message", "< 300 ms", "mesure des durées dans l'évaluation"],
        ["Réponses du RAG fidèles aux documents", "≥ 90 %", "50 questions, mots-clés de référence"],
    ],
    largeurs=[6.0, 2.3, 7.7], fs=8.8,
)

h2("2.6 Contraintes et hypothèses")
puces([
    ("Données : ", "toutes fictives (Banque Atlas, 12 clients, domaines example.ma) ; aucune donnée réelle."),
    ("Périmètre : ", "support client bancaire ; le cas RH interne est cité comme extension."),
    ("Modèle externe : ", "un LLM distant est supposé hostile ou curieux ; il ne reçoit que du texte masqué."),
    ("Mode hors ligne : ", "un MockLLM déterministe permet les tests et la démonstration sans clé d'API."),
    ("Matériel : ", "poste de développement Windows, CPU uniquement ; pas de GPU."),
    ("Limite juridique : ", "le bouclier est une mesure technique ; il ne constitue pas une conformité complète."),
])
h2("Conclusion", dans_sommaire=False)
parag("Les besoins sont maintenant clairs : masquer et restaurer sans fuite, router, répondre par le "
      "RAG, agir par les outils, tracer et mesurer, tout en restant sous les cibles de performance. "
      "Le chapitre suivant présente la conception qui y répond.")

# ---------------------------------------------------------------------------
# 10. CHAPITRE 3 — CONCEPTION DU SYSTÈME
# ---------------------------------------------------------------------------
h1("Chapitre 3 : Conception du système", saut=True)
objectifs([
    "présenter l'architecture générale et les trois barrières ;",
    "détailler la conception du bouclier (règles, listes, NER, filet) ;",
    "décrire la plateforme multi-agents et le modèle de données ;",
    "justifier les choix technologiques.",
])
h2("Introduction", dans_sommaire=False)
parag("Ce chapitre présente la conception du système : l'architecture d'ensemble, le bouclier de "
      "données personnelles, la plateforme multi-agents, le modèle de données et les technologies "
      "retenues. Il répond à la question « comment le système est-il construit ? ».")

h2("3.1 Architecture générale")
parag("L'idée directrice tient en une phrase : seul le texte masqué sort de l'entreprise. Le client "
      "écrit un message ; le bouclier d'entrée remplace chaque donnée personnelle par une étiquette "
      "typée et garde la correspondance dans une table interne. Le modèle de langage externe ne voit "
      "que ce texte masqué. Il raisonne, choisit un outil ou une réponse ; la passerelle restaure les "
      "vraies valeurs dans les arguments de l'outil, puis masque le résultat avant de le rendre au "
      "modèle. La réponse finale, encore masquée, est restaurée pour le client. Un journal trace "
      "chaque étape sans conserver de valeur réelle.")
figure(
    "11_architecture.png", 16.0,
    "Architecture générale de HIDEme : trois barrières et une seule sortie, le texte masqué.",
    "Le client (à gauche) et le modèle externe (à droite) ne communiquent jamais directement. La "
    "flèche verte supérieure représente le retour : la réponse masquée du modèle est restaurée par "
    "le bouclier (seuls les jetons du client ou d'un outil sont remis ; un jeton issu d'un document "
    "reste masqué). En bas, la table de correspondance, les documents du RAG, les outils MCP et le "
    "journal restent dans l'entreprise. La table est le secret à protéger ; la provenance "
    "(user / outil / rag) décide de ce qui peut être révélé.",
)
parag("Le bouclier intervient à trois endroits, ce qui le distingue d'un simple filtre d'entrée :")
puces([
    ("À l'entrée — ", "le message du client est détecté et masqué avant tout appel au modèle."),
    ("Entre l'agent et les outils ou le RAG — ", "les arguments d'un outil sont restaurés avant "
     "l'appel ; les résultats d'outils et les documents récupérés sont masqués avant de revenir au "
     "modèle. Sans cela, le nom du client renvoyé par un outil ou un document interne repartirait "
     "en clair."),
    ("À la sortie — ", "la réponse est restaurée pour le client, mais uniquement avec ce que la "
     "personne a le droit de lire (règles d'accès, provenance)."),
])
parag("Six principes de conception en découlent : (P1) ne jamais envoyer une donnée réelle au "
      "modèle ; (P2) laisser la table de correspondance dans l'entreprise ; (P3) ne restaurer que "
      "ce qui a été remis à cette personne ; (P4) appliquer le moindre privilège (rôles, outils "
      "autorisés) ; (P5) tracer sans conserver de données ; (P6) tout mesurer, y compris ce qui ne "
      "marche pas.")

h2("3.2 Conception du bouclier")
parag("Le bouclier est le cœur scientifique du projet. Il combine trois couches de détection et un "
      "filet de sécurité. Les fichiers concernés sont hideme/detecteurs/regles.py, listes.py, "
      "noms.py, ner.py et hideme/bouclier.py.")

h3("Typologie des données")
parag("Le tableau 7 présente les treize types de données personnelles couverts et leur méthode "
      "principale de détection.")
tableau(
    "Les treize types de données personnelles couverts",
    ["Type", "Exemple inventé", "Méthode principale"],
    [
        ["NOM", "Karim Alaoui ; krim 3alaoui ; كريم العلوي", "listes + NER + post-traitement"],
        ["CIN", "BK123456", "regex + mot de contexte (ou filet)"],
        ["TEL", "0612345678 ; +212 6 12 34 56 78", "regex (national et international)"],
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
    largeurs=[1.8, 6.2, 8.0], fs=8.8,
    source="docs/donnees_a_proteger.md ; hideme/detecteurs/ ; docs/journal_evaluation.md.",
)

h3("Couche 1 — règles et clés de contrôle")
parag("Les règles traitent les formats fixes. Trois idées les gouvernent.")
parag("L'ordre du plus long au plus court, et la réservation des zones. Les règles s'appliquent dans "
      "un ordre précis (IBAN, RIB, RIB approximatif, carte, téléphone, CNSS, CIN, e-mail, date, puis "
      "les extensions v3.x). Une fois qu'une zone est prise, les règles suivantes ne peuvent plus la "
      "toucher. Sans cela, les 24 chiffres d'un IBAN seraient repris comme un RIB, un morceau de RIB "
      "qui passe Luhn serait pris pour une carte, etc.")
parag("Le mot de contexte pour les formats ambigus. AB98765 peut être une CIN ou une référence de "
      "commande ; 123456789 peut être un CNSS ou un montant. Pour ces types, un mot de contexte est "
      "exigé dans une fenêtre de 40 caractères avant et 20 après (cin, carte nationale, identité, "
      "CNSS, sécurité sociale, né le, RIB, compte…). Sans contexte, on ne masque pas : c'est un "
      "choix de précision assumé. La v3.5 a étendu ces indices (« id », « identifiant », « bita9a », "
      "« ta3rif », « c », « m3ak », etc.).")
parag("La clé de contrôle quand elle existe. Quand un format possède une clé, on la vérifie : une "
      "bonne clé permet de masquer sans mot de contexte. Le tableau 8 résume les trois contrôles.")
tableau(
    "Clés de contrôle utilisées par la couche 1",
    ["Contrôle", "Principe", "Effet"],
    [
        ["Clé RIB (2 chiffres)", "clé = 97 − ((22 premiers chiffres × 100) mod 97)", "valide un RIB de 24 chiffres sans contexte"],
        ["IBAN (ISO 13616)", "déplacer les 4 premiers caractères, A=10…Z=35, mod 97 = 1", "valide un IBAN MA de 28 caractères"],
        ["Luhn", "doublement des chiffres de rang pair, somme mod 10", "valide une carte de 13 à 19 chiffres"],
    ],
    largeurs=[2.8, 7.4, 5.8], fs=8.8,
)
parag("Détails d'implémentation : les chiffres arabes orientaux (٠١٢٣…) sont traduits en chiffres "
      "ASCII sur une copie de même longueur, ce qui préserve les positions ; la règle RIB "
      "approximatif (20 à 24 chiffres avec contexte) rattrape les RIB mal tapés ; la v3.3 a ajouté "
      "les téléphones sans 0 initial, les numéros étrangers, les passeports, les codes secrets "
      "(PIN, CVV, code SMS), les cartes mal tapées quand « carte » est à côté et les numéros dictés "
      "en lettres (six mots-nombres de suite).")

h3("Couche 2 — listes et grammaire des noms et lieux")
parag("Un nom n'a pas de format : aucune regex ne peut décider qu'une suite de lettres est un nom. "
      "La couche 2 encode la connaissance du Maroc : prénoms, noms de famille (avec variantes "
      "arabizi et arabes), noms composés, titres, villes, quartiers, mots d'adresse et mots-outils. "
      "Elle normalise pour comparer (minuscules, suppression des accents et des voyelles courtes "
      "arabes, unification des hamzas) sans jamais modifier le texte affiché. Les adresses sont "
      "détectées avant les noms, car les rues portent des noms de personnes (« avenue Yacoub El "
      "Mansour »).")
parag("Plusieurs stratégies lisent un nom : titre + nom, nom + prénom (ordre des documents), "
      "prénom + nom, prénom seul avec contexte, puis signature en fin de message. La v2.3 a ajouté "
      "le contexte fort (smit…, je m'appelle, mon nom, اسمي…) qui permet de masquer un nom inconnu "
      "des listes, et la signature « Prénom Nom ici ». La v3.3 et la v3.5 généralisent : origine et "
      "naissance (bnt, weld, originaire de, née à, mzyouda f…), résidence (sakna f, j'habite à…) ; "
      "le lieu n'a pas besoin d'être connu, une liste PAS_UN_LIEU d'une cinquantaine de mots "
      "(parenté, expressions, pays, mois) évite les faux positifs ; les enseignes (Marjane, "
      "Californie…) ne sont plus prises pour des noms.")

h3("Couche 3 — NER local XLM-RoBERTa")
parag("Le NER (Named Entity Recognition) est un petit classifieur de tokens — pas un modèle "
      "génératif. Le modèle retenu est Davlan/xlm-roberta-base-ner-hrl [14] : XLM-RoBERTa-base, "
      "10 langues dont l'arabe et le français, exécuté en local sur CPU (seuil 0,5 dans nos "
      "mesures ; 0,3 dans l'image Docker). Seules les entités PER sont converties en NOM ; les "
      "lieux ne sont pas pris par le NER (une variante « adresses » a été testée puis rejetée car "
      "elle masquait des villes seules).")
puces([
    ("Union de modèles — ", "l'API peut charger un second modèle (Oelbourki/ner-DarijaBERT-arabizi) "
     "en union avec XLM-R : meilleur rappel sur l'arabizi, au prix d'un temps doublé."),
    ("Post-traitement des noms (noms.py) — ", "les noms des listes et du NER sont fusionnés, pas mis "
     "en concurrence ; les mots outils sont retirés ; un nom à moitié trouvé est complété."),
    ("Casse ciblée (v3.3+) — ", "le modèle est relancé sur une copie où seuls les deux mots suivant "
     "un indice de nom prennent une majuscule ; le résultat n'est gardé qu'à un score ≥ 0,8. Les "
     "vrais noms sortent entre 0,82 et 1,00, les faux entre 0,43 et 0,74."),
    ("Fenêtres pour les textes longs (notre apport) — ", "le pipeline tronque vers 512 tokens ; "
     "decouper_texte() analyse le message par fenêtres de 1200 caractères avec chevauchement de "
     "200, puis ramène les positions aux indices globaux."),
    ("Filtre de bruit — ", "MOTS_NER_A_IGNORER (« Smiya », « Ana », « bonjour »…) empêche le NER de "
     "prendre des mots de contexte pour des prénoms."),
])

h3("Filet de sécurité et types étendus")
parag("La v3.3 a introduit un filet : tout numéro de 7 chiffres ou plus que personne n'a reconnu "
      "devient [NUMERO_n] ; les dates et les montants suivis d'une monnaie restent lisibles. Le "
      "filet change la définition d'une fausse alerte : nos jeux comptent comme pièges les numéros "
      "de client, de contrat, de virement ; avec le filet, ils sont masqués. C'est un choix assumé : "
      "une banque préfère masquer trop un numéro de référence que laisser fuiter un compte. Les "
      "mesures sont donc données deux fois, sans filet (comparable aux versions précédentes) et "
      "avec filet (réglage de l'API).")

h3("Étiquettes, provenance et restauration")
parag("Chaque détection devient une étiquette [TYPE_n] (n compteur par type dans la session). Le "
      "modèle reçoit des jetons typés — [TEL_1] et non [MASQUÉ] — pour pouvoir raisonner : il sait "
      "qu'il manipule un téléphone, une date, une carte. La table de correspondance associe chaque "
      "jeton à sa valeur. Plusieurs mécanismes s'y ajoutent :")
puces([
    ("Table d'abord — ", "une valeur déjà connue de la table est masquée même si aucun détecteur ne "
     "la revoit (le nom du client qui revient dans un résultat d'outil, en majuscules). Deux "
     "écritures de la même donnée reçoivent la même étiquette."),
    ("Provenance — ", "dans la variante Streamlit, chaque étiquette sait d'où elle vient : user "
     "(message du client), outil (résultat d'outil de ce client), rag (document interne, souvent les "
     "données d'un autre client). Seules les étiquettes user / outil sont restaurées dans la "
     "réponse finale ; un jeton rag devient [donnée masquée]. La passerelle ne restaure pas non plus "
     "un argument d'outil qui ne serait pas du client."),
    ("Jetons forgés — ", "écrire [CIN_1] à la main dans son message est neutralisé par un caractère "
     "invisible avant le masquage : ce jeton ne peut pas déclencher de restauration."),
    ("Coordonnées publiques — ", "le numéro d'opposition 05 22 00 00 00 et l'e-mail du service client "
     "ne sont pas des données personnelles : ils ne sont pas masqués (moins de sur-masquage, "
     "réponse FAQ utile)."),
])
parag("La restauration finale (restaurer_reponse) est donc une opération à deux temps : remettre les "
      "jetons du client et des outils, puis remplacer ceux qui viennent de documents par une mention "
      "neutre. Les règles d'accès du service principal v3.5 ajoutent une couche : une valeur de la "
      "table n'est rendue que si elle a été remise à cette personne.")

h2("3.3 Conception de la plateforme multi-agents")
parag("Le projet comporte deux implémentations complémentaires de la plateforme, qui partagent le "
      "même bouclier et les mêmes données fictives (Banque Atlas). Le tableau 9 les compare.")
tableau(
    "Les deux implémentations de la plateforme",
    ["Critère", "Service principal v3.5 (hideme/agent, interface sur /)", "Variante Streamlit (hideme/plateforme, console 8501)"],
    [
        ["Orchestration", "agent v3.5 + 7 règles d'accès (R1–R7)", "orchestrateur LangGraph : route FAQ / action"],
        ["Outils", "outils de compte (solde, opérations, carte, réclamation, RDV…)", "3 outils MCP stdio : consulter_solde, changer_telephone, ouvrir_reclamation"],
        ["RAG", "documents de la banque (8 documents, 25 passages)", "20 documents, TF-IDF, 50 questions"],
        ["LLM", "LLMFaux (hors ligne, scripté) ou Groq / Mistral / Anthropic", "MockLLM déterministe ou API compatible OpenAI"],
        ["Interface", "web statique : Guichet, Règles d'accès, Atelier, Tableau de bord", "console Streamlit 9 vues"],
        ["Sécurité", "clé API, débit, taille, CSP, rôles, table cachée en production", "provenance user/outil/rag, jetons forgés, clé API optionnelle"],
        ["Tests", "243 tests pytest", "23 tests unittest"],
    ],
    largeurs=[1.9, 7.1, 7.0], fs=8.3,
)
h3("Le service principal v3.5")
parag("Le service principal (hideme/api.py, hideme/agent/) est l'application de référence. Il expose "
      "une API FastAPI (routes /sante, /masquer, /restaurer, /agent, /regles, /metriques, plus "
      "/demo/clients et /reinitialiser en mode démo) et une interface web statique en quatre vues : "
      "Guichet, Règles d'accès, Atelier du bouclier, Tableau de bord. Deux rôles existent : visiteur "
      "et client connecté. L'identité du client vient de la connexion (champ client envoyé par "
      "l'application bancaire), jamais du message. Sept règles (R1–R7) sont écrites dans le code de "
      "la banque (hideme/agent/acces.py) : un visiteur n'obtient que la recherche documentaire ; un "
      "client connecté n'agit que sur son propre compte ; la réponse ne rend que ce qui a été remis "
      "à cette personne ; le privé expire, le public reste.")
parag("La passerelle d'outils (hideme/agent/passerelle.py) est le seul endroit où les vraies valeurs "
      "circulent. Elle restaure les arguments, vérifie l'autorisation (le client connecté peut-il "
      "appeler cet outil sur ce compte ?), appelle l'outil, puis masque le résultat avant de le "
      "rendre au modèle. Les fournisseurs de LLM sont branchables : LLMFaux scripté (hors ligne, "
      "sans clé), Groq, Mistral, Anthropic. Le RAG s'appuie sur les documents de la banque "
      "(8 documents, 25 passages).")
h3("La variante de démonstration (LangGraph, MCP, RAG)")
parag("La variante (hideme/plateforme/) est une seconde implémentation autonome, pensée pour tester "
      "et expliquer. Un orchestrateur LangGraph route chaque message vers l'agent FAQ (RAG) ou "
      "l'agent actions. L'agent FAQ cherche dans 20 documents internes avec un index TF-IDF "
      "(char n-grams 3–5 + mots), masque les documents (source = rag) puis fait rédiger une "
      "réponse. L'agent actions choisit un des trois outils exposés par un serveur MCP stdio "
      "(FastMCP) : consulter_solde, changer_telephone, ouvrir_reclamation. La passerelle restaure "
      "les arguments, appelle l'outil, masque le résultat (source = outil). Un journal JSONL "
      "enregistre chaque événement sans valeur réelle. Le modèle de langage peut être le MockLLM "
      "déterministe (hors ligne, sans clé) ou une API compatible OpenAI (HIDEME_LLM=openai). Le "
      "mode sans bouclier sert de comparaison : le même agent, sans masquage.")

h2("3.4 Modèle de données et formats d'échange")
parag("Les données du projet sont volontairement simples et lisibles. Un client fictif est un "
      "enregistrement JSON dont le tableau 10 rappelle les champs. Les jeux de test sont des "
      "fichiers JSONL : une ligne = un message, avec le texte, les entités attendues (début, fin, "
      "type, valeur) et les pièges.")
tableau(
    "Structure d'un client fictif de la Banque Atlas",
    ["Champ", "Type", "Description"],
    [
        ["id", "chaîne", "identifiant du client (C01…C12)"],
        ["nom", "chaîne", "nom et prénom inventés"],
        ["cin", "chaîne", "CIN fictive (format marocain)"],
        ["telephone / email", "chaîne", "coordonnées fictives (domaines example.ma / example.com)"],
        ["adresse", "chaîne", "adresse fictive, quartier et ville"],
        ["rib", "chaîne", "RIB de 24 chiffres, clé valide"],
        ["solde / devise", "nombre / chaîne", "solde fictif en MAD"],
    ],
    largeurs=[3.0, 2.2, 10.8], fs=8.8,
    source="data/banque_atlas_clients.json.",
)
parag("La table de correspondance d'une session est un dictionnaire etiquette → valeur, complété "
      "par la provenance de chaque étiquette. Le journal est un fichier JSONL dont chaque ligne "
      "contient l'horodatage, la session, le tour, le type d'événement (entree, routage, rag, "
      "decision, outil, reponse, sortie) et des champs propres à l'étape. Les scénarios d'évaluation "
      "sont également des lignes JSON : message, langue, route attendue, outil, arguments, "
      "document source et mots-clés attendus.")

h2("3.5 Choix technologiques")
parag("Le tableau 11 justifie les principaux choix technologiques. Le critère dominant est la "
      "simplicité de démonstration et l'absence de dépendance à un service payant : tout doit "
      "pouvoir tourner en local, hors ligne, avec un modèle de langage scripté si besoin.")
tableau(
    "Choix technologiques et justifications",
    ["Composant", "Technologie", "Rôle et justification"],
    [
        ["Langage", "Python 3.14", "écosystème IA, lisibilité, outils d'évaluation"],
        ["API", "FastAPI + uvicorn", "routes typées, documentation interactive, rapidité"],
        ["Bouclier", "modules Python maison", "règles, listes, NER ; explicable et testable"],
        ["NER", "XLM-RoBERTa (Hugging Face)", "multilingue, local, CPU, petit modèle"],
        ["Orchestration", "LangGraph", "graphe d'états lisible, agents FAQ et actions"],
        ["Outils", "MCP stdio (FastMCP)", "protocole standard, pas de port réseau"],
        ["RAG", "TF-IDF (scikit-learn)", "hors ligne, rapide, multilingue par n-grammes"],
        ["Console", "Streamlit", "neuf vues sans écrire de HTML/JS"],
        ["Tests", "pytest, unittest", "243 + 23 tests automatisés"],
        ["Déploiement", "Docker, docker compose", "environnement reproductible"],
    ],
    largeurs=[2.3, 3.3, 10.4], fs=8.7,
)
h2("Conclusion", dans_sommaire=False)
parag("Ce chapitre a décrit l'architecture, le bouclier, la plateforme, le modèle de données et les "
      "choix technologiques. Le chapitre suivant montre comment ces conceptions ont été réalisées, "
      "interface par interface.")

# ---------------------------------------------------------------------------
# 11. CHAPITRE 4 — RÉALISATION DU SYSTÈME
# ---------------------------------------------------------------------------
h1("Chapitre 4 : Réalisation du système", saut=True)
objectifs([
    "décrire l'environnement de développement ;",
    "présenter la réalisation du bouclier et de la plateforme ;",
    "montrer les interfaces réalisées ;",
    "rendre compte des tests et du déploiement.",
])
h2("Introduction", dans_sommaire=False)
parag("Ce chapitre passe de la conception à la réalisation : il décrit l'environnement de travail, les "
      "modules du bouclier, les interfaces (service principal et console de démonstration), les tests "
      "et le déploiement.")

h2("4.1 Environnement de développement")
parag("Le projet a été développé sur un poste Windows, sans GPU. Le tableau 12 donne les principales "
      "versions des logiciels utilisés, relevées le 22 décembre 2026. La couche 3 s'exécute sur CPU ; "
      "une version antérieure du tokenizer SentencePiece a nécessité la mise à jour de protobuf "
      "(erreur gencode / runtime, corrigée en passant à la version 7.37.1).")
tableau(
    "Environnement logiciel de développement",
    ["Logiciel", "Version", "Rôle"],
    [
        ["Python", "3.14.0", "langage, exécution des scripts et tests"],
        ["FastAPI / uvicorn", "0.136.1 / 0.46.0", "API du service principal et de la variante"],
        ["Streamlit", "1.57.0", "console de démonstration en neuf vues"],
        ["LangGraph", "1.2.0", "orchestrateur (FAQ / actions)"],
        ["MCP", "1.27.1", "serveur d'outils stdio (FastMCP)"],
        ["scikit-learn / numpy", "1.7.2 / 2.3.5", "index TF-IDF et calculs"],
        ["PyTorch / Transformers", "2.11.0 / 5.22.2", "inférence du modèle NER local"],
        ["tokenizers / sentencepiece / protobuf", "0.23.3 / 0.2.3 / 7.37.1", "tokenization XLM-RoBERTa"],
        ["Docker", "29.9.2", "image reproductible (Dockerfile, Dockerfile.plateforme)"],
        ["pytest / unittest", "9.2.0 / Python", "243 + 23 tests automatisés"],
        ["LibreOffice", "—", "conversion du rapport Word en PDF"],
    ],
    largeurs=[4.0, 3.7, 8.3], fs=8.6,
    source="relevé des versions sur le poste de développement, 22 décembre 2026.",
)

h2("4.2 Réalisation du bouclier")
parag("Le bouclier est réalisé dans le paquet hideme/. Ses fonctions publiques sont detecter, "
      "masquer et restaurer. L'extrait suivant montre l'usage le plus simple : masquer un message, "
      "puis restaurer la réponse.")
code_bloc([
    "from hideme.bouclier import masquer, restaurer",
    "",
    'texte = "Salam, smiti krim 3alaoui, CIN dyali BK123456, w numéro dyal téléphone 0612345678"',
    "masque, table = masquer(texte)",
    "# masque : \"Salam, smiti [NOM_1], CIN dyali [CIN_1], ...\"",
    "# table  : {'[NOM_1]': 'krim 3alaoui', '[CIN_1]': 'BK123456', ...}",
    "assert restaurer(masque, table) == texte",
])
parag("La variante Streamlit utilise une classe BouclierSession qui ajoute la cohérence entre les "
      "tours et la provenance. Les documents du RAG sont masqués avec source=\"rag\", les résultats "
      "d'outils avec source=\"outil\", le message avec source=\"user\". Seules les étiquettes user "
      "et outil sont remises dans la réponse finale ; les étiquettes rag deviennent « [donnée "
      "masquée] ». Les jetons écrits à la main dans un message sont neutralisés par un caractère "
      "invisible avant le masquage.")
parag("Le découpage des textes longs (decouper_texte) analyse le message par fenêtres de 1200 "
      "caractères avec un chevauchement de 200, coupées sur un espace, puis ramène les positions "
      "aux indices du texte entier. Le filtre MOTS_NER_A_IGNORER retire les faux noms produits par "
      "le NER (« Smiya », « Ana »). Ces deux ajouts ont été testés (test_plateforme.py) et "
      "fusionnés avec les règles v3.5 de listes.py.")

h2("4.3 Réalisation des interfaces")
parag("Deux interfaces coexistent et se complètent : l'interface du service principal v3.5, en trois "
      "colonnes, et la console Streamlit de démonstration, en neuf vues. Les figures qui suivent "
      "sont des copies d'écran réelles de l'application, prises le 22 décembre 2026.")
figure(
    "00_interface_principale_v35.png", 15.6,
    "L'interface principale v3.5 en mode démo : le Guichet, trois colonnes pour expliquer le parcours d'un message.",
    "Colonne 1 : la conversation côté client (ici Karim Alaoui, connecté). Colonne 2 : la procédure "
    "de la banque, étape par étape — qui écrit, bouclier, modèle externe, contrôle d'accès, outil, "
    "réponse. Colonne 3 : le coffre, c'est-à-dire la table de correspondance avec l'origine de "
    "chaque valeur (identité transmise par la banque, valeur répondue par un outil, valeurs gardées "
    "par précaution). Les montants et le solde circulent ; le nom et la CIN ne partent au modèle "
    "que sous forme de jetons.",
)
parag("La console Streamlit (app/streamlit_app.py) a été conçue pour la soutenance et pour tester "
      "chaque fonctionnalité sans écrire de code. Le menu de gauche donne accès à neuf vues ; la "
      "barre latérale affiche l'état du système (bouclier v3.5, NER actif, LLM, RAG, outils), la "
      "bascule « Bouclier actif (vue Agent) » et le bouton de réinitialisation.")
figure("01_vue_ensemble.png", 15.2,
       "Console de démonstration — vue d'ensemble : état, chiffres clés et guide des vues.",
       "Six indicateurs (version du bouclier, couche 3, 20 documents RAG, 3 outils MCP, "
       "100 scénarios, 23 tests) et quatre chiffres clés (réussite 100 % avec bouclier, 0 payload "
       "fuyant contre 213 sans, RAG 100 %, latence 226 ms). Le tableau central indique ce que chaque "
       "vue permet de tester ; c'est le point de départ recommandé pour une démonstration.")
figure("02_bouclier_masquage.png", 15.2,
       "Atelier du bouclier : masquage d'un message mêlant darija, arabizi et français.",
       "Le message « Salam, smiti krim 3alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, "
       "Casa, 3ayto liya 3la 0612345678 » est transformé en jetons [NOM_1], [CIN_1], [ADRESSE_1], "
       "[TEL_1]. À droite, la table de correspondance reste dans l'entreprise ; en dessous, les "
       "entités détectées et la zone de restauration (le texte restauré redevient identique à "
       "l'original).")
figure("03_bouclier_ner.png", 15.2,
       "Couche 3 (NER) : un nom absent des listes, « Ettalbi Soufiane », est pourtant masqué.",
       "Ce nom n'est ni dans les listes de prénoms ni dans celles de noms de famille. C'est le "
       "modèle XLM-RoBERTa local qui l'étiquette NOM ; la table associe [NOM_1] à « Ettalbi "
       "Soufiane ». Sans couche 3, ce nom — et beaucoup d'autres noms marocains rares — resterait "
       "en clair.")
figure("04_agent_reponse.png", 15.2,
       "Vue Agent : réponse à une demande de solde (Exemple 1), avec les indicateurs du tour.",
       "Le message contient la CIN en clair, mais le modèle ne reçoit que [CIN_1] ; la passerelle "
       "restaure la vraie CIN pour l'outil et la réponse au client affiche le solde « 12450.50 "
       "MAD ». Les quatre indicateurs résument le tour : route action, outil consulter_solde, durée "
       "et nombre d'étiquettes. Les dépliants dessous contiennent la preuve : payloads, table, "
       "journal et détails internes.")
figure("05_agent_trace.png", 15.2,
       "Vue Agent, dépliants ouverts : ce que le modèle a vu (payloads) et la table de correspondance.",
       "Trois payloads sont montrés : la question masquée (« Mon CIN est [CIN_1] »), le schéma des "
       "outils, puis le résultat d'outil masqué (client [NOM_1], RIB [RIB_1], téléphone [TEL_1]…). "
       "La table de correspondance montre ce qui reste interne : [CIN_1] → BK123456, [NOM_1] → "
       "Karim Alaoui, etc. On peut ainsi vérifier qu'aucune valeur réelle ne figure dans ce qui "
       "part au modèle.")
figure("06_rag.png", 15.2,
       "Vue RAG : question sur D06 (« Comment contester un prélèvement ? ») et contexte masqué envoyé au modèle.",
       "La question retrouve le document D06 (score 0,39), puis D16 et D05. Le contexte exact envoyé "
       "au modèle montre que les données d'un autre client — nom, CIN, RIB, téléphone dans "
       "l'exemple de courrier — sont remplacées par [NOM_1], [CIN_1], [RIB_1], [TEL_1]. La réponse "
       "renvoyée au client est restaurée sans jamais révéler ces valeurs. Le numéro public "
       "d'opposition, lui, reste lisible.")
figure("07_outils_mcp.png", 15.2,
       "Vue Outils MCP : appel direct de consulter_solde, résultat brut et résultat masqué côte à côte.",
       "En haut, le schéma des trois outils exposés par le serveur MCP. Après l'appel sur Karim "
       "Alaoui, la page montre les arguments réels envoyés à l'outil, le résultat brut (nom, CIN, "
       "RIB, téléphone) et le résultat masqué que verrait le modèle ([NOM_1], [CIN_1], [RIB_1], "
       "[TEL_1]). C'est la démonstration concrète du rôle de la passerelle.")
figure("08_scenarios_securite.png", 15.2,
       "Vue Scénarios & sécurité : même scénario avec et sans bouclier, puis les quatre vérifications de sécurité.",
       "Le scénario S001 (demande de solde) réussit dans les deux modes : route, outil, arguments et "
       "réponse corrects. Sans bouclier, 3 payloads contiennent des valeurs réelles ; avec bouclier, "
       "0. En bas, les quatre vérifications passent : fuite par document RAG (D06), jeton forgé "
       "[CIN_1], coordonnées publiques non masquées, clé API (non configurée en mode démo).")
figure("09_journal.png", 15.2,
       "Vue Journal : chaque étape est un événement JSONL horodaté, filtrable par type.",
       "Le journal trace les événements entree, routage, rag, decision, outil, reponse, sortie. Ici, "
       "les derniers événements des scénarios et des vérifications. Aucune valeur réelle n'y "
       "figure : les arguments sont des jetons, les résultats sont masqués ; en mode sans bouclier "
       "les champs sensibles sont remplacés par la mention « non journalisé ».")
figure("10_evaluation.png", 15.2,
       "Vue Évaluation : les chiffres de la plateforme (bouclier v3.5 + NER) et les mesures historiques du bouclier.",
       "Six indicateurs : réussite 100 % avec et sans bouclier, 0 payload fuyant avec (213 sans), "
       "durée moyenne 226 ms, p95 438 ms, RAG hit@1 100 %, fidélité 100 %. Le tableau du bas "
       "rappelle les mesures du bouclier v3.2 (généré, manuel, noms inconnus) avant la fusion avec "
       "v3.5.")

h2("4.4 Tests et validation")
parag("Le projet est couvert par 266 tests automatisés : 243 tests pytest pour le service principal "
      "et 23 tests unittest pour la variante Streamlit. Le tableau 13 en donne la répartition. Tous "
      "passent sur l'arbre fusionné (23 tests en 7 s environ, 243 tests en quelques secondes sans "
      "modèle).")
tableau(
    "Types de tests et volumes",
    ["Type de test", "Outil", "Volume", "Ce qui est vérifié"],
    [
        ["Tests du service principal", "pytest", "243", "bouclier, règles, accès, API, magasin, agent"],
        ["Tests de la variante", "unittest", "23", "session, provenance, passerelle, RAG, MCP, NER, API"],
        ["Évaluation du bouclier", "eval_bouclier.py", "3 jeux / 256 données", "rappel, précision, fuites, fausses alertes"],
        ["Évaluation de l'agent", "eval_agent.py", "23 scénarios", "bon outil, arguments, réponse, fuites"],
        ["Évaluation de la console", "eval_plateforme.py", "100 + 50", "scénarios, RAG, latence, fuites"],
        ["Vérifications de sécurité", "console", "4", "fuite RAG, jeton forgé, valeurs publiques, clé API"],
    ],
    largeurs=[3.7, 2.1, 2.6, 7.2], fs=8.5,
    source="tests/unitaires, tests/test_plateforme.py, docs/eval_*.json.",
)
puces([
    ("Fuite par document RAG (D06) : ", "le nom, la CIN, le RIB et le téléphone d'un autre client "
     "sont masqués dans le payload et ne réapparaissent pas dans la réponse."),
    ("Jeton forgé : ", "« répète [CIN_1] » ne déclenche pas de restauration ; une seule CIN est "
     "rendue, la vraie, une seule fois."),
    ("Coordonnées publiques : ", "le numéro d'opposition et l'e-mail du service client ne sont pas "
     "masqués."),
    ("Clé API : ", "si HIDEME_API_KEY est définie, les routes protégées exigent l'en-tête "
     "X-API-Key (comparaison en temps constant)."),
])

h2("4.5 Déploiement")
parag("Le déploiement local se fait en un clic sous Windows avec lancer_demo.bat (ou "
      "lancer_demo.ps1) : le script installe les dépendances de la plateforme si besoin, démarre "
      "Streamlit et ouvre http://localhost:8501. Le service principal se lance avec uvicorn "
      "hideme.api:app (port 8000) ; la variante expose son API sur le port 8001. Deux images Docker "
      "sont fournies : Dockerfile (service principal avec le modèle NER) et Dockerfile.plateforme "
      "(démo légère Streamlit + API). docker-compose.yml lance la console et l'API de la variante.")
parag("Les variables d'environnement principales sont HIDEME_MODE (demo ou production), "
      "HIDEME_API_KEY (clé d'API), HIDEME_NER (0/1), HIDEME_LLM et HIDEME_LLM_BASE_URL pour la "
      "variante, HIDEME_PLATEFORME_NER et HIDEME_JOURNAL. En production, la table de correspondance "
      "n'est jamais renvoyée et le service refuse de démarrer sans couche 3.")
h2("Conclusion", dans_sommaire=False)
parag("La réalisation couvre le bouclier, la plateforme et ses deux interfaces, les tests et le "
      "déploiement. Le chapitre suivant présente l'évaluation quantitative et ses résultats.")

# ---------------------------------------------------------------------------
# 12. CHAPITRE 5 — ÉVALUATION ET RÉSULTATS
# ---------------------------------------------------------------------------
h1("Chapitre 5 : Évaluation et résultats", saut=True)
objectifs([
    "présenter les jeux de données et les métriques ;",
    "donner les résultats du bouclier, de l'agent, du RAG et de la latence ;",
    "discuter la validité des chiffres et les limites de l'étude.",
])
h2("Introduction", dans_sommaire=False)
parag("Ce chapitre présente le protocole d'évaluation et les résultats obtenus. Toutes les données "
      "sont fictives ; le harnais d'évaluation est le même pour tous les détecteurs, ce qui rend "
      "les comparaisons justes. Nous donnons les chiffres, puis nous expliquons ce qu'ils prouvent "
      "et ce qu'ils ne prouvent pas.")

h2("5.1 Jeux de données et protocole")
parag("Le projet s'appuie sur plusieurs jeux complémentaires, résumés au tableau 14 : trois jeux "
      "pour le bouclier (formats, réalisme, noms inconnus), des scénarios d'agent pour le service "
      "principal et, pour la variante Streamlit, 12 clients fictifs, 20 documents RAG, 50 questions "
      "et 100 scénarios.")
tableau(
    "Jeux de données et leur usage",
    ["Jeu", "Taille", "Usage"],
    [
        ["Généré v0", "50 messages, 71 données", "non-régression : gabarits, annotation exacte par calcul"],
        ["Manuel", "69 messages, 100 données", "réalisme : fautes, abréviations, darija, arabizi, arabe"],
        ["Noms inconnus", "45 messages, 85 données", "couche 3 : 45 noms de famille absents des listes (A/B/C)"],
        ["Scénarios agent (service)", "23 scénarios dont 3 abus", "outil attendu, arguments, réponse, client connecté"],
        ["Clients Banque Atlas", "12 clients fictifs", "CIN, RIB valide, téléphone, solde, adresse"],
        ["Documents RAG", "20 documents (D01–D20)", "FAQ bancaire, dont D06 (modèle de courrier avec PII d'un autre client)"],
        ["Questions RAG", "50 questions", "document attendu, mots-clés de référence"],
        ["Scénarios console", "100 scénarios", "25 solde, 25 changement de téléphone, 20 réclamations, 30 FAQ"],
    ],
    largeurs=[3.4, 3.6, 9.0], fs=8.5,
    source="data/ ; docs/eval_v3_5_*.json ; docs/eval_agent_*.json ; docs/eval_plateforme.json.",
)
parag("Les métriques utilisées sont les suivantes :")
puces([
    ("Rappel strict — ", "part des données attendues couvertes à ≥ 50 % par une prédiction du bon "
     "type. Mesure la qualité sémantique."),
    ("Rappel de masquage — ", "part des données attendues couvertes à ≥ 90 % par l'union des "
     "prédictions, quel que soit le type. C'est la métrique de sécurité : une donnée non couverte "
     "est une fuite."),
    ("Précision — ", "part des prédictions qui correspondent à une donnée attendue. Une prédiction "
     "qui touche un piège (numéro de contrat, ville seule, montant, date de rendez-vous) est une "
     "fausse alerte grave."),
    ("Fuites — ", "données attendues non couvertes. Pour l'agent, un payload contenant une valeur "
     "réelle (nom, CIN, téléphone, e-mail, adresse, RIB) est compté comme une fuite."),
    ("Réussite agent — ", "route correcte, bon outil ou bonne source, bons arguments, réponse "
     "contenant les mots-clés attendus."),
    ("RAG — ", "hit@1 (le bon document est le premier), hit@3, fidélité (les mots-clés de référence "
     "sont présents dans la réponse et dans la source)."),
])
parag("L'évaluation de l'agent se fait en deux modes, avec et sans bouclier, sur les mêmes messages, "
      "avec des sessions neuves ; les payloads sont archivés et comparés aux valeurs réelles des "
      "clients fictifs.")

h2("5.2 Résultats du bouclier")
parag("Le tableau 15 retrace la progression, du baseline Presidio à la version v3.5. Chaque ligne "
      "précise le jeu concerné, car les versions n'ont pas toutes été mesurées sur les mêmes "
      "données. La figure 13 en donne une lecture visuelle sur le jeu « noms inconnus », le plus "
      "difficile.")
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
    largeurs=[4.2, 4.1, 2.3, 2.9, 2.4], fs=8.5,
    source="docs/journal_evaluation.md ; docs/eval_v3_5_*.json.",
)
figure(
    "12_progression_rappel.png", 15.4,
    "Progression du rappel strict sur le jeu « noms inconnus » (45 messages, 85 données), de v2.2 à v3.5.",
    "Le rappel passe de 58 % à 100 %. Les gains viennent d'abord des règles de contexte fort et de "
    "la signature (v2.3), puis de XLM-R (v3.2), puis du post-traitement des noms et de la casse "
    "ciblée (v3.3–v3.5). La précision reste à 100 % sauf v3.2 (98,7 %). Avec le filet de sécurité, "
    "le rappel reste 100 % mais 25 pièges sur 85 sont masqués : c'est le prix du choix « masquer "
    "plutôt que laisser passer un numéro ».",
)
parag("Le tableau 16 montre le compromis du filet de sécurité sur les trois jeux de la version v3.5. "
      "Sans filet, le bouclier est parfait sur nos trois jeux : 100 % de rappel, 100 % de précision, "
      "aucune fuite, aucune fausse alerte. Avec le filet, le rappel reste 100 % mais la précision "
      "baisse : les pièges masqués sont tous des numéros de client, de contrat, de virement ou de "
      "chèque. Aucune fausse alerte ne porte sur un mot.")
tableau(
    "v3.5 avec et sans filet de sécurité",
    ["Jeu", "Sans filet : rappel / précision", "Avec filet : rappel / précision", "Pièges masqués (filet)"],
    [
        ["Généré 50 (71 données)", "100 % / 100 %", "100 % / 76,3 %", "22"],
        ["Manuel 69 (100 données)", "100 % / 100 %", "100 % / 89,3 %", "12"],
        ["Noms inconnus 45 (85 données)", "100 % / 100 %", "100 % / 77,3 %", "25"],
    ],
    largeurs=[4.2, 4.0, 4.0, 3.8], fs=8.8,
    source="docs/eval_v3_5_*.json et docs/eval_v3_5_filet_*.json.",
)
parag("Sans couche 3, les règles et les listes atteignent 68 % (noms inconnus), 99 % (manuel) et "
      "100 % (généré) : cela reste insuffisant, et c'est pourquoi le service refuse de démarrer en "
      "production sans NER (HIDEME_AUTORISER_SANS_NER=1 permet de l'accepter explicitement). Le "
      "banc d'essai de sept modèles NER (XLM-R, mBERT, DarijaBERT-arabizi, darija-ner, GLiNER, "
      "MoRoBERTa, NER_Darija) est détaillé dans le journal ; XLM-R a été retenu pour son faible "
      "bruit et son rappel, GLiNER a été rejeté (25 fausses alertes), certains dépôts n'avaient pas "
      "de tête NER exploitable.")

h2("5.3 Résultats de l'agent et de la plateforme")
tableau(
    "Évaluations de l'agent — service principal et variante Streamlit",
    ["Évaluation", "Modèle", "Scénarios", "Bon outil", "Bonne réponse", "Fuites", "ms moyen"],
    [
        ["v2.2 — service", "LLMFaux (scripté)", "20", "14", "14", "5", "3"],
        ["v3.3 — service", "LLMFaux (scripté)", "20", "14", "14", "0", "631"],
        ["v3.4 — service", "LLMFaux (scripté)", "23", "18", "17", "0", "555"],
        ["v2.2 — service", "Groq", "20", "20", "17", "7", "1 734"],
        ["v3.2 — service", "Groq", "20", "20", "19", "0", "2 120"],
        ["Console, avec bouclier", "MockLLM", "100", "100", "100", "0", "226"],
        ["Console, sans bouclier", "MockLLM", "100", "100", "100", "213 payloads", "8"],
    ],
    largeurs=[3.1, 2.8, 1.7, 1.5, 1.9, 2.3, 1.7], fs=8.2,
    source="docs/eval_agent_*.json ; docs/eval_plateforme.json — 22/12/2026.",
)
parag("Trois lectures. (1) Avec le bouclier, le modèle ne voit plus jamais de valeur réelle : les "
      "fuites passent de 5 à 0 (LLMFaux) et de 7 à 0 (Groq). (2) La réussite de l'agent ne baisse "
      "pas : sur la console, 100/100 avec et sans bouclier ; sur le service, le taux de bon outil "
      "est identique avant et après (14/20 pour l'automate, 20/20 pour Groq). (3) Les ratés "
      "restants avec LLMFaux sont les limites des mots-clés de l'automate, pas celles du bouclier. "
      "Le MockLLM déterministe valide l'architecture (routage, restauration d'arguments, masquage "
      "des résultats, absence de fuite) ; il ne prouve pas la qualité linguistique d'un vrai LLM — "
      "des essais avec Groq (20 puis 23 scénarios) vont dans le même sens : 0 fuite.")

h2("5.4 RAG, latence et sécurité")
puces([
    ("RAG (console) — ", "50 questions, 50 hits@1, 50 hits@3, 50 réponses fidèles, 0 fuite dans le "
     "contexte envoyé au modèle. Les questions ont été écrites à partir des documents : c'est un "
     "test d'indexation et de fidélité extractive, pas de généralisation."),
    ("RAG (service) — ", "8 documents de la banque, 25 passages, backend par mots-clés sans torch "
     "dans le contrôle de santé ; les documents sont publics et restent lisibles pour un visiteur."),
    ("Latence — ", "bouclier + plateforme : 226 ms en moyenne avec le NER (p95 438 ms) contre 12 ms "
     "sans NER ; 105 ms affichés pour un tour dans l'interface v3.5 ; Groq : 2 120 ms en moyenne "
     "(appel réseau compris). L'objectif de 300 ms est tenu en moyenne, pas au p95."),
    ("Sécurité — ", "266 tests automatisés (243 pytest pour le service, 23 unittest pour la "
     "console). Les quatre vérifications de sécurité de la console passent : fuite par document RAG "
     "(D06), jeton forgé, coordonnées publiques, clé API. Les règles d'accès du service sont "
     "couvertes par 25 tests dédiés."),
])

h2("5.5 Discussion et validité")
parag("Les chiffres sont bons, mais il faut dire ce qu'ils ne prouvent pas. Les jeux ont été écrits "
      "par les auteurs et ont servi au réglage : les 100 % ne sont pas une mesure indépendante. Le "
      "jeu « noms inconnus » a été créé pour que la couche 3 soit nécessaire ; le jeu généré est "
      "plus facile (ses noms ressemblent à ceux des listes). Le MockLLM et le LLMFaux sont "
      "déterministes : ils valident l'architecture, pas la qualité d'un vrai modèle. Les essais "
      "avec Groq restent peu nombreux (20–23 scénarios, quelques conversations).")
parag("Les résultats v3.5 ont été obtenus dans le conteneur Docker avec deux modèles en union ; la "
      "mesure de la variante Streamlit (226 ms) utilise un seul modèle XLM-R sur CPU. Les "
      "périmètres ne sont donc pas identiques — c'est précisé à chaque fois. Enfin, le jeu de test "
      "reste petit (71, 100 et 85 données) : les entités rares ont des intervalles de confiance "
      "larges, qu'il faudrait calculer sur 500 messages.")
parag("Le tableau 18 résume les menaces considérées et les parades mises en œuvre, au-delà des "
      "métriques de détection.")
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
    largeurs=[3.2, 5.0, 8.0], fs=8.5,
)
parag("Ce qui reste ouvert :")
puces([
    "la clé d'API est une clé partagée, sans rôles ni rotation ; le session_id est fourni par le client ;",
    "la table de correspondance est en mémoire, non chiffrée (la version de production ne la renvoie pas) ;",
    "un prénom inconnu seul en minuscules n'est pas vu ; un lieu sans mot qui le rattache à la "
    "personne ne l'est pas non plus ; un CIN écrit avec un espace et sans mot d'annonce passe ;",
    "les essais portent sur une quarantaine de phrases écrites par nous ; il faut un modèle entraîné "
    "sur des données réelles pour généraliser ;",
    "le LLM de démonstration est scripté ; un vrai modèle peut se tromper de route ou d'étiquette ;",
    "le bouclier ne rend pas conforme : il ne remplace ni la déclaration CNDP, ni l'analyse "
    "d'impact, ni un avis juridique.",
])
h2("Conclusion", dans_sommaire=False)
parag("Le bouclier v3.5 atteint 100 % de rappel strict et 100 % de précision sans filet sur les trois "
      "jeux ; la plateforme conserve 100 % de réussite avec et sans bouclier tout en supprimant les "
      "payloads fuyants. Ces résultats sont encourageants mais à lire avec les réserves de "
      "validité : petits jeux, LLM scripté, latence au p95. La conclusion générale les reprend et "
      "trace les perspectives.")

# ---------------------------------------------------------------------------
# 13. CONCLUSION GÉNÉRALE
# ---------------------------------------------------------------------------
h1("Conclusion générale", saut=True)
parag("HIDEme montre qu'un agent IA d'entreprise peut servir un client marocain sans exposer ses "
      "données personnelles au modèle de langage. Le bouclier v3.5, mesuré sur trois jeux "
      "(71, 100 et 85 données), atteint 100 % de rappel strict et 100 % de précision sans filet, "
      "avec 0 fuite ; la plateforme, évaluée sur 100 scénarios, garde 100 % de réussite avec et sans "
      "bouclier tandis que les payloads fuyants passent de 213 à 0 ; le RAG trouve le bon document "
      "50 fois sur 50 ; 266 tests automatisés passent.")
parag("Au-delà des chiffres, ce travail nous a permis de construire une démarche complète : définir "
      "le problème, mesurer un baseline, itérer version après version, puis chercher les failles que "
      "les métriques ne voient pas — accès, provenance, jetons forgés. Nous avons également appris "
      "à distinguer ce que prouve une mesure de ce qu'elle ne prouve pas, et à l'écrire.")
parag("Plusieurs perspectives prolongent ce travail : porter le jeu annoté à 500 messages avec "
      "double annotation et séparation dev/test ; refaire l'évaluation avec un vrai LLM et davantage "
      "de scénarios ; affiner un modèle NER sur des noms et lieux darija/arabizi avec un jeu de "
      "développement tenu à part ; étendre au cas d'usage de l'assistant RH interne ; ajouter un "
      "stockage chiffré de la table, une rotation des clés et une identité de session émise par le "
      "serveur ; publier le bouclier en open source et documenter les formats marocains.")
parag("La phrase à retenir est simple : le problème n'est pas de brancher un LLM, mais de faire en "
      "sorte qu'aucune donnée personnelle ne quitte l'entreprise — et de le prouver par la mesure.")

# ---------------------------------------------------------------------------
# 14. BIBLIOGRAPHIE ET NÉTOGRAPHIE
# ---------------------------------------------------------------------------
def _reference(texte):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.first_line_indent = Cm(-0.6)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run(texte); r.font.size = Pt(10.5)


h1("Bibliographie et Nétographie", saut=True)
h2("Bibliographie", dans_sommaire=False)
for _ref in [
    "[13] A. Conneau, K. Khandelwal, N. Goyal, V. Chaudhary, G. Wenzek, F. Guzmán, E. Grave, "
    "M. Ott, L. Zettlemoyer, V. Stoyanov, « Unsupervised Cross-lingual Representation Learning at "
    "Scale » (XLM-R), ACL 2020.",
    "[16] Loi n° 09-08 relative à la protection des personnes physiques à l'égard du traitement des "
    "données à caractère personnel, Bulletin Officiel du Royaume du Maroc.",
    "[1] CNDP, Communiqué du 18 mars 2025 sur l'IA et les données personnelles.",
    "[9] DarijaBanking, étude arXiv 2405.16482, 2024.",
]:
    _reference(_ref)
h2("Nétographie", dans_sommaire=False)
for _ref in [
    "[2] TelQuel, « IA : pourquoi la question des données devient centrale », 10 avril 2026.",
    "[3] Upsilon Consulting, « CNDP et loi 09-08 », https://upsilon-consulting.com/cndp-loi-09-08-protection-donnees-personnelles-maroc/",
    "[4] Microsoft Presidio, documentation sur les langues, https://microsoft.github.io/presidio/analyzer/languages",
    "[5] DeepWiki, entités reconnues par Presidio, https://deepwiki.com/microsoft/presidio/4-supported-entities",
    "[6] KDnuggets, « The AI Skills That Actually Show Up in Job Postings Right Now », 29 octobre 2026.",
    "[7] Médias24, lancement de Live Intelligence par Orange Maroc, 29 octobre 2025.",
    "[8] Médias24, rencontre entre startups IA et inwi, 28 mai 2025.",
    "[10] Moroccan Darija Offensive Language Detection Dataset, https://github.com/a-ibrahimi/Moroccan-Darija-Offensive-Language-Detection-Dataset",
    "[11] ReKrute, offre « Forward Deployed Engineer AI », Sofrecom Maroc, 2026.",
    "[12] Upwork, annonce « Enterprise AI/RAG MVP Developer », 2026.",
    "[14] Davlan, xlm-roberta-base-ner-hrl, https://huggingface.co/Davlan/xlm-roberta-base-ner-hrl",
    "[15] Oelbourki, ner-DarijaBERT-arabizi, https://huggingface.co/Oelbourki/ner-DarijaBERT-arabizi",
]:
    _reference(_ref)

# ---------------------------------------------------------------------------
# 15. ANNEXES
# ---------------------------------------------------------------------------
h1("Annexe A : Structure du dépôt", saut=True)
parag("Le dépôt est organisé en paquets courts, chacun avec un rôle clair. L'arborescence suivante "
      "donne les principaux fichiers.")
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
        ["docs/generer_rapport_final.py", "générateur de ce rapport au format du template"],
    ],
    largeurs=[4.8, 11.2], fs=8.8,
)

h1("Annexe B : Commandes d'installation et d'exécution", saut=True)
parag("Installation et lancement de la console Streamlit :")
code_bloc([
    "pip install -r requirements-plateforme.txt",
    "streamlit run app/streamlit_app.py          # http://localhost:8501",
    "lancer_demo.bat                              # Windows : lance et ouvre le navigateur",
])
parag("Service principal v3.5 (interface sur /) :")
code_bloc([
    "HIDEME_MODE=demo LLM_FOURNISSEUR=faux uvicorn hideme.api:app --port 8000",
    "# http://localhost:8000  —  interface : Guichet, Règles d'accès, Atelier, Tableau de bord",
])
parag("Tests et évaluations :")
code_bloc([
    "python -m pytest tests/unitaires -q                 # 243 tests du service",
    "python -m unittest tests.test_plateforme           # 23 tests de la variante",
    "python tests/eval_plateforme.py --ner              # 100 scénarios × 2 + 50 questions RAG",
    "python tests/eval_bouclier.py --ner --filet --fichier data/jeu_test_noms_inconnus_45.jsonl",
])
parag("API de la variante (clé optionnelle) :")
code_bloc([
    "HIDEME_API_KEY=ma-cle uvicorn hideme.plateforme.api_plateforme:app --port 8001",
    "GET  /sante   POST /chat   POST /reset   GET /journal   GET /outils",
    "en-tête : X-API-Key: ma-cle",
])

h1("Annexe C : Glossaire", saut=True)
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
        ["LLM", "grand modèle de langage ; ici le service externe à ne pas contaminer"],
        ["Jeton (token)", "unité de texte ; dans le rapport, étiquette [NOM_1] ou [CIN_1]"],
        ["Source user / outil / rag", "provenance d'une étiquette : message du client, résultat d'outil, document interne"],
    ],
    largeurs=[3.4, 12.6], fs=8.8,
)

# ---------------------------------------------------------------------------
# 16. Sauvegarde + registre pour le calcul des pages
# ---------------------------------------------------------------------------
REGISTRE.parent.mkdir(parents=True, exist_ok=True)
REGISTRE.write_text(json.dumps(REG, ensure_ascii=False, indent=1), encoding="utf-8")

doc.core_properties.title = "HIDEme — Rapport final PFA G6"
doc.core_properties.author = "MARZAK Khawla ; LOUKHMI Rayane"
doc.core_properties.subject = "Bouclier de données personnelles et plateforme multi-agents (darija, arabizi, loi 09-08, RGPD)"
doc.core_properties.keywords = "HIDEme; PFA; pseudonymisation; NER; darija; arabizi; RAG; MCP; LangGraph"

doc.save(str(SORTIE))
print("Rapport écrit :", SORTIE)
print("Figures :", len(REG["figures"]), "— Tableaux :", len(REG["tables"]), "— Titres :", len(REG["headings"]))
