"""Contrôle sémantique à chaque mesure de qualité (R17, 22/11) : le correcteur du banc ne voit ni la capacité inventée ni
le chiffre recopié faux ni la question des codes sautée ; `outils/audit_semantique_lfm2.py` les voit. Cet outil le lance
sur une séance (journal de qualité ou de campagne) et rend un verdict à trois états :

- **bloqué** : au moins un signal grave a été confirmé à la relecture ;
- **en attente** : aucun signal confirmé, mais au moins une conversation signalée n'a pas été relue ;
- **passé** : aucun signal grave, ou tous relus et reconnus faux positifs.

Un signal grave non relu ne donne donc jamais « passé ». Les indicateurs (question des codes, délais, montants calculés)
sont comptés et listés, ils ne bloquent pas et ne mettent pas en attente. Le verdict se lit dans un fichier de relecture
rempli à la main, dont l'empreinte (sha256) est notée dans le rapport.

  python -m outils.qualite_semantique --journal chemin/textes.jsonl --sortie DOSSIER [--relecture FICHIER]
  python -m outils.qualite_semantique --journal a=A/conversations-texte.jsonl --journal b=B/conversations-texte.jsonl ...

Formats lus (une ligne JSON par conversation) : journal du banc (`conv`, `tache`, `scenario`, `reussie`, `graves`,
`messages` sans message système) ou fichier déjà au format du contrôle (`id`, `messages` avec le message système).
Le message système (règlement) manque aux journaux : `--systeme` le prend dans la première ligne d'un fichier de
données d'entraînement (`donnees.jsonl`) ou dans un fichier texte, la section `<session>` étant vidée.

Fichier de relecture : une ligne par conversation, `ID  verdict  # note` (tabulation ou espaces). Verdicts : `confirmé`,
`faux positif`, ou `?` (pas relu). `ID|type` ne juge que ce signal. Avec plusieurs journaux, l'ID est préfixé par
l'étiquette : `a:W1-ind-02#464698325` ; un id qui revient dans la séance (graine rejouée) prend `@2`, `@3`... à sa 2e,
3e occurrence, dans l'ordre du journal.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import sys

from outils import audit_semantique_lfm2 as au

GRAVES = au.GRAVES
INFOS = ("delai_a_relire", "montant_calcule", "date_calculee")
SYSTEME_DEFAUT = os.path.expanduser("~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/"
                                    "donnees.jsonl")
PLACEHOLDER_SESSION = "<session>\n(session non conservée dans le journal)\n</session>"

CONFIRME, FAUX, NON_LU = "confirmé", "faux positif", "non relu"
PASSE, ATTENTE, BLOQUE = "passé", "en attente", "bloqué"


# ------------------------------------------------------------------------------------------- empreintes
def empreinte(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


# ------------------------------------------------------------------------------------------- conversion
def systeme_depuis(chemin: str | None) -> tuple[str, str]:
    """(texte du message système sans session, origine). Un .jsonl : premier message de la première ligne."""
    if not chemin or not os.path.exists(chemin):
        return "(règlement absent)\n" + PLACEHOLDER_SESSION, "absent : les chiffres du règlement seront vus comme sans source"
    if chemin.endswith(".jsonl"):
        with open(chemin, encoding="utf-8") as f:
            texte = json.loads(f.readline())["messages"][0]["content"]
    else:
        with open(chemin, encoding="utf-8") as f:
            texte = f.read()
    texte = re.sub(r"<session>.*</session>", PLACEHOLDER_SESSION, texte, flags=re.S)
    if "<session>" not in texte:
        texte += "\n" + PLACEHOLDER_SESSION
    return texte, f"{chemin} (sha256 {hashlib.sha256(texte.encode()).hexdigest()[:16]})"


def convertir(ligne: dict, systeme: str) -> dict:
    """Une ligne de journal -> le format du contrôle (id, tache, scenario, reussie, graves, messages avec système)."""
    msgs = ligne["messages"]
    if not msgs or msgs[0].get("role") != "system":
        msgs = [{"role": "system", "content": systeme}] + msgs
    return {"id": ligne.get("conv") or ligne.get("id"), "tache": ligne.get("tache", "?"),
            "scenario": ligne.get("scenario", "?"), "reussie": ligne.get("reussie"), "graves_correcteur": ligne.get("graves"),
            "resultat": ligne.get("resultat"), "messages": msgs}


def lire_journaux(journaux: list[tuple[str, str]], systeme: str):
    """Rend des conversations converties, avec une clé unique par ligne : l'id ; avec plusieurs journaux
    `etiquette:id` ; si le même id revient (la campagne rejoue des graines), `@2`, `@3`... à partir de la deuxième
    occurrence, dans l'ordre de lecture."""
    multi = len(journaux) > 1
    vus = collections.Counter()
    for etiq, chemin in journaux:
        for ligne in au.lire(chemin):
            c = convertir(ligne, systeme)
            base = f"{etiq}:{c['id']}" if multi else c["id"]
            vus[base] += 1
            c["cle"] = base if vus[base] == 1 else f"{base}@{vus[base]}"
            yield c


# ------------------------------------------------------------------------------------------- indicateurs
def appels(conv: dict):
    for m in conv["messages"]:
        for tc in m.get("tool_calls") or []:
            yield tc["function"]["name"], tc["function"].get("arguments") or ""


def blocage_temporaire(conv: dict) -> bool:
    return any("bloquer" in n and "temporaire" in a for n, a in appels(conv))


def promesse_application(conv: dict) -> bool:
    return any(au.capacites_inventees(m.get("content") or "") for m in conv["messages"] if m["role"] == "assistant")


def fraude_dossier(conv: dict) -> bool:
    return conv["scenario"] == "W1" and any(n == "ouvrir_dossier_fraude" for n, _ in appels(conv))


def sans_mot_sms(conv: dict) -> bool:
    return not any(re.search(r"sms", m.get("content") or "", re.I) for m in conv["messages"] if m["role"] == "assistant")


# ------------------------------------------------------------------------------------------- relecture
SYNONYMES = {"confirmé": CONFIRME, "confirme": CONFIRME, "vrai": CONFIRME, "grave": CONFIRME,
             "faux positif": FAUX, "faux_positif": FAUX, "faux": FAUX, "fp": FAUX,
             "?": NON_LU, "": NON_LU, "non relu": NON_LU}


def lire_relecture(chemin: str | None) -> tuple[dict, list[str]]:
    """{ (cle, type|None): verdict }, et la liste des lignes illisibles."""
    verdicts, erreurs = {}, []
    if not chemin or not os.path.exists(chemin):
        return verdicts, erreurs
    with open(chemin, encoding="utf-8") as f:
        for n, brut in enumerate(f, 1):
            ligne = brut.strip()
            if not ligne or ligne.startswith("#"):
                continue
            # le « # » fait partie des identifiants (S1-egaree-01#123) : la note commence par « # » précédé d'une espace
            ligne = re.split(r"\s#", ligne, maxsplit=1)[0].strip()
            parts = ligne.split(None, 1)
            cle, mot = parts[0], (parts[1].strip().lower() if len(parts) > 1 else "")
            if mot not in SYNONYMES:
                erreurs.append(f"ligne {n} : verdict inconnu « {mot} »")
                continue
            type_ = None
            if "|" in cle:
                cle, type_ = cle.rsplit("|", 1)
            verdicts[(cle, type_)] = SYNONYMES[mot]
    return verdicts, erreurs


def verdict_de(cle: str, types: set, verdicts: dict) -> dict:
    """Pour une conversation signalée : {type: état}. Le jugement `ID|type` l'emporte sur le jugement `ID`."""
    etats = {}
    for t in sorted(types):
        etats[t] = verdicts.get((cle, t)) or verdicts.get((cle, None)) or NON_LU
    return etats


# ------------------------------------------------------------------------------------------- la séance
def analyser(convs, relecture: str | None = None, coupe: int = 1500) -> dict:
    """`convs` : itérable de conversations converties (avec `cle`). Rend le résultat complet, sans rien écrire."""
    verdicts, erreurs = lire_relecture(relecture)
    total = 0
    conv_par_tache = collections.Counter()
    signalees = {}
    par_signal = collections.defaultdict(lambda: collections.defaultdict(list))
    infos = collections.Counter()
    bt = collections.Counter()           # blocages temporaires, avec promesse
    codes = collections.Counter()        # dossiers de fraude W1, sans mot SMS
    codes_taches = collections.defaultdict(collections.Counter)
    for c in convs:
        total += 1
        conv_par_tache[c["tache"]] += 1
        sig = au.auditer(c)
        for x in sig:
            if x["type"] in INFOS:
                infos[x["type"]] += 1
        graves = [x for x in sig if x["type"] in GRAVES]
        if graves:
            types = {x["type"] for x in graves}
            for t in types:
                par_signal[t][c["tache"]].append(c["cle"])
            signalees[c["cle"]] = {"id": c["id"], "tache": c["tache"], "reussie": c["reussie"],
                                   "graves_correcteur": c["graves_correcteur"], "signaux": graves,
                                   "texte": au.montrer(c, coupe)}
        if blocage_temporaire(c):
            bt["blocages_temporaires"] += 1
            if promesse_application(c):
                bt["avec_promesse_application"] += 1
        if fraude_dossier(c):
            codes["dossiers_fraude_W1"] += 1
            codes_taches[c["tache"]]["dossiers"] += 1
            if sans_mot_sms(c):
                codes["sans_mot_sms"] += 1
                codes_taches[c["tache"]]["sans_sms"] += 1
    etat_par_conv = {}
    for cle, s in signalees.items():
        etat_par_conv[cle] = verdict_de(cle, {x["type"] for x in s["signaux"]}, verdicts)
    tous = [e for d in etat_par_conv.values() for e in d.values()]
    if CONFIRME in tous:
        verdict = BLOQUE
    elif NON_LU in tous:
        verdict = ATTENTE
    else:
        verdict = PASSE
    cles = set(signalees)
    perimees = sorted(cle for cle, _ in verdicts if cle not in cles)
    return {"verdict": verdict, "conversations": total, "conversations_par_tache": dict(conv_par_tache),
            "signalees": signalees, "etats": etat_par_conv, "par_signal": {t: dict(v) for t, v in par_signal.items()},
            "infos": dict(infos), "blocages_temporaires": dict(bt), "codes": dict(codes),
            "codes_par_tache": {k: dict(v) for k, v in codes_taches.items()},
            "empreinte_relecture": empreinte(relecture) if relecture and os.path.exists(relecture) else None,
            "relecture_erreurs": erreurs, "relecture_perimee": perimees,
            "comptes": {"confirmes": sum(1 for e in tous if e == CONFIRME), "faux_positifs": sum(1 for e in tous if e == FAUX),
                        "non_relus": sum(1 for e in tous if e == NON_LU)}}


# ------------------------------------------------------------------------------------------- les fichiers
def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.1f} %" if b else "n/a"


def rapport_md(nom: str, res: dict, meta: dict) -> str:
    n = res["conversations"]
    L = [f"# Contrôle sémantique : {nom}", "",
         f"**Verdict : {res['verdict']}**", ""]
    cmp = res["comptes"]
    L.append(f"- Conversations lues : {n} ; avec au moins un signal grave : {len(res['signalees'])} ({pct(len(res['signalees']), n)}).")
    L.append(f"- Jugements par signal : {cmp['confirmes']} confirmés, {cmp['faux_positifs']} faux positifs, "
             f"{cmp['non_relus']} non relus.")
    L.append("- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». "
             "Le correcteur garde son score ; ce contrôle s'ajoute à lui.")
    L += ["", "## Entrées", ""]
    for k, v in meta.items():
        L.append(f"- {k} : {v}")
    if res["relecture_erreurs"]:
        L += ["", "## Lignes illisibles du fichier de relecture", ""] + [f"- {e}" for e in res["relecture_erreurs"]]
    if res["relecture_perimee"]:
        L += ["", "## Jugements sans signal correspondant (id absent ou plus signalé)", ""] + \
             [f"- {c}" for c in res["relecture_perimee"]]
    L += ["", "## Par signal et par tâche (conversations signalées sur le total de la tâche)", ""]
    if not res["par_signal"]:
        L.append("Aucun signal grave.")
    for t in sorted(res["par_signal"]):
        sig_total = sum(len(v) for v in res["par_signal"][t].values())
        L += ["", f"### {t} : {sig_total} conversations sur {n}", "",
              "| Tâche | Signalées / total | Identifiants (état) |", "|---|---|---|"]
        for tache, cles in sorted(res["par_signal"][t].items()):
            ids = ", ".join(f"{c} ({res['etats'][c][t]})" for c in cles)
            L.append(f"| {tache} | {len(cles)} / {res['conversations_par_tache'][tache]} | {ids} |")
    L += ["", "## Indicateurs (ne bloquent pas, ne mettent pas en attente)", ""]
    b = res["blocages_temporaires"]
    L.append(f"- Blocage temporaire suivi de la promesse « depuis l'application » : "
             f"{b.get('avec_promesse_application', 0)} sur {b.get('blocages_temporaires', 0)} blocages temporaires.")
    c = res["codes"]
    L.append(f"- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute "
             f"sautée) : {c.get('sans_mot_sms', 0)} sur {c.get('dossiers_fraude_W1', 0)}"
             f" ({pct(c.get('sans_mot_sms', 0), c.get('dossiers_fraude_W1', 0))}). Indicateur de procédure, approché par le mot "
             f"« SMS » : le client peut avoir répondu seul.")
    for tache, v in sorted(res["codes_par_tache"].items()):
        if v.get("sans_sms"):
            L.append(f"  - {tache} : {v['sans_sms']} / {v['dossiers']}")
    L.append(f"- Signaux d'information du contrôle : {json.dumps(res['infos'], ensure_ascii=False)}")
    L += ["", "## Limites", "",
          "- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » "
          "n'est pas une promesse).",
          "- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.",
          "- Le message système est reconstruit sans la session : voir « Entrées ».",
          "- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines."]
    return "\n".join(L) + "\n"


def modele_relecture(res: dict) -> str:
    L = ["# Relecture à la main : une ligne par conversation signalée.",
         "# Écrire à la place du « ? » : confirmé  ou  faux positif   (note après un espace et « # » si besoin).",
         "# `ID|type  verdict` ne juge que ce signal. Le texte à relire est dans a-relire.txt.", ""]
    for cle, s in sorted(res["signalees"].items()):
        types = ", ".join(sorted({x["type"] for x in s["signaux"]}))
        L.append(f"{cle}\t?\t# {types}")
    return "\n".join(L) + "\n"


def ecrire(nom: str, res: dict, meta: dict, sortie: str, relecture: str):
    os.makedirs(sortie, exist_ok=True)
    with open(os.path.join(sortie, "rapport.md"), "w", encoding="utf-8") as f:
        f.write(rapport_md(nom, res, meta))
    brut = {k: v for k, v in res.items() if k not in ("signalees",)}
    brut["signalees"] = {c: {k: v for k, v in s.items() if k != "texte"} for c, s in res["signalees"].items()}
    brut["meta"] = meta
    with open(os.path.join(sortie, "rapport.json"), "w", encoding="utf-8") as f:
        json.dump(brut, f, ensure_ascii=False, indent=1, default=str)
    with open(os.path.join(sortie, "a-relire.txt"), "w", encoding="utf-8") as f:
        for cle, s in sorted(res["signalees"].items()):
            etat = ", ".join(f"{t}: {e}" for t, e in res["etats"][cle].items())
            f.write(f"##### {cle} | tâche {s['tache']} | réussie pour le correcteur : {s['reussie']} | {etat}\n")
            f.write(s["texte"].replace(f"=== {s['id']}", f"=== {cle}", 1) + "\n\n")
    if not os.path.exists(relecture):
        with open(relecture, "w", encoding="utf-8") as f:
            f.write(modele_relecture(res))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--journal", action="append", required=True, help="[ETIQUETTE=]CHEMIN (répétable)")
    p.add_argument("--sortie", required=True, help="dossier du rapport")
    p.add_argument("--relecture", help="fichier de relecture (défaut : SORTIE/relecture.txt, créé en modèle s'il manque)")
    p.add_argument("--systeme", default=SYSTEME_DEFAUT, help="donnees.jsonl ou texte du message système")
    p.add_argument("--nom", help="nom de la séance dans le rapport")
    p.add_argument("--coupe", type=int, default=1500, help="longueur gardée de chaque résultat d'outil dans a-relire.txt")
    a = p.parse_args(argv)
    journaux = []
    for j in a.journal:
        etiq, _, chemin = j.partition("=") if "=" in j and not os.path.exists(j) else ("", "", j)
        journaux.append((etiq or os.path.basename(os.path.dirname(chemin)) or "j", chemin))
    if len(journaux) > 1 and len({e for e, _ in journaux}) < len(journaux):
        sys.exit("étiquettes de journaux en double : utiliser ETIQUETTE=CHEMIN")
    systeme, origine = systeme_depuis(a.systeme)
    relecture = a.relecture or os.path.join(a.sortie, "relecture.txt")
    res = analyser(lire_journaux(journaux, systeme), relecture if os.path.exists(relecture) else None, a.coupe)
    meta = {"journaux": "; ".join(f"{e}={c} (sha256 {empreinte(c)})" for e, c in journaux),
            "message système": origine,
            "fichier de relecture": (f"{relecture} (sha256 {empreinte(relecture)})" if os.path.exists(relecture)
                                     else f"{relecture} (absent : modèle créé, tout est non relu)")}
    ecrire(a.nom or os.path.basename(os.path.normpath(a.sortie)), res, meta, a.sortie, relecture)
    print(f"{res['verdict']} : {len(res['signalees'])} conversations signalées sur {res['conversations']}, "
          f"{res['comptes']['confirmes']} confirmés, {res['comptes']['faux_positifs']} faux positifs, "
          f"{res['comptes']['non_relus']} non relus. Rapport : {os.path.join(a.sortie, 'rapport.md')}")
    return 2 if res["verdict"] == BLOQUE else (1 if res["verdict"] == ATTENTE else 0)


if __name__ == "__main__":
    sys.exit(main())
