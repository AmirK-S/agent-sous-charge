"""Une seule horloge pour toute la séance (protocole v5, §2 et §5).

Toutes les heures de la séance sont des secondes depuis T0, lues sur l'horloge monotone du processus
générateur de charge (`time.monotonic`). Aucune heure murale, aucune heure venue d'une autre machine :
les relevés de vLLM, de la carte et du CPU sont horodatés à leur réception par ce même processus.
"""
import time


class Horloge:
    def __init__(self) -> None:
        self.t0 = time.monotonic()
        self.t0_mur = time.time()  # pour l'en-tête seulement (date de la séance), jamais pour une mesure

    def maintenant(self) -> float:
        return time.monotonic() - self.t0

    def vers_monotone(self, t: float) -> float:
        return self.t0 + t
