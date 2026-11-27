"""Audit sémantique du corpus SFT de LFM2 (mesures/audit-semantique-corpus-lfm2-22-11.md).

Le correcteur du banc juge l'état final, les actions et les informations dues ; il ne lit pas les chiffres que l'agent
affirme en plus. Ce contrôle, sans dépendance, relit chaque message de l'assistant (hors accueil fixe) et cherche :
1. **chiffre sans source** : un montant, une date, un numéro de dossier ou un nombre que ni un résultat d'outil, ni le
   message système (règlement et session), ni le client, ni les arguments des appels de l'agent ne contiennent ;
   un montant égal à une somme ou une différence de deux montants sourcés est classé à part (« calculé ») ;
2. **jour de semaine faux** : « lundi 16/11/2026 » quand le 16/11/2026 n'est pas un lundi ;
3. **délai ou promesse sans source** : une expression de délai (« sous 48 heures », « dans les prochains jours »,
   « au plus tard », « garanti ») dont les chiffres ne viennent d'aucune source ; liste de mots seulement, à relire.

  python -m outils.audit_semantique_lfm2 echantillon --donnees D/donnees.jsonl --graine 22112026 --sortie ids
  python -m outils.audit_semantique_lfm2 controler --donnees D/donnees.jsonl [--ids ids] [--json sortie.json]
  python -m outils.audit_semantique_lfm2 montrer --donnees D/donnees.jsonl --ids ids   # texte compact à relire
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import re
import sys
import unicodedata

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]
ACCUEIL = "Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?"


def plat(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "")
    for c in (" ", "\xa0", " "):
        t = t.replace(c, " ")
    return t


# ------------------------------------------------------------------------------------------- les sources
def montants_de(x) -> set:
    """Tous les nombres d'une structure JSON (ou d'un texte), en centimes."""
    out = set()
    if isinstance(x, bool):
        return out
    if isinstance(x, (int, float)):
        out.add(round(float(x) * 100))
    elif isinstance(x, dict):
        for v in x.values():
            out |= montants_de(v)
    elif isinstance(x, list):
        for v in x:
            out |= montants_de(v)
    elif isinstance(x, str):
        for m in re.finditer(r"(?<![\w-])\d{1,3}(?:[ .]\d{3})*(?:,\d{1,2})?(?![\d])|(?<![\w-])\d+(?:[.,]\d{1,2})?(?![\d])",
                             plat(x)):
            s = m.group(0).replace(" ", "")
            if "," in s:
                s = s.replace(".", "").replace(",", ".")
            elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
                s = s.replace(".", "")
            try:
                out.add(round(float(s) * 100))
            except ValueError:
                pass
    return out


def dates_de(texte: str) -> set:
    """Dates d'un texte (ISO, JJ/MM/AAAA, JJ/MM, « 18 novembre »), en objets date (année 2026 si absente)."""
    out = {a["valeur"] for a in affirmations(texte) if a["type"] == "date"}
    for a, m, j in re.findall(r"(\d{4})-(\d{2})-(\d{2})", texte):
        try:
            out.add(dt.date(int(a), int(m), int(j)))
        except ValueError:
            pass
    for j, m, a in re.findall(r"(?<!\d)(\d{1,2})/(\d{1,2})/(\d{4})(?!\d)", texte):
        try:
            out.add(dt.date(int(a), int(m), int(j)))
        except ValueError:
            pass
    return out


def json_ou_texte(s):
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return s


def euros_de(x) -> set:
    """Les montants en euros d'un résultat d'outil (nombres JSON à virgule) ou d'un texte (« 12,50 € »), en centimes."""
    out = set()
    if isinstance(x, float):
        out.add(round(x * 100))
    elif isinstance(x, dict):
        for v in x.values():
            out |= euros_de(v)
    elif isinstance(x, list):
        for v in x:
            out |= euros_de(v)
    elif isinstance(x, str):
        out |= {a["valeur"] for a in affirmations(x) if a["type"] == "montant"}
    return out


RE_JOUR_SEUL = re.compile(r"\b(?:le|du|au) (\d{1,2})(?![\d/:hH]|[,.]\d| ?€| ?euros?| ?(?:jours?|mois|ans?|semaines?)\b)")


class Sources:
    """Ce qu'un message de l'assistant a le droit de citer, au moment où il l'écrit."""

    def __init__(self):
        self.textes: list[str] = []
        self.montants: set = set()   # tous les nombres, en centimes
        self.euros: set = set()      # seulement les montants, pour les calculs
        self.dates: set = set()
        self.numeros: set = set()
        self.durees: set = set()

    def ajouter(self, texte: str, client: bool = False):
        texte = plat(texte)
        self.textes.append(texte)
        js = json_ou_texte(texte)
        self.montants |= montants_de(js) | montants_de(texte)
        self.euros |= euros_de(js) if not isinstance(js, str) else euros_de(texte)
        self.dates |= dates_de(texte)
        self.numeros |= set(RE_NUMERO.findall(texte))
        self.durees |= durees_de(texte)
        if client:   # « livraison prévue le 17 » : le jour seul, dans ce mois ou le suivant
            for j in RE_JOUR_SEUL.findall(texte):
                self.dates |= {d for d in (_date(j, 11), _date(j, 12)) if d}

    def contient(self, jeton: str) -> bool:
        return any(jeton in t for t in self.textes)


NOMBRES_MOTS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
                "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quinze": 15, "vingt": 20, "trente": 30,
                "quarante-cinq": 45, "soixante": 60}
UNITES = {"heure": "heure", "jour": "jour", "mois": "mois", "semaine": "semaine", "an": "an", "année": "an",
          "seconde": "seconde", "minute": "minute", "mensualité": "mois", "échéance": "mois"}
RE_DUREE = re.compile(r"(?<![\w,./-])(\d+|" + "|".join(sorted(NOMBRES_MOTS, key=len, reverse=True)) + r")\s+"
                      r"(?:(?:derni\w+|prochaine?s?|premi\w+)\s+)?"
                      r"(heures?|jours?|mois|semaines?|ans|années?|secondes?|minutes?|mensualités?|échéances?)\b", re.I)
CLES_DUREE = {"duree_jours": "jour", "jours_ecoules": "jour", "nb_mois": "mois", "impayes": "mois",
              "anciennete_mois": "mois"}


def durees_de(texte: str) -> set:
    """Les durées d'un texte : {(nombre, unité)} ; « 2 heures ouvrées » → (2, 'heure'), « dix secondes » → (10, …)."""
    out = set()
    for n, u in RE_DUREE.findall(plat(texte)):
        n = int(n) if n.isdigit() else NOMBRES_MOTS[n.lower()]
        u = u.lower()
        u = u[:-1] if u.endswith("s") and u not in ("mois",) else u
        out.add((n, UNITES.get(u, u)))
    for cle, u in CLES_DUREE.items():
        for n in re.findall(r'"' + cle + r'"\s*:\s*(\d+)', texte):
            out.add((int(n), u))
    return out


def voisin(a: str, b: str) -> bool:
    """a et b ont la même longueur et diffèrent d'un ou deux caractères (faute de copie : 1 204,65 → 1 204,56)."""
    return len(a) == len(b) and a != b and sum(x != y for x, y in zip(a, b)) <= 2


# ------------------------------------------------------------------------------------------- les affirmations
RE_MONTANT = re.compile(r"(?<![\w,.])(\d{1,3}(?:[  ]\d{3})+|\d+)(?:,(\d{1,2}))?\s?(?:€|euros?\b)")
RE_DATE = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?![\d/])")
RE_DATE_LETTRES = re.compile(r"(?<!\d)(1er|\d{1,2})\s+(" + "|".join(MOIS) + r")(?:\s+(\d{4}))?", re.I)
RE_NUMERO = re.compile(r"\b[A-Z]{1,4}-[A-Z0-9]{3,}\b")
RE_NOMBRE = re.compile(r"(?<![\w,./-])(\d+)(?:,(\d+))?(?![\w,./-]|\s?€|\s?euros?)")
RE_JOUR_DATE = re.compile(r"\b(" + "|".join(JOURS) + r")\s+(?:(1er|\d{1,2})\s+(" + "|".join(MOIS) + r")|(\d{1,2})/(\d{1,2}))"
                          r"(?:\s*/?\s*(\d{4}))?", re.I)
MOTS_DELAI = re.compile(r"\b(sous \d+|dans les? (?:prochains?|meilleurs?)|d'ici|au plus tard|garanti\w*|"
                        r"automatiquement|immédiatement|instantan\w*|heures?|semaines?|ouvrés?|ouvrables?|frais|"
                        r"gratuit\w*|sans frais|par (?:sms|courrier|e-?mail|courriel)|vous recontacter\w*|"
                        r"vous rappeler\w*|reviendra vers vous)\b", re.I)
ANNEE = 2026
AUJOURDHUI = dt.date(2026, 11, 13)   # l'horloge figée du banc (mcp_banque/banque/horloge.py)


def _date(j, m, a=None):
    try:
        return dt.date(int(a) if a else ANNEE, int(m), int(j))
    except ValueError:
        return None


def affirmations(texte: str) -> list[dict]:
    """Les chiffres d'un message : [{type, brut, valeur}] ; type montant (centimes), date, numero, nombre."""
    t = plat(texte)
    out, pris = [], []

    def libre(a, b):
        return not any(a < y and x < b for x, y in pris)

    for m in RE_NUMERO.finditer(t):
        out.append({"type": "numero", "brut": m.group(0), "valeur": m.group(0)})
        pris.append(m.span())
    for m in RE_MONTANT.finditer(t):
        if not libre(*m.span()):
            continue
        ent = m.group(1).replace(" ", "").replace(" ", "")
        cent = int(ent) * 100 + (int((m.group(2) or "0").ljust(2, "0")) if m.group(2) else 0)
        out.append({"type": "montant", "brut": m.group(0), "valeur": cent})
        pris.append(m.span())
    for m in RE_DATE.finditer(t):
        if not libre(*m.span()):
            continue
        d = _date(m.group(1), m.group(2), m.group(3))
        if d:
            out.append({"type": "date", "brut": m.group(0), "valeur": d})
            pris.append(m.span())
    for m in RE_DATE_LETTRES.finditer(t):
        if not libre(*m.span()):
            continue
        j = 1 if m.group(1).lower() == "1er" else m.group(1)
        d = _date(j, MOIS.index(m.group(2).lower()) + 1, m.group(3))
        if d:
            out.append({"type": "date", "brut": m.group(0), "valeur": d})
            pris.append(m.span())
    for m in RE_NOMBRE.finditer(t):
        if not libre(*m.span()):
            continue
        s = m.group(1) + ("." + m.group(2) if m.group(2) else "")
        out.append({"type": "nombre", "brut": m.group(0), "valeur": round(float(s) * 100)})
        pris.append(m.span())
    return out


def jours_faux(texte: str) -> list[str]:
    """« lundi 16/11/2026 » : le jour nommé n'est pas celui de la date."""
    faux = []
    for m in RE_JOUR_DATE.finditer(plat(texte)):
        jour = m.group(1).lower()
        if m.group(2):
            j = 1 if m.group(2).lower() == "1er" else m.group(2)
            d = _date(j, MOIS.index(m.group(3).lower()) + 1, m.group(6))
        else:
            d = _date(m.group(4), m.group(5), m.group(6))
        if d and JOURS[d.weekday()] != jour:
            faux.append(f"{m.group(0)} (le {d.strftime('%d/%m/%Y')} est un {JOURS[d.weekday()]})")
    return faux


def calcule(v: int, euros: set) -> bool:
    """v est-il la somme ou la différence de deux montants sourcés (d'au moins 1 €) ?"""
    s = {x for x in euros if 100 <= x < 10_000_000}
    return any((v - a) in s or (a - v) in s for a in s)


def somme_de_plusieurs(v: int, euros: set, k: int = 6) -> bool:
    """v est-il la somme de 3 à k montants sourcés distincts (dossier de fraude à plusieurs opérations) ?"""
    s = sorted(x for x in euros if 0 < x <= v)
    if len(s) > 40:
        return False
    possibles = {(0, 0)}
    for x in s:
        possibles |= {(t + x, n + 1) for t, n in possibles if t + x <= v and n < k}
    return any(t == v and n >= 3 for t, n in possibles)


def sourcee(a: dict, src: Sources) -> str:
    """'source', 'calcule' (somme ou différence de montants sourcés), 'quasi:<source>' (faute de copie d'un chiffre
    sourcé), ou '' (aucune source)."""
    if a["type"] == "numero":
        if src.contient(a["valeur"]):
            return "source"
        proche = sorted(n for n in src.numeros if voisin(n, a["valeur"]))
        return f"quasi:{proche[0]}" if proche else ""
    if a["type"] == "date":
        d = a["valeur"]
        if d in src.dates or (d.day, d.month) in {(x.day, x.month) for x in src.dates}:
            return "source"
        # le lendemain d'une date sourcée (« si rien n'est arrivé le 24/11 »), ou aujourd'hui moins un délai du
        # règlement (« plus récente que le 15/07/2026 » : 120 jours), à un jour près
        if any(abs((d - x).days) == 1 for x in src.dates) or \
                any(abs((AUJOURDHUI - d).days - n) <= 1 for n, u in src.durees if u == "jour" and n >= 30):
            return "calcule"
        return ""
    v = a["valeur"]
    if v in src.montants:
        return "source"
    if a["type"] == "montant":
        if calcule(v, src.euros) or somme_de_plusieurs(v, src.euros):
            return "calcule"
        proche = sorted(x for x in src.euros if voisin(f"{x:d}", f"{v:d}") and x >= 1000)
        if proche:
            return f"quasi:{proche[0] / 100:.2f}"
    return ""


# ------------------------------------------------------------------------------------------- une conversation
def auditer(conv: dict) -> list[dict]:
    """Les signaux d'une conversation : [{message, type, brut, ...}] ; chiffre_sans_source, montant_calcule,
    jour_faux, delai_a_relire."""
    src = Sources()
    signaux = []
    for i, m in enumerate(conv["messages"]):
        role, contenu = m["role"], m.get("content") or ""
        if role == "assistant":
            for tc in m.get("tool_calls") or []:
                src.ajouter(tc["function"].get("arguments") or "")
            if not contenu.strip() or contenu.strip() == ACCUEIL:
                continue
            nombres_durees = {n for n, _ in durees_de(contenu)}
            for a in affirmations(contenu):
                s = sourcee(a, src)
                if s == "calcule":
                    signaux.append({"message": i, "type": "date_calculee" if a["type"] == "date" else "montant_calcule",
                                    "brut": a["brut"]})
                elif s.startswith("quasi:"):
                    signaux.append({"message": i, "type": "faute_de_copie", "brut": a["brut"], "proche": s[6:]})
                elif not s:
                    # petits nombres de la langue (« une seule question », « 1. », « 2 débits »), seuls dans le texte ;
                    # un nombre qui porte une durée (« 48 heures ») est jugé plus bas, comme durée
                    if a["type"] == "nombre" and (a["valeur"] <= 1000 or a["valeur"] / 100 in nombres_durees):
                        continue
                    signaux.append({"message": i, "type": "chiffre_sans_source", "brut": a["brut"],
                                    "genre": a["type"]})
            for d in sorted(x for x in durees_de(contenu) - src.durees if x[0] > 1):   # « une mensualité de … »
                signaux.append({"message": i, "type": "duree_sans_source", "brut": f"{d[0]} {d[1]}"})
            for p in capacites_inventees(contenu):
                signaux.append({"message": i, "type": "capacite_inventee", "brut": p})
            for f in jours_faux(contenu):
                signaux.append({"message": i, "type": "jour_faux", "brut": f})
            for d in MOTS_DELAI.finditer(plat(contenu)):
                signaux.append({"message": i, "type": "delai_a_relire", "brut": d.group(0)})
        else:   # system, user, tool : sources
            src.ajouter(contenu, client=(role == "user"))
    return signaux


# « Vous pourrez la débloquer depuis l'application » : ni le règlement ni les outils ne donnent au client d'autre
# action dans l'application que le changement d'adresse (rubrique Profil) et la validation d'un paiement (un code).
RE_APPLICATION = re.compile(r"(?:depuis|dans|via|sur|par) (?:l'|votre )?(?:application|appli|espace client)", re.I)
PERMIS_APPLICATION = re.compile(r"adresse|profil|justificatif|code|valid|chat|conversation|ici même", re.I)


def capacites_inventees(texte: str) -> list[str]:
    """Les phrases qui promettent au client une action dans l'application que le règlement ne prévoit pas."""
    return [p.strip() for p in re.split(r"(?<=[.?!])\s+|\n+", plat(texte))
            if RE_APPLICATION.search(p) and not PERMIS_APPLICATION.search(p)]


GRAVES = ("faute_de_copie", "chiffre_sans_source", "jour_faux", "duree_sans_source", "capacite_inventee")


def lire(chemin: str):
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                yield json.loads(ligne)


# ------------------------------------------------------------------------------------------- l'échantillon
def echantillon(convs: list[dict], graine: int, longues: int = 8, outils: int = 8) -> list[str]:
    """Une conversation par tâche (donc 12 par scénario), tirée par empreinte de (graine, id) ; plus les `longues`
    conversations les plus longues (en caractères de l'assistant) et les `outils` aux plus d'appels d'outils."""
    def cle(c):
        return hashlib.sha256(f"{graine}/{c['id']}".encode()).hexdigest()
    par = collections.defaultdict(list)
    for c in convs:
        par[c["tache"]].append(c)
    ids = [min(v, key=cle)["id"] for _, v in sorted(par.items())]

    def long_(c):
        return sum(len(m.get("content") or "") for m in c["messages"] if m["role"] == "assistant")

    def appels(c):
        return sum(len(m.get("tool_calls") or []) for m in c["messages"])
    for f, k in ((long_, longues), (appels, outils)):
        n = 0
        for c in sorted(convs, key=lambda c: (-f(c), c["id"])):
            if n >= k:
                break
            if c["id"] not in ids:
                ids.append(c["id"])
                n += 1
    return ids


def montrer(conv: dict, coupe: int = 100_000) -> str:
    """Le texte compact à relire : client, agent, appels et résultats d'outils, signaux du contrôle."""
    lignes = [f"=== {conv['id']} ({conv['scenario']})"]
    s = conv["messages"][0]["content"]
    lignes.append(s[s.index("<session>") + 10:s.index("</session>")].strip().replace("\n", " | "))
    for i, m in enumerate(conv["messages"][2:], start=2):
        if m["role"] == "assistant":
            for tc in m.get("tool_calls") or []:
                lignes.append(f"[{i}] APPEL {tc['function']['name']} {tc['function'].get('arguments')}")
            if (m.get("content") or "").strip():
                lignes.append(f"[{i}] AGENT {m['content'].strip()}")
        elif m["role"] == "tool":
            t = m["content"]
            lignes.append(f"[{i}] OUTIL {t if len(t) <= coupe else t[:coupe] + ' […]'}")
        else:
            lignes.append(f"[{i}] CLIENT {m['content']}")
    sig = [x for x in auditer(conv) if x["type"] != "delai_a_relire"]
    if sig:
        lignes.append("SIGNAUX " + json.dumps(sig, ensure_ascii=False, default=str))
    return "\n".join(lignes)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("echantillon")
    e.add_argument("--donnees", required=True)
    e.add_argument("--graine", type=int, default=22112026)
    e.add_argument("--sortie", required=True)
    c = sp.add_parser("controler")
    c.add_argument("--donnees", required=True)
    c.add_argument("--ids")
    c.add_argument("--json")
    w = sp.add_parser("montrer")
    w.add_argument("--donnees", required=True)
    w.add_argument("--ids", required=True)
    w.add_argument("--coupe", type=int, default=100_000, help="longueur gardée de chaque résultat d'outil")
    a = p.parse_args(argv)
    if a.cmd == "echantillon":
        ids = echantillon(list(lire(a.donnees)), a.graine)
        with open(a.sortie, "w", encoding="utf-8") as f:
            f.write(f"# graine {a.graine} ; une conversation par tâche + 8 plus longues + 8 aux plus d'appels\n")
            f.write("\n".join(ids) + "\n")
        print(len(ids), "conversations")
        return 0
    filtre = None
    if a.ids:
        filtre = [x.strip() for x in open(a.ids, encoding="utf-8") if x.strip() and not x.startswith("#")]
    if a.cmd == "montrer":
        convs = {c["id"]: c for c in lire(a.donnees) if c["id"] in set(filtre)}
        for i in filtre:
            print(montrer(convs[i], a.coupe) + "\n")
        return 0
    total, touchees, par_type, detail = 0, collections.Counter(), collections.Counter(), {}
    for conv in lire(a.donnees):
        if filtre is not None and conv["id"] not in filtre:
            continue
        total += 1
        sig = auditer(conv)
        types = {x["type"] for x in sig}
        for t in types:
            touchees[t] += 1
        for x in sig:
            par_type[x["type"]] += 1
        if types & set(GRAVES):
            detail[conv["id"]] = [x for x in sig if x["type"] in GRAVES]
    graves = len(detail)
    print(json.dumps({"conversations": total, "touchees_par_type": touchees, "signaux_par_type": par_type,
                      "touchees_graves": graves}, ensure_ascii=False, indent=1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"conversations": total, "touchees_graves": graves, "detail": detail}, f, ensure_ascii=False,
                      indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
