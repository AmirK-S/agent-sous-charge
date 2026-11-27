"""Temps de réflexion du client (G4, protocole v5 §4).

Réaliste : lecture de la réponse de l'agent à 238 mots/min + frappe du message du client à 36 mots/min
+ pause tirée entre 2 et 5 s. Le temps est compté **après** la génération du message par le robot : la
latence de l'API du robot ne mange jamais le temps de réflexion.
Pressé (sensibilité, réglages) : uniforme entre 5 et 20 s.
`facteur` comprime le temps (répétitions à sec seulement ; 1 pour toute mesure).
"""
import random

LECTURE_MPM, FRAPPE_MPM = 238, 36
PAUSE_S = (2.0, 5.0)


def mots(texte: str | None) -> int:
    return len((texte or "").split())


def temps(rng: random.Random, lu: str | None, tape: str | None, mode: str = "realiste", facteur: float = 1.0) -> float:
    return temps_mots(rng, mots(lu), mots(tape), mode, facteur)


def temps_mots(rng: random.Random, lus: int, tapes: int, mode: str = "realiste", facteur: float = 1.0) -> float:
    """Le même temps, sur des nombres de mots (rejeu sans robots : les mots enregistrés au journal de la séance)."""
    if mode == "aucun":
        return 0.0
    if mode == "presse":
        return rng.uniform(5, 20) * facteur
    return (lus / LECTURE_MPM * 60 + tapes / FRAPPE_MPM * 60 + rng.uniform(*PAUSE_S)) * facteur
