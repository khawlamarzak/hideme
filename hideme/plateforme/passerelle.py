"""
Passerelle des outils : le seul endroit où les vraies valeurs circulent.

Sens aller   : le modèle a produit des arguments avec des jetons ([CIN_1]).
               On restaure les vraies valeurs AVANT d'appeler l'outil.
Sens retour  : l'outil répond avec de vraies valeurs (nom, RIB, téléphone…).
               On masque le résultat AVANT de le rendre au modèle.

Si `session` est None (mode sans bouclier, pour la comparaison), rien n'est
restauré ni masqué : c'est exactement ce que verrait un agent non protégé.
"""

import copy

from hideme.agent import acces


class AccesRefuse(Exception):
    """Appel refusé par les règles d'accès (R2, R3). `regle` va au journal ; aucune valeur réelle ici."""

    def __init__(self, regle, motif):
        super().__init__(motif)
        self.regle, self.motif = regle, motif


class Passerelle:
    # client_cin : CIN du client connecté, donné par la banque, jamais lu dans le message. None = visiteur.
    def __init__(self, client_outils, session=None, client_cin=None):
        self.client = client_outils
        self.session = session
        self.client_cin = client_cin

    def restaurer_arguments(self, arguments: dict) -> dict:
        if self.session is None:
            return dict(arguments)
        # Seules les étiquettes du client (user/outil) sont restaurées. Une étiquette
        # issue d'un document RAG (données d'un autre client) reste un jeton : l'agent
        # ne peut pas agir sur l'identité de quelqu'un d'autre trouvée dans un document.
        return {k: self.session.restaurer(str(v), restaurables_seulement=True)
                for k, v in arguments.items()}

    def executer(self, nom: str, arguments_modele: dict) -> dict:
        """Appelle l'outil et renvoie tout ce qui doit être journalisé."""
        arguments_reels = self.restaurer_arguments(arguments_modele)
        # Mêmes règles que le service principal (hideme/agent/acces.py), avec ou sans bouclier.
        decision = acces.controler(nom, arguments_reels, self.client_cin)
        if not decision["permis"]:
            raise AccesRefuse(decision["regle"], decision["motif"])
        brut = self.client.appeler(nom, copy.deepcopy(arguments_reels))
        if self.session is None:
            return {"arguments_reels": arguments_reels, "resultat_brut": brut,
                    "resultat_masque": brut, "nouvelles_etiquettes": []}
        masque, nouvelles = self.session.masquer(brut, source="outil")
        return {"arguments_reels": arguments_reels, "resultat_brut": brut,
                "resultat_masque": masque, "nouvelles_etiquettes": nouvelles}
