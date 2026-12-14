# Données à protéger et leurs formats

Projet HIDEme — Groupe G6 — Marzak Khawla et Loukhmi Rayane
Version 0.3 — 5 décembre 2026 — à relire par Rayane

Ce fichier liste ce que le bouclier doit masquer.
Il sert de base aux règles (regex), aux listes, et à l'annotation du jeu de test.

Règle du projet : tous les exemples ci-dessous sont inventés. Aucune vraie donnée ne doit entrer dans ce dépôt.

Niveau de confiance de chaque format :
- **Vérifié** : source officielle ou source bancaire sérieuse.
- **Probable** : plusieurs sources concordantes, mais pas officielles.
- **Hypothèse** : à confirmer avant d'écrire la règle finale.

---

## 1. Vue d'ensemble

| # | Type | Étiquette | Format | Méthode de détection | Confiance |
|---|------|-----------|--------|----------------------|-----------|
| 1 | Nom et prénom | `[NOM_n]` | libre | listes + NER local | — |
| 2 | CIN | `[CIN_n]` | 1 à 2 lettres + 5 à 6 chiffres | regex + mot de contexte | Probable |
| 3 | Téléphone | `[TEL_n]` | 10 chiffres (0 + 9) ou +212 + 9 | regex | Vérifié |
| 4 | RIB | `[RIB_n]` | 24 chiffres | regex + clé | Vérifié (longueur) |
| 5 | IBAN | `[IBAN_n]` | MA + 2 chiffres + 24 chiffres = 28 | regex + clé mod 97 | Vérifié (longueur) |
| 6 | Carte bancaire | `[CARTE_n]` | 16 chiffres (13 à 19 possibles) | regex + Luhn | Vérifié |
| 7 | CNSS | `[CNSS_n]` | 9 chiffres | regex + mot de contexte | Probable |
| 8 | E-mail | `[EMAIL_n]` | texte@domaine.ext | regex | Vérifié |
| 9 | Date de naissance | `[DATE_n]` | jj/mm/aaaa et variantes | regex + mot de contexte | — |
| 10 | Adresse | `[ADRESSE_n]` | libre | listes (villes, quartiers) + NER local | — |

Le `n` dans l'étiquette numérote les occurrences dans un même message : `[NOM_1]`, `[NOM_2]`.

---

## 2. Fiche par type

### 2.1 Nom et prénom — `[NOM_n]`

- **Format** : libre. Un ou plusieurs mots.
- **Variantes** : latin (`Karim Alaoui`), arabe (`كريم العلوي`), arabizi (`krim 3alaoui`), particules (`El`, `Ait`, `Ben`, `Ould`, `Bent`).
- **Mots de contexte** : `smiti`, `ana`, `smiya dyali`, `je m'appelle`, `اسمي`, `M.`, `Mme`, `Si`, `Lalla`.
- **Exemples inventés** :
  - `smiti Karim Alaoui`
  - `ana Fatima Zahra Bennani`
  - `اسمي خديجة التازي`
- **Méthode** : listes de prénoms et noms marocains avec variantes, puis modèle NER local. Le NER est nécessaire : les listes ne couvrent jamais tout.
- **Piège** : certains prénoms sont aussi des mots courants (`Karim` = généreux, `Amal` = espoir).

### 2.2 CIN (carte nationale d'identité) — `[CIN_n]`

- **Format** : 1 ou 2 lettres, puis 5 à 7 chiffres. Longueur totale maximale : 8. Le premier chiffre n'est pas zéro. Les lettres indiquent la région de première délivrance (ex. A, AA, AC, AJ = Rabat ; K, KB = Tanger ; BX, DF, PK, PP, PS, PH, PZ = Marocains de l'étranger).
- **Observé sur document réel** : 1 carte comptée le 5 décembre 2026 → 2 lettres + 6 chiffres = 8 caractères. À confirmer sur 2 ou 3 autres cartes.
- **Regex de départ** : `[A-Za-z]{1,2}[1-9][0-9]{4,6}` (adaptée de django-localflavor).
- **Variantes** : majuscules ou minuscules (`bk123456`), espace ou tiret (`BK 123456`, `BK-123456`).
- **Mots de contexte** : `CIN`, `cin dyali`, `carte nationale`, `la carte`, `بطاقة`, `البطاقة الوطنية`, `CNIE`. Depuis le 14 décembre 2026, en mots entiers : `id`, `identifiant`, `bita9a`, `ta3rif` (« avec id BK123456 » sortait en clair).
- **Exemples inventés** : `BK123456`, `J456789`, `AB98765`.
- **Méthode** : regex + mot de contexte obligatoire. Sans contexte, `AB98765` peut être une référence de commande : il n'est pas étiqueté `[CIN_n]`, mais le filet de sécurité de l'API le masque en `[NUMERO_n]` (lettres collées aux chiffres seulement).
- **Confiance** : Probable, renforcé par 1 observation réelle. Format repris par plusieurs bibliothèques open source (django-localflavor, zellige.js, morocco-validator). Pas de page officielle trouvée qui donne le format noir sur blanc.
- **Source contradictoire** : Wikipédia décrit un numéro à 12 caractères (1 à 3 lettres + 6 chiffres + 2 chiffres de contrôle), sans citer de source. L'observation réelle (8 caractères) ne correspond pas. On garde le format à 8.
- **Point ouvert** : l'IDCS (registre national de la population) est un autre numéro, à 10 chiffres, aléatoire. Ce n'est pas la CIN. Hors périmètre de la version 1.

### 2.3 Téléphone — `[TEL_n]`

- **Format** : plan fermé à 10 chiffres. Indicatif pays +212. Numéro national à 9 chiffres. En national, on ajoute un 0 devant. Mobile : `06` et `07`. Fixe : `05`.
- **Variantes** : `0612345678`, `06 12 34 56 78`, `06.12.34.56.78`, `06-12-34-56-78`, `+212612345678`, `+212 6 12 34 56 78`, `00212612345678`, `212612345678`.
- **Mots de contexte** : `tel`, `tele`, `téléphone`, `numéro`, `rqm`, `رقم`, `whatsapp`, `appelez-moi`, `3ayet liya`.
- **Exemples inventés** : `0612345678`, `+212661234567`, `05 22 33 44 55`.
- **Méthode** : regex seule. Le format est assez précis.
- **Confiance** : Vérifié (plan de numérotation ANRT publié par l'UIT).
- **Piège** : Presidio voit `0612345678` comme une date. Une regex marocaine doit passer avant lui.

### 2.4 RIB — `[RIB_n]`

- **Format** : 24 chiffres. Découpage courant : 3 (banque) + 3 (ville ou agence) + 16 (compte) + 2 (clé). Le découpage interne varie selon la banque, mais le total fait toujours 24.
- **Variantes** : avec espaces par groupes (`007 780 0000123456789012 34`), sans espaces.
- **Mots de contexte** : `RIB`, `rib dyali`, `compte`, `numéro de compte`, `حساب`, `virement`, `virement l`.
- **Exemples inventés** : `007780000012345678901234`, `011519000001205000534921`, `230780001122334455667788`.
- **Méthode** : regex 24 chiffres + mot de contexte. La clé des 2 derniers chiffres permet une vérification.
- **Formule de la clé** : `clé = 97 - ((22 premiers chiffres × 100) mod 97)`. Testée sur 4 RIB d'exemple publiés par des banques et des validateurs : 4 sur 4 corrects. Pas de texte officiel trouvé, mais la formule est la même qu'en France.
- **Confiance** : Vérifié pour la longueur (HSBC, Sécurité sociale américaine). Probable pour la clé (4 exemples concordants).

### 2.5 IBAN — `[IBAN_n]`

- **Format** : `MA` + 2 chiffres de contrôle + les 24 chiffres du RIB = 28 caractères.
- **Variantes** : groupes de 4 (`MA64 0115 1900 0001 2050 0053 4921`), sans espaces, minuscules.
- **Mots de contexte** : `IBAN`, `virement international`, `depuis l'étranger`.
- **Exemples inventés** : `MA64011519000001205000534921`, `MA91007780000012345678901234`.
- **Méthode** : regex + contrôle modulo 97 (norme ISO 13616, même calcul pour tous les pays).
- **Confiance** : Vérifié pour la longueur (ABN AMRO). Point ouvert : une source dit que le Maroc n'est pas officiellement dans le registre IBAN. Les banques l'utilisent quand même. Pour le bouclier, cela ne change rien.

### 2.6 Carte bancaire — `[CARTE_n]`

- **Format** : 16 chiffres le plus souvent. 13 à 19 chiffres selon le réseau.
- **Variantes** : groupes de 4 (`4111 1111 1111 1111`), tirets, sans espaces.
- **Mots de contexte** : `carte`, `carte bancaire`, `CB`, `visa`, `mastercard`, `bloquer la carte`, `nbloqué la carte`, `بطاقة بنكية`.
- **Exemples inventés** (numéros de test publics, jamais réels) : `4111 1111 1111 1111`, `5500 0000 0000 0004`, `4242 4242 4242 4242`.
- **Méthode** : regex + algorithme de Luhn. Presidio le fait déjà bien.
- **Confiance** : Vérifié. Format international.
- **À masquer aussi** : la date d'expiration et le code à 3 chiffres s'ils suivent la carte.

### 2.7 CNSS — `[CNSS_n]`

- **Format** : 9 chiffres. Numéro unique, gardé toute la vie.
- **Variantes** : avec espaces (`123 456 789`).
- **Mots de contexte** : `CNSS`, `immatriculation`, `numéro cnss`, `الضمان الاجتماعي`, `sécurité sociale`, `AMO`.
- **Exemples inventés** : `123456789`, `987654321`, `456 789 123`.
- **Méthode** : regex + mot de contexte obligatoire. 9 chiffres seuls, c'est trop ambigu.
- **Confiance** : Probable, mais sources contradictoires. Deux guides disent 9 chiffres (wafir.ma, usekayn). Une autre page du même site wafir.ma dit « 8 ou 10 chiffres ». Pas de page CNSS officielle trouvée. À vérifier en comptant sur une attestation ou un bulletin de paie réel (sans recopier le numéro).
- **Décision provisoire** : la regex accepte 8 à 10 chiffres, avec mot de contexte obligatoire. On resserrera après vérification.
- **Point ouvert** : le numéro d'affiliation de l'employeur a un autre format. On ne le traite pas dans la version 1.

### 2.8 E-mail — `[EMAIL_n]`

- **Format** : `texte@domaine.ext`.
- **Variantes** : `hamid.berrada@example.ma`, `hamid_b@gmail.com`, écrit avec `(at)` ou ` arobase `.
- **Mots de contexte** : `email`, `mail`, `adresse mail`, `إيميل`.
- **Exemples inventés** : `hamid.berrada@example.ma`, `s.chraibi@example.com`, `nadia99@example.org`.
- **Méthode** : regex. Presidio le fait déjà bien.
- **Confiance** : Vérifié.
- **Piège** : Presidio marque aussi `hamid.be` et `example.ma` comme des URL. Il faut ignorer ces fausses alertes quand elles sont à l'intérieur d'un e-mail.

### 2.9 Date de naissance — `[DATE_n]`

- **Format** : `jj/mm/aaaa`, `jj-mm-aaaa`, `jj.mm.aaaa`, `aaaa-mm-jj`, `12 mars 1990`, `12 mars 90`.
- **Mots de contexte** : `né le`, `née le`, `date de naissance`, `mzyoud`, `mzyouda`, `ولدت`, `تاريخ الازدياد`, `3andi X ans`.
- **Exemples inventés** : `né le 12/03/1990`, `mzyoud f 05-11-1988`, `date de naissance 1995-07-21`.
- **Méthode** : regex de date + mot de contexte obligatoire.
- **Règle importante** : on ne masque pas toutes les dates. `mon rendez-vous du 12/03` doit rester lisible pour l'agent. Seule une date avec un contexte de naissance est masquée.

### 2.10 Adresse — `[ADRESSE_n]`

- **Format** : libre. Souvent : numéro + rue + quartier + ville.
- **Variantes** : `12 Derb Sultan, Casablanca`, `rue 5 n°12 hay riad rabat`, `zanqa 3 dar bouazza`, en arabe.
- **Mots de contexte** : `sakna f`, `saken f`, `kan sken f`, `adresse`, `l'adresse dyali`, `العنوان`, `rue`, `zanqa`, `derb`, `hay`, `lot`, `résidence`, `imm`, `appt`, `n°`.
- **Exemples inventés** : `12 Derb Sultan, Casablanca`, `Hay Riad, Rabat`, `résidence Al Amal imm 3 appt 7, Tanger`.
- **Méthode** : listes (villes, quartiers connus, mots `rue/derb/hay/zanqa`) + modèle NER local. C'est le type le plus difficile.
- **Piège** : une ville seule (`Casablanca`) n'est pas forcément personnelle. `je suis à Casablanca` n'identifie pas une personne. `sakna f 12 derb sultan casablanca` oui. On masque la ville seulement quand elle fait partie d'une adresse complète.
- **Exception (14 décembre 2026) : l'origine et le lieu de naissance.** `bnt asfi`, `weld casa`, `originaire de Safi`, `née à Fès`, `mzyouda f tanja`, `من مواليد وجدة` : la ville est rattachée à la personne, c'est le lieu de naissance d'une carte d'identité. Seule la ville est masquée, le mot qui l'annonce reste. `men`, `de`, `à` seuls ne suffisent pas (`jit men asfi`, `virement de Casablanca` restent lisibles). Limite : la ville doit être dans la liste.

---

## 3. Ordre de détection

L'ordre compte. Une regex trop large peut avaler une donnée voisine.

1. IBAN (28 caractères, le plus long).
2. RIB (24 chiffres).
3. Carte bancaire (13 à 19 chiffres, avec Luhn).
4. Téléphone.
5. CNSS (9 chiffres + contexte).
6. CIN.
7. E-mail.
8. Date de naissance (avec contexte).
9. Nom (listes puis NER).
10. Adresse (listes puis NER).

Les positions déjà masquées sont réservées. Une règle suivante ne peut pas les reprendre.

---

## 4. Ce que le bouclier ne doit PAS masquer

- Les mots de contexte eux-mêmes : `CIN`, `RIB`, `IBAN`, `Salam`. Presidio les marque comme organisations. Si on les masque, l'agent ne comprend plus la demande.
- Les villes seules, sans adresse.
- Les dates qui ne sont pas des dates de naissance.
- Les montants (`500 DH`).
- Les numéros de commande, de ticket, de colis. Leur format sera défini avec le cas d'usage.

---

## 5. Cas d'usage principal et numéros non personnels

**Décision (5 décembre 2026)** : le cas d'usage principal est le support client d'une banque. Le support télécom est le cas secondaire. Répartition visée dans le jeu de test : 80 % banque, 20 % télécom.

Pourquoi la banque : elle couvre les 10 types de données. La télécom n'en couvre que 5 ou 6. Si le bouclier marche pour la banque, il marche pour la télécom.

**Banque fictive : « Banque Atlas ».** Les vraies banques ont chacune leurs formats internes, que nous ne connaissons pas. Nous fixons donc nos propres formats. C'est une hypothèse de travail, à dire clairement dans le rapport.

Ces numéros ne sont **pas** des données personnelles. Le bouclier ne doit pas les masquer. Mais ils ressemblent aux données personnelles, donc ils servent de pièges dans le jeu de test.

| Numéro | Format Banque Atlas | Étiquette interne | Risque de confusion |
|--------|---------------------|-------------------|---------------------|
| Numéro client | `CL` + 8 chiffres (`CL12345678`) | `NUM_CLIENT` | Faible |
| Référence de virement | 12 chiffres (`202612050042`) | `REF_VIREMENT` | Avec un bout de RIB |
| Numéro de réclamation | `REC-` + 6 chiffres (`REC-004512`) | `NUM_RECLAMATION` | Faible |
| Numéro de chèque | 7 chiffres (`1234567`) | `NUM_CHEQUE` | Avec un CIN sans lettres, ou un CNSS |
| Code agence | 3 chiffres (`780`) | `CODE_AGENCE` | Avec le code banque du RIB |
| Numéro de contrat (télécom) | `CT` + 9 chiffres (`CT123456789`) | `NUM_CONTRAT` | Avec un CNSS, si les lettres manquent |

Règle : un numéro précédé de son mot de contexte (`client`, `réclamation`, `chèque`, `agence`, `contrat`) n'est pas masqué. Un numéro de 9 chiffres sans contexte est ambigu : on le laisse tel quel, et on le note dans les cas difficiles du jeu de test.

Numéros à masquer quand même, même s'ils sont « internes » : le numéro de carte (il identifie la personne) et tout numéro de compte.

---

## 6. Sources

- Téléphone : plan national de numérotage du Maroc, ANRT, publié par l'UIT — https://www.itu.int/dms_pub/itu-t/oth/02/02/T02020000900004PDFF.pdf
- RIB (24 chiffres, 3+3+16+2) : HSBC — https://www.hsbc.com.my/content/dam/hsbc/my/docs/help/important-information/morocco-bene-acc-length-notice.pdf ; US Social Security Administration — https://secure.ssa.gov/poms.Nsf/lnx/0202402297
- IBAN (28 caractères) : ABN AMRO — https://www.abnamro.nl/en/personal/payments/making-payments/international-transfer/morocco.html
- CNSS (9 chiffres, non officiel) : https://wafir.ma/fr/guide/cnss-tout-savoir-maroc-2026
- CIN (1–2 lettres + chiffres, max 8, non officiel) : django-localflavor PR #507 — https://github.com/django/django-localflavor/pull/507 ; préfixes régionaux : https://en.wikipedia.org/wiki/National_identity_card_(Morocco) (sans source citée) ; 1 observation réelle.
- CNSS, version « 8 ou 10 chiffres » (contradictoire) : https://wafir.ma/fr/cnss/portail-cnss-mon-compte
- IDCS (10 chiffres, hors périmètre) : guide RNP — https://lodj.ma/attachment/2320164
- Carte bancaire : algorithme de Luhn, norme ISO/IEC 7812.
- IBAN : contrôle modulo 97, norme ISO 13616.

---

## 7. Terminé quand

- [ ] Rayane a relu les 10 fiches et la section 5.
- [x] Cas d'usage principal choisi : banque.
- [x] CIN : format confirmé sur 1 document réel (2 lettres + 6 chiffres). À confirmer sur d'autres cartes.
- [ ] CNSS : longueur confirmée sur un document réel.
- [x] La formule de la clé RIB a été testée (4 exemples publics, 4 corrects).
- [ ] Le fichier est sur GitHub.