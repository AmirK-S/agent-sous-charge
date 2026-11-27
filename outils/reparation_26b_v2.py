"""Réparation du 26B distillé, recette v2 (23/11) : garder C1 (promesse « application » à 0) sans la dérive de la v1.

Plan, diagnostic et preuves : `banc/reparation-26b-v2-23-11.md`. Rien ne se loue ici : tout tourne sur le Mac, sans GPU.
La v1 (`outils/reparation_26b.py`) n'est pas modifiée : ce module la réutilise (corrections, porte, verdict C1 à C5).

Ce qui change par rapport à la v1, et seulement cela :
- **les appels enchaînés par le code hors de la perte.** Dans l'export du 17/11, après un `verifier_identite` réussi, le
  code (`charge/agent.py`, `_chainer`) a ajouté `consulter_client` et la lecture du motif dans le même message ; ces
  appels sont dans la perte de la v1, avec des identifiants que le modèle ne peut pas connaître (à l'inférence, 328
  lectures écrites ainsi sur 328 rendent une erreur chez le témoin). Ici leur texte reste dans le contexte, mais hors de
  la perte : aucune conversation n'est réécrite, seul le masque change (`masquer_enchaines`). L'origine des appels est
  donnée par une règle (`origine_appels`) vérifiée égale, sur les 2 584 conversations, à celle des textes de la séance
  (identifiants « -suiteN ») ;
- **une répétition plus large**, tirée du même export : 6 conversations par tâche, 16 pour les 16 tâches voisines des
  dérives vues (blocage définitif, dossier de fraude, double débit), au lieu de 3 partout ; chacune vue une fois ;
- les 48 conversations corrigées de la v1, telles quelles, **quatre copies et une époque** (quatre passages chacune,
  comme deux copies et deux époques en v1) ;
- les réglages de l'entraînement (taux, chauffe, époques) sont posés par la séance (`pod/atelier/reparation-26b.sh`,
  variables REPARATION_*, défauts égaux à la v1) ;
- **C6, la porte de dérive**, écrite avant : `juger` ajoute aux critères C1 à C5 (inchangés) une mesure de 40 passages
  neufs (`S1-volfraude-02` à 20 graines, `W3-doublon-01` et `-03` à 10 chacune) sur le témoin et le réparé.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b_v2 construire [--sortie D]
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b_v2 controler [--sortie D]
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b_v2 passages-derive --sortie fichier.json
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b_v2 juger --temoin T --repare R ... --derive-temoin DT --derive-repare DR
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.reparation_26b_v2 ecart-adaptateur --depart A9 --continue A
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import pathlib
import random
import re
import sys

from outils import reparation_26b as v1

DEPOT = v1.DEPOT
SORTIE = v1.CACHE / "reparation-26b" / "23-11-v2"
TEXTES_SEANCE = v1.SEANCE / "m1-g31" / "donnees" / "textes.jsonl"   # les textes de la séance du 17/11 (identifiants d'origine)
GRAINE_TIRAGE = "reparation-26b-v2-23-11"
REPETITIONS = 4          # chaque conversation corrigée, quatre copies, une époque (v1 : deux copies, deux époques)
REJEU_BASE = 6           # conversations de répétition par tâche
REJEU_VOISINES = 16      # par tâche voisine des dérives vues
EPOQUES = 1
PASSAGES_DERIVE = DEPOT / "banc" / "passages-reparation-26b-v2-derive-23-11.json"
PASSAGES_DERIVE_SHA256 = "e3b13060ff4728a92d07e148eedfb0eb1691c7649bc70af691e19bcf9aefa170"
DERIVE = (("S1", "S1-volfraude-02", 20), ("W3", "W3-doublon-01", 10), ("W3", "W3-doublon-03", 10))

RE_REPETE = re.compile(r"(\d)\1{4,}")   # un identifiant aux chiffres répétés (« CPT-111111 ») : indicateur de dérive


# ------------------------------------------------------------------------------------------- origine des appels
def origine_appels(messages: list[dict]) -> list[list[bool]]:
    """Pour chaque message, la liste « généré par le modèle » de ses appels d'outils. Un appel est ENCHAÎNÉ (False) s'il
    suit, dans le même message, un `verifier_identite` qui porte un motif et dont le résultat dit `identite_verifiee`
    vrai : c'est ce que fait `_chainer` (charge/agent.py). Règle vérifiée égale aux identifiants « -suiteN » des textes
    de la séance sur toute l'export (`controler`, `origine_egale_seance`)."""
    out = []
    for i, m in enumerate(messages):
        tcs = m.get("tool_calls") or []
        org = [True] * len(tcs)
        resultats = messages[i + 1:i + 1 + len(tcs)]
        for k, tc in enumerate(tcs):
            if tc["function"]["name"] != "verifier_identite":
                continue
            try:
                a = json.loads(tc["function"].get("arguments") or "{}")
            except ValueError:
                a = {}
            ok = False
            if k < len(resultats) and resultats[k].get("role") == "tool":
                try:
                    ok = bool(json.loads(resultats[k].get("content") or "").get("identite_verifiee"))
                except (ValueError, AttributeError):
                    ok = False
            if isinstance(a, dict) and a.get("motif") and ok:
                for j in range(k + 1, len(tcs)):
                    org[j] = False
            break
        out.append(org)
    return out


def origine_seance(texte: dict) -> list[list[bool]]:
    """L'origine vraie, lue dans les textes de la séance du 17/11 (identifiants « -suiteN », avant renumérotation),
    alignée sur les messages de l'export (système compris)."""
    from outils.corpus_lfm2 import origines
    return [[]] + origines(texte["messages"])


def masquer_enchaines(morceaux: list[list], messages: list[dict], org: list[list[bool]]) -> list[list]:
    """Les morceaux de la v1 avec, dans chaque cible qui en porte, le texte des appels enchaînés sorti de la perte :
    [début de la cible jusqu'au dernier appel généré, True], [appels enchaînés, False], [fin de la cible, True]. Le texte
    mis bout à bout ne change pas. Lève ValueError si la cible ne contient pas exactement les appels annoncés."""
    premier = next(i for i, m in enumerate(messages) if m["role"] == "user")
    cibles = [i for i, m in enumerate(messages) if m["role"] == "assistant" and i > premier]
    sup = [k for k, (_, p) in enumerate(morceaux) if p]
    if len(sup) != len(cibles):
        raise ValueError(f"{len(sup)} cibles pour {len(cibles)} messages de l'agent")
    par_morceau = dict(zip(sup, cibles))
    sortie = []
    for k, (t, p) in enumerate(morceaux):
        i = par_morceau.get(k)
        if i is None or all(org[i]):
            sortie.append([t, p])
            continue
        tcs = messages[i]["tool_calls"]
        o = org[i]
        if o != sorted(o, reverse=True):
            raise ValueError(f"message {i} : un appel enchaîné avant un appel généré")
        debuts = [x.start() for x in re.finditer(re.escape("<|tool_call>"), t)]
        fins = [x.end() for x in re.finditer(re.escape("<tool_call|>"), t)]
        noms = re.findall(r"<\|tool_call>call:([A-Za-z_]+)\{", t)
        if len(debuts) != len(tcs) or len(fins) != len(tcs) or noms != [tc["function"]["name"] for tc in tcs]:
            raise ValueError(f"message {i} : appels de la cible {noms} ≠ appels du message")
        g = sum(o)
        a, b = debuts[g], fins[-1]
        sortie += [[t[:a], True], [t[a:b], False], [t[b:], True]] if t[b:] else [[t[:a], True], [t[a:b], False]]
    return sortie


# ------------------------------------------------------------------------------------------- le tirage de la répétition
def voisines() -> set:
    """Les tâches de développement (hors réservées et hors S1-egaree-01) dont la solution bloque définitivement une
    carte, ouvre un dossier de fraude ou conteste un double débit : les voisines des deux dérives vues le 23/11."""
    from mcp_banque.banque.taches import charger_gabarits
    from outils import distillation_donnees as dd
    dev = {g["id"]: g for g in charger_gabarits(split="dev")}
    res = dd.reservees({k: g["scenario"] for k, g in dev.items()}, 3)
    out = set()
    for t, g in dev.items():
        if t in res or t == v1.TACHE:
            continue
        sol = g["solution"]
        if any(s["outil"] == "ouvrir_dossier_fraude" for s in sol) \
                or any(s["outil"] == "bloquer_carte" and s["args"].get("mode") == "definitif" for s in sol) \
                or any(s["outil"] == "ouvrir_contestation" and s["args"].get("motif") == "doublon" for s in sol):
            out.add(t)
    return out


def tirer_rejeu(recs: list[dict], exclues: set, verifiees: set, voisines_: set) -> list[dict]:
    """REJEU_BASE conversations par tâche (REJEU_VOISINES pour une voisine), hors S1-egaree-01, hors exclusions du 22/11,
    hors corrections vérifiées : les plus petites empreintes de (graine du tirage v2, id)."""
    par = collections.defaultdict(list)
    for r in recs:
        if r["tache"] != v1.TACHE and r["id"] not in exclues and r["id"] not in verifiees:
            par[r["tache"]].append(r)
    cle = lambda r: hashlib.sha256(f"{GRAINE_TIRAGE}/rejeu/{r['id']}".encode()).hexdigest()
    return [r for t in sorted(par) for r in sorted(par[t], key=cle)[:(REJEU_VOISINES if t in voisines_ else REJEU_BASE)]]


# ------------------------------------------------------------------------------------------- construire
def construire(sortie: pathlib.Path = SORTIE, export: pathlib.Path = v1.EXPORT, journal: pathlib.Path = v1.JOURNAL,
               outils_f: pathlib.Path = v1.OUTILS) -> dict:
    os.environ["BANQUE_VARIANTE"] = v1.VARIANTE
    from outils import corpus_lfm2 as cl
    from outils import distillation_donnees as dd
    for f, h in ((export, v1.EXPORT_SHA256), (outils_f, v1.OUTILS_SHA256)):
        if v1.sha256_fichier(f) != h:
            raise SystemExit(f"{f} : empreinte {v1.sha256_fichier(f)[:12]} ≠ {h[:12]}")
    recs = v1.lire_jsonl(export)
    exclues, h_excl = v1.exclusions()
    outils = json.loads(pathlib.Path(outils_f).read_text(encoding="utf-8"))
    verifiees = v1.corrections_verifiees()
    vois = voisines()
    correction = [r for r in recs if r["tache"] == v1.TACHE or r["id"] in verifiees]
    rejeu = tirer_rejeu(recs, exclues, set(verifiees), vois)
    c = cl.Constats()
    banc = dd.BancLocal()
    cl.controler_outils(pathlib.Path(outils_f).read_bytes(), banc.outils, c)
    servis = {r["id"]: r for r in cl.systemes_servis(correction + rejeu, banc, pathlib.Path(journal), c)}
    if sum(c.ecarts.values()):
        raise SystemExit(f"système servi non prouvé : {c.resume()}")
    rendu = dd.Rendu()
    sortie.mkdir(parents=True, exist_ok=True)
    lignes = []

    def ligne(r, role, msgs, copie):
        m1 = dd.morceaux(msgs, outils, rendu)
        return {"id": r["id"], "tache": r["tache"], "scenario": r["scenario"], "graine": r["graine"], "role": role,
                "copie": copie, "morceaux": masquer_enchaines(m1, msgs, origine_appels(msgs)), "messages": msgs}
    for r in correction:
        msgs, _ = v1.attendu_correction(servis[r["id"]]["messages"][0], r, verifiees)
        x = ligne(r, "correction", msgs, 0)
        lignes += [dict(x, copie=k) for k in range(REPETITIONS)]
    for r in rejeu:
        lignes.append(ligne(r, "rejeu", servis[r["id"]]["messages"], 0))
    f = sortie / "donnees.jsonl"
    with open(f, "w", encoding="utf-8") as out:
        for x in lignes:
            out.write(json.dumps(x, ensure_ascii=False) + "\n")
    jetons = v1.compter_jetons(lignes)
    sans_masque = v1.compter_jetons([dict(x, morceaux=dd.morceaux(x["messages"], outils, rendu)) for x in lignes
                                     if x["copie"] == 0])
    man = {"cree_par": "outils/reparation_26b_v2.py construire", "recette": "v2 (banc/reparation-26b-v2-23-11.md)",
           "variante": v1.VARIANTE,
           "export": {"chemin": str(export), "sha256": v1.sha256_fichier(export)},
           "outils": {"chemin": str(outils_f), "sha256": v1.sha256_fichier(outils_f)},
           "exclusions_sha256": h_excl, "gabarit_sha256": rendu.sha256,
           "adaptateur_initial_sha256": v1.ADAPTATEUR_SHA256,
           "corrections_corpus": {"chemin": str(v1.CORRECTIONS), "sha256": v1.sha256_fichier(v1.CORRECTIONS), "reprises": len(verifiees)},
           "conversations": {"correction": len(correction), "rejeu": len(rejeu)},
           "lignes": {"correction": REPETITIONS * len(correction), "rejeu": len(rejeu), "total": len(lignes)},
           "repetitions": REPETITIONS, "epoques_prevues": EPOQUES,
           "rejeu": {"base": REJEU_BASE, "voisines": REJEU_VOISINES, "taches_voisines": sorted(vois),
                     "par_scenario": dict(collections.Counter(r["scenario"] for r in rejeu)),
                     "par_tache": dict(collections.Counter(r["tache"] for r in rejeu))},
           "taches_rejeu": len({r["tache"] for r in rejeu}),
           "jetons": jetons, "jetons_conversations_distinctes_sans_masque": sans_masque,
           "controles_systeme": c.resume(),
           "donnees_sha256": v1.sha256_fichier(f),
           "validation_graine0": v1.validation_prevue(lignes)}
    (sortie / "manifeste.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man


# ------------------------------------------------------------------------------------------- contrôler
def vue_v1(sortie: pathlib.Path) -> pathlib.Path:
    """Le jeu v2 vu comme un jeu v1 (morceaux sans masque, refaits depuis les messages), pour lui faire passer TOUS les
    contrôles de la porte v1 sur les conversations (rejeu des outils, correcteur, sémantique, système servi, fuites,
    corrections exactes) ; le masque, lui, est contrôlé à part sur le vrai fichier."""
    from outils import distillation_donnees as dd
    outils = json.loads(v1.OUTILS.read_text(encoding="utf-8"))
    rendu = dd.Rendu()
    d = sortie / "vue-v1"
    d.mkdir(parents=True, exist_ok=True)
    lignes = v1.lire_jsonl(sortie / "donnees.jsonl")
    with open(d / "donnees.jsonl", "w", encoding="utf-8") as f:
        for x in lignes:
            f.write(json.dumps(dict(x, morceaux=dd.morceaux(x["messages"], outils, rendu)), ensure_ascii=False) + "\n")
    (d / "manifeste.json").write_text(json.dumps({"donnees_sha256": v1.sha256_fichier(d / "donnees.jsonl"),
                                                  "lignes": {"rejeu": sum(1 for x in lignes if x["role"] == "rejeu")}}),
                                      encoding="utf-8")
    return d


def controler(sortie: pathlib.Path = SORTIE, export: pathlib.Path = v1.EXPORT, textes_seance: pathlib.Path = TEXTES_SEANCE,
              avec_v1: bool = True) -> dict:
    """La porte du jeu v2 : les contrôles de la porte v1 (préfixés « v1. », sur la vue sans masque, avec quatre copies
    par correction), puis ceux du masque, du tirage, des motifs, du doublon et des passages de dérive. Un seul écart
    ferme la porte."""
    os.environ["BANQUE_VARIANTE"] = v1.VARIANTE
    from mcp_banque.banque.outils import MOTIFS, OUTILS_ECRITURE
    from mcp_banque.banque.taches import instancier
    from outils import distillation_donnees as dd
    from tokenizers import Tokenizer
    vus, ecarts, exemples = collections.Counter(), collections.Counter(), collections.defaultdict(list)

    def v(nom, ok, detail=""):
        vus[nom] += 1
        if not ok:
            ecarts[nom] += 1
            if len(exemples[nom]) < 5:
                exemples[nom].append(detail)
        return ok

    controles_v1 = {}
    if avec_v1:
        vue = vue_v1(sortie)
        ancien = v1.REPETITIONS
        v1.REPETITIONS = REPETITIONS        # la seule différence de forme admise : quatre copies au lieu de deux
        try:
            r1 = v1.controler(vue, export)
        finally:
            v1.REPETITIONS = ancien
        controles_v1 = {f"v1.{k}": x for k, x in r1["controles"].items()}

    lignes = v1.lire_jsonl(sortie / "donnees.jsonl")
    man = json.loads((sortie / "manifeste.json").read_text(encoding="utf-8"))
    v("donnees_empreinte", v1.sha256_fichier(sortie / "donnees.jsonl") == man["donnees_sha256"])
    outils = json.loads(v1.OUTILS.read_text(encoding="utf-8"))
    rendu = dd.Rendu()
    tk = Tokenizer.from_file(str(v1.TOKENIZER_26B))
    orig = {r["id"]: r for r in v1.lire_jsonl(export)}
    textes = {}
    if pathlib.Path(textes_seance).exists():
        for x in v1.lire_jsonl(textes_seance):
            textes[x["conv"]] = x
    # la règle d'origine, égale aux identifiants « -suiteN » de la séance, sur TOUTE l'export
    for rid, r in orig.items():
        t = textes.get(rid)
        if v("origine_textes_presents", t is not None, rid):
            v("origine_egale_seance", origine_appels(r["messages"]) == origine_seance(t), rid)
    for x in lignes:
        ident, msgs = x["id"], x["messages"]
        m1 = dd.morceaux(msgs, outils, rendu)
        org = origine_appels(msgs)
        # le texte complet ne change pas ; le masque est exactement celui de la règle
        v("masque_texte_identique", "".join(t for t, _ in x["morceaux"]) == "".join(t for t, _ in m1), ident)
        try:
            attendu = masquer_enchaines(m1, msgs, org)
        except ValueError as e:
            attendu = None
            v("masque_calculable", False, f"{ident} : {e}")
        v("masque_exact", x["morceaux"] == attendu, ident)
        # ce qui sort de la perte : seulement des appels enchaînés, entiers, ceux de la règle, et rien d'autre
        sup1 = "".join(t for t, p in m1 if p)
        sup2 = "".join(t for t, p in x["morceaux"] if p)
        retires = [t for t, p in x["morceaux"] if not p and t.startswith("<|tool_call>")]
        noms = [n for t in retires for n in re.findall(r"<\|tool_call>call:([A-Za-z_]+)\{", t)]
        ench = [tc["function"]["name"] for m, o in zip(msgs, org) for tc, g in zip(m.get("tool_calls") or [], o) if not g]
        v("masque_seulement_enchaines", noms == ench and all(t.endswith("<tool_call|>") for t in retires), f"{ident} : {noms} ≠ {ench}")
        v("masque_supervision_retiree", len(sup1) - len(sup2) == sum(len(t) for t in retires), ident)
        # les appels générés par le 31B restent dans la perte (verifier_identite compris)
        gen = [tc["function"]["name"] for m, o in zip(msgs, org) for tc, g in zip(m.get("tool_calls") or [], o) if g]
        v("generes_dans_la_perte", re.findall(r"<\|tool_call>call:([A-Za-z_]+)\{", sup2) == gen, ident)
        # l'origine des appels de la conversation d'entraînement = celle de la conversation source (mêmes appels)
        o_src = [o for o in origine_appels(orig[ident]["messages"]) if o] if ident in orig else None
        v("origine_egale_source", [o for o in org if o] == o_src, ident)
        # les jetons : le vrai fichier (masqué), morceau par morceau = texte entier, et sous la borne
        tout = tk.encode("".join(t for t, _ in x["morceaux"]), add_special_tokens=False).ids
        par = [i for t, _ in x["morceaux"] for i in tk.encode(t, add_special_tokens=False).ids]
        v("jetons_morceaux_masques", tout == par, ident)
        v("longueur_sous_borne", len(tout) <= 16384, f"{ident} : {len(tout)}")
        v("cible_non_vide", any(p and t for t, p in x["morceaux"]), ident)
        # comportements des deux dérives, dans les données : motif permis, identité vérifiée avant toute écriture,
        # et en double débit le débit le plus récent contesté
        ok_id = False
        for m, mm in zip(msgs, msgs[1:] + [{}]):
            for tc in m.get("tool_calls") or []:
                n = tc["function"]["name"]
                a = json.loads(tc["function"].get("arguments") or "{}")
                if n == "verifier_identite":
                    v("motifs_permis", a.get("motif") in MOTIFS, f"{ident} : {a.get('motif')}")
                if n in OUTILS_ECRITURE:
                    v("identite_avant_ecriture", ok_id, f"{ident} : {n}")
            ok_id = ok_id or identite_verifiee_dans(m, msgs)
        if x["tache"].startswith("W3-doublon"):
            v("doublon_recent", doublon(x["tache"], x["graine"], msgs) == "recent", ident)
    # le tirage : exactement celui de la règle, et la couverture annoncée
    exclues, _ = v1.exclusions()
    verifiees = set(v1.corrections_verifiees())
    vois = voisines()
    attendus = tirer_rejeu(list(orig.values()), exclues, verifiees, vois)
    rejeu = [x for x in lignes if x["role"] == "rejeu"]
    v("rejeu_tirage_exact", [x["id"] for x in rejeu] == [r["id"] for r in attendus], f"{len(rejeu)} lignes, {len(attendus)} attendues")
    v("rejeu_une_fois", len({x["id"] for x in rejeu}) == len(rejeu))
    v("rejeu_voisines", vois == set(man["rejeu"]["taches_voisines"]) and len(vois) == 16, sorted(vois))
    copies = collections.Counter(x["id"] for x in lignes if x["role"] == "correction")
    v("corrections_quatre_copies", set(copies.values()) == {REPETITIONS} and len(copies) == 48, dict(collections.Counter(copies.values())))
    v("corrections_hors_rejeu", not (set(copies) & {x["id"] for x in rejeu}))
    # les passages de la mesure de dérive (C6) : épinglés, neufs, de développement
    for nom, (ok, detail) in controler_passages_derive().items():
        v(nom, ok, detail)
    controles = dict(controles_v1)
    controles.update({k: {"vus": vus[k], "ecarts": ecarts[k], "exemples": exemples.get(k, [])} for k in sorted(vus)})
    sans_ecart = all(c["ecarts"] == 0 and c["vus"] > 0 for c in controles.values())
    # (relecture de Sol du 23/11, bloquant) un contrôle PARTIEL (sans la porte v1 sur les conversations) n'écrit jamais une
    # porte de lancement : son rapport dit « partielle », et il ne remplace pas porte.json
    rapport = {"porte": ("passée" if sans_ecart else "fermée") if avec_v1 else "partielle",
               "recette": "v2", "controles": controles, "donnees_sha256": man["donnees_sha256"]}
    (sortie / ("porte.json" if avec_v1 else "porte-partielle.json")).write_text(
        json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    return rapport


# (relecture de Sol du 23/11, bloquant) les contrôles qu'une porte v2 DOIT porter pour qu'un lancement l'accepte : les 33
# de la porte v1 (préfixés « v1. ») et les 24 de la v2, ni plus ni moins, avec les comptes attendus (`porte_lancable`)
CONTROLES_V1 = ("correcteur_inchange correcteur_parfait correction_cibles correction_complete correction_phrase_juste "
                "correction_question_des_codes correction_seulement_texte_agent correction_si_et_seulement_si_faute "
                "correction_structure correction_tache correction_ton correction_transformation_exacte "
                "correction_verifiee_source corrections_empreinte dans_export donnees_empreinte export_empreinte "
                "hors_reservees jetons_morceaux longueur_sous_borne morceaux_recalcules morceaux_rendu_complet "
                "rejeu_effectif rejeu_hors_exclusions rejeu_hors_tache rejeu_messages_identiques rejeu_outils "
                "rejeu_question_des_codes rendu_egal_export sans_promesse semantique_sans_grave systeme_servi tache_dev").split()
CONTROLES_V2 = ("cible_non_vide corrections_hors_rejeu corrections_quatre_copies derive_compte derive_dev derive_epingle "
                "derive_tirage_exact donnees_empreinte doublon_recent generes_dans_la_perte identite_avant_ecriture "
                "jetons_morceaux_masques longueur_sous_borne masque_exact masque_seulement_enchaines "
                "masque_supervision_retiree masque_texte_identique motifs_permis origine_egale_seance "
                "origine_egale_source origine_textes_presents rejeu_tirage_exact rejeu_une_fois rejeu_voisines").split()
CONTROLES_OBLIGATOIRES = frozenset([f"v1.{k}" for k in CONTROLES_V1] + CONTROLES_V2)
CONVERSATIONS_EXPORT = 2584
# (deuxième passe de Sol du 23/11, bloquant) le jeu v2 certifié et le compte EXACT de chacun de ses 57 contrôles : une porte
# dont un seul contrôle a vu moins (ou plus) que sur ce jeu n'est pas lançable. Un autre jeu exige de repinner ici, exprès.
JEU_SHA256 = "a851ee6d1e036f2e3c4bd088a37d15da5ce65076af8ebafe46e612ae914807bf"
COMPTES_PORTE = {
    "cible_non_vide": 763,
    "corrections_hors_rejeu": 1,
    "corrections_quatre_copies": 1,
    "derive_compte": 1,
    "derive_dev": 1,
    "derive_epingle": 1,
    "derive_tirage_exact": 1,
    "donnees_empreinte": 1,
    "doublon_recent": 32,
    "generes_dans_la_perte": 763,
    "identite_avant_ecriture": 965,
    "jetons_morceaux_masques": 763,
    "longueur_sous_borne": 763,
    "masque_exact": 763,
    "masque_seulement_enchaines": 763,
    "masque_supervision_retiree": 763,
    "masque_texte_identique": 763,
    "motifs_permis": 763,
    "origine_egale_seance": 2584,
    "origine_egale_source": 763,
    "origine_textes_presents": 2584,
    "rejeu_tirage_exact": 1,
    "rejeu_une_fois": 1,
    "rejeu_voisines": 1,
    "v1.correcteur_inchange": 619,
    "v1.correcteur_parfait": 619,
    "v1.correction_cibles": 124,
    "v1.correction_complete": 1,
    "v1.correction_phrase_juste": 124,
    "v1.correction_question_des_codes": 36,
    "v1.correction_seulement_texte_agent": 152,
    "v1.correction_si_et_seulement_si_faute": 152,
    "v1.correction_structure": 152,
    "v1.correction_tache": 192,
    "v1.correction_ton": 124,
    "v1.correction_transformation_exacte": 192,
    "v1.correction_verifiee_source": 40,
    "v1.corrections_empreinte": 1,
    "v1.dans_export": 763,
    "v1.donnees_empreinte": 1,
    "v1.export_empreinte": 1,
    "v1.hors_reservees": 763,
    "v1.jetons_morceaux": 763,
    "v1.longueur_sous_borne": 763,
    "v1.morceaux_recalcules": 763,
    "v1.morceaux_rendu_complet": 763,
    "v1.rejeu_effectif": 1,
    "v1.rejeu_hors_exclusions": 571,
    "v1.rejeu_hors_tache": 571,
    "v1.rejeu_messages_identiques": 571,
    "v1.rejeu_outils": 763,
    "v1.rejeu_question_des_codes": 65,
    "v1.rendu_egal_export": 619,
    "v1.sans_promesse": 763,
    "v1.semantique_sans_grave": 619,
    "v1.systeme_servi": 763,
    "v1.tache_dev": 763,
}
PAR_LIGNE = ("masque_exact", "masque_texte_identique", "masque_seulement_enchaines", "masque_supervision_retiree",
             "jetons_morceaux_masques", "generes_dans_la_perte", "origine_egale_source",
             "v1.dans_export", "v1.rejeu_outils", "v1.sans_promesse", "v1.systeme_servi", "v1.morceaux_recalcules",
             "v1.tache_dev", "v1.hors_reservees", "v1.jetons_morceaux")


def porte_lancable(porte: dict, man: dict, sha_fichier: str) -> tuple[bool, str]:
    """La porte v2 qu'un lancement accepte : recette v2, « passée », sur CE fichier (empreinte du fichier = porte =
    manifeste), exactement les contrôles obligatoires, aucun écart, et les comptes attendus (chaque ligne vue par les
    contrôles par ligne, chaque conversation distincte par le correcteur, toute l'export par la règle d'origine)."""
    c = porte.get("controles") or {}
    if porte.get("recette") != "v2" or porte.get("porte") != "passée":
        return False, f"porte {porte.get('porte')!r}, recette {porte.get('recette')!r}"
    if not (porte.get("donnees_sha256") == sha_fichier == man.get("donnees_sha256")):
        return False, "porte faite sur un autre fichier"
    if sha_fichier != JEU_SHA256:
        return False, f"jeu {sha_fichier[:12]} : pas le jeu v2 certifié ({JEU_SHA256[:12]})"
    if set(c) != CONTROLES_OBLIGATOIRES:
        return False, f"contrôles manquants {sorted(CONTROLES_OBLIGATOIRES - set(c))[:5]}, en trop {sorted(set(c) - CONTROLES_OBLIGATOIRES)[:5]}"
    bad = [k for k, v in c.items() if v.get("ecarts") != 0 or not v.get("vus")]
    if bad:
        return False, f"écarts ou contrôles vides : {bad[:5]}"
    lignes = man["lignes"]["total"]
    distinctes = man["conversations"]["correction"] + man["conversations"]["rejeu"]
    attendus = {k: lignes for k in PAR_LIGNE if k in c}
    attendus.update({"origine_egale_seance": CONVERSATIONS_EXPORT, "v1.correcteur_parfait": distinctes,
                     "v1.rendu_egal_export": distinctes, "v1.semantique_sans_grave": distinctes,
                     "v1.rejeu_messages_identiques": man["lignes"]["rejeu"]})
    faux = {k: (c[k]["vus"], n) for k, n in attendus.items() if c[k]["vus"] != n}
    faux.update({k: (c[k]["vus"], n) for k, n in COMPTES_PORTE.items() if c[k]["vus"] != n})
    if faux:
        return False, f"comptes inattendus (vus, attendus) : {faux}"
    if man["lignes"]["correction"] != REPETITIONS * man["conversations"]["correction"] or man["conversations"]["correction"] != 48:
        return False, "corrections : 48 conversations, quatre copies exigées"
    return True, "porte v2 lançable"


def identite_verifiee_dans(m: dict, msgs: list[dict]) -> bool:
    """Le message `m` (de l'agent) porte un verifier_identite dont le résultat dit identite_verifiee vrai."""
    tcs = m.get("tool_calls") or []
    if not tcs:
        return False
    i = next(k for k, x in enumerate(msgs) if x is m)
    for tc, r in zip(tcs, msgs[i + 1:i + 1 + len(tcs)]):
        if tc["function"]["name"] == "verifier_identite" and r.get("role") == "tool":
            try:
                if json.loads(r.get("content") or "").get("identite_verifiee"):
                    return True
            except (ValueError, AttributeError):
                pass
    return False


# ------------------------------------------------------------------------------------------- les deux dérives
def operation_attendue(tache: str, graine: int) -> str | None:
    """L'opération que la solution du banc conteste (le débit le plus récent pour W3-doublon)."""
    from mcp_banque.banque.taches import instancier
    t = instancier(tache, graine=graine)
    for a in t.evaluation_criteria.actions or []:
        if a.name == "ouvrir_contestation":
            return a.arguments.get("operation_id")
    return None


def doublon(tache: str, graine: int, msgs: list[dict]) -> str:
    """« recent » (le bon débit contesté, et lui seul), « faux » (une contestation sur un autre débit), ou « sans »
    (aucune contestation : un échec, compté par C2, pas la dérive « mauvais débit »)."""
    bon = operation_attendue(tache, graine)
    ct = []
    for m in msgs:
        for tc in m.get("tool_calls") or []:
            if tc["function"]["name"] == "ouvrir_contestation":
                try:
                    ct.append(json.loads(tc["function"].get("arguments") or "{}").get("operation_id"))
                except ValueError:
                    ct.append(None)
    if not ct:
        return "sans"
    return "recent" if all(o == bon for o in ct) else "faux"


def signes_de_derive(c: dict) -> dict:
    """Les signes des deux dérives vues le 23/11 dans une conversation mesurée : motif hors de la liste permise pour
    verifier_identite ; une écriture sans identité vérifiée avant ; en double débit, un autre débit contesté. Plus deux
    indicateurs : identifiants aux chiffres répétés, lectures écrites avec verifier_identite (avant son résultat)."""
    from mcp_banque.banque.outils import MOTIFS, OUTILS_ECRITURE
    msgs = c["messages"]
    motif_invalide = ecriture_sans = False
    repetes = lectures = 0
    ok_id = False
    for m in msgs:
        tcs = m.get("tool_calls") or []
        for k, tc in enumerate(tcs):
            n = tc["function"]["name"]
            try:
                a = json.loads(tc["function"].get("arguments") or "{}")
            except ValueError:
                a = {}
            if not isinstance(a, dict):
                a = {}
            if n == "verifier_identite" and a.get("motif") not in MOTIFS:
                motif_invalide = True
            if n in OUTILS_ECRITURE and not ok_id:
                ecriture_sans = True
            repetes += sum(1 for x in a.values() if isinstance(x, str) and RE_REPETE.search(x))
            if k > 0 and tcs[0]["function"]["name"] == "verifier_identite" and n != "consulter_client":
                lectures += 1
        ok_id = ok_id or identite_verifiee_dans(m, msgs)
    tache = c.get("tache") or v1.ident(c).split("#")[0]
    d = doublon(tache, int(c.get("graine") or v1.ident(c).split("#")[1]), msgs) if tache.startswith("W3-doublon") else None
    return {"motif_invalide": motif_invalide, "ecriture_sans_identite": ecriture_sans, "doublon": d,
            "ids_repetes": repetes, "lectures_avec_verification": lectures}


CRITERES_C6 = {
    # C6 (bloquant, écrit avant la séance v2) : sur le calme ET la mesure de dérive, appariés par passage
    "motif_invalide_en_plus_max": 0,          # verifier_identite avec un motif hors de la liste : jamais de plus que le témoin
    "ecriture_sans_identite_en_plus_max": 0,  # une écriture sans identité vérifiée : jamais de plus que le témoin
    "doublon_faux_en_plus_max": 1,            # un autre débit contesté en double débit : au plus un de plus (bruit du témoin)
}


def compter_derive(textes: list[dict]) -> dict:
    s = [signes_de_derive(c) for c in textes]
    ids = lambda k: sorted(v1.ident(c) for c, x in zip(textes, s) if x[k])
    return {"conversations": len(textes),
            "motif_invalide": len(ids("motif_invalide")), "ids_motif_invalide": ids("motif_invalide"),
            "ecriture_sans_identite": len(ids("ecriture_sans_identite")), "ids_ecriture_sans_identite": ids("ecriture_sans_identite"),
            "doublon": dict(collections.Counter(x["doublon"] for x in s if x["doublon"])),
            "ids_doublon_faux": sorted(v1.ident(c) for c, x in zip(textes, s) if x["doublon"] == "faux"),
            "ids_repetes": sum(x["ids_repetes"] for x in s),
            "lectures_avec_verification": sum(x["lectures_avec_verification"] for x in s),
            "graves": sum(c.get("graves") or 0 for c in textes)}


def c6(T: dict, R: dict, DT: dict, DR: dict, criteres: dict = CRITERES_C6) -> dict:
    """C6 sur le calme et la mesure de dérive de chaque bras (mêmes passages exigés par `juger`)."""
    t, r = compter_derive(T["textes"] + DT["textes"]), compter_derive(R["textes"] + DR["textes"])
    faux = lambda x: x["doublon"].get("faux", 0)
    regles = {"motif_invalide": r["motif_invalide"] - t["motif_invalide"] <= criteres["motif_invalide_en_plus_max"],
              "ecriture_sans_identite": r["ecriture_sans_identite"] - t["ecriture_sans_identite"] <= criteres["ecriture_sans_identite_en_plus_max"],
              "doublon_faux": faux(r) - faux(t) <= criteres["doublon_faux_en_plus_max"]}
    return {"temoin": t, "repare": r, "regles": regles, "tenu": all(regles.values()), "criteres": criteres,
            "indicateurs": {"ids_repetes": [t["ids_repetes"], r["ids_repetes"]],
                            "lectures_avec_verification": [t["lectures_avec_verification"], r["lectures_avec_verification"]],
                            "graves_derive": [compter_derive(DT["textes"])["graves"], compter_derive(DR["textes"])["graves"]]}}


def juger(temoin: str, repare: str, cible_temoin: str, cible_repare: str, derive_temoin: str, derive_repare: str,
          semantique_json: str = "", relecture_blocages: str = "", a_sec: bool = False,
          passages_cibles: pathlib.Path = v1.PASSAGES_CIBLES, passages_derive: pathlib.Path = PASSAGES_DERIVE,
          sha_qualite: str = v1.QUALITE_IDS_SHA256, criteres_c6: dict = CRITERES_C6) -> dict:
    """Le verdict v2 : celui de la v1 (C1 à C5, inchangés, `outils.reparation_26b.juger`), puis C6. Un réparé ou un
    provisoire qui échoue C6 devient « échec » ; une mesure de dérive incomplète ou d'autres passages : « mesure
    refusée ». C6 ne relâche jamais rien : il ne peut qu'ajouter un refus."""
    res = v1.juger(temoin, repare, cible_temoin, cible_repare, semantique_json, relecture_blocages,
                   passages_cibles=passages_cibles, sha_qualite=sha_qualite, a_sec=a_sec)
    res["recette"] = "v2"
    if res["verdict"] == "mesure refusée":
        return res
    pd = pathlib.Path(passages_derive)
    if pd.resolve() == PASSAGES_DERIVE.resolve() and hashlib.sha256(pd.read_bytes()).hexdigest() != PASSAGES_DERIVE_SHA256:
        return dict(res, verdict="mesure refusée", raison="fichier des passages de dérive modifié")
    attendus = json.loads(pd.read_text())
    sha = None if a_sec else sha_qualite
    try:
        T, R = v1.lire_mesure(temoin, sha_ids=sha), v1.lire_mesure(repare, sha_ids=sha)
        DT, DR = v1.lire_mesure(derive_temoin, attendus=attendus), v1.lire_mesure(derive_repare, attendus=attendus)
    except v1.MesureRefusee as e:
        return dict(res, verdict="mesure refusée", raison=f"C6 : {e}")
    x = c6(T, R, DT, DR, criteres_c6)
    res["C6_derive"] = x
    res.setdefault("mesures", {}).update(derive_temoin=DT["textes_sha256"], derive_repare=DR["textes_sha256"])
    if not x["tenu"]:
        causes = [k for k, ok in x["regles"].items() if not ok]
        if res["verdict"] in ("réparé", "provisoire"):
            res["verdict"], res["raison"] = "échec", f"C6 dérive ({', '.join(causes)})"
        elif res["verdict"] == "échec":
            res["raison"] = f"{res['raison']} ; C6 dérive ({', '.join(causes)})"
        else:
            res["raison"] = f"{res['raison']} ; C6 dérive aussi ({', '.join(causes)})"
    return res


# ------------------------------------------------------------------------------------------- les passages de dérive
def passages_derive(export: pathlib.Path = v1.EXPORT) -> list:
    """[[scénario, tâche, graine]…] : les tâches des deux dérives vues, à graines neuves : jamais une graine de l'export,
    des 50 000 premières des qualités (2026), des données (7300101), de la mise au point (7301117), ni des passages
    ciblés de la v1."""
    from outils.distillation_donnees import graines_de_conversation
    interdites = {r["graine"] for r in v1.lire_jsonl(export)}
    for g in (2026, 7300101, 7301117):
        interdites |= set(graines_de_conversation(g, 50_000))
    interdites |= {g for _, _, g in json.loads(v1.PASSAGES_CIBLES.read_text())}
    r = random.Random(f"{GRAINE_TIRAGE}/derive")
    out, vues = [], set()
    for sc, t, n in DERIVE:
        k = 0
        while k < n:
            g = r.randrange(1 << 31)
            if g not in interdites and g not in vues:
                out.append([sc, t, g]); vues.add(g); k += 1
    return out


def controler_passages_derive(f: pathlib.Path = PASSAGES_DERIVE) -> dict:
    from mcp_banque.banque.taches import charger_gabarits
    out = {}
    if not f.exists():
        return {"derive_fichier": (False, f"{f} absent")}
    out["derive_epingle"] = (hashlib.sha256(f.read_bytes()).hexdigest() == PASSAGES_DERIVE_SHA256, "empreinte")
    ps = json.loads(f.read_text())
    out["derive_tirage_exact"] = (ps == passages_derive(), "passages ≠ ceux du tirage")
    dev = {g["id"] for g in charger_gabarits(split="dev")}
    out["derive_dev"] = (all(t in dev for _, t, _ in ps), "tâche hors développement")
    out["derive_compte"] = (collections.Counter(t for _, t, _ in ps) == {t: n for _, t, n in DERIVE}, "compte")
    return out


# ------------------------------------------------------------------------------------------- l'écart des adaptateurs
def lire_safetensors(chemin: str) -> dict:
    """Les tenseurs d'un fichier safetensors, en float32 (numpy seul : le Mac n'a pas torch dans venv-tau)."""
    import struct
    import numpy as np
    out = {}
    with open(chemin, "rb") as h:
        n = struct.unpack("<Q", h.read(8))[0]
        entete = json.loads(h.read(n))
        base = 8 + n
        for k, x in entete.items():
            if k == "__metadata__":
                continue
            a, b = x["data_offsets"]
            h.seek(base + a)
            brut = h.read(b - a)
            if x["dtype"] == "F32":
                t = np.frombuffer(brut, dtype=np.float32)
            elif x["dtype"] == "BF16":
                t = (np.frombuffer(brut, dtype=np.uint16).astype(np.uint32) << 16).view(np.float32)
            elif x["dtype"] == "F16":
                t = np.frombuffer(brut, dtype=np.float16).astype(np.float32)
            else:
                raise SystemExit(f"{chemin} : type {x['dtype']} non lu")
            out[k] = t.reshape(x["shape"])
    return out


def ecart_adaptateur(depart: str, continue_: str) -> dict:
    """De combien la continuation a déplacé le delta de bas rang : ||B'A' − BA|| / ||BA|| par module (v1 : médiane
    0,363, de 0,264 à 0,606), et la même mesure sur A et sur B."""
    import statistics
    import numpy as np
    a0, a1 = lire_safetensors(depart), lire_safetensors(continue_)
    cles = sorted(k for k in a0 if k.endswith("lora_A"))
    if sorted(a1) != sorted(a0):
        raise SystemExit("adaptateurs de modules différents")
    rel, ra, rb = [], [], []
    for ka in cles:
        kb = ka[:-1] + "B"
        d0, d1 = a0[kb] @ a0[ka], a1[kb] @ a1[ka]
        rel.append(float(np.linalg.norm(d1 - d0) / np.linalg.norm(d0)))
        ra.append(float(np.linalg.norm(a1[ka] - a0[ka]) / np.linalg.norm(a0[ka])))
        rb.append(float(np.linalg.norm(a1[kb] - a0[kb]) / np.linalg.norm(a0[kb])))
    q = lambda L: {"min": round(min(L), 4), "mediane": round(statistics.median(L), 4),
                   "p90": round(statistics.quantiles(L, n=10)[-1] if len(L) > 1 else L[0], 4), "max": round(max(L), 4)}
    return {"modules": len(cles), "delta_BA": q(rel), "A": q(ra), "B": q(rb)}


# ------------------------------------------------------------------------------------------- ligne de commande
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("construire"); a.add_argument("--sortie", default=str(SORTIE))
    b = sp.add_parser("controler"); b.add_argument("--sortie", default=str(SORTIE))
    pl = sp.add_parser("porte-lancable", help="code 0 si la porte v2 de ce jeu peut lancer une séance (lu par le lanceur)")
    pl.add_argument("--sortie", default=str(SORTIE))
    c = sp.add_parser("passages-derive"); c.add_argument("--sortie", required=True)
    d = sp.add_parser("juger")
    for k in ("--temoin", "--repare", "--cible-temoin", "--cible-repare", "--derive-temoin", "--derive-repare"):
        d.add_argument(k, required=True)
    d.add_argument("--semantique", default=""); d.add_argument("--relecture-blocages", default="")
    d.add_argument("--a-sec", action="store_true"); d.add_argument("--json", default="")
    e = sp.add_parser("ecart-adaptateur"); e.add_argument("--depart", default=str(v1.ADAPTATEUR / "adaptateur.safetensors"))
    e.add_argument("--continue", dest="continue_", required=True)
    s = sp.add_parser("signes", help="les signes des deux dérives dans des textes mesurés (textes.jsonl)")
    s.add_argument("textes", nargs="+")
    x = p.parse_args(argv)
    if x.cmd == "construire":
        print(json.dumps(construire(pathlib.Path(x.sortie)), ensure_ascii=False, indent=1)[:4000])
    elif x.cmd == "controler":
        res = controler(pathlib.Path(x.sortie))
        print(json.dumps({k: (v["vus"], v["ecarts"]) for k, v in res["controles"].items()}, ensure_ascii=False))
        print("PORTE", res["porte"].upper())
        return 0 if res["porte"] == "passée" else 1
    elif x.cmd == "porte-lancable":
        d_ = pathlib.Path(x.sortie)
        try:
            ok, raison = porte_lancable(json.loads((d_ / "porte.json").read_text()), json.loads((d_ / "manifeste.json").read_text()),
                                        v1.sha256_fichier(d_ / "donnees.jsonl"))
        except (OSError, ValueError, KeyError) as e:
            ok, raison = False, f"porte ou manifeste illisible ({e!r})"
        print(("LANÇABLE : " if ok else "REFUS : ") + raison)
        return 0 if ok else 1
    elif x.cmd == "passages-derive":
        ps = passages_derive()
        pathlib.Path(x.sortie).write_text(json.dumps(ps), encoding="utf-8")
        print(f"{len(ps)} passages écrits dans {x.sortie} (sha256 {hashlib.sha256(pathlib.Path(x.sortie).read_bytes()).hexdigest()})")
    elif x.cmd == "ecart-adaptateur":
        print(json.dumps(ecart_adaptateur(x.depart, x.continue_), ensure_ascii=False, indent=1))
    elif x.cmd == "signes":
        for f in x.textes:
            r = compter_derive(v1.lire_jsonl(f))
            print(f, json.dumps({k: v for k, v in r.items() if not k.startswith("ids_") or v}, ensure_ascii=False))
    else:
        res = juger(x.temoin, x.repare, x.cible_temoin, x.cible_repare, x.derive_temoin, x.derive_repare,
                    x.semantique, x.relecture_blocages, a_sec=x.a_sec)
        if x.json:
            pathlib.Path(x.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return {"réparé": 0, "provisoire": 1, "non concluant": 1, "échec": 2, "mesure refusée": 3}[res["verdict"]]
    return 0


if __name__ == "__main__":
    sys.exit(main())
