"""Les quatre points d'arrêt de la voie du kernel « FP8 réparé », écrits avant toute location (E3 v18,
banc/kernel-plan.md section 2.16). Fonctions pures, testées sur le Mac (outils/test_kernel_fp8.py).

K1, point d'arrêt n°1 : si Triton en FP8 (blocs de 16, donc granularité de 32 sans kernel) suit FA4 BF16, le moteur du
    service, à 10 % près au décodage du MTP **et** au préremplissage, la granularité se règle sans kernel : la voie
    « Triton FP8 » remplace K2 et K3, et l'on passe à K4 avec elle. Sinon, on écrit le noyau (K2).
K2 : le noyau à pages de 32 rend **au bit près** les sorties du noyau d'origine à pages de 64, sur les mêmes données,
    à 0,01 % des éléments près à 1 ulp FP16 au plus (même ordre de réduction : on n'attend aucun écart). Il est
    invariant au lot (requête seule ou dans un lot de 40 : mêmes sorties au bit près). Et il n'est pas plus de 5 % plus
    lent que les pages de 64.
K3 : dans vLLM, le journal dit « kv lcm block sizes 32 », et le rejeu forcé des 200 conversations, configuration
    « fp8-pages32 » contre « fp8 » (pages de 64, le même calcul), est « équivalent » (règle des trois bruits).
K4 : sur la configuration finale, même machine, même séance, mêmes grilles : la limite avec le FP8 réparé dépasse
    celle sans lui de **plus de 5 %**, et la qualité au calme (4 passages) ne fait pas passer la perte cumulée au-delà
    de 3 points. Sinon le FP8 reste écarté du chiffre (il y perdait 13 % ; il ne revient que s'il passe franchement du
    négatif au positif).
"""
from __future__ import annotations

TOLERANCE_K1 = 1.10
TOLERANCE_K2_TEMPS = 1.05
TOLERANCE_K2_PART_1ULP = 1e-4
SEUIL_K4 = 1.05
PERTE_MAX_POINTS = 3.0


def k1(temps: dict) -> dict:
    """temps : {(moteur, forme): secondes}, moteur parmi fa4_bf16, triton_fp8 ; forme parmi decodage (requête de 4
    tokens, lot de 40, 6 300 tokens de contexte) et preremplissage (morceau de 256 tokens). Les temps sont la somme des
    couches du modèle : 50 glissantes (tête de 256, fenêtre de 1 024) et 10 pleines (tête de 512)."""
    rapports = {f: temps[("triton_fp8", f)] / temps[("fa4_bf16", f)] for f in ("decodage", "preremplissage")}
    triton = all(r <= TOLERANCE_K1 for r in rapports.values())
    return dict(rapports=rapports, voie="triton" if triton else "noyau",
                raison=("Triton FP8 suit FA4 à 10 % près : la granularité se règle sans kernel" if triton else
                        "Triton FP8 trop lent : on écrit le noyau à pages de 32"))


def k2(ecart_ulp_max: int, part_1ulp: float, invariant_lot: bool, temps_32: float, temps_64: float) -> dict:
    exact = ecart_ulp_max == 0 or (ecart_ulp_max <= 1 and part_1ulp <= TOLERANCE_K2_PART_1ULP)
    rapide = temps_32 <= TOLERANCE_K2_TEMPS * temps_64
    ok = exact and invariant_lot and rapide
    return dict(exact=exact, invariant_lot=invariant_lot, rapport_temps=temps_32 / temps_64, suite=ok,
                raison="noyau accepté" if ok else
                ("sorties différentes de pages de 64" if not exact else
                 "pas invariant au lot" if not invariant_lot else "plus de 5 % plus lent"))


def k3(journal_vllm: str, verdict_rejeu: str) -> dict:
    import re
    m = re.findall(r"kv lcm block sizes (\d+)", journal_vllm)
    lcm = int(m[-1]) if m else None
    ok = lcm == 32 and verdict_rejeu == "équivalent"
    return dict(lcm=lcm, verdict_rejeu=verdict_rejeu, suite=ok,
                raison="granularité de 32 et rejeu équivalent" if ok else
                (f"granularité {lcm} au lieu de 32" if lcm != 32 else f"rejeu « {verdict_rejeu} »"))


def k4(limite_finale: float, limite_fp8: float, perte_cumulee_points: float) -> dict:
    rapport = limite_fp8 / limite_finale
    ok = rapport > SEUIL_K4 and perte_cumulee_points <= PERTE_MAX_POINTS
    return dict(rapport=rapport, perte_cumulee_points=perte_cumulee_points, retenu=ok,
                raison=("le FP8 réparé entre dans la configuration finale" if ok else
                        "gain sous 5 %" if rapport <= SEUIL_K4 else "perte de qualité au-delà de 3 points"))


def ulp_fp16(a, b):
    """Écart en ulp FP16 entre deux listes de flottants FP16 (version Python, pour les tests et les petits cas)."""
    import struct

    def ordre(x):
        (u,) = struct.unpack("<H", struct.pack("<e", x))
        return u if u < 0x8000 else 0x8000 - u   # ordre total des bits FP16 (négatifs repliés)

    d = [abs(ordre(x) - ordre(y)) for x, y in zip(a, b)]
    return max(d) if d else 0, (sum(1 for v in d if v == 1) / len(d)) if d else 0.0
