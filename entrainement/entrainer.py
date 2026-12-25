"""
Entraînement du modèle de noms HIDEme (couche 3).

On ne part pas de zéro. On reprend le modèle déjà utilisé (Davlan/xlm-roberta-base-ner-hrl), qui sait lire le
français, l'arabe et un peu de darija, et on lui montre nos messages : c'est un « affinage » (fine-tuning).
Il garde les mêmes étiquettes (PER, LOC, ORG, DATE), donc le reste du bouclier n'a pas à changer.

Le code est volontairement simple : une boucle PyTorch, pas de bibliothèque d'entraînement.
  1. chaque message est découpé en morceaux de mots (tokens) ; chaque morceau reçoit une étiquette (O, B-PER, I-PER…) ;
  2. le modèle propose une étiquette par morceau ; on mesure son erreur ; on corrige ses poids un petit peu ;
  3. à la fin de chaque passage, on mesure sur des messages qu'il n'a pas vus (dev) et on enregistre le modèle.

Tout tourne sur le processeur, en local. Aucun message ne sort de la machine.

Usage (dans l'image Docker, qui contient torch et le modèle de départ) :
    python entrainement/generer_donnees.py
    python entrainement/entrainer.py --essai 6            # mesure la vitesse sur 6 pas, n'enregistre rien
    python entrainement/entrainer.py                      # écrit modeles/ner-hideme/
"""

import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

RACINE = Path(__file__).resolve().parents[1]
BASE = "Davlan/xlm-roberta-base-ner-hrl"
IGNORE = -100   # étiquette « ne pas compter » (début et fin de phrase, remplissage)


def lire(chemin):
    return [json.loads(l) for l in Path(chemin).read_text(encoding="utf-8").splitlines() if l.strip()]


def etiqueter(tok, exemple, label2id, longueur):
    """Un message -> (numéros des tokens, étiquette de chaque token)."""
    enc = tok(exemple["texte"], truncation=True, max_length=longueur, return_offsets_mapping=True)
    etiquettes = []
    for debut, fin in enc["offset_mapping"]:
        if debut == fin:                       # <s> et </s>
            etiquettes.append(IGNORE)
            continue
        nom = "O"
        for d, f, type_ in exemple["spans"]:
            if debut < f and fin > d:          # le token touche la zone annotée
                nom = ("B-" if debut <= d else "I-") + type_
                break
        etiquettes.append(label2id.get(nom, label2id["O"]))
    return enc["input_ids"], etiquettes


def lots(exemples, taille, rng=None):
    """Des lots de messages de longueur voisine : moins de remplissage, donc un entraînement plus rapide."""
    ordre = list(range(len(exemples)))
    if rng:
        rng.shuffle(ordre)
    paquets = []
    for i in range(0, len(ordre), taille * 40):
        bloc = sorted(ordre[i:i + taille * 40], key=lambda k: len(exemples[k][0]))
        paquets += [bloc[j:j + taille] for j in range(0, len(bloc), taille)]
    if rng:
        rng.shuffle(paquets)
    return paquets


def tenseurs(exemples, indices, pad):
    n = max(len(exemples[k][0]) for k in indices)
    ids = torch.full((len(indices), n), pad, dtype=torch.long)
    masque = torch.zeros((len(indices), n), dtype=torch.long)
    labels = torch.full((len(indices), n), IGNORE, dtype=torch.long)
    for i, k in enumerate(indices):
        x, y = exemples[k]
        ids[i, :len(x)] = torch.tensor(x)
        masque[i, :len(x)] = 1
        labels[i, :len(y)] = torch.tensor(y)
    return ids, masque, labels


def mesurer(modele, exemples, taille, pad, ids_per):
    """Sur le jeu dev : parmi les tokens de noms, combien sont trouvés (rappel) ; parmi les trouvés, combien sont justes."""
    modele.eval()
    vp = fp = fn = 0
    with torch.no_grad():
        for indices in lots(exemples, taille * 2):
            ids, masque, labels = tenseurs(exemples, indices, pad)
            pred = modele(input_ids=ids, attention_mask=masque).logits.argmax(-1)
            utile = labels != IGNORE
            vrai = torch.isin(labels, ids_per) & utile
            vu = torch.isin(pred, ids_per) & utile
            vp += int((vrai & vu).sum())
            fp += int((~vrai & vu).sum())
            fn += int((vrai & ~vu).sum())
    modele.train()
    rappel, precision = vp / max(1, vp + fn), vp / max(1, vp + fp)
    return rappel, precision


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--donnees", default=str(RACINE / "runs" / "ner"))
    ap.add_argument("--sortie", default=str(RACINE / "modeles" / "ner-hideme"))
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--passages", type=int, default=2, help="nombre de lectures complètes des données")
    ap.add_argument("--lot", type=int, default=16)
    ap.add_argument("--pas", type=float, default=3e-5, help="taille de la correction à chaque étape (learning rate)")
    ap.add_argument("--longueur", type=int, default=96, help="tokens gardés par message")
    ap.add_argument("--fils", type=int, default=8, help="cœurs de processeur utilisés")
    ap.add_argument("--graine", type=int, default=1)
    ap.add_argument("--essai", type=int, default=0, help="s'arrête après N pas et n'enregistre rien")
    args = ap.parse_args()

    torch.set_num_threads(args.fils)
    torch.manual_seed(args.graine)
    rng = random.Random(args.graine)

    tok = AutoTokenizer.from_pretrained(args.base)
    modele = AutoModelForTokenClassification.from_pretrained(args.base)
    label2id = modele.config.label2id
    ids_per = torch.tensor([v for k, v in label2id.items() if k.endswith("PER")])
    print("étiquettes du modèle :", label2id, flush=True)

    # Les mots (embeddings) restent figés : c'est 70 % des poids, et ils savent déjà lire les trois langues.
    for p in modele.base_model.embeddings.parameters():
        p.requires_grad = False
    appris = [p for p in modele.parameters() if p.requires_grad]
    print(f"poids ajustés : {sum(p.numel() for p in appris) / 1e6:.0f} M sur {sum(p.numel() for p in modele.parameters()) / 1e6:.0f} M", flush=True)

    train = [etiqueter(tok, e, label2id, args.longueur) for e in lire(Path(args.donnees) / "train.jsonl")]
    dev = [etiqueter(tok, e, label2id, args.longueur) for e in lire(Path(args.donnees) / "dev.jsonl")]
    total = math.ceil(len(train) / args.lot) * args.passages
    print(f"{len(train)} messages d'entraînement, {len(dev)} de contrôle, {total} pas", flush=True)

    optimiseur = torch.optim.AdamW(appris, lr=args.pas, weight_decay=0.01)
    chauffe = max(1, int(0.06 * total))   # on démarre doucement, puis le pas diminue jusqu'à zéro
    plan = torch.optim.lr_scheduler.LambdaLR(optimiseur, lambda s: (s + 1) / chauffe if s < chauffe else max(0.0, (total - s) / max(1, total - chauffe)))

    r, p = mesurer(modele, dev, args.lot, tok.pad_token_id, ids_per)
    print(f"avant entraînement : rappel {r:.1%}, précision {p:.1%} (tokens de noms, jeu de contrôle)", flush=True)

    modele.train()
    pas, t0, cumul = 0, time.time(), 0.0
    for passage in range(args.passages):
        for indices in lots(train, args.lot, rng):
            ids, masque, labels = tenseurs(train, indices, tok.pad_token_id)
            perte = modele(input_ids=ids, attention_mask=masque, labels=labels).loss
            perte.backward()
            torch.nn.utils.clip_grad_norm_(appris, 1.0)
            optimiseur.step()
            plan.step()
            optimiseur.zero_grad()
            pas += 1
            cumul += float(perte.detach())
            if pas % 20 == 0 or pas == args.essai:
                ecoule = time.time() - t0
                print(f"pas {pas}/{total}  erreur {cumul / (20 if pas % 20 == 0 else pas % 20):.4f}  {ecoule / pas:.2f} s/pas  "
                      f"reste {(total - pas) * ecoule / pas / 60:.0f} min", flush=True)
                cumul = 0.0
            if args.essai and pas >= args.essai:
                break
        if args.essai:
            break
        r, p = mesurer(modele, dev, args.lot, tok.pad_token_id, ids_per)
        print(f"passage {passage + 1}/{args.passages} : rappel {r:.1%}, précision {p:.1%}", flush=True)
        Path(args.sortie).mkdir(parents=True, exist_ok=True)
        modele.save_pretrained(args.sortie)
        tok.save_pretrained(args.sortie)
        (Path(args.sortie) / "entrainement.json").write_text(json.dumps({
            "base": args.base, "passages_faits": passage + 1, "messages": len(train), "pas": args.pas, "lot": args.lot,
            "rappel_controle": round(r, 4), "precision_controle": round(p, 4),
            "minutes": round((time.time() - t0) / 60, 1)}, indent=1), encoding="utf-8")
        print("modèle enregistré :", args.sortie, flush=True)
    print(f"terminé en {(time.time() - t0) / 60:.1f} min", flush=True)
