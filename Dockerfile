# HIDEme — API du bouclier avec la couche 3 (NER) incluse.
# Tourne sur n'importe quelle machine avec Docker, y compris un Mac Intel où torch ne s'installe pas.
#
#   docker build -t hideme-api .
#   docker run --rm -p 8000:8000 --env-file .env hideme-api
#   -> http://localhost:8000/agent (démo de l'agent)  http://localhost:8000 (bouclier seul)  /docs (API)
# Le fichier .env (clé du modèle externe) n'est JAMAIS copié dans l'image : il est passé au lancement
# avec --env-file. Sans .env, l'agent démarre en mode « faux » (scripté, hors ligne).
#
# Mesurer dans le conteneur, avec le dossier courant monté (pas besoin de reconstruire après un changement de code) :
#   docker run --rm -v "$PWD":/app hideme-api python tests/eval_bouclier.py --ner Davlan/xlm-roberta-base-ner-hrl Oelbourki/ner-DarijaBERT-arabizi --seuil 0.3 --fichier data/jeu_test_noms_inconnus_45.jsonl
#
# Résultats du 11 décembre 2026 sur le jeu « noms inconnus » (45 messages, 85 données) :
#   v2.2 sans NER : 20 % des noms   v3 XLM-R : 69 %   v3.1 union : 100 % (5 en partie), 3 FA
#   v3.2 union + post-traitement (detecteurs/noms.py) : 100 %, 0 raté, 0 FA  <- version de l'image

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    HF_HOME=/models \
    HIDEME_NER=1 \
    HIDEME_NER_MODELE=Davlan/xlm-roberta-base-ner-hrl \
    HIDEME_NER_MODELE2=Oelbourki/ner-DarijaBERT-arabizi \
    HIDEME_NER_SEUIL=0.3

# torch en version CPU (environ 200 Mo), puis le reste
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir transformers sentencepiece protobuf fastapi "uvicorn[standard]"

# Le modèle est téléchargé à la construction : le conteneur n'a plus besoin d'internet ensuite.
RUN python -c "from transformers import pipeline; pipeline('token-classification', model='Davlan/xlm-roberta-base-ner-hrl')"
# Second modèle, en union avec le premier (v3.1) : il rattrape les noms en darija / arabizi.
# Couche séparée : à la reconstruction, XLM-R reste en cache, seul celui-ci se télécharge.
RUN python -c "from transformers import pipeline; pipeline('token-classification', model='Oelbourki/ner-DarijaBERT-arabizi')"

# Agent : LangGraph + connecteurs des modèles externes (couche séparée, après les modèles, pour garder le cache)
RUN pip install --no-cache-dir langgraph langchain-core langchain-mistralai langchain-groq python-dotenv

# RAG : modèle d'embedding multilingue local (118 M de paramètres), pré-téléchargé comme les modèles NER
RUN pip install --no-cache-dir sentence-transformers \
 && python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"

COPY hideme/ hideme/
COPY tests/ tests/
COPY data/*.jsonl data/
COPY data/docs_banque/ data/docs_banque/

EXPOSE 8000
CMD ["uvicorn", "hideme.api:app", "--host", "0.0.0.0", "--port", "8000"]
