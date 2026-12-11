# HIDEme — API du bouclier avec la couche 3 (NER) incluse.
# Tourne sur n'importe quelle machine avec Docker, y compris un Mac Intel où torch ne s'installe pas.
#
#   docker build -t hideme-api .
#   docker run --rm -p 8000:8000 hideme-api
#   -> http://localhost:8000  (page de démo)   http://localhost:8000/docs  (API)
#
# Mesurer la v3 dans le conteneur :
#   docker run --rm hideme-api python tests/eval_bouclier.py --ner --fichier data/jeu_test_noms_inconnus_45.jsonl

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    HF_HOME=/models \
    HIDEME_NER=1 \
    HIDEME_NER_MODELE=Davlan/xlm-roberta-base-ner-hrl

# torch en version CPU (environ 200 Mo), puis le reste
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir transformers sentencepiece protobuf fastapi "uvicorn[standard]"

# Le modèle est téléchargé à la construction : le conteneur n'a plus besoin d'internet ensuite.
RUN python -c "from transformers import pipeline; pipeline('token-classification', model='Davlan/xlm-roberta-base-ner-hrl')"

COPY hideme/ hideme/
COPY tests/ tests/
COPY data/*.jsonl data/

EXPOSE 8000
CMD ["uvicorn", "hideme.api:app", "--host", "0.0.0.0", "--port", "8000"]
