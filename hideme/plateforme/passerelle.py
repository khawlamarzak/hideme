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


class Passerelle:
    def __init__(self, client_outils, session=None):
        self.client = client_outils
        self.session = session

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
        brut = self.client.appeler(nom, copy.deepcopy(arguments_reels))
        if self.session is None:
            return {"arguments_reels": arguments_reels, "resultat_brut": brut,
                    "resultat_masque": brut, "nouvelles_etiquettes": []}
        masque, nouvelles = self.session.masquer(brut, source="outil")
        return {"arguments_reels": arguments_reels, "resultat_brut": brut,
                "resultat_masque": masque, "nouvelles_etiquettes": nouvelles}
