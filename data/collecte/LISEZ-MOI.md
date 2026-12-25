# Jeu de test indépendant : mode d'emploi

## Pourquoi

Nos jeux de test ont été écrits par l'équipe ou par l'outil qui a aussi écrit le bouclier.
Le bouclier est donc mesuré sur des phrases qui ressemblent à celles qu'il connaît.
Un jeu écrit par des personnes extérieures donne le vrai chiffre.

Personne dans l'équipe ne peut écrire ce jeu. Ni Claude. C'est le principe.

## Ce qu'il faut

- 10 à 20 personnes hors de l'équipe (famille, amis, autres étudiants).
- 10 messages par personne. Objectif : 150 à 300 messages.
- Des messages écrits comme elles écrivent vraiment à leur banque ou à leur opérateur.
- Aucune vraie donnée : les noms et les numéros sont inventés.

## Les étapes

1. Envoyer le texte de [consignes_participants.md](consignes_participants.md) (WhatsApp ou e-mail).
2. Coller les réponses dans [messages_collectes.txt](messages_collectes.txt), sans corriger les fautes.
3. Entourer à la main ce qui doit être masqué : `[NOM:...]`, `[TEL:...]`, `[CIN:...]`.
   Entourer ce qui ne doit pas être masqué : `{VILLE_SEULE:...}`, `{MONTANT:...}`.
   Le format complet est expliqué en haut de [annoter.py](../annoter.py).
4. Fabriquer le jeu :

       .venv/bin/python data/annoter.py --entree data/collecte/messages_collectes.txt --sortie data/jeu_test_independant.jsonl

5. Mesurer le bouclier dessus (dans l'image Docker) :

       docker run --rm -v "$PWD":/app hideme-api python entrainement/comparer.py \
           --reglage "bouclier=Davlan/xlm-roberta-base-ner-hrl,Oelbourki/ner-DarijaBERT-arabizi" \
           --jeux jeu_test_independant.jsonl --details

## Les règles à respecter

- Ne jamais regarder ce jeu pour améliorer le bouclier. Sinon il n'est plus indépendant.
  Si une erreur donne une idée de correction, on la note, on corrige, et on recollecte un nouveau lot pour remesurer.
- Ne pas ajouter les noms de ce jeu aux listes du bouclier.
- Ne pas utiliser ces messages pour entraîner le modèle. [generer_donnees.py](../../entrainement/generer_donnees.py)
  lit tous les fichiers `data/jeu_test_*.jsonl` et écarte leurs noms automatiquement.
- Noter dans le rapport : le nombre de personnes, le nombre de messages, la date.
