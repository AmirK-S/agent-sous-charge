"""Le balayage de l'atelier ×30 : des grilles de configurations, jouées dans l'ordre, chacune cherchant son plus haut débit
tenu (charge.x30.suivant : montée × 1,15 depuis la base, puis bissection jusqu'à 3 %), un essai par débit
(pod/atelier/banc_moteur.py), un résultat par essai dans $SEANCE/atelier/resultats.jsonl, reprise où il s'est arrêté.

- La BASE : le meilleur débit tenu à cet instant (toutes grilles). Chaque essai est écrit avec la base d'avant lui et son
  rapport à elle ; la base est remplacée dès qu'un essai VALIDE la bat (ligne « base » dans resultats.jsonl).
- On ajoute une grille en cours de séance (l'orchestrateur pilote en direct) : `ajouter` la range dans
  $SEANCE/atelier/grilles/ ; `tourner` relit ce dossier après chaque configuration ; `--attendre` le fait attendre les
  grilles suivantes au lieu de finir.
- Profil court au débit maximal : chaque essai a ses py-spy dump au milieu de sa fenêtre ; `--nsys-gagnant` rejoue la
  base une fois, servie sous « nsys launch », avec une capture de 10 s.
- Budget : rien ne démarre qui ne finirait pas avant la fin de l'atelier (l'échéance de la séance) ; ARRET_BALAYAGE ou
  FERMER (dans $SEANCE/atelier) l'arrêtent proprement entre deux essais.
- (protocole v10) Témoins : une grille peut nommer son témoin (« temoin: {config: NOM, debit: N, reference: {…}} ») ;
  `tourner` joue le témoin d'OUVERTURE avant tout (même débit, même graine, donc même trafic), et celui de CLÔTURE quand
  le temps réservé pour lui arrive (ou à la fin des grilles avec --cloture, ou par `temoin cloture`) ; écart de plus de
  5 % sur les tokens émis par milliseconde de calcul ou sur la latence (tour p95, premier token p99) : ALERTE.
  La confirmation suit l'ordre A/B/B/A (une graine par paire, le même trafic vérifié par son manifeste).
- (atelier ×N, 19/11 : l'effet d'ordre) chaque essai part d'un état de départ vérifié (pod/atelier/banc_moteur.py) ; un
  essai SATURÉ (ou interrompu par un état de départ non propre) arrête le service : l'essai suivant part d'un service
  neuf (X30_REDEMARRER_APRES_SATURE=0 : non) ; les témoins aussi partent d'un service neuf. Des paires A/A (même
  configuration deux fois, même graine, même trafic vérifié ; à deux configurations, l'ordre équilibré A A, B B, B B,
  A A) se jouent avant l'A/B/B/A (« paires_aa: N » dans la grille, ou X30_PAIRES_AA=N), ou seules par `aa` ; un effet
  d'ordre « suspect » (le second passage pire dans chaque paire) rend une confirmation « indécise ».

  python pod/atelier/balayer.py ajouter grilles/x30-initiale.yaml
  python pod/atelier/balayer.py tourner [--attendre] [--nsys-gagnant] [--cloture]
  python pod/atelier/balayer.py temoin ouverture|cloture
  python pod/atelier/balayer.py aa NOM[,NOM2] DEBIT [--paires 2]   # des paires A/A seules (l'effet d'ordre mesuré)
  python pod/atelier/balayer.py tableau [--prix-h 1.9]
  python pod/atelier/balayer.py etat
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, DEPOT)
from charge import x30  # noqa: E402

W = os.environ.get("W", "/workspace")
SEANCE = os.environ.get("SEANCE", os.path.join(W, "seance"))
AT = os.path.join(SEANCE, "atelier")
GRILLES = os.path.join(AT, "grilles")
RES = os.path.join(AT, "resultats.jsonl")
EST_ESSAI_MIN = {"moteur": float(os.environ.get("EST_ESSAI_MIN", "6")), "agent": float(os.environ.get("EST_ESSAI_AGENT_MIN", "11")),
                 "endurance": float(os.environ.get("EST_ESSAI_ENDURANCE_MIN", "22"))}
EST_SERVICE_MIN = float(os.environ.get("EST_SERVICE_MIN", "10"))
CHAMPS_GRILLE = {"nom", "mode", "depart", "pas", "precision", "max_essais", "plafond", "configs", "note", "temoin", "paires_aa",
                 "aa_ouverture", "alterne", "attendre_prerequis", "plafond_epingle"}   # alterne (20/11) : l'essai T/E de la jonction, charge/jonction_essai.py ; attendre_prerequis (porte 0) : les candidats installés en fond ; plafond_epingle (21/11) : charge/plafond_epinglage.py
GRAINE_TEMOIN = int(os.environ.get("X30_GRAINE_TEMOIN", str(int(os.environ.get("GRAINE_REJEU", "7301117")) + 4242)))


def dire(*a) -> None:
    t = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ligne = f"{t} balayage : " + " ".join(str(x) for x in a)
    print(ligne, flush=True)
    try:
        open(os.path.join(SEANCE, "seance.log"), "a").write(ligne + "\n")
    except OSError:
        pass


def charger_grille(chemin: str) -> dict:
    texte = open(chemin, encoding="utf-8").read()
    try:
        import yaml
        g = yaml.safe_load(texte)
    except ImportError:
        g = json.loads(texte)   # le YAML est un sur-ensemble du JSON : une grille JSON passe sans PyYAML
    if not isinstance(g, dict) or not g.get("nom") or not isinstance(g.get("configs"), list) or not g["configs"]:
        raise x30.ErreurConfig(f"{chemin} : il faut « nom » et une liste « configs »")
    inconnus = set(g) - CHAMPS_GRILLE
    if inconnus:
        raise x30.ErreurConfig(f"{chemin} : champs inconnus {sorted(inconnus)}")
    if g.get("mode", "moteur") not in ("moteur", "agent", "endurance"):
        raise x30.ErreurConfig(f"{chemin} : mode moteur, agent ou endurance")
    noms = set()
    modes = {}
    candidats_ = {}
    for c in g["configs"]:
        extra = {k: c[k] for k in ("depart", "mode", "max_essais", "si_plante", "si_tient", "si_marge", "temoin_seul",
                                   "si_echoue", "decisif", "essai_min", "palier_dessus") if k in c}
        # (porte 0) temoin_seul : la configuration n'est jouée que comme témoin (ouverture, clôture), jamais en recherche
        if "temoin_seul" in extra and extra["temoin_seul"] is not True:
            raise x30.ErreurConfig(f"{chemin} : temoin_seul : true ou absent")
        c2 = x30.valider({k: v for k, v in c.items() if k not in extra})
        if c2["NOM"] in noms:
            raise x30.ErreurConfig(f"{chemin} : configuration {c2['NOM']} en double")
        # (séance debug-mps) une configuration conditionnelle : jouée seulement si une configuration PLUS HAUT dans la même
        # grille a planté (si_plante) ou tenu (si_tient) en endurance ; sinon sautée, la raison écrite
        for k in ("si_plante", "si_tient"):
            if k in extra and extra[k] not in noms:
                raise x30.ErreurConfig(f"{chemin} : {c2['NOM']} : {k} {extra[k]} doit être plus haut dans la grille")
        # (séance mps-marlin) la configuration visée doit être en endurance ; la conditionnelle, de tout mode
        for k in ("si_plante", "si_tient"):
            if k in extra and modes.get(extra[k]) != "endurance":
                raise x30.ErreurConfig(f"{chemin} : {c2['NOM']} : {k} vise {extra[k]}, qui n'est pas en endurance")
        # (atelier SGLang et 4 bits) si_marge : jouée seulement si la configuration nommée, plus haut et en mode moteur, a
        # tenu un essai avec de la marge (charge.x30.marge_suffisante) : la recherche du plafond d'un levier qui tient
        if "si_marge" in extra and (extra["si_marge"] not in noms or modes.get(extra["si_marge"]) != "moteur"):
            raise x30.ErreurConfig(f"{chemin} : {c2['NOM']} : si_marge {extra['si_marge']} doit être plus haut dans la grille, en mode moteur")
        # (essai LFM2 à 3 ou 4 instances, 21/11) si_echoue : jouée seulement si la configuration nommée (plus haut, en mode
        # moteur, un candidat) n'a pas passé le critère de la porte 0 (charge.x30.si_echoue_decide) ; decisif : une seule
        # question au départ (charge.x30.suivant_decisif : rejoué une fois s'il est ambigu, ni montée ni descente)
        if "si_echoue" in extra and (extra["si_echoue"] not in noms or modes.get(extra["si_echoue"]) != "moteur"
                                     or not candidats_.get(extra["si_echoue"])):
            raise x30.ErreurConfig(f"{chemin} : {c2['NOM']} : si_echoue {extra['si_echoue']} doit être plus haut dans la grille, un candidat en mode moteur")
        if "decisif" in extra and (extra["decisif"] is not True or not isinstance(extra.get("depart", g.get("depart")), int)):
            raise x30.ErreurConfig(f"{chemin} : {c2['NOM']} : decisif : true ou absent, avec un départ chiffré")
        # (location 1 du 22/11) palier_dessus : avec decisif, le départ tenu, UN palier au-dessus (× pas), puis rien
        if "palier_dessus" in extra and (extra["palier_dessus"] is not True or extra.get("decisif") is not True):
            raise x30.ErreurConfig(f"{chemin} : {c2['NOM']} : palier_dessus : true ou absent, avec decisif: true")
        if "essai_min" in extra and not (isinstance(extra["essai_min"], (int, float)) and 3 <= extra["essai_min"] <= 60):
            raise x30.ErreurConfig(f"{chemin} : {c2['NOM']} : essai_min : de 3 à 60 minutes")
        candidats_[c2["NOM"]] = x30.est_candidat(c2)
        noms.add(c2["NOM"])
        modes[c2["NOM"]] = extra.get("mode") or g.get("mode") or "moteur"
        c.clear(); c.update(c2); c.update(extra)
    pa = g.get("paires_aa", 0)
    if not isinstance(pa, int) or not 0 <= pa <= 4:
        raise x30.ErreurConfig(f"{chemin} : paires_aa : un entier de 0 à 4 (paires A/A jouées avant chaque A/B/B/A)")
    # (v10) le témoin de la grille : une de SES configurations, en mode moteur, à un débit fixé
    t = g.get("temoin")
    if t is not None:
        if not isinstance(t, dict) or set(t) - {"config", "debit", "reference", "cloture"} or t.get("config") not in noms:
            raise x30.ErreurConfig(f"{chemin} : temoin : {{config: <une configuration de la grille>, debit: N, reference: {{…}}, cloture: reserve|si_temps|aucune}}")
        # (porte 0) cloture « si_temps » : aucun temps réservé pour le témoin de clôture ; il est joué à la fin s'il reste
        # le temps d'un service et d'un essai (« reserve », le défaut : le temps gardé dès l'ouverture, comme avant)
        if t.get("cloture", "reserve") not in ("reserve", "si_temps", "aucune"):
            raise x30.ErreurConfig(f"{chemin} : temoin : cloture reserve (défaut), si_temps ou aucune")
        if modes[t["config"]] != "moteur" or not isinstance(t.get("debit"), int) or t["debit"] < x30.DEBIT_MIN:
            raise x30.ErreurConfig(f"{chemin} : temoin : une configuration en mode moteur, un débit entier ≥ {x30.DEBIT_MIN}")
    # (atelier SGLang et 4 bits) aa_ouverture : des paires A/A d'une configuration de la grille, jouées une fois, juste
    # après le témoin d'ouverture (l'effet d'ordre vérifié avant tout criblage)
    a = g.get("aa_ouverture")
    if a is not None:
        if (not isinstance(a, dict) or set(a) - {"config", "debit", "paires"} or a.get("config") not in noms
                or modes[a["config"]] != "moteur" or not isinstance(a.get("debit"), int) or a["debit"] < x30.DEBIT_MIN
                or not isinstance(a.get("paires", 2), int) or not 1 <= a.get("paires", 2) <= 4):
            raise x30.ErreurConfig(f"{chemin} : aa_ouverture : {{config: <une configuration moteur de la grille>, debit: N ≥ {x30.DEBIT_MIN}, paires: 1 à 4}}")
    if "alterne" in g:   # (20/11) l'essai alterné de la jonction : validé par charge/jonction_essai.py
        from charge import jonction_essai
        jonction_essai.valider_alterne(g)
    if "plafond_epingle" in g:   # (21/11) le plafond épinglé puis son A/B/B/A : validé par charge/plafond_epinglage.py
        if "alterne" in g:
            raise x30.ErreurConfig(f"{chemin} : alterne et plafond_epingle ne se mêlent pas dans une grille")
        from charge import plafond_epinglage
        plafond_epinglage.valider(g)
    return g


def aa_complete(l: dict, n: int) -> bool:
    """(seconde relecture de Sol, P1) des paires A/A COMPLÈTES et EXPLOITABLES : non interrompues, n paires de deux
    passages au même trafic, aucune « inexploitable », un verdict lisible (absent, mixte ou suspect)."""
    eff = l.get("effet_ordre") or {}
    ps = l.get("paires") or []
    return (not l.get("interrompu") and len(ps) == n
            and all(len(p.get("passages") or []) == 2 and (p.get("trafic") or {}).get("identique") for p in ps)
            and "inexploitable" not in (eff.get("paires") or []) and eff.get("verdict") in ("absent", "mixte", "suspect"))


def aa_ouverture() -> dict | None:
    """Les paires A/A d'ouverture de la première grille qui en nomme (« aa_ouverture »), une seule fois par séance (la ligne
    « aa_ouverture » de resultats.jsonl la marque) : reprise sans les rejouer. (seconde relecture de Sol, P1) elles doivent
    être COMPLÈTES et EXPLOITABLES (aa_complete) ; sinon UNE reprise, puis toute la séance est dite indécise (« complet »
    faux dans la ligne : charge.x30.comparaisons_indecises) ; la grille continue."""
    if arret_demande() or any(l.get("type") == "aa_ouverture" for l in resultats()):
        return None
    for gnom, g in grilles():
        a = g.get("aa_ouverture")
        if a:
            cfg = next(c for c in g["configs"] if c["NOM"] == a["config"])
            n = int(a.get("paires", 2))
            tentatives, l, complet = 0, {}, False
            for tentatives in (1, 2):
                if arret_demande():
                    break
                dire(f"paires A/A d'ouverture : {cfg['NOM']} à {a['debit']}/min, {n} paires (tentative {tentatives})")
                l = paires_aa(gnom, [cfg], int(a["debit"]), n, base_courante(resultats()))
                complet = aa_complete(l, n)
                if complet:
                    break
                dire(f"paires A/A d'ouverture INCOMPLÈTES ou inexploitables (interrompues : {l.get('interrompu')} ; "
                     f"{(l.get('effet_ordre') or {}).get('paires')})" + (" : une reprise" if tentatives == 1 else ""))
                if tentatives == 1:   # la tentative reprise : remplacée par la suivante, qui seule compte
                    ecrire({"type": "aa_remplacee", "ref": l.get("t"), "t": int(time.time())})
            ecrire({"type": "aa_ouverture", "ref": l.get("t"), "configs": l.get("configs"), "debit": l.get("debit"),
                    "effet_ordre": l.get("effet_ordre"), "interrompu": l.get("interrompu"), "complet": complet,
                    "tentatives": tentatives, "t": int(time.time())})
            # (relecture de Sol, P1) un effet d'ordre suspect, ou des paires incomplètes après la reprise : toutes les
            # comparaisons de la séance seront dites indécises (charge.x30.comparaisons_indecises) ; la grille continue
            v_ = (l.get("effet_ordre") or {}).get("verdict")
            if not complet or v_ == "suspect":
                dire(f"ALERTE : paires A/A d'ouverture {'incomplètes' if not complet else 'à effet d ordre suspect'} ({v_}) : "
                     "toutes les comparaisons de la séance seront indécises (la grille continue)")
            return l
    return None


def grilles() -> list[tuple[str, dict]]:
    os.makedirs(GRILLES, exist_ok=True)
    out = []
    for f in sorted(os.listdir(GRILLES)):
        if f.endswith((".yaml", ".yml", ".json")):
            out.append((f, charger_grille(os.path.join(GRILLES, f))))
    return out


def empreintes_connues() -> dict[str, str]:
    out = {}
    for _, g in grilles():
        for c in g["configs"]:
            out[c["NOM"]] = x30.empreinte({k: v for k, v in c.items() if k in x30.CLES})
    return out


def ajouter(chemin: str) -> str:
    g = charger_grille(chemin)
    connues = empreintes_connues()
    for c in g["configs"]:
        e = x30.empreinte({k: v for k, v in c.items() if k in x30.CLES})
        if c["NOM"] in connues and connues[c["NOM"]] != e:
            raise x30.ErreurConfig(f"configuration {c['NOM']} déjà connue avec d'autres réglages : changer son NOM")
    os.makedirs(GRILLES, exist_ok=True)
    n = len([f for f in os.listdir(GRILLES) if re.match(r"\d{3}-", f)])
    dest = os.path.join(GRILLES, f"{n + 1:03d}-{re.sub(r'[^a-z0-9._-]', '-', g['nom'].lower())}.yaml")
    import shutil
    shutil.copy(chemin, dest + ".tmp")
    os.replace(dest + ".tmp", dest)
    dire(f"grille ajoutée : {os.path.basename(dest)} ({len(g['configs'])} configurations : {', '.join(c['NOM'] for c in g['configs'])})")
    return dest


def fds_verrou() -> tuple:
    """Le descripteur du verrou noyau, passé aux sous-processus (servir.sh, banc_moteur.py : appels imbriqués)."""
    try:
        return (int(os.environ["X30_VERROU_FD"]),) if os.environ.get("X30_VERROU_TENU") == "1" else ()
    except (KeyError, ValueError):
        return ()


def resultats() -> list[dict]:
    return x30.lire_jsonl(RES)


def ecrire(ligne: dict) -> None:
    with open(RES, "a") as f:
        f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")
        f.flush()
        os.fsync(f.fileno())


def base_courante(res: list[dict]) -> dict | None:
    b = None
    for l in res:
        if l.get("type") == "base":
            b = l["base"]
    return b


def etat_config(nom: str) -> str | None:
    f = os.path.join(AT, "balayage", nom, "etat")
    return open(f).read().strip() if os.path.exists(f) else None


def marquer_config(nom: str, etat: str, raison: str = "") -> None:
    d = os.path.join(AT, "balayage", nom)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "etat"), "w").write(etat + "\n")
    if raison:
        open(os.path.join(d, "raison"), "w").write(raison + "\n")


def marquer_raison(nom: str, raison: str) -> None:
    """(seconde relecture de Sol, point 4) la raison d'une sortie sans changer l'état (relue par charge/porte0_close.py)."""
    d = os.path.join(AT, "balayage", nom)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "raison"), "w").write(raison + "\n")


CLOS = ("fini", "refuse", "saute")




def duree_essai_min(cfg: dict, mode: str, long: bool = False) -> float:
    """La durée d'un essai pour décider s'il tient avant la fermeture. Avec « essai_min » (essai LFM2 ; seconde relecture
    de Sol, bloquant 1) : le PLUS LONG que le banc peut prendre avec les durées qu'essai() lui passe (chauffe au plus
    chauffe_max, × 2 rejoué allongé ; fenêtre, × 1,5 allongé ; vidage dimensionné sur les durées observées comme essai(),
    600 s sans observation, 1 200 au plus) plus les contrôles, et jamais moins qu'essai_min. Sinon l'estimation commune."""
    if not cfg.get("essai_min"):
        return EST_ESSAI_MIN.get(mode, EST_ESSAI_MIN["moteur"])
    m = banc_modes()[mode]
    cm = float(os.environ.get(f"X30_{mode.upper()}_CHAUFFE_MAX_S") or m["chauffe_max"])
    fe = float(os.environ.get(f"X30_{mode.upper()}_FENETRE_S") or m["fenetre"])
    obs = durees_observees(cfg["NOM"]) if cfg.get("NOM") else []
    vi = (x30.vidage_dimensionne(obs, mini=float(os.environ.get("X30_VIDAGE_MIN_S", "300"))) if obs
          else float(os.environ.get(f"X30_{mode.upper()}_VIDAGE_S") or m["vidage"]))
    # (sixième relecture de Sol) la SOMME de toutes les bornes du chemin, une seule source : charge/bornes_essai.py
    from charge import bornes_essai
    phases = (cm * 2 if long else cm) + (fe * 1.5 if long else fe) + vi
    borne = bornes_essai.admission_s(phases, int(os.environ.get("TRAVAILLEURS", str(bornes_essai.TRAVAILLEURS)))) / 60
    return max(float(cfg["essai_min"]), round(borne, 2))


def condition(cfg: dict) -> tuple[bool, str]:
    """(séance debug-mps) si_plante / si_tient : le dernier essai d'endurance de la configuration nommée."""
    for cle, voulu in (("si_plante", "plante"), ("si_tient", "tient")):
        ref = cfg.get(cle)
        if not ref:
            continue
        ls = [l for l in resultats() if l.get("type") == "essai" and l.get("config") == ref and l.get("mode") == "endurance"]
        if not ls:
            return False, f"{cle} {ref} : aucun essai d'endurance de {ref}"
        v = (ls[-1].get("endurance") or {}).get("verdict") or ("plante" if ls[-1]["etat"] == x30.PLANTAGE else ls[-1]["etat"])
        if v != voulu:
            return False, f"{cle} {ref} : {ref} a donné « {v} »"
    if cfg.get("si_echoue"):
        if etat_config(cfg["si_echoue"]) not in CLOS:   # pas encore close : on attend
            return None, f"si_echoue {cfg['si_echoue']} : pas encore jouée"
        return x30.si_echoue_decide(resultats(), cfg["si_echoue"])
    if cfg.get("si_marge"):
        if etat_config(cfg["si_marge"]) not in CLOS:   # pas encore jouée (le 4 bits attend sa quantification) : on attend
            return None, f"si_marge {cfg['si_marge']} : pas encore jouée"
        return x30.marge_suffisante(resultats(), cfg["si_marge"])
    return True, ""


def arret_demande() -> str | None:
    for f in ("FERMER", "ARRET_BALAYAGE"):
        if os.path.exists(os.path.join(AT, f)):
            return f
    return None


def reste_s() -> int:
    try:
        return int(json.load(open(os.path.join(SEANCE, "echeance.json")))["fin_seance"] - time.time())
    except (OSError, ValueError, KeyError):
        return 0


def temoin_defini() -> tuple | None:
    """(v10) le témoin : celui de la première grille (dans l'ordre d'ajout) qui en nomme un ; (grille, config, débit, référence)."""
    for gnom, g in grilles():
        t = g.get("temoin")
        if t:
            cfg = next(c for c in g["configs"] if c["NOM"] == t["config"])
            return gnom, cfg, int(t["debit"]), t.get("reference")
    return None


def cloture_aucune() -> bool:
    """(essai LFM2, seconde relecture de Sol, bloquant 3) « cloture: aucune » : jamais de témoin de clôture, ni réservé ni
    joué sur une sortie « temps »."""
    for _, g in grilles():
        t = g.get("temoin")
        if t:
            return t.get("cloture", "reserve") == "aucune"
    return False


def cloture_si_temps() -> bool:
    """(porte 0) le témoin de clôture de la première grille à témoin est « si le temps le permet » (rien de réservé)."""
    for _, g in grilles():
        t = g.get("temoin")
        if t:
            return t.get("cloture", "reserve") == "si_temps"
    return False


def temoins_joues(moment: str) -> list[dict]:
    return [l for l in resultats() if l.get("type") == "temoin" and l.get("moment") == moment]


def reserve_cloture_s() -> int:
    """Le temps gardé pour le témoin de clôture (un service et un essai moteur), tant qu'il est à jouer."""
    if temoin_defini() is None or not temoins_joues("ouverture") or cloture_si_temps() or cloture_aucune():
        return 0
    der_c = max([l["t"] for l in temoins_joues("cloture")] or [0])
    der_e = max([l["t"] for l in resultats() if l.get("type") == "essai" and not l.get("temoin")] or [0])
    return 0 if der_c >= der_e else int((EST_SERVICE_MIN + EST_ESSAI_MIN["moteur"]) * 60)


def reste_utile_s() -> int:
    return reste_s() - reserve_cloture_s()


LIGNE_S = 60                 # (huitième relecture de Sol) tuer et vérifier les groupes, écrire la ligne : avant la fermeture
ARRET_SERVICE_MAX_S = 300    # l'arrêt du service après un essai saturé (servir.sh arreter), borné


def reste_avant_fermeture_s() -> int:
    """(relecture de Sol de l'essai LFM2, 21/11, bloquant 2) le temps utile jusqu'à la FERMETURE réelle de l'atelier :
    pod/x30-26b.sh ferme à fin_seance − FERMETURE_S ; compté jusqu'à fin_seance, un essai admis 6 min avant était coupé
    au bout d'une minute. Utilisé pour admettre un service et un essai ordinaires (charge/plafond_epinglage.py compte déjà
    la fermeture lui-même)."""
    return reste_utile_s() - int(float(os.environ.get("FERMETURE_S", "300")))


DE = {"ouverture": "d'ouverture", "cloture": "de clôture"}


def mesures_temoin(l: dict) -> dict:
    return {"etat": l.get("etat"), "tokens_par_ms": l.get("tokens_par_ms"), "tour_p95_s": l.get("tour_p95_s"),
            "premier_token_p99_s": l.get("premier_token_p99_s"), "identite": l.get("identite"), "essai": l.get("id")}


def jouer_temoin(moment: str) -> dict | None:
    """(protocole v10, § 1 phases 1 et 7) le témoin rejoué : même configuration, même débit, même graine (même trafic) ;
    l'ouverture comparée à la référence de la grille (sa dernière mesure), la clôture à l'ouverture ; écart > 5 % sur
    les tokens émis par ms de calcul ou la latence : ALERTE (enquête avant toute comparaison ; à la clôture, la séance a
    dérivé : comparaisons à reprendre)."""
    t = temoin_defini()
    if t is None:
        return None
    gnom, cfg, debit, reference = t
    # (seconde relecture de Sol, bloquant 3) jusqu'à la fermeture réelle de l'atelier (fin de séance − FERMETURE_S)
    if reste_s() - int(float(os.environ.get("FERMETURE_S", "300"))) < (EST_SERVICE_MIN + EST_ESSAI_MIN["moteur"]) * 60:
        dire(f"témoin {DE[moment]} NON JOUÉ faute de temps ({reste_s() // 60} min avant la fin de séance)")
        return None
    arreter_service()   # (19/11) le témoin part toujours d'un service neuf : le même état de départ à l'ouverture et à la clôture
    code, msg = servir(cfg)
    if code != 0:
        dire(f"témoin {DE[moment]} : service {cfg['NOM']} refusé ({msg})")
        ecrire({"type": "temoin", "moment": moment, "config": cfg["NOM"], "debit": debit, "erreur": msg, "t": int(time.time())})
        return None
    l = essai(gnom, cfg, debit, "moteur", base_courante(resultats()), suffixe=f"-temoin-{moment}", graine=GRAINE_TEMOIN)
    mes = mesures_temoin(l)
    ref = (reference if moment == "ouverture" else (temoins_joues("ouverture") or [{}])[-1].get("mesures"))
    comp = x30.comparer_temoins(ref, mes) if ref else None
    tr = None
    if moment == "cloture" and temoins_joues("ouverture"):
        o = temoins_joues("ouverture")[-1]
        try:
            tr = x30.meme_trafic(*(json.load(open(os.path.join(dd, "trafic.json"))) for dd in (o["dossier"], l["dossier"])))
        except (OSError, ValueError, KeyError):
            tr = {"identique": False, "raison": "manifeste illisible"}
        if comp is not None and mes.get("identite") != (o.get("mesures") or {}).get("identite"):
            comp = {**comp, "alerte": True, "raisons": comp["raisons"] + ["identité du service différente de l'ouverture"]}
    ecrire({"type": "temoin", "moment": moment, "config": cfg["NOM"], "debit": debit, "essai": l["id"], "dossier": l["dossier"],
            "mesures": mes, "reference": ref, "comparaison": comp, "trafic": tr, "t": int(time.time())})
    if comp and comp["alerte"]:
        dire(f"ALERTE : TÉMOIN {DE[moment].upper()} : {'; '.join(comp['raisons'])} : "
             + ("enquête avant toute comparaison" if moment == "ouverture" else "la séance a dérivé, comparaisons à reprendre"))
    else:
        dire(f"témoin {DE[moment]} : {cfg['NOM']} à {debit}/min : {mes} ; " + (f"écarts {comp['ecarts']} (sous 5 %)" if comp else "première mesure (pas de référence)"))
    return l


ENFANT = {"p": None}


def _tuer_enfant(*_):
    """(séance debug-mps) le balayeur arrêté (TERM, INT, HUP) : son enfant en cours (servir.sh, banc_moteur.py) et tout son
    groupe sont arrêtés avec lui (jamais un servir.sh orphelin qui garde le verrou de la carte) ; puis la sortie."""
    import signal
    p = ENFANT.get("p")
    if p is not None and p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass
    raise SystemExit(143)


def _mort_avec_le_parent():
    """Sous Linux : l'enfant reçoit SIGTERM si le balayeur meurt sans pouvoir le prévenir (SIGKILL)."""
    try:
        import ctypes
        import signal
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)   # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass


def lancer(cmd: list, log, env: dict | None = None, fin: float = 0, groupes_en_plus=None) -> int:
    """L'enfant (son propre groupe) attendu jusqu'à sa fin ; avec « fin » (epoch, essai LFM2 : huitième relecture de Sol),
    une ÉCHÉANCE DURE tenue de l'extérieur : à l'heure, le groupe de l'enfant et les groupes en plus (le générateur, noté
    dans generateur.json : groupes_en_plus() les rend) sont tués (TERM puis KILL) et leur disparition vérifiée ; le code
    rendu est alors CODE_ECHEANCE, et LANCER_ETAT dit si tout a disparu. Sans « fin » : comme avant."""
    p = subprocess.Popen(cmd, cwd=DEPOT, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         pass_fds=fds_verrou(), start_new_session=True, preexec_fn=_mort_avec_le_parent)
    ENFANT["p"] = p
    LANCER_ETAT.clear()
    try:
        if not fin:
            return p.wait()
        try:
            return p.wait(timeout=max(1.0, fin - time.time()))
        except subprocess.TimeoutExpired:
            groupes = [p.pid] + [g for g in (groupes_en_plus() if groupes_en_plus else []) if g]
            disparus = tuer_groupes(groupes)
            # (huitième relecture de Sol, point 5) le groupe du générateur a pu être publié pendant l'arrêt : relu, et tué
            # à son tour s'il est nouveau
            neufs = [g for g in (groupes_en_plus() if groupes_en_plus else []) if g and g not in groupes]
            if neufs:
                groupes += neufs
                disparus = tuer_groupes(neufs) and disparus
            LANCER_ETAT.update(coupe=True, groupes=groupes, disparus=disparus)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            return CODE_ECHEANCE
    finally:
        ENFANT["p"] = None


CODE_ECHEANCE = 124
LANCER_ETAT: dict = {}
TUER_GRACE_S = 10      # TERM, puis KILL au bout de 10 s
TUER_VERIF_S = 20      # la disparition vérifiée 20 s au plus après KILL


def tuer_groupes(groupes: list) -> bool:
    """TERM à chaque groupe, KILL 10 s après à ceux qui vivent, puis leur disparition vérifiée (20 s au plus) ; True si
    tous ont disparu."""
    import signal
    for sg, attente in ((signal.SIGTERM, TUER_GRACE_S), (signal.SIGKILL, TUER_VERIF_S)):
        for g in groupes:
            try:
                os.killpg(int(g), sg)
            except (OSError, ValueError, TypeError):
                pass
        t_ = time.time() + attente
        while time.time() < t_ and any(x30.groupe_vivant(g) for g in groupes):
            time.sleep(0.5)
        if not any(x30.groupe_vivant(g) for g in groupes):
            return True
    return not any(x30.groupe_vivant(g) for g in groupes)


def groupe_generateur() -> list:
    """Le groupe du générateur de l'essai en cours (banc_moteur.py l'écrit dans generateur.json)."""
    try:
        g = json.load(open(os.path.join(AT, "generateur.json"))).get("pgid")
        return [g] if g else []
    except (OSError, ValueError):
        return []


def bloquer(raison: str) -> None:
    """(huitième relecture de Sol) un groupe qui survit : plus aucun essai (ARRET_BALAYAGE) ni démarrage (servir.sh refuse
    une carte non libérée), la raison écrite."""
    open(os.path.join(AT, "ARRET_BALAYAGE"), "w").write(raison + "\n")
    open(os.path.join(AT, "carte-non-liberee"), "a").write(raison + "\n")
    dire("ARRÊT : " + raison)


def servir(cfg: dict) -> tuple[int, str]:
    d = os.path.join(AT, "configs")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, cfg["NOM"] + ".env")
    x30.ecrire_config({k: v for k, v in cfg.items() if k in x30.CLES}, f)
    # la sortie dans un fichier, jamais un tube : un enfant détaché qui le garderait ouvert bloquerait l'attente
    lf = os.path.join(d, cfg["NOM"] + ".servir.log")
    with open(lf, "a") as log:
        code = lancer(["bash", os.path.join(ICI, "servir.sh"), "demarrer", f], log)
    lignes = open(lf, errors="replace").read().strip().splitlines()
    return code, (lignes[-1] if lignes else "")


def provisoire_courant(res: list[dict]) -> dict | None:
    p = None
    for l in res:
        if l.get("type") == "provisoire":
            p = l["provisoire"]
    return p


def durees_observees(nom: str) -> list[float]:
    """Les durées des conversations observées aux essais précédents de cette configuration (le vidage en est dimensionné)."""
    out: list[float] = []
    for l in resultats():
        if l.get("type") == "essai" and l.get("config") == nom:
            try:
                out += json.load(open(os.path.join(l["dossier"], "essai.json"))).get("durees_conversations_s") or []
            except (OSError, ValueError, KeyError):
                pass
    return out


def essai(grille: str, cfg: dict, debit: int, mode: str, base: dict | None, nsys_s: float = 0, suffixe: str = "",
          graine: int | None = None, long: bool = False) -> dict:
    nom = cfg["NOM"]
    k = sum(1 for l in resultats() if l.get("type") == "essai" and l.get("config") == nom) + 1
    ident = f"{nom}-{k:02d}-{debit}{suffixe}"
    d = os.path.join(AT, "essais", ident)
    cmd = [os.path.join(os.environ.get("VTAU", os.path.join(W, "venv-tau")), "bin", "python"), os.path.join(ICI, "banc_moteur.py"),
           "--debit", str(debit), "--dossier", d, "--mode", mode] + (["--nsys-s", str(nsys_s)] if nsys_s else [])
    if graine is not None:
        cmd += ["--graine", str(graine)]
    obs = durees_observees(nom)
    if obs:   # (P0-4) le vidage dimensionné sur les durées observées
        cmd += ["--vidage-s", str(x30.vidage_dimensionne(obs, mini=float(os.environ.get("X30_VIDAGE_MIN_S", "300"))))]
    if cfg.get("essai_min"):   # (essai LFM2, troisième relecture de Sol) la fermeture réelle, revérifiée avant le générateur
        # l'heure visée par le banc : celle de l'échéance dure du balayeur (la fermeture moins le temps d'écrire la ligne)
        cmd += ["--fin-au-plus-tard", str(int(time.time() + reste_avant_fermeture_s() - LIGNE_S))]
    if long:  # (P0-4) un essai ambigu rejoué UNE fois plus long : chauffe jusqu'à 10 min, fenêtre × 1,5
        m = banc_modes()[mode]
        cm = float(os.environ.get(f"X30_{mode.upper()}_CHAUFFE_MAX_S") or m["chauffe_max"])
        fe = float(os.environ.get(f"X30_{mode.upper()}_FENETRE_S") or m["fenetre"])
        cmd += ["--chauffe-max-s", str(int(cm * 2)), "--fenetre-s", str(int(fe * 1.5))]
    dire(f"{ident} : {debit}/min ({mode}{', rejoué plus long' if long else ''}{', graine ' + str(graine) if graine is not None else ''}) ; "
         f"base confirmée {base['config'] + ' ' + str(base['debit']) + '/min' if base else 'aucune'}")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "banc_moteur.log"), "a") as log:
        # (huitième relecture de Sol) l'échéance DURE tenue de l'extérieur, pour les configurations « essai_min » : le banc
        # et son générateur tués à la fermeture réelle moins le temps d'écrire la ligne ; la ligne « interrompue (temps) »
        # écrite ici, jamais comptée ; la disparition des groupes exigée avant tout essai suivant
        fin_dure = (time.time() + reste_avant_fermeture_s() - LIGNE_S) if cfg.get("essai_min") else 0
        code_b = lancer(cmd, log, env={**os.environ, "PYTHONPATH": DEPOT},
                        **({"fin": fin_dure, "groupes_en_plus": groupe_generateur} if fin_dure else {}))   # sans échéance : l'appel d'avant
        coupe = dict(LANCER_ETAT)
    sortie = open(os.path.join(d, "banc_moteur.log"), errors="replace").read()[-2000:]
    if coupe.get("coupe"):
        e = {"etat": x30.INTERROMPUE, "raisons": [f"temps : banc et générateur coupés par le balayeur à l'échéance dure "
                                                  f"(groupes {coupe['groupes']}, disparus : {coupe['disparus']})"],
             "palier": {}, "coupe_temps": True}
        if not coupe["disparus"]:
            bloquer(f"{ident} : groupes {coupe['groupes']} encore vivants après l'échéance dure")
    elif cfg.get("essai_min"):
        # le banc fini : son générateur doit avoir disparu (generateur.json, vérifié par son groupe)
        restes_ = [g for g in groupe_generateur() if x30.groupe_vivant(g)]
        e = None
        if restes_ and not tuer_groupes(restes_):
            bloquer(f"{ident} : groupe du générateur {restes_} encore vivant après le banc")
            # (huitième relecture de Sol, B1) un groupe survivant : jamais compté, quel que soit le résumé du banc
            e = {"etat": x30.INTERROMPUE, "raisons": [f"groupe du générateur {restes_} encore vivant après le banc : rien n'est compté"],
                 "palier": {}}
    else:
        e = None
    if e is None:
        e = json.load(open(os.path.join(d, "essai.json"))) if os.path.exists(os.path.join(d, "essai.json")) else {
            "etat": x30.INTERROMPUE, "raisons": [f"banc_moteur en erreur (code {code_b}) : {sortie[-300:]}"], "palier": {}}
    sm = (e.get("service_mesure") or {}).get("apres") or {}
    tm = (e.get("tokens_par_ms") or {}).get("total") or {}
    ligne = {"type": "essai", "id": ident, "grille": grille, "config": nom,
             "temoin": suffixe[len("-temoin-"):] if suffixe.startswith("-temoin-") else None,
             # (v10) les tokens émis par ms de calcul, la garde thermique, le vidage du cache, le manifeste du trafic
             "tokens_par_ms": tm.get("tokens_par_ms"), "tokens_emis_par_pas": tm.get("tokens_emis_par_pas"),
             "thermique": {k_: (e.get("thermique") or {}).get(k_) for k_ in ("etat", "raisons", "sw_power_cap", "champs_indisponibles")},
             "stabilisation": (e.get("stabilisation") or {}).get("stable"),
             "vidage_cache": (e.get("vidage_cache") or {}).get("ok"),
             "trafic": {k_: (e.get("trafic") or {}).get(k_) for k_ in ("sha_sequence", "n", "sha_fenetre", "n_fenetre", "graine", "debit", "source_sha")}, "empreinte": x30.empreinte({k_: v for k_, v in cfg.items() if k_ in x30.CLES}),
             "poids": cfg["POIDS"], "n": cfg["N_INSTANCES"], "mps": cfg["MPS"], "mtp": cfg["MTP_K"], "mode": mode,
             "modele": cfg.get("MODELE", x30.MODELE_DEFAUT),
             "debit": debit, "etat": e["etat"], "raisons": e.get("raisons"), "dossier": d, "graine": e.get("graine"), "long": long,
             "service_mesure": {k_: sm.get(k_) for k_ in ("empreinte", "pret", "pids", "modele", "commit", "modele_empreinte", "identite")},
             "identite": sm.get("identite"),
             "service_change": (e.get("service_mesure") or {}).get("change"),
             "tour_p95_s": (e.get("palier") or {}).get("tour_p95_s"), "premier_token_p99_s": (e.get("palier") or {}).get("premier_token_p99_s"),
             "retard_envoi_p99_s": ((e.get("verdict") or {}).get("retard_envoi_p99_s")),
             "derive": (e.get("verdict") or {}).get("derive"),
             "pas": {k_: {kk: v.get(kk) for kk in ("periode_ms_p50", "duree_ms_p50", "pas_par_s")} for k_, v in ((e.get("pas") or {}).get("instances") or {}).items()},
             "recouvrement": ((e.get("pas") or {}).get("recoupement_des_pas") or {}).get("part_recouvrement"),
             "tokens": e.get("tokens"), "alertes": e.get("alertes"), "endurance": e.get("endurance"),
             "plantage": {k_: (e.get("plantage") or {}).get(k_) for k_ in ("erreur", "minute", "noyau_ou_operation", "fichier")} if e.get("plantage") else None,
             "base_avant": base, "rapport_a_la_base": round(debit / base["debit"], 4) if base else None, "t": int(time.time()),
             # (19/11) l'état de départ vérifié avant l'essai (processus, requêtes, cache, mémoire de l'hôte)
             "depart_propre": (e.get("etat_depart") or {}).get("ok"), "depart_raisons": (e.get("etat_depart") or {}).get("raisons"),
             "hote_ecarts_gio": (e.get("etat_depart") or {}).get("hote_ecarts_gio")}
    if cfg.get("essai_min"):
        # (huitième relecture de Sol) la ligne d'abord, puis l'arrêt du service (borné) : la fermeture ne peut plus perdre la
        # mesure ; « coupe_temps » : un essai coupé par l'heure, jamais compté (interrompu)
        ligne["coupe_temps"] = bool(e.get("coupe_temps"))
        ligne["redemarre_apres"] = None
        ecrire(ligne)
        if not arret_demande():
            ecrire({"type": "redemarrage", "id": ident, "arrete": apres_essai(ligne, fin=time.time() + ARRET_SERVICE_MAX_S),
                    "t": int(time.time())})
    else:
        ligne["redemarre_apres"] = apres_essai(ligne)
        ecrire(ligne)
    dire(f"{ident} : {e['etat'].upper()} (tour p95 {ligne['tour_p95_s']} s, 1er token p99 {ligne['premier_token_p99_s']} s, "
         f"générateur p99 {ligne['retard_envoi_p99_s']} s){' ; ' + '; '.join((e.get('raisons') or [])[:2]) if e['etat'] != x30.TENU else ''}")
    if suffixe.startswith(("-ab", "-aa", "-temoin", "-jt", "-pe")):   # hors recherche : ni provisoire, ni base
        return ligne
    prov = provisoire_courant(resultats())
    np_, change = x30.meilleur_provisoire(prov, ligne)
    if change:
        ecrire({"type": "provisoire", "provisoire": np_, "ancien": prov, "t": int(time.time())})
        dire(f"meilleur PROVISOIRE : {np_['config']} à {np_['debit']}/min (un essai tenu, pas une preuve)")
    return ligne


ARRETE_APRES: dict = {}   # (19/11) NOM : identité du service arrêté après un essai saturé (relancé seulement si un essai suit)


def apres_essai(l: dict, fin: float = 0) -> bool:
    """(protocole v10 ; atelier ×N, 19/11 : « déjà servi (même empreinte) » vu après deux saturations) un essai SATURÉ, ou
    interrompu par un état de départ non propre, arrête le service : le suivant part d'un service neuf (servir le relance,
    même identité). Rend True si le service a été arrêté."""
    if os.environ.get("X30_REDEMARRER_APRES_SATURE", "1") == "0":
        return False
    if l.get("etat") == x30.SATURE or l.get("depart_propre") is False:
        pourquoi = "saturé" if l.get("etat") == x30.SATURE else "état de départ non propre"
        arreter_service(fin) if fin else arreter_service()   # sans échéance : l'appel d'avant (26B inchangé)
        if l.get("identite") and not x30.est_abab(l) and not l.get("temoin"):   # seulement la recherche
            ARRETE_APRES[l["config"]] = l["identite"]
        dire(f"{l['id']} : {pourquoi} : service arrêté, l'essai suivant part d'un service neuf")
        return True
    return False


def paires_aa(gnom: str, cfgs: list[dict], debit: int, n_paires: int, base: dict | None) -> dict:
    """(Sol, 19/11 : l'alternance seule ne corrige pas une contamination non linéaire) des paires A/A : chaque paire, une
    configuration jouée deux fois de suite, chaque passage sur un service relancé, une graine fraîche par paire (la même
    pour ses deux passages, le même trafic vérifié sur les manifestes) ; à deux configurations, l'ordre équilibré A A, B B,
    B B, A A. Rend la ligne « aa » écrite (l'effet d'ordre : charge.x30.effet_ordre)."""
    g0 = int(os.environ.get("GRAINE_REJEU", "7301117")) + 9000 + 97 * (len([l for l in resultats() if l.get("type") == "aa"]) + 1)
    paires, interrompu = [], None
    for k, i in enumerate(x30.ordre_paires_aa(len(cfgs), n_paires)):
        c, lettre = cfgs[i], "AB"[i]
        ls = []
        for j in (1, 2):
            if arret_demande() or reste_utile_s() < (EST_SERVICE_MIN + EST_ESSAI_MIN["moteur"]) * 60:
                interrompu = "temps ou arrêt"
                break
            arreter_service()
            code, msg = servir(c)
            if code != 0:
                interrompu = f"service {c['NOM']} : {msg}"
                break
            ls.append(essai(gnom, c, debit, "moteur", base, suffixe=f"-aa{k + 1}{lettre}{j}", graine=g0 + k))
        if len(ls) < 2:
            break
        try:
            m1, m2 = (json.load(open(os.path.join(l["dossier"], "trafic.json"))) for l in ls)
        except (OSError, ValueError, KeyError):
            m1 = m2 = None
        paires.append({"config": c["NOM"], "lettre": lettre, "graine": g0 + k, "trafic": x30.meme_trafic(m1, m2),
                       "passages": [{k_: l.get(k_) for k_ in ("id", "etat", "tour_p95_s", "premier_token_p99_s", "tokens_par_ms",
                                                              "depart_propre", "hote_ecarts_gio")} for l in ls]})
    eff = x30.effet_ordre(paires)
    ligne = {"type": "aa", "grille": gnom, "configs": [c["NOM"] for c in cfgs], "debit": debit, "paires": paires,
             "effet_ordre": eff, "interrompu": interrompu, "t": int(time.time())}
    ecrire(ligne)
    dire(f"paires A/A {ligne['configs']} à {debit}/min : effet d'ordre {eff['verdict'].upper()} ({eff['paires']})"
         + (f" ; interrompues : {interrompu}" if interrompu else ""))
    return ligne


def n_paires_aa(gnom: str) -> int:
    if os.environ.get("X30_PAIRES_AA"):
        return max(0, min(4, int(os.environ["X30_PAIRES_AA"])))
    return int(next((g.get("paires_aa") or 0 for f, g in grilles() if f == gnom), 0))


def banc_modes() -> dict:
    sys.path.insert(0, ICI)
    import banc_moteur
    return banc_moteur.MODES


def confirmer(gnom: str, cfg: dict, base: dict, debit: int, cfgs: dict) -> dict:
    """(P0-5 ; protocole v10, § 2 point 1) la confirmation appariée au débit du candidat, dans l'ordre A/B/B/A : base (A),
    candidat (B), puis candidat, base ; une graine fraîche par paire, la même pour ses deux passages, et le MÊME trafic
    vérifié (manifeste : charge.x30.meme_trafic ; sinon « indécis ») ; chaque passage sur un service relancé (cache froid,
    vidé, même chauffe adaptative)."""
    cb = dict(cfgs.get(base["config"]) or {})
    if not cb:
        return {"verdict": "indecis", "raison": f"configuration de la base inconnue ({base['config']})"}
    passages, g0 = [], int(os.environ.get("GRAINE_REJEU", "7301117")) + 5000 + 97 * (len([l for l in resultats() if l.get("type") == "abab"]) + 1)
    cote = {"A": cb, "B": cfg}
    dossiers = []
    aa = None
    if n_paires_aa(gnom):
        aa = paires_aa(gnom, [cb, cfg], debit, n_paires_aa(gnom), base)
        if aa.get("interrompu"):
            return {"verdict": "indecis", "raison": f"paires A/A interrompues ({aa['interrompu']})", "passages": passages, "paires_aa": aa["effet_ordre"]}
    for i, x in enumerate(x30.ORDRE_CONFIRMATION):
        c = cote[x]
        if arret_demande() or reste_utile_s() < (EST_SERVICE_MIN + EST_ESSAI_MIN["moteur"]) * 60:
            return {"verdict": "indecis", "raison": "temps ou arrêt", "passages": passages}
        arreter_service()   # chaque passage sur un service relancé : cache froid pour les deux
        code, msg = servir(c)
        if code != 0:
            return {"verdict": "indecis", "raison": f"service {c['NOM']} : {msg}", "passages": passages}
        l = essai(gnom, c, debit, "moteur", base, suffixe=f"-ab{i + 1}{x}", graine=g0 + (i // 2))
        passages.append((x, l["etat"], l["id"], l.get("identite")))
        dossiers.append(l["dossier"])
    # (v10) chaque paire au même trafic (mêmes conversations, mêmes arrivées, même graine), vérifié sur les manifestes
    trafics = []
    for k in range(0, len(dossiers) - 1, 2):
        try:
            m1, m2 = (json.load(open(os.path.join(dd, "trafic.json"))) for dd in dossiers[k:k + 2])
        except (OSError, ValueError):
            m1 = m2 = None
        trafics.append(x30.meme_trafic(m1, m2))
    dec = x30.decision_abab([(x, e) for x, e, _, _ in passages])
    if dec["verdict"] != "indecis" and not all(t.get("identique") for t in trafics):
        dec = {"verdict": "indecis", "raison": f"une paire n'a pas le même trafic : {[t.get('raison') for t in trafics if not t.get('identique')]}"}
    ids_b = {p[3] for p in passages if p[0] == "B"}
    if dec["verdict"] == "confirme" and (len(ids_b) != 1 or None in ids_b):
        dec = {"verdict": "indecis", "raison": f"les passages B n'ont pas une seule identité de service ({sorted(map(str, ids_b))})"}
    if dec["verdict"] == "confirme" and aa and aa["effet_ordre"]["verdict"] == "suspect":
        dec = {"verdict": "indecis", "raison": f"effet d'ordre mesuré en paires A/A ({aa['effet_ordre']['paires']}) : l'A/B/B/A ne le neutralise pas"}
    return {**dec, "passages": passages, "trafic_des_paires": trafics, "identite_candidat": next(iter(ids_b)) if len(ids_b) == 1 else None,
            "paires_aa": aa["effet_ordre"] if aa else None}


def arreter_service(fin: float = 0) -> None:
    # (vu à sec le 19/11 après de9a776) le témoin d'ouverture arrête le service AVANT le premier servir : le dossier
    # des configurations n'existait pas encore (FileNotFoundError, balayage mort)
    os.makedirs(os.path.join(AT, "configs"), exist_ok=True)
    with open(os.path.join(AT, "configs", "arret.log"), "a") as log:
        code = lancer(["bash", os.path.join(ICI, "servir.sh"), "arreter"], log, **({"fin": fin} if fin else {}))
    if fin and LANCER_ETAT.get("coupe"):
        # (huitième relecture de Sol) l'arrêt borné (servir.sh arreter, dont « quit » du démon MPS et nvidia-smi) : coupé, il
        # bloque toute suite ; la carte est rendue par la fermeture de l'atelier et la fin de la machine
        bloquer(f"arrêt du service coupé après {ARRET_SERVICE_MAX_S} s (code {code}) : carte non libérée")


def ajouter_sans_mtp(cfg: dict) -> None:
    """Le 4 bits avec MTP raté au contrôle du texte : la même configuration sans MTP, ajoutée d'office en grille."""
    c = {k: v for k, v in cfg.items() if k in x30.CLES}
    c["NOM"] = (cfg["NOM"][:50] + "-sans-mtp")
    c["MTP_K"] = 0
    if c["NOM"] in empreintes_connues():
        return
    f = os.path.join(AT, "configs", f"auto-{c['NOM']}.json")
    # (atelier SGLang et 4 bits) X30_REPLI_MAX_ESSAIS borne sa recherche (défaut : celui des grilles, 10)
    c["max_essais"] = int(os.environ.get("X30_REPLI_MAX_ESSAIS", str(x30.MAX_ESSAIS)))
    json.dump({"nom": f"auto-{c['NOM']}", "note": "ajoutée d'office : le service avec MTP (4 bits, ou SGLang) a raté son démarrage ou le contrôle du texte",
               "configs": [c]}, open(f, "w"), ensure_ascii=False)
    ajouter(f)


def jouer_config(gnom: str, g: dict, cfg: dict) -> str:
    """Toute la recherche d'une configuration ; rend « fini », « refuse », « temps » ou « arret ».
    Criblage (P0-5, méthode) : une configuration qui n'est pas la première part au débit de la BASE CONFIRMÉE ; saturée là,
    elle s'arrête. Un résultat au-dessus de la base n'est qu'un meilleur provisoire ; prometteur (≥ +5 %), il passe en
    A/B/A/B contre la base ; seul un A/B/A/B « confirmé » remplace la base."""
    nom = cfg["NOM"]
    mode = cfg.get("mode") or g.get("mode") or "moteur"
    while True:
        a = arret_demande()
        if a:
            return "arret"
        if etat_config(nom) in CLOS:   # (séance debug-mps) relu avant chaque essai : l'orchestrateur a pu la clore
            dire(f"{nom} : déjà {etat_config(nom)} (relu) : rien de plus")
            return etat_config(nom)
        # (quatrième relecture de Sol) la recherche isolée par IDENTITÉ complète du service : le service d'abord, puis
        # seulement ses essais (le code changé en séance : une nouvelle recherche, sans les essais d'avant)
        # (19/11) un service arrêté par nous après son essai saturé : on décide d'abord (son identité notée), et l'on ne le
        # relance que si un essai suit (jamais un redémarrage de 3 à 10 min pour constater que la recherche est finie)
        pre = ARRETE_APRES.pop(nom, None) if mode != "endurance" else None
        if pre is not None:
            ident = pre
        else:
            ident = servir_pour(cfg)
            if ident is False:
                return "refuse"
        res = resultats()
        mes = x30.essais_de(res, nom, ident, mode)
        joues = [(l["debit"], l["etat"]) for l in mes]
        if mode == "endurance":
            # l'endurance : UN essai au débit annoncé, ni recherche ni base ; un plantage : les deux clients et le démon MPS
            # redémarrés (une faute tue tous les clients MPS : Sol, 18/11)
            if mes:
                dire(f"{nom} : endurance faite : {mes[-1]['etat']} {mes[-1].get('endurance') or ''}")
                return "fini"
            if reste_utile_s() < EST_ESSAI_MIN[mode] * 60:
                dire(f"{nom} : endurance NON JOUÉE faute de temps ({reste_utile_s() // 60} min hors témoin de clôture)")
                return "temps"
            depart_e = int(cfg.get("depart", g.get("depart")) or 465)
            l = essai(gnom, cfg, depart_e, mode, base_courante(res))
            if l["etat"] == x30.PLANTAGE:
                dire(f"{nom} : PLANTAGE : service, clients et démon MPS arrêtés et vérifiés ; la configuration suivante repart de zéro")
                arreter_service()
            # fini sans relancer ce service (un redémarrage pour rien coûte 3 à 10 min) ; le pilote rejoue s'il le veut
            return "fini"
        base = base_courante(res)
        depart = cfg.get("depart", g.get("depart"))
        criblage = depart in (None, "base") and base is not None
        if depart in (None, "base"):
            depart = base["debit"] if base else int(os.environ.get("X30_DEPART_DEFAUT", "328"))   # sans base : le haut validé de la v9
        if cfg.get("decisif"):   # (essai LFM2, 21/11) une question au départ, rien d'autre
            nxt = x30.suivant_decisif(joues, int(depart), palier_dessus=bool(cfg.get("palier_dessus")))
        else:
            nxt = x30.suivant(joues, int(depart), float(g.get("pas", x30.PAS)), float(g.get("precision", x30.PRECISION)),
                              int(cfg.get("max_essais", g.get("max_essais", x30.MAX_ESSAIS))), g.get("plafond"), criblage=criblage)
        if nxt is None:
            h = x30.plus_haut_tenu(joues)
            dire(f"{nom} : fini : tenu {('au moins ' if h['borne_basse'] and h['tenu'] else '') + str(h['tenu'])}/min, saturé au-dessus {h['rejete_au_dessus']}"
                 + (" (criblé : saturé au débit de la base)" if criblage and h["tenu"] is None else ""))
            if cfg.get("decisif"):   # (relecture de Sol, point 9) un criblage : jamais promu en base
                dire(f"{nom} : réponse écrite (decisif : criblage exploratoire, hors base)")
            else:
                fin_de_config(gnom, cfg, h["tenu"], base, ident)
            return "fini"
        # (essai LFM2, relecture de Sol, point 4) « essai_min » : la durée d'un essai de cette configuration (× 1,4 pour un
        # rejeu allongé : chauffe jusqu'à 2 ×, fenêtre × 1,5), au lieu de l'estimation commune
        long_ = bool(mes) and mes[-1]["debit"] == nxt and mes[-1]["etat"] in x30.A_ALLONGER
        # (seconde relecture de Sol, bloquant 2) un service arrêté après l'essai précédent sera redémarré : son temps est
        # réservé AVANT, et le temps revérifié APRÈS le démarrage
        besoin = duree_essai_min(cfg, mode, long_) + (EST_SERVICE_MIN if pre is not None else 0)
        if reste_avant_fermeture_s() < besoin * 60:
            dire(f"{nom} : essai à {nxt}/min NON JOUÉ faute de temps ({reste_avant_fermeture_s() // 60} min avant la fermeture de l'atelier, {besoin:.0f} demandées)")
            marquer_raison(nom, f"essai à {nxt}/min non joué faute de temps ({reste_avant_fermeture_s() // 60} min, {besoin:.0f} demandées)")
            return "temps"
        if pre is not None:
            nouvelle = servir_pour(cfg)
            if nouvelle is False:
                return "refuse"
            if nouvelle != ident:   # le code a changé entre-temps : une nouvelle recherche, recalculée pour cette identité
                continue
            if reste_avant_fermeture_s() < duree_essai_min(cfg, mode, long_) * 60:
                dire(f"{nom} : essai à {nxt}/min NON JOUÉ : le redémarrage a mangé le temps ({reste_avant_fermeture_s() // 60} min)")
                marquer_raison(nom, f"essai à {nxt}/min non joué : plus le temps après le redémarrage du service")
                arreter_service()
                return "temps"
        # (v10) un bridage thermique se rejoue à la même durée ; chauffe insuffisante et observation interrompue, plus long
        long = bool(mes) and mes[-1]["debit"] == nxt and mes[-1]["etat"] in x30.A_ALLONGER and mes[-1].get("depart_propre") is not False
        essai(gnom, cfg, nxt, mode, base, long=long)


def servir_pour(cfg: dict):
    """Le service de la configuration ; rend son identité (None si illisible), ou False s'il est refusé."""
    nom = cfg["NOM"]
    code, msg = servir(cfg)
    if code != 0:
        dire(f"{nom} : service refusé ou en échec (code {code}) : {msg}")
        marquer_raison(nom, f"service refusé ou en échec (code {code}) : {str(msg)[:300]}")
        # (atelier SGLang et 4 bits ; relecture de Sol, P1) le repli sans MTP : pour le 4 bits si le texte casse ; pour
        # SGLang aussi si le service avec MTP ne démarre pas (le cookbook demande --tp 2 pour le 26B avec MTP)
        sg_ = cfg.get("MOTEUR") == "sglang" and code in (8, 10)
        if cfg["MTP_K"] and ((code == 10 and cfg["POIDS"] == "w4a16") or sg_) and not cfg.get("si_marge"):
            ajouter_sans_mtp(cfg)
            dire(f"{nom} : {'démarrage ou ' if sg_ else ''}contrôle du texte raté avec MTP : « {nom[:50]}-sans-mtp » ajoutée d'office à la grille")
        return False
    try:
        return json.load(open(os.path.join(AT, "service.json"))).get("identite")
    except (OSError, ValueError):
        return None


def fin_de_config(gnom: str, cfg: dict, tenu: int | None, base: dict | None, ident: str | None = None) -> None:
    """La configuration finie : la première devient la référence initiale (base confirmée) ; une prometteuse passe en
    A/B/A/B ; sinon rien ne change."""
    nom = cfg["NOM"]
    if base is None and tenu:
        nb = x30.reference_initiale(resultats(), nom, ident, tenu)
        if nb is None:
            dire(f"{nom} : AUCUNE référence initiale : pas de passage tenu de cette identité ({ident}) à {tenu}/min")
            return
        nb["empreinte"] = x30.empreinte({k: v for k, v in cfg.items() if k in x30.CLES})
        ecrire({"type": "base", "base": nb, "ancienne": None, "t": int(time.time())})
        dire(f"BASE CONFIRMÉE (référence initiale) : {nom} à {tenu}/min (×{round(tenu * 60 / x30.REFERENCE_H, 2)})")
        return
    if not x30.prometteur(tenu, base) or base["config"] == nom:
        return
    if int(os.environ.get("X30_ABAB_MAX", "99")) <= len([l for l in resultats() if l.get("type") == "abab"]):
        dire(f"{nom} : prometteur ({tenu}/min) mais plus d'A/B/A/B permis (X30_ABAB_MAX) : reste provisoire")
        return
    cfgs = {c["NOM"]: c for _, gg in grilles() for c in gg["configs"]}
    dire(f"{nom} : PROMETTEUR ({tenu}/min contre {base['debit']}/min) : A/B/B/A contre {base['config']} à {tenu}/min")
    dec = confirmer(gnom, cfg, base, tenu, cfgs)
    ecrire({"type": "abab", "candidat": nom, "base": base, "debit": tenu, "decision": dec, "passages": dec.get("passages"), "t": int(time.time())})
    dire(f"A/B/B/A {nom} contre {base['config']} à {tenu}/min : {dec['verdict'].upper()} ({dec.get('raison')}) {dec.get('passages')}")
    if dec["verdict"] == "confirme" and not x30.confirmation_valide(dec, ident):
        dire(f"{nom} : confirmation REFUSÉE : passages B absents, non tenus ou d'une autre identité que {ident}")
    elif dec["verdict"] == "confirme":
        nb = {"config": nom, "debit": tenu, "nature": "confirmée par A/B/A/B", "empreinte": x30.empreinte({k: v for k, v in cfg.items() if k in x30.CLES}),
              "identite": ident, "passages": [p[2] for p in dec.get("passages") or []]}
        ecrire({"type": "base", "base": nb, "ancienne": base, "gain": x30.gain(tenu, base["debit"]), "t": int(time.time())})
        dire(f"BASE CONFIRMÉE : {nom} à {tenu}/min, +{100 * x30.gain(tenu, base['debit']):.1f} % sur {base['config']}")


def tourner(attendre: bool, nsys_gagnant: bool, cloture: bool = False) -> int:
    pf = os.path.join(AT, "balayer.pid")
    try:
        p = int(open(pf).read())
        os.kill(p, 0)
        if p != os.getpid():
            dire(f"un balayage tourne déjà (processus {p}) : rien n'est lancé")
            return 0
    except (OSError, ValueError):
        pass
    sys.path.insert(0, ICI)
    import verrou
    import signal
    for sg in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):   # (séance debug-mps) jamais d'enfant orphelin
        signal.signal(sg, _tuer_enfant)
    jeton = verrou.prendre(AT, "balayer")   # le verrou noyau unique de la carte, pour tout le balayage
    if jeton is None:
        dire(f"REFUS : la carte est prise par {verrou.tenu_par(AT)}")
        return 3
    open(pf, "w").write(str(os.getpid()))
    try:
        # (v10) le témoin d'ouverture, avant toute autre mesure de la séance
        if temoin_defini() is not None and not temoins_joues("ouverture") and not arret_demande():
            jouer_temoin("ouverture")
        aa_ouverture()
        r = _tourner(attendre, nsys_gagnant)
        # (v10) le témoin de clôture : quand le temps réservé pour lui arrive, ou à la fin des grilles avec --cloture
        if (r == "temps" or (r == "fini" and cloture)) and not cloture_aucune():
            if (reserve_cloture_s() > 0 or (cloture_si_temps() and not temoins_joues("cloture"))) and not arret_demande():
                jouer_temoin("cloture")   # (si_temps) jouer_temoin le refuse lui-même s'il ne reste pas un service et un essai
        return 0
    finally:
        verrou.liberer(AT, jeton)
        try:
            os.remove(pf)
        except OSError:
            pass


ATTENTE_DITE: dict = {}


def _tourner(attendre: bool, nsys_gagnant: bool) -> str:
    """La boucle des grilles ; rend « arret », « temps » ou « fini »."""
    while True:
        a = arret_demande()
        if a:
            dire(f"arrêt demandé ({a})")
            return "arret"
        joue = False
        en_attente = []
        for gnom, g in grilles():
            if g.get("alterne"):   # (20/11) l'essai alterné de la jonction : joué d'un bloc, ses configurations hors recherche
                if etat_config(f"alterne-{gnom}") in CLOS:
                    continue
                from charge import jonction_essai
                e = jonction_essai.jouer(gnom, g, sys.modules[__name__])
                marquer_config(f"alterne-{gnom}", "fini" if e == "fini" else "saute", e)
                if e in ("arret", "temps"):
                    return e
                joue = True
                break
            if g.get("plafond_epingle"):   # (21/11) le plafond épinglé puis son A/B/B/A : joué d'un bloc, repris où il s'est arrêté
                if etat_config(f"plafond-{gnom}") in CLOS:
                    continue
                from charge import plafond_epinglage
                e = plafond_epinglage.jouer(gnom, g, sys.modules[__name__])
                if e in ("arret", "temps"):   # jamais clos sur un arrêt : une relance reprend au passage suivant
                    return e
                marquer_config(f"plafond-{gnom}", "fini", e)
                joue = True
                break
            for cfg in g["configs"]:
                if etat_config(cfg["NOM"]) in CLOS:
                    continue
                if cfg.get("temoin_seul"):
                    marquer_config(cfg["NOM"], "saute", "témoin seulement (temoin_seul) : jouée à l'ouverture et à la clôture")
                    dire(f"{cfg['NOM']} : témoin seulement, hors recherche")
                    continue
                ok, pourquoi = condition(cfg)
                if ok is None:   # (si_marge) sa configuration de référence n'est pas encore jouée
                    en_attente.append(cfg["NOM"])
                    continue
                if not ok:
                    marquer_config(cfg["NOM"], "saute", pourquoi)
                    dire(f"{cfg['NOM']} : sautée ({pourquoi})")
                    continue
                # le 4 bits (la quantification) et SGLang (son venv), faits par installer.sh : joués seulement quand ils
                # le sont ; déclarés indisponibles : la configuration est refusée ; sinon elle attend (les autres d'abord)
                pq, pq_raison = x30.prerequis(cfg, os.path.join(SEANCE, "etapes"))
                if pq == "refuse":
                    marquer_config(cfg["NOM"], "refuse", pq_raison)
                    dire(f"{cfg['NOM']} : refusée ({pq_raison})")
                    continue
                if pq == "attendre":
                    en_attente.append(cfg["NOM"])
                    continue
                mode_c = cfg.get("mode") or g.get("mode") or "moteur"
                if reste_avant_fermeture_s() < (EST_SERVICE_MIN + duree_essai_min(cfg, mode_c)) * 60:
                    for c_ in g["configs"]:   # (seconde relecture de Sol, point 4) la raison écrite pour le bilan
                        if etat_config(c_["NOM"]) not in CLOS and not c_.get("temoin_seul"):
                            marquer_raison(c_["NOM"], f"non jouée faute de temps ({reste_avant_fermeture_s() // 60} min avant la fermeture)")
                    dire(f"plus assez de temps pour une configuration {mode_c} ({reste_avant_fermeture_s() // 60} min, témoin de clôture réservé) : balayage fini")
                    return "temps"
                e = jouer_config(gnom, g, cfg)
                if e in ("fini", "refuse"):
                    marquer_config(cfg["NOM"], e)
                if e in ("arret", "temps"):
                    return e
                joue = True
                break   # relire les grilles après chaque configuration (une grille ajoutée passe à son tour)
            if joue:
                break
        if joue:
            continue
        if nsys_gagnant:
            profil_gagnant()
            nsys_gagnant = False
        # (porte 0) une grille « attendre_prerequis: true » : le balayage attend les configurations dont l'installation
        # tourne en fond (les candidats : pod/atelier/candidats.sh, qui marque TOUJOURS fait ou indisponible, et dont un job
        # mort fait refuser les configurations : charge.x30.prerequis) ; jamais au-delà du temps utile
        if en_attente and not attendre and any(g.get("attendre_prerequis") for _, g in grilles()):
            if reste_utile_s() < (EST_SERVICE_MIN + EST_ESSAI_MIN["moteur"]) * 60:
                dire(f"plus assez de temps : {', '.join(en_attente)} encore en attente de leur installation")
                return "temps"
            if not ATTENTE_DITE.get(tuple(en_attente)):
                dire(f"en attente de leur installation (attendre_prerequis) : {', '.join(en_attente)}")
                ATTENTE_DITE[tuple(en_attente)] = True
            time.sleep(float(os.environ.get("ATTENTE_GRILLE_S", "20")))
            continue
        if not attendre:
            dire("toutes les grilles sont jouées" + (f", sauf {len(en_attente)} configurations 4 bits en attente de la "
                                                     f"quantification (bash pod/atelier/installer.sh) : {', '.join(en_attente)}" if en_attente else ""))
            return "fini"
        if reste_utile_s() < (EST_SERVICE_MIN + EST_ESSAI_MIN["moteur"]) * 60:
            return "temps"
        time.sleep(float(os.environ.get("ATTENTE_GRILLE_S", "20")))


def profil_gagnant() -> None:
    res = resultats()
    b = base_courante(res)
    if not b:
        return
    cfgs = {c["NOM"]: c for _, g in grilles() for c in g["configs"]}
    c = dict(cfgs.get(b["config"]) or {})
    if not c or reste_s() < (EST_SERVICE_MIN + EST_ESSAI_MIN["moteur"]) * 60:
        dire("profil nsys du gagnant : non joué (temps ou configuration inconnue)")
        return
    c["NOM"] = c["NOM"][:52] + "-nsys"; c["NSYS"] = 1
    code, msg = servir(c)
    if code != 0:
        dire(f"profil nsys du gagnant : service refusé ({msg})")
        return
    l = essai("profil", c, b["debit"], "moteur", b, nsys_s=float(os.environ.get("NSYS_S", "10")), suffixe="-profil")
    ecrire({"type": "profil", "base": b, "essai": l["id"], "t": int(time.time())})


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("ajouter"); a.add_argument("grille")
    a = s.add_parser("tourner"); a.add_argument("--attendre", action="store_true"); a.add_argument("--nsys-gagnant", action="store_true")
    a.add_argument("--cloture", action="store_true", help="le témoin de clôture à la fin des grilles")
    a = s.add_parser("temoin"); a.add_argument("moment", choices=["ouverture", "cloture"])
    a = s.add_parser("aa"); a.add_argument("configs", help="NOM ou NOM,NOM2"); a.add_argument("debit", type=int)
    a.add_argument("--paires", type=int, default=2)
    a = s.add_parser("tableau"); a.add_argument("--prix-h", type=float)
    s.add_parser("etat")
    a = s.add_parser("clore"); a.add_argument("config"); a.add_argument("raison")   # le pilote saute une configuration
    s.add_parser("meilleure")   # le fichier de configuration du meilleur provisoire (sa qualité se mesure avec LUI)
    x = p.parse_args()
    os.makedirs(AT, exist_ok=True)
    try:
        if x.cmd == "ajouter":
            ajouter(x.grille)
        elif x.cmd == "tourner":
            return tourner(x.attendre, x.nsys_gagnant, x.cloture)
        elif x.cmd == "temoin":
            sys.path.insert(0, ICI)
            import verrou
            jeton = verrou.prendre(AT, "temoin")
            if jeton is None:
                print(f"REFUS : la carte est prise par {verrou.tenu_par(AT)}", file=sys.stderr)
                return 3
            try:
                return 0 if jouer_temoin(x.moment) else 1
            finally:
                verrou.liberer(AT, jeton)
        elif x.cmd == "aa":
            cfgs_ = {c["NOM"]: (gn, c) for gn, g in grilles() for c in g["configs"]}
            noms = x.configs.split(",")
            if not 1 <= len(noms) <= 2 or any(n not in cfgs_ for n in noms) or not 1 <= x.paires <= 4 or x.debit < x30.DEBIT_MIN:
                raise x30.ErreurConfig("aa : une ou deux configurations des grilles ajoutées, 1 à 4 paires, un débit entier ≥ 30")
            sys.path.insert(0, ICI)
            import verrou
            jeton = verrou.prendre(AT, "aa")
            if jeton is None:
                print(f"REFUS : la carte est prise par {verrou.tenu_par(AT)}", file=sys.stderr)
                return 3
            try:
                l = paires_aa(cfgs_[noms[0]][0], [cfgs_[n][1] for n in noms], x.debit, x.paires, base_courante(resultats()))
            finally:
                verrou.liberer(AT, jeton)
            print(json.dumps({"effet_ordre": l["effet_ordre"], "interrompu": l["interrompu"]}, ensure_ascii=False))
            return 0 if not l["interrompu"] else 1
        elif x.cmd == "tableau":
            prix = x.prix_h or json.load(open(os.path.join(SEANCE, "echeance.json")))["prix_h"]
            r = x30.resume(AT, prix)
            json.dump(r, open(os.path.join(AT, "tableau.json"), "w"), ensure_ascii=False, indent=1, default=str)
            open(os.path.join(AT, "tableau.txt"), "w").write(x30.texte_resume(r))
            print(x30.texte_resume(r), end="")
        elif x.cmd == "clore":
            if x.config not in {c["NOM"] for _, g in grilles() for c in g["configs"]}:
                raise x30.ErreurConfig(f"{x.config} n'est dans aucune grille ajoutée")
            marquer_config(x.config, "saute", f"close par le pilote : {x.raison}")
            dire(f"{x.config} : sautée par le pilote ({x.raison}) ; relu avant son prochain essai")
        elif x.cmd == "meilleure":
            res = resultats()
            p = provisoire_courant(res) or base_courante(res)
            if not p:
                return 1
            print(os.path.join(AT, "configs", p["config"] + ".env"))
        elif x.cmd == "etat":
            res = resultats()
            print(json.dumps({"base": base_courante(res), "essais": sum(1 for l in res if l.get("type") == "essai"),
                              "configs": {c["NOM"]: etat_config(c["NOM"]) for _, g in grilles() for c in g["configs"]},
                              "reste_min": reste_s() // 60}, ensure_ascii=False, indent=1))
    except x30.ErreurConfig as e:
        print(f"REFUS : {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
