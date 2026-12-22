# HIDEme — rapport d'évaluation de la plateforme

Généré le 2026-12-22T15:10:45+00:00 — modèle : `mock-déterministe (hors ligne)` — couche 3 : XLM-R activée — 100 scénarios, 50 questions RAG. Données 100 % fictives (Banque Atlas).

## 1. Agent : avec et sans bouclier

| Mesure | Avec bouclier | Sans bouclier |
|---|---|---|
| Scénarios | 100 | 100 |
| Réussis | 100 | 100 |
| Taux de réussite | 100% | 100% |
| Bonne route | 100 | 100 |
| Bon outil / bonne source | 100 | 100 |
| Bons arguments | 100 | 100 |
| Réponse correcte | 100 | 100 |
| Payloads contenant une fuite | 0 | 213 |
| Scénarios avec au moins une fuite | 0 | 73 |
| Durée moyenne (ms) | 205.13 | 6.79 |
| Durée p95 (ms) | 415.18 | 9.59 |
| Tokens estimés / scénario | 273 | 278 |

**Baisse du taux de réussite due au masquage : +0.0 points** (cible du sujet : ≤ 5 points).

### Par langue (avec bouclier)

| Langue | n | réussis |
|---|---|---|
| ar | 13 | 13 |
| arabizi | 13 | 13 |
| darija | 13 | 13 |
| fr | 48 | 48 |
| mixte | 13 | 13 |

## 2. RAG — 50 questions

| Mesure | Valeur |
|---|---|
| Bon document en 1er (hit@1) | 50/50 (100%) |
| Bon document dans le top 3 (hit@3) | 50/50 (100%) |
| Réponses fidèles (mots-clés présents) | 50/50 (100%) |
| Payloads contenant une fuite | 0 |
| Tokens estimés / question | 303 |

## 3. Lecture

- La réussite de l'agent est identique avec et sans bouclier : les jetons `[CIN_1]`, `[TEL_1]` suffisent à l'agent, la passerelle restaure les arguments avant l'appel d'outil.
- Sans bouclier, les payloads envoyés au modèle contiennent les valeurs réelles : 213 payloads sur 100 scénarios. Avec bouclier : 0.
- Les réponses finales rendues au client contiennent bien les vraies valeurs (restauration).
- Couche 3 XLM-R activée : latence moyenne 205.13 ms, p95 415.18 ms sur CPU (contre 6.79 ms sans bouclier) ; la variante sans NER est dans `docs/eval_plateforme_sans_ner.md`.
- Le modèle par défaut est un `MockLLM` déterministe : l'évaluation est reproductible hors ligne ; brancher `HIDEME_LLM=openai` permet de refaire la même mesure avec un vrai LLM.
