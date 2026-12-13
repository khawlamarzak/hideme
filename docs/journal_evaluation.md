# Journal des mesures du bouclier

Même compteur partout : `hideme/evaluation.py`. Rappel strict = bonne position et bon type.
Un message peut contenir plusieurs données. Les scores sont sur les données, pas sur les messages.

| Date | Version du bouclier | Jeu de test | Données | Rappel | Précision | Fuites | Fausses alertes |
|---|---|---|---|---|---|---|---|
| 2026-12-05 | Presidio seul (fr), baseline | généré v0, 50 msgs | 71 | 48 % | 28 % | 21 | 60 |
| 2026-12-05 | Presidio seul (en), baseline | généré v0, 50 msgs | 71 | 51 % | 19 % | 16 | 99 |
| 2026-12-09 | v1 règles | généré v0, 50 msgs | 71 | 69 % | 100 % | 22 (noms, adresses) | 0 |
| 2026-12-09 | v2 règles + listes | généré v0, 50 msgs | 71 | 100 % | 100 % | 0 | 0 |
| 2026-12-10 | v2 | rédigé par Claude, 43 msgs | 59 | 86 % | 94 % | 5 | 0 |
| 2026-12-10 | v2.1 (chiffres arabes, +212 (0), nom-prénom) | rédigé par Claude, 43 msgs | 59 | 95 % | 97 % | 1 | 0 |
| 2026-12-10 | v2.1 | **Khawla, série brute, 9 msgs** | 10 | **50 %** | 83 % | 4 | 0 |
| 2026-12-10 | v2.1 | Khawla, série reformulée, 10 msgs | 17 | 88 % | 94 % | 1 | 0 |
| 2026-12-10 | v2.2 (RIB incomplet avec contexte, prénom + nom inconnu avec contexte, smito/nom/données) | Khawla, série brute | 10 | 100 % | 100 % | 0 | 0 |
| 2026-12-10 | v2.2 | Khawla, série reformulée | 17 | 100 % | 100 % | 0 | 0 |
| 2026-12-10 | v2.2 | rédigé par Claude, 43 msgs | 59 | 98 % | 100 % | 1 | 0 |
| 2026-12-10 | v2.2 | généré v0, 50 msgs | 71 | 100 % | 100 % | 0 | 0 |

## Ce que les messages bruts de Khawla ont révélé (v2.1 → 50 %)

1. **RIB de 22 chiffres.** Trois RIB tapés avec 22 chiffres au lieu de 24. La règle exigeait 24. Un morceau de 16 chiffres passait même le test de Luhn et était pris pour une carte. Correction : avec le mot « rib » ou « compte » devant, 20 à 24 chiffres sont masqués.
2. **Nom inconnu après un prénom.** « voila les donnees hind berkani », « voila le nom hind berkani ». Le nom n'est pas dans les listes, et « donnees » / « nom » n'étaient pas des mots de contexte. Correction : contextes élargis (nom, données, client, smit-), et un mot inconnu plausible qui suit un prénom en contexte est pris comme nom de famille.
3. **« smito »** (son nom à lui). Seuls « smiti » et « smiya » étaient reconnus. Correction : préfixe « smit ».

## Avertissement

Les corrections ont été faites après avoir vu les messages. Les 100 % sur ces séries ne sont donc pas une mesure indépendante.
La mesure honnête de v2.2 demande de nouveaux messages, écrits par d'autres personnes, non vus avant.
Reste une fuite connue : nom inconnu placé avant le prénom, sans contexte (« Ettalbi Soufiane »). C'est le rôle de la couche 3 (NER).

## Couche 3 : banc d'essai NER des 10 et 11 décembre 2026 (Colab, CPU)

NER seul = rappel du modèle sur les NOM, sans règles ni listes. FA = fausses alertes du NER seul.
Bouclier + NER = règles v2.2 + listes + ce modèle. Deux jeux : généré (50 msgs, 17 noms) et manuel (62 msgs, 23 noms).

| Modèle | NER seul généré / manuel | FA généré / manuel | Bouclier + NER | Fuites | Précision | ms / msg |
|---|---|---|---|---|---|---|
| **Davlan/xlm-roberta-base-ner-hrl** | 82 % / 70 % | 3 / 1 | **100 % / 100 %** | **0 / 0** | 97 % / 99 % | 142–234 |
| Oelbourki/ner-DarijaBERT-arabizi | 71 % / **87 %** | 3 / 1 | 100 % / 99 % | 0 / 1 | 100 % / 100 % | 132–136 |
| Davlan/bert-base-multilingual-cased-ner-hrl | 82 % / 52 % | 5 / 1 | 100 % / 99 % | 0 / 1 | 99 % / 99 % | 133–135 |
| urchade/gliner_multi-v2.1 (zéro-shot, « person ») | 82 % / 87 % | **26 / 25** | 100 % / 100 % | 0 / 0 | 85 % / 81 % | **337–352** |
| hananour/darija-ner | 76 % / 52 % | 17 / 17 | 100 % / 100 % | 0 / 0 | 82 % / 85 % | 170–181 |
| mohannad-tazi/NER_Darija_MAR_FSBM | 0 % | 0 | = v2.2 | | | étiquettes LABEL_0…LABEL_8 non nommées ; voir diagnostic |
| AchrafSoltani/MoRoBERTa | 0 % | 0 | = v2.2 | | | pas de tête NER dans le dépôt (classifier MISSING) ; inutilisable |

Variante « le NER propose aussi des adresses » (mBERT) : 8 villes seules masquées à tort sur le jeu généré, 3 sur le manuel, « France » masqué, aucune adresse complète trouvée en entier. **Rejetée** : le NER reste limité aux noms, les adresses restent aux listes.

Diagnostic (cellule 5 bis) :
- mohannad-tazi : 9 étiquettes nommées LABEL_0 à LABEL_8. Sur l'arabe, « أمين » → LABEL_7 (0,99) et « الكتاني » → LABEL_8 (1,00), probablement B-PER / I-PER. Sur le latin et l'arabizi, il étiquette des bouts de phrase entiers (« merci de la débloquer », « lcarte dyali tsar9at f tram ») : inutilisable hors lettres arabes, ce qui confirme la fiche de MoRoBERTa (modèle arabe sur arabizi ≈ F1 0,02).
- MoRoBERTa : 2 étiquettes, tête initialisée au hasard, toute la phrase en LABEL_0 à 0,57. Le dépôt ne contient pas le modèle NER annoncé.
- Cause des échecs de chargement de XLM-R et GLiNER : versions incompatibles de `protobuf` (gencode 7.36 / runtime 6.33) sur Colab. Corrigé par `pip install -U protobuf`.

### Décision (11 décembre 2026)

**Couche 3 = `Davlan/xlm-roberta-base-ner-hrl`**, noms seulement, seuil 0,5.
- Seul modèle propre sans fuite sur les deux jeux (il attrape « Ettalbi Soufiane », nom inconnu avant le prénom, sans contexte).
- 1 fausse alerte sur le jeu manuel.
- Sous l'objectif de 300 ms par message sur CPU.

Réserves :
- L'avantage sur DarijaBERT-arabizi tient à un seul nom. Avec 23 noms, ce n'est pas significatif.
- DarijaBERT-arabizi est meilleur seul sur l'arabizi (87 % contre 70 %). Piste v3.1 : les deux modèles en union. À mesurer (temps doublé, fausses alertes additionnées).
- GLiNER attrape tout mais masque 25 mots qui ne sont pas des noms, en 350 ms : rejeté.
- Sur le Mac Intel de Khawla, `torch` n'est pas installable (Python 3.13) : le bouclier y tourne en v2.2. La v3 tourne sur Colab ou un serveur Linux.

## Jeu « noms inconnus » (11 décembre 2026)

`data/jeu_test_noms_inconnus_45.jsonl` : 45 messages dont les 45 noms de famille sont absents des listes.
Trois familles de 15 : A = prénom connu + nom inconnu avec contexte ; B = prénom inconnu + nom inconnu avec contexte ;
C = nom sans aucun contexte (signature en fin de message, ou nom avant prénom).

| Version | Famille A | Famille B | Famille C | Noms trouvés | Rappel toutes données | Fausses alertes |
|---|---|---|---|---|---|---|
| v2.2 règles + listes | 9 / 15 | 0 / 15 | 0 / 15 | **9 / 45 (20 %)** | 58 % | 0 |
| v3 + XLM-R (seuil 0.5, Docker) | | | | **27 entiers + 4 partiels / 45 (69 %)**, 14 ratés | 80 % | 2 (hors pièges) |
| v3 + XLM-R, seuil 0.3 | | | | identique au seuil 0.5 | 80 % | 2 |
| **v3.1 union XLM-R + DarijaBERT-arabizi, seuil 0.3** | | | | **40 entiers + 5 partiels / 45, 0 raté** | **96 %** (94 % couverts à 90 %) | 3 (hors pièges) |

Résultat v3 mesuré le 11 décembre dans le conteneur Docker (`hideme-api`, Linux, CPU) : XLM-R fait passer les
noms trouvés de 9 à 31 sur 45. Les formats fixes (CIN, TEL, RIB, carte, e-mail, date) restent à 100 %.
Il reste 14 noms ratés et 2 fausses alertes. Baisser le seuil à 0.3 ne change rien : les noms ratés ne sont pas
des noms vus avec peu de confiance, ce sont des noms que XLM-R ne voit pas du tout.

L'union avec DarijaBERT-arabizi (v3.1, même jour, même conteneur) ne laisse plus aucun nom passer en entier :
40 noms masqués en entier, 5 en partie, 0 raté. Le prix : 3 fausses alertes au lieu de 2, et un second modèle
à charger. Décision : **la v3.1 devient la version par défaut de l'API** (Dockerfile). Les 5 noms partiels et
les 3 fausses alertes sont à relever avec `--details`.

Lecture : sans NER, le bouclier ne tient que par les listes et le contexte. Dès que le nom est inconnu et que
le prénom aussi (famille B), ou qu'il n'y a pas de mot de contexte (famille C), tout passe. C'est le cas réel
d'une banque qui reçoit des clients aux noms rares. La couche 3 n'est pas un bonus : c'est elle qui tient la
promesse « masquer les noms qu'on ne connaît pas ».

### Lecture des détails (11 décembre, soir)

Les 14 noms que XLM-R rate (`docs/details_v3_noms_inconnus.txt`) ont tous un point commun : **la casse**.
Aucun nom en Initiales Majuscules n'est raté, aucun nom en arabe n'est raté. Les 14 sont écrits
tout en minuscules (`jalila bouziane`, `hakima lahbabi`, 9 cas) ou tout en majuscules (`HAKIMA RAFIK`,
`ZAKARIYA MOUTAOUAKKIL`, 5 cas). XLM-R a appris sur du texte soigné (presse, Wikipédia) où une majuscule
initiale signale un nom. Nos clients écrivent comme sur WhatsApp. La langue (darija, français) compte moins
que la casse. DarijaBERT-arabizi, entraîné sur des messages réels, n'a pas ce défaut : c'est pour cela que
l'union rattrape tout.

Les 3 fausses alertes de la v3.1 : `Smiya` (2 fois, « smiya dyal lcompte » = le nom du compte) et `ici`
(« KHADIJA CHEKKOURI ici »). Les 5 noms partiels : un seul des deux mots trouvé (`Nouhaila Lahbabi`,
`abdelhadi guerraoui`, `JALILA LAMKADEM`…), et en union, le span du second modèle était jeté dès qu'il
chevauchait celui du premier.

Corrections (`hideme/detecteurs/noms.py`, post-traitement sans modèle) :
1. union réelle des spans des deux modèles (chevauchement = fusion, plus rejet) ;
2. mots outils retirés en bord de span, span jeté s'il ne reste rien (`Smiya`, `ici`) ;
3. nom à moitié trouvé complété d'un mot voisin s'il ressemble à un nom (même casse, mot connu des
   listes, prénom connu suivi d'un mot, ou signature en fin de phrase) ; jamais à travers une
   ponctuation ni une zone déjà masquée.
Option `--casse` (XLM-R relancé sur une copie du texte en Initiales Majuscules) : à mesurer comme
alternative à un second modèle. Les mesures se lancent avec `bash tests/mesurer_docker.sh`.

### Résultats (11 décembre, 19 h 30, conteneur Docker, `bash tests/mesurer_docker.sh`)

| Version | Jeu | Rappel strict | Couvert ≥ 90 % | Partiels | Ratés | Fausses alertes |
|---|---|---|---|---|---|---|
| **v3.2** union + post-traitement, seuil 0.3 | noms inconnus (45 msg, 85 données) | **100 %** | 99 % | 1 | **0** | **0** |
| v3.2 | manuel (62 msg, 86 données) | **100 %** | 100 % | 0 | **0** | 1 (`lche`, morceau de « lcheque ») |
| v3.2 | généré v0 (50 msg, 71 données) | **100 %** | 100 % | 0 | **0** | 0 |
| v3 + casse (XLM-R seul) | noms inconnus | 99 % | 98 % | 2 | 0 | 3 (`chofo liya` ×2, `chofo`) |
| v3 + casse | manuel | 100 % | 100 % | 0 | 0 | 4 (`momkin`, `mom`, `ghalet`, `wah`) |
| v3 + casse | généré v0 | 100 % | 100 % | 0 | 0 | 5 (`nakhod le chéquier` ×2, `chofo liya`, `momkin`, `ftou`) |

Lecture :
- La v3.2 ne laisse plus rien passer sur 157 messages et 242 données. Une seule fausse alerte, sur un morceau
  de mot (`lche`) : corrigée ensuite en alignant les spans sur les mots entiers (`noms.py`, `_aligner`).
- La normalisation de casse confirme le diagnostic : XLM-R seul retrouve les 14 noms dès que les mots ont une
  initiale majuscule. Mais elle crée 12 fausses alertes sur des verbes darija mis en majuscule (`Chofo Liya`,
  `Momkin`, `Nakhod`). Un modèle qui a appris l'arabizi (DarijaBERT) vaut mieux qu'une astuce de casse.
- **Décision : v3.2 = version de la soutenance.** Deux modèles en union, seuil 0.3, post-traitement lexical.
  L'option `--casse` reste dans le code comme expérience documentée, désactivée par défaut.

Ce qui reste vrai : « ne rate rien » est mesuré sur nos jeux, pas prouvé en général. Les jeux ont été écrits ou
générés par nous. La prochaine marche est un jeu écrit par des personnes extérieures (voir consignes_messages_manuels.md).
