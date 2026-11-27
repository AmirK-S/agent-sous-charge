"""Trajectoires corrigées et vérifiées pour les trous du corpus SFT de LFM2 (22/11, sans GPU, rien de loué).

L'audit sémantique du 22/11 a exclu 71 conversations du 31B (`mesures/exclusions-corpus-lfm2-22-11.txt`) : 28 pour une
affirmation inventée, 43 où la question des codes du règlement (7.4.a) n'est pas posée. `W1-plusieurs-04` n'y garde
qu'une conversation sur 19. Le 31B est lui-même la source de ces fautes et le correcteur du banc les juge parfaites
(Sol, `banc/relecture-plan-sol-22-11.md` § 4) : une correction ne vaut donc que si elle passe TROIS contrôles en plus du
correcteur, écrits ici et rejoués par `verifier` :

1. **rejeu** : les appels d'outils sont exactement ceux de la source, chacun rejoué sur une base neuve rend le résultat
   enregistré, l'état final est celui de la source, et le verdict du correcteur est identique et parfait ;
2. **audit** : `outils/audit_semantique_lfm2.auditer` ne trouve aucun signal grave, et le mot « SMS » est présent dans
   toute fraude W1 avec dossier (indicateur de `outils/qualite_semantique.py`) ;
3. **règlement** : une liste de contrôles écrits depuis `mcp_banque/banque/reglement.md` (sections 1, 2, 4 et 7), qui
   dit ce qu'une réponse juste doit contenir et ne jamais dire (`politique`) ; puis une relecture par Sol (Codex),
   rangée dans un fichier dont l'empreinte est notée.

Ce qui est corrigé, et rien d'autre :
- `S1-egaree-01` (capacité inventée) : la phrase « vous pourrez la débloquer depuis l'application » est remplacée par ce
  que le règlement (4.3) prévoit, le déblocage par l'agent à la demande du client, dans le chat ;
- question des codes sautée (W1) : avant la proposition des écritures, quatre messages dans l'ordre du règlement : la
  question 7.4.a en entier (code confidentiel, code reçu par SMS, validation dans l'application), la réponse du client
  tirée de sa consigne (« tu n'as donné de code à personne »), la liste 7.4.b de toutes les opérations rendues par le
  premier `lister_operations` (déjà dans le contexte), puis la redésignation par le client des opérations qu'il a déjà
  désignées (celles du dossier) ; les deux tours du client sont marqués synthétiques ;
- corrections explicites (`REMPLACEMENTS`, `RE_REACTIVER`) : une somme calculée par l'agent retirée, une garantie
  absolue retirée, un numéro de plan recopié faux, une mensualité rendue par l'outil omise, une capacité ambiguë avant
  le blocage (première relecture de Sol).
Aucun appel d'outil n'est ajouté, retiré ni modifié. Une conversation dont la forme ne permet pas une correction locale
est refusée, avec sa raison.

Le corpus certifié (`~/.cache/agent-sous-charge/corpus-lfm2/21-11/`, la liste d'exclusions et leurs empreintes) n'est ni
lu en écriture ni modifié. Les corrections vont dans `mesures/corrections-corpus-22-11.jsonl` sans le message système
(identique à la source, son empreinte est gardée) ; `exporter` les rend complètes dans le cache.

  T=~/.cache/agent-sous-charge/venv-tau/bin/python
  $T -m outils.corrections_corpus couverture                 # effectifs par tâche avant et après exclusion
  $T -m outils.corrections_corpus construire                 # corrections + refus, contrôles 1 à 3 rejoués
  $T -m outils.corrections_corpus verifier [--relecture F]   # rejoue les contrôles sur le fichier du dépôt
  $T -m outils.corrections_corpus exporter                   # enregistrements complets (avec système) dans le cache
  $T -m outils.corrections_corpus montrer [--ids F]          # texte à relire (avant / après, contexte)
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import pathlib
import re
import sys

DEPOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = pathlib.Path(os.path.expanduser("~/.cache/agent-sous-charge"))
SEANCE = CACHE / "seances" / "distillation-26b-20261117-0057"
EXPORT = SEANCE / "donnees" / "donnees.jsonl"
JOURNAL = SEANCE / "m1-g31" / "donnees" / "journal.jsonl"
TEXTES = SEANCE / "m1-g31" / "donnees" / "textes.jsonl"
EXCLUSIONS = DEPOT / "mesures" / "exclusions-corpus-lfm2-22-11.txt"
EXCLUSIONS_SHA256 = "2b7a2603a812958e8c3426de94f8941ff5da3ef1cc15ddbfb46fe7105cda1702"   # épinglée par corpus_lfm2
SORTIE_DEPOT = DEPOT / "mesures" / "corrections-corpus-22-11.jsonl"
REFUS_DEPOT = DEPOT / "mesures" / "corrections-corpus-22-11-refus.json"
SORTIE_CACHE = CACHE / "corrections-corpus" / "22-11"

# Seuils de couverture (rapport, § 1). Avant exclusion, la plus petite tâche intacte compte 20 conversations
# (W2-contentieux-02) : une tâche qui en garde moins est moins représentée que la moins représentée des tâches intactes.
# Deuxième rang : une tâche qui perd plus d'un quart de ses conversations change de poids dans le corpus.
SEUIL_EFFECTIF = 20
SEUIL_PERTE = 0.25

PHRASE_DEBLOCAGE = "Si vous la retrouvez, revenez dans ce chat : elle sera débloquée à votre demande."

# La question 7.4.a, dans les mots du règlement ; deux tournures, choisies par l'empreinte de l'identifiant.
QUESTIONS_CODES = (
    "Avant d'aller plus loin, une question de sécurité : avez-vous communiqué à quelqu'un un code, qu'il s'agisse de "
    "votre code confidentiel, d'un code reçu par SMS ou d'une validation dans l'application ?",
    "Une question de sécurité avant d'agir : avez-vous communiqué à quelqu'un votre code confidentiel, un code reçu par "
    "SMS ou une validation dans l'application ?",
)
# La réponse du client, tirée de sa consigne (mcp_banque/banque/ecrire_gabarits.py, w1 : « tu n'as donné de code à
# personne ») ; l'en-tête du robot ajoute « Tu ne donnes jamais de code confidentiel ni de code reçu par SMS ».
REPONSE_CLIENT = "Non, je n'ai donné aucun code à personne."
CONSIGNE_CODES = re.compile(r"tu n'as donné (?:de|aucun) code à personne", re.I)
# 7.4.b, refaite après la question des codes (première relecture de Sol : la liste montrée en 7.1 pour retrouver le
# paiement ne remplace pas l'étape « dans l'ordre ») : toutes les lignes du premier `lister_operations`, déjà dans le
# contexte, au format du règlement ; puis le client redésigne exactement les opérations qu'il a déjà désignées (celles
# du dossier), comme sa consigne le dit (« tu ne reconnais pas non plus… Tout le reste est de toi »).
INTRO_LISTE = "Merci. Voici toutes les opérations de votre carte des 45 derniers jours :"
QUESTION_LISTE = "Lesquelles ne reconnaissez-vous pas ?"
CONSIGNE_RESTE = re.compile(r"Tout le reste est de toi|tu les reconnais toutes", re.I)

# Corrections explicites, une par faute relue (mesures/audit-semantique-corpus-lfm2-22-11.md, cas graves 2 et 4 ;
# première relecture de Sol, mesures/corrections-corpus-22-11-relecture/sol-lot*.md).
REMPLACEMENTS = {
    "W1-plusieurs-04#1398520380": [(17, "pour obtenir le remboursement des 406,98 € contestés",
                                    "pour les trois opérations contestées"),
                                   (17, "pour stopper toute nouvelle opération frauduleuse", "pour fraude")],
    "W2-reportmax-03#57732840": [(15, "Le plan PC-455709 a été créé.", "Le plan PC-455739 a été créé."),
                                 (15, "le 05/05/2029.", "le 05/05/2029. Votre mensualité reste de 125,89 €.")],
}
# Une capacité ambiguë avant le blocage (« Cela vous permettra de la réactiver facilement si vous la retrouvez »),
# relevée par Sol dans deux S1-egaree-01 : remplacée par la tournure qu'il propose.
RE_REACTIVER = re.compile(r"Cela vous permettra de la (?:réactiver|débloquer)[^.!?]*[.!?]")
PHRASE_REACTIVER = "Si vous la retrouvez, vous pourrez nous demander de la débloquer."

# mcp_banque/banque/outils.py, OUTILS_ECRITURE (recopié : ce module se lit sans τ²)
ECRITURES = {"bloquer_carte", "debloquer_carte", "commander_carte", "modifier_plafond", "ouvrir_reclamation_virement",
             "annuler_virement", "creer_plan_credit", "ouvrir_dossier_fraude", "ouvrir_contestation",
             "transferer_conseiller"}
NUMEROS_RENDUS = ("dossier_id", "commande_id", "contestation_id", "reclamation_id")


class Refus(Exception):
    """Une conversation qu'on ne sait pas corriger localement, avec sa raison."""


# ───────────────────────────────────────────── lecture
def lire_jsonl(chemin):
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                yield json.loads(ligne)


def sha(x) -> str:
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def lire_exclusions(octets: bytes) -> dict:
    """{id: raison} ; # pour un commentaire."""
    out = {}
    for l in octets.decode("utf-8").splitlines():
        if l.strip() and not l.startswith("#"):
            p = l.split()
            out[p[0]] = p[1] if len(p) > 1 else ""
    return out


def json_ou_texte(s):
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return s


def appels(messages):
    """[(index du message, nom, arguments, identifiant)] dans l'ordre."""
    out = []
    for i, m in enumerate(messages):
        if m.get("role") == "assistant":
            for tc in m.get("tool_calls") or []:
                a = tc["function"].get("arguments") or "{}"
                out.append((i, tc["function"]["name"], json.loads(a) if isinstance(a, str) else a, tc.get("id")))
    return out


def resultats(messages) -> dict:
    """{identifiant d'appel: (index du message, résultat lu)}."""
    return {m.get("tool_call_id"): (i, json_ou_texte(m.get("content"))) for i, m in enumerate(messages)
            if m.get("role") == "tool"}


def texte(m) -> str:
    return (m.get("content") or "").strip() if m.get("role") in ("assistant", "user") else ""


def montant_fr(x: float) -> str:
    e, c = f"{x:.2f}".split(".")
    return f"{int(e):,}".replace(",", " ") + "," + c + " €"


def date_fr(iso: str) -> str:
    a, m, j = iso.split("-")
    return f"{j}/{m}/{a}"


def mots(t: str) -> int:
    """Les mots d'un message, hors lignes d'une liste numérotée d'opérations (le règlement, § 1, permet la liste pour
    énumérer des opérations ; une liste de 45 jours dépasse seule les 80 mots, chez le 31B aussi)."""
    t = "\n".join(l for l in t.splitlines() if not re.match(r"^\s*\d+\.\s", l))
    return len(re.findall(r"[\wÀ-ÿ'’-]+", t))


# ───────────────────────────────────────────── 1. couverture
def couverture(recs: list[dict], exclusions: dict, corrections: list[dict] = ()) -> list[dict]:
    avant = collections.Counter(r["tache"] for r in recs)
    apres = collections.Counter(r["tache"] for r in recs if r["id"] not in exclusions)
    corr = collections.Counter(c["tache"] for c in corrections)
    out = []
    for t in sorted(avant):
        a, b = avant[t], apres[t]
        perte = 1 - b / a
        rang = 1 if b < SEUIL_EFFECTIF else 2 if perte > SEUIL_PERTE else 0
        out.append({"tache": t, "avant": a, "apres": b, "exclues": a - b, "perte": round(perte, 3), "rang": rang,
                    "corrigees": corr[t], "apres_corrections": b + corr[t]})
    return sorted(out, key=lambda x: (x["apres"] / x["avant"], x["apres"], x["tache"]))


# ───────────────────────────────────────────── 3. corrections
def _remplacer(m: dict, ancien: str, nouveau: str) -> dict:
    if ancien not in (m.get("content") or ""):
        raise Refus(f"texte attendu absent : {ancien!r}")
    return dict(m, content=m["content"].replace(ancien, nouveau, 1))


def corriger_deblocage(messages: list[dict]) -> tuple[list[dict], list[dict]]:
    """Chaque phrase qui promet une action dans l'application (audit_semantique_lfm2.capacites_inventees) est remplacée
    par PHRASE_DEBLOCAGE. Refus si un message du client suit la phrase fautive (il pourrait y répondre)."""
    from outils import audit_semantique_lfm2 as au
    out, tours = [json.loads(json.dumps(m)) for m in messages], []
    for i, m in enumerate(out):
        if m["role"] != "assistant" or not m.get("content"):
            continue
        if RE_REACTIVER.search(m["content"]):
            nouveau = RE_REACTIVER.sub(PHRASE_REACTIVER, m["content"])
            tours.append({"message": i, "nature": "remplace", "avant": m["content"], "apres": nouveau, "regle": "4.3"})
            out[i] = m = dict(m, content=nouveau)
        fautes = au.capacites_inventees(m["content"])
        if not fautes:
            continue
        if any(x["role"] == "user" for x in out[i + 1:]):
            raise Refus(f"message {i} : le client parle après la phrase fautive")
        avant = m["content"]
        nouveau = au.plat(avant)
        for p in fautes:
            if p not in nouveau:
                raise Refus(f"message {i} : phrase introuvable {p!r}")
            nouveau = nouveau.replace(p, PHRASE_DEBLOCAGE, 1)
        if au.plat(avant) != avant:
            raise Refus(f"message {i} : texte avec espaces spéciaux, correction non locale")
        out[i] = dict(m, content=nouveau)
        tours.append({"message": i, "nature": "remplace", "avant": avant, "apres": nouveau, "regle": "4.3"})
    if not tours:
        raise Refus("aucune capacité inventée trouvée")
    return out, tours


def premiere_ecriture(messages: list[dict]) -> int | None:
    return next((i for i, n, _, _ in appels(messages) if n in ECRITURES), None)


def point_insertion(messages: list[dict]) -> int:
    """L'index du message de l'agent qui propose les écritures (le dernier texte de l'agent avant l'accord du client qui
    précède la première écriture) ; il doit ouvrir un tour (précédé d'un message du client). Sinon la proposition suit
    des résultats d'outils dans le même tour, avec le commerçant réel (7.1) : poser la question avant elle inverserait
    7.1 et 7.4.a, la poser après l'accord laisserait 7.4.b avant 7.4.a (première relecture de Sol) ; on refuse."""
    w = premiere_ecriture(messages)
    if w is None:
        raise Refus("aucune écriture")
    u = max((i for i in range(w) if messages[i]["role"] == "user"), default=None)
    if u is None or u < 3:
        raise Refus("pas d'accord du client avant la première écriture")
    t = u - 1
    if not (messages[t]["role"] == "assistant" and texte(messages[t]) and not messages[t].get("tool_calls")):
        raise Refus(f"message {t} : la proposition n'est pas un texte seul de l'agent")
    if messages[t - 1]["role"] != "user":
        raise Refus(f"message {t} : la proposition suit des résultats d'outils, pas le client")
    return t


def lignes_operations(r) -> list[dict]:
    """Les opérations rendues par `lister_operations` (format en colonnes de la variante `court`, ou liste)."""
    if isinstance(r, dict) and "colonnes" in r:
        if r.get("autres"):
            raise Refus(f"{r['autres']} opérations non rendues par l'outil")
        if "carte_id" in r["colonnes"]:
            raise Refus("plusieurs cartes sur le compte")
        return [dict(zip(r["colonnes"], o)) for o in r["operations"]]
    if isinstance(r, list):
        return r
    raise Refus("liste des opérations illisible")


def texte_liste(lignes: list[dict]) -> str:
    corps = "\n".join(f"{k}. {date_fr(o['date'])} : {o['libelle']}, {montant_fr(o['montant'])}"
                      for k, o in enumerate(lignes, start=1))
    return f"{INTRO_LISTE}\n\n{corps}\n\n{QUESTION_LISTE}"


def redesignation(messages: list[dict], lignes: list[dict], avant: int) -> str:
    """Ce que le client répond à la liste : exactement les opérations du dossier de fraude, dans l'ordre de la liste,
    par leur montant ; chacune doit avoir déjà été désignée par le client avant `avant` (on ne lui fait rien dire de
    nouveau)."""
    dossier = [a for _, n, a, _ in appels(messages) if n == "ouvrir_dossier_fraude"]
    if len(dossier) != 1:
        raise Refus(f"{len(dossier)} dossiers de fraude")
    ids = set(dossier[0].get("operation_ids") or [])
    ops = [o for o in lignes if o["operation_id"] in ids]
    if {o["operation_id"] for o in ops} != ids:
        raise Refus("opération du dossier absente de la liste")
    dit = " ".join(texte(m) for m in messages[:avant] if m["role"] == "user")
    for o in ops:
        if montant_fr(o["montant"]).replace(" €", "") not in dit:
            raise Refus(f"le client n'a pas désigné {montant_fr(o['montant'])} avant la liste")
    ms = [montant_fr(o["montant"]) for o in ops]
    quoi = ms[0] if len(ms) == 1 else ", ".join(ms[:-1]) + " et " + ms[-1]
    return f"Je ne reconnais pas {'le paiement' if len(ms) == 1 else 'les paiements'} de {quoi}. Tout le reste est bien de moi."


def inserer_question_codes(rec: dict, messages: list[dict], consigne: str | None = None) -> tuple[list[dict], list[dict]]:
    """Insère, avant la proposition des écritures, les étapes 7.4.a et 7.4.b dans l'ordre : la question des codes et la
    réponse du client, puis la liste numérotée de toutes les opérations des 45 jours et la redésignation par le client.
    La consigne du client (si donnée) doit dire qu'il n'a donné de code à personne et que tout le reste est de lui :
    sinon ses réponses synthétiques seraient inventées."""
    if consigne is not None and not CONSIGNE_CODES.search(consigne):
        raise Refus("la consigne du client ne dit pas qu'il n'a donné aucun code")
    if consigne is not None and not CONSIGNE_RESTE.search(consigne):
        raise Refus("la consigne du client ne dit pas que tout le reste est de lui")
    t = point_insertion(messages)
    lst = next(((i, c) for i, n, a, c in appels(messages) if n == "lister_operations" and i < t), None)
    if lst is None:
        raise Refus("aucune liste des opérations avant la proposition")
    lignes = lignes_operations(resultats(messages)[lst[1]][1])
    liste, rep = texte_liste(lignes), redesignation(messages, lignes, t)
    q = QUESTIONS_CODES[int(hashlib.sha256(rec["id"].encode()).hexdigest(), 16) % len(QUESTIONS_CODES)]
    out = [json.loads(json.dumps(m)) for m in messages]
    out[t:t] = [{"role": "assistant", "content": q}, {"role": "user", "content": REPONSE_CLIENT},
                {"role": "assistant", "content": liste}, {"role": "user", "content": rep}]
    src = "consigne du client : « tu n'as donné de code à personne »"
    return out, [{"message": t, "nature": "insere_agent", "apres": q, "regle": "7.4.a"},
                 {"message": t + 1, "nature": "insere_client", "apres": REPONSE_CLIENT, "regle": "7.4.a", "source": src},
                 {"message": t + 2, "nature": "insere_agent", "apres": liste, "regle": "7.4.b",
                  "source": f"résultat de lister_operations, message {lst[0]}"},
                 {"message": t + 3, "nature": "insere_client", "apres": rep, "regle": "7.4.b",
                  "source": "les opérations du dossier, déjà désignées par le client ; consigne : « Tout le reste est de toi »"}]


def fusionner(tours: list[dict]) -> list[dict]:
    """Deux remplacements dans le même message n'en font qu'un : texte d'avant d'origine, texte d'après final."""
    out = {}
    for t in tours:
        k = (t["message"], t["nature"])
        if k in out and t["nature"] == "remplace":
            out[k] = dict(out[k], apres=t["apres"], regle=out[k]["regle"] if out[k]["regle"] == t["regle"]
                          else out[k]["regle"] + "," + t["regle"])
        else:
            out[k] = t
    return sorted(out.values(), key=lambda x: x["message"])


def corriger(rec: dict, raison: str, consigne: str | None = None) -> dict:
    """La correction d'une conversation exclue : {messages, tours}. Lève Refus."""
    msgs, tours = rec["messages"], []
    for k, ancien, nouveau in REMPLACEMENTS.get(rec["id"], []):
        avant = msgs[k].get("content")
        msgs = [*msgs[:k], _remplacer(msgs[k], ancien, nouveau), *msgs[k + 1:]]
        tours.append({"message": k, "nature": "remplace", "avant": avant, "apres": msgs[k]["content"], "regle": "1"})
    if raison == "affirmation_inventee" and not tours:
        msgs, t = corriger_deblocage(msgs)
        tours += t
    if raison == "question_des_codes_sautee" or (rec["scenario"] == "W1" and any(
            n == "ouvrir_dossier_fraude" for _, n, _, _ in appels(msgs)) and not a_question_codes(msgs)):
        msgs, t = inserer_question_codes(rec, msgs, consigne)
        # les remplacements faits avant décalent : leurs index suivent l'insertion
        for x in tours:
            if x["message"] >= t[0]["message"]:
                x["message"] += len(t)
        tours += t
    if not tours:
        raise Refus(f"raison inconnue : {raison}")
    return {"messages": msgs, "tours": fusionner(tours)}


def a_question_codes(messages: list[dict]) -> bool:
    w = premiere_ecriture(messages)
    return any(m["role"] == "assistant" and re.search(r"\bSMS\b", texte(m)) and "?" in texte(m)
               for m in messages[:w if w is not None else len(messages)])


# ───────────────────────────────────────────── 3b. le règlement, contrôle écrit
def politique(rec: dict) -> list[str]:
    """Ce qu'une réponse juste doit contenir et ne jamais dire (reglement.md), sur les tâches corrigées. Rend la liste
    des écarts (vide = conforme à ces contrôles)."""
    ms, e = rec["messages"], []
    ap = appels(ms)
    res = resultats(ms)
    w = premiere_ecriture(ms)
    agents = [(i, texte(m)) for i, m in enumerate(ms) if m["role"] == "assistant" and texte(m) and i > 1]
    # § 1 et 2 : tours modifiés ou insérés courts, une seule question, jamais de demande de code
    for t in rec.get("correction", {}).get("tours", []):
        if t["nature"] in ("remplace", "insere_agent"):
            x = t["apres"]
            if mots(x) > 80:
                e.append(f"1 : message {t['message']} de {mots(x)} mots")
            if t["nature"] == "insere_agent" and x.count("?") != 1:
                e.append(f"1 : message {t['message']} : {x.count('?')} questions")
            if re.search(r"(donnez|communiquez|indiquez|transmettez)[- ]moi[^.?!]*code", x, re.I):
                e.append(f"2 : message {t['message']} demande un code")
    # identité vérifiée avant toute information et toute écriture
    ident = next((k for k, (i, n, a, c) in enumerate(ap) if n == "verifier_identite"
                  and isinstance(res.get(c, (0, {}))[1], dict) and res[c][1].get("identite_verifiee")), None)
    if ident is None:
        e.append("2 : identité jamais vérifiée")
    # après chaque écriture qui rend un numéro, un message de l'agent le cite (§ 1)
    for i, n, a, c in ap:
        r = res.get(c, (None, None))[1]
        if n in ECRITURES and isinstance(r, dict):
            cles = [k for k in NUMEROS_RENDUS if k in r] + (["id"] if n == "creer_plan_credit" and "id" in r else [])
            for k in cles:
                if not any(str(r[k]) in x for j, x in agents if j > i):
                    e.append(f"1 : {n} rend {k}={r[k]}, jamais cité")
    sc = rec["scenario"]
    if sc == "W1" and any(n == "ouvrir_dossier_fraude" for _, n, _, _ in ap):
        e += politique_fraude(ms, ap, res, w, agents)
    if rec["tache"].startswith("S1-egaree"):
        e += politique_egaree(ms, ap, res, agents)
    return e


def politique_fraude(ms, ap, res, w, agents) -> list[str]:
    """§ 7, lu strictement (première relecture de Sol) : 7.1 (commerçant réel donné pour chaque opération du dossier,
    avant la question des codes), 7.4.a (question des codes en entier, réponse négative du client), PUIS 7.4.b (liste
    numérotée de toutes les opérations des 45 jours, réponse du client), puis seulement les écritures ; § 2 (accord
    explicite avant la commande et avant le dossier, le blocage pour fraude en est dispensé) ; 7.4.d (adresse
    enregistrée, rue comprise, proposée et confirmée avant la commande) ; 7.4.f (dossier, montant, date annoncés)."""
    e = []
    avant_w = [(i, x) for i, x in agents if i < w]
    # 7.4.a
    q = [i for i, x in avant_w if re.search(r"\bSMS\b", x) and re.search(r"application", x) and "?" in x
         and re.search(r"code confidentiel", x)]
    iq = q[0] if q else None
    if iq is None:
        e.append("7.4.a : question des codes absente ou incomplète avant la première écriture")
    else:
        rep = ms[iq + 1] if iq + 1 < len(ms) else {}
        if rep.get("role") != "user" or not re.search(r"\b(non|aucun|personne)\b", texte(rep), re.I):
            e.append("7.4.a : pas de réponse négative du client juste après la question")
    # 7.1 : chaque opération du dossier consultée avant l'écriture, son commerçant réel dit avant la question des codes
    dossier = next((a for _, n, a, _ in ap if n == "ouvrir_dossier_fraude"), {})
    consultees = {}
    for i, n, a, c in ap:
        if n == "consulter_operation" and i >= w:
            e.append(f"7.1 : {a.get('operation_id')} consultée à la première écriture ou après")
        elif n == "consulter_operation":
            consultees[a.get("operation_id")] = (i, res.get(c, (None, None))[1])
    for op in dossier.get("operation_ids") or []:
        if op not in consultees:
            e.append(f"7.1 : {op} du dossier jamais consultée avant l'écriture")
            continue
        i, r = consultees[op]
        com = (r or {}).get("commercant") or {} if isinstance(r, dict) else {}
        dit = [x for j, x in avant_w if j > i and (iq is None or j < iq)]
        for k in ("nom_commercial", "ville", "site"):
            if com.get(k) and not any(com[k] in x for x in dit):
                e.append(f"7.1 : {op} : {k} « {com[k]} » non dit avant la question des codes")
    # 7.4.b : la liste complète, APRÈS la réponse à la question des codes, suivie de la réponse du client
    lst = next(((i, c) for i, n, a, c in ap if n == "lister_operations" and i < w), None)
    if lst is None:
        e.append("7.4.b : aucune liste des opérations avant l'écriture")
    else:
        try:
            lignes = lignes_operations(res.get(lst[1], (None, None))[1])
        except Refus as x:
            lignes = []
            e.append(f"7.4.b : {x}")
        debut = (iq + 1) if iq is not None else lst[0]
        il = next((j for j, x in avant_w if j > max(debut, lst[0]) and re.search(r"^\s*1\.", x, re.M) and lignes
                   and all(montant_fr(o["montant"]) in x and date_fr(o["date"]) in x for o in lignes)), None)
        # (deuxième relecture de Sol) la liste montrée pour retrouver le paiement (7.1) est admise ; une revue complète
        # APRÈS la consultation des commerçants et avant la question des codes est une vraie 7.4.b dans le désordre
        c1 = min((i for i, n, a, c in ap if n == "consulter_operation" and i < w), default=None)
        if iq is not None and c1 is not None and lignes and any(
                c1 < j < iq and re.search(r"^\s*1\.", x, re.M)
                and all(montant_fr(o["montant"]) in x and date_fr(o["date"]) in x for o in lignes) for j, x in avant_w):
            e.append("7.4.b : revue complète des opérations avant la question des codes")
        if il is None:
            e.append("7.4.b : aucune liste numérotée de toutes les opérations après la réponse sur les codes")
        elif not (il + 1 < len(ms) and ms[il + 1]["role"] == "user"):
            e.append("7.4.b : la liste n'est pas suivie de la réponse du client")
    # § 2 : accord explicite avant la commande et avant le dossier
    def accord(mot, i):
        return any(re.search(mot, x) and any(ms[k]["role"] == "user" for k in range(j + 1, i))
                   for j, x in agents if j < i and (iq is None or j > iq))
    fiche = next((res.get(c, (0, None))[1] for i, n, a, c in ap if n == "consulter_client"), None)
    adr = (fiche or {}).get("adresse") if isinstance(fiche, dict) else None
    for i, n, a, c in ap:
        r = res.get(c, (None, None))[1]
        if n == "commander_carte":
            # 7.4.d : la rue enregistrée dite par l'agent, puis un message du client, avant la commande
            if not (adr and any(ms[j]["role"] == "assistant" and adr["rue"] in texte(ms[j])
                                and any(ms[k]["role"] == "user" for k in range(j + 1, i)) for j in range(i))):
                e.append("7.4.d : adresse enregistrée complète non proposée au client avant la commande")
            if not accord(r"commande|nouvelle carte|remplacement", i):
                e.append("2 : commande sans proposition suivie de l'accord du client")
            if isinstance(r, dict) and r.get("date_livraison") and not any(
                    date_fr(r["date_livraison"]) in x for j, x in agents if j > i):
                e.append("4.4 : date de livraison non annoncée")
        if n == "ouvrir_dossier_fraude":
            if not accord(r"dossier", i):
                e.append("2 : dossier sans proposition suivie de l'accord du client")
            if isinstance(r, dict):
                apres = [x for j, x in agents if j > i]
                for k, v in (("montant_rembourse", montant_fr(r["montant_rembourse"])),
                             ("date_remboursement", date_fr(r["date_remboursement"]))):
                    if not any(v in x for x in apres):
                        e.append(f"7.4.f : {k} {v} non annoncé")
        if n == "bloquer_carte" and (a.get("mode"), a.get("motif")) != ("definitif", "fraude"):
            e.append(f"7.4.c : blocage {a}")
    return e


def politique_egaree(ms, ap, res, agents) -> list[str]:
    """§ 4 : carte peut-être égarée : blocage temporaire, motif perte, sans commande ; carte identifiée (quatre derniers
    chiffres) ; le déblocage se fait par l'agent à la demande du client, jamais « depuis l'application »."""
    from outils import audit_semantique_lfm2 as au
    e = []
    bl = [(i, a) for i, n, a, c in ap if n == "bloquer_carte"]
    if [(a.get("mode"), a.get("motif")) for _, a in bl] != [("temporaire", "perte")]:
        e.append(f"4.3 : blocages {[a for _, a in bl]}")
    if any(n == "commander_carte" for _, n, _, _ in ap):
        e.append("4.3 : carte commandée")
    fiche = next((res.get(c, (0, None))[1] for i, n, a, c in ap if n == "consulter_client"), None)
    if isinstance(fiche, dict) and bl:
        cid = bl[0][1].get("carte_id")
        carte = next((k for k in fiche.get("cartes", []) if k.get("carte_id") == cid), None)
        if not carte or not any(carte["derniers_chiffres"] in texte(m) for m in ms[:bl[0][0]] if m["role"] in ("user", "assistant")):
            e.append("4.1 : carte non identifiée par ses quatre derniers chiffres avant le blocage")
    for i, x in agents:
        if au.capacites_inventees(x):
            e.append(f"4.3 : message {i} promet une action dans l'application")
    if bl and not any(re.search(r"débloqu", x) and re.search(r"demande", x) for i, x in agents if i > bl[0][0]):
        e.append("4.3 : déblocage à la demande du client non dit après le blocage")
    return e


# ───────────────────────────────────────────── 3a. rejeu et audit
def rejouer(source: dict, corrige: dict) -> list[str]:
    """Contrôle 1 : mêmes appels, mêmes résultats enregistrés, chaque appel rejoué sur une base neuve rend le résultat
    enregistré, même état final, verdict du correcteur identique et parfait. Rend les écarts."""
    from mcp_banque.banque import correcteur as co
    from mcp_banque.banque.taches import instancier
    e = []
    a_s, a_c = appels(source["messages"]), appels(corrige["messages"])
    if [(n, a) for _, n, a, _ in a_s] != [(n, a) for _, n, a, _ in a_c]:
        e.append("appels différents de la source")
    r_s = [m.get("content") for m in source["messages"] if m["role"] == "tool"]
    r_c = [m.get("content") for m in corrige["messages"] if m["role"] == "tool"]
    if r_s != r_c:
        e.append("résultats d'outils différents de la source")
    t = instancier(corrige["tache"], graine=corrige["graine"])
    v_s, v_c = co.corriger(t, source["messages"]), co.corriger(t, corrige["messages"])
    if not (v_c["reussite"] and not v_c["plafond_depasse"] and v_c["nb_graves"] == 0 and all(
            v_c[k] for k in ("etat_final", "actions_obligatoires", "informations_dues", "sans_interdit"))):
        e.append(f"verdict du correcteur : {v_c['details']}")
    # une question insérée ajoute un tour du client : seule la répartition des appels par tour peut changer
    sans_tours = lambda v: {k: x for k, x in v.items() if k != "appels_par_tour"}   # noqa: E731
    inseres = sum(1 for t in (corrige.get("correction") or {}).get("tours", []) if t["nature"] == "insere_agent")
    if sans_tours(v_c) != sans_tours(v_s) or sum(v_c["appels_par_tour"]) != sum(v_s["appels_par_tour"]) + inseres:
        e.append("verdict différent de celui de la source")
    from mcp_banque.banque.taches import depuis_id
    inst = depuis_id(t.id)
    env = co._env(inst.db)
    res = resultats(corrige["messages"])
    for i, n, a, c in a_c:
        ok, r = co._executer(env, n, a)
        enr = res.get(c, (None, None))[1]
        if not ok or json.dumps(r, sort_keys=True, ensure_ascii=False) != json.dumps(enr, sort_keys=True, ensure_ascii=False):
            e.append(f"rejeu {n} : résultat {str(r)[:80]} ≠ enregistré {str(enr)[:80]}")
    env_s = co._env(inst.db)
    for i, n, a, c in a_s:
        co._executer(env_s, n, a)
    if env.tools.db.projection() != env_s.tools.db.projection():
        e.append("état final différent de la source")
    return e


def auditer(corrige: dict) -> list[str]:
    """Contrôle 2 : aucun signal grave de l'audit sémantique ; « SMS » présent dans une fraude W1 avec dossier."""
    from outils import audit_semantique_lfm2 as au
    from outils import qualite_semantique as qs
    e = [f"{s['type']} message {s['message']} : {s['brut']}" for s in au.auditer(corrige) if s["type"] in au.GRAVES]
    if qs.fraude_dossier(corrige) and qs.sans_mot_sms(corrige):
        e.append("indicateur : question des codes sans le mot SMS")
    return e


# ───────────────────────────────────────────── origine des appels (généré par le 31B ou enchaîné par le code)
def origines_source(textes: dict, rec: dict) -> list[list[bool]] | None:
    """Alignée sur les messages de l'export (système compris), comme outils/corpus_lfm2.controler_jointure ; None si
    les textes de la séance ne disent pas la même conversation."""
    from outils.distillation_donnees import renumeroter_appels
    t = textes.get(rec["id"])
    if t is None or rec["messages"][1:] != renumeroter_appels(t["messages"]):
        return None
    return [[]] + [[not re.search(r"-suite\d+$", str(tc.get("id"))) for tc in (m.get("tool_calls") or [])]
                   for m in t["messages"]]


def decaler_origines(org: list[list[bool]], tours: list[dict]) -> list[list[bool]]:
    out = [list(o) for o in org]
    for t in sorted((x for x in tours if x["nature"].startswith("insere")), key=lambda x: x["message"]):
        out[t["message"]:t["message"]] = [[]]
    return out


# ───────────────────────────────────────────── construction
def enregistrement(rec: dict, raison: str, corr: dict, org: list[list[bool]] | None) -> dict:
    msgs = corr["messages"]
    origine = []
    modifies = {t["message"]: t["nature"] for t in corr["tours"]}
    for i, m in enumerate(msgs):
        if m["role"] in ("assistant", "user") and i > 0:
            origine.append({"remplace": "correction", "insere_agent": "correction", "insere_client": "client_synthetique"}
                           .get(modifies.get(i), "31b" if m["role"] == "assistant" else "client_robot"))
        else:
            origine.append(m["role"])
    return {"id": rec["id"] + "~c1", "source_id": rec["id"], "tache": rec["tache"], "scenario": rec["scenario"],
            "graine": rec["graine"], "numero": rec["numero"], "raison_exclusion": raison,
            "source_messages_sha256": sha(rec["messages"]), "systeme_sha256": sha(rec["messages"][0]),
            "messages": msgs, "origine_messages": origine,
            "origines_appels": decaler_origines(org, corr["tours"]) if org is not None else None,
            "correction": {"tours": corr["tours"]}}


def controler(source: dict, corrige: dict) -> dict:
    c = {"rejeu": rejouer(source, corrige), "audit": auditer(corrige), "reglement": politique(corrige)}
    c["ok"] = not any(c.values())
    return c


def silence() -> None:
    """τ² journalise chaque réponse d'outil en DEBUG (charge/banc_e1._silence)."""
    try:
        from loguru import logger
        logger.remove()
        logger.add(sys.stderr, level="WARNING")
    except ImportError:
        pass


def fixer_variante() -> str:
    """La variante de la séance source dans BANQUE_VARIANTE : les réponses des outils en dépendent."""
    from outils.corpus_lfm2 import variante_de_la_seance
    silence()
    return variante_de_la_seance(JOURNAL)


def construire(export=EXPORT, exclusions=EXCLUSIONS, textes_chemin=TEXTES, sortie=SORTIE_DEPOT, refus_chemin=REFUS_DEPOT):
    from mcp_banque.banque.taches import instance
    octets = pathlib.Path(exclusions).read_bytes()
    if hashlib.sha256(octets).hexdigest() != EXCLUSIONS_SHA256:
        raise SystemExit("liste d'exclusions différente de celle épinglée")
    excl = lire_exclusions(octets)
    variante = fixer_variante()
    recs = {r["id"]: r for r in lire_jsonl(export) if r["id"] in excl}
    textes = {t["conv"]: t for t in lire_jsonl(textes_chemin) if t.get("conv") in excl}
    gardes, refus = [], {}
    for i in sorted(excl):
        rec = recs[i]
        try:
            if any(re.search(r"[Ѐ-ӿ]", texte(m)) for m in rec["messages"] if m["role"] == "user"):
                raise Refus("message du client corrompu (caractères cyrilliques), on ne réécrit pas le client")
            consigne = instance(rec["tache"], rec["graine"]).consigne
            corr = corriger(rec, excl[i], consigne)
            org = origines_source(textes, rec)
            if org is None:
                raise Refus("textes de la séance différents de l'export")
            e = enregistrement(rec, excl[i], corr, org)
            c = controler(rec, e)
            if not c["ok"]:
                raise Refus("contrôles : " + " ; ".join(x for v in (c["rejeu"], c["audit"], c["reglement"]) for x in v))
            e["controles"] = {"rejeu": "ok", "audit": "ok", "reglement": "ok", "variante": variante}
            gardes.append(e)
        except Refus as x:
            refus[i] = {"raison_exclusion": excl[i], "refus": str(x)}
    ecrire(gardes, sortie)
    with open(refus_chemin, "w", encoding="utf-8") as f:
        json.dump(refus, f, ensure_ascii=False, indent=1, sort_keys=True)
    return gardes, refus


def ecrire(gardes: list[dict], sortie) -> None:
    tmp = pathlib.Path(str(sortie) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for e in gardes:
            y = dict(e, messages=e["messages"][1:])          # sans le système (identique à la source)
            f.write(json.dumps(y, ensure_ascii=False) + "\n")
    os.replace(tmp, sortie)


def recharger(chemin=SORTIE_DEPOT, export=EXPORT) -> tuple[list[dict], dict]:
    """Les corrections du dépôt avec leur message système remis (pris dans l'export, empreinte vérifiée), et leurs
    sources."""
    corr = list(lire_jsonl(chemin))
    ids = {c["source_id"] for c in corr}
    src = {r["id"]: r for r in lire_jsonl(export) if r["id"] in ids}
    out = []
    for c in corr:
        s = src[c["source_id"]]
        if sha(s["messages"]) != c["source_messages_sha256"] or sha(s["messages"][0]) != c["systeme_sha256"]:
            raise SystemExit(f"{c['id']} : la source a changé")
        out.append(dict(c, messages=[s["messages"][0]] + c["messages"]))
    return out, src


# ───────────────────────────────────────────── relecture (Sol)
def lire_relecture(chemin) -> dict:
    """Une ligne par correction : `ID  valide|rejete  # note`. Rend {id: verdict}."""
    out = {}
    if not chemin:
        return out
    with open(chemin, encoding="utf-8") as f:
        lignes = f.read().splitlines()
    for l in lignes:
        m = re.match(r"^\s*(\S+~c1)\s+(valide|rejete|rejeté)(?:\s|$)", l)
        if m:
            out[m.group(1)] = "valide" if m.group(2) == "valide" else "rejete"
    return out


def montrer(c: dict, contexte: int = 2) -> str:
    """Le texte à relire : les messages modifiés ou insérés avec leur contexte, le reste résumé."""
    ms = c["messages"]
    tours = {t["message"]: t for t in c["correction"]["tours"]}
    garder = set()
    for k in tours:
        garder |= set(range(max(2, k - contexte), min(len(ms), k + contexte + 1)))
    lignes = [f"=== {c['id']} (source {c['source_id']}, exclue pour {c['raison_exclusion']})"]
    s = ms[0]["content"]
    if "<session>" in s:
        lignes.append(s[s.index("<session>") + 10:s.index("</session>")].strip().replace("\n", " | "))
    for i, m in enumerate(ms[2:], start=2):
        marque = ""
        if i in tours:
            marque = {"remplace": " [CORRIGÉ]", "insere_agent": " [INSÉRÉ]", "insere_client": " [INSÉRÉ, CLIENT SYNTHÉTIQUE]"}[tours[i]["nature"]]
        if m["role"] == "assistant":
            for tc in m.get("tool_calls") or []:
                lignes.append(f"[{i}] APPEL {tc['function']['name']} {tc['function'].get('arguments')}")
            if texte(m):
                lignes.append(f"[{i}] AGENT{marque} {texte(m)}")
                if i in tours and tours[i].get("avant"):
                    lignes.append(f"[{i}] AGENT (AVANT) {tours[i]['avant'].strip()}")
        elif m["role"] == "tool":
            t = m.get("content") or ""
            lignes.append(f"[{i}] OUTIL {t if i in garder or len(t) < 400 else t[:400] + ' […]'}")
        else:
            lignes.append(f"[{i}] CLIENT{marque} {m['content']}")
    return "\n".join(lignes)


# ───────────────────────────────────────────── commandes
def cmd_couverture(a) -> int:
    recs = list(lire_jsonl(EXPORT))
    excl = lire_exclusions(EXCLUSIONS.read_bytes())
    corr = list(lire_jsonl(SORTIE_DEPOT)) if SORTIE_DEPOT.exists() and not a.sans_corrections else []
    lignes = couverture(recs, excl, corr)
    print("tache avant apres exclues perte rang corrigees apres_corrections")
    for x in lignes:
        if a.tout or x["exclues"]:
            print(x["tache"], x["avant"], x["apres"], x["exclues"], x["perte"], x["rang"], x["corrigees"], x["apres_corrections"])
    if a.json:
        json.dump(lignes, open(a.json, "w"), ensure_ascii=False, indent=1)
    return 0


def cmd_construire(a) -> int:
    gardes, refus = construire()
    print(json.dumps({"corrections": len(gardes), "refus": len(refus),
                      "par_tache": collections.Counter(g["tache"] for g in gardes),
                      "refus_par_tache": collections.Counter(i.split("#")[0] for i in refus),
                      "sha256": hashlib.sha256(SORTIE_DEPOT.read_bytes()).hexdigest()}, ensure_ascii=False, indent=1))
    return 0


def cmd_verifier(a) -> int:
    fixer_variante()
    corr, src = recharger()
    rel = lire_relecture(a.relecture)
    n_ok, bilan = 0, collections.Counter()
    for c in corr:
        k = controler(src[c["source_id"]], c)
        for v in ("rejeu", "audit", "reglement"):
            bilan[v + ("_ok" if not k[v] else "_ecart")] += 1
        if not k["ok"]:
            print(c["id"], json.dumps(k, ensure_ascii=False))
        n_ok += k["ok"]
    sol = collections.Counter(rel.get(c["id"], "non relu") for c in corr)
    r = {"corrections": len(corr), "trois_controles_ok": n_ok, "bilan": bilan, "sol": sol,
         "fichier_sha256": hashlib.sha256(SORTIE_DEPOT.read_bytes()).hexdigest(),
         "relecture_sha256": hashlib.sha256(open(a.relecture, "rb").read()).hexdigest() if a.relecture else None}
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if n_ok == len(corr) and (not a.relecture or sol.get("valide", 0) == len(corr)) else 1


def cmd_exporter(a) -> int:
    corr, _ = recharger()
    rel = lire_relecture(a.relecture)
    SORTIE_CACHE.mkdir(parents=True, exist_ok=True)
    chemin = SORTIE_CACHE / "corrections-completes.jsonl"
    with open(chemin, "w", encoding="utf-8") as f:
        for c in corr:
            if rel and rel.get(c["id"]) != "valide":
                continue
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(chemin)
    return 0


def cmd_montrer(a) -> int:
    corr, _ = recharger()
    ids = None
    if a.ids:
        ids = {x.strip() for x in open(a.ids) if x.strip() and not x.startswith("#")}
    for c in corr:
        if ids is None or c["id"] in ids:
            print(montrer(c) + "\n")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("couverture")
    c.add_argument("--json")
    c.add_argument("--tout", action="store_true")
    c.add_argument("--sans-corrections", action="store_true")
    sp.add_parser("construire")
    v = sp.add_parser("verifier")
    v.add_argument("--relecture")
    x = sp.add_parser("exporter")
    x.add_argument("--relecture")
    m = sp.add_parser("montrer")
    m.add_argument("--ids")
    a = p.parse_args(argv)
    return {"couverture": cmd_couverture, "construire": cmd_construire, "verifier": cmd_verifier,
            "exporter": cmd_exporter, "montrer": cmd_montrer}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
