"""
Réglages communs des tests : aucun réseau, aucune clé, aucun modèle à télécharger.

    pytest                      # tout (quelques secondes)
    pytest -k api               # seulement l'API

La couche 3 (NER) demande torch : elle se mesure dans Docker avec tests/eval_bouclier.py et tests/mesurer_docker.sh.
"""
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE))

# Avant tout import de hideme : jamais de vrai modèle externe ni de NER pendant les tests,
# même si le fichier .env du poste contient une vraie clé.
os.environ["LLM_FOURNISSEUR"] = "faux"
os.environ["HIDEME_NER"] = "0"
os.environ.setdefault("HIDEME_MODE", "demo")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def banque_propre():
    from hideme.agent import outils
    outils.reinitialiser()
    yield
    outils.reinitialiser()


def _client(**reglages):
    from fastapi.testclient import TestClient
    from hideme.api import creer_app
    from hideme.config import Config
    return TestClient(creer_app(Config(**reglages)))


@pytest.fixture
def demo():
    """API en mode démo : pas de clé, table visible. Les règles d'accès sont les mêmes qu'en production."""
    with _client(mode="demo", renvoyer_table=True, autoriser_sans_ner=True, limite_par_minute=0) as c:
        yield c


CLE = "cle-de-test-0123456789"


@pytest.fixture
def production():
    """API en mode production (sans NER, accepté explicitement pour le test)."""
    with _client(mode="production", cle_api=CLE, autoriser_sans_ner=True, limite_par_minute=0) as c:
        yield c
