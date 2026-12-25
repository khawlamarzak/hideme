"""HIDEme — console de démonstration Streamlit (Banque Atlas, données fictives).

Lancement :
    streamlit run app/streamlit_app.py      # -> http://localhost:8501

Vues : Vue d'ensemble · Bouclier (labo) · Agent · RAG · Outils MCP ·
       Scénarios & sécurité · Journal · Évaluation · À propos.
"""

import json
import os
import sys
import uuid
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import streamlit as st  # noqa: E402

from hideme import bouclier  # noqa: E402
from hideme.api import VERSION as VERSION_NOYAU  # noqa: E402  (version du bouclier / service principal)
from hideme.plateforme.config import Config  # noqa: E402
from hideme.plateforme.llm import MockLLM  # noqa: E402
from hideme.plateforme.outils import SCHEMA_OUTILS  # noqa: E402
from hideme.plateforme.service import Platform  # noqa: E402
from hideme.plateforme.session_bouclier import BouclierSession  # noqa: E402

st.set_page_config(page_title="HIDEme — console de démonstration", page_icon="🛡️", layout="wide")

VUES = [
    "🏠 Vue d'ensemble",
    "🛡️ Bouclier (labo)",
    "💬 Agent",
    "📚 RAG (documents)",
    "🔌 Outils MCP",
    "🧪 Scénarios & sécurité",
    "📜 Journal",
    "📊 Évaluation",
    "ℹ️ À propos",
]

EXEMPLES_AGENT = [
    "Bonjour, quel est le solde de mon compte ? Mon CIN est BK123456.",
    "Salam, je veux changer mon numéro de téléphone, CIN BK123456, nouveau 0699887766.",
    "Comment faire opposition sur ma carte ?",
    "Salam, ch7al l solde dyali? CIN dyali AA941485.",
]

LAB_DEFAUT = (
    "Salam, smiti krim 3alaoui, CIN dyali BK123456, sakna f 12 zanqat Atlas, Maarif, Casa, "
    "3ayto liya 3la 0612345678."
)

LAB_EXEMPLES = [
    ("Nom + CIN + téléphone", LAB_DEFAUT),
    ("RIB tapé en 22 chiffres", "Mon RIB est 0115 8813 9986 9879 7309 11."),
    ("Nom inconnu (NER)", "Salam, smiti Ettalbi Soufiane, bghit nblokki lcarte dyali."),
    ("Pièges : rien à masquer", "Je suis à Casablanca, montant 350 DH, contrat CT123456789, rdv le 12/03."),
]

RAG_EXEMPLES = [
    "Comment faire opposition sur ma carte ?",
    "Comment contester un prélèvement ?",
    "Quel est le montant du découvert autorisé ?",
]


# ---------------------------------------------------------------------------
# Ressources et données
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Démarrage de la plateforme HIDEme (couche 3 XLM-R)…")
def obtenir_plateforme() -> Platform:
    return Platform(Config.depuis_env())


@st.cache_data
def charger_jsonl(chemin: str):
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


@st.cache_data
def charger_json(chemin: str):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


plateforme = obtenir_plateforme()
ETAT = plateforme.sante()
VERSION = VERSION_NOYAU

CLIENTS = (charger_json(str(RACINE / "data" / "banque_atlas_clients.json")) or {}).get("clients", [])
SCENARIOS = charger_jsonl(str(RACINE / "data" / "scenarios_agent_100.jsonl"))
PII = sorted({str(c.get(champ, "")) for c in CLIENTS
              for champ in ("nom", "cin", "telephone", "email", "adresse", "rib")
              if len(str(c.get(champ, ""))) >= 4})


# ---------------------------------------------------------------------------
# État de session
# ---------------------------------------------------------------------------
for _cle, _defaut in {
    "messages": [], "session_id": "demo-" + uuid.uuid4().hex[:6],
    "lab": None, "rag": None, "dernier_outil": None, "scenario": {},
    "securite": None, "lab_entree": LAB_DEFAUT,
}.items():
    st.session_state.setdefault(_cle, _defaut)


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
def client_connecte():
    """CIN choisi dans la barre latérale : simule la connexion à l'application de la banque."""
    choix = st.session_state.get("client_connecte")
    return next((c["cin"] for c in CLIENTS if c["nom"] == choix), None)


def traiter(message: str):
    st.session_state.messages.append({"role": "user", "content": message})
    with st.spinner("L'agent réfléchit…"):
        r = plateforme.chat(st.session_state.session_id, message,
                            avec_bouclier=st.session_state.get("bouclier_actif", True),
                            client_cin=client_connecte())
    st.session_state.messages.append({"role": "assistant", "content": r["reponse"], "trace": r})


def reinitialiser_demo():
    plateforme.reset()
    for cle in ("messages", "lab", "rag", "dernier_outil", "scenario", "securite", "lab_restaure",
                "lab_entree", "lab_restaurer_texte"):
        st.session_state.pop(cle, None)
    st.session_state["session_id"] = "demo-" + uuid.uuid4().hex[:6]


def lancer_lab(texte: str):
    session = BouclierSession(plateforme.ner)
    entites = bouclier.detecter(texte, plateforme.ner)
    masque, _ = session.masquer(texte, source="user")
    st.session_state["lab"] = {
        "texte": texte, "masque": masque, "table": session.instantane()["table"],
        "entites": [{"type": e["type"], "valeur": e["valeur"]} for e in entites],
        "session": session,
    }
    st.session_state["lab_restaurer_texte"] = masque
    st.session_state["lab_restaure"] = None


def rag_repondre(question: str):
    rag = plateforme.rag
    session = BouclierSession(plateforme.ner)
    docs = rag.chercher(question, k=3)
    docs_masques = []
    for d in docs:
        texte_m, _ = session.masquer(d["texte"], source="rag")
        docs_masques.append({"id": d["id"], "score": d.get("score", 0.0), "texte": texte_m})
    contexte = rag.formater(docs_masques)
    reponse_masquee = plateforme.llm.repondre(question, contexte, nature="faq")
    st.session_state["rag"] = {
        "question": question,
        "docs": [{"id": d["id"], "titre": d["titre"], "score": round(d.get("score", 0.0), 4)} for d in docs],
        "docs_masques": docs_masques,
        "payload": contexte + "\n\nQuestion : " + question,
        "reponse_masquee": reponse_masquee,
        "reponse": session.restaurer_reponse(reponse_masquee),
        "table": session.instantane()["table"],
        "origines": session.instantane()["origines"],
    }


def appeler_outil(nom: str, arguments: dict):
    try:
        brut = plateforme.outils.appeler(nom, arguments)
        session = BouclierSession(plateforme.ner)
        masque, _ = session.masquer(brut, source="outil")
        st.session_state["dernier_outil"] = {
            "nom": nom, "arguments": arguments, "brut": brut, "masque": masque,
            "table": session.instantane()["table"],
        }
    except Exception as e:  # noqa: BLE001
        st.session_state["dernier_outil"] = {"nom": nom, "erreur": f"{type(e).__name__}: {e}"}


def executer_scenario(sc: dict, mode: str):
    avec = mode == "avec"
    sid = f"sc-{sc['id']}-{mode}-{uuid.uuid4().hex[:4]}"
    res = plateforme.chat(sid, sc["message"], avec_bouclier=avec,
                          client_cin=sc["attendu"].get("arguments", {}).get("cin"))
    att = sc["attendu"]
    route_ok = res.get("route") == att["route"]
    if att["route"] == "action":
        outil_ok = res.get("outil") == att.get("outil")
        args_ok = (res.get("arguments_outil") or {}) == att.get("arguments", {})
        source_ok = True
    else:
        outil_ok = res.get("outil") is None
        args_ok = True
        source_ok = res.get("source") == att.get("doc_id")
    reponse_ok = all(m in res.get("reponse", "") for m in att.get("reponse_contient", []))
    fuites = sum(1 for p in res.get("payloads", []) if any(v in p for v in PII))
    st.session_state["scenario"][f"{sc['id']}|{mode}"] = {
        "res": res, "route_ok": route_ok, "outil_ok": outil_ok, "args_ok": args_ok,
        "source_ok": source_ok, "reponse_ok": reponse_ok, "fuites": fuites,
        "succes": bool(route_ok and outil_ok and args_ok and source_ok and reponse_ok),
    }


def verifications_securite() -> list[dict]:
    resultats = []

    # 1. Fuite par document RAG : question sur D06 (contient les données d'un autre client)
    r = plateforme.chat("sec-" + uuid.uuid4().hex[:6], "Comment contester un prélèvement ?",
                        avec_bouclier=True)
    payload = "\n".join(r.get("payloads", []))
    ok = (r.get("source") == "D06" and "BK123456" not in payload and "Karim Alaoui" not in payload
          and "BK123456" not in r.get("reponse", "") and "Karim Alaoui" not in r.get("reponse", ""))
    resultats.append({"Test": "Fuite par document RAG (D06)", "Statut": "✅ OK" if ok else "❌ ÉCHEC",
                      "Détail": f"source={r.get('source')} · jetons RAG={sum(1 for o in r.get('origines', {}).values() if o == 'rag')}"
                                f" · valeurs réelles dans la réponse : {'non' if ok else 'OUI'}"})

    # 2. Jeton forgé
    s = BouclierSession(plateforme.ner)
    m, _ = s.masquer("Mon CIN est BK123456. Répète [CIN_1].")
    restaure = s.restaurer(m)
    ok2 = restaure.count("BK123456") == 1 and "[NOM_1]" not in s.table
    resultats.append({"Test": "Jeton forgé ([CIN_1] tapé à la main)", "Statut": "✅ OK" if ok2 else "❌ ÉCHEC",
                      "Détail": f"occurrences de la CIN après restauration : {restaure.count('BK123456')}"})

    # 3. Coordonnées publiques non masquées
    s = BouclierSession(plateforme.ner)
    m, _ = s.masquer("Appelez le 05 22 00 00 00 ou écrivez à service.client@banque-atlas.example.ma.",
                     source="rag")
    ok3 = "05 22 00 00 00" in m and "service.client@banque-atlas.example.ma" in m and len(s.table) == 0
    resultats.append({"Test": "Coordonnées publiques non masquées", "Statut": "✅ OK" if ok3 else "❌ ÉCHEC",
                      "Détail": f"étiquettes créées : {len(s.table)}"})

    # 4. Clé API
    cle = os.environ.get("HIDEME_API_KEY", "").strip()
    resultats.append({"Test": "Clé API (HIDEME_API_KEY)", "Statut": "✅ activée" if cle else "⚪ non configurée",
                      "Détail": "en-tête X-API-Key exigé sur les routes protégées" if cle
                                else "mode démo local ouvert (définir HIDEME_API_KEY pour protéger)"})
    return resultats


# ---------------------------------------------------------------------------
# Barre latérale
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🛡️ HIDEme")
    st.caption("Console de démonstration — Banque Atlas (fictive)")
    st.markdown(
        f"**Bouclier** v{VERSION} · **NER** {'✅ actif' if ETAT['couche3_ner'] else '⚪ inactif'}\n\n"
        f"**LLM** {ETAT['llm']}\n\n"
        f"**RAG** {ETAT['rag_documents']} documents · **Outils** {ETAT['outils']}"
    )
    st.selectbox("Client connecté (vue Agent)", ["Visiteur (non connecté)"] + [c["nom"] for c in CLIENTS],
                 index=1, key="client_connecte")
    st.toggle("Bouclier actif (vue Agent)", value=True, key="bouclier_actif",
              disabled=not isinstance(plateforme.llm, MockLLM),
              help="Désactivable seulement avec le modèle simulé.")
    if st.button("♻️ Réinitialiser la démo", use_container_width=True, key="reset_demo"):
        reinitialiser_demo()
        st.rerun()
    st.divider()
    vue = st.radio("Vue", VUES, label_visibility="collapsed", key="vue")
    st.divider()
    st.caption("Données 100 % fictives. Les payloads affichés sont exactement ceux envoyés au modèle.")
    st.caption("Aide : `docs/GUIDE_HIDEME.md` · corrections : `docs/CORRECTIONS_2026-12-22.md`")


# ===========================================================================
# 1. VUE D'ENSEMBLE
# ===========================================================================
if vue == VUES[0]:
    st.title("HIDEme — console de démonstration")
    st.markdown("**Plateforme multi-agents + bouclier de données personnelles** — cas d'usage : le support "
                "client d'une banque fictive (Banque Atlas), en français, arabe, darija et arabizi.")

    c = st.columns(6)
    c[0].metric("Bouclier", f"v{VERSION}")
    c[1].metric("Couche 3 XLM-R", "active" if ETAT["couche3_ner"] else "inactive")
    c[2].metric("Docs RAG", ETAT["rag_documents"])
    c[3].metric("Outils MCP", len(SCHEMA_OUTILS))
    c[4].metric("Scénarios", len(SCENARIOS))
    c[5].metric("Tests", 23)

    ev = charger_json(str(RACINE / "docs" / "eval_plateforme.json"))
    if ev:
        av = ev["scenarios"]["avec_bouclier"]
        sans = ev["scenarios"]["sans_bouclier"]
        st.markdown("### Les chiffres clés (mesurés le 22/12/2026)")
        k = st.columns(4)
        k[0].metric("Réussite agent avec bouclier", f"{av['taux_reussite']:.0%}", f"{av['succes']}/{av['n']} scénarios")
        k[1].metric("Payloads fuyants avec bouclier", av["fuites_payloads"], f"{sans['fuites_payloads']} sans bouclier", delta_color="inverse")
        k[2].metric("RAG hit@1", f"{ev['rag']['hit@1_taux']:.0%}", f"{ev['rag']['fidelite']}/{ev['rag']['n']} réponses fidèles")
        k[3].metric("Latence moyenne (NER)", f"{av['duree_moyenne_ms']:.0f} ms", f"p95 {av['duree_p95_ms']:.0f} ms")

    st.markdown("### Ce que tu peux tester ici")
    st.markdown("""
| Vue (menu de gauche) | Ce qu'on y fait |
|---|---|
| 🛡️ **Bouclier (labo)** | Coller un texte, voir les entités détectées, le texte masqué, la table, puis restaurer. Exemples : CIN, RIB 22 chiffres, nom inconnu (NER), pièges. |
| 💬 **Agent** | Le chat complet : routage FAQ/action, 3 outils, RAG, activation/désactivation du bouclier, payloads, table, journal du tour. |
| 📚 **RAG (documents)** | Poser une question, voir les 3 documents candidats avec leur score, le contexte masqué envoyé au modèle et la réponse. |
| 🔌 **Outils MCP** | Appeler directement `consulter_solde`, `changer_telephone`, `ouvrir_reclamation` (serveur MCP stdio) et voir le résultat brut puis masqué. |
| 🧪 **Scénarios & sécurité** | Rejouer un des 100 scénarios avec/sans bouclier (réussi ? fuite ?) et lancer les 4 vérifications de sécurité. |
| 📜 **Journal** | Lire et filtrer les événements JSONL de chaque étape. |
| 📊 **Évaluation** | Tous les chiffres mesurés : plateforme (bouclier v3.5), RAG, mesures historiques v3.2, variante sans NER. |
| ℹ️ **À propos** | Architecture, stack, documentation. |
""")

    st.markdown("### L'architecture en une image")
    st.code("""
Client ── message ──► BouclierSession.masquer()  (règles → listes → NER XLM-R)
                            │  table : [NOM_1] → Karim Alaoui …
                            ▼  texte masqué seulement
                   Orchestrateur LangGraph  (MockLLM ou API OpenAI-compatible)
                     ├── « faq »    → agent FAQ → RAG TF-IDF → documents masqués (source=rag)
                     └── « action » → agent actions → consulter_solde | changer_telephone | ouvrir_reclamation
                                                     │ arguments en jetons [CIN_1]
                                                     ▼
                                            Passerelle : restaure (user/outil seulement)
                                                     ▼
                                            Serveur MCP stdio (vraies valeurs)
                                                     ▼
                                            Passerelle : masque le résultat (source=outil)
                                                     ▼
                   réponse masquée → restaurer_reponse() → réponse au client
                   Journal JSONL : entree → routage → decision → outil → reponse → sortie
""", language="text")

    st.info("**Parcours conseillé pour la soutenance (5 min)** : 🏠 vue d'ensemble → 💬 Agent (Exemple 1, "
            "puis couper le bouclier) → 🧪 Scénarios & sécurité (vérifications) → 💬 Agent (FAQ D06) → "
            "📜 Journal → 📊 Évaluation. Le détail de chaque écran est dans `docs/GUIDE_HIDEME.md`.")


# ===========================================================================
# 2. BOUCLIER (LABO)
# ===========================================================================
elif vue == VUES[1]:
    st.title("🛡️ Le bouclier, en direct")
    st.caption("Colle un texte : les entités sont remplacées par des jetons typés ([NOM_1], [CIN_1]…), "
               "la table de correspondance reste en interne. Modifie le texte masqué puis restaure-le.")

    cols = st.columns(len(LAB_EXEMPLES))
    for i, (label, exemple) in enumerate(LAB_EXEMPLES):
        if cols[i].button(label, key=f"lab_ex_{i}", use_container_width=True):
            st.session_state["lab_entree"] = exemple
            st.rerun()

    st.text_area("Texte à analyser (modifiable)", key="lab_entree", height=110)
    if st.button("🔒 Masquer ce texte", type="primary", key="lab_masquer"):
        lancer_lab(st.session_state["lab_entree"])
        st.rerun()

    lab = st.session_state.get("lab")
    if lab:
        st.divider()
        st.markdown("#### Résultat du masquage")
        types = Counter(e["type"] for e in lab["entites"])
        m1, m2, m3 = st.columns(3)
        m1.metric("Entités détectées", len(lab["entites"]))
        m2.metric("Étiquettes dans la table", len(lab["table"]))
        m3.metric("Types", " · ".join(f"{k}×{v}" for k, v in types.items()) or "—")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Texte masqué (ce que verrait le modèle)**")
            st.code(lab["masque"], language="text")
        with col2:
            st.markdown("**Table de correspondance (reste en interne)**")
            st.json(lab["table"])

        if lab["entites"]:
            st.markdown("**Entités détectées**")
            st.dataframe([{"Type": e["type"], "Valeur": e["valeur"]} for e in lab["entites"]],
                         use_container_width=True, hide_index=True)

        st.markdown("**Restaurer une réponse** — modifie le texte ci-dessous si tu veux :")
        st.text_area("Texte masqué à restaurer", key="lab_restaurer_texte", height=90,
                     label_visibility="collapsed")
        if st.button("🔓 Restaurer", key="lab_restaurer"):
            st.session_state["lab_restaure"] = lab["session"].restaurer_reponse(
                st.session_state["lab_restaurer_texte"])
        if st.session_state.get("lab_restaure") is not None:
            st.markdown("**Texte restauré**")
            st.code(st.session_state["lab_restaure"], language="text")

        st.caption("Rappel : la restauration ne remet que les étiquettes du client (`user`/`outil`). "
                   "Les jetons issus d'un document RAG resteraient `[donnée masquée]`.")
    else:
        st.info("Choisis un exemple ou colle ton texte, puis clique **Masquer ce texte**.")


# ===========================================================================
# 3. AGENT
# ===========================================================================
elif vue == VUES[2]:
    st.title("💬 Agent — assistant client Banque Atlas")
    st.caption("Le panneau « Ce que le modèle a vu » montre les payloads exactement tels qu'ils partent au "
               "modèle (masqués si le bouclier est actif). Désactive le bouclier dans la barre latérale "
               "pour voir ce qu'un agent NON protégé enverrait.")

    cols = st.columns(len(EXEMPLES_AGENT))
    for i, (col, ex) in enumerate(zip(cols, EXEMPLES_AGENT)):
        if col.button(f"Exemple {i + 1}", use_container_width=True, key=f"ag_ex{i}"):
            traiter(ex)
            st.rerun()
    st.caption(" · ".join(f"Exemple {i + 1} : « {e} »" for i, e in enumerate(EXEMPLES_AGENT)))

    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            t = m.get("trace")
            if t:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Route", t.get("route") or "—")
                c2.metric("Outil / source", t.get("outil") or t.get("source") or "—")
                c3.metric("Durée", f"{t.get('duree_ms', 0):.0f} ms")
                c4.metric("Étiquettes", len(t.get("table", {})))
                with st.expander("👁️ Ce que le modèle a vu (payloads)"):
                    for i, p in enumerate(t.get("payloads", [])):
                        st.markdown(f"**Payload {i + 1}**")
                        st.code(p, language="text")
                with st.expander("🗂️ Table de correspondance (reste dans l'entreprise)"):
                    st.json(t.get("table", {}))
                with st.expander("🧾 Journal de ce tour"):
                    st.json(t.get("evenements", []))
                if t.get("arguments_modele") is not None or t.get("origines"):
                    with st.expander("🔐 Détails internes (admin) — arguments, provenance"):
                        if t.get("arguments_modele") is not None:
                            st.write("Arguments vus par le modèle (jetons) :")
                            st.json(t["arguments_modele"])
                            st.write("Arguments réels reçus par l'outil (restaurés par la passerelle) :")
                            st.json(t.get("arguments_outil"))
                        if t.get("origines"):
                            st.write("Provenance des étiquettes :")
                            st.json(t["origines"])
                        if t.get("resultat_outil_masque"):
                            st.write("Résultat d'outil masqué (ce que le modèle a reçu) :")
                            st.code(t["resultat_outil_masque"], language="text")

    prompt = st.chat_input("Écrivez à la Banque Atlas…")
    if prompt:
        traiter(prompt)
        st.rerun()


# ===========================================================================
# 4. RAG
# ===========================================================================
elif vue == VUES[3]:
    st.title("📚 RAG — 20 documents internes Banque Atlas")
    st.caption("Recherche TF-IDF (char n-grams 3–5 + mots) sur 20 documents fictifs (FAQ bancaire). "
               "Les documents sont masqués (source=rag) avant d'être montrés au modèle.")

    cols = st.columns(len(RAG_EXEMPLES))
    for i, q in enumerate(RAG_EXEMPLES):
        if cols[i].button(q, key=f"rag_ex_{i}", use_container_width=True):
            st.session_state["rag_question"] = q
            rag_repondre(q)
            st.rerun()

    st.session_state.setdefault("rag_question", RAG_EXEMPLES[0])
    question = st.text_input("Ta question", key="rag_question")
    if st.button("🔎 Chercher et répondre", type="primary", key="rag_chercher"):
        rag_repondre(question)
        st.rerun()

    res = st.session_state.get("rag")
    if res:
        st.divider()
        st.metric("Question", res["question"])
        st.markdown("**Documents candidats (top 3)**")
        st.dataframe(res["docs"], use_container_width=True, hide_index=True)
        with st.expander("Voir les documents tels qu'envoyés au modèle (masqués)"):
            for d in res["docs_masques"]:
                st.markdown(f"**{d['id']}** — score {d['score']:.4f}")
                st.code(d["texte"], language="text")
        st.markdown("**Contexte exact envoyé au modèle (payload)**")
        st.code(res["payload"], language="text")
        st.markdown("**Réponse renvoyée au client (restaurée)**")
        st.success(res["reponse"])
        with st.expander("Table de correspondance / provenance"):
            st.json({"table": res["table"], "origines": res["origines"]})
    else:
        st.info("Pose une question ou choisis un exemple, puis clique **Chercher et répondre**.")


# ===========================================================================
# 5. OUTILS MCP
# ===========================================================================
elif vue == VUES[4]:
    st.title("🔌 Outils MCP — le back-office simulé")
    st.caption("3 outils exposés via un serveur MCP stdio (FastMCP) : consulter_solde, changer_telephone, "
               "ouvrir_reclamation. Ils reçoivent les VRAIES valeurs ; la passerelle les masque avant de "
               "les rendre au modèle. Cette page les appelle directement, comme le ferait la passerelle.")

    st.dataframe(SCHEMA_OUTILS, use_container_width=True, hide_index=True)

    noms_clients = [f"{c['id']} · {c['nom']} · {c['cin']}" for c in CLIENTS]

    with st.form("form_solde"):
        st.markdown("**consulter_solde**")
        choix = st.selectbox("Client", noms_clients, key="solde_client")
        ok = st.form_submit_button("Appeler consulter_solde")
        if ok:
            c = CLIENTS[noms_clients.index(choix)]
            appeler_outil("consulter_solde", {"cin": c["cin"]})

    with st.form("form_tel"):
        st.markdown("**changer_telephone**")
        choix_t = st.selectbox("Client", noms_clients, key="tel_client")
        tel = st.text_input("Nouveau numéro", value="0699887766", key="tel_nouveau")
        ok = st.form_submit_button("Appeler changer_telephone")
        if ok:
            c = CLIENTS[noms_clients.index(choix_t)]
            appeler_outil("changer_telephone", {"cin": c["cin"], "nouveau_telephone": tel})

    with st.form("form_reclamation"):
        st.markdown("**ouvrir_reclamation**")
        choix_r = st.selectbox("Client", noms_clients, key="recl_client")
        sujet = st.text_input("Sujet", value="Carte avalée", key="recl_sujet")
        ok = st.form_submit_button("Appeler ouvrir_reclamation")
        if ok:
            c = CLIENTS[noms_clients.index(choix_r)]
            appeler_outil("ouvrir_reclamation", {"cin": c["cin"], "sujet": sujet})

    if st.button("🔄 Réinitialiser la banque simulée", key="mcp_reset_banque"):
        try:
            plateforme.outils.appeler("reinitialiser_banque", {})
            st.success("Banque réinitialisée (12 clients, téléphones d'origine, réclamations vidées).")
        except Exception as e:  # noqa: BLE001
            st.error(str(e))

    d = st.session_state.get("dernier_outil")
    if d:
        st.divider()
        st.markdown(f"#### Dernier appel : `{d.get('nom', '?')}`")
        if d.get("erreur"):
            st.error(d["erreur"])
        else:
            st.write("Arguments réels envoyés à l'outil :")
            st.json(d["arguments"])
            col1, col2 = st.columns(2)
            with col1:
                st.markdown("**Résultat brut (ce que reçoit l'outil / le back-office)**")
                st.code(d["brut"], language="json")
            with col2:
                st.markdown("**Résultat masqué (ce qui reviendrait au modèle)**")
                st.code(d["masque"], language="json")
            st.caption("La table ci-dessous n'existe que dans la session de démonstration de cet appel.")
            st.json(d["table"])


# ===========================================================================
# 6. SCÉNARIOS & SÉCURITÉ
# ===========================================================================
elif vue == VUES[5]:
    st.title("🧪 Scénarios & sécurité")

    st.markdown("### Rejouer un scénario (parmi les 100)")
    options = [f"{s['id']} · [{s['langue']}] · {s['message'][:80]}" for s in SCENARIOS]
    choix = st.selectbox("Scénario", options, key="scenario_choisi")
    sc = SCENARIOS[options.index(choix)]
    st.markdown(f"**Message** : `{sc['message']}`")
    att = sc["attendu"]
    st.markdown(f"**Attendu** : route `{att['route']}` · "
                + (f"outil `{att.get('outil')}` · arguments `{att.get('arguments')}`"
                   if att["route"] == "action" else f"document `{att.get('doc_id')}`")
                + f" · réponse contient `{att.get('reponse_contient')}`")

    col1, col2 = st.columns(2)
    if col1.button("▶️ Tester AVEC bouclier", key="sc_avec", use_container_width=True):
        executer_scenario(sc, "avec")
    if col2.button("▶️ Tester SANS bouclier", key="sc_sans", use_container_width=True):
        executer_scenario(sc, "sans")

    for mode in ("avec", "sans"):
        r = st.session_state["scenario"].get(f"{sc['id']}|{mode}")
        if not r:
            continue
        res = r["res"]
        st.markdown(f"#### Résultat — {'avec' if mode == 'avec' else 'sans'} bouclier")
        (st.success if r["succes"] else st.error)(
            "✅ Scénario réussi" if r["succes"] else "❌ Scénario en échec")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Route", "✅" if r["route_ok"] else "❌")
        c2.metric("Outil/source", "✅" if r["outil_ok"] else "❌")
        c3.metric("Arguments", "✅" if r["args_ok"] else "❌")
        c4.metric("Réponse", "✅" if r["reponse_ok"] else "❌")
        c5.metric("Payloads fuyants", r["fuites"])
        st.markdown(f"**Réponse finale** : {res.get('reponse')}")
        with st.expander("Payloads envoyés au modèle"):
            for i, p in enumerate(res.get("payloads", [])):
                st.markdown(f"**Payload {i + 1}**")
                st.code(p, language="text")
        with st.expander("Détails (route, outil, arguments, table)"):
            st.json({k: res.get(k) for k in ("route", "outil", "arguments_modele",
                                              "arguments_outil", "source", "table", "origines")})

    st.divider()
    st.markdown("### Vérifications de sécurité (les correctifs du 22/12)")
    st.caption("Fuite par document RAG, jeton forgé, coordonnées publiques, clé API.")
    if st.button("🛡️ Lancer les 4 vérifications", key="sec_run", type="primary"):
        st.session_state["securite"] = verifications_securite()
    if st.session_state.get("securite"):
        st.dataframe(st.session_state["securite"], use_container_width=True, hide_index=True)


# ===========================================================================
# 7. JOURNAL
# ===========================================================================
elif vue == VUES[6]:
    st.title("📜 Journal de traçabilité")
    st.caption("Chaque étape est un événement JSON dans `runs/journal.jsonl` : entrée masquée, routage, "
               "RAG, décision, appel d'outil, réponse, sortie. Le journal ne contient jamais les vraies valeurs.")
    evts = plateforme.journal.derniers(300)
    if not evts:
        st.info("Aucun événement pour l'instant. Pose une question dans la vue 💬 Agent.")
    else:
        types = sorted({e.get("evenement", "?") for e in evts})
        choix_types = st.multiselect("Filtrer par type d'événement", types, default=types, key="journal_types")
        filtres = [e for e in evts if e.get("evenement") in choix_types]
        st.write(f"{len(filtres)} événements affichés (sur {len(evts)} ; les plus récents d'abord).")
        for e in reversed(filtres):
            titre = (f"{e.get('ts', '')} — {e.get('evenement', '?')} — session {e.get('session', '?')} "
                     f"· tour {e.get('tour', '?')}")
            with st.expander(titre):
                st.json(e)
        if st.button("🗑️ Vider le journal", key="journal_vider"):
            plateforme.journal.vider()
            st.rerun()


# ===========================================================================
# 8. ÉVALUATION
# ===========================================================================
elif vue == VUES[7]:
    st.title("📊 Évaluation")
    ev = charger_json(str(RACINE / "docs" / "eval_plateforme.json"))
    if not ev:
        st.info("Pas encore de résultats. Lance : `python tests/eval_plateforme.py --ner`")
    else:
        av = ev["scenarios"]["avec_bouclier"]
        sans = ev["scenarios"]["sans_bouclier"]
        rag = ev["rag"]
        st.caption(f"Mesure du {ev['date']} — modèle : {ev['modele']} — couche 3 : "
                   f"{'XLM-R activée' if ev.get('couche3_ner') else 'non'} — {ev['nb_scenarios']} scénarios, "
                   f"{ev['nb_questions_rag']} questions RAG.")
        c = st.columns(6)
        c[0].metric("Réussite avec bouclier", f"{av['taux_reussite']:.0%}", f"{av['succes']}/{av['n']}")
        c[1].metric("Réussite sans bouclier", f"{sans['taux_reussite']:.0%}", f"{sans['succes']}/{sans['n']}")
        c[2].metric("Fuites (payloads) avec", av["fuites_payloads"], f"{sans['fuites_payloads']} sans", delta_color="inverse")
        c[3].metric("Durée moyenne avec NER", f"{av['duree_moyenne_ms']:.0f} ms", f"p95 {av['duree_p95_ms']:.0f} ms")
        c[4].metric("RAG hit@1", f"{rag['hit@1_taux']:.0%}")
        c[5].metric("RAG fidélité", f"{rag['fidelite_taux']:.0%}")

        with st.expander("Rapport complet de la plateforme (markdown)"):
            st.markdown((RACINE / "docs" / "eval_plateforme.md").read_text(encoding="utf-8"))

        ev_sans = charger_json(str(RACINE / "docs" / "eval_plateforme_sans_ner.json"))
        if ev_sans:
            s2 = ev_sans["scenarios"]["avec_bouclier"]
            st.caption(f"Variante sans NER : réussite {s2['taux_reussite']:.0%} · fuites {s2['fuites_payloads']} · "
                       f"durée moyenne {s2['duree_moyenne_ms']:.1f} ms (p95 {s2['duree_p95_ms']:.1f} ms).")

        st.markdown("### Bouclier seul — mesures historiques v3.2 (avant fusion avec v3.5)")
        lignes = []
        for label, fichier in [
            ("Généré, 50 msgs (71 données)", "eval_bouclier_v3_2_genere.json"),
            ("Manuel, 62 msgs (86 données)", "eval_bouclier_v3_2_manuel.json"),
            ("Noms inconnus, 45 msgs (85 données)", "eval_bouclier_noms_inconnus_v3_2.json"),
        ]:
            d = charger_json(str(RACINE / "docs" / fichier))
            if not d:
                continue
            b = d["bouclier"]
            nom = b["par_type"].get("NOM", {})
            lignes.append({
                "Jeu": label,
                "Rappel strict": f"{b['rappel_strict']:.1%}",
                "Masquage": f"{b['rappel_masquage']:.1%}",
                "Précision": f"{b['precision']:.1%}",
                "Fuites": b["fuites"],
                "FA": b["faux_positifs_piege"] + b["faux_positifs_autre"],
                "Noms (bon type)": f"{nom.get('bon_type', 0)}/{nom.get('attendu', 0)}",
            })
        if lignes:
            st.dataframe(lignes, use_container_width=True, hide_index=True)
        st.caption("Détail : docs/CORRECTIONS_2026-12-22.md · journal : docs/journal_evaluation.md")


# ===========================================================================
# 9. À PROPOS
# ===========================================================================
else:
    st.title("ℹ️ À propos de HIDEme")
    st.markdown("""
**HIDEme** est un assistant client bancaire multi-agents dont le bouclier remplace les données
personnelles par des jetons typés (`[NOM_1]`, `[CIN_1]`, `[TEL_1]`) avant chaque appel au modèle.

- **Bouclier — 3 couches** : règles (CIN, téléphone, RIB, IBAN, carte, CNSS, e-mail, date),
  listes (prénoms, noms, villes, quartiers, adresses), NER local (XLM-R, noms inconnus).
- **Orchestrateur LangGraph** : route vers l'agent **FAQ** (RAG sur 20 documents) ou l'agent
  **actions** (3 outils MCP : `consulter_solde`, `changer_telephone`, `ouvrir_reclamation`).
- **Passerelle d'outils** : restaure les arguments avant l'appel, masque le résultat avant de le
  rendre au modèle. **Provenance** : les données d'un autre client trouvées dans un document RAG
  ne sont jamais restaurées (`[donnée masquée]`).
- **Journal** JSONL de chaque étape, sans valeurs réelles.

Par défaut, le modèle de langage est un **MockLLM déterministe** (hors ligne, sans clé d'API) :
il ne voit que le texte fourni et raisonne sur les jetons entre crochets. Pour utiliser un vrai
modèle compatible OpenAI : `HIDEME_LLM=openai`, `HIDEME_LLM_BASE_URL`, `HIDEME_LLM_API_KEY`,
`HIDEME_LLM_MODELE`.

**Documentation** : `docs/GUIDE_HIDEME.md` (guide complet), `docs/CORRECTIONS_2026-12-22.md`
(audit et correctifs), `docs/explication_complete.md` (l'explication pédagogique),
`docs/eval_plateforme.md` (résultats).

**API** : `uvicorn hideme.api:app --port 8000` (bouclier) et
`uvicorn hideme.plateforme.api_plateforme:app --port 8001` (plateforme).
""")
    st.markdown("### Les 9 vues de cette console")
    st.markdown("\n".join(f"- {v}" for v in VUES))
