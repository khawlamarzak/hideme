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