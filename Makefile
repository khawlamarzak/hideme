# Raccourcis. `make` seul affiche l'aide.
IMAGE = hideme-api
PORT ?= 8000
# --env-file seulement si le fichier existe
ENV = $(shell test -f .env && echo --env-file .env)

aide:
	@echo "make test         tests unitaires (sans modèle, 3 secondes)"
	@echo "make local        interface en local, sans couche 3, modèle scripté"
	@echo "make image        construit l'image Docker (couches 1, 2 et 3)"
	@echo "make demo         lance l'image en mode démo sur http://localhost:$(PORT)"
	@echo "make prod         lance l'image en mode production (clé d'API dans le journal ou HIDEME_API_KEY)"
	@echo "make mesures      mesure le bouclier sur les trois jeux de test, dans le conteneur"

test:
	.venv/bin/python -m pytest

local:
	HIDEME_MODE=demo HIDEME_NER=0 LLM_FOURNISSEUR=faux .venv/bin/uvicorn hideme.api:app --port $(PORT)

image:
	docker build -t $(IMAGE) .

demo:
	docker run --rm --name hideme -p 127.0.0.1:$(PORT):8000 $(ENV) -e HIDEME_MODE=demo $(IMAGE)

prod:
	docker run --rm --name hideme -p $(PORT):8000 $(ENV) -e HIDEME_MODE=production $(IMAGE)

mesures:
	bash tests/mesurer_docker.sh

.PHONY: aide test local image demo prod mesures
