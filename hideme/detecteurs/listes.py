"""
Bouclier HIDEme — couche 2 : les listes (noms, prénoms, villes, quartiers).

Cette couche traite deux types à format libre :
    NOM      : prénom + nom, ou prénom seul avec un mot de contexte, ou titre + nom.
    ADRESSE  : un mot d'adresse (rue, zanqa, derb, hay, résidence...) suivi d'une ville
               ou d'un quartier connus ; ou un quartier connu suivi d'une ville connue.

Les listes ci-dessous sont des prénoms, noms et lieux COURANTS au Maroc, avec leurs
variantes d'écriture (latin, arabizi, arabe). Ce ne sont pas des personnes réelles.

Limites connues (à écrire dans le rapport) :
- un nom absent des listes n'est pas trouvé : c'est le rôle de la couche 3 (modèle NER) ;
- les rues portent souvent des noms de personnes ("Yacoub El Mansour") : on détecte
  l'adresse AVANT les noms pour éviter la confusion ;
- une ville seule n'est jamais masquée ("je suis à Casablanca" n'identifie personne).

API :
    detecter(texte, reserve=None) -> [ {"debut", "fin", "type", "valeur"} ... ]
    `reserve` = zones déjà prises par la couche 1 (liste de (debut, fin)).
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# 1. Listes
# ---------------------------------------------------------------------------

PRENOMS = """
mohamed mohammed mohammad mo7amed m7amed simo ahmed a7med youssef yousef karim krim omar 3omar
amine mehdi hamza 7amza anas anass ayoub yassine yacine yassin rachid said sa3id hassan 7assan
hicham 7icham khalid 5alid abdellah 3abdellah abdallah abdelilah abderrahim abderrahman abdelkader
abdelaziz abdessamad abdelghani abdelhak abdelmajid abdelatif mustapha mostafa driss idriss ismail
ilyas adam bilal zakaria zakariae soufiane sofiane soufian othmane oussama taha reda rida nabil
tarik tariq jamal jalal hamid 7amid kamal badr walid imad 3imad ali 3ali mounir samir nizar aziz
3aziz brahim ibrahim ayman aymane achraf marouane marwan salah saad younes younesse noureddine
nourdine lahcen houssine mourad jaouad fouad adil 3adil adel hakim khalil chafik taoufik tawfik
rayane rayan ismael yahya yahia abdou hamdi zouhair zouheir
fatima fatna khadija 5adija aicha 3aicha salma nadia zineb zaineb imane iman soukaina soukayna
hajar 7ajar hager meryem meriem maryam mariam siham sihame sara sarah samira samia laila leila
latifa najat najwa nawal nezha ghizlane ghita ikram hind 7ind hanane 7anane hanan houda 7ouda hoda
kawtar kaoutar kenza lamia loubna malika mina amina amal asmae asma chaimae chaima dounia douaa
hiba ines ibtissam btissam ilham jihane karima khaoula khawla 5awla lina maha manal nour noura
oumaima rania rim rime safae safa sanae sana souad wafae wafaa widad yasmine yassmine zahra zohra
zhour imen hasnae hasna fadwa fadoua sabrina salwa salima rajae rajaa
""".split()

PRENOMS_COMPOSES = ["fatima zahra", "fatima-zahra", "fatima ezzahra", "fatima ezahra", "fati zahra",
                    "abd allah", "abd el ilah", "abd rahim", "mohamed amine", "mohamed ali",
                    "mohamed reda", "mohamed amin"]

PRENOMS_AR = """
محمد احمد يوسف كريم عمر امين مهدي حمزة انس ايوب ياسين رشيد سعيد حسن هشام خالد مصطفى ادريس
اسماعيل الياس ادم بلال زكرياء سفيان عثمان اسامة طه رضا نبيل طارق جمال حميد كمال بدر وليد عماد
علي منير سمير عزيز ابراهيم ايمن اشرف مروان صلاح سعد يونس عادل فؤاد مراد جواد ريان
فاطمة خديجة عائشة سلمى نادية زينب ايمان سكينة هاجر مريم سهام سارة سميرة ليلى لطيفة نجاة نوال
غزلان غيثة اكرام هند حنان هدى كوثر كنزة لمياء لبنى مليكة امينة امال اسماء شيماء دنيا دعاء هبة
ابتسام الهام كريمة خولة لينا منال نور نورة اميمة رانيا ريم صفاء سناء سعاد وفاء وداد ياسمين زهرة
""".split()
PRENOMS_COMPOSES_AR = ["فاطمة الزهراء", "عبد الله", "عبد الرحيم", "عبد الرحمن", "عبد القادر",
                       "عبد العزيز", "عبد الصمد", "عبد الغني", "محمد امين", "محمد علي"]

NOMS = """
alaoui 3alaoui bennani benani idrissi tazi berrada amrani 3amrani chraibi ouazzani benjelloun fassi
mansouri lahlou la7lou kettani bouazza bou3azza saidi sa3idi hajji 7ajji zerouali naciri khattabi
alami benkirane bensaid cherkaoui ghazi filali hassani hilali jaidi kabbaj lamrani lazrak mekouar
mernissi nejjar sebti sefrioui skalli tahiri zniber bouzidi bakkali ziani benomar benali boutaleb
daoudi harti haddad hamdaoui jebli kadiri mahdaoui nasri rachidi raji rami tahri touzani yaakoubi
belhaj bel7aj belkadi bouhlal bourkadi drissi errachidi essaadi ezzahiri fadil fikri guessous
jabri lahrichi loukili maaroufi ma3roufi malki mouhib moussaoui mrabet nassiri ouali oudghiri
rahmani rhazi sadik salhi serghini slaoui tabit tounsi zahidi zahraoui zekri zouine benhima
bennis benslimane bouchta boukhari bouhadi chakir chahid chaoui dahbi mouden fahmi
gharbi hajjaj hammoudi jouahri karimi lakhdar lemsaadi mahfoud majdoubi marzouki mesbahi naji
ouahbi ouardi rabbah rifai sabri sahraoui sekkat siraj talbi tber yousfi zaki zemmouri
ahmed ali omar said lahcen youssef
""".split()
# Les noms composés (deux mots) sont listés à part pour que "ait ahmed" soit lu d'un bloc.
NOMS_COMPOSES = ["ait ahmed", "ait a7med", "ait ali", "ait 3ali", "ait lahcen", "ait omar", "ait said",
                 "ben ahmed", "ben youssef", "ben omar", "ould ali", "el mouden",
                 "el idrissi", "l idrissi", "el mansouri", "el khattabi", "el amrani", "el alami",
                 "el fassi", "el filali", "el ghazi", "el harti", "el kadiri", "el bakkali",
                 "el yaakoubi", "el hassani", "el hilali", "el mahdaoui", "el malki", "el ouali",
                 "el ouardi", "el yousfi", "el fadil", "el gharbi", "el haddad", "el hamdaoui"]
PARTICULES = {"el", "al", "l", "ait", "ben", "bent", "ould", "bou", "abou", "ibn", "ould"}

NOMS_AR = """
العلوي بناني التازي الادريسي الشرايبي الوزاني برادة العمراني بنجلون الفاسي المنصوري لحلو الكتاني
بوعزة السعيدي حجي زروالي الناصري الخطابي العلمي الشرقاوي الفيلالي الحسني الهلالي القباج المرنيسي
الصفريوي السقلي الطاهري بوزيدي البقالي الزياني بنعمر بنعلي الحداد القادري بلحاج بنكيران بنسعيد
الغازي الجعيدي العمراني لزرق مكوار النجار السبتي زنيبر الدرقاوي الراجي الرامي التهامي التوزاني
اليعقوبي بلقاضي بوهلال الدريسي الراشدي السعدي الزهيري فاضل فكري كسوس الجابري لحريشي اللوكيلي
المعروفي المالكي الموساوي المرابط النصيري الوالي الودغيري الرحماني الغازي صادق الصالحي السرغيني
السلاوي ثابت التونسي الزاهدي الزهراوي الزكري بنهيمة بنيس بنسليمان بوشتى البخاري بوهادي شاكر
شهيد الشاوي الذهبي المودن فهمي الغربي حجاج حمودي الجوهري كريمي لخضر لمسعدي محفوظ المجدوبي
المرزوقي المصباحي ناجي الوهبي الوردي رباح الرفاعي صبري الصحراوي السقاط سراج الطالبي التبر اليوسفي
الزكي الزموري
""".split()
NOMS_COMPOSES_AR = ["ايت احمد", "ايت علي", "ايت لحسن", "ايت عمر", "ايت سعيد", "بن احمد", "بن يوسف",
                    "بن عمر", "ولد علي", "ايت بوعزة"]

TITRES = {"m", "mr", "mme", "mlle", "monsieur", "madame", "mademoiselle", "si", "lalla", "lala",
          "sidi", "dr", "docteur", "pr", "السيد", "السيدة", "الانسة", "سي", "لالة"}
CONTEXTE_PRENOM_SEUL = ["smit", "smiy", "ana ", "je m'appelle", "je m appelle", "moi c'est", "moi c est",
                        "اسمي", "سميتي", "انا ", "أنا ", "prénom", "prenom", "nom", "signé", "cordialement",
                        "donnees", "données", "client", "titulaire", "الاسم"]
# Mots qui ne sont jamais un nom de famille (pour ne pas les coller à un prénom).
MOTS_OUTILS = set("""w o ou et de du la le les l un une des mon ma mes ton ta tes son sa ses
dyal dyali dyalo dyalha dyalkom dyalna li had hadi hada hadik hadak f fi fl b bl l m3a 3la 3nd 3ndi
bghit bghit bgha bghina kayn kaynа makaynch ma mazal wach chno chnu chhal ch7al 3afak 3afakom svp
cin rib tel tele num nmra numero numéro rqm carte compte iban mail email adresse adress ana nta nti
hna howa hiya homa je tu il elle on nous vous ils et est a à au aux pour par sur avec sans que qui
rah ra rani raha ghadi ghir bzaf daba lbare7 lbar7 lyoum ghda salam bonjour bonsoir merci svp
sakna saken sakn mzyoud mzyouda khoya khouti khti wldi bnti bba mama""".split())


VILLES = """
casablanca casa kazablanka الدار البيضاء الدارالبيضاء كازا كازابلانكا
rabat rbat الرباط
tanger tanja tangier طنجة
marrakech marrakesh kech مراكش
fes fès fez fas فاس
agadir اكادير أكادير
sale salé sla سلا
kenitra kénitra qnitra القنيطرة
oujda wajda وجدة
tetouan tétouan titwan تطوان
meknes meknès مكناس
el jadida jdida الجديدة
mohammedia mohammadia المحمدية
beni mellal بني ملال
nador الناظور
khouribga خريبكة
safi اسفي آسفي
settat سطات
berrechid برشيد
khemisset الخميسات
taza تازة
essaouira الصويرة
larache العرائش
ksar el kebir القصر الكبير
guelmim كلميم
errachidia الرشيدية
ouarzazate ورزازات
laayoune العيون
dakhla الداخلة
al hoceima الحسيمة
taroudant تارودانت
tiznit تزنيت
temara تمارة
bouskoura بوسكورة
dar bouazza دار بوعزة
ben guerir بن جرير
youssoufia اليوسفية
sidi slimane سيدي سليمان
sidi kacem سيدي قاسم
chefchaouen شفشاون
ifrane إفران افران
berkane بركان
nouaceur النواصر
mediouna مديونة
skhirat الصخيرات
bouznika بوزنيقة
benslimane بن سليمان
azilal أزيلال ازيلال
fquih ben salah الفقيه بن صالح
""".strip().split("\n")

QUARTIERS = """
maarif maârif المعاريف
agdal اكدال أكدال
gueliz guéliz كليز
hay riad حي الرياض
hay salam حي السلام
derb sultan درب السلطان
ain sebaa aïn sebaâ عين السبع
hay mohammadi الحي المحمدي
sidi bernoussi bernoussi سيدي البرنوصي
hay hassani الحي الحسني
oulfa hay el oulfa الالفة الألفة
bourgogne بوركون
yacoub el mansour يعقوب المنصور
malabata مالاباطا
anfa انفا أنفا
racine راسين
gauthier غوتييه
palmier بالمييه
belvedere belvédère بلفدير
roches noires روش نوار
ain chock aïn chock عين الشق
ain diab عين الذياب
sidi maarouf سيدي معروف
californie كاليفورنيا
oasis الواحة
hay el fath حي الفتح
hay nahda hay ennahda حي النهضة
souissi السويسي
hassan حسان
ocean océan l'océan المحيط
akkari العكاري
takadoum التقدم
massira hay massira hay al massira المسيرة حي المسيرة
daoudiate الداوديات
sidi youssef ben ali سيدي يوسف بن علي
mhamid m'hamid المحاميد
medina médina ancienne medina ancienne médina المدينة القديمة
hivernage هيفرناج
targa تاركة
marshan مرشان
mesnana مسنانة
beni makada بني مكادة
charf الشرف
zouagha زواغة
saiss سايس
narjiss النرجس
bensouda بنسودة
ville nouvelle المدينة الجديدة
talborjt تالبرجت
dakhla الداخلة
bensergao بنسركاو
tilila تيليلا
founty فونتي
lissasfa ليساسفة
sbata سباتة
moulay rachid مولاي رشيد
sidi othmane سيدي عثمان
ben msik بن مسيك
lamkansa لمكانسة
el fida الفداء
mers sultan مرس السلطان
derb ghallef درب غلف
derb omar درب عمر
al qods القدس
hay inara حي إنارة حي انارة
atlas الأطلس الاطلس
al amal الأمل الامل
""".strip().split("\n")

MOTS_ADRESSE = ["rue", "zanqa", "zanqat", "zenqa", "zen9a", "derb", "avenue", "av", "bd", "boulevard", "lot",
                "lotissement", "hay", "quartier", "résidence", "residence", "res", "imm", "immeuble",
                "appt", "appartement", "villa", "bloc", "secteur", "km",
                "درب", "زنقة", "شارع", "حي", "إقامة", "اقامة", "عمارة", "تجزئة", "شقة", "فيلا"]

# ---------------------------------------------------------------------------
# 2. Normalisation
# ---------------------------------------------------------------------------

_TASHKEEL = re.compile(r"[ً-ْـ]")


def norm(mot):
    """Minuscules, sans accents, hamzas unifiées, sans voyelles courtes arabes."""
    mot = mot.lower()
    mot = unicodedata.normalize("NFD", mot)
    mot = "".join(c for c in mot if unicodedata.category(c) != "Mn")
    mot = mot.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    mot = _TASHKEEL.sub("", mot)
    return mot


def _ensemble(mots):
    return {norm(m) for m in mots}


PRENOMS_SET = _ensemble(PRENOMS) | _ensemble(PRENOMS_AR)
PRENOMS_COMPOSES_SET = _ensemble(PRENOMS_COMPOSES) | _ensemble(PRENOMS_COMPOSES_AR)
NOMS_SET = (_ensemble(NOMS) | _ensemble(NOMS_AR)) - {"el", "al", "l", "ait", "ben", "bent", "ould", "bou", "abou", "ibn"}
NOMS_COMPOSES_SET = _ensemble(NOMS_COMPOSES) | _ensemble(NOMS_COMPOSES_AR)
TITRES_SET = _ensemble(TITRES)
MOTS_ADRESSE_SET = _ensemble(MOTS_ADRESSE)


def _variantes_arabes(mot):
    """Pour les regex : ajoute la forme avec et sans hamza."""
    sans = mot.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    return {mot, sans}


def _alternation(lignes):
    """Construit une alternation regex à partir de lignes 'variante1 variante2 ...'.
    Les variantes de plusieurs mots sont séparées par deux espaces ou reconnues par leur script."""
    formes = set()
    for ligne in lignes:
        # Découpage : les formes latines multi-mots et arabes multi-mots sont dans la même ligne.
        # On sépare sur les doubles espaces ou les changements de script.
        for forme in re.split(r"\s{2,}|\s(?=[؀-ۿ])|(?<=[؀-ۿ])\s(?=[a-z])", ligne.strip()):
            forme = forme.strip()
            if forme:
                formes |= _variantes_arabes(forme)
    formes = sorted(formes, key=len, reverse=True)
    return "|".join(re.escape(f).replace(r"\ ", r"[ \-']") for f in formes)


# Pour les villes et quartiers : chaque ligne contient des variantes séparées par un espace simple
# quand elles sont d'un seul mot, mais certaines ont deux mots ("el jadida", "hay riad").
# On résout ça en listant explicitement les formes multi-mots ci-dessous.
_MULTI = ["el jadida", "beni mellal", "ksar el kebir", "al hoceima", "dar bouazza", "ben guerir",
          "sidi slimane", "sidi kacem", "fquih ben salah", "hay riad", "hay salam", "derb sultan",
          "ain sebaa", "aïn sebaâ", "hay mohammadi", "sidi bernoussi", "hay hassani", "hay el oulfa",
          "yacoub el mansour", "roches noires", "ain chock", "aïn chock", "ain diab", "sidi maarouf",
          "hay el fath", "hay nahda", "hay ennahda", "hay massira", "hay al massira",
          "sidi youssef ben ali", "ancienne medina", "ancienne médina", "ville nouvelle",
          "beni makada", "moulay rachid", "sidi othmane", "ben msik", "el fida", "mers sultan",
          "derb ghallef", "derb omar", "al qods", "hay inara", "al amal",
          "الدار البيضاء", "بني ملال", "القصر الكبير", "دار بوعزة", "بن جرير", "سيدي سليمان",
          "سيدي قاسم", "بن سليمان", "الفقيه بن صالح", "حي الرياض", "حي السلام", "درب السلطان",
          "عين السبع", "الحي المحمدي", "سيدي البرنوصي", "الحي الحسني", "يعقوب المنصور", "روش نوار",
          "عين الشق", "عين الذياب", "سيدي معروف", "حي الفتح", "حي النهضة", "حي المسيرة",
          "سيدي يوسف بن علي", "المدينة القديمة", "المدينة الجديدة", "بني مكادة", "مولاي رشيد",
          "سيدي عثمان", "بن مسيك", "مرس السلطان", "درب غلف", "درب عمر", "حي إنارة", "حي انارة"]


def _formes(lignes):
    formes = set()
    for ligne in lignes:
        reste = " " + ligne.strip() + " "
        for multi in sorted(_MULTI, key=len, reverse=True):
            if " " + multi + " " in reste:
                formes.add(multi)
                reste = reste.replace(" " + multi + " ", " ")
        formes |= set(reste.split())
    out = set()
    for f in formes:
        out |= _variantes_arabes(f)
    return sorted(out, key=len, reverse=True)


VILLES_FORMES = _formes(VILLES)
QUARTIERS_FORMES = _formes(QUARTIERS)
VILLES_RE = "|".join(re.escape(f).replace(r"\ ", r"[ \-']") for f in VILLES_FORMES)
QUARTIERS_RE = "|".join(re.escape(f).replace(r"\ ", r"[ \-']") for f in QUARTIERS_FORMES)
MOTS_ADR_RE = "|".join(re.escape(m) for m in sorted(MOTS_ADRESSE, key=len, reverse=True))

# Pas de coupure de phrase entre le mot d'adresse et la ville : on s'arrête à . ; ! ? ou retour à la ligne.
_CORPS = r"[^.;!?\n]{0,70}?"
RE_ADR_VILLE = re.compile(
    rf"(?:(?<!\d)\d{{1,4}}\s*,?\s*)?(?<![^\W\d_])(?:{MOTS_ADR_RE})\.?\b{_CORPS}(?<![^\W\d_])(?:{VILLES_RE})(?![^\W\d_])",
    re.IGNORECASE)
RE_ADR_QUARTIER = re.compile(
    rf"(?:(?<!\d)\d{{1,4}}\s*,?\s*)?(?<![^\W\d_])(?:{MOTS_ADR_RE})\.?\b{_CORPS}(?<![^\W\d_])(?:{QUARTIERS_RE})(?![^\W\d_])",
    re.IGNORECASE)
RE_ADR_NUMERO = re.compile(
    rf"(?<!\d)\d{{1,4}}\s+(?:rue|zanqa|zanqat|zenqa|derb|avenue|av|bd|boulevard|lot|درب|زنقة|شارع)\b[^.,;!?\n]{{0,40}}",
    re.IGNORECASE)
RE_QUARTIER_VILLE = re.compile(
    rf"(?<![^\W\d_])(?:{QUARTIERS_RE})[ ,،\-]+(?:{VILLES_RE})(?![^\W\d_])", re.IGNORECASE)

# Mots (lettres et chiffres, pour l'arabizi), avec leur position.
RE_MOT = re.compile(r"[^\W_]+")


# ---------------------------------------------------------------------------
# 3. Détection
# ---------------------------------------------------------------------------

def _libre(reserve, debut, fin):
    return all(fin <= d or debut >= f for d, f in reserve)


def detecter_adresses(texte, reserve):
    trouves = []
    for regex in (RE_ADR_VILLE, RE_ADR_QUARTIER, RE_ADR_NUMERO, RE_QUARTIER_VILLE):
        for m in regex.finditer(texte):
            if _libre(reserve, m.start(), m.end()):
                trouves.append({"debut": m.start(), "fin": m.end(), "type": "ADRESSE", "valeur": m.group()})
                reserve.append((m.start(), m.end()))
    return trouves


def _colles(texte, fin_prec, debut_suiv):
    """Vrai si seuls des espaces (ou un tiret) séparent deux mots."""
    return texte[fin_prec:debut_suiv].strip(" -") == ""


def _lire_nom(mots, texte, j):
    """Essaie de lire un nom de famille à partir du mot j. Renvoie l'indice du dernier mot, ou None."""
    if j >= len(mots):
        return None
    m1 = mots[j][0]
    if j + 1 < len(mots) and _colles(texte, mots[j][2], mots[j + 1][1]):
        if f"{m1} {mots[j + 1][0]}" in NOMS_COMPOSES_SET:
            return j + 1
        if m1 in PARTICULES and mots[j + 1][0] in NOMS_SET:
            return j + 1
    if m1 in NOMS_SET:
        return j
    # particule collée : "lmansouri", "elidrissi", "almansouri"
    for p in ("el", "al", "l"):
        if m1.startswith(p) and m1[len(p):] in NOMS_SET:
            return j
    return None


def _lire_prenom(mots, texte, i):
    """Renvoie l'indice du dernier mot du prénom commençant en i, ou None."""
    if i + 1 < len(mots) and _colles(texte, mots[i][2], mots[i + 1][1]):
        if f"{mots[i][0]} {mots[i + 1][0]}" in PRENOMS_COMPOSES_SET:
            return i + 1
    if mots[i][0] in PRENOMS_SET:
        return i
    return None


def _ressemble_a_un_nom(mot):
    """Mot inconnu des listes, mais plausible comme nom de famille : au moins 3 lettres,
    pas un mot-outil, pas un mot d'adresse, pas un nombre."""
    if len(mot) < 3 or mot in MOTS_OUTILS or mot in MOTS_ADRESSE_SET or mot in TITRES_SET:
        return False
    if re.fullmatch(r"[\d.,/-]+", mot):
        return False
    return mot in PARTICULES or re.fullmatch(r"[^\W\d_]+[\w]*", mot) is not None


def _contexte_prenom(texte, debut):
    avant = texte[max(0, debut - 25):debut].lower()
    return any(c in avant for c in CONTEXTE_PRENOM_SEUL)


# Contextes « forts » : le nom qui suit est un nom de personne même s'il est
# inconnu des listes (« smiti Nouhaila Lahbabi », « je m'appelle … », « mon nom … »).
# Cela rattrape les familles A/B du jeu « noms inconnus » sans entraîner de modèle.
_RE_FIN_CONTEXTE_FORT = re.compile(
    r"(?:smit\w*|smiy\w*|je\s+m['’ ]?appelle|moi\s+c['’ ]?est|mon\s+nom|notre\s+nom|"
    r"اسمي|سميتي|الاسم|sign[ée]|cordialement)\s*[:\-–,]?\s*$",
    re.IGNORECASE,
)


def _contexte_nom_fort(texte, debut):
    avant = texte[max(0, debut - 40):debut]
    return _RE_FIN_CONTEXTE_FORT.search(avant) is not None


def _lire_nom_apres_contexte_fort(mots, texte, i):
    """Un ou deux mots plausibles comme nom, juste après un contexte fort."""
    if not _ressemble_a_un_nom(mots[i][0]):
        return None
    if i + 1 < len(mots) and _colles(texte, mots[i][2], mots[i + 1][1]) \
            and mots[i + 1][0] in PARTICULES and i + 2 < len(mots) \
            and _colles(texte, mots[i + 1][2], mots[i + 2][1]) \
            and _ressemble_a_un_nom(mots[i + 2][0]):
        return i + 2
    k = i
    if i + 1 < len(mots) and _colles(texte, mots[i][2], mots[i + 1][1]) \
            and _ressemble_a_un_nom(mots[i + 1][0]):
        k = i + 1
    return k


def detecter_noms(texte, reserve):
    mots = [(norm(m.group()), m.start(), m.end()) for m in RE_MOT.finditer(texte)]
    trouves = []
    i = 0
    while i < len(mots):
        debut_mot = mots[i][1]
        if not _libre(reserve, mots[i][1], mots[i][2]):
            i += 1
            continue
        # Contexte fort : « smiti X Y », « je m'appelle X Y », « اسمي X Y » — même inconnu des listes.
        # On laisse les prénoms connus au parcours existant (il gère « sara el amrani », particules…).
        if (mots[i][0] not in TITRES_SET and mots[i][0] not in PRENOMS_SET
                and _contexte_nom_fort(texte, debut_mot)):
            k_fort = _lire_nom_apres_contexte_fort(mots, texte, i)
            if k_fort is not None and _libre(reserve, debut_mot, mots[k_fort][2]):
                trouves.append({"debut": debut_mot, "fin": mots[k_fort][2], "type": "NOM",
                                "valeur": texte[debut_mot:mots[k_fort][2]]})
                reserve.append((debut_mot, mots[k_fort][2]))
                i = k_fort + 1
                continue
        # Signature « Prénom Nom ici » : deux mots plausibles suivis de « ici »
        # (« Bonjour, jalila bouziane ici. »). Les deux mots doivent être collés et
        # le « ici » collé au second, ce qui limite les faux positifs.
        if (i + 2 < len(mots) and mots[i + 2][0] == "ici"
                and _ressemble_a_un_nom(mots[i][0]) and _ressemble_a_un_nom(mots[i + 1][0])
                and _colles(texte, mots[i][2], mots[i + 1][1])
                and _colles(texte, mots[i + 1][2], mots[i + 2][1])
                and _libre(reserve, debut_mot, mots[i + 1][2])):
            trouves.append({"debut": debut_mot, "fin": mots[i + 1][2], "type": "NOM",
                            "valeur": texte[debut_mot:mots[i + 1][2]]})
            reserve.append((debut_mot, mots[i + 1][2]))
            i = i + 2
            continue
        # Titre + nom (ou prénom + nom) : "Mme Bennani", "Si Mohamed"
        if mots[i][0] in TITRES_SET and i + 1 < len(mots) and _colles(texte, mots[i][2], mots[i + 1][1]):
            fin_p = _lire_prenom(mots, texte, i + 1)
            if fin_p is not None:
                fin_n = _lire_nom(mots, texte, fin_p + 1) if fin_p + 1 < len(mots) and _colles(texte, mots[fin_p][2], mots[fin_p + 1][1]) else None
                k = fin_n if fin_n is not None else fin_p
            else:
                k = _lire_nom(mots, texte, i + 1)
            if k is not None and _libre(reserve, mots[i + 1][1], mots[k][2]):
                trouves.append({"debut": mots[i + 1][1], "fin": mots[k][2], "type": "NOM",
                                "valeur": texte[mots[i + 1][1]:mots[k][2]]})
                reserve.append((mots[i + 1][1], mots[k][2]))
                i = k + 1
                continue
        # Nom + prénom : "BENNANI KHADIJA", "Marzouki Yassine" (ordre fréquent sur les documents)
        k = _lire_nom(mots, texte, i)
        if k is not None and k + 1 < len(mots) and _colles(texte, mots[k][2], mots[k + 1][1]):
            fin_p = _lire_prenom(mots, texte, k + 1)
            if fin_p is not None and _libre(reserve, debut_mot, mots[fin_p][2]):
                trouves.append({"debut": debut_mot, "fin": mots[fin_p][2], "type": "NOM",
                                "valeur": texte[debut_mot:mots[fin_p][2]]})
                reserve.append((debut_mot, mots[fin_p][2]))
                i = fin_p + 1
                continue
        # Prénom (+ nom)
        fin_p = _lire_prenom(mots, texte, i)
        if fin_p is None:
            i += 1
            continue
        k = None
        suivant_colle = fin_p + 1 < len(mots) and _colles(texte, mots[fin_p][2], mots[fin_p + 1][1])
        if suivant_colle:
            k = _lire_nom(mots, texte, fin_p + 1)
        if k is None and _contexte_prenom(texte, debut_mot):
            k = fin_p
            # Prénom avec contexte, suivi d'un mot inconnu qui ressemble à un nom : on le prend aussi.
            if suivant_colle:
                m1 = mots[fin_p + 1][0]
                # particule + mot inconnu : "el berkani", "ait oumghar"
                if m1 in PARTICULES and fin_p + 2 < len(mots) \
                        and _colles(texte, mots[fin_p + 1][2], mots[fin_p + 2][1]) \
                        and _ressemble_a_un_nom(mots[fin_p + 2][0]):
                    k = fin_p + 2
                elif _ressemble_a_un_nom(m1):
                    k = fin_p + 1
        if k is not None and _libre(reserve, debut_mot, mots[k][2]):
            trouves.append({"debut": debut_mot, "fin": mots[k][2], "type": "NOM",
                            "valeur": texte[debut_mot:mots[k][2]]})
            reserve.append((debut_mot, mots[k][2]))
            i = k + 1
        else:
            i = fin_p + 1
    return trouves


def detecter(texte, reserve=None):
    reserve = list(reserve) if reserve else []
    trouves = detecter_adresses(texte, reserve)   # les adresses d'abord (les rues portent des noms)
    trouves += detecter_noms(texte, reserve)
    return sorted(trouves, key=lambda e: e["debut"])


if __name__ == "__main__":
    for t in ["Salam, smiti krim 3alaoui, sakna f 12 zanqat Atlas, Maarif, Casa.",
              "ana Youssef, 3ayto liya. Mme Bennani habite Hay Riad Rabat.",
              "اسمي خديجة التازي، عنواني 98 درب ابن سينا، أكدال، مكناس",
              "je suis à Casablanca et je n'ai pas de compte",
              "Rdv à l'agence de Yacoub El Mansour demain"]:
        print(t)
        for e in detecter(t):
            print("   ", e["type"], e["valeur"])