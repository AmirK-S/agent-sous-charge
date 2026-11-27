"""Les bornes du chemin d'un essai de l'atelier (essai LFM2, 21/11/2026 ; sixième relecture de Sol) : UNE source pour
l'admission d'un essai (pod/atelier/balayer.py, duree_essai_min), les gardes de l'heure du banc (pod/atelier/banc_moteur.py,
manque_de_temps et son chien de garde) et du générateur (charge/moteur_multi.py, arret_temps et ses attentes de fin).

Chaque attente du chemin est bornée ici, et l'admission en est la SOMME, plus une marge. Les bornes « gardées » (les
préparatifs, le démarrage des travailleurs) ne sont pas des délais du code : une garde de l'heure refuse l'essai (« temps »)
dès que ce qui reste ne tient plus, ce qui revient à les borner. Les gardes et le chien de garde ne s'appliquent qu'avec une
heure de fermeture (--fin-au-plus-tard, posée pour les configurations « essai_min ») : les grilles du 26B ne changent pas ;
les attentes du générateur gardent leurs valeurs d'avant (120 s, 30 s par travailleur, 2 s par envoyeur).
"""
from __future__ import annotations

# avant le générateur
PREPARATIFS_MAX_S = 150       # vidage du cache des préfixes et état de départ (≈ 60 à 130 s) ; gardé (manque_de_temps)
RELEVES_MAX_S = 40            # les relevés /metrics avant l'essai (10 s par instance, 4 instances)
UVLOOP_MAX_S = 30             # le contrôle d'uvloop (subprocess, timeout 30)
TRAVAILLEURS_MAX_S = 60       # le démarrage des travailleurs ; gardé (moteur_multi.arret_temps), 300 s au plus sans garde
# la fin du générateur (charge/moteur_multi.py, après les phases)
GEN_ATTENTE_FINALE_S = 120    # l'attente des travailleurs après « fin »
GEN_JOIN_PAR_TRAVAILLEUR_S = 30
GEN_FERMER_PAR_ENVOYEUR_S = 2
GEN_DIVERS_S = 10             # sondes arrêtées, client HTTP fermé, journal fusionné
# après le générateur (pod/atelier/banc_moteur.py)
PROFIL_JOIN_S = 5             # le fil des profils rejoint (th.join(timeout=5) sans nsys)
THERMIQUE_ARRET_S = 30        # la garde thermique arrêtée (join(timeout=30))
RELEVES_FIN_S = 40            # les relevés /metrics après l'essai
TRAITEMENT_MAX_S = 120        # chacun des deux traitements finaux (analyse, export), coupés au-delà
DIAGNOSTICS_MAX_S = 60        # les deux diagnostics avant essai.json, 30 s chacun
ARRET_GENERATEUR_S = 30       # le groupe du générateur arrêté et vérifié
RESUME_S = 30                 # le jugement et l'écriture d'essai.json
MARGE_S = 120                 # la marge de l'admission
TRAVAILLEURS = 4


def fin_generateur_s(n: int = TRAVAILLEURS) -> int:
    """Le plus long de la fin du générateur, après ses phases."""
    return GEN_ATTENTE_FINALE_S + n * (GEN_JOIN_PAR_TRAVAILLEUR_S + GEN_FERMER_PAR_ENVOYEUR_S) + GEN_DIVERS_S


def apres_generateur_s() -> int:
    """Le plus long de ce que le banc fait après le générateur, jusqu'à essai.json."""
    return (ARRET_GENERATEUR_S + PROFIL_JOIN_S + THERMIQUE_ARRET_S + RELEVES_FIN_S + 2 * TRAITEMENT_MAX_S + DIAGNOSTICS_MAX_S
            + RESUME_S)


def reste_apres_depart_s(phases_s: float, n: int = TRAVAILLEURS) -> float:
    """Travailleurs prêts : les phases, la fin du générateur, et l'après (la garde du générateur)."""
    return phases_s + fin_generateur_s(n) + apres_generateur_s()


def reste_avant_generateur_s(phases_s: float, n: int = TRAVAILLEURS) -> float:
    """Après les relevés et uvloop : le démarrage des travailleurs, puis tout le reste."""
    return TRAVAILLEURS_MAX_S + reste_apres_depart_s(phases_s, n)


def reste_avant_releves_s(phases_s: float, n: int = TRAVAILLEURS) -> float:
    """Après les préparatifs : les relevés, uvloop, puis tout le reste."""
    return RELEVES_MAX_S + UVLOOP_MAX_S + reste_avant_generateur_s(phases_s, n)


def admission_s(phases_s: float, n: int = TRAVAILLEURS) -> float:
    """L'admission d'un essai : la somme de toutes les bornes du chemin, plus la marge."""
    return PREPARATIFS_MAX_S + reste_avant_releves_s(phases_s, n) + MARGE_S
