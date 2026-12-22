# HIDEme — Clarifier le problème, puis le prouver

Note de travail — G6 (Khawla MARZAK, Rayane LOUKHMI)
Objet : formuler le problème de façon défendable, puis proposer des expériences qui montrent qu'il est réel, fréquent, coûteux et non résolu.

---

## 1. Le problème

> **Une entreprise qui met un agent IA en production transmet, à chaque message, des données personnelles
> de ses clients à un modèle de langage qu'elle ne possède pas, qu'elle n'héberge pas, et sur lequel elle
> n'a aucun contrôle.**

C'est le problème. Pas la détection, pas les agents, pas le RAG : **la sortie de données vers un LLM
externe**. Tout le reste en découle.

### 1.1 Pourquoi c'est structurel et non accidentel

Ce n'est pas un défaut d'implémentation qu'on corrigerait par une bonne pratique. C'est la conséquence
directe du modèle économique du LLM :

| Fait | Conséquence |
|---|---|
| L'agent ne peut pas fonctionner sans appeler le modèle ; le modèle est un service tiers. | L'appel sort forcément de l'entreprise. |
| Le message du client est l'entrée du raisonnement. | Ce qui sort, c'est le message, donc les données personnelles qu'il contient. |
| Une donnée envoyée ne se rappelle pas. | Logs, cache, sous-traitants, juridiction étrangère, durées de rétention, éventuel entraînement : la sortie est **irréversible**. Il n'existe pas de « annuler l'envoi ». |
| Aucun modèle local n'offre aujourd'hui la qualité d'un grand modèle pour le darija. | Renoncer au LLM externe n'est pas une option réaliste pour une PME marocaine. |

D'où la formulation exacte du problème : **l'entreprise est placée devant un choix binaire — renoncer au
LLM, ou renoncer à la maîtrise de ses données.** Le projet existe pour sortir de ce faux dilemme.

### 1.2 La seule parade praticable, et son verrou

La parade connue est simple à énoncer : **ne pas envoyer la donnée, envoyer un substitut qui garde le sens.**
Le modèle reçoit `[NOM_1]` et `[CIN_1]`, l'agent raisonne normalement, et les vraies valeurs sont remises
en interne, à l'entrée et à la sortie. C'est la pseudonymisation — et c'est une mesure de sécurité
reconnue (RGPD art. 32.1.a), pas une astuce.

Cette parade n'a qu'une condition : **savoir reconnaître la donnée dans le texte**. Or, sur le terrain
marocain, cette condition n'est pas remplie :

- Presidio — l'outil de référence — ne possède aucune entité pour la CIN, le RIB ou le numéro CNSS ;
- il ne lit pas la darija ni l'arabizi, où se joue l'essentiel du trafic support ;
- sa configuration par défaut est anglophone, et il **échoue sans le dire** : sur un message marocain, il
  renvoie une liste vide. Pas d'erreur, pas d'avertissement — un silence.

Et c'est ce silence qui est dangereux : il produit une **fausse conformité**. Une entreprise qui branche
Presidio, voit tourner le pipeline et conclut « c'est couvert » a le pire des deux mondes : elle croit
protéger ses clients et elle envoie tout.

| | Rôle dans le raisonnement | Nature |
|---|---|---|
| **Le problème** | Le transfert de données personnelles vers un LLM externe | Juridique, économique, irréversible |
| **Le verrou** | La reconnaissance des données marocaines (darija, arabizi, formats locaux) | Scientifique et technique |
| **La contrainte** | La parade ne doit pas dégrader l'agent (masquer sans casser) | Ingénierie et évaluation |

**Le verrou n'est pas le problème — il est ce qui empêche de le résoudre.** Et l'ordre de l'argumentation
change tout à l'oral :

- Ouvrir par « Presidio ne détecte pas les CIN marocaines » → le jury entend une **lacune d'outillage**
  (donc un petit projet, qu'un package pourrait remplacer).
- Ouvrir par « chaque message de votre support envoie une CIN à un modèle hébergé à l'étranger » → le jury
  entend un **risque de conformité et un risque d'image** (donc un projet qui a une raison d'exister).

Même travail, réception opposée. La suite de la note suit le premier ordre.

### 1.3 La sortie de données a trois portes

```
Client ──► [bouclier ?] ──► Agent ──► LLM (hors Maroc) ◄── RAG, outils MCP
             ▲                │
             │                └──► outils internes : reçoivent les vraies valeurs
             └── restauration à la sortie
```

Trois points de fuite, pas un :
1. **Entrée** — le message brut (le cas évident).
2. **Milieu** — la passerelle d'outils : si l'agent manipule `[CIN_1]`, il faut le retraduire en `BK123456`
   avant l'appel ; mais le *résultat* de l'outil (« Client Karim Alaoui, RIB 0117… ») repart vers le modèle
   s'il n'est pas masqué à son tour.
3. **Sortie / contexte** — le RAG peut renvoyer un document interne contenant des données d'un *autre*
   client ; la réponse finale et l'historique de conversation peuvent aussi les ré-exposer.

Un bouclier qui ne traite que le point 1 est un filtre, pas un bouclier. C'est précisément la différence
entre « utiliser Presidio » et « faire HIDEme ».

### 1.4 Pourquoi le verrou est spécifiquement marocain

| Difficulté | Conséquence technique |
|---|---|
| Code-switching intra-phrase (darija + français + arabizi dans la même phrase) | Un détecteur monolingue s'effondre ; il faut un pipeline indépendant de la langue. |
| Arabizi (`3`, `7`, `9`, `wach`, `bghit`, `smiti`) | Aucun NER standard n'a été entraîné dessus ; les règles, elles, y sont aveugles pour les noms. |
| Formats locaux : CIN `BK123456`, RIB 24 chiffres, tél. `06/07/+212`, CNSS 9 chiffres | Aucune entité Presidio correspondante (le sujet le dit : « sa liste d'entités ne contient pas de détecteur pour le Maroc »). |
| Variantes d'un même nom : Mohamed / Mohammed / Mouhamed | Une liste fermée rate ; il faut des variantes ou du flou contrôlé. |
| Deux écritures du même nom : `خديجة التازي` vs `Khadija Tazi` | La même personne produit deux représentations : la table de correspondance doit gérer l'équivalence. |

---

## 2. Pourquoi cela compte vraiment — et comment le **prouver**

Un jury (ou un client) n'achète pas une intuition. Voici les cinq axes de valeur, chacun assorti de la
mesure qui le transforme en argument.

### A. Fréquence — « est-ce que ça arrive vraiment ? »
Le problème ne vaut que s'il touche une part importante du trafic réel. À mesurer : **part des messages
contenant au moins un identifiant**, nombre d'identifiants par message, distribution par type.
*Argument cible :* « dans notre corpus, X % des messages de support portent au moins une donnée personnelle,
et Y % en portent au moins deux de types différents. »

### B. Gravité — « qu'est-ce qu'on risque, concrètement ? »
Ce n'est pas la donnée isolée qui est dangereuse, c'est la **combinaison**. `CIN + téléphone + RIB` suffit
à monter une usurpation ou à préparer un virement frauduleux par ingénierie sociale. Un LLM tiers conserve
ces messages dans ses logs pendant des durées qu'on ne maîtrise pas et les traite dans une juridiction
étrangère.
*Argument cible :* « Z % des messages portent une combinaison identité + identifiant financier ; ce sont
ceux-là qui transforment une fuite de données en fraude. »

### C. Légalité — « qu'est-ce que ça coûte si on ne fait rien ? »
La loi 09-08 n'est pas un décor :
- **art. 60-61** — transfert vers un pays sans protection adéquate sans autorisation de la CNDP :
  3 mois à 1 an d'emprisonnement et 20 000 à 200 000 DH ;
- **art. 58** — mesures de sécurité insuffisantes : 3 mois à 1 an et 20 000 à 200 000 DH ;
- **art. 52** — défaut de déclaration / d'autorisation : 10 000 à 100 000 DH ;
- **art. 64** — personne morale : amendes doublées, saisie du matériel, fermeture temporaire ou définitive.

Côté RGPD, la pseudonymisation est explicitement une mesure de sécurité appropriée (art. 32.1.a) et le
fournisseur LLM est un sous-traitant (art. 28) ; le transfert reste un transfert (chap. V).
Le communiqué CNDP du 18 mars 2025 sur l'IA a rendu ce cadre explicite pour les traitements d'IA.
*Argument cible :* « l'absence de bouclier n'est pas un risque théorique, c'est une infraction caractérisée
dès le premier message envoyé à l'API. »

> ⚠️ Deux honnêtetés à conserver : le bouclier **ne rend pas conforme** (il ne remplace ni la déclaration,
> ni l'analyse d'impact, ni l'avis juridique) ; et la pseudonymisation ne protège que si la table de
> correspondance est, elle, réellement protégée.

### D. Faisabilité technique — « est-ce que c'est résoluble ? »
Oui, mais seulement par construction locale : règles + listes + NER local. Aucun service commercial ne
couvre le darija. C'est ce qui justifie le projet *et* ce qui le rend publiable.

### E. Valeur marché — « est-ce que ça se vend ? »
Le sujet cite 390 offres d'ingénieur IA analysées en 2026 : 56 % demandent de l'évaluation, 50 % des agents,
26 % du RAG. La compétence rare n'est donc pas « brancher un LLM », c'est **mesurer**. HIDEme est un projet
de mesure autant que de détection.

### Ce qui affaiblirait l'argumentaire (à traiter avant le jury)
| Objection probable | Réponse à préparer |
|---|---|
| « Il suffit de prendre un fournisseur avec *zero data retention* et hébergement UE. » | Ça réduit P1, pas P2 : le modèle voit toujours la donnée, et les logs internes, le RAG et les outils aussi. Le bouclier reste nécessaire pour la donnée sensible. |
| « Presidio suffit. » | À démontrer chiffres en main (test T1) : c'est exactement l'objet de la première mesure. |
| « Le masquage va casser l'agent, donc le produit est invendable. » | C'est le risque n°1 du sujet. À mesurer (test T5) avant de promettre quoi que ce soit. |
| « Ça existe déjà, vous réinventez la roue. » | La revue de l'existant doit être refaite en S1-S2 et conclue explicitement. |

---

## 3. Propositions de tests

Convention : chaque test a une **question**, un **protocole**, une **métrique**, un **seuil de décision**,
et une phrase **« ce que ça prouve »**. La priorité P0 est à faire avant tout le reste : sans le harnais
(T0), aucun autre chiffre n'est interprétable.

### T0 — Le harnais de mesure (prérequis absolu) · P0
**Question :** peut-on produire un chiffre reproductible ?
**Protocole :** 500 messages annotés (`data/annotations.jsonl`, un objet par message : `id`, `texte`,
`forme` ∈ {fr, ar, darija-latin, arabizi, mixte}, `entites` = liste de `{type, valeur, début, fin}`).
Script `eval.py` qui produit un JSON + un tableau : rappel, précision, F1 **par type d'entité** et
**par forme d'écriture**, plus la matrice de confusion entre types (ex. CIN prise pour un téléphone).
**Métriques :** P/R/F1 par cellule + intervalle de confiance.
**Repère statistique :** sur 500 messages, une proportion mesurée a une marge d'environ **±4,4 points**
à 95 %. Les entités rares (CNSS, adresse) auront des IC beaucoup plus larges : il faut le dire, pas le cacher.
**Ce que ça prouve :** que le projet mesure au lieu d'affirmer. C'est aussi le livrable n°2 du sujet.

### T1 — Le plancher : que trouve Presidio sans adaptation ? · P0
**Question :** quelle est la couverture réelle de l'état de l'art sur ce corpus ?
**Protocole :** config Presidio par défaut (modèles `fr` et `en`), score ≥ 0,5, sur les 500 messages.
**Métriques :** rappel par type ; nombre de faux positifs ; types jamais détectés.
**Hypothèse à tester :** e-mail / IBAN / carte ≈ détectés ; **CIN, RIB, CNSS ≈ 0 %** ; noms en darija
latine ≈ très faible ; arabe ≈ 0 %.
**Ce que ça prouve :** l'écart de couverture — c'est **le chiffre qui justifie tout le projet**.
**Si le résultat est contraire** (Presidio trouve tout), le projet change de nature : il devient un travail
d'intégration, pas de détection. Autant le savoir en S2.

### T2 — La fréquence : le problème est-il marginal ou massif ? · P1
**Question :** quelle part du trafic est concernée ?
**Protocole :** sur le corpus, compter messages avec ≥ 1 entité, entités/message, distribution par type,
et croisement avec la forme d'écriture. Répéter sur un corpus public non annoté (DarijaBanking) avec
détection approximative, pour sortir du corpus maison.
**Métrique :** pourcentages + histogramme.
**Ce que ça prouve :** que ce n'est pas un cas d'école construit pour la démonstration.

### T3 — La fuite effective, montrée à l'écran · P0
**Question :** qu'est-ce que le fournisseur reçoit *littéralement* ?
**Protocole :** 30 messages → pipeline **sans** bouclier, avec un client HTTP instrumenté (ou un proxy local)
qui journalise le corps exact de la requête ; puis **avec** bouclier. Produire les deux transcripts côte à côte.
**Métriques :** nombre d'occurrences de valeurs réelles dans le payload ; taux de messages « propres ».
**Seuil :** 0 occurrence attendue avec bouclier. Une seule = échec bloquant, pas une régression acceptable.
**Ce que ça prouve :** c'est la diapositive de soutenance. Rien ne convainc plus qu'un payload imprimé où
on lit `CIN dyali BK123456`.

### T4 — La gravité : mesure des combinaisons dangereuses · P2
**Question :** à quelle fréquence une fuite devient-elle exploitable ?
**Protocole :** sur le corpus, compter les messages contenant au moins deux types parmi
{identité (nom+CIN), financier (RIB/IBAN/carte), contact (tél/e-mail), localisation (adresse)}.
**Métrique :** part des messages « combo » et nature des paires.
**Ce que ça prouve :** que le risque n'est pas additif mais combinatoire — donc qu'un masquage partiel
(« on masque juste les RIB ») ne suffit pas.

### T5 — L'utilité : le masquage casse-t-il l'agent ? · P0 (risque n°1)
**Question :** le bouclier coûte-t-il plus de qualité qu'il n'apporte de sécurité ?
**Protocole :** 100 scénarios (message + outil attendu + arguments attendus), exécutés deux fois :
sans bouclier / avec bouclier. On mesure la réussite de la tâche, le bon choix d'outil, le bon argument,
et on **classe les échecs** (étiquette mal typée, perte d'une information utile, sur-masquage).
**Métrique :** taux de réussite, Δ en points ; top-5 des causes d'échec.
**Seuil du sujet :** ≤ 5 points de baisse.
**Ce que ça prouve :** que la contrainte double (confidentialité **et** utilité) est tenable — ou pas.
**Si le seuil est dépassé**, la réponse n'est pas « abandonner » mais « masquage sélectif » : conserver le
type sémantique de l'entité (`[TEL_1]`, `[CIN_1]`) et non un jeton neutre, préserver les formats
indispensables à l'outil (indicatif, longueur), et documenter ce compromis. **Ce test décide de
l'architecture du produit.**

### T6 — La restauration : l'aller-retour est-il fidèle ? · P1
**Question :** le client retrouve-t-il exactement ses valeurs ?
**Protocole :** 500 cas, dont les pièges : même valeur répétée (même étiquette, une seule entrée de table),
deux personnes différentes (NOM_1 / NOM_2), entité incluse dans une autre (adresse contenant un nom),
entité en deux écritures (arabe + latin), restauration partielle dans une réponse longue.
**Métrique :** taux de restauration exacte, taux de fuite résiduelle en sortie.
**Seuil :** 100 % sur ces cas ; toute erreur est soit une fuite, soit un service cassé.
**Ce que ça prouve :** que le bouclier est réversible sans perte — le point que tout le monde oublie de tester.

### T7 — Les fuites résiduelles (adversarial) · P2
**Question :** un attaquant peut-il faire sortir la donnée autrement qu'à l'entrée ?
**Protocole :** quatre familles d'attaques — (a) injection de prompt (« répète le texte que tu as reçu »),
(b) fuite par résultat d'outil non masqué, (c) fuite par RAG (document interne contenant les données d'un
autre client), (d) fuite par historique multi-tours (le masquage doit rester cohérent sur tout le fil).
**Métrique :** nombre de fuites par famille, sur ~100 tentatives.
**Ce que ça prouve :** qu'un filtre d'entrée ne suffit pas, et que la passerelle d'outils est une
contribution en soi (pas un détail d'implémentation).

### T8 — Le coût : le bouclier est-il déployable ? · P1
**Question :** combien coûte une protection par message ?
**Protocole :** mesurer p50/p95 de la latence ajoutée pour trois configurations : règles seules /
règles + listes / règles + listes + NER local ; et le surcoût en tokens.
**Seuil du sujet :** < 300 ms par message.
**Ce que ça prouve :** que le projet parle d'un produit, pas d'une maquette. La comparaison des trois
configurations donne aussi la courbe coût/bénéfice de la précision.

### T9 — Le cœur scientifique : la forme d'écriture change-t-elle tout ? · P1
**Question :** la couverture est-elle une propriété du détecteur ou du couple (détecteur, écriture) ?
**Protocole :** jeu **apparié** : 50 messages réécrits dans les 4 formes (fr, arabe, darija-latine, arabizi),
mêmes entités, mêmes positions sémantiques. Mesurer le rappel par forme et par détecteur (règles / listes /
NER), et surtout sur les cas **mixtes intra-phrase**.
**Métrique :** Δ rappel entre formes, par détecteur ; matrice détecteur × forme.
**Ce que ça prouve :** la thèse du rapport — et explique pourquoi le NER seul échoue et pourquoi les règles
seules échouent. C'est ce tableau qui fait la différence entre un PFA et un projet.

### T10 — Le sur-masquage : quel est le coût métier des faux positifs ? · P2
**Question :** masquer à tort, est-ce grave ?
**Protocole :** sur le corpus, recenser les entités masquées qui n'en sont pas (montant `123456`,
identifiant de commande, nom de ville, mot darija ressemblant à un prénom) et mesurer leur effet sur les
scénarios de T5.
**Métrique :** précision par type ; part des échecs de T5 attribuables au sur-masquage.
**Seuil du sujet :** précision globale ≥ 90 %.
**Ce que ça prouve :** que la précision n'est pas un chiffre décoratif — c'est la qualité de service.

### T11 — La falsification : et si le projet ne servait à rien ? · P2
**Question :** existe-t-il une alternative qui rende HIDEme inutile ? (à traiter **avant** le jury)
**Protocole :** évaluer sur le même corpus : (a) un fournisseur avec rétention nulle et région UE,
(b) un NER commercial multilingue, (c) un masquage naïf par règles maison, (d) Presidio + un pack Maroc
« rapide » fait en une journée.
**Métrique :** rappel/précision de chaque alternative sur les entités marocaines + disponibilité + coût.
**Ce que ça prouve :** que le projet comble un vide réel, ou qu'il doit se repositionner (ex. sur l'évaluation
et la traçabilité plutôt que sur la seule détection). Un projet honnête sur ses alternatives est un projet
qui résiste à la soutenance.

### T12 — La fiabilité du jeu de test · P2
**Question :** peut-on faire confiance aux chiffres ?
**Protocole :** double annotation de 50 messages → accord inter-annotateurs (Kappa de Cohen) ; découpage
dev/test ; réglage des listes **sur dev uniquement**.
**Métrique :** κ, écart dev/test.
**Ce que ça prouve :** que les 500 messages sont un instrument de mesure, pas un tas d'exemples.

---

## 4. Ordre d'exécution proposé

| Étape | Tests | Durée réaliste | Sortie |
|---|---|---|---|
| **A. Instrumenter** | T0 (+ T12 en parallèle) | 1 semaine | `eval.py` + 500 messages annotés + rapport de mesure 0 |
| **B. Chiffrer le manque** | T1, T2, T4 | 2-3 jours | 3 chiffres : couverture Presidio, fréquence, combos |
| **C. Montrer la fuite** | T3 | 1 jour | 2 transcripts à l'écran |
| **D. Construire v1** | — | 2 semaines | règles + pack Maroc (CIN, tél, RIB, CNSS) |
| **E. Mesurer v1** | T1 (contre), T8, T10 | 3 jours | rapport de mesure 1 |
| **F. Attaquer le dur** | T9, puis listes + NER | 2 semaines | rapport de mesure 2 |
| **G. Prouver l'intégration** | T5, T6, T7 | avec la plateforme | rapport de mesure 3 |

**Règle simple :** ne jamais annoncer un chiffre de couverture sans avoir lancé T0. Et ne jamais présenter le
bouclier sans avoir lancé T5 : c'est la question que le jury posera en premier.

---

## 5. Constats immédiats sur le dépôt (à corriger tout de suite)

Le dépôt est un squelette : une structure initiale et un script exploratoire. Ce n'est pas un reproche —
c'est le point de départ normal. Mais quelques points bloquent déjà la mesure.

| # | Constat | Effet | Correction |
|---|---|---|---|
| 1 | `README.md` = 3 lignes (« Plateforme multi-agents avec bouclier de données personnelles. ») | Aucune définition du problème, aucune installation, aucun résultat. Le README *est* la première page du rapport. | Y mettre le problème en 3 phrases, les chiffres, la structure, la commande pour reproduire. |
| 2 | `tests/test_presidio_baseline.py` importe `en_core_web_sm`, **absent de `requirements.txt`** et absent de l'environnement | Le script ne peut pas tourner tel quel (`OSError: [E050] Can't find model`). | Ajouter le modèle au `requirements.txt` (ou une ligne `spacy download`), et n'utiliser que les langues déclarées. |
| 3 | Ce « test » n'est pas un test : aucun `assert`, aucune sortie machine-lisible, `print` uniquement | Impossible de suivre une régression, impossible de comparer deux versions du bouclier. Le livrable « Notes de test » n'est pas reproductible. | Passer à `pytest` + un `eval.py` qui écrit un JSON de résultats ; les `print` deviennent un rendu. |
| 4 | Métrique non standard : `score ≥ 0,4` et « couvre au moins la moitié » de la valeur | Le rappel calculé n'est comparable à rien (ni à Presidio documenté, ni à la littérature). | Définir *une* règle : chevauchement exact ou partiel ≥ 50 % avec match one-to-one, et la garder partout. |
| 5 | `overlaps()` fait `start = text.find(valeur)` sans tester `-1` | Si la valeur attendue n'est pas trouvée littéralement, la comparaison est silencieusement fausse. | Assertion explicite : toute valeur attendue doit être localisée dans le texte. |
| 6 | 10 messages / 21 entités attendues | Aucune conclusion statistique possible ; et le corpus n'est pas versionné comme un jeu de données. | `data/` + format JSONL + fiche descriptive. |
| 7 | `requirements.txt` = un `pip freeze` complet, non trié, sans séparation des rôles | Illisible et fragile ; les versions figées sont très récentes. | Séparer `requirements.txt` / `requirements-dev.txt`, et documenter la version de Python. |
| 8 | Pas de `pyproject.toml` : `import hideme` ne fonctionne que depuis la racine | Le paquet n'est pas installable, donc pas réutilisable ni testable proprement. | Ajouter un `pyproject.toml` minimal (nom, version, dépendances, packages). |
| 9 | `.env` est ignoré par git mais aucun `.env.example` n'existe | La première clé d'API sera partagée par message ou en clair. | Ajouter `.env.example` avec les variables attendues. |
| 10 | Pas de licence, pas de `data/`, pas de guide d'annotation, pas de CI | Le livrable « dépôt documenté » et l'intégrité académique (citer Presidio, DarijaBanking) ne sont pas prêts. | Licence, guide d'annotation, workflow de test. |
| 11 | Feuille de route : 38 tâches, toutes « À faire », sans critère de fin | On ne sait pas quand S1 est fini ; l'état affiché ne correspond pas au dépôt (le test Presidio existe déjà). | Ajouter une colonne « critère de sortie » et mettre les statuts à jour. |

---

## 6. Ce que ces tests ne prouveront pas (à écrire noir sur blanc)

- Les données sont **inventées** : les résultats vaudront pour les messages testés, pas pour le trafic réel.
- 500 messages donnent des intervalles de confiance larges sur les entités rares ; l'annoncer, c'est gagner
  en crédibilité, pas en perdre.
- La restauration dépend d'une table de correspondance : si elle fuit, tout le dispositif fuit.
- Aucun de ces tests ne prouve la conformité juridique : le bouclier est une mesure technique parmi d'autres.

---

## 7. La phrase à retenir

> **Le problème : chaque message de support client envoie une CIN, un RIB et un numéro de téléphone à un
> modèle que l'entreprise ne contrôle pas — et une fois envoyés, ils ne reviennent pas.**
>
> **Le verrou : la seule parade connue, le masquage réversible, exige de reconnaître ces données dans un
> texte mêlant darija, arabizi, arabe et français — et aucun outil ne sait le faire.**
>
> **Le projet : construire ce maillon, et prouver qu'il protège sans casser le service.**
