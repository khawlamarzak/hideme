# Raccourcis. `make` seul affiche l'aide.
IMAGE = hideme-api
PORT ?= 8000
# --env-file seulement si le fichier existe
ENV = $(shell test -f .env && echo --env-file .env)
# Les deux modèles de noms entraînés sur place (make entrainer). Chacun, s'il existe, est monté en lecture seule et
# ajouté à la couche 3. S'il n'existe pas, rien ne change : le service tourne avec les modèles qu'il a.
MODELE = $(shell test -f modeles/ner-hideme/config.json && echo '-v "$(CURDIR)/modeles/ner-hideme":/modeles/ner-hideme:ro -e HIDEME_NER_MODELE3=/modeles/ner-hideme') \
         $(shell test -f modeles/ner-hideme-2/config.json && echo '-v "$(CURDIR)/modeles/ner-hideme-2":/modeles/ner-hideme-2:ro -e HIDEME_NER_MODELE4=/modeles/ner-hideme-2')
DEUX_MODELES = Davlan/xlm-roberta-base-ner-hrl,Oelbourki/ner-DarijaBERT-arabizi

aide:
	@echo "make test         tests unitaires (sans modèle, 3 secondes)"
	@echo "make local        interface en local, sans couche 3, modèle scripté"
	@echo "make image        construit l'image Docker (couches 1, 2 et 3)"
	@echo "make demo         lance l'image en mode démo sur http://localhost:$(PORT)"
	@echo "make prod         lance l'image en mode production (clé d'API dans le journal ou HIDEME_API_KEY)"
	@echo "make mesures      mesure le bouclier sur les trois jeux de test, dans le conteneur"
	@echo "make entrainer    entraîne les deux modèles de noms sur place (processeur) : entrainer-1 puis entrainer-2"
	@echo "make entrainer-1  messages longs seulement, environ 30 min              -> modeles/ner-hideme"
	@echo "make entrainer-2  avec les présentations très courtes, environ 60 min   -> modeles/ner-hideme-2"
	@echo "make comparer     compare le bouclier sans modèle entraîné, avec un, avec les deux, sur les cinq jeux de test"

test:
	.venv/bin/python -m pytest

local:
	HIDEME_MODE=demo HIDEME_NER=0 LLM_FOURNISSEUR=faux .venv/bin/uvicorn hideme.api:app --port $(PORT)

image:
	docker build -t $(IMAGE) .

demo:
	docker run --rm --name hideme -p 127.0.0.1:$(PORT):8000 -v hideme-donnees:/donnees $(MODELE) $(ENV) -e HIDEME_MODE=demo $(IMAGE)

prod:
	docker run --rm --name hideme -p $(PORT):8000 -v hideme-donnees:/donnees $(MODELE) $(ENV) -e HIDEME_MODE=production $(IMAGE)

mesures:
	bash tests/mesurer_docker.sh

# L'entraînement prend 3 Go de mémoire : arrêter d'abord le conteneur de démonstration (docker stop hideme).
# Sur un portable, empêcher la veille pendant le calcul (macOS : caffeinate -i -s make entrainer-2) : le modèle n'est
# écrit qu'à la fin de chaque passage.
# Deux modèles, parce que deux entraînements ne ratent pas les mêmes noms (journal, version 3.10) :
#   entrainer-1 : des messages longs seulement, comme le modèle du 24 décembre 2026 ;
#   entrainer-2 : les mêmes, plus les présentations très courtes (« ana X », « c X »), comme celui du 28 décembre.
# Un modèle déjà là n'est jamais écrasé : il a coûté une heure de calcul et ses chiffres sont dans le journal.
ENTRAINEMENT = docker run --rm --memory 3500m --memory-swap 3500m -v "$(CURDIR)":/app $(IMAGE) python entrainement/entrainer.py

entrainer: entrainer-1 entrainer-2

entrainer-1:
	@test ! -f modeles/ner-hideme/config.json || (echo "modeles/ner-hideme existe déjà : le déplacer avant de le refaire" && false)
	.venv/bin/python entrainement/generer_donnees.py --courts 0 --n 10000 --dossier runs/ner/longs
	$(ENTRAINEMENT) --donnees runs/ner/longs --sortie modeles/ner-hideme

entrainer-2:
	@test ! -f modeles/ner-hideme-2/config.json || (echo "modeles/ner-hideme-2 existe déjà : le déplacer avant de le refaire" && false)
	.venv/bin/python entrainement/generer_donnees.py
	$(ENTRAINEMENT) --sortie modeles/ner-hideme-2

comparer:
	docker run --rm -v "$(CURDIR)":/app $(IMAGE) python entrainement/comparer.py \
		--reglage "sans modèle entraîné=$(DEUX_MODELES)" \
		--reglage "avec le premier=$(DEUX_MODELES),modeles/ner-hideme" \
		--reglage "avec les deux=$(DEUX_MODELES),modeles/ner-hideme,modeles/ner-hideme-2" \
		--details --json runs/ner/comparaison.json

.PHONY: aide test local image demo prod mesures entrainer entrainer-1 entrainer-2 comparer
