# HIDEme — comprendre tout le projet

> Document de travail — G6 (Khawla MARZAK, Rayane LOUKHMI)
> Objectif : pouvoir expliquer HIDEme de bout en bout, sans jargon non défini, en ~30 minutes de lecture.
> Tout ce qui est affirmé ici est vérifiable dans le dépôt ; les fichiers sont cités à chaque fois.

---

## 0. Comment lire ce document

Trois parcours possibles, selon le temps que tu as :

| Temps | Sections | Ce que tu retiens |
|---|---|---|
| **12 min** | 1, 2, 3, 8, 11 | Le problème, l'idée, le résultat, les limites. C'est le pitch de soutenance. |
| **22 min** | + 4, 5, 6, 7, 9, 10 | Le fonctionnement technique couche par couche et la mesure. |
| **30 min** | Tout | Tu peux répondre à n'importe quelle question du jury. |

Les sections 14 (questions/réponses) et 16 (feuille de route) se relisent la veille de la soutenance.

**Sommaire** — 1. Pitch · 2. Problème · 3. Idée centrale · 4. Architecture · 5. Couche 1 (règles) · 6. Couche 2 (listes) · 7. Couche 3 (NER) · 8. API · 9. Harnais de mesure · 10. Résultats · 11. Jeux de test · 12. Plateforme multi-agents · 13. Limites · 14. Questions du jury · 15. Mode d'emploi · 16. Feuille de route · 17. Glossaire · 18. Cinq phrases

---

## 1. HIDEme en soixante secondes

Une banque met un agent IA au service de ses clients. À chaque message, l'agent envoie le texte du client à un grand modèle de langage (LLM) qu'elle ne possède pas, n'héberge pas, et dont elle ne contrôle ni les logs, ni la juridiction, ni la durée de rétention. Or ce texte contient une CIN, un RIB, un téléphone, une adresse.

**HIDEme est un bouclier posé entre le client et le modèle.** Il remplace chaque donnée personnelle par une étiquette neutre mais typée :

```
Salam, smiti Karim Alaoui, CIN dyali BK123456, 3ayto liya 3la 0612345678.
        ↓
Salam, smiti [NOM_1], CIN dyali [CIN_1], 3ayto liya 3la [TEL_1].
```

Le modèle externe ne voit que la deuxième ligne. La correspondance `[NOM_1] → Karim Alaoui` reste **dans l'entreprise**, dans une table. Quand la réponse de l'agent revient, le bouclier remet les vraies valeurs : le client lit une réponse personnalisée, le modèle n'a jamais vu son identité.

C'est de la **pseudonymisation réversible**. Le projet ne consiste pas à « faire un filtre » : il consiste à construire le maillon manquant pour que ce filtre fonctionne sur du vrai texte marocain — darija, arabizi, arabe, français, souvent mélangés dans la même phrase — sans casser le service.

Le dépôt contient aujourd'hui **le bouclier complet (v3), son API, son harnais de mesure et ses jeux de test**. La plateforme multi-agents qui l'utilisera (RAG, outils MCP, orchestrateur) est cadrée et planifiée, mais pas encore codée : c'est la partie S9–S11 de la feuille de route.

---

## 2. Le problème, formulé pour être défendable

### 2.1 Une phrase

> **Une entreprise qui met un agent IA en production transmet, à chaque message, des données personnelles de ses clients à un modèle de langage qu'elle ne possède pas, qu'elle n'héberge pas, et sur lequel elle n'a aucun contrôle.**

Ce n'est pas un bug d'implémentation. C'est structurel :

| Fait | Conséquence |
|---|---|
| Le modèle est un service tiers ; l'agent ne peut pas raisonner sans l'appeler. | L'appel sort forcément de l'entreprise. |
| Le message du client **est** l'entrée du raisonnement. | Ce qui sort, c'est le message — donc les données qu'il contient. |
| Une donnée envoyée ne se rappelle pas. | Logs, cache, sous-traitants, entraînement éventuel : la sortie est **irréversible**. |
| Aucun petit modèle local n'a la qualité d'un grand modèle sur la darija. | Renoncer au LLM externe n'est pas réaliste pour une PME marocaine. |

D'où le faux dilemme que le projet refuse : **renoncer au LLM, ou renoncer à la maîtrise de ses données.**

### 2.2 Pourquoi c'est grave, et pourquoi c'est légal

Ce n'est pas la donnée isolée qui est dangereuse, c'est la **combinaison**. `CIN + téléphone + RIB` suffit à monter une usurpation d'identité ou à préparer un virement frauduleux par ingénierie sociale. Un LLM tiers conserve ces messages dans des logs dont on ne maîtrise ni la durée ni le pays.

Côté marocain, la loi 09-08 n'est pas un décor :

- **art. 60–61** — transfert vers un pays sans protection adéquate sans autorisation de la CNDP : 3 mois à 1 an d'emprisonnement et 20 000 à 200 000 DH ;
- **art. 58** — mesures de sécurité insuffisantes : mêmes peines ;
- **art. 52** — défaut de déclaration : 10 000 à 100 000 DH ;
- **art. 64** — personne morale : amendes doublées, saisie du matériel, fermeture possible.

Côté RGPD, la pseudonymisation est explicitement une mesure de sécurité appropriée (art. 32.1.a), le fournisseur LLM est un sous-traitant (art. 28), et le transfert reste un transfert (chapitre V).

> **Deux honnêtetés à garder :** le bouclier **ne rend pas conforme** (il ne remplace ni la déclaration CNDP, ni l'analyse d'impact, ni un avis juridique) ; et la pseudonymisation ne protège que si la table de correspondance est elle-même protégée. Sinon on a déplacé la fuite, pas supprimé.

### 2.3 Le verrou technique

La parade est simple à énoncer : *ne pas envoyer la donnée, envoyer un substitut qui garde le sens*. Sa seule condition : **savoir reconnaître la donnée dans le texte**. Et sur le terrain marocain, cette condition n'est pas remplie :

- Presidio, l'outil de référence, n'a **aucune entité** pour la CIN, le RIB ou le CNSS ;
- il ne lit ni la darija ni l'arabizi ;
- sa configuration par défaut est anglophone et **échoue en silence** : sur un message marocain, il renvoie une liste vide, sans erreur.

Ce silence est le vrai danger : il produit une **fausse conformité**. Brancher Presidio, voir le pipeline tourner et conclure « c'est couvert », c'est le pire des deux mondes — croire protéger ses clients et tout envoyer.

**L'ordre de l'argumentation compte.** Ouvrir par « Presidio ne détecte pas la CIN » fait entendre une lacune d'outillage (petit projet). Ouvrir par « chaque message de votre support envoie une CIN à un modèle hébergé à l'étranger » fait entendre un risque de conformité et d'image (projet qui a une raison d'exister). Même travail, réception opposée.

### 2.4 Trois portes de sortie, pas une

```
Client ──► [bouclier] ──► Agent ──► LLM (hors Maroc) ◄── RAG, outils MCP
             ▲               │
             │               └──► outils internes : reçoivent les vraies valeurs
             └── restauration à la sortie
```

1. **Entrée** — le message brut (le cas évident).
2. **Milieu** — la passerelle d'outils. Si l'agent manipule `[CIN_1]`, il faut le retraduire en `BK123456` avant l'appel à l'outil ; mais le **résultat** de l'outil (« Client Karim Alaoui, RIB 0117… ») repart vers le modèle s'il n'est pas masqué à son tour.
3. **Sortie / contexte** — le RAG peut renvoyer un document interne contenant les données d'un *autre* client ; la réponse finale et l'historique de conversation peuvent aussi les ré-exposer.

Un bouclier qui ne traite que la porte 1 est un filtre, pas un bouclier. C'est exactement la différence entre « utiliser Presidio » et « faire HIDEme ».

### 2.5 Le cas d'usage et le périmètre

**Cas principal : le support client d'une banque** (80 % du jeu de test), secondairement le télécom (20 %). Pourquoi la banque ? Parce qu'elle couvre les dix types de données ; si le bouclier marche pour la banque, il marche pour le télécom.

La banque est fictive (« Banque Atlas ») et les formats internes aussi. C'est une hypothèse de travail à dire clairement dans le rapport : les vraies banques ont des formats internes qu'on ne connaît pas.

Les dix types protégés, documentés un par un dans [donnees_a_proteger.md](donnees_a_proteger.md) :

| Type | Étiquette | Format | Méthode |
|---|---|---|---|
| Nom et prénom | `[NOM_n]` | libre | listes + NER |
| CIN | `[CIN_n]` | 1–2 lettres + 5–7 chiffres | regex + contexte |
| Téléphone | `[TEL_n]` | 10 chiffres, +212, 00212 | regex seule |
| RIB | `[RIB_n]` | 24 chiffres | regex + clé |
| IBAN | `[IBAN_n]` | `MA` + 2 + 24 = 28 | regex + mod 97 |
| Carte | `[CARTE_n]` | 13 à 19 chiffres | regex + Luhn |
| CNSS | `[CNSS_n]` | 8 à 10 chiffres | regex + contexte |
| E-mail | `[EMAIL_n]` | `texte@domaine.ext` | regex |
| Date de naissance | `[DATE_n]` | jj/mm/aaaa et variantes | regex + contexte |
| Adresse | `[ADRESSE_n]` | libre | listes (villes, quartiers) |

Et ce qu'il ne faut **pas** masquer, parce que le masquer casserait l'agent : les mots de contexte eux-mêmes (`CIN`, `RIB`), les villes seules (« je suis à Casablanca » n'identifie personne), les dates de rendez-vous, les montants, les numéros de commande ou de contrat. Ces valeurs « qui ressemblent » servent de **pièges** dans le jeu de test : elles mesurent le sur-masquage.

---

## 3. L'idée centrale : masquer sans perdre le sens

### 3.1 Pourquoi une étiquette typée, et pas un jeton neutre

On pourrait tout remplacer par `[MASQUÉ]`. Mauvaise idée : l'agent ne saurait plus s'il manipule un numéro de téléphone, une date ou une carte, et il ne pourrait plus choisir le bon outil ni poser la bonne question. `[TEL_1]` conserve le **type sémantique** sans conserver la valeur. C'est le compromis central du projet : assez d'information pour raisonner, pas assez pour identifier.

### 3.2 Le mécanisme d'aller-retour

```
texte brut
   │  detecter()            ← couches 1, 2, 3
   ▼
[ {debut, fin, type, valeur}, ... ]
   │  masquer()
   ▼
texte masqué  +  table {"[NOM_1]": "Karim Alaoui", ...}
   │
   ├──► le modèle externe ne reçoit QUE le texte masqué
   │
   ▼
réponse masquée du modèle
   │  restaurer(texte, table)
   ▼
réponse réelle pour le client
```

Trois propriétés à retenir :

1. **La table ne sort jamais** vers le fournisseur du modèle. C'est elle qui fait la valeur du dispositif — et c'est elle le nouveau point sensible.
2. **Le masquage est réversible à l'identique** : `restaurer(masquer(t).texte, table) == t`. C'est testable, et c'est ce que réclame le test T6 de la note de problème.
3. **Les positions sont calculées sur le texte d'origine**, pas sur une version nettoyée. C'est ce qui permet de découper proprement le texte en morceaux.

### 3.3 Ce que le bouclier ne fait pas

- Il ne **chiffre** pas le message : un LLM ne raisonne pas sur du chiffré.
- Il ne **anonymise** pas au sens fort : avec la table, on peut revenir aux personnes. C'est justement le but (le service doit rester personnalisé), mais cela signifie que la table doit être protégée comme une donnée personnelle.
- Il ne traite que le **texte**. Images, pièces jointes, messages vocaux : hors périmètre v1.
- Il ne **rend pas conforme** : c'est une mesure technique parmi d'autres.

---

## 4. L'architecture, en une image

```
                      hideme/bouclier.py   (orchestrateur des 3 couches)
                                │
        ┌───────────────────────┼────────────────────────┐
        ▼                       ▼                        ▼
  couche 1 : règles      couche 2 : listes        couche 3 : NER local
  regles.py              listes.py                ner.py
  CIN, TEL, RIB,         prénoms, noms,           XLM-RoBERTa
  IBAN, CARTE,           villes, quartiers,       (PER → NOM)
  CNSS, EMAIL, DATE      mots d'adresse
        │                       │                        │
        └───────────────────────┴────────────────────────┘
                                ▼
                    detecter() → entités triées
                                ▼
                    masquer() → texte + table
                                ▼
              hideme/api.py  (FastAPI : /masquer, /restaurer, /sante, /)
```

Le principe de composition est simple et c'est le cœur de l'ingénierie : **chaque couche reçoit les zones déjà prises par les précédentes et ne les touche pas.** Une zone réservée est une paire `(debut, fin)` ; la fonction `_libre()` vérifie qu'une nouvelle détection ne chevauche aucune zone réservée.

```python
# hideme/bouclier.py
def detecter(texte, ner=None):
    trouves = regles.detecter(texte)
    reserve = [(e["debut"], e["fin"]) for e in trouves]
    trouves += listes.detecter(texte, reserve)
    if ner is not None:
        for modele in (ner if isinstance(ner, (list, tuple)) else [ner]):
            reserve = [(e["debut"], e["fin"]) for e in trouves]
            trouves += modele.detecter(texte, reserve)
    return sorted(trouves, key=lambda e: e["debut"])
```

Pourquoi cet ordre ? Parce que les couches n'ont pas les mêmes forces :

| Couche | Force | Faiblesse | Rôle |
|---|---|---|---|
| Règles | précision quasi parfaite sur les formats fixes, explicable | aveugle au format libre | formats à forme reconnaissable |
| Listes | trouve les noms/lieux connus, gère les variantes d'écriture | rate tout nom inconnu | noms et adresses courants |
| NER | trouve les noms inconnus sans contexte | bruit, latence, dépendance à un modèle | rappel sur les noms |

Les erreurs des trois couches ne se recouvrent pas : c'est précisément pourquoi on les empile au lieu de chercher un modèle unique qui ferait tout.

### 4.1 Carte du dépôt

| Fichier | Rôle |
|---|---|
| [hideme/bouclier.py](../hideme/bouclier.py) | point d'entrée : `detecter`, `masquer`, `masquer_avec`, `restaurer` |
| [hideme/detecteurs/regles.py](../hideme/detecteurs/regles.py) | couche 1 : regex, contextes, clés de contrôle, masquage/restauration |
| [hideme/detecteurs/listes.py](../hideme/detecteurs/listes.py) | couche 2 : prénoms, noms, villes, quartiers, adresses |
| [hideme/detecteurs/ner.py](../hideme/detecteurs/ner.py) | couche 3 : modèle NER local (transformers ou GLiNER) |
| [hideme/api.py](../hideme/api.py) | API FastAPI + page de démo |
| [hideme/evaluation.py](../hideme/evaluation.py) | harnais de mesure (le même pour Presidio et pour HIDEme) |
| [tests/eval_bouclier.py](../tests/eval_bouclier.py) | mesure du bouclier sur un jeu JSONL |
| [tests/eval_ner.py](../tests/eval_ner.py) | banc d'essai des modèles NER |
| [data/generer_jeu_test.py](../data/generer_jeu_test.py) | générateur de messages annotés automatiquement |
| [data/annoter.py](../data/annoter.py) | transforme les messages manuels en JSONL |
| [Dockerfile](../Dockerfile) | image avec le NER, pour tourner partout |
| [docs/journal_evaluation.md](journal_evaluation.md) | toutes les mesures, dans l'ordre chronologique |

---

## 5. Couche 1 — les règles (formats fixes)

Ouvre [regles.py](../hideme/detecteurs/regles.py) : 214 lignes, aucune dépendance externe. C'est la couche la plus fiable et la plus explicable.

### 5.1 Trois idées, pas une

**Idée 1 — l'ordre du plus long au plus court, et la réservation des zones.**
Les règles s'appliquent dans un ordre précis. Une fois qu'une zone est prise, les règles suivantes ne peuvent plus la toucher. Sinon, les 24 chiffres d'un IBAN seraient repris comme un RIB, les 16 chiffres d'un RIB pourraient passer le test de Luhn et être pris pour une carte, un numéro de téléphone pour un CNSS, etc. L'ordre réel est :

1. IBAN (28 caractères) — clé obligatoire ;
2. RIB (24 chiffres) — clé correcte **ou** mot de contexte ;
3. RIB approximatif (20 à 24 chiffres) — contexte obligatoire (un client tape parfois 22 chiffres) ;
4. Carte (13–19 chiffres) — Luhn obligatoire ;
5. Téléphone — le format seul suffit ;
6. CNSS (8–10 chiffres) — contexte obligatoire ;
7. CIN — contexte obligatoire ;
8. E-mail — format seul ;
9. Date — contexte de naissance obligatoire.

**Idée 2 — le mot de contexte pour les formats ambigus.**
`AB98765` peut être une CIN ou une référence de commande. `123456789` peut être un CNSS ou un montant. Pour ces types, on exige un mot de contexte à proximité : `cin`, `carte nationale`, `بطاقة`, `identité`… La fenêtre est de 40 caractères avant et 20 après, en minuscules ([regles.py:108](../hideme/detecteurs/regles.py#L108)). Sans contexte, on ne masque pas. C'est un choix de **précision** assumé : mieux vaut rater une CIN sans contexte que masquer tous les numéros à 8 chiffres et rendre l'agent inutile.

**Idée 3 — la clé de contrôle quand elle existe.**
Quand un format possède une clé, on la vérifie. Une bonne clé = presque sûrement une vraie donnée, et cela permet de masquer **sans** mot de contexte, donc de rattraper les cas où le client a juste collé son RIB.

- **RIB** : `clé = 97 − ((22 premiers chiffres × 100) mod 97)`, testée sur 4 RIB publics ([regles.py:74](../hideme/detecteurs/regles.py#L74)).
- **IBAN** : norme ISO 13616 — on déplace les 4 premiers caractères à la fin, on remplace les lettres par des nombres (A=10…Z=35), le reste mod 97 doit valoir 1 ([regles.py:81](../hideme/detecteurs/regles.py#L81)).
- **Carte** : algorithme de Luhn ([regles.py:92](../hideme/detecteurs/regles.py#L92)).

### 5.2 Le détail qui compte : les chiffres arabes

Un client peut écrire `٠٦١٢٣٤٥٦٧٨`. Les regex ne connaissent que `0-9`. La solution est élégante :

```python
texte = texte_original.translate(_CHIFFRES_ARABES)
```

La table de traduction remplace chaque chiffre arabe-oriental par son équivalent ASCII. **La longueur ne change pas**, donc les positions `(debut, fin)` restent valables pour le texte d'origine. On détecte sur la copie, mais on découpe la valeur dans l'original : le texte masqué garde l'écriture du client.

### 5.3 Les pièges de format déjà rencontrés

| Piège | Pourquoi ça arrive | Traitement |
|---|---|---|
| RIB à 22 chiffres | le client recopie mal | règle 2 bis, 20–24 chiffres + contexte |
| Un bout de RIB qui passe Luhn | 16 chiffres consécutifs d'un RIB peuvent être valides | l'ordre IBAN → RIB → carte protège |
| Téléphone `+212 (0)6…` | forme internationale avec le zéro national | `(0)` toléré dans la regex |
| CIN en minuscules ou avec espace | saisie rapide | `re.IGNORECASE`, `[ -]?` |
| Date de rendez-vous | `12/03` n'est pas une naissance | contexte de naissance obligatoire |
| Numéro de contrat `CT123456789` | ressemble à un CNSS | les lettres `CT` bloquent la regex CNSS |

### 5.4 Le masquage, en dix lignes

```python
def masquer(texte, detections=None):
    detections = detecter(texte) if detections is None else sorted(detections, key=lambda e: e["debut"])
    table, compteurs, morceaux, pos = {}, {}, [], 0
    for e in detections:
        valeur = texte[e["debut"]:e["fin"]]
        etiquette = next((k for k, v in table.items()
                          if v == valeur and k.startswith(f"[{e['type']}_")), None)
        if etiquette is None:
            compteurs[e["type"]] = compteurs.get(e["type"], 0) + 1
            etiquette = f"[{e['type']}_{compteurs[e['type']]}]"
            table[etiquette] = valeur
        morceaux.append(texte[pos:e["debut"]])
        morceaux.append(etiquette)
        pos = e["fin"]
    morceaux.append(texte[pos:])
    return "".join(morceaux), table
```

Deux subtilités :

- **Une même valeur répétée réutilise la même étiquette.** Si « Karim Alaoui » apparaît deux fois, on obtient `[NOM_1]` deux fois et une seule entrée de table. C'est ce qui rend la restauration cohérente sur un fil de conversation.
- **Les compteurs sont par type** : `[NOM_1]`, `[NOM_2]`, mais `[TEL_1]`, `[CIN_1]`.
- **La restauration** est un simple `replace` de chaque étiquette par sa valeur ([regles.py:202](../hideme/detecteurs/regles.py#L202)). C'est volontairement simple — donc rapide et prévisible — mais cela suppose que le modèle ne fabrique pas d'étiquette inexistante (voir §12).

---

## 6. Couche 2 — les listes (noms et adresses)

Ouvre [listes.py](../hideme/detecteurs/listes.py). C'est la couche la plus « métier » : elle encode la connaissance du Maroc (prénoms, noms, villes, quartiers, mots d'adresse, variantes d'écriture).

### 6.1 Le problème que les règles ne peuvent pas résoudre

Un nom n'a pas de format. `Karim Alaoui`, `krim 3alaoui`, `كريم العلوي` désignent la même personne. Aucune regex ne peut décider qu'une suite de lettres est un nom sans une base de connaissances. La couche 2 est cette base.

### 6.2 Ce qu'elle contient

- **Prénoms** : environ 250 entrées latines, avec les variantes arabizi (`mohamed`, `mo7amed`, `m7amed`, `simo`…) et la liste arabe correspondante.
- **Noms de famille** : quelques centaines, avec les particules (`el`, `al`, `l`, `ait`, `ben`, `bent`, `ould`, `bou`, `abou`, `ibn`).
- **Noms composés** : `ait ahmed`, `ben youssef`, `el idrissi`, `fatima zahra`… pour ne pas couper un nom en deux.
- **Titres** : `m`, `mme`, `si`, `lalla`, `dr`, `السيد`…
- **Villes** : 45 lignes, chacune avec ses variantes latines, arabizi, arabes (`casablanca`, `casa`, `kazablanka`, `الدار البيضاء`…).
- **Quartiers** : environ 60, avec les mêmes variantes (`maarif`, `المعاريف`, `hay riad`, `حي الرياض`…).
- **Mots d'adresse** : `rue`, `zanqa`, `derb`, `hay`, `résidence`, `bd`, et leurs équivalents arabes.
- **Mots-outils** : la liste des mots qui ne sont **jamais** un nom de famille (`dyal`, `bghit`, `salam`, `merci`, `wach`…). C'est elle qui empêche de coller « Alaoui bghit » ensemble.

### 6.3 La normalisation, clé de la robustesse

```python
def norm(mot):
    mot = mot.lower()
    mot = unicodedata.normalize("NFD", mot)
    mot = "".join(c for c in mot if unicodedata.category(c) != "Mn")  # accents
    mot = mot.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    mot = _TASHKEEL.sub("", mot)  # voyelles courtes arabes, tatweel
    return mot
```

On normalise **pour comparer**, jamais pour masquer : le texte affiché garde l'écriture du client. C'est la même philosophie que pour les chiffres arabes.

### 6.4 Les adresses d'abord, les noms ensuite

Détail contre-intuitif mais essentiel : **on détecte les adresses avant les noms**. Pourquoi ? Parce que les rues portent souvent des noms de personnes : « avenue Yacoub El Mansour », « rue Ibn Sina ». Si on cherchait les noms d'abord, on masquerait le nom de la rue comme un nom de personne, et l'adresse serait incomplète.

Quatre regex d'adresse, dans cet ordre ([listes.py:336](../hideme/detecteurs/listes.py#L336)) :

1. mot d'adresse + … + ville connue (`12 zanqat Atlas, Maarif, Casa`) ;
2. mot d'adresse + … + quartier connu ;
3. numéro + mot de rue (`12 rue Ibn Sina`) ;
4. quartier connu + ville connue (`Maarif Casa`).

La regex s'arrête à la ponctuation forte (`. ; ! ?` retour à la ligne) : elle ne traverse pas une phrase.

### 6.5 Comment un nom est reconnu

Le texte est découpé en mots (lettres/chiffres, pour l'arabizi), chaque mot normalisé, puis on scanne avec quatre stratégies :

1. **Titre + nom** : « Mme Bennani », « Si Mohamed » → le titre n'est pas masqué, le nom l'est.
2. **Nom + prénom** : « BENNANI KHADIJA », ordre fréquent sur les documents.
3. **Prénom + nom** : « Karim Alaoui ».
4. **Prénom seul avec contexte** : « smiti Karim », « je m'appelle Karim ». Et si un mot inconnu plausible suit, il est pris comme nom de famille : « voila le nom hind berkani » → `hind berkani`.

La condition `_colles()` impose que seuls des espaces ou un tiret séparent deux mots : `Karim, Alaoui` n'est pas un nom complet, `Karim Alaoui` oui.

Les limites sont assumées et écrites dans le fichier :

- un nom absent des listes n'est pas trouvé → rôle de la couche 3 ;
- une ville seule n'est jamais masquée (« je suis à Casablanca » n'identifie personne) ;
- « Amal », « Karim », « Nour » sont aussi des mots courants → sans contexte, on ne masque pas.

### 6.6 Ce que la couche 2 a changé, mesuré

Sur le jeu généré de 50 messages : v1 (règles seules) = **69 %** de rappel, 22 fuites (toutes des noms et adresses). v2 (règles + listes) = **100 %**, 0 fuite. C'est la démonstration que les formats fixes ne suffisent pas : le nom est la donnée la plus fréquente et la plus difficile.

---

## 7. Couche 3 — le NER local

Ouvre [ner.py](../hideme/detecteurs/ner.py). Le NER (*Named Entity Recognition*) est un petit classifieur de mots, pas un grand modèle de langage : un BERT/XLM-R de quelques centaines de Mo, qui étiquette chaque token en PER / LOC / ORG / MISC.

### 7.1 Pourquoi elle est indispensable

Le cas qui a motivé la couche 3 est écrit noir sur blanc dans le journal :

> « Ettalbi Soufiane » — nom inconnu des listes, placé **avant** le prénom, sans aucun mot de contexte.

Aucune règle, aucune liste ne peut le trouver. Sur le jeu « noms inconnus » (45 messages, 45 noms de famille absents des listes), la v2.2 ne trouvait que **9 noms sur 45 (20 %)**. Dès que le nom est inconnu et le prénom aussi, ou qu'il n'y a pas de contexte, tout passe. C'est le cas réel d'une banque qui reçoit des clients aux noms rares.

**La couche 3 n'est donc pas un bonus : c'est elle qui tient la promesse « masquer les noms qu'on ne connaît pas ».**

### 7.2 Le modèle retenu, et pourquoi

`Davlan/xlm-roberta-base-ner-hrl` — XLM-RoBERTa, 10 langues dont l'arabe et le français, seuil de confiance 0,5, sur CPU.

Le choix a été fait après un banc d'essai de 7 modèles sur deux jeux (généré 50 messages / manuel 62 messages). Résumé ([journal_evaluation.md](journal_evaluation.md)) :

| Modèle | NER seul (généré / manuel) | Fausses alertes | Bouclier + NER | ms/msg |
|---|---|---|---|---|
| **XLM-R (retenu)** | 82 % / 70 % | 3 / 1 | **100 % / 100 %** | 142–234 |
| DarijaBERT-arabizi | 71 % / **87 %** | 3 / 1 | 100 % / 99 % | 132–136 |
| mBERT | 82 % / 52 % | 5 / 1 | 100 % / 99 % | 133–135 |
| GLiNER zéro-shot | 82 % / 87 % | **26 / 25** | 100 % / 100 % | 337–352 |
| darija-ner | 76 % / 52 % | 17 / 17 | 100 % / 100 % | 170–181 |
| MoRoBERTa | 0 % | 0 | — | dépôt sans tête NER |
| NER_Darija_MAR_FSBM | 0 % | 0 | — | étiquettes non nommées |

Décision : XLM-R, **noms seulement**. C'est le seul modèle à zéro fuite **avec seulement 1 fausse alerte** sur le jeu manuel — GLiNER et darija-ner sont aussi à zéro fuite, mais avec 25 et 17 fausses alertes, ce qui rend l'agent inutilisable. Il attrape « Ettalbi Soufiane » et reste sous l'objectif de 300 ms. La variante « le NER propose aussi des adresses » a été testée puis **rejetée** : elle masquait 8 villes seules à tort sur le jeu généré, 3 sur le manuel, et ne trouvait aucune adresse complète. Les adresses restent donc aux listes.

Réserve honnête : l'avantage sur DarijaBERT-arabizi tient à **un seul nom** sur 23. Ce n'est pas statistiquement significatif. DarijaBERT est meilleur seul sur l'arabizi (87 % contre 70 %) ; la piste v3.1 est de faire tourner les deux modèles en union (`--ner modèle1 modèle2`), au prix d'un temps doublé et de fausses alertes additionnées.

### 7.3 Le pipeline, concrètement

```python
self.pipe = pipeline("token-classification", model=modele,
                     aggregation_strategy="simple", device=-1)  # -1 = CPU
```

Puis, pour chaque span brut :

1. **seuil** : on jette tout ce qui est sous 0,5 (`score < self.seuil`) ;
2. **mapping** : `PER`, `PERS`, `PERSON`, `B-PER` → `NOM` ; `LOC`, `GPE`, `ADDRESS` → `ADRESSE` **seulement** si `adresses=True` (désactivé par défaut) ; tout le reste est ignoré ;
3. **nettoyage** : on retire espaces et ponctuation en bord de span (`" Karim Alaoui,"` → `"Karim Alaoui"`) ;
4. **fusion** : deux spans voisins du même type séparés par un seul espace sont fusionnés (« Ettalbi » + « Soufiane » → « Ettalbi Soufiane ») ;
5. **réservation** : on ne garde que ce qui ne chevauche pas les zones déjà prises par les couches 1 et 2.

Le point 5 est crucial : si les règles ont déjà masqué `BK123456` comme CIN, le NER ne peut pas le reprendre comme un nom. Chaque couche voit ce que les précédentes ont laissé.

### 7.4 Les limites du NER, à connaître

- **Rappel inégal selon l'écriture** : 82 % sur le généré, 70 % sur le manuel ; l'arabe et l'arabizi sont plus durs que le latin.
- **Il reste 14 noms ratés sur 45** dans le jeu noms inconnus (v3), et 2 fausses alertes.
- **Fenêtre de 512 tokens** : un message très long est tronqué par le pipeline, donc les entités de la fin peuvent échapper. À mentionner comme limite, et à traiter par découpage en phrases si un jour le besoin apparaît.
- **Dépendance lourde** : `torch` + `transformers` (~200 Mo à 1 Go). Sur le Mac Intel de Khawla (Python 3.13), `torch` ne s'installe pas : le bouclier y tourne en v2.2. D'où le Dockerfile, qui embarque la v3 et le modèle pré-téléchargé.

---

## 8. L'API et le cycle de vie d'une conversation

Ouvre [api.py](../hideme/api.py). C'est le visage du bouclier : une API FastAPI de 181 lignes, avec une page de démonstration.

### 8.1 Les routes

| Route | Entrée | Sortie | Rôle |
|---|---|---|---|
| `GET /` | — | page HTML | démo en 5 étapes |
| `GET /sante` | — | `{ok, version_bouclier, ner, modeles_ner, tables_en_memoire}` | état du service |
| `POST /masquer` | `{"texte": "..."}` | `{id, texte_masque, entites, version, ms, table?}` | masque et mémorise |
| `POST /restaurer` | `{"texte": "...", "id": "..."}` | `{texte}` | restaure via la table |

Deux modes de restauration, et c'est un choix d'architecture :

- **avec `id`** : la table reste côté serveur, en mémoire, sous un identifiant de 12 caractères hexadécimaux. Le client (l'orchestrateur) ne reçoit que l'identifiant et le texte masqué.
- **avec `table`** : le client fournit la table lui-même. Utile pour les tests, le débogage, ou une architecture sans état.

En production, on met `HIDEME_RENVOYER_TABLE=0` : la table n'est plus renvoyée dans la réponse de `/masquer`. Dans la démo, elle est renvoyée pour montrer les deux colonnes « ce que le modèle voit » / « ce qui reste dans l'entreprise ».

### 8.2 La table en mémoire : ce qu'il faut savoir

```python
TABLES = {}            # id -> {"table": {...}, "t": heure de création}
DUREE_TABLE_S = 3600   # une heure
```

- Chaque appel à `/masquer` nettoie les tables de plus d'une heure.
- **Redémarrer le serveur perd toutes les tables** : les conversations en cours ne sont plus restaurables.
- **Avec plusieurs workers uvicorn, chaque worker a sa propre mémoire** : un `/restaurer` peut tomber sur le mauvais worker et renvoyer 404. En production : un seul worker, ou un stockage partagé (Redis) avec chiffrement.
- **Aucune authentification** sur l'API : c'est une API de démo, pas un service exposé.

Ces points ne sont pas des détails : ce sont les questions « et en production ? » du jury. La bonne réponse est « la table est le point sensible, elle doit être chiffrée, à accès restreint, avec une durée de vie courte ; le reste n'est que du transport ».

### 8.3 Les variables d'environnement

| Variable | Défaut | Effet |
|---|---|---|
| `HIDEME_NER` | `1` si `torch` est importable, sinon `0` | charge la couche 3 |
| `HIDEME_NER_MODELE` | `Davlan/xlm-roberta-base-ner-hrl` | modèle Hugging Face |
| `HIDEME_NER_MODELE2` | — | second modèle, en union (v3.1) |
| `HIDEME_NER_SEUIL` | `0.5` | seuil de confiance (plus bas = plus de rappel, plus de bruit) |
| `HIDEME_RENVOYER_TABLE` | `1` | renvoyer la table dans `/masquer` |

La version annoncée par `/sante` suit ce qui est chargé : `2.2` sans NER, `3` avec un modèle, `3.1 (union)` avec deux.

### 8.4 La page de démonstration

Elle raconte le produit en cinq étapes, et c'est un excellent support de soutenance :

1. le client écrit (darija, arabizi, français, arabe) ;
2. ce que le modèle externe reçoit (texte masqué + étiquettes détectées) ;
3. ce qui reste dans l'entreprise (la table, en JSON) ;
4. la réponse de l'agent, écrite avec les étiquettes ;
5. ce que le client voit après restauration.

Le temps de traitement en millisecondes est affiché à l'étape 2.

### 8.5 Le Dockerfile

```dockerfile
FROM python:3.12-slim
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install transformers sentencepiece protobuf fastapi "uvicorn[standard]"
RUN python -c "from transformers import pipeline; pipeline('token-classification', model='...')"
```

Le modèle est téléchargé **à la construction** : le conteneur n'a plus besoin d'internet ensuite. C'est ce qui permet de faire tourner la v3 sur n'importe quelle machine, y compris le Mac Intel où `torch` ne s'installe pas, et de mesurer dans un environnement identique à celui du jury.

---

## 9. Le harnais de mesure — comment on prouve

Ouvre [hideme/evaluation.py](../hideme/evaluation.py). C'est peut-être la pièce la plus importante du projet : **sans mesure, un détecteur n'est qu'une opinion.** Le même code sert pour Presidio et pour HIDEme, donc la comparaison est juste.

### 9.1 Le format des données

Un fichier JSONL, une ligne par message :

```json
{"id": 2001, "domaine": "telecom", "langue": "fr", "famille": "B",
 "texte": "Bonjour, ma facture du contrat CT601895559 est trop élevée. Mon numéro est +212797114710, mon nom zakariya daifi.",
 "entites": [{"debut": 86, "fin": 99, "type": "TEL", "valeur": "+212797114710"},
             {"debut": 109, "fin": 123, "type": "NOM", "valeur": "zakariya daifi"}],
 "pieges":  [{"debut": 31, "fin": 42, "type": "NUM_CONTRAT", "valeur": "CT601895559"}]}
```

- `entites` : ce que le bouclier **doit** masquer.
- `pieges` : ce qui **ressemble** à une donnée mais n'en est pas (numéro de contrat, ville seule, montant, date de rendez-vous). Ils mesurent le sur-masquage.
- `debut` / `fin` : positions exactes, calculées par le générateur, jamais à la main.

### 9.2 La règle de correspondance

Une prédiction et une entité se rencontrent si elles se chevauchent, même partiellement. Pour chaque entité attendue :

| Cas | Définition | Interprétation |
|---|---|---|
| **bon type** | une prédiction du bon type couvre ≥ 50 % de l'entité | détection sémantiquement correcte |
| **masqué** | l'union des prédictions couvre ≥ 90 % de l'entité | la donnée ne fuit pas |
| **partiel** | couverture entre 0 et 90 % | fuite partielle |
| **raté** | aucune prédiction ne la touche | **fuite** |

Pour chaque prédiction :

- elle touche une entité → vrai positif (ou mauvais type) ;
- elle touche un piège → **fausse alerte grave** : l'agent perd une information utile ;
- elle ne touche rien → autre fausse alerte (souvent un mot de contexte pris pour un nom).

### 9.3 Les trois métriques, et pourquoi il y en a trois

```
rappel strict   = bon type / attendu
rappel masquage = masqué / attendu        ← ce qui compte pour la sécurité
précision       = bon type / prédictions  ← ce qui compte pour l'utilisabilité
```

- Le **rappel de masquage** est la métrique de sécurité : une donnée non couverte est une fuite.
- Le **rappel strict** est la métrique de qualité : le bon type permet à l'agent de raisonner.
- La **précision** est la métrique de service : trop de fausses alertes et l'agent ne comprend plus la demande.

C'est pour cela qu'on ne peut pas se contenter d'un seul chiffre. Un détecteur qui masque tout a 100 % de rappel et 5 % de précision : il protège parfaitement et ne sert à rien.

### 9.4 Ce que le harnais ne mesure pas

- Il mesure la **détection**, pas l'effet sur la tâche de l'agent (c'est le test T5, pas encore fait).
- Il ne vérifie pas la **restauration** à l'identique (test T6, partiellement fait).
- Il ne teste pas les **attaques** (injection de prompt, fuite par outil, RAG, historique) — test T7.
- Il ne donne pas d'**intervalle de confiance** : sur 45 ou 62 messages, les entités rares (CNSS, adresse) ont des marges énormes. Il faut le dire, pas le cacher.

### 9.5 Les commandes

```bash
# bouclier v2 (règles + listes) sur le jeu généré
python tests/eval_bouclier.py --details

# sur un autre jeu, avec sortie JSON pour le rapport
python tests/eval_bouclier.py --fichier data/jeu_test_manuel.jsonl --json docs/eval_bouclier_manuel.json

# bouclier v3 : ajoute le NER (télécharge le modèle au premier lancement)
python tests/eval_bouclier.py --ner --fichier data/jeu_test_noms_inconnus_45.jsonl

# union v3.1
python tests/eval_bouclier.py --ner Davlan/xlm-roberta-base-ner-hrl Oelbourki/ner-DarijaBERT-arabizi --seuil 0.3
```

Le script affiche toujours **deux tableaux** : la couche 2 seule, puis le bouclier complet. C'est ce qui permet de dire « le NER fait passer de 9 à 31 noms trouvés sur 45 » — la comparaison est dans la même exécution, sur les mêmes données.

---

## 10. Les résultats, et comment les lire

Tout est dans [journal_evaluation.md](journal_evaluation.md). Voici la synthèse, avec la lecture critique qui va avec.

### 10.1 La chronologie

| Date | Version | Jeu | Données | Rappel | Précision | Fuites | Fausses alertes |
|---|---|---|---|---|---|---|---|
| 05/12 | Presidio seul (fr) | généré 50 | 71 | 48 % | 28 % | 21 | 60 |
| 05/12 | Presidio seul (en) | généré 50 | 71 | 51 % | 19 % | 16 | 99 |
| 09/12 | v1 règles | généré 50 | 71 | 69 % | 100 % | 22 | 0 |
| 09/12 | v2 règles + listes | généré 50 | 71 | 100 % | 100 % | 0 | 0 |
| 10/12 | v2 | manuel | 59 | 86 % | 94 % | 5 | 0 |
| 10/12 | v2.1 | manuel | 59 | 95 % | 97 % | 1 | 0 |
| 10/12 | v2.1 | **messages bruts de Khawla** | 10 | **50 %** | 83 % | 4 | 0 |
| 10/12 | v2.2 | messages bruts de Khawla | 10 | 100 % | 100 % | 0 | 0 |
| 10/12 | v2.2 | manuel | 59 | 98 % | 100 % | 1 | 0 |
| 11/12 | **v3** (XLM-R) | noms inconnus 45 | 85 | **80 %** (79 % masquage) | **92 %** | 14 noms | 2 |

### 10.2 Ce que raconte cette chronologie

**Le baseline Presidio est le chiffre qui justifie le projet.** 48 % de rappel, 28 % de précision, 21 fuites pour 71 données attendues et 60 fausses alertes. Autrement dit : Presidio rate une donnée sur deux et se trompe deux fois sur trois quand il détecte. Sur la CIN, le RIB et le CNSS, il n'a **aucune entité dédiée** : les rares fois où il les attrape, c'est par accident et avec le mauvais type (organisation, date), ce qui ne permet pas à l'agent de raisonner correctement. Ce n'est pas un avis, c'est une mesure reproductible avec le même harnais.

**v1 → v2 : le nom est le vrai problème.** Les règles seules montent à 69 % et laissent 22 fuites, toutes des noms et des adresses. Les listes font passer à 100 % sur le jeu généré. C'est la démonstration que les formats fixes ne suffisent pas.

**Le jeu généré est trop facile — et il faut le dire.** Il est fabriqué par gabarits, avec des prénoms et des noms qui ressemblent beaucoup à ceux des listes. Le 100 % est donc attendu, et il ne prouve **pas** la généralisation : c'est un test de non-régression, pas une mesure de performance réelle. Les vrais tests sont les jeux manuels et les noms inconnus.

**Le choc des messages bruts de Khawla (50 %) est la meilleure preuve d'honnêteté du projet.** Les messages écrits par le générateur et relus par les auteurs ne ressemblent pas aux vrais messages : RIB à 22 chiffres, « smito » au lieu de « smiti », nom inconnu après un prénom, « voila les donnees… ». Trois corrections plus tard, v2.2 fait 100 % sur ces mêmes messages — mais **ces corrections ont été faites après avoir vu les messages**, donc ce 100 % n'est pas une mesure indépendante. C'est écrit dans le journal, et c'est exactement ce qu'un jury veut entendre.

**v3 : la couche qui tient la promesse.** Sur les 45 noms inconnus, v2.2 n'en trouvait que 9 (20 %). v3 en trouve **27 entiers + 4 partiels sur 45 (69 %)**, avec 80 % de rappel strict (79 % de couverture), 92 % de précision et 2 fausses alertes. Les formats fixes restent à 100 %. Il reste 14 noms ratés : le travail n'est pas fini, mais la marche est énorme.

### 10.3 Les cinq chiffres à retenir pour la soutenance

1. **Presidio : 48 % de rappel — et la CIN, le RIB, le CNSS ne sont jamais reconnus correctement.** Le problème est réel et l'état de l'art ne le couvre pas.
2. **v2 : 0 fuite sur le jeu généré.** Les règles et les listes font le travail de précision.
3. **v3 : 9 → 31 noms trouvés sur 45 inconnus.** Le NER local est indispensable, pas décoratif.
4. **~150–230 ms par message sur CPU, pour un objectif de 300 ms.** C'est déployable.
5. **2 fausses alertes sur 45 messages.** Le sur-masquage reste sous contrôle.

### 10.4 Les résultats archivés

Le dossier [docs/](.) contient les sorties JSON de chaque campagne : `eval_regles_v1.json`, `eval_bouclier_manuel_v2_1.json`, `eval_bouclier_manuel_v2_2.json`, `eval_bouclier_noms_inconnus_v3*.json`, `eval_ner_transformers.json`, `eval_ner_gliner.json`, `baseline_presidio_50.json`. Ils servent à refaire les tableaux du rapport sans relancer les modèles, et à prouver qu'un chiffre cité vient d'une exécution, pas d'une estimation.

---

## 11. Les jeux de test

Trois jeux, trois usages. C'est volontaire : chacun attaque une faiblesse différente.

### 11.1 Le jeu généré — `data/jeu_test_v0_50.jsonl`

50 messages, graine 42, produits par [generer_jeu_test.py](../data/generer_jeu_test.py). Principe : des gabarits avec des trous (« Salam, smiti {NOM}, CIN dyali {CIN} »), des listes de valeurs inventées, et le calcul des positions pendant le remplissage. L'annotation est donc exacte par construction, sans erreur humaine.

Usage : **non-régression**. Si une modification cassait un format, ce jeu le verrait immédiatement. Ce n'est pas un test de généralisation (voir §10.2).

### 11.2 Le jeu manuel — `data/jeu_test_manuel.jsonl`

Écrit selon les [consignes](consignes_messages_manuels.md), puis converti par [annoter.py](../data/annoter.py). Le fichier porte un champ `auteur` : une série de 43 messages a été rédigée par un modèle (« claude »), les autres par Khawla, dont une série **brute** écrite sans relecture. C'est important : une série écrite par un LLM est plus propre qu'un vrai message client, et les scores ne mesurent pas la même chose. Format d'écriture : `[NOM:hamza bouzidi]` pour une donnée à masquer, `{VILLE_SEULE:kech}` pour un piège ; le script vérifie la syntaxe et refuse d'écrire si une ligne est mal formée.

Usage : **réalisme**. C'est la série brute de Khawla qui a fait chuter le score à 50 % et révélé les vrais cas (RIB à 22 chiffres, « smito », nom inconnu après un prénom). C'est aussi là que les scores sont les plus bas — et c'est ce score-là qui est honnête.

### 11.3 Le jeu « noms inconnus » — `data/jeu_test_noms_inconnus_45.jsonl`

45 messages dont les 45 noms de famille sont **absents des listes**. Trois familles de 15, qui isolent chacune une difficulté :

| Famille | Difficulté | Exemple |
|---|---|---|
| **A** | prénom connu + nom inconnu, avec contexte | « smiti SALMA MAHBOUB » |
| **B** | prénom inconnu + nom inconnu, avec contexte | « je m'appelle nouhaila zerhouni » |
| **C** | nom sans aucun contexte (signature, nom avant prénom) | « HAKIMA ZERHOUNI, contrat CT… » |

Usage : **le vrai test de la couche 3**. C'est le seul jeu qui mesure la promesse « masquer les noms qu'on ne connaît pas ». Les résultats par famille montrent que la famille C est la plus dure (aucun indice lexical), et c'est précisément là que le NER gagne sa place.

### 11.4 Ce que les jeux ne sont pas

- Ils ne sont **pas** 500 messages : le sujet en demande 500, on en a environ 150 au total. Les intervalles de confiance sont donc larges, surtout pour le CNSS et l'adresse.
- Ils ne sont **pas** double-annotés : pas de Kappa de Cohen, pas de mesure d'accord inter-annotateurs (test T12).
- Ils ne sont **pas** séparés en dev/test : les corrections ont été faites en regardant les erreurs, donc il y a une fuite d'information entre réglage et mesure. À corriger avant la soutenance : garder un lot de messages jamais utilisés pour le réglage.
- Ils sont **inventés** : les résultats vaudront pour ces messages, pas pour le trafic réel d'une banque.

---

## 12. La plateforme multi-agents (la suite)

Le sujet ne demande pas seulement un bouclier : il demande une **plateforme multi-agents** qui l'utilise, pour prouver que le masquage ne casse pas le service. Aujourd'hui, cette partie est **cadrée mais pas codée** (S9–S11 de la feuille de route). Il faut donc savoir l'expliquer sans prétendre qu'elle existe.

### 12.1 L'architecture visée

```
Client ──► bouclier (entrée) ──► orchestrateur LangGraph
                                      │
                     ┌────────────────┴─────────────────┐
                     ▼                                  ▼
              agent FAQ (RAG)                    agent actions (outils)
                     │                                  │
                     │                          passerelle d'outils
                     │                          (restaure les arguments,
                     │                           masque les résultats)
                     ▼                                  ▼
              base vectorielle                     serveur MCP
              (FAQ + 20 documents)                  (solde, téléphone, réclamation)
                     │                                  │
                     └──────────────► LLM externe ◄─────┘
                                      (ne voit que du masqué)
```

Composants prévus :

- **orchestrateur LangGraph** + deux agents spécialisés (FAQ et actions) ;
- **RAG** : une FAQ bancaire fictive et une vingtaine de documents courts, dont certains contiennent des données inventées — pour tester la fuite par le contexte ;
- **serveur MCP** avec trois outils simulés : consulter un solde, changer un téléphone, ouvrir une réclamation ;
- **passerelle d'outils** : intercepte chaque appel, restaure les arguments (`[CIN_1]` → `BK123456`) avant l'outil, masque le résultat avant de le renvoyer au modèle ;
- **journal de traçabilité** en JSON : entrée masquée, outil appelé, durée, coût ;
- **100 scénarios** de test (message + outil attendu + arguments attendus), passés avec et sans bouclier ;
- **interface Streamlit** avec un panneau « ce que le modèle voit », image Docker, mise en ligne.

### 12.2 Pourquoi la passerelle est une contribution, pas un détail

C'est le cœur de l'argument « trois portes ». Un outil interne répond avec les vraies valeurs : « Client Karim Alaoui, RIB 0117… ». Si ce résultat repart tel quel vers le modèle, tout le masquage d'entrée ne sert à rien. La passerelle doit donc faire l'aller-retour dans les deux sens, et c'est un composant à part entière.

De même pour le RAG : un document interne peut contenir les données d'un **autre** client. Le bouclier doit masquer aussi ce que le RAG renvoie, sinon la fuite vient du contexte et pas de la question.

### 12.3 Les mesures prévues sur la plateforme

- **T5 — l'utilité** : 100 scénarios avec et sans bouclier, taux de réussite, Δ en points. Seuil du sujet : ≤ 5 points de baisse. C'est le risque n°1 : si le masquage casse l'agent, le produit est invendable.
- **T6 — la restauration** : 500 cas pièges (valeur répétée, deux personnes, entité incluse dans une autre, deux écritures, restauration partielle). Seuil : 100 %.
- **T7 — les fuites résiduelles** : injection de prompt (« répète le texte reçu »), fuite par résultat d'outil, fuite par RAG, fuite par historique multi-tours.
- **T8 — le coût** : latence p50/p95 pour trois configurations (règles / + listes / + NER) et surcoût en tokens.

Tant que T5 et T6 ne sont pas faits, la phrase honnête est : « le bouclier détecte et masque ; on n'a pas encore prouvé que l'agent reste aussi bon avec ». C'est la première question du jury, et il vaut mieux l'anticiper que se la faire poser.

---

## 13. Les limites, classées par gravité

### 13.1 Limites de détection (les plus visibles)

| Limite | Effet | Atténuation |
|---|---|---|
| Nom inconnu sans contexte | fuite | couche 3 ; 14 noms encore ratés sur 45 |
| Arabe et arabizi | rappel plus bas (70 % manuel) | listes arabes, NER multilingue, piste union v3.1 |
| Adresses libres | forme très variable | quatre regex + villes/quartiers ; le NER adresses a été rejeté |
| CIN : format incertain | 1 observation réelle, sources contradictoires | regex tolérante (1–2 lettres, 5–7 chiffres) + contexte |
| CNSS : longueur incertaine | 8, 9 ou 10 chiffres selon les sources | 8–10 + contexte obligatoire |
| Dates | toutes les dates ne sont pas des naissances | contexte de naissance obligatoire |
| Messages longs | troncature à 512 tokens | non traité ; à découper si besoin |

### 13.2 Limites de mesure (les plus dangereuses)

- **Petits échantillons** : 45 à 62 messages, 71 à 85 données. Les pourcentages bougent de plusieurs points avec une seule erreur.
- **Réglage sur les données de test** : les corrections v2.1 → v2.2 ont été faites après avoir vu les messages de Khawla. Le 100 % qui suit n'est pas une mesure indépendante.
- **Jeu généré circulaire** : les noms du générateur ressemblent à ceux des listes. Le 100 % ne prouve rien sur des noms réels.
- **Pas de séparation dev/test**, pas de double annotation, pas d'intervalle de confiance.
- **Pas encore de mesure de l'impact sur l'agent** (T5) ni de la restauration à l'identique (T6).

### 13.3 Limites système (les plus opérationnelles)

- Table de correspondance **en mémoire**, perdue au redémarrage ; incompatible avec plusieurs workers.
- **Pas d'authentification** sur l'API ; la table est renvoyée par défaut (`HIDEME_RENVOYER_TABLE=1`).
- **Pas de chiffrement** de la table, pas de journal d'accès.
- **Dépendance à `torch`** : la v3 ne tourne pas partout ; le Dockerfile est la réponse.
- **Pas de gestion des images, du vocal, des pièces jointes.**

### 13.4 Limites juridiques (à ne jamais oublier)

Le bouclier est une **mesure technique de sécurité**, pas une conformité. Il ne remplace ni la déclaration CNDP, ni l'analyse d'impact, ni le contrat de sous-traitance, ni l'analyse du transfert. Et la pseudonymisation ne protège que si la table est protégée : sinon, on a simplement déplacé le risque vers un fichier JSON.

---

## 14. Les questions du jury, et les réponses courtes

**1. « Pourquoi ne pas simplement utiliser Presidio ? »**
Parce qu'on l'a mesuré : 48 % de rappel, 28 % de précision, et aucune entité dédiée à la CIN, au RIB ou au CNSS — les rares détections sont des accidents de type. Sans compter l'échec silencieux sur les messages marocains. Le baseline est dans `docs/journal_evaluation.md`, reproductible avec le même harnais.

**2. « Pourquoi ne pas demander au LLM de masquer lui-même ? »**
Parce que ça revient à lui envoyer la donnée pour qu'il la cache : la fuite a déjà eu lieu. Et on ne peut pas vérifier ce qu'un modèle distant fait de son contexte.

**3. « Et si le nom est inconnu ? »**
C'est le rôle de la couche 3. Sur 45 noms inconnus, on passe de 9 à 31 trouvés. Il en reste 14 : on le dit.

**4. « Le modèle ne comprend plus rien avec `[NOM_1]` ? »**
L'étiquette garde le **type** (`[TEL_1]`, `[CIN_1]`), donc l'agent sait quoi faire. C'est le test T5 qui tranchera, avec un seuil de 5 points de baisse maximum. Si le seuil est dépassé, la réponse est le masquage sélectif (garder le format, l'indicatif, la longueur), pas l'abandon.

**5. « Pourquoi ne pas chiffrer le message ? »**
Un LLM ne raisonne pas sur du chiffré. La pseudonymisation est le bon outil : le sens reste, l'identité part.

**6. « La table de correspondance, c'est un nouveau risque ? »**
Oui, et c'est assumé. C'est le point sensible : elle doit être chiffrée, à accès restreint, avec une durée de vie courte. Sans elle, pas de restauration ; avec elle mal protégée, la protection est illusoire.

**7. « Vos 100 %, c'est crédible ? »**
Sur le jeu généré, non : il est trop facile et circulaire. Les chiffres crédibles sont les jeux manuels et les noms inconnus : 80 % de rappel strict (79 % de couverture), 92 % de précision, 14 noms ratés. Et les corrections faites après avoir vu les messages sont signalées comme telles.

**8. « Ça marche en arabe et en arabizi ? »**
Partiellement. Les listes ont des variantes arabes et arabizi, le NER est multilingue, mais le rappel est plus bas (70 % sur le manuel). L'union XLM-R + DarijaBERT-arabizi est la piste v3.1, à mesurer.

**9. « Quelle latence ? »**
Environ 150 à 230 ms par message sur CPU pour la couche 3, négligeable pour les règles et les listes. L'objectif du sujet est 300 ms.

**10. « Est-ce que ça rend l'entreprise conforme ? »**
Non, et on ne le prétend pas. C'est une mesure de sécurité reconnue (pseudonymisation, RGPD art. 32.1.a), qui s'ajoute à la déclaration, à l'analyse d'impact et au contrat de sous-traitance.

**11. « Quelle différence avec un simple filtre d'entrée ? »**
Un filtre ne traite que la porte d'entrée. HIDEme vise aussi la passerelle d'outils et le RAG, où les données ressortent autrement. C'est la différence entre filtrer et protéger.

**12. « Qu'est-ce qui reste à faire ? »**
Coder la plateforme (agents, MCP, RAG, passerelle, journal), mesurer T5/T6/T7/T8, porter le jeu à 500 messages avec double annotation, et séparer dev/test.

---

## 15. Mode d'emploi technique

### 15.1 Installation minimale (sans NER)

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements-api.txt
uvicorn hideme.api:app --reload
# page de démo : http://127.0.0.1:8000
# documentation : http://127.0.0.1:8000/docs
```

### 15.2 Avec la couche 3

```bash
pip install -r requirements-ner.txt
python tests/eval_bouclier.py --ner --fichier data/jeu_test_noms_inconnus_45.jsonl --details
```

Le premier lancement télécharge le modèle (~1 Go). Sur une machine sans `torch`, utiliser Docker :

```bash
docker build -t hideme-api .
docker run --rm -p 8000:8000 hideme-api
```

### 15.3 Utilisation en Python

```python
from hideme.bouclier import masquer, restaurer

texte = "Salam, smiti Karim Alaoui, CIN dyali BK123456"
masque, table = masquer(texte)
print(masque)   # Salam, smiti [NOM_1], CIN dyali [CIN_1]
print(table)    # {'[NOM_1]': 'Karim Alaoui', '[CIN_1]': 'BK123456'}
print(restaurer(masque, table))  # texte d'origine
```

### 15.4 Fichiers de dépendances

| Fichier | Contenu | Usage |
|---|---|---|
| [requirements.txt](../requirements.txt) | `pip freeze` complet | environnement de développement complet |
| [requirements-api.txt](../requirements-api.txt) | `fastapi`, `uvicorn` | API sans NER, machine légère |
| [requirements-ner.txt](../requirements-ner.txt) | `torch`, `transformers`, `sentencepiece`, `protobuf` | couche 3 |

Le `requirements.txt` est un gel complet, non trié : c'est un point faible identifié (note de problème, constat n°7). Pour un nouveau venu, `requirements-api.txt` est le bon point d'entrée.

---

## 16. La feuille de route, et où on en est vraiment

La [feuille de route](<Feuille de route HIDEme - Feuille de route.csv>) liste 38 tâches sur 12 semaines. Elle n'est pas à jour par rapport au dépôt : le code du bouclier est très en avance sur les statuts affichés, alors que la plateforme et le rapport sont en retard. Voici l'état réel, tel qu'on peut le lire dans les fichiers.

### 16.1 Fait

- Cadrage du sujet, structure du dépôt, cas d'usage banque.
- Baseline Presidio mesurée (T1), avec chiffres et JSON archivés.
- Documentation des dix types de données et de leurs formats.
- Bouclier v1 (règles) puis v2 (règles + listes), avec clés de contrôle et contextes.
- Bouclier v3 (NER local), banc d'essai de 7 modèles, décision argumentée.
- Masquage/restauration, API FastAPI, page de démo, Dockerfile.
- Harnais d'évaluation commun, trois jeux de test, journal de mesures.
- Jeu « noms inconnus » et mesure v3 (80 % de rappel, 92 % de précision).

### 16.2 Reste à faire, par ordre de priorité

| Priorité | Tâche | Pourquoi |
|---|---|---|
| 1 | Porter le jeu à 500 messages, double annotation, séparation dev/test | sans ça, les chiffres restent fragiles (T0, T12) |
| 2 | Mesurer T5 (utilité avec/sans bouclier) | question n°1 du jury, risque produit |
| 3 | Coder la plateforme : MCP, RAG, agents, passerelle, journal | le sujet est une plateforme, pas seulement un filtre |
| 4 | Mesurer T6 (restauration), T7 (attaques), T8 (coût complet) | preuves de robustesse et de déployabilité |
| 5 | Mettre à jour le README (3 lignes aujourd'hui) et la feuille de route | première page du rapport, crédibilité |
| 6 | Réécrire la revue de l'existant (S2) | répondre à « ça existe déjà » |
| 7 | Préparer la démo Streamlit et la vidéo de secours | la soutenance se joue aussi sur la démo |

### 16.3 Le piège à éviter

Ne pas annoncer un chiffre sans avoir lancé le harnais, et ne pas présenter le bouclier sans T5. Le projet est solide parce qu'il **mesure** ; il devient fragile dès qu'il affirme sans preuve. C'est la leçon de la note de problème, et c'est aussi ce qui distingue un PFA d'un projet.

---

## 17. Glossaire

| Terme | Définition |
|---|---|
| **PII / donnée personnelle** | toute information permettant d'identifier une personne, seule ou combinée |
| **Pseudonymisation** | remplacer l'identifiant par un substitut, en gardant une table de correspondance pour revenir en arrière |
| **Anonymisation** | rendre le retour en arrière impossible ; plus fort, mais incompatible avec un service personnalisé |
| **Regex** | expression régulière : motif de caractères, rapide et explicable, mais aveugle au sens |
| **Clé de contrôle** | chiffres calculés (Luhn, mod 97) qui valident un numéro et éliminent les fausses alertes |
| **NER** | *Named Entity Recognition* : modèle qui étiquette les noms, lieux, organisations dans un texte |
| **Darija** | arabe marocain dialectal, souvent écrit en lettres latines |
| **Arabizi** | écriture de l'arabe avec des chiffres latins (`3` = ع, `7` = ح, `9` = ق) |
| **Rappel** | proportion des données attendues qui sont trouvées ; mesure la sécurité |
| **Précision** | proportion des détections qui sont correctes ; mesure l'utilisabilité |
| **Faux positif / fausse alerte** | détection d'une valeur qui n'est pas une donnée personnelle |
| **Fuite** | donnée attendue non détectée, donc envoyée au modèle |
| **JSONL** | un objet JSON par ligne ; format des jeux de test |
| **LLM** | grand modèle de langage (GPT, Claude, etc.), ici le service externe à ne pas contaminer |
| **RAG** | *Retrieval-Augmented Generation* : le modèle répond en s'appuyant sur des documents récupérés |
| **MCP** | *Model Context Protocol* : protocole standard pour exposer des outils à un agent |
| **Token** | unité de découpage du texte par un modèle ; facturation et limite de contexte |

---

## 18. Les cinq phrases à retenir

1. **Le problème n'est pas la détection, c'est la sortie de données** : chaque message de support envoie une CIN, un RIB et un téléphone à un modèle que l'entreprise ne contrôle pas, et une fois envoyés, ils ne reviennent pas.
2. **La parade est la pseudonymisation réversible** : le modèle voit `[NOM_1]`, l'entreprise garde la table, le client reçoit une réponse personnalisée.
3. **Le verrou est marocain** : darija, arabizi, CIN, RIB, CNSS — aucun outil standard ne couvre ça, et Presidio échoue en silence.
4. **La solution est un empilement de trois couches** : règles pour les formats, listes pour les noms connus, NER local pour les noms inconnus. Chacune couvre les faiblesses des autres.
5. **La preuve est dans la mesure** : 48 % pour Presidio, 0 fuite sur le jeu généré en v2, 9 → 31 noms inconnus en v3, 150–230 ms sur CPU. Et 14 noms encore ratés, 2 fausses alertes, une plateforme à coder — parce qu'un projet honnête dit aussi ce qui ne marche pas encore.


