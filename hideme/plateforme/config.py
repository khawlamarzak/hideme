"""Réglages de la plateforme HIDEme (variables d'environnement)."""

import importlib.util
import os
from dataclasses import dataclass, field
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
DATA = RACINE / "data"


def _bool(nom: str, defaut: bool) -> bool:
    v = os.environ.get(nom)
    if v is None:
        return defaut
    return v.strip().lower() in ("1", "true", "oui", "yes", "on")


def ner_disponible() -> bool:
    """La couche 3 peut être chargée si torch ET transformers sont installés."""
    return (importlib.util.find_spec("torch") is not None
            and importlib.util.find_spec("transformers") is not None)


@dataclass
class Config:
    avec_ner: bool = False
    llm: str = "mock"                       # "mock" | "openai"
    utiliser_mcp: bool = True
    journal: Path = field(default_factory=lambda: RACINE / "runs" / "journal.jsonl")
    rag_dossier: Path = field(default_factory=lambda: DATA / "rag")
    clients: Path = field(default_factory=lambda: DATA / "banque_atlas_clients.json")
    # OpenAI-compatible (optionnel)
    base_url: str = ""
    api_key: str = ""
    modele: str = ""

    @classmethod
    def depuis_env(cls) -> "Config":
        return cls(
            # Défaut : charge la couche 3 si torch + transformers sont présents
            # (HIDEME_PLATEFORME_NER=0 pour la désactiver, =1 pour la forcer).
            avec_ner=_bool("HIDEME_PLATEFORME_NER", ner_disponible()),
            llm=os.environ.get("HIDEME_LLM", "mock").strip().lower(),
            utiliser_mcp=_bool("HIDEME_PLATEFORME_MCP", True),
            journal=Path(os.environ.get("HIDEME_JOURNAL", str(RACINE / "runs" / "journal.jsonl"))),
            base_url=os.environ.get("HIDEME_LLM_BASE_URL", ""),
            api_key=os.environ.get("HIDEME_LLM_API_KEY", ""),
            modele=os.environ.get("HIDEME_LLM_MODELE", ""),
        )
