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

from hideme.detecteurs import mots_courants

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
zhour imen hasnae hasna fadwa fadoua sabrina salwa salima rajae rajaa kamilia kamelia camelia camilia kamilya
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
CONTEXTE_PRENOM_SEUL = ["smit", "smiy", "ana ", "je m'appelle", "je m appelle", "moi c'est", "moi c est", "je suis",
                        "اسمي", "سميتي", "انا ", "أنا ", "prénom", "prenom", "nom", "signé", "cordialement",
                        "donnees", "données", "client", "titulaire", "الاسم",
                        "m3ak ", "m3akom ", "m3akoum ", "معاك "]
# Mots qui ne sont jamais un nom de famille (pour ne pas les coller à un prénom).
MOTS_OUTILS = set("""w o ou et de du la le les l un une des mon ma mes ton ta tes son sa ses
dyal dyali dyalo dyalha dyalkom dyalna li had hadi hada hadik hadak f fi fl b bl l m3a 3la 3nd 3ndi
bghit bghit bgha bghina kayn kaynа makaynch ma mazal wach chno chnu chhal ch7al 3afak 3afakom svp
cin rib tel tele num nmra numero numéro rqm carte compte iban mail email adresse adress ana nta nti
hna howa hiya homa je tu il elle on nous vous ils et est a à au aux pour par sur avec sans que qui
rah ra rani raha ghadi ghir bzaf daba lbare7 lbar7 lyoum ghda salam bonjour bonsoir merci svp
sakna saken sakn mzyoud mzyouda khoya khouti khti wldi bnti bba mama
m3ak m3akom m3akoum m3aya m3ana m3ah m3aha m3ahom على إلى الى""".split())


VILLES = """
casablanca casa kazablanka dar lbida dar lbayda dar beida dar el beida الدار البيضاء الدارالبيضاء كازا كازابلانكا
rabat rbat الرباط
tanger tanja tangier طنجة
marrakech marrakesh kech mrakch mrakech marrakch merrakech marakech مراكش
fes fès fez fas فاس
agadir اكادير أكادير
sale salé sla سلا
kenitra kénitra qnitra knitra 9nitra القنيطرة
oujda wajda wjda وجدة
tetouan tétouan titwan tetouane tetwan تطوان
meknes meknès meknas mknas miknas مكناس
el jadida jdida الجديدة
mohammedia mohammadia mohamedia المحمدية
beni mellal bni mellal بني ملال
nador nadour الناظور
khouribga khribga خريبكة
safi asfi assfi اسفي آسفي
settat سطات
berrechid berrchid برشيد
khemisset khemissat khmisat الخميسات
taza تازة
essaouira saouira swira الصويرة
larache l3rayech la3rayech العرائش
ksar el kebir القصر الكبير
guelmim goulmim كلميم
errachidia rachidia الرشيدية
ouarzazate ouarzazat warzazat ورزازات
laayoune laayoun l3youn la3youn العيون
dakhla الداخلة
al hoceima hoceima l7oceima alhoceima الحسيمة
taroudant taroudannt تارودانت
tiznit تزنيت
temara témara tmara تمارة
bouskoura بوسكورة
dar bouazza دار بوعزة
ben guerir بن جرير
youssoufia اليوسفية
sidi slimane سيدي سليمان
sidi kacem سيدي قاسم
chefchaouen chaouen chawen شفشاون
ifrane إفران افران
berkane بركان
nouaceur النواصر
mediouna مديونة
skhirat الصخيرات
bouznika بوزنيقة
benslimane بن سليمان
azilal أزيلال ازيلال
fquih ben salah fkih ben salah الفقيه بن صالح
fnideq الفنيدق
martil مرتيل
mdiq m'diq المضيق
asilah assilah أصيلة اصيلة
azrou أزرو ازرو
khenifra khénifra khnifra خنيفرة
midelt ميدلت
sefrou صفرو
taourirt تاوريرت
guercif جرسيف
ouezzane ouazzane wazzan وزان
zagora زاكورة
tinghir تنغير
inezgane إنزكان انزكان
ait melloul أيت ملول ايت ملول
azemmour أزمور ازمور
erfoud أرفود ارفود
boujdour بوجدور
smara السمارة
tarfaya طرفاية
jerada جرادة
figuig فجيج
tiflet تيفلت
taounate تاونات
demnate دمنات
chichaoua شيشاوة
tan tan tantan طانطان
sidi ifni سيدي إفني سيدي افني
sidi bennour سيدي بنور
oued zem وادي زم
el hajeb الحاجب
kelaa des sraghna kelaa sraghna قلعة السراغنة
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

MOTS_ADRESSE = ["rue", "zanqa", "zanqat", "zenqa", "zen9a", "zen9at", "zn9a", "zn9at", "znqa", "znqat", "zan9a", "zan9at",
                "zenqat", "chari3", "char3", "charia", "7ay", "hayy", "3imara", "3omara", "iqama", "i9ama", "cite", "cité",
                "derb", "avenue", "av", "bd", "boulevard", "lot",
                "lotissement", "hay", "quartier", "résidence", "residence", "res", "imm", "immeuble",
                "appt", "appartement", "villa", "bloc", "secteur", "km", "douar", "dowar", "douwar",
                "درب", "زنقة", "شارع", "حي", "إقامة", "اقامة", "عمارة", "تجزئة", "شقة", "فيلا", "دوار"]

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
          "dar lbida", "dar lbayda", "dar beida", "dar el beida", "bni mellal", "fkih ben salah", "ait melloul", "tan tan",
          "sidi ifni", "sidi bennour", "oued zem", "el hajeb", "kelaa des sraghna", "kelaa sraghna",
          "أيت ملول", "ايت ملول", "سيدي إفني", "سيدي افني", "سيدي بنور", "وادي زم", "قلعة السراغنة",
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
# Le corps s'arrête à une ponctuation forte, « : » et parenthèses compris, et toujours sur un mot entier. Avant le
# 13 décembre 2026, « 45 boulevard Bir Anzarane : responsable Mme Salma Idrissi » était pris jusqu'à « Salma Id »
# (40 caractères tout rond), ce qui masquait une fonction et coupait un nom en deux.
RE_ADR_NUMERO = re.compile(
    rf"(?<!\d)\d{{1,4}}\s+(?:rue|zanqa|zanqat|zenqa|derb|avenue|av|bd|boulevard|lot|درب|زنقة|شارع)\b[^.,;:!?\n()]{{0,40}}(?![^\W_])",
    re.IGNORECASE)
# Mots qui ne font jamais partie d'une adresse : la suite de la phrase commence là.
_FIN_ADRESSE = re.compile(
    r"\s+(?:merci|svp|stp|3afak|3afakom|responsable|directeur|directrice|tel|tél|téléphone|telephone|gsm|portable|"
    r"3ayto|3ayet|appelez|contactez|bghit|brit|wach|chno|daba|w\s+bghit|et\s+je|je\s+veux|je\s+voudrais|mon\s+|ma\s+|mes\s+)"
    r"(?![^\W_])", re.IGNORECASE)
RE_QUARTIER_VILLE = re.compile(
    rf"(?<![^\W\d_])(?:{QUARTIERS_RE})[ ,،\-]+(?:{VILLES_RE})(?![^\W\d_])", re.IGNORECASE)

# Mots (lettres et chiffres, pour l'arabizi), avec leur position.
RE_MOT = re.compile(r"[^\W_]+")


# ---------------------------------------------------------------------------
# 3. Détection
# ---------------------------------------------------------------------------

def _libre(reserve, debut, fin):
    return all(fin <= d or debut >= f for d, f in reserve)


# Mots qui annoncent une adresse de résidence (« sakna f casa jamila 5 rue 189 ») : contexte, jamais masqués.
CUES_RESIDENCE = ["sakna", "saken", "sakn", "sakin", "sakna f", "kanskon", "kanskn", "kansken", "3ayech", "3aych",
                  "habite", "j'habite", "jhabite", "domicile", "domicilié", "domiciliee", "domiciliée", "adresse",
                  "adressa", "adress", "ساكن", "ساكنة", "كنسكن", "عنواني", "عنوان", "عنوان ديالي",
                  "أسكن", "اسكن", "نسكن", "أقطن", "اقطن", "مقيم", "مقيمة", "قاطن", "قاطنة"]
# « و » ou « ف » collé devant le mot arabe (« وأسكن في… ») : la conjonction ne cache pas le mot de résidence.
RE_CUE_RESIDENCE = re.compile(
    r"(?<![^\W\d_])[وف]?(?:" + "|".join(re.escape(c) for c in sorted(CUES_RESIDENCE, key=len, reverse=True))
    + r")\b\s*(?:(?:f|fi|fe|b|bi|à|a|au|en|dans|l|lla|hia|hiya|est|:|=|ديال|في|ف|هي)\s+)*", re.IGNORECASE)
_RE_PREPOSITION_DE_LIEU = re.compile(r"(?:^|\s)(?:f|fi|fe|b|bi|à|au|في|ف)\s+$", re.IGNORECASE)
RE_LIEU_ICI = re.compile(rf"(?:{VILLES_RE}|{QUARTIERS_RE})(?![^\W\d_])", re.IGNORECASE)
RE_TOKEN = re.compile(r"\s*([^\W_]+)")
# « à côté de », « 7da », « 9rib l » : le lieu qui suit situe l'adresse, il en fait partie (« douar X 7da Y »). Ajouté le
# 27 décembre 2026 : dans « sakna f douar Imlilène 7da Taskourt », le second lieu sortait en clair. Après « habite »,
# le « à » ou le « en » a pu être lu avec le mot de résidence : il est facultatif ici.
RE_PRES_DE = re.compile(
    r"\s*,?\s*(?<![^\W_])(?:7da|hda|9ri(?:b|ba)\s+(?:l|li|men|mn)|qri(?:b|ba)\s+(?:l|li|men|mn)|9oddam|9eddam|qoddam|b?jnb|b?janb"
    r"|pr[èe]s\s+d(?:e|u|es|['’])|proche\s+d(?:e|u|es|['’])|(?:[àa]\s+)?c[ôo]t[ée]\s+d(?:e|u|es|['’])"
    r"|(?:[àa]\s+)?proximit[ée]\s+d(?:e|u|es|['’])|(?:en\s+)?face\s+(?:d(?:e|u|es|['’])|[àa]|au)|derri[èe]re|devant"
    r"|حدا|قرب|بالقرب\s+من|بجانب|جنب|أمام|امام|قدام|خلف)(?:(?<=['’])|(?![^\W_]))\s*", re.IGNORECASE)
_RE_ARABE = re.compile(r"[\u0600-\u06FF]")
_STOP_ADRESSE = None


def _stop_adresse():
    """Mots qui terminent une adresse : mots outils, contextes des autres types (cin, tel, 3ayto…)."""
    global _STOP_ADRESSE
    if _STOP_ADRESSE is None:
        from hideme.detecteurs import regles
        stop = set(MOTS_OUTILS)
        for mots in regles.CONTEXTES.values():
            stop |= {m for c in mots for m in c.split()}
        stop |= CUES_NOM
        stop |= {"3ayto", "3ayet", "3ayt", "3aytou", "3ayti", "appelez", "appelle", "call", "contact", "contactez",
                 "tel", "tél", "telephone", "téléphone", "portable", "gsm", "whatsapp", "mail", "email", "merci",
                 "bghit", "brit", "3afak", "svp", "stp", "daba", "ghadi", "ila", "wach", "chno", "kifach", "kif",
                 "شكرا", "عفاك", "بغيت", "اريد", "عندي", "لدي", "من", "في", "مع", "هو", "هي"}
        _STOP_ADRESSE = stop
    return _STOP_ADRESSE


# Enseignes, opérateurs, organismes : ils apparaissent dans les libellés d'opérations (« Paiement carte Marjane
# Californie ») et un modèle NER les prend parfois pour des personnes. Ce ne sont pas des données personnelles.
ENSEIGNES = set("""marjane carrefour acima bim aswak assalam atacadao label vie glovo jumia amazon netflix spotify
inwi orange iam maroc telecom lydec redal amendis radeema onee one cnss cnops cmi ctm oncf ram royal air tgr
dgi anapec atlas textile societe société sarl sa ste sté paiement retrait virement salaire prelevement prélèvement
versement depot dépôt gab tpe agence banque bank poste barid""".split())

MARQUEURS_NUMERO = {"n", "no", "num", "numero", "numéro", "nr", "رقم", "appt", "apt", "etage", "étage", "bloc", "imm"}
# Mots qui annoncent un nom de personne : ils terminent une adresse et, dans noms.py, rattachent le mot qui suit au nom.
CUES_NOM = {"smiti", "smiya", "smiyti", "smit", "smitek", "smito", "smitha", "smiyt", "ana", "nom", "prenom", "prénom",
            "appelle", "mappelle", "suis", "moi", "اسمي", "انا", "أنا", "سميتي", "الاسم", "اسم"}
# Mots qui désignent un lieu nommé : ce qui suit est un nom de lieu, même inconnu (« derb ghalaf », « hay nour »).
DESIGNATEURS = {"derb", "hay", "7ay", "hayy", "rue", "zanqa", "zanqat", "zenqa", "zen9a", "zen9at", "zn9a", "zn9at", "znqa",
                "znqat", "zan9a", "zan9at", "zenqat", "avenue", "av", "bd", "boulevard", "lot", "lotissement", "quartier",
                "cite", "cité", "secteur", "residence", "résidence", "res", "iqama", "i9ama", "chari3", "char3", "charia",
                "villa", "douar", "dowar", "douwar", "حي", "درب", "زنقة", "شارع", "تجزئة", "إقامة", "اقامة", "دوار"}
# Une voie nommée est une adresse même sans numéro, sans ville et sans mot de résidence : « rue des tamaris »,
# « zen9at atlas », « bd zerktouni », « زنقة التمر ». Un quartier seul, lui, reste lisible (règle du projet : « hay
# mohammadi », « derb sultan » ne désignent pas une personne) : « hay », « derb », « quartier », « douar » n'y sont pas.
VOIES_NOMMEES = {"rue", "zanqat", "zen9at", "zn9at", "znqat", "zan9at", "zenqat", "avenue", "boulevard", "bd",
                 "chari3", "char3", "زنقة", "شارع"}
# Ces mots servent aussi de nom commun (« f zen9a kayn… », « résidence secondaire », « av » pour « avec ») : ils ne
# comptent que suivis d'un nom écrit avec une majuscule (« Résidence Tamaris », « Av Hassan II »).
VOIES_AVEC_MAJUSCULE = {"zanqa", "zenqa", "zen9a", "zn9a", "znqa", "zan9a", "av", "charia", "residence", "res", "villa",
                        "lot", "iqama", "i9ama"}
# « agence f derb sultan », « GAB avenue Hassan II » : l'adresse d'une agence est publique, ce n'est pas celle du client.
MOTS_AGENCE = {"agence", "lagence", "agences", "gab", "guichet", "guichets", "wikala", "lwikala", "succursale",
               "distributeur", "وكالة", "الوكالة", "شباك", "الشباك"}
# Devant le désignateur, un de ces mots en fait un nom commun : « la rue est bloquée », « f had derb », « mazal 7ay ».
DETERMINANTS = {"la", "le", "les", "l", "une", "un", "des", "cette", "cet", "ce", "ces", "ma", "mon", "ta", "ton", "sa",
                "son", "notre", "votre", "leur", "nos", "vos", "leurs", "chaque", "quelle", "quel", "meme", "autre", "en",
                "pleine", "toute", "had", "hadak", "hadik", "dak", "dik", "hadi", "hada", "wa7ed", "wahed", "chi", "kol",
                "koul", "mazal", "mazala", "ba9i", "baqi", "rah", "raha", "raho", "هذا", "هذه", "هاد", "واحد", "شي", "كل",
                "هو", "هي", "مازال"}
# Après le désignateur, ces mots ne sont jamais un nom de voie : « rue principale », « حي شعبي ».
PAS_UN_NOM_DE_VOIE = {"principale", "principal", "secondaire", "pietonne", "commercante", "commerciale", "voisine",
                      "parallele", "suivante", "adjacente", "barree", "bloquee", "fermee", "inconnue", "sakani",
                      "jdid", "jdida", "9dim", "9dima", "kbir", "kbira", "sghir", "sghira", "cha3bi", "nqi", "mzyan",
                      "شعبي", "راقي", "هادئ", "قديم", "جديد", "كبير", "صغير", "نظيف"}
# L'état d'une voie, écrit après son nom : « bd zerktouni bloqué », « rue tamaris fermée ». Il termine l'adresse.
ETATS_DE_VOIE = {"bloque", "bloquee", "bloques", "fermee", "fermees", "barree", "barre", "coupee", "inondee", "inonde",
                 "embouteillee", "msdoud", "msdouda", "mblokia", "مغلق", "مغلقة", "مسدود", "مسدودة", "مقطوع", "مقطوعة"}
# Petits mots qui font partie d'un nom de lieu : « hay el fath », « sidi moumen », « ain sebaa », « oulad ziane ».
PARTICULES_LIEU = {"el", "al", "l", "ben", "bent", "sidi", "lalla", "moulay", "oulad", "ouled", "ait", "ayt", "bni", "beni",
                   "dar", "bab", "bir", "ain", "aïn", "ras", "souk", "ksar", "sidi", "si", "la", "le", "les", "de", "du", "des",
                   "d", "ibn", "abou", "abi", "oum", "الـ", "بن", "ابن", "أبو", "ابو", "سيدي", "عين", "باب", "دار",
                   "اولاد", "أولاد", "آيت", "ايت"}


VOIES = ["rue", "zanqa", "zanqat", "zenqa", "zen9a", "zen9at", "zn9a", "zn9at", "znqa", "znqat", "zan9a", "zan9at", "zenqat",
         "derb", "avenue", "av", "bd", "boulevard", "lot", "lotissement", "chari3", "char3", "charia", "bloc", "imm", "immeuble",
         "residence", "résidence", "res", "villa", "secteur", "km", "درب", "زنقة", "شارع", "تجزئة", "إقامة", "اقامة", "عمارة"]
RE_VOIE_NUMERO = re.compile(
    r"(?<![^\W\d_])(?:" + "|".join(re.escape(v) for v in sorted(VOIES, key=len, reverse=True)) + r")\.?\s+\d{1,4}(?!\d)",
    re.IGNORECASE)


def _etendre_adresse(texte, fin, precedent_adresse=True, maximum=8):
    """Prolonge une adresse à partir de `fin` tant que ce qui suit en fait partie : mots d'adresse (rue, hay, حي),
    marqueurs (n, رقم), numéros, lieux connus ; un mot inconnu seulement s'il est suivi d'un élément d'adresse ou
    d'une ponctuation. S'arrête sur un mot outil, un mot de contexte d'un autre type (3ayto, cin…) ou un mot court."""
    stop = _stop_adresse()
    apres_designateur = 0  # nombre de mots encore acceptés sans condition après « derb », « hay », « rue »…
    nom = None             # le dernier mot pris comme nom de voie : sert à reconnaître la suite du même nom
    for _ in range(maximum):
        pres = _lieu_apres_connecteur(texte, fin)
        if pres:           # « douar X 7da Y », « rue X près de Y » : le lieu qui situe l'adresse en fait partie
            fin, precedent_adresse, apres_designateur, nom = pres[1], False, 0, None
            continue
        t = RE_TOKEN.match(texte, fin)
        if not t:
            break
        mot, n = t.group(1), norm(t.group(1))
        suite = RE_TOKEN.match(texte, t.end())
        if n in MOTS_ADRESSE_SET or n in MARQUEURS_NUMERO:
            fin, precedent_adresse, nom = t.end(), True, None
            apres_designateur = 1 if n in DESIGNATEURS else 0  # un mot sans condition (« derb ghalaf »), la suite selon la règle générale
            continue
        if apres_designateur and (n in PARTICULES_LIEU or (not _mot_qui_arrete(n, stop) and not mot.isdigit())):
            # « derb ghalaf », « hay el fath » : le nom qui suit un désignateur est pris tel quel
            fin, precedent_adresse = t.end(), False
            apres_designateur -= 0 if n in PARTICULES_LIEU else 1
            nom = None if n in PARTICULES_LIEU else mot
            continue
        apres_designateur = 0
        if nom is not None and _RE_NUMERO_DE_VOIE.fullmatch(mot) and not _suivi_d_une_monnaie(texte, t.end()):
            fin, precedent_adresse, nom = t.end(), True, None      # « avenue Hassan II », « bd Mohammed 6 », « rue Tamaris 14 »
            continue
        if mot.isdigit():
            if precedent_adresse or (suite and norm(suite.group(1)) in MOTS_ADRESSE_SET):
                fin, precedent_adresse, nom = t.end(), True, None
                continue
            break
        lieu = RE_LIEU_ICI.match(texte, t.start(1))
        if lieu:
            fin, precedent_adresse, nom = lieu.end(), False, None
            continue
        if _mot_qui_arrete(n, stop) or len(n) < 3 or n in ETATS_DE_VOIE:
            break
        if nom is not None and _suite_du_nom(nom, mot) and texte[fin:t.start(1)].strip() == "":
            fin, precedent_adresse, nom = t.end(), False, mot      # « rue des Tamaris Bleus », « زنقة التمر الأزرق »
            continue
        apres = texte[t.end():t.end() + 1]
        suit_un_element = suite is not None and (suite.group(1).isdigit() or norm(suite.group(1)) in MOTS_ADRESSE_SET
                                                 or norm(suite.group(1)) in MARQUEURS_NUMERO
                                                 or RE_LIEU_ICI.match(texte, suite.start(1)) is not None)
        if suite is None or apres in ".,;!?\n،" or suit_un_element:
            fin, precedent_adresse, nom = t.end(), False, None
            continue
        break
    return fin


# Ce qui suit le nom d'une voie et en fait partie : le numéro de la maison, ou celui du souverain (« Hassan II »,
# « mohammed v », « Mohammed 6 »). Un montant n'en est pas un : « rue Tamaris 500 dh ».
_RE_NUMERO_DE_VOIE = re.compile(r"\d{1,3}|[IVX]{1,4}|ii|iii|iv|v|vi|vii|viii")


def _suivi_d_une_monnaie(texte, pos):
    from hideme.detecteurs import regles
    return regles._RE_MONNAIE.match(texte, pos) is not None


def _formes_arabes(n):
    """Un mot arabe sans ce qui s'y colle : la conjonction ou la préposition devant (« و », « ف », « ب », « ل »), le
    possessif derrière (« ي », « نا », « ك »…). « وهاتفي » (et mon téléphone) donne aussi « هاتفي » et « هاتف »."""
    formes = [n]
    if _RE_ARABE.match(n):
        if len(n) > 3 and n[0] in "وفبل":
            formes.append(n[1:])
        for f in list(formes):
            for suffixe in ("ي", "نا", "ك", "ه", "ها", "كم", "هم"):
                if len(f) > len(suffixe) + 2 and f.endswith(suffixe):
                    formes.append(f[:-len(suffixe)])
    return formes


def _mot_qui_arrete(n, stop):
    """Vrai si ce mot (normalisé) termine une adresse. En arabe, on regarde aussi le mot sans ce qui s'y colle."""
    return any(f in stop for f in _formes_arabes(n))


def _suite_du_nom(nom, mot):
    """Le mot continue-t-il le nom de voie qui le précède ? Deux indices de grammaire, sans liste : en lettres latines,
    les deux mots portent une majuscule (« Tamaris Bleus », « Ibn Sina ») ; en arabe, les deux portent l'article
    (« التمر الأزرق »). Un verbe ou une préposition n'a ni l'un ni l'autre."""
    if _RE_ARABE.match(nom) and _RE_ARABE.match(mot):
        return nom.startswith("ال") and mot.startswith("ال")
    return nom[:1].isupper() and mot[:1].isupper() and mot[:1].isalpha()


def _lieu_apres_connecteur(texte, pos):
    """Après « 7da », « près de », « قرب » : le lieu qui suit, connu ou non. Renvoie (debut, fin) ou None."""
    pres = RE_PRES_DE.match(texte, pos)
    if not pres:
        return None
    lieu = RE_LIEU_ICI.match(texte, pres.end())
    if lieu:
        return lieu.start(), lieu.end()
    t = RE_TOKEN.match(texte, pres.end())
    if t and norm(t.group(1)) in DESIGNATEURS:
        fin = _etendre_adresse(texte, t.start(1), precedent_adresse=True)
        return (t.start(1), fin) if fin > t.end() else None
    return _lieu_inconnu(texte, pres.end())


def _adresses_apres_cue(texte):
    """« sakna f casa jamila 5 rue 189 n 43 », « sakna f 12 Casa zn9at atlas rue 189 n 43 » : après un mot de
    résidence, éventuellement un numéro ou un mot d'adresse, puis une ville ou un quartier connu, puis le reste
    de l'adresse (_etendre_adresse). Une ville seule reste en clair (« j'habite à Fès mais… » est un piège du jeu
    de test). Le mot de résidence reste en clair. Renvoie des (debut, fin)."""
    spans = []
    for m in RE_CUE_RESIDENCE.finditer(texte):
        pos, debut = m.end(), None
        pres = RE_PRES_DE.match(texte, pos)   # « sakna 7da X », « j'habite près de X » : vaut une préposition de lieu
        if pres:
            pos = pres.end()
        for _ in range(2):  # « 12 », « hay » … avant le lieu
            t = RE_TOKEN.match(texte, pos)
            if t and (t.group(1).isdigit() or (norm(t.group(1)) in MOTS_ADRESSE_SET and norm(t.group(1)) not in DESIGNATEURS)):
                debut = t.start(1) if debut is None else debut
                pos = t.end()
            else:
                break
        t = RE_TOKEN.match(texte, pos)
        lieu = RE_LIEU_ICI.match(texte, pos) or (RE_LIEU_ICI.match(texte, t.start(1)) if t else None)
        if lieu:
            debut = lieu.start() if debut is None else debut
            fin = _etendre_adresse(texte, lieu.end(), precedent_adresse=False)
            quartier = re.fullmatch(QUARTIERS_RE, lieu.group(), re.IGNORECASE) is not None
            if quartier or fin > lieu.end() or debut < lieu.start():
                spans.append((debut, fin))
        elif t and norm(t.group(1)) in DESIGNATEURS:
            # « sakna f derb ghalaf » : lieu inconnu des listes, mais « derb » annonce un nom de lieu
            debut = t.start(1) if debut is None else debut
            fin = _etendre_adresse(texte, t.start(1), precedent_adresse=True)
            if fin > t.end():
                spans.append((debut, fin))
        elif debut is None and (pres or _RE_PREPOSITION_DE_LIEU.search(m.group())):
            # « sakna f tamesna », « j'habite à tit mellil » : ni ville ni quartier connu, donc pas une grande ville.
            # Un lieu plus petit décrit mieux la personne : il est masqué. La préposition est exigée (« sakna bou7di »).
            inconnu = _lieu_inconnu(texte, pos)
            if inconnu:
                spans.append(inconnu)
    return spans


# Origine et lieu de naissance : « bnt asfi », « weld casa », « originaire de Safi », « née à Fès », « mzyouda f tanja ».
# Une ville seule reste lisible (« je suis à Casablanca » n'identifie personne). Rattachée à la personne par un de ces
# mots, elle la décrit : c'est le lieu de naissance d'une carte d'identité. Ajouté le 14 décembre 2026 : dans
# « c kamilia chrbi avec id BK123456 bnt asfi », la ville d'origine sortait en clair.
# « men », « de », « à » seuls n'y sont pas : « virement de Casablanca », « jit men casa », « agence de Safi ».
RE_CUE_ORIGINE = re.compile(
    r"(?<![^\W\d_])(?:"
    r"(?:bnt|bent|bint|weld|wld|ould|wlad|oulad|ouled|بنت|ولد|ابن|ابنة)\s+(?:(?:d|dyal|de|ديال)\s+)?"
    r"|(?:originaires?|natif|native)\s+(?:de\s+|du\s+|d['’]\s*)"
    r"|lieu\s+de\s+naissance\s*:?\s*"
    r"|n[ée]e?(?:\(e\))?\s+(?:à|a|au|f|fi)\s+"
    r"|(?:me?zyouda?|me?zyada?|tzadi?t|tzad|tzadet|tzadat|t?khla9t|khl9t)\s+(?:f|fi|fe|b|bi)\s+"
    r"|(?:asli|aslna|aslo|aslha|l[ae]?sl\s+dyal\w*)\s+(?:men|mn|de)\s+"
    r"|(?:مزداد|مزدادة|مزيود|مزيودة|ولدت|تزاديت|تزاد|تزادت)\s+(?:في\s+|ف\s*|ب\s*)"
    r"|(?:من\s+)?مواليد\s+(?:مدينة\s+)?"
    r"|(?:اصلي|أصلي|الاصل\s+ديالي|الأصل\s+ديالي)\s+من\s+"
    r")", re.IGNORECASE)
_RE_ENTRE_LIEUX = re.compile(r"[ ,،\-]+")

# Le lieu n'a pas besoin d'être dans les listes : après « bnt », « née à », « sakna f », le mot qui suit EST un lieu,
# sauf s'il appartient à cette petite famille fermée (la parenté, quelques expressions, les pays, les mois).
# C'est l'inverse d'une liste de villes : on ne peut pas énumérer les lieux, on peut énumérer ce qui n'en est pas un.
PAS_UN_LIEU = {norm(m) for m in """
3ammi 3amti 3ami 3amm l3amm 3amma khali khalti khal lkhal khala khoya khouya khti okhti khout khouti jari jarti
sa7bi sa7bti sahbi sahbti bba baba mama mmi yemma jeddi jedda lwalid lwalida waldiya walidiya lwalidin rajli mrati
nass nas l7ram lhram 7ram lblad blad bladi bladna l7ouma 7ouma 7oumti houma dar ddar darna dari darhom lkra kra
lkharij kharij lkharej blassa lblassa chi wa7ed wa7da had hadak hadik sghir sghira kbir kbira mzyan mzyana
lmdina mdina l3roubia 3roubia lbadia badia lkhedma khedma lkhdma sbitar
domicile maison hopital hôpital clinique etranger étranger campagne ville village pays region région coin
cote côté coté proximite proximité face centre bord nord sud est ouest loin pres près cause partir
maroc lmaghrib lmghrib maghrib france fransa espagne spania sbania italie italia belgique allemagne hollande canada
janvier février fevrier mars avril mai juin juillet août aout septembre octobre novembre décembre decembre
chhar ch7ar 3am sana nhar mois année annee
عمي عمتي خالي خالتي خويا ختي اختي الناس البلاد بلادي الحومة الدار دار صغير صغيرة كبير كبيرة المغرب فرنسا الخارج
عام شهر سنة
agence lagence banque banka gare mosquee mosquée jam3 jame3 ecole école mdrasa medrasa marche marché pharmacie cafe café
9ahwa station tram tramway bus plage port aeroport aéroport universite université fac lycee lycée college collège stade
parc jardin travail bureau magasin 7anout commissariat mairie commune poste posta bosta chez moi toi lui eux elle
المسجد الجامع المدرسة السوق المحطة البنك الوكالة الصيدلية المقهى""".split()}
_RE_ORDINAL = re.compile(r"\d+(?:e|eme|ème|er|ere|ère|nd|th)?", re.IGNORECASE)


def _mot_de_lieu(mot):
    """Un mot inconnu peut-il être un nom de lieu ? Des lettres (un chiffre d'arabizi toléré : « l3youn »), au moins
    3 caractères, ni mot outil, ni mot de contexte d'un autre type, ni membre de PAS_UN_LIEU."""
    n = norm(mot)
    lettres, chiffres = sum(c.isalpha() for c in mot), sum(c.isdigit() for c in mot)
    if len(n) < 3 or lettres < 2 or chiffres > 2 or chiffres >= lettres or _RE_ORDINAL.fullmatch(n):
        return False
    formes = (n, n[1:]) if len(n) > 3 and n[0] == "l" else (n,)   # l'article darija : « l7ay », « lblassa », « lkharij »
    return not any(f in PAS_UN_LIEU or f in _stop_adresse() or f in MOTS_ADRESSE_SET or f in TITRES_SET for f in formes)


def _lieu_inconnu(texte, pos):
    """Le lieu qui commence en `pos`, sans passer par les listes : des particules de lieu (« sidi », « ain », « oulad »)
    puis un mot acceptable, puis la suite selon la grammaire des adresses. Renvoie (debut, fin) ou None."""
    t = RE_TOKEN.match(texte, pos)
    if not t:
        return None
    debut = t.start(1)
    apres_particule = False
    # « had » : le jour de souk des noms de bourgs (« had soualem », « had kourt »), et aussi « ce » : il ne compte
    # que suivi d'un mot acceptable (« had lblassa », « had l7ay » ne passent pas _mot_de_lieu).
    while norm(t.group(1)) == "had" or (norm(t.group(1)) in PARTICULES_LIEU and norm(t.group(1)) not in PAS_UN_LIEU):
        suivant = RE_TOKEN.match(texte, t.end())
        if not suivant or texte[t.end():suivant.start(1)].strip(" '’-") != "":
            return None
        t, apres_particule = suivant, True
    n = norm(t.group(1))
    if not _mot_de_lieu(t.group(1)):
        return None
    if not apres_particule and (n in PRENOMS_SET or n in NOMS_SET):
        return None   # « bnt fatima » : une personne, laissée à la détection des noms
    return debut, _etendre_adresse(texte, t.end(), precedent_adresse=False)


def _origines(texte):
    """Le lieu après un mot d'origine ou de naissance. Connu des listes (« weld derb sultan, casa ») ou non
    (« bnt tamesna », « née à imouzzer »). Le mot qui l'annonce reste en clair, comme « sakna f ». Renvoie des (debut, fin)."""
    spans = []
    for m in RE_CUE_ORIGINE.finditer(texte):
        lieu = RE_LIEU_ICI.match(texte, m.end())
        if lieu:
            fin = lieu.end()
            while True:
                suite = _RE_ENTRE_LIEUX.match(texte, fin)
                autre = RE_LIEU_ICI.match(texte, suite.end()) if suite else None
                if not autre:
                    break
                fin = autre.end()
            spans.append((lieu.start(), fin))
            continue
        t = RE_TOKEN.match(texte, m.end())
        if t and norm(t.group(1)) in DESIGNATEURS:      # « weld derb lfouqara » : le désignateur annonce le lieu
            fin = _etendre_adresse(texte, t.start(1), precedent_adresse=True)
            if fin > t.end():
                spans.append((t.start(1), fin))
            continue
        inconnu = _lieu_inconnu(texte, m.end())
        if inconnu:
            spans.append(inconnu)
    return spans


def _adresses_voie_numero(texte):
    """« rue 189 n 43 », « zanqat 12 », « شارع 5 » : la voie désignée par un numéro, forme courante au Maroc."""
    return [(m.start(), _etendre_adresse(texte, m.end(), precedent_adresse=True)) for m in RE_VOIE_NUMERO.finditer(texte)]


_RE_MOT_AVANT = re.compile(r"([^\W_]+)['’]?\s*$")


def _adresses_designateur(texte):
    """« rue des tamaris », « zen9at atlas », « زنقة التمر الأزرق » : une voie et le nom qui la suit, sans numéro, sans
    ville connue, sans mot de résidence. Ajouté le 27 décembre 2026 : « casa gauthier rue theophile » sortait en clair.
    Restent lisibles : la voie déterminée (« la rue est bloquée », « f had zen9at »), l'adjectif (« rue principale »),
    l'adresse d'une agence (« agence bd zerktouni »), le quartier seul (« hay mohammadi »)."""
    spans = []
    for t in RE_MOT.finditer(texte):
        n = norm(t.group())
        if n not in VOIES_NOMMEES and n not in VOIES_AVEC_MAJUSCULE:
            continue
        pos, suivant = t.end(), RE_TOKEN.match(texte, t.end())
        while suivant and norm(suivant.group(1)) in PARTICULES_LIEU and texte[pos:suivant.start(1)].strip(" '’") == "":
            pos, suivant = suivant.end(), RE_TOKEN.match(texte, suivant.end())
        if not suivant or texte[pos:suivant.start(1)].strip(" '’") != "":
            continue
        mot = suivant.group(1)
        if mot.isdigit() or not _mot_de_lieu(mot) or _lieu_d_agence(texte, t.start()):
            continue
        if norm(mot) in PAS_UN_NOM_DE_VOIE or norm(mot) in ETATS_DE_VOIE:
            continue
        majuscule = mot[:1].isupper() and not t.group().isupper()   # message tout en majuscules : la casse ne dit rien
        avant = _RE_MOT_AVANT.search(texte, 0, t.start())
        if n in VOIES_AVEC_MAJUSCULE and not majuscule:
            continue
        if not majuscule and avant and norm(avant.group(1)) in DETERMINANTS:
            continue
        fin = _etendre_adresse(texte, t.start(), precedent_adresse=True)
        if fin >= suivant.end():
            spans.append((t.start(), fin))
    return spans


# Une adresse est un groupe de noms : elle ne contient ni sujet, ni verbe, ni adverbe de temps. Les motifs « mot
# d'adresse … ville » avancent à l'aveugle sur 70 caractères ; un de ces mots entre les deux montre une phrase.
# Jusqu'au 27 décembre 2026, « la rue est bloquée, je suis à Casablanca » sortait en « la [ADRESSE_1] ».
MOTS_DE_PHRASE = {"je", "j", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles", "suis", "es", "sont", "etait", "que",
                  "qui", "mais", "car", "donc", "quand", "hier", "demain", "aujourd", "maintenant", "kayn", "kayna", "kaynin",
                  "makaynch", "mazal", "wach", "chno", "bghit", "bgha", "bghina", "ana", "nta", "nti", "hna", "howa", "hiya",
                  "homa", "rah", "rani", "raha", "ghadi", "lbare7", "lbar7", "lyoum", "ghda", "daba", "كاين", "كاينة", "انا",
                  "بغيت", "واش", "غادي", "اليوم", "دابا"}


def _phrase_et_non_adresse(texte, m):
    """Vrai si ce que le motif « mot d'adresse … ville » a pris est une phrase : « la rue est bloquée, je suis à
    Casablanca », « f had derb kayn chefara f casa ». Après un mot de résidence (« sakna f… »), on ne doute pas."""
    phrase = re.split(r"[.!?\n]", texte[max(0, m.start() - 60):m.start()])[-1]
    if RE_CUE_RESIDENCE.search(phrase):
        return False
    mots = list(RE_MOT.finditer(texte, m.start(), m.end()))
    while mots and mots[0].group().isdigit():       # le numéro de la maison, devant
        mots.pop(0)
    for i, t in enumerate(mots[1:-1]):               # entre le mot d'adresse et la ville
        n = norm(t.group())
        if n in MOTS_DE_PHRASE or t.group() == "est" or (i == 0 and (n in PAS_UN_NOM_DE_VOIE or n in ETATS_DE_VOIE)):
            return True
    return False


def _motifs(regex, texte):
    """Les zones d'un motif d'adresse. Une zone refusée comme phrase ne cache pas l'adresse qu'elle contient : on
    reprend la recherche juste après son premier mot (« guichet de Hay Salam, j'habite chari3 Ibn Batouta, Guelmim »)."""
    pos = 0
    while pos <= len(texte):
        m = regex.search(texte, pos)
        if not m:
            break
        if regex in (RE_ADR_VILLE, RE_ADR_QUARTIER) and _phrase_et_non_adresse(texte, m):
            premier = RE_MOT.match(texte, m.start())
            pos = premier.end() if premier else m.start() + 1
            continue
        yield m
        pos = max(m.end(), m.start() + 1)


def _lieu_d_agence(texte, debut):
    """Vrai si un mot d'agence précède de près, dans la même phrase : « agence f derb sultan », « GAB avenue Hassan II »."""
    phrase = re.split(r"[.!?;:\n]", texte[max(0, debut - 60):debut])[-1]
    return any(norm(m) in MOTS_AGENCE for m in RE_MOT.findall(phrase)[-4:])


def _reculer_adresse(texte, debut):
    """« casa bourgogne rue des tamaris » : la ville, puis le quartier, écrits AVANT la voie, sans virgule. On recule
    jusqu'à un lieu connu des listes s'il touche l'adresse, ou s'il n'en est séparé que par un mot qui peut être un nom
    de quartier. Sans lieu connu devant, on ne recule pas : le mot d'avant peut être n'importe quoi. On ne recule pas
    non plus sur le nom d'une agence (« Agence Maarif 45 boulevard… »)."""
    for m in [m for m in RE_MOT.finditer(texte, max(0, debut - 80), debut)][-4:]:
        lieu = RE_LIEU_ICI.match(texte, m.start())
        if not lieu or lieu.end() > debut or _lieu_d_agence(texte, lieu.start()):
            continue
        entre = texte[lieu.end():debut]
        inconnus = RE_MOT.findall(entre)
        if re.sub(r"[^\W_]+", "", entre).strip() != "" or len(inconnus) > 1 or not all(_mot_de_lieu(x) for x in inconnus):
            continue
        return lieu.start()
    return debut


def detecter_adresses(texte, reserve):
    """Quatre motifs d'adresse, plus la résidence après un mot comme « sakna f » et l'origine après « bnt », « né à ». Quand deux motifs se chevauchent, on garde l'union : « 5 rue 189 n 43 casa jamila »
    est vu jusqu'à « casa » par le motif ville, et jusqu'à « jamila » par le motif numéro+rue. Avant, le premier
    motif réservait la zone et le second était jeté : « jamila » restait en clair (constaté le 13 décembre 2026)."""
    spans = []
    for regex in (RE_ADR_VILLE, RE_ADR_QUARTIER, RE_ADR_NUMERO, RE_QUARTIER_VILLE):
        for m in _motifs(regex, texte):
            fin = m.end()
            if regex is RE_ADR_NUMERO:   # ce motif avance à l'aveugle : on le coupe au premier mot qui n'est pas d'une adresse
                coupe = _FIN_ADRESSE.search(texte, m.start(), fin)
                fin = coupe.start() if coupe else fin
                fin = m.start() + len(texte[m.start():fin].rstrip(" ,،-"))
            if _libre(reserve, m.start(), fin):
                spans.append([m.start(), fin])
    for d, f in _adresses_apres_cue(texte) + _adresses_voie_numero(texte) + _origines(texte) + _adresses_designateur(texte):
        if _libre(reserve, d, f):
            spans.append([d, f])
    spans.sort()
    fusionnes = []
    for d, f in spans:
        # chevauchement, ou séparés seulement par des blancs / une virgule : même adresse
        if fusionnes and (d <= fusionnes[-1][1] or texte[fusionnes[-1][1]:d].strip(" ,،") == ""):
            fusionnes[-1][1] = max(fusionnes[-1][1], f)
        else:
            fusionnes.append([d, f])
    trouves = []
    for d, f in fusionnes:
        # La ville écrite avant la voie, et le lieu annoncé par « près de » après elle, font partie de l'adresse.
        d2 = _reculer_adresse(texte, d)
        f2 = f
        while True:
            pres = _lieu_apres_connecteur(texte, f2)
            if not pres:
                break
            f2 = pres[1]
        if (d2, f2) != (d, f) and _libre(reserve, d2, f2) and (not trouves or trouves[-1]["fin"] <= d2):
            d, f = d2, f2
        trouves.append({"debut": d, "fin": f, "type": "ADRESSE", "valeur": texte[d:f]})
        reserve.append((d, f))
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


# Indices forts : après eux vient un nom, même si aucun mot n'est dans les listes (« smiti tijani belkora »).
# « ana » n'en fait pas partie : « ana bghit… » est suivi d'un verbe neuf fois sur dix.
# L'annonce a trois morceaux : le mot « nom » (smiti, ismi, mon prénom…), puis parfois à qui il est (dyali, bnti, de ma
# fille), puis parfois un mot de liaison (c, hiya, est, « : »). Le 24 décembre 2026, « smiti c douae » sortait en clair,
# même avec la couche 3 : seul le premier morceau était prévu.
_LIAISON = (r"(?:[:=\-–,]|(?:c['’ ]?\s?est|cest|c|ç|est|is|hiya|hiyya|hiyy|hya|hia|howa|howwa|houwa|houa|huwa|hwa|rah|raha|raho|rahi"
            r"|هو|هي|هوا|هيا|راه|راها)(?![\w'’]))")
_PROCHE = (r"(?:bnti|benti|binti|weldi|wldi|ould[iy]|rajli|jouzi|zawji|mrati|marti|zawjti|khoya|khouya|khti|okhti|mama|mmi|mwi|lwalida"
           r"|baba|bba|lwalid|jaddi|jdda|sa7bi|sa7bti|3ammi|khali|khalti|3amti|بنتي|ولدي|راجلي|مراتي|زوجي|زوجتي|خويا|ختي|ماما|با|الواليد|الواليدة)")
_PROCHE_FR = (r"(?:fille|fils|mari|femme|[ée]poux|[ée]pouse|fr[èe]re|s[œoe]+ur|m[èe]re|p[èe]re|maman|papa|conjointe?|enfant|b[ée]b[ée]|ami|amie"
              r"|oncle|tante|cousine?|grand-m[èe]re|grand-p[èe]re|b[ée]n[ée]ficiaire|titulaire)")
RE_INDICE_FORT = re.compile(
    r"(?<![^\W\d_])(?:"
    # smiti, smiyti, smito, ismi… puis « dyali », puis la liaison
    r"(?:smi+t+i|sm[iey]+y?ti|smity|smito|smitou?|smitha|smiyto|smiytha|smithom|[ie]smi|اسمي|إسمي|أسمي|سميتي|سميتو|سميتها|اسمه|اسمها)"
    r"(?:\s+(?:dyal[iou]?|diali?|dyalha|ana|ديالي))?(?:\s*" + _LIAISON + r"){0,3}"
    # smiya dyali, smit bnti, smiyt rajli, l'ism dyal khti
    r"|(?:smi?y?[ae]|smi?y?et|smiyt|smit|l?ism|السمية|سمية|سميت|اسم|إسم)\s+(?:(?:dyal|dial|ديال)\s*)?(?:dyal[iou]|dyalha|ديالي|" + _PROCHE + r")(?:\s*" + _LIAISON + r"){0,3}"
    # kaygolo liya X : « on m'appelle X »
    r"|k?ay?(?:g|9|q)o+u?lo?u?\s+li(?:ya|a)|كيقولو\s+ليا"
    # français, anglais
    r"|(?:je|on)\s+m['’ ]?\s?appell?e(?:nt)?|moi\s+(?:c['’ ]?\s?est|c)|my\s+name(?:\s+is|['’]s)?"
    r"|(?:mon|son|notre|votre)\s+(?:nom|pr[ée]nom)(?:\s+(?:de\s+famille|complet|et\s+(?:pr[ée])?nom))?(?:\s*" + _LIAISON + r"){1,3}"
    r"|(?:le\s+)?(?:nom|pr[ée]nom)\s+(?:de\s+(?:ma|mon|la|sa|son)|du)\s+" + _PROCHE_FR + r"(?:\s*" + _LIAISON + r"){1,3}"
    r"|(?:il|elle|qui|" + _PROCHE_FR + r")\s+s['’ ]?\s?appell?e"
    # formulaire : « nom : X », « prénom : X », « nom et prénom X »
    r"|nom\s+et\s+pr[ée]nom\s*:?|pr[ée]nom\s+et\s+nom\s*:?|nom\s+complet\s*:?|(?:nom|pr[ée]nom|name|الاسم|الاسم\s+الكامل|النسب)\s*:"
    r"|الاسم\s+الكامل"
    r")(?:\s*:\s*|\s+|(?<=[:=\-–,'’]))",
    re.IGNORECASE)
# « درت وكالة ل عثمان سراج », « dert wakala l karim tazi », « procuration à Karim Tazi » : le nom de la personne qui
# reçoit la procuration. Ajouté le 27 décembre 2026 : ce nom n'était masqué que par accident, quand « على » (sur), lu
# comme le prénom « علي », s'accrochait au nom de famille ; le prénom, lui, sortait en clair.
RE_PROCURATION = re.compile(
    r"(?<![^\W\d_])(?:وكالة|توكيل|l?wakala|l?wikala|tawkil|procuration)\s+(?:ل|l|li|à|a|au\s+nom\s+de|en\s+faveur\s+de)\s+",
    re.IGNORECASE)
_RE_PROCHE = re.compile(_PROCHE + r"|" + _PROCHE_FR, re.IGNORECASE)
# Ce qui suit « mon nom est », « smiti hiya »… quand on parle DU nom et non de la personne : « smiti ghalta f lcarte »,
# « mon nom est mal écrit ». Regardé seulement dans cette position : ces mots restent possibles ailleurs dans un nom.
_PARLE_DU_NOM = set("""pas bien mal faux fausse incorrect incorrecte correct correcte errone erronee change changee modifie
modifiee ecrit ecrite orthographie orthographiee toujours comment ca cela meme pareil aussi encore absent absente inscrit inscrite
affiche mentionne different differente celui
machi mashi mshi maši ghalta ghalat ghalet ghaleta ghlat ghlta mktoba mktouba maktouba mktob mktoub maktoub s7i7a s7i7 sahiha
tbdlat tbedlat tbdel tbeddlat tbdlt mbdla mbeddla na9sa nafs nefs kifach kifash chnou chno fiha fih fihom bdlouha beddlouha
li lli dyalha dyalo
not wrong correct ماشي غلط غالطة غالط خاطئ صحيح مكتوب مكتوبة ليس تبدلات ناقصة""".split())
_PARLE_DU_NOM = {norm(m) for m in _PARLE_DU_NOM}
# Un mot de liaison n'est jamais un nom : sans cela « smiti hya c douae » masquait « hya » et laissait « douae ».
_LIAISONS = {norm(m) for m in """hiya hiyya hya hia howa howwa houwa houa huwa hwa rah raha raho rahi cest est هو هي هوا هيا راه راها""".split()}
# Noms communs de la banque et verbes courants juste après un nom écrit sans ponctuation : « smiti c douae lcarte dyali tsar9at ».
_SUITE_BANQUE = {norm(m) for m in """carte lcarte lkarta karta compte lcompte lkont cheque lcheque virement lvirement solde sold agence lagence
banque lbanka banka bghit bghina khdit 3ayto 3ayt sakna saken tsar9at tsr9at da3t bloquiw bloquer cin rib tel numero nmra nemra code
comment stp svp 3afak 3afakom wach chno ch7al avec pour client cliente
اسكن نسكن كنسكن ساكن ساكنة اقطن مقيم مقيمة اريد اود ارغب ارجو اطلب بغيت بغينا كنبغي عندي لدي ابحث اعمل اشتغل خدام خدامة
هاتف رقم عنوان بطاقة حساب شكرا عفاك غلط مشكل مشكلة""".split()}
# « على » (sur) et « إلى » (vers) : sans leur dernière lettre d'origine, la normalisation les confond avec le prénom « علي ».
PREPOSITIONS_ARABES = {"على", "إلى", "الى"}
_RE_JETON_NOM = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")


def _jeton_de_nom(mot):
    """Mot qui peut faire partie d'un nom après un indice fort : des lettres (un chiffre d'arabizi toléré,
    « 7amza », « la7lou »), au moins 3 caractères, pas un mot outil, pas un mot d'adresse."""
    n = norm(mot)
    if n in PARTICULES:
        return True
    if mot in PREPOSITIONS_ARABES:
        return False
    if len(n) < 3 or n in MOTS_OUTILS or n in MOTS_ADRESSE_SET or n in TITRES_SET or n in _stop_adresse() or n in _LIAISONS:
        return False
    lettres = sum(c.isalpha() for c in mot)
    return lettres >= 2 and sum(c.isdigit() for c in mot) <= 2 and lettres > sum(c.isdigit() for c in mot)


def _suite_en_arabe(mot, pleins):
    """« اسمي زلتان أوبرايم وأسكن في… » : « وأسكن » (et j'habite) n'est pas le troisième mot du nom. Vrai si le mot, sans
    la conjonction ni le possessif collés, est un mot de la suite (« وهاتفي », « وأريد ») ; ou s'il commence par « و »
    après deux mots de nom déjà lus, sans être un prénom ou un nom connu (« وليد », « وهبي » restent des noms)."""
    n = norm(mot)
    if suite_arabe(n):
        return True
    return bool(_RE_ARABE.match(n)) and pleins >= 2 and len(n) > 3 and n[0] == "و" and n not in PRENOMS_SET and n not in NOMS_SET


def suite_arabe(n):
    """Un mot arabe (normalisé) qui continue la phrase après un nom, avec ou sans conjonction collée : « بغيت »,
    « وبغيت », « وأسكن », « وهاتفي », « شكرا ». Jamais un mot de nom."""
    return bool(_RE_ARABE.match(n)) and any(f in _SUITE_BANQUE or f in _stop_adresse() for f in _formes_arabes(n))


def _pas_un_mandataire(mot, annonce):
    """Après « وكالة ل », « procuration à » : vrai si le mot n'est pas un nom de personne. Un proche (« ل خويا », « l mrati »)
    ou un mot commun reste lisible. En français, où la phrase continue souvent autrement (« procuration à durée
    limitée »), on exige la majuscule ; l'arabe et l'arabizi n'en ont pas."""
    n = norm(mot)
    if n in PAS_UN_LIEU or _RE_PROCHE.fullmatch(n) or suite_arabe(n):
        return True
    return norm(annonce).startswith("procuration") and not mot[:1].isupper()


def _noms_apres_indice_fort(texte, reserve):
    """« smiti tijani belkora w bghit… » -> « tijani belkora ». Au plus 3 mots (les particules ne comptent pas),
    arrêt au premier mot outil, à la première ponctuation, à la première zone déjà prise."""
    trouves = []
    annonces = [(m, False) for m in RE_INDICE_FORT.finditer(texte)] + [(m, True) for m in RE_PROCURATION.finditer(texte)]
    for m, tiers in annonces:
        pos, debut, fin, pleins = m.end(), None, None, 0
        t = _RE_JETON_NOM.match(texte, pos)
        if t and norm(t.group()) in TITRES_SET:  # « je m'appelle Mme Tazi » : le titre reste en clair
            pos = t.end()
            while pos < len(texte) and texte[pos] in " .":
                pos += 1
        premier = _RE_JETON_NOM.match(texte, pos)
        if premier and norm(premier.group()) in _PARLE_DU_NOM:
            continue
        if tiers and (not premier or _pas_un_mandataire(premier.group(), m.group())):
            continue
        while pleins < 3:
            t = _RE_JETON_NOM.match(texte, pos)
            if t and pleins and (norm(t.group()) in _SUITE_BANQUE or (t.group().islower() and norm(t.group()) in _PARLE_DU_NOM)):
                break
            if t and pleins and _suite_en_arabe(t.group(), pleins):
                break
            if not t or not _jeton_de_nom(t.group()) or not _libre(reserve, t.start(), t.end()):
                break
            debut = t.start() if debut is None else debut
            fin = t.end()
            pleins += 0 if norm(t.group()) in PARTICULES else 1
            if texte[fin:fin + 1] not in (" ", "\t") or texte[fin + 1:fin + 2] in ("", " "):
                break
            pos = fin + 1
        if debut is not None and pleins:
            trouves.append({"debut": debut, "fin": fin, "type": "NOM", "valeur": texte[debut:fin]})
            reserve.append((debut, fin))
    return trouves


# Se présenter sans le mot « nom ». Ces annonces sont faibles (« m3ak », « ana » servent à tout) : il faut la forme
# entière de la phrase, et un mot qui n'est ni un mot outil ni un état courant (« ana mrid bghit… »).
_SALUT = r"(?:^|[.!?\n,،]|\b(?:salam|slm|salut|slt|bonjour|bjr|bonsoir|hello|hi|alo|allo|سلام|السلام|عليكم)\b)\s*,?\s*"
_X = r"(?P<nom>[^\W\d_][\w'’\-]{2,}(?:[ \t]+[^\W\d_][\w'’\-]{2,})?)"
RE_PRESENTATION = [re.compile(r, re.IGNORECASE) for r in (
    _SALUT + r"(?:rah\s+)?(?:m3ak|m3akoum|m3akom|معاك|معاكم)\s+" + _X,                       # salam, m3akom X
    r"(?<![\w'’])(?:c['’ ]?est|cest|c|hada|hadi|ana|hna)\s+" + _X + r"\s+(?:li\s+)?(?:m3ak|m3akoum|m3akom)(?!\w)",  # c X m3ak
    _SALUT + r"(?:ana|hna|moi|انا|أنا)\s+" + _X + r"(?=\s+(?:w\s+)?(?:bghit|brit|bghina|kanbghi|3ndi|3andi|mn|men|بغيت|عندي)(?!\w))",  # ana X bghit
)]
_ETATS = {norm(m) for m in """mrid mrida 3yan 3yana m9elle9 m9al9a mzyan mzyana msafer msafra khdam khdama khddam client cliente klyan
nouveau nouvelle jdid jdida talib taliba etudiant etudiante mochkil mouchkil mochkila problem probleme dima deja 7ta hatta baqi ba9i
baqa ba9a mazal kont kant kunt kan ghir bohdi bou7di wahdi wa7di merra mra rajel bent weld bnt wld chi 7ed 7aja wa7ed wahed wa7da
m3allem fallah retraite retraitee marocain marocaine maghribi maghribia fransa casa 3lach 3lah kifach fin mnin imta kanhder kantkellem
kansewel kanswel nhar lyoum lbare7 ghedda sba7 bezaf chwia chwiya nit bessa7 bs7 walakin walaken 3reft ma3reft fhemt mafhemtch 9rit
drt jit mchit khlast sift tsenit tsnit bloquit da3 da3t tlaft sm7 sme7 sme7liya tele telephone direct responsable service agence
مريض مريضة خدام خدامة زبون زبونة ديما مازال غير واحد كنت مشكل مشكلة""".split()}


# ---------------------------------------------------------------------------
# Mots ordinaires : ni une annonce faible ni un modèle n'en font un nom (27 décembre 2026)
# ---------------------------------------------------------------------------
_ORDINAIRES = {norm(m) for m in mots_courants.CONNUS} | _ETATS
_AUSSI_DES_NOMS = {norm(m) for m in mots_courants.AUSSI_DES_NOMS}
_BORDS_DE_MOT = ",.;:!?()[]\"«»،؛…'’"
# « le Guichet », « ma Carte » : après un article ou un possessif français vient un nom commun, jamais une personne.
_ARTICLES = set("""le la les l un une des du au aux ce cet cette ces mon ma mes ton ta tes son sa ses notre votre nos vos
leur leurs""".split())
_RE_DERNIER_MOT = re.compile(r"([^\W\d_]+)['’]?[ \t]*$")


def _majuscule_sans_valeur(texte, debut, mot):
    """La majuscule du mot ne dit rien sur lui : première lettre d'une phrase (le clavier du téléphone la met tout
    seul), message entier écrit en majuscules, ou nom commun français après son article (« le Guichet »)."""
    lettres = [c for c in mot if c.isalpha()]
    if len(lettres) > 1 and all(c.isupper() for c in lettres):
        return not any(c.islower() for c in texte)
    avant = texte[:debut].rstrip(" \t")
    if avant == "" or avant[-1] in ".!?؟\n":
        return True
    m = _RE_DERNIER_MOT.search(texte[:debut])
    return m is not None and norm(m.group(1)) in _ARTICLES


def mot_ordinaire(texte, debut, fin):
    """Vrai si texte[debut:fin] est un mot ordinaire connu du projet (mots_courants.py, et les états courants ci-dessus)
    que le client n'a pas distingué par une majuscule : « deja », « mchit », « tahiyati », « ليا ».

    Le besoin, vu le 27 décembre 2026 avec les vrais modèles : XLM-R masquait « deja » dans « ana deja 3ndi compte »
    (le mot suit « ana », donc la copie à casse ciblée lui met une majuscule, et « Ana Deja » ressemble à un nom), et
    « ليا » dans « صيفط ليا الفلوس ». Sa confiance ne sépare rien : « Ana Deja » sort à 0,92, « Ana Tijani » à 0,96.
    Les listes faisaient la même erreur après une annonce faible : « ana vraiment w bghit… » masquait « vraiment ».
    Ce qui sépare un nom d'un mot ordinaire à cette place, c'est le vocabulaire.

    Trois garde-fous, parce qu'un nom en clair coûte plus cher qu'un mot masqué :
    - jamais un mot qui est aussi un prénom ou un nom (listes du projet, mots_courants.AUSSI_DES_NOMS) ;
    - jamais un mot écrit avec une majuscule au milieu d'une phrase : cette majuscule est le choix du client ;
    - la règle ne sert qu'aux annonces faibles et aux zones venues d'un modèle seul. Après « smiti » ou « je
      m'appelle », tout mot reste un nom."""
    mot = texte[debut:fin].strip(_BORDS_DE_MOT)
    if not mot:
        return False
    formes = {norm(mot)}
    tete, apostrophe, queue = mot.replace("’", "'").partition("'")
    if apostrophe and len(tete) <= 2 and queue:   # « l'agence », « d'accord » : le mot qui suit l'élision
        formes.add(norm(queue))
    if any(f in PRENOMS_SET or f in NOMS_SET or f in _AUSSI_DES_NOMS for f in formes):
        return False
    if not any(f in _ORDINAIRES or mots_courants.verbe_fabrique(f) for f in formes):
        return False
    return not any(c.isupper() for c in mot) or _majuscule_sans_valeur(texte, debut, mot)


def _presentations(texte, reserve):
    """« salam m3akom ouissal », « c ouissal m3ak », « salam ana ouissal bghit… » : un nom absent des listes."""
    trouves = []
    for regle in RE_PRESENTATION:
        for m in regle.finditer(texte):
            debut, fin = m.span("nom")
            mots = list(_RE_JETON_NOM.finditer(texte, debut, fin))
            pris = []
            for t in mots:
                n = norm(t.group())
                if (not _jeton_de_nom(t.group()) or n in PARTICULES and not pris or n in _ETATS or n in _SUITE_BANQUE
                        or n in _PARLE_DU_NOM or n in VILLES_FORMES or n in CUES_NOM
                        or mot_ordinaire(texte, t.start(), t.end())):   # « ana vraiment w bghit… », « m3ak ntsabtou »
                    break
                pris.append(t)
            if pris and _libre(reserve, pris[0].start(), pris[-1].end()):
                d, f = pris[0].start(), pris[-1].end()
                trouves.append({"debut": d, "fin": f, "type": "NOM", "valeur": texte[d:f]})
                reserve.append((d, f))
    return trouves


def _signature(texte, mots, i, fin_p):
    """Prénom connu en fin de message, après une ponctuation : « merci bcp, othmane », « …cordialement. Salma Tijani ».
    Renvoie l'indice du dernier mot de la signature, ou None."""
    avant = texte[:mots[i][1]].rstrip(" \t")
    if avant and avant[-1] not in ",.;:!?\n-—،؛":
        return None
    k = fin_p
    if k + 1 < len(mots) and _colles(texte, mots[k][2], mots[k + 1][1]) and _ressemble_a_un_nom(mots[k + 1][0]):
        k += 1
    if texte[mots[k][2]:].strip(" \t\n.,;!?،؛") != "":
        return None
    return k


# « slt c mehdi », « c'est salma », « ici othmane » : indices trop courts pour une recherche de sous-chaîne
# (« c » est dans « avec »), il faut le mot entier juste devant le prénom.
# « bnt fatima », « weld karim » : la filiation annonce aussi un prénom (le lieu, lui, est pris par _origines).
_RE_PRENOM_ANNONCE = re.compile(r"(?:^|[^\w'’])(?:c|cest|c['’ ]est|ici|hada|hadi|bnt|bent|bint|weld|wld|هذا|هذه|بنت|ولد)\s+$")


def _contexte_prenom(texte, debut):
    avant = texte[max(0, debut - 25):debut].lower()
    return any(c in avant for c in CONTEXTE_PRENOM_SEUL) or bool(_RE_PRENOM_ANNONCE.search(avant))


# Contextes « forts » : le nom qui suit est un nom de personne même s'il est
# inconnu des listes (« smiti Nouhaila Lahbabi », « je m'appelle … », « mon nom … »).
# Cela rattrape les familles A/B du jeu « noms inconnus » sans entraîner de modèle.
_RE_FIN_CONTEXTE_FORT = re.compile(
    r"(?:smit\w*|smiy\w*|je\s+m['’ ]?appelle|moi\s+c['’ ]?est|mon\s+nom|notre\s+nom|"
    r"اسمي|سميتي|الاسم)\s*[:\-–,]?\s*$",
    re.IGNORECASE,
)


# Signature : « signé … », « Cordialement, … », « … ici ». Ces mots introduisent aussi autre chose qu'un nom
# (« signé hier matin », « Casablanca centre ici ») : il faut en plus un indice que c'est une personne.
_RE_FIN_SIGNATURE = re.compile(r"(?:sign[ée]|cordialement)\s*[:\-–,]?\s*$", re.IGNORECASE)


def _signature_plausible(mots, texte, i, k, phrase_seule=False):
    """Un mot connu des listes, deux mots écrits avec une majuscule, ou (phrase_seule) deux mots qui forment à eux
    seuls le début de la phrase : « Bonjour, jalila bouziane ici ». Jamais une ville."""
    formes = [mots[j][0] for j in range(i, k + 1)]
    if any(f in VILLES_FORMES for f in formes):
        return False
    if any(f in PRENOMS_SET or f in NOMS_SET for f in formes):
        return True
    if phrase_seule and re.search(r"(?:^|[,.;:!?\n])\s*$", texte[:mots[i][1]]):
        return True
    return k > i and all(texte[mots[j][1]].isupper() for j in range(i, k + 1))


def _contexte_nom_fort(texte, debut):
    avant = texte[max(0, debut - 40):debut]
    return _RE_FIN_CONTEXTE_FORT.search(avant) is not None


def _lire_nom_apres_contexte_fort(mots, texte, i):
    """Un ou deux mots plausibles comme nom, juste après un contexte fort."""
    if not _ressemble_a_un_nom(mots[i][0]) or mots[i][0] in _PARLE_DU_NOM or mots[i][0] in _LIAISONS:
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
    # Une préposition arabe garde sa forme d'origine : normalisée, « على » deviendrait le prénom « علي ».
    mots = [(m.group() if m.group() in PREPOSITIONS_ARABES else norm(m.group()), m.start(), m.end()) for m in RE_MOT.finditer(texte)]
    trouves = _noms_apres_indice_fort(texte, reserve) + _presentations(texte, reserve)
    i = 0
    while i < len(mots):
        debut_mot = mots[i][1]
        if not _libre(reserve, mots[i][1], mots[i][2]):
            i += 1
            continue
        # Contexte fort : « smiti X Y », « je m'appelle X Y », « اسمي X Y » — même inconnu des listes.
        # On laisse les prénoms connus au parcours existant (il gère « sara el amrani », particules…).
        if (mots[i][0] not in TITRES_SET and mots[i][0] not in PRENOMS_SET
                and (_contexte_nom_fort(texte, debut_mot)
                     or _RE_FIN_SIGNATURE.search(texte[max(0, debut_mot - 40):debut_mot]))):
            k_fort = _lire_nom_apres_contexte_fort(mots, texte, i)
            if k_fort is not None and not _contexte_nom_fort(texte, debut_mot) \
                    and not _signature_plausible(mots, texte, i, k_fort):
                k_fort = None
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
                and _signature_plausible(mots, texte, i, i + 1, phrase_seule=True)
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
        if k is None:
            k = _signature(texte, mots, i, fin_p)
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
