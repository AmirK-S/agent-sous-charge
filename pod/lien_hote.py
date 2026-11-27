"""Le lien entre l'hôte et la carte (brainstorm de Fable, banc/fable-hyper-optimisations.md : environ 10 Go/s supposés),
mesuré au début de chaque machine de R1, carte libre. `nvbandwidth` s'il est dans l'image ; sinon l'équivalent en torch :
copies d'un tampon épinglé de l'hôte vers la carte et retour, sur 1 flux puis sur 8 flux en même temps (chaque flux son
morceau), tampon de 1 Gio, 5 passages, le meilleur et la médiane. Avec /dev/shm (taille, libre) et la mémoire (machine,
conteneur), écrits dans le même JSON.

  python pod/lien_hote.py --sortie lien-hote.json [--gio 1] [--passages 5]
"""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import time

GIO = 1 << 30


def memoire():
    m = {}
    try:
        u = shutil.disk_usage("/dev/shm")
        m["shm_gio"], m["shm_libre_gio"] = round(u.total / GIO, 1), round(u.free / GIO, 1)
    except OSError:
        m["shm_gio"] = None
    try:
        for l in open("/proc/meminfo"):
            if l.startswith(("MemTotal", "MemAvailable")):
                m[l.split(":")[0]] = round(int(l.split()[1]) * 1024 / GIO, 1)
    except OSError:
        pass
    for f in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            v = open(f).read().strip()
            m["conteneur_gio"] = None if v == "max" or int(v) > 1 << 50 else round(int(v) / GIO, 1)
            break
        except (OSError, ValueError):
            continue
    return m


def par_torch(gio, passages):
    import torch
    n = int(gio * GIO)
    hote = torch.empty(n, dtype=torch.uint8, pin_memory=True)
    carte = torch.empty(n, dtype=torch.uint8, device="cuda")
    res = {}
    for flux in (1, 8):
        streams = [torch.cuda.Stream() for _ in range(flux)]
        part = n // flux
        for sens in ("hote_vers_carte", "carte_vers_hote"):
            temps = []
            for _ in range(passages + 1):
                torch.cuda.synchronize()
                t = time.perf_counter()
                for k, s in enumerate(streams):
                    with torch.cuda.stream(s):
                        a = slice(k * part, (k + 1) * part)
                        if sens == "hote_vers_carte":
                            carte[a].copy_(hote[a], non_blocking=True)
                        else:
                            hote[a].copy_(carte[a], non_blocking=True)
                torch.cuda.synchronize()
                temps.append(time.perf_counter() - t)
            temps = temps[1:]   # le premier passage chauffe
            res[f"{sens}_{flux}_flux"] = {"meilleur_go_s": round(part * flux / min(temps) / 1e9, 2),
                                          "median_go_s": round(part * flux / statistics.median(temps) / 1e9, 2)}
    return {"outil": "torch (copies épinglées)", "tampon_gio": gio, "passages": passages, **res}


def par_nvbandwidth():
    r = subprocess.run(["nvbandwidth", "-t", "host_to_device_memcpy_ce", "-t", "device_to_host_memcpy_ce",
                        "-t", "host_to_device_memcpy_sm", "-t", "device_to_host_memcpy_sm"], capture_output=True, text=True,
                       timeout=600)
    return {"outil": "nvbandwidth", "code": r.returncode, "sortie": r.stdout[-4000:]}


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--sortie", required=True)
    a.add_argument("--gio", type=float, default=1.0)
    a.add_argument("--passages", type=int, default=5)
    x = a.parse_args()
    out = {"memoire": memoire()}
    if shutil.which("nvbandwidth"):
        try:
            out["nvbandwidth"] = par_nvbandwidth()
        except Exception as e:  # noqa: BLE001
            out["nvbandwidth"] = {"erreur": repr(e)[:300]}
    try:
        out["torch"] = par_torch(x.gio, x.passages)
    except Exception as e:  # noqa: BLE001
        out["torch"] = {"erreur": repr(e)[:300]}
    json.dump(out, open(x.sortie, "w"), ensure_ascii=False, indent=1)
    t = out.get("torch") or {}
    print(json.dumps({"memoire": out["memoire"], **{k: v.get("median_go_s") for k, v in t.items() if isinstance(v, dict)}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
