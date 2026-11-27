"""Le coût au plus d'une récupération (pod/recuperer-cloture.sh) et ce qui reste de la réserve du disque arrêté."""
import json
import sys
import time
import math

m = json.load(open(sys.argv[1]))
duree = float(sys.argv[2])
cout = m["prix_h"] * duree / 3600
disque = (m.get("reserve_detail") or {}).get("disque_arrete_48h") or 0
ecoule_h = max(0.0, (time.time() - m["fin_absolue"]) / 3600)
reste = disque - disque / 48 * ecoule_h  # la réserve du disque, moins le stockage déjà facturé depuis l'échéance
if m.get("mode") == "interruptible":
    registre = sys.argv[1].removesuffix("-machine.json") + "-recuperations.jsonl"
    try:
        with open(registre) as f:
            for ligne in f:
                valeur = float(json.loads(ligne)["cout"])
                if not math.isfinite(valeur) or valeur < 0: raise ValueError("coût invalide")
                reste -= valeur
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError):
        reste = 0
    reste = max(0, reste)
print(round(cout, 3), round(reste, 3))
