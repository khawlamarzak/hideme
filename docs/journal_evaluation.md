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
| 2026-12-22 | **v2.3** (contexte fort + signature « ici », sans NER) | noms inconnus 45 msgs | 85 | **81 %** (69/85) | **100 %** | 16 noms | 0 |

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
| v3.1 union XLM-R + DarijaBERT-arabizi | à mesurer | | | | | |

Résultat v3 mesuré le 11 décembre dans le conteneur Docker (`hideme-api`, Linux, CPU) : XLM-R fait passer les
noms trouvés de 9 à 31 sur 45. Les formats fixes (CIN, TEL, RIB, carte, e-mail, date) restent à 100 %.
Il reste 14 noms ratés et 2 fausses alertes. Le détail par famille et par langue est à relever avec `--details`.

Lecture : sans NER, le bouclier ne tient que par les listes et le contexte. Dès que le nom est inconnu et que
le prénom aussi (famille B), ou qu'il n'y a pas de mot de contexte (famille C), tout passe. C'est le cas réel
d'une banque qui reçoit des clients aux noms rares. La couche 3 n'est pas un bonus : c'est elle qui tient la
promesse « masquer les noms qu'on ne connaît pas ».

## Plateforme multi-agents (22 décembre 2026)

Mesure complète : `python tests/eval_plateforme.py --ner` — rapport `docs/eval_plateforme.md`.
Modèle : `MockLLM` déterministe (hors ligne) + couche 3 XLM-R. 100 scénarios Banque Atlas, 50 questions RAG.

| Mesure | Avec bouclier | Sans bouclier |
|---|---|---|
| Scénarios réussis | 100 / 100 | 100 / 100 |
| Payloads contenant une valeur réelle | **0** | **213** |
| Scénarios avec au moins une fuite | 0 | 73 |
| Durée moyenne par message | 205,13 ms | 6,79 ms |
| Durée p95 | 415,18 ms | 9,59 ms |
| RAG : bon document en 1er / fidélité | 50/50 · 50/50 | — |

Variante sans NER (`docs/eval_plateforme_sans_ner.md`) : mêmes 100/100 et 0 fuite, 10,34 ms de moyenne.
L'objectif < 300 ms est tenu en moyenne avec le NER (205 ms), pas au p95 (415 ms) sur CPU.

La baisse de réussite due au masquage est de 0 point (cible ≤ 5). Le MockLLM valide l'architecture
(restauration des arguments, masquage des résultats d'outil et des documents RAG, absence de fuite),
pas la qualité d'un vrai LLM : refaire la mesure avec `HIDEME_LLM=openai` avant de conclure.

## Bouclier v2.3 — noms inconnus sans NER (22 décembre 2026)

Deux règles ajoutées dans `hideme/detecteurs/listes.py`, sans modèle :
1. **contexte fort** : après `smit…`, `je m'appelle`, `mon nom`, `اسمي`, etc., un nom inconnu
   des listes (1 ou 2 mots plausibles) est masqué — familles A et B ;
2. **signature « Prénom Nom ici »** : deux mots plausibles suivis de « ici » sont un nom.

Mesure sur le jeu « noms inconnus » (45 messages, 85 données), sans couche 3 :

| | v2.2 | v2.3 |
|---|---|---|
| Noms trouvés | 9 / 45 | **29 / 45** |
| Rappel strict (toutes données) | 58 % | **81 %** (69/85) |
| Précision | 100 % | 100 % |
| Fuites | 36 noms | 16 noms |
| Fausses alertes | 0 | 0 |

Non-régression : généré 50 msgs = 71/71 ; manuel 62 msgs (86 données) = 85/86, 1 fuite
(« Ettalbi Soufiane », famille C, sans contexte — reste le rôle du NER), 0 fausse alerte.
Le détail des correctifs de sécurité est dans `docs/CORRECTIONS_2026-12-22.md`.

## Bouclier v3.2 — v2.3 + XLM-R, mesuré sur cette machine (22 décembre 2026)

Le 22/12 : `pip install -r requirements-ner.txt`, `pip install -U protobuf` (corrige l'erreur
gencode 7.36 / runtime 6.33 du tokenizer SentencePiece), téléchargement de
`Davlan/xlm-roberta-base-ner-hrl` (~1 Go). Filtre NER ajouté : `MOTS_NER_A_IGNORER` (Smiya, Ana…).

| Jeu (v2.3 + XLM-R, seuil 0,5) | Rappel strict | Masquage | Précision | Fuites | FA |
|---|---|---|---|---|---|
| Généré, 50 msgs (71 données) | **100 %** (71/71) | 100 % | 100 % | 0 | 0 |
| Manuel, 62 msgs (86 données) | **100 %** (86/86) | 100 % | 100 % | 0 | 0 |
| Noms inconnus, 45 msgs (85 données) | **92 %** (78/85) | 91 % (77/85) | 98,7 % | 6 noms (2 partiels) | 0 |

Rappel de la trace : v3 historique (sans les règles v2.3) = 80 % strict, 14 noms ratés, 2 FA.
Restent 6 noms ratés : « salma chekkouri », « OMAR KARROUM » (après « carte de »),
« RACHIDA JELLOUL », « HAKIMA ZERHOUNI », « زكريا ضايفي », « ZAKARIYA MOUTAOUAKKIL » (signatures).
JSON : `docs/eval_bouclier_v3_2_*.json`, détail : `docs/details_v3_2_noms_inconnus.txt`.
La couche 3 est désormais chargée par défaut si `torch` + `transformers` sont présents
(`HIDEME_PLATEFORME_NER=0` ou `HIDEME_NER=0` pour la couper).
