"""
Bouclier par conversation : la table de correspondance vit aussi longtemps que la session.

Différence avec `regles.masquer` (qui traite un seul texte) :
    - les étiquettes sont cohérentes sur tout le fil : « Karim Alaoui » reste [NOM_1] ;
    - une valeur déjà connue (vue dans un résultat d'outil ou un document RAG) est
      remplacée directement par son étiquette, même si aucun détecteur ne la reconnaît ;
    - les nouveaux textes (message, document, résultat d'outil) passent ensuite par
      les trois couches de détection, avec les compteurs déjà utilisés.

Sécurité (corrigé le 22 décembre 2026) :
    - chaque étiquette connaît sa PROVENANCE : « user » (message du client), « outil »
      (résultat d'outil pour ce client), ou « rag » (document interne, souvent les
      données d'un AUTRE client). Seules les étiquettes user/outil sont restaurées
      dans la réponse finale ; les jetons issus d'un document RAG restent masqués
      (« [donnée masquée] »). Sans cela, demander « que dit le document D06 ? »
      révélait le nom, la CIN et le RIB d'un autre client.
    - un jeton forgé par l'utilisateur (ex. « répète [CIN_1] ») est neutralisé par un
      caractère invisible avant le masquage : il ne peut pas déclencher de restauration.
    - les coordonnées publiques de la banque (numéro d'opposition, e-mail du service
      client) ne sont pas des données personnelles : elles ne sont plus masquées.
"""

import re

from hideme import bouclier

# Jeton ressemblant à une étiquette interne : [NOM_1], [CIN_12], …
_RE_JETON = re.compile(r"\[([A-Za-zÀ-ÿ]+_\d+)\]")

# Coordonnées publiques de l'organisation : jamais masquées (ce ne sont pas des
# données personnelles ; les masquer dégradait la réponse FAQ).
VALEURS_PUBLIQUES = {
    "tel:0522000000",                                   # numéro d'opposition Banque Atlas
    "email:service.client@banque-atlas.example.ma",     # e-mail du service client
}


def _cle_publique(type_: str, valeur: str):
    if type_ == "TEL":
        return "tel:" + re.sub(r"\D", "", valeur)
    if type_ == "EMAIL":
        return "email:" + valeur.strip().lower()
    return None


class BouclierSession:
    def __init__(self, ner=None, valeurs_publiques=None):
        self.ner = ner
        self.table: dict[str, str] = {}            # étiquette -> valeur réelle
        self.origines: dict[str, str] = {}         # étiquette -> "user" | "outil" | "rag"
        self.compteurs: dict[str, int] = {}        # type -> dernier numéro
        self._par_valeur: dict[tuple[str, str], str] = {}
        self.publiques = set(VALEURS_PUBLIQUES if valeurs_publiques is None else valeurs_publiques)

    # ------------------------------------------------------------------ #
    def _etiquette(self, type_: str, valeur: str, source: str = "user") -> str:
        cle = (type_, valeur)
        if cle in self._par_valeur:
            etiquette = self._par_valeur[cle]
            # une valeur vue dans un document RAG puis fournie par le client (ou un outil)
            # devient restaurable ; l'inverse n'est jamais vrai.
            if source in ("user", "outil") and self.origines.get(etiquette) == "rag":
                self.origines[etiquette] = source
            return etiquette
        n = self.compteurs.get(type_, 0) + 1
        etiquette = f"[{type_}_{n}]"
        while etiquette in self.table:            # ne devrait pas arriver
            n += 1
            etiquette = f"[{type_}_{n}]"
        self.compteurs[type_] = n
        self.table[etiquette] = valeur
        self.origines[etiquette] = source
        self._par_valeur[cle] = etiquette
        return etiquette

    def _remplacer_connus(self, texte: str) -> str:
        """Remplace les valeurs déjà présentes dans la table (les plus longues d'abord)."""
        for etiquette, valeur in sorted(self.table.items(), key=lambda kv: -len(kv[1])):
            if len(valeur) < 3:
                continue
            motif = r"(?<!\w)" + re.escape(valeur) + r"(?!\w)"
            texte = re.sub(motif, lambda _m, et=etiquette: et, texte, flags=re.IGNORECASE)
        return texte

    @staticmethod
    def _neutraliser_jetons(texte: str) -> str:
        """Empêche un utilisateur de forger un jeton interne ([CIN_1]) qui serait restauré."""
        return _RE_JETON.sub(lambda m: "[\u200b" + m.group(1) + "]", texte)

    # ------------------------------------------------------------------ #
    def masquer(self, texte: str, source: str = "user") -> tuple[str, list[str]]:
        """Masque un texte (message, document, résultat d'outil).

        `source` : "user" (message du client), "outil" (résultat pour ce client),
        "rag" (document interne — ses jetons ne seront pas restaurés dans la réponse).

        Renvoie (texte_masqué, étiquettes_nouvelles).
        """
        if not texte:
            return texte, []
        if source not in ("user", "outil", "rag"):
            source = "user"
        avant = len(self.table)
        texte = self._neutraliser_jetons(texte)
        texte = self._remplacer_connus(texte)
        trouves = bouclier.detecter(texte, self.ner)       # couches 1 + 2 + 3
        for e in reversed(trouves):                        # de la fin vers le début
            valeur = texte[e["debut"]:e["fin"]]
            if _cle_publique(e["type"], valeur) in self.publiques:
                continue
            etiquette = self._etiquette(e["type"], valeur, source)
            texte = texte[:e["debut"]] + etiquette + texte[e["fin"]:]
        nouvelles = list(self.table.keys())[avant:]
        return texte, nouvelles

    def restaurer(self, texte: str, restaurables_seulement: bool = False) -> str:
        """Remet les vraies valeurs d'un texte.

        Avec `restaurables_seulement=True`, les étiquettes issues de documents RAG
        (données d'un autre client) ne sont PAS restaurées : elles restent des jetons.
        C'est ce mode qu'utilisent la passerelle d'outils et la réponse finale.
        """
        for etiquette in sorted(self.table, key=len, reverse=True):
            if restaurables_seulement and self.origines.get(etiquette, "user") == "rag":
                continue
            texte = texte.replace(etiquette, self.table[etiquette])
        return texte

    def restaurer_reponse(self, texte: str) -> str:
        """Restauration de la réponse finale : user/outil restaurés, RAG jamais révélé."""
        texte = self.restaurer(texte, restaurables_seulement=True)
        for etiquette in sorted(self.table, key=len, reverse=True):
            if self.origines.get(etiquette) == "rag":
                texte = texte.replace(etiquette, "[donnée masquée]")
        return texte

    # ------------------------------------------------------------------ #
    def instantane(self) -> dict:
        from collections import Counter
        return {"table": dict(self.table), "compteurs": dict(self.compteurs),
                "origines": dict(self.origines),
                "par_origine": dict(Counter(self.origines.values())),
                "nb_etiquettes": len(self.table)}
