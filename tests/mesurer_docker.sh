#!/bin/bash
# Mesure la couche 3 dans le conteneur hideme-api, avec le dossier courant monté (pas de reconstruction
# nécessaire après un changement de code) et le cache des modèles dans le volume hideme-models.
#
#   bash tests/mesurer_docker.sh                 # version courante (v3.5), sans et avec le filet de sécurité
#   bash tests/mesurer_docker.sh v3_5            # une seule variante
#
# Produit docs/eval_<variante>_<jeu>.json + docs/details_<variante>_<jeu>.txt, puis affiche un tableau résumé.
#   v3_5        union des deux modèles + post-traitement, seuil 0.3 (comparable aux versions précédentes)
#   v3_5_filet  la même + filet de sécurité : c'est le réglage de l'API. Les références (contrat, virement) sont
#               masquées aussi, et comptent comme « fausses alertes sur pièges » : c'est voulu.
#   v3_3, v3_4 et leurs variantes _filet : mêmes options ; les noms servent seulement à ranger les fichiers d'une ancienne version.
#   v3_casse    ancienne expérience : XLM-R seul + casse normalisée, seuil 0.5
set -e
XLMR=Davlan/xlm-roberta-base-ner-hrl
DBA=Oelbourki/ner-DarijaBERT-arabizi
eval_docker() { docker run --rm -v "$PWD":/app hideme-api python tests/eval_bouclier.py "$@"; }

VARIANTES="${*:-v3_5 v3_5_filet}"
for jeu in noms_inconnus_45 manuel v0_50; do
  f=data/jeu_test_$jeu.jsonl
  for v in $VARIANTES; do
    echo "== $jeu : $v"
    case $v in
      v3_2|v3_3|v3_4|v3_5)  opts="--ner $XLMR $DBA --seuil 0.3" ;;
      v3_3_filet|v3_4_filet|v3_5_filet) opts="--ner $XLMR $DBA --seuil 0.3 --filet" ;;
      v3_casse) opts="--ner --casse" ;;
      *) echo "variante inconnue : $v"; exit 1 ;;
    esac
    eval_docker $opts --fichier $f --details --json docs/eval_${v}_$jeu.json > docs/details_${v}_$jeu.txt 2>/dev/null
  done
done
fichiers=""
for v in $VARIANTES; do for jeu in noms_inconnus_45 manuel v0_50; do fichiers="$fichiers docs/eval_${v}_$jeu.json"; done; done
python3 tests/resume_evals.py $fichiers
