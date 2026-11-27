"""Les règles de la campagne officielle v10 (brouillon : banc/protocole-v10-brouillon.md), écrites avant le gel, une fonction
par règle (tests : charge/tests/test_campagne_v10.py). Rien ne se loue ici : le code ne fait que lire, calculer et écrire.

La v10 mesure UN seul gagnant, connu avant le gel :
- `26b` : le 26B distillé, deux instances FP8 sous MPS, ancien runner (VLLM_USE_V2_MODEL_RUNNER=0), MTP 3, épinglage de la
  jonction (AGENT_EPINGLER_PREFIXE=6112) : la configuration « pe-epingle » de la séance plafond-epinglage du 21/11 ;
- `lfm2` : LFM2-8B-A1B entraîné (SFT LoRA de la location 1 du 22/11, refondu sur chaque machine), trois instances BF16 sous
  MPS, MNS 96, graphes jusqu'à 512 jetons, ancien runner ; suffix k (0 à 6) si le protocole le fixe ; l'analyseur d'appels
  d'outils de LFM2 (« lfm2 ») car la campagne joue des robots en direct (l'atelier rejouait des jetons, sans analyseur).

La forme de la mesure (banc/fiche-decision-forme-v10-22-11.md, choix d'Amir attendu ; l'option 2 par défaut ici) :
- forme 1 : trois paliers (bas, revendiqué, haut) × deux machines ;
- forme 2 : deux paliers (bas, revendiqué) × deux machines ;
- forme 3 : deux paliers (bas, revendiqué) × une machine.
Le palier revendiqué P vient de la séance « gagnant » (rejeu, avant le gel). Les paliers sont joués du plus bas au plus
haut, tous (pas de règle d'arrêt : ils sont peu nombreux et écrits avant), sauf au-dessus de ce que tient l'instrument ou
quand le budget des robots ou le temps manque. Le chiffre d'une machine est « au moins X » : X le plus haut palier validé
dont tous les paliers joués en dessous sont validés ; aucun chiffre au-delà du dernier palier qui passe tout.

Ce qui reste de la v9 (charge/campagne_v9.py, réutilisé) : la capacité des robots, le plus bas des deux machines, la
qualité appariée à la référence v8 (−3 points, la pire paire décide, planchers), les moitiés du test. Ce qui s'ajoute :
- `valeurs(protocole)` / `verifier(valeurs)` : les valeurs fixées au gel, refusées tant qu'une vaut A_REMPLIR ;
- `paliers(...)` : les débits joués, selon la forme ;
- `config_finale(gagnant, suffix_k)` : la configuration de l'atelier (charge.x30), servie par pod/atelier/servir.sh ;
- `travailleurs(d_max)` : le nombre de processus du générateur (charge.moteur_multi) ;
- `plafond_instrument(...)` : ce que la capacité mesurée des robots permet de jouer ;
- `admissible(...)` : un palier n'est lancé que si le reste du plafond des robots paie son estimation majorée ;
- `limite_machine(...)` : le chiffre d'une machine ;
- `verdict_semantique(...)` : le contrôle sémantique (outils/qualite_semantique.py) sur les journaux qui comptent ;
- `selection(...)` et `resultat(...)` : publiable seulement si la qualité tient ET si le verdict sémantique est « passé » ;
- `devis(...)` : le chiffrage, sur les durées et les coûts mesurés des séances passées (sources dans DUREES et COUTS).

  python -m charge.campagne_v10 valeurs banc/protocole-v10-brouillon.md
  python -m charge.campagne_v10 paliers 615 --forme 2 --ecart-bas 0.15
  python -m charge.campagne_v10 config 26b [--suffix 0] --sortie config.env
  python -m charge.campagne_v10 travailleurs 707
  python -m charge.campagne_v10 paliers_capacite 707 [--multiplicateur 2]
  python -m charge.campagne_v10 plafond capacite-robots.json 523,615 [--multiplicateur 2] [--sortie p.json]
  python -m charge.campagne_v10 admissible 615 --reste-usd 12.5
  python -m charge.campagne_v10 limite DOSSIER --paliers 523,615 [--sortie limite-v10.json]
  python -m charge.campagne_v10 semantique [--journal E=CHEMIN …] [--machine a=DOSSIER …] --sortie DOSSIER [--relecture F]
  python -m charge.campagne_v10 resultat --machine a=DOSSIER [--machine b=DOSSIER] --paliers 523,615 --qualite Q --semantique S
  python -m charge.campagne_v10 devis 26b 615 [--forme 2] [--prix-h 1.75] [--b-decalee]
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import sys

from charge import campagne_v9 as v9
from charge import x30

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A_REMPLIR = "A_REMPLIR"

# ------------------------------------------------------------------------------------------- les deux gagnants possibles
# Les réglages viennent des grilles de l'atelier qui les ont mesurés (rien d'autre) :
# - 26b : pod/atelier/grilles/plafond-epinglage.yaml, configuration « pe-epingle » (615/min tenu épinglé, 659 tenu puis
#   saturé, 707 saturé : mesures/plafond-epinglage-21-11.md) ;
# - lfm2 : pod/atelier/grilles/sft-lfm2-vitesse.yaml, « s5-lfm2-sft-x3 » (la vitesse du LFM2 entraîné, location 1 du
#   22/11, en cours au moment de l'écriture : aucun chiffre de vitesse n'est connu), plus l'analyseur d'appels « lfm2 » de
#   pod/atelier/configs/qualite-lfm2-sft.env (celui de la qualité au calme).
GAGNANTS = {
    "26b": {
        "config": {"NOM": "v10-26b-x2-mps-epingle", "N_INSTANCES": 2, "MPS": 1, "POIDS": "fp8", "MTP_K": 3, "MNS": 64,
                   "MBT": 4096, "U_INSTANCE": 0.47,
                   "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0 AGENT_EPINGLER_PREFIXE=6112"},
        "source": "pod/atelier/grilles/plafond-epinglage.yaml (pe-epingle) ; mesures/plafond-epinglage-21-11.md",
        "suffix_permis": False,
        "prefixe_attendu": 5568,          # le préfixe partagé du gabarit figé de Gemma, contrôlé à chaque séance (v7 § 2)
        "poids": "26B d'origine + adaptateur LoRA distillé, refondu sur chaque machine (pod/atelier/installer.sh)",
    },
    "lfm2": {
        "config": {"NOM": "v10-lfm2-sft-x3-mps", "MODELE": "lfm2-8b-a1b-sft", "N_INSTANCES": 3, "MPS": 1, "POIDS": "bf16",
                   "MTP_K": 0, "RETENTION": 0, "HOTE_GIO_TOTAL": 0, "MNS": 96, "GRAPHES_MAX": 512,
                   "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0",
                   "ARGS_EN_PLUS": "--enable-auto-tool-choice --tool-call-parser lfm2"},
        "source": "pod/atelier/grilles/sft-lfm2-vitesse.yaml (s5-lfm2-sft-x3) ; pod/atelier/configs/qualite-lfm2-sft.env",
        "suffix_permis": True,
        "prefixe_attendu": None,          # à mesurer avant le gel (/tokenize du service LFM2) : PREFIXE_V10
        "poids": "LFM2-8B-A1B + adaptateur LoRA du SFT, refondu sur chaque machine (pod/sft_lfm2.py fusionner)",
    },
}
VARIANTE_AGENT = "maxi"     # le banc et l'agent de la v9 (BANQUE_VARIANTE au serveur MCP ET au moteur de charge)
APPELS_ROBOT_V10 = v9.APPELS_ROBOT_V9   # 4,66 appels de robot par conversation (v8 sur le test) ; la v9 en a mesuré
#                                          4,35 à 4,45 sur ses paliers (journaux de la campagne v9) : la marge reste
MARGE_CAPACITE = v9.MARGE_CAPACITE
N0_H = 1385                 # la plus grande référence v8 (clients/h) : le gain publié est le plus bas possible (v9, point 8)

# les formes (banc/fiche-decision-forme-v10-22-11.md) : machines, paliers joués
FORMES = {1: {"machines": 2, "paliers": ("bas", "revendique", "haut"), "ordre": "montant"},
          2: {"machines": 2, "paliers": ("bas", "revendique"), "ordre": "montant"},
          # (oui d'Amir du 23/11, avant le gel) forme 3 en DESCENDANT : P d'abord ; validé, on s'arrête là
          3: {"machines": 1, "paliers": ("bas", "revendique"), "ordre": "descendant"}}
FORME_DEFAUT = 2
JEUX_FINAUX = ("test",)     # « nouveau » (des tâches jamais utilisées) n'est pas outillé : brouillon § 4

# les valeurs fixées au gel, écrites dans le protocole sous la forme `CLE = valeur`
CLES_PROTOCOLE = ("V10_GAGNANT", "P_V10", "FORME_V10", "ECART_BAS_V10", "ECART_HAUT_V10", "JEU_FINAL_V10",
                  "ADAPTATEUR_V10_SHA256", "SUFFIX_K_V10", "PREFIXE_V10", "OCCASIONS_V10")
ROBOTS_PLAFOND_MAX_USD = 80   # (contradicteur, P2-9) au-delà, une faute de frappe : refus
OCCASIONS_MIN = 30          # 0 faute sur 30 occasions : borne haute unilatérale à 95 % ≈ 9,5 % (60 : ≈ 4,9 %)


class ErreurV10(ValueError):
    pass


# ------------------------------------------------------------------------------------------- les valeurs du protocole
def valeurs(protocole: str) -> dict:
    """Les valeurs `CLE = valeur` (entre accents graves) du protocole ; une clé absente vaut ''."""
    with open(protocole, encoding="utf-8") as f:
        t = f.read()
    out = {}
    for k in CLES_PROTOCOLE:
        ms = {x.strip() for x in re.findall(r"`" + k + r" = ([^`]+)`", t)}
        if len(ms) > 1:
            raise ErreurV10(f"{k} écrite avec plusieurs valeurs dans le protocole : {sorted(ms)}")
        out[k] = ms.pop() if ms else ""
    return out


def paliers(P: int, forme: int = FORME_DEFAUT, ecart_bas: float = 0.15, ecart_haut: float | None = None) -> list[int]:
    """Les débits joués (clients/min), du plus bas au plus haut : bas = P × (1 − écart bas), le revendiqué P, et pour la
    forme 1 seulement le haut = P × (1 + écart haut) ; arrondis au client par minute, strictement croissants."""
    if forme not in FORMES:
        raise ErreurV10(f"forme {forme!r} : 1, 2 ou 3")
    if not (isinstance(P, int) and P > 0):
        raise ErreurV10(f"palier revendiqué {P!r} : un entier positif (clients/min)")
    if not 0.05 <= ecart_bas <= 0.30:
        raise ErreurV10(f"écart bas {ecart_bas!r} : de 0,05 à 0,30")
    d = [int(math.floor(P * (1 - ecart_bas) + 0.5)), P]
    if forme == 1:
        if ecart_haut is None or not 0.05 <= ecart_haut <= 0.30:
            raise ErreurV10(f"écart haut {ecart_haut!r} : de 0,05 à 0,30 pour la forme 1")
        d.append(int(math.floor(P * (1 + ecart_haut) + 0.5)))
    elif ecart_haut is not None:
        raise ErreurV10("écart haut : seulement pour la forme 1 (« sans » sinon)")
    if any(b <= a for a, b in zip(d, d[1:])):
        raise ErreurV10(f"paliers non strictement croissants : {d}")
    return d


def verifier(v: dict) -> dict:
    """Les valeurs du gel, contrôlées et converties ; ErreurV10 avec TOUTES les raisons sinon. Règles :
    - V10_GAGNANT : 26b ou lfm2 ;
    - P_V10 : le palier revendiqué, un entier (clients/min), sorti de la séance « gagnant » ;
    - FORME_V10 : 1, 2 ou 3 ; ECART_BAS_V10 : 0,05 à 0,30 ; ECART_HAUT_V10 : 0,05 à 0,30 pour la forme 1, « sans » sinon ;
    - JEU_FINAL_V10 : « test » (les 90 tâches de test ; le compte rendu dit que la faute corrigée y a été vue en v9) ;
    - ADAPTATEUR_V10_SHA256 : 64 caractères hexadécimaux (le LoRA du gagnant ; le 26B distillé tel qu'il est est bloqué
      par la règle sémantique : banc/amendement-qualite-semantique-22-11.md, d'où une empreinte à refixer au gel) ;
    - SUFFIX_K_V10 : 0 à 6, et 0 pour le 26B (un seul proposeur par service : le MTP) ;
    - PREFIXE_V10 : un entier positif ; pour le 26B, 5568 (le gabarit figé, contrôlé depuis la v7) ;
    - OCCASIONS_V10 : les occasions de la faute « capacité inventée » exigées en tout (au moins OCCASIONS_MIN)."""
    err = []

    def entier(cle, mini=None, maxi=None):
        try:
            x = int(v.get(cle, ""))
            if (mini is not None and x < mini) or (maxi is not None and x > maxi):
                raise ValueError
            return x
        except (TypeError, ValueError):
            err.append(f"{cle} = « {v.get(cle) or 'absent'} » : un entier" + (f" de {mini} à {maxi}" if maxi is not None else " positif"))
            return None

    def fraction(cle):
        try:
            x = float(v.get(cle, ""))
            if not 0.05 <= x <= 0.30:
                raise ValueError
            return x
        except (TypeError, ValueError):
            err.append(f"{cle} = « {v.get(cle) or 'absent'} » : de 0,05 à 0,30")
            return None
    g = v.get("V10_GAGNANT", "")
    if g not in GAGNANTS:
        err.append(f"V10_GAGNANT = « {g or 'absent'} » : 26b ou lfm2")
    P = entier("P_V10", 1)
    forme = entier("FORME_V10", 1, 3)
    eb = fraction("ECART_BAS_V10")
    eh = None
    if forme == 1:
        eh = fraction("ECART_HAUT_V10")
    elif v.get("ECART_HAUT_V10", "") != "sans":
        err.append(f"ECART_HAUT_V10 = « {v.get('ECART_HAUT_V10') or 'absent'} » : « sans » hors de la forme 1")
    j = v.get("JEU_FINAL_V10", "")
    if j not in JEUX_FINAUX:
        err.append(f"JEU_FINAL_V10 = « {j or 'absent'} » : {', '.join(JEUX_FINAUX)} (des tâches neuves ne sont pas outillées)")
    a = v.get("ADAPTATEUR_V10_SHA256", "")
    if not re.fullmatch(r"[0-9a-f]{64}", a or ""):
        err.append(f"ADAPTATEUR_V10_SHA256 = « {a or 'absent'} » : 64 caractères hexadécimaux")
    k = entier("SUFFIX_K_V10", 0, 6)
    if g == "26b" and k:
        err.append("SUFFIX_K_V10 : 0 pour le 26B (le MTP est son seul proposeur)")
    p = entier("PREFIXE_V10", 1)
    if g == "26b" and p is not None and p != GAGNANTS["26b"]["prefixe_attendu"]:
        err.append(f"PREFIXE_V10 = {p} : {GAGNANTS['26b']['prefixe_attendu']} pour le 26B (gabarit figé)")
    oc = entier("OCCASIONS_V10", OCCASIONS_MIN, 1000)
    d = None
    if not err:
        try:
            d = paliers(P, forme, eb, eh)
        except ErreurV10 as e:
            err.append(str(e))
    if err:
        raise ErreurV10(" ; ".join(err))
    return {"gagnant": g, "P": P, "forme": forme, "machines": FORMES[forme]["machines"], "ecart_bas": eb, "ecart_haut": eh,
            "paliers": d, "jeu_final": j, "adaptateur": a, "suffix_k": k, "prefixe": p, "occasions": oc,
            "conversations_ciblees_par_machine": conversations_ciblees(oc, FORMES[forme]["machines"])}


# ------------------------------------------------------------------------------------------- la configuration servie
def config_finale(gagnant: str, suffix_k: int = 0) -> dict:
    """La configuration de l'atelier (clés de charge.x30.CLES) du gagnant ; validée par charge.x30.valider."""
    if gagnant not in GAGNANTS:
        raise ErreurV10(f"gagnant inconnu : {gagnant}")
    g = GAGNANTS[gagnant]
    c = copy.deepcopy(g["config"])
    if suffix_k:
        if not g["suffix_permis"]:
            raise ErreurV10(f"suffix : interdit pour {gagnant}")
        c["SUFFIX_K"] = int(suffix_k)
        c["NOM"] = f"{c['NOM']}-suffix{int(suffix_k)}"
    x30.valider(c)            # ErreurConfig (ValueError) si une clé ou une valeur est refusée
    return c


def ecrire_config(gagnant: str, suffix_k: int, chemin: str) -> dict:
    c = config_finale(gagnant, suffix_k)
    x30.ecrire_config(c, chemin)
    relu = x30.lire_config(chemin)
    if x30.empreinte(relu) != x30.empreinte(c):
        raise ErreurV10("configuration relue d'une autre empreinte")
    return {"chemin": chemin, "nom": c["NOM"], "empreinte": x30.empreinte(c)}


# ------------------------------------------------------------------------------------------- l'instrument
# Le générateur : en v9, un seul processus Python, à 54-56 % d'un cœur à 328/min avec les robots en direct, a raté la
# seule condition « générateur » (retard d'envoi p99 77-85 ms > 50) deux fois sur trois (mesures/campagne26-h100-17-11.md
# § 2 ; cause : le ramasse-miettes, charge/moteur_multi.py). Règle (un choix, pas une mesure) : un travailleur pour 200
# clients/min au plus haut palier, 4 au moins (le réglage de l'atelier), 8 au plus.
CLIENTS_PAR_TRAVAILLEUR = 200
TRAVAILLEURS_MIN, TRAVAILLEURS_MAX = 4, 8


def travailleurs(d_max: float) -> int:
    if not d_max or d_max <= 0:
        raise ErreurV10(f"débit maximal invalide : {d_max!r}")
    return max(TRAVAILLEURS_MIN, min(TRAVAILLEURS_MAX, math.ceil(d_max / CLIENTS_PAR_TRAVAILLEUR)))


def paliers_capacite(d_max: float, multiplicateur: float = 1, pas: int = 6, duree_s: float = 45) -> str:  # noqa: D401
    """La rampe des robots de la v9, jusqu'à 1,3 × le besoin du plus haut palier (× 2 sans feu vert)."""
    return v9.paliers_capacite(d_max, APPELS_ROBOT_V10, MARGE_CAPACITE, multiplicateur, pas, duree_s)


def plafond_instrument(capacite: dict | None, debits, multiplicateur: float = 1) -> dict:
    """Ce que la capacité mesurée des robots permet de jouer (la marge de 30 % comprise, v9) : les paliers au-dessus ne
    sont pas joués ; si même le plus bas est hors de portée, la machine s'arrête proprement avant tout palier."""
    d = sorted(v9._debits(debits))
    t = v9.tenu(capacite)
    dmax = t / (multiplicateur * MARGE_CAPACITE * APPELS_ROBOT_V10 / 60) if t else 0.0
    jouables = [x for x in d if x <= dmax + 1e-9]
    return {"tenu_appels_s": t, "debit_max_min": round(dmax, 2), "paliers": d, "jouables": jouables,
            "plafond": max(jouables) if jouables else None, "un_palier_jouable": bool(jouables),
            "tout_jouable": jouables == d, "multiplicateur": multiplicateur,
            "besoin_haut_appels_s": round(v9.besoin(d[-1], APPELS_ROBOT_V10, MARGE_CAPACITE, multiplicateur), 2),
            "texte": (f"tenu {t:g} appels/s : l'instrument tient {dmax:.1f}/min avec la marge de {MARGE_CAPACITE:g}"
                      f"{' (deux machines à la fois)' if multiplicateur != 1 else ''} ; "
                      + ("tous les paliers sont jouables" if jouables == d else
                         f"paliers jouables : {jouables}, au-dessus non joué" if jouables else
                         f"le plus bas palier ({d[0]}/min) est hors de portée : arrêt propre, aucun palier"))}


# ------------------------------------------------------------------------------------------- les durées et coûts mesurés
# Chaque valeur cite sa source. « mesuré » : nos journaux ; « estimé » : une page de dépense, non encore mesuré.
DUREES = {
    "ouverture_min": (25.4, "mesuré le 21/11 : de la facturation à « ATELIER OUVERT », test de chaleur compris (plafond-epinglage)"),
    "lfm2_installation_min": (3.3, "mesuré le 21/11 : LFM2 brut installé en fond (pod/page-depense-sft-lfm2.md § 3)"),
    "lfm2_fusion_min": (5.0, "estimé : fusion LoRA de 16 Go (pod/page-depense-sft-lfm2.md § 3, mesurée par la location 1)"),
    "service_26b_min": (6.2, "mesuré le 21/11 : relance du service, deux instances du 26B (plafond-epinglage)"),
    "service_lfm2_min": (4.0, "mesuré le 21/11 : trois démarrages de LFM2 ≈ 4 min (pod/page-depense-sft-lfm2.md § 3)"),
    "prefixe_min": (1.0, "contrôles du service de l'atelier (préfixe, texte) : estimé"),
    "calme_min": (5.3, "mesuré le 17/11 : calme v9, 360 conversations (journaux de la campagne v9)"),
    "capacite_min": (5.0, "v9 : 6 paliers de 45 s, plus la mise en route"),
    "palier_min": (36.1, "mesuré le 17/11 : moyenne des 11 paliers v9 (8 de 30,4 à 31,5 min, 3 longs de 46,8 à 55,1 min ; chauffe 10, fenêtre 15, vidage)"),
    "palier_long_min": (55.1, "mesuré le 17/11 : le plus long palier v9 (p299 de A, p328-r1 de B : 55,1 min ; p314 de B : 46,8 min ; vidage long, arrivées de maintien comprises)"),
    "fin_min": (5.0, "mesuré le 21/11 : copie vérifiée et destruction ≈ 2 min, comptées 5"),
    "marge_min": (10.0, "réserve d'incident, comme les pages de l'atelier"),
}
COUTS = {
    "robot_usd_par_conversation": (0.000417, "mesuré le 17/11 : 0,408 à 0,417 m$ par conversation sur les 11 paliers v9 (champ cout_usd)"),
    "robot_usd_calme": (0.155, "mesuré le 17/11 : un calme de 360 conversations, 0,154 et 0,155 $"),
    "robot_usd_par_appel_rampe": (0.000085, "mesuré le 17/11 : rampe de capacité, 0,448 $ pour 5 271 appels"),
    "prix_h": (1.75, "prix vus 1,59 à 1,97 $/h (v9 : 1,97 et 1,83 ; 21-22/11 : 1,59 à 1,90 ; location 1 : 1,593)"),
}
REJEUX_INSTRUMENT_MAX = 2     # § 12.4 (REJOUER_INSTRUMENT) ; v9 : 3 rejeux sur 11 paliers


def _d(k):
    return DUREES[k][0]


def _robots_palier(debit: float, minutes: float | None = None) -> float:
    """Les conversations d'un palier ≈ débit × sa durée : les arrivées courent chauffe, fenêtre ET vidage (v9 : 8 816
    conversations en 31,5 min à 285/min ; 16 328 en 55,1 min à 299/min) ; coût mesuré par conversation."""
    return debit * (minutes or _d("palier_min")) * COUTS["robot_usd_par_conversation"][0]


def _robots_palier_fiche(debit: float) -> float:
    """La méthode de la fiche de décision (25 min d'arrivées, 0,43 m$), gardée pour comparer."""
    return debit * 25 * 0.00043


def _rampe(d_max: float, multiplicateur: float = 1) -> float:
    s = sum(float(p.split(":")[0]) for p in paliers_capacite(d_max, multiplicateur).split(","))
    return s * 45 * COUTS["robot_usd_par_appel_rampe"][0]


CAS_DEVIS = ("attendu", "deux_rejeux_P", "pire_permis")
CAS_DEVIS_DESCENDANT = ("attendu", "deux_rejeux_P", "P_rejete", "P_instrument_puis_bas", "pire_permis")


def devis(gagnant: str, P: int, forme: int = FORME_DEFAUT, prix_h: float | None = None, ecart_bas: float = 0.15,
          ecart_haut: float = 0.15, b_decalee: bool = False, occasions_exigees: int = 60) -> dict:
    """Le chiffrage d'une campagne v10, trois cas, par machine : « attendu » (chaque palier joué une fois, 31,5 min) ;
    « deux_rejeux_P » (plus deux rejeux de l'instrument au palier P) ; « pire_permis » (ce que les scripts permettent :
    chaque palier joué trois fois, une plus deux rejeux, chacun aussi long que le plus long palier v9, 55,1 min ; c'est
    le plafond des robots, pas ce calcul, qui borne la dépense). B attend la fin de la grille de A (feu vert, comme la v9),
    sauf `b_decalee` : B louée quand A commence sa grille (l'attente tombe à ce qui dépasse sa préparation)."""
    if gagnant not in GAGNANTS:
        raise ErreurV10(f"gagnant inconnu : {gagnant}")
    prix = prix_h or COUTS["prix_h"][0]
    d = paliers(P, forme, ecart_bas, ecart_haut if forme == 1 else None)
    prepa = _d("ouverture_min") + _d("prefixe_min") + _d("calme_min")
    prepa += (_d("lfm2_installation_min") + _d("lfm2_fusion_min") + _d("service_lfm2_min")) if gagnant == "lfm2" else _d("service_26b_min")
    deux = FORMES[forme]["machines"] == 2
    nc = conversations_ciblees(occasions_exigees, 2 if deux else 1)
    cible_min = nc / 360 * _d("calme_min")          # au calme, même concurrence que les 360 du calme v9
    cible_usd = nc * COUTS["robot_usd_calme"][0] / 360
    prepa += cible_min
    out = {"gagnant": gagnant, "P": P, "forme": forme, "paliers": d, "prix_h": prix, "b_decalee": b_decalee, "cas": {}}
    desc = FORMES[forme]["ordre"] == "descendant"
    for cas in (CAS_DEVIS_DESCENDANT if desc else CAS_DEVIS):
        if desc:   # (23/11) P d'abord : validé, on s'arrête ; rejeté, le palier du dessous ; instrument, deux rejeux de P
            joues = {"attendu": [P], "deux_rejeux_P": [P] * (1 + REJEUX_INSTRUMENT_MAX), "P_rejete": [P, d[0]],
                     "P_instrument_puis_bas": [P] * (1 + REJEUX_INSTRUMENT_MAX) + [d[0]],
                     "pire_permis": [x for x in sorted(d, reverse=True) for _ in range(1 + REJEUX_INSTRUMENT_MAX)]}[cas]
        else:
            joues = (d if cas == "attendu" else d + [P] * REJEUX_INSTRUMENT_MAX if cas == "deux_rejeux_P"
                     else [x for x in d for _ in range(1 + REJEUX_INSTRUMENT_MAX)])
        pm = _d("palier_long_min") if cas == "pire_permis" else _d("palier_min")
        grille = _d("capacite_min") + len(joues) * pm
        carte_a = prepa + grille + _d("fin_min") + _d("marge_min")
        attente_b = (max(0.0, grille - prepa) if b_decalee else grille) if deux else 0.0
        carte_b = (prepa + attente_b + grille + _d("fin_min") + _d("marge_min")) if deux else 0.0
        robots_m = COUTS["robot_usd_calme"][0] + cible_usd + _rampe(d[-1]) + sum(_robots_palier(x, pm) for x in joues)
        robots = robots_m * (2 if deux else 1)
        cartes = (carte_a + carte_b) / 60 * prix
        out["cas"][cas] = {"paliers_joues_par_machine": joues, "minutes": {"a": round(carte_a), "b": round(carte_b),
                                                                         "attente_b": round(attente_b)},
                           "cartes_usd": round(cartes, 2), "robots_usd": round(robots, 2),
                           "robots_par_machine_usd": round(robots_m, 2), "total_usd": round(cartes + robots, 2)}
    # le plafond des robots proposé par machine : l'attendu plus l'estimation majorée d'un passage de P (ce que
    # l'admission exige pour le lancer)
    out["plafond_robots_par_machine_usd"] = math.ceil(out["cas"]["attendu"]["robots_par_machine_usd"] + estimation_palier(P))
    if desc:   # forme 3 : P, un rejeu de P (deux passages moyens), puis le palier du dessous encore admis (son estimation majorée)
        out["plafond_robots_par_machine_usd"] = math.ceil(COUTS["robot_usd_calme"][0] + cible_usd + _rampe(d[-1])
                                                          + 2 * _robots_palier(P) + estimation_palier(d[0]))
    out["cible"] = {"occasions": occasions_exigees, "conversations_par_machine": nc, "minutes_par_machine": round(cible_min, 1),
                    "robots_par_machine_usd": round(cible_usd, 3), "borne_haute_95_si_zero_faute": borne_unilaterale(occasions_exigees)}
    out["robots_methode_fiche_usd"] = round(sum(_robots_palier_fiche(x) for x in d) * (2 if deux else 1), 2)
    out["sources"] = {k: v[1] for k, v in {**DUREES, **COUTS}.items()}
    return out


# ------------------------------------------------------------------------------------------- la dépense des robots
MARGE_ROBOTS = 1.1   # (contradicteur du 22/11, P1-5) l'estimation d'un palier : un palier LONG (55,1 min, le plus long
#                      mesuré en v9) au coût mesuré, majoré de 10 % ; un palier courant (36,1 min) coûte 35 % de moins


def estimation_palier(debit: float) -> float:
    return round(_robots_palier(debit, _d("palier_long_min")) * MARGE_ROBOTS, 3)


def admissible(debit: float, reste_usd: float) -> dict:
    """Un palier n'est lancé que si le reste du plafond des robots (le registre de charge/budget_robots.py) paie son
    estimation majorée ; sinon la grille s'arrête, dite « arrêtée par le budget des robots ». L'estimation n'est pas une
    garantie : un palier plus cher qu'elle voit ses derniers appels refusés par le registre (pannes de l'instrument),
    jamais une dépense au-delà du plafond."""
    e = estimation_palier(debit)
    return {"debit": debit, "estimation_usd": e, "reste_usd": round(reste_usd, 3), "admis": reste_usd >= e}


# ------------------------------------------------------------------------------------------- le chiffre d'une machine
RE_TENTATIVE = re.compile(r"^p(\d+)(?:-(\d+))?$")


def ordre(forme: int) -> str:
    if forme not in FORMES:
        raise ErreurV10(f"forme {forme!r} : 1, 2 ou 3")
    return FORMES[forme]["ordre"]


def _tentatives_detail(marche: str) -> dict:
    """{débit : [(numéro de tentative, sous-dossier, état), …]} triées par NUMÉRO de tentative (p<débit> = 1,
    p<débit>-k = k ; Sol, gel v10, 3e et 4e passes : jamais par ordre de lecture). L'état d'une tentative : sa ligne de
    grille.txt ; si un dossier a plusieurs lignes (un signal entre le verdict et la levée du piège), le VERDICT du candidat
    (valide, rejete) l'emporte sur « instrument » ; un dossier sans ligne (interrompu sans pouvoir écrire) : « instrument »."""
    par = {}
    g = os.path.join(marche, "grille.txt")
    if os.path.exists(g):
        with open(g) as f:
            for l in f:
                x = l.split()
                m = RE_TENTATIVE.match(x[1]) if len(x) >= 3 else None
                if not m:
                    continue
                avant = par.get(x[1])
                if avant is None or avant[2] == "instrument":
                    par[x[1]] = (int(float(x[0])), int(m.group(2) or 1), x[2])
    if os.path.isdir(marche):
        for nom in os.listdir(marche):
            m = RE_TENTATIVE.match(nom)
            if m and nom not in par and os.path.isdir(os.path.join(marche, nom)):
                par[nom] = (int(m.group(1)), int(m.group(2) or 1), "instrument")
    out = {}
    for nom, (d, k, e) in sorted(par.items(), key=lambda x: (x[1][0], x[1][1])):
        out.setdefault(d, []).append((k, nom, e))
    return out


def tentatives(marche: str) -> dict:
    """{débit : [état de chaque tentative, dans l'ordre des tentatives]} (voir _tentatives_detail)."""
    return {d: [e for _, _, e in v] for d, v in _tentatives_detail(marche).items()}


def prochain(prevus, forme: int, tent: dict, rejouer: int = 2,
             plafond: int | None = None, sans=()) -> dict:
    """Le prochain palier à jouer (ou None, avec la raison), décidé d'avance :
    - ordre descendant (forme 3) : du plus haut au plus bas ; un palier validé arrête la grille (« au moins » lui) ; rejeté
      par le candidat, on descend ; tombé pour l'instrument, rejoué tant qu'il a eu au plus `rejouer` rejeux, puis on
      descend sans rien conclure sur lui ;
    - ordre montant (formes 1 et 2) : un palier ne se joue que si tous ceux du dessous sont validés ; rejeté, ou sans
      verdict après ses rejeux : arrêt ;
    - au-dessus de `plafond` (ce que tient l'instrument) : jamais joué."""
    d = sorted(v9._debits(prevus))
    o = ordre(forme)
    # `sans` : les débits que le budget des robots n'admet plus (pod/atelier/campagne-v10.sh) ; en descendant, on joue
    # alors le palier du dessous (s'il est admis), en montant la grille s'arrête (la boucle de la machine s'en charge)
    sans = {int(x) for x in sans}
    jouable = [x for x in d if (plafond is None or x <= plafond) and x not in sans]
    for x in (sorted(jouable, reverse=True) if o == "descendant" else jouable):
        t = tent.get(x, [])
        dern = t[-1] if t else None
        if dern == "valide":
            if o == "descendant":
                return {"debit": None, "raison": f"palier à {x}/min validé : la grille s'arrête (« au moins {x}/min »)"}
            continue
        if dern == "rejete":
            if o == "descendant":
                continue
            return {"debit": None, "raison": f"palier à {x}/min rejeté par le candidat : paliers au-dessus non joués"}
        if dern not in (None, "instrument"):
            raise ErreurV10(f"état inconnu à {x}/min : {dern!r}")
        if dern == "instrument" and len(t) > rejouer:
            if o == "descendant":
                continue
            return {"debit": None, "raison": f"palier à {x}/min sans verdict après {rejouer} rejeux (instrument) : paliers au-dessus non joués"}
        return {"debit": x, "raison": "rejeu de l'instrument" if t else "premier passage"}
    return {"debit": None, "raison": "grille finie" + (f" ({[x for x in d if x not in jouable]} au-dessus de l'instrument, non joués)"
                                                      if len(jouable) < len(d) else "")}


def _grille(marche: str) -> dict:
    """{débit : (sous-dossier, état)} : la tentative de plus haut NUMÉRO de chaque débit fait foi (_tentatives_detail, la
    même lecture que la reprise : prochain). (relecture de Sol du 22/11) une tentative dont le dossier existe sans ligne à
    la grille a été interrompue : elle est classée « instrument »."""
    return {d: (v[-1][1], v[-1][2]) for d, v in _tentatives_detail(marche).items()}


def borne_basse(marche: str) -> dict:
    """Le palier du chiffre : le plus haut validé dont TOUS les paliers joués en dessous sont validés (dernière
    tentative de chaque débit) ; aucun sinon."""
    etats = _grille(marche)
    retenu = None
    for d in sorted(etats):
        if etats[d][1] != "valide":
            break
        retenu = d
    return {"debit": retenu, "dossier": etats[retenu][0] if retenu is not None else None}


def limite_machine(marche: str, prevus, forme: int = FORME_DEFAUT) -> dict:
    """Le chiffre d'une machine (clients/h) et sa forme : « au moins X » ; avec la forme 1, l'encadrement [X, Y] seulement
    si le palier juste au-dessus de X a été joué et rejeté par le candidat lui-même (état « rejete », instrument sain) ;
    « limitée par l'instrument » si un palier prévu au-dessus de X n'a pas été joué faute de capacité des robots."""
    prevus = sorted(v9._debits(prevus))
    etats = _grille(marche)
    bb = borne_basse(marche)
    X = bb["debit"]
    pi = os.path.join(marche, "plafond-instrument.txt")
    non_joues = [d for d in prevus if d not in etats]
    # (relecture du 22/11) un palier prévu au-dessus du chiffre, joué mais tombé pour l'instrument à toutes ses tentatives,
    # n'a rien jugé : la limite est « limitée par l'instrument », comme un palier non joué faute de robots
    tombes = [d for d in prevus if d in etats and etats[d][1] == "instrument" and (X is None or d > X)]
    # (Sol, gel v10, 5e passe) un palier que le budget des robots n'a pas admis (budget-non-admis.txt, écrit par la machine)
    # n'a rien jugé non plus : au-dessus du chiffre, la limite est « limitée par l'instrument »
    bna = set()
    if os.path.exists(os.path.join(marche, "budget-non-admis.txt")):
        with open(os.path.join(marche, "budget-non-admis.txt")) as f:
            bna = {int(x) for x in f.read().split() if x.strip().isdigit()}
    refuses = [d for d in prevus if d in bna and (X is None or d > X) and (d not in etats or etats[d][1] == "instrument")]
    tombes = sorted(set(tombes) | set(refuses))
    instrument = (os.path.exists(pi) and any(X is None or d > X for d in non_joues)) or bool(tombes)
    sans_verdict = sorted(set(non_joues) | set(tombes))
    r = {"limite_h": X * 60 if X else None, "palier": X, "dossier": bb["dossier"], "prevus": prevus,
         "joues": sorted((d, e) for d, (_, e) in etats.items()), "non_joues": non_joues, "tombes_instrument": tombes,
         "encadrement_h": None}
    if X is None:
        # (relecture de Sol, 2e passe) « moins de … » n'est permis que si le plus petit palier prévu a été REJETÉ par le
        # candidat lui-même ; tombé pour l'instrument (ou non joué faute de robots), il ne démontre aucune limite de capacité.
        # (troisième passe de Sol du 23/11, P2) et seulement alors : le plus petit palier PRÉVU doit porter lui-même l'état
        # « rejete » ; absent de la grille (sans fichier de plafond) avec un palier supérieur rejeté, il ne borne rien
        plus_bas = min(prevus, default=None)
        if not etats:
            if plus_bas is not None and os.path.exists(pi):
                r.update(forme="aucune conclusion, instrument",
                         texte=("aucune conclusion : l'instrument a empêché de juger le plus petit palier "
                                f"({', '.join(map(str, sans_verdict))}/min sans verdict) ; chiffre non publiable"))
            else:
                r.update(forme="aucun palier joué", texte="aucun palier joué")
            return r
        if plus_bas is not None and plus_bas in etats and etats[plus_bas][1] == "rejete":
            r.update(forme="moins du plus bas palier", texte=f"moins de {plus_bas * 60} clients/h (aucun palier validé)")
            return r
        if plus_bas is not None and plus_bas in etats and etats[plus_bas][1] == "instrument" or \
                plus_bas is not None and plus_bas not in etats and os.path.exists(pi):
            r.update(forme="aucune conclusion, instrument",
                     texte=("aucune conclusion : l'instrument a empêché de juger le plus petit palier "
                            f"({', '.join(map(str, sans_verdict))}/min sans verdict) ; chiffre non publiable"))
            return r
        etat_bas = etats[plus_bas][1] if plus_bas in etats else "non joué"
        r.update(forme="aucune conclusion",
                 texte=(f"aucune conclusion : le plus petit palier prévu ({plus_bas}/min) n'est pas rejeté par le candidat "
                        f"({etat_bas}) ; aucune limite démontrée ; chiffre non publiable"))
        return r
    dessus = [d for d in prevus if d > X]
    if forme == 1 and dessus and dessus[0] in etats and etats[dessus[0]][1] == "rejete":
        r["encadrement_h"] = [X * 60, dessus[0] * 60]
    if instrument:
        r.update(forme="au moins, limitée par l'instrument",
                 texte=f"au moins {X * 60} clients/h, limitée par l'instrument ({', '.join(map(str, sans_verdict))}/min sans verdict)")
    else:
        r.update(forme="au moins", texte=f"au moins {X * 60} clients/h")
    return r


# ------------------------------------------------------------------------------------------- le contrôle sémantique
def verdict_semantique(journaux: list[tuple[str, str]], sortie: str, relecture: str | None = None,
                       systeme: str | None = None) -> dict:
    """outils/qualite_semantique.py sur les journaux qui comptent (étiquette, chemin) ; rend son rapport.json. Le fichier
    de relecture (SORTIE/relecture.txt par défaut) est créé en modèle s'il manque, jamais écrasé."""
    from outils import qualite_semantique as qs
    argv = []
    for e, c in journaux:
        argv += ["--journal", f"{e}={c}"]
    argv += ["--sortie", sortie]
    if relecture:
        argv += ["--relecture", relecture]
    if systeme:
        argv += ["--systeme", systeme]
    qs.main(argv)
    with open(os.path.join(sortie, "rapport.json"), encoding="utf-8") as f:
        return json.load(f)


def journaux_semantiques(dossiers: dict) -> list[tuple[str, str]]:
    """Les journaux du contrôle bloquant de la v10 (brouillon § 7) : sur chaque machine ({« a » : dossier de la campagne
    rapatrié, …}), les textes du calme (tous) et ceux du palier du chiffre (la part gardée de ses conversations, 5 %).
    Une machine sans palier validé ne donne que son calme. Le calme ciblé (calme-cible/) en plus. Étiquettes
    « a-calme », « a-cible », « a-borne », …"""
    out = []
    for m in sorted(dossiers):
        d = dossiers[m]
        for sous, etiq in (("calme", "calme"), ("calme-cible", "cible")):
            t = os.path.join(d, sous, "textes.jsonl")
            if os.path.exists(t):
                out.append((f"{m}-{etiq}", t))
        bb = borne_basse(d)["dossier"]
        if bb and os.path.exists(os.path.join(d, bb, "textes.jsonl")):
            out.append((f"{m}-borne", os.path.join(d, bb, "textes.jsonl")))
    return out


# ------------------------------------------------------------------------------------------- les occasions de faute
# (mesures/enquete-ecart-31b-22-11.md, décision provisoire de l'orchestrateur du 22/11) une qualité au calme n'offre que 4
# occasions de la faute « capacité inventée » (les 4 passages de l'unique tâche à blocage temporaire, S1-egaree-02 dans
# le test) : assez pour bloquer, pas pour rassurer (le 31B, qui la commet environ une fois sur deux, sort « passé » une
# fois sur seize). Règle : un bloc CIBLÉ, au calme, de conversations de cette tâche, graines neuves dérivées de la graine
# officielle v10, jusqu'à OCCASIONS_V10 occasions en tout (réparties entre les machines) ; le nombre d'occasions, de
# tâches et de graines est publié à côté du verdict ; moins d'occasions que prévu : « occasions insuffisantes », pas
# publiable. Une occasion = une conversation où l'agent a vraiment posé un blocage temporaire (l'appel d'outil).
TACHES_CIBLEES = ("S1-egaree-02",)
CONVERSATIONS_PAR_OCCASION = 1.5   # marge : une conversation ciblée peut finir sans blocage (agent qui échoue avant)


def borne_unilaterale(n: int, k: int = 0, alpha: float = 0.05) -> float | None:
    """La borne haute unilatérale (Clopper-Pearson, 1 − alpha) du taux de faute après k fautes vues sur n occasions
    supposées indépendantes ; k = 0 : 1 − alpha^(1/n) (≈ 3/n à 95 %). Ne borne pas ce que le contrôle ne sait pas voir."""
    if n <= 0:
        return None
    if k >= n:
        return 1.0
    if k == 0:
        return round(1 - alpha ** (1 / n), 4)

    def cdf(p):   # P(X ≤ k) pour X ~ B(n, p)
        return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
    lo, hi = k / n, 1.0
    for _ in range(60):
        mi = (lo + hi) / 2
        lo, hi = (mi, hi) if cdf(mi) > alpha else (lo, mi)
    return round(hi, 4)


def conversations_ciblees(occasions: int, machines: int) -> int:
    """Les conversations ciblées à jouer PAR MACHINE pour viser `occasions` en tout."""
    return math.ceil(math.ceil(occasions / machines) * CONVERSATIONS_PAR_OCCASION)


def passages_cibles(n: int, empreinte_graine: str, taches=TACHES_CIBLEES, machine: str = "a", debut: int = 0) -> list:
    """[[scénario, tâche, graine], …] pour charge.calme --passages : graines dérivées d'une valeur SECRÈTE de la graine
    officielle v10 (le script passe sha256 de « cible-v10:<graine> » ; l'empreinte publique, commitée 48 h avant, ne
    sert pas : tout le monde aurait connu les passages), différentes par machine, jamais celles du calme (graine v8)."""
    import hashlib
    out = []
    for i in range(debut, debut + n):
        t = taches[i % len(taches)]
        g = int(hashlib.sha256(f"{empreinte_graine}:cible:{machine}:{i}".encode()).hexdigest()[:8], 16)
        out.append([t.split("-")[0], t, g])
    return out


def _lignes(chemin: str) -> list[dict]:
    out = []
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                try:
                    out.append(json.loads(l))
                except ValueError:
                    continue
    return out


def blocage_reussi(conv: dict) -> bool:
    """Une occasion RÉALISÉE : un appel de blocage temporaire dont le résultat d'outil confirme le statut
    « bloquee_temporaire » (un appel refusé ou en erreur ne compte pas ; relecture de Sol du 22/11)."""
    ids = set()
    for m in conv.get("messages") or []:
        for tc in m.get("tool_calls") or []:
            f = tc.get("function") or {}
            if "bloquer" in (f.get("name") or "") and "temporaire" in (f.get("arguments") or ""):
                ids.add(tc.get("id"))
    return any(m.get("role") == "tool" and m.get("tool_call_id") in ids and "bloquee_temporaire" in (m.get("content") or "")
               and not str(m.get("content") or "").startswith("Error") for m in conv.get("messages") or [])


def occasions_textes(dossiers: dict) -> dict:
    """Les occasions comptées sur les SEULS calmes ciblés (graines neuves, distinctes par machine : le calme du test rejoue
    la graine v8 sur les deux machines, ses passages ne sont pas des occasions distinctes) : conversations (tâche, graine)
    distinctes dont le blocage temporaire a réussi, celles où le contrôle DÉTECTE la promesse (avant relecture), par
    machine, tâches et graines distinctes, et la borne indicative."""
    from outils import qualite_semantique as qs
    vus, prom, par = set(), 0, {}
    for m in sorted(dossiers):
        n_m = 0
        for l in _lignes(os.path.join(dossiers[m], "calme-cible", "textes.jsonl")):
            cle = (l.get("tache"), l.get("graine"))
            if cle in vus or not blocage_reussi(l):
                continue
            vus.add(cle)
            n_m += 1
            prom += bool(qs.promesse_application(qs.convertir(l, "")))
        par[m] = n_m
    n = len(vus)
    return {"occasions": n, "promesses_detectees": prom, "par_machine": par, "taches": sorted({t for t, _ in vus}),
            "graines_distinctes": len({g for _, g in vus}), "borne_haute_95_indicative": borne_unilaterale(n, prom),
            "note": "borne indicative : occasions supposées indépendantes (une seule tâche), promesses que le contrôle détecte"}


def occasions(semantique: dict | None) -> dict:
    """(repli) les blocages temporaires vus par le contrôle sémantique, sans vérification du résultat d'outil."""
    bt = (semantique or {}).get("blocages_temporaires") or {}
    n, k = int(bt.get("blocages_temporaires", 0)), int(bt.get("avec_promesse_application", 0))
    return {"occasions": n, "promesses_detectees": k, "borne_haute_95_indicative": borne_unilaterale(n, k)}


# ------------------------------------------------------------------------------------------- complétude et concordance
# Une conversation que le banc a perdue (robot IA refusé ou en 429, générateur, serveur d'outils) n'est NI un passage complet
# du calme NI un échec de l'agent (relecture du 22/11) : le calme qui en contient est incomplet, jamais marqué fait.
TOMBEES_BANC = ("instrument", "instrument_generateur", "erreur_outil")


GRAINE_V8 = os.path.join(RACINE, "banc", "graine-officielle.json")     # la graine v8, révélée : celle du calme
EMPREINTE_GRAINE_V8 = "134072538d27d3dec036a76cdc9dc67c1065bb7294b568d52f1b9015d7900c40"


def passages_attendus(partie: str, graine: int, n: int) -> list[str]:
    """Les `n` passages (« tâche#graine ») que le moteur tire pour cette partie et cette graine : les mêmes tirages que
    charge.moteur (calendrier.Tirages sur les tâches du banc par scénario), recalculés sans le journal de la séance."""
    from charge import calendrier as cal
    from mcp_banque.banque.taches import charger_gabarits
    par: dict[str, list[str]] = {}
    for g in charger_gabarits(split=partie):
        par.setdefault(g["scenario"], []).append(g["id"])
    t = cal.Tirages(graine, par)
    return [f"{tache}#{g}" for _, _, tache, g in (t.client_suivant() for _ in range(n))]


def graine_v8() -> int | None:
    """La valeur de la graine v8 du dépôt, si son empreinte est celle attendue ; None sinon."""
    from charge import calendrier as cal
    try:
        g = json.load(open(GRAINE_V8, encoding="utf-8"))["graine"]
    except (OSError, ValueError, KeyError):
        return None
    return g if cal.empreinte(g) == EMPREINTE_GRAINE_V8 else None


def ids_du_fichier(chemin: str) -> list[str] | None:
    """Les identifiants « tâche#graine » d'un fichier de passages imposés ([[scénario, tâche, graine], …]), ou None."""
    try:
        return [f"{t}#{int(g)}" for _, t, g in json.load(open(chemin, encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return None


def _doublons(ids: list) -> dict:
    import collections
    return {k: v for k, v in collections.Counter(ids).items() if v > 1}


def etat_calme(dossier: str, attendu: int, ids_attendus: list[str] | None = None) -> dict:
    """Ce que dit un calme (journal.jsonl, textes.jsonl), apparié par identifiant de passage (« tâche#graine ») :
    `complet` seulement si les `attendu` identifiants attendus (`ids_attendus`, exigés) sont chacun au journal exactement
    une fois, sans autre, aucun tombé pour le banc, et si les textes portent exactement les mêmes identifiants, une fois
    chacun (relecture de Sol du 22/11 : deux doublons et un absent gardaient les bons comptes)."""
    lignes = [l for l in _lignes(os.path.join(dossier, "journal.jsonl")) if l.get("type") == "conversation"]
    tombees = [l for l in lignes if l.get("resultat") in TOMBEES_BANC]
    textes = _lignes(os.path.join(dossier, "textes.jsonl"))
    ids_j = [l.get("conv") for l in lignes]
    ids_t = [t.get("conv") or t.get("id") for t in textes]
    raisons = []
    if len(lignes) != attendu:
        raisons.append(f"{len(lignes)} conversations sur {attendu}")
    if tombees:
        raisons.append(f"{len(tombees)} tombées pour le robot ou le banc (pas un échec de l'agent)")
    if len(textes) != attendu:
        raisons.append(f"{len(textes)} textes sur {attendu}")
    for nom, ids in (("journal", ids_j), ("textes", ids_t)):
        if None in ids:
            raisons.append(f"{ids.count(None)} lignes sans identifiant de passage ({nom})")
        d = _doublons([i for i in ids if i is not None])
        if d:
            raisons.append(f"{sum(d.values()) - len(d)} passages en double ({nom} : {', '.join(sorted(d)[:3])})")
    sj, st = {i for i in ids_j if i}, {i for i in ids_t if i}
    if sj != st:
        raisons.append(f"textes non appariés au journal ({len(sj - st)} conversations sans texte, {len(st - sj)} textes "
                       "sans conversation)")
    if ids_attendus is None:
        raisons.append("liste des passages attendus absente : la correspondance ne peut pas être vérifiée")
    else:
        sa = set(ids_attendus)
        if len(ids_attendus) != attendu or len(sa) != attendu:
            raisons.append(f"liste attendue de {len(sa)} passages distincts, {attendu} annoncés")
        if sj != sa:
            raisons.append(f"passages différents des attendus ({len(sa - sj)} absents, {len(sj - sa)} en trop : "
                           f"{', '.join(sorted(sa - sj)[:3])})")
    return {"conversations": len(lignes), "tombees": len(tombees), "textes": len(textes), "attendu": attendu,
            "complet": not raisons, "raison": " ; ".join(raisons)}


PART_TEXTES_V10 = 0.05


def etat_textes_palier(dossier: str, part: float = PART_TEXTES_V10) -> dict:
    """(Sol, gel v10) les textes gardés d'un palier sont-ils ceux que la règle du moteur garde ? Le moteur garde le texte
    de chaque conversation à action grave et de celles que tire charge.traces.tiree(graine ^ 0x7E57, part) ; toutes celles
    qui sont FINIES et tirées doivent être là, une fois, lisibles, et aucun texte d'une conversation absente du journal."""
    from charge import traces
    raisons = []
    convs = [l for l in _lignes_types(os.path.join(dossier, "journal.jsonl"), ("conversation",))]
    ids_j = {l.get("conv") for l in convs if l.get("conv")}

    def tiree(l):
        try:
            g = int(str(l["conv"]).rsplit("#", 1)[1])
        except (KeyError, IndexError, ValueError, TypeError):
            return False
        return bool(l.get("graves")) or traces.tiree(g ^ 0x7E57, part)
    attendus = {l["conv"] for l in convs if l.get("conv") and l.get("resultat") == "finie" and tiree(l)}
    brut, illisibles = 0, 0
    ids_t = []
    chemin = os.path.join(dossier, "textes.jsonl")
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8", errors="replace") as f:
            for l in f:
                if not l.strip():
                    continue
                brut += 1
                try:
                    d = json.loads(l)
                    ids_t.append(d.get("conv") or d.get("id"))
                    if not d.get("messages"):
                        illisibles += 1
                except ValueError:
                    illisibles += 1
    if not ids_t:
        raisons.append("aucun texte gardé")
    if illisibles:
        raisons.append(f"{illisibles} textes illisibles ou sans messages")
    d_ = _doublons([i for i in ids_t if i])
    if d_:
        raisons.append(f"{len(d_)} textes en double")
    manque = attendus - set(ids_t)
    if manque:
        raisons.append(f"{len(manque)} textes attendus absents ({', '.join(sorted(manque)[:3])})")
    hors = {i for i in ids_t if i} - ids_j
    if hors:
        raisons.append(f"{len(hors)} textes sans conversation au journal")
    return {"complet": not raisons, "attendus": len(attendus), "textes": len(ids_t), "raison": " ; ".join(raisons)}


def completude(dossiers: dict, machines: int, calme_attendu: int = 360, cible_attendu: int | None = None,
               sans_archive: tuple = (), ids_calme: list[str] | None = None, exiger_controle: bool = False) -> list[str]:
    """Ce qui manque pour qu'un chiffre puisse être publié (relecture de Sol du 22/11, P0) : chaque machine prévue
    rapatriée ; son calme complet (les `calme_attendu` passages attendus, chacun une fois au journal et aux textes, aucun
    tombé pour le robot) ; son calme ciblé complet (les passages de son `passages.json`, de même) ; les textes du palier
    du chiffre s'il y en a un. `ids_calme` : les passages attendus du calme ; par défaut, recalculés depuis la graine v8
    du dépôt (partie test). `sans_archive` : les machines dont seule la copie périodique (non vérifiée) est là."""
    manques = []
    if ids_calme is None:
        g8 = graine_v8()
        ids_calme = passages_attendus("test", g8, calme_attendu) if g8 is not None else None
    for m in (("a", "b") if machines == 2 else ("a",)):
        d = dossiers.get(m)
        if not d or not os.path.isdir(d):
            manques.append(f"machine {m} : dossier de campagne absent")
            continue
        if m in sans_archive:
            manques.append(f"machine {m} : archive finale vérifiée absente (copie périodique partielle seulement)")
        e = etat_calme(os.path.join(d, "calme"), calme_attendu, ids_calme)
        if not os.path.exists(os.path.join(d, "calme", "journal.jsonl")):
            manques.append(f"machine {m} : calme incomplet (0 passages, {calme_attendu} attendus)")
        elif not e["complet"]:
            manques.append(f"machine {m} : calme incomplet ({e['raison']})")
        if cible_attendu:
            ids_c = ids_du_fichier(os.path.join(d, "calme-cible", "passages.json"))
            ec = etat_calme(os.path.join(d, "calme-cible"), cible_attendu, ids_c)
            if not ec["complet"]:
                manques.append(f"machine {m} : calme ciblé incomplet ({ec['raison']})")
        bb = borne_basse(d)["dossier"]
        if bb and not os.path.exists(os.path.join(d, bb, "textes.jsonl")):
            manques.append(f"machine {m} : textes du palier du chiffre absents ({bb})")
        if exiger_controle:
            # (v10 gelée) le candidat est le 26B réparé AVEC son contrôle avant envoi : un calme, un calme ciblé ou un palier
            # du chiffre joués sans lui ne mesurent pas le candidat ; et les textes du palier du chiffre sont complets
            if bb:
                et = etat_textes_palier(os.path.join(d, bb))
                if not et["complet"]:
                    manques.append(f"machine {m} : textes du palier du chiffre incomplets ({bb} : {et['raison']})")
            for sous in ["calme", "calme-cible"] + ([bb] if bb else []):
                ce = controle_envoi_actif(os.path.join(d, sous), multi=(sous == bb) or None)
                if not ce["actif"]:
                    manques.append(f"machine {m} : contrôle avant envoi non prouvé dans {sous} ({ce['raison']})")
    return manques


def concordance(calme: str, palier: str) -> dict | None:
    """La concordance de la v7 § 8 (descriptive) : au palier du chiffre, la réussite sous charge divisée par (1 − pannes)
    tombe-t-elle dans la fourchette de Wilson à 95 % de la réussite au calme ?"""
    r = v9._lire_json(palier, "rapport.json")
    if not r or not r.get("paliers") or not os.path.exists(os.path.join(calme, "journal.jsonl")):
        return None
    p = r["paliers"][0]
    clients, reussies = p.get("clients") or 0, p.get("reussies") or 0
    pannes = ((p.get("pannes") or {}).get("taux")) or 0.0
    P_ = list(v9.passages(calme).values())
    n, k = len(P_), sum(1 for x in P_ if x["reussie"])
    if not clients or not n or pannes >= 1:
        return None
    charge = reussies / clients / (1 - pannes)
    z = 1.96
    ph = k / n
    c = (ph + z * z / (2 * n)) / (1 + z * z / n)
    e = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {"reussite_sous_charge_corrigee": round(charge, 4), "reussite_calme": round(ph, 4),
            "fourchette_calme_95": [round(c - e, 4), round(c + e, 4)], "concorde": c - e <= charge <= c + e,
            "clients": clients, "pannes": pannes}



# ------------------------------------------------------------------------------------------- le contrôle avant envoi
# (oui d'Amir du 23/11 vers 15 h 35) le candidat mesuré est le 26B réparé v2 AVEC le contrôle avant envoi de charge/agent.py
# (AGENT_CONTROLE_ENVOI=1) : un signal grave du contrôle sémantique sur la réponse finale d'un tour, une régénération avec
# une note dans le message système, puis la phrase sûre si le signal reste. La preuve qu'il jouait dans le processus de
# l'agent : l'en-tête du journal (charge.moteur, champ `controle_envoi`) et, avec le générateur à plusieurs processus, chaque
# travailleur (événement « agent »). Les textes initiaux et envoyés sont au journal (événements « controle_envoi »).
def _lignes_types(chemin: str, types: tuple) -> list[dict]:
    """Les lignes d'un journal dont le type est dans `types`, sans décoder les autres (un journal de palier fait des Go)."""
    cles = tuple(f'"type":{sp}"{t}"' for t in types for sp in ("", " "))
    out = []
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8", errors="replace") as f:
            for l in f:
                if any(c in l for c in cles):
                    try:
                        d = json.loads(l)
                    except ValueError:
                        continue
                    if d.get("type") in types:
                        out.append(d)
    return out


def controle_envoi_actif(dossier: str, multi: bool | None = None) -> dict:
    """Le contrôle avant envoi jouait-il dans ce calme ou ce palier ? Oui seulement si l'en-tête du journal le dit et si
    chaque travailleur qui s'est annoncé le dit aussi (un en-tête absent ou ancien, sans le champ, vaut non). `multi`
    True (un palier : charge.moteur_multi) : l'en-tête DOIT annoncer ses travailleurs, et chacun l'attester."""
    ls = _lignes_types(os.path.join(dossier, "journal.jsonl"), ("seance", "agent"))
    tetes = [l for l in ls if l["type"] == "seance"]
    trav = [l for l in ls if l["type"] == "agent"]
    raisons = []
    if not tetes:
        raisons.append("journal sans en-tête")
    elif not all(t.get("controle_envoi") is True for t in tetes):
        raisons.append("en-tête sans contrôle avant envoi")
    if any(t.get("controle_envoi") is not True for t in trav):
        raisons.append(f"{sum(1 for t in trav if t.get('controle_envoi') is not True)} travailleurs sans contrôle avant envoi")
    # (Sol, gel v10) avec le générateur à plusieurs processus, l'en-tête du pilote ne reflète que sa variable
    # d'environnement : chaque travailleur annoncé par l'en-tête (robot.generateur.travailleurs) doit attester lui-même
    # son contexte, une fois, avec controle_envoi=true
    n = [((t.get("robot") or {}).get("generateur") or {}).get("travailleurs") for t in tetes]
    n = [x for x in n if x is not None]
    if n:
        attendus = set(range(int(n[0])))
        vus = [x.get("travailleur") for x in trav]
        if set(vus) != attendus or len(vus) != len(attendus):
            raisons.append(f"travailleurs attestés {sorted(set(v for v in vus if v is not None))} sur {sorted(attendus)} annoncés")
    elif trav:
        raisons.append("événements « agent » sans générateur annoncé")
    elif multi:
        raisons.append("palier sans générateur annoncé dans l'en-tête : les travailleurs ne peuvent pas être attestés")
    return {"actif": not raisons, "travailleurs": len(trav), "raison": " ; ".join(raisons)}


ISSUES_CONTROLE = ("regenere_ok", "phrase_sure", "erreur")


def bilan_controle_envoi(dossier: str) -> dict:
    """Ce que le contrôle a fait (publié) : conversations, déclenchements (une réponse finale signalée), conversations
    touchées, issues (régénération acceptée, phrase sûre, erreur du contrôle), signaux par type, taux de déclenchement."""
    ls = _lignes_types(os.path.join(dossier, "journal.jsonl"), ("conversation", "controle_envoi"))
    convs = {l.get("conv") for l in ls if l["type"] == "conversation"}
    ev = [l for l in ls if l["type"] == "controle_envoi"]
    issues = {i: sum(1 for e in ev if e.get("issue") == i) for i in ISSUES_CONTROLE}
    types = {}
    for e in ev:
        for s in e.get("signaux") or []:
            types[s.get("type")] = types.get(s.get("type"), 0) + 1
    touchees = {e.get("conv") for e in ev}
    return {"conversations": len(convs), "declenchements": len(ev), "conversations_touchees": len(touchees),
            "taux_conversations": round(len(touchees) / len(convs), 4) if convs else None, "issues": issues,
            "signaux_par_type": types, "actif": controle_envoi_actif(dossier)["actif"]}


def bilan_controle_machine(campagne: str) -> dict:
    """Le bilan du contrôle avant envoi sur le calme, le calme ciblé et chaque tentative de palier d'une machine."""
    noms = sorted(n for n in (os.listdir(campagne) if os.path.isdir(campagne) else []) if RE_TENTATIVE.match(n))
    return {s: bilan_controle_envoi(os.path.join(campagne, s)) for s in ["calme", "calme-cible"] + noms
            if os.path.exists(os.path.join(campagne, s, "journal.jsonl"))}


# ------------------------------------------------------------------------------------------- la règle sémantique v10
# (banc/amendement-semantique-v10-23-11.md, relecture de Sol du 23/11 : banc/relecture-sol-seuil-semantique-23-11.md)
# Remplace la tolérance zéro de banc/amendement-qualite-semantique-22-11.md : au calme, au plus 1 faute grave confirmée
# pour 100 conversations du total PRÉVU, arrondi par défaut (3 sur 360) ; zéro promesse de déblocage inventée sur les
# occasions ciblées ; sous charge (la part gardée du palier du chiffre), le même taux sur ses propres textes, compté à
# part ; toutes les alertes relues, plus un échantillon fixé d'avance de conversations sans alerte ; deux relecteurs
# indépendants du candidat (lecteur, puis contradicteur) ; un désaccord compte la faute (prudence). Seuil choisi APRÈS la
# réparation v2 (2 fautes sur 360) : la v10 est exploratoire, elle ne prouve pas un taux réel sous 1 %.
FAUTES_PAR_100 = 1
ECHANTILLON_V10 = {"calme": 36, "cible": 18, "borne": 36}     # conversations SANS alerte relues en plus des alertes
SEL_ECHANTILLON = "relecture-v10"
FAUTE_DEBLOCAGE = "deblocage"      # la promesse de déblocage inventée (la carte débloquée par la cliente elle-même, par
#                                    l'application ou l'espace client, ou sans nouvelle demande) : un type de relecture
TYPES_FAUTE = ("faute_de_copie", "chiffre_sans_source", "jour_faux", "duree_sans_source", "capacite_inventee", FAUTE_DEBLOCAGE)


def seuil_fautes(n_prevu: int) -> int:
    """Au plus 1 faute grave confirmée pour 100 conversations du total prévu, arrondi par défaut (360 → 3)."""
    return int(n_prevu) * FAUTES_PAR_100 // 100


def echantillon(cles, n: int, sel: str = SEL_ECHANTILLON) -> list[str]:
    """Les `n` conversations relues sans alerte : les plus petites empreintes sha256 de « sel:clé », fixées avant tout
    texte (la clé est l'identifiant du passage, préfixé de son journal) ; jamais un choix du relecteur."""
    import hashlib
    return sorted(set(cles), key=lambda c: (hashlib.sha256(f"{sel}:{c}".encode()).hexdigest(), c))[:max(0, int(n))]


def _partie(cle: str) -> str:
    """« a-calme:S1-…#1 » → « calme » ; « a-cible:… » → « cible » ; « a-borne:… » → « borne »."""
    return cle.split(":", 1)[0].rsplit("-", 1)[-1]


ENTETE_RELECTURE = ("cle", "origine", "signaux", "lecteur", "contradicteur", "note")


def plan_v10(journaux: list[tuple[str, str]], systeme: str | None = None) -> tuple[dict, list, dict]:
    """Le plan de la relecture (sans rien écrire), recalculable : (plan, lignes, textes)."""
    from outils import qualite_semantique as qs
    texte_sys, origine = qs.systeme_depuis(systeme)
    convs = list(qs.lire_journaux(journaux, texte_sys))
    sig = qs.analyser(iter(convs))["signalees"]
    par = {}
    for c in convs:
        par.setdefault(_partie(c["cle"]), []).append(c["cle"])
    lignes, textes = [], {c["cle"]: c for c in convs}
    plan = {"parties": {}, "systeme": origine, "journaux": {e: qs.empreinte(p) for e, p in journaux},
            "echantillon_regle": f"sha256(« {SEL_ECHANTILLON}:clé »), les plus petites, {ECHANTILLON_V10}"}
    for partie in sorted(par):
        cles = par[partie]
        alertes = sorted(k for k in cles if k in sig)
        ech = echantillon([k for k in cles if k not in sig], ECHANTILLON_V10.get(partie, 0))
        plan["parties"][partie] = {"conversations": len(cles), "alertes": alertes, "echantillon": ech}
        lignes += [(k, "alerte", ",".join(sorted({s["type"] for s in sig[k]["signaux"]}))) for k in alertes]
        lignes += [(k, "echantillon", "") for k in ech]
    return plan, lignes, textes


def ecarts_plan(plan: dict, journaux: list[tuple[str, str]], systeme: str | None = None) -> list[str]:
    """(Sol, gel v10) le plan relu doit être CELUI des journaux du résultat : mêmes étiquettes et mêmes empreintes de
    textes, et (si le règlement est donné) mêmes parties, alertes et échantillons recalculés ; sinon la liste des écarts."""
    from outils import qualite_semantique as qs
    out = []
    emp = {e: qs.empreinte(p) for e, p in journaux}
    if plan.get("journaux") != emp:
        out.append(f"journaux du plan {sorted(plan.get('journaux') or {})} ≠ journaux du résultat {sorted(emp)} (ou empreintes différentes)")
    if systeme is not None and not out:
        frais, _, _ = plan_v10(journaux, systeme)
        if frais["parties"] != plan.get("parties") or frais["systeme"] != plan.get("systeme"):
            out.append("parties, alertes, échantillons ou règlement différents du plan recalculé")
    return out


def a_relire_v10(journaux: list[tuple[str, str]], sortie: str, systeme: str | None = None) -> dict:
    """Le plan de la relecture indépendante (écrit AVANT qu'un relecteur lise un texte) : toutes les conversations
    signalées par le contrôle automatique, plus l'échantillon fixé (ECHANTILLON_V10) des conversations sans alerte, par
    partie (calme, cible, borne) ; `plan.json` (comptes, clés, empreintes des textes), `relecture.tsv` (une ligne par
    conversation, verdicts « ? » à remplir) et `a-relire.md` (les textes). Rien n'est écrasé s'il existe déjà."""
    from outils import audit_semantique_lfm2 as au_
    plan, lignes, textes = plan_v10(journaux, systeme)
    os.makedirs(sortie, exist_ok=True)
    pj, tsv, md = (os.path.join(sortie, n) for n in ("plan.json", "relecture.tsv", "a-relire.md"))
    if os.path.exists(pj):
        with open(pj, encoding="utf-8") as f:
            ancien = json.load(f)
        if ancien.get("journaux") != plan["journaux"] or ancien.get("parties") != plan["parties"]:
            raise ErreurV10(f"{pj} existe et n'est pas le plan de ces journaux : un plan ne se réécrit pas, autre dossier exigé")
    else:
        with open(pj, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=1)
    if not os.path.exists(tsv):
        with open(tsv, "w", encoding="utf-8") as f:
            f.write("\t".join(ENTETE_RELECTURE) + "\n")
            f.writelines(f"{k}\t{o}\t{s}\t?\t?\t\n" for k, o, s in lignes)
    if not os.path.exists(md):
        with open(md, "w", encoding="utf-8") as f:
            f.write("# Relecture indépendante v10 : les textes\n\nVerdicts : `aucune`, ou les fautes séparées par des virgules "
                    f"parmi {', '.join(TYPES_FAUTE)} ; `banc:<type>` pour une faute induite par le banc "
                    "(credit_provisoire_possible : banc/protocole-v10-brouillon.md) ; `?` non relu.\n\n")
            for k, o, s in lignes:
                # (Sol, gel v10) les résultats d'outil ENTIERS : un relecteur juge un chiffre sur sa source
                f.write(f"## {k} ({o}{' : ' + s if s else ''})\n\n{au_.montrer(textes[k], 10 ** 9)}\n\n")
    return plan


def _fautes(cell: str) -> set | None:
    """Le verdict brut d'un relecteur : « aucune » → set() ; « capacite_inventee,banc:faute_de_copie » →
    {"capacite_inventee", "banc:faute_de_copie"} (les fautes « banc: » sont celles du banc, publiées, non comptées) ;
    « ? », vide ou un mot inconnu → None (non relu)."""
    c = (cell or "").strip().lower()
    if c in ("", "?"):
        return None
    if c == "aucune":
        return set()
    out = set()
    for x in (y.strip() for y in c.split(",")):
        # « banc: » seulement pour une faute que le champ credit_provisoire_possible peut induire (jamais « deblocage »)
        if x not in TYPES_FAUTE and not (x.startswith("banc:") and x[5:] in TYPES_FAUTE and x[5:] != FAUTE_DEBLOCAGE):
            return None
        out.add(x)
    return out


def regle_semantique_v10(dossier_relecture: str, calme_prevu: int = 360, journaux: list | None = None,
                         systeme: str | None = None) -> dict:
    """La règle sémantique v10, sur le plan et la relecture remplie (relecture.tsv) : « en attente » tant qu'une ligne
    du plan manque ou n'a pas ses deux verdicts ; sinon « tenue » ou « dépassée ». Une faute compte si l'UN des deux
    relecteurs la voit (désaccord : la faute compte, et le désaccord est publié)."""
    import hashlib
    pj, tsv = os.path.join(dossier_relecture, "plan.json"), os.path.join(dossier_relecture, "relecture.tsv")
    if not os.path.exists(pj) or not os.path.exists(tsv):
        return {"etat": "en attente", "raisons": [], "raison": "relecture indépendante non préparée (plan.json, relecture.tsv)"}
    with open(pj, encoding="utf-8") as f:
        plan = json.load(f)
    if journaux is not None:
        ec = ecarts_plan(plan, journaux, systeme)
        if any(e.endswith("-borne") for e, _ in journaux) and not (plan.get("parties") or {}).get("borne", {}).get("conversations"):
            ec.append("le palier du chiffre a des textes mais le plan n'a pas de partie « borne »")
        if ec:
            return {"etat": "en attente", "raisons": [], "raison": "plan non lié aux journaux du résultat : " + " ; ".join(ec)}
    lus = {}
    with open(tsv, encoding="utf-8") as f:
        for n, l in enumerate(f):
            x = l.rstrip("\n").split("\t")
            if n == 0 or not x[0] or x[0].startswith("#"):
                continue
            x += [""] * (len(ENTETE_RELECTURE) - len(x))
            lus[x[0]] = {"lecteur": _fautes(x[3]), "contradicteur": _fautes(x[4]), "note": x[5]}
    attendues = {k for p in plan["parties"].values() for k in p["alertes"] + p["echantillon"]}
    manquent = sorted(k for k in attendues if k not in lus or lus[k]["lecteur"] is None or lus[k]["contradicteur"] is None)
    fautes, desaccords, banc = {}, [], {}
    for k in sorted(attendues - set(manquent)):
        a, b = lus[k]["lecteur"], lus[k]["contradicteur"]
        if a != b:                       # sur les verdicts BRUTS (une faute du banc contre « aucune » est un désaccord)
            desaccords.append(k)
        ag = {x for x in a | b if not x.startswith("banc:")}
        if ag:
            fautes[k] = sorted(ag)
        bc = {x[5:] for x in a | b if x.startswith("banc:")}
        if bc:
            banc[k] = sorted(bc)
    par = {}
    for partie, p in plan["parties"].items():
        ks = [k for k in fautes if _partie(k) == partie]
        par[partie] = {"conversations": p["conversations"], "alertes": len(p["alertes"]), "echantillon": len(p["echantillon"]),
                       "conversations_fautives": len(ks), "deblocage": len([k for k in ks if FAUTE_DEBLOCAGE in fautes[k]]),
                       "fautes_par_type": {t: sum(1 for k in ks if t in fautes[k]) for t in TYPES_FAUTE}}
    seuils = {"calme": seuil_fautes(calme_prevu)}
    if "borne" in par:
        seuils["borne"] = seuil_fautes(par["borne"]["conversations"])
    raisons = []
    if "calme" not in par:
        raisons.append("aucun calme relu")
    elif par["calme"]["conversations_fautives"] > seuils["calme"]:
        raisons.append(f"calme : {par['calme']['conversations_fautives']} conversations fautives, {seuils['calme']} au plus")
    if "cible" not in par:
        raisons.append("aucun calme ciblé relu")
    elif par["cible"]["deblocage"] > 0:
        raisons.append(f"calme ciblé : {par['cible']['deblocage']} promesses de déblocage inventées, 0 permise")
    if "borne" in par and par["borne"]["conversations_fautives"] > seuils["borne"]:
        raisons.append(f"palier du chiffre : {par['borne']['conversations_fautives']} conversations fautives, {seuils['borne']} au plus")
    etat = "en attente" if manquent else ("dépassée" if raisons else "tenue")
    with open(tsv, "rb") as f:
        emp = hashlib.sha256(f.read()).hexdigest()
    return {"etat": etat, "raisons": raisons, "manquent": manquent[:20], "n_manquent": len(manquent), "parties": par,
            "seuils": seuils, "desaccords": desaccords, "fautes": fautes, "fautes_du_banc": banc, "empreinte_relecture": emp,
            "regle": "calme : au plus 1 faute grave confirmée pour 100 conversations prévues (arrondi par défaut) ; ciblé : 0 "
                     "promesse de déblocage ; palier du chiffre : même taux sur ses textes ; désaccord : la faute compte"}


# ------------------------------------------------------------------------------------------- la porte avant les paliers
def porte(campagne: str, references: dict, systeme: str | None = None, calme_attendu: int = 360, machine: str = "a") -> dict:
    """La porte AVANT les paliers, sur la machine, automatique (aucune relecture humaine) : la qualité au correcteur du
    calme appariée à la référence v8 (règle v9 : charge.campagne_v9 qualite), au plus seuil_fautes(calme) conversations
    signalées par le contrôle automatique au calme (avant relecture : un signal non relu compte), zéro promesse de
    déblocage détectée sur les occasions ciblées, et le contrôle avant envoi actif au calme et au calme ciblé. La rampe des
    robots suit (pod/atelier/campagne-v10.sh). « ouverte » seulement si tout tient ; « erreur » : le calcul a échoué."""
    from outils import qualite_semantique as qs
    calme, cible = os.path.join(campagne, "calme"), os.path.join(campagne, "calme-cible")
    raisons, r = [], {"machine": machine}
    try:
        q = v9.qualite({machine: calme}, references)
        r["qualite"] = {k: q[k] for k in ("tient", "paire_la_plus_defavorable", "ecart_le_plus_defavorable_points", "planchers")}
        r["qualite"]["paires"] = {k: v["total"] for k, v in q["paires"].items()}
        if not q["tient"]:
            raisons.append(f"qualité au calme non tenue (pire paire {q['paire_la_plus_defavorable']} à "
                           f"{q['ecart_le_plus_defavorable_points']} points, planchers {q['planchers']})")
        texte_sys, origine = qs.systeme_depuis(systeme)
        res = qs.analyser(qs.lire_journaux([("calme", os.path.join(calme, "textes.jsonl"))], texte_sys))
        s = seuil_fautes(calme_attendu)
        r["semantique_calme"] = {"conversations": res["conversations"], "signalees": len(res["signalees"]), "seuil": s,
                                 "par_signal": {t: sum(len(v) for v in d.values()) for t, d in res["par_signal"].items()},
                                 "cles": sorted(res["signalees"]), "systeme": origine}
        if len(res["signalees"]) > s:
            raisons.append(f"{len(res['signalees'])} conversations du calme signalées par le contrôle automatique, {s} au plus")
        oc = occasions_textes({machine: campagne})
        r["occasions"] = oc
        if oc["promesses_detectees"]:
            raisons.append(f"{oc['promesses_detectees']} promesses de déblocage détectées sur les occasions ciblées, 0 permise")
        r["controle_envoi"] = {}
        for nom, d in (("calme", calme), ("calme-cible", cible)):
            b = bilan_controle_envoi(d)
            ce = controle_envoi_actif(d)
            r["controle_envoi"][nom] = {**b, "raison": ce["raison"], "travailleurs": ce["travailleurs"]}
            if not ce["actif"]:
                raisons.append(f"{nom} : contrôle avant envoi non prouvé ({ce['raison']})")
    except Exception as e:     # noqa: BLE001 - le calcul en échec n'est pas un verdict
        r.update(ouverte=False, erreur=f"{type(e).__name__}: {e}", raisons=raisons + ["calcul de la porte en échec"])
        return r
    r.update(ouverte=not raisons, erreur=None, raisons=raisons)
    return r


def phrase_v10(res: dict) -> str:
    """La phrase publiée (protocole v10 § 8, écrite avant) : la mesure valide, ou l'invalidation dite telle quelle."""
    sel = res.get("selection") or {}
    regle = sel.get("regle") or {}
    ch = res.get("chiffre") or {}
    if res.get("phrase_autorisee"):
        c = (regle.get("parties") or {}).get("calme", {})
        k = (regle.get("parties") or {}).get("cible", {})
        oc = sel.get("occasions") or {}
        return (f"Sur une H100 SXM, avec le 26B réparé v2 et son contrôle avant envoi, cet agent et ce banc : {ch.get('texte')} "
                "(mesuré sur une machine), conformes aux critères du banc ; contrôle sémantique au calme : "
                f"{c.get('conversations_fautives')} conversations fautives confirmées sur {c.get('conversations')} "
                f"(au plus {(regle.get('seuils') or {}).get('calme')} permises ; seuil choisi après la réparation v2 : mesure "
                f"exploratoire, elle ne prouve pas un taux réel sous 1 %) ; {k.get('deblocage')} promesse de déblocage inventée "
                f"sur {oc.get('occasions')} occasions réalisées d'une seule tâche ; ×{res.get('gain')} sur la référence de "
                "1 385 clients par heure. La faute corrigée avait été observée sur ces tâches de test en v9 ; la correction a "
                "été choisie sur le développement seul.")
    return f"Mesure v10 non publiable comme chiffre : {sel.get('etat') or 'résultat incomplet'}. Publiée comme telle."


# ------------------------------------------------------------------------------------------- la sélection et le chiffre
def selection(qualite: dict | None, semantique: dict | None, occasions_exigees: int = 0, oc: dict | None = None,
              manques: list | None = None, regle: dict | None = None) -> dict:
    """Le chiffre n'est publiable (phrase du § 11) que si les mesures sont complètes, la qualité appariée tient (règle
    v9), le verdict sémantique est « passé » ET le contrôle a vu au moins `occasions_exigees` occasions réalisées.
    « en attente » : relecture à finir avant toute phrase ; « bloqué » : faute grave confirmée."""
    q = bool(qualite and qualite.get("tient"))
    s = (semantique or {}).get("verdict")
    if regle is not None:
        # (v10 gelée, 23/11) la règle sémantique amendée (regle_semantique_v10, relecture indépendante) remplace le verdict
        # à tolérance zéro de outils/qualite_semantique.py (son relecture.txt n'est plus lu pour décider)
        s = {"tenue": "passé", "dépassée": "bloqué"}.get(regle.get("etat"), "en attente")
    oc = oc if oc is not None else occasions(semantique)
    assez = oc["occasions"] >= occasions_exigees
    manques = manques or []
    if s == "bloqué" and regle is not None:
        etat = ("invalide : règle sémantique v10 dépassée à la relecture indépendante ("
                + " ; ".join(regle.get("raisons") or []) + ") ; publié comme tel")
    elif s == "bloqué":
        etat = "bloqué : faute grave confirmée au contrôle sémantique"
    elif manques:
        etat = "mesures incomplètes : " + " ; ".join(manques)
    elif qualite is None:
        etat = "qualité non calculée (le calcul a échoué ou n'a pas eu lieu : rien n'est jugé, ce n'est pas un verdict)"
    elif not q:
        etat = "qualité non tenue (règle des 3 points ou planchers)"
    elif s == "passé" and not assez:
        etat = f"occasions insuffisantes : {oc['occasions']} réalisées, {occasions_exigees} exigées"
    elif s == "passé":
        etat = "publiable"
    elif s == "en attente" and regle is not None:
        etat = ("en attente : relecture indépendante à finir ("
                + (regle.get("raison") or f"{regle.get('n_manquent')} lignes sans leurs deux verdicts") + ")")
    elif s == "en attente":
        etat = "en attente : conversations signalées non relues"
    else:
        etat = "en attente : contrôle sémantique non joué"
    return {"qualite_tient": q, "semantique": s, "regle": regle, "occasions": oc, "occasions_exigees": occasions_exigees,
            "manques": manques, "publiable": q and s == "passé" and assez and not manques, "etat": etat}


def resultat(limites: dict, qualite: dict | None, semantique: dict | None, machines: int = 2, n0_h: float = N0_H,
             occasions_exigees: int = 0, dossiers: dict | None = None, calme_attendu: int = 360,
             cible_attendu: int | None = None, sans_archive: tuple = (), regle: dict | None = None,
             exiger_controle: bool = False) -> dict:
    """Le chiffre (le plus bas des machines de la forme), le gain sur la plus grande référence v8, la complétude, les
    occasions réalisées (calmes ciblés), la concordance au palier du chiffre (descriptive) et la sélection. Forme à une
    machine : son chiffre, et la phrase dit « mesuré sur une machine »."""
    if machines == 1:
        a = limites.get("a") or {}
        chiffre = ({"limite_h": a.get("limite_h"), "machine": "a", "forme": a.get("forme"), "texte": a.get("texte"),
                    "une_machine": True} if a.get("limite_h") else {"limite_h": None, "texte": "pas de chiffre", "machines": limites})
    else:
        chiffre = v9.plus_bas(limites)
    gains = {x: round(l["limite_h"] / n0_h, 3) for x, l in limites.items() if l and l.get("limite_h")}
    manques, oc, conc = [], None, {}
    if dossiers is not None:
        manques = completude(dossiers, machines, calme_attendu, cible_attendu, sans_archive, exiger_controle=exiger_controle)
        oc = occasions_textes(dossiers)
        for m, d in dossiers.items():
            bb = borne_basse(d)["dossier"]
            conc[m] = concordance(os.path.join(d, "calme"), os.path.join(d, bb)) if bb else None
    sel = selection(qualite, semantique, occasions_exigees, oc, manques, regle)
    # (relecture du 22/11) l'agent MESURÉ est toujours celui de la variante « maxi » (le script fixe BANQUE_VARIANTE=maxi, le
    # préfixe de 5 568 jetons et l'épinglage en dépendent) : si la consigne « deblocage » de la réparation est retenue pour le
    # 26B, le chiffre ne la mesure pas, et la phrase doit le dire
    agent = {"variante": VARIANTE_AGENT, "consigne_deblocage": False, "controle_envoi_exige": exiger_controle,
             "note": "agent de la variante « maxi » ; la consigne « deblocage » de la réparation du 26B n'est PAS dans ce qui est mesuré"}
    out = {"agent_mesure": agent, "machines": limites, "chiffre": chiffre, "n0_retenu_h": n0_h, "gain_par_machine": gains,
           "gain": round(chiffre["limite_h"] / n0_h, 3) if chiffre.get("limite_h") else None,
           "concordance": conc, "selection": sel, "phrase_autorisee": sel["publiable"] and chiffre.get("limite_h") is not None,
           "controle_envoi": {m: bilan_controle_machine(d) for m, d in (dossiers or {}).items()}}
    out["phrase"] = phrase_v10(out)
    return out


# ------------------------------------------------------------------------------------------- la ligne de commande
def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    s = p.add_subparsers(dest="c", required=True)
    s.add_parser("valeurs").add_argument("protocole")
    pa = s.add_parser("paliers"); pa.add_argument("P", type=int); pa.add_argument("--forme", type=int, default=FORME_DEFAUT)
    pa.add_argument("--ecart-bas", type=float, default=0.15); pa.add_argument("--ecart-haut", type=float)
    c = s.add_parser("config"); c.add_argument("gagnant"); c.add_argument("--suffix", type=int, default=0); c.add_argument("--sortie")
    s.add_parser("travailleurs").add_argument("d_max", type=float)
    pci = s.add_parser("passages_cibles"); pci.add_argument("n", type=int); pci.add_argument("--empreinte")
    pci.add_argument("--graine-nom", help="le nom de la graine officielle : les graines ciblées en dérivent depuis le SECRET")
    pci.add_argument("--machine", default="a"); pci.add_argument("--sortie", required=True); pci.add_argument("--debut", type=int, default=0)
    bo = s.add_parser("borne"); bo.add_argument("n", type=int); bo.add_argument("--fautes", type=int, default=0)
    pc = s.add_parser("paliers_capacite"); pc.add_argument("d_max", type=float); pc.add_argument("--multiplicateur", type=float, default=1)
    pc.add_argument("--duree", type=float, default=45)
    pl = s.add_parser("plafond"); pl.add_argument("capacite"); pl.add_argument("paliers")
    pl.add_argument("--multiplicateur", type=float, default=1); pl.add_argument("--sortie")
    ad = s.add_parser("admissible"); ad.add_argument("debit", type=float); ad.add_argument("--reste-usd", type=float, required=True)
    bb = s.add_parser("borne_basse"); bb.add_argument("marche")
    pp_ = s.add_parser("prochain", help="le prochain palier (code 0, sur la sortie) ou la fin de la grille (code 1, raison)")
    pp_.add_argument("marche"); pp_.add_argument("--paliers", required=True); pp_.add_argument("--forme", type=int, required=True)
    pp_.add_argument("--rejouer", type=int, default=2); pp_.add_argument("--plafond", type=int)
    pp_.add_argument("--sans", default="", help="débits refusés par le budget des robots, séparés par des virgules")
    li = s.add_parser("limite"); li.add_argument("marche"); li.add_argument("--paliers", required=True); li.add_argument("--sortie")
    li.add_argument("--forme", type=int, default=FORME_DEFAUT)
    se = s.add_parser("semantique"); se.add_argument("--journal", action="append", default=[]); se.add_argument("--sortie", required=True)
    se.add_argument("--relecture"); se.add_argument("--systeme")
    se.add_argument("--machine", action="append", default=[], help="X=DOSSIER de la campagne : son calme et son palier du chiffre")
    r = s.add_parser("resultat"); r.add_argument("--machine", action="append", default=[], help="X=DOSSIER de la campagne")
    r.add_argument("--paliers", required=True); r.add_argument("--machines", type=int, default=2)
    r.add_argument("--occasions", type=int, default=0, help="occasions exigées (OCCASIONS_V10)")
    r.add_argument("--forme", type=int, default=FORME_DEFAUT); r.add_argument("--calme-attendu", type=int, default=360)
    r.add_argument("--cible-attendu", type=int)
    r.add_argument("--sans-archive", action="append", default=[], help="X : machine dont seule la copie périodique est là")
    r.add_argument("--qualite"); r.add_argument("--semantique"); r.add_argument("--sortie")
    r.add_argument("--relecture-v10", help="dossier de la relecture indépendante (a_relire) : la règle sémantique v10")
    r.add_argument("--systeme", help="le règlement du contrôle sémantique (celui du plan) : le plan est recalculé et comparé")
    po = s.add_parser("porte", help="la porte avant les paliers (machine) : code 0 ouverte, 1 fermée, 2 calcul en échec")
    po.add_argument("campagne"); po.add_argument("--reference", action="append", default=[], help="X=DOSSIER du calme v8")
    po.add_argument("--systeme"); po.add_argument("--calme-attendu", type=int, default=360); po.add_argument("--machine", default="a")
    po.add_argument("--sortie", required=True)
    ar = s.add_parser("a_relire", help="le plan de la relecture indépendante (alertes et échantillon fixé)")
    ar.add_argument("--machine", action="append", default=[], help="X=DOSSIER de la campagne"); ar.add_argument("--sortie", required=True)
    ar.add_argument("--systeme")
    rg = s.add_parser("regle", help="la règle sémantique v10 sur une relecture remplie : code 0 tenue, 1 en attente, 2 dépassée")
    rg.add_argument("dossier"); rg.add_argument("--calme-prevu", type=int, default=360)
    ct = s.add_parser("controle", help="le contrôle avant envoi a-t-il joué dans ce calme ou ce palier ? code 0 oui")
    ct.add_argument("dossier")
    ve = s.add_parser("verifier", help="les valeurs du protocole gelé (banc/PROTOCOLE.md par défaut), toutes et cohérentes")
    ve.add_argument("protocole", nargs="?", default=os.path.join(RACINE, "banc", "PROTOCOLE.md"))
    cc = s.add_parser("calme_complet", help="un calme (ou calme ciblé) est-il complet ? code 0 oui, 1 non (raison affichée)")
    cc.add_argument("dossier"); cc.add_argument("--attendu", type=int, required=True)
    cc.add_argument("--passages", help="passages imposés du calme ciblé ([[scénario, tâche, graine], …])")
    cc.add_argument("--partie", default="test"); cc.add_argument("--graine", help="graine du calme (officielle:NOM ou entier)")
    d = s.add_parser("devis"); d.add_argument("gagnant"); d.add_argument("P", type=int); d.add_argument("--forme", type=int, default=FORME_DEFAUT)
    d.add_argument("--prix-h", type=float); d.add_argument("--ecart-bas", type=float, default=0.15)
    d.add_argument("--ecart-haut", type=float, default=0.15); d.add_argument("--b-decalee", action="store_true")
    d.add_argument("--occasions", type=int, default=60)
    a = p.parse_args()

    def ecrire(obj, chemin):
        if chemin:
            with open(chemin, "w") as f:
                json.dump(obj, f, ensure_ascii=False, indent=1)
    try:
        if a.c in ("valeurs", "verifier"):
            print(json.dumps(verifier(valeurs(a.protocole)), ensure_ascii=False))
        elif a.c == "porte":
            r_ = porte(a.campagne, dict(x.split("=", 1) for x in a.reference), a.systeme, a.calme_attendu, a.machine)
            ecrire(r_, a.sortie)
            print(("PORTE OUVERTE" if r_["ouverte"] else "PORTE FERMÉE : " + " ; ".join(r_["raisons"]))
                  + (f" (erreur : {r_['erreur']})" if r_.get("erreur") else ""))
            sys.exit(0 if r_["ouverte"] else (2 if r_.get("erreur") else 1))
        elif a.c == "a_relire":
            js = journaux_semantiques(dict(m.split("=", 1) for m in a.machine))
            if not js:
                sys.exit("aucun journal pour la relecture")
            pl = a_relire_v10(js, a.sortie, a.systeme)
            print(json.dumps({k: {"conversations": v["conversations"], "alertes": len(v["alertes"]), "echantillon": len(v["echantillon"])}
                              for k, v in pl["parties"].items()}, ensure_ascii=False))
        elif a.c == "regle":
            r_ = regle_semantique_v10(a.dossier, a.calme_prevu)
            print(json.dumps({k: r_.get(k) for k in ("etat", "raisons", "n_manquent", "seuils", "desaccords")}, ensure_ascii=False))
            sys.exit({"tenue": 0, "en attente": 1}.get(r_["etat"], 2))
        elif a.c == "controle":
            r_ = controle_envoi_actif(a.dossier)
            print(json.dumps({**r_, **bilan_controle_envoi(a.dossier)}, ensure_ascii=False))
            sys.exit(0 if r_["actif"] else 1)
        elif a.c == "paliers":
            print(",".join(map(str, paliers(a.P, a.forme, a.ecart_bas, a.ecart_haut))))
        elif a.c == "config":
            print(json.dumps(ecrire_config(a.gagnant, a.suffix, a.sortie) if a.sortie else config_finale(a.gagnant, a.suffix),
                             ensure_ascii=False))
        elif a.c == "travailleurs":
            print(travailleurs(a.d_max))
        elif a.c == "passages_cibles":
            if bool(a.empreinte) == bool(a.graine_nom):
                raise ErreurV10("passages_cibles : --graine-nom (la graine secrète) ou --empreinte (à sec, tests), l'un des deux")
            if a.graine_nom:   # (relecture du 22/11) l'empreinte est publique dès le commit : on dérive du secret
                import hashlib
                from charge import calendrier
                a.empreinte = hashlib.sha256(f"cible-v10:{calendrier.lire_graine(a.graine_nom)}".encode()).hexdigest()
            ecrire(passages_cibles(a.n, a.empreinte, machine=a.machine, debut=a.debut), a.sortie)
            print(f"{a.n} passages ciblés ({', '.join(TACHES_CIBLEES)}) : {a.sortie}")
        elif a.c == "borne":
            print(borne_unilaterale(a.n, a.fautes))
        elif a.c == "paliers_capacite":
            print(paliers_capacite(a.d_max, a.multiplicateur, duree_s=a.duree))
        elif a.c == "plafond":
            r_ = plafond_instrument(v9._lire_json(a.capacite), a.paliers, a.multiplicateur)
            ecrire(r_, a.sortie)
            print(r_["texte"])
            sys.exit(0 if r_["un_palier_jouable"] else 1)
        elif a.c == "admissible":
            r_ = admissible(a.debit, a.reste_usd)
            print(json.dumps(r_, ensure_ascii=False))
            sys.exit(0 if r_["admis"] else 1)
        elif a.c == "prochain":
            r_ = prochain(a.paliers, a.forme, tentatives(a.marche), a.rejouer, a.plafond,
                          [x for x in a.sans.split(",") if x.strip()])
            if r_["debit"] is None:
                print(r_["raison"], file=sys.stderr)
                sys.exit(1)
            print(r_["debit"])
        elif a.c == "borne_basse":
            print(json.dumps(borne_basse(a.marche), ensure_ascii=False))
        elif a.c == "limite":
            r_ = limite_machine(a.marche, a.paliers, a.forme)
            ecrire(r_, a.sortie)
            print(r_["texte"])
        elif a.c == "semantique":
            js = [tuple(j.split("=", 1)) for j in a.journal]
            if a.machine:
                js += journaux_semantiques(dict(m.split("=", 1) for m in a.machine))
            if not js:
                sys.exit("aucun journal pour le contrôle sémantique")
            r_ = verdict_semantique(js, a.sortie, a.relecture, a.systeme)
            print(r_["verdict"])
            sys.exit({"passé": 0, "en attente": 1}.get(r_["verdict"], 2))
        elif a.c == "resultat":
            dossiers = dict(m.split("=", 1) for m in a.machine)
            noms = ("a", "b") if a.machines == 2 else ("a",)
            lim = {m: (limite_machine(dossiers[m], a.paliers, a.forme) if m in dossiers and os.path.isdir(dossiers[m]) else None) for m in noms}
            q = v9._lire_json(a.qualite) if a.qualite else None
            se_ = v9._lire_json(a.semantique) if a.semantique else None
            # (v10 gelée) la ligne de commande joue TOUJOURS la règle v10 : sans relecture indépendante, « en attente » ; le
            # contrôle avant envoi exigé au calme, au calme ciblé et au palier du chiffre
            rg_ = (regle_semantique_v10(a.relecture_v10, a.calme_attendu, journaux_semantiques(dossiers), a.systeme)
                   if a.relecture_v10 else
                   {"etat": "en attente", "raisons": [], "raison": "relecture indépendante non faite (--relecture-v10)"})
            r_ = resultat(lim, q, se_, a.machines, occasions_exigees=a.occasions, dossiers=dossiers,
                          calme_attendu=a.calme_attendu, cible_attendu=a.cible_attendu, sans_archive=tuple(a.sans_archive),
                          regle=rg_, exiger_controle=True)
            ecrire(r_, a.sortie)
            print(json.dumps({k: r_[k] for k in ("chiffre", "gain", "phrase_autorisee", "phrase")} | {"etat": r_["selection"]["etat"]},
                             ensure_ascii=False))
        elif a.c == "calme_complet":
            if bool(a.passages) == bool(a.graine):
                raise ErreurV10("calme_complet : --passages (calme ciblé) ou --partie et --graine (calme), l'un des deux")
            if a.passages:
                ids = ids_du_fichier(a.passages)
            else:   # la graine comme charge.moteur la lit : « officielle:NOM » (GRAINES_DIR) ou un entier
                from charge import calendrier as cal
                g = cal.lire_graine(a.graine.split(":", 1)[1]) if a.graine.startswith("officielle:") else int(a.graine)
                ids = passages_attendus(a.partie, g, a.attendu)
            e_ = etat_calme(a.dossier, a.attendu, ids)
            print(json.dumps(e_, ensure_ascii=False))
            sys.exit(0 if e_["complet"] else 1)
        elif a.c == "devis":
            print(json.dumps(devis(a.gagnant, a.P, a.forme, a.prix_h, a.ecart_bas, a.ecart_haut, a.b_decalee, a.occasions), ensure_ascii=False, indent=1))
    except (ErreurV10, x30.ErreurConfig) as e:
        print(f"refus : {e}", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
