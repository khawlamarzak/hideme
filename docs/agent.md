# L'agent HIDEme : orchestrateur, passerelle d'outils, Banque Atlas

## Le besoin

Un service client bancaire veut un assistant qui agit : bloquer une carte, donner un solde, ouvrir une
réclamation. Le « cerveau » est un grand modèle externe (Mistral, Groq, OpenAI…). Le texte des clients
contient des noms, des CIN, des téléphones. Il ne doit pas sortir de l'entreprise. Et les outils de la banque
renvoient eux aussi des données personnelles (le nom du client, le nom d'un bénéficiaire, un RIB).

## La solution : quatre nœuds (LangGraph)

```
client ──> bouclier_entree ──> modele ──(appels d'outils)──> passerelle ──> modele ──> … ──> bouclier_sortie ──> client
              masque                 ne voit que des              restaure les étiquettes,              restaure
              [NOM_1] [CIN_1]        étiquettes                   appelle l'outil, masque le résultat     la réponse
```

| Nœud | Fichier | Ce qu'il fait |
|---|---|---|
| bouclier_entree | `hideme/bouclier.py` `masquer_cumule` | masque le message, remplit la table `{"[CIN_1]": "BK123456"}` qui reste en mémoire chez nous |
| modele | `hideme/agent/llm.py` | envoie l'historique **masqué** + la liste des outils au modèle externe ; reçoit une réponse ou des appels d'outils |
| passerelle | `hideme/agent/passerelle.py` | `cin="[CIN_1]"` → `cin="BK123456"`, appelle l'outil, puis masque le résultat avec la même table |
| bouclier_sortie | `hideme/bouclier.py` `restaurer` | `Salam [NOM_1]` → `Salam Karim Alaoui` pour le client |

Deux règles du masquage cumulé qui comptent pour l'agent :
- **même table pour toute la conversation** : `[CIN_1]` garde le même sens au 1er et au 5e message ;
- **table d'abord** : une valeur déjà connue est masquée même si aucun détecteur ne la revoit
  (le nom du client qui revient dans le résultat d'un outil).

## Les outils (Banque Atlas, inventée)

`hideme/agent/outils.py` : `consulter_solde`, `dernieres_operations`, `bloquer_carte`, `ouvrir_reclamation`,
`prendre_rdv`, `rechercher_faq` (mini base documentaire par mots-clés). Trois clients inventés. Aucune vraie donnée.

## Le RAG : la base documentaire de la banque (`hideme/agent/rag.py`, `data/docs_banque/`)

Le besoin : l'agent doit répondre avec les règles de la banque (frais, plafonds, délais, procédures, agences),
pas avec ce que le modèle externe croit savoir. Et ces documents restent chez la banque.

Huit documents inventés (cartes, opposition, virements, application, agences, ouverture de compte, réclamations,
chéquier), découpés en 25 passages, un par sous-titre. Chaque passage reçoit un vecteur calculé localement par
`intfloat/multilingual-e5-small` (118 M de paramètres, français et arabe, CPU, dans Docker). À la question du
modèle, on prend les 3 passages les plus proches (cosinus), avec un bonus de mots-clés pour le darija et
l'arabizi que le modèle d'embedding connaît mal (`lfrais`, `tsar9at`, `wa9t`…). Sans torch, sur le Mac,
les mots-clés seuls, pondérés par rareté, font tourner la démo.

Le résultat du RAG passe par la passerelle comme tout résultat d'outil : le document des agences contient des
noms de responsables et des téléphones (inventés) ; ils sont masqués avant d'atteindre le modèle, et restaurés
pour le client. Dans l'interface, les passages retrouvés s'affichent côté banque, avec leur source et leur score.

## Le modèle externe

Choisi par `.env` : `LLM_FOURNISSEUR=mistral` et `MISTRAL_API_KEY=...` (ou `groq` / `GROQ_API_KEY`, etc.).
Sans clé : `faux`, un automate à mots-clés qui imite les appels d'outils. Il sert aux tests et de secours
si le réseau tombe pendant la démo. Il ne comprend rien : ce n'est pas un modèle de langage.

Choix du 12 décembre 2026 : Mistral, plan Experiment (gratuit, 1 requête/s). **Abandonné le 13 décembre** :
sur le compte créé ce jour-là, la console Mistral ne propose plus d'usage API gratuit (plan « Gratuit » = Vibe
seulement ; l'API demande le pay-as-you-go ou le plan Pro à 11,99 $/mois). L'API a répondu 402
`billing_no_api_budget_configured`.
**Choix final : Groq, plan gratuit** (sans carte), modèle `openai/gpt-oss-120b`, appels d'outils pris en charge.
Limites du plan gratuit (doc Groq, décembre 2026) : 30 requêtes/min, 1 000/jour, 8 000 tokens/min. La limite de
tokens est serrée pour un agent : le client réessaie automatiquement en cas de 429 (`max_retries=6`).
Les plans gratuits (Mistral, Gemini, Groq) peuvent utiliser les requêtes pour entraîner leurs modèles : c'est
exactement pour cela que le bouclier existe. Le modèle ne reçoit que des étiquettes.
Pour une vraie banque : plan payant sans entraînement, ou modèle hébergé au Maroc ou en Europe.

## Comment lancer

```bash
python tests/test_agent.py              # tests hors ligne, modèle faux, sans clé
python tests/demo_agent.py              # scénario de 4 messages, modèle choisi par .env (v2.2 sans NER)
python tests/demo_agent.py --faux       # idem, modèle faux
uvicorn hideme.api:app --reload         # http://localhost:8000/agent   (v2.2 sans NER, modèle de .env)

docker build -t hideme-api .
docker run --rm -p 8000:8000 --env-file .env hideme-api            # v3.2 + modèle de .env
docker run --rm -v "$PWD":/app --env-file .env hideme-api python tests/demo_agent.py --ner   # scénario avec couche 3
```

## La vérification qui compte

`Agent.fuites_vers_modele()` relit tout ce que le modèle a vu (messages masqués, résultats d'outils masqués,
arguments d'appels) et cherche chaque vraie valeur : celles de la table, et toutes les valeurs sensibles du
système bancaire (`outils.VALEURS_SENSIBLES`), y compris les noms de tiers qui ne sont pas dans la table.

Résultat du 12 décembre, modèle faux, **sans couche 3** (Mac, v2.2) : 0 valeur de la table vue par le modèle ;
**1 fuite hors table** : « Youssef Berkani », bénéficiaire d'un virement dans `dernieres_operations`, nom absent
des listes, sans mot de contexte. C'est précisément le cas que la couche 3 règle. À remesurer dans Docker
avec `--ner` : attendu 0.

Leçon : la passerelle d'outils a besoin du bouclier complet, NER compris. Un simple masque sur le message du
client ne suffit pas : les fuites viennent aussi du système d'information de la banque.

## Premier vrai test (13 décembre, Groq gpt-oss-120b, Mac, v2.2 sans couche 3)

Scénario de `tests/demo_agent.py`, 4 messages : le modèle a choisi le bon outil à chaque fois (blocage de carte,
solde, opérations, FAQ), a passé les étiquettes telles quelles (`cin="[CIN_1]"`), a réutilisé `[CIN_1]` du 1er
message pour le 2e, et a répondu en darija au message en darija. 1,2 à 1,8 s par message.
Fuite constatée : « Youssef Berkani » (tiers dans l'historique), comme prévu sans couche 3.
Deux retouches de la consigne après ce test : répondre dans la langue du dernier message (le modèle était
repassé au français), et ne rien conclure que les outils ne disent pas (il avait écrit que le virement
« n'apparaît pas comme crédité », ce que l'outil ne dit pas).

## Évaluation de bout en bout : `tests/eval_agent.py`

20 scénarios dans `data/scenarios_agent.jsonl` (8 fr, 6 darija, 4 arabe, 2 mixte), couvrant les 6 outils, un CIN
inconnu, et deux cas où l'agent doit demander une information au lieu d'agir (CIN manquant, date manquante).
Quatre mesures par scénario : bon outil, arguments restaurés corrects, réponse contenant ce que le client attend,
fuites vers le modèle (table + valeurs sensibles de la banque).

| Modèle | Couche 3 | Bon outil | Arguments | Réponse | Fuites vers le modèle | Latence |
|---|---|---|---|---|---|---|
| faux (automate) | non | 14/20 | 14/20 | 14/20 | 5 | 3 ms |
| Groq gpt-oss-120b | non (Mac, v2.2) | **20/20** | **20/20** | 17/20 | **7** | 1,7 s |
| Groq gpt-oss-120b | oui, v3.2 (Docker) | **20/20** | **20/20** | 19/20 | **0** | 2,1 s |

Mesuré le 13 décembre 2026 (`docs/eval_agent_groq_v2_2.json`, `docs/eval_agent_groq_v3_2.json`).

**Résultat central de la soutenance** : même modèle, mêmes 20 scénarios. Sans la couche 3, 7 vraies valeurs
atteignent le modèle externe (noms de clients et de tiers sortis des outils, nom écrit en arabe par le client et
renvoyé en latin par la banque). Avec le bouclier complet, zéro. Et l'agent reste aussi bon : 20/20 au choix de
l'outil et aux arguments, en français, darija, arabe et mixte, avec environ 0,4 s de plus par message pour les
deux modèles NER (CPU, conteneur Docker sur un Mac Intel).

Les 3 et 1 réponses « KO » ne sont pas des erreurs de l'agent mais de format : le contrôle cherche « 18/12/2026 »
et le modèle a écrit la date en toutes lettres, ou « REC-… » et le modèle a reformulé le numéro de ticket.
Les deux scénarios « ne pas agir » (CIN manquant, date manquante) sont réussis : l'agent pose la question.

Les 5 fuites sans couche 3 sont instructives : « Zakaria Toumi » (le client a écrit son nom en arabe, l'outil le
renvoie en latin, forme absente de la table) et « Hind Berkani » (« Hind Berkani ici » : nom absent des listes,
pas de mot de contexte). La couche 3 doit les rattraper. L'automate sert ici à valider le banc d'essai, pas à juger
l'agent : ses 6 erreurs sont des limites de ses mots-clés.

## L'interface de démonstration (`hideme/static/index.html`, 13 décembre)

Une seule idée visuelle : une ligne verticale. À gauche, chez la banque, les vraies valeurs. À droite, chez le
modèle externe, les étiquettes. Chaque étape d'un tour s'affiche de son côté ; un connecteur marque ce qui
traverse la ligne (masqué vers la droite, étiquettes vers la gauche). Un verdict clôt chaque tour : aucune valeur
réelle n'a franchi la ligne, ou la liste de celles qui l'ont fait. Un interrupteur « Couche 3 » permet de rejouer
le même message sans la reconnaissance de noms, pour montrer la fuite en direct devant le jury.
« Nouvelle conversation » remet la banque de démo à zéro, pour pouvoir rebloquer la même carte.
Page du bouclier seul : `/bouclier`.
