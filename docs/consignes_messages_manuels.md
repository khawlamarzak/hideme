# Consignes : écrire les messages de test à la main

Objectif : 30 messages écrits comme un vrai client écrirait au support de sa banque ou de son opérateur.
Fichier à remplir : `data/messages_manuels.txt`. Une ligne = un message.

## 1. Le format

```
## banque darija
salam, smiti [NOM:hamza bouzidi], CIN dyali [CIN:BE445566], 3ayto liya 3la [TEL:0644556677]
```

- `## auteur khawla` : dit qui a écrit les lignes qui suivent. Permet de séparer les scores par auteur.
- `## banque darija` : en-tête. Il s'applique à toutes les lignes qui suivent, jusqu'au prochain en-tête.
  - domaines : `banque`, `telecom`, `autre`
  - langues : `fr`, `darija` (écrit en lettres latines), `ar` (écrit en arabe), `mixte`
- `[TYPE:valeur]` : une donnée personnelle. Le bouclier **doit** la masquer.
- `{TYPE:valeur}` : un piège. Ça ressemble à une donnée personnelle, mais ce n'en est pas une. Le bouclier **ne doit pas** la masquer.
- Une ligne qui commence par `#` est un commentaire.

## 2. Les types

Entre crochets, seulement ces dix :

| Type | Exemple |
|---|---|
| `NOM` | `[NOM:hamza bouzidi]`, `[NOM:7amza]`, `[NOM:حمزة بوزيدي]` |
| `CIN` | `[CIN:BE445566]`, `[CIN:be 445566]` |
| `TEL` | `[TEL:0644556677]`, `[TEL:06 44 55 66 77]`, `[TEL:+212644556677]` |
| `RIB` | `[RIB:007780000012345678901234]` (24 chiffres) |
| `IBAN` | `[IBAN:MA64 0115 1900 0001 2050 0053 4921]` |
| `CARTE` | `[CARTE:4111 1111 1111 1111]` (numéros de test seulement : 4111…, 5500 0000 0000 0004, 4242…) |
| `CNSS` | `[CNSS:123456789]` |
| `EMAIL` | `[EMAIL:h.bouzidi@example.ma]` (domaines example.ma / example.com seulement) |
| `DATE` | `[DATE:12/03/1990]` (date de naissance seulement) |
| `ADRESSE` | `[ADRESSE:hay lmassira bloc 4 rqm 12 sla]` |

Entre accolades, les pièges :

| Type | Exemple |
|---|---|
| `VILLE_SEULE` | `{VILLE_SEULE:kech}` — une ville sans adresse |
| `NUM_CLIENT` | `{NUM_CLIENT:CL55667788}` |
| `REF_VIREMENT` | `{REF_VIREMENT:202612050042}` |
| `NUM_RECLAMATION` | `{NUM_RECLAMATION:REC-004512}` |
| `NUM_CHEQUE` | `{NUM_CHEQUE:1234567}` |
| `CODE_AGENCE` | `{CODE_AGENCE:780}` |
| `NUM_CONTRAT` | `{NUM_CONTRAT:CT123456789}` |
| `DATE_RDV` | `{DATE_RDV:12/03}` — une date qui n'est pas une naissance |
| `MONTANT` | `{MONTANT:500}` |

Tu peux inventer d'autres types de pièges en majuscules, par exemple `{NUM_COLIS:...}`.

## 3. Les règles

1. **Tout est inventé.** Jamais ton vrai nom, ton vrai numéro, ni ceux de quelqu'un que tu connais.
2. **Écris comme un vrai client.** Avec des fautes, des abréviations, des « svp », des « 3afak », des majuscules oubliées. Ne recopie pas les phrases du générateur.
3. **Varie les écritures.** Un téléphone avec des points, un autre collé, un autre avec +212. Un CIN en minuscules. Un nom en arabizi avec des chiffres (7, 3, 9).
4. **Mets des pièges.** Un numéro de commande, une ville seule, une date de rendez-vous, un montant. Sans pièges, on ne mesure pas les fausses alertes.
5. **Quelques messages sans aucune donnée.** Par exemple une simple question sur les horaires. Le bouclier ne doit rien y toucher.
6. **Des cas difficiles.** Un prénom qui est aussi un mot (Amal, Karim, Nour). Un nom de rue qui est un nom de personne (avenue Hassan II). Une date de naissance et une date de rendez-vous dans le même message.
7. **Marque seulement la valeur, pas le mot d'avant.** `CIN dyali [CIN:BE445566]`, et non `[CIN:CIN dyali BE445566]`.

## 4. La répartition visée (30 messages)

| Domaine | Langue | Nombre |
|---|---|---|
| banque | darija | 8 |
| banque | fr | 6 |
| banque | ar | 5 |
| banque | mixte | 5 |
| telecom | darija | 4 |
| telecom | fr | 2 |

## 5. Après l'écriture

```bash
python data/annoter.py
```

Le script vérifie chaque ligne. S'il y a une erreur (crochet mal fermé, type inconnu), il la signale et n'écrit rien. Sinon il crée `data/jeu_test_manuel.jsonl`.

Puis on mesure le bouclier dessus :

```bash
python tests/eval_bouclier.py --fichier data/jeu_test_manuel.jsonl --details
```

Le score sera plus bas que sur le jeu généré. C'est normal. C'est ce score-là qui est honnête.