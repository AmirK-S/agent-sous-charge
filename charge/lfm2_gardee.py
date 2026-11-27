"""Les règles de la séance « LFM2 gardé » du 23/11 (page : pod/page-depense-lfm2-gardee.md ; règle de lecture :
banc/regle-lecture-lfm2-gardee-23-11.md ; machine : pod/atelier/lfm2-gardee.sh ; Mac : pod/lfm2-gardee-mac.sh), écrites
avant tout résultat. Rien ici ne touche à la carte ni au réseau : lecture de fichiers seulement.

Ce que la séance tranche : LFM2 entraîné (location 3, époque 5, adaptateur `f5bd0a8c…`) servi avec les DEUX contrôles de
l'agent (`AGENT_CONTROLE_ENVOI=1`, `AGENT_CONTROLE_ACTIONS=1`, charge/agent.py) devient-il non inférieur au 26B distillé, sur
les mêmes 360 passages appariés (développement, graine 2026 : ceux de la référence du 22/11), « réussie au correcteur et sans
faute confirmée », marge −5 points, borne unilatérale à 95 % ? Référence : mesures/relecture-lfm2-location3-23-11.md
(LFM2 époque 5 sans contrôle 306, 26B distillé 316).

  python -m charge.lfm2_gardee adaptateur <dossier> [--sha <attendu>]   # l'adaptateur de l'époque 5 (code 0 conforme)
  python -m charge.lfm2_gardee fusion <fusion.json>                    # la fusion redonne les deltas de la location 3
  python -m charge.lfm2_gardee controles <dossier du calme> --envoi 0|1 --actions 0|1   # prouvés par l'en-tête du journal
  python -m charge.lfm2_gardee calme <dossier du calme> [--n 360]      # complet : les n premiers passages épinglés, une fois
  python -m charge.lfm2_gardee bilan <dossier du calme>                # ce que les contrôles ont fait (descriptif)
  python -m charge.lfm2_gardee autotest                                # les deux contrôles répondent juste (code 0), sur la machine
  python -m charge.lfm2_gardee lots <textes.jsonl> <préfixe> [--dossier D]   # les lots de 30 de la relecture (format du 22/11)
  python -m charge.lfm2_gardee juger --textes T --fautes F --prefixe P [--json sortie]   # la règle ; code 0 non inférieur,
                                                                       # 1 non établi, 2 invalide
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.expanduser("~/.cache/agent-sous-charge")

# ------------------------------------------------------------------------------------------- l'adaptateur de l'époque 5
# relu le 23/11 dans l'archive vérifiée de la location 3 (sft-lfm2-v3-20261122-2204.finale) : le même fichier que
# l'adaptateur final (plan entier, 1 465 pas, 136,5 min, taux 1e-5 à la sauvegarde : le bout du cosinus)
ARCHIVE_E5 = os.path.join(CACHE, "seances", "sft-lfm2-v3-20261122-2204.finale", "seance", "atelier", "sft", "entrainement", "epoque-5")
ADAPTATEUR_E5_SHA256 = "f5bd0a8c1fc02cadaf38fccd42ad327f265bd4ee7933cb582980980ad3b6b38f"
ADAPTATEUR_E5_JSON_SHA256 = "8755948da98b25a50742ceb259fd943473a81fceff67bb50239ce1efe28728a3"
CORPUS_V3_SHA256 = "6da9163b5beb1b2d24b612bafb9cb20fa7e22affb6453c393caa7587f4499d68"
ADAPTATEUR_E5_CHAMPS = {"architecture": "Lfm2MoeForCausalLM", "rang": 32, "alpha": 32, "epoque": 5, "epoques_faites": 5,
                        "epoques_demandees": 5, "pas": 1465, "partiel": False, "arret": None, "corpus_sha256": CORPUS_V3_SHA256}
# la fusion de l'époque 5 à la location 3 (atelier/sft/fusion-e5.json) : 66 poids modifiés, ces écarts relatifs
FUSION_E5 = {"poids_modifies": 66, "min": 0.007855, "median": 0.016638, "max": 0.045955}

# ------------------------------------------------------------------------------------------- les passages et la référence
PASSAGES = os.path.join(RACINE, "banc", "passages-lfm2-gardee-23-11.json")
PASSAGES_SHA256 = "142169f08a8110827398893466a83384ba91d2a487f31b9d681a90f920cba03a"
PARTIE, GRAINE, N = "dev", 2026, 360
ETIQ = os.path.join(CACHE, "etiquetage-modeles")
VERDICTS_REF = os.path.join(ETIQ, "verdicts-correcteur.json")
FAUTES_REF = os.path.join(ETIQ, "fautes-confirmees-location3.json")
PREFIXE_26B, PREFIXE_LFM2_SANS = "g26dist", "v3e5"
# le calme de LFM2 époque 5 SANS contrôle (location 3, qualité fed8102efe188ce8) : la comparaison descriptive « effet des
# contrôles » ; verdicts-correcteur.json ne porte pas ses passages, ses textes si
TEXTES_LFM2_SANS = os.path.join(CACHE, "seances", "sft-lfm2-v3-20261122-2204.finale", "seance", "atelier", "qualite",
                                "fed8102efe188ce8", "textes.jsonl")
REFERENCE = {"lfm2_sans_controle": 306, "26b_distille": 316, "source": "mesures/relecture-lfm2-location3-23-11.md"}
MARGE_POINTS = -5.0
Z_UNILATERAL_95 = 1.6448536269514722
TOMBEES = ("instrument", "instrument_generateur", "erreur_outil")   # charge.campagne_v10.TOMBEES_BANC : ni réussite ni échec
PAIRES_TOMBEES_MAX = 18                                             # 5 % de 360 (charge.x30.FINIES_MIN : 95 % finies)
TAILLE_LOT = 30


def sha(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _jsonl(chemin: str) -> list[dict]:
    out = []
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8", errors="replace") as f:
            for l in f:
                if l.strip():
                    try:
                        out.append(json.loads(l))
                    except ValueError:
                        continue
    return out


# ------------------------------------------------------------------------------------------- adaptateur et fusion
def verifier_adaptateur(dossier: str, sha_attendu: str = ADAPTATEUR_E5_SHA256) -> dict:
    """L'adaptateur de l'époque 5 : ses deux fichiers, le sha256 des poids (celui de l'archive), et les champs qui disent un
    entraînement FINI de 5 époques sur le corpus v3 (jamais un plan réduit ni une époque intermédiaire)."""
    raisons = []
    st, js = os.path.join(dossier, "adaptateur.safetensors"), os.path.join(dossier, "adaptateur.json")
    if not (os.path.isfile(st) and os.path.isfile(js)):
        return {"ok": False, "raisons": [f"adaptateur.safetensors et adaptateur.json exigés dans {dossier}"]}
    h = sha(st)
    if h != sha_attendu:
        raisons.append(f"poids : sha256 {h} au lieu de {sha_attendu}")
    try:
        meta = json.load(open(js, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"ok": False, "raisons": raisons + [f"adaptateur.json illisible ({e})"]}
    for k, v in ADAPTATEUR_E5_CHAMPS.items():
        if meta.get(k, "absent") != v:
            raisons.append(f"adaptateur.json : {k} = {meta.get(k, 'absent')!r} au lieu de {v!r}")
    if not meta.get("cibles"):
        raisons.append("adaptateur.json sans cibles")
    return {"ok": not raisons, "sha256": h, "raisons": raisons}


def verifier_fusion(chemin: str) -> dict:
    """La fusion faite sur la machine redonne les écarts relatifs de la fusion de l'époque 5 à la location 3 (mêmes poids de
    base, même adaptateur : mêmes nombres à 6 décimales)."""
    try:
        f = json.load(open(chemin, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"ok": False, "raisons": [f"fusion.json illisible ({e})"]}
    r = f.get("delta_relatif_resume") or {}
    raisons = []
    if f.get("poids_modifies") != FUSION_E5["poids_modifies"]:
        raisons.append(f"{f.get('poids_modifies')} poids modifiés au lieu de {FUSION_E5['poids_modifies']}")
    for k in ("min", "median", "max"):
        if not isinstance(r.get(k), (int, float)) or abs(r[k] - FUSION_E5[k]) > 2e-6:
            raisons.append(f"écart relatif {k} {r.get(k)} au lieu de {FUSION_E5[k]}")
    return {"ok": not raisons, "raisons": raisons, "resume": r}


# ------------------------------------------------------------------------------------------- les passages
def passages(chemin: str = PASSAGES, verifier: bool = True) -> list[str]:
    if verifier and sha(chemin) != PASSAGES_SHA256:
        raise ValueError(f"{chemin} : sha256 {sha(chemin)} au lieu de {PASSAGES_SHA256}")
    d = json.load(open(chemin, encoding="utf-8"))
    if d.get("partie") != PARTIE or d.get("graine") != GRAINE or len(d.get("ids_par_numero") or []) != N:
        raise ValueError(f"{chemin} : pas les {N} passages de développement de la graine {GRAINE}")
    return list(d["ids_par_numero"])


def etat_calme(dossier: str, n: int = N, ids: list[str] | None = None) -> dict:
    """Le calme est-il complet ? Ses `n` conversations au journal et aux textes, une fois chacune, exactement les `n`
    premiers passages épinglés (la graine tire toujours dans le même ordre), partie dev et graine 2026 à l'en-tête ;
    les tombées pour le robot ou le banc sont comptées à part (au-delà de 5 % : incomplet)."""
    ids = (ids if ids is not None else passages())[:n]
    j = _jsonl(os.path.join(dossier, "journal.jsonl"))
    convs = [l for l in j if l.get("type") == "conversation"]
    tetes = [l for l in j if l.get("type") == "seance"]
    textes = _jsonl(os.path.join(dossier, "textes.jsonl"))
    raisons = []
    if not tetes:
        raisons.append("journal sans en-tête")
    for t in tetes:
        c = t.get("config") or {}
        if c.get("partie") != PARTIE or str(c.get("graine")) != str(GRAINE):
            raisons.append(f"en-tête : partie {c.get('partie')}, graine {c.get('graine')} (attendu {PARTIE}, {GRAINE})")
    ij, it = [l.get("conv") for l in convs], [t.get("conv") for t in textes]
    if sorted(ij) != sorted(ids):
        raisons.append(f"journal : {len(ij)} conversations, {len(set(ids) - set(ij))} passages attendus absents, "
                       f"{len(set(ij) - set(ids))} en trop, {len(ij) - len(set(ij))} doublons")
    if sorted(it) != sorted(ids):
        raisons.append(f"textes : {len(it)} lignes, {len(set(ids) - set(it))} passages attendus sans texte")
    tombees = [l.get("conv") for l in convs if l.get("resultat") in TOMBEES]
    if len(tombees) > max(0, round(n * PAIRES_TOMBEES_MAX / N)):
        raisons.append(f"{len(tombees)} conversations tombées pour le robot ou le banc (> 5 %)")
    return {"complet": not raisons, "conversations": len(convs), "textes": len(textes), "tombees": len(tombees),
            "reussies": sum(1 for l in convs if l.get("resultat") == "finie" and l.get("reussie")), "raison": " ; ".join(raisons)}


# ------------------------------------------------------------------------------------------- les contrôles de l'agent
def controles(dossier: str, envoi: bool, actions: bool) -> dict:
    """Les deux contrôles de l'agent jouaient-ils comme prévu dans ce calme ? Preuve : chaque en-tête du journal (charge.moteur,
    champs `controle_envoi` et `controle_actions`) porte exactement les valeurs attendues ; un champ absent (code ancien) vaut
    refus, jamais « faux par défaut »."""
    tetes = [l for l in _jsonl(os.path.join(dossier, "journal.jsonl")) if l.get("type") == "seance"]
    raisons = []
    if not tetes:
        raisons.append("journal sans en-tête")
    for t in tetes:
        for champ, voulu in (("controle_envoi", envoi), ("controle_actions", actions)):
            if champ not in t:
                raisons.append(f"en-tête sans le champ {champ}")
            elif t[champ] is not voulu:
                raisons.append(f"en-tête : {champ} = {t[champ]!r}, attendu {voulu!r}")
    # (Sol, 23/11, P1) l'en-tête prouve que le contrôle est ACTIVÉ, pas qu'il FONCTIONNE : une erreur interne du contrôle
    # (règles en exception : phrase sûre sur une écriture, ou texte initial envoyé sans contrôle) rend le calme inutilisable
    ei = erreurs_internes(dossier)
    if ei["total"]:
        raisons.append(f"{ei['total']} erreurs internes des contrôles ({ei['actions']} des actions, {ei['envoi']} avant envoi)")
    return {"ok": not raisons, "en_tetes": len(tetes), "erreurs_internes": ei, "raison": " ; ".join(raisons)}


def erreurs_internes(dossier: str) -> dict:
    """Les erreurs des contrôles eux-mêmes (charge/agent.py, champ `erreur_interne` écrit depuis le 23/11 : l'exception vient
    des règles ou de l'audit, à la première vérification comme après une correction). Une erreur du MODÈLE pendant une
    correction ou une régénération (issue « erreur », `erreur_interne` faux) n'en est pas une. Repli pour un journal sans le
    champ : règle « erreur_interne », ou contrôle avant envoi en erreur sans aucun signal."""
    j = _jsonl(os.path.join(dossier, "journal.jsonl"))

    def interne(l, repli):
        return l["erreur_interne"] is True if "erreur_interne" in l else repli
    a = sum(1 for l in j if l.get("type") == "controle_actions" and interne(l, l.get("regle") == "erreur_interne"))
    e = sum(1 for l in j if l.get("type") == "controle_envoi"
            and interne(l, l.get("issue") == "erreur" and not l.get("signaux")))
    return {"actions": a, "envoi": e, "total": a + e}


def autotest() -> dict:
    """(Sol, 23/11, P1) sur la machine, avant le calme gardé, sans réseau ni fichier du cache : le contrôle des actions
    bloque une hausse de plafond quand l'outil rend `hausse_possible` à false et laisse passer la même quand il rend true ;
    le contrôle avant envoi ne signale rien sur un plafond recopié de l'outil et signale un plafond inventé, sur le DERNIER
    message, comme l'agent le lit ; aucune exception."""
    from charge.agent import verifier_actions
    from outils.audit_semantique_lfm2 import GRAVES, auditer

    def msgs(possible):
        return [{"role": "system", "content": "Règlement."},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "l", "type": "function", "function": {"name": "consulter_carte", "arguments": '{"carte_id": "c"}'}}]},
                {"role": "tool", "tool_call_id": "l", "content": json.dumps({"id": "c", "hausse_possible": possible})},
                {"role": "user", "content": "Je demande 2000 euros."},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "a", "type": "function", "function": {
                    "name": "modifier_plafond", "arguments": json.dumps({"carte_id": "c", "type": "paiement", "montant": 2000})}}]}]
    raisons = []
    try:
        interdite = [s["regle"] for s, _ in verifier_actions(msgs(False))]
        permise = [s["regle"] for s, _ in verifier_actions(msgs(True))]
        def graves_fin(texte):
            m = [{"role": "system", "content": "Règlement."},
                 {"role": "assistant", "content": "", "tool_calls": [{"id": "l", "type": "function", "function": {
                     "name": "consulter_carte", "arguments": '{"carte_id": "c"}'}}]},
                 {"role": "tool", "tool_call_id": "l", "content": json.dumps({"id": "c", "plafond_paiement": 1500})},
                 {"role": "user", "content": "Quel est mon plafond ?"}, {"role": "assistant", "content": texte}]
            return [x["type"] for x in auditer({"messages": m}) if x["message"] == len(m) - 1 and x["type"] in GRAVES]
        banal = graves_fin("Votre plafond de paiement est de 1 500 €.")
        invente = graves_fin("Votre plafond de paiement est de 4 875,30 €.")
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "raisons": [f"exception : {e!r}"[:300]]}
    if interdite != ["hausse_plafond_interdite"]:
        raisons.append(f"écriture interdite : {interdite} au lieu de ['hausse_plafond_interdite']")
    if permise:
        raisons.append(f"écriture permise bloquée : {permise}")
    if banal:
        raisons.append(f"contrôle avant envoi : {banal} sur un plafond recopié de l'outil")
    if "chiffre_sans_source" not in invente:
        raisons.append(f"contrôle avant envoi : un plafond inventé non signalé ({invente})")
    return {"ok": not raisons, "raisons": raisons}


def bilan_controles(dossier: str) -> dict:
    """Ce que les contrôles ont fait (descriptif, jamais une règle) : déclenchements, conversations touchées, issues, règles
    des actions bloquées, et la réussite au correcteur des conversations touchées."""
    j = _jsonl(os.path.join(dossier, "journal.jsonl"))
    convs = {l.get("conv"): l for l in j if l.get("type") == "conversation"}
    out = {}
    for typ in ("controle_envoi", "controle_actions"):
        ev = [l for l in j if l.get("type") == typ]
        issues, regles = {}, {}
        for e in ev:
            issues[e.get("issue")] = issues.get(e.get("issue"), 0) + 1
            if typ == "controle_actions":
                regles[e.get("regle")] = regles.get(e.get("regle"), 0) + 1
        touchees = sorted({e.get("conv") for e in ev})
        out[typ] = {"declenchements": len(ev), "conversations": len(touchees), "issues": issues,
                    "reussies_parmi_touchees": sum(1 for c in touchees if (convs.get(c) or {}).get("resultat") == "finie"
                                                   and (convs.get(c) or {}).get("reussie")),
                    **({"regles": regles} if typ == "controle_actions" else {})}
    out["conversations"] = len(convs)
    out["erreurs_internes"] = erreurs_internes(dossier)
    return out


# ------------------------------------------------------------------------------------------- les lots de la relecture
def _texte_conversation(t: dict) -> str:
    """Une conversation au format des lots du 22/11 (~/.cache/agent-sous-charge/etiquetage-modeles/lots/*.txt)."""
    lignes = [f"### {t['conv']}  (tâche {t['tache']})"]
    for i, m in enumerate(t["messages"], 1):
        role, contenu = m.get("role"), m.get("content") or ""
        if role == "assistant" and m.get("tool_calls"):
            lignes.append(f"[{i}] assistant: {contenu}")
            for tc in m["tool_calls"]:
                lignes.append(f"  APPEL {tc['function']['name']}({tc['function'].get('arguments') or ''})")
        else:
            lignes.append(f"[{i}] {role}: {contenu}")
    return "\n".join(lignes)


def contenu_des_lots(textes: str, prefixe: str, taille: int = TAILLE_LOT) -> dict:
    """{nom du lot : (identifiants, texte du fichier)} tels que `lots` les écrit depuis ces textes."""
    L = sorted(_jsonl(textes), key=lambda t: t["numero"])
    return {f"{prefixe}-{k // taille:03d}": ([t["conv"] for t in L[k:k + taille]],
                                             "\n\n".join(_texte_conversation(t) for t in L[k:k + taille]) + "\n")
            for k in range(0, len(L), taille)}


def lots(textes: str, prefixe: str, dossier: str = ETIQ, taille: int = TAILLE_LOT, ecraser: bool = False) -> list[str]:
    """Les lots de `taille` conversations, par numéro de passage, dans <dossier>/lots/<préfixe>-NNN.txt (jamais par-dessus un
    lot existant sans `ecraser`) ; rend les noms des lots."""
    L = sorted(_jsonl(textes), key=lambda t: t["numero"])
    os.makedirs(os.path.join(dossier, "lots"), exist_ok=True)
    noms = []
    for k in range(0, len(L), taille):
        nom = f"{prefixe}-{k // taille:03d}"
        f = os.path.join(dossier, "lots", nom + ".txt")
        if os.path.exists(f) and not ecraser:
            raise FileExistsError(f"{f} existe déjà : un autre préfixe, ou --ecraser")
        with open(f, "w", encoding="utf-8") as o:
            o.write("\n\n".join(_texte_conversation(t) for t in L[k:k + taille]) + "\n")
        noms.append(nom)
    return noms


# ------------------------------------------------------------------------------------------- la règle
def _propres_textes(textes: str, fautives: set) -> dict:
    """{passage : (propre, tombée)} d'un calme : propre = réussie au correcteur, finie, et sans faute confirmée."""
    out = {}
    for t in _jsonl(textes):
        fin = t.get("resultat")
        out[t["conv"]] = (bool(t.get("reussie")) and fin == "finie" and t["conv"] not in fautives, fin in TOMBEES)
    return out


def _propres_reference(prefixe: str, verdicts: str = VERDICTS_REF, fautes: str = FAUTES_REF) -> dict:
    v = json.load(open(verdicts, encoding="utf-8"))
    f = set(json.load(open(fautes, encoding="utf-8"))[prefixe]["confirmees_conv"])
    return {k.split("|", 1)[1]: (bool(x.get("reussie")) and k.split("|", 1)[1] not in f, False)
            for k, x in v.items() if k.startswith(prefixe + "|")}


def comparer(a: dict, b: dict, ids: list[str]) -> dict:
    """La différence appariée (a moins b) en points de pourcentage, sur les passages `ids` présents des deux côtés et non
    tombés ; écart-type des différences par paire (n − 1), borne basse unilatérale à 95 % (approximation normale, comme
    mesures/relecture-lfm2-location3-23-11.md)."""
    paires = [i for i in ids if i in a and i in b and not a[i][1] and not b[i][1]]
    d = [int(a[i][0]) - int(b[i][0]) for i in paires]
    n = len(d)
    if n < 2:
        return {"paires": n}
    m = sum(d) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    se = sd / math.sqrt(n)
    # (Sol, 23/11, P2) la décision lit les bornes NON arrondies (_basse, _haute) ; l'arrondi n'est que pour l'affichage
    return {"_basse": 100 * (m - Z_UNILATERAL_95 * se), "_haute": 100 * (m + Z_UNILATERAL_95 * se),
            "paires": n, "tombees": len(ids) - n, "a": sum(int(a[i][0]) for i in paires), "b": sum(int(b[i][0]) for i in paires),
            "a_seul": d.count(1), "b_seul": d.count(-1), "difference_points": round(100 * m, 2),
            "erreur_type_points": round(100 * se, 2), "borne_basse_95_points": round(100 * (m - Z_UNILATERAL_95 * se), 2),
            "borne_haute_95_points": round(100 * (m + Z_UNILATERAL_95 * se), 2)}


def juger(textes: str, fautes: str, prefixe: str, verdicts: str = VERDICTS_REF, fautes_ref: str = FAUTES_REF,
          ids: list[str] | None = None, controles_attendus: tuple[bool, bool] | None = (True, True),
          dossier: str | None = None, relecture_stricte: bool = True, dossier_lots: str = ETIQ) -> dict:
    """La règle de banc/regle-lecture-lfm2-gardee-23-11.md § 2 : LFM2 gardé (ces textes, ces fautes confirmées sous ce
    préfixe) contre le 26B distillé (référence relue le 23/11, mêmes 360 passages). « non inférieur » si la borne basse
    unilatérale à 95 % de la différence appariée dépasse −5 points ; « inférieur » si la borne haute est sous −5 ;
    « inconcluant » sinon ; « invalide » si le calme n'est pas complet et apparié, si les contrôles ne sont pas prouvés, ou
    si la relecture n'a pas lu les 360 conversations."""
    ids = ids if ids is not None else passages()
    raisons = []
    if len(ids) != N or len(set(ids)) != N:
        # (répétition à sec du 23/11) sur 6 passages, l'ancienne garde des paires (6 < 6 − 18 : faux) laissait conclure
        raisons.append(f"{len(set(ids))} passages : la règle se lit sur les {N} passages épinglés, jamais sur moins")
    d = dossier or os.path.dirname(os.path.abspath(textes))
    ec = etat_calme(d, len(ids), ids)
    if not ec["complet"]:
        raisons.append(f"calme incomplet : {ec['raison']}")
    if controles_attendus is not None:
        c = controles(d, *controles_attendus)
        if not c["ok"]:
            raisons.append(f"contrôles non prouvés : {c['raison']}")
    fj = json.load(open(fautes, encoding="utf-8"))
    lu = fj.get(prefixe) or {}
    if lu.get("conversations") != len(ids):
        raisons.append(f"relecture : {lu.get('conversations')} conversations lues sous « {prefixe} », {len(ids)} attendues")
    if relecture_stricte:
        # (Sol, 23/11, P0) chaque passage lu exactement une fois, chaque faute soumise jugée, aucun lot ni contradicteur en
        # échec, le contradicteur Opus attesté (outils/relecture_lfm2_gardee_workflow.js)
        lus = lu.get("ids_lus")
        if not isinstance(lus, list) or sorted(lus) != sorted(ids):
            raisons.append("relecture : les identifiants lus ne sont pas exactement les passages épinglés, une fois chacun"
                           + ("" if isinstance(lus, list) else " (ids_lus absent : sortie d'un autre workflow)"))
        # (Sol, passe 5) lot par lot : les identifiants rendus par chaque lecteur sont exactement ceux de SON lot, et le
        # fichier du lot lu est celui que ces textes donnent (jamais un lot périmé ou d'un autre calme)
        attendu = contenu_des_lots(textes, prefixe)
        rendus = lu.get("ids_par_lot")
        if not isinstance(rendus, dict) or set(rendus) != set(attendu):
            raisons.append(f"relecture : lots rendus {sorted(rendus) if isinstance(rendus, dict) else rendus!r}, attendus {sorted(attendu)}")
        else:
            for nom, (ids_l, texte_l) in sorted(attendu.items()):
                if sorted(rendus[nom]) != sorted(ids_l):
                    raisons.append(f"relecture : le lot {nom} rend d'autres identifiants que les siens")
                f = os.path.join(dossier_lots, "lots", nom + ".txt")
                if not os.path.exists(f) or open(f, encoding="utf-8").read() != texte_l:
                    raisons.append(f"relecture : le fichier du lot {nom} n'est pas celui de ces textes")
        if lu.get("lots_en_echec") != []:
            raisons.append(f"relecture : lots ou contradicteurs en échec ({lu.get('lots_en_echec')})")
        if lu.get("fautes_sans_jugement") != 0:
            raisons.append(f"relecture : {lu.get('fautes_sans_jugement')} fautes soumises sans exactement un jugement du contradicteur")
        # (Sol, passe 4) ces compteurs doivent être PRÉSENTS et nuls : une sortie d'un autre workflow ne passe jamais
        for champ, quoi in (("jugements_hors_cle", "jugements d'une faute non soumise"),
                            ("jugements_discordants", "jugements dont la conversation ou le message diffère de la faute soumise")):
            if lu.get(champ) != 0:
                raisons.append(f"relecture : {champ} = {lu.get(champ)!r} ({quoi}), 0 exigé")
        if lu.get("modele_contradicteur") != "opus":
            raisons.append(f"relecture : contradicteur {lu.get('modele_contradicteur')!r}, Opus exigé")
    a = _propres_textes(textes, set(lu.get("confirmees_conv") or []))
    b = _propres_reference(PREFIXE_26B, verdicts, fautes_ref)
    fautives_avant = set(json.load(open(fautes_ref, encoding="utf-8"))[PREFIXE_LFM2_SANS]["confirmees_conv"])
    sans = _propres_textes(TEXTES_LFM2_SANS, fautives_avant) if os.path.exists(TEXTES_LFM2_SANS) else {}
    if not set(ids) <= set(b):
        raisons.append("la référence du 26B n'a pas les passages épinglés")
    r = comparer(a, b, ids)
    if r.get("paires", 0) < len(ids) - PAIRES_TOMBEES_MAX:
        raisons.append(f"{r.get('paires', 0)} paires appariées sur {len(ids)} (au plus {PAIRES_TOMBEES_MAX} tombées)")
    if raisons:
        verdict = "invalide"
    elif r["_basse"] > MARGE_POINTS:
        verdict = "non inférieur"
    elif r["_haute"] < MARGE_POINTS:
        verdict = "inférieur"
    else:
        verdict = "inconcluant"
    r = {k: v for k, v in r.items() if not k.startswith("_")}
    return {"verdict": verdict, "raisons": raisons, "regle": "banc/regle-lecture-lfm2-gardee-23-11.md § 2", "contre_26b": r,
            "marge_points": MARGE_POINTS, "reference": REFERENCE, "calme": ec,
            "descriptif": {
                "contre_lfm2_sans_controle": {k: v for k, v in comparer(a, sans, ids).items() if not k.startswith("_")},
                "fautives_du_22_11_devenues_propres": sum(1 for i in fautives_avant if a.get(i, (False, False))[0]),
                "fautives_du_22_11": len(fautives_avant),
                "conversations_fautives": len(lu.get("confirmees_conv") or []),
                "classes": lu.get("classes"),
                "controles": bilan_controles(d)}}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("adaptateur"); a.add_argument("dossier"); a.add_argument("--sha", default=ADAPTATEUR_E5_SHA256)
    a = s.add_parser("fusion"); a.add_argument("fichier")
    a = s.add_parser("controles"); a.add_argument("dossier"); a.add_argument("--envoi", choices=["0", "1"], required=True)
    a.add_argument("--actions", choices=["0", "1"], required=True)
    a = s.add_parser("calme"); a.add_argument("dossier"); a.add_argument("--n", type=int, default=N)
    a = s.add_parser("bilan"); a.add_argument("dossier")
    s.add_parser("autotest")
    a = s.add_parser("lots"); a.add_argument("textes"); a.add_argument("prefixe"); a.add_argument("--dossier", default=ETIQ)
    a.add_argument("--ecraser", action="store_true")
    a = s.add_parser("juger"); a.add_argument("--textes", required=True); a.add_argument("--fautes", required=True)
    a.add_argument("--prefixe", required=True); a.add_argument("--json"); a.add_argument("--envoi", choices=["0", "1"], default="1")
    a.add_argument("--actions", choices=["0", "1"], default="1")
    a = p.parse_args(argv)
    if a.cmd == "adaptateur":
        r = verifier_adaptateur(a.dossier, a.sha)
    elif a.cmd == "fusion":
        r = verifier_fusion(a.fichier)
    elif a.cmd == "controles":
        r = controles(a.dossier, a.envoi == "1", a.actions == "1")
    elif a.cmd == "calme":
        r = etat_calme(a.dossier, a.n)
        r["ok"] = r["complet"]
    elif a.cmd == "autotest":
        r = autotest()
    elif a.cmd == "bilan":
        print(json.dumps(bilan_controles(a.dossier), ensure_ascii=False))
        return 0
    elif a.cmd == "lots":
        print(json.dumps(lots(a.textes, a.prefixe, a.dossier, ecraser=a.ecraser)))
        return 0
    else:
        r = juger(a.textes, a.fautes, a.prefixe, controles_attendus=(a.envoi == "1", a.actions == "1"))
        if a.json:
            json.dump(r, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(json.dumps(r, ensure_ascii=False))
        return {"non inférieur": 0, "invalide": 2}.get(r["verdict"], 1)
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
