"""
Diagnostic d'un modèle NER : quelles étiquettes il connaît, et ce qu'il sort brut sur 3 phrases.

Sert quand un modèle donne 0 prédiction dans eval_ner.py : on regarde si ses étiquettes
s'appellent PER / B-PER (reconnues) ou LABEL_0, LABEL_1... (pas reconnues sans correspondance).

Usage :
    python tests/diag_ner.py mohannad-tazi/NER_Darija_MAR_FSBM AchrafSoltani/MoRoBERTa
"""

import sys

from transformers import AutoConfig, pipeline

PHRASES = [
    "bonjour, ma carte a été bloquée. merci de la débloquer. Ettalbi Soufiane",
    "salam, smiti oussama boukhris w lcarte dyali tsar9at f tram, 3ayto liya 3la 0661234567",
    "السلام عليكم، اسمي أمين الكتاني، بطاقتي البنكية ضاعت مني اليوم",
]

for modele in sys.argv[1:]:
    print(f"\n######## {modele}")
    try:
        cfg = AutoConfig.from_pretrained(modele)
        print("étiquettes (id2label) :", dict(cfg.id2label))
        pipe = pipeline("token-classification", model=modele, aggregation_strategy="simple", device=-1)
        for p in PHRASES:
            print("  >", p)
            res = pipe(p)
            if not res:
                print("      (aucune sortie)")
            for r in res:
                print(f"      {r['entity_group']:10} {r['score']:.2f}  {r['word']!r}  [{r['start']}:{r['end']}]")
        # sortie sans agrégation : voit-on des scores faibles ?
        pipe2 = pipeline("token-classification", model=modele, aggregation_strategy=None, device=-1)
        brut = pipe2(PHRASES[0])
        print("  sans agrégation, 12 premiers tokens :")
        for r in brut[:12]:
            print(f"      {r['entity']:10} {r['score']:.2f}  {r['word']!r}")
    except Exception as exc:
        print("  ÉCHEC :", exc)
