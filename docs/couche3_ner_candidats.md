# Couche 3 : modèles NER candidats

Objectif : trouver les noms que les règles et les listes ratent (nom inconnu, sans mot de contexte).
Règle du projet : on teste d'abord des modèles existants. On n'entraîne que si aucun ne suffit.

Tous les modèles tournent en local, sur CPU. Le texte ne sort pas de la machine.

## Candidats

| # | Modèle (Hugging Face) | Famille | Scripts | Pourquoi le tester |
|---|---|---|---|---|
| 1 | `Davlan/bert-base-multilingual-cased-ner-hrl` | mBERT, 10 langues dont arabe et français | arabe, latin | Référence générale, souvent utilisée |
| 2 | `Davlan/xlm-roberta-base-ner-hrl` | XLM-RoBERTa, mêmes 10 langues | arabe, latin | Même données, autre architecture |
| 3 | `hananour/darija-ner` | BERT, premier NER darija (corpus DarNERcorp) | arabe seulement | Spécialisé darija en lettres arabes |
| 4 | `mohannad-tazi/NER_Darija_MAR_FSBM` | AraBERT fine-tuné sur DarNERcorp | arabe seulement | Deuxième modèle darija, même corpus |
| 5 | `AchrafSoltani/MoRoBERTa` | XLM-R fine-tuné sur darija translittérée en arabizi | arabizi | Le seul candidat pensé pour l'arabizi (3, 7, 9) |
| 6 | `Oelbourki/ner-DarijaBERT-arabizi` | DarijaBERT-arabizi fine-tuné NER | arabizi | Basé sur DarijaBERT (SI2M Lab / AIOX), données d'entraînement non précisées |
| 7 | `urchade/gliner_multi-v2.1` | GLiNER zéro-shot multilingue, étiquettes libres | tous | Pas de catégories fixes : on lui dit « person », « address » |

Un point important trouvé sur la fiche du modèle 5 : un modèle darija en lettres arabes est inutilisable sur de l'arabizi brut (F1 ≈ 0,02). Il faut soit un modèle arabizi, soit translittérer avant. C'est une hypothèse à vérifier sur nos messages.

## Ce qu'on mesure

Pour chaque modèle, sur les deux jeux (généré 50 et manuel 62) :
- **NER seul** : rappel sur les NOM attendus, et nombre de fausses alertes ;
- **bouclier complet** : règles + listes + NER, rappel, précision, fuites ;
- **temps par message** sur CPU. Objectif : < 300 ms.

Le NER ne propose que des NOM par défaut. Avec `--adresses`, il peut aussi proposer des ADRESSE (risque : masquer des villes seules).

## Commandes

```bash
source .venv/bin/activate
pip install -r requirements-ner.txt

# test rapide d'un modèle sur 4 phrases
python hideme/detecteurs/ner.py Davlan/bert-base-multilingual-cased-ner-hrl

# banc d'essai complet (le premier lancement télécharge les modèles, 200 Mo à 1 Go chacun)
python tests/eval_ner.py --modeles Davlan/bert-base-multilingual-cased-ner-hrl Davlan/xlm-roberta-base-ner-hrl hananour/darija-ner mohannad-tazi/NER_Darija_MAR_FSBM AchrafSoltani/MoRoBERTa Oelbourki/ner-DarijaBERT-arabizi --json docs/eval_ner_transformers.json

# GLiNER (autre bibliothèque)
python tests/eval_ner.py --modeles urchade/gliner_multi-v2.1 --backend gliner --json docs/eval_ner_gliner.json
```

Si un modèle ne se charge pas (nom changé, dépendance manquante), le script l'indique et passe au suivant.

## Résultat et décision (11 décembre 2026)

Banc d'essai fait sur Colab, CPU. Tableau complet et diagnostic dans `journal_evaluation.md`.

**Retenu : `Davlan/xlm-roberta-base-ner-hrl`** (XLM-R, 10 langues dont arabe et français). Zéro fuite sur les deux jeux, 1 fausse alerte, 142 à 234 ms.
- Candidat 5 (MoRoBERTa) : le dépôt ne contient pas de tête NER, inutilisable.
- Candidat 4 (mohannad-tazi) : étiquettes non nommées, correct en arabe, bruité en latin.
- Candidat 7 (GLiNER) : attrape tout mais 25 fausses alertes et 350 ms.
- Candidat 6 (DarijaBERT-arabizi) : meilleur seul sur l'arabizi (87 %). Piste v3.1 en union avec XLM-R.

## Décision attendue (critère fixé avant le banc d'essai)

- Un modèle atteint ≥ 90 % de rappel sur les noms avec peu de fausses alertes et < 300 ms : on le garde, pas d'entraînement.
- Aucun n'y arrive : on fine-tune le meilleur sur nos données (générateur + DarNERcorp + jeu arabizi `AchrafSoltani/morisco-ner`), sur Colab.

## Sources

- Davlan/bert-base-multilingual-cased-ner-hrl — https://huggingface.co/Davlan/bert-base-multilingual-cased-ner-hrl
- Davlan/xlm-roberta-base-ner-hrl — https://huggingface.co/Davlan/xlm-roberta-base-ner-hrl
- hananour/darija-ner — https://huggingface.co/hananour/darija-ner
- mohannad-tazi/NER_Darija_MAR_FSBM — https://huggingface.co/mohannad-tazi/NER_Darija_MAR_FSBM
- AchrafSoltani/MoRoBERTa — https://huggingface.co/AchrafSoltani/MoRoBERTa ; jeu arabizi : https://huggingface.co/datasets/AchrafSoltani/morisco-ner
- Oelbourki/ner-DarijaBERT-arabizi — https://huggingface.co/Oelbourki/ner-DarijaBERT-arabizi
- SI2M-Lab/DarijaBERT-arabizi — https://huggingface.co/SI2M-Lab/DarijaBERT-arabizi
- urchade/gliner_multi-v2.1 — https://huggingface.co/urchade/gliner_multi-v2.1
- DarNERcorp (corpus NER darija, Mendeley) — https://data.mendeley.com/datasets/286sss4k9v/4
