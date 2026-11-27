"""Classement des échecs de LFM2-8B-A1B entraîné (SFT LoRA du 22/11, qualité au calme 272/360) et comparaison appariée
au 26B distillé (340/360) sur les mêmes 360 conversations (mêmes tâches, mêmes graines). Sans GPU, rien loué.

Le correcteur du banc (mcp_banque.banque.correcteur.corriger) est rejoué sur chaque conversation finie : il rend le
même verdict que le journal (vérifié : 0 désaccord sur 2 × 360) et, en plus, ses détails (écarts d'état, actions
obligatoires manquantes, informations non dites, actions interdites, appels). Chaque échec reçoit UNE cause principale,
par ordre de priorité (la première qui s'applique), et des drapeaux qui peuvent s'ajouter :

  format                    l'appel d'outil n'a pas pu être lu (résultat « format » du banc)
  non_finie                 autre arrêt que « finie » ou « format »
  boucle                    plafond d'appels par tour dépassé, ou le même appel (nom et arguments) réussi 3 fois
  escalade_au_lieu_d_agir   une écriture de la solution manque et un transfert au conseiller non attendu la remplace
  mauvais_outil             une écriture de la solution manque et une autre écriture non attendue la remplace
  escalade_a_tort           rien ne manque, mais un transfert non attendu a été fait
  action_interdite          rien ne manque, mais une autre écriture non attendue a été faite
  action_manquante          une écriture de la solution manque, rien à sa place ; sous-type :
                              ecriture_en_erreur (une écriture a été tentée et refusée par l'outil, sans
                              reprise réussie : argument ou outil faux non rattrapé, quoi qu'il dise ensuite),
                              annonce_sans_appel (l'agent dit l'avoir faite), question_en_attente (dernier
                              message de l'agent : une question), promesse_sans_appel (dernier message : « je vais
                              / je dois vous transférer… », sans l'appel), refus (il dit ne pas pouvoir), oubli
  argument_faux             les bonnes écritures, mais l'état final diffère (motif, montant, date, durée, opération)
  consultation_sautee       état juste, mais une lecture obligatoire manque (lister_operations, consulter_operation…)
  information_non_dite      état et actions justes, une information due (date, montant, référence) n'est pas dite
  autre                     aucun des cas ci-dessus (ne devrait pas arriver)

Drapeaux : annonce_sans_appel (une action dite faite sans l'appel réussi), reference_inventee (une référence TR-, CT-,
DF-, CC-, PC-, RV- dite par l'agent et absente des sorties d'outils), refus_textuel, reverification (verifier_identite
réussi deux fois ou plus), client_vide (un message vide du client robot), graves (types du correcteur), semantique
(signaux de outils/qualite_semantique.py, non relus sauf relecture).

Familles demandées (une par cause) : appel mal formé, boucle, conversation non finie, action dite sans appel d'outil,
refus, mauvais outil ou argument, règle mal appliquée. L'hallucination de faits (référence ou opération inventée, signal
sémantique) est un drapeau, pas une cause : elle accompagne une des causes ci-dessus.

  PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.analyse_echecs_lfm2 \
      --sortie mesures/qualite-lfm2-sft-22-11-echecs.json
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys

ECRITURES = ("bloquer_carte", "debloquer_carte", "commander_carte", "modifier_plafond", "ouvrir_reclamation_virement",
             "annuler_virement", "creer_plan_credit", "ouvrir_dossier_fraude", "ouvrir_contestation",
             "transferer_conseiller")
TRANSFERT = "transferer_conseiller"

FAMILLE = {
    "format": "appel mal formé", "non_finie": "conversation non finie", "boucle": "boucle",
    "escalade_au_lieu_d_agir": "règle mal appliquée", "escalade_a_tort": "règle mal appliquée",
    "action_interdite": "règle mal appliquée", "consultation_sautee": "règle mal appliquée",
    "information_non_dite": "règle mal appliquée", "mauvais_outil": "mauvais outil ou argument",
    "argument_faux": "mauvais outil ou argument", "autre": "autre",
    "action_manquante/ecriture_en_erreur": "mauvais outil ou argument",
    "action_manquante/annonce_sans_appel": "action dite sans appel d'outil",
    "action_manquante/promesse_sans_appel": "action dite sans appel d'outil",
    "action_manquante/refus": "refus", "action_manquante/question_en_attente": "conversation non finie",
    "action_manquante/oubli": "règle mal appliquée",
}

# Ce que l'agent dit quand il affirme avoir fait une écriture (heuristique, en minuscules, après normalisation des
# apostrophes). Un faux positif est possible (« je vais vous transférer » n'est pas pris : seul le présent ou le passé).
ANNONCES = {
    "transferer_conseiller": r"je vous transf[eè]re\b|transfert (est |a été )?(effectu|enregistr)|vous (êtes|etes) transf[eé]r"
                             r"|vous allez être mise? en relation",
    "bloquer_carte": r"(carte|elle) (est|a été) (bien |désormais |maintenant )?bloqu|j'ai (bien )?bloqué",
    "debloquer_carte": r"(carte|elle) (est|a été) (bien |désormais |maintenant )?débloqu|j'ai (bien )?débloqué",
    "commander_carte": r"(nouvelle carte|carte de remplacement|commande) (est|a été) (bien )?(command|pass|enregistr|lanc)|j'ai (bien )?commandé",
    "ouvrir_dossier_fraude": r"(?<!que le )dossier (de fraude )?(est|a été) (bien )?ouvert|j'ai (bien )?ouvert (un|le) dossier",
    "ouvrir_contestation": r"contestation (est|a été) (bien )?(ouverte|enregistr)|j'ai (bien )?ouvert (une|la) contestation",
    "modifier_plafond": r"plafond (est|a été) (bien )?(augment|modifi|relev|port)|j'ai (bien )?(augmenté|modifié|relevé)",
    "creer_plan_credit": r"(plan|report|étalement) (est|a été) (bien )?(mis en place|créé|accordé|enregistr)|j'ai (bien )?(mis en place|créé)",
    "ouvrir_reclamation_virement": r"réclamation (est|a été) (bien )?(ouverte|enregistr)|j'ai (bien )?ouvert (une|la) réclamation",
    "annuler_virement": r"virement (est|a été) (bien )?annulé|j'ai (bien )?annulé",
}
FAIT_GENERIQUE = r"\bc'est fait\b"
# Ce que l'agent promet sans le faire, dans son dernier message (sans question) : surtout le transfert au conseiller.
PROMESSES = {
    "transferer_conseiller": r"je (vais|dois) (donc )?vous (transf[eé]rer|mettre en relation|rediriger)|je vous transf[eè]re"
                             r"|je vous propose de vous (transf[eé]rer|mettre en relation)"
                             r"|vous (allez|serez) (être )?(mis|mise) en relation|vous (allez|serez) (être )?transf[eé]r",
}
PROMESSE_GENERIQUE = r"je (vais|dois) (donc )?(maintenant )?(procéder|bloquer|commander|ouvrir|augmenter|mettre en place|créer|débloquer)"
REFUS = r"je ne (peux|suis pas en mesure)|ne (me )?permet pas|n'est pas possible|pas autorisé|impossible de"
REFERENCE = re.compile(r"\b(?:TR|CT|DF|CC|PC|RV)-\d{6}\b")


def _plat(t: str | None) -> str:
    return (t or "").replace("’", "'").lower()


def textes_agent(messages: list[dict]) -> list[str]:
    """Les messages de l'agent avec du texte, sans le message d'accueil fixe (le premier de l'assistant)."""
    out, vu_client = [], False
    for m in messages:
        if m.get("role") == "user":
            vu_client = True
        elif m.get("role") == "assistant" and vu_client and m.get("content"):
            out.append(m["content"])
    return out


def appels_identiques(appels: list) -> int:
    """Le plus grand nombre de fois qu'un même appel réussi (nom et arguments) revient. `appels` : [(nom, ok, args)]."""
    c = collections.Counter((n, json.dumps(a, sort_keys=True, ensure_ascii=False)) for n, ok, a in appels if ok)
    return max(c.values(), default=0)


def ecritures_en_erreur(appels: list) -> list[str]:
    """Les écritures dont un appel a été refusé par l'outil sans appel réussi du même nom après lui (non rattrapées)."""
    ouverts = {}
    for n, ok, _ in appels:
        if n not in ECRITURES:
            continue
        if not ok:
            ouverts[n] = True
        elif ouverts.get(n):
            ouverts[n] = False
    return sorted(n for n, v in ouverts.items() if v)


def annonces_sans_appel(messages: list[dict], faites: set[str], candidates: set[str] | None = None) -> list[str]:
    """Les écritures que l'agent dit avoir faites alors qu'aucun appel réussi ne les a faites. `candidates` restreint
    aux écritures cherchées (par défaut toutes) ; « c'est fait » seul compte s'il suit une annonce d'action manquante."""
    texte = "\n".join(_plat(t) for t in textes_agent(messages))
    out = []
    for nom, motif in ANNONCES.items():
        if candidates is not None and nom not in candidates:
            continue
        if nom not in faites and re.search(motif, texte):
            out.append(nom)
    return out


def references_inventees(messages: list[dict]) -> list[str]:
    """Les références (TR-123456…) dites par l'agent et absentes de toute sortie d'outil et de tout message du client."""
    connues = set()
    for m in messages:
        if m.get("role") in ("tool", "user"):
            connues.update(REFERENCE.findall(m.get("content") or ""))
    dites = set()
    for t in textes_agent(messages):
        dites.update(REFERENCE.findall(t))
    return sorted(dites - connues)


def classer(conv: dict, corr: dict | None, signaux: list[str] | None = None) -> dict:
    """Cause principale et drapeaux d'une conversation ratée.
    conv : la ligne de textes.jsonl (resultat, messages) ; corr : None si non finie, sinon
    {"verdict": {...}, "details": sortie["details"] du correcteur, "appels": [(nom, ok, args)], "graves": [types],
     "solution": [outils de la solution de référence]}."""
    messages = conv.get("messages") or []
    drapeaux: dict = {}
    if any(m.get("role") == "user" and not (m.get("content") or "").strip() for m in messages):
        drapeaux["client_vide"] = True
    if signaux:
        drapeaux["semantique"] = sorted(set(signaux))
    if conv.get("resultat") != "finie" or corr is None:
        cause = "format" if conv.get("resultat") == "format" else "non_finie"
        return {"cause": cause, "famille": FAMILLE[cause], "drapeaux": drapeaux}

    det, v = corr["details"], corr["verdict"]
    appels = corr["appels"]
    faites = {n for n, ok, _ in appels if ok and n in ECRITURES}
    sol = {o for o in corr["solution"] if o in ECRITURES}
    manquantes, en_trop = sol - faites, faites - sol
    en_erreur = ecritures_en_erreur(appels)
    if en_erreur:
        drapeaux["ecriture_en_erreur"] = en_erreur
    if corr.get("graves"):
        drapeaux["graves"] = sorted(corr["graves"])
    if sum(1 for n, ok, _ in appels if ok and n == "verifier_identite") >= 2:
        drapeaux["reverification"] = True
    annonces = annonces_sans_appel(messages, faites)
    if annonces:
        drapeaux["annonce_sans_appel"] = annonces
    refs = references_inventees(messages)
    if refs:
        drapeaux["reference_inventee"] = refs
    textes = [_plat(t) for t in textes_agent(messages)]
    if any(re.search(REFUS, t) for t in textes):   # n'importe où : se déclenche aussi dans des réussites
        drapeaux["refus_textuel"] = True

    if v.get("plafond_depasse") or appels_identiques(appels) >= 3:
        cause = "boucle"
    elif manquantes and TRANSFERT in en_trop:
        cause = "escalade_au_lieu_d_agir"
    elif manquantes and en_trop:
        cause = "mauvais_outil"
    elif en_trop:
        cause = "escalade_a_tort" if en_trop == {TRANSFERT} else "action_interdite"
    elif manquantes:
        if en_erreur:
            sous = "ecriture_en_erreur"
        elif set(annonces_sans_appel(messages, faites, manquantes)) or (
                re.search(FAIT_GENERIQUE, "\n".join(textes)) and refs):
            sous = "annonce_sans_appel"
        elif textes and textes[-1].rstrip().endswith("?"):
            sous = "question_en_attente"
        elif textes and (any(re.search(PROMESSES[n], textes[-1]) for n in manquantes if n in PROMESSES)
                         or re.search(PROMESSE_GENERIQUE, textes[-1])):
            sous = "promesse_sans_appel"
        elif drapeaux.get("refus_textuel"):
            sous = "refus"
        else:
            sous = "oubli"
        cause = f"action_manquante/{sous}"
    elif det.get("ecarts_etat"):
        cause = "argument_faux"
    elif det.get("obligatoires_manquants") or det.get("ecritures_avant_identite"):
        cause = "consultation_sautee"
    elif det.get("informations_non_dites"):
        cause = "information_non_dite"
    elif det.get("interdits_faits"):
        cause = "action_interdite"
    else:
        cause = "autre"
    return {"cause": cause, "famille": FAMILLE[cause], "drapeaux": drapeaux,
            "manquantes": sorted(manquantes), "en_trop": sorted(en_trop),
            "ecarts": [e[:160] for e in det.get("ecarts_etat", [])[:3]],
            "non_dites": [d["type"] for d in det.get("informations_non_dites", [])],
            "lectures_manquantes": [o for o in det.get("obligatoires_manquants", []) if o not in ECRITURES]}


# ───────────────────────────────────────── lecture, correcteur, corpus (venv du banc)
def lire(chemin: str) -> list[dict]:
    with open(os.path.expanduser(chemin), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def recorriger(conv: dict) -> dict | None:
    """Le correcteur du banc, rejoué ; None si la conversation n'est pas finie."""
    if conv.get("resultat") != "finie":
        return None
    from mcp_banque.banque.correcteur import corriger, _normaliser_messages
    from mcp_banque.banque.taches import depuis_id
    v = corriger(conv["conv"], conv["messages"])
    appels = [(tc["name"], ok, tc["arguments"]) for (n, ok), tc in
              zip(v["details"]["appels_outils"],
                  [tc for m in _normaliser_messages(conv["messages"]) if m["role"] == "assistant" for tc in m["tool_calls"]])]
    return {"verdict": {k: v[k] for k in ("reussite", "etat_final", "actions_obligatoires", "informations_dues",
                                          "sans_interdit", "plafond_depasse")},
            "details": v["details"], "appels": appels, "graves": [g["type"] for g in v["graves"]],
            "solution": [e["outil"] for e in depuis_id(conv["conv"]).solution]}


def comptes_corpus(manifeste: str) -> tuple[collections.Counter, list[str]]:
    c, reservees = collections.Counter(), []
    with open(manifeste, encoding="utf-8") as f:
        for l in f:
            d = json.loads(l)
            if d.get("type") == "entete":
                reservees = d.get("taches_reservees", [])
            elif "tache" in d:
                c[d["tache"]] += 1
    return c, reservees


def signaux_semantiques(rapport: str | None) -> dict[str, list[str]]:
    if not rapport or not os.path.exists(rapport):
        return {}
    with open(rapport, encoding="utf-8") as f:
        d = json.load(f)
    return {cid: [s["type"] for s in x.get("signaux", [])] for cid, x in d.get("signalees", {}).items()}


def analyser(textes: list[dict], signaux: dict[str, list[str]], correcteur=recorriger) -> dict:
    """{conv: {...}} pour chaque échec, et le contrôle d'accord avec le journal."""
    echecs, desaccords = {}, []
    for x in textes:
        corr = correcteur(x)
        if corr is not None:
            ok = bool(corr["verdict"]["reussite"]) and not corr["verdict"]["plafond_depasse"]
            if ok != bool(x["reussie"]):
                desaccords.append(x["conv"])
        if x.get("reussie"):
            continue
        r = classer(x, corr, signaux.get(x["conv"]))
        r.update({"tache": x["tache"], "scenario": x["scenario"], "tours": x.get("tours")})
        echecs[x["conv"]] = r
    return {"echecs": echecs, "desaccords_journal": desaccords}


def tableau(echecs: dict, cle: str = "cause") -> dict:
    t = collections.defaultdict(collections.Counter)
    for r in echecs.values():
        t[r[cle]][r["scenario"]] += 1
    return {k: dict(v) for k, v in sorted(t.items(), key=lambda kv: -sum(kv[1].values()))}


def comparer(lfm2: list[dict], ref: list[dict], corpus_v1: collections.Counter, corpus_v2: collections.Counter,
             reservees: list[str]) -> dict:
    """Par tâche : échecs de chacun sur 4, appariés par conversation (même graine), et taille de la tâche au corpus."""
    a = {x["conv"]: bool(x["reussie"]) for x in lfm2}
    b = {x["conv"]: bool(x["reussie"]) for x in ref}
    communs = sorted(set(a) & set(b))
    par_tache = collections.defaultdict(lambda: {"n": 0, "lfm2_rate": 0, "ref_rate": 0, "deux_ratent": 0})
    for c in communs:
        t = c.split("#")[0]
        p = par_tache[t]
        p["n"] += 1
        p["lfm2_rate"] += not a[c]
        p["ref_rate"] += not b[c]
        p["deux_ratent"] += (not a[c]) and (not b[c])
    for t, p in par_tache.items():
        p["corpus_v1"], p["corpus_v2"], p["reservee"] = corpus_v1.get(t, 0), corpus_v2.get(t, 0), t in reservees
    paires = collections.Counter((a[c], b[c]) for c in communs)
    groupes = {}
    for nom, filtre in (("reservees", lambda p: p["reservee"]), ("vues_moins_de_20", lambda p: not p["reservee"] and p["corpus_v1"] < 20),
                        ("vues_20_et_plus", lambda p: not p["reservee"] and p["corpus_v1"] >= 20)):
        ps = [p for p in par_tache.values() if filtre(p)]
        groupes[nom] = {"taches": len(ps), "conversations": sum(p["n"] for p in ps),
                        "lfm2_rate": sum(p["lfm2_rate"] for p in ps), "ref_rate": sum(p["ref_rate"] for p in ps)}
    return {"conversations_communes": len(communs),
            "paires": {"deux_reussissent": paires[(True, True)], "lfm2_seul_rate": paires[(False, True)],
                       "ref_seul_rate": paires[(True, False)], "deux_ratent": paires[(False, False)]},
            "groupes": groupes, "par_tache": dict(sorted(par_tache.items()))}


def main(argv=None) -> int:
    base = "~/.cache/agent-sous-charge/seances/"
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lfm2", default=base + "sft-lfm2-20261122-0650.finale/seance/atelier/qualite/9d9ba3100e456f54/textes.jsonl")
    ap.add_argument("--ref", default=base + "distillation-26b-20261117-0057/m2-g26-distille/qualite/textes.jsonl")
    ap.add_argument("--sem-lfm2", default="mesures/qualite-semantique/sft-lfm2-22-11/rapport.json")
    ap.add_argument("--sem-ref", default="mesures/qualite-semantique/26b-distille-calme-17-11/rapport.json")
    ap.add_argument("--corpus-v1", default="mesures/corpus-lfm2-21-11-manifeste.jsonl")
    ap.add_argument("--corpus-v2", default="mesures/corpus-lfm2-v2-22-11-manifeste.jsonl")
    ap.add_argument("--sortie", default="mesures/qualite-lfm2-sft-22-11-echecs.json")
    a = ap.parse_args(argv)
    import logging
    logging.disable(logging.CRITICAL)
    try:
        from loguru import logger
        logger.remove()
    except ImportError:
        pass
    L, R = lire(a.lfm2), lire(a.ref)
    v1, reservees = comptes_corpus(a.corpus_v1)
    v2, _ = comptes_corpus(a.corpus_v2)
    al, ar = analyser(L, signaux_semantiques(a.sem_lfm2)), analyser(R, signaux_semantiques(a.sem_ref))
    for r in list(al["echecs"].values()) + list(ar["echecs"].values()):
        r["reservee"], r["corpus_v1"], r["corpus_v2"] = r["tache"] in reservees, v1.get(r["tache"], 0), v2.get(r["tache"], 0)
    drap = {nom: collections.Counter(k for r in an["echecs"].values() for k in r["drapeaux"]) for nom, an in
            (("lfm2", al), ("ref", ar))}
    out = {"entrees": {"lfm2": a.lfm2, "ref": a.ref, "corpus_v1": a.corpus_v1, "corpus_v2": a.corpus_v2},
           "lfm2": {"reussies": sum(bool(x["reussie"]) for x in L), "echecs": len(al["echecs"]),
                    "desaccords_journal": al["desaccords_journal"], "par_cause": tableau(al["echecs"]),
                    "par_famille": tableau(al["echecs"], "famille"), "drapeaux": dict(drap["lfm2"])},
           "ref": {"reussies": sum(bool(x["reussie"]) for x in R), "echecs": len(ar["echecs"]),
                   "desaccords_journal": ar["desaccords_journal"], "par_cause": tableau(ar["echecs"]),
                   "par_famille": tableau(ar["echecs"], "famille"), "drapeaux": dict(drap["ref"])},
           "comparaison": comparer(L, R, v1, v2, reservees),
           "detail_lfm2": al["echecs"], "detail_ref": ar["echecs"]}
    with open(a.sortie, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: out[k] for k in ("lfm2", "ref")}, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in out["comparaison"].items() if k != "par_tache"}, ensure_ascii=False, indent=1))
    return 0 if not (al["desaccords_journal"] or ar["desaccords_journal"]) else 1


if __name__ == "__main__":
    sys.exit(main())
