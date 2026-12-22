# HIDEme — guide complet d'utilisation

> **Ce que c'est :** la plateforme multi-agents HIDEme *finie* — bouclier de données personnelles,
> orchestrateur LangGraph, deux agents spécialisés, RAG sur 20 documents, trois outils MCP simulés,
> passerelle d'outils, journal de traçabilité, démo Streamlit, API, évaluation et Docker.
>
> **Ce que tu lis :** comment lancer chaque chose, ce que l'utilisateur voit (**fonctionnalités
> visibles**), ce qui travaille derrière (**fonctionnalités cachées / avancées**), et le détail du
> fonctionnement.
>
> **Source :** le sujet détaillé [HIDEme_sujet_detaille_G6.pdf](HIDEme_sujet_detaille_G6.pdf).
> Toutes les données (clients, banque « Banque Atlas », documents, messages) sont **inventées**.
>
> **Note d'intégration (branche `feature/plateforme-console-v3.5`)** — ce guide décrit la **variante
> Streamlit** (`hideme/plateforme/` + `app/streamlit_app.py`), branchée sur le **bouclier du `main`
> v3.5** (`hideme/bouclier.py`, `hideme/agent/`, interface sur `/`). Les mentions « v2.3 / v3.2 »
> sont les versions historiques de nos mesures avant la fusion. Les chiffres de la plateforme
> (§5) ont été relancés sur le noyau v3.5. Pour le service principal v3.5 (API `/agent`, règles
> d'accès, interface intégrée), la référence est le [README](../README.md) et [docs/agent.md](agent.md).

---

## 1. En deux minutes

### 1.1 Les trois portes d'entrée

| Ce que tu veux faire | Commande | Adresse |
|---|---|---|
| Voir la démo (chat + panneaux + journal) | `streamlit run app/streamlit_app.py` | http://localhost:8501 |
| Appeler la plateforme par HTTP | `uvicorn hideme.plateforme.api_plateforme:app --port 8001` | http://localhost:8001/docs |
| Utiliser seulement le bouclier (API) | `uvicorn hideme.api:app --port 8000` | http://localhost:8000 |
| Utiliser le bouclier en Python | `python hideme/bouclier.py` | — |

### 1.2 Installation

```powershell
# à la racine du dépôt
python -m venv .venv
.venv\Scripts\activate                 # macOS / Linux : source .venv/bin/activate

# plateforme (FastAPI, uvicorn, LangGraph, MCP, Streamlit, scikit-learn, numpy)
pip install -r requirements-plateforme.txt

# bouclier seul : rien à installer (stdlib uniquement)
# couche 3 (NER local, optionnelle) : pip install -r requirements-ner.txt  (~1 Go de modèle)
#   si transformers 5.x : python -m pip install -U protobuf  (sinon erreur gencode/runtime au tokenizer)
#   déjà installé sur cette machine le 22/12/2026 (transformers 5.22.2, torch, sentencepiece)
```

> Le bouclier (règles + listes) n'a **aucune dépendance**. Le modèle par défaut de la plateforme
> est un `MockLLM` déterministe : tout tourne **hors ligne, sans clé d'API**.

**Lancement en un clic (Windows)** : double-clique `lancer_demo.bat` à la racine du dépôt (ou
`powershell -ExecutionPolicy Bypass -File .\lancer_demo.ps1`). Le lanceur installe les dépendances
de la plateforme si besoin, démarre Streamlit, attend que `http://127.0.0.1:8501` réponde et ouvre
le navigateur. Si la console tourne déjà, il ouvre simplement la page. Équivalent manuel :
`streamlit run app/streamlit_app.py`.

### 1.3 Parcours de démonstration en 5 minutes (soutenance)

La console Streamlit a **9 vues** (menu dans la barre latérale) : 🏠 Vue d'ensemble · 🛡️ Bouclier (labo) ·
💬 Agent · 📚 RAG (documents) · 🔌 Outils MCP · 🧪 Scénarios & sécurité · 📜 Journal · 📊 Évaluation · ℹ️ À propos.

1. `streamlit run app/streamlit_app.py` → http://localhost:8501 (démarrage ~10 s : chargement du NER XLM-R).
2. **🏠 Vue d'ensemble** : état (bouclier v3.2, NER actif, RAG 20 docs, 3 outils, 100 scénarios, 23 tests)
   et chiffres clés.
3. **🛡️ Bouclier (labo)** : clique « Nom + CIN + téléphone » → « Masquer ce texte » → entités, masque,
   table ; puis « Restaurer ». Essaie aussi « Nom inconnu (NER) » et « Pièges : rien à masquer ».
4. **💬 Agent** : Exemple 1 → *« Le solde de votre compte est de 12450.50 MAD. »* Ouvre
   **👁️ Ce que le modèle a vu** : le message contient `[CIN_1]`, jamais `BK123456` ; le résultat
   d'outil contient `[NOM_1]`, `[RIB_1]`, `[TEL_1]`. Ouvre **🗂️ Table de correspondance** et
   **🔐 Détails internes (admin)** (arguments vus par le modèle vs arguments réels reçus par l'outil,
   provenance des étiquettes).
5. Désactive **Bouclier actif (vue Agent)** dans la barre latérale, repose la même question : le
   payload contient maintenant `BK123456` en clair. C'est la « diapositive de soutenance ».
6. **📚 RAG (documents)** : « Comment faire opposition sur ma carte ? » → `D03`, le numéro public
   `05 22 00 00 00` reste lisible. Puis « Comment contester un prélèvement ? » → `D06` : les données
   d'un autre client sont masquées dans le payload **et** ne réapparaissent pas dans la réponse
   (provenance `rag` jamais restaurée).
7. **🔌 Outils MCP** : appelle `consulter_solde` pour Karim Alaoui → résultat **brut** (vraies valeurs,
   back-office) vs **masqué** (ce que verrait le modèle).
8. **🧪 Scénarios & sécurité** : rejoue un des 100 scénarios avec puis sans bouclier (réussi ? fuites ?),
   puis « Lancer les 4 vérifications » : fuite RAG D06, jeton forgé, coordonnées publiques, clé API.
9. **📜 Journal** (filtre par type d'événement) et **📊 Évaluation** (chiffres + rapports).

### 1.4 Ce qui a été livré (correspondance avec le sujet)

| Livrable du sujet | Où c'est | État |
|---|---|---|
| 1. Bouclier Python (détection, masquage, restauration), données internationales + pack Maroc | [hideme/bouclier.py](../hideme/bouclier.py), [hideme/detecteurs/](../hideme/detecteurs/) | fait (v3, 3 couches) |
| 2. Jeu de test annoté + fiche descriptive | [data/](../data/), [docs/donnees_a_proteger.md](donnees_a_proteger.md) | ~150 messages, 3 jeux (voir §8) |
| 3. Plateforme : orchestrateur + 2 agents + RAG FAQ + 3 outils MCP + journal | [hideme/plateforme/](../hideme/plateforme/), [app/](../app/) | fait |
| 4. Rapport d'évaluation : bouclier, avec/sans bouclier, RAG | [journal_evaluation.md](journal_evaluation.md), [eval_plateforme.md](eval_plateforme.md) | fait |
| 5. Démo en ligne + dépôt documenté | Streamlit, Docker, ce guide, [README](../README.md) | fait en local / Docker |

Extensions du sujet également traitées : tableau de bord du journal (vue Streamlit), tests d'attaque
simples (mode sans bouclier + comptage des fuites), API OpenAI-compatible pour comparer un vrai LLM.

---

## 2. La console Streamlit — fonctionnalités **visibles**

La console ([app/streamlit_app.py](../app/streamlit_app.py)) est une page unique avec **9 vues** dans la
barre latérale. En haut de cette barre : l'état (version du bouclier, NER actif/inactif, LLM, RAG,
outils), la bascule **Bouclier actif (vue Agent)** et le bouton **♻️ Réinitialiser la démo** (vide
conversations, sessions et caches des vues, remet la banque simulée à zéro ; le journal n'est pas effacé).

| Vue | À quoi ça sert |
|---|---|
| 🏠 Vue d'ensemble | état du système, chiffres clés, architecture, mode d'emploi, parcours de soutenance |
| 🛡️ Bouclier (labo) | masquer / restaurer un texte libre, voir les entités et la table |
| 💬 Agent | le chat complet et la trace de chaque tour |
| 📚 RAG (documents) | question FAQ → top 3 documents, contexte masqué envoyé au modèle, réponse |
| 🔌 Outils MCP | appeler les 3 outils et voir résultat brut vs masqué |
| 🧪 Scénarios & sécurité | rejouer un des 100 scénarios avec/sans bouclier + 4 vérifications de sécurité |
| 📜 Journal | lire, filtrer, vider les événements JSONL |
| 📊 Évaluation | chiffres mesurés (plateforme, RAG, bouclier v3.2) + rapports |
| ℹ️ À propos | résumé, stack, documentation |

### 2.1 🏠 Vue d'ensemble

Six indicateurs (Bouclier v3.2, couche 3 active/inactive, 20 docs RAG, 3 outils MCP, 100 scénarios,
23 tests), les quatre chiffres clés (réussite avec bouclier, payloads fuyants avec/sans, RAG hit@1,
latence moyenne/p95), un tableau « ce que tu peux tester dans chaque vue », l'architecture en ASCII
et le parcours conseillé pour la soutenance.

### 2.2 🛡️ Bouclier (labo)

- 4 exemples cliquables : **Nom + CIN + téléphone**, **RIB tapé en 22 chiffres**, **Nom inconnu (NER)**,
  **Pièges : rien à masquer**.
- Zone de texte modifiable + bouton **🔒 Masquer ce texte**.
- Résultat : nombre d'entités / d'étiquettes / de types ; **texte masqué** à gauche, **table de
  correspondance** à droite ; tableau des entités détectées (Type, Valeur).
- Zone « Texte masqué à restaurer » (modifiable) + bouton **🔓 Restaurer** → texte restauré.
- Le labo utilise une session `BouclierSession` neuve avec le NER actif : c'est le vrai bouclier.

| Texte à essayer | Attendu |
|---|---|
| `Salam, smiti krim 3alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, Casa, 3ayto liya 3la 0612345678.` | `[NOM_1]`, `[CIN_1]`, `[ADRESSE_1]`, `[TEL_1]` |
| `Mon RIB est 0115 8813 9986 9879 7309 11.` (22 chiffres) | `[RIB_1]` grâce au mot « RIB » |
| `Salam, smiti Ettalbi Soufiane, bghit nblokki lcarte dyali.` | `[NOM_1]` par la couche 3 (nom inconnu) |
| `Je suis à Casablanca, montant 350 DH, contrat CT123456789, rdv le 12/03.` | rien n'est masqué |

### 2.3 💬 Agent

- Champ de saisie en bas : le message part avec le **bouclier actif** (bascule de la barre latérale), ou sans.
- L'agent répond en français (MockLLM) : réponse issue du RAG (FAQ) ou d'un outil (solde, téléphone, réclamation).
- Quatre boutons **Exemple 1 à 4** (solde FR, changement de téléphone, FAQ opposition carte, solde darija/arabizi).
- Après chaque réponse, quatre indicateurs : **Route** (`faq` / `action`), **Outil / source**, **Durée**, **Étiquettes**.
- Quatre blocs dépliables par tour :

| Panneau | Contenu | Pourquoi c'est important |
|---|---|---|
| **👁️ Ce que le modèle a vu (payloads)** | les textes exacts envoyés au modèle : question masquée, schéma d'outils, documents RAG masqués, résultat d'outil masqué | prouve qu'aucune valeur réelle ne part au modèle |
| **🗂️ Table de correspondance** | `{"[CIN_1]": "BK123456", "[NOM_1]": "Karim Alaoui", …}` | montre ce qui **reste** dans l'entreprise |
| **🧾 Journal de ce tour** | événements JSON : `entree`, `routage`, `decision`, `outil`, `reponse`, `sortie` | traçabilité étape par étape |
| **🔐 Détails internes (admin)** | arguments vus par le modèle (jetons) vs arguments réels reçus par l'outil (restaurés par la passerelle), provenance des étiquettes, résultat d'outil masqué | montre la passerelle et la provenance des jetons |

> Les payloads affichés sont **exactement** ceux sur lesquels le comptage de fuites de l'évaluation
> est fait (`resultat["payloads"]`).

Exemples à recopier :

| Message | Route | Ce qui se passe |
|---|---|---|
| `Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456.` | action | `consulter_solde(cin="[CIN_1]")` → passerelle → solde 12450.50 MAD |
| `Salam, je veux changer mon numéro de téléphone, CIN BK123456, nouveau 0699887766.` | action | `changer_telephone(cin="[CIN_1]", nouveau_telephone="[TEL_1]")` |
| `Comment faire opposition sur ma carte ?` | faq | RAG → document `D03`, réponse fidèle |
| `Salam, ch7al l solde dyali? CIN dyali AA941485.` | action | solde du client AA941485 (darija/arabizi) |
| `Je veux ouvrir une réclamation. CIN BK123456. Sujet : Carte avalée.` | action | `ouvrir_reclamation(cin="[CIN_1]", sujet="Carte avalée")` → ticket `REC-0001` |
| `Quel est le montant du découvert autorisé ?` | faq | RAG → `D15` |

### 2.4 📚 RAG (documents)

- Champ question + 3 boutons d'exemple (**opposition carte** → `D03`, **contester un prélèvement** → `D06`,
  **découvert autorisé** → `D15`).
- Affiche : les 3 documents candidats avec leur score ; un dépliant « documents tels qu'envoyés au
  modèle (masqués) » ; le **contexte exact (payload)** ; la **réponse renvoyée au client (restaurée)** ;
  la table de correspondance et la provenance.
- `D03` montre que le numéro public `05 22 00 00 00` reste lisible ; `D06` montre que les données
  d'un **autre** client (Karim Alaoui, CIN, RIB…) sont masquées dans le payload et **jamais**
  restaurées dans la réponse finale.

### 2.5 🔌 Outils MCP

- Affiche le schéma des 3 outils (`consulter_solde`, `changer_telephone`, `ouvrir_reclamation`).
- Trois formulaires (client fictif au choix, nouveau numéro, sujet) qui appellent le serveur MCP.
- Pour chaque appel : **arguments réels**, **résultat brut** (ce que voit le back-office) et
  **résultat masqué** (ce que verrait le modèle) côte à côte, avec la table.
- Bouton **🔄 Réinitialiser la banque simulée**.

### 2.6 🧪 Scénarios & sécurité

- Sélecteur parmi les **100 scénarios** (`data/scenarios_agent_100.jsonl`) : message, route, outil,
  arguments, document et mots-clés attendus.
- Deux boutons **▶️ Tester AVEC bouclier** / **▶️ Tester SANS bouclier** : résultat ✅/❌, 5 cases
  (route, outil/source, arguments, réponse, payloads fuyants), réponse finale, payloads, détails.
- Section **Vérifications de sécurité** : bouton **🛡️ Lancer les 4 vérifications** —
  fuite par document RAG (D06), jeton forgé `[CIN_1]`, coordonnées publiques, clé API — avec ✅/❌.

### 2.7 📜 Journal

- Lit les 300 derniers événements de `runs/journal.jsonl`.
- Filtre **multiselect par type d'événement** ; chaque événement est un JSON horodaté avec `session`,
  `tour`, `evenement` et des champs propres à l'étape (route, outil, arguments en jetons, résultat
  masqué, durée…).
- Bouton **🗑️ Vider le journal**.
- Le journal ne contient **jamais** de valeur réelle (même en mode sans bouclier : les champs sont
  remplacés par « non journalisé (mode sans bouclier) »).

### 2.8 📊 Évaluation

- Six indicateurs : réussite avec/sans bouclier, payloads fuyants avec/sans, durée moyenne + p95,
  RAG hit@1, RAG fidélité.
- Dépliant **Rapport complet** (`docs/eval_plateforme.md`) ; variante sans NER ; tableau du bouclier
  seul v3.2 sur les 3 jeux (rappel strict, masquage, précision, fuites, FA, noms).
- La vue lit [docs/eval_plateforme.json](eval_plateforme.json) ; s'il n'y a pas de résultats, elle
  indique la commande à lancer.

### 2.9 La page de démo du bouclier seul (port 8000)

`uvicorn hideme.api:app --reload` → http://localhost:8000

Page en 5 étapes : le client écrit → ce que le modèle reçoit → la table → la réponse de l'agent →
ce que le client voit. Affiche aussi la version du bouclier et si la couche 3 est chargée.
Documentation interactive : http://localhost:8000/docs.

---

## 3. Fonctionnalités **cachées** / avancées

### 3.1 Toutes les variables d'environnement

Bouclier ([hideme/api.py](../hideme/api.py)) :

| Variable | Défaut | Effet |
|---|---|---|
| `HIDEME_NER` | `1` si `torch` **et** `transformers` sont importables, sinon `0` | charge la couche 3 dans l'API bouclier (échec de chargement → l'API démarre sans NER) |
| `HIDEME_NER_MODELE` | `Davlan/xlm-roberta-base-ner-hrl` | modèle Hugging Face |
| `HIDEME_NER_MODELE2` | — | second modèle, en **union** (v3.1) |
| `HIDEME_NER_SEUIL` | `0.5` | seuil de confiance (plus bas = plus de rappel, plus de bruit) |
| `HIDEME_RENVOYER_TABLE` | `1` | renvoyer la table dans `/masquer` (mettre `0` en production) |
| `HIDEME_MAX_TABLES` | `500` | borne mémoire de l'API bouclier : au-delà, la table la plus ancienne est évincée |

Sécurité des deux API (bouclier et plateforme) :

| Variable | Défaut | Effet |
|---|---|---|
| `HIDEME_API_KEY` | — | si définie, toutes les routes protégées exigent l'en-tête `X-API-Key: <valeur>` (sinon 401). Absente = mode démo ouvert (localhost). |

Plateforme ([hideme/plateforme/config.py](../hideme/plateforme/config.py)) :

| Variable | Défaut | Effet |
|---|---|---|
| `HIDEME_LLM` | `mock` | `mock` (déterministe) ou `openai` (API compatible) |
| `HIDEME_LLM_BASE_URL` | — | ex. `https://api.openai.com/v1` ou `http://localhost:11434/v1` |
| `HIDEME_LLM_API_KEY` | — | clé (facultative pour Ollama/LM Studio) |
| `HIDEME_LLM_MODELE` | — | nom du modèle |
| `HIDEME_PLATEFORME_MCP` | `1` | `0` = outils directs en mémoire (sans sous-processus MCP) |
| `HIDEME_PLATEFORME_NER` | auto : `1` si `torch` + `transformers` installés, sinon `0` | `0` = désactive la couche 3 ; `1` = la force |
| `HIDEME_JOURNAL` | `runs/journal.jsonl` | chemin du journal JSONL |

### 3.2 L'API de la plateforme (port 8001)

```powershell
uvicorn hideme.plateforme.api_plateforme:app --port 8001
# Swagger : http://localhost:8001/docs
```

| Méthode | Route | Corps / paramètre | Réponse |
|---|---|---|---|
| GET | `/sante` | — | modèle, nombre de docs RAG, type d'outils, NER, sessions, chemin du journal |
| POST | `/chat` | `{"session_id": "demo", "message": "...", "bouclier": true, "inclure_trace": true}` | réponse finale + `reponse_masquee`, `route`, `outil`, `arguments_modele`, `arguments_outil`, `payloads`, `table`, `evenements`, `duree_ms` |
| POST | `/reset` | — | vide sessions et banque simulée |
| GET | `/journal?n=50` | `n` (1–500) | derniers événements |
| GET | `/outils` | — | schéma des 3 outils exposés au modèle |

Exemple vérifié :

```powershell
$body = '{"session_id":"api-test","message":"Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456."}'
$r = Invoke-RestMethod http://127.0.0.1:8001/chat -Method Post `
       -ContentType 'application/json; charset=utf-8' `
       -Body ([Text.Encoding]::UTF8.GetBytes($body))
$r.reponse          # Le solde de votre compte est de 12450.50 MAD.
$r.question_masquee # ... Mon CIN est [CIN_1].
$r.payloads[0]      # la même question masquée
```

Avec `curl.exe` (Windows) :

```powershell
curl.exe -s -X POST http://127.0.0.1:8001/chat -H "Content-Type: application/json" --data-binary "@message.json"
```

> `arguments_outil` contient les **vraies** valeurs (c'est ce que reçoit l'outil) : ne l'affiche pas
> dans une interface publique. Le journal, lui, ne les contient pas.

### 3.3 L'API du bouclier seul (port 8000)

```powershell
uvicorn hideme.api:app --reload        # page démo sur /, Swagger sur /docs
```

| Méthode | Route | Corps | Réponse |
|---|---|---|---|
| GET | `/` | — | page de démo HTML |
| GET | `/sante` | — | `ok`, `version_bouclier` (`2.3`, `3.2` ou `3.2 (union)`), `ner`, `modeles_ner`, `tables_en_memoire` |
| POST | `/masquer` | `{"texte": "..."}` | `id`, `texte_masque`, `entites`, `version`, `ms`, `table` (si `HIDEME_RENVOYER_TABLE=1`) |
| POST | `/restaurer` | `{"texte": "...", "id": "..."}` ou `{"texte": "...", "table": {...}}` | `{"texte": "..."}` |

La table de l'API bouclier vit **1 heure** en mémoire (`DUREE_TABLE_S = 3600`), un `id` de 12
caractères hexadécimaux. Elle est perdue au redémarrage et n'est pas partagée entre workers.

### 3.4 Le serveur MCP (caché derrière l'agent)

- Transport **stdio** (aucun port réseau) : `python -m hideme.plateforme.serveur_mcp`.
- Trois outils exposés au modèle : `consulter_solde(cin)`, `changer_telephone(cin, nouveau_telephone)`,
  `ouvrir_reclamation(cin, sujet)`.
- **Outil caché d'administration** : `reinitialiser_banque()` — remet les 12 clients fictifs à leur
  état initial ; il n'est pas dans `SCHEMA_OUTILS` donc le modèle ne le voit jamais.
- Le serveur ne connaît **pas** le bouclier : il reçoit les vraies valeurs, comme un back-office réel.
- Pour l'inspecter : `python -c "from hideme.plateforme.client_mcp import ClientMCP; c=ClientMCP(); print(c.lister_outils()); c.arreter()"`.
- Repli si MCP pose problème : `HIDEME_PLATEFORME_MCP=0` (mêmes outils, en mémoire, sans
  sous-processus).

### 3.5 Le bouclier en Python

```python
from hideme.bouclier import masquer, restaurer, detecter

texte = "Salam, smiti Karim Alaoui, CIN dyali BK123456, 3ayto liya 3la 0612345678."
masque, table = masquer(texte)
# masque : "Salam, smiti [NOM_1], CIN dyali [CIN_1], 3ayto liya 3la [TEL_1]."
# table  : {'[NOM_1]': 'Karim Alaoui', '[CIN_1]': 'BK123456', '[TEL_1]': '0612345678'}
assert restaurer(masque, table) == texte
entites = detecter(texte)       # [{"debut", "fin", "type", "valeur"}, ...]
```

`masquer(texte, ner=detecteur)` accepte un `DetecteurNER` ou une liste (union).

### 3.6 La plateforme en Python (sans Streamlit)

```python
from pathlib import Path
from hideme.plateforme.config import Config
from hideme.plateforme.service import Platform

p = Platform(Config(llm="mock", journal=Path("runs/mon_journal.jsonl")))
r = p.chat("ma-session", "Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456.")
print(r["reponse"])          # Le solde de votre compte est de 12450.50 MAD.
print(r["payloads"][0])      # ... [CIN_1].  (jamais BK123456)
print(r["table"])            # la table de correspondance de la session
r2 = p.chat("ma-session", "Salam, je veux changer mon numéro de téléphone, CIN BK123456, nouveau 0699887766.")
print(r2["arguments_modele"])  # {'cin': '[CIN_1]', 'nouveau_telephone': '[TEL_1]'}
print(r2["arguments_outil"])   # {'cin': 'BK123456', 'nouveau_telephone': '0699887766'}
p.fermer()                   # arrête le sous-processus MCP
```

La session garde sa table : une valeur déjà vue réutilise la même étiquette (`[CIN_1]` reste
`[CIN_1]` d'un tour à l'autre, même dans les résultats d'outils et les documents RAG).

### 3.7 La ligne de commande d'évaluation

```powershell
python tests/eval_plateforme.py --details            # 100 scénarios × 2 modes + 50 questions RAG
python tests/eval_plateforme.py --limite 10          # test rapide
python tests/eval_plateforme.py --sans-mcp           # outils directs (debug)
python tests/eval_plateforme.py --ner                # active la couche 3 XLM-R dans la plateforme
python tests/eval_plateforme.py --json docs/eval_plateforme.json --md docs/eval_plateforme.md
```

Le JSON contient, pour chaque mode : `succes`, `taux_reussite`, `route_ok`, `outil_ok`,
`arguments_ok`, `reponse_ok`, `source_ok`, `fuites_payloads`, `scenarios_avec_fuite`, `duree_moyenne_ms`,
`duree_p50_ms`, `duree_p95_ms`, `tokens_estimes_moyens`, `par_langue`, `echecs`.
Pour le RAG : `hit@1`, `hit@3`, `fidelite`, `fuites_payloads`, `tokens_estimes_moyens`, `echecs`.

### 3.8 Brancher un vrai LLM

```powershell
$env:HIDEME_LLM="openai"
$env:HIDEME_LLM_BASE_URL="https://api.openai.com/v1"     # ou http://localhost:11434/v1 (Ollama)
$env:HIDEME_LLM_API_KEY="sk-..."
$env:HIDEME_LLM_MODELE="gpt-4o-mini"
python tests/eval_plateforme.py
```

Le client ([hideme/plateforme/llm.py](../hideme/plateforme/llm.py)) appelle `/chat/completions` en
JSON pour router, choisir l'outil et répondre. En cas d'erreur réseau il retombe sur le `MockLLM`.
Le vrai LLM doit recopier les jetons `[CIN_1]` tels quels : c'est la consigne du prompt.

### 3.9 Les générateurs de données (reproductibles)

```powershell
python data/generer_plateforme.py      # clients, 20 docs RAG, 50 questions, 100 scénarios
python data/generer_jeu_test.py        # jeu généré du bouclier (50 messages, graine 42)
python data/generer_jeu_noms_inconnus.py
python data/annoter.py                 # messages manuels -> JSONL
```

### 3.10 Les tests

```powershell
python -m unittest tests.test_plateforme -v      # 23 tests, ~7 s
```

Ils couvrent : cohérence des étiquettes, restauration, valeurs connues dans un texte sans contexte,
provenance RAG (un jeton venu d'un document n'est jamais restauré), jeton forgé neutralisé,
coordonnées publiques non masquées, découpage NER des textes longs, clé API optionnelle,
passerelle (arguments réels / résultat masqué), routage du MockLLM, retrieval RAG (50/50), MCP
(les 3 outils + réinitialisation), chat avec/sans bouclier, FAQ masquée, deux tours de suite,
journal sans valeurs réelles.

---

## 4. Comment ça marche, pas à pas

### 4.1 L'architecture

```
                          ┌────────────── dans l'entreprise ──────────────┐
  Client ── message ──►   BouclierSession.masquer()      NER local optionnel
                             │   table : [NOM_1] → Karim Alaoui, …
                             ▼
                       texte masqué seulement
                             │
                    Orchestrateur (LangGraph)
                      ├── route « faq »    → agent FAQ  → RAG (TF-IDF) → documents masqués
                      └── route « action » → agent actions → LLM choisit un outil
                                                     │  arguments avec jetons [CIN_1]
                                                     ▼
                                            Passerelle : restaure les arguments
                                                     │  (vraies valeurs)
                                                     ▼
                                            Serveur MCP (stdio) : 3 outils simulés
                                                     │  résultat JSON réel
                                                     ▼
                                            Passerelle : masque le résultat
                                                     │
                             ┌───────────────────────┴────────────────────────┐
                             ▼                                                ▼
                   LLM externe (mock ou API)                        Journal JSONL
                   ne voit que du masqué                            (sans valeurs réelles)
                             │
                             ▼
                   réponse masquée → BouclierSession.restaurer() → réponse au client
```

Trois endroits où le bouclier intervient (les « trois portes » du sujet) :

1. **entrée** — le message utilisateur est masqué avant tout traitement par le modèle ;
2. **outils / RAG** — les arguments d'outil sont restaurés avant l'appel, les résultats d'outil et
   les documents RAG sont masqués avant de revenir au modèle ;
3. **sortie** — la réponse finale est restaurée pour le client.

### 4.2 Un tour « action » : la demande de solde

Message réel utilisé dans les tests :

```
Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456.
```

| Étape | Ce qui circule | Valeur réelle |
|---|---|---|
| 1. `entree` — masquage | `Bonjour, quel est le solde de mon compte ? Mon CIN est [CIN_1].` | table : `[CIN_1] → BK123456` |
| 2. `routage` — le modèle lit la question masquée | route = `action` | — |
| 3. `decision` — le modèle choisit l'outil | `consulter_solde`, arguments `{"cin": "[CIN_1]"}` | — |
| 4. passerelle — restauration | `{"cin": "BK123456"}` | l'outil reçoit la vraie CIN |
| 5. outil MCP `consulter_solde` | `{"ok": true, "client": "Karim Alaoui", "cin": "BK123456", "solde": 12450.5, "devise": "MAD", "rib": "01178…150", "telephone": "0612345678"}` | — |
| 6. passerelle — masquage du résultat | `{"ok": true, "client": "[NOM_1]", "cin": "[CIN_1]", "solde": 12450.5, "devise": "MAD", "rib": "[RIB_1]", "telephone": "[TEL_1]"}` | nouveaux jetons ajoutés à la table |
| 7. `reponse` — le modèle rédige | `Le solde de votre compte est de 12450.50 MAD.` | — |
| 8. `sortie` — restauration | même phrase | le solde n'est pas une donnée masquée |

La table après ce tour :

```json
{"[CIN_1]": "BK123456", "[TEL_1]": "0612345678",
 "[RIB_1]": "011780000000000000000150", "[NOM_1]": "Karim Alaoui"}
```

### 4.3 Un tour « changer de téléphone »

Dans une session neuve : `Salam, je veux changer mon numéro de téléphone, CIN BK123456, nouveau 0699887766.`

```
question masquée : ... CIN [CIN_1], nouveau [TEL_1].
arguments modèle : {"cin": "[CIN_1]", "nouveau_telephone": "[TEL_1]"}
arguments outil  : {"cin": "BK123456", "nouveau_telephone": "0699887766"}
résultat masqué  : ... "[NOM_1]" ... [CIN_1] ... [TEL_1] ...  (l'ancien 0612345678 devient [TEL_2])
réponse finale   : Le numéro de téléphone 0699887766 a bien été enregistré pour le client Karim Alaoui (CIN BK123456).
```

Le modèle n'a jamais vu les deux numéros ni le nom : il a assemblé une phrase autour de jetons, et
la restauration a remis les vraies valeurs **au client uniquement**.

### 4.4 Un tour « FAQ » : le RAG

Question : `Comment faire opposition sur ma carte ?`

1. La question masquée est inchangée (aucune donnée).
2. `BaseRAG.chercher(question, k=3)` — TF-IDF sur des **char n-grams (3–5)** : robuste aux accents,
   au français, à la darija latine et aux mots mélangés. Retourne `D03` (opposition carte), `D11`, `D04`.
3. Les documents sont **masqués** avant d'être envoyés au modèle : le nom, la CIN, le RIB et le
   téléphone de l'exemple de courrier `D06` (client fictif) deviennent `[NOM_1]`, `[CIN_1]`,
   `[RIB_1]`, `[TEL_1]`. Les coordonnées **publiques** de la banque (numéro d'opposition
   `05 22 00 00 00`, e-mail du service client) ne sont pas des données personnelles : elles
   restent lisibles.
4. Le modèle rédige à partir de la « Réponse courte » du document (mock extractif).
5. La réponse est **restaurée** par `restaurer_reponse` : les jetons venus du client ou d'un outil
   sont remis ; les jetons venus d'un document RAG (données d'un **autre** client) ne sont jamais
   restaurés et deviennent `[donnée masquée]`. C'est la correction de la faille de fuite par
   provenance (voir [CORRECTIONS_2026-12-22.md](CORRECTIONS_2026-12-22.md)).
6. Le payload journalisé, lui, ne contient que les jetons masqués.

Le RAG ne renvoie que du texte de documents internes ; la consigne du modèle est de répondre
uniquement à partir du contexte fourni.

### 4.5 Les règles d'étiquetage (importantes à savoir expliquer)

- **Étiquette = `[TYPE_n]`**, le `n` est un compteur **par type** dans la session.
- **Même type + même valeur → même étiquette**, sur tout le fil (message, outils, RAG). C'est ce qui
  rend la conversation cohérente.
- **Valeur déjà connue de la table → remplacée directement**, même sans mot de contexte (ex. un nom
  qui revient dans un résultat d'outil).
- **Nouveau texte → détecteurs complets** (règles → listes → NER si activé), puis les entités
  trouvées reçoivent l'étiquette existante ou une nouvelle.
- **Restauration** : remplacement de chaque jeton par sa valeur, les plus longs d'abord.
- Les étiquettes sont **typées** (`[TEL_1]` et non `[MASQUÉ]`) pour que l'agent sache quoi faire ;
  le type ne révèle pas la valeur.
- **Provenance** (correction du 22/12/2026) : chaque étiquette sait d'où elle vient — `user`
  (message du client), `outil` (résultat d'outil de ce client) ou `rag` (document interne, souvent
  les données d'un **autre** client). Seules les étiquettes `user`/`outil` sont restaurées dans la
  réponse finale ; un jeton venu d'un document RAG reste `[donnée masquée]`, et la passerelle ne
  restaure pas non plus un argument d'outil qui ne serait pas du client. Les coordonnées publiques
  de la banque (numéro d'opposition, e-mail du service client) ne sont pas masquées.
- Un **jeton forgé** par l'utilisateur (taper littéralement `[CIN_1]`) est neutralisé par un
  caractère invisible avant le masquage : il ne peut pas déclencher de restauration.

### 4.6 Ce qu'est exactement un « payload » (et la mesure des fuites)

Pour chaque tour, la plateforme accumule dans `payloads` **tous les textes passés au modèle** :

| Moment | Contenu du payload |
|---|---|
| `router` | la question masquée |
| `decider` | question masquée + schéma JSON des 3 outils |
| `rag` | documents (titre, réponse courte, texte) masqués + question |
| `reponse` (action) | résultat d'outil masqué + question |

L'évaluation compte une **fuite** si un payload contient une des valeurs réelles des 12 clients
(nom, CIN, téléphone, e-mail, adresse, RIB) — recherche de sous-chaîne. Avec le bouclier :
**0**. Sans bouclier : **213 payloads** sur 100 scénarios (73 scénarios touchés).

### 4.7 Pourquoi un MockLLM, et ce que ça prouve (ou pas)

Le `MockLLM` ([hideme/plateforme/llm.py](../hideme/plateforme/llm.py)) n'est pas un grand modèle.
Il fait trois choses, **à partir du seul texte qu'on lui donne** :

- `router` : mots-clés d'intention (solde, changer téléphone, réclamation) — sinon `faq` ;
- `choisir_outil` : lit les jetons `[CIN_1]`, `[TEL_1]` et/ou applique les regex du bouclier si le
  texte est brut (mode sans bouclier) ;
- `repondre` : FAQ → réponse courte du document ; action → phrase construite depuis le JSON d'outil.

Ce que l'évaluation **prouve** : l'architecture, la restauration des arguments, le masquage des
résultats et documents, et la **disparition des fuites** dans les payloads.
Ce qu'elle **ne prouve pas** : la qualité linguistique d'un vrai LLM. Pour cela, brancher
`HIDEME_LLM=openai` et relancer les mêmes scénarios (§3.8).

---

## 5. Résultats mesurés (22 décembre 2026)

Rapport complet et reproductible : [docs/eval_plateforme.md](eval_plateforme.md) et
[docs/eval_plateforme.json](eval_plateforme.json).

### 5.1 Agent — 100 scénarios de la Banque Atlas

| Mesure | Avec bouclier | Sans bouclier |
|---|---|---|
| Scénarios | 100 | 100 |
| Réussis | **100** | **100** |
| Taux de réussite | **100 %** | **100 %** |
| Baisse due au masquage | **0 point** (cible ≤ 5) | — |
| Bon outil / bonne source | 100 | 100 |
| Bons arguments | 100 | 100 |
| Réponse correcte | 100 | 100 |
| Payloads contenant une fuite | **0** | **213** |
| Scénarios avec au moins une fuite | 0 | 73 |
| Durée moyenne | 226,42 ms | 7,91 ms |
| Durée p95 | 437,8 ms | 10,82 ms |
| Tokens estimés / scénario | 273 | 278 |

Mesure canonique **avec la couche 3 XLM-R active** (installée le 22/12, chargée par défaut si `torch` et
`transformers` sont présents), **relancée sur le bouclier v3.5 après fusion**. Variante sans NER :
`docs/eval_plateforme_sans_ner.md` — 12,04 ms de moyenne, p95 17,35 ms. **Objectif < 300 ms : tenu en
moyenne (226 ms), pas au p95 (438 ms) avec le NER sur CPU.**

Par langue (avec bouclier) : `ar` 13/13, `arabizi` 13/13, `darija` 13/13, `fr` 48/48, `mixte` 13/13.
Scénarios : 25 consultations de solde, 25 changements de téléphone, 20 réclamations, 30 questions FAQ.

**Lecture :** le masquage ne coûte rien à l'agent simulé — il travaille sur les jetons et la
passerelle restaure avant l'outil. Sans bouclier, les valeurs réelles partent dans le texte (213
payloads). C'est exactement la démonstration attendue par le sujet.

### 5.2 RAG — 50 questions

| Mesure | Valeur |
|---|---|
| Bon document en 1er (hit@1) | 50/50 (100 %) |
| Bon document dans le top 3 (hit@3) | 50/50 (100 %) |
| Réponses fidèles (mots-clés de référence présents) | 50/50 (100 %) |
| Payloads contenant une fuite | 0 |
| Tokens estimés / question | 303 |

### 5.3 Bouclier seul (mesures précédentes, journal complet)

| Version | Jeu | Rappel | Précision | Fuites |
|---|---|---|---|---|
| Presidio seul (fr) | généré 50 | 48 % | 28 % | 21 |
| v1 règles | généré 50 | 69 % | 100 % | 22 |
| v2 règles + listes | généré 50 | 100 % | 100 % | 0 |
| v2.2 | manuel (59 données) | 98 % | 100 % | 1 |
| **v2.3** (contexte fort + signature « ici », 22/12) | 45 noms inconnus (85 données) | **81 % strict (69/85)** | 100 % | 16 noms ratés (29/45 noms trouvés sans NER) |
| v3 (v2.2 + XLM-R, historique) | 45 noms inconnus (85 données) | 80 % strict / 79 % masquage | 92 % | 14 noms ratés, 2 FA |
| **v3.2** (v2.3 + XLM-R, 22/12, mesuré ici) | 45 noms inconnus (85 données) | **92 % strict (78/85) / 91 % masquage** | **98,7 %** | **6 noms ratés** (2 partiels), **0 FA** |
| v3.2 | généré 50 msgs (71 données) | 100 % | 100 % | 0 fuite, 0 FA |
| v3.2 | manuel 62 msgs (86 données) | 100 % | 100 % | 0 fuite, 0 FA |

Détail v3.2 : `docs/eval_bouclier_noms_inconnus_v3_2.json`, `docs/eval_bouclier_v3_2_manuel.json`,
`docs/eval_bouclier_v3_2_genere.json`, `docs/details_v3_2_noms_inconnus.txt`.
Noms inconnus : 38/45 entiers + 2 partiels, 6 ratés (dont « salma chekkouri », « OMAR KARROUM »,
« RACHIDA JELLOUL »…). Les faux positifs du NER (« Smiya », « Ana ») sont filtrés par
`MOTS_NER_A_IGNORER` dans `hideme/detecteurs/ner.py`.

> Les corrections du 22/12/2026 et les mesures associées sont détaillées dans
> [docs/CORRECTIONS_2026-12-22.md](CORRECTIONS_2026-12-22.md).

### 5.4 Les réserves à dire tout haut

- **Le MockLLM est déterministe et les 100 scénarios sont générés par gabarits** : 100 % est un test
  d'intégration, pas une performance de LLM réel. Refaire la mesure avec un vrai modèle.
- **Les 50 questions RAG sont écrites à partir des documents** : le 50/50 est attendu, il valide
  l'indexation et la fidélité extractive, pas la généralisation à des questions imprévues.
- **Le jeu du bouclier reste petit** (~150 messages au total) et a servi aux corrections : pas de
  séparation dev/test, pas de double annotation.
- **La couche 3 XLM-R est désormais installée et active par défaut** (22/12 : `pip install -r
  requirements-ner.txt`, `protobuf` mis à jour, modèle téléchargé dans le cache Hugging Face).
  Elle coûte ~200 ms de moyenne et ~415 ms au p95 sur CPU : l'objectif < 300 ms est tenu en moyenne,
  pas au p95. `HIDEME_PLATEFORME_NER=0` la désactive (10 ms de moyenne).

---

## 6. Catalogue des fichiers (ce que chacun fait)

| Fichier | Rôle | Visible / caché |
|---|---|---|
| [hideme/bouclier.py](../hideme/bouclier.py) | point d'entrée du bouclier : `detecter`, `masquer`, `restaurer` | bibliothèque |
| [hideme/detecteurs/regles.py](../hideme/detecteurs/regles.py) | couche 1 : regex, contextes, Luhn / mod 97 / clé RIB, chiffres arabes | interne |
| [hideme/detecteurs/listes.py](../hideme/detecteurs/listes.py) | couche 2 : prénoms, noms, villes, quartiers, adresses | interne |
| [hideme/detecteurs/ner.py](../hideme/detecteurs/ner.py) | couche 3 : XLM-R (PER → NOM), seuil 0,5 | interne / optionnel |
| [hideme/api.py](../hideme/api.py) | API FastAPI du bouclier + page de démo (port 8000) | visible |
| [hideme/evaluation.py](../hideme/evaluation.py) | harnais de mesure du bouclier (rappel strict, masquage, précision) | outil |
| [hideme/plateforme/config.py](../hideme/plateforme/config.py) | `Config.depuis_env()` : toutes les variables | caché |
| [hideme/plateforme/session_bouclier.py](../hideme/plateforme/session_bouclier.py) | table par session, étiquettes cohérentes, valeurs connues | caché (table visible en démo) |
| [hideme/plateforme/outils.py](../hideme/plateforme/outils.py) | 12 clients fictifs, 3 outils, schéma `SCHEMA_OUTILS` | interne |
| [hideme/plateforme/serveur_mcp.py](../hideme/plateforme/serveur_mcp.py) | serveur MCP stdio (FastMCP) + outil caché `reinitialiser_banque` | caché |
| [hideme/plateforme/client_mcp.py](../hideme/plateforme/client_mcp.py) | client MCP synchrone (thread + asyncio) et repli direct | caché |
| [hideme/plateforme/passerelle.py](../hideme/plateforme/passerelle.py) | restaure les arguments, masque les résultats | cœur caché |
| [hideme/plateforme/llm.py](../hideme/plateforme/llm.py) | `MockLLM` + `OpenAICompatibleLLM` | commutable |
| [hideme/plateforme/rag.py](../hideme/plateforme/rag.py) | chargement des 20 docs, TF-IDF char n-grams, `chercher()` | interne |
| [hideme/plateforme/journal.py](../hideme/plateforme/journal.py) | journal JSONL (`enregistrer`, `derniers`, `vider`) | visible (vue Journal) |
| [hideme/plateforme/graphe.py](../hideme/plateforme/graphe.py) | état LangGraph + arêtes (route, décision, outil, réponse) | interne |
| [hideme/plateforme/service.py](../hideme/plateforme/service.py) | `Platform` : nœuds du graphe, `chat()`, `reset()`, `sante()` | API Python |
| [hideme/plateforme/api_plateforme.py](../hideme/plateforme/api_plateforme.py) | API FastAPI de la plateforme (port 8001) | visible |
| [app/streamlit_app.py](../app/streamlit_app.py) | démo : chat, payloads, table, journal, évaluation | **visible** |
| [data/generer_plateforme.py](../data/generer_plateforme.py) | génère clients, docs RAG, questions, scénarios | reproductible |
| [data/banque_atlas_clients.json](../data/banque_atlas_clients.json) | 12 clients fictifs (CIN, RIB valide, solde…) | données |
| [data/rag/D01.md](../data/rag/D01.md) … `D20.md` | 20 documents internes Banque Atlas | données RAG |
| [data/rag_questions_50.jsonl](../data/rag_questions_50.jsonl) | 50 questions + document source + mots-clés | évaluation |
| [data/scenarios_agent_100.jsonl](../data/scenarios_agent_100.jsonl) | 100 scénarios (message, route, outil, arguments, réponse attendue) | évaluation |
| [tests/eval_plateforme.py](../tests/eval_plateforme.py) | évaluation plateforme (scénarios × 2, RAG, fuites) | outil |
| [tests/test_plateforme.py](../tests/test_plateforme.py) | 23 tests unitaires / intégration | outil |
| [Dockerfile.plateforme](../Dockerfile.plateforme) · [docker-compose.yml](../docker-compose.yml) | image légère Streamlit + API (sans NER) | déploiement |
| [Dockerfile](../Dockerfile) | API bouclier avec NER XLM-R | déploiement lourd |
| [docs/eval_plateforme.md](eval_plateforme.md) · [eval_plateforme.json](eval_plateforme.json) | rapport d'évaluation de la plateforme | résultat |
| [docs/explication_complete.md](explication_complete.md) · [journal_evaluation.md](journal_evaluation.md) | explication pédagogique et journal des mesures du bouclier | documentation |

---

## 7. Dépannage

| Problème | Solution |
|---|---|
| `streamlit` n'est pas reconnu | `python -m streamlit run app/streamlit_app.py` |
| Port déjà pris | `--server.port 8502` (Streamlit) ou `--port 8002` (uvicorn) |
| Premier message lent (2–5 s) | démarrage du sous-processus MCP ; les suivants sont ~10 ms |
| MCP ne démarre pas / timeout | `$env:HIDEME_PLATEFORME_MCP="0"` → outils directs en mémoire |
| `transformers` manquant (NER) | la plateforme tourne sans ; pour la couche 3 : `pip install -r requirements-ner.txt` ou l'image Docker principale |
| Erreur `gencode 7.36.1 / runtime 6.33` au chargement du tokenizer | `pip install -U protobuf` (déjà fait sur cette machine) ; redémarrer le terminal |
| La démo est plus lente (~200 ms/message) | la couche 3 XLM-R est active ; `$env:HIDEME_PLATEFORME_NER="0"` pour la couper |
| Accents cassés dans le terminal Windows | `$env:PYTHONIOENCODING="utf-8"` et `python -X utf8 ...` |
| Le journal grossit | bouton **Vider le journal** dans la vue Journal, ou supprimer `runs/journal.jsonl` |
| Réponse « Désolé, je n'ai pas pu traiter votre demande » | l'intention n'a pas été reconnue : reformule avec CIN + solde / « changer numéro de téléphone » / « ouvrir une réclamation » |
| Le LLM `openai` ne répond pas | l'appel échoue → repli automatique sur `MockLLM` ; vérifier `HIDEME_LLM_BASE_URL`, la clé et le nom du modèle |
| Docker : les résultats d'éval ne s'affichent pas | `docs/eval_plateforme.json` est copié dans l'image ; relancer `python tests/eval_plateforme.py` après un changement |
| Les réponses changent d'une session à l'autre | normal : la table est propre à chaque `session_id` ; le bouton « Nouvelle conversation » en crée une |

---

## 8. Limites connues et ce qui reste

**Limites de l'évaluation plateforme**
- 100 scénarios générés par gabarits + `MockLLM` déterministe : les 100 % sont un test d'intégration.
  Un vrai LLM peut se tromper de route, oublier de recopier un jeton, ou répondre hors contexte.
- Les 50 questions RAG sont dérivées des documents ; il faudrait des questions écrites à l'aveugle.
- Les tokens sont estimés (caractères / 4), pas comptés par un tokenizer.
- Les durées mesurées n'incluent pas un appel réseau à un vrai LLM.

**Limites du bouclier**
- Jeu de test ~150 messages (le sujet en visait ~500) ; réglage sur les messages observés.
- v3.2 (couche 3 active) : **6 noms ratés sur 45** (dont 2 partiels), 0 fausse alerte ; l'ancienne v3
  (sans les règles v2.3) restait à 14 ratés et 2 fausses alertes.
- Noms/arabizi/arabe moins bien couverts ; le NER coûte ~205 ms de moyenne / 415 ms au p95 sur CPU.
- Pas de traitement des images, du vocal, des pièces jointes.

**Limites système (assumées pour une démo)**
- Table de correspondance **en mémoire**, non chiffrée ; authentification par clé partagée
  optionnelle (`HIDEME_API_KEY`), ouverte si la variable est absente.
- Un seul processus : la table de l'API bouclier n'est pas partagée entre workers.
- Journal local JSONL, pas de Langfuse.
- Pas de vrai déploiement en ligne public (démo locale et Docker fournis).

**Extensions du sujet non faites**
- Le second cas d'usage (assistant RH interne).
- Un tableau de bord complet (la vue Journal est volontairement simple).
- Des tests d'attaque élaborés (injection de prompt, RAG adverse, historique) : seuls le mode sans
  bouclier et le comptage des fuites dans les payloads sont outillés.
- Un modèle NER affiné sur données darija/arabizi.
- Publication open source du bouclier.

---

## 9. Checklist de soutenance (5 minutes)

1. **Le problème** (30 s) : chaque message de support envoie CIN, RIB, téléphone à un LLM tiers ;
   Presidio seul = 48 % de rappel, aucune entité marocaine, échec silencieux.
2. **La démo** (2 min) : Exemple 1 → réponse correcte, payload avec `[CIN_1]`, table côté entreprise.
   Puis FAQ → source `D03` ; poser une question sur `D06` (« Comment contester un prélèvement ? ») →
   les données de l'autre client sont masquées dans le payload et ne réapparaissent pas dans la réponse.
3. **Le couteau dans la plaie** (30 s) : désactiver le bouclier, reposer la question → payload avec
   `BK123456`. Vue Évaluation : 0 fuite avec, 213 payloads sans ; réussite 100 % / 100 %.
4. **Le « comment »** (1 min) : 3 couches de détection, session d'étiquettes, passerelle qui restaure
   les arguments et masque les résultats, LangGraph, MCP stdio, RAG TF-IDF, journal JSONL.
5. **L'honnêteté** (1 min) : MockLLM = test d'intégration, jeu du bouclier petit, latence du NER
   (moyenne 205 ms, p95 415 ms), table en mémoire. Ce qui reste : vrai LLM, 500 messages, RH, attaques.

**À ne jamais dire :** « nos 100 % prouvent que le bouclier est parfait ». Dire : « sur nos 100
scénarios et notre MockLLM, la réussite ne baisse pas et aucune valeur réelle n'apparaît dans les
payloads ; voici les chiffres du bouclier seul et leurs limites ».

---

*Guide généré pour le PFA HIDEme — G6 (Khawla MARZAK, Rayane LOUKHMI) — EMSI Casablanca, 2026-2027.*

