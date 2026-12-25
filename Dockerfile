# HIDEme — bouclier (couches 1, 2 et 3), agent et interface, dans une seule image.
# Tourne sur n'importe quelle machine avec Docker, y compris un Mac Intel où torch ne s'installe pas.
#
#   docker build -t hideme-api .
#
#   Démonstration (table de correspondance visible, pas de clé) :
#     docker run --rm -p 127.0.0.1:8000:8000 -v hideme-donnees:/donnees --env-file .env -e HIDEME_MODE=demo hideme-api
#   Production (mode par défaut : clé d'API obligatoire, table jamais renvoyée, identité exigée) :
#     docker run --rm -p 8000:8000 --env-file .env -e HIDEME_API_KEY=... hideme-api
#   -> http://localhost:8000 (interface)   /docs (API, en démo)   /sante   /metriques
#
# Le fichier .env (clé du modèle externe) n'est JAMAIS copié dans l'image : il est passé au lancement
# avec --env-file. Sans .env, l'agent démarre en mode « faux » (scripté, hors ligne).
# Les modèles sont dans l'image : au lancement, le conteneur n'appelle que le modèle externe choisi.
#
# Mesurer dans le conteneur, avec le dossier courant monté (pas besoin de reconstruire après un changement de code) :
#   bash tests/mesurer_docker.sh
# Les résultats datés sont dans docs/journal_evaluation.md.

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

# Versions exactes : l'image publiée contient toujours les paquets de requirements-docker.lock,
# même si les couches du dessus ont été construites un autre jour avec des versions plus récentes.
# (Placé ici, après les modèles, pour ne pas retélécharger 2 Go à chaque changement du fichier.)
COPY requirements-docker.lock .
RUN pip install --no-cache-dir -r requirements-docker.lock --extra-index-url https://download.pytorch.org/whl/cpu

# À l'exécution : aucun appel à Hugging Face (les modèles sont déjà là), pas de fichiers .pyc écrits.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HIDEME_MODE=production

COPY hideme/ hideme/
COPY tests/ tests/
COPY data/*.jsonl data/
COPY data/docs_banque/ data/docs_banque/

# Le service ne tourne pas en root : les modèles et le code sont en lecture seule pour lui.
# Seul /donnees est ouvert en écriture : la base des messages enregistrés (chiffrée, voir hideme/base.py).
# Monter un volume dessus (-v hideme-donnees:/donnees), sinon elle disparaît avec le conteneur.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin hideme \
 && install -d -o hideme -g hideme -m 700 /donnees
ENV HIDEME_BASE=/donnees/hideme.db
USER hideme

EXPOSE 8000
# Sain seulement quand le bouclier complet est chargé (champ « pret » de /sante).
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
  CMD python -c "import json,urllib.request as u; raise SystemExit(0 if json.load(u.urlopen('http://127.0.0.1:8000/sante', timeout=4)).get('pret') else 1)"

# Un seul processus : les conversations sont gardées en mémoire (voir README, « Limites »).
CMD ["uvicorn", "hideme.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
