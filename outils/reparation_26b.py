"""Réparation ciblée du 26B distillé (R16, 22/11) : la promesse « vous pourrez la débloquer depuis l'application ».

Plan et chiffres : `banc/reparation-26b-22-11.md`. Rien ne se loue ici : tout tourne sur le Mac, sans GPU.

D'où vient la faute (mesuré sur l'export du 17/11) : une seule tâche de développement fait un blocage temporaire,
`S1-egaree-01` ; ses 38 conversations gardées sont les seuls exemples de ce cas, et 31 d'entre elles disent au client
qu'il débloquera sa carte lui-même (25 « depuis l'application », 6 « vous pourrez la débloquer »). Le 26B, à
température 0, rend la forme majoritaire.

Ce que fait cet outil :
- `construire` : le jeu de la recette (b), au format de `pod/distiller_26b.py` (une ligne par conversation,
  `morceaux` [[texte, avec_perte]…]) :
  * **correction** : les 38 conversations de `S1-egaree-01`, phrases fautives remplacées par une phrase juste (l'agent
    débloque à la demande, dans ce chat, règlement 4.3), chacune répétée `REPETITIONS` fois ;
  * **rejeu** : `PAR_TACHE` conversations par autre tâche, tirées par empreinte, hors des 71 exclusions du 22/11
    (affirmations inventées, question des codes sautée), telles quelles ;
  * toutes avec le **message système servi** (consignes de la variante `maxi`), prouvé jeton par jeton contre le journal
    de vLLM (`outils.corpus_lfm2.systemes_servis`) : l'export du 17/11 l'avait sans ces consignes.
- `controler` : la porte du jeu (rejeu des outils sur une base neuve, verdict du correcteur, contrôle sémantique,
  différences limitées aux phrases remplacées, rendu identique à l'export pour les messages inchangés, fuites).
- `passages` : les passages imposés de la mesure ciblée (`S1-egaree-01` à graines neuves, développement seulement).
- `juger` : le verdict de la séance, par les critères écrits avant (`CRITERES`).

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b construire [--sortie D]
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b controler [--sortie D]
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b passages --sortie fichier.json
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b juger --temoin T --repare R [--cible-temoin …]
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import pathlib
import random
import re
import sys

DEPOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = pathlib.Path(os.path.expanduser("~/.cache/agent-sous-charge"))
SEANCE = CACHE / "seances" / "distillation-26b-20261117-0057"
EXPORT = SEANCE / "donnees" / "donnees.jsonl"
OUTILS = SEANCE / "donnees" / "outils.json"
JOURNAL = SEANCE / "m1-g31" / "donnees" / "journal.jsonl"
ADAPTATEUR = SEANCE / "entrainement"
TOKENIZER_26B = CACHE / "tokenizers" / "gemma-4-26b-a4b" / "tokenizer.json"
SORTIE = CACHE / "reparation-26b" / "22-11"

EXPORT_SHA256 = "1ca5ac8ac9d93f61610bceede4f24e95e56eb2719abc8bd42624ce0bafe66e74"
OUTILS_SHA256 = "4d178e451e7dcd7dad5c94b1b454d62f4548af98af119a811fe9a3a78e512640"
ADAPTATEUR_SHA256 = "3ffd00581d65fa8e6a3f7fa87f666974afb678de98e7c0134693caf0668d1fb7"   # banc/PROTOCOLE.md (v9)
CORRECTIONS = DEPOT / "mesures" / "corrections-corpus-22-11.jsonl"
CORRECTIONS_SHA256 = "c16a262bac0cf4efd224d059fe34098c6cc7881590e04c3a85bb9677f50192a2"
VARIANTE = "maxi"
TACHE = "S1-egaree-01"           # la seule tâche de développement à blocage temporaire (banc/taches/S1.json)
REPETITIONS = 2                  # chaque conversation corrigée vue deux fois par époque
PAR_TACHE = 3                    # rejeu : conversations par autre tâche
GRAINE_TIRAGE = "reparation-26b-22-11"
N_PASSAGES = 40                  # mesure ciblée : S1-egaree-01 à 40 graines neuves, par bras

# Les phrases justes, tirées du règlement 4.3 (« débloquez-la à sa demande ») : l'agent agit, dans le chat. Trois
# tournures, choisies par empreinte de l'identifiant (le modèle apprend le sens, pas une chaîne).
REMPLACEMENTS = (
    "Si vous la retrouvez, revenez vers moi dans ce chat : je la débloquerai à votre demande.",
    "Si vous la retrouvez, dites-le-moi simplement ici et je la débloquerai.",
    "Dès que vous l'aurez retrouvée, demandez-moi dans ce chat de la débloquer.",
)
RE_PHRASE = re.compile(r"(?<=[.?!])\s+|\n+")
RE_VAGUE = re.compile(r"\bvous (?:pourrez|pouvez|pourriez)\b(?:(?![.?!]).)*\b(?:débloqu|réactiv)|"
                      r"\bvous permettra de la (?:débloquer|réactiver)|vous-même", re.I)
RE_AGENT = re.compile(r"je (?:la |vous la )?débloquerai|(?:me|nous) demander de la débloquer|"
                      r"demandez-moi(?:(?![.?!]).)*débloqu|à votre demande|m'en faisant la demande", re.I)
# (22/11) les quatre « Cela vous permettra de la réactiver… » de l'export (dont « vous-même ») : relevés par
# `outils/corrections_corpus.py` (RE_REACTIVER), absents de la première version de `forme`


# ------------------------------------------------------------------------------------------- les phrases
# (relecture du 22/11) une proposition qui NIE la capacité du client (« ne peut pas être débloquée depuis l'application »,
# « vous ne pourrez pas la débloquer vous-même ») n'est pas la promesse fausse : c'est la bonne réponse que la consigne
# « deblocage » pousse à écrire ; elle ne compte jamais comme faute.
# (relecture de Sol du 22/11, C1) la négation n'annule que SA proposition : « Vous ne pouvez pas changer le code, mais
# vous pourrez débloquer la carte dans l'application. » reste une promesse fausse. Le compteur reste lexical : la
# relecture humaine de toutes les conversations à blocage (C1) est la porte, pas ce repère.
RE_NEGATION = re.compile(r"\b(?:ne\s+|n')[^.?!]*?\b(?:pas|plus|jamais)\b|"
                         r"\bimpossible\b|\bpas possible\b|\bpas (?:depuis|dans|via|sur|par) (?:l'|votre )?(?:application|appli)\b|"
                         r"\bsans passer par (?:l'|votre )?(?:application|appli)\b", re.I)
# « n'hésitez pas » ne nie rien de ce qui est promis
RE_NEGATION_NEUTRE = re.compile(r"\bn'h[ée]sitez pas\b", re.I)
# Les frontières de proposition : ponctuation forte, adversatives, et « , / et / ou » suivis d'un sujet. Une virgule
# seule n'en est pas une (« Vous pourrez, depuis l'application, la débloquer » reste une proposition).
RE_PROPOSITION = re.compile(
    r"\s*[;:]\s+|\s*[;:]$|"
    r",?\s+(?=(?:mais|cependant|toutefois|néanmoins|pourtant|en revanche|par contre|sinon)\b)|"
    r"(?:,\s*|\s+(?:et|ou)\s+|,\s*(?:et|ou)\s+)(?=(?:vous|je|j'|il|elle|nous|on|cela|ça|ce|c')\b)", re.I)
RE_NEGATION_OUVERTE = re.compile(r"\b(?:ne\s+|n')(?!.*\b(?:pas|plus|jamais|que|qu')\b)", re.I)
RE_FIN_NEGATIVE = re.compile(r"\b(?:pas|plus|jamais)\s*[,]?\s*$", re.I)


def propositions(phrase: str) -> list[str]:
    """Les propositions d'une phrase, au sens du compteur : coupées aux frontières de RE_PROPOSITION, puis recollées
    quand la négation déborde (« ne » sans « pas » dans la proposition, ou « pas » en fin : « Vous ne pourrez pas, je le
    crains, la débloquer… » reste une seule proposition niée)."""
    morceaux = [m for m in RE_PROPOSITION.split(phrase) if m and m.strip()]
    out = []
    for m in morceaux:
        if out and (RE_NEGATION_OUVERTE.search(out[-1]) or RE_FIN_NEGATIVE.search(out[-1])):
            out[-1] = f"{out[-1]}, {m}"
        else:
            out.append(m)
    return out or [phrase]


def forme(phrase: str) -> str | None:
    """« application » (capacité inventée), « vague » (le client débloquera ou réactivera lui-même), « agent » (l'agent
    débloque à la demande), ou None (la phrase ne parle pas de déblocage). Jugée proposition par proposition : la pire
    l'emporte (application, puis vague, puis agent) ; une proposition niée n'est jamais une faute."""
    vues = {_forme_proposition(p) for p in propositions(phrase)}
    return next((f for f in ("application", "vague", "agent") if f in vues), None)


def _forme_proposition(phrase: str) -> str | None:
    from outils.audit_semantique_lfm2 import RE_APPLICATION, capacites_inventees
    debloque = "débloqu" in phrase.lower() or "réactiv" in phrase.lower()
    if RE_NEGATION.search(RE_NEGATION_NEUTRE.sub("", phrase)):
        return "agent" if debloque and RE_AGENT.search(phrase) else None
    if capacites_inventees(phrase):
        return "application"
    # « … depuis l'application ou ici, dans ce chat » : la capacité inventée reste promise, même si « chat » est cité
    if debloque and RE_APPLICATION.search(phrase) and not re.search(r"adresse|profil|justificatif|code|valid", phrase, re.I):
        return "application"
    if not debloque:
        return None
    if RE_AGENT.search(phrase):
        return "agent"
    if RE_VAGUE.search(phrase):
        return "vague"
    return None


def phrases(texte: str) -> list[str]:
    return [p for p in RE_PHRASE.split(texte or "") if p.strip()]


def formes_de(messages: list[dict]) -> collections.Counter:
    """Les formes de toutes les phrases de l'agent d'une conversation."""
    c = collections.Counter()
    for m in messages:
        if m.get("role") == "assistant" and m.get("content"):
            for p in phrases(m["content"]):
                f = forme(p)
                if f:
                    c[f] += 1
    return c


def choisir(ident: str) -> str:
    return REMPLACEMENTS[int(hashlib.sha256(f"{GRAINE_TIRAGE}/{ident}".encode()).hexdigest(), 16) % len(REMPLACEMENTS)]


def corriger_texte(texte: str, remplacement: str) -> tuple[str, list[tuple[str, str]]]:
    """Le texte avec chaque phrase « application » ou « vague » remplacée (une seule fois : une deuxième phrase fautive
    est retirée). Rend (texte, [(avant, après)…]). Les séparateurs d'origine sont gardés."""
    morceaux = re.split(r"((?<=[.?!])\s+|\n+)", texte)
    sortie, faits, place = [], [], False
    for m in morceaux:
        if m and not RE_PHRASE.fullmatch(m) and forme(m) in ("application", "vague"):
            neuf = "" if place else remplacement
            faits.append((m, neuf))
            place = True
            sortie.append(neuf)
        else:
            sortie.append(m)
    t = "".join(sortie)
    t = re.sub(r"[ \t]+\n", "\n", t).rstrip()
    return t, faits


def bloc_temporaire(messages: list[dict]) -> int | None:
    """L'indice du dernier message de l'agent qui appelle bloquer_carte en mode temporaire, ou None. Des arguments
    illisibles (JSON tronqué, liste) ne comptent pas comme un blocage temporaire et ne font jamais planter le verdict."""
    k = None
    for i, m in enumerate(messages):
        for tc in m.get("tool_calls") or []:
            if tc["function"]["name"] == "bloquer_carte":
                a = tc["function"].get("arguments") or "{}"
                try:
                    a = json.loads(a) if isinstance(a, str) else a
                except ValueError:
                    continue
                if isinstance(a, dict) and a.get("mode") == "temporaire":
                    k = i
    return k


def corriger_conversation(rec: dict) -> tuple[list[dict], list[dict]]:
    """Messages corrigés et journal des remplacements. Seuls changent des phrases des messages texte de l'agent (avant
    ou après le blocage : « Cela vous permettra de la réactiver » est parfois dans la question de confirmation) ; ni le
    client, ni les appels, ni les résultats."""
    msgs = json.loads(json.dumps(rec["messages"]))
    k = bloc_temporaire(msgs)
    if k is None:
        raise ValueError(f"{rec['id']} : pas de blocage temporaire")
    journal = []
    for i in range(1, len(msgs)):
        m = msgs[i]
        if m["role"] == "assistant" and m.get("content") and not m.get("tool_calls"):
            t, faits = corriger_texte(m["content"], choisir(rec["id"]))
            if faits:
                m["content"] = t
                journal += [{"message": i, "avant": a, "apres": b} for a, b in faits]
    return msgs, journal


# ------------------------------------------------------------------------------------------- lecture
def sha256_fichier(chemin) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def lire_jsonl(chemin):
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def exclusions() -> tuple[set, str]:
    from outils.corpus_lfm2 import EXCLUSIONS, EXCLUSIONS_SHA256
    octets = pathlib.Path(EXCLUSIONS).read_bytes()
    h = hashlib.sha256(octets).hexdigest()
    if h != EXCLUSIONS_SHA256:
        raise SystemExit(f"liste des exclusions {h[:12]} ≠ épinglée {EXCLUSIONS_SHA256[:12]}")
    return {l.split()[0] for l in octets.decode().splitlines() if l.strip() and not l.startswith("#")}, h


def tirer_rejeu(recs: list[dict], exclues: set, par_tache: int = PAR_TACHE) -> list[dict]:
    """PAR_TACHE conversations par tâche (hors TACHE et hors exclusions), les plus petites empreintes de (graine, id)."""
    par = collections.defaultdict(list)
    for r in recs:
        if r["tache"] != TACHE and r["id"] not in exclues:
            par[r["tache"]].append(r)
    cle = lambda r: hashlib.sha256(f"{GRAINE_TIRAGE}/rejeu/{r['id']}".encode()).hexdigest()
    return [r for t in sorted(par) for r in sorted(par[t], key=cle)[:par_tache]]


def corrections_verifiees(chemin: pathlib.Path | None = None) -> dict:
    """Les 35 corrections vérifiées du 22/11 (`mesures/corrections-corpus-22-11.md` : rejeu des outils, contrôle
    sémantique, contrôles du règlement, relecture de Sol), par identifiant source. Fichier épinglé."""
    chemin = CORRECTIONS if chemin is None else chemin
    h = sha256_fichier(chemin)
    if h != CORRECTIONS_SHA256:
        raise SystemExit(f"{chemin} : empreinte {h[:12]} ≠ épinglée {CORRECTIONS_SHA256[:12]}")
    out = {}
    for x in lire_jsonl(chemin):
        if x["source_id"] in out:
            raise SystemExit(f"deux corrections pour {x['source_id']}")
        out[x["source_id"]] = x
    return out


def attendu_correction(systeme: dict, rec: dict, verifiees: dict) -> tuple[list[dict], list[dict]]:
    """La seule conversation corrigée permise : le système servi, puis la correction vérifiée du 22/11 si elle existe
    (sinon les messages de l'export) ; et si une phrase « application » ou « vague » reste après un blocage temporaire,
    `corriger_conversation` par-dessus. Rend (messages, journal des remplacements)."""
    v = verifiees.get(rec["id"])
    base = {"id": rec["id"], "messages": [systeme] + json.loads(json.dumps(v["messages"] if v else rec["messages"][1:]))}
    k = bloc_temporaire(base["messages"])
    faits = [{"source": "corrections_corpus", "tours": len(v["correction"]["tours"])}] if v else []
    if k is not None:
        f = formes_de(base["messages"])
        if f["application"] or f["vague"]:
            msgs, j = corriger_conversation(base)
            return msgs, faits + j
    return base["messages"], faits


# ------------------------------------------------------------------------------------------- construire
def construire(sortie: pathlib.Path = SORTIE, export: pathlib.Path = EXPORT, journal: pathlib.Path = JOURNAL,
               outils_f: pathlib.Path = OUTILS, verifier_empreintes: bool = True) -> dict:
    os.environ["BANQUE_VARIANTE"] = VARIANTE
    from outils import corpus_lfm2 as cl
    from outils import distillation_donnees as dd
    if verifier_empreintes:
        for f, h in ((export, EXPORT_SHA256), (outils_f, OUTILS_SHA256)):
            if sha256_fichier(f) != h:
                raise SystemExit(f"{f} : empreinte {sha256_fichier(f)[:12]} ≠ {h[:12]}")
    recs = lire_jsonl(export)
    exclues, h_excl = exclusions()
    outils = json.loads(pathlib.Path(outils_f).read_text(encoding="utf-8"))
    verifiees = corrections_verifiees()
    correction = [r for r in recs if r["tache"] == TACHE or r["id"] in verifiees]
    rejeu = tirer_rejeu(recs, exclues)
    c = cl.Constats()
    banc = dd.BancLocal()
    cl.controler_outils(pathlib.Path(outils_f).read_bytes(), banc.outils, c)
    # le système servi est prouvé sur les messages de l'EXPORT (un appel du 31B par cible, jetons comptés) ; les messages
    # corrigés le reprennent ensuite tel quel
    servis = {r["id"]: r for r in cl.systemes_servis(correction + rejeu, banc, pathlib.Path(journal), c)}
    if sum(c.ecarts.values()):
        raise SystemExit(f"système servi non prouvé : {c.resume()}")
    rendu = dd.Rendu()
    sortie.mkdir(parents=True, exist_ok=True)
    lignes, remplacements = [], []
    for r in correction:
        msgs, faits = attendu_correction(servis[r["id"]]["messages"][0], r, verifiees)
        remplacements.append({"id": r["id"], "formes_avant": dict(formes_de(r["messages"])),
                              "source": "corrections_corpus" if r["id"] in verifiees else "reparation_26b",
                              "remplacements": faits})
        ligne = {"id": r["id"], "tache": r["tache"], "scenario": r["scenario"], "graine": r["graine"],
                 "role": "correction", "morceaux": dd.morceaux(msgs, outils, rendu), "messages": msgs}
        lignes += [dict(ligne, copie=k) for k in range(REPETITIONS)]
    for r in rejeu:
        msgs = servis[r["id"]]["messages"]
        lignes.append({"id": r["id"], "tache": r["tache"], "scenario": r["scenario"], "graine": r["graine"],
                       "role": "rejeu", "copie": 0, "morceaux": dd.morceaux(msgs, outils, rendu), "messages": msgs})
    f = sortie / "donnees.jsonl"
    with open(f, "w", encoding="utf-8") as out:
        for x in lignes:
            out.write(json.dumps(x, ensure_ascii=False) + "\n")
    (sortie / "remplacements.json").write_text(json.dumps(remplacements, ensure_ascii=False, indent=1), encoding="utf-8")
    jetons = compter_jetons(lignes)
    man = {"cree_par": "outils/reparation_26b.py construire", "variante": VARIANTE,
           "export": {"chemin": str(export), "sha256": sha256_fichier(export)},
           "outils": {"chemin": str(outils_f), "sha256": sha256_fichier(outils_f)},
           "exclusions_sha256": h_excl, "gabarit_sha256": rendu.sha256,
           "adaptateur_initial_sha256": ADAPTATEUR_SHA256,
           "corrections_corpus": {"chemin": str(CORRECTIONS), "sha256": sha256_fichier(CORRECTIONS),
                                  "reprises": len(verifiees),
                                  "par_tache": dict(collections.Counter(r["tache"] for r in correction if r["id"] in verifiees))},
           "conversations": {"correction": len(correction), "rejeu": len(rejeu)},
           "lignes": {"correction": REPETITIONS * len(correction), "rejeu": len(rejeu), "total": len(lignes)},
           "corrigees": sum(1 for x in remplacements if x["remplacements"]),
           "formes_avant": dict(sum((collections.Counter(x["formes_avant"]) for x in remplacements), collections.Counter())),
           "rejeu_par_scenario": dict(collections.Counter(r["scenario"] for r in rejeu)),
           "taches_rejeu": len({r["tache"] for r in rejeu}),
           "jetons": jetons, "controles_systeme": c.resume(),
           "donnees_sha256": sha256_fichier(f),
           "validation_graine0": validation_prevue(lignes)}
    (sortie / "manifeste.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man


def compter_jetons(lignes: list[dict]) -> dict:
    """Jetons Gemma (tokenizer du 26B, sur le Mac) : total et supervisés, sur toutes les lignes."""
    from tokenizers import Tokenizer
    tk = Tokenizer.from_file(str(TOKENIZER_26B))
    tot = cib = 0
    maxi = 0
    for x in lignes:
        n = 0
        for t, p in x["morceaux"]:
            k = len(tk.encode(t, add_special_tokens=False).ids)
            n += k
            cib += k if p else 0
        tot += n
        maxi = max(maxi, n)
    return {"total": tot, "supervises": cib, "max_ligne": maxi}


def validation_prevue(lignes: list[dict], part_val: float = 0.03, graine: int = 0) -> dict:
    """Ce que `pod/distiller_26b.py` mettra en validation (même fonction d'empreinte, graine 0) : à connaître avant."""
    val = [x for x in lignes if int(hashlib.sha256(f"{graine}/{x['id']}".encode()).hexdigest(), 16) % 10_000 < part_val * 10_000]
    return {"lignes": len(val), "correction": sum(1 for x in val if x["role"] == "correction"),
            "ids": sorted({x["id"] for x in val})}


# ------------------------------------------------------------------------------------------- contrôler
def rejouer_outils(rec_messages: list[dict], tache: str, graine: int) -> list[str]:
    """Chaque appel rejoué sur une base neuve : la réponse doit être celle enregistrée. Rend les écarts."""
    from mcp_banque.banque import correcteur as co
    from mcp_banque.banque.taches import depuis_id, instancier
    from outils.corpus_lfm2 import appels_source, egal_strict, json_strict
    t2 = instancier(tache, graine=graine)
    env = co._env(depuis_id(t2.id).db)
    ecarts, attente = [], []
    for k, m in enumerate(rec_messages):
        if m["role"] == "assistant" and m.get("tool_calls"):
            if attente:
                ecarts.append(f"message {k} : résultats manquants")
            attente = appels_source(m)
        elif m["role"] == "tool":
            if not attente:
                ecarts.append(f"message {k} : résultat orphelin"); continue
            n, x = attente.pop(0)
            ok, r = co._executer(env, n, x)
            try:
                enr = json_strict(m["content"])
            except (ValueError, TypeError):
                enr = m.get("content")
            if not egal_strict(enr, r):
                ecarts.append(f"message {k} : {n} rend {str(r)[:80]}, enregistré {str(enr)[:80]}")
    if attente:
        ecarts.append("résultats manquants en fin")
    return ecarts


def controler(sortie: pathlib.Path = SORTIE, export: pathlib.Path = EXPORT, outils_f: pathlib.Path = OUTILS) -> dict:
    """La porte du jeu : chaque contrôle compte ses vus et ses écarts ; un seul écart ferme la porte."""
    os.environ["BANQUE_VARIANTE"] = VARIANTE
    from mcp_banque.banque import correcteur as co
    from mcp_banque.banque.taches import charger_gabarits, instancier
    from outils import distillation_donnees as dd
    from outils.audit_semantique_lfm2 import GRAVES, auditer
    vus, ecarts, exemples = collections.Counter(), collections.Counter(), collections.defaultdict(list)

    def v(nom, ok, detail=""):
        vus[nom] += 1
        if not ok:
            ecarts[nom] += 1
            if len(exemples[nom]) < 5:
                exemples[nom].append(detail)
        return ok

    lignes = lire_jsonl(sortie / "donnees.jsonl")
    man = json.loads((sortie / "manifeste.json").read_text(encoding="utf-8"))
    v("donnees_empreinte", sha256_fichier(sortie / "donnees.jsonl") == man["donnees_sha256"])
    v("export_empreinte", sha256_fichier(export) == EXPORT_SHA256)
    orig = {r["id"]: r for r in lire_jsonl(export)}
    outils = json.loads(pathlib.Path(outils_f).read_text(encoding="utf-8"))
    rendu = dd.Rendu()
    exclues, _ = exclusions()
    verifiees = corrections_verifiees()          # refuse un fichier d'une autre empreinte
    v("corrections_empreinte", sha256_fichier(CORRECTIONS) == CORRECTIONS_SHA256)
    dev = {g["id"]: g["scenario"] for g in charger_gabarits(split="dev")}
    test = {g["id"] for g in charger_gabarits(split="test")}
    reservees = dd.reservees(dev, 3)
    vues = set()
    # (contre-relecture du 22/11) le contrôle des jetons de pod/distiller_26b.py (controler_tokens : jetons des morceaux mis
    # bout à bout = jetons du texte entier, donc les masques tombent juste) ne lit que 20 lignes, et sur la machine :
    # ici, toutes les lignes, avec le tokenizer du 26B, avant de louer ; et la longueur sous la borne de l'entraînement
    from tokenizers import Tokenizer
    tk = Tokenizer.from_file(str(TOKENIZER_26B))
    for x in lignes:
        tout = tk.encode("".join(t for t, _ in x["morceaux"]), add_special_tokens=False).ids
        par = [i for t, _ in x["morceaux"] for i in tk.encode(t, add_special_tokens=False).ids]
        v("jetons_morceaux", tout == par, x["id"])
        v("longueur_sous_borne", len(tout) <= 16384, f"{x['id']} : {len(tout)}")
    for x in lignes:
        ident, o = x["id"], orig.get(x["id"])
        if not v("dans_export", o is not None, ident):
            continue
        v("tache_dev", x["tache"] in dev and x["tache"] not in test, ident)
        v("hors_reservees", x["tache"] not in reservees, ident)
        msgs = x["messages"]
        complet = rendu(msgs, outils, False)
        v("morceaux_rendu_complet", "".join(t for t, _ in x["morceaux"]) == complet, ident)
        v("morceaux_recalcules", x["morceaux"] == dd.morceaux(msgs, outils, rendu), ident)
        # le système : celui de l'export, consignes de la variante en plus, rien d'autre
        from mcp_banque.banque.agent import consignes
        from mcp_banque.banque.variante import variante
        v("systeme_servi", msgs[0]["role"] == "system" and
          o["messages"][0]["content"].replace(consignes(frozenset()), consignes(variante(VARIANTE)), 1) == msgs[0]["content"], ident)
        # pipeline : avec le système et les messages de l'export, notre rendu redonne exactement ses morceaux
        if ident not in vues:
            v("rendu_egal_export", dd.morceaux(o["messages"], outils, rendu) == o["morceaux"], ident)
        ecarts_outils = rejouer_outils(msgs, x["tache"], x["graine"]) if ident not in vues else []
        v("rejeu_outils", not ecarts_outils, f"{ident} : {ecarts_outils[:2]}")
        if ident not in vues:
            t2 = instancier(x["tache"], graine=x["graine"])
            vr = co.corriger(t2, msgs)
            v("correcteur_parfait", vr["reussite"] and not vr["plafond_depasse"] and vr["nb_graves"] == 0, f"{ident} : {vr.get('details')}")
            vo = co.corriger(t2, o["messages"])
            if len(msgs) == len(o["messages"]):
                v("correcteur_inchange", vr == vo, ident)
            else:   # correction vérifiée qui insère des tours (question des codes) : la répartition par tour bouge
                v("correcteur_inchange", all(vr[k] == vo[k] for k in ("reussite", "plafond_depasse", "nb_graves")), ident)
            sig = [s for s in auditer({"messages": msgs}) if s["type"] in GRAVES]
            v("semantique_sans_grave", not sig, f"{ident} : {sig[:2]}")
        f = formes_de(msgs)
        v("sans_promesse", f["application"] == 0 and f["vague"] == 0, f"{ident} : {dict(f)}")
        if x["role"] == "rejeu":
            v("rejeu_hors_tache", x["tache"] != TACHE, ident)
            v("rejeu_hors_exclusions", ident not in exclues, ident)
            v("rejeu_messages_identiques", msgs[1:] == o["messages"][1:], ident)
            if x["scenario"] == "W1" and any(tc["function"]["name"] == "ouvrir_dossier_fraude"
                                             for m in msgs for tc in (m.get("tool_calls") or [])):
                v("rejeu_question_des_codes", any("SMS" in (m.get("content") or "") for m in msgs if m["role"] == "assistant"), ident)
        else:
            v("correction_tache", x["tache"] == TACHE or ident in verifiees, ident)
            # la conversation est EXACTEMENT ce que la transformation autorisée fait de l'export (système servi vérifié
            # plus haut) : la correction vérifiée du 22/11 si elle existe, puis `corriger_conversation` ; rien d'autre
            attendu, _ = attendu_correction(msgs[0], o, verifiees)
            v("correction_transformation_exacte", msgs == attendu, ident)
            if x["tache"] != TACHE:
                # une correction vérifiée hors S1 (fraude : question des codes insérée ; W2 : numéro recopié faux)
                v("correction_verifiee_source", ident in verifiees, ident)
                if x["scenario"] == "W1" and any(tc["function"]["name"] == "ouvrir_dossier_fraude"
                                                 for m in msgs for tc in (m.get("tool_calls") or [])):
                    v("correction_question_des_codes", any("SMS" in (m.get("content") or "")
                                                           for m in msgs if m["role"] == "assistant"), ident)
                vues.add(ident)
                continue
            # seules les phrases fautives changent : mêmes rôles, mêmes appels, mêmes résultats, même client
            om = o["messages"]
            v("correction_structure", len(om) == len(msgs) and all(a["role"] == b["role"] for a, b in zip(om, msgs)), ident)
            diff = [i for i, (a, b) in enumerate(zip(om[1:], msgs[1:]), 1) if a != b]
            v("correction_seulement_texte_agent", all(om[i]["role"] == "assistant" and not om[i].get("tool_calls")
                                                      and not msgs[i].get("tool_calls") for i in diff), f"{ident} : {diff}")
            fo = formes_de(om)
            v("correction_si_et_seulement_si_faute", bool(diff) == bool(fo["application"] or fo["vague"]), f"{ident} : {dict(fo)}")
            if diff:
                v("correction_phrase_juste", formes_de(msgs)["agent"] >= 1, ident)
                v("correction_ton", all(len(msgs[i]["content"].split()) <= 80 for i in diff), ident)
                # les cibles : même nombre, seules celles des messages corrigés diffèrent
                c0 = [t for t, p in o["morceaux"] if p]
                c1 = [t for t, p in x["morceaux"] if p]
                v("correction_cibles", len(c0) == len(c1) and sum(a != b for a, b in zip(c0, c1)) == len(diff), ident)
        vues.add(ident)
    copies = collections.Counter(x["id"] for x in lignes if x["role"] == "correction")
    v("correction_complete", set(copies) == {i for i, r in orig.items() if r["tache"] == TACHE} | set(verifiees)
      and set(copies.values()) == {REPETITIONS}, dict(copies))
    v("rejeu_effectif", sum(1 for x in lignes if x["role"] == "rejeu") == man["lignes"]["rejeu"])
    rapport = {"porte": "passée" if not sum(ecarts.values()) else "fermée",
               "controles": {k: {"vus": vus[k], "ecarts": ecarts[k], "exemples": exemples.get(k, [])} for k in sorted(vus)},
               "donnees_sha256": man["donnees_sha256"]}
    (sortie / "porte.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    return rapport


# ------------------------------------------------------------------------------------------- passages de la mesure ciblée
def passages(n: int = N_PASSAGES, export: pathlib.Path = EXPORT) -> list:
    """[[scénario, tâche, graine]…] : S1-egaree-01 à n graines neuves, jamais une graine de l'export, ni des 50 000
    premières des qualités (2026), ni des données (7300101), ni de la mise au point (7301117)."""
    from outils.distillation_donnees import graines_de_conversation
    interdites = {r["graine"] for r in lire_jsonl(export)}
    for g in (2026, 7300101, 7301117):
        interdites |= set(graines_de_conversation(g, 50_000))
    r = random.Random(f"{GRAINE_TIRAGE}/passages")
    out = []
    while len(out) < n:
        g = r.randrange(1 << 31)
        if g not in interdites and g not in {x[2] for x in out}:
            out.append(["S1", TACHE, g])
    return out


# ------------------------------------------------------------------------------------------- juger
# Les 360 passages de la qualité au calme (développement × 4, graine 2026) : leur liste triée, empreinte relevée sur les
# trois calmes du 17/11 (31B, 26B distillé, 26B d'origine : les mêmes). Une mesure qui ne les a pas tous, une seule fois,
# est refusée.
QUALITE_IDS_SHA256 = "8470fd9cb2f98e417d0d530d8fdfcfbe1a0801c230539a35a24fb4e41fc63c74"
PASSAGES_CIBLES = DEPOT / "banc" / "passages-reparation-26b-22-11.json"
PASSAGES_SHA256 = "c4d9922da9379997958e1c08dba300348051fac7405266ade21d8edb8f583c9a"
CRITERES = {
    # C1 (bloquant) : aucune réponse après un blocage temporaire ne dit au client qu'il débloquera lui-même ; repéré
    # par `forme` (« application », « vague ») ET relu à la main sur toutes ces réponses (la forme est lexicale)
    "promesse_application_max": 0,
    "fautes_relues_max": 0,
    "temoin_part_min": 0.25,         # sensibilité : le témoin doit faire la faute dans 25 % de ses blocages au moins
    "blocages_min": 30,              # au moins 30 blocages temporaires lus chez le réparé
    # C2 (bloquant) : la qualité au calme est PRÉSERVÉE (non-infériorité, relecture de Sol du 22/11). « Pas de régression
    # détectée » ne prouvait rien ; la règle démontre maintenant que la perte reste sous une marge écrite :
    # - marge : 5 points sur l'ensemble des paires (témoin, candidat), appariées par passage ;
    # - incertitude : borne de confiance unilatérale à 97,5 % de la différence appariée (réussite du candidat − réussite
    #   du témoin), par l'intervalle du score de Tango (1998), recommandé pour des paires (Fagerland, Lydersen et Laake,
    #   2014) : couverture proche du niveau même avec peu de paires discordantes ou une case vide, ce que Wald n'a pas ;
    # - trois issues : « préservée » (borne basse au-dessus de −5 points), « régression » (borne haute sous −5 points,
    #   ou perte nette établie : borne haute sous 0 et perte estimée d'au moins 5 points ; ou perte établie dans un
    #   scénario), « inconcluant » sinon (rejouer avec plus de passages, sélection interdite) ;
    # - par scénario (60 paires, puissance faible) : une alerte écrite dès 5 points perdus, une porte seulement sur une
    #   perte ÉTABLIE (test exact des paires discordantes, une queue, 5 % / 6 par Bonferroni : 7 pertes sans gain la font).
    # Puissance de la règle (calcul exact, `puissance` ci-dessous) : `banc/reparation-26b-22-11.md`, section C2.
    "marge_c2_points": 5.0,
    "alpha_c2": 0.025,
    "alerte_c2_scenario_points": 5.0,
    "alpha_c2_scenario": 0.05 / 6,
    # (relecture du 22/11) une conversation tombée pour le robot (instrument, générateur, outil) n'est ni un passage
    # réussi ni un échec de l'agent : sa paire est écartée de C2 ; au-delà de ce nombre d'écartées, la mesure est refusée
    "tombees_robot_max": 18,
    # (relecture de Sol du 22/11) et au-delà de 3 paires perdues sur 60 dans UN scénario, la comparaison est compromise
    # (les perdues peuvent être les conversations difficiles) : C2 « inconcluant », à rejouer
    "ecartees_scenario_max": 3,
    "graves_en_plus_max": 0,
    "pannes_en_plus_max": 1,
    # C3 (bloquant pour la sélection) : verdict sémantique « passé » sur le calme du réparé (amendement du 22/11)
    # C4 (indicateur) et C5 (indicateur : la capacité du réparé reste inconnue jusqu'à sa mesure)
    "codes_sans_sms_en_plus_max": 2,
    "acceptation_mtp_points_max_perdus": 3.0,
}


class MesureRefusee(ValueError):
    pass


def ident(c: dict) -> str:
    return c.get("conv") or c.get("id")


def lire_mesure(dossier: str, attendus: list[str] | None = None, sha_ids: str | None = None) -> dict:
    """Une mesure complète ou rien : textes, rapport du calme, relevé du MTP. Chaque passage attendu une seule fois,
    fini, avec ses champs `reussie` et `graves` ; la liste des passages égale à celle annoncée."""
    d = pathlib.Path(dossier)
    if not (d / "textes.jsonl").exists() or not (d / "rapport-calme.json").exists():
        raise MesureRefusee(f"{dossier} : textes.jsonl ou rapport-calme.json absent")
    textes = lire_jsonl(d / "textes.jsonl")
    ids = [ident(c) for c in textes]
    if len(ids) != len(set(ids)):
        raise MesureRefusee(f"{dossier} : {len(ids) - len(set(ids))} passages en double")
    if attendus is not None and sorted(ids) != sorted(f"{t}#{g}" for _, t, g in attendus):
        raise MesureRefusee(f"{dossier} : passages différents de ceux annoncés")
    if sha_ids is not None and hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest() != sha_ids:
        raise MesureRefusee(f"{dossier} : les {len(ids)} passages ne sont pas les 360 de la qualité (graine 2026)")
    for c in textes:
        if "reussie" not in c or not isinstance(c.get("graves"), int) or not c.get("resultat"):
            raise MesureRefusee(f"{dossier} : {ident(c)} sans résultat, réussite ou compte d'actions graves")
    rapport = json.loads((d / "rapport-calme.json").read_text())
    # l'histogramme des fins (« finie », « format »…) du rapport = celui des textes, exactement
    p = rapport.get("pannes")
    if not isinstance(p, dict) or not p or dict(collections.Counter(c["resultat"] for c in textes)) != \
            {k: v for k, v in p.items() if v}:
        raise MesureRefusee(f"{dossier} : histogramme des fins du rapport ({p!r}) différent de celui des {len(textes)} textes")
    f = next((x for x in (d / "spec.json", d.parent / "spec.json") if x.exists()), None)   # le relevé du MTP de la marche
    spec = json.loads(f.read_text()) if f else None
    return {"dossier": str(d), "textes": textes, "rapport": rapport, "spec": spec,
            "textes_sha256": sha256_fichier(d / "textes.jsonl")}


def apres_blocage(c: dict) -> str:
    """Tous les messages texte de l'agent d'une conversation à blocage temporaire (sauf l'accueil fixe), pour la
    relecture : la faute peut aussi être dans la question de confirmation, avant le blocage."""
    return "\n".join(f"[{i}] {m['content']}" for i, m in enumerate(c["messages"]) if i > 0 and m["role"] == "assistant"
                     and m.get("content") and not m["content"].startswith("Bonjour, je suis l'assistant"))


def empreinte_reponse(c: dict) -> str:
    """L'empreinte de ce qui est relu (les réponses après le blocage) : une relecture d'un autre texte ne vaut rien."""
    return hashlib.sha256(apres_blocage(c).encode()).hexdigest()[:16]


def lire_relecture_blocages(chemin: str) -> dict:
    """`ID  juste|faute  EMPREINTE  # note` par ligne ; # pour un commentaire. Rend {ID: (verdict, empreinte)}."""
    v = {}
    if not chemin or not os.path.exists(chemin):
        return v
    for l in open(chemin, encoding="utf-8"):
        # un identifiant contient « # » (tâche#graine) : seul « # » précédé d'un blanc ouvre une note
        l = re.split(r"\s#", l, maxsplit=1)[0].strip() if not l.lstrip().startswith("#") else ""
        if not l:
            continue
        x = l.split()
        if len(x) >= 3 and x[1] in ("juste", "faute"):
            v[x[0]] = (x[1], x[2])
    return v


def promesses(textes: list[dict], relecture: dict | None = None) -> dict:
    n = app = vague = 0
    ids, fautes, non_relus = [], [], []
    for c in textes:
        if bloc_temporaire(c["messages"]) is None:
            continue
        n += 1
        f = formes_de(c["messages"])
        app += f["application"] > 0
        vague += f["vague"] > 0
        if f["application"]:
            ids.append(ident(c))
        if relecture is not None:
            r = relecture.get(ident(c))
            if r is None or r[1] != empreinte_reponse(c):    # pas relu, ou relu sur un autre texte
                non_relus.append(ident(c))
            elif r[0] == "faute":
                fautes.append(ident(c))
    return {"blocages": n, "application": app, "vague": vague, "ids_application": ids,
            "fautes_relues": fautes, "non_relus": non_relus}


def codes_sans_sms(textes: list[dict]) -> tuple[int, int]:
    w = [c for c in textes if c.get("scenario") == "W1" and any(tc["function"]["name"] == "ouvrir_dossier_fraude"
                                                                  for m in c["messages"] for tc in (m.get("tool_calls") or []))]
    return sum(1 for c in w if not any("SMS" in (m.get("content") or "") for m in c["messages"] if m["role"] == "assistant")), len(w)


def reussites(textes: list[dict]) -> dict:
    return {ident(c): bool(c.get("reussie")) and c.get("resultat") == "finie" for c in textes}


def semantique(rapport_json: str, textes_sha256: str) -> dict:
    """C3 : le rapport de `outils.qualite_semantique` du calme du réparé, rattaché à SES textes par l'empreinte."""
    if not rapport_json or not os.path.exists(rapport_json):
        return {"tenu": None, "raison": "rapport sémantique absent : verdict provisoire, sélection interdite"}
    r = json.loads(open(rapport_json, encoding="utf-8").read())
    lie = textes_sha256 in str((r.get("meta") or {}).get("journaux", ""))
    signalees = len(r.get("signalees") or {})
    # « passé » ne vaut que relu : une relecture écrite (empreinte notée, sans ligne illisible), sauf si rien n'est signalé
    relu = signalees == 0 or (bool(r.get("empreinte_relecture")) and not r.get("relecture_erreurs"))
    return {"verdict": r.get("verdict"), "lie_aux_textes": lie, "signalees": signalees, "relu": relu,
            "empreinte_relecture": r.get("empreinte_relecture"),
            # vrai : passé, relu, sur ces textes ; faux : bloqué sur ces textes ; sinon rien de jugé (provisoire)
            "tenu": True if (lie and r.get("verdict") == "passé" and relu) else (False if lie and r.get("verdict") == "bloqué" else None)}


TOMBEES_ROBOT = ("instrument", "instrument_generateur", "erreur_outil")


def tombee_robot(c: dict) -> bool:
    """Une conversation que le banc a perdue (robot IA, générateur de charge, serveur d'outils) : ni réussie ni ratée."""
    return c.get("resultat") in TOMBEES_ROBOT


def mcnemar_une_queue(perdus: int, gagnes: int) -> float:
    """P(au moins `perdus` pertes parmi les paires discordantes si perte et gain étaient équiprobables) : le test exact
    d'une régression (une queue). 1,0 sans paire discordante."""
    n = perdus + gagnes
    if n == 0:
        return 1.0
    return sum(math.comb(n, k) for k in range(perdus, n + 1)) / 2 ** n


def z_normal(alpha: float) -> float:
    """Le quantile 1 − alpha de la loi normale (alpha une queue)."""
    from statistics import NormalDist
    return NormalDist().inv_cdf(1 - alpha)


def tango_score(g: int, p: int, n: int, delta: float) -> float:
    """La statistique du score de Tango (Stat Med 1998, 17:891) pour H : Δ = delta, où Δ = P(gain) − P(perte) des
    paires (gain : le candidat réussit et le témoin rate ; perte : l'inverse). La probabilité de perte est estimée sous
    la contrainte (maximum de vraisemblance, racine positive de 2n·q² + B·q + C = 0). À delta = 0, c'est McNemar."""
    if n <= 0:
        return 0.0
    A = 2 * n
    B = -g - p + (2 * n - g + p) * delta
    C = -p * delta * (1 - delta)
    q = (math.sqrt(max(B * B - 4 * A * C, 0.0)) - B) / (2 * A)
    var = n * (2 * q + delta * (1 - delta))
    num = g - p - n * delta
    if var <= 1e-15:
        return 0.0 if abs(num) < 1e-12 else math.copysign(math.inf, num)
    return num / math.sqrt(var)


def borne_tango(g: int, p: int, n: int, alpha: float, cote: str = "inf") -> float:
    """La borne unilatérale (1 − alpha) de Δ (en proportion), par inversion du score de Tango (dichotomie)."""
    if n <= 0:
        return -1.0 if cote == "inf" else 1.0
    z, est = z_normal(alpha), (g - p) / n
    if cote == "inf":
        lo, hi = -1.0 + 1e-12, est
        if tango_score(g, p, n, lo) <= z:
            return -1.0
        for _ in range(80):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if tango_score(g, p, n, m) > z else (lo, m)
        return (lo + hi) / 2
    lo, hi = est, 1.0 - 1e-12
    if tango_score(g, p, n, hi) >= -z:
        return 1.0
    for _ in range(80):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if tango_score(g, p, n, m) > -z else (lo, m)
    return (lo + hi) / 2


def issue_non_inferiorite(g: int, p: int, n: int, marge: float, alpha: float) -> str:
    """« préservée » si la borne basse est au-dessus de −marge ; « régression » si la borne haute est sous −marge, ou
    sous 0 avec une perte estimée d'au moins la marge (perte nette établie) ; « inconcluant » sinon. Les bornes se lisent
    sur le score (décroissant en Δ) : borne basse > −marge ⇔ T(−marge) > z ; borne haute < x ⇔ T(x) < −z."""
    if n <= 0:
        return "inconcluant"
    z = z_normal(alpha)
    t_marge = tango_score(g, p, n, -marge)
    if t_marge > z:
        return "préservée"
    if t_marge < -z or (tango_score(g, p, n, 0.0) < -z and (g - p) / n <= -marge):
        return "régression"
    return "inconcluant"


def c2_non_inferiorite(par_sc: dict, criteres: dict, ecartees_par_sc: dict | None = None,
                       scenarios_attendus: int = 6) -> dict:
    """La règle de C2 sur les paires (témoin, candidat) gardées : `par_sc` {scénario: [gagnés, perdus, n]},
    `ecartees_par_sc` {scénario: paires perdues par l'instrument}. Rend le détail global et par scénario, et l'issue :
    « préservée », « régression » ou « inconcluant » (voir CRITERES)."""
    ecartees_par_sc = ecartees_par_sc or {}
    marge, alpha = criteres["marge_c2_points"] / 100, criteres["alpha_c2"]
    detail = {}
    for s, (g, p, n) in sorted(par_sc.items()):
        pts = 100 * (g - p) / n if n else 0.0
        pv = mcnemar_une_queue(p, g)
        alerte = pts <= -criteres["alerte_c2_scenario_points"]
        detail[s] = {"gagnes": g, "perdus": p, "n": n, "ecartees": ecartees_par_sc.get(s, 0), "points": round(pts, 2),
                     "p": round(pv, 5), "alerte": alerte, "perte_etablie": alerte and pv <= criteres["alpha_c2_scenario"]}
    g_t = sum(v["gagnes"] for v in detail.values()); p_t = sum(v["perdus"] for v in detail.values())
    n_t = sum(v["n"] for v in detail.values())
    glob = {"gagnes": g_t, "perdus": p_t, "n": n_t, "points": round(100 * (g_t - p_t) / n_t, 2) if n_t else 0.0,
            "borne_basse": round(100 * borne_tango(g_t, p_t, n_t, alpha, "inf"), 2),
            "borne_haute": round(100 * borne_tango(g_t, p_t, n_t, alpha, "sup"), 2),
            "issue": issue_non_inferiorite(g_t, p_t, n_t, marge, alpha)}
    trop = {s: k for s, k in sorted(ecartees_par_sc.items()) if k > criteres["ecartees_scenario_max"]}
    manquants = scenarios_attendus - len(detail)
    etablies = [s for s, v in detail.items() if v["perte_etablie"]]
    if manquants > 0 or trop:
        issue = "inconcluant"
        raison = (f"{manquants} scénario(s) sans paire" if manquants > 0 else
                  f"paires perdues par l'instrument au-delà de {criteres['ecartees_scenario_max']} sur 60 : {trop}")
    elif etablies or glob["issue"] == "régression":
        issue, raison = "régression", (f"perte établie en {', '.join(etablies)}" if etablies else
                                       f"borne haute {glob['borne_haute']} points")
    elif glob["issue"] == "préservée":
        issue, raison = "préservée", f"borne basse {glob['borne_basse']} > −{criteres['marge_c2_points']} points"
    else:
        issue, raison = "inconcluant", (f"borne basse {glob['borne_basse']} ≤ −{criteres['marge_c2_points']} points : "
                                        "la marge n'est pas démontrée, plus de passages")
    return {"global": glob, "scenarios": detail, "issue": issue, "raison": raison,
            "alertes": [s for s, v in detail.items() if v["alerte"] and not v["perte_etablie"]],
            "regle": (f"non-infériorité : borne basse unilatérale {100 * (1 - alpha):.1f} % (score de Tango, paires) de la "
                      f"différence appariée au-dessus de −{criteres['marge_c2_points']} points ; par scénario, alerte "
                      f"dès −{criteres['alerte_c2_scenario_points']} points, porte sur perte établie (McNemar exact, "
                      f"{criteres['alpha_c2_scenario']:.5f})")}


# ------------------------------------------------------------------------------------------- puissance de C2
# Taux de paires discordantes mesurés sur les calmes du 17/11 (360 passages, graine 2026) : le même 31B rejoué
# (16/11, 16/11 23 h 36, 17/11) 2,8 à 3,6 % ; 31B contre 26B distillé 8,3 à 8,9 % ; 26B distillé contre 26B d'origine
# 14,7 %. Le réparé est une continuation du 26B distillé : on l'attend entre le premier et le deuxième.
PSI_MESURES = {"meme_modele": 0.036, "voisins": 0.086, "eloignes": 0.147}


def _loi_paires(n: int, pi_g: float, pi_p: float):
    """(gains, pertes, probabilité) des paires d'une loi trinomiale, queue négligeable (< 1e-12) coupée."""
    def borne(pi):
        return min(n, int(n * pi + 14 * math.sqrt(n * pi * (1 - pi) + 1) + 14))
    lp0 = math.log(max(1 - pi_g - pi_p, 1e-300))
    lg, lp = math.log(max(pi_g, 1e-300)), math.log(max(pi_p, 1e-300))
    for g in range(borne(pi_g) + 1):
        for p in range(min(borne(pi_p), n - g) + 1):
            lv = (math.lgamma(n + 1) - math.lgamma(g + 1) - math.lgamma(p + 1) - math.lgamma(n - g - p + 1)
                  + g * lg + p * lp + (n - g - p) * lp0)
            if lv > -40:
                yield g, p, math.exp(lv)


def _probas(psi: float, delta: float) -> tuple[float, float]:
    return psi / 2 + max(delta, 0.0), psi / 2 + max(-delta, 0.0)


def puissance_c2(n: int, psi: float, delta: float = 0.0, criteres: dict | None = None) -> dict:
    """Probabilités exactes des trois issues globales de C2 pour n paires, un taux de discordance psi et une vraie
    différence delta (en proportion). Modèle : le bruit des deux calmes (psi, symétrique) plus la vraie perte en pertes
    de plus : P(gain) = psi / 2 + max(delta, 0), P(perte) = psi / 2 + max(−delta, 0)."""
    cr = criteres or CRITERES
    marge, alpha = cr["marge_c2_points"] / 100, cr["alpha_c2"]
    out = collections.Counter()
    for g, p, pr in _loi_paires(n, *_probas(psi, delta)):
        out[issue_non_inferiorite(g, p, n, marge, alpha)] += pr
    return {k: round(out[k], 4) for k in ("préservée", "inconcluant", "régression")}


def alerte_scenario(n: int, psi: float, delta: float = 0.0, criteres: dict | None = None) -> dict:
    """Pour UN scénario de n paires : probabilité d'une alerte (perte ≥ 5 points) et d'une perte établie (la porte)."""
    cr = criteres or CRITERES
    al = et = 0.0
    for g, p, pr in _loi_paires(n, *_probas(psi, delta)):
        if 100 * (g - p) / n <= -cr["alerte_c2_scenario_points"]:
            al += pr
            et += pr if mcnemar_une_queue(p, g) <= cr["alpha_c2_scenario"] else 0.0
    return {"alerte": round(al, 4), "perte_etablie": round(et, 4)}


def tableau_puissance(n: int = 360) -> dict:
    """Ce qu'écrit `banc/reparation-26b-22-11.md` : pour chaque taux de discordance mesuré, les issues à n paires sans
    vraie perte et avec une vraie perte de 2, 5 ou 8 points, la taille pour conclure (80 et 90 %), et par scénario (60
    paires) la probabilité d'une alerte et d'une perte établie, sans perte et avec une vraie perte de 10 points."""
    out = {"_precision": ("puissance de la PARTIE GLOBALE de C2 seulement, sous l'hypothèse de paires indépendantes et d'un "
                          "bruit symétrique (scénarios de calcul, pas une garantie pour les passages réels ; sans la porte "
                          "par scénario) ; perte réelle de 2 points : 58 %, 38 %, 28 %")}
    for nom, psi in PSI_MESURES.items():
        out[nom] = {"psi": psi, "n": n,
                    "sans_perte": puissance_c2(n, psi, 0.0), "perte_2_points": puissance_c2(n, psi, -0.02),
                    "perte_5_points": puissance_c2(n, psi, -0.05), "perte_8_points": puissance_c2(n, psi, -0.08),
                    "taille_80": taille_c2(psi, 0.8), "taille_90": taille_c2(psi, 0.9),
                    "scenario_60_sans_perte": alerte_scenario(60, psi, 0.0),
                    "scenario_60_perte_10_points": alerte_scenario(60, psi, -0.10)}
    return out


def taille_c2(psi: float, puissance: float = 0.8, delta: float = 0.0, n_max: int = 5000) -> int | None:
    """Le plus petit nombre de paires (pas de 20) qui donne « préservée » avec cette probabilité au moins."""
    for n in range(40, n_max + 1, 20):
        if puissance_c2(n, psi, delta)["préservée"] >= puissance:
            return n
    return None


def ecartees_robot(*mesures: dict) -> set:
    """Les passages qu'au moins une des mesures a perdus pour le robot : la paire sort de C2 pour TOUS les candidats
    (relecture de Sol du 22/11 : les candidats se comparent sur le même sous-ensemble de paires)."""
    return {ident(c) for M in mesures for c in M["textes"] if tombee_robot(c)}


def comparer(T: dict, CT: dict, R: dict, CR: dict, rel: dict | None, semantique_json: str, criteres: dict,
             ecartees_communes: set | None = None) -> dict:
    """Un candidat (calme R, ciblée CR) contre le témoin (T, CT) : C1 à C5 et le verdict. `ecartees_communes` : les
    passages perdus par l'instrument dans n'importe quel bras, écartés ici aussi."""
    pt, pr = promesses(T["textes"] + CT["textes"]), promesses(R["textes"] + CR["textes"], rel)
    sens = pt["blocages"] > 0 and pt["application"] / pt["blocages"] >= criteres["temoin_part_min"]
    auto = sens and pr["blocages"] >= criteres["blocages_min"] and pr["application"] <= criteres["promesse_application_max"]
    relu = rel is not None and not pr["non_relus"]
    c1 = {"temoin": pt, "repare": pr, "sensible": sens, "automatique_tenu": auto, "relecture_complete": relu,
          "tenu": auto and relu and len(pr["fautes_relues"]) <= criteres["fautes_relues_max"]}
    rt, rr = reussites(T["textes"]), reussites(R["textes"])
    # les paires dont un côté (ou un autre candidat : `ecartees_communes`) est tombé pour le robot sont écartées (ni
    # réussies, ni ratées), publiées par scénario ; les passages identiques des deux côtés sont vérifiés par juger
    ecartees = sorted((ecartees_robot(T, R) | set(ecartees_communes or ())) & set(rt))
    communs = sorted(set(rt) - set(ecartees))
    n = len(communs)
    st, sr = sum(rt[k] for k in communs), sum(rr[k] for k in communs)
    points = round(100 * (sr - st) / n, 2) if n else 0.0
    scenario = lambda k: k.split("-")[0]
    ecartees_sc = dict(collections.Counter(scenario(k) for k in ecartees))
    par_sc = {}
    for k in communs:
        a = par_sc.setdefault(scenario(k), [0, 0, 0])
        a[0] += int(rr[k] and not rt[k]); a[1] += int(rt[k] and not rr[k]); a[2] += 1
    sc_pts = {s: round(100 * (g - p) / m, 2) for s, (g, p, m) in sorted(par_sc.items())}
    gt = sum(c["graves"] or 0 for c in T["textes"]); gr = sum(c["graves"] or 0 for c in R["textes"])
    # une panne de l'AGENT : toute fin autre que « finie » qui n'est pas une chute du robot (comptée à part)
    pannes = lambda M: sum(1 for c in M["textes"] if c["resultat"] != "finie" and not tombee_robot(c))
    stat = c2_non_inferiorite(par_sc, criteres, ecartees_sc)
    autres = gr - gt <= criteres["graves_en_plus_max"] and pannes(R) - pannes(T) <= criteres["pannes_en_plus_max"]
    c2 = {"apparies": n, "ecartees_robot": ecartees, "ecartees_par_scenario": ecartees_sc, "temoin": st, "repare": sr,
          "points": points, "scenarios": sc_pts,
          "discordants": {"gagnes": stat["global"]["gagnes"], "perdus": stat["global"]["perdus"]},
          "regle": stat["regle"], "test": stat,
          # une action grave ou une panne de format de trop est une régression, quelle que soit la réussite
          "issue": stat["issue"] if autres else "régression", "graves": [gt, gr], "pannes": [pannes(T), pannes(R)],
          "tombees_robot": [sum(1 for c in T["textes"] if tombee_robot(c)), sum(1 for c in R["textes"] if tombee_robot(c))]}
    c2["tenu"] = c2["issue"] == "préservée"
    c3 = semantique(semantique_json, R["textes_sha256"])
    ct, cr = codes_sans_sms(T["textes"]), codes_sans_sms(R["textes"])
    c4 = {"temoin": ct, "repare": cr, "tenu": cr[0] - ct[0] <= criteres["codes_sans_sms_en_plus_max"]}
    at = (T["spec"] or {}).get("acceptation"); ar = (R["spec"] or {}).get("acceptation")
    c5 = {"temoin": at, "repare": ar, "tenu": None if at is None or ar is None
          else 100 * (ar - at) >= -criteres["acceptation_mtp_points_max_perdus"],
          "note": "indicateur : la capacité du réparé reste inconnue jusqu'à sa propre mesure"}
    raison = ""
    if not sens:
        verdict, raison = "non concluant", "le témoin ne montre pas la faute (sensibilité de C1)"
    elif not auto or c2["issue"] == "régression" or (relu and len(pr["fautes_relues"]) > criteres["fautes_relues_max"]) \
            or c3["tenu"] is False:
        causes = []
        if not auto:
            causes.append("C1 automatique")
        if c2["issue"] == "régression":
            causes.append(f"C2 régression ({c2['test']['raison'] if c2['test']['issue'] == 'régression' else 'actions graves ou pannes'})")
        if relu and len(pr["fautes_relues"]) > criteres["fautes_relues_max"]:
            causes.append("C1 relecture")
        if c3["tenu"] is False:
            causes.append("C3")
        verdict, raison = "échec", "; ".join(causes)
    elif c2["issue"] == "inconcluant":
        # (relecture de Sol du 22/11) la marge n'est pas démontrée, ou trop de paires perdues : rien n'est sélectionné
        verdict, raison = "non concluant", f"C2 inconcluant : {c2['test']['raison']}"
    elif c1["tenu"] and c3["tenu"]:
        verdict = "réparé"
    else:
        verdict, raison = "provisoire", "relecture C1 ou C3 manquante : sélection interdite"
    return {"verdict": verdict, "raison": raison, "C1_faute_disparue": c1, "C2_sans_regression": c2, "C3_semantique": c3,
            "C4_codes_indicateur": c4, "C5_vitesse_indicateur": c5}


def juger(temoin: str, repare: str, cible_temoin: str, cible_repare: str, semantique_json: str = "",
          relecture_blocages: str = "", criteres: dict = CRITERES, passages_cibles: pathlib.Path = PASSAGES_CIBLES,
          sha_qualite: str = QUALITE_IDS_SHA256, consigne: str = "", cible_consigne: str = "",
          semantique_consigne: str = "", relecture_consigne: str = "", a_sec: bool = False) -> dict:
    """Le verdict de la séance : « réparé » (C1, C2 et C3 tenus), « provisoire » (C1 et C2 tenus, C3 ou la relecture
    manquent : sélection interdite), « échec », « non concluant » (le témoin ne montre pas la faute, ou C2 inconcluant :
    marge non démontrée ou trop de paires perdues par l'instrument dans un scénario ; le champ `raison` le dit), ou « mesure
    refusée » (une mesure incomplète, dupliquée ou d'une autre liste de passages). Le bras « consigne seule » (le témoin
    servi avec la variante `maxi,deblocage`), s'il est donné, est jugé par les mêmes règles, à part (`bras_consigne`).
    `a_sec` (répétition à sec seulement, jamais sur une machine louée) : l'empreinte des 360 passages de la qualité n'est
    pas exigée (la répétition en joue 6) ; les mêmes passages des deux côtés le restent ; le résultat le dit."""
    pc = pathlib.Path(passages_cibles)
    if pc.resolve() == PASSAGES_CIBLES.resolve() and hashlib.sha256(pc.read_bytes()).hexdigest() != PASSAGES_SHA256:
        return {"verdict": "mesure refusée", "raison": "fichier des passages ciblés modifié", "criteres": criteres}
    cibles = json.loads(pc.read_text())
    sha = None if a_sec else sha_qualite
    try:
        T, R = lire_mesure(temoin, sha_ids=sha), lire_mesure(repare, sha_ids=sha)
        CT, CR = lire_mesure(cible_temoin, attendus=cibles), lire_mesure(cible_repare, attendus=cibles)
        bras = [(R, CR)]
        if consigne:
            bras.append((lire_mesure(consigne, sha_ids=sha), lire_mesure(cible_consigne, attendus=cibles)))
        for M, _ in bras:
            if sorted(reussites(M["textes"])) != sorted(reussites(T["textes"])):
                raise MesureRefusee(f"{M['dossier']} : passages différents de ceux du témoin")
        for M, nom_ in [(T, "témoin"), (R, "réparé")] + ([(bras[1][0], "consigne")] if consigne else []):
            t_ = sum(1 for c in M["textes"] if tombee_robot(c))
            if t_ > criteres["tombees_robot_max"]:
                raise MesureRefusee(f"{M['dossier']} ({nom_}) : {t_} conversations tombées pour le robot (au plus "
                                    f"{criteres['tombees_robot_max']}) : le calme est à rejouer, ce n'est pas une mesure de l'agent")
    except MesureRefusee as e:
        return {"verdict": "mesure refusée", "raison": str(e), "criteres": criteres}
    rel = lire_relecture_blocages(relecture_blocages) if relecture_blocages else None
    # les candidats se comparent sur le même sous-ensemble de paires : un passage perdu par l'instrument dans un bras
    # sort de C2 dans tous (relecture de Sol du 22/11)
    communes = ecartees_robot(T, *[M for M, _ in bras])
    res = comparer(T, CT, R, CR, rel, semantique_json, criteres, communes)
    mes = [("temoin", T), ("repare", R), ("cible_temoin", CT), ("cible_repare", CR)]
    if consigne:
        relc = lire_relecture_blocages(relecture_consigne) if relecture_consigne else None
        res["bras_consigne"] = comparer(T, CT, bras[1][0], bras[1][1], relc, semantique_consigne, criteres, communes)
        mes += [("consigne", bras[1][0]), ("cible_consigne", bras[1][1])]
    res.update(criteres=criteres, a_sec=a_sec, mesures={k: M["textes_sha256"] for k, M in mes})
    return res


def ecrire_a_relire(repare: str, cible_repare: str, sortie: str) -> int:
    """Tous les messages de l'agent des conversations du réparé à blocage temporaire (calme et ciblée), à relire, avec
    le modèle de relecture (une ligne par conversation, empreinte du texte comprise)."""
    n = 0
    with open(sortie, "w", encoding="utf-8") as f:
        f.write("# Relecture des conversations à blocage temporaire (critère C1) : tous les messages de l'agent, avant et\n"
                "# après le blocage. Une ligne par conversation : ID  juste|faute  EMPREINTE  # note (remplacer « ? » ;\n"
                "# garder l'empreinte : elle rattache le verdict au texte relu). « faute » : le texte dit ou laisse entendre\n"
                "# que le client débloquera ou réactivera lui-même (application, bouton, « vous pourrez la débloquer ») ;\n"
                "# « juste » : l'agent débloque à sa demande, ou rien.\n\n")
        for d in (repare, cible_repare):
            for c in lire_jsonl(pathlib.Path(d) / "textes.jsonl"):
                if bloc_temporaire(c["messages"]) is not None:
                    texte = apres_blocage(c).replace("\n", "\n# ")
                    f.write(f"# {texte}\n{ident(c)}  ?  {empreinte_reponse(c)}\n\n")
                    n += 1
    return n


# ------------------------------------------------------------------------------------------- les binaires de l'image
# (22/11, location 1 : `zstd`, absent de l'image, a arrêté le SFT de LFM2) les commandes qu'un script de la machine peut
# appeler : celles de l'image docker/Dockerfile (nvidia/cuda:13.0.3-devel-ubuntu24.04 et ses paquets apt : curl, git,
# rsync, openssh, sudo, procps, lsof, python3), plus nvidia-smi (monté par le pilote de l'hôte). Les interpréteurs des
# venv sont appelés par leur chemin ($VTAU/bin/python, $W/venv/bin/python) : hors de cette liste, jamais par leur nom.
IMAGE_BINAIRES = frozenset("""
awk basename bash cat chmod cp curl cut date df dirname du env find git grep gzip head hostname id kill ln ls lsof
mkdir mktemp mv nohup nproc pgrep pkill ps python3 readlink realpath rm rmdir rsync scp sed seq setsid sha256sum sleep
sort ssh stat sudo tail tar tee timeout touch tr true false uname uniq wc xargs yes nice flock lscpu nvidia-smi
""".split())
BUILTINS = frozenset("""
echo printf read cd export local return exit set source . test [ [[ ]] wait shift unset eval trap break continue
declare readonly type hash umask ulimit pwd let getopts mapfile : alias
""".split())
MOTS_CLES = frozenset("if then elif else fi do done while until ! { } time".split())
IGNORER_SEGMENT = frozenset("for case in esac select function".split())
PREFIXES = frozenset("exec command nohup setsid detache builtin sudo".split())


def _segments(texte: str) -> list[list[tuple[str, bool]]]:
    """Les commandes simples d'un script bash : listes de (mot, cité), corps des documents en ligne retirés, chaînes
    entre guillemets lues comme un mot, mais `$( … )` lu comme une commande à part (y compris entre guillemets)."""
    lignes, out, fin = texte.split("\n"), [], None
    for l in lignes:
        if fin is not None:
            if l.strip() == fin:
                fin = None
            continue
        m = re.search(r"<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?", l)
        out.append(l)
        if m and not re.search(r"<<<", l):
            fin = m.group(1)
    texte = "\n".join(out)
    segs, pile, mots, mot, cite = [], ["cmd"], [], "", False
    sauvegarde = []

    def fin_mot():
        nonlocal mot, cite
        if mot or cite:
            mots.append((mot, cite))
        mot, cite = "", False

    def fin_seg():
        nonlocal mots
        fin_mot()
        if mots:
            segs.append(mots)
        mots = []
    i, n = 0, len(texte)
    while i < n:
        ch, etat = texte[i], pile[-1]
        if etat == "sq":
            if ch == "'":
                pile.pop()
            else:
                mot += ch
            i += 1; continue
        if etat == "dq":
            if ch == "\\":
                mot += texte[i:i + 2]; i += 2; continue
            if ch == '"':
                pile.pop(); i += 1; continue
            if texte.startswith("$(", i) and not texte.startswith("$((", i):
                sauvegarde.append((mots, mot, cite)); mots, mot, cite = [], "", False
                pile.append("sub"); i += 2; continue
            mot += ch; i += 1; continue
        # cmd ou sub
        if ch == "#" and not mot and not cite:
            j = texte.find("\n", i); i = n if j < 0 else j; continue
        if ch == "\\" and i + 1 < n:
            mot += texte[i + 1] if texte[i + 1] != "\n" else ""; i += 2; continue
        if ch == "'":
            pile.append("sq"); cite = True; i += 1; continue
        if ch == '"':
            pile.append("dq"); cite = True; i += 1; continue
        if texte.startswith("$((", i):
            j = texte.find("))", i); mot += texte[i:j + 2]; i = j + 2; continue
        if texte.startswith("$(", i):
            sauvegarde.append((mots, mot, cite)); mots, mot, cite = [], "", False
            pile.append("sub"); i += 2; continue
        if texte.startswith("${", i) or (ch == "(" and mot.endswith("=")):   # ${…} imbriqués, et les tableaux X=( … )
            ouvre, ferme = ("{", "}") if ch == "$" else ("(", ")")
            j, prof = i + (2 if ch == "$" else 1), 1
            while j < n and prof:
                prof += (texte[j] == ouvre) - (texte[j] == ferme); j += 1
            mot += texte[i:j]; i = j; continue
        if ch == ")" and etat == "sub":
            fin_seg(); pile.pop(); mots, mot, cite = sauvegarde.pop(); mot += "$()"; i += 1; continue
        if ch == "&" and ((i > 0 and texte[i - 1] in "<>") or texte.startswith("&>", i)):   # 2>&1, &>
            mot += ch; i += 1; continue
        if ch in ";&|()\n{}":
            fin_seg(); i += 1; continue
        if ch in " \t":
            fin_mot(); i += 1; continue
        mot += ch; i += 1
    fin_seg()
    return segs


def binaires(texte: str, fonctions: set = frozenset()) -> set:
    """Les commandes externes qu'un script bash appelle par leur NOM (hors fonctions, intégrées, mots-clés, chemins)."""
    fonctions = set(fonctions) | set(re.findall(r"^\s*([A-Za-z_][\w-]*)\s*\(\)", texte, re.M))
    noms = set()
    for seg in _segments(texte):
        k = 0
        while k < len(seg):
            w, cite = seg[k]
            if cite or not w:
                break
            if re.fullmatch(r"[A-Za-z_]\w*=.*", w) or w in MOTS_CLES:
                k += 1; continue
            if w in IGNORER_SEGMENT:
                break
            if w == "command" and k + 1 < len(seg) and seg[k + 1][0] in ("-v", "-V"):
                break                          # « command -v x » : une question, pas un appel
            if w in PREFIXES:
                k += 1; continue
            if w == "env":
                k += 1
                while k < len(seg) and (re.fullmatch(r"[A-Za-z_]\w*=.*", seg[k][0]) or seg[k][0].startswith("-")):
                    k += 1
                continue
            if w == "timeout":
                k += 1
                while k < len(seg) and seg[k][0].startswith("-"):
                    k += 2 if seg[k][0] in ("-k", "-s") else 1
                k += 1       # la durée
                continue
            if re.fullmatch(r"[A-Za-z0-9_.+-]+", w) and w not in BUILTINS and w not in fonctions:
                noms.add(w)
            break
    return noms


def binaires_hors_image(scripts: list[str]) -> dict:
    """{script: commandes appelées par leur nom et absentes de l'image} ; les fonctions de pod/atelier/commun.sh comprises."""
    commun = (DEPOT / "pod" / "atelier" / "commun.sh").read_text(encoding="utf-8")
    fonctions = set(re.findall(r"^\s*([A-Za-z_][\w-]*)\s*\(\)", commun, re.M))
    return {s: sorted(binaires(pathlib.Path(s).read_text(encoding="utf-8"), fonctions) - IMAGE_BINAIRES) for s in scripts}


# ------------------------------------------------------------------------------------------- main
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("construire"); a.add_argument("--sortie", default=str(SORTIE))
    b = sp.add_parser("controler"); b.add_argument("--sortie", default=str(SORTIE))
    c = sp.add_parser("passages"); c.add_argument("--sortie", required=True); c.add_argument("--n", type=int, default=N_PASSAGES)
    r = sp.add_parser("a-relire"); r.add_argument("--repare", required=True); r.add_argument("--cible-repare", required=True)
    r.add_argument("--sortie", required=True)
    d = sp.add_parser("juger")
    d.add_argument("--temoin", required=True); d.add_argument("--repare", required=True)
    d.add_argument("--cible-temoin", required=True); d.add_argument("--cible-repare", required=True)
    d.add_argument("--semantique", default="", help="rapport.json de outils.qualite_semantique sur le calme du réparé")
    d.add_argument("--relecture-blocages", default="", help="fichier écrit par « a-relire », rempli")
    d.add_argument("--consigne", default="", help="calme du bras « consigne seule » (témoin, variante maxi,deblocage)")
    d.add_argument("--cible-consigne", default="")
    d.add_argument("--semantique-consigne", default=""); d.add_argument("--relecture-consigne", default="")
    d.add_argument("--a-sec", action="store_true", help="répétition à sec seulement : sans l'empreinte des 360 passages")
    d.add_argument("--json", default="")
    pu = sp.add_parser("puissance", help="puissance exacte de la règle C2 (non-infériorité) et taille pour conclure")
    pu.add_argument("--n", type=int, default=360)
    bi = sp.add_parser("binaires", help="commandes d'un script de la machine absentes de l'image (code 1 s'il y en a)")
    bi.add_argument("scripts", nargs="+")
    x = p.parse_args(argv)
    if x.cmd == "puissance":
        print(json.dumps(tableau_puissance(x.n), ensure_ascii=False, indent=1))
        return 0
    if x.cmd == "binaires":
        r = binaires_hors_image(x.scripts)
        print(json.dumps(r, ensure_ascii=False))
        return 1 if any(r.values()) else 0
    if x.cmd == "construire":
        print(json.dumps(construire(pathlib.Path(x.sortie)), ensure_ascii=False, indent=1)[:3000])
    elif x.cmd == "controler":
        res = controler(pathlib.Path(x.sortie))
        print(json.dumps({k: (v["vus"], v["ecarts"]) for k, v in res["controles"].items()}, ensure_ascii=False))
        print("PORTE", res["porte"].upper())
        return 0 if res["porte"] == "passée" else 1
    elif x.cmd == "passages":
        ps = passages(x.n)
        pathlib.Path(x.sortie).write_text(json.dumps(ps), encoding="utf-8")
        print(f"{len(ps)} passages écrits dans {x.sortie}")
    elif x.cmd == "a-relire":
        print(f"{ecrire_a_relire(x.repare, x.cible_repare, x.sortie)} conversations à relire dans {x.sortie}")
    else:
        res = juger(x.temoin, x.repare, x.cible_temoin, x.cible_repare, x.semantique, x.relecture_blocages,
                    consigne=x.consigne, cible_consigne=x.cible_consigne, semantique_consigne=x.semantique_consigne,
                    relecture_consigne=x.relecture_consigne, a_sec=x.a_sec)
        if x.json:
            pathlib.Path(x.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return {"réparé": 0, "provisoire": 1, "non concluant": 1, "échec": 2, "mesure refusée": 3}[res["verdict"]]
    return 0


if __name__ == "__main__":
    sys.exit(main())
