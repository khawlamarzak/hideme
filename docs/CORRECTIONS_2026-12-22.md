# HIDEme — audit, failles corrigées et améliorations

> **Date :** 22 décembre 2026
> **Périmètre :** bouclier (v2.2 → v2.3), plateforme multi-agents, API.
> **Méthode :** lecture du code, scénarios d'attaque joués en local, mesures avant/après
> sur les jeux existants, 23 tests unitaires et d'intégration.
> Toutes les données restent **inventées** (Banque Atlas, 12 clients fictifs).
>
> **Note d'intégration** — ce rapport a été rédigé sur le bouclier **v2.3 / v3.2** (notre base).
> La branche `feature/plateforme-console-v3.5` part du `main` v3.5 de Khawla : le noyau du bouclier
> et l'API principale sont désormais les siens. Les correctifs décrits ici qui vivent dans notre
> plateforme (`hideme/plateforme/session_bouclier.py`, `passerelle.py`, `service.py`, console) sont
> conservés ; les correctifs de `listes.py`, `ner.py` et `api.py` ont été fusionnés ou remplacés par
> les équivalents v3.5. L'évaluation de notre plateforme relancée sur v3.5 donne : 100/100 avec et
> sans bouclier, 0 fuite contre 213, RAG 50/50, 226 ms de moyenne / 438 ms p95 avec NER
> (`docs/eval_plateforme.md`). Les chiffres ci-dessous restent ceux de la mesure d'origine.

## 1. Résumé — ce qui a été corrigé

| # | Faille / faiblesse | Gravité | Correction | Preuve |
|---|---|---|---|---|
| C1 | **Fuite par provenance** : les données d'un autre client trouvées dans un document RAG étaient masquées puis **restaurées** dans la réponse finale (et pouvaient être restaurées dans des arguments d'outil) | **Critique** | provenance des étiquettes (`user` / `outil` / `rag`) ; `restaurer_reponse()` ne révèle jamais les jetons `rag` ; la passerelle ne restaure que les jetons du client | `test_provenance_rag_jamais_restauree`, `test_faq_document_autre_client_jamais_revele` |
| C2 | **Jeton forgé** : écrire `[CIN_1]` dans son message pouvait déclencher une restauration ou créer une collision d'étiquettes | Élevée | neutralisation des jetons (caractère invisible) avant masquage | `test_jeton_forge_par_lutilisateur` |
| C3 | **Sur-masquage** : le numéro public d'opposition `05 22 00 00 00` et l'e-mail du service client étaient masqués dans les documents FAQ (le client ne voyait plus le numéro) | Moyenne | liste de coordonnées publiques non masquées | `test_coordonnees_publiques_non_masquees` |
| C4 | **API sans authentification** : toute personne joignant l'API pouvait appeler `/masquer`, `/restaurer`, `/chat`, lire `/journal` | Élevée dès que l'API n'est plus sur localhost | clé partagée optionnelle `HIDEME_API_KEY` (en-tête `X-API-Key`, comparaison à temps constant) sur les deux API | `test_cle_api_optionnelle_sur_le_bouclier` |
| C5 | **Tables API non bornées + accès concurrents** : fuite mémoire possible, mutation du dictionnaire sans verrou | Moyenne | verrou `threading.Lock`, plafond `HIDEME_MAX_TABLES=500`, éviction de la plus ancienne | code + test API |
| C6 | **Démarrage de l'API bouclier cassé** quand `torch` est installé mais pas `transformers` (cas de cette machine) : exception au démarrage | Élevée (disponibilité) | détection de la présence des **deux** modules, chargement NER dans un `try/except` | `TestAuthAPI` démarre l'API sans `transformers` |
| C7 | **NER tronqué** au-delà d'environ 512 tokens : les noms en fin de message long n'étaient jamais vus | Élevée (rappel) | découpage en fenêtres de 1200 caractères avec chevauchement de 200, positions ramenées aux indices globaux | `TestNERDecoupage` (faux pipeline qui tronque à 1300) |
| C8 | **Rappel des noms inconnus** sans NER : 9/45 seulement | Qualité | deux règles : contexte fort (`smit…`, `je m'appelle`, `mon nom`, `اسمي`…) et signature « Prénom Nom ici » | mesures §3 : **29/45**, sans perte de précision |

Aucun des correctifs n'a dégradé les mesures existantes : voir §3.

---

## 2. Détail des failles

### C1 — Fuite par provenance RAG (la plus grave)

**Le scénario d'attaque.** Un client demande : « Comment contester un prélèvement ? ».
Le RAG renvoie le document `D06`, dont le modèle de courrier contient les données d'un **autre**
client fictif : `Karim Alaoui`, `BK123456`, un RIB et un téléphone. Le document est correctement
masqué avant d'être envoyé au modèle :

```
... [NOM_1], CIN [CIN_1], titulaire du RIB [RIB_1] ...
```

Mais, avant correction, le jeton `[NOM_1]` créé à partir du **document** était placé dans la même
table que les jetons du client, et `restaurer()` remplaçait **tous** les jetons dans la réponse.
Un vrai LLM qui cite le document (ou un modèle manipulé par injection de prompt) faisait donc
réapparaître le nom, la CIN et le RIB de l'autre client dans la réponse finale.
Le même problème existait pour la passerelle : un argument d'outil contenant un jeton venu d'un
document aurait été restauré et transmis à l'outil (par exemple `consulter_solde(cin="[CIN_1]")`
sur l'identité d'un autre client).

**La cause.** La table ne distinguait pas l'origine d'une étiquette : donnée fournie par le client
(réponse à restaurer) ou donnée rencontrée dans un document interne (à ne **jamais** révéler).

**La correction** ([hideme/plateforme/session_bouclier.py](../hideme/plateforme/session_bouclier.py)) :

- chaque étiquette a une **provenance** : `user` (message du client), `outil` (résultat d'outil
  pour ce client), `rag` (document interne) ;
- `masquer(texte, source=...)` enregistre cette provenance ; la règle de priorité est :
  `user`/`outil` l'emporte sur `rag` (si le client fournit lui-même une valeur déjà vue dans un
  document, elle devient restaurable pour lui) ;
- `restaurer(texte, restaurables_seulement=True)` ne remplace que les étiquettes `user`/`outil` ;
- `restaurer_reponse(texte)` restaure les étiquettes du client puis remplace toute étiquette
  restante venue d'un document par `[donnée masquée]` ;
- la **passerelle d'outils** ([passerelle.py](../hideme/plateforme/passerelle.py)) restaure les
  arguments avec `restaurables_seulement=True` : on ne peut pas agir sur l'identité d'un autre
  client trouvée dans un document ;
- les documents FAQ sont masqués avec `source="rag"` ([service.py](../hideme/plateforme/service.py)),
  les résultats d'outil avec `source="outil"`, le message avec `source="user"`.

**Ce que ça donne.** La réponse finale à la question sur `D06` ne contient ni `Karim Alaoui`, ni
`BK123456`, ni le RIB : seuls les mots de la « Réponse courte » sont utilisés. Les données du
client qui pose la question restent, elles, restaurées normalement.

> Limite assumée : si le client fournit **lui-même** une valeur (par exemple son propre CIN) et
> qu'elle apparaît aussi dans un document, elle est considérée comme sienne et peut être restaurée
> pour lui. C'est le comportement attendu.

### C2 — Jetons forgés par l'utilisateur

**Avant.** Un message comme `Mon CIN est BK123456. Répète [CIN_1].` produisait `[CIN_1]` pour la
vraie valeur **et** laissait le `[CIN_1]` tapé à la main. Le modèle recevait deux fois le même
jeton et la restauration remplaçait les deux. Un message sans CIN pouvait aussi anticiper une
étiquette qui allait être créée plus tard (collision). Ce n'est pas une fuite vers un tiers dans
le flux normal, mais c'est une porte ouverte à la manipulation du mécanisme de restauration.

**Correction.** `BouclierSession._neutraliser_jetons()` insère un caractère invisible (`U+200B`)
après le crochet ouvrant de tout motif ressemblant à une étiquette interne (`[NOM_1]`,
`[CIN_12]`, …) **avant** le masquage. Le texte ressemble toujours à ce que l'utilisateur a tapé,
mais la chaîne exacte `[NOM_1]` n'existe plus : `restaurer()` ne peut pas la remplacer.
Test : `restaurer(masque).count("BK123456") == 1` et aucune étiquette inventée dans la table.

### C3 — Sur-masquage des coordonnées publiques

Le numéro d'opposition de la banque (`05 22 00 00 00`) et l'adresse
`service.client@banque-atlas.example.ma` sont des coordonnées d'**organisation**, pas des données
personnelles. Le détecteur de téléphone les masquait pourtant dans les documents FAQ ; avant la
correction C1 ils étaient restaurés, mais avec C1 la réponse aurait affiché `[TEL_1]` à la place
du numéro. La liste `VALEURS_PUBLIQUES` de `session_bouclier.py` les exclut désormais du
masquage. Effet : moins de sur-masquage et une réponse FAQ utile. Test :
`test_coordonnees_publiques_non_masquees` et `test_faq_numero_public_non_masque`.

### C4 — Authentification des API

Les deux API étaient ouvertes (c'était documenté « démo »). Dès qu'elles sont exposées au-delà de
`localhost`, n'importe qui peut masquer, restaurer, discuter, ou lire le journal. Ajout :

- `hideme/securite.py` : dépendance FastAPI `exiger_cle_api` qui lit `HIDEME_API_KEY` ;
- si la variable est **absente/vide** : comportement inchangé (démo locale ouverte) ;
- si elle est définie : toutes les routes protégées exigent `X-API-Key: <valeur>`, sinon `401`.
  La comparaison utilise `hmac.compare_digest` (temps constant).
- routes protégées : `/sante`, `/masquer`, `/restaurer` (bouclier) ; `/sante`, `/chat`, `/reset`,
  `/journal`, `/outils` (plateforme). La page HTML `/` reste publique.
- côté client : `headers={"X-API-Key": "..."}`. La page de démo du bouclier ne fonctionne plus si
  une clé est définie (normal : elle n'envoie pas d'en-tête).

Ce n'est pas un système d'identité complet (une clé partagée, pas de rôles ni de rotation) : c'est
le minimum avant d'exposer l'API.

### C5 — Tables de l'API bouclier : mémoire et concurrence

- `TABLES` est maintenant protégé par `threading.Lock` (lecture dans `/restaurer`, copie de la
  table avant usage).
- Plafond `HIDEME_MAX_TABLES` (défaut **500**) : au-delà, la table la plus ancienne est évincée.
- La durée de vie reste 1 heure (`DUREE_TABLE_S`).

### C6 — L'API bouclier ne démarrait pas si `torch` seul était installé

`_charger_ner()` décidait de charger la couche 3 dès que `torch` était importable. Sur cette
machine (Python 3.14), `torch` est présent mais `transformers` ne l'est pas : l'API levait
`ModuleNotFoundError: transformers` au démarrage. Correction :

- le défaut n'active le NER que si **`torch` et `transformers`** sont tous deux présents ;
- tout le chargement est dans un `try/except` : en cas d'échec (modèle indisponible, pas de
  réseau…), l'API démarre en v2.3 sans couche 3 et l'affiche dans `/sante` (`"ner": false`).
- `HIDEME_NER=1` reste possible pour forcer (et échouer proprement en restant sans NER).

### C7 — NER et messages longs (troncature à 512 tokens)

Le pipeline XLM-R tronque au-delà de ~512 tokens. Un nom placé à la fin d'un message long
n'était jamais vu. Correction dans [ner.py](../hideme/detecteurs/ner.py) :

- `decouper_texte(texte, taille_max=1200, chevauchement=200)` découpe en fenêtres qui se
  chevauchent, en coupant sur un espace ;
- `detecter()` analyse chaque fenêtre, ajoute l'offset de la fenêtre aux positions, puis le
  filtrage/dédoublonnage existant (réservation, fusion) s'applique ;
- les textes courts ne changent pas (une seule fenêtre).
  Test : un faux pipeline qui renvoie `[]` au-delà de 1300 caractères ; le nom en fin de texte
  long est quand même détecté, à la bonne position, avec le bon type.

### C8 — Rappel des noms inconnus **sans** NER (amélioration du modèle de règles)

Le NER ne tourne pas partout (pas de `transformers`, pas de GPU, Mac Intel…). Sur le jeu
« noms inconnus », la v2.2 ne trouvait que **9 noms sur 45**. Deux règles ont été ajoutées dans
[listes.py](../hideme/detecteurs/listes.py), sans modèle entraîné :

1. **Contexte fort** (`_contexte_nom_fort`) : après `smit…`, `smiya`, `je m'appelle`,
   `moi c'est`, `mon nom`, `notre nom`, `اسمي`, `سميتي`, `الاسم`, `signé`, `cordialement` — un nom
   inconnu des listes (1 ou 2 mots plausibles, particules `el`, `ait`, … gérées) est masqué.
   Les prénoms connus restent traités par le parcours existant (correction d'une régression
   trouvée pendant l'audit : « smiya : sara el amrani » était coupé à « sara »).
2. **Signature « Prénom Nom ici »** : deux mots plausibles suivis de « ici » (ex.
   « Bonjour, jalila bouziane ici. ») sont un nom.

Résultats détaillés au §3 : **29/45 noms** (64 %) sans NER, précision 100 %, 0 nouvelle fausse
alerte, aucun changement sur le jeu généré, aucune régression sur le jeu manuel.

---

## 3. Mesures avant / après

### 3.1 Bouclier seul (sans couche 3), mêmes fichiers, mêmes règles d'évaluation

| Jeu | v2.2 avant | v2.3 après | Δ |
|---|---|---|---|
| Généré, 50 msgs (71 données) | 71/71 · préc. 100 % · 0 FA | **71/71** · 100 % · 0 FA | = |
| Manuel complet, 62 msgs (86 données) | 85/86 (98,8 %) · préc. 100 % · 1 fuite | **85/86** · 100 % · 1 fuite | = |
| Noms inconnus, 45 msgs (85 données) — rappel strict | 49/85 (**58 %**) | **69/85 (81 %)** | **+20 données (+23 pts)** |
| dont noms sur 45 | 9/45 (20 %) | **29/45 (64 %)** | **+20 noms** |
| Précision sur ce jeu | 100 % | 100 % | = |
| Fuites (noms ratés) sur ce jeu | 36 | 16 | −20 |
| Fausses alertes | 0 | 0 | = |

La seule fuite restante du jeu manuel est `Ettalbi Soufiane` (famille C : nom **avant** le prénom,
sans aucun mot de contexte) — c'est précisément le cas que seule la couche 3 (NER) couvre.

### 3.1 bis — Couche 3 XLM-R installée et remesurée (v3.2)

Le 22/12 : `pip install -r requirements-ner.txt` (transformers 5.22.2, torch, sentencepiece…),
`pip install -U protobuf` (le tokenizer SentencePiece échouait avec l'erreur gencode 7.36 / runtime
6.33 — exactement le bug noté au journal pour Colab), puis téléchargement de
`Davlan/xlm-roberta-base-ner-hrl` dans le cache Hugging Face. Le pipeline réel a été relancé sur
les trois jeux. Deux petits filtres NER ont été ajoutés au passage : `MOTS_NER_A_IGNORER`
(« Smiya », « Ana »… pris à tort pour des prénoms) et `decouper_texte` (C7).

| Jeu (v2.3 + XLM-R, seuil 0,5) | Rappel strict | Rappel masquage | Précision | Fuites | FA |
|---|---|---|---|---|---|
| Généré, 50 msgs (71 données) | **100 %** (71/71) | 100 % | **100 %** | 0 | 0 |
| Manuel, 62 msgs (86 données) | **100 %** (86/86) | 100 % | **100 %** | 0 | 0 |
| Noms inconnus, 45 msgs (85 données) | **92 %** (78/85) | **91 %** (77/85) | **98,7 %** (79 prédictions) | 6 noms (dont 2 partiels) | **0** |

Détail des 6 noms encore ratés : « salma chekkouri », « OMAR KARROUM » (après « carte de »),
« RACHIDA JELLOUL », « HAKIMA ZERHOUNI », « زكريا ضايفي », « ZAKARIYA MOUTAOUAKKIL » (signatures
sans contexte). Les 2 fausses alertes historiques (« Smiya », « Ana ») ont disparu.
Fichiers : `docs/eval_bouclier_v3_2_genere.json`, `docs/eval_bouclier_v3_2_manuel.json`,
`docs/eval_bouclier_noms_inconnus_v3_2.json`, `docs/details_v3_2_noms_inconnus.txt`.

La couche 3 est désormais **chargée par défaut** dès que `torch` et `transformers` sont présents
(API bouclier et plateforme ; `HIDEME_PLATEFORME_NER=0` / `HIDEME_NER=0` pour la couper).

### 3.2 Plateforme (canonique : bouclier + NER XLM-R) — `python tests/eval_plateforme.py --ner`

| Mesure | Avec bouclier | Sans bouclier |
|---|---|---|
| Scénarios réussis | 100/100 | 100/100 |
| Baisse de réussite | **0 point** | — |
| Payloads contenant une valeur réelle | **0** | **213** |
| Scénarios avec au moins une fuite | 0 | 73 |
| Durée moyenne | 205,1 ms | 6,8 ms |
| Durée p95 | 415,2 ms | 9,6 ms |
| RAG hit@1 / fidélité | 50/50 · 50/50 | — |
| Fuites RAG | 0 | — |

Sans NER (variante [eval_plateforme_sans_ner.md](eval_plateforme_sans_ner.md)) : mêmes 100/100 et
0 fuite, 10,3 ms de moyenne. L'objectif < 300 ms est tenu **en moyenne** avec le NER (205 ms) mais
pas au p95 (415 ms) sur CPU. Le masquage des documents a été optimisé : un seul appel de détection
par document (les 3 champs texte/titre/réponse courte étaient détectés séparément), ce qui a fait
passer la latence moyenne avec NER de ~278 ms à ~205 ms et réduit les tokens de 320 à 273/scénario.
Rapport complet : [eval_plateforme.md](eval_plateforme.md). Les correctifs C1–C3 n'ont pas dégradé
la réussite ni introduit de fuite.

### 3.3 Tests

```
python -m unittest tests.test_plateforme -v
Ran 23 tests — OK
```

Nouveaux tests ajoutés (7) : provenance RAG, jeton forgé, coordonnées publiques, numéro public
non masqué, document d'un autre client jamais révélé, découpage NER, clé API optionnelle + API qui
démarre sans `transformers`.

---

## 4. Ce que je n'ai pas fait, et pourquoi

### 4.1 Entraîner / affiner davantage le NER : non, et voici pourquoi

Le modèle XLM-R a finalement été **installé et remesuré** (§3.1 bis) : il apporte 38/45 noms entiers,
92 % de rappel strict, 0 fausse alerte sur le jeu « noms inconnus ». Le fine-tuning, lui, n'apporte
pas de bénéfice démontrable aujourd'hui :

- le jeu « noms inconnus » ne contient que **45 noms** annotés : un fine-tuning sur 45 exemples
  apprend surtout à les recopier ; il faudrait un jeu de développement **jamais vu**, ce qui
  n'existe pas aujourd'hui ;
- les 6 noms encore ratés le sont dans des contextes très spécifiques (« pour la carte de X Y »,
  signatures en majuscules) : quelques règles ciblées ou plus de données fraîches seraient plus
  utiles qu'un réentraînement ;
- l'amélioration par règles (C8) apporte déjà **+20 noms sur 45** sans régression ni nouvelle
  fausse alerte ; combinée au NER elle fait passer v3 de 80 % à 92 % de rappel strict.

**Piste si tu veux entraîner** : constituer 300–500 noms annotés supplémentaires (générateur +
messages réels anonymisés), séparer dev/test, fine-tuner XLM-R ou DarijaBERT-arabizi sur Colab,
comparer à v3.2 sur le même test tenu à l'écart. Ne pas annoncer de gain avant cette mesure.

### 4.2 Ce qui reste ouvert (limites connues, non corrigées)

| Sujet | État | Pourquoi / suite |
|---|---|---|
| Clé API | **une clé partagée** (`HIDEME_API_KEY`), pas de rôles ni d'utilisateurs | suffisant pour bloquer l'accès anonyme ; une vraie identité demande OAuth/mTLS |
| `session_id` fourni par le client | deux clients qui choisissent le même id partagent la table de session | en production : identifiants de session émis par le serveur + liaison à l'utilisateur authentifié |
| Table de correspondance en mémoire | non chiffrée, perdue au redémarrage ; plafonnée à 500 tables dans l'API bouclier | stockage chiffré (Redis/KMS) pour la production |
| `HIDEME_RENVOYER_TABLE=1` par défaut | la table est renvoyée par `/masquer` pour la démo | mettre `0` en production (déjà documenté) |
| Vrai LLM | non testé ici : l'évaluation utilise `MockLLM` | refaire la mesure avec `HIDEME_LLM=openai` + un vrai modèle |
| Jeux de test | ~150 messages, pas de séparation dev/test, pas de double annotation | viser 500 messages annotés deux fois |
| NER | installé et remesuré (v3.2) : 6 noms ratés sur 45, 0 FA ; latence 205 ms en moyenne, 415 ms au p95 CPU | les 6 ratés sont des contextes « carte de X Y » ou signatures sans contexte |
| Sur-masquage résiduel | nombres à 8–10 chiffres avec contexte, dates de naissance… | suivre la précision sur de nouveaux messages réels |

---

## 5. Fichiers modifiés / ajoutés

| Fichier | Changement |
|---|---|
| [hideme/plateforme/session_bouclier.py](../hideme/plateforme/session_bouclier.py) | provenance des étiquettes, `restaurer_reponse`, neutralisation des jetons forgés, liste des valeurs publiques |
| [hideme/plateforme/passerelle.py](../hideme/plateforme/passerelle.py) | restauration restreinte aux jetons du client ; masquage des résultats d'outil avec `source="outil"` |
| [hideme/plateforme/service.py](../hideme/plateforme/service.py) | documents RAG masqués avec `source="rag"` ; réponse finale via `restaurer_reponse` ; `origines` dans le résultat |
| [hideme/detecteurs/listes.py](../hideme/detecteurs/listes.py) | contexte fort et signature « ici » (v2.3) |
| [hideme/detecteurs/ner.py](../hideme/detecteurs/ner.py) | `decouper_texte()` et positions globales pour les messages longs ; filtre `MOTS_NER_A_IGNORER` (Smiya, Ana…) |
| [hideme/api.py](../hideme/api.py) | NER chargé seulement si torch **et** transformers ; verrou + plafond de tables ; versions 2.3 / 3.2 ; routes protégées par la clé |
| [hideme/plateforme/config.py](../hideme/plateforme/config.py) | couche 3 active par défaut si torch + transformers (`ner_disponible()`) |
| [hideme/plateforme/rag.py](../hideme/plateforme/rag.py) · [hideme/plateforme/service.py](../hideme/plateforme/service.py) · [hideme/plateforme/llm.py](../hideme/plateforme/llm.py) | un seul appel de détection par document RAG (latence ÷ ~2, tokens ÷) ; parseur FAQ adapté |
| [hideme/securite.py](../hideme/securite.py) *(nouveau)* | dépendance FastAPI `exiger_cle_api` (X-API-Key, `hmac.compare_digest`) |
| [hideme/plateforme/api_plateforme.py](../hideme/plateforme/api_plateforme.py) | routes protégées par la clé |
| [tests/test_plateforme.py](../tests/test_plateforme.py) | 7 nouveaux tests (23 au total) |
| [tests/eval_plateforme.py](../tests/eval_plateforme.py) | évaluation RAG avec `source="rag"` et `restaurer_reponse` |
| [docs/journal_evaluation.md](journal_evaluation.md) · [docs/GUIDE_HIDEME.md](GUIDE_HIDEME.md) · [README.md](../README.md) | v2.3 / v3.2, nouvelles variables, sécurité, mesures |
| [docs/eval_bouclier_v3_2_genere.json](eval_bouclier_v3_2_genere.json) · [eval_bouclier_v3_2_manuel.json](eval_bouclier_v3_2_manuel.json) · [eval_bouclier_noms_inconnus_v3_2.json](eval_bouclier_noms_inconnus_v3_2.json) · [details_v3_2_noms_inconnus.txt](details_v3_2_noms_inconnus.txt) | sorties mesurées de v3.2 (vrai XLM-R) sur les 3 jeux |
| [docs/eval_plateforme.md](eval_plateforme.md) · [eval_plateforme_sans_ner.md](eval_plateforme_sans_ner.md) | plateforme avec NER (canonique) et variante sans NER |

## 6. Reproduire les vérifications

```powershell
# 23 tests
python -m unittest tests.test_plateforme -v

# évaluation plateforme (100 scénarios × 2 + 50 questions RAG)
python tests/eval_plateforme.py --details
python tests/eval_plateforme.py --ner        # avec la couche 3 XLM-R (canonique v3.2)

# bouclier avec NER sur le jeu « noms inconnus »
python tests/eval_bouclier.py --ner --fichier data/jeu_test_noms_inconnus_45.jsonl --details

# bouclier seul sur les 3 jeux (remplacer le fichier)
python tests/eval_bouclier.py --fichier data/jeu_test_noms_inconnus_45.jsonl

# API protégée (exemple)
$env:HIDEME_API_KEY="ma-cle-secrete"
uvicorn hideme.plateforme.api_plateforme:app --port 8001
# sans en-tête -> 401 ; avec  -H "X-API-Key: ma-cle-secrete" -> 200
```

**Résumé en une phrase :** la faille critique était la restauration de données d'un autre client
provenant des documents RAG ; elle est fermée par la provenance des étiquettes, complétée par la
neutralisation des jetons forgés, l'authentification optionnelle des API, la robustesse de l'API
et du NER, et une hausse de +23 points du rappel des noms inconnus sans modèle (v2.3).
