"""Entraînement LoRA du 26B-A4B sur les conversations du 31B, et fusion des poids (banc/distillation-26b.md § 2 et 4).

Sans PEFT ni Unsloth : torch et transformers du venv de vLLM (/workspace/venv), rien à installer, aucune version de
plus à faire tenir ensemble. Le LoRA est écrit ici (40 lignes), donc son format et sa fusion sont connus exactement.

- Cibles : les projections linéaires du modèle de langue seulement, ancrées sur `model.language_model.layers.N.` :
  attention q, k, v, o (v absent des 5 couches globales, où K sert de V : `attention_k_eq_v`) et la MLP dense partagée
  gate, up, down. Jamais le routeur (`router.proj`), les experts (tenseurs 3D `experts.gate_up_proj` et `down_proj`),
  les plongements (liés à la tête, partagés avec la tête MTP), la vision ni l'audio. Le nombre attendu est recalculé
  depuis la configuration et vérifié (assert) avant d'entraîner.
- Perte : seulement sur les morceaux « avec perte » (sorties du 31B), moyenne par token cible sur le lot accumulé. La
  tête n'est appliquée qu'aux positions cibles (4 % des tokens) : pas de logits de 16 000 × 262 144 en mémoire. Le
  plafonnement final des logits (final_logit_softcapping) est appliqué comme le modèle ; vérifié au premier pas contre
  les logits du modèle lui-même.
- Mémoire (H100 80 Go) : poids BF16 ≈ 48 Gio, LoRA et Adam < 1 Gio, activations avec recalcul (gradient checkpointing)
  ≈ 3 à 8 Gio pour 16 384 tokens.
- Fusion : sans charger le modèle. Pour chaque cible, W' = W + (alpha / rang) · B · A, calculé en FP32 puis rangé en
  BF16, dans des copies des fichiers safetensors d'origine : mêmes noms, formes, types et métadonnées ; les fichiers
  sans cible sont des liens durs. Config, tokenizer et gabarit copiés tels quels : vLLM charge le dossier comme le
  modèle d'origine (même architecture, même FP8 à la volée, même tête MTP).

  python pod/distiller_26b.py entrainer --donnees D/donnees.jsonl --modele <instantané HF> --sortie A [options]
  python pod/distiller_26b.py fusionner --modele <instantané HF> --adaptateur A --sortie M
  --simuler : répétition à sec (sans torch) : lit et découpe les vraies données, écrit des sorties de même forme.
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

CIBLE = re.compile(r"^model\.language_model\.layers\.(\d+)\.(self_attn\.(q|k|v|o)_proj|mlp\.(gate|up|down)_proj)$")
INTERDIT = re.compile(r"vision|audio|router|experts|embed|lm_head")


def journal(chemin, **champs):
    champs["t"] = round(time.time(), 1)
    with open(chemin, "a") as f:
        f.write(json.dumps(champs, ensure_ascii=False) + "\n")
    print(json.dumps(champs, ensure_ascii=False), flush=True)


def lire_donnees(chemin):
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def partager(lignes, part_val, graine):
    """Validation : une part des conversations, tirée par empreinte de l'identifiant (stable d'une reprise à l'autre)."""
    val = [x for x in lignes if int(hashlib.sha256(f"{graine}/{x['id']}".encode()).hexdigest(), 16) % 10_000 < part_val * 10_000]
    ids = {x["id"] for x in val}
    return [x for x in lignes if x["id"] not in ids], val


def cibles_attendues(cfg_texte) -> list[str]:
    """Les noms des modules visés, recalculés depuis la configuration du modèle de langue."""
    n = cfg_texte.num_hidden_layers
    types = list(cfg_texte.layer_types)
    k_eq_v = bool(getattr(cfg_texte, "attention_k_eq_v", False))
    partagees = int(getattr(cfg_texte, "num_kv_shared_layers", 0) or 0)
    noms = []
    for i in range(n):
        if i >= n - partagees:            # couches qui relisent le cache d'une autre : q et o seulement
            attn = ["q", "o"]
        elif k_eq_v and types[i] == "full_attention":   # K sert de V : pas de v_proj
            attn = ["q", "k", "o"]
        else:
            attn = ["q", "k", "v", "o"]
        noms += [f"model.language_model.layers.{i}.self_attn.{x}_proj" for x in attn]
        noms += [f"model.language_model.layers.{i}.mlp.{x}_proj" for x in ("gate", "up", "down")]
    return sorted(noms)


# ------------------------------------------------------------------------------------------- tokens
def tokeniser(lignes, tok, max_longueur, journal_f=None):
    """input_ids et labels (−100 hors cibles) ; une conversation trop longue est écartée (comptée)."""
    exemples, trop_longues = [], 0
    for x in lignes:
        ids, lab = [], []
        for texte, perte in x["morceaux"]:
            t = tok(texte, add_special_tokens=False)["input_ids"]
            ids += t
            lab += t if perte else [-100] * len(t)
        if len(ids) > max_longueur:
            trop_longues += 1
            continue
        exemples.append({"id": x["id"], "ids": ids, "labels": lab, "cibles": sum(1 for v in lab if v != -100)})
    return exemples, trop_longues


def controler_tokens(lignes, tok, controle_json):
    """Les tokens des morceaux mis bout à bout = les tokens du texte entier (les masques tombent juste), et = ceux que
    le serveur vLLM a rendus pour les conversations de contrôle (jetons-controle.json, écrit par la vérification)."""
    for x in lignes[:20]:
        tout = tok("".join(t for t, _ in x["morceaux"]), add_special_tokens=False)["input_ids"]
        par = sum((tok(t, add_special_tokens=False)["input_ids"] for t, _ in x["morceaux"]), [])
        if tout != par:
            raise SystemExit(f"tokens des morceaux différents du texte entier ({x['id']}) : masques faux, arrêt")
    n = 0
    if controle_json and os.path.exists(controle_json):
        par_id = {x["id"]: x for x in lignes}
        for c in json.load(open(controle_json)):
            if c["id"] in par_id:
                t = tok("".join(m for m, _ in par_id[c["id"]]["morceaux"]), add_special_tokens=False)["input_ids"]
                if t != c["tokens"]:
                    raise SystemExit(f"tokenizer de l'entraînement différent de celui du serveur ({c['id']}) : arrêt")
                n += 1
    return n


# ------------------------------------------------------------------------------------------- LoRA
def poser_lora(model, rang, alpha, cibles_voulues):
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
    if sorted(trouves) != cibles_voulues:
        manque = sorted(set(cibles_voulues) - set(trouves))[:5]
        de_trop = sorted(set(trouves) - set(cibles_voulues))[:5]
        raise SystemExit(f"cibles LoRA : {len(trouves)} trouvées, {len(cibles_voulues)} attendues (manque {manque}, de trop {de_trop})")
    assert not any(INTERDIT.search(n) for n in trouves), "une cible touche vision, audio, routeur, experts ou plongements"
    poses = {}
    for nom, m in trouves.items():
        parent, _, feuille = nom.rpartition(".")
        enveloppe = LoRA(m)
        setattr(model.get_submodule(parent), feuille, enveloppe)
        poses[nom] = enveloppe
    entrainables = sum(p.numel() for p in model.parameters() if p.requires_grad)
    assert entrainables == sum(e.lora_A.numel() + e.lora_B.numel() for e in poses.values()), "paramètres hors LoRA entraînables"
    return poses, entrainables


def sauver_adaptateur(poses, dossier, meta):
    import torch
    from safetensors.torch import save_file
    os.makedirs(dossier, exist_ok=True)
    t = {}
    for nom, e in poses.items():
        t[f"{nom}.lora_A"] = e.lora_A.detach().to("cpu", torch.float32).contiguous()
        t[f"{nom}.lora_B"] = e.lora_B.detach().to("cpu", torch.float32).contiguous()
    save_file(t, os.path.join(dossier, "adaptateur.safetensors.tmp"))
    os.replace(os.path.join(dossier, "adaptateur.safetensors.tmp"), os.path.join(dossier, "adaptateur.safetensors"))
    json.dump(meta, open(os.path.join(dossier, "adaptateur.json"), "w"), ensure_ascii=False, indent=1)


# ------------------------------------------------------------------------------------------- entraînement
def entrainer(a):
    os.makedirs(a.sortie, exist_ok=True)
    jl = os.path.join(a.sortie, "entrainement.jsonl")
    lignes = lire_donnees(a.donnees)
    random.Random(a.graine).shuffle(lignes)
    app, val = partager(lignes, a.part_val, a.graine)
    if a.simuler:
        return entrainer_simule(a, app, val, jl)
    import torch
    import transformers
    from transformers import AutoConfig, AutoTokenizer
    torch.manual_seed(a.graine)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    memoire = (lambda: round(torch.cuda.max_memory_allocated() / 2**30, 2)) if dev == "cuda" else (lambda: None)
    tok = AutoTokenizer.from_pretrained(a.modele)
    n_ctrl = controler_tokens(lignes, tok, a.controle)
    ex_app, longues = tokeniser(app, tok, a.max_longueur)
    ex_val, _ = tokeniser(val[:a.max_val], tok, a.max_longueur)
    journal(jl, evenement="donnees", conversations=len(lignes), apprentissage=len(ex_app), validation=len(ex_val),
            trop_longues=longues, tokens=sum(len(e["ids"]) for e in ex_app), tokens_cibles=sum(e["cibles"] for e in ex_app),
            controle_serveur=n_ctrl)
    cfg = AutoConfig.from_pretrained(a.modele)
    cfg_texte = getattr(cfg, "text_config", cfg)
    classe = getattr(transformers, (cfg.architectures or ["Gemma4ForConditionalGeneration"])[0])
    kw = dict(dtype=torch.bfloat16, attn_implementation="sdpa")
    try:
        model = classe.from_pretrained(a.modele, experts_implementation="grouped_mm", device_map=dev, **kw)
    except (TypeError, ValueError, ImportError) as e:   # sans accelerate, ou implémentation des experts refusée
        journal(jl, evenement="avertissement", detail=f"chargement direct refusé ({e!r}) : chargement simple puis copie sur {dev}")
        model = classe.from_pretrained(a.modele, **kw).to(dev)
    model.config.use_cache = False
    voulues = cibles_attendues(cfg_texte) if a.cibles == "attention+mlp" else \
        [n for n in cibles_attendues(cfg_texte) if ".self_attn." in n]
    poses, n_param = poser_lora(model, a.rang, a.alpha, voulues)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.train()
    tete = model.get_output_embeddings()
    plafond = getattr(cfg_texte, "final_logit_softcapping", None)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, betas=(0.9, 0.999), weight_decay=0.0)
    pas_par_epoque = math.ceil(len(ex_app) / a.accumulation)
    total = pas_par_epoque * a.epoques
    chauffe = max(1, int(a.chauffe * total))

    def taux(k):
        if k < chauffe:
            return (k + 1) / chauffe
        q = (k - chauffe) / max(1, total - chauffe)
        return 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * q))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, taux)
    journal(jl, evenement="modele", cibles_lora=len(poses), parametres_entrainables=n_param, rang=a.rang, alpha=a.alpha,
            pas=total, pas_par_epoque=pas_par_epoque, accumulation=a.accumulation, memoire_max_gio=memoire(), classe=type(model).__name__)

    def perte_somme(e, verifier=False):
        ids = torch.tensor([e["ids"]], device=dev)
        lab = torch.tensor(e["labels"][1:], device=dev)
        sel = (lab != -100).nonzero(as_tuple=True)[0]   # la position j prédit le token j + 1
        out = model(input_ids=ids, output_hidden_states=True, logits_to_keep=1, use_cache=False)
        h = out.hidden_states[-1][0]
        z = tete(h[sel]).float()
        if plafond:
            z = torch.tanh(z / plafond) * plafond
        if verifier:   # notre tête appliquée à la dernière position = les logits du modèle lui-même
            with torch.no_grad():
                d = tete(h[-1:]).float()
                if plafond:
                    d = torch.tanh(d / plafond) * plafond
                ref = out.logits[0, -1:].float()
                ecart = (d - ref).abs().max().item()
                meme_choix = bool((d.argmax(-1) == ref.argmax(-1)).all())
            # 17/11 : 0,05 était trop strict ; en BF16, des logits plafonnés vers 30 diffèrent de 0,1 environ par simple
            # arrondi (0,121 vu sur H100). Une vraie erreur de tête (mauvaise couche, plafond oublié) donne des écarts
            # de plusieurs unités et change le token choisi.
            if ecart > 0.5 or not meme_choix:
                raise SystemExit(f"logits recalculés différents de ceux du modèle (écart {ecart:.3f}, même choix : {meme_choix}) : perte fausse, arrêt")
        return torch.nn.functional.cross_entropy(z, lab[sel], reduction="sum")

    @torch.no_grad()
    def evaluer():
        model.eval()
        s, n = 0.0, 0
        for e in ex_val:
            s += perte_somme(e).item()
            n += e["cibles"]
        model.train()
        return round(s / max(1, n), 4)

    t0 = time.time()
    meta = {"modele": a.modele, "rang": a.rang, "alpha": a.alpha, "cibles": sorted(poses), "donnees": a.donnees,
            "epoques_demandees": a.epoques, "lr": a.lr, "accumulation": a.accumulation}
    journal(jl, evenement="validation", epoque=0, perte=evaluer())
    k, arret = 0, None
    for ep in range(a.epoques):
        ordre = list(range(len(ex_app)))
        random.Random(a.graine + ep).shuffle(ordre)
        for debut in range(0, len(ordre), a.accumulation):
            lot = [ex_app[i] for i in ordre[debut:debut + a.accumulation]]
            n_cibles = sum(e["cibles"] for e in lot)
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
            if k % a.journal_tous == 0 or k == 1:
                journal(jl, evenement="pas", pas=k, epoque=ep + 1, perte=round(s, 4), norme=round(norme, 3),
                        lr=sched.get_last_lr()[0], tokens_par_s=round(n_tok / dt), memoire_max_gio=memoire(),
                        minutes=round((time.time() - t0) / 60, 1))
            if (time.time() - t0) / 60 > a.duree_max_min:
                arret = f"durée maximale ({a.duree_max_min} min) atteinte au pas {k}/{total}"
                break
        meta.update(epoques_faites=ep + (0 if arret else 1), pas=k, arret=arret, minutes=round((time.time() - t0) / 60, 1))
        sauver_adaptateur(poses, a.sortie, meta)
        journal(jl, evenement="validation", epoque=ep + 1, perte=evaluer(), adaptateur_sauve=True)
        if arret:
            journal(jl, evenement="arret", raison=arret)
            break
    journal(jl, evenement="fin", pas=k, minutes=round((time.time() - t0) / 60, 1))


def entrainer_simule(a, app, val, jl):
    """À sec : mêmes données et même découpage ; tokens comptés à 4 caractères près ; pertes inventées."""
    n_app = [x for x in app if sum(len(t) // 4 for t, _ in x["morceaux"]) <= a.max_longueur]
    cibles = sum(sum(len(t) // 4 for t, p in x["morceaux"] if p) for x in n_app)
    assert all(any(p for _, p in x["morceaux"]) for x in n_app), "conversation sans cible"
    journal(jl, evenement="donnees", conversations=len(app) + len(val), apprentissage=len(n_app), validation=len(val),
            trop_longues=len(app) - len(n_app), tokens_cibles_approx=cibles, simule=True)
    total = math.ceil(len(n_app) / a.accumulation) * a.epoques
    for k in range(1, total + 1):
        journal(jl, evenement="pas", pas=k, perte=round(1.2 / (1 + k / 3), 4), simule=True)
    os.makedirs(a.sortie, exist_ok=True)
    meta = {"modele": a.modele, "rang": a.rang, "alpha": a.alpha, "cibles": [], "simule": True, "pas": total,
            "epoques_faites": a.epoques, "arret": None}
    json.dump(meta, open(os.path.join(a.sortie, "adaptateur.json"), "w"), ensure_ascii=False, indent=1)
    open(os.path.join(a.sortie, "adaptateur.safetensors"), "w").write("simulé\n")
    journal(jl, evenement="fin", pas=total, simule=True)


# ------------------------------------------------------------------------------------------- fusion
def fusionner(a):
    os.makedirs(a.sortie, exist_ok=True)
    meta = json.load(open(os.path.join(a.adaptateur, "adaptateur.json")))
    if a.simuler:
        json.dump({"simule": True, "architectures": ["Gemma4ForConditionalGeneration"]}, open(os.path.join(a.sortie, "config.json"), "w"))
        json.dump({"simule": True, "adaptateur": meta}, open(os.path.join(a.sortie, "fusion.json"), "w"), indent=1)
        print(json.dumps({"fusion": "simulée"}))
        return
    import torch
    from safetensors import safe_open
    from safetensors.torch import load_file, save_file
    echelle = meta["alpha"] / meta["rang"]
    ad = load_file(os.path.join(a.adaptateur, "adaptateur.safetensors"))
    noms = sorted({k.rsplit(".", 1)[0] for k in ad})
    if sorted(noms) != sorted(meta["cibles"]):
        raise SystemExit("adaptateur : modules différents de ceux annoncés dans adaptateur.json")
    index_f = os.path.join(a.modele, "model.safetensors.index.json")
    if os.path.exists(index_f):
        index = json.load(open(index_f))["weight_map"]
    else:
        with safe_open(os.path.join(a.modele, "model.safetensors"), "pt") as f:
            index = {k: "model.safetensors" for k in f.keys()}
    cles = {n: f"{n}.weight" for n in noms}
    absentes = [c for c in cles.values() if c not in index]
    if absentes:
        raise SystemExit(f"{len(absentes)} poids visés absents du modèle d'origine, ex. {absentes[:3]} : fusion refusée")
    par_fichier = {}
    for n, c in cles.items():
        par_fichier.setdefault(index[c], []).append((n, c))
    rapport = {"modules": len(noms), "echelle": echelle, "fichiers": {}, "delta_relatif": {}}
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    for nom in sorted(set(index.values())):
        src = os.path.realpath(os.path.join(a.modele, nom))
        dst = os.path.join(a.sortie, nom)
        if os.path.exists(dst):
            os.remove(dst)
        if nom not in par_fichier:
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
            rapport["fichiers"][nom] = "lien"
            continue
        with safe_open(src, "pt") as f:
            meta_st = f.metadata()
        t = load_file(src)
        avant = {k: (v.dtype, tuple(v.shape)) for k, v in t.items()}
        for n, c in par_fichier[nom]:
            w = t[c]
            A = ad[f"{n}.lora_A"].to(dev); B = ad[f"{n}.lora_B"].to(dev)
            d = (B @ A) * echelle
            if tuple(d.shape) != tuple(w.shape):
                raise SystemExit(f"{c} : delta {tuple(d.shape)} pour un poids {tuple(w.shape)} : fusion refusée")
            w32 = w.to(dev, torch.float32)
            neuf = (w32 + d).to(w.dtype)
            if not torch.isfinite(neuf.float()).all():
                raise SystemExit(f"{c} : valeurs non finies après fusion")
            rapport["delta_relatif"][c] = round((d.norm() / w32.norm()).item(), 6)
            t[c] = neuf.to("cpu").contiguous()
        assert {k: (v.dtype, tuple(v.shape)) for k, v in t.items()} == avant
        save_file(t, dst + ".tmp", metadata=meta_st)
        os.replace(dst + ".tmp", dst)
        rapport["fichiers"][nom] = f"{len(par_fichier[nom])} poids modifiés"
    # le reste du dossier (config, tokenizer, gabarit, index…), tel quel
    for nom in os.listdir(a.modele):
        p = os.path.join(a.modele, nom)
        if nom in set(index.values()) or os.path.isdir(p):
            continue
        shutil.copyfile(os.path.realpath(p), os.path.join(a.sortie, nom))
    # contrôle : mêmes clés, mêmes types, mêmes formes partout ; seuls les poids visés diffèrent
    modifies = 0
    for nom in sorted(set(index.values())):
        with safe_open(os.path.realpath(os.path.join(a.modele, nom)), "pt") as f0, safe_open(os.path.join(a.sortie, nom), "pt") as f1:
            k0, k1 = sorted(f0.keys()), sorted(f1.keys())
            if k0 != k1:
                raise SystemExit(f"{nom} : clés différentes après fusion")
            for k in k0:
                if f0.get_slice(k).get_dtype() != f1.get_slice(k).get_dtype() or f0.get_slice(k).get_shape() != f1.get_slice(k).get_shape():
                    raise SystemExit(f"{nom} : {k} change de type ou de forme")
            for n, c in par_fichier.get(nom, []):
                modifies += int(not torch.equal(f0.get_tensor(c), f1.get_tensor(c)))
    rapport["poids_modifies"] = modifies
    v = list(rapport["delta_relatif"].values())
    rapport["delta_relatif_resume"] = {"min": min(v), "median": sorted(v)[len(v) // 2], "max": max(v)} if v else None
    rapport["adaptateur"] = meta
    json.dump(rapport, open(os.path.join(a.sortie, "fusion.json"), "w"), ensure_ascii=False, indent=1)
    if modifies < 0.9 * len(noms):
        raise SystemExit(f"seulement {modifies} poids sur {len(noms)} changés : delta perdu à l'arrondi BF16 ?")
    print(json.dumps({"modules": len(noms), "poids_modifies": modifies, "delta_relatif": rapport["delta_relatif_resume"]}))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("entrainer")
    e.add_argument("--donnees", required=True)
    e.add_argument("--modele", required=True, help="dossier de l'instantané Hugging Face du 26B")
    e.add_argument("--sortie", required=True)
    e.add_argument("--controle", default="", help="jetons-controle.json (tokens rendus par le serveur)")
    e.add_argument("--rang", type=int, default=32)
    e.add_argument("--alpha", type=float, default=32)
    e.add_argument("--cibles", default="attention+mlp", choices=["attention+mlp", "attention"])
    e.add_argument("--epoques", type=int, default=2)
    e.add_argument("--lr", type=float, default=1e-4)
    e.add_argument("--accumulation", type=int, default=16)
    e.add_argument("--chauffe", type=float, default=0.05, help="part des pas en montée du taux")
    e.add_argument("--max-longueur", type=int, default=16384)
    e.add_argument("--part-val", type=float, default=0.03)
    e.add_argument("--max-val", type=int, default=64)
    e.add_argument("--duree-max-min", type=float, default=200)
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
