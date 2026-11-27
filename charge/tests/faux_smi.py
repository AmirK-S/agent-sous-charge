"""Fausse commande nvidia-smi pour tester le manifeste sur le Mac.

Le profil vient de la variable FAUX_SMI : sxm (conforme, par défaut), pcie, bridee (500 W), cuda12, deux (2 cartes).
"""
import os
import sys

PROFILS = {
    "sxm": ("NVIDIA H100 80GB HBM3", 81559, 700, "13.0", "580.95.05"),
    "pcie": ("NVIDIA H100 PCIe", 81559, 350, "13.0", "580.95.05"),
    "bridee": ("NVIDIA H100 80GB HBM3", 81559, 500, "13.0", "580.95.05"),
    "cuda12": ("NVIDIA H100 80GB HBM3", 81559, 700, "12.8", "570.86.15"),
    "deux": ("NVIDIA H100 80GB HBM3", 81559, 700, "13.0", "580.95.05"),
    # 09/11 : pilote 615.71, en-tête sans « CUDA Version: » lisible (vu sur une vraie H100 chez Vast)
    "sans_entete": ("NVIDIA H100 80GB HBM3", 81559, 700, None, "615.71.09"),
    "sans_entete_vieux": ("NVIDIA H100 80GB HBM3", 81559, 700, None, "570.86.15"),
}
nom, mem, w, cuda, pilote = PROFILS[os.environ.get("FAUX_SMI", "sxm")]
if any(a.startswith("--query-gpu") for a in sys.argv[1:]):
    n = 2 if os.environ.get("FAUX_SMI") == "deux" else 1
    for i in range(n):
        print(f"{nom}, {mem}, {w}.00, {w}.00, 700.00, {pilote}, 00000000:{i:02X}:00.0, 1980")
elif cuda is None:
    print(f"| NVIDIA-SMI {pilote}    Driver Version: {pilote}    |")
else:
    print(f"| NVIDIA-SMI {pilote}    Driver Version: {pilote}    CUDA Version: {cuda}     |")
