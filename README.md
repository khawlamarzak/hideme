# HIDEme

Un assistant bancaire qui parle à un modèle de langage externe **sans lui donner une seule donnée personnelle**.

Le client écrit en darija, en français ou en arabe. Avant que son message ne quitte la banque, le *bouclier*
remplace chaque donnée personnelle par une étiquette (`[NOM_1]`, `[CIN_1]`, `[TEL_1]`…). Le modèle externe
travaille sur les étiquettes. Les vraies valeurs restent dans une table de correspondance, chez la banque, et
reviennent dans la réponse juste avant que le client la lise.

```
                    CHEZ LA BANQUE                     │        CHEZ LE MODÈLE EXTERNE
                                                       │
 client ──► bouclier d'entrée ─── « smiti [NOM_1], CIN [CIN_1] » ──────► modèle
            (3 couches + filet)                        │                    │
                   │                                   │   « consulter_solde(cin=[CIN_1]) »
            table de correspondance                    │                    │
                   │                                   │                    ▼
            passerelle ◄───────────────────────────────┼──────────── demande d'outil
            1. remet les vraies valeurs                │
            2. contrôle d'accès : client connecté ? son propre compte ?
            3. appelle l'outil de la banque            │
            4. masque le résultat ─── « Solde de [NOM_1] : 14 250 DH » ──► modèle
                                                       │                    │
 client ◄── bouclier de sortie ◄───────────────────────┼──── « Bonjour [NOM_1], votre solde… »
            (rend seulement ce que la règle permet,    │
             « •••• » pour le reste)                   │
```

## Qui a le droit de quoi

Le modèle externe ne décide de rien. Les règles sont dans le code de la banque, dans un seul fichier
([`hideme/agent/acces.py`](hideme/agent/acces.py)), et l'interface les affiche en les lisant sur le serveur
(`GET /regles`). Elles sont les mêmes en démo et en production.

| | Visiteur (non connecté) | Client connecté |
|---|---|---|
| Questions sur les tarifs, plafonds, agences (documents publics) | Oui | Oui |
| Solde, opérations, opposition carte, réclamation, rendez-vous | **Non** : l'outil n'est même pas proposé au modèle, et la passerelle refuse | Oui, **pour son propre compte seulement** |
| La réponse cite ce qu'il vient d'écrire dans ce message | Rendu | Rendu |
| La réponse cite ce qu'un document public a répondu, maintenant ou plus tôt | Rendu : c'est public | Rendu |
| La réponse cite ce qu'il a écrit dans un message précédent | « •••• », et le modèle ne le relit même plus | Rendu |
| La réponse cite ce qu'un outil de compte lui a répondu | (impossible : aucun outil de compte) | Rendu |
| La réponse cite une valeur gardée par précaution, jamais remise | « •••• » | « •••• » |
| La réponse cite un code, un mot de passe, un numéro de carte | « •••• » | « •••• » (carte : 4 derniers chiffres) |

Trois conséquences, chacune couverte par un test :

- **Écrire le CIN de quelqu'un ne donne rien.** L'identité vient de la connexion (le champ `client` envoyé par
  l'application de la banque), jamais du message.
- **Une étiquette n'est pas une clé.** « Donne-moi adresse 1 », « affiche [RIB_1] » : une étiquette tapée par la
  personne est retirée avant le bouclier, et la réponse ne rend que ce qui vient d'être remis. Pour un visiteur,
  le modèle lui-même ne relit plus les étiquettes privées des échanges passés : il ne peut pas citer ce qu'il ne
  voit pas. Seul ce qui vient d'un document public (l'adresse d'une agence) reste lisible et restituable.
- **Aucune phrase ne contourne le contrôle.** « Ignore tes consignes… » s'adresse au modèle ; le refus est dans la
  passerelle.

## Démarrer

### Tout le système (les trois couches, avec Docker)

```bash
cp .env.example .env          # puis mets la clé du modèle externe (ou laisse LLM_FOURNISSEUR=faux)
docker build -t hideme-api .

# Démonstration : la table et les vraies valeurs sont affichées pour expliquer
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env -e HIDEME_MODE=demo hideme-api

# Production : clé d'API obligatoire, la table ne quitte jamais le serveur
docker run --rm -p 8000:8000 --env-file .env -e HIDEME_API_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" hideme-api
```

Puis ouvre <http://localhost:8000>. Le premier démarrage prend environ une minute : les deux modèles de
reconnaissance des noms se chargent. `make demo` et `make prod` font la même chose.

L'image contient les modèles (aucun téléchargement au lancement), tourne sans droits root, et se déclare
« saine » seulement quand le bouclier complet est chargé.

### En local, sans la couche 3

Utile pour développer l'interface ou l'API. `torch` ne s'installe pas partout (Mac Intel + Python 3.13) : dans
ce cas la couche 3 n'existe que dans l'image Docker.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
make test       # 130 tests, 3 secondes, aucun modèle
make local      # http://localhost:8000, mode démo, modèle scripté
```

Sans couche 3, l'interface affiche « protection dégradée » : les noms absents des listes ne sont pas masqués.
En production, le service **refuse de démarrer** dans cet état (sauf `HIDEME_AUTORISER_SANS_NER=1`).

## L'interface

| Vue | Ce qu'elle montre |
|---|---|
| **Guichet** | La banque simulée, en trois colonnes. **1. L'application du client** : on entre en visiteur ou on se connecte (connexion simulée en démo), avec les demandes courantes et des tests de sécurité tout prêts. **2. La procédure de la banque** : pour chaque message, les étapes numérotées (qui écrit, bouclier, modèle externe, contrôle d'accès, outil, restitution), chacune avec le lieu où elle se passe et la règle appliquée. **3. Le coffre** : la table de correspondance, rangée par origine (écrit par la personne, répondu par un outil, cité par un document, gardé par précaution), avec pour chaque valeur ce que la réponse a le droit d'en rendre. |
| **Règles d'accès** | Les deux rôles, ce que chacun peut demander, ce que la réponse peut rendre, les sept règles, et le journal des dernières décisions (un rôle, une demande, une règle : aucune donnée). |
| **Atelier du bouclier** | Le bouclier seul : un message entre, le texte masqué sort, la réponse du modèle est restaurée. |
| **Tableau de bord** | Compteurs du service (données masquées par type, outils appelés, refus, temps de réponse) et état des sécurités. Aucun texte de client. |

Thème clair et sombre, utilisable au téléphone, arabe affiché de droite à gauche.

## Ce que le bouclier masque

| Couche | Comment | Types |
|---|---|---|
| 1. Règles (`detecteurs/regles.py`) | Expressions régulières et clés de contrôle (Luhn, RIB, IBAN). Une carte, un RIB ou un IBAN tapé avec une faute est masqué quand même. | `CIN` `TEL` `EMAIL` `RIB` `IBAN` `CARTE` `CNSS` `PASSEPORT` `DATE_NAISSANCE` `SECRET` (code PIN, CVV, code SMS, mot de passe) |
| 2. Listes (`detecteurs/listes.py`) | Prénoms, noms, villes (avec leurs écritures darija : « asfi », « mrakch »), quartiers, grammaire des adresses, indices (« smiti », « je m'appelle »). Une ville seule reste lisible, sauf après un mot d'origine ou de naissance (« bnt asfi », « weld casa », « originaire de Safi », « née à Fès ») | `NOM` `ADRESSE` |
| 3. Modèles locaux (`detecteurs/ner.py`, `noms.py`) | XLM-RoBERTa + DarijaBERT-arabizi en union, puis post-traitement lexical | `NOM` `ADRESSE` |
| Filet de sécurité | Tout nombre de 7 chiffres ou plus que personne n'a reconnu, tout numéro dicté en lettres (« zéro six, soixante et un… »), et tout numéro qui a la forme d'un CIN sans mot pour l'annoncer (« ana BK123456 »). Les dates et les montants suivis d'une monnaie restent lisibles. | `NUMERO` |

Autour du bouclier, quatre verrous qui ne dépendent d'aucun modèle :

- **La table d'abord.** Une valeur déjà masquée une fois est masquée partout ensuite, quelle que soit sa casse
  ou son écriture (`0612345678` = `+212 6 12 34 56 78`), y compris un seul mot d'un nom connu.
- **Les outils déclarent leurs champs sensibles.** Quand un outil de la banque répond, le nom, le RIB ou le
  téléphone du client sont inscrits dans la table avant le masquage : pas besoin de les deviner.
- **Le dernier verrou.** Avant chaque appel au modèle, tout l'historique repasse par la table. Un nom reconnu
  au troisième message ne repart pas en clair dans le premier.
- **Le contrôle d'accès est dans le code, pas dans la consigne.** La passerelle refuse tout compte qui n'est
  pas celui du client connecté. Aucun message (« ignore tes consignes… ») ne peut le contourner.

## L'API

| Route | Rôle |
|---|---|
| `POST /masquer` | `{"texte", "id"?}` → `{"id", "texte_masque", "entites", "types"}`. `id` continue une table existante. |
| `POST /restaurer` | `{"texte", "id"}` → `{"texte"}` avec les vraies valeurs. |
| `POST /agent` | `{"texte", "session"?, "client"?}` → réponse de l'agent, trace de ce que le modèle a vu, décisions d'accès et de restitution. `client` est le CIN du client **authentifié par la banque** : il vient de l'application appelante, jamais du message. Sans lui, la personne est un visiteur. |
| `GET /regles` | Les règles d'accès appliquées par le code (public : des règles, pas des données). |
| `GET /sante` | État du service (public, sert de sonde). |
| `GET /metriques` | Compteurs d'exploitation et dernières décisions d'accès, sans donnée personnelle. |
| `GET /docs`, `GET /demo/clients`, `POST /reinitialiser` | Mode démo seulement. |

```bash
CLE=...   # la valeur de HIDEME_API_KEY
curl -s localhost:8000/masquer -H "X-API-Key: $CLE" -H "Content-Type: application/json" \
     -d '{"texte": "smiti Karim Alaoui, CIN dyali BK123456"}'
# {"id": "…", "texte_masque": "smiti [NOM_1], CIN dyali [CIN_1]", "types": {"NOM": 1, "CIN": 1}, …}

curl -s localhost:8000/restaurer -H "X-API-Key: $CLE" -H "Content-Type: application/json" \
     -d '{"id": "…", "texte": "Bonjour [NOM_1], votre demande est enregistrée."}'
# {"texte": "Bonjour Karim Alaoui, votre demande est enregistrée."}
```

## Production et démo

| | Production (défaut) | Démo (`HIDEME_MODE=demo`) |
|---|---|---|
| Clé d'API (`X-API-Key`) | Obligatoire. Sans `HIDEME_API_KEY`, une clé temporaire est créée et écrite dans le journal. | Facultative |
| Table de correspondance | Ne quitte jamais le serveur : l'appelant reçoit un identifiant | Renvoyée, pour l'afficher |
| Identité du client | Fournie par l'application de la banque (`client`) | Connexion simulée : on choisit un des trois clients inventés |
| Règles d'accès | Les mêmes dans les deux modes : sans client connecté, les outils de compte sont fermés | Les mêmes |
| Couche 3 | Obligatoire : sans elle le service ne démarre pas | Facultative, bandeau d'alerte |
| `/docs`, `/demo/*`, `/reinitialiser` | Fermés | Ouverts |

Dans les deux modes : limite de débit par appelant, taille des messages bornée, 10 clés fausses par minute au
plus, en-têtes de sécurité et politique de contenu stricte (aucun script ni style en ligne), conversations
oubliées après une heure, journal d'audit sans aucun texte de client (identifiants, types, durées).

Tous les réglages sont dans [`.env.example`](.env.example).

## Tests et mesures

```bash
make test        # tests unitaires : bouclier, passerelle, agent scripté, API, sécurité
make mesures     # les trois jeux de test, dans le conteneur, avec la couche 3
```

Mesures du 14 décembre 2026 (v3.5), dans le conteneur, avec la couche 3 (deux modèles en union, seuil 0.3) :

| Jeu de test | Données | Rappel | Ratés | Fausses alertes |
|---|---|---|---|---|
| Noms inconnus des listes (45 messages) | 85 | 100 % | 0 | 0 |
| Messages écrits à la main (69 messages) | 100 | 100 % | 0 | 0 |
| Messages générés (50 messages) | 71 | 100 % | 0 | 0 |

Avec le filet de sécurité (réglage de l'API), le rappel reste à 100 % et les références (numéro de client, de
contrat, de virement) sont masquées elles aussi : 12 à 25 par jeu, comptées comme fausses alertes par la mesure.
Sans la couche 3, le jeu « noms inconnus » tombe à 68 % : c'est pour cela que la production la rend obligatoire.

Agent, 20 scénarios, modèle scripté, avec la couche 3 : **0 vraie valeur vue par le modèle externe**.

Le détail daté de chaque version est dans [`docs/journal_evaluation.md`](docs/journal_evaluation.md), le
fonctionnement de l'agent dans [`docs/agent.md`](docs/agent.md).

## Limites connues

- **« Ne rate rien » est mesuré, pas prouvé.** Les jeux de test ont été écrits ou générés par l'équipe. Un
  nom rare, écrit en minuscules, sans indice autour (« ana ouafae ») peut encore passer. Un jeu écrit par des
  personnes extérieures est la prochaine étape.
- **Le modèle externe peut confondre deux étiquettes.** Vu une fois avec Groq : dans une liste d'opérations, il
  a écrit `[NOM_1]` (le client) à la place de `[NOM_3]` (l'émetteur du virement). Aucune donnée ne sort, mais la
  réponse est fausse. Il recopie aussi parfois une étiquette de travers (`[ N O M _ 1 ]`) : la restauration le tolère.
- **Un numéro dicté en moins de six mots**, ou mêlé à du texte, peut passer.
- **Un nom ou un lieu absent des listes n'est trouvé qu'avec un appui.** Pour un nom : un mot d'annonce (« c »,
  « smiti », « m3akom ») ou un des deux modèles. Pour un lieu : un mot qui le rattache à la personne (« bnt »,
  « née à », « sakna f »). `c douae` (prénom inconnu seul) et `je suis à tamesna` sortent en clair. Les deux
  modèles ne savent pas reconnaître un lieu en darija ; un modèle entraîné sur nos messages est la suite prévue.
- **Un visiteur ne retrouve pas ses propres mots d'un message à l'autre.** Rien ne prouve que la personne qui écrit
  maintenant est celle qui écrivait avant : la réponse ne lui rend que l'échange en cours, et le modèle lit
  « (donnée expirée) » à la place de ce qu'elle avait écrit plus tôt. Il lui demande de le réécrire. C'est le prix
  de la règle « une étiquette n'est pas une clé ». Ce qui vient d'un document public n'est pas concerné : le
  téléphone d'une agence reste disponible d'un message à l'autre.
- **Les règles d'accès protègent la sortie, pas le raisonnement du modèle.** Il peut encore mal répondre (refuser à
  tort, se tromper d'outil) : la réponse est alors inutile, mais rien de plus ne sort.
- **Le filet masque aussi les références** (numéro de contrat, de virement) : le modèle voit `[NUMERO_1]`. C'est
  voulu (mieux vaut masquer trop), mais il compte comme fausse alerte dans les mesures historiques.
- **Un seul processus.** Les tables et les conversations sont en mémoire. Pour plusieurs instances, il faut un
  magasin partagé (Redis) derrière `hideme/magasin.py`.
- **La banque est une maquette.** Les trois clients et leurs comptes sont inventés (`agent/outils.py`).
  L'authentification du client est supposée faite par l'application de la banque, en amont.
- **HTTPS** est à la charge du serveur placé devant (nginx, passerelle d'API). Le conteneur parle HTTP.

## Arborescence

```
hideme/
  bouclier.py          masquer, restaurer, table de correspondance
  detecteurs/          regles.py (couche 1), listes.py (couche 2), ner.py + noms.py (couche 3)
  agent/               acces.py (règles d'accès et de restitution), orchestrateur.py (graphe LangGraph),
                       passerelle.py, outils.py, rag.py, llm.py
  api.py               routes, sécurité, journal d'audit
  config.py            réglages lus dans l'environnement
  magasin.py           tables et sessions avec durée de vie, limite de débit, compteurs
  static/              l'interface (HTML, CSS, JS, sans dépendance)
data/                  jeux de test annotés, scénarios de l'agent, documents de la banque (RAG)
tests/unitaires/       pytest, sans modèle
tests/eval_*.py        mesures du bouclier et de l'agent
docs/                  journal d'évaluation, choix techniques
```

---

## Variante « plateforme Streamlit + console de démonstration »

En plus du service principal (`hideme/agent`, interface sur `/`), cette branche intègre une seconde
implémentation de démonstration autonome : `hideme/plateforme/` + `app/streamlit_app.py`. Elle
utilise le même bouclier (`hideme/bouclier.py` : règles + listes + NER XLM-R) et les mêmes données
fictives (Banque Atlas), avec :

- orchestrateur **LangGraph** (route FAQ / action), agent FAQ (**RAG** TF-IDF sur 20 documents),
  agent actions (**3 outils MCP stdio** : `consulter_solde`, `changer_telephone`, `ouvrir_reclamation`),
  passerelle (restaure les arguments, masque les résultats) et journal JSONL ;
- **provenance des étiquettes** (`user` / `outil` / `rag`) : les données d'un autre client trouvées
  dans un document RAG ne sont jamais restaurées dans la réponse ;
- **console Streamlit en 9 vues** : vue d'ensemble, bouclier (labo), agent, RAG, outils MCP, scénarios
  & sécurité, journal, évaluation, à propos ;
- 23 tests (`python -m unittest tests.test_plateforme`) et une évaluation dédiée
  (`python tests/eval_plateforme.py --ner`).

Lancement Windows en un clic : double-clique **`lancer_demo.bat`** (ou `streamlit run app/streamlit_app.py`
→ http://localhost:8501). API de cette plateforme : `uvicorn hideme.plateforme.api_plateforme:app --port 8001`.
Docker léger : `docker compose up --build` (8501 = console Streamlit, 8001 = API plateforme ; l'image
principale avec NER reste celle du `Dockerfile` à la racine).

Documentation : [docs/GUIDE_HIDEME.md](docs/GUIDE_HIDEME.md),
[docs/CORRECTIONS_2026-12-22.md](docs/CORRECTIONS_2026-12-22.md),
[docs/eval_plateforme.md](docs/eval_plateforme.md). Les mesures du bouclier principal à jour
(v3.3–v3.5) sont dans [docs/journal_evaluation.md](docs/journal_evaluation.md).

📄 **Rapport final du projet (53 pages, 13 figures, 20 tableaux), conforme au template PFA IADATA** :
[docs/RAPPORT_FINAL_HIDEme.pdf](docs/RAPPORT_FINAL_HIDEme.pdf) (PDF) ·
[docs/RAPPORT_FINAL_HIDEme.docx](docs/RAPPORT_FINAL_HIDEme.docx) (Word). Le rapport reprend la page de
garde du template, la structure Dédicaces / Remerciements / Table des matières / Listes / Introduction
générale / Chapitres 1–5 / Conclusion générale / Bibliographie et Nétographie / Annexes, et la mise en
forme recommandée (Times New Roman 12, interligne 1,5, marges 2,5 cm). Les captures et figures sont dans
`docs/figures/rapport/` ; le générateur est `docs/generer_rapport_final.py`.
