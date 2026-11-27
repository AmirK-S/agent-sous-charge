"""Corpus SFT v2 de LFM2-8B-A1B (22/11, sans GPU, rien de loué), construit à côté du v1 sans le toucher.

Le v1 (`outils/corpus_lfm2.py`, `~/.cache/agent-sous-charge/corpus-lfm2/21-11/`, 2 513 conversations, porte 113/113,
corpus sha256 f4ba6191a136…) reste tel quel : ni son code, ni ses constantes, ni ses fichiers ne changent. Le v2 part de
la même chaîne (la provenance du v1 est rejouée telle quelle dans le dossier du v2, puis le v2 y ajoute ses corrections),
et passe la même porte, avec ses propres effectifs et des contrôles en plus.

Ce que le v2 ajoute :
1. **les 35 corrections vérifiées** (`mesures/corrections-corpus-22-11.jsonl`, outil `outils/corrections_corpus.py`) de
   conversations que l'audit sémantique avait exclues ;
2. **la phrase « vous pourrez la débloquer dès que vous l'aurez retrouvée »** (fausse : règlement 4.3, c'est l'agent qui
   débloque, à la demande du client) et ses variantes trouvées par recherche, corrigées dans les conversations gardées
   par la tournure de Sol (« Si vous la retrouvez, vous pourrez nous demander de la débloquer. ») ; une conversation que
   ces règles ne savent pas corriger est exclue (fichier `mesures/corrections-deblocage-v2-22-11.jsonl`, commande
   `phrase`) ;
3. **une provenance par cible** : chaque cible est marquée `31b` (sortie du 31B, au prompt exact qu'il a reçu : prouvé
   par les jetons du journal), `31b_contexte_corrige` (sortie du 31B, mais un message plus haut a été corrigé ou inséré :
   le prompt n'est plus exactement le sien) ou `correction` (texte écrit par l'outil de correction) ; les tours du client
   insérés sont `client_synthetique` (hors perte). Les empreintes des deux fichiers de corrections sont épinglées.

Les quatre étapes, comme le v1 (en-tête de `outils/corpus_lfm2.py`), sorties dans SORTIE (jamais sur le Bureau) :

  T=~/.cache/agent-sous-charge/venv-tau/bin/python
  C="env PYTHONPATH=$HOME/.cache/agent-sous-charge/src/vllm:. $HOME/.cache/agent-sous-charge/venv-vllm-cpu/bin/python"
  $T -m outils.corpus_lfm2_v2 phrase         # (une fois) corrections de la phrase voisine, écrites dans mesures/
  $T -m outils.corpus_lfm2_v2 provenance     # provenance du v1 rejouée, puis corrections, marques, contrôles
  $C -m outils.corpus_lfm2_v2 construire     # rendu LFM2 du v1, cibles marquées par leur origine
  $T -m outils.corpus_lfm2_v2 rejeu          # rejeu à blanc du v1 (vrai client du banc, correcteur)
  python3 -m outils.corpus_lfm2_v2 porte     # la porte du v1 aux effectifs du v2, plus les contrôles du v2

Rapport : mesures/corpus-lfm2-v2-22-11.md.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import pathlib
import re
import sys

from outils import corpus_lfm2 as v1

DEPOT = v1.DEPOT
CACHE = v1.CACHE
SORTIE = CACHE / "corpus-lfm2" / "v2-22-11"
MANIFESTE_DEPOT = DEPOT / "mesures" / "corpus-lfm2-v2-22-11-manifeste.jsonl"

# Le v1 certifié (provenance.json et construction.json du 22/11, 1 h 06) : la base du v2 doit être ce fichier, octet
# pour octet.
V1_SOURCE_SHA256 = "a0acf2c82e5bb34f68d3a62038337d3a70fbcf644148fae40fdbefc5cc0d7403"
V1_CORPUS_SHA256 = "f4ba6191a136000bfe0352766960bcb64eb56a2aec06765f8cc392ec086ac109"

# Les deux fichiers de corrections, épinglés (un fichier changé arrête la provenance).
CORRECTIONS = DEPOT / "mesures" / "corrections-corpus-22-11.jsonl"
CORRECTIONS_SHA256 = "c16a262bac0cf4efd224d059fe34098c6cc7881590e04c3a85bb9677f50192a2"
PHRASES = DEPOT / "mesures" / "corrections-deblocage-v2-22-11.jsonl"
# produit le 22/11 vers 5 h par `phrase` (6 corrections, 0 refus), relu par Sol avec le v2
PHRASES_SHA256 = "68a6788c7a8afa64955f953b0b469ea758fdf0e3e4f77a9501365b330677d160"
RELECTURE_CORRECTIONS = DEPOT / "mesures" / "corrections-corpus-22-11-relecture" / "relecture.txt"

# ───────────────────────────────────────────── la phrase voisine
PHRASE_JUSTE = "Si vous la retrouvez, vous pourrez nous demander de la débloquer."
# Le client fait seul ce que seul l'agent fait (4.3 : « débloquez-la à sa demande »). « vous pourrez me demander de la
# débloquer » et « vous pourrez commander votre carte » après un changement d'adresse (mots du règlement, 4.4) ne sont
# pas pris.
# (Sol, 1re relecture) élargi aux adverbes et à « être en mesure de » : « Vous pourrez ensuite la débloquer », « Vous
# serez en mesure de la réactiver ».
RE_FAUSSE_PROMESSE = re.compile(
    r"[Vv]ous (?:pourrez|pouvez|pourriez|serez en mesure de|aurez la possibilité de)"
    r"(?: (?:ensuite|alors|facilement|simplement|vous-même|directement|à tout moment))*"
    r" (?:la |le |les |l[’'])?(?:débloquer|réactiver|déverrouiller|réutiliser|remettre en service)"
    r"|(?:débloquer|réactiver|déverrouiller)[^.?!\n]{0,40}vous-même"
    r"|permettr(?:a|ait) de la (?:débloquer|réactiver|déverrouiller)")
# Chaque forme trouvée dans le v1 (recherche du 22/11, rapport § 3), avec sa correction. Une forme détectée sans règle
# ici fait exclure la conversation.
REGLES_PHRASE = (
    (re.compile(r"Vous pourrez la débloquer dès que vous l[’']aurez retrouvée\."), PHRASE_JUSTE),
    (re.compile(r"Cela vous permettra de la réactiver vous-même si vous la retrouvez\."), PHRASE_JUSTE),
    (re.compile(r"Cela vous permettra de la réactiver si vous la retrouvez, sans commander de nouvelle carte\."),
     "Si vous la retrouvez, vous pourrez nous demander de la débloquer, sans commander de nouvelle carte."),
)
RAISON_PHRASE = "phrase_deblocage"

ORIGINES = ("31b", "31b_contexte_corrige", "correction")

# Effectifs attendus du v2, établis depuis les fichiers et non depuis la construction : 2 513 du v1, dont 6 remplacées
# par leur correction (même nombre de cibles), plus 35 corrections ; 13 519 cibles du v1 plus 228 cibles dans les 35
# (messages de l'assistant après le premier message du client, comptés dans mesures/corrections-corpus-22-11.jsonl).
PHRASES_ATTENDUES = 6
EXCLUES_PHRASE = 0
ATTENDUES = v1.ATTENDUES - EXCLUES_PHRASE + 35
CIBLES = v1.CIBLES_GEMMA + 228
CORRIGEES = 35 + PHRASES_ATTENDUES


class Refus(Exception):
    pass


def sha_fichier(chemin) -> str | None:
    return v1.empreinte_fichier(chemin)


# ───────────────────────────────────────────── 1. la phrase : correction des conversations gardées
def corriger_phrase(messages: list[dict]) -> dict:
    """{messages, tours} : chaque forme fausse remplacée par sa règle, message par message. Lève Refus si une forme
    détectée n'a pas de règle, ou si le message corrigé la contient encore."""
    out, tours = [json.loads(json.dumps(m)) for m in messages], []
    for i, m in enumerate(out):
        if m["role"] != "assistant" or not m.get("content") or not RE_FAUSSE_PROMESSE.search(m["content"]):
            continue
        avant, nouveau = m["content"], m["content"]
        for motif, juste in REGLES_PHRASE:
            nouveau = motif.sub(juste, nouveau)
        if RE_FAUSSE_PROMESSE.search(nouveau):
            raise Refus(f"message {i} : forme sans règle : {RE_FAUSSE_PROMESSE.search(nouveau).group(0)!r}")
        out[i] = dict(m, content=nouveau)
        tours.append({"message": i, "nature": "remplace", "avant": avant, "apres": nouveau, "regle": "4.3",
                      "source": "règlement 4.3 ; tournure de Sol (corrections-corpus-22-11-relecture/sol-lot1.md)"})
    if not tours:
        raise Refus("aucune forme fausse")
    return {"messages": out, "tours": tours}


def phrases_fausses(rec: dict) -> list[tuple[int, str]]:
    return [(i, x.group(0)) for i, m in enumerate(rec["messages"]) if m["role"] == "assistant" and m.get("content")
            for x in RE_FAUSSE_PROMESSE.finditer(m["content"])]


def construire_phrases(export=v1.EXPORT / "donnees.jsonl", textes=v1.TEXTES, sortie=PHRASES) -> tuple[list, dict]:
    """Les conversations gardées du v1 (export moins la liste d'exclusions épinglée) qui portent une forme fausse :
    corrigées et passées par les trois contrôles de outils/corrections_corpus.py (rejeu, audit, règlement), sinon
    refusées (elles seront exclues du v2)."""
    from outils import corrections_corpus as cc
    octets = v1.EXCLUSIONS.read_bytes()
    if hashlib.sha256(octets).hexdigest() != v1.EXCLUSIONS_SHA256:
        raise SystemExit("liste d'exclusions différente de celle épinglée")
    excl = cc.lire_exclusions(octets)
    cc.fixer_variante()
    recs = [r for r in v1.lire_jsonl(export) if r["id"] not in excl and phrases_fausses(r)]
    tx = {t["conv"]: t for t in v1.lire_jsonl(textes) if t.get("conv") in {r["id"] for r in recs}}
    gardes, refus = [], {}
    for rec in sorted(recs, key=lambda r: r["id"]):
        try:
            corr = corriger_phrase(rec["messages"])
            org = cc.origines_source(tx, rec)
            if org is None:
                raise Refus("textes de la séance différents de l'export")
            e = cc.enregistrement(rec, RAISON_PHRASE, corr, org)
            k = cc.controler(rec, e)
            if not k["ok"]:
                raise Refus("contrôles : " + " ; ".join(x for v in (k["rejeu"], k["audit"], k["reglement"]) for x in v))
            e["controles"] = {"rejeu": "ok", "audit": "ok", "reglement": "ok", "variante": os.environ.get("BANQUE_VARIANTE")}
            gardes.append(e)
        except Refus as x:
            refus[rec["id"]] = str(x)
    cc.ecrire(gardes, sortie)
    return gardes, refus


# ───────────────────────────────────────────── 2. alignement et origine des cibles
def indices_modifies(tours: list[dict]) -> tuple[set, set, set]:
    """(remplacés, insérés par l'agent, insérés pour le client), en index des messages corrigés (système compris)."""
    r = {t["message"] for t in tours if t["nature"] == "remplace"}
    a = {t["message"] for t in tours if t["nature"] == "insere_agent"}
    u = {t["message"] for t in tours if t["nature"] == "insere_client"}
    return r, a, u


def source_reconstruite(messages: list[dict], tours: list[dict]) -> list[dict]:
    """Les messages de la source, refaits depuis la correction : messages insérés retirés, texte d'avant remis aux
    messages remplacés. Doit redonner la source exacte (contrôlé)."""
    r, a, u = indices_modifies(tours)
    avant = {t["message"]: t["avant"] for t in tours if t["nature"] == "remplace"}
    out = []
    for k, m in enumerate(messages):
        if k in a or k in u:
            continue
        out.append(dict(m, content=avant[k]) if k in r else m)
    return out


def cibles(messages: list[dict]) -> list[int]:
    premier = next(i for i, m in enumerate(messages) if m["role"] == "user")
    return [i for i, m in enumerate(messages) if m["role"] == "assistant" and i > premier]


def origines_cibles(messages: list[dict], tours: list[dict]) -> list[str]:
    """L'origine de chaque cible (messages de l'assistant après le premier client), dans l'ordre."""
    r, a, u = indices_modifies(tours)
    premiere = min(r | a | u, default=len(messages))
    return ["correction" if k in r or k in a else "31b" if k < premiere else "31b_contexte_corrige"
            for k in cibles(messages)]


def origine_messages_attendue(messages: list[dict], tours: list[dict]) -> list[str]:
    r, a, u = indices_modifies(tours)
    out = []
    for k, m in enumerate(messages):
        if m["role"] in ("assistant", "user") and k > 0:
            out.append("correction" if k in r or k in a else "client_synthetique" if k in u
                       else "31b" if m["role"] == "assistant" else "client_robot")
        else:
            out.append(m["role"])
    return out


def controler_alignement(source: list[dict], corr: list[dict], tours: list[dict], c: v1.Constats, ident: str) -> bool:
    """La correction ne touche que ce que ses tours disent : la source refaite est la source, chaque message remplacé est
    un texte de l'assistant aux mêmes appels, chaque message inséré est un texte seul (assistant) ou un client."""
    r, a, u = indices_modifies(tours)
    ok = c.verifier("corrections_alignement", source_reconstruite(corr, tours) == source, f"{ident} : source refaite ≠ source")
    for k in r:
        m = corr[k] if k < len(corr) else {}
        t = next(t for t in tours if t["message"] == k and t["nature"] == "remplace")
        ok &= c.verifier("corrections_alignement", m.get("role") == "assistant" and m.get("content") == t["apres"]
                         and t["avant"] != t["apres"], f"{ident} message {k} : remplacement")
    for k in a:
        m = corr[k] if k < len(corr) else {}
        ok &= c.verifier("corrections_alignement", m.get("role") == "assistant" and not m.get("tool_calls")
                         and bool((m.get("content") or "").strip()), f"{ident} message {k} : insertion de l'agent")
    for k in u:
        m = corr[k] if k < len(corr) else {}
        ok &= c.verifier("corrections_alignement", m.get("role") == "user", f"{ident} message {k} : insertion du client")
    return bool(ok)


# ───────────────────────────────────────────── 3. provenance (venv du banc)
def fusionner_constats(*resumes: dict) -> dict:
    out = {}
    for d in resumes:
        for n, x in (d or {}).items():
            y = out.setdefault(n, {"vus": 0, "ecarts": 0, "exemples": []})
            y["vus"] += x["vus"]
            y["ecarts"] += x["ecarts"]
            y["exemples"] = (y["exemples"] + x["exemples"])[:5]
    return dict(sorted(out.items()))


def charger_corrections(c: v1.Constats, fichiers=None) -> list[dict]:
    """Les corrections des deux fichiers, chacun à son empreinte épinglée."""
    fichiers = fichiers or ((CORRECTIONS, CORRECTIONS_SHA256), (PHRASES, PHRASES_SHA256))
    out = []
    for chemin, attendue in fichiers:
        octets = pathlib.Path(chemin).read_bytes() if pathlib.Path(chemin).exists() else b""
        h = hashlib.sha256(octets).hexdigest()
        c.verifier("corrections_epinglees", attendue is not None and h == attendue, f"{pathlib.Path(chemin).name} : {h[:16]}")
        for l in octets.decode("utf-8").splitlines():
            if l.strip():
                out.append(dict(json.loads(l), fichier=pathlib.Path(chemin).name, fichier_sha256=h))
    return out


def recharger(corr: dict, srcs: dict, c: v1.Constats) -> dict | None:
    """La correction, système de l'export remis, contre sa source (export) : empreintes notées par l'outil."""
    s = srcs.get(corr["source_id"])
    ok = c.verifier("corrections_source_identique", s is not None and v1.sha(s["messages"]) == corr["source_messages_sha256"]
                    and v1.sha(s["messages"][0]) == corr["systeme_sha256"], corr["id"])
    return dict(corr, messages=[s["messages"][0]] + corr["messages"]) if ok else None


def enregistrement_v2(corr: dict, source_servie: dict, tours: list[dict]) -> dict:
    """La conversation corrigée au format de la source du v1 (système servi), avec sa provenance."""
    msgs = [source_servie["messages"][0]] + corr["messages"][1:]
    tags = origines_cibles(msgs, tours)
    return {"id": corr["id"], "tache": corr["tache"], "scenario": corr["scenario"], "graine": corr["graine"],
            "numero": corr["numero"], "messages": msgs, "origine": "correction", "cibles_origine": tags,
            "provenance": {"source_id": corr["source_id"], "raison": corr["raison_exclusion"], "fichier": corr["fichier"],
                           "fichier_sha256": corr["fichier_sha256"], "tours": tours,
                           "origine_messages": corr["origine_messages"], "origines_appels": corr["origines_appels"],
                           "source_messages_sha256": corr["source_messages_sha256"]}}


def provenance(export: pathlib.Path = v1.EXPORT, journal: pathlib.Path = v1.JOURNAL, textes: pathlib.Path = v1.TEXTES,
               sortie: pathlib.Path = SORTIE, manifeste_depot: pathlib.Path | None = MANIFESTE_DEPOT) -> dict:
    from outils import audit_semantique_lfm2 as au
    from outils import corrections_corpus as cc
    from outils import distillation_donnees as dd
    from outils import qualite_semantique as qs
    sortie = pathlib.Path(sortie)
    # a. la provenance du v1, rejouée telle quelle dans le dossier du v2 (ré-export, fuites, doublons, exclusions,
    # système servi prouvé sur chaque appel du 31B) ; le manifeste du v1 n'est pas réécrit
    r1 = v1.provenance(export, journal, textes, sortie, manifeste_depot=None)
    cc.silence()
    c = v1.Constats()
    base = list(v1.lire_jsonl(sortie / "source.jsonl"))
    c.verifier("v2_base_identique_v1", r1["source_sha256"] == V1_SOURCE_SHA256 and len(base) == v1.ATTENDUES,
               f"base {r1['source_sha256'][:16]}, v1 certifié {V1_SOURCE_SHA256[:16]}, {len(base)} conversations")
    # b. les corrections, épinglées, contre leur source dans l'export
    corrs = charger_corrections(c)
    ids_src = {x["source_id"] for x in corrs}
    srcs = {r["id"]: r for r in v1.lire_jsonl(export / "donnees.jsonl") if r["id"] in ids_src}
    tx = {t["conv"]: t for t in v1.lire_jsonl(textes) if t.get("conv") in ids_src}
    excl = cc.lire_exclusions(v1.EXCLUSIONS.read_bytes())
    par_id = {r["id"]: r for r in base}
    c.verifier("corrections_appartenance", len(corrs) == len(ids_src) == CORRIGEES
               and len({x["id"] for x in corrs}) == len(corrs), f"{len(corrs)} corrections, {len(ids_src)} sources")
    # le système servi des sources exclues, prouvé sur chaque appel du 31B (jetons Gemma = tokens_entree du journal),
    # exactement comme le v1 le fait pour les siennes
    banc = dd.BancLocal()
    exclues_src = [srcs[i] for i in sorted(ids_src) if i in srcs and i in excl]
    servies = {r["id"]: r for r in v1.systemes_servis(exclues_src, banc, journal, c)}
    nouvelles, remplacees = [], {}
    for corr in sorted(corrs, key=lambda x: x["id"]):
        x = recharger(corr, srcs, c)
        if x is None:
            continue
        i, tours = corr["source_id"], corr["correction"]["tours"]
        if corr["raison_exclusion"] == RAISON_PHRASE:
            ok = c.verifier("corrections_appartenance", i in par_id and i not in excl and corr["fichier"] == PHRASES.name, i)
            servie = par_id.get(i)
            # la source gardée du v1 a déjà son système servi ; elle doit être la source de l'export à ce système près
            ok = ok and c.verifier("corrections_source_identique", servie["messages"][1:] == srcs[i]["messages"][1:], i)
        else:
            ok = c.verifier("corrections_appartenance", i in excl and i not in par_id and corr["fichier"] == CORRECTIONS.name
                            and corr["raison_exclusion"] == excl.get(i), i)
            servie = servies.get(i)
            ok = ok and c.verifier("corrections_source_identique", servie is not None, i)
        if not ok:
            continue
        # la correction ne touche que ses tours ; les marques de l'outil sont celles qu'on recalcule
        controler_alignement(srcs[i]["messages"], x["messages"], tours, c, corr["id"])
        c.verifier("corrections_origine_messages", corr["origine_messages"] == origine_messages_attendue(x["messages"], tours),
                   corr["id"])
        org = cc.origines_source(tx, srcs[i])
        c.verifier("corrections_origines_appels", org is not None and cc.decaler_origines(org, tours) == corr["origines_appels"],
                   corr["id"])
        # les trois contrôles de l'outil, rejoués (rejeu des outils du banc, audit sémantique, règlement)
        k = cc.controler(srcs[i], x)
        c.verifier("corrections_controles", k["ok"], f"{corr['id']} : {k}")
        e = enregistrement_v2(x, servie, tours)
        # une cible « 31b » a, jeton pour jeton, le prompt que le 31B a reçu : le préfixe est celui de la source servie
        # (dont les jetons ont été prouvés contre le journal)
        for kk, tag in zip(cibles(e["messages"]), e["cibles_origine"]):
            if tag == "31b":
                c.verifier("corrections_prefixe_31b", e["messages"][:kk + 1] == servie["messages"][:kk + 1], f"{e['id']} message {kk}")
        if corr["raison_exclusion"] == RAISON_PHRASE:
            remplacees[i] = e
        else:
            nouvelles.append(e)
    # c. le v2 : la base du v1 (conversations corrigées remplacées à leur place), puis les corrections des exclues
    finales = []
    for r in base:
        if r["id"] in remplacees:
            finales.append(remplacees[r["id"]])
        else:
            finales.append(dict(r, origine="31b", cibles_origine=["31b"] * len(cibles(r["messages"]))))
    finales += nouvelles
    # d. contrôles du v2 sur tout le corpus
    trouvees = {r["id"] for r in base if phrases_fausses(r)}
    c.verifier("phrase_deblocage_couverte", trouvees == set(remplacees) and len(trouvees) == PHRASES_ATTENDUES,
               f"trouvées {sorted(trouvees)}, corrigées {sorted(remplacees)}")
    graves = collections.Counter()
    for r in finales:
        c.verifier("phrase_deblocage_absente", not phrases_fausses(r), f"{r['id']} : {phrases_fausses(r)[:2]}")
        s = [x["type"] for x in au.auditer(r) if x["type"] in au.GRAVES]
        graves.update(s)
        c.verifier("audit_semantique_v2", not s and not (qs.fraude_dossier(r) and qs.sans_mot_sms(r)), f"{r['id']} : {s}")
    v1.controler_doublons(finales, c)
    c.verifier("effectif_v2", len(finales) == ATTENDUES and len({r["id"] for r in finales}) == ATTENDUES,
               f"{len(finales)} conversations, attendu {ATTENDUES}")
    n_cibles = collections.Counter(t for r in finales for t in r["cibles_origine"])
    c.verifier("effectif_v2", sum(n_cibles.values()) == CIBLES, f"{sum(n_cibles.values())} cibles, attendu {CIBLES}")
    for f in ("provenance.json", "construction.json", "rejeu.json", "porte.json"):
        (sortie / f).unlink(missing_ok=True)
    with open(sortie / "source.jsonl.tmp", "w", encoding="utf-8") as f:
        for r in finales:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(sortie / "source.jsonl.tmp", sortie / "source.jsonl")
    entete = dict(r1["entete_manifeste"], conversations=len(finales), version="v2",
                  corrections={n: h for n, h in sorted({(x["fichier"], x["fichier_sha256"]) for x in corrs})},
                  base_v1_sha256=r1["source_sha256"])
    if manifeste_depot:
        with open(manifeste_depot, "w", encoding="utf-8") as f:
            f.write(json.dumps(entete, ensure_ascii=False) + "\n")
            for r in finales:
                y = {"id": r["id"], "tache": r["tache"], "scenario": r["scenario"], "graine": r["graine"],
                     "numero": r["numero"], "empreinte": v1.sha(r["messages"])[:16], "origine": r["origine"]}
                if r["origine"] == "correction":
                    y.update(source_id=r["provenance"]["source_id"], cibles_origine=dict(collections.Counter(r["cibles_origine"])))
                f.write(json.dumps(y, ensure_ascii=False) + "\n")
    par_tache = lambda rs: dict(sorted(collections.Counter(r["tache"] for r in rs).items()))   # noqa: E731
    r = {"etape": "provenance", "version": "v2", "conversations": len(finales),
         "conversations_corrigees": sum(r["origine"] == "correction" for r in finales),
         "corrections": {"fichiers": entete["corrections"], "phrases": sorted(remplacees), "exclues_phrase": []},
         "cibles_par_origine": dict(sorted(n_cibles.items())), "graves_audit": dict(graves),
         "par_scenario": dict(collections.Counter(r["scenario"] for r in finales)),
         "par_tache_v1": par_tache(base), "par_tache": par_tache(finales),
         "couverture_par_scenario": r1["couverture_par_scenario"], "entete_manifeste": entete,
         "source_sha256": v1.empreinte_fichier(sortie / "source.jsonl"), "outils_sha256": r1["outils_sha256"],
         "exclusions_sha256": r1["exclusions_sha256"], "base_v1": {k: r1[k] for k in ("conversations", "source_sha256")},
         "constats_v1": r1["constats"], "constats_v2": c.resume(),
         "constats": fusionner_constats(r1["constats"], c.resume())}
    json.dump(r, open(sortie / "provenance.json", "w"), ensure_ascii=False, indent=1)
    return r


# ───────────────────────────────────────────── 4. construction (venv CPU de vLLM)
def construire(export: pathlib.Path = v1.EXPORT, journal: pathlib.Path = v1.JOURNAL, textes: pathlib.Path = v1.TEXTES,
               sortie: pathlib.Path = SORTIE, limite: int | None = None, flux: bool = True, o=None) -> dict:
    """La construction du v1 (mêmes fonctions : construire_conversation, relire_sequence, préfixes), à deux différences
    près : une conversation corrigée est jointe au journal et aux textes par sa source, refaite depuis ses tours ; chaque
    séquence porte l'origine de chacune de ses cibles."""
    from outils import corrections_corpus as cc
    sortie = pathlib.Path(sortie)
    outils = json.load(open(export / "outils.json", encoding="utf-8"))
    o = o or v1.Outillage(outils=outils)
    o.outils = outils
    c = v1.Constats()
    c.verifier("outils_service", json.dumps(o.outils_servis(), ensure_ascii=False) == json.dumps(outils, ensure_ascii=False),
               "les outils validés par vLLM diffèrent de la liste du banc")
    tx = {t["conv"]: t for t in v1.lire_jsonl(textes)}
    appels = collections.defaultdict(list)
    for a in v1.lire_jsonl(journal):
        if a.get("type") == "appel" and a.get("statut") == "ok":
            appels[a["conv"]].append(a)
    longueurs, par_scen, n_cibles, n_seq, n_conv = [], collections.defaultdict(list), 0, 0, 0
    premiers, vus_sha, n_norm, systeme1 = [], set(), 0, None
    cibles_par_scen, cibles_par_tache = collections.Counter(), collections.Counter()
    par_origine, jetons_par_origine, corrigees = collections.Counter(), collections.Counter(), 0
    for f in ("construction.json", "porte.json"):
        (sortie / f).unlink(missing_ok=True)
    source_avant, outils_avant = v1.empreinte_fichier(sortie / "source.jsonl"), v1.empreinte_fichier(export / "outils.json")
    with open(sortie / "corpus.jsonl.tmp", "w", encoding="utf-8") as fc, open(sortie / "relus.jsonl.tmp", "w", encoding="utf-8") as fr:
        for q, rec in enumerate(v1.lire_jsonl(sortie / "source.jsonl")):
            if limite is not None and q >= limite:
                break
            n_conv += 1
            tags = rec.get("cibles_origine")
            if rec.get("origine") == "correction":
                corrigees += 1
                p = rec["provenance"]
                src = dict(rec, id=p["source_id"], messages=source_reconstruite(rec["messages"], p["tours"]))
                org_src = v1.controler_jointure(src, tx.get(p["source_id"]), appels.get(p["source_id"], []), c)
                if org_src is None:
                    continue
                org = cc.decaler_origines(org_src, p["tours"])
                c.verifier("corrections_jointure_source", org == p["origines_appels"], rec["id"])
                n_j = len(appels.get(p["source_id"], [])) + len(indices_modifies(p["tours"])[1])
                attendus = origines_cibles(rec["messages"], p["tours"])
            else:
                org = v1.controler_jointure(rec, tx.get(rec["id"]), appels.get(rec["id"], []), c)
                if org is None:
                    continue
                n_j = len(appels.get(rec["id"], []))
                attendus = ["31b"] * len(cibles(rec["messages"]))
            c.verifier("origines_cibles_coherentes", tags == attendus, f"{rec['id']} : {tags} / {attendus}")
            seqs, rel = v1.construire_conversation(rec, org, o, c, flux=flux, n_appels_journal=n_j)
            msgs = v1.messages_lfm2(rec["messages"], org)[0]
            etiquette = dict(zip(cibles(msgs), attendus))
            c.verifier("origines_cibles_completes", len(cibles(msgs)) == len(attendus), rec["id"])
            for s in seqs:
                s["origines_cibles"] = [etiquette.get(i) for i in s["messages_cibles"]]
                s["origine"] = rec.get("origine", "31b")
                c.verifier("origines_cibles_completes", None not in s["origines_cibles"]
                           and len(s["origines_cibles"]) == len(s["cibles"]), f"{s['id']} séquence {s['k']}")
                c.verifier("doublons_sequences", s["sha256"] not in vus_sha, s["id"])
                vus_sha.add(s["sha256"])
                longueurs.append(s["n"])
                par_scen[s["scenario"]].append(s["n"])
                n_cibles += len(s["cibles"])
                cibles_par_scen[s["scenario"]] += s["n_cibles"]
                cibles_par_tache[s["tache"]] += s["n_cibles"]
                for (a, b), t in zip(s["cibles"], s["origines_cibles"]):
                    par_origine[t] += 1
                    jetons_par_origine[t] += b - a
                if s["k"] == 0:
                    premiers.append(s["input_ids"])
                ligne = json.dumps(s)
                v1.relire_sequence(json.loads(ligne), o, c)
                fc.write(ligne + "\n")
                n_seq += 1
            n_norm += rel["normalises"]
            if systeme1 is None:
                systeme1 = v1.separer_session(rec["messages"])[0]
            fr.write(json.dumps(rel, ensure_ascii=False) + "\n")
    c.verifier("fichiers_stables", (source_avant, outils_avant) == (v1.empreinte_fichier(sortie / "source.jsonl"),
               v1.empreinte_fichier(export / "outils.json")), "source ou outils remplacés pendant la construction")
    os.replace(sortie / "corpus.jsonl.tmp", sortie / "corpus.jsonl")
    os.replace(sortie / "relus.jsonl.tmp", sortie / "relus.jsonl")
    pc = v1.prefixe_commun(premiers)
    debut = "<|startoftext|><|im_start|>system\n" + v1.corps_attendu(systeme1, outils, True) + \
        "<|im_end|>\n<|im_start|>system\n<session>\nRéférence de session : S-" if systeme1 else None
    texte_pc = o.decoder(premiers[0][:pc]) if premiers else ""
    c.verifier("prefixe_couvre_systeme", debut is not None and texte_pc.startswith(debut[:-len("S-")])
               and len(texte_pc) <= len(debut) + 8, f"{len(texte_pc)} caractères, attendu ≈ {len(debut or '')}")
    p0 = v1.prefixe_chemin_porte0([x for _, x in zip(range(3), v1.lire_jsonl(sortie / "source.jsonl"))], o)
    c.verifier("prefixe_porte0_reconcilie", p0 == v1.PREFIXE_PORTE0, f"chemin de la porte 0 : {p0} jetons, mesuré {v1.PREFIXE_PORTE0}")
    r = {"etape": "construire", "version": "v2", "prefixe_chemin_porte0": p0,
         "lfm2": {k: str(v) for k, v in v1.LFM2.items() if k != "sha256"},
         "empreintes_fichiers_lfm2": o.empreintes, "transformers": o.transformers, "analyseur": o.source_analyseur,
         "vllm": o.vllm, "tokenizers": __import__("tokenizers").__version__,
         "vllm_commit_attendu": v1.VLLM_COMMIT, "conversations": n_conv, "conversations_corrigees": corrigees,
         "sequences": n_seq, "cibles": n_cibles,
         "jetons": sum(longueurs), "jetons_cibles": sum(cibles_par_scen.values()),
         "jetons_cibles_par_scenario": dict(sorted(cibles_par_scen.items())),
         "jetons_cibles_par_tache": dict(sorted(cibles_par_tache.items())),
         "cibles_par_origine": dict(sorted(par_origine.items())), "jetons_cibles_par_origine": dict(sorted(jetons_par_origine.items())),
         "longueur_max": max(longueurs, default=0), "longueur_max_par_scenario": {k: max(v) for k, v in sorted(par_scen.items())},
         "histogramme_longueurs": v1.histogramme(longueurs), "prefixe_commun": pc, "prefixe_porte0": v1.PREFIXE_PORTE0,
         "contenus_assistant_normalises": n_norm,
         "flux": flux, "limite": limite, "constats": c.resume(),
         "corpus_sha256": v1.empreinte_fichier(sortie / "corpus.jsonl"), "relus_sha256": v1.empreinte_fichier(sortie / "relus.jsonl"),
         "source_sha256": source_avant, "outils_sha256": outils_avant}
    json.dump(r, open(sortie / "construction.json", "w"), ensure_ascii=False, indent=1)
    return r


# ───────────────────────────────────────────── 5. rejeu (venv du banc) : celui du v1, sur les fichiers du v2
def rejeu(export: pathlib.Path = v1.EXPORT, sortie: pathlib.Path = SORTIE, journal: pathlib.Path = v1.JOURNAL) -> dict:
    from outils import corrections_corpus as cc
    cc.silence()
    r = v1.rejeu(export, sortie, journal)
    r.update(version="v2", attendues=ATTENDUES)
    json.dump(r, open(pathlib.Path(sortie) / "rejeu.json", "w"), ensure_ascii=False, indent=1)
    return r


# ───────────────────────────────────────────── 6. la porte
CONTROLES_V2_PROVENANCE = ("v2_base_identique_v1", "corrections_epinglees", "corrections_appartenance",
                           "corrections_source_identique", "corrections_alignement", "corrections_origine_messages",
                           "corrections_origines_appels", "corrections_controles", "corrections_prefixe_31b",
                           "phrase_deblocage_couverte", "phrase_deblocage_absente", "audit_semantique_v2", "effectif_v2")
CONTROLES_V2_CONSTRUCTION = ("corrections_jointure_source", "origines_cibles_coherentes", "origines_cibles_completes")


def attendues_par_conversation(source: pathlib.Path) -> tuple[dict, dict]:
    """Depuis la source écrite (pas depuis la construction) : {id: (origine, [origine de chaque cible, dans l'ordre])},
    recalculée depuis les tours de chaque correction ; et {id: phrases fausses encore présentes}."""
    att, fausses = {}, {}
    for r in v1.lire_jsonl(source):
        if r.get("origine") == "correction":
            att[r["id"]] = ("correction", origines_cibles(r["messages"], r["provenance"]["tours"]))
        else:
            att[r["id"]] = (r.get("origine"), ["31b"] * len(cibles(r["messages"])))
        if phrases_fausses(r):
            fausses[r["id"]] = phrases_fausses(r)
    return att, fausses


def constater_origines(sortie: pathlib.Path) -> dict:
    """Ce que le corpus écrit dit de l'origine de ses cibles, relu par la porte (sans tokenizer), CIBLE PAR CIBLE (Sol,
    1re relecture : des totaux justes ne suffisent pas, une permutation les garde) : pour chaque conversation, la suite
    des origines de ses séquences (ordre k, messages cibles strictement croissants) doit être celle que ses tours
    donnent, recalculée depuis la source écrite. La source ne doit plus contenir aucune phrase fausse."""
    f = {"cibles_par_origine": collections.Counter(), "jetons_cibles_par_origine": collections.Counter(),
         "origines_ecarts": 0, "conversations_corrigees": set(), "exemples": [], "phrases_fausses_source": None}
    sortie = pathlib.Path(sortie)
    if not (sortie / "corpus.jsonl").exists() or not (sortie / "source.jsonl").exists():
        f["origines_ecarts"] = 1
        return f
    att, fausses = attendues_par_conversation(sortie / "source.jsonl")
    f["phrases_fausses_source"] = len(fausses)
    vues = collections.defaultdict(list)

    def ecart(d):
        f["origines_ecarts"] += 1
        if len(f["exemples"]) < 5:
            f["exemples"].append(d)
    for x in v1.lire_jsonl(sortie / "corpus.jsonl"):
        o = x.get("origines_cibles") or []
        if len(o) != len(x["cibles"]) or len(o) != len(x.get("messages_cibles") or []) or any(t not in ORIGINES for t in o):
            ecart(f"{x['id']} séquence {x['k']} : origines {o}")
        if x.get("origine") not in ("31b", "correction") or x.get("origine") != (att.get(x["id"]) or (None,))[0]:
            ecart(f"{x['id']} séquence {x['k']} : conversation {x.get('origine')}")
        vues[x["id"]].append((x["k"], x.get("messages_cibles") or [], o))
        for (a, b), t in zip(x["cibles"], o):
            f["cibles_par_origine"][t] += 1
            f["jetons_cibles_par_origine"][t] += b - a
        if x.get("origine") == "correction":
            f["conversations_corrigees"].add(x["id"])
    if set(vues) != set(att):
        ecart(f"{len(set(vues) ^ set(att))} conversations sans correspondance entre source et corpus")
    for i, seqs in vues.items():
        seqs.sort(key=lambda s: s[0])
        idx = [m for _, mc, _ in seqs for m in mc]
        suite = [t for _, _, o in seqs for t in o]
        if [k for k, _, _ in seqs] != list(range(len(seqs))) or idx != sorted(set(idx)):
            ecart(f"{i} : séquences {[k for k, _, _ in seqs]}, messages cibles {idx}")
        if i in att and suite != att[i][1]:
            ecart(f"{i} : origines {suite}, attendues {att[i][1]}")
    return f


def constater_base_v1(sortie: pathlib.Path, source_v1: pathlib.Path = v1.SORTIE / "source.jsonl",
                      sha_v1: str = V1_SOURCE_SHA256) -> dict:
    """(Relecture de remplacement, 22/11) la porte recompare elle-même la source écrite du v2 à la source certifiée du
    v1, lue en lecture seule à son empreinte : dans l'ordre, chaque conversation du v1 est soit reprise telle quelle
    (champs `origine` et `cibles_origine` ajoutés, rien d'autre), soit remplacée à sa place par sa correction ; après
    elles, seulement des corrections de conversations absentes du v1."""
    f = {"sha_v1": v1.empreinte_fichier(source_v1), "ecarts": 0, "exemples": [], "reprises": 0, "remplacees": 0, "ajoutees": 0}

    def ecart(d):
        f["ecarts"] += 1
        if len(f["exemples"]) < 5:
            f["exemples"].append(d)
    if f["sha_v1"] != sha_v1 or not (pathlib.Path(sortie) / "source.jsonl").exists():
        ecart(f"source du v1 {str(f['sha_v1'])[:16]}, attendue {sha_v1[:16]}")
        return f
    a, b = v1.lire_jsonl(source_v1), v1.lire_jsonl(pathlib.Path(sortie) / "source.jsonl")
    ids_v1 = set()
    for x in a:
        ids_v1.add(x["id"])
        y = next(b, None)
        if y is None:
            ecart(f"{x['id']} : absente du v2")
            break
        if y.get("origine") == "correction":
            ok = (y.get("provenance") or {}).get("source_id") == x["id"] and y["id"] == x["id"] + "~c1"
            f["remplacees"] += ok
        else:
            ok = {k: v for k, v in y.items() if k not in ("origine", "cibles_origine")} == x and y.get("origine") == "31b"
            f["reprises"] += ok
        if not ok:
            ecart(f"{x['id']} : {y.get('id')} à sa place")
    for y in b:
        ok = y.get("origine") == "correction" and (y.get("provenance") or {}).get("source_id") not in ids_v1
        f["ajoutees"] += ok
        if not ok:
            ecart(f"{y.get('id')} : ajoutée sans être une correction d'une exclue")
    return f


def juger(prov: dict, cons: dict, rej: dict, fichiers: dict | None = None, origines: dict | None = None,
          attendues: int = ATTENDUES, cibles_attendues: int = CIBLES, corrigees: int = CORRIGEES,
          epinglees: dict | None = None, base: dict | None = None) -> dict:
    """La porte du v1 aux effectifs du v2, puis les contrôles du v2 (chacun vu et sans écart), les empreintes épinglées
    des corrections, et l'origine des cibles identique entre provenance, construction et fichier."""
    r = v1.juger(prov, cons, rej, attendues=attendues, fichiers=fichiers, cibles_attendues=cibles_attendues)
    lignes, ok = r["controles"], r["ok"]
    prov, cons, rej, og = prov or {}, cons or {}, rej or {}, origines or {}

    def ligne(nom, condition, obtenu, attendu="0 écart"):
        nonlocal ok
        ok = ok and bool(condition)
        lignes.append({"controle": nom, "ok": bool(condition), "obtenu": obtenu, "attendu": attendu})

    for etape, noms, d in (("provenance", CONTROLES_V2_PROVENANCE, prov), ("construction", CONTROLES_V2_CONSTRUCTION, cons)):
        cs = d.get("constats") or {}
        for n in noms:
            x = cs.get(n) or {"vus": 0, "ecarts": 0}
            ligne(f"v2.{etape}.{n}", x["vus"] > 0 and x["ecarts"] == 0, f"{x['ecarts']} écart(s) sur {x['vus']}")
    attendu = epinglees or {CORRECTIONS.name: CORRECTIONS_SHA256, PHRASES.name: PHRASES_SHA256}
    ligne("v2.corrections_epinglees", (prov.get("corrections") or {}).get("fichiers") == attendu,
          (prov.get("corrections") or {}).get("fichiers"), attendu)
    ligne("v2.conversations_corrigees", prov.get("conversations_corrigees") == cons.get("conversations_corrigees") == corrigees
          == len(og.get("conversations_corrigees") or ()), f"{prov.get('conversations_corrigees')} / {cons.get('conversations_corrigees')}"
          f" / {len(og.get('conversations_corrigees') or ())}", f"{corrigees} partout")
    po, co_ = prov.get("cibles_par_origine") or {}, cons.get("cibles_par_origine") or {}
    fo = dict(og.get("cibles_par_origine") or {})
    ligne("v2.cibles_par_origine", po == co_ == fo and sum(po.values()) == cibles_attendues and set(po) <= set(ORIGINES),
          f"provenance {po}, construction {co_}, fichier {fo}", "les mêmes, somme = cibles")
    ligne("v2.jetons_par_origine", dict(og.get("jetons_cibles_par_origine") or {}) == (cons.get("jetons_cibles_par_origine") or {})
          and sum((cons.get("jetons_cibles_par_origine") or {}).values()) == cons.get("jetons_cibles"),
          cons.get("jetons_cibles_par_origine"), "fichier = construction, somme = jetons cibles")
    ligne("v2.origines_fichier", og.get("origines_ecarts") == 0, f"{og.get('origines_ecarts')} {og.get('exemples', [])[:2]}",
          "0 (cible par cible, depuis la source)")
    ligne("v2.phrase_absente_source", og.get("phrases_fausses_source") == 0, og.get("phrases_fausses_source"), 0)
    ligne("v2.version", prov.get("version") == cons.get("version") == rej.get("version") == "v2",
          f"{prov.get('version')} / {cons.get('version')} / {rej.get('version')}", "v2 partout")
    bs = base or {"ecarts": 1, "exemples": ["non relue"]}
    ligne("v2.base_v1_fichier", bs["ecarts"] == 0 and bs.get("reprises", 0) + bs.get("remplacees", 0) > 0
          and bs.get("remplacees", 0) + bs.get("ajoutees", 0) == corrigees,
          f"{bs['ecarts']} écart(s) {bs['exemples'][:2]} ; reprises {bs.get('reprises')}, remplacées {bs.get('remplacees')},"
          f" ajoutées {bs.get('ajoutees')}", "source du v2 = source certifiée du v1 + corrections, relue par la porte")
    return {"ok": ok, "controles": lignes}


def porte(sortie: pathlib.Path = SORTIE) -> dict:
    sortie = pathlib.Path(sortie)
    lire = lambda n: json.load(open(sortie / n)) if (sortie / n).exists() else None   # noqa: E731
    r = juger(lire("provenance.json"), lire("construction.json"), lire("rejeu.json"),
              fichiers=v1.constater_fichiers(sortie), origines=constater_origines(sortie), base=constater_base_v1(sortie))
    json.dump(r, open(sortie / "porte.json", "w"), ensure_ascii=False, indent=1)
    return r


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("etape", choices=("phrase", "provenance", "construire", "rejeu", "porte"))
    p.add_argument("--sortie", default=str(SORTIE))
    p.add_argument("--limite", type=int, default=None, help="construire : les N premières conversations (essai)")
    p.add_argument("--sans-flux", action="store_true")
    a = p.parse_args(argv)
    if pathlib.Path(a.sortie).resolve() == v1.SORTIE.resolve():
        print("le dossier du v1 n'est jamais une sortie du v2", file=sys.stderr)
        return 2
    if a.etape == "phrase":
        gardes, refus = construire_phrases()
        print(json.dumps({"corrections": len(gardes), "refus": refus, "ids": [g["id"] for g in gardes],
                          "sha256": sha_fichier(PHRASES)}, ensure_ascii=False, indent=1))
        return 0 if not refus else 1
    import fcntl
    pathlib.Path(a.sortie).mkdir(parents=True, exist_ok=True)
    verrou = open(pathlib.Path(a.sortie) / ".verrou", "w")
    try:
        fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"une autre étape tourne déjà sur {a.sortie} : arrêt", file=sys.stderr)
        return 3
    if a.etape == "provenance":
        r = provenance(sortie=pathlib.Path(a.sortie))
    elif a.etape == "construire":
        r = construire(sortie=pathlib.Path(a.sortie), limite=a.limite, flux=not a.sans_flux)
    elif a.etape == "rejeu":
        r = rejeu(sortie=pathlib.Path(a.sortie))
    else:
        r = porte(pathlib.Path(a.sortie))
        for x in r["controles"]:
            if not x["ok"]:
                print(f"ÉCHEC {x['controle']} : {x['obtenu']} (attendu {x['attendu']})")
        print("PORTE V2 " + ("PASSÉE" if r["ok"] else "FERMÉE") + f" ({sum(x['ok'] for x in r['controles'])}/{len(r['controles'])})")
        return 0 if r["ok"] else 1
    ecarts = {k: v for k, v in r["constats"].items() if v["ecarts"]}
    print(json.dumps({k: v for k, v in r.items() if k not in ("constats", "constats_v1", "constats_v2", "entete_manifeste",
                                                              "taches_reservees", "par_tache_v1", "par_tache")},
                     ensure_ascii=False))
    for k, v in ecarts.items():
        print(f"ÉCART {k} : {v['ecarts']} sur {v['vus']} ; {v['exemples'][:2]}")
    return 0 if not ecarts else 1


if __name__ == "__main__":
    sys.exit(main())
