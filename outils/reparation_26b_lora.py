"""Continuer l'adaptateur LoRA du 26B distillé sur le jeu de réparation (recette (b), `banc/reparation-26b-22-11.md`).

`pod/distiller_26b.py` n'est pas modifié : on lui fait poser ses LoRA comme d'habitude, puis on remplit chaque A et B
avec ceux de l'adaptateur de départ (3ffd0058…, celui de la v9) avant le premier pas. Tout le reste est sa boucle
(perte sur les seules cibles, contrôle des logits au premier pas, accumulation, validation, sauvegarde à chaque époque).
La fusion se fait ensuite une seule fois, sur les poids d'ORIGINE du 26B (`distiller_26b.py fusionner`) : jamais un
second LoRA sur des poids déjà fusionnés (deux arrondis BF16, et un petit delta perdu à l'arrondi).

  python outils/reparation_26b_lora.py --initial DOSSIER_ADAPTATEUR --sha256-initial 3ffd… -- \
      --donnees D/donnees.jsonl --modele <instantané HF d'origine> --sortie A --epoques 2 --lr 1e-4 [--simuler]

Refus (code 1) : modèle de départ déjà fusionné (`fusion.json` dans `--modele`), empreinte de l'adaptateur de départ
différente, rang ou alpha différents de ceux réellement utilisés, modules différents de ceux que la séance pose, tenseur
de forme différente, ou `--controle` (les jetons de contrôle du 17/11 sont ceux du système sans consignes : le jeu de
réparation a le système servi, il les contredirait). Code 3 : adaptateur partiel (borne de durée atteinte ou époques
manquantes) : il est sauvé mais l'enchaînement ne doit pas le fusionner.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(ICI)
sys.path.insert(0, os.path.join(DEPOT, "pod"))
import distiller_26b as d  # noqa: E402


def sha256_fichier(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def lire_meta(dossier: str) -> dict:
    return json.load(open(os.path.join(dossier, "adaptateur.json")))


def verifier_depart(dossier: str, sha_attendue: str, rang: int, alpha: float) -> dict:
    """L'adaptateur de départ : empreinte, rang, alpha. Sans torch (répétition à sec comprise)."""
    f = os.path.join(dossier, "adaptateur.safetensors")
    if not os.path.exists(f):
        raise SystemExit(f"adaptateur de départ absent : {f}")
    h = sha256_fichier(f)
    if h != sha_attendue:
        raise SystemExit(f"adaptateur de départ d'empreinte {h[:12]}, attendue {sha_attendue[:12]} : refus")
    meta = lire_meta(dossier)
    if int(meta["rang"]) != int(rang) or float(meta["alpha"]) != float(alpha):
        raise SystemExit(f"adaptateur de départ rang {meta['rang']} alpha {meta['alpha']}, demandés {rang} {alpha} : refus")
    return {"chemin": f, "sha256": h, "rang": meta["rang"], "alpha": meta["alpha"], "modules": len(meta["cibles"])}


def charger_depart(poses: dict, dossier: str) -> int:
    """Copie A et B de l'adaptateur de départ dans les LoRA posés (mêmes modules exactement, mêmes formes)."""
    import torch
    from safetensors.torch import load_file
    t = load_file(os.path.join(dossier, "adaptateur.safetensors"))
    attendues = {f"{n}.lora_{x}" for n in poses for x in ("A", "B")}
    if set(t) != attendues:
        manque, de_trop = sorted(attendues - set(t))[:3], sorted(set(t) - attendues)[:3]
        raise SystemExit(f"adaptateur de départ : modules différents (manque {manque}, de trop {de_trop}) : refus")
    with torch.no_grad():
        for n, e in poses.items():
            for x, p in (("A", e.lora_A), ("B", e.lora_B)):
                s = t[f"{n}.lora_{x}"]
                if tuple(s.shape) != tuple(p.shape):
                    raise SystemExit(f"{n}.lora_{x} : forme {tuple(s.shape)} au lieu de {tuple(p.shape)} : refus")
                p.copy_(s.to(p.device, p.dtype))
    return len(poses)


def options_entrainement(reste: list[str]) -> argparse.Namespace:
    """Les options qui comptent ici, lues par argparse comme `distiller_26b.py` les lira (« --alpha=64 » compris).
    La vérification qui fait foi reste celle de `poser_depuis_depart`, sur les valeurs réellement utilisées."""
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument("--rang", type=int, default=32)
    p.add_argument("--alpha", type=float, default=32)
    p.add_argument("--modele", default="")
    p.add_argument("--sortie", default="")
    p.add_argument("--epoques", type=int, default=2)
    p.add_argument("--controle", default=None)
    p.add_argument("--simuler", action="store_true")
    return p.parse_known_args(reste)[0]


def verifier_fin(sortie: str, epoques: int) -> str | None:
    """Un adaptateur complet : aucune borne de durée atteinte, toutes les époques faites. Sinon la raison du refus."""
    meta = lire_meta(sortie)
    if meta.get("arret"):
        return f"entraînement arrêté : {meta['arret']}"
    if int(meta.get("epoques_faites", -1)) != int(epoques):
        return f"{meta.get('epoques_faites')} époques faites sur {epoques}"
    return None


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" not in argv:
        raise SystemExit("usage : reparation_26b_lora.py --initial D --sha256-initial H -- <options de distiller_26b.py entrainer>")
    k = argv.index("--")
    propres, reste = argv[:k], argv[k + 1:]
    opts = dict(zip(propres[::2], propres[1::2]))
    initial, sha = opts.get("--initial"), opts.get("--sha256-initial")
    if not initial or not sha or len(propres) != 4:
        raise SystemExit("--initial et --sha256-initial sont exigés (et rien d'autre avant --)")
    o = options_entrainement(reste)
    if o.controle is not None or any(x.startswith("--controle") for x in reste):
        raise SystemExit("--controle refusé : les jetons de contrôle du 17/11 sont ceux de l'ancien système")
    if o.modele and os.path.exists(os.path.join(o.modele, "fusion.json")):
        raise SystemExit(f"{o.modele} est un modèle déjà fusionné (fusion.json) : la continuation part des poids d'ORIGINE")
    depart = verifier_depart(initial, sha, o.rang, o.alpha)

    poser = d.poser_lora
    sauver = d.sauver_adaptateur

    def poser_depuis_depart(model, rang, alpha, cibles):
        # les valeurs que l'entraînement utilise vraiment (celles de son argparse) : la vérification qui fait foi
        if int(rang) != int(depart["rang"]) or float(alpha) != float(depart["alpha"]):
            raise SystemExit(f"rang {rang} alpha {alpha} demandés, adaptateur de départ {depart['rang']} {depart['alpha']} : refus")
        poses, n = poser(model, rang, alpha, cibles)
        charger_depart(poses, initial)
        return poses, n

    def sauver_avec_origine(poses, dossier, meta):
        sauver(poses, dossier, dict(meta, adaptateur_initial=depart, recette="reparation-26b-22-11 (b)"))

    d.poser_lora = poser_depuis_depart
    d.sauver_adaptateur = sauver_avec_origine
    sys.argv = [os.path.join(DEPOT, "pod", "distiller_26b.py"), "entrainer", *reste]
    d.main()
    if o.simuler and o.sortie:   # à sec : l'origine est écrite aussi, pour que la suite la vérifie
        m = lire_meta(o.sortie)
        json.dump(dict(m, adaptateur_initial=depart, recette="reparation-26b-22-11 (b)"),
                  open(os.path.join(o.sortie, "adaptateur.json"), "w"), ensure_ascii=False, indent=1)
    refus = verifier_fin(o.sortie, o.epoques) if o.sortie else "sortie inconnue"
    if refus:
        print(json.dumps({"adaptateur_partiel": True, "raison": refus}, ensure_ascii=False), flush=True)
        return 3   # l'enchaînement ne fusionne jamais un adaptateur partiel
    return 0


if __name__ == "__main__":
    sys.exit(main())
