"""La recherche conjointe : l'espace des leviers, ses contraintes, et le choix de la combinaison suivante (E3 v25).

banc/plan-optimisation.md, § 3.2 et § 6. Tous les leviers à la fois, choix et nombres mêlés ; trois fidélités :
  1. le banc des pas (`outils/banc_des_pas.py`, 10 min) pour les leviers de vitesse du pas ;
  2. le palier rejoué sans robots (§ 1, 37 min) pour les combinaisons complètes ;
  3. les robots, pour les 2 meilleures seulement.

Ce module ne lance rien : il dit **quoi** jouer (`vers_service`), **quelles** combinaisons sont permises
(`contraintes`), lesquelles jouer en premier (`plan_fidelite_basse`), et laquelle ensuite (`choisir_suivante`), à
partir des mesures déjà faites. Bibliothèque standard seulement ; l'a priori est `modele_capacite.debit_v15`.

Familles (§ 6.2) : 1 = mêmes réponses exactes (rejeu forcé seulement si les nombres bougent) ; 2 = agent modifié
(qualité au calme, 360 conversations, publié à part).
"""
from __future__ import annotations

import json
import math
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# ------------------------------------------------------------------ l'espace
# etat : "pret" (jouable aujourd'hui), "apres_k3" (FP8 réparé : entre après ses contrôles de justesse),
# "a_construire" (hors de l'espace tant que le code n'existe pas).


@dataclass(frozen=True)
class Levier:
    nom: str
    valeurs: tuple
    defaut: object
    etage: str              # "vitesse" (banc des pas) ou "ordonnanceur" (palier rejoué seulement)
    famille: int = 1
    nombres: bool = False   # vrai : les nombres bougent (rejeu forcé avant d'entrer dans le chiffre)
    etat: dict = field(default_factory=dict)   # valeur -> état, si une valeur n'est pas encore prête


LEVIERS = (
    Levier("spec_tokens", (2, 3, 4, 5), 3, "vitesse"),
    Levier("brouillon", ("mtp", "mtp+suffixes"), "mtp", "vitesse", etat={"mtp+suffixes": "a_construire"}),
    Levier("attention", ("auto", "fa4"), "auto", "vitesse", nombres=True),
    Levier("graphes", ("FULL_AND_PIECEWISE", "PIECEWISE", "FULL_DECODE_ONLY"), "FULL_AND_PIECEWISE", "vitesse"),
    Levier("decoupes", (8, 16, 32), 32, "vitesse", nombres=True),
    Levier("cache", ("bf16", "fp8_repare"), "bf16", "vitesse", nombres=True, etat={"fp8_repare": "apres_k3"}),
    Levier("cascade", (False, True), False, "vitesse", nombres=True),
    Levier("poids", ("fp8_en_ligne", "w4a8"), "fp8_en_ligne", "vitesse", nombres=True, etat={"w4a8": "a_construire"}),
    Levier("f1_retention", (0, 32), 0, "ordonnanceur"),
    Levier("lot_tokens", (2048, 4096, 8192, 16384), 4096, "ordonnanceur"),
    Levier("sequences", (32, 48, 64, 96, 128), 64, "ordonnanceur"),
    Levier("seuil_long", (0, 512, 1024, 2048), 0, "ordonnanceur"),
    Levier("cache_gio", (37.32, 40.0, 42.57), 37.32, "ordonnanceur"),   # v26 : --kv-cache-memory-bytes (vLLM propose 42,57)
    Levier("connecteur", ("simple", "natif"), "simple", "ordonnanceur"),  # natif : machine à /dev/shm >= 420 Gio
    Levier("frontal", ("python", "rust", "deux_api"), "python", "ordonnanceur"),
    Levier("ids_tokens", (False, True), False, "ordonnanceur"),          # l'agent envoie le gabarit déjà rendu
    Levier("asynchrone", ("auto", "oui"), "auto", "ordonnanceur"),
    Levier("echeance", (False, True), False, "ordonnanceur"),
    Levier("agent", ("normal", "allege"), "normal", "ordonnanceur", famille=2),
)
PAR_NOM = {l.nom: l for l in LEVIERS}
FAMILLE2 = {("agent", "allege"), ("poids", "w4a8")}
GREFFON_CASCADE = "kernel/cascade_prefixe/greffon"
GREFFON_FP8 = "kernel/fa4_fp8_pages/greffon"
OCTETS_CACHE = {40.0: 40 * 2**30, 42.57: 45_708_258_816}   # 42,57 Gio : la valeur que propose vllm.log du 10/11
CAPTURE_MAX = 512          # max_cudagraph_capture_size de vLLM 0.32 (vllm.log du 10/11)


def defaut():
    return {l.nom: l.defaut for l in LEVIERS}


def etats_permis(etape_k3_passee=False):
    ok = {"pret"}
    if etape_k3_passee:
        ok.add("apres_k3")
    return ok


def contraintes(c, etape_k3_passee=False):
    """Les raisons pour lesquelles la combinaison `c` n'est pas jouable (liste vide : jouable)."""
    r = []
    for l in LEVIERS:
        if c[l.nom] not in l.valeurs:
            r.append(f"{l.nom}={c[l.nom]!r} hors de l'espace")
        etat = l.etat.get(c[l.nom], "pret")
        if etat not in etats_permis(etape_k3_passee):
            r.append(f"{l.nom}={c[l.nom]!r} : {etat}")
    if c["cache"] == "fp8_repare" and c["attention"] != "fa4":
        r.append("le FP8 réparé n'existe qu'avec FA4 partout")
    if c["cascade"] and c["cache"] != "bf16":
        r.append("cascade et FP8 réparé : un seul greffon à la fois, et la cascade ne déquantifie pas")
    if c["cascade"] and c["attention"] != "fa4":
        r.append("la cascade appelle FA4 pour les têtes de 512")
    if c["lot_tokens"] < c["sequences"] * (c["spec_tokens"] + 1):
        r.append("--max-num-batched-tokens doit loger un pas de décodage de tout le lot (séquences × (tokens devinés + 1))")
    if c["seuil_long"] and c["seuil_long"] >= c["lot_tokens"]:
        r.append("--long-prefill-token-threshold doit rester sous --max-num-batched-tokens")
    return r


def avertissements(c):
    a = []
    if c["graphes"] != "PIECEWISE" and c["sequences"] * (c["spec_tokens"] + 1) > CAPTURE_MAX:
        a.append("au-delà de 512 tokens par pas, le décodage sort des graphes CUDA capturés")
    if c["cascade"] and c["graphes"] != "PIECEWISE":
        a.append("cascade avec graphes complets : elle ne sert qu'aux étapes mêlées")
    return a


def famille(c):
    return 2 if any((k, v) in FAMILLE2 for k, v in c.items()) else 1


def vers_service(c):
    """Ce qu'il faut jouer : arguments de `vllm serve` (en plus du script de la finale), variables d'environnement,
    options de l'agent, et les contrôles exigés avant qu'elle entre dans le chiffre."""
    spec = {"method": "mtp", "model": "google/gemma-4-31B-it-assistant", "num_speculative_tokens": c["spec_tokens"],
            "disable_eagle_block_drop": True}
    args = ["--speculative-config", json.dumps(spec, separators=(",", ":")),
            "--max-num-batched-tokens", str(c["lot_tokens"]), "--max-num-seqs", str(c["sequences"])]
    if c["cache_gio"] != PAR_NOM["cache_gio"].defaut:
        args += ["--kv-cache-memory-bytes", str(OCTETS_CACHE[c["cache_gio"]])]
    comp = {"cudagraph_mode": c["graphes"]}
    args += ["--compilation-config", json.dumps(comp, separators=(",", ":"))]
    att = {"flash_attn_max_num_splits_for_cuda_graph": c["decoupes"]}
    if c["attention"] == "fa4":
        att["flash_attn_version"] = 4
    args += ["--attention-config", json.dumps(att, separators=(",", ":"))]
    if c["f1_retention"]:
        args += ["--prefix-cache-retention-interval", str(c["f1_retention"])]
    if c["seuil_long"]:
        args += ["--long-prefill-token-threshold", str(c["seuil_long"])]
    if c["asynchrone"] == "oui":
        args += ["--async-scheduling"]
    if c["echeance"]:
        args += ["--scheduling-policy", "priority"]
    env, greffon, machine = {}, None, {}
    if c["connecteur"] == "natif":
        env["VLLM_USE_SIMPLE_KV_OFFLOAD"] = "0"; machine["shm_gio_min"] = 420
    if c["frontal"] == "rust":
        env["VLLM_USE_RUST_FRONTEND"] = "1"
    elif c["frontal"] == "deux_api":
        args += ["--api-server-count", "2"]
    if c["cascade"]:
        env["AGENT_CASCADE_PREFIXE"] = "1"; greffon = GREFFON_CASCADE
    if c["cache"] == "fp8_repare":
        args += ["--kv-cache-dtype", "fp8"]
        env.update(AGENT_FA4_FP8_PAGE="32"); greffon = GREFFON_FP8
    agent = {"BANQUE_VARIANTE": "allege" if c["agent"] == "allege" else "",
             # l'ordonnanceur à échéance : chaque requête porte l'heure limite de son tour (prévu + 10 s), en ms ;
             # vLLM sert d'abord la plus petite (request_queue.py, l. 135)
             "PRIORITE_ECHEANCE": c["echeance"],
             # le gabarit rendu par l'agent et envoyé en identifiants de tokens à /v1/completions (Fable, § 4.3)
             "IDS_TOKENS": c["ids_tokens"]}
    nombres = any(PAR_NOM[k].nombres and v != PAR_NOM[k].defaut for k, v in c.items())
    return {"args": args, "env": env, "greffon": greffon, "machine": machine, "agent": agent, "famille": famille(c),
            "rejeu_force_requis": nombres or famille(c) == 2, "qualite_requise": famille(c) == 2 or c["cache"] != "bf16"}


# ------------------------------------------------------------------ l'a priori : le modèle de capacité
# Acceptation mesurée par position (spec.json du 10/11) : 90,35 %, 79,63 %, 71,31 % (cumulées). Au-delà, on prolonge le
# rapport moyen entre positions (0,89) [H] ; en deçà, on coupe.
ACCEPTATION = (0.9035, 0.7963, 0.7131)


def tau(k):
    acc = list(ACCEPTATION)
    while len(acc) < k:
        acc.append(acc[-1] * 0.89)
    return 1.0 + sum(acc[:k])


# effets a priori des leviers que le modèle ne calcule pas encore [H, à remplacer par le banc des pas et les paliers]
K_PRE_LOT = {2048: 2.75, 4096: 2.55, 8192: 2.30, 16384: 2.20}      # morceaux plus gros, préremplissage plus efficace
# v26 (contre-vérification de Fable, § 8 du plan) : effets sur la limite du PAS (la vitesse), et effets sur tout.
FACTEUR_PAS = {("cascade", True): 1.07, ("cache", "fp8_repare"): 1.08, ("asynchrone", "oui"): 1.02,
               ("graphes", "PIECEWISE"): 0.97, ("seuil_long", 512): 1.01}
FACTEUR_TOUT = {("echeance", True): 0.95,          # le simulateur de Fable [D] : la priorité au tour sacrifie le 1er token
                ("frontal", "rust"): 1.01, ("frontal", "deux_api"): 1.01, ("ids_tokens", True): 1.01}   # [C], § 8.1
LIEN_NATIF_O_S = 25e9      # [H] : à mesurer en R1 (nvbandwidth, compteurs du connecteur)
FACTEUR = {**FACTEUR_PAS, **FACTEUR_TOUT}


def predire(c, banc=None):
    """Limite prédite en clients/h. `banc` : un calage du banc des pas pour la partie vitesse de `c`
    (`banc_des_pas.caler`), qui remplace les a priori de vitesse."""
    import modele_capacite as mc
    k = c["spec_tokens"]
    if banc is not None:
        pas, t, kp = tuple(banc["pas"]), banc["tau"], banc["k_pre"]
    else:
        a, b = 0.015, 0.0008
        pas = (a + 0.0002 * (k - 3), b * (1 + 0.05 * (k - 3)))   # une passe de brouillon et un token vérifié de plus [H]
        t, kp = tau(k), K_PRE_LOT[c["lot_tokens"]]
    place = mc.MTP_V14["place_kv_o"] * c["cache_gio"] / mc.PLACE_MESUREE_GIO
    x_pas = mc.debit_v15(allege=c["agent"] == "allege", f1=bool(c["f1_retention"]), plafond=c["sequences"], tau=t,
                         pas=pas, k_pre=kp, place_kv_o=place).clients_h
    if banc is None:                       # le banc mesure la vitesse lui-même
        for (n, v), f in FACTEUR_PAS.items():
            if c[n] == v:
                x_pas *= f
    # le genou du lien de l'hôte (modèle v16) : le plus souvent, c'est lui qui fixe la limite
    lien = LIEN_NATIF_O_S if c["connecteur"] == "natif" else mc.LIEN_SIMPLE_O_S
    octets = 0.5 if c["cache"] == "fp8_repare" else 1.0
    x_lien = 60 * mc.genou_lien(lien, c["cache_gio"], octets, pente=sum(mc.PENTES_LIEN) / 2, elasticite=0.75)
    if c["agent"] == "allege":             # mesuré : 196/min à 4,4 Go/s contre 177/min à 5,1 Go/s
        x_lien *= 196 / 177
    x = min(x_pas, x_lien)
    for (n, v), f in FACTEUR_TOUT.items():
        if c[n] == v:
            x *= f
    return x


# ------------------------------------------------------------------ plans et choix
def tirer(rnd, etape_k3_passee=False, essais=200, familles=(1,)):
    for _ in range(essais):
        c = {l.nom: rnd.choice(l.valeurs) for l in LEVIERS}
        if not contraintes(c, etape_k3_passee) and famille(c) in familles:
            return c
    return defaut()


def plan_fidelite_basse(n=16, graine=2026, etape_k3_passee=False):
    """n combinaisons des leviers de vitesse, par hypercube latin (chaque valeur de chaque levier revient autant que
    possible), ordonnanceur au défaut. Les combinaisons impossibles sont réparées en retirant au hasard."""
    rnd = random.Random(graine)
    vitesse = [l for l in LEVIERS if l.etage == "vitesse"]
    colonnes = {}
    for l in vitesse:
        vals = [v for v in l.valeurs if l.etat.get(v, "pret") in etats_permis(etape_k3_passee)]
        col = [vals[i % len(vals)] for i in range(n)]
        rnd.shuffle(col); colonnes[l.nom] = col
    plan = []
    for i in range(n):
        c = defaut()
        for l in vitesse:
            c[l.nom] = colonnes[l.nom][i]
        essais = 0
        while contraintes(c, etape_k3_passee) and essais < 100:
            l = rnd.choice(vitesse)
            vals = [v for v in l.valeurs if l.etat.get(v, "pret") in etats_permis(etape_k3_passee)]
            c[l.nom] = rnd.choice(vals); essais += 1
        if not contraintes(c, etape_k3_passee):
            plan.append(c)
    return plan


def ressemblance(a, b):
    return sum(a[k] == b[k] for k in a) / len(a)


def residu(c, historique, poids_a_priori=1.0, largeur=0.15):
    """Rapport mesuré / prédit attendu pour `c`, et son incertitude, par moyenne pondérée des combinaisons déjà
    mesurées (plus elles ressemblent à `c`, plus elles comptent). Sans mesure : 1 ± 0,15."""
    num, den, mom = poids_a_priori * 1.0, poids_a_priori, poids_a_priori * (1.0 + largeur ** 2)
    for h in historique:
        w = math.exp(8 * (ressemblance(c, h["combinaison"]) - 1))
        r = h["mesure"] / h["prediction"]
        num += w * r; den += w; mom += w * r * r
    m = num / den
    var = max(1e-6, mom / den - m * m)
    return m, math.sqrt(var) / math.sqrt(den)


def choisir_suivante(historique, cout_h=0.62, kappa=1.0, n_candidats=3000, graine=1, etape_k3_passee=False, banc=None,
                     familles=(1,)):
    """La combinaison complète d'amélioration espérée par heure de carte la plus haute (borne haute de confiance),
    parmi des tirages au hasard et les voisines de la meilleure mesurée. `banc` : nom de combinaison de vitesse ->
    calage du banc des pas. `familles` : (1,) pour la configuration officielle ; la famille 2 se cherche à part."""
    rnd = random.Random(graine)
    meilleure = max((h["mesure"] for h in historique), default=0.0)
    cands = [tirer(rnd, etape_k3_passee, familles=familles) for _ in range(n_candidats)]
    if historique:
        top = max(historique, key=lambda h: h["mesure"])["combinaison"]
        for l in LEVIERS:
            for v in l.valeurs:
                c = dict(top); c[l.nom] = v
                if not contraintes(c, etape_k3_passee) and famille(c) in familles:
                    cands.append(c)
    vus = {json.dumps(h["combinaison"], sort_keys=True) for h in historique}
    best, best_s = None, -1e18
    for c in cands:
        if json.dumps(c, sort_keys=True) in vus:
            continue
        cal = (banc or {}).get(cle_vitesse(c))
        p = predire(c, cal)
        m, s = residu(c, historique)
        score = (p * (m + kappa * s) - meilleure) / cout_h
        if score > best_s:
            best, best_s = c, score
    return best, best_s


def cle_vitesse(c):
    return json.dumps({l.nom: c[l.nom] for l in LEVIERS if l.etage == "vitesse"}, sort_keys=True)


def garder_moitie(historique):
    """Successive halving : la meilleure moitié des combinaisons mesurées."""
    h = sorted(historique, key=lambda x: -x["mesure"])
    return h[:max(1, len(h) // 2)]


def arreter(meilleurs_par_etage, seuil=0.02):
    """Vrai si les deux derniers étages n'ont pas amélioré le meilleur de plus de `seuil` (le double du bruit)."""
    if len(meilleurs_par_etage) < 3:
        return False
    a, b, c = meilleurs_par_etage[-3:]
    return b < a * (1 + seuil) and c < a * (1 + seuil)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("plan"); p.add_argument("--n", type=int, default=16); p.add_argument("--k3", action="store_true")
    s = sp.add_parser("suivante"); s.add_argument("--historique", required=True); s.add_argument("--k3", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        for c in plan_fidelite_basse(a.n, etape_k3_passee=a.k3):
            print(json.dumps({"combinaison": c, "prediction": round(predire(c)), "service": vers_service(c),
                              "avertissements": avertissements(c)}, ensure_ascii=False))
        return 0
    h = [json.loads(x) for x in open(a.historique) if x.strip()]
    c, score = choisir_suivante(h, etape_k3_passee=a.k3)
    print(json.dumps({"combinaison": c, "score": score, "prediction": round(predire(c)), "service": vers_service(c)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
