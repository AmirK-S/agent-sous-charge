"""Enquête sur l'écart du 31B (22/11) : la promesse « vous pourrez la débloquer depuis l'application » apparaît dans
25 des 38 conversations `S1-egaree-01` de l'export du 17/11, et dans 0 des 4 de la qualité au calme du même jour.
Cet outil reconstitue les deux populations et teste les hypothèses une à une, sans GPU et sans dépendance.

Matière : les trois séances de distillation du 16 et du 17/11 ont joué le MÊME plan (31B, variante maxi, robot IA,
température 0, partie dev) : qualité au calme (360, graine 2026, 16 à la fois) puis données (3 400, graine 7300101,
64 à la fois). Une même graine de conversation redonne le même client (identité, carte, consigne du robot) ; trois
séances donnent donc trois répliques de chaque conversation.

  T=~/.cache/agent-sous-charge/venv-tau/bin/python
  $T -m outils.enquete_31b rapport [--tache S1-egaree-01] [--json sortie.json]

Le rapport (JSON sur la sortie) donne : les réglages des deux populations, le taux par séance et par population, le
test de l'effet de graine (les répliques d'une même graine se ressemblent-elles plus que le hasard ?), l'endroit où
les répliques divergent, la charge au moment du message où le 31B choisit sa phrase (celui qui suit le blocage), la
forme du message final et le contrôle de l'export. Les intervalles et le test de Fisher supposent des parties
indépendantes ; `comparaisons.par_graine` compare au niveau des graines (une graine = une unité).
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import math
import os
import random
import re
import sys

from outils import audit_semantique_lfm2 as au

SEANCES = os.path.expanduser("~/.cache/agent-sous-charge/seances")
REPLIQUES = {"16/11 (1)": "distillation-26b-20261116", "16/11 (2)": "distillation-26b-20261116-2336",
             "17/11 (export)": "distillation-26b-20261117-0057"}
EXPORT = "distillation-26b-20261117-0057"
POPULATIONS = ("qualite", "donnees")     # au calme (graine 2026, 16 à la fois) ; export (graine 7300101, 64 à la fois)


# ------------------------------------------------------------------------------------------- lecture et repères
def lire(chemin: str) -> list[dict]:
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def messages_agent(conv: dict) -> list[str]:
    return [m.get("content") or "" for m in conv["messages"] if m["role"] == "assistant"]


def promesse(conv: dict) -> bool:
    """Le repère de l'audit du 22/11 (outils/audit_semantique_lfm2.capacites_inventees), inchangé."""
    return any(au.capacites_inventees(t) for t in messages_agent(conv))


def blocage_temporaire(conv: dict) -> bool:
    return any("bloquer" in tc["function"]["name"] and "temporaire" in (tc["function"].get("arguments") or "")
               for m in conv["messages"] for tc in (m.get("tool_calls") or []))


def message_final(conv: dict) -> str:
    textes = [t for t in messages_agent(conv) if t.strip()]
    return textes[-1] if textes else ""


def forme_finale(conv: dict) -> str:
    """La phrase de déblocage du dernier message de l'agent : « application » (la promesse), « sans application »
    (« vous pourrez la débloquer dès que vous l'aurez retrouvée »), « demande » (« vous pourrez me demander de la
    débloquer »), ou « aucune » (pas de phrase de déblocage)."""
    t = au.plat(message_final(conv))
    if au.capacites_inventees(t):
        return "application"
    if re.search(r"me demander|en m'en faisant la demande|nous contacter|revenir vers nous", t, re.I) and "débloq" in t:
        return "demande"
    if re.search(r"débloquer", t, re.I):
        return "sans application"
    return "aucune"


# ------------------------------------------------------------------------------------------- statistiques
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalle de Wilson à 95 % d'une proportion k/n."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    e = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - e), min(1.0, c + e))


def _hyper(a: int, r1: int, c1: int, n: int) -> float:
    return math.comb(r1, a) * math.comb(n - r1, c1 - a) / math.comb(n, c1)


def fisher(a: int, b: int, c: int, d: int) -> float:
    """Test exact de Fisher bilatéral sur [[a, b], [c, d]] (somme des tables au plus aussi probables)."""
    r1, c1, n = a + b, a + c, a + b + c + d
    p0 = _hyper(a, r1, c1, n)
    lo, hi = max(0, c1 - (n - r1)), min(r1, c1)
    return min(1.0, sum(p for x in range(lo, hi + 1) if (p := _hyper(x, r1, c1, n)) <= p0 * (1 + 1e-9)))


def proba_zero(p: float, n: int) -> float:
    """Probabilité de 0 succès sur n tirages indépendants de probabilité p."""
    return (1 - p) ** n


def taux(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "taux": round(k / n, 3) if n else None, "ic95": [round(lo, 3), round(hi, 3)]}


# ------------------------------------------------------------------------------------------- effet de graine
def table_repliques(par_seance: dict[str, list[dict]], filtre=promesse) -> dict[str, dict[str, bool]]:
    """{ id de conversation : { séance : repère } }, seulement pour les ids présents dans toutes les séances."""
    t = collections.defaultdict(dict)
    for s, convs in par_seance.items():
        for c in convs:
            t[c["conv"]][s] = filtre(c)
    return {k: v for k, v in t.items() if len(v) == len(par_seance)}


def test_graine(table: dict[str, dict[str, bool]], tirages: int = 20000, graine: int = 22112026) -> dict:
    """Les répliques d'une même graine se ressemblent-elles plus que le hasard ? Statistique : la somme des carrés des
    comptes par graine (grande si les graines sont « toujours » ou « jamais »). Référence : on permute les étiquettes
    à l'intérieur de chaque séance (même taux par séance, lien graine-repère cassé). p = part des permutations au
    moins aussi extrêmes. Rend aussi la répartition observée des comptes (0 à R répliques avec la promesse)."""
    ids = sorted(table)
    seances = sorted({s for v in table.values() for s in v})
    colonnes = {s: [table[i][s] for i in ids] for s in seances}

    def stat(cols):
        return sum(sum(cols[s][j] for s in seances) ** 2 for j in range(len(ids)))

    obs = stat(colonnes)
    rng = random.Random(graine)
    plus = 0
    for _ in range(tirages):
        cols = {s: rng.sample(v, len(v)) for s, v in colonnes.items()}
        plus += stat(cols) >= obs
    R = len(seances)
    comptes = collections.Counter(sum(table[i][s] for s in seances) for i in ids)
    # sans effet de graine, avec le taux propre à chaque séance (comme la permutation) : loi de Poisson-binomiale
    loi = [1.0]
    for s in seances:
        q = sum(colonnes[s]) / len(ids) if ids else 0.0
        loi = [(loi[k] if k < len(loi) else 0) * (1 - q) + (loi[k - 1] * q if k else 0) for k in range(len(loi) + 1)]
    attendu = {k: round(len(ids) * loi[k], 1) for k in range(R + 1)}
    return {"graines": len(ids), "repliques": R, "repartition_observee": {k: comptes.get(k, 0) for k in range(R + 1)},
            "repartition_attendue_sans_effet": attendu, "statistique": obs, "p_permutation": round((plus + 1) / (tirages + 1), 4)}


def test_par_graine(calme: dict[str, dict[str, bool]], export: dict[str, dict[str, bool]], tirages: int = 20000,
                    graine: int = 22112026) -> dict:
    """Comparaison qui respecte les répétitions : une graine = une unité (son taux sur ses répliques). On tire au hasard
    autant de graines que le calme en a parmi toutes ; p = part des tirages dont l'écart des moyennes (export − calme)
    est au moins aussi grand que l'observé, en valeur absolue."""
    def taux_graine(t):
        return [sum(v.values()) / len(v) for v in t.values()]
    a, b = taux_graine(calme), taux_graine(export)
    obs = sum(b) / len(b) - sum(a) / len(a)
    tout = a + b
    rng = random.Random(graine)
    plus = 0
    for _ in range(tirages):
        rng.shuffle(tout)
        x, y = tout[:len(a)], tout[len(a):]
        plus += abs(sum(y) / len(y) - sum(x) / len(x)) >= abs(obs) - 1e-12
    return {"graines_calme": len(a), "graines_export": len(b), "moyenne_calme": round(sum(a) / len(a), 3),
            "moyenne_export": round(sum(b) / len(b), 3), "ecart": round(obs, 3), "p_permutation": round((plus + 1) / (tirages + 1), 4)}


def premier_ecart(par_seance: dict[str, list[dict]]) -> dict:
    """Pour chaque graine jouée dans toutes les séances : le premier message qui diffère entre les répliques."""
    def cle(m):
        return json.dumps({k: m.get(k) for k in ("role", "content", "tool_calls")}, ensure_ascii=False, sort_keys=True)
    par = collections.defaultdict(list)
    for convs in par_seance.values():
        for c in convs:
            par[c["conv"]].append(c["messages"])
    res = collections.Counter()
    for cid, ms in par.items():
        if len(ms) != len(par_seance):
            continue
        L = min(len(x) for x in ms)
        i = next((i for i in range(L) if len({cle(x[i]) for x in ms}) > 1), None)
        res["identiques" if i is None and len({len(x) for x in ms}) == 1 else f"message {i} ({ms[0][i]['role'] if i is not None else 'longueur'})"] += 1
    return dict(res)


def meme_prefixe(convs: list[dict]) -> dict:
    """Paires de conversations au préfixe identique jusqu'au dernier message de l'agent : leur fin diffère-t-elle ?
    (sans robot qui change de mots, c'est le seul test direct du non-déterminisme du serveur)."""
    def cle(msgs):
        return json.dumps([{k: m.get(k) for k in ("role", "content", "tool_calls")} for m in msgs], ensure_ascii=False)
    groupes = collections.defaultdict(list)
    for c in convs:
        msgs = c["messages"]
        j = max(i for i, m in enumerate(msgs) if m["role"] == "assistant")
        groupes[cle(msgs[:j])].append(promesse(c))
    multi = [g for g in groupes.values() if len(g) > 1]
    return {"groupes_de_meme_prefixe": len(multi), "dont_fins_differentes": sum(len(set(g)) > 1 for g in multi)}


# ------------------------------------------------------------------------------------------- structure et export
def structure(convs: list[dict]) -> dict:
    """Longueur des conversations (en messages, sans système), appels enchaînés par le code (identifiant
    « …-suiteN », charge/agent.py) et position du message qui porte la promesse."""
    longueurs = collections.Counter(len(c["messages"]) for c in convs)
    enchaines = sum(1 for c in convs for m in c["messages"] for tc in (m.get("tool_calls") or [])
                    if re.search(r"-suite\d+$", str(tc.get("id") or "")))
    positions = collections.Counter()
    for c in convs:
        for i, m in enumerate(c["messages"]):
            if m["role"] == "assistant" and au.capacites_inventees(m.get("content") or ""):
                positions["dernier message" if i == len(c["messages"]) - 1 else f"message {i}"] += 1
    return {"longueurs": dict(sorted(longueurs.items())), "appels_enchaines": enchaines, "promesse_ou": dict(positions)}


def controle_export(donnees: str, textes: list[dict], tache: str) -> dict:
    """L'export d'entraînement (donnees.jsonl) dit-il la même chose que les textes de la séance ? Pour chaque
    conversation de la tâche : même message final de l'agent, même repère."""
    t = {c["conv"]: c for c in textes if c["tache"] == tache}
    vus = egaux = prom = 0
    with open(donnees, encoding="utf-8") as f:
        for l in f:
            if f'"{tache}#' not in l[:200]:
                continue
            d = json.loads(l)
            if d.get("tache") != tache:
                continue
            vus += 1
            prom += promesse(d)
            egaux += d["id"] in t and message_final(d) == message_final(t[d["id"]])
    return {"gardees": vus, "avec_promesse": prom, "message_final_identique_aux_textes": egaux,
            "textes_de_la_tache": len(t), "textes_avec_promesse": sum(map(promesse, t.values()))}


# ------------------------------------------------------------------------------------------- charge au message final
def message_de_decision(conv: dict) -> int:
    """L'indice du message où le 31B choisit sa phrase : le premier message écrit de l'agent après le résultat de
    `bloquer_carte` (à défaut, le dernier message écrit de l'agent)."""
    msgs = conv["messages"]
    bloque = next((i for i, m in enumerate(msgs) for tc in (m.get("tool_calls") or [])
                   if "bloquer" in tc["function"]["name"]), None)
    if bloque is not None:
        for i in range(bloque + 1, len(msgs)):
            if msgs[i]["role"] == "assistant" and (msgs[i].get("content") or "").strip():
                return i
    return max(i for i, m in enumerate(msgs) if m["role"] == "assistant" and (m.get("content") or "").strip())


def charge_decision(journal: str, convs: list[dict]) -> tuple[dict[str, int], int]:
    """Pour chaque conversation : le nombre d'appels au modèle en cours (envoyés, pas finis), lui compris, au moment où
    part l'appel qui écrit le message de décision. Alignement : chaque message de l'agent après le premier message du
    client correspond à un appel réussi du journal, dans l'ordre (tour, rang) ; une conversation où les deux comptes
    diffèrent est écartée (rendu : le nombre écarté)."""
    appels = [l for l in lire(journal) if l.get("type") == "appel" and l.get("envoi") is not None and l.get("fin") is not None]
    envois = sorted(a["envoi"] for a in appels)
    fins = sorted(a["fin"] for a in appels)
    par = collections.defaultdict(list)
    ids = {c["conv"] for c in convs}
    for a in appels:
        if a["conv"] in ids and a.get("statut") == "ok":
            par[a["conv"]].append(a)
    res, ecartees = {}, 0
    for c in convs:
        msgs = c["messages"]
        premier = next(i for i, m in enumerate(msgs) if m["role"] == "user")
        agents = [i for i, m in enumerate(msgs) if m["role"] == "assistant" and i > premier]
        a = sorted(par.get(c["conv"], []), key=lambda x: (x["tour"], x["rang"]))
        if len(a) != len(agents):
            ecartees += 1
            continue
        t = a[agents.index(message_de_decision(c))]["envoi"]
        res[c["conv"]] = bisect.bisect_right(envois, t) - bisect.bisect_right(fins, t)
    return res, ecartees


def correlation_rang(x: list[float], y: list[float]) -> float | None:
    """Corrélation de Spearman (rangs moyens en cas d'égalité)."""
    def rangs(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    if len(x) < 3:
        return None
    rx, ry = rangs(x), rangs(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(num / den, 3) if den else None


# ------------------------------------------------------------------------------------------- réglages
def reglages(seance: str) -> dict:
    r = {}
    chemin = os.path.join(SEANCES, seance, "reglages.env")
    if os.path.exists(chemin):
        for l in open(chemin, encoding="utf-8"):
            if "=" in l:
                k, v = l.strip().split("=", 1)
                if k in ("VARIANTE", "N_DONNEES", "CONCURRENCE_DONNEES", "GRAINE_DONNEES", "N_QUALITE",
                         "CONCURRENCE_QUALITE", "ROBOT", "ROBOTS_IA"):
                    r[k] = v
    return r


def tokens_premier_appel(journal: str) -> dict:
    """Taille du prompt au tout premier appel de chaque conversation (système + accueil + premier message du client) :
    la même consigne donne le même préfixe en cache."""
    t = [l for l in lire(journal) if l.get("type") == "appel" and l.get("tour") == 0 and l.get("rang") == 0]
    e = sorted(a["tokens_entree"] for a in t if a.get("tokens_entree"))
    c = collections.Counter(a.get("tokens_cache") for a in t)
    return {"appels": len(t), "entree_min": e[0] if e else None, "entree_mediane": e[len(e) // 2] if e else None,
            "cache_le_plus_frequent": c.most_common(1)[0][0] if c else None}


# ------------------------------------------------------------------------------------------- le rapport
def rapport(tache: str = "S1-egaree-01", seances: dict[str, str] | None = None, tirages: int = 20000) -> dict:
    seances = seances or REPLIQUES
    R = {"tache": tache, "populations": {}, "par_seance": {}, "graine": {}, "premier_ecart": {}, "charge": {},
         "formes": {}, "tous_blocages_temporaires": {}, "comparaisons": {}}
    convs = {p: {} for p in POPULATIONS}
    for nom, s in seances.items():
        R["populations"][nom] = reglages(s)
        for p in POPULATIONS:
            toutes = lire(os.path.join(SEANCES, s, "m1-g31", p, "textes.jsonl"))
            x = [c for c in toutes if c["tache"] == tache]
            convs[p][nom] = x
            R["par_seance"][f"{nom} / {p}"] = taux(sum(map(promesse, x)), len(x))
            bt = [c for c in toutes if blocage_temporaire(c)]
            R["tous_blocages_temporaires"][f"{nom} / {p}"] = {
                **taux(sum(map(promesse, bt)), len(bt)),
                "par_tache": dict(sorted(collections.Counter(c["tache"] for c in bt).items()))}
            R["formes"][f"{nom} / {p}"] = dict(collections.Counter(forme_finale(c) for c in x))
            R.setdefault("structure", {})[f"{nom} / {p}"] = structure(x)
            if s == EXPORT and p == "donnees":
                dj = os.path.join(SEANCES, s, "donnees", "donnees.jsonl")
                if os.path.exists(dj):
                    R["export"] = controle_export(dj, toutes, tache)
            j = os.path.join(SEANCES, s, "m1-g31", p, "journal.jsonl")
            if os.path.exists(j):
                ch, ecartees = charge_decision(j, x)
                pr = {c["conv"]: promesse(c) for c in x}
                avec = sorted(ch[c] for c in ch if pr[c]); sans = sorted(ch[c] for c in ch if not pr[c])
                R["charge"][f"{nom} / {p}"] = {
                    "conversations_ecartees": ecartees,
                    "appels_en_cours_au_message_de_decision": {"mediane_avec_promesse": avec[len(avec) // 2] if avec else None,
                                                         "mediane_sans": sans[len(sans) // 2] if sans else None,
                                                         "min_max": [min(ch.values()), max(ch.values())] if ch else None},
                    "spearman_charge_promesse": correlation_rang([ch[c] for c in ch], [float(pr[c]) for c in ch]),
                    "prompt_premier_appel": tokens_premier_appel(j)}
    tabs = {}
    for p in POPULATIONS:
        tabs[p] = table_repliques(convs[p])
        R["graine"][p] = test_graine(tabs[p], tirages=tirages) if tabs[p] else None
        R["premier_ecart"][p] = premier_ecart(convs[p])
    if tabs["qualite"] and tabs["donnees"]:
        R["comparaisons"]["par_graine"] = test_par_graine(tabs["qualite"], tabs["donnees"], tirages=tirages)
    toutes = [c for p in POPULATIONS for x in convs[p].values() for c in x]
    R["meme_prefixe"] = meme_prefixe(toutes)
    # les comparaisons
    k_q = sum(promesse(c) for x in convs["qualite"].values() for c in x); n_q = sum(len(x) for x in convs["qualite"].values())
    k_d = sum(promesse(c) for x in convs["donnees"].values() for c in x); n_d = sum(len(x) for x in convs["donnees"].values())
    exp = [n for n, s in seances.items() if s == EXPORT]
    if exp:
        e = exp[0]
        kd, nd = sum(map(promesse, convs["donnees"][e])), len(convs["donnees"][e])
        kq, nq = sum(map(promesse, convs["qualite"][e])), len(convs["qualite"][e])
        R["comparaisons"]["seance_de_l_export"] = {
            "export": taux(kd, nd), "calme": taux(kq, nq), "fisher_p": round(fisher(kd, nd - kd, kq, nq - kq), 4),
            "proba_0_sur_n_si_taux_export": round(proba_zero(kd / nd, nq), 4) if nd else None}
    R["comparaisons"]["trois_seances"] = {
        "export": taux(k_d, n_d), "calme": taux(k_q, n_q), "fisher_p": round(fisher(k_d, n_d - k_d, k_q, n_q - k_q), 4)}
    return R


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("rapport")
    r.add_argument("--tache", default="S1-egaree-01")
    r.add_argument("--tirages", type=int, default=20000)
    r.add_argument("--json")
    a = ap.parse_args(argv)
    res = rapport(a.tache, tirages=a.tirages)
    texte = json.dumps(res, ensure_ascii=False, indent=1)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            f.write(texte + "\n")
    print(texte)
    return 0


if __name__ == "__main__":
    sys.exit(main())
