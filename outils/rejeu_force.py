"""Rejeu forcé : l'équivalence numérique d'une marche, token par token (protocole §8, kernel-plan section 5, niveau 3).

On redonne à vLLM 0.32.0 des appels enregistrés (prompt et tokens générés, format dans la note
`format-rejeu.md` des notes partagées d'E2) et on le force à émettre exactement les tokens enregistrés, en
**décodage** : le prompt passe par le préremplissage, puis chaque token généré passe un par un par le kernel de
décodage. vLLM rend à chaque pas les vraies probabilités (20 meilleurs tokens et le token forcé), calculées sur
la distribution non modifiée. On compare deux rejeux (la base et une marche) position par position.

Options de vLLM 0.32.0, lues à la source (`~/.cache/agent-sous-charge/sources/vllm-v0.32.0/vllm`) :
- `enable_trace_replay=True` au démarrage (`config/model.py`, l. 302 ; `--enable-trace-replay`) : réserve un tampon
  de traces par requête ; sans lui, une requête avec trace est refusée (`v1/engine/input_processor.py`, l. 213).
- **Model Runner V2 obligatoire** (`config/vllm.py`, `_verify_trace_replay_config`) : on pose
  `VLLM_USE_V2_MODEL_RUNNER=1` pour qu'un repli silencieux sur V1 devienne une erreur.
- `SamplingParams.trace_decode_token_ids` (`sampling_params.py`, l. 443) : l'échantillonneur écrase le token tiré par
  celui de la trace **avant** de calculer les log-probabilités (`v1/worker/gpu/sample/sampler.py`, l. 127-130).
  `max_tokens` est ramené à la longueur de la trace (`input_processor.py`, l. 255-270).
- Refusés avec une trace (`_validate_trace_replay`, l. 1092-1150) : n ≠ 1, `prompt_logprobs`, décodage spéculatif,
  sorties structurées, détection de répétition, budget de réflexion, `bad_words`.
- **L'API HTTP n'expose pas la trace** (aucun champ dans `entrypoints/`) : le rejeu passe par le moteur hors ligne
  `vllm.LLM`, carte libre (service HTTP arrêté).
- `logprobs = 20` (le plafond par défaut, `max_logprobs`), `logprobs_mode` par défaut `raw_logprobs` (avant
  température) ; température 0.
- **`num_splits`** : il n'y a pas d'option qui le fixe partout. FlashAttention le borne par
  `attention_config.flash_attn_max_num_splits_for_cuda_graph` (32 par défaut) seulement dans les graphes CUDA
  complets ; hors graphes, l'heuristique du kernel choisit (`v1/attention/backends/flash_attn.py`, l. 850-863).
  Seul `VLLM_BATCH_INVARIANT=1` le met à 1 partout, mais il change aussi les multiplications de matrices et
  annulerait le bruit « lot de 1 contre lot de 32 » : on ne l'utilise pas. On fixe la borne à 1 dans les deux
  configurations comparées (`CONFIGS`) : les pas de décodage pur, capturés en graphes, sont alors à une découpe ;
  les pas mêlés à un préremplissage gardent l'heuristique, et leur bruit est dans le seuil.

Le seuil (règle d'acceptation, `juger`) : le plus grand de trois bruits de la base, mesurés par le même outil
(lot de 1 contre lot de 32, deux passages identiques, deux découpages du préremplissage).

Utilisation (sur la machine, venv de vLLM ; `juger` tourne partout, bibliothèque standard seulement) :
  python outils/rejeu_force.py rejouer --entree conversations.jsonl --config base --lot 32 --sortie base-a.jsonl
  python outils/rejeu_force.py juger --base base-a.jsonl --candidat fp8.jsonl \\
      --bruit base-b.jsonl base-lot1.jsonl base-decoupe.jsonl --sortie verdict.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pathlib
import random
import sys
from dataclasses import dataclass, field

TOP = 20
MARGE_FRANCHE = 1.0      # désaccord « franc » : la base donnait plus d'un nat d'avance à son premier choix
FACTEUR = 1.5            # même tolérance que le niveau 1 (section 5) : 1,5 fois le bruit de la référence
STATS = ("kl_moyenne", "kl_p99", "dlogp_moyenne", "dlogp_p99", "desaccord")
PLANCHER = {"kl_moyenne": 1e-7, "kl_p99": 1e-6, "dlogp_moyenne": 1e-5, "dlogp_p99": 1e-4, "desaccord": None}

# Configurations du moteur hors ligne : celles de pod/servir-gemma-outils-figes.sh, sans le cache sur l'hôte
# (une copie d'octets, sans effet sur les nombres) ni le serveur HTTP.
_BASE = dict(
    model="google/gemma-4-31B-it", revision="842da3794eaa0b77d5f08bae87a17459d91ff475", quantization="fp8",
    max_model_len=32768, gpu_memory_utilization=0.92, enable_prefix_caching=True,
    limit_mm_per_prompt={"image": 0, "audio": 0}, max_num_batched_tokens=4096, max_num_seqs=32,
    enable_trace_replay=True, max_logprobs=TOP, seed=0,
    attention_config={"flash_attn_max_num_splits_for_cuda_graph": 1},
)
CONFIGS = {
    "base": dict(_BASE),
    "base-decoupe": dict(_BASE, max_num_batched_tokens=8192),   # le premier appel (≈ 5 700 tokens) en un morceau
    "fp8": dict(_BASE, kv_cache_dtype="fp8"),
    "moteur": dict(_BASE, limit_mm_per_prompt={"image": 0, "audio": 0, "video": 0}),
    # Marches avancées du cache (banc/kernel-plan.md, section 2.9) : INT4 par token et par tête (Hadamard, TRITON_ATTN,
    # choisi par vLLM) et NVFP4 (FlashInfer, chemin FA2 sur SM90). Comparées au FP8 comme au cache BF16.
    "int4": dict(_BASE, kv_cache_dtype="int4_per_token_head"),
    "nvfp4": dict(_BASE, kv_cache_dtype="nvfp4",
                  attention_config=dict(_BASE["attention_config"], backend="FLASHINFER")),
    # Poids en 4 bits (section 2.11) : le point de contrôle QAT de Google, int4 en groupes de 32, compressed-tensors ;
    # pas de quantification à la volée. Même tokenizer : les traces de la base se rejouent telles quelles.
    # La voie du kernel (banc/kernel-plan.md, section 2.16). « fp8-pages32 » : le noyau FA4 SM90 FP8 corrigé, pages de 32
    # pour les têtes de 512, blocs de 16 (plus petit commun multiple 32) ; il exige le greffon dès le lancement du
    # processus (PYTHONPATH=kernel/fa4_fp8_pages/greffon, AGENT_FA4_FP8_PAGE=32, AGENT_FA4_CUTE_DIR=copie corrigée).
    # Il se juge contre « fp8 » (pages de 64, le même calcul) : il doit être équivalent.
    "fp8-pages32": dict(_BASE, kv_cache_dtype="fp8", block_size=16, env_requis={"AGENT_FA4_FP8_PAGE": "32"}),
    # Le point d'arrêt n°1 : le FP8 par Triton, blocs de 16, sans kernel.
    "fp8-triton": dict(_BASE, kv_cache_dtype="fp8", block_size=16,
                       attention_config=dict(_BASE["attention_config"], backend="TRITON_ATTN")),
    "qat-w4a16": {**{k: v for k, v in _BASE.items() if k != "quantization"},
                  "model": "google/gemma-4-31B-it-qat-w4a16-ct",
                  "revision": "52f3f65bc7a02d555763bc923bd1d9094898219d"},
    # Piste f1 (banc/f1-recalcul-frontieres.md) : les couches glissantes gardent leur état à chaque bloc de 32, pas
    # seulement à la fin du prompt ; les appels suivants reprennent sur les tokens générés. Les vagues de `rejouer`
    # (appel k après appel k−1) font servir ces blocs-là depuis le cache. Se juge contre « moteur ».
    "moteur-retention32": dict(_BASE, limit_mm_per_prompt={"image": 0, "audio": 0, "video": 0},
                               prefix_cache_retention_interval=32),
}

ALIAS = {"base-8192": "base-decoupe"}   # nom employé par la séance d'E2 du 09/11


def resoudre_config(arg):
    """Un nom de CONFIGS, un fichier JSON existant, ou un chemin `…/<nom>.json` dont le nom est dans CONFIGS (la séance
    du 09/11 passait `outils/rejeu/fp8.json`, absent du dépôt : l'étape a été perdue)."""
    nom = ALIAS.get(arg, arg)
    if nom in CONFIGS:
        return nom
    p = pathlib.Path(arg)
    if p.is_file():
        return json.loads(p.read_text())
    tige = ALIAS.get(p.stem, p.stem)
    if tige in CONFIGS:
        print(f"configuration {arg} absente : prise dans CONFIGS sous le nom {tige}", file=sys.stderr)
        return tige
    raise ValueError(f"configuration inconnue : {arg} (noms : {', '.join(CONFIGS)})")


# ------------------------------------------------------------------------------------------- entrées et sorties
@dataclass
class Appel:
    conv: str
    appel: int
    prompt: list[int]
    trace: list[int]
    i: int | None = None   # rang dans l'accord glouton (entrée faite par vers_rejeu)


def lire_appels(chemin, n_conv=None):
    """Lit le fichier d'E2 ; rend (en-tête, appels rangés par conversation puis par numéro d'appel)."""
    entete, appels = None, []
    for i, ligne in enumerate(pathlib.Path(chemin).read_text(encoding="utf-8").splitlines()):
        if not ligne.strip():
            continue
        x = json.loads(ligne)
        if x.get("type") == "entete":
            entete = x
            continue
        if x.get("type") != "appel":
            raise ValueError(f"ligne {i + 1} : type inconnu {x.get('type')!r}")
        if not x["token_ids"]:
            raise ValueError(f"ligne {i + 1} : token_ids vide")
        appels.append(Appel(x["conv"], int(x["appel"]), list(x["prompt_token_ids"]), list(x["token_ids"]), x.get("i")))
    if entete is None:
        raise ValueError("pas d'en-tête (première ligne de type 'entete')")
    convs = sorted({a.conv for a in appels})
    if n_conv is not None:
        garde = set(convs[:n_conv])
        appels = [a for a in appels if a.conv in garde]
    appels.sort(key=lambda a: (a.conv, a.appel))
    vus = {}
    for a in appels:
        if a.appel != vus.get(a.conv, -1) + 1:
            raise ValueError(f"{a.conv} : appels non consécutifs ({vus.get(a.conv)} puis {a.appel})")
        vus[a.conv] = a.appel
    return entete, appels


def vagues(appels):
    """La k-ième vague contient le k-ième appel de chaque conversation : une conversation est rejouée dans l'ordre,
    et son historique est servi par le cache du préfixe comme au service."""
    par = {}
    for a in appels:
        par.setdefault(a.appel, []).append(a)
    return [par[k] for k in sorted(par)]


# ------------------------------------------------------------------------------------------- moteurs
class MoteurVLLM:
    """Le vrai moteur, sur la machine. `config` : un nom de CONFIGS ou un dictionnaire de paramètres de vllm.LLM."""

    def __init__(self, config):
        os.environ.setdefault("VLLM_USE_V2_MODEL_RUNNER", "1")
        from vllm import LLM  # noqa: PLC0415  (absent sur le Mac)
        self.config = dict(CONFIGS[config]) if isinstance(config, str) else dict(config)
        kw = dict(self.config)
        verifier_env(kw.pop("env_requis", None))
        self.llm = LLM(kw.pop("model"), **kw)

    def rejouer(self, appels):
        from vllm import SamplingParams  # noqa: PLC0415
        from vllm.inputs import TokensPrompt  # noqa: PLC0415
        prompts = [TokensPrompt(prompt_token_ids=a.prompt) for a in appels]
        params = [SamplingParams(temperature=0.0, max_tokens=len(a.trace), logprobs=TOP, ignore_eos=True,
                                 detokenize=False, skip_special_tokens=False, trace_decode_token_ids=a.trace)
                  for a in appels]
        sorties = self.llm.generate(prompts, params, use_tqdm=False)
        res = []
        for a, s in zip(appels, sorties):
            o = s.outputs[0]
            pas = []
            for tok, d in zip(o.token_ids, o.logprobs or []):
                top = sorted(((int(t), float(lp.logprob)) for t, lp in d.items()), key=lambda x: -x[1])
                pas.append((float(d[tok].logprob), top[:TOP + 1]))
            res.append((list(o.token_ids), pas))
        return res


def verifier_env(requis):
    """Une configuration qui exige un greffon chargé au lancement (sitecustomize) : l'environnement doit déjà y être."""
    manque = {k: v for k, v in (requis or {}).items() if os.environ.get(k) != v}
    if manque:
        raise RuntimeError(f"configuration à lancer avec l'environnement {manque} posé avant Python (greffon)")


class FauxMoteur:
    """Faux moteur pour les tests à sec : des distributions fixées par (conversation, appel, position), plus un bruit
    propre à chaque passage (`graine`) et, au besoin, un vrai écart systématique (`ecart`, le même à chaque passage).
    Il rend exactement ce que rend MoteurVLLM : tokens émis, et pour chaque pas (log-proba du token forcé, top)."""

    def __init__(self, vocab=64, echelle=3.0, bruit=0.01, ecart=0.0, graine=0, perdre_trace=False):
        self.vocab, self.echelle, self.bruit, self.ecart, self.graine = vocab, echelle, bruit, ecart, graine
        self.perdre_trace = perdre_trace
        self.config = dict(faux=True, vocab=vocab, bruit=bruit, ecart=ecart, graine=graine)

    @staticmethod
    def _rng(*cle):
        return random.Random(int(hashlib.sha256(repr(cle).encode()).hexdigest()[:16], 16))

    def _logprobs(self, conv, appel, pos):
        r0 = self._rng("vrai", conv, appel, pos)
        z = [r0.gauss(0, 1) * self.echelle for _ in range(self.vocab)]
        if self.ecart:
            re = self._rng("ecart", conv, appel, pos)
            z = [v + re.gauss(0, self.ecart) for v in z]
        if self.bruit:
            rb = self._rng("bruit", self.graine, conv, appel, pos)
            z = [v + rb.gauss(0, self.bruit) for v in z]
        m = max(z)
        lse = m + math.log(sum(math.exp(v - m) for v in z))
        return [v - lse for v in z]

    def rejouer(self, appels):
        res = []
        for a in appels:
            emis = list(a.trace) if not self.perdre_trace else [(t + 1) % self.vocab for t in a.trace]
            pas = []
            for pos, tok in enumerate(a.trace):
                lp = self._logprobs(a.conv, a.appel, pos)
                t = tok % self.vocab
                top = sorted(enumerate(lp), key=lambda x: -x[1])[:TOP]
                if all(i != t for i, _ in top):
                    top.append((t, lp[t]))
                pas.append((lp[t], top))
            res.append((emis, pas))
        return res


def rejouer(moteur, appels, lot, sortie=None, entete=None):
    """Rejoue les appels par vagues, `lot` requêtes à la fois ; écrit (si `sortie`) et rend la liste des résultats."""
    lignes = []
    for vague in vagues(appels):
        for i in range(0, len(vague), lot):
            paquet = vague[i:i + lot]
            for a, (emis, pas) in zip(paquet, moteur.rejouer(paquet)):
                lignes.append(dict(type="rejeu", conv=a.conv, appel=a.appel, n=len(pas),
                                   egal_trace=(emis == a.trace and len(pas) == len(a.trace)),
                                   forces=[p[0] for p in pas], top=[p[1] for p in pas]))
                if a.i is not None:
                    lignes[-1]["i"] = a.i
    tete = dict(type="entete_rejeu", lot=lot, config=getattr(moteur, "config", None),
                source=entete, appels=len(lignes))
    if sortie is not None:
        with open(sortie, "w", encoding="utf-8") as f:
            f.write(json.dumps(tete, ensure_ascii=False) + "\n")
            for l in lignes:
                f.write(json.dumps(l) + "\n")
    return [tete] + lignes


def lire_rejeu(chemin_ou_lignes):
    lignes = chemin_ou_lignes if isinstance(chemin_ou_lignes, list) else [
        json.loads(l) for l in pathlib.Path(chemin_ou_lignes).read_text().splitlines() if l.strip()]
    tete = lignes[0]
    return tete, {(l["conv"], l["appel"]): l for l in lignes[1:]}


# ------------------------------------------------------------------------------------------- comparaison
def _completer(d, union):
    """Distribution sur l'union des deux tops, plus un reste : un token absent du top de cette distribution reçoit
    au plus la proba du dernier de son top, et au plus une part égale du reste (sinon la KL n'est pas définie)."""
    connus = {t: math.exp(lp) for t, lp in d}
    reste = max(0.0, 1.0 - sum(connus.values()))
    manquants = [t for t in union if t not in connus]
    plus_petit = min(connus.values()) if connus else 0.0
    part = min(plus_petit, reste / (len(manquants) + 1)) if manquants else 0.0
    p = {t: connus.get(t, part) for t in union}
    p[None] = max(0.0, reste - part * len(manquants))
    return p


def kl(top_p, top_q, eps=1e-12):
    union = {t for t, _ in top_p} | {t for t, _ in top_q}
    p, q = _completer(top_p, union), _completer(top_q, union)
    return max(0.0, sum(pi * math.log(max(pi, eps) / max(q[t], eps)) for t, pi in p.items() if pi > 0))


@dataclass
class Comparaison:
    """Mesures par token, rangées par conversation (pour le rééchantillonnage)."""
    par_conv: dict = field(default_factory=dict)    # conv -> liste de (kl, |Δlogp|, désaccord, marge base)
    extremes: list = field(default_factory=list)
    traces_perdues: int = 0
    appels: int = 0

    def tokens(self, convs=None):
        for c in (self.par_conv if convs is None else convs):
            yield from self.par_conv.get(c, ())


def comparer(base, autre):
    """base, autre : chemins ou listes rendues par `rejouer`. Compare les appels présents dans les deux."""
    _, a = lire_rejeu(base)
    _, b = lire_rejeu(autre)
    cmp = Comparaison()
    for cle in sorted(set(a) & set(b)):
        x, y = a[cle], b[cle]
        cmp.appels += 1
        if not (x["egal_trace"] and y["egal_trace"]) or x["n"] != y["n"]:
            cmp.traces_perdues += 1
            continue
        liste = cmp.par_conv.setdefault(cle[0], [])
        for pos in range(x["n"]):
            tp, tq = x["top"][pos], y["top"][pos]
            k = kl(tp, tq)
            dlp = abs(x["forces"][pos] - y["forces"][pos])
            top1_p = max(tp, key=lambda z: z[1])
            top1_q = max(tq, key=lambda z: z[1])
            tri = sorted((v for _, v in tp), reverse=True)
            marge = tri[0] - tri[1] if len(tri) > 1 else float("inf")
            des = top1_p[0] != top1_q[0]
            liste.append((k, dlp, des, marge))
            cmp.extremes.append((k, cle[0], cle[1], pos, des, marge))
    cmp.extremes = sorted(cmp.extremes, reverse=True)[:20]
    return cmp


def _quantile(v, q):
    if not v:
        return 0.0
    v = sorted(v)
    return v[min(len(v) - 1, int(math.ceil(q * len(v))) - 1)]


def statistiques(cmp, convs=None):
    ks, ds, des, francs, n = [], [], 0, 0, 0
    for k, d, x, marge in cmp.tokens(convs):
        ks.append(k)
        ds.append(d)
        des += x
        francs += x and marge > MARGE_FRANCHE
        n += 1
    return dict(tokens=n, kl_moyenne=sum(ks) / n if n else 0.0, kl_p99=_quantile(ks, 0.99),
                dlogp_moyenne=sum(ds) / n if n else 0.0, dlogp_p99=_quantile(ds, 0.99),
                desaccord=des / n if n else 0.0, desaccords_francs=francs)


def _plancher(stat, n_tokens):
    p = PLANCHER[stat]
    return 1.0 / max(1, n_tokens) if p is None else p


# ------------------------------------------------------------------------------------------- la règle
def juger(base, candidat, bruits, B=400, graine=0, facteur=FACTEUR):
    """La règle d'acceptation.

    Pour chaque statistique s (KL moyenne et p99, |Δ log p| du token forcé moyen et p99, taux de désaccord sur le
    token le plus probable), le seuil est le plus grand des bruits de la base : s_bruit = max_k s(base, bruit_k).
    Le rapport R_s = s(base, candidat) / max(s_bruit, plancher) est rééchantillonné B fois par conversations (chaque
    paire tire ses conversations à part, dans le même ordre de tirage).
      - « équivalent » (sans astérisque) : pour toutes les statistiques, le 95e centile de R_s ≤ facteur (1,5) ;
      - « écart » (avec astérisque) : pour au moins une statistique, le 5e centile de R_s > facteur ;
      - « indécis » sinon : plus de conversations, ou le dire tel quel.
    Les désaccords francs (le candidat change le premier choix là où la base avait plus d'un nat d'avance) sont
    listés à part et signalés s'il y en a plus que dans le pire bruit."""
    c = comparer(base, candidat)
    bs = [comparer(base, b) for b in bruits]
    if not bs:
        raise ValueError("il faut au moins un bruit de la base")
    st_c = statistiques(c)
    st_b = [statistiques(b) for b in bs]
    rng = random.Random(graine)
    convs_c = sorted(c.par_conv)
    convs_b = [sorted(b.par_conv) for b in bs]
    rapports = {s: [] for s in STATS}
    for _ in range(B):
        tir_c = [rng.choice(convs_c) for _ in convs_c]
        sc = statistiques(c, tir_c)
        sb = [statistiques(b, [rng.choice(cv) for _ in cv]) for b, cv in zip(bs, convs_b)]
        for s in STATS:
            seuil = max(max(x[s] for x in sb), _plancher(s, sc["tokens"]))
            rapports[s].append(sc[s] / seuil)
    detail = {}
    for s in STATS:
        seuil = max(max(x[s] for x in st_b), _plancher(s, st_c["tokens"]))
        detail[s] = dict(candidat=st_c[s], seuil=seuil, rapport=st_c[s] / seuil,
                         r05=_quantile(rapports[s], 0.05), r95=_quantile(rapports[s], 0.95))
    if all(d["r95"] <= facteur for d in detail.values()):
        verdict = "équivalent"
    elif any(d["r05"] > facteur for d in detail.values()):
        verdict = "écart"
    else:
        verdict = "indécis"
    francs_bruit = max(x["desaccords_francs"] for x in st_b)
    return dict(
        verdict=verdict, facteur=facteur, reechantillonnages=B, statistiques=detail,
        candidat=st_c, bruits=st_b,
        desaccords_francs=dict(candidat=st_c["desaccords_francs"], pire_bruit=francs_bruit,
                               alerte=st_c["desaccords_francs"] > francs_bruit),
        traces_perdues=dict(candidat=c.traces_perdues, bruits=[b.traces_perdues for b in bs]),
        extremes=[dict(kl=k, conv=cv, appel=ap, position=p, desaccord=d, marge_base=m)
                  for k, cv, ap, p, d, m in c.extremes[:10]],
    )


# ------------------------------------------------------------------------------------------- accord glouton
def vers_rejeu(enregistrement, accord, sortie):
    """Fichier d'entrée du rejeu fait des prompts de l'enregistrement et des tokens d'un accord glouton
    (`charge.accord_glouton jouer` : ligne i = i-ième appel de l'enregistrement). Sert à rejouer, sous un service sans
    décodage spéculatif, les tokens qu'a choisis le MTP. Garde, par conversation, les appels consécutifs depuis 0."""
    lignes = [json.loads(l) for l in pathlib.Path(enregistrement).read_text(encoding="utf-8").splitlines() if l.strip()]
    entete = next(x for x in lignes if x.get("type") == "entete")
    appels = [x for x in lignes if x.get("type") == "appel" and x.get("token_ids")]
    acc = {x["i"]: x for x in map(json.loads, pathlib.Path(accord).read_text().splitlines()) if x.get("token_ids")}
    gardes, suivant = [], {}
    for i, x in enumerate(appels):
        if i not in acc or int(x["appel"]) != suivant.get(x["conv"], 0):
            continue
        suivant[x["conv"]] = int(x["appel"]) + 1
        gardes.append(dict(type="appel", conv=x["conv"], appel=int(x["appel"]), tour=x.get("tour"), rang=x.get("rang"),
                           prompt_token_ids=x["prompt_token_ids"], token_ids=acc[i]["token_ids"], i=i))
    with open(sortie, "w", encoding="utf-8") as f:
        f.write(json.dumps(dict(entete, source_accord=str(accord))) + "\n")
        for g in gardes:
            f.write(json.dumps(g) + "\n")
    return len(gardes)


def marges(rejeu_candidat, reference, candidat, seuil=0.1):
    """Au premier désaccord entre deux décodages gloutons (`reference`, `candidat` : sorties de charge.accord_glouton),
    l'écart de log-probabilité, sous le service de référence, entre son premier choix et le token du candidat.

    `rejeu_candidat` : le rejeu forcé, sous la configuration de référence, des tokens du candidat (entrée faite par
    `vers_rejeu`). Avant le premier désaccord les deux contextes sont identiques : la distribution lue à cette position
    est celle de la référence. Si le candidat ne fait qu'arrondir autrement (MTP exact, autre lot, autre noyau), chaque
    désaccord tombe sur une quasi-égalité : marge petite. Un défaut de vérification donne des marges franches."""
    _, rj = lire_rejeu(rejeu_candidat)
    lit = lambda ch: {x["i"]: x for x in map(json.loads, pathlib.Path(ch).read_text().splitlines()) if x.get("token_ids")}
    ref, cand = lit(reference), lit(candidat)
    par_i = {l.get("i"): l for l in rj.values()} if any("i" in l for l in rj.values()) else {}
    res, identiques, absents = [], 0, 0
    for i, r in ref.items():
        c = cand.get(i)
        if c is None:
            continue
        x, y = r["token_ids"], c["token_ids"]
        p = next((k for k, (u, v) in enumerate(zip(x, y)) if u != v), None)
        if p is None:
            identiques += 1
            continue
        l = par_i.get(i)
        if l is None or p >= len(l["top"]):
            absents += 1
            continue
        top = dict((int(t), lp) for t, lp in l["top"][p])
        lp_top = max(top.values())
        lp_c = l["forces"][p]
        res.append(dict(i=i, position=p, marge=lp_top - lp_c, choix_ref=x[p], choix_cand=y[p],
                        ref_en_tete=top.get(x[p]) == lp_top,
                        # le bras de référence : la même mesure pour le token qu'avait choisi la référence servie
                        marge_ref=(lp_top - top[x[p]]) if x[p] in top else lp_top - min(top.values())))
    m = sorted(d["marge"] for d in res)
    mr = sorted(d["marge_ref"] for d in res)
    q = lambda v, f: v[min(len(v) - 1, int(f * len(v)))] if v else None
    franc = lambda v: v > MARGE_FRANCHE + 1e-3   # les log-probabilités viennent de logits BF16 : pas de 1/8 de nat
    francs, francs_ref = sum(map(franc, m)), sum(map(franc, mr))
    # Règle (version 14) : le candidat est jugé contre le bras de référence, pas contre zéro. La référence servie s'écarte
    # elle-même du rejeu hors ligne (lot, découpage, cache du préfixe) : ses désaccords francs fixent le bruit.
    borne = francs_ref + 2 * math.sqrt(francs_ref + 1)
    if not m:
        verdict = "rien à juger"
    elif francs == 0 and q(m, 0.9) <= seuil:
        verdict = "arrondis"
    elif francs <= borne:
        verdict = "comme la référence"
    else:
        verdict = "à examiner"
    return dict(
        appels=identiques + len(res) + absents, identiques=identiques, desaccords=len(res), sans_rejeu=absents,
        marge_mediane=q(m, 0.5), marge_p90=q(m, 0.9), marge_max=m[-1] if m else None,
        sous_seuil=sum(v <= seuil for v in m), seuil=seuil, francs=francs,
        francs_ref=francs_ref, marge_ref_p90=q(mr, 0.9), marge_ref_max=mr[-1] if mr else None, borne_francs=borne,
        ref_en_tete=sum(d["ref_en_tete"] for d in res), verdict=verdict,
        pires=sorted(res, key=lambda d: -d["marge"])[:10])


# ------------------------------------------------------------------------------------------- ligne de commande
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("rejouer")
    r.add_argument("--entree", required=True)
    r.add_argument("--config", required=True, help="nom dans CONFIGS ou fichier JSON (paramètres de vllm.LLM)")
    r.add_argument("--lot", type=int, default=32)
    r.add_argument("--n", type=int, default=None, help="nombre de conversations (les premières par nom)")
    r.add_argument("--sortie", required=True)
    j = sp.add_parser("juger")
    j.add_argument("--base", required=True)
    j.add_argument("--candidat", required=True)
    j.add_argument("--bruit", nargs="+", required=True)
    j.add_argument("--B", type=int, default=400)
    j.add_argument("--sortie")
    v = sp.add_parser("vers-rejeu", help="entrée du rejeu : prompts de l'enregistrement, tokens d'un accord glouton")
    v.add_argument("--enregistrement", required=True)
    v.add_argument("--accord", required=True)
    v.add_argument("--sortie", required=True)
    g = sp.add_parser("marges", help="marge de la référence au premier désaccord glouton (MTP exact ou non)")
    g.add_argument("--rejeu", required=True, help="rejeu forcé, config de référence, des tokens du candidat")
    g.add_argument("--reference", required=True)
    g.add_argument("--candidat", required=True)
    g.add_argument("--seuil", type=float, default=0.1)
    g.add_argument("--sortie")
    a = ap.parse_args(argv)
    if a.cmd == "vers-rejeu":
        n = vers_rejeu(a.enregistrement, a.accord, a.sortie)
        print(f"{n} appels -> {a.sortie}")
        return 0
    if a.cmd == "marges":
        v = marges(a.rejeu, a.reference, a.candidat, a.seuil)
        texte = json.dumps(v, ensure_ascii=False, indent=1)
        if a.sortie:
            pathlib.Path(a.sortie).write_text(texte, encoding="utf-8")
        print(f"verdict : {v['verdict']} ; {v['desaccords']} désaccords, marge médiane {v['marge_mediane']}, "
              f"p90 {v['marge_p90']}, francs {v['francs']}")
        return 0
    if a.cmd == "rejouer":
        entete, appels = lire_appels(a.entree, a.n)
        cfg = resoudre_config(a.config)
        lignes = rejouer(MoteurVLLM(cfg), appels, a.lot, a.sortie, entete)
        perdues = sum(not l["egal_trace"] for l in lignes[1:])
        print(f"{len(lignes) - 1} appels rejoués, {perdues} sans la trace exacte -> {a.sortie}")
        return 1 if perdues else 0
    v = juger(a.base, a.candidat, a.bruit, B=a.B)
    texte = json.dumps(v, ensure_ascii=False, indent=1)
    if a.sortie:
        pathlib.Path(a.sortie).write_text(texte, encoding="utf-8")
    print(f"verdict : {v['verdict']}")
    for s, d in v["statistiques"].items():
        print(f"  {s:14s} candidat {d['candidat']:.3g}  seuil {d['seuil']:.3g}  rapport {d['rapport']:.2f} "
              f"[{d['r05']:.2f} ; {d['r95']:.2f}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
