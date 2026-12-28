"""
Mots ordinaires : tout ce qui n'est PAS un nom. Une seule liste, deux usages.

1. Les données d'entraînement (entrainement/generer_donnees.py). Le besoin, mesuré le 24 décembre 2026 : le premier
   modèle entraîné trouvait 59 noms sur 60, mais masquait aussi « tsar9at », « kat3tini », « ila », « voila ». Dans
   ses données, tout mot inhabituel était un nom. Il avait donc appris « mot que je ne connais pas = nom ».
   La solution : lui montrer des milliers de mots ordinaires, à toutes les places, y compris là où un nom pourrait
   être (« ana mrid », « c urgent », « merci bzaf »). Les verbes de darija sont fabriqués par morceaux
   (début + racine + fin : « kat » + « 3ti » + « ni »), parce qu'aucune liste ne peut contenir toutes leurs formes.

2. Le bouclier lui-même, depuis la version 3.9 (27 décembre 2026). Le besoin : un modèle NER voit encore un nom dans
   « ana deja 3ndi compte » ou « صيفط ليا الفلوس ». La solution : un mot ordinaire connu, écrit en minuscules, n'est pas
   un nom sur la seule parole d'un modèle (noms.mot_ordinaire). Les listes et les mots d'annonce ne sont pas
   concernés : après « smiti », tout mot reste un nom.
"""

RACINES_VERBES = """sr9 sre9 blok bloka 9t3 9te3 bdel beddel fhem khdem wsel wssel sift sifet khlles khelles 3ti jbed
dkhel khrej rje3 rjje3 tsenna 3eyyet 3ayet sowel sewwel jaweb 9elleb chouf dir gol goul mchi ji b9a tle3 hbet 7el sedd
kteb 9ra nsa 3ref bgha l9a ched 7et zid n9es 7seb khser rbe7 chri bi3 sellef redd 7awel jerreb telfen akhod khod 3awen
3awed sme3 hder tkellem skot g3ed nod n3es fi9 kemmel bda sala weqqef 7bes tfi ch3el sayeb sleh khesser 3tel tlef
dfe3 9bed 9bel rfed wafe9 sjjel msa7 7yed zreb tsaref sber nda safer tsab ban tferrej la3eb
refuza confirma valida annula activa desactiva telecharga connecta deconnecta recharga verifya modifya envoya signa
depoza retira transfera paya commanda livra reclama installa sauvgarda debloka scanna imprima clika tapa copia supprima
ajouta changea reserva rembourssa preleva debita credita facturi bugga planta updata""".split()
DEBUTS_VERBES = ["", "", "", "ka", "kan", "kat", "kay", "ta", "tan", "tat", "tay", "n", "t", "y", "t", "n", "ma ", "ma ka", "ghadi n",
                 "gha n", "bach n", "bach t", "ba9i ma "]
FINS_VERBES = ["", "", "", "t", "at", "o", "ou", "ti", "na", "tou", "ni", "k", "h", "ha", "hom", "ch", "tch", "ouch", "nich",
               "tini", "tiha", "nah", "naha", "tha", "tihom", "lich"]

DARIJA = """ila 3andi 3ndi 3ndek 3ndo 3ndha 3ndna 3ndkom 3ndhom 3andek 3ando 3andna haya hia hiya howa houwa homa hna
ntoma nta nti ana shno chno chnou achno ach 3lach 3lash kifach kifash fin finahoua fo9ach imta ch7al chkoun shkoun wach
wash bach bash 7it 7intach walakin walaini ama daba db lyoum lbare7 ghedda ghda 9bel dima 3amr ba9i mazal ba9a deja safi
wakha iyeh ah la lla walo walou chi bzaf bezzaf bzzaf chwiya chwya ktir 9lil kbir kbira sghir sghira jdid jdida 9dim
9dima l9dim l9dima zwin zwina khayb khayba mzyan mzyana mzyoud mzyouda na9es na9sa ghali ghalya rkhis rkhisa s3ib sahel
momkin darori mohim 3ajil wahed wa7ed wa7da jouj tlata rb3a khemsa setta 3echra khouti khoti khwatati wlad wladi drari
nas bnadem sa7bi sa7bti khoya khti mama bba lwalid lwalida rajli mrati weldi bnti 3ammi khali jeddi jedda jari jarti
flous lflous drahem floussi lkhedma khedma dar ddar lbit tomobil tran tram tobis lmdina l7ouma zen9a lbanka banka
lagence guichet lguichet lcarte lkarta lkart lcompte lcode lapplication lappli tilifoun telephone portable rqm numero
nmra message msg sms mail email lien site internet wifi reseau connexion conx forfait solde recharge facture factura
virement tahwil cheque chik credit kridi salaire khlsa taman frais plafond retrait depot opposition reclamation chikaya
dossier wra9 lwra9 contrat 3a9d tawqi3 signature rdv maw3id wa9t sa3a d9i9a nhar simana chhar 3am sebt l7ed tnin tlat
larb3 lkhmis jem3a sba7 3chiya lil mochkil mouchkil moshkil jawab so2al talab khata2 ghalat erreur bug bloque khasser
khdam khdama m7lola msdouda m3ettla mrid mrida 3yan 3yana fer7an fer7ana m9elle9 za3fan za3fana msafer msafra saken
sakna talib taliba mwddef mwddfa fellah tajer chomeur retraite salarie etudiant eleve prof ostad tbib mohandis chauffeur
3afak 3afakom chokran choukran merci thanks salam slm ahlan mar7ba bslama beslama tahiyati hello hi hey cc coucou bjr
bsr svp stp ok okay dac voila alors donc mais bon bref enfin vraiment normalement franchement wallah wlh inchallah
nchallah hamdoulah l7amdolilah iwa ewa yallah aji sir ma3lich dyali dyalek dyalo dyalha dyalna dyalkom dyalhom liya lik
lih liha lina likom lihom m3aya m3ak m3ah m3aha m3ana m3akom 3liya 3lik 3lih 3liha biya bik bih biha fiha fih menni mennek
mennou hadi hada hadak hadik hadou had dak dik douk kayn kayna kaynin makaynch kolchi koulchi ta7aja walakine gha ghir
bghit brit bghina baghi baghya kanbghi khassni khassek khasso khassha lazem ymken wa9ila b7al b7alla 7ta 7tta fo9 te7t
9eddam mora 7da wst berra ldakhel lfo9 hnaya tma lhih 9rib b3id dghya bchwiya mezyan bikhir labas la bas kidayr kidayra
urgent normal grave trop fini complet gratuit payant actif inactif valide expire disponible occupe ferme ouvert iban rib
swift pin otp cvv tpe gab dab app web net pc sim puce box fibre adsl 4g 5g giga data bonus promo offre code lcode ticket""".split()

PHRASES_DARIJA = ("lah ykhelik|lah y7fdek|lah yr7em lwalidin|barak lah fik|lah y3tik sa7a|ma kayn bas|machi mochkil|"
                  "sme7 liya|sm7 lia|chi 7aja|mn be3d|men ba3d|had chi|dak chi|kol nhar|kol chhar|bla sbab|bla frais|"
                  "ila bghito|ila bghiti|ila kan momkin|wach momkin|ma fhemtch|ma 3reftch|ma b9itch|mn lbare7|had simana|"
                  "simana li fatet|chhar li fat|nhar sebt|f lagence|f lapplication|f lguichet|f lcompte|3la lcarte|"
                  "ya rebbi|ya latif|safi baraka|wa7ed nhar|chi nhar|ta wa7ed|7ta wa7ed|koul merra|jouj merrat").split("|")

FRANCAIS = """je tu il elle nous vous ils veux voudrais souhaite peux pouvez arrive comprends attends recu envoye perdu
oublie bloquee debite preleve rembourse demande appelle ecris contacte confirme annule valide refuse accepte signe paye
adresse numero telephone compte carte code releve attestation justificatif domicile salaire agence conseiller conseillere
directeur directrice guichet distributeur application identifiant connexion probleme souci erreur reclamation
remboursement prelevement virement cheque especes devise dotation plafond decouvert agios credit pret immobilier
consommation assurance epargne livret placement facture abonnement forfait ligne fibre routeur debit reseau couverture
roaming recharge portabilite urgent normal grave impossible inadmissible inacceptable decu mecontent satisfait content
fidele nouveau nouvelle ancien ancienne etudiant etudiante eleve salarie salariee retraite fonctionnaire independant
commercant artisan medecin ingenieur professeur malade hospitalise absent voila alors donc mais bon bref enfin vraiment
normalement franchement toujours jamais encore deja bientot hier demain aujourd'hui matin soir semaine mois annee lundi
mardi mercredi jeudi vendredi samedi dimanche bonjour bonsoir salut merci cordialement respectueusement svp
pourquoi comment combien quand quel quelle depuis pendant avant apres avec sans pour contre chez dans sur sous entre
besoin aide question reponse retour suite rappel rendez-vous dossier contrat document piece copie original photo scan
montant somme solde frais taux duree mensualite echeance date delai jour heure minute client cliente titulaire
beneficiaire mandataire procuration signature opposition activation suspension resiliation cloture ouverture
problème réclamation prélèvement téléphone numéro chèque crédit déçu élève salarié retraité étudiant médecin déjà
bloquée reçu envoyé oublié débité prélevé remboursé validé refusé accepté signé payé hospitalisé désolé désolée""".split()

PHRASES_FRANCAIS = ("s'il vous plaît|bonne journée|bonne soirée|merci d'avance|merci beaucoup|bien à vous|en attente|"
                    "à l'étranger|en voyage|en déplacement|mot de passe|mise à jour|carte bancaire|compte courant|"
                    "service client|ce matin|hier soir|la semaine dernière|le mois dernier|depuis longtemps|au plus vite|"
                    "le plus tôt possible|pas normal|pas possible|toujours rien|aucune réponse|très déçu|vraiment déçu|"
                    "en double|par erreur|sans raison|de nouveau|tout de suite|en ligne|par mail|par téléphone").split("|")

ARABE = """حساب الحساب بطاقة البطاقة الكارط رصيد الرصيد تحويل التحويل شيك الشيك قرض فاتورة الفاتورة وكالة الوكالة موظف
الموظف مدير المدير مشكل مشكلة المشكل تطبيق التطبيق رمز الرمز رقم الرقم هاتف الهاتف عنوان العنوان طلب شكاية موعد اليوم غدا
البارح أمس دابا بزاف شوية واش علاش كيفاش فين شحال شكون شنو عافاك عافاكم شكرا خويا ختي ماما با الوالد الوالدة راجلي مراتي
ولدي بنتي صاحبي صاحبتي ليا ليك ليه ليها لينا ديالي ديالك ديالو ديالها عندي عندك عندو عندها بغيت بغينا كنبغي وصل وصلات
وصلوش صيفط صيفطات تسرقات ضاعت تبلوكات خدام خدامة مريض مريضة مسافر طالب طالبة متقاعد مهم مستعجل ضروري ممكن جديد جديدة
قديم قديمة كبير صغير هاد هادي هادا هاداك كاين كاينة ماكاينش كلشي غير باقي مازال ديما عمر أريد نريد أرجو المرجو من فضلكم
الفلوس الخدمة الدار الدري الناس السلام عليكم مرحبا أهلا تحياتي مع السلامة إن شاء الله الحمد لله والو شي حاجة نهار سيمانة
شهر عام الصباح العشية الليل جواب سؤال خطأ غلط كود انترنت ويفي ريزو رصيدي حسابي بطاقتي رقمي هاتفي عنواني طلبي""".split()

# États et humeurs, ajoutés le 28 décembre 2026 : ce qu'on dit de soi après « ana », « je suis », « انا » (« ana fahem »,
# « je suis inquiet », « انا مشغول »). C'est la place d'un nom dans une présentation courte, et rien d'autre que le mot
# ne dit lequel des deux c'est : le modèle doit en avoir vu beaucoup. Les mots de la partie 2b du jeu de test
# « présentations courtes » n'y sont pas, exprès : ils mesurent ce que le bouclier fait d'un mot qu'il ne connaît pas.
DARIJA += """fahem fahma 3aref 3arfa nasi nasya gales galsa wa9ef wa9fa raje3 raj3a kharej kharja na3es na3sa ji3an 3etchan
mertah mertaha mkhasem mwafe9 mwaf9a mt2ekked mt2ekkda mtassef mtassfa m3ettel mechghoul mechghoula 7ader 7adra ghayeb ghayba
mes2oul mes2oula skhoun bared wa3er wa3ra wa7di wa7dha b3da 3ad fissa3 bel3ani""".split()
FRANCAIS += """inquiet inquiète surpris surprise choqué choquée perdue coincé occupé occupée indisponible prêt prête jeune
seul seule sûr sûre certain certaine d'accord ravi ravie triste heureux heureuse furieux furieuse étonné étonnée gêné gênée
embêté obligé obligée concerné concernée intéressé intéressée célibataire divorcé divorcée veuf veuve chômeur commerçant
commerçante employé employée cadre ouvrier ouvrière infirmier infirmière enseignant enseignante avocat avocate comptable
gérant gérante entrepreneur étranger étrangère marocain marocaine résident résidente absente présent présente""".split()
ARABE += """ناسي جالس جالسة واقف راجع راجعة خارج ناعس جيعان عطشان مرتاح مرتاحة موافق موافقة متأكد متأكدة متأسف آسف معطل
مشغول مشغولة حاضر غايب مسؤول حزين قلقان تعبان تعبانة ساكن ساكنة مزيان مزيانة واعر بوحدي دغيا فيسع بعدا عاد""".split()

DEBUTS = {   # ce qui précède souvent un nom… et souvent un mot ordinaire
    "darija": ["ana", "ana", "c", "hna", "m3ak", "m3akom", "hada", "hadi", "salam ana", "slm c", "ana li", "rah", "rani",
               "wach", "ila", "salam", "slm", "bjr", "moi", "allo", "", "", ""],
    "mixte": ["ana", "c", "hna", "bonjour ana", "salam c", "slt c", "bjr", "moi", "", ""],
    "fr": ["je suis", "c'est", "ici", "bonjour je suis", "moi c'est", "c", "bonjour", "bonsoir", "moi", "", ""],
    "ar": ["انا", "أنا", "معاك", "معاكم", "هادي", "سلام", "السلام عليكم", "", ""],
}
FINS = {     # ce qui précède souvent une signature… et souvent un mot ordinaire
    "darija": ["chokran", "choukran", "merci", "tahiyati", "lah y7fdek", "salam", "", "", ""],
    "mixte": ["merci", "chokran", "cordialement", "", ""],
    "fr": ["merci", "cordialement", "bien à vous", "salutations", "", ""],
    "ar": ["شكرا", "تحياتي", "بارك الله فيكم", "", ""],
}

TOUS = {m.lower() for m in DARIJA + FRANCAIS + ARABE + RACINES_VERBES}

# --- Pour le bouclier -------------------------------------------------------------------------------------------------
# Les mots ci-dessus, plus chaque mot des expressions (« lah y3tik sa7a », « ila bghito », « merci d'avance »).
CONNUS = TOUS | {m.lower() for p in PHRASES_DARIJA + PHRASES_FRANCAIS for m in p.split()}
# Débuts et fins de verbe en un seul mot (« kat » + « 3ti » + « ni »). Les débuts à deux mots (« ma ka », « ghadi n »)
# n'ont pas leur place ici : le bouclier regarde un mot à la fois.
_DEBUTS_COLLES = tuple(sorted({d for d in DEBUTS_VERBES if " " not in d}, key=len, reverse=True))
_FINS_COLLEES = tuple(sorted(set(FINS_VERBES), key=len, reverse=True))
# Racines connues du bouclier seulement. Elles ne sont pas dans RACINES_VERBES pour que le générateur refasse, à
# l'octet près, les données qui ont servi à entraîner le modèle du 28 décembre 2026. Vues ce jour-là : le nouveau
# modèle prenait « bghit nefhem 3lach zado liya » pour un nom (0,99). « zad » est le passé de « zid ».
_RACINES_DU_BOUCLIER = frozenset("zad".split())
_RACINES = frozenset(RACINES_VERBES) | _RACINES_DU_BOUCLIER
# Mots ordinaires qui sont AUSSI un prénom ou un nom de famille porté au Maroc (« ghali » : cher, et Ghali ; « latif »
# dans « ya latif », et Latif ; « mchich » : mchi + ch, et Mchich). Le bouclier ne les rend jamais lisibles quand un
# modèle y voit un nom : dans le doute, masquer coûte moins cher que laisser passer un nom.
# N'y sont pas : « talib », « fellah », « tajer » (étudiant, agriculteur, commerçant). Après « ana », c'est presque
# toujours un état, et les listes les traitent déjà ainsi (listes._ETATS). Ni « hadi », « dima », « safi » : ces mots
# servent dans une phrase sur deux, le prénom est rare.
AUSSI_DES_NOMS = frozenset("latif ghali ghalya haya sghir kbir sahel barak banna mchich salah".split())


def verbe_fabrique(mot):
    """Vrai si le mot se découpe en début + racine + fin : « kat3tini », « mchit », « bdelt », « sowelt ».
    Une racine en « a » fait son passé en « i » devant la fin : nsa -> « nsit », bgha -> « bghiti », 9ra -> « 9rina ».
    Les racines de deux lettres (« ji ») ne sont pas découpées : « ta » + « ji » donne « taji », et Taji est un nom de
    famille. Mesuré le 27 décembre 2026 sur les 11 750 mots de noms inventés des données d'entraînement."""
    for debut in _DEBUTS_COLLES:
        if mot.startswith(debut):
            reste = mot[len(debut):]
            for fin in _FINS_COLLEES:
                if reste.endswith(fin):
                    racine = reste[:len(reste) - len(fin)]
                    if len(racine) >= 3 and (racine in _RACINES or (fin[:1] in ("t", "n") and racine[-1:] == "i"
                                                                       and racine[:-1] + "a" in _RACINES)):
                        return True
    # « nefhem », « tefhem », « yefhem » : la même forme que « nfhem », écrite avec une voyelle d'appui.
    if len(mot) > 4 and mot[0] in "nty" and mot[1] == "e" and mot[2] != "e":
        return verbe_fabrique(mot[0] + mot[2:])
    return False


def verbe(rng):
    """Une forme de verbe en darija : « kat3tini », « tblokat », « ma wselch ». Des milliers de combinaisons."""
    return rng.choice(DEBUTS_VERBES) + rng.choice(RACINES_VERBES) + rng.choice(FINS_VERBES)


def faute(rng, mot):
    """Une faute de frappe : lettre doublée, lettre oubliée ou deux lettres inversées (« adreesse »)."""
    if len(mot) < 5 or " " in mot:
        return mot
    i = rng.randrange(1, len(mot) - 1)
    x = rng.random()
    if x < 0.4:
        return mot[:i] + mot[i] + mot[i:]
    if x < 0.7:
        return mot[:i] + mot[i + 1:]
    return mot[:i] + mot[i + 1] + mot[i] + mot[i + 2:]


def mot(rng, langue):
    """Un mot ou une courte expression ordinaire, dans la langue du message."""
    x = rng.random()
    if langue == "ar":
        return rng.choice(ARABE)
    if langue == "fr":
        m = rng.choice(PHRASES_FRANCAIS) if x < 0.15 else rng.choice(FRANCAIS)
    elif langue == "mixte":
        m = rng.choice(FRANCAIS) if x < 0.45 else (verbe(rng) if x < 0.6 else rng.choice(DARIJA))
    else:
        m = verbe(rng) if x < 0.3 else (rng.choice(PHRASES_DARIJA) if x < 0.4 else (rng.choice(FRANCAIS) if x < 0.5 else rng.choice(DARIJA)))
    return faute(rng, m) if rng.random() < 0.06 else m


def phrase(rng, langue):
    """Un message entier fait de mots ordinaires, sans aucun nom. Le début et la fin imitent les places d'un nom."""
    morceaux = [rng.choice(DEBUTS[langue])] + [mot(rng, langue) for _ in range(rng.randint(1, 7))]
    if rng.random() < 0.3:
        morceaux += [rng.choice(FINS[langue]), mot(rng, langue)] if rng.random() < 0.6 else [rng.choice(FINS[langue])]
    texte = " ".join(m for m in morceaux if m)
    if rng.random() < 0.25:
        texte = texte.replace(" ", rng.choice([", ", ". ", " "]), 1)
    return texte
