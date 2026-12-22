# HIDEme

**Plateforme multi-agents + bouclier de données personnelles** — cas d'usage : le support client d'une banque fictive (« Banque Atlas »), en darija, arabizi, arabe et français.

Le bouclier remplace les données personnelles par des jetons typés (`[NOM_1]`, `[CIN_1]`, `[TEL_1]`…) avant tout envoi au modèle de langage. La table de correspondance reste dans l'entreprise et les vraies valeurs sont restaurées à la sortie et dans les arguments des outils.

> 📘 **Guide complet (fonctionnalités visibles et cachées) : [docs/GUIDE_HIDEME.md](docs/GUIDE_HIDEME.md)**
> 📗 Explication du projet de bout en bout : [docs/explication_complete.md](docs/explication_complete.md)
> 📊 Résultats mesurés : [docs/eval_plateforme.md](docs/eval_plateforme.md) · [docs/journal_evaluation.md](docs/journal_evaluation.md)
> 🛠️ Corrections et failles traitées : [docs/CORRECTIONS_2026-12-22.md](docs/CORRECTIONS_2026-12-22.md)

## Démarrage rapide

```bash
# 1) Le bouclier seul (stdlib, aucune installation)
python hideme/bouclier.py

# 2) La plateforme complète (Streamlit + API + MCP + RAG)
pip install -r requirements-plateforme.txt
streamlit run app/streamlit_app.py          # -> http://localhost:8501
#    Windows, en un clic : double-clique lancer_demo.bat (ou powershell -ExecutionPolicy Bypass -File .\lancer_demo.ps1)
#    -> installe les dépendances si besoin, démarre Streamlit et ouvre le navigateur

# 3) L'API de la plateforme
uvicorn hideme.plateforme.api_plateforme:app --port 8001     # -> http://localhost:8001/docs

# 4) Les évaluations
python tests/eval_bouclier.py --details
python tests/eval_plateforme.py --details
python -m unittest tests.test_plateforme -v
```

Docker (démo + API, sans modèle NER) :

```bash
docker compose up --build        # 8501 = Streamlit, 8001 = API
```

Avec la couche 3 (NER XLM-R, ~1 Go) : `docker build -t hideme-api . && docker run --rm -p 8000:8000 hideme-api`.

## Ce que fait le projet

| Bloc | Ce qu'il fait | Où |
|---|---|---|
| **Bouclier — couche 1** | règles : CIN, téléphone, RIB, IBAN, carte (Luhn), CNSS, e-mail, date de naissance, avec mots de contexte et chiffres arabes | [hideme/detecteurs/regles.py](hideme/detecteurs/regles.py) |
| **Bouclier — couche 2** | listes : prénoms, noms, villes, quartiers, adresses (variantes latin / arabizi / arabe) | [hideme/detecteurs/listes.py](hideme/detecteurs/listes.py) |
| **Bouclier — couche 3** | NER local XLM-R (noms inconnus des listes), seuil 0,5 | [hideme/detecteurs/ner.py](hideme/detecteurs/ner.py) |
| **Masquage / restauration** | étiquettes typées, table de correspondance, cohérence par session | [hideme/plateforme/session_bouclier.py](hideme/plateforme/session_bouclier.py) |
| **API bouclier** | `/masquer`, `/restaurer`, `/sante` + page de démo | [hideme/api.py](hideme/api.py) |
| **Plateforme** | orchestrateur LangGraph → agent FAQ (RAG) ou agent actions (3 outils MCP), passerelle, journal | [hideme/plateforme/service.py](hideme/plateforme/service.py) |
| **Outils MCP** | `consulter_solde`, `changer_telephone`, `ouvrir_reclamation` (serveur stdio FastMCP) | [hideme/plateforme/serveur_mcp.py](hideme/plateforme/serveur_mcp.py) |
| **Console de démo** | Streamlit, 9 vues : vue d'ensemble, bouclier (labo masquer/restaurer), agent, RAG, outils MCP, scénarios & sécurité, journal, évaluation, à propos | [app/streamlit_app.py](app/streamlit_app.py) |
| **Évaluation** | 100 scénarios agent avec/sans bouclier, 50 questions RAG, comptage des fuites | [tests/eval_plateforme.py](tests/eval_plateforme.py) |

## Résultats (22 décembre 2026)

- **Plateforme** : 100/100 scénarios réussis avec bouclier, 100/100 sans bouclier (baisse **0 point**, cible ≤ 5).
- **Fuites** : 0 payload contenant une valeur réelle avec bouclier, contre **213 payloads** sans bouclier.
- **RAG** : 50/50 bon document en 1er, 50/50 réponses fidèles, 0 fuite dans les documents envoyés au modèle.
- **Bouclier v3.2** (règles + listes v2.3 + NER XLM-R, mesuré le 22/12) : 100 % sur le généré (71/71) et le manuel (86/86) ; **92 % de rappel strict / 91 % de masquage, 98,7 % de précision** sur 45 noms inconnus (6 noms ratés, 0 fausse alerte). Sans NER : 81 % strict, 29/45 noms.
- **Latence** : 10,3 ms de moyenne sans NER ; **205 ms avec le NER** (p95 415 ms) sur CPU — l'objectif < 300 ms est tenu en moyenne, pas au p95. La couche 3 est installée et active par défaut (`HIDEME_PLATEFORME_NER=0` pour la couper).
- **23 tests** unitaires et d'intégration passent (`python -m unittest tests.test_plateforme`).
- **Bouclier v2.3** : le rappel « noms inconnus » sans NER passe de 20 % à **64 %** (29/45) grâce à deux règles de contexte, sans perte de précision ; correctifs de sécurité RAG, jetons forgés et API dans [docs/CORRECTIONS_2026-12-22.md](docs/CORRECTIONS_2026-12-22.md).

Le modèle par défaut est un `MockLLM` déterministe : l'évaluation est reproductible hors ligne. Brancher `HIDEME_LLM=openai` + `HIDEME_LLM_BASE_URL` + `HIDEME_LLM_MODELE` rejoue les mêmes scénarios avec un vrai modèle compatible OpenAI.

## Structure

```
hideme/                 bouclier (règles, listes, NER), API, évaluation
hideme/plateforme/      plateforme multi-agents (graphe, MCP, RAG, LLM, journal)
app/streamlit_app.py    démo web
data/                   clients fictifs, 20 docs RAG, 50 questions, 100 scénarios,
                        jeux de test du bouclier, générateurs
tests/                  évaluations et tests
docs/                   guide, rapport d'évaluation, journal des mesures, sujet
Dockerfile              API bouclier + NER
Dockerfile.plateforme   démo + API plateforme (légère)
docker-compose.yml      démo (8501) + API plateforme (8001)
```

## Limites connues

- Toutes les données sont **inventées** ; les résultats valent pour ces messages, pas pour du trafic réel.
- Le `MockLLM` n'est pas un grand modèle : il valide l'architecture, la restauration et l'absence de fuite dans les payloads, pas la qualité linguistique d'un vrai LLM.
- Le jeu du bouclier reste petit (~150 messages) et a servi au réglage : les 100 % ne sont pas une mesure indépendante.
- La table de correspondance est en mémoire (pas de chiffrement, pas d'authentification) : c'est une démo, pas un service de production.
- Le bouclier est une mesure technique ; il ne remplace ni la déclaration CNDP, ni une analyse d'impact, ni un avis juridique.

## Équipe

PFA EMSI Casablanca — G6 — MARZAK Khawla & LOUKHMI Rayane — 2026-2027.
