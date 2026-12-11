#!/bin/bash
# Mesure la couche 3 dans le conteneur hideme-api, avec le dossier courant monté (pas de reconstruction
# nécessaire après un changement de code) et le cache des modèles dans le volume hideme-models.
#
#   bash tests/mesurer_docker.sh
#
# Produit docs/eval_v3_2_<jeu>.json + docs/details_v3_2_<jeu>.txt   (v3.2 : union + post-traitement, seuil 0.3)
#         docs/eval_v3_casse_<jeu>.json + docs/details_v3_casse_<jeu>.txt (XLM-R seul + casse normalisée, seuil 0.5)
# puis affiche un tableau résumé.
set -e
XLMR=Davlan/xlm-roberta-base-ner-hrl
DBA=Oelbourki/ner-DarijaBERT-arabizi
eval_docker() { docker run --rm -v "$PWD":/app -v hideme-models:/models hideme-api python tests/eval_bouclier.py "$@"; }

for jeu in noms_inconnus_45 manuel v0_50; do
  f=data/jeu_test_$jeu.jsonl
  echo "== $jeu : v3.2 (union + post-traitement)"
  eval_docker --ner $XLMR $DBA --seuil 0.3 --fichier $f --details --json docs/eval_v3_2_$jeu.json > docs/details_v3_2_$jeu.txt 2>/dev/null
  echo "== $jeu : XLM-R + casse normalisée"
  eval_docker --ner --casse --fichier $f --details --json docs/eval_v3_casse_$jeu.json > docs/details_v3_casse_$jeu.txt 2>/dev/null
done
python3 tests/resume_evals.py docs/eval_v3_2_*.json docs/eval_v3_casse_*.json
