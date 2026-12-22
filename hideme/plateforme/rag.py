"""RAG local : 20 documents internes Banque Atlas, recherche TF-IDF multilingue."""

from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from hideme.plateforme.config import DATA


def charger_docs(dossier=None) -> list[dict]:
    dossier = Path(dossier) if dossier else DATA / "rag"
    docs = []
    for f in sorted(dossier.glob("D*.md")):
        texte = f.read_text(encoding="utf-8")
        lignes = texte.splitlines()
        titre = lignes[0].lstrip("# ").strip() if lignes else f.stem
        courte = ""
        for ligne in lignes:
            if ligne.lower().startswith("réponse courte:"):
                courte = ligne.split(":", 1)[1].strip()
                break
        docs.append({"id": f.stem, "titre": titre, "reponse_courte": courte, "texte": texte})
    return docs


class BaseRAG:
    def __init__(self, dossier=None):
        self.docs = charger_docs(dossier)
        self.index = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True,
                                     lowercase=True)
        self.matrice = self.index.fit_transform([d["texte"] for d in self.docs]) if self.docs else None

    def chercher(self, question: str, k: int = 3) -> list[dict]:
        if not self.docs:
            return []
        v = self.index.transform([question])
        scores = cosine_similarity(v, self.matrice)[0]
        ordre = np.argsort(-scores)[:k]
        out = []
        for i in ordre:
            d = dict(self.docs[int(i)])
            d["score"] = float(scores[int(i)])
            out.append(d)
        return out

    def formater(self, docs: list[dict]) -> str:
        """Texte envoyé au modèle (déjà masqué par la session dans le graphe)."""
        return "\n\n---\n\n".join(d["texte"] for d in docs)
