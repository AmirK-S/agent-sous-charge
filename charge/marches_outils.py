"""Les petits calculs de la séance des marches (pod/marches-h100.sh), hors du script bash.

  python -m charge.marches_outils arret DOSSIER_MARCHE           # l'arrêt anticipé de la marche, en une ligne
  python -m charge.marches_outils prefixe PREFIXE.json ATTENDU   # contrôle du préfixe par /tokenize, en une ligne
  python -m charge.marches_outils calme DOSSIER_CALME            # palier zéro et réussite au calme, en une ligne
  python -m charge.marches_outils resume DOSSIER_SEANCE ATTENDU [cle:nom,…]  # resume.json et resume.txt
  python -m charge.marches_outils robots CAPACITE.json DEBIT_PAR_MIN  # robots d'un palier : ia, ia:<fournisseurs>, scripte
  python -m charge.marches_outils a_rejouer DOSSIER_MARCHE       # débits des paliers rejetés pour panne de l'instrument
  python -m charge.marches_outils fusionner DOSSIER_MARCHE       # rapport.json avec la dernière tentative de chaque palier
  python -m charge.marches_outils spec AVANT.prom APRES.prom          # acceptation du MTP entre deux relevés /metrics

Par palier (section 7 de `charge.analyse`, plus ce que le plan demande de relever, banc/kernel-plan.md §2.6) : la part
des tours suivants dont le premier appel est servi par le cache au-delà du préfixe partagé (attendu ~0 % sans l'hôte,
~100 % avec), le cache touché, les tokens neufs par seconde, le lot, la file et l'occupation du cache de la carte.
"""
from __future__ import annotations

import json
import math
import os
import sys

from charge.journal import lire
from charge.stats import moyenne

APPELS_ROBOT_PAR_CONVERSATION = 4.31   # mesuré sur la référence des marches du 09/11 (3 675 appels, 852 conversations)
MARCHES = [("m1-reference", "référence"), ("m2-hote", "cache sur l'hôte"), ("m3-gabarit", "gabarit"),
           ("m4-cumul", "hôte + gabarit")]


def robots(capacite: str, debit_min: float, repartir_au_dessus: float | None = None) -> str:
    """Règle écrite d'avance : un palier garde le robot IA (fournisseur épinglé) si la capacité mesurée tient son
    débit d'appels (4,31 par conversation) avec moins de 1 % d'échecs ; sinon la liste de fournisseurs mesurée en
    second, si elle le tient ; sinon les robots scriptés, comptés à part."""
    c = _lire_json(capacite)
    if not c:
        return "ia"     # pas de mesure : on garde le protocole
    besoin = debit_min / 60 * APPELS_ROBOT_PAR_CONVERSATION
    essais = c.get("essais", [c])
    if repartir_au_dessus is not None and debit_min > repartir_au_dessus:
        # E3 v13 : au-dessus de ce débit, robots répartis entre fournisseurs (OpenAI seul a cédé à 110/min le 10/11)
        essais = [e for e in essais if "," in e["fournisseur"]]
    for essai in essais:
        tenus = [p["debit_demande_s"] for p in essai["paliers"] if p["envoyes"] and p["reussis"] / p["envoyes"] >= 0.99]
        if tenus and max(tenus) >= besoin:
            return "ia" if essai["fournisseur"] == "openai" else "ia:" + essai["fournisseur"]
    return "scripte"


def instrument_en_cause(p: dict) -> bool:
    """Protocole, point 4 : le palier tombe par l'instrument (robot, générateur), pas par le système évalué."""
    c = p.get("conditions", {})
    return bool(p.get("a_rejouer")) or c.get("generateur") is False or c.get("robots_a_l_heure") is False


# (relance v10, mesures/v10-23-11.md) au-delà de cette part des clients de la fenêtre tombés pour l'instrument, le palier
# est « instrument » quelles que soient ses autres conditions. 1 % est le seuil des pannes (charge.analyse SEUILS,
# pannes_max) : une conversation tombée pour l'instrument n'est pas observée, elle aurait pu être une panne ou non ; au-delà
# de 1 %, les seules conversations manquantes suffisent à renverser le critère des pannes dans un sens ou dans l'autre, et
# la panne elle-même change la charge (p615-2 : 5 373 clients sur 9 156 refusés pendant 19 min, puis tous les robots
# repartis d'un coup). Le palier ne juge alors rien sur le candidat.
PART_INSTRUMENT_MAX = 0.01


def instrument_dominant(p: dict) -> str | None:
    """La raison pour laquelle un palier ne juge rien sur le candidat, quelles que soient ses autres conditions, ou None :
    la garde des robots l'a interrompu, le générateur l'a invalidé (travailleur mort, muet, tube fermé ou saturé), les
    robots ont été refusés en continu (série persistante, charge/garde_robots.py), ou plus de PART_INSTRUMENT_MAX des
    clients de la fenêtre sont tombés pour l'instrument."""
    if p.get("interrompu"):
        return "palier interrompu par la garde des robots refusés"
    if p.get("invalide_generateur"):
        return "palier invalidé par le générateur (" + "; ".join(p.get("invalide_raisons") or []) + ")"
    rr = p.get("refus_robots") or {}
    if rr.get("persistant"):
        s = rr.get("serie") or {}
        return f"robots refusés en continu ({s.get('refus')} refus {s.get('codes')} en {s.get('duree_s')} s sans réussite)"
    n, k = p.get("clients") or 0, p.get("instrument") or 0
    if n and k / n > PART_INSTRUMENT_MAX:
        return f"{k} clients sur {n} tombés pour l'instrument ({k / n:.1%} > {PART_INSTRUMENT_MAX:.0%})"
    return None


def palier_etat(dossier: str) -> str:
    """L'état d'un palier joué seul (grille) : « valide », « instrument » (rejeté seulement pour l'instrument), « rejete ».
    Règle des campagnes d'avant la relance v10 (marches, clôture, r1, mise au point), inchangée ; la v10 : palier_etat_v10."""
    r = _lire_json(dossier, "rapport.json")
    if not r or not r.get("paliers"):
        return "rejete"
    p = r["paliers"][0]
    if p["valide"]:
        return "valide"
    return "instrument" if instrument_en_cause(p) and all(v for k, v in p["conditions"].items()
                                                          if k not in ("generateur", "robots_a_l_heure")) else "rejete"


def palier_etat_v10(dossier: str) -> str:
    """(relance v10, banc/amendement-v10-relance-23-11.md § 3, convention de la relance) l'état d'un palier de la v10 :
    « instrument » d'abord si l'instrument domine (instrument_dominant), quelles que soient les autres conditions et avant
    même « valide » (une série persistante de refus pendant la chauffe, finie avant la fenêtre, ne fait tomber aucun client
    de la fenêtre, mais la charge vue par le candidat n'était pas celle du protocole) ; sinon la règle d'avant (palier_etat)."""
    r = _lire_json(dossier, "rapport.json")
    if not r or not r.get("paliers"):
        return "rejete"
    if instrument_dominant(r["paliers"][0]):
        return "instrument"
    return palier_etat(dossier)


def palier_ligne(dossier: str) -> str:
    p = (_lire_json(dossier, "rapport.json") or {"paliers": [{}]})["paliers"][0]
    rates = [k for k, v in (p.get("conditions") or {}).items() if not v]
    return f"tour p95 {(p.get('tours') or {}).get('p95_s')} s, {p.get('clients')} clients" + (f", raté : {', '.join(rates)}" if rates else "")


def fusion_grille(dossier: str) -> str:
    """Le rapport d'une marche jouée en grille : un palier par débit (la dernière tentative), dans l'ordre des débits,
    chacun avec son journal (source_journal) et ses tentatives ; écrit rapport.json."""
    lignes = [l.split() for l in open(os.path.join(dossier, "grille.txt")) if l.strip()]
    par = {}
    for deb, sous, etat in lignes:
        r = _lire_json(dossier, sous, "rapport.json")
        if not r or not r.get("paliers"):
            continue
        p = dict(r["paliers"][0])
        anc = par.get(float(deb))
        p["tentatives"] = (anc["tentatives"] if anc else []) + [{"source": f"{sous}/journal.jsonl", "valide": p["valide"], "etat": etat}]
        p["source_journal"] = f"{sous}/journal.jsonl"
        par[float(deb)] = p
    paliers = [par[k] for k in sorted(par)]
    json.dump({"grille": [l[0] for l in lignes], "paliers": paliers}, open(os.path.join(dossier, "rapport.json"), "w"),
              ensure_ascii=False, indent=1)
    return "grille : " + " → ".join(f"{l[0]} {l[2]}" for l in lignes)


def a_rejouer(dossier: str) -> list:
    r = _lire_json(dossier, "rapport.json")
    return [p["debit_par_min"] for p in (r or {}).get("paliers", []) if instrument_en_cause(p)]


def fusionner(dossier: str) -> str:
    """Garde le rapport d'origine (rapport-initial.json) ; chaque palier rejoué (rejeu-<débit>-<n>/rapport.json) prend
    la place du palier d'origine, avec la liste de ses tentatives et le journal d'où il vient."""
    init = os.path.join(dossier, "rapport-initial.json")
    if not os.path.exists(init):
        os.replace(os.path.join(dossier, "rapport.json"), init)
    r = json.load(open(init))
    notes = []
    for p in r["paliers"]:
        d = p["debit_par_min"]
        p.setdefault("tentatives", [{"source": "journal.jsonl", "valide": p["valide"], "instrument": instrument_en_cause(p)}])
        n = 1
        while True:
            x = _lire_json(dossier, f"rejeu-{d:g}-{n}", "rapport.json")
            if not x:
                break
            q = next((y for y in x["paliers"] if y["debit_par_min"] == d), None)
            if q is not None:
                tent = p["tentatives"] + [{"source": f"rejeu-{d:g}-{n}/journal.jsonl", "valide": q["valide"],
                                           "instrument": instrument_en_cause(q)}]
                p.clear(); p.update(q); p["tentatives"] = tent; p["source_journal"] = f"rejeu-{d:g}-{n}/journal.jsonl"
            n += 1
        if len(p["tentatives"]) > 1:
            notes.append(f"{d:g}/min : {len(p['tentatives'])} tentatives, " + ("validé" if p["valide"] else "rejeté")
                         + (" (encore l'instrument)" if instrument_en_cause(p) else ""))
    json.dump(r, open(os.path.join(dossier, "rapport.json"), "w"), ensure_ascii=False, indent=1)
    return "rejeux : " + ("; ".join(notes) if notes else "aucun")


def capacite_suffit(capacite: str, debit_min: float, facteur: float = 1.3) -> tuple[bool, str]:
    """Protocole v7, § 4 : la capacité des robots (le meilleur essai réparti, sinon le seul) doit tenir, à 99 %,
    `facteur` fois le débit d'appels du plus haut palier prévu (4,31 appels de robot par conversation)."""
    c = _lire_json(capacite)
    if not c:
        return False, "pas de mesure de capacité"
    besoin = facteur * debit_min / 60 * APPELS_ROBOT_PAR_CONVERSATION
    meilleur = 0.0
    for e in c.get("essais", [c]):
        for p in e["paliers"]:
            if p["envoyes"] and p["reussis"] / p["envoyes"] >= 0.99:
                meilleur = max(meilleur, p["debit_demande_s"])
    return meilleur >= besoin, f"tenu {meilleur:g} appels/s, besoin {besoin:.1f} ({facteur:g} × {debit_min:g}/min)"


VERDICTS_REJEU_ACCEPTES = ("arrondis", "comme la référence", "rien à juger")


def decider_drop(spec: dict, marges: dict, limite_drop_h, limite_mtp_h, reference_moyenne=0.805, tolerance=0.02) -> dict:
    """D1 (protocole v7, § 16.4), écrite avant la séance : `disable_eagle_block_drop` est retenu si (1) l'acceptation
    moyenne ne perd pas plus de 2 points (contre 80,5 %), (2) le rejeu de ses tokens passe la règle du § 8, (3) la limite
    de ses paliers dépasse celle du MTP seul."""
    raisons = []
    acc = (spec or {}).get("acceptation")
    if acc is None:
        raisons.append("(1) acceptation non mesurée")
    elif acc < reference_moyenne - tolerance:
        raisons.append(f"(1) acceptation {acc:.3f} < {reference_moyenne - tolerance:.3f}")
    v = (marges or {}).get("verdict")
    if v not in VERDICTS_REJEU_ACCEPTES:
        raisons.append(f"(2) rejeu : « {v} »")
    if not limite_drop_h or not limite_mtp_h:
        raisons.append("(3) limite non mesurée (" + ("option" if not limite_drop_h else "MTP seul") + ")")
    elif limite_drop_h <= limite_mtp_h:
        raisons.append(f"(3) limite {limite_drop_h:g} ≤ {limite_mtp_h:g} (MTP seul)")
    return {"retenu": not raisons, "acceptation": acc, "rejeu": v, "limite_option_h": limite_drop_h, "limite_mtp_seul_h": limite_mtp_h,
            "raisons": raisons or ["les trois conditions tiennent"]}


def decider_variante(limite_cumul_h, limite_service_h, w3: dict, graves_w3: tuple, qualite: dict | None,
                     gain_min=1.10, w3_min_points=-5.0, perte_max_points=3.0, plancher_scenario=0.50) -> dict:
    """D2 (protocole v7, § 16.4), « non par défaut » : l'agent allégé n'entre que si (a) la limite du cumul dépasse celle
    du service retenu sans lui de plus de 10 %, (b) W3 apparié sur 4 graines au-dessus de −5 points sans action grave de
    plus, (c) sur 4 passages, la perte de réussite moyenne contre la référence sous 3 points et aucun scénario sous 50 %.
    `qualite` absent : (c) n'est pas encore jugée (décision provisoire, fin de l'étape 4)."""
    raisons = []
    a = round(limite_cumul_h / limite_service_h, 3) if limite_cumul_h and limite_service_h else None
    if a is None:
        raisons.append("(a) limite non mesurée")
    elif a <= gain_min:
        raisons.append(f"(a) gain ×{a} ≤ ×{gain_min}")
    b = (w3 or {}).get("ecart_points")
    if b is None:
        raisons.append("(b) W3 non mesuré")
    elif b <= w3_min_points:
        raisons.append(f"(b) W3 {b:+} points ≤ {w3_min_points:+}")
    if graves_w3[1] > graves_w3[0]:
        raisons.append(f"(b) actions graves sur W3 : {graves_w3[1]} avec contre {graves_w3[0]} sans")
    c = None
    if qualite is not None:
        c = qualite.get("ecart_points")
        if c is None:
            raisons.append("(c) qualité non mesurée")
        elif c < -perte_max_points:
            raisons.append(f"(c) perte {c:+} points < −{perte_max_points}")
        bas = [s for s, t in (qualite.get("par_scenario_candidat") or {}).items() if t is not None and t < plancher_scenario]
        if bas:
            raisons.append(f"(c) scénario sous 50 % : {', '.join(bas)}")
    return {"retenue": not raisons, "provisoire": qualite is None, "gain": a, "w3_ecart_points": b,
            "graves_w3_sans_avec": list(graves_w3), "qualite_ecart_points": c, "raisons": raisons or ["les conditions tiennent"]}


def _prom(chemin: str) -> dict:
    v = {}
    for l in open(chemin):
        if l.startswith("vllm:spec_decode") and " " in l:
            nom, val = l.rsplit(" ", 1)
            base = nom.split("{")[0]
            if base.endswith("_created"):   # l'heure de création du compteur (09/11 : elle écrasait les totaux par position)
                continue
            pos = None
            if "position=" in nom:
                pos = nom.split('position="')[1].split('"')[0]
            cle = base if pos is None else f"{base}[{pos}]"
            v[cle] = v.get(cle, 0) + float(val)
    return v


def spec(avant: str, apres: str) -> dict:
    a, b = _prom(avant), _prom(apres)
    d = {k: b.get(k, 0) - a.get(k, 0) for k in b}
    brouillons = d.get("vllm:spec_decode_num_drafts_total") or d.get("vllm:spec_decode_num_drafts") or 0
    proposes = d.get("vllm:spec_decode_num_draft_tokens_total") or d.get("vllm:spec_decode_num_draft_tokens") or 0
    acceptes = d.get("vllm:spec_decode_num_accepted_tokens_total") or d.get("vllm:spec_decode_num_accepted_tokens") or 0
    par_pos = {k.split("[")[1].rstrip("]"): round(v / brouillons, 4) for k, v in d.items() if "per_pos" in k and brouillons}
    return {"brouillons": brouillons, "proposes": proposes, "acceptes": acceptes,
            "acceptation": round(acceptes / proposes, 4) if proposes else None,
            "tokens_par_pas": round(1 + acceptes / brouillons, 3) if brouillons else None,
            "acceptation_par_position": par_pos}


COMPTEURS_CACHE = ("vllm:prefix_cache_queries_total", "vllm:prefix_cache_hits_total", "vllm:external_prefix_cache_queries_total",
                   "vllm:external_prefix_cache_hits_total", "vllm:simple_kv_offload_load_blocks_total", "vllm:num_preemptions_total",
                   "vllm:simple_kv_offload_save_outcomes_total")


def _prom_compteurs(chemin: str) -> tuple[dict, dict]:
    """Les compteurs du cache (GPU et hôte) d'un relevé /metrics, sommés sur les étiquettes, sauf « outcome » (les
    décisions de stockage sur l'hôte, gardées par issue) ; et la capacité de l'hôte (simple_kv_offload_info)."""
    v, info = {}, {}
    for l in open(chemin):
        if not l.startswith("vllm:") or " " not in l:
            continue
        nom, val = l.rsplit(" ", 1)
        base = nom.split("{")[0]
        if base == "vllm:simple_kv_offload_info" and "capacity_blocks=" in nom:
            info["capacite_blocs"] = int(nom.split('capacity_blocks="')[1].split('"')[0])
        if base == "vllm:simple_kv_offload_used_blocks":
            info["blocs_epingles"] = float(val)
        if base not in COMPTEURS_CACHE:
            continue
        cle = base
        if "outcome=" in nom:
            issue = nom.split('outcome="')[1].split('"')[0]
            cle = base + "[" + issue + "]"
        v[cle] = v.get(cle, 0) + float(val)
    return v, info


def cache_hote(avant: str, apres: str, duree_s: float | None = None, hote_gio: float | None = None) -> dict:
    """Le cache pendant un palier, entre deux relevés /metrics : part des tokens servis par le cache du GPU et par l'hôte
    (connecteur simple), blocs rechargés depuis l'hôte, décisions de stockage par issue, préemptions. Le connecteur
    simple de vLLM 0.32 ne compte pas ses évictions : elles se lisent dans la part servie par l'hôte (une configuration
    qui garde plus de blocs, la rétention de 32, l'abaisse si l'hôte déborde) et dans les décisions de stockage."""
    (a, _), (b, info) = _prom_compteurs(avant), _prom_compteurs(apres)
    d = {k: b.get(k, 0) - a.get(k, 0) for k in b}
    q, h = d.get("vllm:prefix_cache_queries_total", 0), d.get("vllm:prefix_cache_hits_total", 0)
    qe, he = d.get("vllm:external_prefix_cache_queries_total", 0), d.get("vllm:external_prefix_cache_hits_total", 0)
    return {"gpu_part_servie": round(h / q, 4) if q else None, "hote_part_servie": round(he / qe, 4) if qe else None,
            "hote_tokens_demandes": qe, "hote_tokens_servis": he,
            "hote_blocs_recharges": d.get("vllm:simple_kv_offload_load_blocks_total", 0),
            "hote_stockages": {k.split("[")[1].rstrip("]"): v for k, v in d.items() if "save_outcomes" in k and "[" in k},
            "preemptions": d.get("vllm:num_preemptions_total", 0), **info,
            # le débit effectif du lien, vers la carte, d'après les compteurs du connecteur (§ 8 du plan : le genou)
            **({"hote_vers_carte_go_s": round(d.get("vllm:simple_kv_offload_load_blocks_total", 0) * hote_gio * (1 << 30)
                                              / info["capacite_blocs"] / duree_s / 1e9, 3), "duree_s": round(duree_s, 1)}
               if duree_s and hote_gio and info.get("capacite_blocs") else {})}


def cpu_palier(journal: str) -> dict:
    """Le CPU de chaque processus pendant la fenêtre du palier (sonde « cpu » du journal, en % d'un cœur) : générateur,
    serveur d'API, moteur (EngineCore), serveur d'outils, et l'API seule (le moteur est un enfant du serveur d'API) ;
    avec le retard d'envoi p99 du générateur (plan § 11 : sous 50 ms au-delà de 300/min)."""
    L = lire(journal)
    b = [l for l in L if l.get("type") == "palier"]
    f0 = next((l["t"] for l in b if l.get("evenement") == "fenetre"), None)
    f1 = next((l["t"] for l in b if l.get("evenement") == "fin_fenetre"), None)
    s = [l for l in L if l.get("type") == "sonde" and l.get("src") == "cpu" and (f0 is None or f0 <= l["t"] < (f1 or 1e18))]
    cles = sorted({k for l in s for k in l if k.startswith("cpu_")})
    out = {k[4:] + "_moyen": round(sum(l.get(k) or 0 for l in s) / len(s), 1) for k in cles} if s else {}
    out.update({k[4:] + "_max": round(max(l.get(k) or 0 for l in s), 1) for k in cles} if s else {})
    if "api_moyen" in out and "moteur_moyen" in out:
        out["api_seule_moyen"] = round(out["api_moyen"] - out["moteur_moyen"], 1)
    try:
        from charge.analyse import analyser
        p = analyser(journal)["paliers"][0]
        out["retard_envoi_p99_s"] = p["generateur"]["retard_envoi_p99_s"]
        out["generateur_tient"] = p["conditions"]["generateur"]
        out["forme"] = {"appels_par_tour": p["appels_par_tour"], **p["tokens"]}
    except Exception:  # noqa: BLE001
        pass
    out["releves"] = len(s)
    return out


def octets_par_sequence(journal: str, vllm_log: str) -> dict:
    """Le cache occupé par séquence en cours (§ 8 du plan : cache occupé / séquences en cours), sur la fenêtre du palier :
    la sonde vLLM du journal (occupation du cache, requêtes en cours) et la place du cache lue au démarrage de vLLM
    (« Available KV cache memory »)."""
    import re
    t = open(vllm_log, errors="replace").read()
    m = re.findall(r"Available KV cache memory: ([\d.]+) GiB", t)
    if not m:
        raise ValueError("place du cache absente du journal de vLLM")
    place = float(m[-1]) * (1 << 30)
    tok = re.findall(r"GPU KV cache size: ([\d,]+) tokens", t)
    L = lire(journal)
    bornes = [l for l in L if l.get("type") == "palier"]
    f0 = next((l["t"] for l in bornes if l.get("evenement") == "fenetre"), None)
    f1 = next((l["t"] for l in bornes if l.get("evenement") == "fin_fenetre"), None)
    s = [l for l in L if l.get("type") == "sonde" and l.get("src") == "vllm" and l.get("kv") is not None and (l.get("running") or 0) > 0
         and (f0 is None or f0 <= l["t"] < (f1 or 1e18))]
    if not s:
        return {"place_gio": round(place / (1 << 30), 2), "releves": 0}
    par = [l["kv"] * place / l["running"] for l in s]
    return {"place_gio": round(place / (1 << 30), 2), "tokens_cache": int(tok[-1].replace(",", "")) if tok else None,
            "releves": len(s), "occupation_moyenne": round(sum(l["kv"] for l in s) / len(s), 4),
            "en_cours_moyen": round(sum(l["running"] for l in s) / len(s), 2),
            "octets_par_sequence_moyen": int(sum(par) / len(par)), "go_par_sequence_moyen": round(sum(par) / len(par) / 1e9, 3)}


HISTOGRAMMES = {"file": "vllm:request_queue_time_seconds", "preremplissage": "vllm:request_prefill_time_seconds",
                "decodage": "vllm:request_decode_time_seconds", "inference": "vllm:request_inference_time_seconds",
                "premier_token": "vllm:time_to_first_token_seconds", "e2e": "vllm:e2e_request_latency_seconds"}


def _histos(chemin: str) -> dict:
    """{nom: {"sum", "count", "buckets": {borne: cumul}}} des histogrammes de HISTOGRAMMES, sommés sur les étiquettes."""
    voulus = {v: k for k, v in HISTOGRAMMES.items()}
    h = {}
    for l in open(chemin):
        if not l.startswith("vllm:") or " " not in l:
            continue
        nom, val = l.rsplit(" ", 1)
        base = nom.split("{")[0]
        for suf in ("_sum", "_count", "_bucket"):
            if base.endswith(suf) and base[: -len(suf)] in voulus:
                e = h.setdefault(voulus[base[: -len(suf)]], {"sum": 0.0, "count": 0.0, "buckets": {}})
                if suf == "_bucket":
                    borne = nom.split('le="')[1].split('"')[0]
                    b = float("inf") if borne == "+Inf" else float(borne)
                    e["buckets"][b] = e["buckets"].get(b, 0.0) + float(val)
                else:
                    e[suf[1:]] += float(val)
    return h


def _quantile_histo(buckets: dict, q: float):
    """Quantile d'un histogramme cumulé, par interpolation linéaire dans le seau (comme histogram_quantile de Prometheus)."""
    bornes = sorted(buckets)
    if not bornes or buckets[bornes[-1]] <= 0:
        return None
    cible, bas, cumul_bas = q * buckets[bornes[-1]], 0.0, 0.0
    for b in bornes:
        if buckets[b] >= cible:
            if b == float("inf"):
                return bas
            return round(bas + (b - bas) * (cible - cumul_bas) / max(buckets[b] - cumul_bas, 1e-12), 4)
        bas, cumul_bas = b, buckets[b]
    return None


def temps_service(avant: str, apres: str, journal: str | None = None) -> dict:
    """Le temps passé dans vLLM pendant un palier (différence de deux relevés /metrics) : file, préremplissage,
    décodage, inférence, premier token, e2e (moyenne, p50 et p95 des seaux) ; et, avec le journal du palier, le même appel
    vu du client : la différence des moyennes (e2e du client − e2e du serveur) est le temps hors du moteur (HTTP, API,
    Python), celle du premier token aussi (brainstorm de Fable : environ 0,30 s par appel supposés)."""
    a, b = _histos(avant), _histos(apres)
    out = {}
    for k in HISTOGRAMMES:
        x, y = a.get(k, {"sum": 0, "count": 0, "buckets": {}}), b.get(k)
        if not y:
            out[k] = None
            continue
        n, s = y["count"] - x["count"], y["sum"] - x["sum"]
        d = {bo: y["buckets"][bo] - x["buckets"].get(bo, 0) for bo in y["buckets"]}
        out[k] = {"requetes": n, "moyenne_s": round(s / n, 4) if n else None, "p50_s": _quantile_histo(d, 0.5),
                  "p95_s": _quantile_histo(d, 0.95)}
    if journal and os.path.exists(journal):
        L = lire(journal)
        b = [l for l in L if l.get("type") == "palier"]
        f0 = next((l["t"] for l in b if l.get("evenement") == "fenetre"), None)
        f1 = next((l["t"] for l in b if l.get("evenement") == "fin_fenetre"), None)
        # les appels envoyés pendant la fenêtre, comme les relevés de /metrics de la fenêtre (plan § 11)
        ap = [l for l in L if l.get("type") == "appel" and l.get("statut") == "ok" and l.get("envoi") is not None
              and (f0 is None or f0 <= l["envoi"] < (f1 or 1e18))]
        if ap:
            e2e_c = sum(l["fin"] - l["envoi"] for l in ap) / len(ap)
            pt = [l["premier"] - l["envoi"] for l in ap if l.get("premier") is not None]
            out["client"] = {"appels": len(ap), "e2e_moyenne_s": round(e2e_c, 4),
                             "premier_token_moyenne_s": round(sum(pt) / len(pt), 4) if pt else None}
            if out.get("e2e") and out["e2e"]["moyenne_s"] is not None:
                out["hors_moteur_par_appel_s"] = round(e2e_c - out["e2e"]["moyenne_s"], 4)
            if pt and out.get("premier_token") and out["premier_token"]["moyenne_s"] is not None:
                out["hors_moteur_premier_token_s"] = round(out["client"]["premier_token_moyenne_s"] - out["premier_token"]["moyenne_s"], 4)
    return out


def kv_max_sur(vllm_log: str, marge_gio: float = 1.0) -> dict:
    """Le cache KV au maximum sûr (réglage gratuit de Fable), lu dans le journal de démarrage de vLLM 0.32
    (gpu_worker.py : « Free memory on device (L/T GiB) on startup … Actual usage is C GiB for consumed memory, A GiB for
    peak activation, and G GiB for CUDAGraph memory … `--kv-cache-memory=N` ») : libre − poids − activations − graphes −
    marge, pour `--kv-cache-memory-bytes` (qui l'emporte sur --gpu-memory-utilization)."""
    import re
    t = open(vllm_log, errors="replace").read()
    m = re.search(r"Free memory on device \(([\d.]+)/([\d.]+) GiB\).*?Actual usage is ([\d.]+) GiB for consumed memory.*?"
                  r"([\d.]+) GiB for peak activation, and ([\d.]+) GiB for CUDAGraph memory", t, re.S)
    if not m:
        raise ValueError("ligne de mémoire de vLLM absente du journal")
    libre, total, poids, act, graphes = map(float, m.groups())
    actuel = re.search(r"--kv-cache-memory=(\d+)", t)
    sur = (libre - poids - act - graphes - marge_gio) * (1 << 30)
    return {"octets": int(sur), "gio": round(sur / (1 << 30), 2),
            "actuel_gio": round(int(actuel.group(1)) / (1 << 30), 2) if actuel else None,
            "libre_gio": libre, "poids_gio": poids, "activations_gio": act, "graphes_gio": graphes, "marge_gio": marge_gio}


def hote_selon_memoire(octets: int) -> dict:
    """La taille de l'hôte selon la mémoire du conteneur mesurée au démarrage (11/11 : Vast annonçait 252 Go dans l'offre,
    `cpu_ram`, et le conteneur en avait 684 ; l'offre ne dit pas la limite du conteneur). 400 Gio (la base de la finale)
    à partir de 500 Gio ; 150 Gio à partir de 240 (le plan B : environ 100 Gio pour vLLM, le générateur, les outils, le
    chargement des poids et la marge) ; en dessous, pas de séance."""
    gio = octets / (1 << 30)
    if gio >= 500:
        return {"hote_gio": 400, "memoire_min_gio": 500, "memoire_gio": round(gio, 1), "raison": "mémoire ≥ 500 Gio : l'hôte de la finale"}
    if gio >= 240:
        return {"hote_gio": 150, "memoire_min_gio": 240, "memoire_gio": round(gio, 1),
                "raison": "mémoire de 240 à 500 Gio : hôte réduit (plan B), le 31B en descriptif"}
    return {"hote_gio": 0, "memoire_min_gio": 240, "memoire_gio": round(gio, 1), "raison": "mémoire sous 240 Gio : pas de séance"}


def _lire_json(*p):
    c = os.path.join(*p)
    return json.load(open(c)) if os.path.exists(c) else None


def arret(dossier: str) -> str:
    if not os.path.exists(os.path.join(dossier, "journal.jsonl")):
        g = os.path.join(dossier, "grille.txt")
        if os.path.exists(g):
            return "grille joué(e) : " + ", ".join(f"{l.split()[0]}/min {l.split()[2]}" for l in open(g) if l.strip())
        return "pas de palier"
    for l in lire(os.path.join(dossier, "journal.jsonl")):
        if l["type"] == "palier" and l.get("evenement") == "arret_anticipe":
            return (f"arrêt anticipé après le palier à {l['debit']:g}/min ({l['raison']}) : "
                    f"paliers sautés {', '.join(f'{x:g}' for x in l['paliers_sautes'])}")
    return "pas d'arrêt anticipé"


def prefixe(chemin: str, attendu: int) -> dict:
    r = (_lire_json(chemin) or {}).get("serveur")
    if not r:
        return {"tenu": False, "texte": f"pas de mesure ({chemin})"}
    commun = r["commun_entre_conversations"]["min"]
    en_plus = max(r["tour_meme"]["en_plus_max"], r["tour_suivant"]["en_plus_max"])
    return {"commun_min": commun, "attendu": attendu, "recalcul_en_plus_max": en_plus,
            "tour_suivant_recalcules_moyen": r["tour_suivant"]["recalcules_moyen"],
            "tenu": commun >= attendu,
            "texte": (f"préfixe partagé {commun} tokens (attendu ≥ {attendu} avec le gabarit : "
                      f"{'tenu' if commun >= attendu else 'NON'}) ; tour suivant : {r['tour_suivant']['recalcules_moyen']} "
                      f"tokens recalculés en moyenne ; au plus {en_plus} en plus du neuf")}


def _passage(l: dict) -> str:
    """L'identifiant d'un passage : `conv` (« tâche#graine ») ; à défaut, la tâche et le numéro de la conversation."""
    return l.get("conv") or f"{l['tache']}#n{l.get('numero')}"


def calme(dossier: str) -> dict:
    r = _lire_json(dossier, "rapport-calme.json")
    if not r:
        return {"texte": "pas de rapport du calme"}
    # Clé : le passage (tâche#graine, `conv` du journal), pas la tâche seule : une tâche jouée 4 fois a 4 passages, et
    # une clé (tâche, scénario) gardait le dernier seulement (défaut relevé par Codex le 16/11). Deux calmes à la même
    # graine de développement tirent les mêmes passages : les clés se répondent d'un calme à l'autre.
    convs = {(_passage(l), l["scenario"]): bool(l.get("reussie")) and l["resultat"] == "finie"
             for l in lire(os.path.join(dossier, "journal.jsonl")) if l["type"] == "conversation"}
    return {"reussite": r["reussite"], "palier_zero": r["palier_zero"], "par_tache": {f"{t}|{s}": v for (t, s), v in convs.items()},
            "texte": (f"réussite {r['reussite']['total']} {r['reussite']['par_scenario']} ; palier zéro "
                      f"{'tenu' if r['palier_zero']['tenu'] else 'RATÉ'}, tour p95 {r['palier_zero']['tour_p95_s']} s")}


def comparer_calmes(ref: dict, gab: dict) -> dict | None:
    """L'astérisque du gabarit : même banc, mêmes tâches tirées (graine de développement), deux gabarits."""
    if not ref.get("reussite") or not gab.get("reussite"):
        return None
    a, b = ref["par_tache"], gab["par_tache"]
    communes = sorted(set(a) & set(b))
    return {"reference": ref["reussite"]["total"], "gabarit": gab["reussite"]["total"],
            "ecart_points": round(100 * ((gab["reussite"]["taux"] or 0) - (ref["reussite"]["taux"] or 0)), 1),
            "taches_communes": len(communes),
            "gagnees_par_le_gabarit": sum(1 for k in communes if b[k] and not a[k]),
            "perdues_par_le_gabarit": sum(1 for k in communes if a[k] and not b[k])}


def releves(L: list[dict], p: dict) -> dict:
    """Ce que le plan demande en plus de la section 7, sur la fenêtre du palier."""
    f0, f1 = p["fenetre"]
    t_pref = (p.get("cache") or {}).get("tokens_prefixe_partage") or 0
    appels = [a for a in L if a["type"] == "appel" and f0 <= a["prevu"] < f1]
    suivants = [a for a in appels if a["tour"] > 0 and a["rang"] == 0 and a.get("tokens_cache") is not None]
    entree = sum(a["tokens_entree"] or 0 for a in appels)
    cache = sum(a["tokens_cache"] or 0 for a in appels if a.get("tokens_cache") is not None)
    vllm = [l for l in L if l["type"] == "sonde" and l["src"] == "vllm" and "erreur" not in l and f0 <= l["t"] < f1]
    return {
        "tours_suivants_servis_au_dela_du_prefixe": round(sum(1 for a in suivants if a["tokens_cache"] > t_pref + 16)
                                                          / len(suivants), 4) if suivants else None,
        "tours_suivants": len(suivants),
        "cache_touche": round(cache / entree, 4) if entree else None,
        "tokens_neufs_par_s": round((entree - cache) / (f1 - f0), 1) if f1 > f0 else None,
        "lot_moyen": _r(moyenne(l.get("running") for l in vllm if l.get("running") is not None)),
        "file_moyenne": _r(moyenne(l.get("waiting") for l in vllm if l.get("waiting") is not None)),
        "cache_carte_moyen": _r(moyenne(l.get("kv") for l in vllm if l.get("kv") is not None), 3),
    }


def _r(x, n=2):
    return None if x is None else round(x, n)


def marche(seance: str, cle: str) -> dict | None:
    d = os.path.join(seance, cle)
    rap, lim = _lire_json(d, "rapport.json"), _lire_json(d, "limite.json")
    saute = os.path.join(seance, "etapes", f"m{cle[1]}.saute")
    if os.path.exists(saute):
        return {"sautee": open(saute).read().strip()}
    echec = os.path.join(seance, "etapes", f"m{cle[1]}.echec")
    if os.path.exists(echec) and not rap:
        return {"sautee": "ÉCHEC : " + open(echec).read().strip()}
    if not rap:
        return None
    journaux = {}
    paliers = []
    for p in rap["paliers"]:
        src = p.get("source_journal", "journal.jsonl")
        if src not in journaux:
            journaux[src] = lire(os.path.join(d, src))
        L = journaux[src]
        paliers.append({"debit_par_min": p["debit_par_min"], "clients": p["clients"], "valide": p["valide"],
                        "tour_p50_s": p["tours"]["p50_s"], "tour_p95_s": p["tours"]["p95_s"],
                        "conditions_ratees": [k for k, v in p["conditions"].items() if not v],
                        "pannes": p["pannes"]["nombre"], "tentatives": len(p.get("tentatives", [])) or 1,
                        **releves(L, p)})
    return {"paliers": paliers, "limite_tour_p95_10s": (lim or {}).get("limite_tour_p95_10s"),
            "arret": arret(d), "connecteur": _texte(d, "service", "connecteur.txt"),
            "attention": (_texte(d, "service", "attention.txt") or "").split("\n")[0][:150] or None}


def _texte(*p):
    c = os.path.join(*p)
    return open(c).read().strip() if os.path.exists(c) else None


def resume(seance: str, attendu: int, marches: list | None = None) -> None:
    global MARCHES
    if marches:
        MARCHES = marches
    r = {"manifeste": _lire_json(seance, "manifeste.json"), "hote": _lire_json(seance, "hote.json"),
         "sante": _lire_json(seance, "m1-reference", "sante.json"), "marches": {}}
    if r["sante"]:
        r["sante"] = {k: v for k, v in r["sante"].items() if not isinstance(v, list)}
    for cle, _ in MARCHES:
        r["marches"][cle] = marche(seance, cle)
    ref = (r["marches"].get("m1-reference") or {}).get("limite_tour_p95_10s") or {}
    for cle, _ in MARCHES[1:]:
        m = r["marches"].get(cle) or {}
        lim = (m.get("limite_tour_p95_10s") or {}).get("limite")
        if lim and ref.get("limite"):
            m["gain_sur_la_reference"] = round(lim / ref["limite"], 3)
    pre = {c: prefixe(os.path.join(seance, c, "prefixe.json"), attendu) for c in ("m1-reference", "m3-gabarit")
           if os.path.exists(os.path.join(seance, c, "prefixe.json"))}
    r["prefixe"] = pre
    cal = {c: calme(os.path.join(seance, c, "calme")) for c in ("m1-reference", "m3-gabarit")
           if os.path.exists(os.path.join(seance, c, "calme", "rapport-calme.json"))}
    r["calme"] = {c: {k: v for k, v in x.items() if k != "par_tache"} for c, x in cal.items()}
    r["asterisque_gabarit"] = comparer_calmes(cal.get("m1-reference", {}), cal.get("m3-gabarit", {}))
    # en plus, ce que la séance a écrit à part (séance d'après : capacité des robots, accord, rejeu, MTP, santés)
    r["en_plus"] = {}
    for nom in ("capacite-robots.json", "robots-choisis.json", "rejeu/comparaison.json", "rejeu/marges-mtp.json",
                "rejeu/marges-temoin.json", "w3-allege.json", "asterisque-allege.json",
                "rejeu/marges-sansdrop.json", "qualite-allege.json", "decisions.json"):
        x = _lire_json(seance, nom)
        if x is not None:
            r["en_plus"][nom] = _court(x)
    for cle, _ in MARCHES:
        for nom in ("spec.json", "accord.json", "accord-temoin.json", "sante.json"):
            x = _lire_json(seance, cle, nom)
            if x is not None:
                r["en_plus"][f"{cle}/{nom}"] = _court(x)
    json.dump(r, open(os.path.join(seance, "resume.json"), "w"), ensure_ascii=False, indent=1)

    t = [f"== hôte : {(r['hote'] or {}).get('raison')}"]
    if r["sante"]:
        t.append(f"== santé (référence) : {r['sante'].get('request_throughput') or 0:.2f} req/s, "
                 f"premier token p99 {r['sante'].get('p99_ttft_ms') or 0:.0f} ms")
    for cle, nom in MARCHES:
        m = r["marches"].get(cle)
        if m is None:
            t.append(f"== {nom} : pas de mesure"); continue
        if "sautee" in m:
            t.append(f"== {nom} : sautée ({m['sautee']})"); continue
        lim = m["limite_tour_p95_10s"] or {}
        g = f", ×{m['gain_sur_la_reference']} sur la référence" if m.get("gain_sur_la_reference") else ""
        t.append(f"== {nom} : limite {lim.get('limite')} clients/h ({lim.get('methode')}){g} ; {m['arret']}")
        for p in m["paliers"]:
            t.append(f"  {p['debit_par_min']:g}/min : {p['clients']} clients, tour p95 {p['tour_p95_s']} s, "
                     f"{'validé' if p['valide'] else 'rejeté (' + ', '.join(p['conditions_ratees']) + ')'} ; "
                     f"suivants servis au-delà du préfixe {_pc(p['tours_suivants_servis_au_dela_du_prefixe'])}, "
                     f"cache touché {_pc(p['cache_touche'])}, neufs {p['tokens_neufs_par_s']}/s, lot {p['lot_moyen']}, "
                     f"file {p['file_moyenne']}, cache carte {_pc(p['cache_carte_moyen'])}")
    for c, x in (r.get("en_plus") or {}).items():
        t.append(f"== {c} : {json.dumps(x, ensure_ascii=False)[:400]}")
    for c, x in pre.items():
        t.append(f"== préfixe ({c}) : {x['texte']}")
    for c, x in cal.items():
        t.append(f"== calme ({c}) : {x['texte']}")
    a = r["asterisque_gabarit"]
    if a:
        t.append(f"== astérisque du gabarit : réussite {a['gabarit']} contre {a['reference']} à la référence "
                 f"({a['ecart_points']:+} points ; {a['gagnees_par_le_gabarit']} tâches gagnées, "
                 f"{a['perdues_par_le_gabarit']} perdues, sur {a['taches_communes']} communes)")
    open(os.path.join(seance, "resume.txt"), "w").write("\n".join(t) + "\n")


def _court(x):
    """Un résumé lisible : les listes longues coupées, les santés réduites à leurs chiffres clés."""
    if isinstance(x, dict) and "request_throughput" in x:
        return {k: x.get(k) for k in ("request_throughput", "p99_ttft_ms", "median_tpot_ms", "output_throughput")}
    if isinstance(x, dict) and "essais" in x:
        return [{"fournisseur": e["fournisseur"], "paliers": [(p["debit_demande_s"], p["reussis"], p["envoyes"],
                 p["latence_s"]["p50"], p["latence_s"]["p99"]) for p in e["paliers"]], "cout": e.get("cout_total_usd")}
                for e in x["essais"]]
    return x


def _pc(x):
    return "?" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.0f} %"


def main() -> None:
    cmd = sys.argv[1]
    if cmd == "arret":
        print(arret(sys.argv[2]))
    elif cmd == "prefixe":
        print(prefixe(sys.argv[2], int(sys.argv[3]))["texte"])
    elif cmd == "calme":
        print(calme(sys.argv[2])["texte"])
    elif cmd == "resume":
        m = [tuple(x.split(":", 1)) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else None
        resume(sys.argv[2], int(sys.argv[3]), m)
    elif cmd == "robots":
        print(robots(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]) if len(sys.argv) > 4 else None))
    elif cmd in ("decider_drop", "decider_variante"):
        seance = sys.argv[2]
        chemin = os.path.join(seance, "decisions.json")
        dec = _lire_json(chemin) or {}
        lim = lambda m: ((_lire_json(seance, m, "limite.json") or {}).get("limite_tour_p95_10s") or {}).get("limite")
        if cmd == "decider_drop":
            d = decider_drop(_lire_json(seance, "m3-sansdrop", "spec.json") or {}, _lire_json(seance, "rejeu", "marges-sansdrop.json") or {},
                             lim("m3-sansdrop"), lim("m2-mtp"))
            dec["D1"] = d
            ok = d["retenu"]
        else:   # decider_variante SEANCE <marche du service retenu sans la variante> [final]
            service = sys.argv[3]
            g = lambda x: ((_lire_json(seance, "m4-cumul", x, "rapport-calme.json") or {}).get("graves") or 0)
            final = len(sys.argv) > 4 and sys.argv[4] == "final"
            d = decider_variante(lim("m4-cumul"), lim(service), _lire_json(seance, "w3-allege.json") or {},
                                 (g("w3-sans"), g("w3-avec")), (_lire_json(seance, "qualite-finale.json") or {}) if final else None)
            dec["D2" + ("" if final else "_provisoire")] = d
            ok = d["retenue"]
        json.dump(dec, open(chemin, "w"), ensure_ascii=False, indent=1)
        print(("OUI : " if ok else "NON : ") + " ; ".join(d["raisons"]))
        sys.exit(0 if ok else 1)
    elif cmd == "capacite_suffit":
        ok, texte = capacite_suffit(sys.argv[2], float(sys.argv[3]))
        print(("suffisante : " if ok else "INSUFFISANTE : ") + texte)
        sys.exit(0 if ok else 1)
    elif cmd == "hote_selon_memoire":
        print(json.dumps(hote_selon_memoire(int(sys.argv[2])), ensure_ascii=False))
    elif cmd == "kv_max_sur":
        print(json.dumps(kv_max_sur(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 1.0)))
    elif cmd == "temps_service":
        print(json.dumps(temps_service(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None), ensure_ascii=False))
    elif cmd == "cache_hote":   # cache_hote AVANT APRES [DURÉE_S HÔTE_GIO]
        print(json.dumps(cache_hote(sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else None,
                                    float(sys.argv[5]) if len(sys.argv) > 5 else None), ensure_ascii=False))
    elif cmd == "cpu_palier":
        print(json.dumps(cpu_palier(sys.argv[2]), ensure_ascii=False))
    elif cmd == "octets_par_sequence":
        print(json.dumps(octets_par_sequence(sys.argv[2], sys.argv[3]), ensure_ascii=False))
    elif cmd == "palier_etat":
        print(palier_etat(sys.argv[2]))
    elif cmd == "palier_etat_v10":
        print(palier_etat_v10(sys.argv[2]))
    elif cmd == "palier_ligne":
        print(palier_ligne(sys.argv[2]))
    elif cmd == "fusion_grille":
        print(fusion_grille(sys.argv[2]))
    elif cmd == "a_rejouer":
        print(" ".join(f"{x:g}" for x in a_rejouer(sys.argv[2])))
    elif cmd == "fusionner":
        print(fusionner(sys.argv[2]))
    elif cmd == "spec":
        print(json.dumps(spec(sys.argv[2], sys.argv[3]), ensure_ascii=False))
    else:
        raise SystemExit(f"commande inconnue : {cmd}")


if __name__ == "__main__":
    main()
