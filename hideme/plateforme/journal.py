"""Journal de traçabilité : un événement JSON par ligne, jamais de valeur réelle."""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path


class Journal:
    def __init__(self, chemin):
        self.chemin = Path(chemin)
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        self._verrou = threading.Lock()

    def enregistrer(self, session_id: str, tour: int, evenement: str, **donnees) -> dict:
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "session": session_id, "tour": tour, "evenement": evenement,
        }
        rec.update(donnees)
        ligne = json.dumps(rec, ensure_ascii=False, default=str)
        with self._verrou:
            with open(self.chemin, "a", encoding="utf-8") as f:
                f.write(ligne + "\n")
        return rec

    def derniers(self, n: int = 50) -> list[dict]:
        if not self.chemin.exists():
            return []
        with self._verrou:
            lignes = self.chemin.read_text(encoding="utf-8").splitlines()
        out = []
        for l in lignes[-n:]:
            try:
                out.append(json.loads(l))
            except Exception:  # noqa: BLE001
                continue
        return out

    def vider(self):
        with self._verrou:
            self.chemin.write_text("", encoding="utf-8")
