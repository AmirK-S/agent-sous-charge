"""Correctifs du déchargement du cache vers l'hôte, pour vLLM 0.32.0 (E3 v31, plan § 13).

1. **Le connecteur natif sans /dev/shm** (`AGENT_OFFLOAD_PRIVE=1`). Le natif range son cache d'hôte dans un fichier
   `/dev/shm/vllm_offload_*.mmap` (`kv_offload/cpu/shared_offload_region.py`), que se partagent **plusieurs** processus
   de travail (parallélisme de tenseurs). Avec une seule carte, ce partage ne sert à rien, et Vast ne donne que 125 Gio
   de `/dev/shm`. vLLM a déjà le chemin d'un tenseur privé (`gpu_worker.py`, l. 815-822), mais `_uses_shared_region()`
   le ferme toujours sur CUDA (`spec.py`, l. 160-165). Le correctif :
   - `_uses_shared_region()` rend faux quand `AGENT_OFFLOAD_PRIVE=1` et qu'il n'y a qu'un processus de travail ;
   - le tenseur privé est alloué **sans** `pin_memory` puis épinglé par `cudaHostRegister` : l'allocateur épinglé de
     torch arrondit chaque allocation à la puissance de 2 suivante (le connecteur simple le note, `cuda_mem_ops.py`,
     l. 24-31), soit jusqu'à 2 fois la mémoire demandée.
2. **Des flux de copie à priorité normale pour le connecteur simple** (`AGENT_OFFLOAD_PRIO=normale`). Le simple charge
   et décharge sur des flux de la plus basse priorité (`simple_kv_offload/worker.py`, l. 164-167).

Usage (sur la machine, avant de lancer `vllm serve`) :
    python kernel/offload_hote/patcher.py appliquer --vllm "$(python -c 'import vllm,os;print(os.path.dirname(vllm.__file__))')"
    python kernel/offload_hote/patcher.py verifier --vllm ~/.cache/agent-sous-charge/src/vllm/vllm     # sur le Mac
Les fichiers d'origine sont gardés en `.orig`. Une seconde passe est refusée. Sans les variables, rien ne change.
"""
from __future__ import annotations

import argparse
import pathlib
import py_compile
import shutil
import sys
import tempfile

MARQUE = "# E3 v31 (offload_hote)"
CORRECTIFS = {
    "v1/kv_offload/cpu/spec.py": [(
        '''    def _uses_shared_region(self) -> bool:
        """Whether the worker CPU buffer is the shared mmap region (vs a private
        per-rank tensor); replicated-layout dedup is gated on this being True."""
        return (''',
        '''    def _uses_shared_region(self) -> bool:
        """Whether the worker CPU buffer is the shared mmap region (vs a private
        per-rank tensor); replicated-layout dedup is gated on this being True."""
        if (__import__("os").environ.get("AGENT_OFFLOAD_PRIVE") == "1"  ''' + MARQUE + '''
                and self.config.parallel.world_size == 1 and not getattr(self, "replicated_layout", False)):
            return False
        return (''')],
    "v1/kv_offload/cpu/gpu_worker.py": [(
        '''                cpu_tensor = torch.zeros(
                    (num_cpu_chunks, cpu_page_size_bytes),
                    dtype=torch.int8,
                    device="cpu",
                    pin_memory=pin_memory,
                )''',
        '''                if __import__("os").environ.get("AGENT_OFFLOAD_PRIVE") == "1" and pin_memory:  ''' + MARQUE + '''
                    # torch arrondit les allocations épinglées à la puissance de 2 : on alloue, puis on épingle.
                    cpu_tensor = torch.zeros((num_cpu_chunks, cpu_page_size_bytes), dtype=torch.int8, device="cpu")
                    if not host_register(cpu_tensor.data_ptr(), cpu_tensor.nbytes):
                        raise RuntimeError("cudaHostRegister a échoué pour le cache de l'hôte (AGENT_OFFLOAD_PRIVE=1)")
                else:
                    cpu_tensor = torch.zeros(
                        (num_cpu_chunks, cpu_page_size_bytes),
                        dtype=torch.int8,
                        device="cpu",
                        pin_memory=pin_memory,
                    )''')],
    "v1/simple_kv_offload/worker.py": [(
        '''        low_pri, _ = torch.cuda.Stream.priority_range()
        self.load_stream = torch.cuda.Stream(priority=low_pri)''',
        '''        low_pri, _ = torch.cuda.Stream.priority_range()
        if __import__("os").environ.get("AGENT_OFFLOAD_PRIO") == "normale":  ''' + MARQUE + '''
            low_pri = 0
        self.load_stream = torch.cuda.Stream(priority=low_pri)''')],
}


def appliquer_texte(texte: str, avant: str, apres: str, nom: str) -> str:
    if MARQUE in texte:
        raise SystemExit(f"{nom} : déjà corrigé (seconde passe refusée)")
    if texte.count(avant) != 1:
        raise SystemExit(f"{nom} : le motif attendu n'est pas trouvé exactement une fois (autre version de vLLM ?)")
    return texte.replace(avant, apres)


def corriger(racine: pathlib.Path, sortie: pathlib.Path | None = None) -> list[pathlib.Path]:
    """Corrige les trois fichiers sous `racine` (le paquet `vllm`). Avec `sortie`, écrit les copies ailleurs."""
    faits = []
    for rel, remplacements in CORRECTIFS.items():
        src = racine / rel
        texte = src.read_text()
        for avant, apres in remplacements:
            texte = appliquer_texte(texte, avant, apres, rel)
        dst = (sortie / rel) if sortie else src
        dst.parent.mkdir(parents=True, exist_ok=True)
        if sortie is None:
            shutil.copy2(src, src.with_suffix(".py.orig"))
        dst.write_text(texte)
        py_compile.compile(str(dst), doraise=True)
        faits.append(dst)
    return faits


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("appliquer", "verifier"))
    ap.add_argument("--vllm", required=True, help="dossier du paquet vllm")
    a = ap.parse_args(argv)
    racine = pathlib.Path(a.vllm).expanduser()
    if a.action == "verifier":
        with tempfile.TemporaryDirectory() as d:
            for f in corriger(racine, pathlib.Path(d)):
                print("corrigé et compilé :", f.relative_to(d))
        return 0
    for f in corriger(racine):
        print("corrigé :", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
