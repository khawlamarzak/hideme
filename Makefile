# Raccourcis. `make` seul affiche l'aide.
IMAGE = hideme-api
PORT ?= 8000
# --env-file seulement si le fichier existe
ENV = $(shell test -f .env && echo --env-file .env)
# Le modèle de noms entraîné sur place (make entrainer). S'il existe, il est monté en lecture seule et ajouté à la
# couche 3. S'il n'existe pas, rien ne change : le service tourne avec les deux modèles de l'image.
MODELE = $(shell test -f modeles/ner-hideme/config.json && echo '-v "$(CURDIR)/modeles/ner-hideme":/modeles/ner-hideme:ro -e HIDEME_NER_MODELE3=/modeles/ner-hideme')
DEUX_MODELES = Davlan/xlm-roberta-base-ner-hrl,Oelbourki/ner-DarijaBERT-arabizi

aide:
	@echo "make test         tests unitaires (sans modèle, 3 secondes)"
	@echo "make local        interface en local, sans couche 3, modèle scripté"
	@echo "make image        construit l'image Docker (couches 1, 2 et 3)"
	@echo "make demo         lance l'image en mode démo sur http://localhost:$(PORT)"
	@echo "make prod         lance l'image en mode production (clé d'API dans le journal ou HIDEME_API_KEY)"
	@echo "make mesures      mesure le bouclier sur les trois jeux de test, dans le conteneur"
	@echo "make entrainer    entraîne le modèle de noms sur place (30 à 60 min, processeur) -> modeles/ner-hideme"
	@echo "make comparer     compare le bouclier avec et sans le modèle entraîné, sur les quatre jeux de test"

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
entrainer:
	.venv/bin/python entrainement/generer_donnees.py
	docker run --rm --memory 3500m --memory-swap 3500m -v "$(CURDIR)":/app $(IMAGE) python entrainement/entrainer.py

comparer:
	docker run --rm -v "$(CURDIR)":/app $(IMAGE) python entrainement/comparer.py \
		--reglage "sans le modèle entraîné=$(DEUX_MODELES)" \
		--reglage "avec le modèle entraîné=$(DEUX_MODELES),modeles/ner-hideme" \
		--details --json runs/ner/comparaison.json

.PHONY: aide test local image demo prod mesures entrainer comparer
