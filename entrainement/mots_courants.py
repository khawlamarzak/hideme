"""
Les mots ordinaires sont maintenant dans hideme/detecteurs/mots_courants.py : depuis la version 3.9, le bouclier s'en
sert aussi, et l'image Docker ne contient que le dossier hideme/. Ce fichier garde l'ancien nom du module pour
entrainement/generer_donnees.py : les données générées sont les mêmes, à l'octet près (vérifié le 27 décembre 2026).
"""
from hideme.detecteurs.mots_courants import *  # noqa: F401,F403
