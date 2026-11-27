"""SFT LoRA BF16 de LFM2-8B-A1B sur son corpus certifié, et fusion des poids (location 1 du plan du 22/11 ; page :
pod/page-depense-sft-lfm2.md ; enchaînement sur la machine : pod/atelier/sft-lfm2.sh).

La recette de la décision (banc/entrainement-lfm2-21-11.md, « Décision de l'orchestrateur », et § 4 point 2), sur le modèle
de pod/distiller_26b.py (même LoRA écrit à la main, sans PEFT, même fusion dans des copies des fichiers d'origine) :
- Cibles : l'attention (q, k, v, out_proj des 6 couches d'attention), les projections des convolutions (in_proj, out_proj des
  18 couches à convolution courte) et les couches denses (w1, w2, w3 des 2 premières couches) : 66 modules pour
  LFM2-8B-A1B, recalculés depuis config.json et vérifiés avant d'entraîner. Jamais les experts (tenseurs 3D), le routeur
  (« gate »), le noyau de la convolution (Conv1d), les plongements ni la tête (liée aux plongements).
- Données : corpus.jsonl de outils/corpus_lfm2.py (mesures/corpus-lfm2-21-11.md), refusé si son sha256 n'est pas celui
  certifié par la porte (charge.sft_lfm2.CORPUS_SHA256) ; chaque ligne : input_ids (BOS compris, rien à ajouter) et
  cibles [a, b). La perte porte sur les SEULES cibles : la position t − 1 prédit le jeton t, pour t dans une cible (le
  contrat d'outils/corpus_lfm2.etiquettes, testé contre la perte de transformers). Les tâches réservées et les graines de
  qualité ne sont pas dans le corpus (sa porte : fuite_tache_reservee, fuite_graine_qualite, 0 écart) ; une part des
  CONVERSATIONS (identifiant tâche#graine, tirée par empreinte) sert de validation, jamais vue à l'apprentissage.
- La tête n'est appliquée qu'aux positions cibles (≈ 2 % des jetons) ; vérifiée au premier pas contre les logits du modèle.
- La durée : la vitesse est mesurée sur les premiers pas, et la règle plan_pas (écrite avant, testée) décide : le plan
  entier s'il tient dans la borne ; sinon le plus de pas qui tiennent, si c'est au moins une demi-époque (calendrier du
  taux refait sur ce nombre de pas) ; sinon ARRÊT (code 3, aucun adaptateur : un modèle à peine entraîné ne dirait rien).
  La borne reste aussi un arrêt dur : l'adaptateur est alors sauvé tel quel.

  python pod/sft_lfm2.py entrainer --donnees corpus.jsonl --modele <instantané LFM2> --sortie A [options]
  python pod/sft_lfm2.py fusionner --modele <instantané LFM2> --adaptateur A --sortie M
  --simuler : répétition à sec (sans torch) : lit et vérifie le vrai corpus, écrit des sorties de même forme.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.dirname(ICI))
import distiller_26b as d26   # noqa: E402  (journal, sauvegarde de l'adaptateur, fusion : les mêmes que pour le 26B)
from charge.sft_lfm2 import CORPUS_SHA256, sha_fichier   # noqa: E402

CIBLE = re.compile(r"^model\.layers\.(\d+)\.(self_attn\.(q|k|v|out)_proj|conv\.(in|out)_proj|feed_forward\.(w1|w2|w3))$")
INTERDIT = re.compile(r"experts|\.gate\b|router|embed|lm_head|conv\.conv")
BOS = 1
journal = d26.journal


def cibles_attendues(cfg) -> list[str]:
    """Les modules visés, depuis la configuration : attention (q, k, v, out) ou convolution (in, out) selon layer_types ;
    w1, w2, w3 pour les num_dense_layers premières couches (les autres sont des blocs MoE)."""
    noms = []
    for i, t in enumerate(list(cfg.layer_types)[: cfg.num_hidden_layers]):
        if t == "full_attention":
            noms += [f"model.layers.{i}.self_attn.{x}_proj" for x in ("q", "k", "v", "out")]
        elif t == "conv":
            noms += [f"model.layers.{i}.conv.{x}_proj" for x in ("in", "out")]
        else:
            raise SystemExit(f"type de couche inconnu {t!r} (couche {i}) : cibles non calculables, arrêt")
        if i < int(getattr(cfg, "num_dense_layers", 0) or 0):
            noms += [f"model.layers.{i}.feed_forward.{x}" for x in ("w1", "w2", "w3")]
    return sorted(noms)


def plan_pas(pas_par_epoque: int, epoques: int, fait: int, s_par_pas: float, ecoule_min: float, borne_min: float) -> dict:
    """La règle de la durée, écrite avant la location : après `fait` pas mesurés (s_par_pas secondes chacun, ecoule_min
    depuis le début), le plan voulu (pas_par_epoque × epoques) s'il finit sous borne_min ; sinon le plus grand nombre de
    pas qui finit sous la borne, s'il fait au moins une demi-époque ; sinon l'arrêt."""
    voulu = pas_par_epoque * epoques
    projete = ecoule_min + (voulu - fait) * s_par_pas / 60
    if projete <= borne_min:
        return {"decision": "plan", "pas": voulu, "projete_min": round(projete, 1)}
    possibles = fait + max(0, int((borne_min - ecoule_min) * 60 / s_par_pas))
    mini = math.ceil(pas_par_epoque / 2)
    if possibles >= mini:
        return {"decision": "reduit", "pas": possibles, "projete_min": round(projete, 1),
                "epoques_effectives": round(possibles / pas_par_epoque, 3)}
    return {"decision": "arret", "pas": possibles, "projete_min": round(projete, 1),
            "raison": f"{possibles} pas tiennent sous {borne_min:g} min, moins d'une demi-époque ({mini})"}


def lire_corpus(chemin: str, sha_attendu: str = CORPUS_SHA256) -> list[dict]:
    """Le corpus certifié, ou l'arrêt : empreinte, BOS unique en tête, cibles croissantes dans les bornes, au moins une."""
    h = sha_fichier(chemin)
    if h != sha_attendu:
        raise SystemExit(f"corpus {chemin} : sha256 {h} au lieu de {sha_attendu} (celui certifié par sa porte) : arrêt")
    lignes = []
    with open(chemin, encoding="utf-8") as f:
        for n, x in enumerate(f, 1):
            if not x.strip():
                continue
            s = json.loads(x)
            ids, cb = s["input_ids"], s["cibles"]
            if not ids or ids[0] != BOS or BOS in ids[1:]:
                raise SystemExit(f"corpus l. {n} : BOS absent ou répété : arrêt")
            avant = 0
            for a, b in cb:
                if not (avant <= a < b <= len(ids)) or a < 1:
                    raise SystemExit(f"corpus l. {n} : cible [{a}, {b}) hors des bornes : arrêt")
                avant = b
            if not cb:
                raise SystemExit(f"corpus l. {n} : aucune cible : arrêt")
            lignes.append({"id": s["id"], "k": s.get("k", 0), "tache": s.get("tache"), "ids": ids, "cibles": cb,
                           "n_cibles": sum(b - a for a, b in cb)})
    return lignes


def partager(lignes, part_val, graine):
    """Validation : une part des CONVERSATIONS (toutes leurs séquences), par empreinte de l'identifiant (stable)."""
    def en_val(i):
        return int(hashlib.sha256(f"{graine}/{i}".encode()).hexdigest(), 16) % 10_000 < part_val * 10_000
    val = [x for x in lignes if en_val(x["id"])]
    return [x for x in lignes if not en_val(x["id"])], val


def positions(e) -> list[int]:
    return [t for a, b in e["cibles"] for t in range(a, b)]


def verifier_noms_poids(modele: str, voulues: list[str]) -> int:
    """Avant d'entraîner : chaque module visé a son poids `<nom>.weight` dans les safetensors d'origine (la fusion en a
    besoin) ; sinon arrêt, rien n'est dépensé en entraînement."""
    index_f = os.path.join(modele, "model.safetensors.index.json")
    if os.path.exists(index_f):
        cles = set(json.load(open(index_f))["weight_map"])
    else:
        from safetensors import safe_open
        with safe_open(os.path.join(modele, "model.safetensors"), "pt") as f:
            cles = set(f.keys())
    absentes = [n for n in voulues if f"{n}.weight" not in cles]
    if absentes:
        raise SystemExit(f"{len(absentes)} poids visés absents des safetensors d'origine (ex. {absentes[:3]}) : la fusion serait refusée, arrêt avant l'entraînement")
    return len(voulues)


def poser_lora(model, rang, alpha, voulues):
    import torch
    from torch import nn

    class LoRA(nn.Module):
        def __init__(self, base: nn.Linear):
            super().__init__()
            self.base = base
            self.echelle = alpha / rang
            dev = base.weight.device
            self.lora_A = nn.Parameter(torch.empty(rang, base.in_features, dtype=torch.float32, device=dev))
            self.lora_B = nn.Parameter(torch.zeros(base.out_features, rang, dtype=torch.float32, device=dev))
            nn.init.kaiming_uniform_(self.lora_A, a=math.sqrt(5))

        def forward(self, x):
            d = nn.functional.linear(nn.functional.linear(x, self.lora_A.to(x.dtype)), self.lora_B.to(x.dtype))
            return self.base(x) + d * self.echelle

    for p in model.parameters():
        p.requires_grad_(False)
    trouves = {n: m for n, m in model.named_modules() if CIBLE.match(n) and isinstance(m, nn.Linear)}
    if sorted(trouves) != voulues:
        manque = sorted(set(voulues) - set(trouves))[:5]
        de_trop = sorted(set(trouves) - set(voulues))[:5]
        raise SystemExit(f"cibles LoRA : {len(trouves)} trouvées, {len(voulues)} attendues (manque {manque}, de trop {de_trop})")
    assert not any(INTERDIT.search(n) for n in trouves), "une cible touche experts, routeur, noyau de convolution ou plongements"
    poses = {}
    for nom, m in trouves.items():
        parent, _, feuille = nom.rpartition(".")
        e = LoRA(m)
        setattr(model.get_submodule(parent), feuille, e)
        poses[nom] = e
    entrainables = sum(p.numel() for p in model.parameters() if p.requires_grad)
    assert entrainables == sum(e.lora_A.numel() + e.lora_B.numel() for e in poses.values()), "paramètres hors LoRA entraînables"
    return poses, entrainables


def charger(modele: str, dev: str, jl: str):
    import torch
    import transformers
    from transformers import AutoConfig
    cfg = AutoConfig.from_pretrained(modele)
    classe = getattr(transformers, (cfg.architectures or ["Lfm2MoeForCausalLM"])[0])
    kw = dict(dtype=torch.bfloat16, attn_implementation="sdpa")
    try:
        model = classe.from_pretrained(modele, experts_implementation="grouped_mm", device_map=dev, **kw)
    except (TypeError, ValueError, ImportError) as e:
        journal(jl, evenement="avertissement", detail=f"chargement direct refusé ({e!r}) : chargement simple puis copie sur {dev}")
        model = classe.from_pretrained(modele, **kw).to(dev)
    model.config.use_cache = False
    return cfg, model


def entrainer(a):
    os.makedirs(a.sortie, exist_ok=True)
    jl = os.path.join(a.sortie, "entrainement.jsonl")
    lignes = lire_corpus(a.donnees, a.sha)
    random.Random(a.graine).shuffle(lignes)
    app, val = partager(lignes, a.part_val, a.graine)
    val = val[: a.max_val]
    pas_par_epoque = math.ceil(len(app) / a.accumulation)
    journal(jl, evenement="donnees", sequences=len(lignes), conversations=len({x["id"] for x in lignes}), apprentissage=len(app),
            validation=len(val), conversations_validation=len({x["id"] for x in val}), tokens=sum(len(x["ids"]) for x in app),
            tokens_cibles=sum(x["n_cibles"] for x in app), corpus_sha256=a.sha, pas_par_epoque=pas_par_epoque, simule=a.simuler)
    if a.simuler:
        return entrainer_simule(a, app, val, jl, pas_par_epoque)
    import torch
    torch.manual_seed(a.graine)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    memoire = (lambda: round(torch.cuda.max_memory_allocated() / 2**30, 2)) if dev == "cuda" else (lambda: None)
    cfg, model = charger(a.modele, dev, jl)
    voulues = cibles_attendues(cfg)
    verifier_noms_poids(a.modele, voulues)
    poses, n_param = poser_lora(model, a.rang, a.alpha, voulues)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.train()
    tete = model.get_output_embeddings()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, betas=(0.9, 0.999), weight_decay=0.0)
    plan = {"total": pas_par_epoque * a.epoques}
    chauffe = max(1, int(a.chauffe * plan["total"]))

    def taux(k):
        if k < chauffe:
            return (k + 1) / chauffe
        q = min(1.0, (k - chauffe) / max(1, plan["total"] - chauffe))
        return 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * q))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, taux)
    journal(jl, evenement="modele", cibles_lora=len(poses), parametres_entrainables=n_param, rang=a.rang, alpha=a.alpha,
            pas=plan["total"], pas_par_epoque=pas_par_epoque, accumulation=a.accumulation, memoire_max_gio=memoire(),
            classe=type(model).__name__, borne_min=a.duree_max_min)

    def perte_somme(e, verifier=False):
        ids = torch.tensor([e["ids"]], device=dev)
        pos = positions(e)
        cib = torch.tensor([e["ids"][t] for t in pos], device=dev)
        avant = torch.tensor([t - 1 for t in pos], device=dev)   # la position t − 1 prédit le jeton t
        h = model.model(input_ids=ids, use_cache=False).last_hidden_state[0]
        z = tete(h[avant]).float()
        if verifier:   # notre tête sur la dernière position = les logits du modèle lui-même
            with torch.no_grad():
                d = tete(h[-1:]).float()
                ref = model(input_ids=ids, logits_to_keep=1, use_cache=False).logits[0, -1:].float()
                ecart = (d - ref).abs().max().item()
                meme = bool((d.argmax(-1) == ref.argmax(-1)).all())
            if ecart > 0.5 or not meme:
                raise SystemExit(f"logits recalculés différents de ceux du modèle (écart {ecart:.3f}, même choix : {meme}) : perte fausse, arrêt")
        return torch.nn.functional.cross_entropy(z, cib, reduction="sum")

    @torch.no_grad()
    def evaluer():
        model.eval()
        s, n = 0.0, 0
        for e in val:
            s += perte_somme(e).item()
            n += e["n_cibles"]
        model.train()
        return round(s / max(1, n), 4)

    meta = {"modele": a.modele, "rang": a.rang, "alpha": a.alpha, "cibles": sorted(poses), "donnees": a.donnees,
            "corpus_sha256": a.sha, "epoques_demandees": a.epoques, "lr": a.lr, "accumulation": a.accumulation,
            "architecture": "Lfm2MoeForCausalLM"}
    journal(jl, evenement="validation", epoque=0, perte=evaluer())
    t0 = time.time()
    k, arret, ep = 0, None, 0
    ordre = []
    for ep_ in range(a.epoques):
        o = list(range(len(app)))
        random.Random(a.graine + ep_).shuffle(o)
        ordre += [(ep_ + 1, o[i:i + a.accumulation]) for i in range(0, len(o), a.accumulation)]
    for ep, lot_i in ordre:
        if k >= plan["total"]:
            break
        lot = [app[i] for i in lot_i]
        n_cibles = sum(e["n_cibles"] for e in lot)
        s, n_tok, t_pas = 0.0, 0, time.time()
        for j, e in enumerate(lot):
            p = perte_somme(e, verifier=(k == 0 and j == 0)) / n_cibles
            p.backward()
            s += p.item()
            n_tok += len(e["ids"])
        norme = torch.nn.utils.clip_grad_norm_(params, 1.0).item()
        opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
        k += 1
        dt = time.time() - t_pas
        ecoule = (time.time() - t0) / 60
        if k % a.journal_tous == 0 or k == 1:
            journal(jl, evenement="pas", pas=k, epoque=ep, perte=round(s, 4), norme=round(norme, 3), lr=sched.get_last_lr()[0],
                    tokens_par_s=round(n_tok / dt), memoire_max_gio=memoire(), minutes=round(ecoule, 1))
        if k == a.pas_mesure:   # la règle de la durée, sur la vitesse mesurée (le premier pas, compilation comprise, exclu)
            s_par_pas = (time.time() - t_mesure) / max(1, k - 1) if k > 1 else dt
            d = plan_pas(pas_par_epoque, a.epoques, k, s_par_pas, ecoule, a.duree_max_min)
            journal(jl, evenement="projection", s_par_pas=round(s_par_pas, 2), **d)
            if d["decision"] == "arret":
                journal(jl, evenement="arret", raison=d["raison"])
                raise SystemExit(3)
            plan["total"] = d["pas"]
        if k == 1:
            t_mesure = time.time()
        if a.sauver_par_epoque and k % pas_par_epoque == 0:
            # (location 2 du 22/11) l'adaptateur de la FIN de cette époque, à part (sortie/epoque-<n>/), et sa perte de
            # validation : la qualité au calme se mesure ensuite sur les époques choisies (pod/atelier/sft-lfm2.sh). Le taux
            # n'est pas encore descendu au bout de son cosinus : ce n'est pas un entraînement de n époques, c'est un point
            # de la courbe
            n_ep = k // pas_par_epoque
            d26.sauver_adaptateur(poses, os.path.join(a.sortie, f"epoque-{n_ep}"),
                                  dict(meta, pas=k, epoque=n_ep, epoques_faites=n_ep, minutes=round(ecoule, 1), arret=None, partiel=False,
                                       lr_a_la_sauvegarde=sched.get_last_lr()[0]))
            journal(jl, evenement="validation", epoque=n_ep, perte=evaluer(), adaptateur_epoque=f"epoque-{n_ep}")
        if k % a.sauver_tous == 0:
            meta.update(pas=k, minutes=round(ecoule, 1), arret=None, partiel=True)
            d26.sauver_adaptateur(poses, a.sortie, meta)
        if ecoule > a.duree_max_min:
            arret = f"durée maximale ({a.duree_max_min:g} min) atteinte au pas {k}/{plan['total']}"
            break
    meta.update(pas=k, pas_prevus=plan["total"], epoques_faites=round(k / pas_par_epoque, 3), arret=arret, partiel=False,
                minutes=round((time.time() - t0) / 60, 1))
    d26.sauver_adaptateur(poses, a.sortie, meta)
    journal(jl, evenement="validation", epoque=ep, perte=evaluer(), adaptateur_sauve=True)
    if arret:
        journal(jl, evenement="arret", raison=arret)
    journal(jl, evenement="fin", pas=k, minutes=round((time.time() - t0) / 60, 1))


def entrainer_simule(a, app, val, jl, pas_par_epoque):
    """À sec : le vrai corpus lu et vérifié, la même règle de durée sur une vitesse inventée ; pertes inventées."""
    d = plan_pas(pas_par_epoque, a.epoques, a.pas_mesure, float(os.environ.get("SFT_S_PAR_PAS_SIMULE", "20")), 1.0, a.duree_max_min)
    journal(jl, evenement="projection", s_par_pas=float(os.environ.get("SFT_S_PAR_PAS_SIMULE", "20")), simule=True, **d)
    if d["decision"] == "arret":
        journal(jl, evenement="arret", raison=d["raison"])
        raise SystemExit(3)
    for k in range(1, 4):
        journal(jl, evenement="pas", pas=k, perte=round(1.2 / (1 + k / 3), 4), simule=True)
    os.makedirs(a.sortie, exist_ok=True)
    meta = {"modele": a.modele, "rang": a.rang, "alpha": a.alpha, "cibles": [], "simule": True, "pas": d["pas"],
            "corpus_sha256": a.sha, "arret": None}
    if a.sauver_par_epoque:   # les mêmes dossiers par époque que l'entraînement réel (époques complètes seulement)
        for n_ep in range(1, d["pas"] // pas_par_epoque + 1):
            de = os.path.join(a.sortie, f"epoque-{n_ep}")
            os.makedirs(de, exist_ok=True)
            json.dump(dict(meta, pas=n_ep * pas_par_epoque, epoque=n_ep, epoques_faites=n_ep), open(os.path.join(de, "adaptateur.json"), "w"),
                      ensure_ascii=False, indent=1)
            open(os.path.join(de, "adaptateur.safetensors"), "w").write(f"simulé, époque {n_ep}\n")
            journal(jl, evenement="validation", epoque=n_ep, perte=round(0.5 / n_ep, 4), adaptateur_epoque=f"epoque-{n_ep}", simule=True)
    json.dump(dict(meta, epoques_faites=round(d["pas"] / pas_par_epoque, 3)), open(os.path.join(a.sortie, "adaptateur.json"), "w"),
              ensure_ascii=False, indent=1)
    open(os.path.join(a.sortie, "adaptateur.safetensors"), "w").write("simulé\n")
    journal(jl, evenement="validation", epoque=1, perte=0.5, simule=True)
    journal(jl, evenement="fin", pas=d["pas"], simule=True)


def fusionner(a):
    if a.simuler:   # à sec : le faux instantané recopié tel quel (gabarit et tokenizer réels du faux dépôt)
        if os.path.exists(a.sortie):
            shutil.rmtree(a.sortie)
        shutil.copytree(a.modele, a.sortie, symlinks=False)
        meta = json.load(open(os.path.join(a.adaptateur, "adaptateur.json")))
        json.dump({"simule": True, "adaptateur": meta}, open(os.path.join(a.sortie, "fusion.json"), "w"), indent=1)
        print(json.dumps({"fusion": "simulée"}))
        return
    meta = json.load(open(os.path.join(a.adaptateur, "adaptateur.json")))
    if meta.get("architecture") != "Lfm2MoeForCausalLM" or not meta.get("cibles"):
        raise SystemExit("adaptateur : pas un adaptateur LFM2 de pod/sft_lfm2.py : fusion refusée")
    bad = [n for n in meta["cibles"] if not CIBLE.match(n) or INTERDIT.search(n)]
    if bad:
        raise SystemExit(f"adaptateur : modules hors des cibles permises ({bad[:3]}) : fusion refusée")
    d26.fusionner(a)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("entrainer")
    e.add_argument("--donnees", required=True, help="corpus.jsonl (outils/corpus_lfm2.py)")
    e.add_argument("--modele", required=True, help="dossier de l'instantané Hugging Face de LFM2-8B-A1B")
    e.add_argument("--sortie", required=True)
    e.add_argument("--sha", default=CORPUS_SHA256, help="sha256 attendu du corpus (celui de la porte par défaut)")
    e.add_argument("--rang", type=int, default=32)
    e.add_argument("--alpha", type=float, default=32)
    e.add_argument("--epoques", type=int, default=1, help="1 époque ≈ 300 pas (4 800 séquences d apprentissage par 16), comme les 2 époques du 26B (314 pas)")
    e.add_argument("--lr", type=float, default=1e-4)
    e.add_argument("--accumulation", type=int, default=16)
    e.add_argument("--chauffe", type=float, default=0.05, help="part des pas en montée du taux")
    e.add_argument("--part-val", type=float, default=0.03)
    e.add_argument("--max-val", type=int, default=64)
    e.add_argument("--duree-max-min", type=float, default=120)
    e.add_argument("--pas-mesure", type=int, default=4, help="le pas où la vitesse mesurée décide du plan (plan_pas)")
    e.add_argument("--sauver-tous", type=int, default=50)
    e.add_argument("--sauver-par-epoque", action="store_true",
                   help="(location 2) l'adaptateur de la fin de chaque époque complète dans sortie/epoque-<n>/, avec sa perte de validation")
    e.add_argument("--journal-tous", type=int, default=5)
    e.add_argument("--graine", type=int, default=0)
    e.add_argument("--simuler", action="store_true")
    f = sp.add_parser("fusionner")
    f.add_argument("--modele", required=True)
    f.add_argument("--adaptateur", required=True)
    f.add_argument("--sortie", required=True)
    f.add_argument("--simuler", action="store_true")
    a = p.parse_args()
    (entrainer if a.cmd == "entrainer" else fusionner)(a)


if __name__ == "__main__":
    main()
