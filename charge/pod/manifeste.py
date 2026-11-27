"""Manifeste de la machine (protocole v5 §2, relecture de Fable I15) : la séance s'arrête si ce n'est pas la bonne.

Exigé : une seule carte, « NVIDIA H100 80GB HBM3 » (c'est le nom de la SXM ; la PCIe et la NVL s'appellent
autrement), au moins 80 Go, limite de puissance appliquée de 700 W, CUDA 13 au moins (lu dans l'en-tête de
nvidia-smi, c'est la version que le pilote accepte), au moins 16 vCPU et 64 Go de RAM **réellement attribués au
conteneur** : quota cgroup ou jeu de cœurs, jamais le nombre de cœurs de l'hôte ; et, si l'offre louée annonce moins
(Vast : `cpu_cores_effective`, passé par VCPU_ANNONCES), le plus petit des deux. Le manifeste dit d'où vient chaque
chiffre, et note le loueur et l'identifiant de la machine (Vast : CONTAINER_ID ; Runpod : RUNPOD_POD_ID).

  python charge/pod/manifeste.py [--sortie /workspace/seance/manifeste.json]       # code 0 = conforme
Test sur le Mac, avec une fausse sortie de nvidia-smi :
  python charge/pod/manifeste.py --nvidia-smi charge/tests/faux_smi.py --vcpu 20 --ram-gio 251
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

NOM = "NVIDIA H100 80GB HBM3"
CGROUP = os.environ.get("MANIFESTE_CGROUP", "/sys/fs/cgroup")  # réglable pour les tests à sec
CHAMPS = "name,memory.total,power.limit,enforced.power.limit,power.max_limit,driver_version,pci.bus_id,clocks.max.sm"


def smi(cmd: list[str], *args: str) -> str:
    return subprocess.run(cmd + list(args), capture_output=True, text=True, timeout=30, check=True).stdout


def vcpu_attribues() -> tuple[float, str]:
    """vCPU vraiment utilisables par le conteneur, et d'où vient le chiffre.

    Vast.ai et Runpod limitent le conteneur par cgroup (quota de temps CPU) ou par un jeu de cœurs (cpuset) ;
    `nproc` et `os.cpu_count()` peuvent montrer tous les cœurs de l'hôte. On prend la plus petite limite vue.
    """
    vus = []
    try:  # cgroup v2
        quota, periode = open(f"{CGROUP}/cpu.max").read().split()
        if quota != "max":
            vus.append((int(quota) / int(periode), "quota cgroup v2 (cpu.max)"))
    except (OSError, ValueError):
        pass
    try:  # cgroup v1
        q = int(open(f"{CGROUP}/cpu/cpu.cfs_quota_us").read())
        p = int(open(f"{CGROUP}/cpu/cpu.cfs_period_us").read())
        if q > 0:
            vus.append((q / p, "quota cgroup v1 (cfs_quota_us)"))
    except (OSError, ValueError):
        pass
    hote = float(os.cpu_count() or 0)
    try:
        n = float(len(os.sched_getaffinity(0)))
        if n < hote:
            vus.append((n, "jeu de cœurs (cpuset)"))
    except AttributeError:  # macOS (test à sec)
        pass
    return min(vus) if vus else (hote, "cœurs de l'hôte (aucune limite vue)")


def ram_attribuee_gio() -> tuple[float, str]:
    for chemin in (f"{CGROUP}/memory.max", f"{CGROUP}/memory/memory.limit_in_bytes"):
        try:
            v = open(chemin).read().strip()
            if v != "max" and int(v) < 1 << 60:
                return int(v) / 2**30, f"limite cgroup ({os.path.basename(chemin)})"
        except (OSError, ValueError):
            pass
    try:
        for l in open("/proc/meminfo"):
            if l.startswith("MemTotal:"):
                return int(l.split()[1]) / 2**20, "mémoire de l'hôte (aucune limite vue)"
    except OSError:
        pass
    try:  # macOS (test à sec)
        return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) / 2**30, "mémoire du Mac"
    except (OSError, ValueError):
        return 0.0, "illisible"


def loueur() -> dict:
    if os.environ.get("CONTAINER_ID"):
        return {"loueur": "vast", "machine": os.environ["CONTAINER_ID"]}
    if os.environ.get("RUNPOD_POD_ID"):
        return {"loueur": "runpod", "machine": os.environ["RUNPOD_POD_ID"]}
    return {"loueur": "inconnu", "machine": None}


def nombre(x: str) -> float | None:
    try:
        return float(x)
    except ValueError:
        return None


def verifier(cmd: list[str], vcpu: float, ram: float, mini_vcpu: float = 16, mini_ram: float = 64,
             sources: dict | None = None) -> dict:
    lignes = [l for l in smi(cmd, f"--query-gpu={CHAMPS}", "--format=csv,noheader,nounits").splitlines() if l.strip()]
    entete = smi(cmd)
    # L'en-tête a changé de forme selon les pilotes : le 09/11, une H100 en pilote 615.71 n'avait plus de
    # « CUDA Version: » lisible, et le manifeste a rendu une machine conforme. Trois lectures, dans l'ordre.
    m = re.search(r"CUDA(?: UMD| Driver)? Version\s*:\s*([0-9]+)\.([0-9]+)", entete)
    source_cuda = "en-tête de nvidia-smi"
    if not m:
        try:
            q = smi(cmd, "-q")
        except (subprocess.SubprocessError, OSError):
            q = ""
        m = re.search(r"CUDA(?: UMD| Driver)? Version\s*:\s*([0-9]+)\.([0-9]+)", q)
        source_cuda = "nvidia-smi -q"
    cuda = (int(m.group(1)), int(m.group(2))) if m else None
    cartes = []
    for l in lignes:
        v = [x.strip() for x in l.split(",")]
        cartes.append(dict(zip(CHAMPS.split(","), v)))
    c = cartes[0] if cartes else {}
    if cuda is None:
        # Dernier recours : la branche du pilote. CUDA 13.0 exige la branche 580 ou plus récente (notes de version
        # NVIDIA, tableau de compatibilité CUDA et pilote) ; 13.0 est ce que l'image demande.
        p = re.match(r"([0-9]+)\.", c.get("driver_version", "") or "")
        if p and int(p.group(1)) >= 580:
            cuda, source_cuda = (13, 0), f"pilote {c.get('driver_version')} (branche ≥ 580)"
    applique = nombre(c.get("enforced.power.limit", "")) or nombre(c.get("power.limit", ""))
    controles = {
        "une_seule_carte": len(cartes) == 1,
        "h100_sxm": c.get("name") == NOM,
        "memoire_80go": (nombre(c.get("memory.total", "")) or 0) >= 80_000,
        "puissance_700w": applique is not None and abs(applique - 700) <= 1,
        "cuda_13": cuda is not None and cuda >= (13, 0),
        "vcpu_16": vcpu >= mini_vcpu,
        "ram_64go": ram >= mini_ram,
    }
    return {"conforme": all(controles.values()), "controles": controles, "cartes": cartes,
            "cuda": f"{cuda[0]}.{cuda[1]}" if cuda else None, "vcpu": round(vcpu, 2), "ram_gio": round(ram, 1),
            "sources": {**(sources or {}), "cuda": source_cuda if cuda else None}, **loueur()}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--nvidia-smi", default="nvidia-smi", help="commande (un script de test sur le Mac)")
    p.add_argument("--vcpu", type=float, default=None, help="remplace la mesure (test)")
    p.add_argument("--ram-gio", type=float, default=None, help="remplace la mesure (test)")
    p.add_argument("--vcpu-annonces", type=float, default=float(os.environ.get("VCPU_ANNONCES", 0)) or None,
                   help="vCPU annoncés par l'offre louée (Vast : cpu_cores_effective) ; le plus petit des deux est retenu")
    p.add_argument("--ram-annoncee-gio", type=float, default=float(os.environ.get("RAM_ANNONCEE_GIO", 0)) or None)
    p.add_argument("--sortie", default=None)
    a = p.parse_args()
    cmd = [sys.executable, a.nvidia_smi] if a.nvidia_smi.endswith(".py") else [a.nvidia_smi]
    vcpu, s_vcpu = (a.vcpu, "argument") if a.vcpu is not None else vcpu_attribues()
    ram, s_ram = (a.ram_gio, "argument") if a.ram_gio is not None else ram_attribuee_gio()
    if a.vcpu_annonces is not None and a.vcpu_annonces < vcpu:
        vcpu, s_vcpu = a.vcpu_annonces, f"offre louée ({s_vcpu} : {vcpu:g})"
    if a.ram_annoncee_gio is not None and a.ram_annoncee_gio < ram:
        ram, s_ram = a.ram_annoncee_gio, f"offre louée ({s_ram} : {ram:.0f} Gio)"
    try:
        r = verifier(cmd, vcpu, ram, sources={"vcpu": s_vcpu, "ram": s_ram})
    except (OSError, subprocess.SubprocessError) as e:
        r = {"conforme": False, "erreur": f"nvidia-smi illisible : {e!r}"}
    texte = json.dumps(r, ensure_ascii=False, indent=1)
    if a.sortie:
        os.makedirs(os.path.dirname(os.path.abspath(a.sortie)), exist_ok=True)
        with open(a.sortie, "w") as f:
            f.write(texte)
    print(texte)
    if not r["conforme"]:
        manque = [k for k, v in r.get("controles", {}).items() if not v] or [r.get("erreur")]
        print(f"MACHINE NON CONFORME ({', '.join(map(str, manque))}) : arrêter la séance et changer de machine", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
