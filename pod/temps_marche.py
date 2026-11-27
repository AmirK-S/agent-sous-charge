"""Temps de marche de l'hôte, commun au battement et à la reprise."""
import math
import re
import subprocess
import time


def temps_marche():
    try:
        with open('/proc/uptime') as f:
            valeur = float(f.read().split()[0])
        if math.isfinite(valeur) and valeur >= 0:
            return valeur
    except (OSError, ValueError, IndexError):
        pass
    try:
        if subprocess.check_output(['uname'], text=True).strip() == 'Darwin':
            sortie = subprocess.check_output(['sysctl', '-n', 'kern.boottime'], text=True, stderr=subprocess.DEVNULL)
            valeur = time.time() - int(re.search(r'\bsec\s*=\s*(\d+)', sortie).group(1))
            if math.isfinite(valeur) and valeur >= 0:
                return valeur
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        pass
    return None


def identifiant_demarrage():
    try:
        with open('/proc/sys/kernel/random/boot_id') as f:
            identifiant = f.read().strip()
        if identifiant:
            return identifiant
    except OSError:
        pass
    try:
        if subprocess.check_output(['uname'], text=True).strip() == 'Darwin':
            sortie = subprocess.check_output(['sysctl', '-n', 'kern.boottime'], text=True, stderr=subprocess.DEVNULL)
            return re.search(r'\bsec\s*=\s*(\d+)', sortie).group(1)
    except (OSError, subprocess.SubprocessError, AttributeError):
        pass
    return None


if __name__ == '__main__':
    valeur = temps_marche()
    print(valeur if valeur is not None else '-', identifiant_demarrage() or '-')
