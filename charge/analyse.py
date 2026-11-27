"""Les chiffres d'un palier et sa validation (protocole v5 §5, §7, §12.3, §12.4).

Tout se lit dans le journal de la séance, rien dans les histogrammes de vLLM (contrôle croisé seulement).
Les clients du palier sont ceux **arrivés** (heure prévue) pendant sa fenêtre ; chacun a une ligne `prevue`,
et une conversation sans ligne de fin compte comme « non finie », donc comme une panne.

Conventions (écrites ici pour être refaites à la main) :
- quantile au rang le plus proche (`stats.quantile`) ;
- tour = fin de la réponse finale − heure **prévue** d'envoi ; un tour raccroché compte comme infini (il a dépassé
  la patience, donc le seuil) ; un tour qui finit en panne (format, outil, erreur du modèle, plus de 8 appels)
  sort de la distribution des délais et compte dans les pannes ;
- premier token d'un appel = premier token − heure **prévue** de l'appel ; un appel annulé sans premier token
  compte comme un dépassement s'il a attendu plus de 2 s, sinon il sort du décompte ; un appel en erreur sort
  du décompte (c'est une panne) ;
- régime stable : moitié 2 ≤ max(1,2 × moitié 1, moitié 1 + plancher) pour le tour p95 (tous les tours dont
  l'heure prévue tombe dans la moitié), les requêtes en attente dans vLLM, l'occupation du cache KV et l'âge de
  la plus vieille requête sans premier token (moyennes des relevés). Planchers : 0,5 s ; 1 requête ; 2 points ;
  0,25 s (sans plancher, un rapport de deux petits nombres rejetterait un palier calme).
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os

from charge import garde_robots as gr
from charge.journal import lire
from charge.stats import clopper_pearson, depassements_toleres, moyenne, quantile

SEUILS = {"tour_p95_s": 10.0, "premier_token_s": 2.0, "pannes_max": 0.01, "derive_max": 0.20,
          "temperature_max_c": 87.0, "retard_envoi_p99_s": 0.050, "orphelines_consecutives": 3,
          # robots à l'heure (§ 7.10, révisé le 10/11 sur 43 paliers) : sur les premiers tours arrivés dans la fenêtre
          "robot_retard_part_max": 0.01, "robot_retard_max_s": 20.0, "robot_retard_effet_max": 0.01}
# Carte saine (§ 7.5, corrigée le 10/11) : aucun ralentissement matériel ou thermique pendant la fenêtre, lu dans
# `clocks_event_reasons.active` de nvidia-smi (champ « bridage » de la sonde, masque de NVML), et une température sous
# 87 °C. La baisse de fréquence par le plafond de puissance (SW power cap, 0x4) est le régime normal d'une H100 chargée :
# publiée, jamais un rejet. Le freinage matériel de puissance (0x80) est un ralentissement matériel.
RALENTISSEMENTS = {0x08: "HW slowdown", 0x20: "SW thermal slowdown", 0x40: "HW thermal slowdown", 0x80: "HW power brake slowdown"}
# Le chiffre (§ 6, corrigé le 10/11) : chaque condition chiffrée interpolée jusqu'à son seuil entre la borne basse et
# la borne haute ; le plus petit débit de franchissement.
CONDITIONS_CHIFFREES = {"p95": ("tour p95", "tour_p95_s"), "ttft_p99": ("premier token p99", "premier_token_s")}
# Régime stable (§ 7.4) : la seconde moitié de la fenêtre ne dépasse pas la première de plus de derive_max (20 %),
# ou de ces planchers absolus si c'est plus : tour p95 0,5 s ; file d'attente 1 requête ; occupation du cache 2 points ;
# âge de la plus vieille attente 0,25 s (relecture de Fable, I4 e : écrits ici et testés, charge/tests/test_analyse.py).
PLANCHERS = {"tour_p95_s": 0.5, "attente": 1.0, "kv": 0.02, "age_attente_s": 0.25}
# Clients uniques (§ 3, B2) : au premier appel d'un client, le cache ne sert rien au-delà du préfixe partagé ; un écart
# de moins d'un bloc de cache (16 tokens) est toléré (arrondi du préfixe au bloc).
TOLERANCE_PREFIXE_TOKENS = 16
PANNES = {"raccroche", "plus_de_8_appels", "format", "erreur_outil", "erreur_agent", "trop_de_tours", "non_finie", "refus"}
INSTRUMENT = {"instrument", "instrument_generateur"}
INF = float("inf")
APPELS_MIN_P99 = math.ceil(math.log(0.01) / math.log(0.99))  # 459 : en dessous, même 0 dépassement ne certifie pas le p99


def _r(x, n=3):
    if x is None:
        return None
    if isinstance(x, float) and math.isinf(x):
        return "inf"
    return round(x, n)


def bornes_paliers(L: list[dict]) -> dict[int, dict]:
    b: dict[int, dict] = collections.defaultdict(dict)
    for l in L:
        if l["type"] == "palier":
            b[l["palier"]][l["evenement"]] = l["t"]
            b[l["palier"]].setdefault("debit", l.get("debit"))
    fin_vidage = next((l["t"] for l in L if l["type"] == "palier" and l["evenement"] == "fin_vidage"), None)
    for i, d in b.items():
        d["fin"] = b.get(i + 1, {}).get("chauffe", fin_vidage)
    return dict(b)


def duree_tour(t: dict) -> float | None:
    if t["resultat"] == "ok":
        return t["fin"] - t["prevu"]
    if t["resultat"] == "raccroche":
        return INF
    return None


def ttft_appel(a: dict, seuil: float) -> float | None:
    if a["premier"] is not None:
        return a["premier"] - a["prevu"]
    if a["statut"] == "annule":
        return INF if a["fin"] - a["prevu"] > seuil else None
    return None


def bits_bridage(v) -> int | None:
    """Le masque `clocks_event_reasons.active` de nvidia-smi (« 0x0000000000000004 »), ou None s'il est illisible."""
    if isinstance(v, (int, float)):
        return int(v)
    try:
        return int(str(v).strip(), 16)
    except ValueError:
        return None


def _moitie(valeurs_t, debut, fin):
    return [v for t, v in valeurs_t if debut <= t < fin and v is not None]


def analyser_palier(L: list[dict], i: int, seuils: dict = SEUILS, rejeu_sans_robots: bool = False) -> dict:
    b = bornes_paliers(L)[i]
    f0, f1 = b["fenetre"], b["fin_fenetre"]
    d0, dfin = b["chauffe"], b.get("fin") or max(l.get("t", 0) for l in L if "t" in l)
    prevues = {l["numero"]: l for l in L if l["type"] == "prevue"}
    clients = sorted(n for n, l in prevues.items() if l["fenetre"] == i)
    par_heure = sorted(n for n, l in prevues.items() if f0 <= l["prevu"] < f1)
    convs = {l["numero"]: l for l in L if l["type"] == "conversation"}
    conv_vers_num = {l["conv"]: l["numero"] for l in L if l["type"] in ("tour",)}
    conv_vers_num.update({l["conv"]: l["numero"] for l in L if l["type"] == "conversation" and l["conv"]})
    ens = set(clients)

    # ---- résultats des conversations
    resultats = collections.Counter()
    for n in clients:
        resultats[convs[n]["resultat"] if n in convs else "non_finie"] += 1
    pannes = sum(v for k, v in resultats.items() if k in PANNES)
    instrument = sum(v for k, v in resultats.items() if k in INSTRUMENT)
    finies = resultats.get("finie", 0)
    reussies = sum(1 for n in clients if n in convs and convs[n]["resultat"] == "finie" and convs[n]["reussie"])
    graves = sum((convs[n].get("graves") or 0) for n in clients if n in convs)
    nb = len(clients)

    # ---- tours et appels des clients de la fenêtre
    tours_tous = [l for l in L if l["type"] == "tour"]
    tours = [t for t in tours_tous if t["numero"] in ens]
    durees = [d for d in (duree_tour(t) for t in tours) if d is not None]
    appels = [a for a in L if a["type"] == "appel" and conv_vers_num.get(a["conv"]) in ens]
    ttft = [x for x in (ttft_appel(a, seuils["premier_token_s"]) for a in appels) if x is not None]
    depasse = sum(1 for x in ttft if x > seuils["premier_token_s"])
    tolere = depassements_toleres(len(ttft)) if ttft else -1
    tpot = [(a["fin"] - a["premier"]) / (a["generes"] - 1) for a in appels
            if a["statut"] == "ok" and a["premier"] is not None and (a["generes"] or 0) > 1]
    appels_par_tour = collections.Counter(t["appels"] for t in tours if t["resultat"] == "ok")

    # ---- régime stable : moitiés de la fenêtre
    mi = (f0 + f1) / 2
    sondes = [l for l in L if l["type"] == "sonde"]
    vllm = [l for l in sondes if l["src"] == "vllm" and "erreur" not in l]
    vol = [l for l in sondes if l["src"] == "vol"]
    serie = {
        "tour_p95_s": [(t["prevu"], duree_tour(t)) for t in tours_tous],
        "attente": [(l["t"], l.get("waiting")) for l in vllm],
        "kv": [(l["t"], l.get("kv")) for l in vllm],
        "age_attente_s": [(l["t"], l.get("age_plus_vieille_attente")) for l in vol],
    }
    derive = {}
    for k, s in serie.items():
        m1, m2 = _moitie(s, f0, mi), _moitie(s, mi, f1)
        if k == "tour_p95_s":
            v1, v2 = quantile(m1, .95), quantile(m2, .95)
        else:
            v1, v2 = moyenne(m1), moyenne(m2)
        if v1 is None or v2 is None:
            derive[k] = {"moitie_1": _r(v1), "moitie_2": _r(v2), "tenu": None}
            continue
        borne = max(v1 * (1 + seuils["derive_max"]), v1 + PLANCHERS[k])
        derive[k] = {"moitie_1": _r(v1), "moitie_2": _r(v2), "borne": _r(borne), "tenu": bool(v2 <= borne)}
    stable_ok = all(v["tenu"] is not False for v in derive.values())

    # ---- carte saine (§ 7.5) : ralentissements matériels ou thermiques et température pendant la fenêtre ; la
    # fréquence (chauffe, fenêtre) est publiée, sa baisse sous le plafond de puissance ne rejette pas
    carte_t = [l for l in sondes if l["src"] == "carte"]
    carte = [l for l in carte_t if isinstance(l.get("frequence_sm_mhz"), (int, float))]
    fq_ch = moyenne(l["frequence_sm_mhz"] for l in carte if d0 <= l["t"] < f0)
    fq_fe = moyenne(l["frequence_sm_mhz"] for l in carte if f0 <= l["t"] < f1)
    fen_carte = [l for l in carte_t if f0 <= l["t"] < f1]
    masque = 0
    for l in fen_carte:
        masque |= bits_bridage(l.get("bridage")) or 0
    ralentis = {nom: sum(1 for l in fen_carte if (bits_bridage(l.get("bridage")) or 0) & bit) for bit, nom in RALENTISSEMENTS.items()}
    ralentis = {k: v for k, v in ralentis.items() if v}
    t_max = max((l["temperature_c"] for l in fen_carte if isinstance(l.get("temperature_c"), (int, float))), default=None)
    carte_ok = None if not fen_carte else (not ralentis and (t_max is None or t_max < seuils["temperature_max_c"]))
    simulee = any(l.get("simulee") for l in carte_t)

    # ---- le générateur n'est pas le goulot (pendant tout le palier)
    retards = [t["retard_envoi"] for t in tours_tous if t.get("retard_envoi") is not None and d0 <= t["prevu"] < dfin]
    retards += [a["envoi"] - a["prevu"] for a in L if a["type"] == "appel" and a["rang"] > 0 and a["envoi"] is not None
                and d0 <= a["prevu"] < dfin]
    cpu = [l for l in sondes if l["src"] == "cpu" and d0 <= l["t"] < dfin]
    r99 = quantile(retards, .99)
    gen_ok = r99 is not None and r99 < seuils["retard_envoi_p99_s"]
    # générateur en plusieurs processus (charge/moteur_multi.py) : un travailleur mort, un tube fermé ou saturé
    # écrit « palier / invalide » : le palier tombe pour l'instrument, quel que soit le reste
    if "invalide" in b:
        gen_ok = False
    robot_en_retard = sum(1 for t in tours_tous if (t.get("retard_robot") or 0) > 0 and d0 <= t["prevu"] < dfin)
    # robots à l'heure (§ 7.10) : les premiers tours (tour 0) dont l'heure prévue tombe dans la fenêtre. Gêné par
    # l'instrument (§ 12) si (a) plus de 1 % ont un retard, (b) un retard dépasse 20 s (patience − seuil du tour), ou
    # (c) la somme des retards dépasse 1 % du temps des conversations arrivées dans la fenêtre (de l'arrivée à la fin)
    premiers_tours = [t for t in tours_tous if t.get("tour") == 0 and f0 <= t["prevu"] < f1]
    retards_r = [t["retard_robot"] for t in premiers_tours if (t.get("retard_robot") or 0) > 0]
    temps_convs = sum(convs[n]["fin"] - prevues[n]["prevu"] for n in clients if n in convs)
    robots = {"premiers_tours": len(premiers_tours), "en_retard": len(retards_r),
              "part": _r(len(retards_r) / len(premiers_tours), 4) if premiers_tours else None,
              "max_s": _r(max(retards_r), 3) if retards_r else 0.0, "somme_s": _r(sum(retards_r), 3),
              "effet": _r(sum(retards_r) / temps_convs, 5) if temps_convs > 0 else None}
    robots_ok = not ((robots["part"] or 0) > seuils["robot_retard_part_max"]
                     or robots["max_s"] > seuils["robot_retard_max_s"]
                     or (robots["effet"] or 0) > seuils["robot_retard_effet_max"])
    rejeu = bool(rejeu_sans_robots)
    if rejeu:   # rejeu sans robots (banc/plan-optimisation.md § 1.2, 6) : § 7.10 sans objet, la latence est tirée
        robots_ok = True

    # ---- générations orphelines
    vol_p = [l for l in vol if d0 <= l["t"] < dfin]
    orph_max = max((l["exces_consecutifs"] for l in vol_p), default=0)
    orph_ok = orph_max < seuils["orphelines_consecutives"]

    # ---- loi de Little (contrôle de l'instrument, pas une règle de validation)
    L_moy = moyenne(l["conversations_ouvertes"] for l in vol if f0 <= l["t"] < f1)
    lam = len(par_heure) / (f1 - f0) if f1 > f0 else None
    W = moyenne(convs[n]["fin"] - prevues[n]["prevu"] for n in clients if n in convs)
    little = None if not (L_moy and lam and W) else {"L_mesure": _r(L_moy, 2), "lambda_W": _r(lam * W, 2),
                                                      "ecart": _r(L_moy / (lam * W) - 1, 3)}

    # ---- cache servi au-delà du règlement sur le premier appel de chaque client (B2)
    premiers = [a for a in appels if a["tour"] == 0 and a["rang"] == 0 and a["tokens_cache"] is not None]
    t_pref = quantile([a["tokens_cache"] for a in premiers], .5)
    au_dela = [max(0, a["tokens_cache"] - t_pref) for a in premiers] if premiers else []
    cache = {"tokens_prefixe_partage": t_pref, "premiers_appels": len(premiers),
             "part_au_dela_du_prefixe": _r(sum(1 for x in au_dela if x > TOLERANCE_PREFIXE_TOKENS) / len(au_dela), 4) if au_dela else None}

    # ---- file d'attente contre lot (§ 7.8) : en moyenne sur la fenêtre, moins de requêtes en attente qu'en service
    v_fen = [l for l in vllm if f0 <= l["t"] < f1 and l.get("waiting") is not None and l.get("running") is not None]
    file_moy = moyenne(l["waiting"] for l in v_fen)
    lot_moy = moyenne(l["running"] for l in v_fen)
    file_ok = True if not v_fen else file_moy < max(lot_moy, 1e-9) or file_moy == 0

    lo, hi = clopper_pearson(pannes, nb)
    conditions = {
        "tour_p95": quantile(durees, .95) is not None and quantile(durees, .95) < seuils["tour_p95_s"],
        "premier_token_p99": bool(ttft) and depasse <= tolere,
        "pannes": nb > 0 and pannes / nb <= seuils["pannes_max"],
        "regime_stable": stable_ok,
        "carte_saine": carte_ok if carte_ok is not None else True,
        "orphelines": orph_ok,
        "generateur": gen_ok,
        "file_lot": file_ok,
        "cache_au_dela": cache["part_au_dela_du_prefixe"] in (None, 0, 0.0),
        "robots_a_l_heure": robots_ok,
    }
    valide = all(conditions.values()) and instrument == 0
    # (relance v10, mesures/v10-23-11.md) les refus des robots pendant le palier (chauffe comprise, jusqu'à sa fin) et la
    # série persistante éventuelle (charge/garde_robots.py) ; « interrompu » : la garde a arrêté le palier en cours
    refus_robots = gr.bilan_journal(L, d0, dfin)
    return {
        "palier": i, "debit_par_min": b.get("debit"), "debit_par_heure": _r(lam * 3600, 1) if lam else None,
        "fenetre": [f0, f1], "chauffe_s": _r(f0 - d0, 1), "clients": nb, "clients_par_heure_prevue": len(par_heure),
        "accord_fenetre": clients == par_heure,
        "resultats": dict(resultats), "finies": finies, "reussies": reussies, "graves": graves,
        "pannes": {"nombre": pannes, "taux": _r(pannes / nb, 4) if nb else None, "fourchette_95": [_r(lo, 4), _r(hi, 4)],
                   "note": "règle à compter sur les deux séances réunies (I2)"},
        "instrument": instrument,
        "tours": {"nombre": len(durees), "p50_s": _r(quantile(durees, .5)), "p95_s": _r(quantile(durees, .95)),
                  "max_s": _r(max(durees) if durees else None), "raccroches": sum(1 for d in durees if math.isinf(d))},
        "premier_token": {"appels": len(ttft), "depassements": depasse, "toleres": tolere,
                          "appels_minimum": APPELS_MIN_P99,
                          "p99_observe_s": _r(quantile(ttft, .99)), "p50_s": _r(quantile(ttft, .5))},
        "temps_par_token": {"moyenne_s": _r(moyenne(tpot), 4), "p99_s": _r(quantile(tpot, .99), 4), "note": "diagnostic (M2)"},
        "appels_par_tour": dict(sorted(appels_par_tour.items())),
        "derive": derive,
        "carte": {"frequence_chauffe": _r(fq_ch, 1), "frequence_fenetre": _r(fq_fe, 1),
                  "baisse_frequence": _r(1 - fq_fe / fq_ch, 4) if fq_ch and fq_fe is not None else None,
                  "bridage_vu": hex(masque), "ralentissements": ralentis, "temperature_max_c": _r(t_max, 1),
                  "releves_fenetre": len(fen_carte), "simulee": simulee},
        "generateur": {"retard_envoi_p99_s": _r(r99, 4), "retard_envoi_max_s": _r(max(retards) if retards else None, 4),
                       "mesures": len(retards), "robot_en_retard": robot_en_retard,
                       "robots_a_l_heure": {**robots, "sans_objet_rejeu": rejeu},
                       "cpu_generateur_moyen": _r(moyenne(l.get("cpu_generateur") for l in cpu), 1),
                       "cpu_generateur_max": _r(max((l.get("cpu_generateur") or 0) for l in cpu), 1) if cpu else None,
                       "retard_boucle_p99_s": _r(quantile([l["retard_boucle_s"] for l in cpu], .99), 4),
                       "cpu_modele_moyen": _r(moyenne(l.get("cpu_modele") for l in cpu if "cpu_modele" in l), 1)},
        "orphelines": {"exces_consecutifs_max": orph_max,
                       "secondes_avec_exces": sum(1 for l in vol_p if l["exces"] > 0)},
        "little": little,
        "cache": cache,
        "file_lot": {"file_moyenne": _r(file_moy, 2), "lot_moyen": _r(lot_moy, 2)},
        "tokens": {"entree_moy": _r(moyenne(a["tokens_entree"] for a in appels if a["tokens_entree"]), 1),
                   "cache_moy": _r(moyenne(a["tokens_cache"] for a in appels if a["tokens_cache"] is not None), 1),
                   "generes_moy": _r(moyenne(a["generes"] for a in appels if a["generes"] is not None), 1)},
        "refus_robots": refus_robots, "interrompu": "interrompu" in b,
        # (relance v10) le générateur a invalidé le palier (travailleur mort ou muet, tube fermé, file saturée, garde)
        "invalide_generateur": "invalide" in b,
        "invalide_raisons": sorted({l.get("raison") or "" for l in L if l["type"] == "palier" and l.get("evenement") == "invalide"
                                    and l.get("palier") == i}) or None,
        "conditions": conditions, "valide": valide, "a_rejouer": instrument > 0 or "interrompu" in b,
    }


def analyser(chemin: str, seuils: dict = SEUILS) -> dict:
    L = lire(chemin)
    tete = next(l for l in L if l["type"] == "seance")
    rejeu = bool((tete.get("config") or {}).get("rejeu"))
    paliers = [analyser_palier(L, i, seuils, rejeu) for i in sorted(bornes_paliers(L)) if "fin_fenetre" in bornes_paliers(L)[i]]
    return {"journal": chemin, "seance": {k: tete.get(k) for k in ("debut_mur", "graine", "empreinte", "banc", "robot", "depot")},
            "paliers": paliers}


def pannes_reunies(rapports: list[dict], palier: int = -1) -> dict:
    """Règle des pannes sur deux séances réunies (I2)."""
    n = sum(r["paliers"][palier]["clients"] for r in rapports)
    k = sum(r["paliers"][palier]["pannes"]["nombre"] for r in rapports)
    lo, hi = clopper_pearson(k, n)
    return {"clients": n, "pannes": k, "taux": _r(k / n, 4) if n else None, "fourchette_95": [_r(lo, 4), _r(hi, 4)],
            "tenu": n > 0 and k / n <= SEUILS["pannes_max"]}


def interpoler_limite(points: list[tuple[float, float]], seuil: float = 10.0) -> dict:
    """Débit où le tour p95 atteint le seuil, par interpolation linéaire entre les deux débits qui l'encadrent (I8)."""
    p = sorted((d, v) for d, v in points)
    for (d1, v1), (d2, v2) in zip(p, p[1:]):
        if v1 < seuil <= v2:
            v2f = v2 if not math.isinf(v2) else None
            if v2f is None:
                return {"limite": d1, "methode": "borne basse (p95 infini au-dessus)", "encadrement": [d1, d2]}
            return {"limite": round(d1 + (seuil - v1) * (d2 - d1) / (v2f - v1), 3), "methode": "linéaire",
                    "encadrement": [d1, d2]}
    if p and all(v < seuil for _, v in p):
        return {"limite": None, "methode": f"au-delà du plus haut débit mesuré ({p[-1][0]})"}
    return {"limite": None, "methode": f"en deçà du plus bas débit mesuré ({p[0][0] if p else '?'})"}


def _valeur(x):
    return math.inf if x == "inf" else x


def limite_validee(paliers: list[dict], seuil: float = 10.0, seuil_premier_token: float = 2.0) -> dict:
    """Le chiffre du § 6 (corrigé le 10/11), interpolé seulement depuis un palier **validé** (relecture de Fable, I4 c) :
    borne basse = le plus haut palier validé, borne haute = le palier joué juste au-dessus. Chaque condition chiffrée
    (tour p95 jusqu'à `seuil`, premier token p99 jusqu'à `seuil_premier_token`) est interpolée linéairement entre les
    deux bornes jusqu'à son seuil ; **le chiffre est le plus petit de ces débits de franchissement**.
    `paliers` : [{"debit_h", "p95", "valide", "ttft_p99" (facultatif)}].
    - aucun palier validé : pas de limite ;
    - le plus haut validé est le dernier joué : « au moins » ce débit ;
    - une condition franchit son seuil entre les bornes : interpolation (valeur infinie au-dessus : la borne basse ;
      déjà au seuil sur la borne basse validée : la borne basse) ;
    - la borne haute n'est rejetée que pour une condition non chiffrée : la borne basse."""
    p = sorted(paliers, key=lambda x: x["debit_h"])
    k = max((i for i, x in enumerate(p) if x["valide"]), default=None)
    if k is None:
        return {"limite": None, "methode": "aucun palier validé"}
    bas = p[k]
    if k == len(p) - 1:
        return {"limite": bas["debit_h"], "methode": "au moins le dernier palier validé", "encadrement": [bas["debit_h"], None]}
    haut = p[k + 1]
    d1, d2 = bas["debit_h"], haut["debit_h"]
    franchit = {}
    for cle, s in (("p95", seuil), ("ttft_p99", seuil_premier_token)):
        v1, v2 = _valeur(bas.get(cle)), _valeur(haut.get(cle))
        if v1 is None or v2 is None or v2 < s:
            continue
        if v1 >= s or math.isinf(v2):
            franchit[cle] = d1
        else:
            franchit[cle] = round(d1 + (s - v1) * (d2 - d1) / (v2 - v1), 3)
    if not franchit:
        return {"limite": d1, "methode": "borne basse : le palier suivant est rejeté sans franchir de seuil chiffré",
                "encadrement": [d1, d2]}
    cle = min(franchit, key=franchit.get)
    nom = CONDITIONS_CHIFFREES[cle][0]
    methode = ("borne basse (" + nom + " au seuil ou infini au-dessus)" if franchit[cle] == d1
               else "linéaire, depuis le plus haut palier validé, " + nom)
    return {"limite": franchit[cle], "methode": methode, "condition": nom,
            "franchissements": {CONDITIONS_CHIFFREES[c][0]: v for c, v in franchit.items()}, "encadrement": [d1, d2]}


def resume(r: dict) -> str:
    lignes = []
    for p in r["paliers"]:
        c = p["conditions"]
        o = lambda x: "oui" if x else "NON"  # noqa: E731
        lignes += [
            f"Palier {p['palier']} : {p['debit_par_min']} clients/min prévus ({p['debit_par_heure']} /h mesurés dans la fenêtre), "
            f"chauffe {p['chauffe_s']} s, {p['clients']} clients dans la fenêtre",
            f"  tour p95 {p['tours']['p95_s']} s sur {p['tours']['nombre']} tours (raccrochés {p['tours']['raccroches']}) : {o(c['tour_p95'])}",
            f"  premier token : {p['premier_token']['depassements']} dépassements de 2 s sur {p['premier_token']['appels']} appels, "
            + (f"{p['premier_token']['toleres']} tolérés" if p['premier_token']['toleres'] >= 0 else
               f"trop peu d'appels pour certifier un p99 (au moins {APPELS_MIN_P99})")
            + f" (p99 observé {p['premier_token']['p99_observe_s']} s) : {o(c['premier_token_p99'])}",
            f"  pannes {p['pannes']['nombre']} / {p['clients']} ({p['resultats']}) : {o(c['pannes'])}",
            f"  régime stable : {o(c['regime_stable'])} " + ", ".join(
                f"{k} {v['moitie_1']}→{v['moitie_2']}" for k, v in p["derive"].items()),
            f"  carte saine : {o(c['carte_saine'])}{' (relevé simulé)' if p['carte']['simulee'] else ''} "
            f"(ralentissements {p['carte'].get('ralentissements') or 'aucun'}, {p['carte'].get('temperature_max_c')} °C au plus) ; "
            f"orphelines : {o(c['orphelines'])} (excès consécutif max {p['orphelines']['exces_consecutifs_max']})",
            f"  générateur : retard d'envoi p99 {p['generateur']['retard_envoi_p99_s']} s (max {p['generateur']['retard_envoi_max_s']}) "
            f"sur {p['generateur']['mesures']} envois, CPU moyen {p['generateur']['cpu_generateur_moyen']} % : {o(c['generateur'])}",
            f"  Little : {p['little']} ; cache au-delà du préfixe partagé sur le premier appel : {p['cache']['part_au_dela_du_prefixe']}",
            *([f"  robots refusés : {p['refus_robots']['refus']} ({p['refus_robots']['par_code']}), plus longue série "
               f"{p['refus_robots']['serie_max_s']} s{' : PERSISTANTE' if p['refus_robots']['persistant'] else ''}"
               f"{' ; palier INTERROMPU par la garde' if p.get('interrompu') else ''}"]
              if (p.get('refus_robots') or {}).get('refus') or p.get('interrompu') else []),
            f"  → palier {'VALIDÉ' if p['valide'] else 'REJETÉ'}{' (instrument en panne : à rejouer)' if p['a_rejouer'] else ''}",
        ]
    return "\n".join(lignes)


def main() -> None:
    a = argparse.ArgumentParser(description="Analyse d'un journal de séance")
    a.add_argument("journal")
    a.add_argument("--json", action="store_true")
    x = a.parse_args()
    r = analyser(x.journal)
    with open(os.path.join(os.path.dirname(x.journal), "rapport.json"), "w") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False, indent=1) if x.json else resume(r))


if __name__ == "__main__":
    main()
