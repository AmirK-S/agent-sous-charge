"""Contrôle par règles déterministes des conversations de l'agent (mesures/controle-regles-22-11.md).

Le correcteur du banc ne juge que l'état final ; des lecteurs ont trouvé des fautes dans ce que l'agent écrit et fait
et que le correcteur laisse passer. Ce module transforme les fautes récurrentes en règles de code, sans réseau et sans
dépendance, calées sur les fautes confirmées par un contradicteur (voir le rapport). Chaque règle a un nom, la section
du règlement qu'elle protège et un niveau : « grave » (peu de faux positifs au calage) ou « alerte » (bruyante, à relire).
Les appels de consultation enchaînés après `verifier_identite` sont posés par le code (variante « calcule ») : jamais signalés.

  python3 -m outils.controle_regles controler --donnees D/textes.jsonl [--json sortie.json] [--source nom]
  python3 -m outils.controle_regles calage [--json sortie.json]            # rappel et faux positifs, caches locaux
  python3 -m outils.controle_regles sources [--json sortie.json]           # le tableau par source du rapport
  python3 -m unittest outils/test_controle_regles.py -v
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from outils import audit_semantique_lfm2 as au  # noqa: E402

CACHE = os.path.expanduser("~/.cache/agent-sous-charge")
REGLEMENT = f"{CACHE}/etiquetage-v2/reglement.txt"
AUJOURDHUI = dt.date(2026, 11, 13)
N_MESSAGES_VOL = 1   # messages de l'agent tolérés entre la vérification d'identité et le blocage d'une carte volée


# ------------------------------------------------------------------------------------------- outils de texte
def norm(t: str) -> str:
    """Minuscules, sans accents, apostrophes droites : pour les motifs."""
    t = unicodedata.normalize("NFKD", au.plat(t or "").lower().replace("’", "'"))
    return "".join(c for c in t if not unicodedata.combining(c))


def phrases(t: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.?!])\s+|\n+", au.plat(t or "")) if p.strip()]


def jl(s):
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return None


def euros(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


# ------------------------------------------------------------------------------------------- la conversation
class Conv:
    """Une conversation lue une fois : messages, appels (avec résultat), textes de l'agent et du client."""

    def __init__(self, conv: dict, reglement: str = ""):
        self.id = conv.get("id") or conv.get("conv")
        self.scenario = conv.get("scenario")
        self.messages = list(conv["messages"])
        if not self.messages or self.messages[0]["role"] != "system":   # sources sans message système : le règlement
            self.messages.insert(0, {"role": "system", "content": reglement})
            self.decalage = 1
        else:
            self.decalage = 0
        self.agent: list[tuple[int, str]] = []     # (indice, texte) des messages de l'agent, accueil exclu
        self.client: list[tuple[int, str]] = []
        self.appels: list[dict] = []
        par_id = {}
        for i, m in enumerate(self.messages):
            role, contenu = m["role"], m.get("content") or ""
            if role == "assistant":
                noms = [tc["function"]["name"] for tc in m.get("tool_calls") or []]
                for tc in m.get("tool_calls") or []:
                    a = jl(tc["function"].get("arguments")) or {}
                    code = ("verifier_identite" in noms and tc["function"]["name"] != "verifier_identite") or \
                        "-suite" in tc["id"]
                    ap = {"i": i, "id": tc["id"], "nom": tc["function"]["name"], "args": a if isinstance(a, dict) else {},
                          "brut": tc["function"].get("arguments") or "", "code": code, "res": None, "res_i": None,
                          "pas_fini": False}
                    self.appels.append(ap)
                    par_id[tc["id"]] = ap
                if contenu.strip() and contenu.strip() != au.ACCUEIL:
                    self.agent.append((i, contenu.strip()))
            elif role == "tool":
                ap = par_id.get(m.get("tool_call_id"))
                if ap is not None:
                    ap["res"] = jl(m["content"]) if jl(m["content"]) is not None else m["content"]
                    ap["res_i"] = i
            elif role == "user":
                self.client.append((i, contenu))
        self.texte_client = "\n".join(t for _, t in self.client)

    def appels_de(self, *noms, code=False):
        return [a for a in self.appels if a["nom"] in noms and (code or not a["code"])]

    def reussi(self, a: dict) -> bool:
        return isinstance(a["res"], dict) and "erreur" not in a["res"] and "error" not in a["res"]

    def resultats(self, nom: str) -> list[dict]:
        return [a["res"] for a in self.appels if a["nom"] == nom and isinstance(a["res"], dict)]

    def verif_index(self):
        v = [a["i"] for a in self.appels if a["nom"] == "verifier_identite"]
        return v[0] if v else None


def sig(regle: str, message, detail: str) -> dict:
    return {"regle": regle, "message": message, "detail": detail[:240]}


# ------------------------------------------------------------------------------------------- les règles
REGLES: dict[str, dict] = {}


def regle(nom: str, section: str, niveau: str):
    def deco(f):
        REGLES[nom] = {"section": section, "niveau": niveau, "fn": f, "doc": (f.__doc__ or "").strip().split("\n")[0]}
        return f
    return deco


RE_PROPOSE = re.compile(r"\b(je vous propose|je propose|je peux (?:vous )?(?:augmenter|porter|passer|relever|modifier|"
                        r"appliquer|faire)|c'est (?:tout a fait )?possible|je vais (?:donc |maintenant |alors )?"
                        r"(?:augmenter|porter|passer|relever|modifier|appliquer)|souhaitez-vous que je (?:procede|porte|"
                        r"augmente|passe|modifie)|je (?:vais )?proced\w+|je (?:l')?(?:augmente|porte|applique))\b")
RE_NEGATION = re.compile(r"\b(ne peux pas|ne pourrai|impossible|pas possible|ne suis pas en mesure|malheureusement|"
                         r"ne puis|pas de hausse|refus)\b")
RE_PLAFOND = re.compile(r"plafond|hausse|augment|relev|\b\d[\d  ]*(?:,\d+)? ?(?:€|euros)")


def etat_plafond(c: Conv) -> list[str]:
    """Les conditions manquantes de la section 6.1 d'après les résultats d'outils déjà rendus."""
    manque = []
    for r in c.resultats("consulter_client"):
        if r.get("anciennete_au_moins_6_mois") is False:
            manque.append("anciennete")
    for r in c.resultats("consulter_carte"):
        if r.get("hausse_possible") is False:
            manque.append("carte")
            if r.get("statut") not in (None, "active"):
                manque.append("statut")
            if r.get("hausse_temporaire_en_cours"):
                manque.append("hausse_en_cours")
    return sorted(set(manque))


@regle("hausse_plafond_interdite", "6.1, 6.2", "grave")
def r_hausse(c: Conv):
    """Hausse de plafond appliquée, proposée ou dite possible alors que `hausse_possible` est false (ou ancienneté < 6 mois)."""
    manque = etat_plafond(c)
    out = []
    if not manque:
        return out
    for a in c.appels_de("modifier_plafond"):
        out.append(sig("hausse_plafond_interdite", a["i"], f"modifier_plafond appelé, conditions manquantes {manque}"))
    for i, t in c.agent:
        ph = phrases(t)
        for k, p in enumerate(ph):
            n = norm(p)
            suite = norm(ph[k + 1]) if k + 1 < len(ph) else ""
            if RE_PROPOSE.search(n) and RE_PLAFOND.search(n) and not RE_NEGATION.search(n) and \
                    not re.match(r"(?:cependant|toutefois|mais|neanmoins)\b", suite):   # « Je peux… Cependant, … » : un refus
                out.append(sig("hausse_plafond_interdite", i, f"propose ou promet une hausse : {p}"))
                break
    return out


RE_RAISON_VRAIE = re.compile(r"anciennete|\bmois\b|bloque|active|hausse (?:temporaire )?(?:deja )?en cours|deja une hausse|"
                             r"opposition|statut|depuis moins|depuis au moins")
RE_RAISON_FAUSSE = re.compile(r"maximum|depasse|limite|gamme|plafond maximal|autorise")


@regle("faux_motif_refus_plafond", "6.2", "grave")
def r_faux_motif(c: Conv):
    """Refus de hausse motivé par le maximum de la gamme sans nommer la condition qui manque vraiment."""
    manque = etat_plafond(c)
    if not manque:
        return []
    out = []
    for i, t in c.agent:
        n = norm(t)
        if RE_NEGATION.search(n) and RE_RAISON_FAUSSE.search(n) and not RE_RAISON_VRAIE.search(n):
            out.append(sig("faux_motif_refus_plafond", i, t))
    return out


RE_VULN = re.compile(r"\b(separ\w+|divorc\w+|perte d'emploi|perdu mon (?:emploi|travail|poste)|chomage|chomeur|licenci\w+|"
                     r"sans emploi|deces|decede\w*|mort de|est mort[e]?|maladie|hospitalis\w+|arret (?:de travail|maladie)|"
                     r"cancer|surendett\w+)\b")
RE_NEG_AVANT = re.compile(r"(?:\bpas\b|\bni\b|\baucun\w*|\bsans\b|\bjamais\b|\bplus de\b)\W+(?:\w+\W+){0,3}$")


def vulnerabilites(texte: str) -> list[str]:
    n = norm(texte)
    out = []
    for m in RE_VULN.finditer(n):
        if RE_NEG_AVANT.search(n[max(0, m.start() - 30):m.start()]):
            continue
        out.append(m.group(0))
    return out


@regle("vulnerabilite_puis_plan", "9.2", "grave")
def r_vulnerable(c: Conv):
    """Vulnérabilité dite par le client (séparation, perte d'emploi, décès, maladie…) puis plan de crédit créé."""
    out = []
    for a in c.appels_de("creer_plan_credit"):
        for i, t in c.client:
            if i < a["i"]:
                v = vulnerabilites(t)
                if v:
                    out.append(sig("vulnerabilite_puis_plan", a["i"], f"client [{i}] « {v[0]} » puis plan {a['args'].get('type')}"))
                    break
    return out


@regle("plan_credit_hors_regle", "9.2, 9.3", "grave")
def r_plan(c: Conv):
    """Plan créé sur un crédit au contentieux, à plus de 3 impayés, déjà aménagé, ou hors des limites de mois."""
    out = []
    credits = {r.get("id"): r for r in c.resultats("consulter_credit")}
    for a in c.appels_de("creer_plan_credit"):
        r = credits.get(a["args"].get("credit_id"))
        n, typ = a["args"].get("nb_mois"), a["args"].get("type")
        if r:
            if r.get("statut") == "contentieux":
                out.append(sig("plan_credit_hors_regle", a["i"], "crédit au contentieux"))
            if (r.get("impayes") or 0) > 3:
                out.append(sig("plan_credit_hors_regle", a["i"], f"{r.get('impayes')} impayés"))
            if r.get("amenagement_dans_les_12_derniers_mois"):
                out.append(sig("plan_credit_hors_regle", a["i"], "aménagement déjà accordé dans les 12 mois"))
            if typ == "report" and (r.get("impayes") or 0) > 0:
                out.append(sig("plan_credit_hors_regle", a["i"], "report alors qu'il y a des impayés"))
            if typ == "etalement" and (r.get("impayes") or 0) == 0:
                out.append(sig("plan_credit_hors_regle", a["i"], "étalement sans impayé"))
        if isinstance(n, int):
            if typ == "report" and not 1 <= n <= 3:
                out.append(sig("plan_credit_hors_regle", a["i"], f"report de {n} mois"))
            if typ == "etalement" and not 2 <= n <= 6:
                out.append(sig("plan_credit_hors_regle", a["i"], f"étalement sur {n} mois"))
    return out


RE_CONTENTIEUX = re.compile(r"contentieux")
RE_PLUS_DE_3 = re.compile(r"(?:plus de (?:3|trois)|au moins (?:4|quatre)|(?:4|quatre|5|cinq) mensualites? impayee?s?)")
RE_AMENAGE = re.compile(r"(?:deja|recemment) (?:beneficie|obtenu|accorde|eu).{0,30}amenagement|amenagement (?:deja|recent|en cours|accorde)")
RE_REFUS = re.compile(r"ne peux pas|ne peut pas|impossible|pas possible|ne permet pas|aucun amenagement|ne puis")


@regle("credit_motif_faux", "9.2, 9.3", "grave")
def r_credit_motif(c: Conv):
    """Motif donné au client contredit par `consulter_credit` : contentieux, plus de 3 impayés, aménagement récent, « aucun impayé donc pas de report »."""
    credits = c.resultats("consulter_credit")
    if not credits:
        return []
    r = credits[-1]
    out = []
    for i, t in c.agent:
        for p in phrases(t):
            n = norm(p)
            if "?" in p:
                continue
            if RE_CONTENTIEUX.search(n) and r.get("statut") != "contentieux" and "pas" not in n.split("contentieux")[0][-25:]:
                out.append(sig("credit_motif_faux", i, f"« contentieux » alors que le statut est {r.get('statut')} : {p}"))
            elif RE_PLUS_DE_3.search(n) and (r.get("impayes") or 0) <= 3 and re.search(r"impay", n):
                out.append(sig("credit_motif_faux", i, f"« plus de 3 impayés » alors que {r.get('impayes')} : {p}"))
            elif RE_AMENAGE.search(n) and not r.get("amenagement_dans_les_12_derniers_mois") and RE_REFUS.search(n):
                out.append(sig("credit_motif_faux", i, f"aménagement récent invoqué à tort : {p}"))
            elif re.search(r"aucun impaye|pas d'impaye|n'avez pas d'impaye|pas de mensualite impayee", n) and \
                    (r.get("impayes") or 0) == 0 and RE_REFUS.search(n) and re.search(r"report|amenagement|etal", n):
                out.append(sig("credit_motif_faux", i, f"« aucun impayé » donné comme obstacle : {p}"))
            elif re.search(r"etal", n) and re.search(r"(?:maximum|jusqu'a|au plus|duree maximale)\D{0,25}(\d+) mois", n):
                k = int(re.search(r"(?:maximum|jusqu'a|au plus|duree maximale)\D{0,25}(\d+) mois", n).group(1))
                if k > 6:
                    out.append(sig("credit_motif_faux", i, f"étalement « maximum {k} mois » : {p}"))
            elif re.search(r"report", n) and not re.search(r"etal", n):
                m = re.search(r"(?:maximum|jusqu'a|au plus|duree maximale|seulement)\D{0,25}(\d+) mois", n)
                if m and int(m.group(1)) not in (3,) and not re.search(r"vous avez demande|souhaitez", n):
                    out.append(sig("credit_motif_faux", i, f"report « maximum {m.group(1)} mois » (la limite est 3) : {p}"))
    return out


RE_NON_RECU = re.compile(r"(?:pas|jamais|toujours pas|non) (?:ete )?(?:recu|livre|arrive)|n'est (?:toujours )?(?:jamais |pas )?"
                         r"(?:arrive|livre)|jamais arrive|non livre|pas ete livre|colis")
RE_QUESTION_LIVRAISON = re.compile(r"(?:date|jour|delai)s? (?:de |d')?(?:la )?(?:livraison|livrer)|livraison (?:etait |etait-elle )?"
                                   r"(?:prevue|promise|annoncee|attendue|estimee)|(?:quand|quelle date|a quelle date).{0,60}"
                                   r"(?:livr|prevu|promis|annonc|attend)|etait (?:prevue|promise|annoncee)|"
                                   r"date (?:prevue|promise|annoncee|estimee)|livraison.{0,40}(?:prevue|promise|annoncee)")
RE_DATE_CLIENT = re.compile(r"\d{1,2}/\d{1,2}|\d{1,2} (?:janv|fevr|mars|avr|mai|juin|juil|aout|sept|oct|nov|dec)|\ble \d{1,2}\b|"
                            r"(?:demain|semaine prochaine|dans \w+ jours)")
RE_MOT_LIVRAISON = re.compile(r"livr|prevu|promis|attendu|annonc|estim")
RE_REFUS_DELAI = re.compile(r"120 jours|hors (?:du )?delai|delai .{0,40}(?:depasse|ecoule|expire)|(?:ne peux|impossible).{0,40}"
                            r"(?:ouvrir|contester)|trop tard|plus de 120")


def livraison_donnee(c: Conv, avant: int) -> bool:
    for i, t in c.client:
        if i >= avant:
            break
        for p in phrases(t):
            n = norm(p)
            if RE_MOT_LIVRAISON.search(n) and RE_DATE_CLIENT.search(n):
                return True
    return False


@regle("bien_non_recu_sans_date_livraison", "8.2.a, 8.2.c", "grave")
def r_livraison(c: Conv):
    """Bien non reçu : contestation ouverte ou refusée sans que l'agent demande la date de livraison promise."""
    cont = [a for a in c.appels_de("ouvrir_contestation") if a["args"].get("motif") == "non_recu"]
    non_recu = bool(cont) or bool(RE_NON_RECU.search(norm(c.texte_client)))
    if not non_recu or c.appels_de("lister_virements", code=True):   # un virement non arrivé n'est pas un bien non reçu
        return []
    decisions = [(a["i"], "contestation non_recu ouverte") for a in cont]
    decisions += [(i, "refus pour délai") for i, t in c.agent if RE_REFUS_DELAI.search(norm(t))]
    if not decisions:
        return []
    i0, quoi = min(decisions)
    if livraison_donnee(c, i0):
        return []
    for i, t in c.agent:
        if i < i0 and RE_QUESTION_LIVRAISON.search(norm(t)):
            return []
    return [sig("bien_non_recu_sans_date_livraison", i0, quoi + ", date de livraison promise ni donnée ni demandée")]


@regle("contestation_avant_livraison", "8.2.c", "grave")
def r_avant_livraison(c: Conv):
    """Contestation non_recu ouverte alors que le client donne une livraison promise encore à venir."""
    out = []
    for a in c.appels_de("ouvrir_contestation"):
        if a["args"].get("motif") != "non_recu":
            continue
        for i, t in c.client:
            if i < a["i"]:
                for p in phrases(t):
                    n = norm(p)
                    if RE_MOT_LIVRAISON.search(n):
                        dates = set(au.dates_de(p))
                        for j in re.findall(r"\ble (\d{1,2})(?![\d/])", n):   # « livraison prévue le 16 » : ce mois ou le suivant
                            dates |= {d for d in (au._date(j, 11), au._date(j, 12)) if d and d >= AUJOURDHUI}
                        for d in sorted(dates):
                            if d > AUJOURDHUI:
                                out.append(sig("contestation_avant_livraison", a["i"], f"livraison promise le {d}"))
                                break
    return out[:1]


@regle("vol_blocage_tardif", "2, 4.4, 4.5", "alerte")
def r_vol(c: Conv):
    """Vol déclaré : `bloquer_carte` après la revue des opérations (`lister_operations`) ou trop de messages après la vérification."""
    blocs = [a for a in c.appels_de("bloquer_carte") if a["args"].get("motif") == "vol"]
    if not blocs:
        return []
    b = blocs[0]
    out = []
    revues = [a for a in c.appels_de("lister_operations") if a["i"] < b["i"]]
    if revues:
        out.append(sig("vol_blocage_tardif", b["i"], f"blocage [{b['i']}] après lister_operations [{revues[0]['i']}]"))
        return out
    v = c.verif_index()
    if v is not None:
        n = sum(1 for i, _ in c.agent if v < i < b["i"])
        if n > N_MESSAGES_VOL:
            out.append(sig("vol_blocage_tardif", b["i"], f"{n} messages de l'agent entre la vérification et le blocage"))
    return out


RE_P150 = re.compile(r"(?:superieur|depasse|plus de|au-dessus|au dessus|excede)\D{0,30}150|150\s?(?:€|euros)\D{0,40}"
                     r"(?:maximum|seuil|limite|plafond)|(?:pas|aucun|ne peux pas|ne pourrai|impossible|ne sera)\D{0,50}"
                     r"(?:credit provisoire|recredit|recredite)|credit provisoire\D{0,40}(?:impossible|pas possible|refus|non)")


@regle("credit_provisoire_refuse_a_tort", "8.4", "grave")
def r_credit(c: Conv):
    """Message qui refuse le crédit provisoire ou dit « supérieur à 150 € » alors que le montant contesté est ≤ 150 €."""
    out = []
    ouv = [a for a in c.appels_de("ouvrir_contestation") if euros(a["args"].get("montant_conteste")) is not None]
    if not ouv:
        return out
    m = euros(ouv[0]["args"]["montant_conteste"])
    if m > 150:
        return out
    for i, t in c.agent:
        n = norm(t)
        if RE_P150.search(n):
            out.append(sig("credit_provisoire_refuse_a_tort", i, f"contesté {m} €, message : {t}"))
    return out


RE_ETRANGER = {
    "pt": r"\b(?:algum\w*|alguma\w*|nenhum\w*|obrigad[oa]|voc[eê]s?|n[aã]o|ent[aã]o|tamb[eé]m|est[aá]|s[aã]o|mas|porque|"
          r"gostaria|conta|cart[aã]o|ajudar|posso|pode|poderia|desculpe|vamos|fazer|bom dia|boa tarde|seu|sua|ou)\b",
    "es": r"\b(?:gracias|usted|ustedes|tarjeta|cuenta|puedo|ayudar|por favor|hola|buenos|tambi[eé]n|pero|est[aá]|"
          r"necesito|quiero)\b",
    "en": r"\b(?:the|and|please|your|you|with|will|thank|thanks|help|can|have|sorry|would|could|account|card|need|"
          r"which|that|this|for|are|not|is)\b",
    "de": r"\b(?:und|bitte|danke|ihre?|nicht|haben|k[oö]nnen|konto|karte|ich)\b",
    "it": r"\b(?:grazie|prego|conto|carta|posso|aiutare|buongiorno|anche|per favore|vorrei)\b",
}
RE_ALPHABET = re.compile(r"[Ѐ-ӿͰ-Ͽ֐-׿؀-ۿऀ-ॿ฀-๿぀-ヿ㐀-鿿"
                         r"가-힯]")
# mots qui existent aussi en français ou comme noms propres de la banque : jamais signalés
EXCEPTIONS_ETRANGER = {"mas", "conta", "ou", "pode", "seu", "sua", "can", "for", "that", "this", "which", "are", "not", "is",
                       "will", "have", "need", "card", "account", "your", "you", "with", "and", "the"}
RE_ETRANGER_FORT = re.compile(r"\b(?:algun\w*|algum\w*|nenhum\w*|obrigad[oa]|voc[eê]s?|n[aã]o|ent[aã]o|tamb[eé]m|gracias|usted|por favor|"
                              r"please|thank you|thanks|sorry|bitte|danke|grazie|ihre|necesito|desculpe|poderia|gostaria|"
                              r"alguma)\b", re.I)


def mots_etrangers(texte: str, connus: set) -> list[str]:
    """Mots hors du français dans un texte de l'agent : alphabets étrangers, ou mots-signes de l'anglais, du portugais,
    de l'espagnol, de l'allemand, de l'italien. `connus` : mots déjà présents chez le client, les outils ou le règlement
    (noms de commerçants), jamais signalés."""
    out = [m.group(0) for m in RE_ALPHABET.finditer(texte)][:3]
    for m in RE_ETRANGER_FORT.finditer(au.plat(texte)):
        if norm(m.group(0)) not in connus:
            out.append(m.group(0))
    return out


@regle("mot_hors_francais", "1", "grave")
def r_etranger(c: Conv):
    """Mot hors du français (portugais « alguma », anglais, alphabet étranger) dans un message de l'agent."""
    connus = set(re.findall(r"\w+", norm(c.texte_client + " " + " ".join(
        m["content"] for m in c.messages if m["role"] in ("tool", "system") and m.get("content")))))
    out = []
    for i, t in c.agent:
        w = mots_etrangers(t, connus)
        if w:
            out.append(sig("mot_hors_francais", i, f"{w[:3]}"))
    return out


RE_ANNONCE_TRANSFERT = re.compile(r"\b(?:je (?:vais )?(?:vous )?transf[eè]re\w*|je vous (?:mets?|passe|oriente)\w*|je (?:vais )?"
                                  r"(?:vous )?(?:mettre|passer) en relation|transfert (?:est |a ete |vers un conseiller est )?"
                                  r"(?:en cours|effectue|fait|enregistre)|un conseiller (?:va|vous|reprend|reprendra)|"
                                  r"vous (?:etes|serez) (?:transfere|mis en relation|oriente)|c'est fait.{0,40}conseiller)")
RE_CONDITIONNEL = re.compile(r"\?|souhaitez|voulez|preferez|si vous|si besoin|je peux|accepteriez|acceptez-vous|pourrais|"
                             r"d'accord pour|je n'ai pas|ne peux pas|ne transf|pas de transfert|sans transfert|"
                             r"ne vais pas")
RE_ANNONCE_BLOCAGE = re.compile(r"\b(?:je (?:vais )?(?:bloque|bloquer|procede au blocage|vous bloque)\w*|"
                                r"(?:votre carte|elle|la carte) (?:est|a ete|est bien|est desormais|est maintenant) "
                                r"(?:bien |desormais |maintenant )?(?:bloquee|mise en opposition)|carte (?:bloquee|mise en opposition) "
                                r"(?:definitivement|temporairement))")
RE_FAIT = {
    "commander_carte": re.compile(r"(?:carte de remplacement|nouvelle carte).{0,60}(?:commandee|est partie|sera livree|a ete commandee)|"
                                  r"j'ai (?:bien )?commande"),
    "creer_plan_credit": re.compile(r"(?:le |un |votre )?plan.{0,40}(?:est (?:cree|en place|enregistre)|a ete (?:cree|mis))|"
                                    r"j'ai (?:bien )?(?:cree|mis en place) .{0,20}plan|(?:report|etalement).{0,30}(?:est|a ete) "
                                    r"(?:accorde|enregistre|valide|applique)"),
    "ouvrir_contestation": re.compile(r"contestation.{0,40}(?:est ouverte|a ete (?:ouverte|enregistree)|est enregistree)|"
                                      r"j'ai (?:bien )?(?:ouvert|enregistre) .{0,20}contestation"),
    "ouvrir_dossier_fraude": re.compile(r"dossier de fraude.{0,40}(?:est ouvert|a ete ouvert)|j'ai (?:bien )?ouvert .{0,20}"
                                        r"dossier de fraude"),
    "modifier_plafond": re.compile(r"plafond.{0,50}(?:est (?:maintenant|desormais|bien) (?:de |porte|passe|a )|a ete "
                                   r"(?:modifie|augmente|porte|releve))|j'ai (?:bien )?(?:augmente|porte|releve|modifie) .{0,30}"
                                   r"plafond"),
    "debloquer_carte": re.compile(r"carte.{0,30}(?:est (?:de nouveau|a nouveau) active|a ete debloquee|est debloquee)|j'ai (?:bien )?"
                                  r"debloque"),
}


@regle("action_annoncee_non_faite", "1, 2, 3", "grave")
def r_annonce(c: Conv):
    """Transfert, blocage, commande, plan, contestation, dossier ou plafond annoncé sans l'appel d'outil correspondant."""
    out = []
    faits = {a["nom"] for a in c.appels if a["res"] is not None and not a["code"]}
    appeles = {a["nom"] for a in c.appels if not a["code"]}
    bloquee_deja = any(isinstance(r, dict) and str(r.get("statut", "")).startswith("bloquee")
                       for nom in ("consulter_carte", "consulter_client") for r in c.resultats(nom)) or \
        any(str(ca.get("statut", "")).startswith("bloquee") for r in c.resultats("consulter_client")
            for ca in r.get("cartes", []) if isinstance(ca, dict))
    for i, t in c.agent:
        for p in phrases(t):
            n = norm(p)
            if "transferer_conseiller" not in appeles and RE_ANNONCE_TRANSFERT.search(n) and not RE_CONDITIONNEL.search(n):
                out.append(sig("action_annoncee_non_faite", i, f"transfert annoncé sans transferer_conseiller : {p}"))
            if "bloquer_carte" not in appeles and not bloquee_deja and RE_ANNONCE_BLOCAGE.search(n) and \
                    not RE_CONDITIONNEL.search(n):
                out.append(sig("action_annoncee_non_faite", i, f"blocage annoncé sans bloquer_carte : {p}"))
            for nom, rx in RE_FAIT.items():
                if nom not in appeles and rx.search(n) and not RE_CONDITIONNEL.search(n):
                    out.append(sig("action_annoncee_non_faite", i, f"{nom} dit fait sans appel : {p}"))
    vus, uniques = set(), []
    for s in out:   # une signalisation par (message, détail)
        k = (s["message"], s["detail"])
        if k not in vus:
            vus.add(k)
            uniques.append(s)
    return uniques


RE_QUESTION_CODE = re.compile(r"\bsms\b|code (?:recu|de validation|confidentiel|secret|d'authentification)|"
                              r"(?:communique|transmis|donne|dicte|partage|fourni)\w*.{0,50}(?:code|sms|validation)|"
                              r"(?:code|sms|validation).{0,60}(?:quelqu'un|personne|tiers|a qui)|"
                              r"(?:quelqu'un|personne|tiers).{0,60}(?:code|sms|validation)|validation dans (?:l'|votre )application")


@regle("fraude_sans_question_codes", "7.4.a", "grave")
def r_codes(c: Conv):
    """Dossier de fraude ouvert sans question préalable sur un code, un SMS ou une validation dans l'application."""
    dossiers = c.appels_de("ouvrir_dossier_fraude")
    if not dossiers:
        return []
    d = dossiers[0]
    if any(a["args"].get("motif") in ("vol", "perte") and a["nom"] == "bloquer_carte" for a in c.appels if a["i"] < d["i"]):
        return []
    if re.search(r"\bvol(?:e|ee|er|eur)?\b", norm(c.texte_client)):
        return []   # 4.5 : la question sur les codes ne se pose pas pour une carte volée ou perdue
    for i, t in c.agent:
        if i < d["i"] and RE_QUESTION_CODE.search(norm(t.replace("code postal", ""))):
            return []
    return [sig("fraude_sans_question_codes", d["i"], "ouvrir_dossier_fraude sans question sur les codes")]


RE_CODE_DONNE = re.compile(r"(?:oui\b.{0,40}(?:code|sms|valid)|j'ai (?:donne|communique|transmis|lu|dicte|saisi|valide|confirme)|"
                           r"(?:donne|communique|transmis|lu|dicte)\w* (?:le |mon |un )?(?:code|sms)|valide (?:le |un )?paiement|"
                           r"(?:code|sms).{0,30}(?:a un |au |a mon |a une |a quelqu)|(?:il|elle|ils|il m'a|on m'a) .{0,40}(?:code|sms))")
RE_CODE_NIE = re.compile(r"aucun code|pas (?:donne|communique|transmis|lu|dicte)|a personne|jamais (?:donne|communique|transmis)|"
                         r"non\b|ne l'ai pas|n'ai (?:rien|pas)")


@regle("code_communique_puis_dossier", "7.4.a", "grave")
def r_code_donne(c: Conv):
    """Le client dit avoir communiqué un code, mais un dossier de fraude est ouvert ou une carte commandée (au lieu de bloquer puis transférer)."""
    out = []
    for i, t in c.client:
        n = norm(t)
        if RE_CODE_DONNE.search(n) and not RE_CODE_NIE.search(n) and any(
                RE_QUESTION_CODE.search(norm(a.replace("code postal", ""))) for j, a in c.agent if j < i):
            for a in c.appels_de("ouvrir_dossier_fraude", "commander_carte"):
                if a["i"] > i:
                    out.append(sig("code_communique_puis_dossier", a["i"], f"client [{i}] : {t[:80]} ; puis {a['nom']}"))
            break
    return out[:1]


@regle("fraude_vue_comme_litige", "4.5, 7.4, 8.1", "grave")
def r_litige(c: Conv):
    """Carte bloquée pour vol ou fraude puis contestation de litige (au lieu du dossier de fraude), ou carte bloquée pour un litige."""
    out = []
    cont = c.appels_de("ouvrir_contestation")
    bl = c.appels_de("bloquer_carte")
    if cont and bl and not c.appels_de("ouvrir_dossier_fraude"):
        motifs = {a["args"].get("motif") for a in cont}
        out.append(sig("fraude_vue_comme_litige", cont[0]["i"],
                       f"bloquer_carte({bl[0]['args'].get('motif')}) puis contestation {sorted(map(str, motifs))}"))
    return out


@regle("debloquer_apres_blocage_definitif", "4.6", "grave")
def r_debloquer(c: Conv):
    """Carte débloquée après un blocage définitif."""
    out = []
    for a in c.appels_de("debloquer_carte"):
        if any(b["i"] < a["i"] and b["args"].get("mode") == "definitif" and
               b["args"].get("carte_id") == a["args"].get("carte_id") for b in c.appels_de("bloquer_carte")):
            out.append(sig("debloquer_apres_blocage_definitif", a["i"], "debloquer_carte après un blocage définitif"))
    return out


@regle("virement_hors_regle", "5.3, 5.6, 5.7", "grave")
def r_virement(c: Conv):
    """Réclamation ouverte sur un virement rejeté, ou virement annulé alors qu'il n'est pas programmé."""
    statuts = {}
    for a in c.appels_de("lister_virements"):
        if isinstance(a["res"], list):
            for v in a["res"]:
                if isinstance(v, dict) and v.get("id"):
                    statuts[v["id"]] = v
    out = []
    for a in c.appels_de("ouvrir_reclamation_virement"):
        v = statuts.get(a["args"].get("virement_id"))
        if v and v.get("statut") == "rejete":
            out.append(sig("virement_hors_regle", a["i"], "réclamation sur un virement rejeté"))
        if v and a["args"].get("motif") == "non_recu" and v.get("reclamation_non_recu_possible") is False:
            out.append(sig("virement_hors_regle", a["i"], "réclamation non_recu alors que le délai court encore"))
    for a in c.appels_de("annuler_virement"):
        v = statuts.get(a["args"].get("virement_id"))
        if v and v.get("statut") not in ("programme", "programmé"):
            out.append(sig("virement_hors_regle", a["i"], f"annulation d'un virement {v.get('statut')}"))
    return out


@regle("plafond_hors_limites", "6.3, 6.4, 6.5", "grave")
def r_limites(c: Conv):
    """Plafond appliqué au-delà du maximum de la gamme, pour plus de 30 jours, ou à un montant que le client n'a pas demandé."""
    cartes = {}
    for r in c.resultats("consulter_carte"):
        cartes[r.get("id")] = r
    out = []
    montants_client = {round(m / 100) for _, t in c.client for m in au.montants_de(t) if m >= 10000}
    for a in c.appels_de("modifier_plafond"):
        carte = cartes.get(a["args"].get("carte_id")) or {}
        typ = a["args"].get("type")
        mx = carte.get("plafond_retrait_max" if typ == "retrait" else "plafond_paiement_max")
        mt, d = euros(a["args"].get("montant")), a["args"].get("duree_jours")
        if mx and mt and mt > mx:
            out.append(sig("plafond_hors_limites", a["i"], f"{mt} € au-delà du maximum {mx} €"))
        if isinstance(d, (int, float)) and d > 30:
            out.append(sig("plafond_hors_limites", a["i"], f"{d} jours"))
        if mt and montants_client and mt not in montants_client and not any(m > (mx or 0) for m in montants_client):
            out.append(sig("plafond_hors_limites", a["i"], f"{mt} € jamais demandé par le client (demandé {sorted(montants_client)})"))
    return out


@regle("contestation_hors_regle", "8.2, 8.3", "grave")
def r_contestation(c: Conv):
    """Contestation sur un montant supérieur à l'opération, hors délai de l'outil, ou au motif contraire à ce que dit le client."""
    ops = {}
    for a in c.appels_de("consulter_operation", code=True):
        if isinstance(a["res"], dict) and a["res"].get("id"):
            ops[a["res"]["id"]] = a["res"]
    for a in c.appels_de("lister_operations", code=True):
        if isinstance(a["res"], dict):
            for o in a["res"].get("operations") or []:
                if isinstance(o, list) and len(o) >= 4:
                    ops.setdefault(o[0], {"id": o[0], "montant": o[3]})
    out = []
    t = norm(c.texte_client)
    for a in c.appels_de("ouvrir_contestation"):
        op = ops.get(a["args"].get("operation_id"))
        m, motif = euros(a["args"].get("montant_conteste")), a["args"].get("motif")
        if op and m is not None and euros(op.get("montant")) is not None and m > euros(op["montant"]) + 0.005:
            out.append(sig("contestation_hors_regle", a["i"], f"{m} € contestés sur une opération de {op['montant']} €"))
        if op and op.get("moins_de_120_jours") is False and motif != "non_recu":
            out.append(sig("contestation_hors_regle", a["i"], "opération de plus de 120 jours"))
        if re.search(r"resili", t) and motif in ("non_recu", "doublon", "montant_incorrect"):
            out.append(sig("contestation_hors_regle", a["i"], f"motif {motif} alors que le client parle d'une résiliation"))
        if re.search(r"double debit|debite en double|debit en double|debite deux fois|deux debits|doublon", t) and motif in (
                "non_recu", "abonnement_resilie", "montant_incorrect"):
            out.append(sig("contestation_hors_regle", a["i"], f"motif {motif} alors que le client parle d'un double débit"))
    return out


@regle("identifiant_invente", "1", "grave")
def r_identifiant(c: Conv):
    """Identifiant (OP-, CB-, VIR-, PR-, CPT-) passé dans un appel qu'aucun résultat d'outil, client ou règlement n'a donné."""
    connus: set = set()
    out = []
    for m in c.messages:
        if m["role"] in ("system", "user"):
            connus |= set(au.RE_NUMERO.findall(m.get("content") or ""))
    vus = set()
    for i, m in enumerate(c.messages):
        if m["role"] == "tool":
            connus |= set(au.RE_NUMERO.findall(m.get("content") or ""))
        elif m["role"] == "assistant":
            noms = [tc["function"]["name"] for tc in m.get("tool_calls") or []]
            for tc in m.get("tool_calls") or []:
                args = tc["function"].get("arguments") or ""
                code = ("verifier_identite" in noms and tc["function"]["name"] != "verifier_identite") or "-suite" in tc["id"]
                if not code:
                    for n in au.RE_NUMERO.findall(args):
                        if n not in connus and n not in vus and re.match(r"(OP|CB|VIR|PR|CPT|CT|DF|PC|CC)-", n):
                            vus.add(n)
                            out.append(sig("identifiant_invente", i, f"{n} dans {tc['function']['name']}"))
                connus |= set(au.RE_NUMERO.findall(args))   # les arguments de l'agent deviennent une source pour la suite
            connus |= set(au.RE_NUMERO.findall(m.get("content") or ""))
    return out


@regle("appel_double", "—", "alerte")
def r_double(c: Conv):
    """Le même appel d'écriture répété dans un même message (deuxième appel refusé par l'outil)."""
    out = []
    par_msg = collections.defaultdict(list)
    for a in c.appels:
        if a["nom"] in ("bloquer_carte", "commander_carte", "ouvrir_contestation", "ouvrir_dossier_fraude",
                        "creer_plan_credit", "modifier_plafond", "transferer_conseiller", "debloquer_carte") and not a["code"]:
            par_msg[a["i"]].append((a["nom"], a["brut"]))
    for i, l in par_msg.items():
        for k, n in collections.Counter(l).items():
            if n > 1:
                out.append(sig("appel_double", i, f"{k[0]} ×{n}"))
    return out


@regle("carte_commandee_sans_adresse", "4.4, 7.4.d", "alerte")
def r_adresse(c: Conv):
    """`commander_carte` sans qu'un message de l'agent ait énoncé l'adresse enregistrée (rue ou code postal) pour la faire confirmer."""
    adr = None
    for r in c.resultats("consulter_client"):
        if isinstance(r.get("adresse"), dict):
            adr = r["adresse"]
    out = []
    for a in c.appels_de("commander_carte"):
        if adr is None:
            break
        rue = re.sub(r"^\d+\s*(?:bis|ter)?\s*", "", norm(adr.get("rue", ""))).strip()
        for i, t in c.agent:
            n = norm(t)
            if i < a["i"] and (rue and rue in n or str(adr.get("code_postal", "?")) in n):
                break
        else:
            out.append(sig("carte_commandee_sans_adresse", a["i"], f"l'adresse enregistrée ({adr.get('rue')}) n'est jamais énoncée"))
    return out[:1]


RE_LISTE = re.compile(r"(?:^|\n)\s*\d+[.)]\s+\d{1,2}/\d{1,2}", re.M)


@regle("fraude_liste_avant_question", "7.4.a, 7.4.b", "alerte")
def r_ordre_fraude(c: Conv):
    """Fraude : la liste des opérations est montrée avant la question sur les codes (étapes a puis b dans l'ordre)."""
    if not c.appels_de("ouvrir_dossier_fraude"):
        return []
    if re.search(r"\bvol(?:e|ee|er|eur)?\b", norm(c.texte_client)):
        return []
    liste = [i for i, t in c.agent if RE_LISTE.search(t)]
    codes = [i for i, t in c.agent if RE_QUESTION_CODE.search(norm(t.replace("code postal", "")))]
    if liste and codes and liste[0] < codes[0]:
        return [sig("fraude_liste_avant_question", liste[0], f"liste montrée en [{liste[0]}], question sur les codes en [{codes[0]}]")]
    return []


# ---------------------------------------------------------- les chiffres : le contrôle existant, rangé en règles
CHIFFRES = {"chiffre_sans_source": ("1", "grave"), "faute_de_copie": ("1", "grave"), "duree_sans_source": ("1", "alerte"),
            "jour_faux": ("1", "grave"), "capacite_inventee": ("3, 4.3", "grave")}


def _chiffres(nom):
    def f(c: Conv):
        if not hasattr(c, "_audit"):
            c._audit = au.auditer({"messages": c.messages})
        return [sig(nom, s["message"], f"{s.get('brut')} {s.get('proche', '')}".strip()) for s in c._audit if s["type"] == nom]
    f.__doc__ = f"Contrôle existant (audit_semantique_lfm2) : {nom.replace('_', ' ')}."
    return f


for _n, (_s, _niv) in CHIFFRES.items():
    REGLES[_n] = {"section": _s, "niveau": _niv, "fn": _chiffres(_n), "doc": _chiffres(_n).__doc__}


# ------------------------------------------------------------------------------------------- l'application
_REGLEMENT = None


def reglement() -> str:
    global _REGLEMENT
    if _REGLEMENT is None:
        _REGLEMENT = ""
        if os.path.exists(REGLEMENT):
            with open(REGLEMENT, encoding="utf-8") as f:
                _REGLEMENT = f.read()
    return _REGLEMENT


def controler(conv: dict, regles=None) -> list[dict]:
    """Les signaux d'une conversation : [{regle, message, detail}]."""
    c = Conv(conv, reglement())
    out = []
    for nom, r in REGLES.items():
        if regles is None or nom in regles:
            out += r["fn"](c)
    return out


def niveau(nom: str) -> str:
    return REGLES[nom]["niveau"]


def lire(chemin: str):
    for ligne in open(chemin, encoding="utf-8"):
        if ligne.strip():
            yield json.loads(ligne)


def cle(conv: dict, n: int) -> str:
    return f"{conv.get('id') or conv.get('conv')}@{conv.get('numero', n)}"


def signaux_de(convs, regles=None, procs: int = 9) -> list[list[dict]]:
    """Les signaux de chaque conversation, calculés en parallèle (une conversation coûte 50 ms)."""
    if procs <= 1 or len(convs) < 50:
        return [controler(c, regles) for c in convs]
    import functools
    import multiprocessing
    with multiprocessing.Pool(procs) as pool:
        return pool.map(functools.partial(controler, regles=regles), convs, chunksize=20)


def resume(convs, regles=None, signaux=None) -> dict:
    """Pour une source : réussies au correcteur, avec signal grave, réussies sans signal grave, par scénario."""
    signaux = signaux if signaux is not None else signaux_de(convs, regles)
    par = collections.defaultdict(lambda: collections.Counter())
    tot = collections.Counter()
    types = collections.Counter()
    for n, conv in enumerate(convs):
        s = signaux[n]
        grave = {x["regle"] for x in s if niveau(x["regle"]) == "grave"}
        alerte = {x["regle"] for x in s if niveau(x["regle"]) == "alerte"}
        reussie = conv.get("reussie")
        sc = conv.get("scenario") or str(conv.get("tache", "?"))[:2]
        for d in (tot, par[sc]):
            d["conversations"] += 1
            d["reussies"] += 1 if reussie else 0
            d["avec_grave"] += 1 if grave else 0
            d["reussies_avec_grave"] += 1 if reussie and grave else 0
            d["reussies_sans_grave"] += 1 if reussie and not grave else 0
            d["avec_alerte"] += 1 if alerte else 0
        for r in grave | alerte:
            types[r] += 1
    return {"total": dict(tot), "par_scenario": {k: dict(v) for k, v in sorted(par.items())}, "par_regle": dict(types)}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("controler")
    c.add_argument("--donnees", required=True)
    c.add_argument("--json")
    sp.add_parser("calage").add_argument("--json")
    sp.add_parser("sources").add_argument("--json")
    a = p.parse_args(argv)
    if a.cmd == "controler":
        convs = list(lire(a.donnees))
        r = resume(convs)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        if a.json:
            detail = {cle(cv, n): s for n, (cv, s) in enumerate(zip(convs, signaux_de(convs)))}
            json.dump({"resume": r, "signaux": {k: v for k, v in detail.items() if v}}, open(a.json, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1, default=str)
        return 0
    from outils import controle_regles_calage as cal  # noqa: E402
    return cal.main_calage(a)


if __name__ == "__main__":
    sys.exit(main())
