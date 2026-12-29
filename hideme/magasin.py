"""
Petits outils de service de l'API : mémoire à durée limitée, limite de débit, compteurs.

Tout est en mémoire, dans un seul processus : simple à lire et suffisant pour un conteneur.
Pour plusieurs conteneurs derrière un répartiteur, il faut remplacer Magasin par Redis (même interface :
lire / ecrire / supprimer) ; c'est écrit dans le README.

Chaque classe porte son verrou : l'API traite plusieurs requêtes en même temps (un fil par requête).
"""

import threading
import time
from collections import defaultdict, deque


class Magasin:
    """Dictionnaire avec durée de vie et taille maximale. Sert aux tables de correspondance et aux conversations.
    Quand il est plein, la plus ancienne entrée part : une table oubliée vaut mieux qu'un serveur sans mémoire."""

    def __init__(self, duree_s=3600, taille_max=5000):
        self.duree_s, self.taille_max = duree_s, taille_max
        self._donnees = {}                 # cle -> (valeur, heure du dernier accès)
        self._verrou = threading.Lock()

    def _nettoyer(self, maintenant):
        limite = maintenant - self.duree_s
        for k in [k for k, (_, t) in self._donnees.items() if t < limite]:
            del self._donnees[k]
        while len(self._donnees) > self.taille_max:
            del self._donnees[min(self._donnees, key=lambda k: self._donnees[k][1])]

    def lire(self, cle):
        maintenant = time.time()
        with self._verrou:
            self._nettoyer(maintenant)
            if cle not in self._donnees:
                return None
            valeur, _ = self._donnees[cle]
            self._donnees[cle] = (valeur, maintenant)
            return valeur

    def ecrire(self, cle, valeur):
        maintenant = time.time()
        with self._verrou:
            self._donnees[cle] = (valeur, maintenant)
            self._nettoyer(maintenant)

    def supprimer(self, cle):
        with self._verrou:
            self._donnees.pop(cle, None)

    def vider(self):
        with self._verrou:
            self._donnees.clear()

    def valeurs(self):
        """Une copie des valeurs encore en mémoire. Ne compte pas comme un accès : rien n'est rajeuni."""
        with self._verrou:
            self._nettoyer(time.time())
            return [valeur for valeur, _ in self._donnees.values()]

    def __len__(self):
        with self._verrou:
            self._nettoyer(time.time())
            return len(self._donnees)


class LimiteDebit:
    """Fenêtre glissante d'une minute par appelant. permettre() renvoie 0 si la requête passe,
    sinon le nombre de secondes à attendre."""

    def __init__(self, par_minute=60):
        self.par_minute = par_minute
        self._passages = defaultdict(deque)
        self._verrou = threading.Lock()

    def permettre(self, appelant):
        if self.par_minute <= 0:
            return 0
        maintenant = time.time()
        with self._verrou:
            file = self._passages[appelant]
            while file and file[0] <= maintenant - 60:
                file.popleft()
            if len(file) >= self.par_minute:
                return max(1, int(file[0] + 60 - maintenant) + 1)
            file.append(maintenant)
            if len(self._passages) > 10000:  # appelants partis depuis longtemps
                for k in [k for k, f in self._passages.items() if not f]:
                    del self._passages[k]
            return 0


class Compteurs:
    """Chiffres d'exploitation, sans aucune donnée personnelle : des nombres, des types, des durées."""

    def __init__(self):
        self._verrou = threading.Lock()
        self.depuis = time.time()
        self.requetes = defaultdict(int)       # route -> nombre
        self.entites = defaultdict(int)        # type -> nombre de données masquées
        self.outils = defaultdict(int)         # outil -> nombre d'appels
        self.refus = defaultdict(int)          # motif -> nombre (cle, debit, taille, acces)
        self.erreurs = 0
        self.fuites = 0                        # valeurs de la table vues par le modèle externe : doit rester à 0
        self.verrou_corrections = 0            # fois où le dernier verrou a dû corriger l'historique
        self._ms = defaultdict(lambda: deque(maxlen=500))
        self.decisions = deque(maxlen=60)      # dernières décisions d'accès : rôle, objet, règle. Aucune valeur.
        self.decisions_total = defaultdict(int)   # "R2:refus" -> nombre

    def compter(self, route, ms=None, entites=None, outils=None, fuites=0, corrections=0):
        with self._verrou:
            self.requetes[route] += 1
            if ms is not None:
                self._ms[route].append(ms)
            for t in entites or []:
                self.entites[t] += 1
            for o in outils or []:
                self.outils[o] += 1
            self.fuites += fuites
            self.verrou_corrections += corrections

    def refuser(self, motif):
        with self._verrou:
            self.refus[motif] += 1

    def decider(self, session, role, objet, permis, regle, motif):
        """Note une décision d'accès (appel d'outil ou restitution). `objet` est un nom d'outil ou un type de donnée."""
        with self._verrou:
            self.decisions.appendleft({"t": time.strftime("%H:%M:%S"), "session": session, "role": role, "objet": objet,
                                       "permis": bool(permis), "regle": regle, "motif": motif})
            self.decisions_total[f"{regle}:{'permis' if permis else 'refus'}"] += 1

    def erreur(self):
        with self._verrou:
            self.erreurs += 1

    def resume(self):
        with self._verrou:
            latence = {}
            for route, valeurs in self._ms.items():
                v = sorted(valeurs)
                if v:
                    latence[route] = {"mediane_ms": v[len(v) // 2], "p95_ms": v[min(len(v) - 1, int(len(v) * 0.95))], "n": len(v)}
            return {"depuis_s": round(time.time() - self.depuis), "requetes": dict(self.requetes),
                    "donnees_masquees": dict(self.entites), "total_masque": sum(self.entites.values()),
                    "outils": dict(self.outils), "refus": dict(self.refus), "erreurs": self.erreurs,
                    "fuites": self.fuites, "verrou_corrections": self.verrou_corrections, "latence": latence,
                    "decisions": list(self.decisions), "decisions_total": dict(self.decisions_total)}
