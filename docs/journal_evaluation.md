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

## Couche 3 : banc d'essai NER du 10 décembre 2026 (Colab, CPU)

NER seul = rappel du modèle sur les NOM, sans règles ni listes. FA = fausses alertes du NER seul.
Bouclier + NER = règles v2.2 + listes + ce modèle.

| Modèle | Jeu | NER seul | FA | Bouclier + NER | Précision | Fuites | ms / msg |
|---|---|---|---|---|---|---|---|
| Davlan/bert-base-multilingual-cased-ner-hrl | généré 50 | 82 % | 5 | 100 % | 99 % | 0 | 146 |
| Davlan/bert-base-multilingual-cased-ner-hrl | manuel 62 | 52 % | 1 | 99 % | 99 % | 1 | 151 |
| hananour/darija-ner | généré 50 | 76 % | 17 | 100 % | 82 % | 0 | 226 |
| hananour/darija-ner | manuel 62 | 52 % | 17 | **100 %** | 85 % | 0 | 186 |
| Oelbourki/ner-DarijaBERT-arabizi | généré 50 | 71 % | 3 | 100 % | 100 % | 0 | 142 |
| Oelbourki/ner-DarijaBERT-arabizi | manuel 62 | **87 %** | 1 | 99 % | 100 % | 1 | 140 |
| mohannad-tazi/NER_Darija_MAR_FSBM | les deux | 0 % | 0 | = v2.2 | | | — à diagnostiquer (0 sortie) |
| AchrafSoltani/MoRoBERTa | les deux | 0 % | 0 | = v2.2 | | | — à diagnostiquer (0 sortie) |
| Davlan/xlm-roberta-base-ner-hrl | — | | | | | | échec de chargement (sentencepiece) |
| urchade/gliner_multi-v2.1 | — | | | | | | pas encore lancé |

Lecture :
- Le meilleur NER seul sur nos messages est `Oelbourki/ner-DarijaBERT-arabizi` : 87 % des noms, 1 fausse alerte, 140 ms.
- `hananour/darija-ner` est le seul à attraper « Ettalbi Soufiane », mais il lève 15 à 17 fausses alertes : inutilisable tel quel.
- Ajouté au bouclier v2.2, aucun modèle ne change le score global (99 %) : les listes et le contexte font déjà presque tout.
  La valeur du NER est ailleurs : c'est le filet de sécurité quand un nom n'est ni dans les listes ni en contexte.
- Tous les modèles tiennent l'objectif de temps (< 300 ms par message sur CPU).
- Les jeux sont petits (23 noms dans le jeu manuel). Un écart de 1 ou 2 noms n'est pas significatif.