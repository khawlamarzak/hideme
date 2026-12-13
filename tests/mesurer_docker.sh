#!/bin/bash
# Mesure la couche 3 dans le conteneur hideme-api, avec le dossier courant monté (pas de reconstruction
# nécessaire après un changement de code) et le cache des modèles dans le volume hideme-models.
#
#   bash tests/mesurer_docker.sh            # les deux variantes
#   bash tests/mesurer_docker.sh v3_2       # seulement v3.2
#
# Produit docs/eval_v3_2_<jeu>.json + docs/details_v3_2_<jeu>.txt   (v3.2 : union + post-traitement, seuil 0.3)
#         docs/eval_v3_casse_<jeu>.json + docs/details_v3_casse_<jeu>.txt (XLM-R seul + casse normalisée, seuil 0.5)
# puis affiche un tableau résumé.
set -e
XLMR=Davlan/xlm-roberta-base-ner-hrl
DBA=Oelbourki/ner-DarijaBERT-arabizi
eval_docker() { docker run --rm -v "$PWD":/app -v hideme-models:/models hideme-api python tests/eval_bouclier.py "$@"; }

VARIANTES="${1:-v3_2 v3_casse}"
for jeu in noms_inconnus_45 manuel v0_50; do
  f=data/jeu_test_$jeu.jsonl
  for v in $VARIANTES; do
    echo "== $jeu : $v"
    case $v in
      v3_2)     opts="--ner $XLMR $DBA --seuil 0.3" ;;
      v3_casse) opts="--ner --casse" ;;
      *) echo "variante inconnue : $v"; exit 1 ;;
    esac
    eval_docker $opts --fichier $f --details --json docs/eval_${v}_$jeu.json > docs/details_${v}_$jeu.txt 2>/dev/null
  done
done
python3 tests/resume_evals.py $(for v in $VARIANTES; do echo docs/eval_${v}_*.json; done)
