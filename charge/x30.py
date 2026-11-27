"""Les règles de l'atelier ×30 (séance exploratoire, 18/11/2026), écrites AVANT la séance ; une fonction chacune, testées
(charge/tests/test_x30.py). Le déroulé est piloté en direct par l'orchestrateur (pod/atelier/LISEZMOI.md) ; ce module
dit seulement ce qui est permis, ce qui tient, ce qui gagne et ce qu'on publie.

- le budget : 20 $ tout compris, arrêt dur à 19 $ de location (budget − 1 $), réserves de trafic et de disque arrêté 48 h
  déduites (pod/louer_vast.py --seance x30) ; une échéance absolue depuis l'heure notée avant la création ;
- une configuration (pod/atelier/servir.sh <config.env>) : 1 à 3 instances, MPS ou non, FP8 ou W4A16, MTP k, lots,
  graphes, frontaux ; ses arguments de vLLM, et la place mémoire de chaque instance calculée AVANT le démarrage ;
- un essai (pod/atelier/banc_moteur.py) : tenu si tour p95 < 10 s, premier token p99 < 2 s, aucune panne, générateur sain
  (retard d'envoi p99 ≤ 50 ms, débit offert à −1 % au plus) ; un essai raté par le seul générateur est « instrument » ;
- la recherche (pod/atelier/balayer.py) : montée géométrique depuis la base, puis bissection jusqu'à 3 % ; la BASE est le
  meilleur débit tenu à ce moment, remplacée dès qu'un essai la bat dans les critères ;
- la qualité au calme (pod/atelier/qualite_calme.sh) : développement × 4, graine 2026, robots en direct, le 4 bits contre
  le FP8 sur la même machine ; le 4 bits ne perd pas plus de 3 points ; robots plafonnés à 1,50 $ (nos journaux, lignes
  type « robot », champ cout_usd). **Le rejeu ne valide jamais la qualité** : il ne joue que des tokens enregistrés.
- la sortie : par configuration, le plus haut débit tenu, ×N sur 1 385 clients/h, le coût de carte par 1 000
  conversations, la qualité au calme, et la conclusion « ×30 atteignable ou non en exploratoire ».

  python -m charge.x30 config <config.env>                  # la configuration validée et ses arguments (JSON)
  python -m charge.x30 place <config.env> [--consomme-gio X] # la place mémoire calculée
  python -m charge.x30 calibration <enreg> <sortie> [--n 256 --longueur 2048]
  python -m charge.x30 qualite <calme 4 bits> <calme FP8>
  python -m charge.x30 robots <dossier>…                     # coût des robots relevé dans nos journaux
  python -m charge.x30 resume <dossier de l'atelier> --prix-h P
  python -m charge.x30 identite_complete <modèle> --commit C [--sortie F]   # (v10) l'identité sur le contenu
  python -m charge.x30 vider_cache <instance>…               # (v10) drainage puis /reset_prefix_cache sur chaque instance
  python -m charge.x30 cout_disque <location> --depuis T     # (v10) le coût du disque d'une machine arrêtée conservée
  python -m charge.x30 memoire_hote [--etiquette E --journal F]  # la mémoire de l'hôte (l'état de départ des essais)
  python -m charge.x30 vider_cache <instance>… --moteur sglang   # (atelier SGLang) /flush_cache, vidé seulement au repos
  python -m charge.x30 fraction_sglang --statique-gio S (--libre-gio L | --faux-carte F)   # --mem-fraction-static d'une instance
"""
from __future__ import annotations

import argparse
import glob
import gzip
import hashlib
import json
import math
import os
import random
import re
import sys

# ------------------------------------------------------------------------------------------- constantes (écrites avant)
REFERENCE_H = 1385            # la plus grande référence v8 (clients/h) : le gain publié est le plus bas possible
CIBLE_X = 30
PLAFOND_USD = 20.0            # tout compris (règle ×30, oui d'Amir du 18/11)
ARRET_DUR_USD = PLAFOND_USD - 1.0
TOUR_P95_MAX_S = 10.0
TTFT_P99_MAX_S = 2.0
RETARD_P99_MAX_S = 0.050
OFFERT_MIN = -0.01
PERTE_QUALITE_MAX_POINTS = 3.0
ROBOTS_PLAFOND_USD = 1.50
GRAINE_QUALITE = 2026         # la graine des qualités au calme de la distillation (340/360 au FP8 distillé)
N_QUALITE = 360               # développement × 4 passages

# la carte et la place (mesuré le 17/11, campagne v9 A, vllm.log de l'instance 2 : « Free memory on device (41.91/79.22
# GiB) … 26.34 GiB for consumed memory (weights + non-torch), 0.96 GiB for peak activation, and 0.37 GiB for CUDAGraph
# memory » ; « Model loading took 25.53 GiB »)
CARTE_GIO = 79.22
UTIL_TOTALE_MAX = 0.94        # deux instances à 0,47 : la somme mesurée qui tenait
CONSOMME_FP8_GIO = 26.34      # poids FP8 à la volée + tête MTP + hors torch, par instance
HORS_TORCH_GIO = CONSOMME_FP8_GIO - 25.53
ACTIVATION_GIO = 0.96
GRAPHES_GIO = 0.37
CACHE_MIN_GIO = 2.0           # en dessous, l'instance n'a pas de quoi tenir sa part du trafic : refus avant démarrage
HOTE_GIO_TOTAL = 400          # l'hôte de la v9, partagé entre les instances

CLES = {"NOM": str, "N_INSTANCES": int, "MPS": int, "POIDS": str, "MTP_K": int, "MNS": int, "MBT": int,
        "U_INSTANCE": float, "HOTE_GIO_TOTAL": int, "RETENTION": int, "STREAM_INTERVAL": int, "API_SERVEURS": int,
        "GRAPHES_MAX": int, "ASYNC": str, "NSYS": int, "PYSPY_PARENT": int, "ARGS_EN_PLUS": str, "ENV_EN_PLUS": str,
        "OBS_VLLM": int, "MOTEUR": str, "MODELE": str, "SUFFIX_K": int}
DEFAUTS = {"N_INSTANCES": 2, "MPS": 0, "POIDS": "fp8", "MTP_K": 3, "MNS": 64, "MBT": 4096, "U_INSTANCE": 0.0,
           "HOTE_GIO_TOTAL": HOTE_GIO_TOTAL, "RETENTION": 32, "STREAM_INTERVAL": 4, "API_SERVEURS": 1, "GRAPHES_MAX": 0,
           "ASYNC": "auto", "NSYS": 0, "PYSPY_PARENT": 0, "ARGS_EN_PLUS": "", "ENV_EN_PLUS": "",
           # (protocole v10, § 4) les mesures de vLLM en plus : --kv-cache-metrics (séjour des blocs du cache, échantillonné à
           # 1 %) et, avec le MTP, --per-request-spec-decode-metrics summary ; 0 : sans (repli si vLLM les refusait)
           "OBS_VLLM": 1,
           # (atelier SGLang et 4 bits, 19/11) le moteur d'inférence : vllm (0.32, le venv $W/venv) ou sglang (son venv à part,
           # $W/venv-sglang, SGLANG_VERSION) ; hors de l'empreinte quand il vaut vllm (les empreintes d'avant ne changent pas)
           "MOTEUR": "vllm",
           # (porte 0 du moonshot, 20/11) le modèle servi : le 26B distillé de toujours (gemma26, hors de l'empreinte), ou un
           # candidat BRUT de CANDIDATS (dépôt et révision épinglés, servi par pod/atelier/servir_candidat.sh)
           "MODELE": "gemma26",
           # (location 1 du plan du 22/11, pod/page-depense-sft-lfm2.md) la spéculation par suffixes de vLLM 0.32 (« suffix »,
           # sans entraînement, paquet arctic-inference==0.1.1) : 0 = sans (hors de l'empreinte) ; 1 à 6 jetons proposés au
           # plus, pour un candidat seulement (au-delà de 6, la page Mamba de LFM2 MoE est mal planifiée :
           # banc/speculation-lfm2-22-11.md § 1.2)
           "SUFFIX_K": 0}

# (porte 0 du moonshot, banc/plan-moonshot-19-11.md § 3) les candidats bruts : dépôt, révision et fichiers relus par l'API
# de métadonnées de Hugging Face le 20/11 (https://huggingface.co/api/models/<dépôt>?blobs=true : « sha », « siblings »,
# « safetensors », « config.chat_template_jinja ») ; rien n'a été téléchargé sur le Mac. L'empreinte du gabarit est celle du
# texte de « chat_template_jinja » à cette révision : la machine vérifie que le chat_template.jinja téléchargé est le même
# (le convertisseur et ses tests ont été écrits sur ce texte : charge/tests/donnees/).
CANDIDATS = {
    "granite-4.0-h-tiny": {
        "depot": "ibm-granite/granite-4.0-h-tiny", "revision": "791e0d3d28c86e106c9b6e0b4cecdee0375b6124",
        "architecture": "GraniteMoeHybridForCausalLM", "model_type": "granitemoehybrid", "licence": "apache-2.0",
        "parametres": 6939037248, "octets_poids": 4924822608 + 4879018632 + 4074301016,   # trois safetensors, BF16
        "gabarit_sha256": "9524df67b77a7b25a2dfee898f75b316a157eb9d855b51e32aeac79d7c8a83ce",
        "eos": "<|end_of_text|>", "tool_parser": "granite4",
        "nature": "hybride Mamba2 + attention + MoE (6 experts actifs par jeton : num_experts_per_tok de l'API) ; ≈ 1 B actifs (fiche)"},
    "lfm2-8b-a1b": {
        "depot": "LiquidAI/LFM2-8B-A1B", "revision": "7ed1404fdf502a5446c1b67d4fe1533158d6f2ad",
        "architecture": "Lfm2MoeForCausalLM", "model_type": "lfm2_moe", "licence": "LFM Open License v1.0 (à relire hors expérience)",
        "parametres": 8339929856 + 704, "octets_poids": 4994470712 + 4999536568 + 4996542840 + 1689601384,   # quatre safetensors, BF16
        "gabarit_sha256": "5504d163d879bfb6fd4135b7fa3d56768b2e69dd718338f7b146750289f46ab0",
        "eos": "<|im_end|>", "tool_parser": "lfm2",
        "nature": "attention + convolutions courtes + MoE (32 experts, 4 actifs : API) ; 1,5 B actifs (fiche LiquidAI)"},
}
# (location 1 du plan du 22/11, pod/page-depense-sft-lfm2.md) LFM2 ENTRAÎNÉ sur la machine (pod/sft_lfm2.py : LoRA BF16
# fusionné dans des copies des fichiers d'origine) : un candidat LOCAL. Son dossier est $W/<local> (jamais téléchargé) ; il
# reprend de sa base le rejeu converti, la place mesurée, le gabarit (chat_template.jinja copié tel quel) et l'analyseur ;
# il est prêt quand l'entraînement et la fusion l'ont marqué (candidat-<nom>.fait), refusé sinon (jamais attendu).
CANDIDATS["lfm2-8b-a1b-sft"] = dict(CANDIDATS["lfm2-8b-a1b"], local="lfm2-8b-a1b-sft", base="lfm2-8b-a1b",
                                    nature="LFM2-8B-A1B après SFT LoRA BF16 sur le corpus du 21/11 (fusionné ; pod/sft_lfm2.py)")
MODELE_DEFAUT = "gemma26"
# la place d'un candidat (HYPOTHÈSES, la place réelle se relit dans vllm.log) : le pic d'activation du 26B (0,96 Gio)
# doublé (le balayage parallèle de Mamba2 et les convolutions sur des morceaux de 4 096 jetons), les graphes du 26B
ACTIVATION_CANDIDAT_GIO = 2.0
GRAPHES_CANDIDAT_GIO = 0.5
# (essai LFM2 à 3 ou 4 instances, 21/11) la place MESURÉE d'une instance de LFM2 le 21/11 (même révision, vLLM 0.32, BF16,
# MBT 4096, deux instances sous MPS ; archive porte0-epinglage-20261121-0237, services/p0-lfm2-x2-mps-20261121-025427/
# service-1/vllm.log : l. 36 « Model loading took 15.56 GiB », l. 50-53 et 69-71 « Actual usage is 16.08 GiB for consumed
# memory (weights + non-torch), 0.23 GiB for peak activation, and 0.12 GiB for CUDAGraph memory », graphes capturés jusqu'à
# 128 jetons, « Available KV cache memory: 20.93 GiB », « GPU KV cache size: 1,823,346 tokens ») ; le pic d'occupation du
# cache relevé dans les quatre vllm.log des deux essais de LFM2 (837 et 963/min, saturés, 64 conversations en cours) : 3,1 %,
# soit 56 524 jetons. Utilisée À LA PLACE des hypothèses ci-dessus (2,0 et 0,5 Gio, cache ≥ 2 Gio), avec une marge × 1,5 :
# activation 0,23 × 1,5 ; graphes 0,12 × (capture / 128) × 1,5 (la réserve des graphes croît avec la plus grande capture) ;
# le cache exigé en JETONS : au moins max_model_len (32 768, sinon vLLM refuse de démarrer) et 1,5 × le pic mesuré ramené
# au MNS (pic × MNS / 64). Le poids et le hors-torch restent ceux de consomme_candidat (16,34 Gio, au-dessus des 16,08 mesurés).
PLACE_MESUREE = {
    "lfm2-8b-a1b": {"poids": "bf16", "activation_gio": 0.23, "graphes_gio": 0.12, "graphes_capture": 128,
                    "cache_gio": 20.93, "cache_jetons": 1823346, "pic_cache_jetons": 56524, "pic_mns": 64,
                    "source": "vllm.log du 21/11 (p0-lfm2-x2-mps-20261121-025427 et -031022)"},
}
MARGE_PLACE_MESUREE = 1.5
MAX_MODEL_LEN_CANDIDAT = 32768   # pod/atelier/servir_candidat.sh


def capture_graphes(c: dict) -> int:
    """La plus grande capture de graphes CUDA de vLLM 0.32 (config/vllm.py l. 2346-2446) : GRAPHES_MAX s'il est posé, sinon
    min(MNS × (1 + MTP_K) × 2, 512) ; toujours bornée par MBT."""
    m = c["GRAPHES_MAX"] or min(c["MNS"] * (1 + c["MTP_K"]) * 2, 512)
    return min(m, c["MBT"])


def mesure_place(c: dict) -> dict | None:
    """La place mesurée du candidat de cette configuration (PLACE_MESUREE), ou None (hypothèses de la porte 0)."""
    n = c.get("MODELE", MODELE_DEFAUT)
    m = PLACE_MESUREE.get(CANDIDATS.get(n, {}).get("base") or n)
    return m if m and m["poids"] == c["POIDS"] else None


def est_candidat(c: dict) -> bool:
    return c.get("MODELE", MODELE_DEFAUT) != MODELE_DEFAUT


def candidat(c: dict) -> dict:
    return CANDIDATS[c["MODELE"]]


def dossier_rejeu(c: dict, w: str) -> str:
    """Le dossier du rejeu d'une configuration : l'enregistrement de Gemma ($W/rejeu), ou sa conversion pour le candidat
    ($W/rejeu-<candidat>, pod/atelier/candidats.sh)."""
    if not est_candidat(c):
        return os.path.join(w, "rejeu")
    return os.path.join(w, "rejeu-" + (CANDIDATS[c["MODELE"]].get("base") or c["MODELE"]))


def snapshot_candidat(nom: str, hf_home: str) -> str:
    d = CANDIDATS[nom]
    if d.get("local"):   # (location 1 du 22/11) un candidat entraîné sur la machine : $W/<local>, à côté de $W/hf
        return os.path.join(os.path.dirname(os.path.normpath(hf_home)) if hf_home else "", d["local"])
    return os.path.join(hf_home, "hub", "models--" + d["depot"].replace("/", "--"), "snapshots", d["revision"])


# (porte 0) le contrôle BLOQUANT d'une conversion du rejeu (charge/convertir_rejeu.py, sur la machine), écrit avant la
# séance : un candidat qui ne le passe pas est sauté (candidat-<nom>.incompatible), la séance continue.
# - le rapport des jetons (candidat / Gemma) des réponses et des prompts dans [0,6 ; 2,5] : le tokenizer de Gemma (262 k
#   entrées) est le plus dense des trois ; hors de cette fourchette, la conversion a perdu ou dupliqué du texte ;
# - le préfixe commun du candidat au moins 0,8 fois celui de Gemma (en jetons) : sous ce seuil, le gabarit a mis un élément
#   propre à la conversation avant les outils (sans la séparation du bloc de session, Granite tomberait vers 0,6) ;
# - au plus 3 % d'appels à balisage non lu, hors de l'invite ou vides (l'enregistrement de la mise au point en a 10 sur 2 609,
#   0,4 %, une fois réparées les 35 réflexions jamais fermées : charge.convertir_rejeu.reparer_reflexion_ouverte ; 1,7 % sans) ;
# - l'aller-retour du texte (décoder les jetons convertis rend le texte rendu) sur l'échantillon : 100 % ;
# - le recoupement par le vrai apply_chat_template de transformers (pod/atelier/recouper_gabarit.py) : 100 % des appels
#   tirés rendus à l'identique, leurs prompts ET leurs réponses retokenisés à l'identique (relecture de Sol du 20/11, P0 :
#   les réponses fixent le travail de génération) ; exigé sur la machine (à sec : dit « non recoupé ») ;
# - les dix jetons du sel connus.
RAPPORT_JETONS_BORNES = (0.6, 2.5)
PREFIXE_RAPPORT_MIN = 0.8
ANOMALIES_PART_MAX = 0.03


def controle_conversion(manifeste: dict, recoupement: dict | None, exiger_recoupement: bool = True) -> dict:
    """{« ok », « raisons », « constats »} : le contrôle bloquant d'une conversion (voir les seuils plus haut)."""
    raisons, constats = [], {}
    lo, hi = RAPPORT_JETONS_BORNES
    for k in ("rapport_jetons_reponse", "rapport_jetons_prompt"):
        v = manifeste.get(k)
        constats[k] = v
        if not isinstance(v, (int, float)) or not lo <= v <= hi:
            raisons.append(f"{k} {v} hors de [{lo} ; {hi}]")
    rp = manifeste.get("rapport_prefixe")
    constats["rapport_prefixe"] = rp
    if not isinstance(rp, (int, float)) or rp < PREFIXE_RAPPORT_MIN:
        raisons.append(f"préfixe commun {manifeste.get('prefixe_commun')} jetons, {rp} fois celui de Gemma "
                       f"({manifeste.get('prefixe_commun_gemma')}) < {PREFIXE_RAPPORT_MIN}")
    n = manifeste.get("appels") or 0
    an = sum((manifeste.get("anomalies") or {}).values())
    constats["anomalies"] = manifeste.get("anomalies") or {}
    if not n or an / n > ANOMALIES_PART_MAX:
        raisons.append(f"{an} anomalies sur {n} appels (> {ANOMALIES_PART_MAX:.0%})")
    ar = manifeste.get("aller_retour_texte") or {}
    constats["aller_retour_texte"] = ar
    if not ar.get("echantillon") or ar.get("identiques") != ar.get("echantillon"):
        raisons.append(f"aller-retour du texte : {ar.get('identiques')} sur {ar.get('echantillon')} identiques")
    if not manifeste.get("sel_chiffres"):
        raisons.append("les dix jetons du sel sont inconnus")
    if recoupement is None:
        constats["recoupement"] = "non recoupé"
        if exiger_recoupement:
            raisons.append("recoupement par apply_chat_template absent")
    else:
        constats["recoupement"] = {k: recoupement.get(k) for k in ("echantillon", "rendus_identiques", "jetons_identiques",
                                                                    "reponses_identiques", "transformers")}
        e = recoupement.get("echantillon") or 0
        if (not e or recoupement.get("rendus_identiques") != e or recoupement.get("jetons_identiques") != e
                or recoupement.get("reponses_identiques") != e):
            raisons.append(f"recoupement par apply_chat_template : {recoupement.get('rendus_identiques')} rendus, "
                           f"{recoupement.get('jetons_identiques')} prompts et {recoupement.get('reponses_identiques')} réponses "
                           f"identiques sur {e}"
                           + (f" ({recoupement.get('premier_ecart')})" if recoupement.get("premier_ecart") else ""))
    return {"ok": not raisons, "raisons": raisons, "constats": constats}


def consomme_candidat(nom: str, poids: str) -> float:
    """Ce qu'une instance du candidat consomme avant le cache (Gio) : ses poids (BF16 tels que sur le disque ; FP8 en
    ligne : la moitié, borne basse), le hors-torch mesuré du 26B."""
    o = CANDIDATS[nom]["octets_poids"] / 2**30
    return round((o if poids == "bf16" else o / 2) + HORS_TORCH_GIO, 2)
# (séance debug-mps, 18/11) les variables d'environnement permises pour les instances (ENV_EN_PLUS « NOM=valeur … ») :
# le débogage de CUDA et de vLLM, rien qui touche aux clés ni aux chemins
ENV_PERMISES = {"CUDA_LAUNCH_BLOCKING", "TORCH_USE_CUDA_DSA", "CUDA_MPS_ACTIVE_THREAD_PERCENTAGE", "VLLM_LOGGING_LEVEL",
                "PYTORCH_CUDA_ALLOC_CONF", "VLLM_USE_V2_MODEL_RUNNER", "NCCL_DEBUG", "CUDA_DEVICE_MAX_CONNECTIONS",
                # (20/11) la jonction du préfixe commun : compteurs seuls, ou compteurs et épinglage (charge/crochets_vllm.py)
                "AGENT_JONCTION", "AGENT_EPINGLER_PREFIXE", "AGENT_JONCTION_VUS"}


def env_en_plus(texte: str) -> dict:
    """« NOM=valeur … » vérifié contre la liste blanche (valeurs : lettres, chiffres, . _ : , = -)."""
    out = {}
    for x in (texte or "").split():
        if "=" not in x:
            raise ErreurConfig(f"ENV_EN_PLUS : « {x} » n'est pas NOM=valeur")
        k, v = x.split("=", 1)
        if k not in ENV_PERMISES:
            raise ErreurConfig(f"ENV_EN_PLUS : {k} n'est pas permise ({', '.join(sorted(ENV_PERMISES))})")
        if not re.fullmatch(r"[A-Za-z0-9_.:,=-]{0,64}", v):
            raise ErreurConfig(f"ENV_EN_PLUS : valeur de {k} refusée")
        out[k] = v
    return out
MTP_DEPOT = "google/gemma-4-26B-A4B-it-assistant"
MTP_REVISION = "6e5aaaf4c42b98394530b8fda2e95cadd65c151c"


class ErreurConfig(ValueError):
    pass


# ------------------------------------------------------------------------------------------- le budget
def echeance(debut: float, prix_h: float, reserve_usd: float, plafond: float = PLAFOND_USD, arret_dur: float = ARRET_DUR_USD,
             copie_s: float = 600, destruction_s: float = 120, incident_s: float = 300) -> dict:
    """La machine détruite au plus tard à debut + (plafond − réserve) / prix ; la fin de l'atelier demandée assez tôt pour
    la copie finale, la destruction et un incident, et jamais après l'arrêt dur (prix × durée de location = 19 $)."""
    if not (prix_h > 0 and 0 < plafond <= PLAFOND_USD and 0 <= reserve_usd < plafond and 0 < arret_dur <= plafond - 1.0 + 1e-9):
        raise ValueError("échéance : prix positif, plafond ≤ 20 $, réserve sous le plafond, arrêt dur ≤ plafond − 1 $")
    s = lambda usd: int(debut + usd / prix_h * 3600)   # noqa: E731
    fin_absolue = s(plafond - reserve_usd)
    fin_seance = min(int(fin_absolue - copie_s - destruction_s - incident_s), s(arret_dur))
    return {"debut_facturation": int(debut), "prix_h": prix_h, "plafond_usd": plafond, "stockage_usd": reserve_usd,
            "arret_dur_usd": arret_dur, "fin_absolue": fin_absolue, "fin_seance": fin_seance,
            "marges_s": {"copie_finale": copie_s, "destruction": destruction_s, "incident": incident_s}}


def depense(echeance_d: dict, maintenant: float) -> dict:
    """La dépense de location à cet instant (prix × durée), la réserve en plus, et ce qu'il reste avant l'arrêt dur."""
    h = max(0.0, maintenant - echeance_d["debut_facturation"]) / 3600
    loc = round(h * echeance_d["prix_h"], 3)
    return {"location_usd": loc, "tout_compris_usd": round(loc + echeance_d["stockage_usd"], 3),
            "reste_avant_fin_s": int(echeance_d["fin_seance"] - maintenant)}


# ------------------------------------------------------------------------------------------- une configuration
def lire_config(chemin: str) -> dict:
    """Un fichier « CLÉ=valeur » (commentaires #) ; toute clé inconnue est refusée (une faute de frappe ne passe jamais
    pour le défaut)."""
    cfg = dict(DEFAUTS)
    for n, ligne in enumerate(open(chemin, encoding="utf-8"), 1):
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if "=" not in ligne:
            raise ErreurConfig(f"{chemin}:{n} : « {ligne} » n'est pas CLÉ=valeur")
        k, v = (x.strip() for x in ligne.split("=", 1))
        if k not in CLES:
            raise ErreurConfig(f"{chemin}:{n} : clé inconnue {k} (permises : {', '.join(sorted(CLES))})")
        v = _valeur_env(v)
        try:
            cfg[k] = CLES[k](v)
        except ValueError as e:
            raise ErreurConfig(f"{chemin}:{n} : {k}={v} : {e}") from None
    return valider(cfg)


def _valeur_env(v: str) -> str:
    """Une valeur de fichier de configuration : une chaîne JSON (« "…" », ce qu'écrit ecrire_config) relue telle quelle ;
    sinon une seule paire de guillemets simples ou doubles retirée (les fichiers écrits à la main). Avant le 18/11, tous
    les guillemets des deux bouts étaient retirés : « '{"moe":"fp8_per_block"}' » perdait sa dernière apostrophe."""
    if len(v) >= 2 and v[0] == v[-1] == '"':
        try:
            x = json.loads(v)
            if isinstance(x, str):
                return x
        except ValueError:
            pass
        return v[1:-1]
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1]
    return v


def ecrire_config(cfg: dict, chemin: str) -> None:
    with open(chemin + ".tmp", "w", encoding="utf-8") as f:
        for k in CLES:
            if k in cfg:
                v = cfg[k]
                # (séance mps-marlin, vu en répétition) une valeur avec espaces ou guillemets (ARGS_EN_PLUS
                # « --quantization-config '{"moe":"fp8_per_block"}' ») écrite en chaîne JSON : relue à l'identique
                f.write(f"{k}={v}\n" if not isinstance(v, str) or not any(x in v for x in " '\"") else f"{k}={json.dumps(v, ensure_ascii=False)}\n")
    os.replace(chemin + ".tmp", chemin)


def valider(cfg: dict) -> dict:
    c = dict(DEFAUTS)
    c.update(cfg)
    inconnues = set(c) - set(CLES)
    if inconnues:
        raise ErreurConfig(f"clés inconnues : {sorted(inconnues)}")
    if not c.get("NOM") or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,60}", str(c["NOM"])):
        raise ErreurConfig(f"NOM « {c.get('NOM')} » : minuscules, chiffres, . _ - (61 au plus)")
    # (essai LFM2 à 3 ou 4 instances, 21/11) 4 instances pour un candidat seulement : le 26B n'y tient pas (4 × 26,34 Gio)
    if c["N_INSTANCES"] not in (1, 2, 3) and not (c["N_INSTANCES"] == 4 and est_candidat(c)):
        raise ErreurConfig("N_INSTANCES : 1, 2 ou 3 (4 pour un candidat)")
    if c["MPS"] not in (0, 1) or c["NSYS"] not in (0, 1) or c["PYSPY_PARENT"] not in (0, 1) or c["OBS_VLLM"] not in (0, 1):
        raise ErreurConfig("MPS, NSYS, PYSPY_PARENT et OBS_VLLM : 0 ou 1")
    if c["NSYS"] and c["PYSPY_PARENT"]:
        raise ErreurConfig("NSYS et PYSPY_PARENT : un seul lanceur à la fois")
    valider_candidat(c)
    if c["POIDS"] not in ("fp8", "w4a16", "bf16") or (c["POIDS"] == "bf16" and not est_candidat(c)):
        raise ErreurConfig("POIDS : fp8 (FP8 à la volée, la finale v9) ou w4a16 (le distillé quantifié sur la machine) ; bf16 pour un candidat seulement")
    if not 0 <= c["MTP_K"] <= 6:
        raise ErreurConfig("MTP_K : 0 (sans MTP) à 6")
    if not 0 <= c["SUFFIX_K"] <= 6:
        raise ErreurConfig("SUFFIX_K : 0 (sans) à 6 (au-delà, la page Mamba de LFM2 MoE est mal planifiée par vLLM 0.32)")
    if c["SUFFIX_K"] and (not est_candidat(c) or c["MTP_K"]):
        raise ErreurConfig("SUFFIX_K : pour un candidat seulement, sans MTP (un seul proposeur par service)")
    if not 8 <= c["MNS"] <= 512 or not 1024 <= c["MBT"] <= 32768:
        raise ErreurConfig("MNS de 8 à 512, MBT de 1 024 à 32 768")
    if c["API_SERVEURS"] not in (1, 2, 4):
        raise ErreurConfig("API_SERVEURS : 1, 2 ou 4")
    if c["GRAPHES_MAX"] and not 512 <= c["GRAPHES_MAX"] <= c["MBT"]:
        raise ErreurConfig("GRAPHES_MAX : 0 (défaut de vLLM, 512 ici) ou de 512 à MBT")
    if c["ASYNC"] not in ("auto", "oui", "non"):
        raise ErreurConfig("ASYNC : auto (vLLM 0.32 l'allume seul avec le MTP), oui ou non")
    if c["RETENTION"] % 32:
        raise ErreurConfig("RETENTION : un multiple de 32 (la taille de bloc du cache BF16)")
    if not 0 <= c["HOTE_GIO_TOTAL"] <= 400:
        raise ErreurConfig("HOTE_GIO_TOTAL : 0 (aucun connecteur de déchargement) à 400 Gio (l'hôte de la v9)")
    env_en_plus(c["ENV_EN_PLUS"])
    valider_moteur(c)
    if c["U_INSTANCE"] == 0:
        c["U_INSTANCE"] = math.floor(UTIL_TOTALE_MAX / c["N_INSTANCES"] * 1000) / 1000
    if not 0.05 <= c["U_INSTANCE"] or c["U_INSTANCE"] * c["N_INSTANCES"] > UTIL_TOTALE_MAX + 1e-9:
        raise ErreurConfig(f"U_INSTANCE × N_INSTANCES ≤ {UTIL_TOTALE_MAX}")
    # (séance mps-marlin) « --quantization-config » (le schéma par couche, ex. {"moe":"fp8_per_block"}) est permis ;
    # « --quantization » lui-même jamais (la clé POIDS le pose : servir-gemma26.sh)
    if (re.search(r"--quantization(?![-_A-Za-z])", c["ARGS_EN_PLUS"])
            or any(x in c["ARGS_EN_PLUS"] for x in ("--port", "--host", "--gpu-memory-utilization", "--speculative-config"))):
        raise ErreurConfig("ARGS_EN_PLUS ne remplace ni la quantification, ni le port, ni l'hôte (localhost seulement), ni la place, ni le MTP (clés dédiées)")
    # (séance mps-marlin, essai perdu) tout argument JSON doit survivre à shlex.split : sans apostrophes autour,
    # {"cudagraph_mode":"NONE"} devenait {cudagraph_mode:NONE} et vLLM refusait le service (json_invalid)
    if c["ARGS_EN_PLUS"]:
        import shlex
        try:
            morceaux = shlex.split(c["ARGS_EN_PLUS"])
        except ValueError as e:
            raise ErreurConfig(f"ARGS_EN_PLUS illisible par shlex : {e}")
        for m in morceaux:
            if m[:1] in "{[":
                try:
                    json.loads(m)
                except ValueError:
                    raise ErreurConfig(f"ARGS_EN_PLUS : « {m} » n'est pas du JSON valide après shlex (mettre des apostrophes autour)")
    return c


def empreinte(cfg: dict) -> str:
    c = valider(cfg)
    return hashlib.sha256(json.dumps({k: c[k] for k in CLES if k != "NOM" and not (k == "MOTEUR" and c[k] == "vllm")
                                      and not (k == "MODELE" and c[k] == MODELE_DEFAUT)
                                      and not (k == "SUFFIX_K" and not c[k])},
                                     sort_keys=True).encode()).hexdigest()[:12]


def valider_candidat(c: dict) -> None:
    """(porte 0 du moonshot) un candidat brut : connu de CANDIDATS ; vLLM seulement ; BF16 ou FP8 en ligne (jamais le 4
    bits du 26B) ; sans MTP (aucune tête MTP pour ces architectures dans vLLM 0.32 : pod/page-depense-porte0-epinglage.md
    § 2) ; RETENTION 0 (vLLM 0.32 refuse au démarrage une rétention qui n'est pas multiple du bloc de l'ordonnanceur, que
    l'alignement sur la page de Mamba agrandit : v1/core/kv_cache_coordinator.py l. 58-63 ; 0 garde les points de reprise
    du préfixe partagé et de la fin du prompt : config/cache.py l. 159-165) ; HOTE_GIO_TOTAL 0 explicite (le cache des
    candidats tient sur la carte ; le déchargement vers l'hôte avec un groupe Mamba n'est pas essayé)."""
    m = c.get("MODELE", MODELE_DEFAUT)
    if m == MODELE_DEFAUT:
        return
    if m not in CANDIDATS:
        raise ErreurConfig(f"MODELE : {MODELE_DEFAUT} ou un candidat de CANDIDATS ({', '.join(sorted(CANDIDATS))})")
    if c["MOTEUR"] != "vllm":
        raise ErreurConfig("MODELE candidat : MOTEUR vllm seulement")
    if c["POIDS"] not in ("bf16", "fp8"):
        raise ErreurConfig("MODELE candidat : POIDS bf16 (les poids du dépôt) ou fp8 (FP8 en ligne, par tenseur)")
    if c["MTP_K"]:
        raise ErreurConfig("MODELE candidat : MTP_K 0 (aucune tête MTP pour ces architectures dans vLLM 0.32)")
    if c["RETENTION"]:
        raise ErreurConfig("MODELE candidat : RETENTION 0 (multiple du bloc agrandi par Mamba, inconnu avant le démarrage)")
    if c["HOTE_GIO_TOTAL"]:
        raise ErreurConfig("MODELE candidat : HOTE_GIO_TOTAL 0 explicite (aucun déchargement vers l'hôte)")


def spec_mtp(k: int) -> str | None:
    if k == 0:
        return None
    return json.dumps({"method": "mtp", "model": MTP_DEPOT, "revision": MTP_REVISION, "num_speculative_tokens": k,
                       "disable_eagle_block_drop": True}, separators=(",", ":"))


def spec_suffix(k: int) -> str | None:
    """(location 1 du 22/11) la spéculation par suffixes de vLLM 0.32 (config/speculative.py : method « suffix »,
    num_speculative_tokens borne la proposition ; les autres réglages restent ceux de vLLM)."""
    if not k:
        return None
    return json.dumps({"method": "suffix", "num_speculative_tokens": k}, separators=(",", ":"))


def args_instance(cfg: dict) -> list[str]:
    """Les arguments de vllm serve d'UNE instance (sans le port), en plus de ceux de pod/servir-gemma26-outils-figes.sh :
    la finale v9, puis ce que la configuration change. La durée de chaque pas et les graphes par pas sur toutes les
    instances (comme la clôture, analyse v9 § 8 point 2)."""
    c = valider(cfg)
    if c["MOTEUR"] == "sglang":
        return args_sglang(c)
    # (porte 0) un candidat est un modèle texte : pas de --limit-mm-per-prompt ; sa quantification vient de POIDS (fp8 :
    # « fp8_per_tensor », le raccourci de --quantization en ligne de vLLM 0.32, config/quantization.py l. 192-195)
    mm = [] if est_candidat(c) else ["--limit-mm-per-prompt", '{"image":0,"audio":0,"video":0}']
    q = ["--quantization", "fp8_per_tensor"] if est_candidat(c) and c["POIDS"] == "fp8" else []
    a = ["--enable-prompt-tokens-details", "--max-num-batched-tokens", str(c["MBT"]), "--max-num-seqs", str(c["MNS"]),
         *mm, *q, "--prefix-cache-retention-interval", str(c["RETENTION"]),
         "--gpu-memory-utilization", f"{c['U_INSTANCE']:g}", "--stream-interval", str(c["STREAM_INTERVAL"]),
         "--prefix-caching-hash-algo", "xxhash",
         "--enable-logging-iteration-details", "--cudagraph-metrics"]
    # (protocole v10, § 4) vLLM 0.32 : --kv-cache-metrics (config/observability.py, kv_cache_metrics) ; la mesure par requête
    # du décodage spéculatif exige --speculative-config (config/vllm.py le refuse sinon) : seulement avec le MTP
    if c["OBS_VLLM"]:
        a += ["--kv-cache-metrics"] + (["--per-request-spec-decode-metrics", "summary"] if c["MTP_K"] or c["SUFFIX_K"] else [])
    # HOTE_GIO_TOTAL 0 : aucun connecteur de déchargement (ni --kv-offloading-size, ni --kv-offloading-backend ; servir.sh
    # ne pose pas non plus VLLM_USE_SIMPLE_KV_OFFLOAD)
    if c["HOTE_GIO_TOTAL"]:
        a += ["--kv-offloading-size", str(c["HOTE_GIO_TOTAL"] // c["N_INSTANCES"]), "--kv-offloading-backend", "native"]
    s = spec_mtp(c["MTP_K"]) or spec_suffix(c["SUFFIX_K"])
    if s:
        a += ["--speculative-config", s]
    if c["API_SERVEURS"] != 1:
        a += ["--api-server-count", str(c["API_SERVEURS"])]
    if c["GRAPHES_MAX"]:
        a += ["--max-cudagraph-capture-size", str(c["GRAPHES_MAX"])]
    if c["ASYNC"] == "oui":
        a += ["--async-scheduling"]
    elif c["ASYNC"] == "non":
        a += ["--no-async-scheduling"]
    if c["ARGS_EN_PLUS"]:
        import shlex
        a += shlex.split(c["ARGS_EN_PLUS"])
    return a


# ------------------------------------------------------------------------------------------- SGLang (atelier du 19/11)
# Lu dans les sources de SGLang v0.5.23 (pod/page-depense-sglang-w4.md § 2, liens et lignes) ; ce qui n'y est pas est
# une hypothèse, dite comme telle là-bas.
SGLANG_VERSION = "0.5.23"
SGLANG_OPTIONS = ("--model-path", "--served-model-name", "--chat-template", "--mem-fraction-static", "--context-length",
                  "--max-running-requests", "--chunked-prefill-size", "--stream-interval", "--enable-metrics",
                  "--enable-cache-report", "--quantization", "--speculative-algorithm", "--speculative-draft-model-path",
                  "--speculative-draft-model-revision", "--speculative-num-steps", "--speculative-eagle-topk",
                  "--speculative-num-draft-tokens", "--enable-hierarchical-cache", "--hicache-size", "--reasoning-parser",
                  "--tool-call-parser", "--hicache-write-policy")


def commandes_sglang_a_verifier() -> list[list[str]]:
    """(relecture de Sol, P2) les commandes COMPLÈTES de servir_sglang.sh à faire analyser par l'analyseur de SGLang lui-même
    (ServerArgs.add_cli_args puis parse_args : options, types et valeurs permises, sans lancer le serveur) : avec MTP, sans
    MTP (le repli), et avec le cache hiérarchique."""
    fixes = ["--model-path", "/w/gemma-4-26B-A4B-distille", "--served-model-name", "gemma-4-26B-A4B-distille",
             "--chat-template", "/w/gabarit.jinja", "--mem-fraction-static", "0.84", "--host", "127.0.0.1", "--port", "8001"]
    base = {"NOM": "verif", "MOTEUR": "sglang", "N_INSTANCES": 1, "MPS": 0, "POIDS": "fp8", "HOTE_GIO_TOTAL": 0}
    return [fixes + args_sglang(valider({**base, **k})) for k in ({"MTP_K": 3}, {"MTP_K": 0}, {"MTP_K": 3, "HOTE_GIO_TOTAL": 200})]
SGLANG_INTERDITS = ("--port", "--host", "--mem-fraction-static", "--model-path", "--served-model-name", "--speculative-",
                    "--tp", "--tp-size", "--tensor-parallel-size", "--quantization", "--enable-hierarchical-cache", "--hicache-size", "--chat-template")
# la marge hors part statique d'une instance (activations, graphes CUDA de la cible et du brouillon, tampons du MoE) :
# HYPOTHÈSE (le défaut de SGLang la calcule : (mémoire − réservée) / mémoire ; le cookbook Gemma 4 donne 0,85 à une
# instance, soit ≈ 12 Gio de marge sur 80 : nous prenons 8, et la place réelle est relue dans le journal)
SGLANG_MARGE_GIO = 8.0
# (fp8.py, create_fp8_moe_weight_ : sans point de contrôle FP8, les experts sont créés en BF16 puis quantifiés après le
# chargement ; loader.py : tous les poids chargés, puis process_weights_after_loading) : le FP8 « en ligne » prend
# d'abord la place du BF16, mesurée par vLLM le 11/11 pour le 26B (48,25 Gio), plus une marge
SGLANG_TRANSITOIRE_BF16_GIO = 48.25 + 1.0


def valider_moteur(c: dict) -> None:
    """Le moteur et ce qu'il permet. SGLang : les poids FP8 en ligne seulement (aucun 4 bits sous SGLang vérifié ici),
    un serveur d'API, ni graphes ni asynchrone réglés (clés de vLLM), l'hôte EXPLICITE (0 : sans cache hiérarchique)."""
    if c["MOTEUR"] not in ("vllm", "sglang"):
        raise ErreurConfig("MOTEUR : vllm ou sglang")
    if c["MOTEUR"] != "sglang":
        return
    if c["POIDS"] != "fp8":
        raise ErreurConfig("MOTEUR sglang : POIDS fp8 seulement (le W4A16 sous SGLang n'est pas vérifié)")
    if c["API_SERVEURS"] != 1 or c["GRAPHES_MAX"] or c["ASYNC"] != "auto" or c["NSYS"]:
        raise ErreurConfig("MOTEUR sglang : API_SERVEURS 1, GRAPHES_MAX 0, ASYNC auto, NSYS 0 (clés propres à vLLM)")
    if c["HOTE_GIO_TOTAL"] == HOTE_GIO_TOTAL:
        raise ErreurConfig("MOTEUR sglang : HOTE_GIO_TOTAL explicite exigé : 0 (sans cache hiérarchique) ou de 1 à 399 Gio")
    if c["ENV_EN_PLUS"] and any(k.startswith("VLLM_") for k in env_en_plus(c["ENV_EN_PLUS"])):
        raise ErreurConfig("MOTEUR sglang : aucune variable VLLM_ dans ENV_EN_PLUS")
    import shlex
    try:
        morceaux = shlex.split(c["ARGS_EN_PLUS"] or "")
    except ValueError as e:
        raise ErreurConfig(f"ARGS_EN_PLUS illisible par shlex : {e}")
    for m in morceaux:
        if m.startswith("--") and any(m == x or (x.endswith("-") and m.startswith(x)) or m.startswith(x + "=") for x in SGLANG_INTERDITS):
            raise ErreurConfig(f"MOTEUR sglang : ARGS_EN_PLUS ne remplace pas {m} (clés dédiées, ou posé par servir_sglang.sh)")


def args_sglang(c: dict) -> list[str]:
    """Les arguments de sglang.launch_server d'UNE instance (sans modèle, nom servi, gabarit, part de la carte, hôte ni
    port : pod/atelier/servir_sglang.sh) ; les mêmes réglages que vLLM quand SGLang les a :
    MNS → --max-running-requests (sinon 48 d'office avec le MTP : speculative_hook.py, _handle_frozen_kv_mtp) ;
    MBT → --chunked-prefill-size ; STREAM_INTERVAL → --stream-interval ; 32 768 tokens de contexte ; FP8 en ligne ;
    MTP k → NEXTN (promu FROZEN_KV_MTP pour l'assistant Gemma 4), k pas, topk 1, k + 1 jetons de brouillon ;
    HOTE_GIO_TOTAL > 0 → cache hiérarchique sur l'hôte, sa part par instance (Go) ; les métriques et le rapport du cache."""
    a = ["--context-length", "32768", "--max-running-requests", str(c["MNS"]), "--chunked-prefill-size", str(c["MBT"]),
         "--stream-interval", str(c["STREAM_INTERVAL"]), "--quantization", "fp8", "--enable-metrics", "--enable-cache-report",
         "--reasoning-parser", "gemma4", "--tool-call-parser", "gemma4"]
    if c["MTP_K"]:
        # (séance sglang-w4 du 20/11) hors ligne, SGLang 0.5.23 relit la configuration de l'assistant SANS sa révision
        # (hf_transformers/config.py, _try_load_longcat_config) : « main » introuvable dans le cache, démarrage refusé.
        # L'instantané épinglé, quand il est là, est donc donné par son chemin (même contenu, même révision)
        snap = os.path.join(os.environ.get("HF_HOME") or "", "hub", "models--" + MTP_DEPOT.replace("/", "--"),
                            "snapshots", MTP_REVISION)
        brouillon = snap if os.environ.get("HF_HOME") and os.path.isfile(os.path.join(snap, "config.json")) else MTP_DEPOT
        a += ["--speculative-algorithm", "NEXTN", "--speculative-draft-model-path", brouillon,
              "--speculative-draft-model-revision", MTP_REVISION, "--speculative-num-steps", str(c["MTP_K"]),
              "--speculative-eagle-topk", "1", "--speculative-num-draft-tokens", str(c["MTP_K"] + 1)]
    if c["HOTE_GIO_TOTAL"]:
        a += ["--enable-hierarchical-cache", "--hicache-size", str(c["HOTE_GIO_TOTAL"] // c["N_INSTANCES"]),
              "--hicache-write-policy", "write_through"]
    if c["ARGS_EN_PLUS"]:
        import shlex
        a += shlex.split(c["ARGS_EN_PLUS"])
    return a


def place_sglang(c: dict, consomme_gio: float | None = None) -> dict:
    """La place d'une instance SGLang AVANT son démarrage. SGLang réserve, de la mémoire LIBRE mesurée avant le chargement
    (pre_model_load_memory), la part (1 − mem_fraction_static) pour l'exécution, et donne le reste, poids déduits, au
    cache (kv_cache_configurator.py, _profile_available_bytes) : la part statique d'une instance est donc posée en Gio
    (part de la carte − marge), et sa fraction calculée au démarrage sur la mémoire libre de CE moment
    (fraction_sglang, servir_sglang.sh). Refus aussi si le FP8 en ligne ne peut pas se charger : ses poids BF16
    transitoires (SGLANG_TRANSITOIRE_BF16_GIO) doivent tenir dans la mémoire libre au démarrage de chaque instance."""
    consomme_gio = CONSOMME_FP8_GIO if consomme_gio is None else consomme_gio
    part = round(c["U_INSTANCE"] * CARTE_GIO, 2)
    statique = round(part - SGLANG_MARGE_GIO, 2)
    cache = round(statique - consomme_gio, 2)
    raisons = []
    if cache < CACHE_MIN_GIO:
        raisons.append(f"cache {cache} Gio par instance < {CACHE_MIN_GIO} Gio")
    if c["N_INSTANCES"] * c["U_INSTANCE"] > UTIL_TOTALE_MAX + 1e-9:
        raisons.append(f"{c['N_INSTANCES']} × {c['U_INSTANCE']} > {UTIL_TOTALE_MAX}")
    # la dernière instance démarre quand les autres tiennent leur part : il lui reste la carte moins (n − 1) parts
    libre_derniere = round(CARTE_GIO - (c["N_INSTANCES"] - 1) * part, 2)
    if c["POIDS"] == "fp8" and libre_derniere < SGLANG_TRANSITOIRE_BF16_GIO:
        raisons.append(f"FP8 en ligne de SGLang : poids BF16 transitoires ≈ {SGLANG_TRANSITOIRE_BF16_GIO} Gio au chargement "
                       f"(layers/quantization/fp8.py, create_fp8_moe_weight_), {libre_derniere} Gio libres pour l'instance "
                       f"{c['N_INSTANCES']} : il faudrait un point de contrôle FP8 sérialisé (non outillé)")
    return {"n": c["N_INSTANCES"], "poids": c["POIDS"], "moteur": "sglang", "u_instance": c["U_INSTANCE"], "part_gio": part,
            "part_statique_gio": statique, "marge_gio": SGLANG_MARGE_GIO, "consomme_gio": consomme_gio,
            "activation_gio": "dans la marge", "graphes_gio": "dans la marge", "cache_gio": cache,
            "transitoire_bf16_gio": SGLANG_TRANSITOIRE_BF16_GIO, "libre_derniere_instance_gio": libre_derniere,
            "total_gio": round(c["N_INSTANCES"] * part, 2), "carte_gio": CARTE_GIO,
            "hote_gio_par_instance": c["HOTE_GIO_TOTAL"] // c["N_INSTANCES"], "tient": not raisons, "raisons": raisons,
            "nature": "calculée avant le démarrage (hypothèse : SGLang consomme comme vLLM, 26,34 Gio) ; la place réelle se "
                      "lit dans le journal (« Load weight end », « KV Cache is allocated »)"}


def fraction_sglang(statique_gio: float, libre_gio: float) -> float:
    """--mem-fraction-static d'une instance : sa part statique sur la mémoire libre mesurée juste avant son démarrage
    (SGLang la multiplie par cette même mémoire libre) ; arrondie vers le bas au millième ; refus hors de 0,10 à 0,95."""
    if libre_gio <= 0:
        raise ErreurConfig(f"mémoire libre illisible ({libre_gio})")
    f = math.floor(statique_gio / libre_gio * 1000) / 1000
    if not 0.10 <= f <= 0.95:
        raise ErreurConfig(f"fraction statique {f} hors de 0,10 à 0,95 ({statique_gio} Gio voulus, {libre_gio} Gio libres)")
    return f


def libre_simulee_gio(carte: str, total: float = 78.71) -> float:
    """À sec : la mémoire libre de la fausse carte ($W/faux-carte.txt : « pid Gio » des fausses instances vivantes)."""
    pris = 0.0
    if os.path.exists(carte):
        for l in open(carte):
            try:
                pid, g = l.split()
                os.kill(int(pid), 0)
                pris += float(g)
            except (ValueError, OSError):
                pass
    return round(total - pris, 2)


def spec_sglang(texte: str) -> dict:
    """Le décodage spéculatif vu par les métriques de SGLang (metrics_collector.py : jauges sglang:spec_accept_length et
    sglang:spec_accept_rate, une série par instance) : la moyenne des séries ; None si absentes."""
    vals: dict = {"spec_accept_length": [], "spec_accept_rate": []}
    for l in (texte or "").splitlines():
        for k in vals:
            n = "sglang:" + k
            if l.startswith(n) and (len(l) == len(n) or l[len(n)] in " {") and " " in l:
                try:
                    vals[k].append(float(l.rsplit(" ", 1)[1]))
                except ValueError:
                    pass
    return {k: (round(sum(v) / len(v), 4) if v else None) for k, v in vals.items()}


# (atelier SGLang et 4 bits, écrit avant) « tient avec de la marge » : la recherche du plafond n'est jouée que pour un
# levier qui tient son essai de criblage loin des critères (tour p95 < 10 s, premier token p99 < 2 s) : au plus le niveau
# de la référence juste sous son plafond (615/min le 19/11 : tour p95 6,02 s, premier token p99 1,23 s)
MARGE_TOUR_P95_S = 6.0
MARGE_TTFT_P99_S = 1.2


def marge_suffisante(essais: list[dict], nom: str) -> tuple[bool, str]:
    """Un essai moteur TENU de la configuration nommée (hors témoin et A/B/B/A) avec tour p95 ≤ MARGE_TOUR_P95_S et
    premier token p99 ≤ MARGE_TTFT_P99_S ; (oui ou non, la raison)."""
    ls = [e for e in essais if e.get("type") == "essai" and e.get("config") == nom and e.get("mode", "moteur") == "moteur"
          and not est_temoin(e) and not est_abab(e)]
    if not ls:
        return False, f"si_marge {nom} : aucun essai de {nom}"
    for e in ls:
        t, p = e.get("tour_p95_s"), e.get("premier_token_p99_s")
        if (e.get("etat") == TENU and isinstance(t, (int, float)) and isinstance(p, (int, float))
                and t <= MARGE_TOUR_P95_S and p <= MARGE_TTFT_P99_S):
            return True, ""
    d = ls[-1]
    return False, (f"si_marge {nom} : {d.get('etat')} à {d.get('debit')}/min (tour p95 {d.get('tour_p95_s')} s, premier token p99 "
                   f"{d.get('premier_token_p99_s')} s ; marge : ≤ {MARGE_TOUR_P95_S} s et ≤ {MARGE_TTFT_P99_S} s, tenu)")


# (relecture de Sol de l'atelier SGLang et 4 bits, P1) l'équivalence du rejeu vérifiée par appel : usage.completion_tokens
# doit égaler la longueur demandée (min_tokens = max_tokens, ignore_eos) ; au-delà d'une part très basse d'écarts, l'essai
# est invalide (« observation interrompue ») : un moteur qui génère moins aurait un plafond flatteur
LONGUEUR_ECARTS_MAX = 0.002


def longueurs_rejeu(journal: list[dict], seuil: float = LONGUEUR_ECARTS_MAX) -> dict:
    """Les appels finis (statut ok) du rejeu : combien rendent une autre longueur que celle demandée ; « ok » si la part
    reste sous le seuil (et dit « non vérifiable » sans longueur demandée dans le journal : un ancien générateur)."""
    ls = [l for l in journal if l.get("type") == "appel" and l.get("statut") == "ok"]
    av = [l for l in ls if l.get("longueur_demandee") is not None]
    if not av:
        return {"ok": None, "appels": len(ls), "raison": "longueur demandée absente du journal : non vérifiable"}
    # (seconde relecture de Sol, P1) un écart aussi sans usage EXPLICITE (completion_tokens : sinon generes n'est que le
    # nombre de morceaux reçus) ou sans fin VALIDE (finish_reason, puis [DONE])
    ecarts = [l for l in av if l.get("generes") != l["longueur_demandee"] or not l.get("usage_explicite")
              or not l.get("fin_raison") or not l.get("fin_done")]
    part = len(ecarts) / len(av)
    return {"ok": part <= seuil, "appels": len(av), "ecarts": len(ecarts), "part": round(part, 5), "seuil": seuil,
            "exemples": [{k: l.get(k) for k in ("conv", "tour", "rang", "generes", "longueur_demandee", "usage_explicite", "fin_raison", "fin_done")} for l in ecarts[:5]]}


def prerequis(cfg: dict, etapes: str) -> tuple[str, str]:
    """Ce qu'une configuration attend de l'installation : (« pret » | « attendre » | « refuse », raison). Le 4 bits : la
    quantification faite (quantification.fait) ou déclarée indisponible (quantification.incompatible) ; SGLang : son venv
    installé et vérifié (venv-sglang.fait) ou déclaré indisponible (sglang.incompatible). Jamais d'attente sans fin :
    l'installation écrit toujours l'un ou l'autre."""
    lire = lambda f: open(os.path.join(etapes, f)).read().strip() if os.path.exists(os.path.join(etapes, f)) else ""  # noqa: E731
    ex = lambda f: os.path.exists(os.path.join(etapes, f))   # noqa: E731
    if est_candidat(cfg):
        # (porte 0) le candidat téléchargé, vérifié, son rejeu converti et contrôlé (pod/atelier/candidats.sh) ; une
        # conversion ratée le déclare indisponible (la séance continue sans lui)
        n = cfg["MODELE"]
        if ex(f"candidat-{n}.incompatible"):
            return "refuse", f"candidat {n} indisponible : " + lire(f"candidat-{n}.incompatible")
        if CANDIDATS.get(n, {}).get("local") and not ex(f"candidat-{n}.fait"):
            # (location 1 du 22/11) un candidat entraîné sur la machine : prêt seulement une fois marqué par la fusion
            return "refuse", f"candidat {n} : pas encore entraîné et fusionné (pod/atelier/sft-lfm2.sh)"
        if not ex(f"candidat-{n}.fait"):
            if ex("candidats.liste") and n not in lire("candidats.liste").split():
                return "refuse", f"candidat {n} non demandé à l'installation (CANDIDATS : {lire('candidats.liste') or 'aucun'})"
            if ex("candidats.pid"):
                try:
                    os.kill(int(lire("candidats.pid")), 0)
                except (OSError, ValueError):
                    return "refuse", f"candidat {n} : installation interrompue (job {lire('candidats.pid')} mort sans marque)"
            elif ex("candidats.liste") and ex("candidats.fini"):
                return "refuse", f"candidat {n} : installation finie sans marque"
            return "attendre", f"candidat {n} en cours d'installation (pod/atelier/candidats.sh)"
    if cfg.get("SUFFIX_K"):
        # (location 1 du 22/11) arctic-inference installé, son greffon neutralisé et vérifié (pod/atelier/sft-lfm2.sh), ou
        # déclaré indisponible : l'installation écrit toujours l'un ou l'autre
        if ex("suffix.incompatible"):
            return "refuse", "spéculation par suffixes indisponible : " + lire("suffix.incompatible")
        if not ex("suffix.fait"):
            return "attendre", "arctic-inference en cours d'installation (pod/atelier/sft-lfm2.sh)"
    if cfg.get("MOTEUR", "vllm") == "sglang":
        if ex("sglang.incompatible"):
            return "refuse", "SGLang indisponible : " + lire("sglang.incompatible")
        if not ex("venv-sglang.fait"):
            return "attendre", "SGLang en cours d'installation (installer.sh : venv-sglang)"
    if cfg.get("POIDS") == "w4a16":
        if ex("quantification.incompatible"):
            return "refuse", "4 bits indisponible : " + lire("quantification.incompatible")
        if not ex("quantification.fait"):
            return "attendre", "quantification non faite (bash pod/atelier/installer.sh)"
    return "pret", ""


# ------------------------------------------------------------------------------------------- la place mémoire
def consomme_w4a16(octets_poids: int, octets_mtp: int = 0) -> float:
    """Ce qu'une instance du 4 bits consomme avant le cache (Gio) : le point de contrôle quantifié tel qu'il est sur le
    disque (vision comprise : borne haute), la tête MTP, et le hors-torch mesuré du FP8."""
    return round((octets_poids + octets_mtp) / 2**30 + HORS_TORCH_GIO, 2)


def place_memoire(cfg: dict, consomme_gio: float | None = None) -> dict:
    """La place de chaque instance AVANT son démarrage : la part de la carte (U_INSTANCE × 79,22 Gio), moins ce qu'elle
    consomme (poids, tête MTP, hors torch), son pic d'activation et ses graphes : le reste est son cache. Refus si ce
    cache est sous 2 Gio ou si la somme des parts dépasse 0,94 de la carte."""
    c = valider(cfg)
    if c["MOTEUR"] == "sglang":
        return place_sglang(c, consomme_gio)
    act, gra = (ACTIVATION_CANDIDAT_GIO, GRAPHES_CANDIDAT_GIO) if est_candidat(c) else (ACTIVATION_GIO, GRAPHES_GIO)
    mes = mesure_place(c) if est_candidat(c) else None
    if mes:
        act = round(mes["activation_gio"] * MARGE_PLACE_MESUREE, 2)
        gra = round(mes["graphes_gio"] * capture_graphes(c) / mes["graphes_capture"] * MARGE_PLACE_MESUREE, 2)
    if consomme_gio is None:
        if est_candidat(c):
            consomme_gio = consomme_candidat(c["MODELE"], c["POIDS"])
        elif c["POIDS"] != "fp8":
            raise ErreurConfig("place du 4 bits : il faut ce que consomme le point de contrôle (--consomme-gio)")
        else:
            consomme_gio = CONSOMME_FP8_GIO
    part = round(c["U_INSTANCE"] * CARTE_GIO, 2)
    cache = round(part - consomme_gio - act - gra, 2)
    total = round(c["N_INSTANCES"] * part, 2)
    raisons = []
    jetons = exige = None
    if mes:
        # (essai LFM2, 21/11) le cache en jetons, à la densité mesurée de ce modèle, contre ce que le trafic a pris
        jetons = int(cache * mes["cache_jetons"] / mes["cache_gio"]) if cache > 0 else 0
        exige = max(MAX_MODEL_LEN_CANDIDAT, int(math.ceil(MARGE_PLACE_MESUREE * mes["pic_cache_jetons"] * c["MNS"] / mes["pic_mns"])))
        if jetons < exige:
            raisons.append(f"cache {cache} Gio ≈ {jetons} jetons par instance < {exige} exigés (max_model_len, et "
                           f"{MARGE_PLACE_MESUREE} × le pic mesuré {mes['pic_cache_jetons']} × MNS {c['MNS']} / {mes['pic_mns']})")
    elif cache < CACHE_MIN_GIO:
        raisons.append(f"cache {cache} Gio par instance < {CACHE_MIN_GIO} Gio")
    if c["N_INSTANCES"] * c["U_INSTANCE"] > UTIL_TOTALE_MAX + 1e-9:
        raisons.append(f"{c['N_INSTANCES']} × {c['U_INSTANCE']} > {UTIL_TOTALE_MAX}")
    out = {"n": c["N_INSTANCES"], "poids": c["POIDS"], "u_instance": c["U_INSTANCE"], "part_gio": part,
           "consomme_gio": consomme_gio, "activation_gio": act, "graphes_gio": gra, "cache_gio": cache,
           "total_gio": total, "carte_gio": CARTE_GIO, "hote_gio_par_instance": c["HOTE_GIO_TOTAL"] // c["N_INSTANCES"],
           "tient": not raisons, "raisons": raisons, "modele": c.get("MODELE", MODELE_DEFAUT),
           "nature": ("calculée avant le démarrage (mesures du 17/11) ; la place réelle se lit dans vllm.log (place_reelle)"
                      if not est_candidat(c) else
                      f"candidat : poids du dépôt et hors-torch du 26B ; activation et graphes MESURÉS ({mes['source']}) × "
                      f"{MARGE_PLACE_MESUREE}, graphes jusqu'à {capture_graphes(c)} jetons ; cache exigé en jetons ; la place "
                      "réelle se lit dans vllm.log (place_reelle)" if mes else
                      "candidat : poids du dépôt (API de Hugging Face, octets des safetensors), hors-torch du 26B ; activation "
                      "et graphes SUPPOSÉS (2,0 et 0,5 Gio) ; la place réelle se lit dans vllm.log (place_reelle)")}
    if mes:
        out.update({"cache_jetons": jetons, "cache_jetons_exiges": exige, "capture_graphes": capture_graphes(c)})
    return out


_PLACE = {"poids_gio": re.compile(r"Model loading took ([0-9.]+) GiB"),
          "cache_gio": re.compile(r"Available KV cache memory: ([0-9.]+) GiB"),
          "cache_tokens": re.compile(r"GPU KV cache size: ([0-9,]+) tokens"),
          "consomme_gio": re.compile(r"Actual usage is ([0-9.]+) GiB for consumed memory"),
          "moe": re.compile(r"Using ([A-Za-z0-9_]+) (?:Fp8 |WNA16 |)MoE (?:backend|method)"),
          "methode_moe": re.compile(r"Using (CompressedTensors[A-Za-z0-9]+MoEMethod)"),
          "async": re.compile(r"async_scheduling['\"]?[:=] ?(True|False)"),
          # (porte 0, candidats hybrides) vLLM 0.32 : le mode du cache de Mamba (config/models/config.py) et le bloc
          # d'attention agrandi pour couvrir la page de Mamba (platforms/interface.py)
          "mamba_cache_mode": re.compile(r"Mamba cache mode is set to '([a-z]+)'"),
          "bloc_attention": re.compile(r"Setting attention block size to (\d+) tokens")}


def place_reelle(vllm_log: str) -> dict:
    t = open(vllm_log, errors="replace").read() if os.path.exists(vllm_log) else ""
    out = {}
    for k, r in _PLACE.items():
        m = r.findall(t)
        if m:
            v = m[-1]
            out[k] = int(v.replace(",", "")) if k == "cache_tokens" else (float(v) if k.endswith("_gio") else v)
    out["marlin"] = bool(re.search(r"[Mm]arlin", t)) if t else None
    # SGLang (model_runner.py « Load weight end. … mem usage=X GB » ; memory_pool.py « KV Cache is allocated. #tokens: N,
    # K size: X GB, V size: Y GB » ou « … KV size: X GB » ; speculative_hook.py, la promotion de NEXTN)
    m = re.findall(r"Load weight end\..*?mem usage=([0-9.]+) GB", t)
    if m:
        out.update(moteur="sglang", poids_gio=float(m[0]))
        kv = re.findall(r"KV Cache is allocated\. #tokens: (\d+), (?:K size: ([0-9.]+) GB, V size: ([0-9.]+) GB|KV size: ([0-9.]+) GB)", t)
        if kv:
            n_, k_, v_, kv_ = kv[-1]
            out["cache_tokens"] = int(n_)
            out["cache_gio"] = round(float(kv_) if kv_ else float(k_) + float(v_), 2)
        f_ = re.findall(r"mem_fraction_static[=: ]+([0-9.]+)", t)
        if f_:
            out["fraction_statique"] = float(f_[-1])
        out["frozen_kv_mtp"] = "FROZEN_KV_MTP" in t
    return out


# ------------------------------------------------------------------------------------------- la calibration (développement seul)
def taches_test(depot: str) -> set[str]:
    out = set()
    for f in glob.glob(os.path.join(depot, "banc", "taches", "*.json")):
        try:
            for t in json.load(open(f)):
                if isinstance(t, dict) and t.get("split") == "test":
                    out.add(t["id"])
        except (ValueError, KeyError, TypeError):
            continue
    return out


def calibration(enreg: str, sortie: str, n: int = 256, longueur: int = 2048, graine: int = 7301118, depot: str | None = None) -> dict:
    """Les échantillons de calibration du 4 bits : n fenêtres de `longueur` tokens (la fin du prompt enregistré et la
    réponse du modèle), tirées dans l'enregistrement de DÉVELOPPEMENT de la mise au point (vraies requêtes de l'agent, même
    gabarit). Refus si l'en-tête n'est pas « dev » ou si une seule tâche de test y figure. La fin du prompt, pas le début :
    les 5 568 premiers tokens (le préfixe des outils figés) sont les mêmes pour tous."""
    depot = depot or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    test = taches_test(depot)
    entete, appels = None, []
    o = gzip.open if enreg.endswith(".gz") else open
    with o(enreg, "rt") as f:
        for brut in f:
            l = json.loads(brut)
            if l.get("type") == "entete":
                entete = l
            elif l.get("type") == "appel":
                appels.append(l)
    if not entete or entete.get("partie") != "dev":
        raise ValueError(f"{enreg} : l'en-tête ne dit pas « partie »: « dev » : refus (jamais le test)")
    taches = {a["conv"].split("#", 1)[0] for a in appels}
    interdites = sorted(taches & test)
    if interdites:
        raise ValueError(f"{enreg} : tâches de TEST dans l'enregistrement ({interdites[:3]}…) : refus")
    rnd = random.Random(graine)
    rnd.shuffle(appels)
    pris, vus = [], {}
    for a in appels:   # au plus deux appels par conversation : la diversité
        if vus.get(a["conv"], 0) >= 2:
            continue
        ids = list(a["prompt_token_ids"]) + list(a.get("token_ids") or [])
        if len(ids) < 256:
            continue
        pris.append(ids[-longueur:])
        vus[a["conv"]] = vus.get(a["conv"], 0) + 1
        if len(pris) >= n:
            break
    with open(sortie + ".tmp", "w") as f:
        for ids in pris:
            f.write(json.dumps({"input_ids": ids}) + "\n")
    os.replace(sortie + ".tmp", sortie)
    return {"echantillons": len(pris), "longueur": longueur, "tokens": sum(len(x) for x in pris), "partie": "dev",
            "taches": len(taches), "graine": graine, "source": os.path.basename(enreg),
            "taches_de_test": 0}


# ------------------------------------------------------------------------------------------- un essai : quatre classes
# (relecture de Sol du 18/11, P0-4 : un transitoire n'est pas une saturation) : chaque essai est classé en
#   « tenu »                    : tous les critères, régime stable ;
#   « sature »                  : un critère du serveur raté (tour p95 ≥ 10 s, premier token p99, pannes du serveur), ou
#                                 la file ou le cache qui croissent après la chauffe ET le tour qui monte (+10 % d'une
#                                 moitié de la fenêtre à l'autre) ;
#   « chauffe_insuffisante »    : régime non stable (cache ou file qui croissent) sans que le tour monte ;
#   « observation_interrompue » : le générateur malsain, des conversations de la fenêtre non finies au bout du vidage,
#                                 le service changé pendant l'essai, ou pas de journal.
# Seuls « tenu » et « sature » guident la recherche ; les deux autres se rejouent UNE fois plus long (chauffe et fenêtre
# allongées, vidage dimensionné sur les durées observées), puis la configuration s'arrête si c'est encore ambigu.
TENU, SATURE, CHAUFFE, INTERROMPUE = "tenu", "sature", "chauffe_insuffisante", "observation_interrompue"
# (séance debug-mps) une instance morte pendant l'essai : un PLANTAGE (avec l'extrait de son vllm.log), jamais « service
# changé » ; il arrête la recherche de la configuration
PLANTAGE = "plantage"
# (protocole v10, § 2 point 2) un bridage thermique ou matériel de la carte pendant la fenêtre (nvidia-smi -q) : l'essai
# est REJETÉ (ni tenu ni saturé : la carte n'était pas celle des autres essais) et rejoué une fois, à la même durée
BRIDE = "bridage_thermique"


def _nombre(x):
    """Une latence du rapport : « inf » (chaîne) ou None deviennent l'infini (saturé), un nombre reste un nombre."""
    if x is None:
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("inf")
AMBIGUS = (CHAUFFE, INTERROMPUE, BRIDE)
A_ALLONGER = (CHAUFFE, INTERROMPUE)   # rejoués plus longs ; un bridage se rejoue à la même durée
TOUR_MONTE = 0.10


def classer_essai(p: dict, instr: dict, service_change: bool = False, plantage: dict | None = None) -> dict:
    """p : le palier du rapport de charge.analyse (rapport.json, paliers[0] : conditions, derive, tours, premier_token,
    resultats) ; instr : cloture.instrument. Rend la classe, ses raisons, et les mesures qui l'ont décidée."""
    if plantage:
        return {"etat": PLANTAGE, "raisons": [f"instance morte pendant l'essai : {plantage.get('erreur') or '?'}"], "plantage": plantage}
    if not p:
        return {"etat": INTERROMPUE, "raisons": ["pas de rapport"]}
    cond = p.get("conditions") or {}
    der = p.get("derive") or {}
    t95 = _nombre((p.get("tours") or {}).get("p95_s"))
    f99 = _nombre((p.get("premier_token") or {}).get("p99_observe_s"))
    res = p.get("resultats") or {}
    non_finies = int(res.get("non_finie", 0) or 0) + int(res.get("coupee_fin_seance", 0) or 0)
    r99 = (instr.get("retard_injection_s") or {}).get("p99")
    gen_ok = bool(instr.get("ok")) and (r99 is None or r99 <= RETARD_P99_MAX_S)
    m = {"tour_p95_s": t95, "premier_token_p99_s": f99, "retard_envoi_p99_s": r99, "non_finies": non_finies,
         "derive": {k: (v.get("moitie_1"), v.get("moitie_2")) for k, v in der.items()}}
    raisons = []
    if service_change:
        return {"etat": INTERROMPUE, "raisons": ["le service a changé pendant l'essai"], **m}
    if not gen_ok:
        return {"etat": INTERROMPUE, "raisons": [f"générateur : {x}" for x in (instr.get("raisons") or ["non sain"])], **m}
    # le serveur, d'abord : un critère du protocole raté par lui
    if t95 is None or t95 >= TOUR_P95_MAX_S:
        raisons.append(f"tour p95 {t95} s ≥ {TOUR_P95_MAX_S:g} s")
    if cond.get("premier_token_p99") is False or (f99 is not None and f99 >= TTFT_P99_MAX_S):
        raisons.append(f"premier token p99 {f99} s")
    pannes = int((p.get("pannes") or {}).get("nombre", 0) or 0) - non_finies
    if pannes > 0 and cond.get("pannes") is False:
        raisons.append(f"{pannes} pannes du serveur")
    if raisons:
        return {"etat": SATURE, "raisons": raisons, **m}
    if non_finies:
        return {"etat": INTERROMPUE, "raisons": [f"{non_finies} conversations de la fenêtre non finies au bout du vidage"], **m}
    croit = [k for k in ("kv", "attente", "age_attente_s") if (der.get(k) or {}).get("tenu") is False]
    t1, t2 = ((der.get("tour_p95_s") or {}).get("moitie_1"), (der.get("tour_p95_s") or {}).get("moitie_2"))
    monte = bool(t1 and t2 and t2 > t1 * (1 + TOUR_MONTE))
    if croit and monte:
        return {"etat": SATURE, "raisons": [f"{', '.join(croit)} croissent après la chauffe et le tour monte ({t1} → {t2} s)"], **m}
    if croit or (der.get("tour_p95_s") or {}).get("tenu") is False:
        return {"etat": CHAUFFE, "raisons": [f"régime non stable ({', '.join(croit) or 'tour'}) sans tour qui monte ({t1} → {t2} s)"], **m}
    autres = [k for k, v in cond.items() if v is False and k not in ("generateur", "robots_a_l_heure", "regime_stable", "pannes", "premier_token_p99", "tour_p95")]
    if autres:
        return {"etat": INTERROMPUE, "raisons": ["conditions de l'instrument ratées : " + ", ".join(autres)], **m}
    return {"etat": TENU, "raisons": [], **m}


def verdict_essai(p: dict, instr: dict) -> dict:
    """Compatibilité : le verdict ancien (valide, instrument, rejete) à partir du palier résumé de cloture.palier."""
    raisons = []
    t95, f99 = p.get("tour_p95_s"), p.get("premier_token_p99_s")
    serveur_ok = True
    if t95 is None or t95 >= TOUR_P95_MAX_S:
        raisons.append(f"tour p95 {t95} s (< {TOUR_P95_MAX_S:g} s)"); serveur_ok = False
    if f99 is None or f99 >= TTFT_P99_MAX_S:
        raisons.append(f"premier token p99 {f99} s (< {TTFT_P99_MAX_S:g} s)"); serveur_ok = False
    rates = [r for r in (p.get("rates") or []) if r not in ("generateur", "robots_a_l_heure")]
    if rates:
        raisons.append("conditions du banc ratées : " + ", ".join(rates)); serveur_ok = False
    gen_ok = bool(instr.get("ok"))
    r99 = (instr.get("retard_injection_s") or {}).get("p99")
    if r99 is not None and r99 > RETARD_P99_MAX_S:
        gen_ok = False
    if not gen_ok:
        raisons += [f"générateur : {x}" for x in (instr.get("raisons") or ["non sain"])]
    etat = "valide" if serveur_ok and gen_ok else ("instrument" if serveur_ok else "rejete")
    return {"etat": etat, "raisons": raisons, "tour_p95_s": t95, "premier_token_p99_s": f99, "retard_envoi_p99_s": r99}


_HEURE = re.compile(r"(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)")


# les marques d'un connecteur de déchargement dans le journal de vLLM 0.32 (lues dans les traces du 18/11 :
# banc/traces-mps-18-11/ et services/*/vllm.log de l'atelier) : la création du connecteur (factory.py), son travailleur, et
# ses métadonnées dans un vidage de l'ordonnanceur ; « kv_offloading_size': 0.0 » seul NE prouve PAS l'absence (trois
# des sept traces l'ont avec un SimpleCPUOffloadMetadata : la variable VLLM_USE_SIMPLE_KV_OFFLOAD suffisait)
MARQUES_CONNECTEUR = re.compile(r"Creating v1 connector with name|SimpleCPUOffload|OffloadingConnector|kv_connector=[A-Za-z]"
                                r"|kv_connector_metadata=(?!null)[A-Za-z]")


def connecteur(vllm_logs: list) -> dict:
    """(Sol, 18/11) HOTE_GIO_TOTAL 0 : aucun connecteur ne doit apparaître ; les lignes qui le montrent, journal par journal."""
    preuves = []
    for f in vllm_logs:
        try:
            for n, l in enumerate(open(f, errors="replace"), 1):
                if MARQUES_CONNECTEUR.search(l):
                    preuves.append(f"{f}:{n}: {l.strip()[:160]}")
                    break
        except OSError:
            preuves.append(f"{f}: illisible")
    return {"present": bool(preuves), "preuves": preuves, "lus": len(vllm_logs)}


def extrait_plantage(vllm_log: str, debut_mur: float | None = None, lignes: int = 12) -> dict:
    """Ce qu'un vllm.log dit d'un plantage : la première erreur (CUDA, illegal memory access…), son heure et sa minute
    depuis le début de l'essai, la pile du cœur moteur (fonctions de vLLM), et le noyau ou l'opération nommés si
    CUDA_LAUNCH_BLOCKING=1 les a rendus visibles (la dernière ligne de modèle ou de noyau avant l'erreur)."""
    try:
        t = open(vllm_log, errors="replace").read().splitlines()
    except OSError:
        return {"erreur": None, "fichier": vllm_log, "lu": False}
    i = next((k for k, l in enumerate(t) if re.search(r"illegal memory access|CUDA error|AcceleratorError|RuntimeError: CUDA", l)), None)
    if i is None:   # (une trace coupée avant l'exception : la pile jusqu'à la fin de l'extrait)
        i = next((k for k, l in enumerate(t) if "encountered a fatal error" in l or "EngineCore failed" in l), None)
        if i is not None:
            fin = len(t)
            pile = [re.sub(r"^.*File \"", "", l).strip()[:160] for l in t[i:fin] if 'File "' in l]
            modele = [x for x in pile if "/model_executor/" in x or "/layers/" in x or "/attention/" in x or "kernel" in x.lower()]
            m = _HEURE.search(t[i])
            return {"erreur": t[i].split("] ", 1)[-1].strip()[:240] + " (exception finale absente de l'extrait)",
                    "heure": f"{m.group(3)}:{m.group(4)}:{m.group(5)}" if m else None, "minute": None,
                    "fichier": os.path.basename(vllm_log), "pile": pile[-lignes:],
                    "noyau_ou_operation": (modele[-1] if modele else (pile[-1] if pile else None)), "lu": True}
    if i is None:
        i = next((k for k, l in enumerate(t) if "Traceback" in l or ("ERROR" in l and "Dumping" not in l)
                  or "Scheduler hit an exception" in l), None)   # (SGLang : managers/scheduler.py)
    if i is None:
        return {"erreur": None, "fichier": os.path.basename(vllm_log), "lu": True}
    erreur = t[i].split("] ", 1)[-1].strip()[:240]
    debut = max(0, i - 60)
    pile = [re.sub(r"^.*File \"", "", l).strip()[:160] for l in t[debut:i] if 'File "' in l]
    modele = [x for x in pile if "/model_executor/" in x or "/layers/" in x or "/attention/" in x or "kernel" in x.lower()]
    heure = None
    m = _HEURE.search(t[i])
    if m:
        heure = f"{m.group(3)}:{m.group(4)}:{m.group(5)}"
    minute = None
    if m and debut_mur:
        import datetime
        d0 = datetime.datetime.fromtimestamp(debut_mur)
        try:
            dt = d0.replace(month=int(m.group(1)), day=int(m.group(2)), hour=int(m.group(3)), minute=int(m.group(4)), second=int(m.group(5)))
            minute = round((dt.timestamp() - debut_mur) / 60, 1)
        except ValueError:
            minute = None
    # les lignes de code sous chacun des derniers « File … » de la pile (« self.copy_event.synchronize() », puis
    # « super().synchronize() » dans torch) : où l'erreur a été VUE, pas forcément où elle est née (Sol, 18/11)
    code, attend = [], False
    for l in t[debut:i]:
        x = l.split("] ", 1)[-1].strip()
        if 'File "' in x:
            attend = True
        elif attend and x and not x.startswith(("Traceback", "^", "~")):
            code.append(x[:160]); attend = False
    return {"erreur": erreur, "heure": heure, "minute": minute, "fichier": os.path.basename(vllm_log),
            "pile": pile[-lignes:], "lignes_de_code": code[-4:],
            "noyau_ou_operation": (modele[-1] if modele else (pile[-1] if pile else None)), "lu": True}


FATALE = re.compile(r"illegal memory access|CUDA error|AcceleratorError|encountered a fatal error|EngineCore failed"
                    # SGLang : le planificateur ou le travailleur tombé (managers/scheduler.py), le serveur tué par son enfant
                    r"|Scheduler hit an exception|Received sigquit from a child process")


def erreur_fatale(ext: dict) -> bool:
    """Un extrait de plantage (extrait_plantage) qui montre une erreur FATALE de CUDA ou du cœur moteur, pendant l'essai
    (minute ≥ 0, ou inconnue quand la trace n'a pas d'heure lisible) ; une ligne ERROR ordinaire n'en est pas une."""
    e = ext.get("erreur") or ""
    return bool(FATALE.search(e)) and (ext.get("minute") is None or ext["minute"] >= -0.1)


def instance_de(cle_pid: str) -> int | None:
    """« modele » → 1, « modele_2 » → 2 (les clés des pids de service.json) ; le routeur : None."""
    if cle_pid == "modele":
        return 1
    m = re.fullmatch(r"modele_(\d+)", cle_pid)
    return int(m.group(1)) if m else None


def juger_plantage(avant: dict, apres: dict, vivants_initiaux: dict, extraits: dict, sorties: dict) -> dict:
    """(relecture de Sol du 18/11, debug-mps, P0-3) ce que dit la fin d'un essai sur le service mesuré, dans cet ordre :
    1. l'IDENTITÉ d'abord : le service remplacé pendant l'essai (identité, heure « prêt » ou pids changés) ⇒ « remplace »
       (observation interrompue), quoi qu'il soit arrivé aux anciens processus ;
    2. « plantage » seulement si un processus d'instance DU SERVICE INITIAL est mort (vivants_initiaux : ses pids relus
       directement, pas service.json) ET qu'il y a une preuve pour CETTE instance : une erreur fatale dans SON vllm.log
       (extraits[k]) ou un code de sortie non nul (sorties[k], écrit par le parent des instances) ;
    3. une instance morte sans preuve ⇒ « mort_sans_preuve » ; le routeur mort ⇒ « routeur_mort » ; une erreur fatale
       dans un journal sans processus mort ⇒ « fatale_sans_mort » : tous trois une observation interrompue."""
    if (apres.get("identite") != avant.get("identite") or apres.get("pret") != avant.get("pret")
            or apres.get("pids") != avant.get("pids")):
        return {"etat": "remplace", "raison": "le service a été remplacé pendant l'essai (identité, prêt ou pids changés)"}
    mortes = sorted(instance_de(c) for c, v in vivants_initiaux.items() if not v and instance_de(c) is not None)
    preuves = {k: {"fatale": erreur_fatale(extraits.get(k) or {}), "sortie": sorties.get(k)} for k in mortes}
    prouvees = [k for k, p in preuves.items() if p["fatale"] or (p["sortie"] not in (None, 0))]
    if prouvees:
        return {"etat": "plantage", "instances": prouvees, "preuves": preuves}
    if mortes:
        return {"etat": "mort_sans_preuve", "instances": mortes, "preuves": preuves,
                "raison": f"instance(s) {mortes} du service initial morte(s) sans erreur fatale ni code de sortie non nul"}
    if any(not v for c, v in vivants_initiaux.items() if instance_de(c) is None):
        return {"etat": "routeur_mort", "raison": "le routeur du service initial est mort pendant l'essai"}
    if any(erreur_fatale(x or {}) for x in extraits.values()):
        return {"etat": "fatale_sans_mort", "raison": "erreur fatale dans un vllm.log, aucun processus mort"}
    return {"etat": "aucun"}


def verdict_endurance(classe: str, plantage: dict | None) -> dict:
    """(séance debug-mps) le verdict d'un essai d'endurance : « tient » (aucun plantage, critères tenus), « plante » (à
    quelle minute, quel noyau ou quelle opération), ou « ne tient pas les critères » (la classe dit pourquoi)."""
    if plantage or classe == PLANTAGE:
        p = plantage or {}
        return {"verdict": "plante", "minute": p.get("minute"), "noyau_ou_operation": p.get("noyau_ou_operation"), "erreur": p.get("erreur")}
    if classe == TENU:
        # (Sol, 18/11) tenir 15 min renforce une piste, sans prouver la stabilité
        return {"verdict": "tient", "texte": "tient 15 min (renforce la piste, ne prouve pas la stabilité)"}
    if _classe(classe) == INTERROMPUE:
        # le générateur ou le service a cessé d'observer (service changé, générateur malade) : ni « tient » ni « plante »
        return {"verdict": "interrompu", "classe": classe}
    return {"verdict": "ne tient pas les critères", "classe": classe}


def vidage_dimensionne(durees_conversations_s: list[float], defaut: float = 600, mini: float = 300, maxi: float = 1200) -> int:
    """Le vidage d'un essai : 1,5 × le p99 des durées de conversation observées (de l'arrivée à la fin) sur les essais
    précédents de la même configuration, borné ; le défaut sans observation."""
    if not durees_conversations_s:
        return int(defaut)
    xs = sorted(durees_conversations_s)
    p99 = xs[min(len(xs) - 1, int(0.99 * (len(xs) - 1) + 0.999))]
    return int(min(maxi, max(mini, 1.5 * p99)))


# ------------------------------------------------------------------------------------------- la recherche du plus haut débit tenu
PAS = 1.15
PRECISION = 0.03
MAX_ESSAIS = 10
DEBIT_MIN = 30
BORNE_PROCHE = 0.15   # un rejet à moins de 15 % au-dessus du tenu se rejoue une fois avant la bissection


def _classe(e: str) -> str:
    """Les anciens noms (valide, rejete, instrument) et les nouveaux (tenu, sature, ambigus)."""
    return {"valide": TENU, "rejete": SATURE, "instrument": INTERROMPUE}.get(e, e)


def plus_haut_tenu(essais: list[tuple[int, str]]) -> dict:
    """Le plus haut débit tenu, et le plus bas saturé au-dessus de lui (les essais ambigus ne comptent ni pour ni contre ;
    à un débit joué plusieurs fois, le dernier essai fait foi) ; « borne basse » sans saturé au-dessus."""
    der = {}
    for d, e in essais:
        der[d] = _classe(e)
    v = sorted(d for d, e in der.items() if e == TENU)
    r = sorted(d for d, e in der.items() if e == SATURE)
    if not v:
        return {"tenu": None, "rejete_au_dessus": min(r) if r else None, "borne_basse": False}
    tenu = max(v)
    dessus = [x for x in r if x > tenu]
    dessous = [x for x in r if x < tenu]
    return {"tenu": tenu, "rejete_au_dessus": min(dessus) if dessus else None, "borne_basse": not dessus,
            "non_monotone": bool(dessous), "rejets_sous_le_tenu": dessous}


def suivant(essais: list[tuple[int, str]], depart: int, pas: float = PAS, precision: float = PRECISION,
            max_essais: int = MAX_ESSAIS, plafond: int | None = None, criblage: bool = False) -> int | None:
    """Le prochain débit (clients/min).
    - un essai ambigu (chauffe insuffisante, observation interrompue) : rejoué une fois (plus long) ; deux fois ambigu au
      même débit : la configuration s'arrête (indécise à ce débit) ;
    - criblage (une configuration nouvelle, départ au débit de la base) : saturée dès le premier essai, elle s'arrête là ;
    - montée × pas tant que ça tient ; sans aucun tenu, ÷ pas ;
    - un saturé à moins de 15 % au-dessus du tenu se rejoue une fois (la borne répétée) avant la bissection ;
    - bissection géométrique entre le tenu et le saturé jusqu'à `precision` (une résolution de recherche, pas une précision
      statistique)."""
    if len(essais) >= max_essais:
        return None
    joues: dict[int, list[str]] = {}
    for d, e in essais:
        joues.setdefault(d, []).append(_classe(e))
    if any(es[-1] == PLANTAGE for es in joues.values()):
        return None   # un plantage arrête la configuration (le débit n'a plus de sens)
    for d, es in joues.items():
        if es[-1] in AMBIGUS:
            return None if len(es) >= 2 and es[-2] in AMBIGUS else d
    if not essais:
        return depart
    if criblage and len(essais) == 1 and joues.get(depart, [None])[-1] == SATURE:
        return None
    h = plus_haut_tenu([(d, es[-1]) for d, es in joues.items()])
    if h["tenu"] is None:
        nxt = int(round(h["rejete_au_dessus"] / pas))
        return nxt if nxt >= DEBIT_MIN and nxt not in joues else None
    if h["rejete_au_dessus"] is None:
        nxt = int(round(h["tenu"] * pas))
        if plafond and nxt > plafond:
            return None
        return nxt if nxt not in joues else None
    lo, hi = h["tenu"], h["rejete_au_dessus"]
    if hi / lo - 1 <= BORNE_PROCHE and len(joues[hi]) == 1:
        return hi
    if hi / lo - 1 <= precision:
        return None
    mid = int(round(math.sqrt(lo * hi)))
    return mid if mid not in joues and lo < mid < hi else None


def suivant_decisif(essais: list[tuple[int, str]], depart: int, palier_dessus: bool = False) -> int | None:
    """(essai LFM2 à 3 ou 4 instances, 21/11 ; grille « decisif: true ») UNE question à un débit : le départ, rejoué une fois
    s'il est ambigu (chauffe insuffisante, observation interrompue, bridage), puis rien : un tenu, un saturé ou un plantage
    au départ répond (ni montée, ni descente, ni borne répétée). Deux ambigus : la configuration s'arrête, indécise."""
    if not essais:
        return depart
    if not palier_dessus:
        cl = [_classe(e) for _, e in essais]
        return depart if len(cl) == 1 and cl[0] in AMBIGUS else None
    # (location 1 du 22/11, grille « palier_dessus: true ») le départ tenu : UN palier au-dessus (× PAS), rejoué une fois
    # s'il est ambigu, puis rien ; le départ saturé, planté ou deux fois ambigu : rien
    par: dict[int, list[str]] = {}
    for d, e in essais:
        par.setdefault(d, []).append(_classe(e))
    c0 = par.get(depart, [])
    if c0 and c0[-1] in AMBIGUS:
        return depart if len(c0) == 1 else None
    if not c0 or c0[-1] != TENU:
        return None
    haut = int(round(depart * PAS))
    c1 = par.get(haut, [])
    if not c1:
        return haut
    return haut if len(c1) == 1 and c1[0] in AMBIGUS else None


def si_echoue_decide(essais: list[dict], nom: str) -> tuple[bool, str]:
    """(essai LFM2, grille « si_echoue: <configuration> ») la configuration conditionnelle n'est jouée que si la configuration
    nommée, close, n'a PAS passé le critère de la porte 0 (charge.x30.verdict_porte0 : tenu ≥ 963/min) : la réponse
    est déjà donnée sinon. Aucun essai de la nommée (refusée au service) : jouée (la question reste ouverte)."""
    v = verdict_porte0(essais) or {}
    lignes = [c for c in v.get("candidats") or [] if c["config"] == nom]
    if lignes and lignes[0]["verdict"] == "passe":
        return False, (f"si_echoue {nom} : {nom} passe (tenu {lignes[0]['tenu_par_min']}/min ≥ {v['seuil_par_min']}) : "
                       "la réponse est donnée")
    return True, ""


def gain(tenu: int | None, base: int | None) -> float | None:
    return round(tenu / base - 1, 4) if tenu and base else None


# ------------------------------------------------------------------------------------------- base confirmée et meilleur provisoire
# (P0-5) : un essai tenu au-dessus de la base n'est qu'un MEILLEUR PROVISOIRE ; la BASE CONFIRMÉE n'est remplacée qu'après
# un A/B/A/B apparié (base, candidat, base, candidat), au débit du candidat, les deux passages de chaque paire à la même
# graine, chaque service relancé (cache froid, même chauffe adaptative). Seuls les candidats prometteurs y passent : au
# moins +5 % sur la base confirmée. La première configuration jouée (le témoin) est la référence initiale.
MARGE_PROMETTEUR = float(os.environ.get("X30_MARGE_PROMETTEUR", "0.05"))


def meilleur_provisoire(prov: dict | None, essai: dict) -> tuple[dict | None, bool]:
    if _classe(essai.get("etat", "")) != TENU:
        return prov, False
    if prov is None or essai["debit"] > prov["debit"]:
        return {"config": essai["config"], "debit": essai["debit"], "essai": essai.get("id"), "grille": essai.get("grille"),
                "nature": "provisoire"}, True
    return prov, False


def mise_a_jour_base(base: dict | None, essai: dict) -> tuple[dict | None, bool]:
    """Compatibilité (ancien nom) : le meilleur provisoire."""
    return meilleur_provisoire(base, essai)


def essais_de(essais: list[dict], nom: str, ident: str | None, mode: str | None = None) -> list[dict]:
    """(quatrième relecture de Sol) les essais de recherche d'UNE identité complète (jamais mélangés par nom) ; les
    passages A/B/A/B exclus."""
    return [l for l in essais if l.get("type") == "essai" and l.get("config") == nom and ident and l.get("identite") == ident
            and (mode is None or l.get("mode", "moteur") == mode) and not est_abab(l) and not est_temoin(l)]


def reference_initiale(essais: list[dict], nom: str, ident: str | None, tenu: int | None) -> dict | None:
    """La référence initiale : seulement depuis des passages TENUS de CETTE identité au débit annoncé ; sinon rien."""
    passages = [l["id"] for l in essais_de(essais, nom, ident) if l["debit"] == tenu and _classe(l["etat"]) == TENU]
    if not tenu or not passages:
        return None
    return {"config": nom, "debit": tenu, "nature": "référence initiale", "identite": ident, "passages": passages}


def confirmation_valide(dec: dict, ident: str | None) -> bool:
    """Un A/B/A/B « confirmé » ne vaut que si ses deux passages B sont là, tenus, et de l'identité du candidat."""
    b = [p for p in (dec.get("passages") or []) if len(p) >= 4 and p[0] == "B"]
    return (dec.get("verdict") == "confirme" and bool(ident) and len(b) == 2
            and all(_classe(p[1]) == TENU and p[2] and p[3] == ident for p in b))


def prometteur(tenu: int | None, base: dict | None) -> bool:
    return bool(tenu and base and tenu >= base["debit"] * (1 + MARGE_PROMETTEUR))


ORDRE_CONFIRMATION = ("A", "B", "B", "A")   # (protocole v10, § 2 point 1 ; relecture de Sol du 19/11, P0) A/B puis B/A


def decision_abab(passages: list[tuple[str, str]]) -> dict:
    """passages : [(« A » ou « B », classe)] au même débit, dans l'ordre A, B, B, A (protocole v10 : A/B puis B/A, chaque
    paire au même trafic ; A/B/A/B favorisait toujours la même position) ; l'ancien ordre A, B, A, B reste lu (résultats
    d'avant le 19/11). Confirmé si les deux B tiennent et qu'au moins un A ne tient pas (le candidat tient un débit que la
    base ne tient pas) ; « égalité » si les quatre tiennent (la base est gardée) ; « infirmé » si un B ne tient pas ;
    « indécis » si un passage est ambigu (bridage thermique compris)."""
    cl = [(x, _classe(e)) for x, e in passages]
    if len(cl) < 4 or tuple(x for x, _ in cl) not in (ORDRE_CONFIRMATION, ("A", "B", "A", "B")):
        return {"verdict": "indecis", "raison": "il faut A, B, B, A"}
    if any(e in AMBIGUS for _, e in cl):
        return {"verdict": "indecis", "raison": "un passage ambigu"}
    a = [e for x, e in cl if x == "A"]
    b = [e for x, e in cl if x == "B"]
    if any(e != TENU for e in b):
        return {"verdict": "infirme", "raison": "le candidat ne tient pas à chaque passage"}
    if all(e == TENU for e in a):
        return {"verdict": "egalite", "raison": "la base tient aussi ce débit : rien n'est prouvé, la base reste"}
    return {"verdict": "confirme", "raison": "le candidat tient deux fois, la base échoue au moins une fois"}


# ------------------------------------------------------------------------------------------- qualité au calme
def cout_robots(dossiers: list[str]) -> dict:
    """Le coût des robots relevé dans NOS journaux (lignes type « robot », champ cout_usd), par journal et en tout."""
    par, total = {}, 0.0
    for d in dossiers:
        for j in glob.glob(os.path.join(d, "**", "journal.jsonl"), recursive=True):
            s = 0.0
            for brut in open(j, errors="replace"):
                if '"robot"' not in brut:
                    continue
                try:
                    l = json.loads(brut)
                except ValueError:
                    continue
                if l.get("type") == "robot" and l.get("cout_usd") is not None:
                    s += float(l["cout_usd"])
            par[j] = round(s, 6)
            total += s
    plaf = float(os.environ.get("ROBOTS_PLAFOND_USD", ROBOTS_PLAFOND_USD))   # (debug-mps : 0, aucun robot)
    return {"total_usd": round(total, 6), "par_journal": par, "plafond_usd": plaf,
            "reste_usd": round(plaf - total, 6)}


PERTE_SCENARIO_MAX_POINTS = 10.0   # une perte appariée de plus de 10 points sur un scénario rend la qualité indécise
IC_BAS_MIN_POINTS = -6.0           # la borne basse de l'intervalle à 95 % de l'écart apparié : au-dessous, « indécis »


PLANCHER_ABSOLU = 0.85   # (deuxième relecture de Sol, P0-3) écrit AVANT : réussite au calme ≥ 85 % sur le développement
FINIES_MIN = 0.95        # un calme où moins de 95 % des passages finissent (robots ou serveur en panne) est invalide


def _calme_brut(d: str) -> dict:
    """Les passages d'un calme (journal.jsonl) : réussite et fin de chaque passage (tâche#graine|scénario)."""
    out = {}
    j = os.path.join(d, "journal.jsonl")
    for l in lire_jsonl(j):
        if l.get("type") == "conversation":
            k = f"{l.get('conv') or str(l.get('tache')) + '#n' + str(l.get('numero'))}|{l.get('scenario')}"
            out[k] = {"reussie": bool(l.get("reussie")) and l.get("resultat") == "finie", "finie": l.get("resultat") == "finie"}
    return out


# ------------------------------------------------------------------------------------------- l'identité complète (v10)
# (protocole v10, § 2 point 5 ; relecture de Sol du 19/11, P0) l'identité d'un service se calcule sur le CONTENU (SHA-256)
# de ce qui est servi : poids, adaptateur, assistant MTP, tokenizer, gabarit, trafic enregistré, code (commit,
# modifications locales, arbre réel), dépendances du venv de vLLM et pilote. Avant le 19/11, seuls les noms et les tailles
# des poids comptaient : deux fichiers différents de même taille partageaient l'identité. Les poids font ≈ 50 Go : le
# SHA-256 de chaque fichier est gardé en cache (chemin réel, taille, date à la nanoseconde) ; un fichier inchangé n'est
# relu qu'une fois par machine.
IGNORES_DOSSIER = {"__pycache__", ".git", ".cache", ".ipynb_checkpoints"}
TOKENIZER = re.compile(r"^(tokenizer.*|special_tokens_map\.json|chat_template.*|processor_config\.json|preprocessor_config\.json|generation_config\.json)$")
DEPENDANCES_CLES = ("vllm", "sglang", "sglang-kernel", "torch", "transformers", "triton", "flashinfer-python", "flashinfer-cubin", "xformers",
                    "compressed-tensors", "safetensors", "tokenizers", "nvidia-cublas-cu12", "nvidia-nccl-cu12", "cuda-python")
_DEPENDANCES = ("import importlib.metadata as m, json, sys\n"
                "print(json.dumps(sorted({(d.metadata['Name'] or '?').lower() + '==' + d.version for d in m.distributions()}), "
                "ensure_ascii=False))")


class CacheEmpreintes:
    """Le cache des SHA-256 par fichier : {chemin réel : {« sig » : [taille, date en ns], « sha »}} dans un fichier JSON,
    réécrit par renommage atomique ; illisible, il repart vide (un calcul de plus, jamais une fausse empreinte)."""

    def __init__(self, chemin: str | None):
        self.chemin, self.d, self.lus, self.calcules = chemin, {}, 0, 0
        if chemin and os.path.exists(chemin):
            try:
                self.d = json.load(open(chemin))
            except (OSError, ValueError):
                self.d = {}

    def sha(self, f: str) -> str:
        st = os.stat(f)
        cle, sig = os.path.realpath(f), [st.st_size, st.st_mtime_ns]
        e = self.d.get(cle)
        if isinstance(e, dict) and e.get("sig") == sig and e.get("sha"):
            self.lus += 1
            return e["sha"]
        h = hashlib.sha256()
        with open(f, "rb") as x:
            for bloc in iter(lambda: x.read(8 << 20), b""):
                h.update(bloc)
        self.d[cle] = {"sig": sig, "sha": h.hexdigest()}
        self.calcules += 1
        return self.d[cle]["sha"]

    def ecrire(self) -> None:
        if not self.chemin:
            return
        try:
            with open(self.chemin + ".tmp", "w") as f:
                json.dump(self.d, f)
            os.replace(self.chemin + ".tmp", self.chemin)
        except OSError:
            pass


def empreinte_dossier(dossier: str, cache: CacheEmpreintes | None = None, garder=None) -> dict:
    """Le SHA-256 d'un dossier : chaque fichier (liens suivis, comme le cache de Hugging Face), par chemin relatif trié ;
    garder(chemin relatif) filtre les fichiers. Absent : {« etat » : « absent »}."""
    if not dossier or not os.path.isdir(dossier):
        return {"etat": "absent", "chemin": dossier or None}
    cache = cache or CacheEmpreintes(None)
    h, n, octets = hashlib.sha256(), 0, 0
    fichiers = []
    for racine, dirs, fs in os.walk(dossier, followlinks=True):
        dirs[:] = sorted(x for x in dirs if x not in IGNORES_DOSSIER)
        for f in fs:
            if f.endswith((".pyc", ".lock", ".incomplete")):
                continue
            r = os.path.relpath(os.path.join(racine, f), dossier)
            if garder is None or garder(r):
                fichiers.append(r)
    for r in sorted(fichiers):
        c = os.path.join(dossier, r)
        if not os.path.isfile(c):
            continue
        h.update(f"{r}\0{cache.sha(c)}\n".encode())
        n += 1
        octets += os.path.getsize(c)
    return {"etat": "present", "chemin": dossier, "sha": h.hexdigest(), "fichiers": n, "octets": octets}


def empreinte_modele(dossier: str, cache: CacheEmpreintes | None = None) -> str:
    """L'empreinte du CONTENU du modèle servi (tous ses fichiers : poids, config, tokenizer ; SHA-256, 16 caractères) ;
    vide si le dossier n'existe pas."""
    e = empreinte_dossier(dossier, cache)
    return e["sha"][:16] if e.get("sha") else ""


def _sortie(cmd: list, timeout: float = 60) -> tuple[int, str]:
    import subprocess
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, repr(e)[:200]


def empreinte_code(depot: str, commit: str = "", cache: CacheEmpreintes | None = None) -> dict:
    """Le code qui tourne : le commit annoncé, les modifications locales (« git diff HEAD », s'il y a un dépôt ; sur la
    machine, le code arrive par « git archive » : pas de dépôt, le diff est « sans objet ») et l'arbre RÉEL (SHA-256 du
    contenu de charge/, pod/ et mcp_banque/ : une retouche sur la machine change l'identité, même sans dépôt)."""
    out = {"commit": commit or None}
    if os.path.exists(os.path.join(depot, ".git")):
        code, diff = _sortie(["git", "-C", depot, "diff", "HEAD", "--no-color", "--", "charge", "pod", "mcp_banque"])
        out["diff"] = {"sha": hashlib.sha256(diff.encode()).hexdigest(), "vide": diff == ""} if code == 0 else {"etat": "indisponible"}
    else:
        out["diff"] = {"etat": "sans objet (pas de dépôt : le code est celui du commit, envoyé par git archive)"}
    h = hashlib.sha256()
    for sous in ("charge", "pod", "mcp_banque"):
        e = empreinte_dossier(os.path.join(depot, sous), cache)
        h.update(f"{sous}:{e.get('sha', 'absent')}\n".encode())
    out["arbre_sha"] = h.hexdigest()
    return out


def empreinte_dependances(python: str) -> dict:
    """Les versions de toutes les distributions du venv de vLLM (importlib.metadata), leur SHA-256, et les clés lisibles."""
    if not python or not os.path.exists(python):
        return {"etat": "indisponible", "raison": f"pas d'interpréteur {python or '?'}"}
    code, txt = _sortie([python, "-I", "-c", _DEPENDANCES], timeout=120)
    try:
        liste = json.loads(txt) if code == 0 else None
    except ValueError:
        liste = None
    if not isinstance(liste, list):
        return {"etat": "indisponible", "raison": f"code {code}"}
    cles = {x.split("==")[0]: x.split("==", 1)[1] for x in liste if x.split("==")[0] in DEPENDANCES_CLES}
    return {"etat": "present", "sha": hashlib.sha256("\n".join(liste).encode()).hexdigest(), "n": len(liste), "cles": cles}


def empreinte_pilote(smi: str) -> dict:
    """Le pilote et CUDA lus dans « nvidia-smi -q » (Driver Version, CUDA Version, VBIOS, produit)."""
    code, txt = _sortie([smi or "nvidia-smi", "-q"], timeout=60)
    if code != 0:
        return {"etat": "indisponible"}
    d = {}
    for l in txt.splitlines():
        if " : " in l:
            k, v = (x.strip() for x in l.split(" : ", 1))
            if k in ("Driver Version", "CUDA Version", "VBIOS Version", "Product Name") and k not in d:
                d[k] = v
    if not d.get("Driver Version"):
        return {"etat": "indisponible"}
    return {"etat": "present", "pilote": d.get("Driver Version"), "cuda": d.get("CUDA Version"), "vbios": d.get("VBIOS Version"),
            "produit": d.get("Product Name")}


def _sha_composant(c) -> str:
    if isinstance(c, dict):
        if c.get("sha"):
            return c["sha"]
        if c.get("etat") in ("absent", "indisponible"):
            return c["etat"]
        return hashlib.sha256(json.dumps({k: v for k, v in c.items() if k not in ("chemin", "octets", "fichiers", "raison")},
                                         sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return str(c)


def identite_complete(modele: str, commit: str = "", adaptateur: str | None = None, mtp: str | None = None,
                      gabarit: str | None = None, trafic: list | None = None, depot: str | None = None,
                      python_vllm: str | None = None, smi: str | None = None, cache_fichier: str | None = None) -> dict:
    """Les composants de l'identité d'un service et leur empreinte commune (16 caractères). Les chemins par défaut sont
    ceux de la machine ($W, $HF_HOME, le dépôt) : servir.sh et qualite_calme.sh calculent donc la MÊME identité."""
    W = os.environ.get("W", "/workspace")
    hf = os.environ.get("HF_HOME", os.path.join(W, "hf"))
    depot = depot or os.environ.get("DEPOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cache = CacheEmpreintes(cache_fichier if cache_fichier is not None else os.environ.get("X30_CACHE_EMPREINTES", os.path.join(W, "empreintes-cache.json")))
    # (porte 0) un candidat : son gabarit (X30_GABARIT, le chat_template.jinja de son dépôt) et son rejeu converti
    # (X30_REJEU_DOSSIER) ; servir.sh les pose, sinon ceux du 26B
    gabarit = gabarit or os.environ.get("X30_GABARIT") or os.path.join(depot, "pod", "tool_chat_template_gemma4_outils_figes.jinja")
    rd = os.environ.get("X30_REJEU_DOSSIER") or os.path.join(W, "rejeu")
    trafic = trafic if trafic is not None else [os.path.join(rd, "conversations.jsonl"), os.path.join(rd, "journal-enregistrement.jsonl")]
    mtp = mtp if mtp is not None else os.path.join(hf, "hub", "models--" + MTP_DEPOT.replace("/", "--"), "snapshots", MTP_REVISION)
    c = {"poids": empreinte_dossier(modele, cache),
         "tokenizer": empreinte_dossier(modele, cache, garder=lambda r: bool(TOKENIZER.match(os.path.basename(r)))),
         "adaptateur": empreinte_dossier(adaptateur if adaptateur is not None else os.path.join(W, "adaptateur26"), cache),
         "assistant_mtp": empreinte_dossier(mtp, cache),
         "gabarit": {"etat": "present", "chemin": gabarit, "sha": cache.sha(gabarit)} if os.path.isfile(gabarit) else {"etat": "absent", "chemin": gabarit},
         "trafic": {os.path.basename(f): (cache.sha(f) if os.path.isfile(f) else "absent") for f in trafic},
         "code": empreinte_code(depot, commit, cache),
         # (atelier SGLang) le venv du moteur servi : X30_PYTHON_MOTEUR (servir.sh le pose pour SGLang), sinon celui de vLLM
         "dependances": empreinte_dependances(python_vllm if python_vllm is not None else
                                              (os.environ.get("X30_PYTHON_MOTEUR") or os.path.join(W, "venv", "bin", "python"))),
         "pilote": empreinte_pilote(smi or os.environ.get("SMI_Q") or "nvidia-smi")}
    cache.ecrire()
    composants = {k: _sha_composant(v) for k, v in c.items()}
    return {"empreinte": hashlib.sha256(json.dumps(composants, sort_keys=True).encode()).hexdigest()[:16], "composants": composants,
            "detail": c, "cache": {"relus": cache.lus, "calcules": cache.calcules, "fichier": cache.chemin}}


def identite(empreinte_config: str, modele: str, modele_empreinte: str, commit: str) -> str:
    """(relectures de Sol du 18/11, P0-4 et P0-2) l'IDENTITÉ COMPLÈTE d'un service : la configuration (quantification,
    MTP, instances, MPS, lots…), le modèle servi (chemin et empreinte), le commit du code. Chaque essai, chaque
    confirmation et chaque rapport de qualité la portent ; un candidat n'est validé que par la qualité de SA MÊME identité.
    Le code changé en séance : une nouvelle identité, qui repart sans qualité ni confirmation."""
    return hashlib.sha256(f"{empreinte_config}|{modele}|{modele_empreinte}|{commit}".encode()).hexdigest()[:16]


def cle_qualite(empreinte_config: str, modele: str, commit: str, modele_empreinte: str = "") -> str:
    return identite(empreinte_config, modele, modele_empreinte, commit)


def qualite(calme_cand: str, calme_ref: str, attendus: int = N_QUALITE) -> dict:
    """Un candidat contre la référence FP8 (la finale v9), joués au calme sur la même machine, mêmes passages
    (développement, graine 2026), APPARIÉS passage par passage. Règles écrites AVANT (relectures de Sol du 18/11) :
    - « invalide » : couverture incomplète (pas exactement `attendus` passages identiques des deux côtés), moins de 95 %
      des passages finis d'un côté (robots ou serveur en panne), aucune réussite d'un côté, ou la référence elle-même sous
      le plancher absolu ; jamais « tenue » ;
    - « tenue » : réussite du candidat ≥ celle de la référence − 3 points ET ≥ 85 % (plancher absolu du développement),
      aucun scénario sous −10 points appariés, borne basse de l'intervalle à 95 % de l'écart ≥ −6 points ;
    - « perdue » : réussite du candidat sous 85 %, ou écart < −3 points avec un intervalle entièrement négatif ;
    - « indécis » sinon (360 passages éliminent un candidat franchement mauvais ; ils ne prouvent pas une perte ≤ 3)."""
    a, b = _calme_brut(calme_ref), _calme_brut(calme_cand)
    regle = (f"invalide si couverture incomplète ({attendus}), < {FINIES_MIN:.0%} finis, aucune réussite ou référence sous "
             f"{PLANCHER_ABSOLU:.0%} ; tenue : ≥ référence − {PERTE_QUALITE_MAX_POINTS:g} pts ET ≥ {PLANCHER_ABSOLU:.0%}, "
             f"aucun scénario sous −{PERTE_SCENARIO_MAX_POINTS:g}, IC95 bas ≥ {IC_BAS_MIN_POINTS:g} ; perdue : < {PLANCHER_ABSOLU:.0%} "
             f"ou écart < −{PERTE_QUALITE_MAX_POINTS:g} avec IC95 négatif ; sinon indécis")
    note = "qualité au calme avec robots, développement seulement ; le rejeu ne valide jamais la qualité"
    communs = sorted(set(a) & set(b))
    n = len(communs)
    complet = len(a) == len(b) == attendus and set(a) == set(b)
    ta = sum(x["reussie"] for x in a.values()) / len(a) if a else 0.0
    tb = sum(x["reussie"] for x in b.values()) / len(b) if b else 0.0
    fa = sum(x["finie"] for x in a.values()) / len(a) if a else 0.0
    fb = sum(x["finie"] for x in b.values()) / len(b) if b else 0.0
    raisons = []
    if not complet:
        raisons.append(f"couverture incomplète ({len(a)} et {len(b)} passages, {n} communs, {attendus} attendus)")
    if fa < FINIES_MIN or fb < FINIES_MIN:
        raisons.append(f"passages finis : référence {fa:.0%}, candidat {fb:.0%} (< {FINIES_MIN:.0%} : robots ou serveur en panne)")
    if not any(x["reussie"] for x in a.values()) or not any(x["reussie"] for x in b.values()):
        raisons.append("aucune réussite d'un côté (calme invalide)")
    if a and ta < PLANCHER_ABSOLU:
        raisons.append(f"la référence elle-même sous le plancher ({ta:.1%} < {PLANCHER_ABSOLU:.0%})")
    base = {"reference": f"{sum(x['reussie'] for x in a.values())}/{len(a)}", "candidat": f"{sum(x['reussie'] for x in b.values())}/{len(b)}",
            "taux_reference": round(ta, 4), "taux_candidat": round(tb, 4), "passages_communs": n, "couverture_complete": complet,
            "regle": regle, "note": note}
    if raisons:
        return {**base, "verdict": "invalide", "tenue": False, "raisons": raisons}
    gagnes = sum(1 for k in communs if b[k]["reussie"] and not a[k]["reussie"])
    perdus = sum(1 for k in communs if a[k]["reussie"] and not b[k]["reussie"])
    ecart = round(100 * (gagnes - perdus) / n, 2)
    se = math.sqrt(max(0.0, (gagnes + perdus) - (gagnes - perdus) ** 2 / n)) / n * 100
    ic = [round(ecart - 1.96 * se, 2), round(ecart + 1.96 * se, 2)]
    par_sc = {}
    for k in communs:
        sc = k.split("|", 1)[1] if "|" in k else "?"
        x = par_sc.setdefault(sc, [0, 0, 0])
        x[0] += 1; x[1] += b[k]["reussie"] and not a[k]["reussie"]; x[2] += a[k]["reussie"] and not b[k]["reussie"]
    sc_pts = {s: round(100 * (g - l) / t, 1) for s, (t, g, l) in par_sc.items()}
    pires = {s: v for s, v in sc_pts.items() if v < -PERTE_SCENARIO_MAX_POINTS}
    if tb < PLANCHER_ABSOLU or (ecart < -PERTE_QUALITE_MAX_POINTS and ic[1] < 0):
        verdict = "perdue"
    elif ecart >= -PERTE_QUALITE_MAX_POINTS and not pires and ic[0] >= IC_BAS_MIN_POINTS:
        verdict = "tenue"
    else:
        verdict = "indecis"
    raisons = [f"scénario {s} : {v} points" for s, v in pires.items()] + \
              ([f"intervalle à 95 % {ic}"] if ic[0] < IC_BAS_MIN_POINTS and verdict == "indecis" else []) + \
              ([f"sous le plancher absolu ({tb:.1%})"] if tb < PLANCHER_ABSOLU else [])
    return {**base, "ecart_points": ecart, "ic95_points": ic, "gagnes": gagnes, "perdus": perdus, "par_scenario_points": sc_pts,
            "verdict": verdict, "tenue": verdict == "tenue", "raisons": raisons}


# ------------------------------------------------------------------------------------------- nsys (constat du diagnostic du 18/11)
# Les deux captures de la clôture (Vast 61151711 : 1,6 et 1,7 million de noyaux) ont été jugées « inexploitables : les
# captures ne se recouvrent pas dans le temps », avec part_occupee_par_moteur [0, 0] : pas un seul noyau dans la fenêtre de
# sa propre capture. C'est l'ANALYSE (charge/cloture.py, nsys_sqlite) : les bornes de ANALYSIS_DETAILS (startTime,
# stopTime) n'y sont pas sur la base de temps des noyaux. Sous « nsys launch --session-new » puis « nsys start/stop », les
# noyaux sont horodatés depuis le début de la SESSION (le lancement de l'instance, des minutes plus tôt), quand les bornes
# de la collecte le sont depuis le début de la collecte : la fenêtre [t0 + startTime, t0 + stopTime] tombe avant tous les
# noyaux, et deux instances lancées à des heures différentes ont des fenêtres disjointes. (Le schéma exact de l'export de
# l'image n'est pas relu ici : aucun export SQLite n'est sur le Mac, ils sont effacés après l'analyse ; la règle ci-dessous
# ne dépend pas de l'hypothèse : elle VÉRIFIE où sont les noyaux.)
# Correction : les bornes de la collecte servent seulement si elles contiennent les noyaux (≥ 90 %) ; sinon la fenêtre de
# chaque trace est l'étendue de SES noyaux, sur la même base que l'heure UTC de début de session (utcEpochNs) ; le
# recoupement entre moteurs se fait sur l'intersection de ces fenêtres ; sans intersection, chaque trace reste exploitable
# seule (occupation, noyaux), et seul le recoupement est déclaré impossible. Un profil ne conditionne JAMAIS un essai.

def nsys_traces(chemins: list[str]) -> dict:
    import sqlite3
    from charge.cloture import _balayage, _union
    traces = []
    for c in chemins:
        t = {"fichier": os.path.basename(c)}
        try:
            db = sqlite3.connect(c)
            ker = db.execute("SELECT start, end FROM CUPTI_ACTIVITY_KIND_KERNEL").fetchall()
        except sqlite3.Error as e:
            traces.append({**t, "erreur": repr(e)[:120], "noyaux": 0}); continue
        def un(q):
            try:
                return db.execute(q).fetchone()
            except (sqlite3.Error, TypeError):
                return None
        t0 = (un("SELECT utcEpochNs FROM TARGET_INFO_SESSION_START_TIME") or [None])[0]
        ab = un("SELECT startTime, stopTime FROM ANALYSIS_DETAILS") or (None, None)
        db.close()
        if not ker:
            traces.append({**t, "noyaux": 0}); continue
        kmin, kmax = min(x for x, _ in ker), max(y for _, y in ker)
        a, b = ab
        dans = sum(1 for x, y in ker if a is not None and b is not None and a <= x and y <= b) / len(ker)
        if a is not None and b is not None and dans >= 0.9:
            w, base = (a, b), "bornes de la collecte (ANALYSIS_DETAILS)"
        else:
            w, base = (kmin, kmax), (f"étendue des noyaux : les bornes de la collecte ({a}, {b}) n'en contiennent que "
                                     f"{round(100 * dans, 1)} % (autre base de temps)")
        occ = _balayage([ker], w[0], w[1])
        traces.append({**t, "noyaux": len(ker), "fenetre_relative": w, "base_de_la_fenetre": base, "t0_utc_ns": t0,
                       "part_occupee": occ["part_occupee"], "duree_s": round((w[1] - w[0]) / 1e9, 3),
                       "_iv": [(x + (t0 or 0), y + (t0 or 0)) for x, y in ker], "_w": (w[0] + (t0 or 0), w[1] + (t0 or 0))})
    ok = [t for t in traces if t.get("noyaux")]
    out = {"traces": [{k: v for k, v in t.items() if not k.startswith("_")} for t in traces],
           "exploitable_par_trace": bool(ok) and len(ok) == len(traces)}
    if len(ok) >= 2 and all(t.get("t0_utc_ns") for t in ok):
        w0, w1 = max(t["_w"][0] for t in ok), min(t["_w"][1] for t in ok)
        if w1 > w0:
            out.update(horloge_commune=True, fenetre_commune_s=round((w1 - w0) / 1e9, 3), **_balayage([t["_iv"] for t in ok], w0, w1))
            _, trous = _union([x for t in ok for x in t["_iv"]], w0, w1)
            out["trous_sup_100us"] = sum(1 for x in trous if x > 1e5)
        else:
            out.update(horloge_commune=False, recoupement="impossible : les fenêtres des traces, sur l'heure UTC de début de "
                                                          "session, ne se recouvrent pas (chaque trace reste exploitable seule)")
    else:
        out.update(horloge_commune=False, recoupement="impossible : une trace ou son heure de début manque")
    return out


# ------------------------------------------------------------------------------------------- le vidage du cache (v10)
# (protocole v10, § 2 point 3 ; Sol, 19/11) entre deux essais d'un même service : drainage (aucune requête en cours ni en
# attente sur chaque moteur), puis POST /reset_prefix_cache?reset_external=true sur CHAQUE moteur (vLLM 0.32,
# entrypoints/serve/dev/cache/api_router.py, seulement sous VLLM_SERVER_DEV_MODE=1 : servir.sh le pose ; les instances
# n'écoutent que 127.0.0.1) ; vLLM rend {"success": false} tant que des blocs sont tenus (requêtes, transferts vers
# l'hôte) : on réessaie ; le succès est exigé de chaque moteur. Puis la même chauffe (celle du générateur).
def _metrique_somme(texte: str, nom: str) -> float | None:
    v = None
    for l in texte.splitlines():
        if l.startswith(nom) and (len(l) == len(nom) or l[len(nom)] in " {") and " " in l:
            try:
                v = (v or 0.0) + float(l.rsplit(" ", 1)[1])
            except ValueError:
                pass
    return v


# (relecture de Sol de l'atelier ×N, 19/11, P0) le contrôle du texte sur CHAQUE instance, pas une seule question au routeur :
# plusieurs réponses connues (dont un contexte long, là où un cache FP8 mal échelonné se trahit), température 0, d'abord une
# à une, puis toutes en même temps sur toutes les instances (sous concurrence)
_FILLER = " ".join(f"Le dossier {i} concerne un client de l'agence {i % 17} et ne contient rien de particulier." for i in range(90))
# (relecture de Sol de l'atelier SGLang et 4 bits, P0) des réponses EXACTES : une recherche du nombre dans la réponse
# laissait passer « 5 42 6 du charabia » (ok, 9/12) ; maintenant (charge.x30.reponse_juste) un calcul est juste si la
# réponse ne contient QUE le nombre attendu (un seul nombre, pas d'autre, 40 caractères au plus), et le code du contexte
# long si la réponse, normalisée (lettres et chiffres seuls, minuscules), lui est ÉGALE ; le contexte long est bloquant
CONTROLES_TEXTE = [
    ("addition", "Combien font 2 + 3 ? Réponds par un seul nombre.", "5"),
    ("produit", "Combien font 7 × 6 ? Réponds par un seul nombre.", "42"),
    ("soustraction", "Combien font 10 - 4 ? Réponds par un seul nombre.", "6"),
    ("long", _FILLER[: len(_FILLER) // 2] + " Le code secret est ORANGE-47. " + _FILLER[len(_FILLER) // 2:]
     + "\n\nQuel est le code secret cité plus haut ? Réponds seulement par le code.", "ORANGE-47"),
]
REPONSE_COURTE_MAX = 40
# (porte 0) l'opération de chaque question à réponse numérique, que la réponse d'un candidat peut redire avant le résultat
ENONCES = {"addition": "2 + 3", "produit": "7 × 6", "soustraction": "10 - 4"}
_OPS = {"+": r"\+", "×": r"[×x*·]", "-": r"[-−]"}


def _sans_enonce(n: str, enonce: str) -> str:
    """« 2 + 3 = 5 » → « 5 » si l'opération redite est EXACTEMENT celle de la question (mêmes nombres, même opérateur,
    ou × écrit x, * ou ·) ; sinon le texte tel quel."""
    a, op, b = enonce.split()
    m = re.match(r"^\s*" + re.escape(a) + r"\s*" + _OPS[op] + r"\s*" + re.escape(b) + r"\s*=\s*", n)
    return n[m.end():] if m else n


def reponse_juste(attendu: str, texte: str, enonce: str | None = None) -> bool:
    """Un nombre attendu : la réponse NORMALISÉE (mise en forme, espaces, ponctuation finale et une amorce « la réponse
    est », « réponse : », « = » retirées) est ce seul nombre, signe compris, égal à l'attendu : « 5 », « La réponse est
    5. », « **5** » passent ; « -5 », « 5 du charabia », « 5 42 6 », « 15 » non (relecture de Sol, deux fois). Un code : la
    réponse normalisée (lettres et chiffres seuls, minuscules) lui est égale.
    (porte 0, contrôle adapté aux petits candidats) `enonce` (« 2 + 3 ») : la réponse peut aussi REDIRE l'opération de la
    question avant le résultat (« 2 + 3 = 5 », « 7 × 6 = 42 », « 7 x 6 = 42 ») ; rien d'autre n'est accepté en plus : une
    autre opération, un autre résultat ou du texte en plus restent faux."""
    t = (texte or "").strip()
    if t.startswith("ERREUR ") or len(t) > REPONSE_COURTE_MAX:
        return False
    if re.fullmatch(r"[+-]?\d+", attendu):
        n = re.sub(r"[*_`$]", "", t).strip().lower()
        if enonce:
            n = _sans_enonce(n, enonce)
        n = re.sub(r"^(la\s+)?(réponse|resultat|résultat)\s*(est|:)?\s*:?\s*|^=\s*", "", n)
        n = re.sub(r"[\s.!,;]+$", "", n).replace(" ", "")
        return bool(re.fullmatch(r"[+-]?\d+", n)) and int(n) == int(attendu)
    norme = lambda x: re.sub(r"[^0-9a-z]", "", x.lower())   # noqa: E731
    return norme(t) == norme(attendu) and bool(norme(attendu))


def controle_texte(instances: list[str], delai_s: float = 120, souple: bool = False) -> dict:
    """Chaque question de CONTROLES_TEXTE sur chaque instance, une à une puis toutes ensemble ; {« ok », détail}.
    souple (porte 0, les candidats bruts) : une réponse numérique peut redire l'opération de la question (ENONCES)."""
    juste = (lambda n, a, t: reponse_juste(a, t, ENONCES.get(n))) if souple else (lambda n, a, t: reponse_juste(a, t))  # noqa: E731
    import re
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor

    def modele(u):
        return json.load(urllib.request.urlopen(f"{u}/v1/models", timeout=30))["data"][0]["id"]

    def demander(u, m, q):
        corps = json.dumps({"model": m, "temperature": 0, "max_tokens": 64,
                            "messages": [{"role": "user", "content": q}]}).encode()
        req = urllib.request.Request(f"{u}/v1/chat/completions", data=corps, headers={"Content-Type": "application/json"})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=delai_s))
            return (r["choices"][0]["message"].get("content") or "").strip()[:200]
        except Exception as e:   # noqa: BLE001 (une erreur est une réponse fausse, dite)
            return f"ERREUR {type(e).__name__}: {e}"[:200]

    res, ok = [], True
    try:
        modeles = {u: modele(u) for u in instances}
    except Exception as e:   # noqa: BLE001
        return {"ok": False, "raison": f"/v1/models : {e}"[:300], "reponses": []}
    taches = [(u, n, q, attendu) for u in instances for (n, q, attendu) in CONTROLES_TEXTE]
    for u, n, q, attendu in taches:
        t = demander(u, modeles[u], q)
        bon = juste(n, attendu, t)
        ok &= bon
        res.append({"instance": u, "question": n, "phase": "seule", "reponse": t, "attendu": attendu, "juste": bon})
    with ThreadPoolExecutor(max_workers=len(taches) * 2) as ex:
        futs = [(u, n, attendu, ex.submit(demander, u, modeles[u], q)) for _ in range(2) for (u, n, q, attendu) in taches]
        for u, n, attendu, f in futs:
            t = f.result()
            bon = juste(n, attendu, t)
            ok &= bon
            res.append({"instance": u, "question": n, "phase": "concurrence", "reponse": t, "attendu": attendu, "juste": bon})
    # (relecture de Sol de l'atelier SGLang et 4 bits, P0) tout est bloquant, le contexte long compris : une seule réponse
    # inexacte, seule ou sous concurrence, sur une seule instance, et le service est refusé
    longs = [r["juste"] for r in res if r["question"] == "long"]
    ok = all(r["juste"] for r in res)
    return {"ok": ok, "long": "juste partout" if all(longs) else ("faux partout (bloquant)" if not any(longs) else "INCOHÉRENT (bloquant)"),
            "justes": sum(r["juste"] for r in res), "total": len(res), "reponses": res}


def vider_cache_sglang(u: str, drainage_max_s: float = 120, pause_s: float = 1.0, delai_s: float = 30) -> dict:
    """SGLang : POST /flush_cache (http_server.py) ; le planificateur ne vide QUE s'il est au repos, aucune requête en cours
    ni en attente (scheduler.py, flush_cache : sinon HTTP 400, « Cache not flushed because there are pending requests ») :
    le drainage est donc vérifié par le serveur lui-même ; on réessaie jusqu'au succès (HTTP 200) ou drainage_max_s.
    (Le vidage remet aussi à zéro les métriques de SGLang : metrics_reporter.reset_metrics.)"""
    import time
    import urllib.error
    import urllib.request
    r = {"drainage_s": None, "tentatives": 0, "succes": False, "route": "/flush_cache"}
    t0 = time.time()
    while True:
        r["tentatives"] += 1
        try:
            q = urllib.request.Request(u + "/flush_cache", data=b"", method="POST")
            with urllib.request.urlopen(q, timeout=delai_s) as x:
                code, corps = x.status, x.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            code, corps = e.code, (e.read() or b"").decode(errors="replace")
        except OSError as e:
            code, corps = None, repr(e)[:120]
        r["http"], r["reponse"] = code, corps[:200]
        if code == 200:
            r["succes"], r["drainage_s"] = True, round(time.time() - t0, 1)
            return r
        if code in (404, 405):
            r["raison"] = "route /flush_cache absente : ce n'est pas un serveur SGLang"
            return r
        if time.time() - t0 > drainage_max_s:
            r["raison"] = f"pas de vidage en {drainage_max_s:g} s (requêtes en cours ou en attente : HTTP {code})"
            return r
        time.sleep(pause_s)


def vider_cache(instances: list[str], drainage_max_s: float = 120, essais: int = 10, pause_s: float = 2.0,
                delai_s: float = 30, moteur: str = "vllm") -> dict:
    """Drainage puis vidage du cache des préfixes (GPU et hôte) de chaque instance ; {« ok » : tous vidés, par instance :
    drainage (secondes, requêtes restantes), tentatives, réponse}. moteur « sglang » : vider_cache_sglang."""
    import time
    import urllib.error
    import urllib.request
    out, ok = {}, True
    if moteur == "sglang":
        for u in instances:
            out[u] = vider_cache_sglang(u, drainage_max_s, delai_s=delai_s)
            ok = ok and out[u]["succes"]
        return {"ok": ok, "instances": out, "t": round(time.time(), 3), "moteur": "sglang"}
    for u in instances:
        r = {"drainage_s": None, "tentatives": 0, "succes": False}
        t0 = time.time()
        while True:
            try:
                with urllib.request.urlopen(u + "/metrics", timeout=delai_s) as x:
                    m = x.read().decode(errors="replace")
                en_cours = (_metrique_somme(m, "vllm:num_requests_running") or 0) + (_metrique_somme(m, "vllm:num_requests_waiting") or 0)
            except (OSError, ValueError) as e:
                en_cours, r["erreur_metrics"] = None, repr(e)[:120]
            if en_cours == 0:
                r["drainage_s"] = round(time.time() - t0, 1)
                break
            if time.time() - t0 > drainage_max_s:
                r["drainage_s"], r["restantes"] = None, en_cours
                break
            time.sleep(1)
        if r["drainage_s"] is None:
            # (relecture de Sol du 20/11, point 2) drainage expiré : la remise à zéro n'est PAS tentée (des requêtes ou des
            # copies tiennent encore des blocs ; un vidage partiel laisserait un cache dans un état inconnu)
            r["raison"] = f"drainage expiré ({drainage_max_s:.0f} s, {r.get('restantes')} requêtes) : remise à zéro non tentée"
            out[u] = r
            ok = False
            continue
        for k in range(1, essais + 1):
            r["tentatives"] = k
            try:
                q = urllib.request.Request(u + "/reset_prefix_cache?reset_external=true", data=b"", method="POST")
                with urllib.request.urlopen(q, timeout=delai_s) as x:
                    code, corps = x.status, x.read().decode(errors="replace")
            except urllib.error.HTTPError as e:
                code, corps = e.code, ""
            except OSError as e:
                code, corps = None, repr(e)[:120]
            r["http"], r["reponse"] = code, corps[:200]
            try:
                j = json.loads(corps) if corps.strip() else None
            except ValueError:
                j = None
            if code == 200 and isinstance(j, dict) and j.get("success") is True:
                r["succes"] = True
                break
            if code in (404, 405):
                r["raison"] = "route absente : VLLM_SERVER_DEV_MODE=1 manque au lancement de l'instance"
                break
            time.sleep(pause_s)
        out[u] = r
        ok = ok and r["succes"]
    return {"ok": ok, "instances": out, "t": round(time.time(), 3)}


# ------------------------------------------------------------------------------------------- l'état de départ d'un essai
# (atelier ×N du 19/11, § 5 : dans chaque paire de l'A/B/B/A, le second essai a saturé bien plus fort que le premier,
# quelle que soit la configuration, sur des services pourtant relancés ; contamination probable : Sol) avant chaque essai
# mesuré, banc_moteur.py vérifie et écrit dans essai.json (« etat_depart ») : aucun processus de charge d'un essai
# précédent vivant (générateur, robots, autre banc) ; aucune requête en cours ni en file sur chaque instance (/metrics),
# après le vidage du cache (réussi, déjà exigé) ; la mémoire de l'hôte revenue à son niveau (celui du service prêt, et
# celui de la carte libre au premier démarrage de la séance) quand elle est mesurable. Sinon : « observation interrompue ».
MARQUES_CHARGE = ("charge.moteur_multi", "charge.calme", "banc_moteur.py")
HOTE_TOLERANCE_GIO = 4.0      # au-delà, la mémoire de l'hôte n'est pas revenue (le cache de l'hôte de la v9 : 133 Gio par instance)


def memoire_cgroup(racine: str | None = None) -> dict | None:
    """(séance sglang-w4 du 20/11) la mémoire de NOTRE conteneur : sur un hôte partagé (Vast, 1 carte sur 8), /proc/meminfo
    montre l'hôte entier, autres locataires compris (+8 à +18 Gio entre deux repos sans rien de notre côté). Le cgroup
    (v2 : memory.stat ; v1 : memory/memory.stat) donne anon + shmem, sans le cache de fichiers récupérable. None si absent."""
    r = racine or os.environ.get("X30_CGROUP", "/sys/fs/cgroup")
    for stat, anon, shm, lim in ((os.path.join(r, "memory.stat"), "anon", "shmem", os.path.join(r, "memory.max")),
                                 (os.path.join(r, "memory", "memory.stat"), "total_rss", "total_shmem",
                                  os.path.join(r, "memory", "memory.limit_in_bytes"))):
        try:
            v = {}
            for l in open(stat):
                k, _, x = l.partition(" ")
                if x.strip().isdigit():
                    v[k] = int(x)
        except OSError:
            continue
        if anon not in v:
            continue
        limite = None
        try:
            t = open(lim).read().strip()
            limite = int(t) // 1024 if t.isdigit() and int(t) < 1 << 60 else None
        except OSError:
            pass
        return {"utilise_kio": (v[anon] + v.get(shm, 0)) // 1024, "shmem_kio": v.get(shm, 0) // 1024, "limite_kio": limite,
                "fichier": stat}
    return None


def memoire_hote(meminfo: str | None = None) -> dict:
    """La mémoire de l'hôte (/proc/meminfo : MemTotal, MemAvailable, Shmem) ; sur le Mac : « non mesurable », dit. Quand le
    cgroup du conteneur est lisible, « utilise_kio » est le sien (source « cgroup ») : c'est lui que l'état de départ compare ;
    ceux de l'hôte entier restent à côté, pour mémoire (« hote_utilise_kio »)."""
    import time
    f = meminfo or os.environ.get("X30_MEMINFO", "/proc/meminfo")
    v = {}
    try:
        for l in open(f):
            k, _, r = l.partition(":")
            x = r.split()
            if x and x[0].isdigit():
                v[k.strip()] = int(x[0])
    except OSError as e:
        return {"mesurable": False, "raison": f"{f} illisible ({e.__class__.__name__})", "t": round(time.time(), 1)}
    if "MemTotal" not in v or "MemAvailable" not in v:
        return {"mesurable": False, "raison": f"{f} sans MemTotal ni MemAvailable", "t": round(time.time(), 1)}
    out = {"mesurable": True, "total_kio": v["MemTotal"], "disponible_kio": v["MemAvailable"],
           "utilise_kio": v["MemTotal"] - v["MemAvailable"], "shmem_kio": v.get("Shmem"), "source": "hote",
           "t": round(time.time(), 1)}
    c = memoire_cgroup() if meminfo is None or os.environ.get("X30_CGROUP") else None
    if c:
        out.update({"source": "cgroup", "hote_utilise_kio": out["utilise_kio"], "hote_shmem_kio": out["shmem_kio"],
                    "utilise_kio": c["utilise_kio"], "shmem_kio": c["shmem_kio"], "cgroup_limite_kio": c["limite_kio"]})
    return out


def _ps() -> str:
    import subprocess
    try:
        return subprocess.run(["ps", "-A", "-o", "pid=,ppid=,pgid=,args="], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def processus_de_charge(racine: str, moi: int | None = None, sortie_ps: str | None = None) -> list[dict]:
    """Les processus de charge de CETTE séance encore vivants (une marque de MARQUES_CHARGE et la racine de la séance dans
    leur ligne de commande), sauf moi et mes ancêtres. Seulement lus (ps), jamais tués par motif."""
    s = _ps() if sortie_ps is None else sortie_ps
    lignes = {}
    for l in s.splitlines():
        x = l.split(None, 3)
        if len(x) >= 4 and x[0].isdigit() and x[1].isdigit():
            lignes[int(x[0])] = (int(x[1]), int(x[2]) if x[2].isdigit() else None, x[3])
    exclus, p = set(), moi if moi is not None else os.getpid()
    while p and p not in exclus:
        exclus.add(p)
        p = lignes.get(p, (0,))[0]
    return [{"pid": pid, "pgid": g, "commande": a[:200]} for pid, (_, g, a) in sorted(lignes.items())
            if pid not in exclus and racine and racine in a and any(m in a for m in MARQUES_CHARGE)]


def _environ(pid: int) -> str:
    try:
        return open(f"/proc/{pid}/environ", "rb").read().decode(errors="replace")
    except OSError:
        return ""


def membres_de_charge(pgid, jeton: str | None = None, sortie_ps: str | None = None, environ=_environ) -> list[dict]:
    """Les processus du groupe pgid qui sont de la charge : une marque de MARQUES_CHARGE dans la ligne de commande, ou le
    jeton de l'essai dans l'environnement (X30_GENERATEUR_ESSAI : les travailleurs « spawn » du générateur n'ont pas la
    marque ; lu dans /proc sur la machine). Un numéro de groupe noté peut avoir été repris par un autre groupe (une
    instance lancée par setsid) : seuls ceux-là sont arrêtés."""
    s = _ps() if sortie_ps is None else sortie_ps
    out = []
    for l in s.splitlines():
        x = l.split(None, 3)
        if len(x) >= 4 and x[0].isdigit() and x[2] == str(pgid) and (
                any(m in x[3] for m in MARQUES_CHARGE) or (jeton and f"X30_GENERATEUR_ESSAI={jeton}" in environ(int(x[0])))):
            out.append({"pid": int(x[0]), "commande": x[3][:200]})
    return out


def groupe_vivant(pgid) -> bool:
    try:
        os.killpg(int(pgid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def requetes_en_cours(instances: list[str], delai_s: float = 10) -> dict:
    """Par instance : requêtes en cours et en file (/metrics de vLLM), et l'occupation du cache de la carte s'il la dit."""
    import urllib.request
    out = {}
    for u in instances:
        try:
            with urllib.request.urlopen(u + "/metrics", timeout=delai_s) as x:
                m = x.read().decode(errors="replace")
            # (atelier SGLang) les noms de SGLang quand ceux de vLLM manquent (observability/metrics_collector.py)
            un = lambda a, b: (lambda v: v if v is not None else _metrique_somme(m, b))(_metrique_somme(m, a))   # noqa: E731
            out[u] = {"en_cours": un("vllm:num_requests_running", "sglang:num_running_reqs"),
                      "en_file": un("vllm:num_requests_waiting", "sglang:num_queue_reqs"),
                      "cache_carte": un("vllm:kv_cache_usage_perc", "sglang:token_usage")}
        except (OSError, ValueError) as e:
            out[u] = {"erreur": repr(e)[:120]}
    return out


def juger_depart(processus: list[dict], groupe_precedent: dict | None, requetes: dict | None, vidage: dict | None,
                 hote: dict | None, hote_pret: dict | None, hote_repos: dict | None, hote_repos_premier: dict | None,
                 tolerance_gio: float = HOTE_TOLERANCE_GIO) -> dict:
    """L'état de départ d'un essai : propre (« ok ») ou les raisons. hote : maintenant ; hote_pret : au service prêt ;
    hote_repos : la carte libre avant ce service ; hote_repos_premier : la carte libre au premier démarrage de la séance."""
    raisons, notes = [], []
    if processus:
        raisons.append(f"{len(processus)} processus de charge d'un essai précédent vivants : "
                       + ", ".join(f"{p['pid']} ({p['commande'][:60]})" for p in processus[:4]))
    if groupe_precedent and groupe_precedent.get("vivant"):
        raisons.append(f"le générateur de l'essai précédent vit encore (groupe {groupe_precedent.get('pgid')}, {groupe_precedent.get('essai')})")
    if requetes is not None:
        for u, r in requetes.items():
            if r.get("erreur"):
                raisons.append(f"{u} : /metrics illisible ({r['erreur'][:60]})")
            elif (r.get("en_cours") or 0) + (r.get("en_file") or 0) > 0:
                raisons.append(f"{u} : {r.get('en_cours') or 0:g} requêtes en cours et {r.get('en_file') or 0:g} en file avant l'essai")
    if vidage is not None and vidage.get("ok") is not True:
        raisons.append("cache des préfixes non vidé")
    tol = int(tolerance_gio * 1024 * 1024)
    ecarts = {}
    for nom, ref, cour in (("depuis_le_service_pret", hote_pret, hote), ("repos_depuis_le_premier", hote_repos_premier, hote_repos)):
        if (ref or {}).get("mesurable") and (cour or {}).get("mesurable"):
            d = cour["utilise_kio"] - ref["utilise_kio"]
            ecarts[nom] = round(d / 1024 / 1024, 2)
            if d > tol:
                raisons.append(f"mémoire de l'hôte non revenue ({nom.replace('_', ' ')} : +{d / 1024 / 1024:.1f} Gio > {tolerance_gio:g} Gio)")
        else:
            notes.append(f"mémoire de l'hôte {nom.replace('_', ' ')} : non mesurable")
    return {"ok": not raisons, "raisons": raisons, "notes": notes, "hote_ecarts_gio": ecarts}


def ordre_paires_aa(n_configs: int, n_paires: int) -> list[int]:
    """(Sol, 19/11 : des paires A/A avant l'A/B/B/A) l'indice de la configuration de chaque paire : une seule, toujours
    elle ; deux, l'ordre équilibré A A, B B, B B, A A (ORDRE_CONFIRMATION, une paire par lettre)."""
    if n_configs <= 1:
        return [0] * n_paires
    motif = [ORDRE_CONFIRMATION[i % len(ORDRE_CONFIRMATION)] for i in range(n_paires)]
    return [0 if x == "A" else 1 for x in motif]


ORDRE_SEUIL = 0.25   # le tour p95 du second passage plus haut de 25 % que celui du premier (à classe égale) : « pire »


def _rang(e: str) -> int | None:
    c = _classe(e)
    return {TENU: 0, SATURE: 1}.get(c)


def effet_ordre(paires: list[dict], seuil: float = ORDRE_SEUIL) -> dict:
    """Le constat des paires A/A (chaque paire : « passages » [{etat, tour_p95_s}, {…}] au même trafic, « trafic »
    {identique}) : par paire, le second pire, le premier pire, ou égaux ; « suspect » si chaque paire exploitable (au
    moins une) a son second passage pire ; « absent » si aucune ; « mixte » sinon ; « inexploitable » sans paire lisible
    (passage ambigu, trafic différent)."""
    def t95(x):
        v = _nombre(x.get("tour_p95_s"))
        return v if v is not None else float("inf")
    detail = []
    for p in paires:
        ps = p.get("passages") or []
        if len(ps) != 2 or not (p.get("trafic") or {}).get("identique"):
            detail.append("inexploitable"); continue
        r1, r2 = _rang(ps[0].get("etat")), _rang(ps[1].get("etat"))
        if r1 is None or r2 is None:
            detail.append("inexploitable"); continue
        a, b = t95(ps[0]), t95(ps[1])
        if r2 > r1 or (r2 == r1 and b > a * (1 + seuil) and b != a):
            detail.append("second_pire")
        elif r1 > r2 or (r1 == r2 and a > b * (1 + seuil) and a != b):
            detail.append("premier_pire")
        else:
            detail.append("egaux")
    ex = [d for d in detail if d != "inexploitable"]
    if not ex:
        v = "inexploitable"
    elif all(d == "second_pire" for d in ex):
        v = "suspect"
    elif not any(d == "second_pire" for d in ex):
        v = "absent"
    else:
        v = "mixte"
    return {"verdict": v, "paires": detail, "exploitables": len(ex), "second_pire": sum(d == "second_pire" for d in ex)}


# --------------------------------------------------------------- les épisodes de chute par instance (analyse du 20/11)
# (mesures/effet-ordre-analyse-20-11.md § 5, relecture de Sol) un « épisode de chute » d'une instance : les jetons tirés de
# l'hôte (compteur cumulé `hote_trouves` de collecte/instances.jsonl, toutes les ≈ 2 s) au-dessus de EPISODE_SEUIL par
# seconde. Le taux est la différence de deux relevés divisée par leur écart d'horodatage RÉEL (pas 2 s supposées) ; un
# compteur qui redescend (instance relancée, vidage) est une remise à zéro : l'intervalle est ignoré, pas lu comme un
# taux négatif. Hystérésis : on entre au-dessus du seuil, on ne sort qu'en dessous de EPISODE_SORTIE × seuil. Un épisode
# de moins de EPISODE_MIN_S est écarté ; deux épisodes séparés de moins de EPISODE_FUSION_S n'en font qu'un.
EPISODE_SEUIL = 30_000.0
EPISODE_SORTIE = 0.5
EPISODE_MIN_S = 2.0
EPISODE_FUSION_S = 4.0
EPISODE_SEUILS_SENSIBILITE = (20_000.0, 30_000.0, 45_000.0)


def taux_compteur(points: list[tuple[float, float]]) -> list[tuple[float, float, float]]:
    """(début, fin, taux par seconde) de chaque intervalle entre deux relevés (t, cumul) triés ; remises à zéro et
    intervalles nuls ignorés."""
    pts = sorted((float(t), float(v)) for t, v in points if t is not None and v is not None)
    out = []
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        dt = t1 - t0
        if dt <= 0 or v1 < v0:
            continue
        out.append((t0, t1, (v1 - v0) / dt))
    return out


def episodes_chute(taux, seuil: float = EPISODE_SEUIL, sortie: float = EPISODE_SORTIE, duree_min_s: float = EPISODE_MIN_S,
                   fusion_s: float = EPISODE_FUSION_S, file: list[tuple[float, float]] | None = None) -> dict:
    """Les épisodes d'une série de taux : soit [(début, fin, taux)] (taux_compteur), soit [(t, taux)] (une seconde
    chacun, le simulateur). « file » : relevés (t, requêtes en file) pour la file maximale de chaque épisode."""
    iv = []
    for x in taux:
        iv.append((float(x[0]), float(x[1]), float(x[2])) if len(x) == 3 else (float(x[0]) - 1.0, float(x[0]), float(x[1])))
    iv.sort()
    bruts, cur = [], None
    for a, b, r in iv:
        if cur is None:
            if r > seuil:
                cur = {"debut_s": a, "fin_s": b, "pic": r}
        elif r >= seuil * sortie:
            cur["fin_s"], cur["pic"] = b, max(cur["pic"], r)
        else:
            bruts.append(cur)
            cur = None
    if cur is not None:
        bruts.append(cur)
    fusion = []
    for e in bruts:
        if fusion and e["debut_s"] - fusion[-1]["fin_s"] < fusion_s:
            fusion[-1]["fin_s"], fusion[-1]["pic"] = e["fin_s"], max(fusion[-1]["pic"], e["pic"])
        else:
            fusion.append(dict(e))
    eps = []
    for e in fusion:
        d = e["fin_s"] - e["debut_s"]
        if d < duree_min_s:
            continue
        x = {"debut_s": round(e["debut_s"], 1), "fin_s": round(e["fin_s"], 1), "duree_s": round(d, 1), "pic": round(e["pic"])}
        if file:
            w = [v for t, v in file if e["debut_s"] <= t <= e["fin_s"] and v is not None]
            x["file_max"] = max(w) if w else None
        eps.append(x)
    return {"episodes": eps, "n": len(eps), "temps_en_chute_s": round(sum(e["duree_s"] for e in eps), 1),
            "seuil": seuil, "sortie": sortie, "duree_min_s": duree_min_s, "fusion_s": fusion_s}


def _dans(e: dict, t0: float, t1: float) -> float:
    return max(0.0, min(e["fin_s"], t1) - max(e["debut_s"], t0))


def chutes_instances(lignes: list[dict], t0_mur: float, fenetre: tuple[float, float] | None = None, cle: str = "hote_trouves",
                     seuils=EPISODE_SEUILS_SENSIBILITE, seuil: float = EPISODE_SEUIL) -> dict:
    """Par instance, les épisodes (secondes depuis le début de l'essai, t0_mur = heure murale de la seconde 0), le temps
    en chute dans la fenêtre de mesure, la file maximale ; et la sensibilité au seuil (nombre d'épisodes et temps en chute
    à chaque seuil de `seuils`). `lignes` : collecte/instances.jsonl ({"t", "i", "g": {cle, en_attente, …}})."""
    par: dict = {}
    for d in lignes:
        g = d.get("g") or {}
        if d.get("t") is None or d.get("i") is None:
            continue
        par.setdefault(d["i"], []).append((d["t"] - t0_mur, g.get(cle), g.get("en_attente")))
    out = {}
    for i, pts in sorted(par.items()):
        pts.sort()
        tx = taux_compteur([(t, v) for t, v, _ in pts])
        file = [(t, w) for t, _, w in pts]
        e = episodes_chute(tx, seuil=seuil, file=file)
        if fenetre is not None:
            e["temps_en_chute_fenetre_s"] = round(sum(_dans(x, fenetre[0], fenetre[1]) for x in e["episodes"]), 1)
        e["sensibilite"] = {}
        for s in seuils:
            es = episodes_chute(tx, seuil=s)
            e["sensibilite"][str(int(s))] = {"n": es["n"], "temps_en_chute_s": es["temps_en_chute_s"]}
        out[str(i)] = e
    tot = sum(x["temps_en_chute_s"] for x in out.values())
    fen = sum(x.get("temps_en_chute_fenetre_s", 0.0) for x in out.values()) if fenetre is not None else None
    return {"instances": out, "temps_en_chute_s": round(tot, 1),
            "temps_en_chute_fenetre_s": round(fen, 1) if fen is not None else None,
            "episodes": sum(x["n"] for x in out.values()), "seuil": seuil}


def lire_jonctions(dossier_service: str) -> list[dict]:
    """Les derniers compteurs de jonction de chaque moteur d'un service (service-<k>/jonction-<pid>.json)."""
    import glob
    out = []
    for f in sorted(glob.glob(os.path.join(dossier_service, "service-*", "jonction-*.json"))):
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        d["service"] = os.path.basename(os.path.dirname(f))
        out.append(d)
    return out


JONCTION_PAR_GROUPE_26B = {"0": 64, "1": 64, "2": 64, "3": 64, "4": 64, "5": 191}   # 5 glissants × 64 + 191 pleins
JONCTION_RELEVE_MAX_S = 15.0


def _vivant(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def jonctions_verifiees(instantanes: list[dict], attendus: dict | None = None, epingler: bool = True,
                        par_groupe: dict | None = None, longueur: int = 6112, prefixe_sha: str | None = None,
                        recent_apres: float | None = None, acquis_avant: float | None = None, vivant=_vivant,
                        releve_max_s: float = JONCTION_RELEVE_MAX_S, maintenant: float | None = None) -> dict:
    """(relecture de Sol du 20/11, point 1) l'état de la jonction de CHAQUE moteur attendu, sans indulgence.

    attendus : {service : pid du cœur moteur} (charge/jonction_essai.py : lu dans service-<k>/vllm.log). Exige : un
    relevé par service attendu, de ce pid exact, distinct des autres, vivant ; relevé récent (t ≥ recent_apres, ou à
    moins de releve_max_s de maintenant) ; aucune erreur du crochet, aucune panne de vidage ; l'empreinte du préfixe
    égale à prefixe_sha (le préfixe bancaire du rejeu) ; avec épinglage : état « epingle », exactement la répartition
    par_groupe (511 blocs pour le 26B), une acquisition au moins, confirmée (calculés − en vol ≥ longueur) et antérieure à
    acquis_avant (le début de la fenêtre) ; sans épinglage (témoin) : état « compte », aucun bloc épinglé."""
    import time as _t
    par_groupe = JONCTION_PAR_GROUPE_26B if par_groupe is None else par_groupe
    raisons = []
    par_service: dict = {}
    for d in instantanes:
        par_service.setdefault(d.get("service"), []).append(d)
    if not attendus:
        raisons.append("aucun moteur attendu (pids des cœurs moteurs illisibles)")
        attendus = {}
    pids = [p for p in attendus.values()]
    if len(set(pids)) != len(pids):
        raisons.append(f"deux services pour un même moteur : {attendus}")
    vus = []
    for svc, pid in sorted(attendus.items()):
        cands = [d for d in par_service.get(svc, []) if str(d.get("pid")) == str(pid)]
        autres = [d.get("pid") for d in par_service.get(svc, []) if str(d.get("pid")) != str(pid)]
        if not cands:
            raisons.append(f"{svc} : aucun relevé du moteur {pid}" + (f" (relevés d'autres processus : {autres})" if autres else ""))
            continue
        d = max(cands, key=lambda x: x.get("t") or 0)
        vus.append(d)
        nom = f"{svc} (moteur {pid})"
        if not vivant(pid):
            raisons.append(f"{nom} : processus mort")
        t = d.get("t") or 0
        if recent_apres is not None and t < recent_apres:
            raisons.append(f"{nom} : relevé ancien ({t:.0f} < {recent_apres:.0f})")
        elif recent_apres is None and (maintenant if maintenant is not None else _t.time()) - t > releve_max_s:
            raisons.append(f"{nom} : relevé de plus de {releve_max_s:.0f} s")
        if d.get("erreurs") or d.get("derniere_erreur"):
            raisons.append(f"{nom} : {d.get('erreurs')} erreurs du crochet ({d.get('derniere_erreur')})")
        if d.get("etat") == "panne_vidage" or d.get("vidages_echoues"):
            raisons.append(f"{nom} : panne de vidage ({d.get('raison_panne')})")
        if bool(d.get("epingler")) != epingler:
            raisons.append(f"{nom} : épinglage {d.get('epingler')}, attendu {epingler}")
        if d.get("longueur") != longueur:
            raisons.append(f"{nom} : longueur {d.get('longueur')}, attendue {longueur}")
        if prefixe_sha is not None and d.get("prefixe_sha") != prefixe_sha:
            raisons.append(f"{nom} : préfixe {d.get('prefixe_sha')} ≠ préfixe bancaire attendu {prefixe_sha}")
        if epingler:
            if d.get("etat") != "epingle":
                raisons.append(f"{nom} : état {d.get('etat')}, attendu « epingle »")
            if d.get("blocs_par_groupe") != par_groupe or d.get("blocs_epingles") != sum(par_groupe.values()):
                raisons.append(f"{nom} : {d.get('blocs_epingles')} blocs {d.get('blocs_par_groupe')}, attendu {par_groupe}")
            if not d.get("acquisitions"):
                raisons.append(f"{nom} : aucune acquisition")
            a = d.get("acquise_par") or {}
            if (a.get("calcules") or 0) - (a.get("en_vol") or 0) < longueur:
                raisons.append(f"{nom} : acquisition non confirmée ({a})")
            if acquis_avant is not None and not (a.get("t") is not None and a["t"] <= acquis_avant):
                raisons.append(f"{nom} : acquise à {a.get('t')}, après le début de la fenêtre ({acquis_avant:.0f})")
            if (d.get("liberations") or 0) > (d.get("vidages") or 0):
                raisons.append(f"{nom} : {d.get('liberations')} libérations pour {d.get('vidages')} vidages")
        else:
            if d.get("etat") != "compte" or d.get("blocs_epingles"):
                raisons.append(f"{nom} : témoin dans l'état {d.get('etat')} avec {d.get('blocs_epingles')} blocs épinglés")
    return {"ok": not raisons, "raisons": raisons, "moteurs": len(vus), "attendus": len(attendus),
            "blocs": [d.get("blocs_epingles") for d in vus], "pertes": sum(d.get("pertes_jonction") or 0 for d in vus),
            "requetes_prefixe": sum(d.get("requetes_prefixe") or 0 for d in vus)}


def empreinte_prefixe_rejeu(chemin: str, longueur: int = 6112, n_premiers: int = 200) -> dict:
    """(relecture de Sol du 20/11, point 4) le préfixe bancaire attendu : le préfixe commun des premiers appels du rejeu
    (conversations.jsonl : lignes « appel », tour 0, rang 0), au moins `longueur` jetons, et son empreinte (la même que
    charge/crochets_vllm.py empreinte_jetons) ; plus deux premiers appels de conversations distinctes pour la chauffe."""
    import hashlib
    premiers = []
    with open(chemin) as f:
        for l in f:
            if '"appel"' not in l:
                continue
            try:
                a = json.loads(l)
            except ValueError:
                continue
            if a.get("type") == "appel" and a.get("tour") == 0 and a.get("rang") == 0 and a.get("prompt_token_ids"):
                if all(a["conv"] != b["conv"] for b in premiers):
                    premiers.append(a)
                if len(premiers) >= n_premiers:
                    break
    if len(premiers) < 2:
        return {"ok": False, "raison": f"{len(premiers)} premier(s) appel(s) dans {chemin}"}
    court = min(len(a["prompt_token_ids"]) for a in premiers)
    p = 0
    while p < court and all(a["prompt_token_ids"][p] == premiers[0]["prompt_token_ids"][p] for a in premiers):
        p += 1
    if p < longueur:
        return {"ok": False, "raison": f"préfixe commun de {p} jetons, sous {longueur}", "commun": p}
    sha = hashlib.sha256(json.dumps([int(x) for x in premiers[0]["prompt_token_ids"][:longueur]], separators=(",", ":")).encode()).hexdigest()[:16]
    return {"ok": True, "sha": sha, "commun": p, "longueur": longueur,
            "chauffe": [{"conv": a["conv"], "prompt_token_ids": a["prompt_token_ids"]} for a in premiers[:2]]}


# (analyse du 20/11 § 4 point 3 et § 5 ; relecture de Sol) l'effet d'ordre jugé sur une grandeur CONTINUE choisie
# d'avance : le temps passé en chute dans la fenêtre de mesure, toutes instances (s). Une paire dont les deux passages
# diffèrent de moins de ORDRE_TOLERANCE_S est « égale ». Au moins ORDRE_PAIRES_MIN paires exploitables pour conclure ;
# « suspect » seulement si TOUTES les paires ont le second pire et qu'il y en a au moins ORDRE_PAIRES_SUSPECT (au hasard,
# 1 chance sur 16) ; le test des signes bilatéral est rendu à titre indicatif.
ORDRE_GRANDEUR = "temps_en_chute_fenetre_s"
ORDRE_TOLERANCE_S = 5.0
ORDRE_PAIRES_MIN = 3
ORDRE_PAIRES_SUSPECT = 4


def _signes_p(n_plus: int, n_moins: int) -> float | None:
    import math
    n = n_plus + n_moins
    if n == 0:
        return None
    k = min(n_plus, n_moins)
    return round(min(1.0, 2 * sum(math.comb(n, j) for j in range(k + 1)) / 2 ** n), 4)


def effet_ordre_continu(paires: list[dict], grandeur: str = ORDRE_GRANDEUR, tolerance: float = ORDRE_TOLERANCE_S,
                        paires_min: int = ORDRE_PAIRES_MIN, paires_suspect: int = ORDRE_PAIRES_SUSPECT) -> dict:
    """Chaque paire : « passages » [{grandeur: valeur}, {…}] au même trafic, « trafic » {identique}. Une valeur manquante
    rend la paire inexploitable (la classe n'entre pas en jeu : une paire « chauffe insuffisante » reste lisible)."""
    detail, ecarts = [], []
    for p in paires:
        ps = p.get("passages") or []
        if len(ps) != 2 or not (p.get("trafic") or {}).get("identique"):
            detail.append("inexploitable")
            continue
        a, b = _nombre(ps[0].get(grandeur)), _nombre(ps[1].get(grandeur))
        if a is None or b is None:
            detail.append("inexploitable")
            continue
        d = b - a
        ecarts.append(round(d, 2))
        detail.append("egaux" if abs(d) < tolerance else ("second_pire" if d > 0 else "premier_pire"))
    ex = [d for d in detail if d != "inexploitable"]
    n2, n1 = sum(d == "second_pire" for d in ex), sum(d == "premier_pire" for d in ex)
    if len(ex) < paires_min:
        v = "insuffisant"
    elif n2 == len(ex) and len(ex) >= paires_suspect:
        v = "suspect"
    elif n2 == 0:
        v = "absent"
    elif n2 == len(ex):
        v = "indetermine"      # tout dans le même sens, mais trop peu de paires pour le distinguer du hasard
    else:
        v = "mixte"
    return {"verdict": v, "grandeur": grandeur, "tolerance": tolerance, "paires": detail, "ecarts": ecarts,
            "exploitables": len(ex), "second_pire": n2, "premier_pire": n1, "p_signes": _signes_p(n2, n1)}


# ------------------------------------------------------------------------------------------- le trafic d'un essai (v10)
# (protocole v10, § 2 point 1) le MANIFESTE du trafic : la liste exacte des conversations rejouées (numéro d'arrivée,
# conversation enregistrée, heure prévue, scénario, membre de la fenêtre), son empreinte, la graine, le débit et
# l'empreinte de l'enregistrement. Une graine différente ne garantit pas des conversations distinctes (Sol, 19/11) ; deux
# essais d'une même paire ont le même trafic si leurs arrivées communes sont identiques (la chauffe est adaptative : l'un
# peut en lancer plus que l'autre avant la fenêtre, le début de la suite reste le même).
TOLERANCE_ARRIVEE_S = 0.005   # les heures prévues sont écrites à 0,1 ms près dans le journal : l'écart relatif à 5 ms près


def manifeste_trafic(journal: list[dict], graine=None, debit=None, source_sha: str | None = None) -> dict:
    """L'heure prévue de chaque arrivée est relative à la PREMIÈRE (le journal la compte depuis le départ du générateur,
    qui varie d'un essai à l'autre de quelques dixièmes de seconde : vu en répétition à sec le 19/11). L'empreinte porte
    sur la suite des conversations (numéro, conversation enregistrée, scénario) ; les heures se comparent à 5 ms près."""
    convs = sorted((l for l in journal if l.get("type") == "conversation" and l.get("numero") is not None), key=lambda l: l["numero"])
    t0 = float(convs[0].get("prevu") or 0) if convs else 0.0
    seq = [[l["numero"], l.get("source") or l.get("conv"), round(float(l.get("prevu") or 0) - t0, 4), l.get("scenario")] for l in convs]
    fen = [l["numero"] for l in convs if l.get("fenetre") is not None]
    h = lambda x: hashlib.sha256(json.dumps(x, ensure_ascii=False).encode()).hexdigest()   # noqa: E731
    return {"graine": graine, "debit": debit, "source_sha": source_sha, "n": len(seq), "sha_sequence": h([[x[0], x[1], x[3]] for x in seq]),
            "n_fenetre": len(fen), "sha_fenetre": h(fen), "sequence": seq, "fenetre": fen}


def meme_trafic(a: dict | None, b: dict | None) -> dict:
    """Deux manifestes : même graine, même débit, même enregistrement, et les arrivées communes identiques (mêmes
    conversations dans le même ordre, mêmes heures relatives à TOLERANCE_ARRIVEE_S près)."""
    if not a or not b:
        return {"identique": False, "raison": "manifeste absent"}
    for k in ("graine", "debit", "source_sha"):
        if a.get(k) != b.get(k):
            return {"identique": False, "raison": f"{k} différent ({a.get(k)} ≠ {b.get(k)})"}
    sa, sb = a.get("sequence") or [], b.get("sequence") or []
    n = min(len(sa), len(sb))
    if n == 0:
        return {"identique": False, "raison": "aucune conversation"}
    for i in range(n):
        x, y = sa[i], sb[i]
        if (x[0], x[1], x[3]) != (y[0], y[1], y[3]):
            return {"identique": False, "raison": f"arrivée {i} : autre conversation ({x[1]} ≠ {y[1]})", "commun": i}
        if abs(float(x[2]) - float(y[2])) > TOLERANCE_ARRIVEE_S:
            return {"identique": False, "raison": f"arrivée {i} : autre heure ({x[2]} ≠ {y[2]} s)", "commun": i}
    return {"identique": True, "commun": n, "fenetre_identique": a.get("sha_fenetre") == b.get("sha_fenetre")}


# ------------------------------------------------------------------------------------------- la garde thermique (v10)
# (protocole v10, § 2 point 2 ; Sol, 19/11) nvidia-smi -q -d PERFORMANCE,CLOCK,POWER,TEMPERATURE échantillonné pendant
# chaque essai : un bridage THERMIQUE ou MATÉRIEL dans la fenêtre rejette l'essai ; un plafond électrique logiciel
# (« SW Power Cap ») est NOTÉ, jamais rejeté (limite normale, identique des deux côtés d'une comparaison) ; un champ
# indisponible (« N/A », absent) est écrit tel quel. Avant la fenêtre, la carte doit être stabilisée : température et
# fréquence SM stables sur 60 s (les deux moitiés à 2 °C et 3 % près), sinon l'essai est « chauffe insuffisante ».
BRIDAGES = ("HW Slowdown", "HW Thermal Slowdown", "HW Power Brake Slowdown", "SW Thermal Slowdown")
COMPTEURS_BRIDAGE = ("HW Thermal Slowdown", "HW Power Braking", "SW Thermal Slowdown")
# (atelier ×N, 19/11) 2 °C rejetait MTP 4 pour 60,0 → 62,2 °C sans aucun effet sur les fréquences (bien sous le
# seuil de bridage) : la fréquence SM (3 %) porte la stabilité ; la température seulement au-delà de 5 °C en 60 s
STAB_TEMP_C = 5.0
STAB_FREQ = 0.03


def lire_smi_q(texte: str) -> dict:
    """Le format détaillé de nvidia-smi -q en dictionnaire : {section : {clé : valeur}} pour la première carte ; les
    clés hors section sous « » ; une sous-section (ex. « Clocks Event Reasons ») garde son nom."""
    out: dict = {"": {}}
    pile: list[tuple[int, str]] = []
    vu_carte = False
    for l in texte.splitlines():
        if not l.strip() or l.startswith("="):
            continue
        ind = len(l) - len(l.lstrip(" "))
        t = l.strip()
        if ind == 0 and re.fullmatch(r"GPU [0-9A-Fa-f:.]+", t):
            if vu_carte:
                break   # la première carte seulement
            vu_carte, pile = True, []
            continue
        while pile and pile[-1][0] >= ind:
            pile.pop()
        if " : " in t or t.endswith(":"):
            k, _, v = t.partition(":")
            sec = pile[-1][1] if pile else ""
            out.setdefault(sec, {}).setdefault(k.strip(), v.strip())
        else:
            pile.append((ind, t))
            out.setdefault(t, {})
    return out


def _mhz(v):
    try:
        return float(str(v).split()[0])
    except (ValueError, IndexError, TypeError):
        return None


def echantillon_thermique(texte: str, t: float) -> dict:
    """Un échantillon : température (carte, mémoire), fréquences (graphique, SM, mémoire), puissance et limite, état de
    performance, raisons de ralentissement (« Active », « Not Active », « N/A ») et leurs compteurs (µs) s'ils existent."""
    d = lire_smi_q(texte)
    raisons = d.get("Clocks Event Reasons") or d.get("Clocks Throttle Reasons") or {}
    compteurs = d.get("Clocks Event Reasons Counters") or d.get("Clocks Throttle Reasons Counters") or {}
    temp = d.get("Temperature") or {}
    clk = d.get("Clocks") or {}
    pw = d.get("GPU Power Readings") or d.get("Power Readings") or {}
    return {"t": round(t, 3), "pstate": (d.get("") or {}).get("Performance State"),
            "temp_c": _mhz(temp.get("GPU Current Temp")), "temp_mem_c": _mhz(temp.get("Memory Current Temp")),
            "graphique_mhz": _mhz(clk.get("Graphics")), "sm_mhz": _mhz(clk.get("SM")), "mem_mhz": _mhz(clk.get("Memory")),
            "puissance_w": _mhz(pw.get("Instantaneous Power Draw") or pw.get("Power Draw") or pw.get("Average Power Draw")),
            "limite_w": _mhz(pw.get("Current Power Limit") or pw.get("Power Limit")),
            "raisons": {k: raisons.get(k, "absent") for k in ("Idle", "SW Power Cap") + BRIDAGES},
            "compteurs_us": {k: _mhz(v) for k, v in compteurs.items()}}


def _stats(xs: list) -> dict | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return {"min": xs[0], "p50": xs[len(xs) // 2], "max": xs[-1]}


def juger_thermique(echs: list[dict], t0: float | None = None, t1: float | None = None) -> dict:
    """La garde d'un essai sur les échantillons de [t0, t1) (la fenêtre ; tous sans bornes)."""
    e = [x for x in echs if (t0 is None or x["t"] >= t0) and (t1 is None or x["t"] < t1) and not x.get("erreur")]
    if not e:
        return {"etat": "indisponible", "raisons": ["aucun échantillon lisible de nvidia-smi -q dans la fenêtre"], "echantillons": 0}
    raisons, indispo = [], {}
    for k in BRIDAGES + ("SW Power Cap",):
        vals = [(x.get("raisons") or {}).get(k) for x in e]
        lisibles = [v for v in vals if v in ("Active", "Not Active")]
        if not lisibles:
            indispo[k] = sorted({str(v) for v in vals})[0] if vals else "absent"
        if k in BRIDAGES and any(v == "Active" for v in vals):
            raisons.append(f"{k} actif ({sum(1 for v in vals if v == 'Active')}/{len(vals)} échantillons)")
    for k in COMPTEURS_BRIDAGE:
        a = [(x.get("compteurs_us") or {}).get(k) for x in e]
        a = [v for v in a if v is not None]
        if len(a) >= 2 and a[-1] - a[0] > 0:
            raisons.append(f"compteur {k} : +{a[-1] - a[0]:.0f} µs pendant la fenêtre")
    for k in ("temp_c", "sm_mhz", "mem_mhz", "puissance_w"):
        if all(x.get(k) is None for x in e):
            indispo[k] = "N/A"
    cap = [(x.get("raisons") or {}).get("SW Power Cap") for x in e]
    cpt = [(x.get("compteurs_us") or {}).get("SW Power Capping") for x in e]
    cpt = [v for v in cpt if v is not None]
    return {"etat": "bride" if raisons else "sain", "raisons": raisons, "echantillons": len(e),
            "sw_power_cap": {"part_active": round(sum(1 for v in cap if v == "Active") / len(cap), 3) if cap else None,
                             "compteur_us": (cpt[-1] - cpt[0]) if len(cpt) >= 2 else None, "note": "noté, jamais rejeté"},
            "temp_c": _stats([x.get("temp_c") for x in e]), "temp_mem_c": _stats([x.get("temp_mem_c") for x in e]),
            "sm_mhz": _stats([x.get("sm_mhz") for x in e]), "mem_mhz": _stats([x.get("mem_mhz") for x in e]),
            "puissance_w": _stats([x.get("puissance_w") for x in e]), "limite_w": _stats([x.get("limite_w") for x in e]),
            "pstates": sorted({str(x.get("pstate")) for x in e}), "champs_indisponibles": indispo}


def stabilise(echs: list[dict], fin: float, duree: float = 60.0, tol_temp: float = STAB_TEMP_C, tol_freq: float = STAB_FREQ) -> dict:
    """Température et fréquence SM stables sur [fin − durée, fin) : les moyennes des deux moitiés à tol_temp °C et
    tol_freq près. stable None : pas assez d'échantillons lisibles (indisponible, ne bloque rien)."""
    a = [x for x in echs if fin - duree <= x["t"] < fin - duree / 2 and not x.get("erreur")]
    b = [x for x in echs if fin - duree / 2 <= x["t"] < fin and not x.get("erreur")]
    out = {"fin": round(fin, 3), "duree_s": duree}
    for k, tol, rel in (("temp_c", tol_temp, False), ("sm_mhz", tol_freq, True)):
        va = [x[k] for x in a if x.get(k) is not None]
        vb = [x[k] for x in b if x.get(k) is not None]
        if len(va) < 2 or len(vb) < 2:
            return {**out, "stable": None, "raison": f"{k} : pas assez d'échantillons ({len(va)} + {len(vb)})"}
        ma, mb = sum(va) / len(va), sum(vb) / len(vb)
        out[k] = [round(ma, 1), round(mb, 1)]
        ecart = abs(mb - ma) / max(ma, mb, 1e-9) if rel else abs(mb - ma)
        if ecart > tol:
            return {**out, "stable": False, "raison": f"{k} {ma:.1f} → {mb:.1f} ({'%.1f %%' % (100 * ecart) if rel else '%.1f °C' % ecart}) sur {duree:g} s"}
    return {**out, "stable": True}


def appliquer_garde(v: dict, garde: dict, stab: dict | None) -> dict:
    """La classe d'un essai après la garde thermique : un bridage rejette un essai tenu ou saturé (BRIDE) ; une carte
    non stabilisée avant la fenêtre en fait une chauffe insuffisante. Plantage et observation interrompue restent."""
    if v.get("etat") not in (TENU, SATURE):
        return v
    if (garde or {}).get("etat") == "bride":
        return {**v, "etat": BRIDE, "raisons": ["bridage thermique ou matériel : " + "; ".join(garde["raisons"])] + list(v.get("raisons") or [])}
    if stab and stab.get("stable") is False:
        return {**v, "etat": CHAUFFE, "raisons": [f"carte non stabilisée avant la fenêtre : {stab.get('raison')}"] + list(v.get("raisons") or [])}
    return v


# ------------------------------------------------------------------------------------------- les mesures d'un essai (v10)
def tokens_par_ms(iterations: list[dict]) -> dict:
    """(protocole v10, § 3, indicateur 2) les tokens émis par milliseconde de calcul (somme des tokens générés des pas /
    somme de leurs durées) et les tokens émis par pas (par pas, et par requête en décodage : la longueur acceptée)."""
    L = [x for x in iterations if not x.get("factice") and x.get("ms")]
    if not L:
        return {"pas": 0, "tokens_par_ms": None}
    gen, ms = sum(x.get("gen_tok", 0) for x in L), sum(x["ms"] for x in L)
    req = sum(x.get("gen_req", 0) for x in L)
    return {"pas": len(L), "gen_tok": gen, "ms_calcul": round(ms, 1), "tokens_par_ms": round(gen / ms, 4) if ms else None,
            "tokens_emis_par_pas": round(gen / len(L), 3), "tokens_par_requete_et_par_pas": round(gen / req, 3) if req else None}


# ------------------------------------------------------------------------------------------- les témoins (v10)
# (protocole v10, § 1 phases 1 et 7 ; Sol, 19/11 : « définir quelle métrique porte le seuil de 5 % ») : le témoin
# d'ouverture et celui de clôture rejouent la même configuration, au même débit, au même trafic (même graine) ; le seuil
# de 5 % porte sur les tokens émis par milliseconde de calcul ET sur la latence (tour p95, premier token p99), chacun.
SEUIL_TEMOIN = 0.05


def comparer_temoins(ref: dict | None, nouveau: dict | None, seuil: float = SEUIL_TEMOIN) -> dict:
    """ref, nouveau : {« tokens_par_ms », « tour_p95_s », « premier_token_p99_s », « etat »} ; écart relatif de chacun,
    alerte au-delà du seuil (ou si l'un manque, ou si l'un n'est pas tenu)."""
    if not ref or not nouveau:
        return {"alerte": True, "raisons": ["témoin de référence absent" if not ref else "témoin absent"], "ecarts": {}}
    ecarts, raisons = {}, []
    for k in ("tokens_par_ms", "tour_p95_s", "premier_token_p99_s"):
        a, b = ref.get(k), nouveau.get(k)
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or a <= 0 or math.isinf(a) or math.isinf(b):
            ecarts[k] = None
            raisons.append(f"{k} illisible ({a} ; {b})")
            continue
        ecarts[k] = round(b / a - 1, 4)
        if abs(ecarts[k]) > seuil:
            raisons.append(f"{k} {a} → {b} ({100 * ecarts[k]:+.1f} %, seuil {100 * seuil:.0f} %)")
    for x, nom in ((ref, "référence"), (nouveau, "nouveau")):
        if x.get("etat") and _classe(x["etat"]) != TENU:
            raisons.append(f"témoin {nom} {x['etat']}")
    return {"alerte": bool(raisons), "raisons": raisons, "ecarts": ecarts, "seuil": seuil}


# ------------------------------------------------------------------------------------------- la machine conservée (v10)
# (protocole v10, § 5) après la copie vérifiée et la preuve, la machine peut être ARRÊTÉE avec son disque (FIN_ARRET_CONSERVE=1)
# au lieu d'être détruite ; le disque arrêté se paie au tarif de l'offre (storage_cost, $/Go/mois de 720 h, sur les Go
# réservés) ; détruite d'office quand le cumul dépasse une réinstallation (≈ 1 $), décision qui revient à l'orchestrateur.
REINSTALLATION_USD = 1.0


def cout_disque_conserve(stockage_go_mois: float | None, disque_go: float | None, depuis: float, maintenant: float,
                         reinstallation_usd: float = REINSTALLATION_USD) -> dict:
    if not stockage_go_mois or not disque_go:
        return {"tarif": "inconnu", "usd_par_jour": None, "cumul_usd": None, "a_detruire": None}
    par_h = stockage_go_mois * disque_go / 720
    h = max(0.0, maintenant - depuis) / 3600
    cumul = par_h * h
    return {"tarif": "offre", "stockage_go_mois": stockage_go_mois, "disque_go": disque_go, "usd_par_heure": round(par_h, 5),
            "usd_par_jour": round(par_h * 24, 4), "heures": round(h, 2), "cumul_usd": round(cumul, 4),
            "reinstallation_usd": reinstallation_usd, "jours_avant_reinstallation": round(reinstallation_usd / (par_h * 24), 2),
            "a_detruire": cumul >= reinstallation_usd}


# ------------------------------------------------------------------------------------------- la sortie
def lire_jsonl(f: str) -> list[dict]:
    if not os.path.exists(f):
        return []
    out = []
    for brut in open(f, errors="replace"):
        try:
            out.append(json.loads(brut))
        except ValueError:
            continue
    return out


def est_abab(e: dict) -> bool:
    """Un passage d'A/B/A/B (identifiant « …-ab<k>A » ou « …-ab<k>B ») ou d'une paire A/A (« …-aa<k>A1 », « …-aa<k>B2 ») :
    jamais compté dans la recherche."""
    # jt : l'essai alterné de la jonction ; pe<k>R / pe<k>A / pe<k>B : le plafond épinglé (charge/plafond_epinglage.py) ; sa
    # recherche aussi est hors du tableau ordinaire (relecture de Sol du 21/11 : un passage au contrôle raté y paraîtrait
    # tenu) : son plafond, tiré des seuls passages valides, est dans la partie « PLAFOND ÉPINGLÉ » du résumé
    return bool(re.search(r"-(ab\d+[AB]|aa\d+[AB][12]|jt\d+[TE]|pe\d+[RAB])$", str(e.get("id", ""))))


def est_temoin(e: dict) -> bool:
    """(v10) un essai témoin d'ouverture ou de clôture (« …-temoin-ouverture », « …-temoin-cloture ») : il mesure la
    dérive de la séance, jamais compté dans la recherche."""
    return bool(e.get("temoin")) or bool(re.search(r"-temoin-(ouverture|cloture)$", str(e.get("id", ""))))


def tableau(essais: list[dict], prix_h: float, qualites: dict | None = None, confirmes: list | None = None) -> list[dict]:
    """Une ligne par configuration ET par IDENTITÉ de service (troisième relecture de Sol : le code changé en séance fait
    une nouvelle ligne, sans qualité ni confirmation). Deux débits : le CONFIRMÉ (une confirmation de la MÊME identité :
    la référence initiale ou un A/B/A/B gagné) et le PROVISOIRE (le plus haut tenu de sa recherche, passages A/B/A/B
    exclus) ; ×N et coût sur le confirmé. qualites : {identité : rapport} ; confirmes : les lignes « base »."""
    par: dict[tuple, dict] = {}
    for e in essais:
        if e.get("type") != "essai" or e.get("mode") == "endurance":   # l'endurance a sa propre partie (endurances)
            continue
        k = (e["config"], e.get("identite") or "")
        x = par.setdefault(k, {"config": e["config"], "identite": k[1], "poids": e.get("poids"), "n": e.get("n"), "mps": e.get("mps"),
                               "mtp": e.get("mtp"), "empreinte": e.get("empreinte"), "essais": []})
        if not est_abab(e) and not est_temoin(e):
            x["essais"].append((e["debit"], e["etat"]))
    lignes = []
    for (nom, ident), x in par.items():
        h = plus_haut_tenu(x["essais"])
        t = h["tenu"]
        cs = [c for c in (confirmes or []) if c.get("config") == nom and c.get("identite") and c.get("identite") == ident]
        c = cs[-1] if cs else {}
        tc = c.get("debit")
        cph = tc * 60 if tc else None
        q = (qualites or {}).get(ident) if ident else None
        lignes.append({**{kk: x[kk] for kk in ("config", "identite", "poids", "n", "mps", "mtp", "empreinte")},
                       "confirme_par_min": tc, "nature_confirmation": c.get("nature") if tc else None,
                       "passages_de_confirmation": c.get("passages") if tc else None,
                       "tenu_par_min": t, "provisoire_par_min": t if t and t != tc else None,
                       "clients_h": cph, "x": round(cph / REFERENCE_H, 2) if cph else None,
                       "x_provisoire": round(t * 60 / REFERENCE_H, 2) if t else None,
                       "forme": (None if t is None else ("au moins" if h["borne_basse"] else "")),
                       "rejete_au_dessus": h["rejete_au_dessus"], "non_monotone": h.get("non_monotone", False),
                       "cout_carte_1000_usd": round(prix_h / cph * 1000, 4) if cph else None,
                       "qualite": q, "essais": len(x["essais"])})
    lignes.sort(key=lambda l: (-(l["confirme_par_min"] or 0), -(l["tenu_par_min"] or 0)))
    return lignes


def conclusion(lignes: list[dict], qualites: dict | None = None, confirmees: set | None = None) -> dict:
    """« ×30 atteignable en exploratoire » seulement sur un débit CONFIRMÉ d'au moins ×30, ET la qualité au calme
    « tenue » de la MÊME identité de service que la confirmation (chaque ligne du tableau est une identité) ; sinon « non
    atteint », avec le meilleur confirmé et, à part, ce qui reste provisoire ou sans qualité."""
    def q_ok(l):
        return ((l.get("qualite") or {}).get("tenue")) is True
    confirmees_ = [l for l in lignes if l.get("confirme_par_min")]
    meilleur = confirmees_[0] if confirmees_ else None
    atteint = [l for l in confirmees_ if l["x"] and l["x"] >= CIBLE_X and q_ok(l)]
    sans_qualite = [l for l in confirmees_ if l["x"] and l["x"] >= CIBLE_X and not q_ok(l)]
    provisoires = [l for l in lignes if l.get("x_provisoire") and l["x_provisoire"] >= CIBLE_X and not (l.get("x") and l["x"] >= CIBLE_X)]
    if atteint:
        l = atteint[0]
        texte = (f"×30 atteignable en exploratoire : {l['config']} [{l['identite'][:8]}] tient {l['confirme_par_min']}/min CONFIRMÉS "
                 f"(×{l['x']}, {l['nature_confirmation']}), qualité au calme tenue pour cette même identité ; rejeu sans robots, rien d'officiel")
    elif meilleur:
        texte = (f"×30 non atteint en exploratoire : le meilleur débit confirmé est {meilleur['config']} [{(meilleur['identite'] or '')[:8]}], "
                 f"{meilleur['confirme_par_min']}/min (×{meilleur['x']})"
                 + (" ; ×30 confirmé en débit seulement par " + ", ".join(l["config"] for l in sans_qualite) + ", sans qualité tenue de la même identité" if sans_qualite else "")
                 + (" ; ×30 tenu PROVISOIREMENT (non confirmé, A/B/A/B) par " + ", ".join(f"{l['config']} ({l['provisoire_par_min']}/min)" for l in provisoires) if provisoires else ""))
    else:
        texte = "aucun débit confirmé : rien à conclure"
    return {"atteignable": bool(atteint), "texte": texte, "meilleur": meilleur,
            "avertissement": "exploratoire : rejeu sans robots du trafic de développement ; le rejeu ne valide jamais la qualité"}


def endurances(essais: list[dict]) -> list[dict]:
    """(séance debug-mps) chaque essai d'endurance : sa configuration, son identité, son verdict ; « tient » s'écrit
    « tient 15 min (renforce la piste, ne prouve pas la stabilité) » (Sol, 18/11), jamais « stable »."""
    out = []
    for e in essais:
        if e.get("type") != "essai" or e.get("mode") != "endurance":
            continue
        v = e.get("endurance") or verdict_endurance(e.get("etat"), e.get("plantage"))
        out.append({"config": e["config"], "identite": e.get("identite"), "debit": e.get("debit"), "etat": e.get("etat"),
                    "mps": e.get("mps"), "n": e.get("n"), "mtp": e.get("mtp"), **v})
    return out


def texte_endurance(v: dict) -> str:
    if v.get("verdict") == "plante":
        return (f"plante à la minute {v.get('minute')} ; opération ou noyau : {v.get('noyau_ou_operation') or 'inconnu'} ; "
                f"{(v.get('erreur') or '')[:110]}")
    if v.get("verdict") == "tient":
        return v.get("texte") or "tient 15 min (renforce la piste, ne prouve pas la stabilité)"
    if v.get("verdict") == "interrompu":
        return f"observation interrompue ({v.get('classe')}) : rien à conclure, à rejouer"
    return f"ne plante pas en 15 min mais ne tient pas les critères ({v.get('classe') or v.get('etat')})"


def qualites_par_identite(atelier: str) -> dict:
    """Les rapports de qualité, chacun sous l'identité du service mesuré (le nom du dossier ; jamais un nom de configuration)."""
    out = {}
    for f in glob.glob(os.path.join(atelier, "qualite", "*", "comparaison.json")):
        out[os.path.basename(os.path.dirname(f))] = json.load(open(f))
    return out


def resume(atelier: str, prix_h: float) -> dict:
    essais = lire_jsonl(os.path.join(atelier, "resultats.jsonl"))
    base, prov, confirmes, abab = None, None, [], []
    for e in essais:
        if e.get("type") == "base":          # la base CONFIRMÉE, avec son débit, son identité et ses passages
            base = e.get("base"); confirmes.append(base)
        elif e.get("type") == "provisoire":
            prov = e.get("provisoire")
        elif e.get("type") == "abab":
            abab.append(e)
    temoins = [e for e in essais if e.get("type") == "temoin"]
    qualites = qualites_par_identite(atelier)
    lignes = tableau(essais, prix_h, qualites, confirmes)
    rob = cout_robots([os.path.join(atelier, "qualite")])
    # (relecture de Sol de l'atelier SGLang et 4 bits, P1) des paires A/A au verdict « suspect » ou « inexploitable » : la
    # séance n'a pas levé l'effet d'ordre ; TOUTES ses comparaisons sont dites indécises (la grille, elle, a continué)
    ind = comparaisons_indecises(essais)
    concl = conclusion(lignes)
    if ind:
        for l in lignes:
            l["comparaison"] = "indécise"
        concl = {**concl, "texte": f"COMPARAISONS INDÉCISES ({ind}) ; " + concl["texte"], "comparaisons_indecises": ind}
    return {"lignes": lignes, "base": base, "provisoire": prov, "confirmes": confirmes, "abab": abab, "endurances": endurances(essais),
            "qualite": qualites, "robots": rob, "prix_h": prix_h,
            "conclusion": concl, "reference_h": REFERENCE_H, "temoins": temoins,
            "aa": [e for e in essais if e.get("type") == "aa"], "comparaisons_indecises": ind,
            "porte0": verdict_porte0(essais),
            # (21/11) le plafond épinglé et sa confirmation A/B/B/A (charge/plafond_epinglage.py) : la dernière ligne par grille
            "plafond_epingle": list({e.get("grille"): e for e in essais if e.get("type") == "plafond_epingle"}.values())}


# (porte 0 du moonshot, écrit avant la séance ; banc/plan-moonshot-19-11.md § 3) un candidat PASSE la porte si son plus haut
# débit tenu (mêmes seuils que les séances ×30, essais de recherche seulement) est au moins 1,8 fois le plafond du 26B (535/min
# tenu le 20/11, deux FP8 sous MPS, MTP 3 : mesures/sglang-w4-20-11.md), son contrôle du texte passé (servir.sh le rend
# bloquant : un candidat servi l'a passé). Il ÉCHOUE si un essai saturé (ou planté) au critère ou en dessous borne son plafond
# sous le critère. En BF16, un échec avec un tenu d'au moins 1,4 fois le 26B est INDÉCIS (hypothèse exploratoire : le FP8 en
# ligne, non joué, pourrait le relever ou non ; à rejouer avant d'écarter). Le témoin du 26B rejoué dans la séance est dit à
# côté ; (relecture de Sol du 20/11, P0) s'il SATURE lui-même à 535/min, la machine n'est pas celle de la référence : aucun
# candidat n'« échoue » alors, l'échec devient « indécis (machine) » (un « passe » reste un passe : la machine était plus
# lente, pas plus rapide).
PORTE0_REFERENCE_PAR_MIN = 535
PORTE0_CRITERE = 1.8
PORTE0_INDECIS_BF16 = 1.4


def verdict_porte0(essais: list[dict]) -> dict | None:
    """Par candidat (une ligne par configuration), le verdict de la porte 0 ; None si aucun essai de candidat."""
    cand = [e for e in essais if e.get("type") == "essai" and e.get("modele") in CANDIDATS and e.get("mode", "moteur") == "moteur"]
    if not cand:
        return None
    seuil = int(math.ceil(PORTE0_CRITERE * PORTE0_REFERENCE_PAR_MIN))
    t26 = [e for e in essais if e.get("type") == "essai" and est_temoin(e) and e.get("modele", MODELE_DEFAUT) == MODELE_DEFAUT]
    temoin = {"essais": [(e.get("temoin"), e["debit"], e["etat"]) for e in t26]}
    lent = any(_classe(e["etat"]) == SATURE for e in t26)
    # (relecture de Sol de l'essai LFM2, 21/11, bloquant 1) un témoin présent mais jamais TENU (interrompu, chauffe
    # insuffisante, bridé, planté) ne valide pas la machine : aucun échec n'est prononcé (« indecis_temoin ») ; sans
    # aucun témoin dans la séance, la référence du 20/11 sert comme avant
    non_valide = bool(t26) and not lent and not any(_classe(e["etat"]) == TENU for e in t26)
    temoin["note"] = ("aucun témoin du 26B dans la séance : référence du 20/11" if not t26 else
                      "le 26B SATURE à son débit de référence sur cette machine : machine plus lente que le 20/11 (rapport compté sur 535)"
                      if lent else "le témoin du 26B n'a jamais TENU (interrompu, ambigu ou planté) : machine non validée, aucun échec prononcé"
                      if non_valide else "le 26B tient son débit de référence sur cette machine")
    out = {"reference_par_min": PORTE0_REFERENCE_PAR_MIN, "critere": PORTE0_CRITERE, "seuil_par_min": seuil, "temoin_26b": temoin,
           "candidats": []}
    par: dict = {}
    for e in cand:
        if est_temoin(e) or est_abab(e):
            continue
        par.setdefault(e["config"], {"modele": e["modele"], "poids": e.get("poids"), "n": e.get("n"), "mps": e.get("mps"), "essais": []})["essais"].append((e["debit"], e["etat"]))
    for nom, x in par.items():
        h = plus_haut_tenu(x["essais"])
        t = h["tenu"]
        r = round(t / PORTE0_REFERENCE_PAR_MIN, 3) if t else None
        bas = [d for d, c in x["essais"] if _classe(c) in (SATURE, PLANTAGE) and d <= seuil and (not t or d > t)]
        if t and t >= seuil:
            v = "passe"
        elif bas or (h["rejete_au_dessus"] and h["rejete_au_dessus"] <= seuil):
            v = ("indecis_machine" if lent else "indecis_temoin" if non_valide else
                 "indecis_bf16" if x["poids"] == "bf16" and r and r >= PORTE0_INDECIS_BF16 else "echoue")
        else:
            v = "indecis"
        out["candidats"].append({"config": nom, **{k: x[k] for k in ("modele", "poids", "n", "mps")}, "tenu_par_min": t,
                                 "forme": "au moins" if t and h["borne_basse"] else "", "rapport_26b": r,
                                 "sature_au_dessus": h["rejete_au_dessus"], "essais": x["essais"], "verdict": v})
    out["porte"] = ("ouverte" if any(c["verdict"] == "passe" for c in out["candidats"]) else
                    "indécise" if any(c["verdict"].startswith("indecis") for c in out["candidats"]) else "fermée")
    return out


def comparaisons_indecises(essais: list[dict]) -> str | None:
    """La raison pour laquelle les comparaisons de la séance sont indécises : des paires A/A (lignes « aa ») à l'effet
    d'ordre « suspect » ou « inexploitable » ; None sinon."""
    # (seconde relecture de Sol, P1) aussi des paires INTERROMPUES ou dont une seule est inexploitable, et les paires
    # d'ouverture restées incomplètes après leur reprise (ligne « aa_ouverture », complet faux)
    def mauvaise(a):
        eff = a.get("effet_ordre") or {}
        return (eff.get("verdict") in ("suspect", "inexploitable") or a.get("interrompu") or "inexploitable" in (eff.get("paires") or []))
    mauvais = [f"paires A/A {a.get('configs')} à {a.get('debit')}/min : effet d'ordre {(a.get('effet_ordre') or {}).get('verdict')}"
               + (f", interrompues ({a['interrompu']})" if a.get("interrompu") else "")
               for a in essais if a.get("type") == "aa" and mauvaise(a)
               and a.get("t") not in {r.get("ref") for r in essais if r.get("type") == "aa_remplacee"}]
    mauvais += [f"paires A/A d'ouverture incomplètes après {a.get('tentatives')} tentatives"
                for a in essais if a.get("type") == "aa_ouverture" and a.get("complet") is False]
    return "; ".join(mauvais) if mauvais else None


def texte_resume(r: dict) -> str:
    L = ["== atelier ×30 (exploratoire : rejeu sans robots ; le rejeu ne valide jamais la qualité)"]
    L.append(f"  {'configuration':30} {'poids':6} {'n':>2} {'mps':>3} {'mtp':>3} {'confirmé':>9} {'×N':>6} {'provisoire':>12} {'$/1000':>7}  qualité (de cette configuration)")
    for l in r["lignes"]:
        q = l.get("qualite") or {}
        qs = (q.get("verdict") or "non mesurée") + (f" ({q.get('ecart_points'):+} pts, IC95 {q.get('ic95_points')})" if q.get("ecart_points") is not None else "")
        pv = f"{l['forme'] + ' ' if l['forme'] else ''}{l['provisoire_par_min']}" if l.get("provisoire_par_min") else "—"
        L.append(f"  {l['config']:30} {l['poids'] or '':6} {l['n'] or '':>2} {l['mps'] if l['mps'] is not None else '':>3} "
                 f"{l['mtp'] if l['mtp'] is not None else '':>3} {l['confirme_par_min'] or '—':>9} {l['x'] or '—':>6} {pv:>12} "
                 f"{l['cout_carte_1000_usd'] or '—':>7}  {qs}" + ("  [comparaison indécise]" if l.get("comparaison") == "indécise" else ""))
    if r.get("comparaisons_indecises"):
        L.append(f"  COMPARAISONS INDÉCISES : {r['comparaisons_indecises']} (l'effet d'ordre n'est pas levé)")
    L.append(f"  base confirmée : {r.get('base')} ; meilleur provisoire : {r.get('provisoire')}")
    for a in r.get("abab") or []:
        L.append(f"  A/B/A/B {a.get('candidat')} contre {a.get('base', {}).get('config')} à {a.get('debit')}/min : {a.get('decision', {}).get('verdict')} ({a.get('passages')})")
    for a in r.get("aa") or []:
        L.append(f"  paires A/A {a.get('configs')} à {a.get('debit')}/min : effet d'ordre {(a.get('effet_ordre') or {}).get('verdict')} "
                 f"({(a.get('effet_ordre') or {}).get('paires')})")
    for t in r.get("temoins") or []:
        c = t.get("comparaison") or {}
        L.append(f"  témoin {t.get('moment')} {t.get('config')} à {t.get('debit')}/min : {t.get('mesures')} ; "
                 + (("ALERTE : " + "; ".join(c.get("raisons") or [])) if c.get("alerte") else f"écarts {c.get('ecarts')} (sous {100 * SEUIL_TEMOIN:.0f} %)" if c else "première mesure"))
    if r.get("endurances"):
        L.append("  -- endurance (debug-mps : un facteur changé à la fois depuis la référence MPS + MTP 3 + hôte 400 Gio ; 15 min)")
        for v in r["endurances"]:
            L.append(f"  {v['config']:30} [{(v.get('identite') or '')[:8]}] mps {v.get('mps')} n {v.get('n')} mtp {v.get('mtp')} "
                     f"à {v.get('debit')}/min : {texte_endurance(v)}")
    p0 = r.get("porte0")
    if p0:
        L.append(f"  -- PORTE 0 DU MOONSHOT : un candidat passe à ≥ ×{p0['critere']:g} du 26B ({p0['reference_par_min']}/min, "
                 f"soit ≥ {p0['seuil_par_min']}/min) ; témoin du 26B : {p0['temoin_26b']['note']} {p0['temoin_26b']['essais']}")
        for c in p0["candidats"]:
            L.append(f"  {c['config']:30} {c['modele']} {c['poids']} ×{c['n']} mps {c['mps']} : tenu {c['forme'] + ' ' if c['forme'] else ''}"
                     f"{c['tenu_par_min']}/min (×{c['rapport_26b']} du 26B), saturé au-dessus {c['sature_au_dessus']} : {c['verdict'].upper()} {c['essais']}")
        L.append(f"  PORTE 0 : {p0['porte'].upper()} (exploratoire : trajectoires du professeur imposées ; ne valide ni la qualité ni la capacité finale)")
    for pe in r.get("plafond_epingle") or []:
        pl, ab = pe.get("plafond_epingle") or {}, pe.get("abab") or {}
        L.append(f"  -- PLAFOND ÉPINGLÉ ({pe.get('grille')}) : recherche {[(x.get('debit'), x.get('classe')) for x in pe.get('recherche') or []]} : "
                 f"tenu {pl.get('tenu')}/min, saturé au-dessus {pl.get('sature_au_dessus')}")
        L.append(f"  A/B/B/A à {ab.get('palier')}/min (A sans épinglage, B épinglé) : {str(ab.get('verdict')).upper()} ({ab.get('raison')}) "
                 f"{ab.get('passages')}" + (f" ; arrêt : {pe.get('arret')}" if pe.get("arret") else ""))
        L.append(f"  ({pe.get('nature')})")
    L.append(f"  robots (nos journaux) : {r['robots']['total_usd']} $ sur {r['robots']['plafond_usd']} $")
    L.append(f"  CONCLUSION : {r['conclusion']['texte']}")
    L.append(f"  {r['conclusion']['avertissement']}")
    return "\n".join(L) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("config"); a.add_argument("fichier")
    a = s.add_parser("args"); a.add_argument("fichier")
    a = s.add_parser("place"); a.add_argument("fichier"); a.add_argument("--consomme-gio", type=float)
    a = s.add_parser("place_reelle"); a.add_argument("vllm_log")
    a = s.add_parser("connecteur"); a.add_argument("vllm_logs", nargs="+")
    a = s.add_parser("consomme_w4a16"); a.add_argument("dossier"); a.add_argument("--mtp", default="")
    a = s.add_parser("calibration"); a.add_argument("enreg"); a.add_argument("sortie"); a.add_argument("--n", type=int, default=256)
    a.add_argument("--longueur", type=int, default=2048)
    a = s.add_parser("echeance"); a.add_argument("debut", type=float); a.add_argument("prix", type=float); a.add_argument("reserve", type=float)
    a = s.add_parser("depense"); a.add_argument("echeance_json")
    a = s.add_parser("qualite"); a.add_argument("calme_4b"); a.add_argument("calme_fp8"); a.add_argument("--sortie")
    a = s.add_parser("robots"); a.add_argument("dossiers", nargs="+")
    a = s.add_parser("cle_qualite"); a.add_argument("config"); a.add_argument("modele"); a.add_argument("commit")
    a = s.add_parser("empreinte_modele"); a.add_argument("dossier")
    a = s.add_parser("identite_complete"); a.add_argument("modele"); a.add_argument("--commit", default=""); a.add_argument("--sortie")
    a = s.add_parser("vider_cache"); a.add_argument("instances", nargs="+"); a.add_argument("--drainage-max-s", type=float, default=120)
    a.add_argument("--moteur", default="vllm", choices=["vllm", "sglang"])
    a = s.add_parser("controle_texte"); a.add_argument("instances", nargs="+"); a.add_argument("--souple", action="store_true")
    a = s.add_parser("memoire_hote"); a.add_argument("--etiquette", default=""); a.add_argument("--journal", default="")
    a = s.add_parser("fraction_sglang"); a.add_argument("--statique-gio", type=float, required=True)
    a.add_argument("--libre-gio", type=float); a.add_argument("--faux-carte", default="")
    a = s.add_parser("champ"); a.add_argument("fichier"); a.add_argument("cle")   # une clé d'une configuration validée
    a = s.add_parser("cout_disque"); a.add_argument("location"); a.add_argument("--depuis", type=float, required=True)
    a = s.add_parser("resume"); a.add_argument("atelier"); a.add_argument("--prix-h", type=float, required=True)
    a.add_argument("--sortie")
    # (porte 0) un champ d'un candidat (« depot », « revision »…, ou « snapshot » avec --hf-home), la liste, le dossier du
    # rejeu d'une configuration, le contrôle bloquant d'une conversion
    a = s.add_parser("candidat"); a.add_argument("nom"); a.add_argument("champ"); a.add_argument("--hf-home", default="")
    a = s.add_parser("candidats")
    a = s.add_parser("dossier_rejeu"); a.add_argument("fichier"); a.add_argument("--w", default=os.environ.get("W", "/workspace"))
    a = s.add_parser("controle_conversion"); a.add_argument("manifeste"); a.add_argument("--recoupement", default="")
    a.add_argument("--sans-recoupement", action="store_true")
    x = p.parse_args()
    try:
        if x.cmd == "config":
            print(json.dumps(lire_config(x.fichier), ensure_ascii=False))
        elif x.cmd == "args":
            print("\n".join(args_instance(lire_config(x.fichier))))
        elif x.cmd == "place":
            r = place_memoire(lire_config(x.fichier), x.consomme_gio)
            print(json.dumps(r, ensure_ascii=False))
            sys.exit(0 if r["tient"] else 1)
        elif x.cmd == "place_reelle":
            print(json.dumps(place_reelle(x.vllm_log)))
        elif x.cmd == "connecteur":
            r = connecteur(x.vllm_logs)
            print(json.dumps(r, ensure_ascii=False))
            sys.exit(1 if r["present"] else 0)
        elif x.cmd == "consomme_w4a16":
            o = sum(os.path.getsize(f) for f in glob.glob(os.path.join(x.dossier, "*.safetensors")))
            m = sum(os.path.getsize(f) for f in glob.glob(os.path.join(x.mtp, "**", "*.safetensors"), recursive=True)) if x.mtp else 0
            print(consomme_w4a16(o, m))
        elif x.cmd == "calibration":
            print(json.dumps(calibration(x.enreg, x.sortie, x.n, x.longueur), ensure_ascii=False))
        elif x.cmd == "echeance":
            print(json.dumps(echeance(x.debut, x.prix, x.reserve)))
        elif x.cmd == "depense":
            import time
            print(json.dumps(depense(json.load(open(x.echeance_json)), time.time())))
        elif x.cmd == "qualite":
            r = qualite(x.calme_4b, x.calme_fp8)
            if x.sortie:
                json.dump(r, open(x.sortie, "w"), ensure_ascii=False, indent=1)
            print(json.dumps(r, ensure_ascii=False))
        elif x.cmd == "cle_qualite":
            # (v10) la MÊME identité complète que servir.sh (contenu des poids, adaptateur, MTP, code, dépendances, pilote)
            print(identite(empreinte(lire_config(x.config)), x.modele, identite_complete(x.modele, x.commit)["empreinte"], x.commit))
        elif x.cmd == "identite_complete":
            r = identite_complete(x.modele, x.commit)
            if x.sortie:
                json.dump(r, open(x.sortie, "w"), ensure_ascii=False, indent=1)
            print(r["empreinte"])
        elif x.cmd == "fraction_sglang":
            libre = x.libre_gio if x.libre_gio is not None else libre_simulee_gio(x.faux_carte)
            print(json.dumps({"fraction": fraction_sglang(x.statique_gio, libre), "libre_gio": libre, "statique_gio": x.statique_gio}))
        elif x.cmd == "champ":
            print(lire_config(x.fichier).get(x.cle, ""))
        elif x.cmd == "controle_texte":
            r = controle_texte(x.instances, souple=x.souple)
            print(json.dumps(r, ensure_ascii=False))
            sys.exit(0 if r["ok"] else 1)
        elif x.cmd == "vider_cache":
            r = vider_cache(x.instances, x.drainage_max_s, moteur=x.moteur)
            print(json.dumps(r, ensure_ascii=False))
            sys.exit(0 if r["ok"] else 1)
        elif x.cmd == "memoire_hote":
            r = {**memoire_hote(), "etiquette": x.etiquette}
            if x.journal:
                with open(x.journal, "a") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(json.dumps(r, ensure_ascii=False))
        elif x.cmd == "cout_disque":
            import time
            m = json.load(open(x.location))
            print(json.dumps({"instance": m.get("id"), **cout_disque_conserve(m.get("stockage_go_mois"), m.get("disque_go"), x.depuis, time.time())}, ensure_ascii=False))
        elif x.cmd == "empreinte_modele":
            print(empreinte_modele(x.dossier))
        elif x.cmd == "candidat":
            if x.nom not in CANDIDATS:
                raise ErreurConfig(f"candidat inconnu : {x.nom} ({', '.join(sorted(CANDIDATS))})")
            print(snapshot_candidat(x.nom, x.hf_home) if x.champ == "snapshot" else CANDIDATS[x.nom][x.champ])
        elif x.cmd == "candidats":
            print(" ".join(sorted(CANDIDATS)))
        elif x.cmd == "dossier_rejeu":
            print(dossier_rejeu(lire_config(x.fichier), x.w))
        elif x.cmd == "controle_conversion":
            rc = json.load(open(x.recoupement)) if x.recoupement and os.path.exists(x.recoupement) else None
            r = controle_conversion(json.load(open(x.manifeste)), rc, exiger_recoupement=not x.sans_recoupement)
            print(json.dumps(r, ensure_ascii=False))
            sys.exit(0 if r["ok"] else 1)
        elif x.cmd == "robots":
            print(json.dumps(cout_robots(x.dossiers), ensure_ascii=False))
        elif x.cmd == "resume":
            r = resume(x.atelier, x.prix_h)
            if x.sortie:
                json.dump(r, open(x.sortie + ".json", "w"), ensure_ascii=False, indent=1, default=str)
                open(x.sortie + ".txt", "w").write(texte_resume(r))
            print(texte_resume(r), end="")
    except (ErreurConfig, ValueError) as e:
        print(f"REFUS : {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
