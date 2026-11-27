"""Corpus SFT v3 de LFM2-8B-A1B (22/11, sans GPU, rien de loué) : le v2 moins les conversations fautives du professeur 31B.

Seulement des retraits : aucune conversation n'est écrite, réécrite ni corrigée ici (jamais avec Claude : conditions
d'Anthropic). Chaque ligne du v3 est, octet pour octet, une ligne du v2 certifié (porte 137/137, corpus sha256
723d017a89f1…) ; la porte du v3 le relit elle-même.

Ce qui est retiré, et pourquoi (`mesures/etiquetage-corpus-v2-22-11.md`, `mesures/controle-regles-22-11.md`) :
1. les conversations jugées **graves par les deux passes** de lecture (A, Sonnet, et B, Opus : `croisement.json`, 62) ;
2. celles que le **contrôle par règles** (`outils/controle_regles.py`, niveau « grave ») signale sur le corpus v2 (84), parmi
   lesquelles celles jugées graves par une seule passe (26 sur 45) : elles sont donc comprises dans le point 3 ;
3. l'union : **retraits = deux passes graves ∪ règles graves** (97).
Garde-fou de couverture : une tâche ne descend jamais sous `MIN_PAR_TACHE` (6) conversations ; si un retrait l'y ferait
tomber, les moins fautives sont gardées (`choisir_retraits`) et le rapport le dit.

Trois étapes, sorties dans SORTIE (jamais sur le Bureau), sans tokenizer ni réseau (python3 suffit) :

  python3 -m outils.corpus_lfm2_v3 retraits     # (une fois, ≈ 2 min) la liste, écrite dans mesures/ ; son empreinte à épingler
  python3 -m outils.corpus_lfm2_v3 construire   # le v3 : source, corpus, relus filtrés ; provenance, construction, rejeu
  python3 -m outils.corpus_lfm2_v3 porte        # la porte du v3 (relit tout : v2, retraits, fichiers, règles)

Rapport : mesures/corpus-lfm2-v3-22-11.md.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import pathlib
import sys

from outils import corpus_lfm2 as v1
from outils import corpus_lfm2_v2 as v2

DEPOT = v1.DEPOT
CACHE = v1.CACHE
SORTIE = CACHE / "corpus-lfm2" / "v3-22-11"
BASE_V2 = v2.SORTIE
RETRAITS = DEPOT / "mesures" / "corpus-lfm2-v3-22-11-retraits.jsonl"
MANIFESTE_DEPOT = DEPOT / "mesures" / "corpus-lfm2-v3-22-11-manifeste.jsonl"
CROISEMENT = CACHE / "etiquetage-v2" / "croisement.json"
ETIQUETTES = CACHE / "etiquetage-v2" / "etiquettes"

# Le v2 certifié (porte.json 137/137 du 22/11) : la base du v3, octet pour octet.
V2_CORPUS_SHA256 = "723d017a89f1aae0d9732cd8fa353e7becfe4687244554d9beadc8fe20e4d092"
V2_SOURCE_SHA256 = "6a0916064080f0e3a64318a23536da4bffb300c8f2197fe81966004c26d4a175"
V2_RELUS_SHA256 = "38af2a6d41d145d72f649cacd3a278dadf957e894c76135bb427be397d4d882d"
V2_CONTROLES = 137
CROISEMENT_SHA256 = "4803b5f0f25f4f31b18e6547f5bfd2ac2c6c3ea73881e3f8c7e221505d92c745"
# produit le 22/11 par `retraits` (97 conversations) ; un fichier changé arrête la construction
RETRAITS_SHA256 = "6693cee035d2bb829f25d2d8d3955b2783555f62cd9a7b6faaa272904db4eea7"
DEUX_PASSES = 62
REGLES_GRAVES = 84
ATTENDUES_RETRAITS = 97
MIN_PAR_TACHE = 6
EPINGLES_V2 = {"corpus": V2_CORPUS_SHA256, "source": V2_SOURCE_SHA256, "relus": V2_RELUS_SHA256}
FICHIERS = ("source.jsonl", "corpus.jsonl", "relus.jsonl")
N_CONTROLES = 24    # les lignes de la porte du v3 (compté par un test)


class Refus(Exception):
    pass


# ───────────────────────────────────────────── 1. qui retirer
def etiquettes(dossier=ETIQUETTES) -> dict:
    """{id: {"A": verdict, "B": verdict}} depuis les fichiers des deux passes."""
    out: dict = {}
    for passe in "AB":
        for f in sorted(glob.glob(str(pathlib.Path(dossier) / passe / "*.jsonl"))):
            for e in v1.lire_jsonl(f):
                out.setdefault(e["id"], {})[passe] = e["verdict"]
    return out


def signaux_graves(source, procs: int = 9) -> dict:
    """{id: [règles graves]} du contrôle par règles sur une source (celle du v2 : 84 conversations)."""
    from outils import controle_regles as cr
    convs = list(cr.lire(str(source)))
    sg = cr.signaux_de(convs, procs=procs)
    out = {}
    for c, s in zip(convs, sg):
        g = sorted({x["regle"] for x in s if cr.niveau(x["regle"]) == "grave"})
        if g:
            out[c["id"]] = g
    return out


def choisir_retraits(candidats: dict, effectifs: dict, minimum: int = MIN_PAR_TACHE) -> tuple[dict, list]:
    """candidats {id: {"tache", "passes_graves" (0 à 2), "regles" [..]}}, effectifs {tâche: conversations du v2}.
    Rend ({id retiré: candidat}, [explications des conversations gardées pour tenir le minimum]). Dans une tâche que les
    retraits feraient tomber sous `minimum`, on garde les moins fautives (moins de passes graves, puis moins de règles,
    puis l'identifiant) jusqu'au minimum."""
    par_tache = collections.defaultdict(list)
    for i, c in candidats.items():
        par_tache[c["tache"]].append(i)
    retires, gardes = dict(candidats), []
    for t, ids in sorted(par_tache.items()):
        reste = effectifs.get(t, 0) - len(ids)
        if reste >= minimum:
            continue
        manque = min(minimum - reste, len(ids))
        moins_fautives = sorted(ids, key=lambda i: (candidats[i]["passes_graves"], len(candidats[i]["regles"]), i))[:manque]
        for i in moins_fautives:
            del retires[i]
            gardes.append({"tache": t, "id": i, "raison": f"tâche sous {minimum} conversations sinon ({effectifs.get(t, 0)} au v2, "
                                                           f"{len(ids)} à retirer)"})
    return retires, gardes


def calculer_retraits(base=BASE_V2, croisement=CROISEMENT, etiq=ETIQUETTES, procs: int = 9,
                      attendu: bool = True) -> tuple[list[dict], list]:
    """La liste des retraits (triée par identifiant) et les conversations gardées pour la couverture."""
    base = pathlib.Path(base)
    if attendu and v1.empreinte_fichier(croisement) != CROISEMENT_SHA256:
        raise Refus("croisement.json différent de celui épinglé")
    cro = json.load(open(croisement, encoding="utf-8"))
    deux = set(cro["deux_graves"])
    source = list(v1.lire_jsonl(base / "source.jsonl"))
    ids = {r["id"]: r for r in source}
    inconnues = (deux | set(cro["un_grave"])) - set(ids)
    if inconnues:
        raise Refus(f"{len(inconnues)} identifiants du croisement absents du v2 : {sorted(inconnues)[:3]}")
    regles = signaux_graves(base / "source.jsonl", procs=procs)
    if attendu and (len(deux) != DEUX_PASSES or len(regles) != REGLES_GRAVES):
        raise Refus(f"{len(deux)} graves aux deux passes (attendu {DEUX_PASSES}), {len(regles)} par règles (attendu {REGLES_GRAVES})")
    verdicts = etiquettes(etiq)
    candidats = {}
    for i in sorted(deux | set(regles)):
        v = verdicts.get(i, {})
        candidats[i] = {"tache": ids[i]["tache"], "scenario": ids[i]["scenario"],
                        "passes_graves": sum(1 for x in v.values() if x == "grave"), "verdicts": v,
                        "regles": regles.get(i, []), "deux_passes": i in deux, "une_passe": i in set(cro["un_grave"])}
    effectifs = collections.Counter(r["tache"] for r in source)
    retires, gardes = choisir_retraits(candidats, effectifs)
    if attendu and not gardes and len(retires) != ATTENDUES_RETRAITS:
        raise Refus(f"{len(retires)} retraits, {ATTENDUES_RETRAITS} attendus")
    lignes = []
    for i in sorted(retires):
        c = retires[i]
        motifs = (["deux_passes_graves"] if c["deux_passes"] else []) + (["regles_graves"] if c["regles"] else [])
        lignes.append({"id": i, "tache": c["tache"], "scenario": c["scenario"], "motifs": motifs, "passes": c["verdicts"],
                       "regles": c["regles"], "une_passe_seule": c["une_passe"] and not c["deux_passes"]})
    return lignes, gardes


def ecrire_retraits(lignes: list[dict], chemin=RETRAITS) -> str:
    with open(chemin, "w", encoding="utf-8") as f:
        for x in lignes:
            f.write(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n")
    return v1.empreinte_fichier(chemin)


# ───────────────────────────────────────────── 2. construire : des lignes du v2, rien d'autre
def lire_retraits(chemin=RETRAITS, sha: str | None = RETRAITS_SHA256) -> dict:
    if sha is not None and v1.empreinte_fichier(chemin) != sha:
        raise Refus(f"liste des retraits d'une autre empreinte que celle épinglée ({str(v1.empreinte_fichier(chemin))[:12]}…)")
    return {x["id"]: x for x in v1.lire_jsonl(chemin)}


def verifier_base(base, epingles) -> None:
    """La base : porte du v2 passée (137/137) et trois fichiers aux empreintes épinglées."""
    base = pathlib.Path(base)
    p = json.load(open(base / "porte.json", encoding="utf-8"))
    ctl = p.get("controles") or []
    if p.get("ok") is not True or len(ctl) != V2_CONTROLES or not all(c.get("ok") for c in ctl):
        raise Refus("la porte du v2 n'est pas passée en entier")
    for cle, f in (("source", "source.jsonl"), ("corpus", "corpus.jsonl"), ("relus", "relus.jsonl")):
        h = v1.empreinte_fichier(base / f)
        if h != epingles[cle]:
            raise Refus(f"{f} du v2 : {str(h)[:12]}… au lieu de {epingles[cle][:12]}…")


def filtrer(entree, sortie, retires: set) -> tuple[int, int]:
    """Les lignes de `entree` dont l'identifiant n'est pas retiré, recopiées telles quelles. Rend (gardées, écartées)."""
    gardees = ecartees = 0
    with open(entree, "rb") as f, open(sortie, "wb") as g:
        for ligne in f:
            if not ligne.strip():
                continue
            if json.loads(ligne)["id"] in retires:
                ecartees += 1
            else:
                g.write(ligne)
                gardees += 1
    return gardees, ecartees


def effectifs(sortie: pathlib.Path) -> dict:
    """Tout ce que le corpus écrit dit de lui-même, recalculé depuis ses lignes."""
    sortie = pathlib.Path(sortie)
    convs, taches, scen = set(), collections.Counter(), collections.Counter()
    n_seq = cibles = jetons = jetons_cibles = 0
    longueurs, maxi, par_scen_jetons, par_scen_conv = [], 0, collections.Counter(), collections.defaultdict(set)
    origines, jet_orig = collections.Counter(), collections.Counter()
    tache_conv = collections.defaultdict(set)
    for x in v1.lire_jsonl(sortie / "corpus.jsonl"):
        n_seq += 1
        convs.add(x["id"])
        tache_conv[x["tache"]].add(x["id"])
        par_scen_conv[x["scenario"]].add(x["id"])
        cibles += len(x["cibles"])
        jetons += x["n"]
        jetons_cibles += x["n_cibles"]
        par_scen_jetons[x["scenario"]] += x["n_cibles"]
        maxi = max(maxi, x["n"])
        longueurs.append(x["n"])
        for (a, b), t in zip(x["cibles"], x["origines_cibles"]):
            origines[t] += 1
            jet_orig[t] += b - a
    return {"conversations": len(convs), "sequences": n_seq, "cibles": cibles, "jetons": jetons,
            "jetons_cibles": jetons_cibles, "longueur_max": maxi, "histogramme_longueurs": v1.histogramme(longueurs),
            "par_tache": {t: len(c) for t, c in sorted(tache_conv.items())},
            "par_scenario": {s: {"conversations": len(c), "jetons_cibles": par_scen_jetons[s]} for s, c in sorted(par_scen_conv.items())},
            "cibles_par_origine": dict(sorted(origines.items())), "jetons_cibles_par_origine": dict(sorted(jet_orig.items())),
            "ids": convs}


def construire(sortie=SORTIE, base=BASE_V2, retraits=RETRAITS, sha_retraits: str | None = RETRAITS_SHA256,
               epingles=EPINGLES_V2, manifeste_depot=MANIFESTE_DEPOT, manifeste_v2=v2.MANIFESTE_DEPOT) -> dict:
    sortie, base = pathlib.Path(sortie), pathlib.Path(base)
    if sortie.resolve() in (base.resolve(), v1.SORTIE.resolve()):
        raise Refus("le dossier du v1 ou du v2 n'est jamais une sortie du v3")
    sortie.mkdir(parents=True, exist_ok=True)
    verifier_base(base, epingles)
    ret = lire_retraits(retraits, sha_retraits)
    for f in ("construction.json", "porte.json", "provenance.json", "rejeu.json"):
        (sortie / f).unlink(missing_ok=True)
    comptes = {}
    for f in FICHIERS:
        g, e = filtrer(base / f, sortie / (f + ".tmp"), set(ret))
        comptes[f] = (g, e)
    for f in FICHIERS:
        os.replace(sortie / (f + ".tmp"), sortie / f)
    ef = effectifs(sortie)
    ids = ef.pop("ids")
    # le manifeste léger (depot) : celui du v2 sans les conversations retirées, entête mise à jour
    if manifeste_depot and pathlib.Path(manifeste_v2).exists():
        with open(manifeste_v2, encoding="utf-8") as f, open(manifeste_depot, "w", encoding="utf-8") as g:
            for n, ligne in enumerate(f):
                x = json.loads(ligne)
                if n == 0:
                    x = dict(x, conversations=len(ids), version="v3", base_v2_corpus_sha256=epingles["corpus"],
                             retraits_sha256=sha_retraits or v1.empreinte_fichier(retraits), retires=len(ret))
                    g.write(json.dumps(x, ensure_ascii=False) + "\n")
                elif x["id"] not in ret:
                    g.write(ligne if ligne.endswith("\n") else ligne + "\n")
    par_tache_v2 = collections.Counter(r["tache"] for r in v1.lire_jsonl(base / "source.jsonl"))
    retires_par_tache = collections.Counter(x["tache"] for x in ret.values())
    retires_par_scen = collections.Counter(x["scenario"] for x in ret.values())
    prov = {"etape": "provenance", "version": "v3", "base": "v2", "v2_corpus_sha256": epingles["corpus"],
            "v2_source_sha256": epingles["source"], "v2_relus_sha256": epingles["relus"],
            "retraits_sha256": v1.empreinte_fichier(retraits), "croisement_sha256": CROISEMENT_SHA256,
            "conversations_v2": sum(par_tache_v2.values()), "retraits": len(ret),
            "retraits_par_motif": dict(collections.Counter(m for x in ret.values() for m in x["motifs"])),
            "retraits_par_scenario": dict(sorted(retires_par_scen.items())),
            "retraits_par_tache": dict(sorted(retires_par_tache.items())),
            "conversations": ef["conversations"], "source_sha256": v1.empreinte_fichier(sortie / "source.jsonl")}
    json.dump(prov, open(sortie / "provenance.json", "w"), ensure_ascii=False, indent=1)
    r = {"etape": "construire", "version": "v3", **ef, "base_v2": {"conversations": sum(par_tache_v2.values())},
         "retraits": len(ret), "corpus_sha256": v1.empreinte_fichier(sortie / "corpus.jsonl"),
         "relus_sha256": v1.empreinte_fichier(sortie / "relus.jsonl"), "source_sha256": prov["source_sha256"],
         "lignes_ecartees": {f: e for f, (g, e) in comptes.items()}}
    json.dump(r, open(sortie / "construction.json", "w"), ensure_ascii=False, indent=1)
    # le rejeu à blanc du v2 (2 548 sur 2 548) vaut pour ses lignes, reprises à l'identique : écrit comme tel, jamais refait ici
    rv2 = json.load(open(base / "rejeu.json", encoding="utf-8"))
    rj = {"etape": "rejeu", "version": "v3", "herite_du_v2": True, "conversations": ef["conversations"],
          "reussies": ef["conversations"], "v2_conversations": rv2.get("conversations"), "v2_reussies": rv2.get("reussies"),
          "source_sha256": prov["source_sha256"], "relus_sha256": r["relus_sha256"]}
    json.dump(rj, open(sortie / "rejeu.json", "w"), ensure_ascii=False, indent=1)
    return r


# ───────────────────────────────────────────── 3. la porte
def juger(base_ok: dict, fichiers: dict, ret: dict, ef: dict, cons: dict, prov: dict, rej: dict, regles_gardees: dict,
          phrases: int, par_tache_v2: dict, ids_v2: set, epingles=EPINGLES_V2, sha_retraits: str | None = RETRAITS_SHA256,
          attendus: int | None = ATTENDUES_RETRAITS) -> dict:
    lignes, ok = [], True

    def ligne(nom, condition, obtenu, attendu="0 écart"):
        nonlocal ok
        ok = ok and bool(condition)
        lignes.append({"controle": nom, "ok": bool(condition), "obtenu": obtenu, "attendu": attendu})

    b = base_ok
    ligne("v3.base_v2_porte", b.get("porte_ok") is True, b.get("controles"), f"{V2_CONTROLES}/{V2_CONTROLES} passés")
    ligne("v3.base_v2_empreintes", b.get("empreintes") == epingles, b.get("empreintes"), epingles)
    ligne("v3.retraits_epingles", sha_retraits is None or fichiers.get("retraits_sha256") == sha_retraits,
          fichiers.get("retraits_sha256"), sha_retraits)
    ligne("v3.retraits_effectif", attendus is None or len(ret) == attendus, len(ret), attendus)
    ligne("v3.retraits_dans_v2", set(ret) <= ids_v2, len(set(ret) - ids_v2),
          "tous dans le v2")
    ligne("v3.retraits_motifs", all(x["motifs"] and set(x["motifs"]) <= {"deux_passes_graves", "regles_graves"} for x in ret.values()),
          sum(1 for x in ret.values() if not x["motifs"]), "chaque retrait a un motif connu")
    ligne("v3.retraits_sans_ajout", fichiers.get("lignes_en_trop") == 0, fichiers.get("lignes_en_trop"), "aucune ligne qui ne soit du v2")
    for f in FICHIERS:
        ligne(f"v3.{f}_lignes_du_v2", fichiers.get(f"{f}_ecarts") == 0, f"{fichiers.get(f + '_ecarts')} écart(s) ; "
              f"{fichiers.get(f + '_gardees')} gardées, {fichiers.get(f + '_ecartees')} écartées", "0 écart : v2 moins les retraits, octet pour octet")
    ligne("v3.identifiants", ef["ids"] == fichiers.get("ids_source") == fichiers.get("ids_relus") and
          ef["ids"] == ids_v2 - set(ret),
          f"corpus {len(ef['ids'])}, source {len(fichiers.get('ids_source') or ())}, relus {len(fichiers.get('ids_relus') or ())}",
          "les mêmes : v2 moins les retraits")
    ligne("v3.effectif_conversations", ef["conversations"] == cons.get("conversations") == prov.get("conversations")
          == rej.get("conversations") == len(ids_v2) - len(ret),
          f"{ef['conversations']} / {cons.get('conversations')} / {prov.get('conversations')} / {rej.get('conversations')}",
          f"{len(ids_v2) - len(ret)} (v2 moins les retraits), partout")
    ligne("v3.effectifs_recalcules", all(ef[k] == cons.get(k) for k in ("sequences", "cibles", "jetons", "jetons_cibles", "longueur_max",
                                                                          "par_tache", "par_scenario", "cibles_par_origine",
                                                                          "jetons_cibles_par_origine")),
          {k: (ef[k], cons.get(k)) for k in ("sequences", "cibles", "jetons_cibles") if ef[k] != cons.get(k)}, "construction = fichier")
    ligne("v3.empreintes_fichiers", fichiers.get("corpus_sha256") == cons.get("corpus_sha256") and fichiers.get("relus_sha256")
          == cons.get("relus_sha256") == rej.get("relus_sha256") and fichiers.get("source_sha256") == cons.get("source_sha256")
          == prov.get("source_sha256") == rej.get("source_sha256"),
          {k: str(fichiers.get(k))[:12] for k in ("corpus_sha256", "relus_sha256", "source_sha256")}, "fichier = construction = provenance = rejeu")
    ligne("v3.couverture_tache_minimum", all(n >= MIN_PAR_TACHE for n in ef["par_tache"].values()),
          {t: n for t, n in ef["par_tache"].items() if n < MIN_PAR_TACHE}, f"toute tâche ≥ {MIN_PAR_TACHE} conversations")
    v2_taches = dict(par_tache_v2)
    ligne("v3.couverture_tache_complete", set(ef["par_tache"]) == set(v2_taches), sorted(set(v2_taches) ^ set(ef["par_tache"]))[:5],
          "aucune tâche perdue")
    ligne("v3.couverture_retraits_par_tache", all(ef["par_tache"].get(t, 0) == n - sum(1 for x in ret.values() if x["tache"] == t)
                                                   for t, n in v2_taches.items()),
          "voir construction.json", "effectif par tâche = v2 moins ses retraits")
    ligne("v3.sans_signal_grave", not regles_gardees, f"{len(regles_gardees)} conversation(s) gardée(s) avec un signal grave",
          "0 : les règles graves ne voient plus rien")
    ligne("v3.phrase_deblocage_absente", phrases == 0, phrases, 0)
    ligne("v3.longueur_max", 0 < ef["longueur_max"] <= v1.LONGUEUR_MAX, ef["longueur_max"], f"≤ {v1.LONGUEUR_MAX}")
    ligne("v3.rejeu_herite", rej.get("herite_du_v2") is True and rej.get("v2_reussies") == rej.get("v2_conversations") and
          rej.get("reussies") == rej.get("conversations"), f"{rej.get('v2_reussies')}/{rej.get('v2_conversations')} au v2",
          "rejeu du v2 tout réussi, lignes reprises à l'identique")
    ligne("v3.origines", set(ef["cibles_par_origine"]) <= set(v2.ORIGINES) and sum(ef["cibles_par_origine"].values()) == ef["cibles"],
          ef["cibles_par_origine"], "origines connues, somme = cibles")
    ligne("v3.version", prov.get("version") == cons.get("version") == rej.get("version") == "v3",
          f"{prov.get('version')} / {cons.get('version')} / {rej.get('version')}", "v3 partout")
    ligne("v3.fichiers_stables", fichiers.get("stables") is True, fichiers.get("stables"), "fichiers inchangés pendant la porte")
    return {"ok": ok, "controles": lignes}


def comparer(base: pathlib.Path, sortie: pathlib.Path, f: str, retires: set) -> dict:
    """v3 = v2 sans les retraits, ligne à ligne, octet pour octet, dans l'ordre."""
    ecarts, gardees, ecartees, exemples = 0, 0, 0, []
    ids = set()
    with open(base / f, "rb") as a, open(sortie / f, "rb") as b:
        for la in a:
            if not la.strip():
                continue
            i = json.loads(la)["id"]
            if i in retires:
                ecartees += 1
                continue
            lb = b.readline()
            gardees += 1
            ids.add(i)
            if lb != la:
                ecarts += 1
                if len(exemples) < 3:
                    exemples.append(i)
        reste = sum(1 for lb in b if lb.strip())
    return {"ecarts": ecarts + reste, "gardees": gardees, "ecartees": ecartees, "en_trop": reste, "ids": ids, "exemples": exemples}


def porte(sortie=SORTIE, base=BASE_V2, retraits=RETRAITS, sha_retraits: str | None = RETRAITS_SHA256, epingles=EPINGLES_V2,
          attendus: int | None = ATTENDUES_RETRAITS, verifier_regles: bool = True) -> dict:
    sortie, base = pathlib.Path(sortie), pathlib.Path(base)
    lire = lambda n: json.load(open(sortie / n)) if (sortie / n).exists() else {}   # noqa: E731
    avant = {f: v1.empreinte_fichier(sortie / f) for f in FICHIERS}
    pv2 = json.load(open(base / "porte.json", encoding="utf-8"))
    base_ok = {"porte_ok": pv2.get("ok") is True and all(c.get("ok") for c in pv2.get("controles") or []) and
               len(pv2.get("controles") or []) == V2_CONTROLES, "controles": f"{sum(1 for c in pv2.get('controles') or [] if c.get('ok'))}/{len(pv2.get('controles') or [])}",
               "empreintes": {c: v1.empreinte_fichier(base / f) for c, f in (("corpus", "corpus.jsonl"), ("source", "source.jsonl"), ("relus", "relus.jsonl"))}}
    ret = {x["id"]: x for x in v1.lire_jsonl(retraits)}
    src_v2 = list(v1.lire_jsonl(base / "source.jsonl"))
    par_tache_v2 = collections.Counter(r["tache"] for r in src_v2)
    ids_v2 = {r["id"] for r in src_v2}
    fichiers: dict = {"retraits_sha256": v1.empreinte_fichier(retraits), "lignes_en_trop": 0}
    cmp_ = {f: comparer(base, sortie, f, set(ret)) for f in FICHIERS}
    for f, c in cmp_.items():
        fichiers[f + "_ecarts"], fichiers[f + "_gardees"], fichiers[f + "_ecartees"] = c["ecarts"], c["gardees"], c["ecartees"]
        fichiers["lignes_en_trop"] += c["en_trop"]
    fichiers["ids_source"], fichiers["ids_relus"] = cmp_["source.jsonl"]["ids"], cmp_["relus.jsonl"]["ids"]
    fichiers.update(corpus_sha256=avant["corpus.jsonl"], relus_sha256=avant["relus.jsonl"], source_sha256=avant["source.jsonl"])
    ef = effectifs(sortie)
    gardees_regles = {}
    if verifier_regles:
        gardees_regles = signaux_graves(sortie / "source.jsonl")
    phrases = sum(1 for r in v1.lire_jsonl(sortie / "source.jsonl") if v2.phrases_fausses(r))
    fichiers["stables"] = avant == {f: v1.empreinte_fichier(sortie / f) for f in FICHIERS}
    r = juger(base_ok, fichiers, ret, ef, lire("construction.json"), lire("provenance.json"), lire("rejeu.json"), gardees_regles,
              phrases, par_tache_v2, ids_v2, epingles=epingles, sha_retraits=sha_retraits, attendus=attendus)
    json.dump(r, open(sortie / "porte.json", "w"), ensure_ascii=False, indent=1)
    return r


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("etape", choices=("retraits", "construire", "porte"))
    p.add_argument("--sortie", default=str(SORTIE))
    a = p.parse_args(argv)
    if pathlib.Path(a.sortie).resolve() in (v1.SORTIE.resolve(), BASE_V2.resolve()):
        print("le dossier du v1 ou du v2 n'est jamais une sortie du v3", file=sys.stderr)
        return 2
    try:
        if a.etape == "retraits":
            lignes, gardes = calculer_retraits()
            sha = ecrire_retraits(lignes)
            print(json.dumps({"retraits": len(lignes), "sha256": sha, "gardes_pour_la_couverture": gardes,
                              "par_scenario": dict(collections.Counter(x["scenario"] for x in lignes))}, ensure_ascii=False, indent=1))
            return 0
        import fcntl
        pathlib.Path(a.sortie).mkdir(parents=True, exist_ok=True)
        verrou = open(pathlib.Path(a.sortie) / ".verrou", "w")
        try:
            fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"une autre étape tourne déjà sur {a.sortie} : arrêt", file=sys.stderr)
            return 3
        if a.etape == "construire":
            r = construire(pathlib.Path(a.sortie))
            print(json.dumps({k: v for k, v in r.items() if k not in ("par_tache", "histogramme_longueurs")}, ensure_ascii=False))
            return 0
        r = porte(pathlib.Path(a.sortie))
        for x in r["controles"]:
            if not x["ok"]:
                print(f"ÉCHEC {x['controle']} : {x['obtenu']} (attendu {x['attendu']})")
        print("PORTE V3 " + ("PASSÉE" if r["ok"] else "FERMÉE") + f" ({sum(x['ok'] for x in r['controles'])}/{len(r['controles'])})")
        return 0 if r["ok"] else 1
    except Refus as e:
        print(f"REFUS : {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
