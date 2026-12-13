"""
Passerelle d'outils : la frontière entre le modèle externe (qui ne voit que des étiquettes) et le
système d'information de la banque (qui travaille avec les vraies valeurs).

    modèle externe  --- appel d'outil avec [CIN_1] --->  passerelle  --- BK123456 --->  outil (banque)
    modèle externe  <-- résultat masqué [NOM_1] ------   passerelle  <-- "Karim Alaoui..." ---  outil

Deux opérations, toujours dans cet ordre :
    1. restaurer : dans les arguments de l'appel, chaque étiquette redevient sa vraie valeur (table) ;
    2. masquer   : le résultat de l'outil repasse par le bouclier, avec la même table, avant de repartir
                   vers le modèle. Une valeur déjà connue garde son étiquette ; une valeur nouvelle
                   (ex. le nom d'un bénéficiaire dans l'historique) reçoit une étiquette nouvelle.

C'est ce que les passerelles du marché (Bedrock Guardrails, LLM Guard…) ne font pas sur les champs
d'appels d'outils : c'est un des apports de HIDEme.
"""

from hideme import bouclier


class Passerelle:
    def __init__(self, table, outils_par_nom, ner=None):
        self.table = table            # partagée avec l'orchestrateur, modifiée en place
        self.outils = outils_par_nom
        self.ner = ner

    def restaurer(self, valeur):
        if isinstance(valeur, str):
            return bouclier.restaurer(valeur, self.table)
        if isinstance(valeur, dict):
            return {k: self.restaurer(v) for k, v in valeur.items()}
        if isinstance(valeur, list):
            return [self.restaurer(v) for v in valeur]
        return valeur

    def masquer(self, texte):
        return bouclier.masquer_cumule(texte, self.table, self.ner)

    def executer(self, appel):
        """appel = {"name", "args", "id"} tel que renvoyé par le modèle. Renvoie un dict de trace."""
        nom, args_masques = appel["name"], appel.get("args") or {}
        outil = self.outils.get(nom)
        if outil is None:
            resultat = f"Outil inconnu : {nom}"
            return {"outil": nom, "args_masques": args_masques, "args_reels": args_masques,
                    "resultat_reel": resultat, "resultat_masque": resultat}
        args_reels = self.restaurer(args_masques)
        try:
            resultat_reel = outil.invoke(args_reels)
        except Exception as e:  # l'agent doit pouvoir continuer
            resultat_reel = f"Erreur de l'outil {nom} : {e}"
        resultat_reel = str(resultat_reel)
        resultat_masque = self.masquer(resultat_reel)
        return {"outil": nom, "args_masques": args_masques, "args_reels": args_reels,
                "resultat_reel": resultat_reel, "resultat_masque": resultat_masque}
