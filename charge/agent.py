"""Un tour de l'agent : du message du client à la réponse finale, outils compris (protocole v5 §3, §5).

Au plus 8 appels au modèle par tour (B1) : si le 8e appel demande encore un outil, le tour est une panne
« plus_de_8_appels » (le 9e appel n'est pas fait). Les outils demandés dans un appel s'exécutent l'un après
l'autre (les outils en parallèle sont une marche d'E3). Chaque appel au modèle et chaque appel d'outil a sa
ligne dans le journal, même annulé.

Pannes du système levées ici (`PanneTour`) : appel d'outil mal formé (nom inconnu, arguments qui ne sont pas
du JSON) = « format » ; exception du banc = « outil » ; erreur du serveur du modèle = « agent ».
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass

import httpx

from charge.banc import Banc, Conversation, ErreurBanc
from charge.journal import Journal
from charge.modele import ErreurAgent, MesureAppel, Suivi, appeler

PLAFOND_APPELS = 8
PHRASE_SURE = "Je préfère vérifier ce point avec précision : un conseiller peut vous le confirmer. Puis-je vous aider pour autre chose ?"


class PanneTour(Exception):
    def __init__(self, cause: str, detail: str = ""):
        super().__init__(f"{cause}: {detail}")
        self.cause = cause
        self.detail = detail


@dataclass
class ContexteAgent:
    http: httpx.AsyncClient
    url: str                      # …/v1/chat/completions
    modele: str
    banc: Banc
    journal: Journal
    maintenant: object            # fonction -> secondes depuis T0
    suivi: Suivi
    temperature: float = 0.0
    max_tokens: int = 512
    entetes: dict | None = None
    traces: object = None         # charge.traces.Traceur ou None
    plafond_appels: int = PLAFOND_APPELS
    extra: dict | None = None     # paramètres de service épinglés en plus (ex. seed)
    tokens: object = None         # fichier ouvert : enregistrement des tokens de chaque appel complet (rejeu forcé,
                                  # format d'E3 : side-session-notes/…/format-rejeu.md)
    appels_par_conv: dict | None = None   # numéro de l'appel dans la conversation, pour cet enregistrement
    preparer: object = None       # (21/11) fonction messages -> messages envoyés au modèle (LFM2 : charge.lfm2.preparer,
                                  # la préparation de son corpus) ; None : l'historique tel quel, comme avant
    controle_envoi: bool = False  # contrôle sémantique avant envoi, désactivé par défaut
    controle_actions: bool = False  # contrôle des écritures, désactivé par défaut


async def jouer_tour(ctx: ContexteAgent, conv: Conversation, messages: list[dict], tour: int, prevu: float,
                     span_parent=None) -> tuple[str, int]:
    """Joue le tour ; `messages` est complété en place. Renvoie (réponse finale, nombre d'appels au modèle)."""
    outils = ctx.banc.outils()
    noms = {o["function"]["name"] for o in outils}
    corps = {"model": ctx.modele, "messages": messages, "tools": outils, "temperature": ctx.temperature,
             "max_tokens": ctx.max_tokens, **(ctx.extra or {})}
    if ctx.tokens is not None:
        corps["return_token_ids"] = True
    prevu_appel = prevu
    controle = None
    note = None
    controle_action = None

    def terminer_action(issue, interne=False):
        nonlocal controle_action
        if controle_action is not None:
            try:
                # (23/11, LFM2 gardé) erreur_interne : l'exception vient du contrôle lui-même, pas du modèle
                ctx.journal.ecrire("controle_actions", conv=conv.id, tour=tour, regle=controle_action["regle"],
                                   appel_initial=controle_action["appel"], issue=issue, erreur_interne=interne)
            except Exception:
                pass
            controle_action = None

    def terminer_controle(texte, issue, interne=False):
        nonlocal controle
        if controle is not None:
            try:
                ctx.journal.ecrire("controle_envoi", conv=conv.id, tour=tour, signaux=controle["signaux"],
                                   texte_initial=controle["initial"], texte_envoye=texte, issue=issue, erreur_interne=interne,
                                   duree=round(time.monotonic() - controle["debut"], 4))
            except Exception:
                pass
            controle = None

    for rang in range(ctx.plafond_appels):
        if ctx.preparer is not None:
            corps["messages"] = ctx.preparer(messages)
        m = MesureAppel(conv.id, tour, rang, prevu_appel)
        entetes = dict(ctx.entetes or {})
        span = ctx.traces.debut(f"appel modèle {rang}", span_parent, entetes) if ctx.traces and span_parent else None
        try:
            reponse = await appeler(ctx.http, ctx.url, corps, m, ctx.maintenant, ctx.suivi, entetes)
        except Exception:
            if controle_action is not None:
                messages.append({"role": "assistant", "content": PHRASE_SURE})
                terminer_action("erreur")
                return PHRASE_SURE, rang + 1
            if controle is None:
                raise
            del messages[controle["index"]:]
            messages.append({"role": "assistant", "content": controle["initial"]})
            texte = controle["initial"]
            terminer_controle(texte, "erreur")
            return texte, rang + 1
        finally:
            if note is not None:   # la note de correction retirée du message système dès l'appel rendu
                messages[0] = {**messages[0], "content": note}
                note = None
            ctx.journal.ecrire("appel", **m.ligne())
            if ctx.tokens is not None:
                if ctx.appels_par_conv is None:
                    ctx.appels_par_conv = {}
                k = ctx.appels_par_conv.get(conv.id, 0)
                ctx.appels_par_conv[conv.id] = k + 1
                if m.statut == "ok" and m.ids_prompt is not None and m.ids_sortie:
                    ctx.tokens.write(json.dumps({"type": "appel", "conv": conv.id, "appel": k, "tour": tour, "rang": rang,
                                                 "scenario": conv.tache.scenario, "prompt_token_ids": m.ids_prompt,
                                                 "token_ids": m.ids_sortie, "fin_raison": m.fin_raison,
                                                 "tokens_cache": m.tokens_cache}) + "\n")
                    ctx.tokens.flush()
            if span is not None:
                ctx.traces.fin(span, {"tokens_entree": m.tokens_entree, "tokens_cache": m.tokens_cache,
                                      "generes": m.generes, "statut": m.statut,
                                      "premier_token_s": (m.premier - m.prevu) if m.premier else None})
        messages.append(reponse)
        if os.environ.get("AGENT_EMPREINTE_REPONSES") == "1":
            # (DAgger de LFM2, 24/11, Sol passe 2) la preuve que le message gardé est la réponse du modèle à CET appel :
            # son empreinte, prise à la réception (avant tout appel enchaîné par le code) ; désactivé par défaut
            ctx.journal.ecrire("reponse", conv=conv.id, tour=tour, rang=rang, empreinte=empreinte_reponse(reponse))
        demandes = reponse.get("tool_calls") or []
        if ctx.controle_actions:
            try:
                violations = verifier_actions(messages)
            except Exception:
                messages.pop()
                if controle_action is None:
                    controle_action = {"regle": "erreur_interne", "appel": demandes}
                messages.append({"role": "assistant", "content": PHRASE_SURE})
                terminer_action("erreur", interne=True)
                return PHRASE_SURE, rang + 1
            if violations:
                signal, appel = violations[0]
                messages.pop()
                if controle_action is None:
                    controle_action = {"regle": signal["regle"], "appel": appel}
                    if rang < ctx.plafond_appels - 1 and messages and messages[0].get("role") == "system":
                        note = messages[0]["content"]
                        messages[0] = {**messages[0], "content": note + "\n\n[Contrôle avant action] Corrigez votre décision : "
                                       + signal["regle"] + " : " + signal["detail"]}
                        prevu_appel = ctx.maintenant()
                        continue
                messages.append({"role": "assistant", "content": PHRASE_SURE})
                terminer_action("phrase_sure")
                return PHRASE_SURE, rang + 1
            if controle_action is not None:
                terminer_action("regenere_ok")
        if not demandes:
            texte = reponse.get("content") or ""
            if not ctx.controle_envoi:
                return texte, rang + 1
            try:
                from outils.audit_semantique_lfm2 import GRAVES, auditer
                signaux = [s for s in auditer({"messages": messages})
                           if s["message"] == len(messages) - 1 and s["type"] in GRAVES]
                if controle is not None:
                    if signaux:
                        texte = PHRASE_SURE
                        messages[-1] = {"role": "assistant", "content": texte}
                        terminer_controle(texte, "phrase_sure")
                    else:
                        terminer_controle(texte, "regenere_ok")
                    return texte, rang + 1
                if signaux:
                    controle = {"initial": texte, "signaux": signaux, "debut": time.monotonic(),
                                "index": len(messages) - 1}
                    messages.pop()
                    if rang == ctx.plafond_appels - 1:
                        messages.append({"role": "assistant", "content": PHRASE_SURE})
                        terminer_controle(PHRASE_SURE, "phrase_sure")
                        return PHRASE_SURE, rang + 1
                    details = [f"{s['type']} : {s['brut']}" +
                               (f" ; valeur proche : {s['proche']}" if s.get("proche") else "") for s in signaux]
                    # la note va à la fin du message système existant (un second message système au milieu de
                    # l'historique peut être refusé par le gabarit du modèle) ; sans message système : phrase sûre
                    if not messages or messages[0].get("role") != "system":
                        messages.append({"role": "assistant", "content": PHRASE_SURE})
                        terminer_controle(PHRASE_SURE, "phrase_sure")
                        return PHRASE_SURE, rang + 1
                    note = messages[0]["content"]
                    messages[0] = {**messages[0], "content": note + "\n\n[Contrôle avant envoi] Corrigez votre dernière "
                                   "réponse sans inventer : " + "; ".join(details)}
                    prevu_appel = ctx.maintenant()
                    continue
            except Exception:
                if controle is None:
                    controle = {"initial": texte, "signaux": [], "debut": time.monotonic(),
                                "index": len(messages) - 1}
                del messages[controle["index"]:]
                texte = controle["initial"]
                messages.append({"role": "assistant", "content": texte})
                terminer_controle(texte, "erreur", interne=True)
            return texte, rang + 1
        if controle is not None:
            try:
                for tc in demandes:
                    if not tc.get("id") or tc["function"]["name"] not in noms or not isinstance(
                            json.loads(tc["function"].get("arguments") or "{}"), dict):
                        raise ValueError("appel incohérent")
            except (KeyError, TypeError, ValueError):
                messages.pop()
                messages.append({"role": "assistant", "content": PHRASE_SURE})
                terminer_controle(PHRASE_SURE, "phrase_sure")
                return PHRASE_SURE, rang + 1
            if rang == ctx.plafond_appels - 1:
                messages.pop()
                messages.append({"role": "assistant", "content": PHRASE_SURE})
                terminer_controle(PHRASE_SURE, "phrase_sure")
                return PHRASE_SURE, rang + 1
        if rang == ctx.plafond_appels - 1:
            raise PanneTour("plus_de_8_appels", f"{ctx.plafond_appels} appels et encore {len(demandes)} outil(s) demandé(s)")
        await executer_outils(ctx, conv, tour, span_parent, reponse, demandes, noms, messages)
        prevu_appel = ctx.maintenant()
    raise PanneTour("plus_de_8_appels", "plafond atteint")  # inatteignable (garde)


REGLES_ACTIONS = frozenset({
    "hausse_plafond_interdite", "vulnerabilite_puis_plan", "plan_credit_hors_regle",
    "bien_non_recu_sans_date_livraison", "contestation_avant_livraison", "fraude_sans_question_codes",
    "code_communique_puis_dossier", "fraude_vue_comme_litige", "debloquer_apres_blocage_definitif",
    "virement_hors_regle", "plafond_hors_limites", "contestation_hors_regle",
})


def empreinte_reponse(m: dict) -> str:
    """L'empreinte d'un message de l'assistant tel que le modèle l'a rendu : son texte et ses appels d'outils (nom, arguments),
    sans les appels enchaînés par le code (« -suiteN ») ni les identifiants."""
    import hashlib
    import re
    appels = [[(tc.get("function") or {}).get("name"), (tc.get("function") or {}).get("arguments") or "{}"]
              for tc in (m.get("tool_calls") or []) if not re.search(r"-suite\d+$", str(tc.get("id") or ""))]
    return hashlib.sha256(json.dumps({"content": m.get("content") or "", "appels": appels}, ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()


def verifier_actions(messages):
    """Signaux graves attribués à chaque écriture candidate, sans résultats futurs."""
    from outils.controle_regles import controler, niveau
    dernier = messages[-1]
    ecritures = _ecritures()
    resultat = []
    for appel in dernier.get("tool_calls") or []:
        if appel["function"]["name"] not in ecritures:
            continue
        candidat = {**dernier, "tool_calls": [appel]}
        historique = messages[:-1] + [candidat]
        decalage = int(not historique or historique[0].get("role") != "system")
        indice = len(historique) - 1 + decalage
        for signal in controler({"messages": historique}, REGLES_ACTIONS):
            if signal["message"] == indice and niveau(signal["regle"]) == "grave":
                resultat.append((signal, appel))
    return resultat


async def executer_outils(ctx, conv, tour, span_parent, reponse, demandes, noms, messages) -> None:
    """Les outils demandés dans un appel, réponses ajoutées à `messages` dans l'ordre des appels. Sans variante, l'un
    après l'autre. Variante « parallele » d'E1 : si toutes les demandes sont des lectures, elles partent ensemble.
    Variante « calcule » : le chaînage après verifier_identite (_chainer)."""
    prepares = []
    for tc in demandes:
        nom = tc["function"]["name"]
        try:
            args = json.loads(tc["function"]["arguments"] or "{}")
            if not isinstance(args, dict):
                raise ValueError("arguments qui ne sont pas un objet")
        except ValueError as e:
            raise PanneTour("format", f"{nom} : arguments illisibles ({e})") from e
        if nom not in noms:
            raise PanneTour("format", f"outil inconnu : {nom}")
        prepares.append((tc, nom, args))
    v = getattr(ctx.banc, "variante", frozenset())
    if "parallele" in v and len(prepares) > 1 and not any(n in _ecritures() for _, n, _ in prepares):
        # variante « parallele » d'E1 : que des lectures, elles partent ensemble ; réponses dans l'ordre des appels
        textes = await asyncio.gather(*(_outil(ctx, conv, tour, span_parent, n, a) for _, n, a in prepares))
    else:
        textes = [await _outil(ctx, conv, tour, span_parent, n, a) for _, n, a in prepares]
    for (tc, _, _), texte in zip(prepares, textes):
        messages.append({"role": "tool", "tool_call_id": tc["id"], "content": texte})
    if "calcule" in v:
        await _chainer(ctx, conv, tour, span_parent, reponse, prepares, textes, messages)


def _ecritures() -> set:
    from mcp_banque.banque.outils import OUTILS_ECRITURE
    return set(OUTILS_ECRITURE)


async def _chainer(ctx, conv, tour, span_parent, reponse, prepares, textes, messages) -> None:
    """Variante « calcule » d'E1 (mcp_banque/banque/environnement.py, brancher_variante) : après un verifier_identite
    réussi qui porte un motif, le code enchaîne consulter_client puis la lecture du motif ; chaque appel enchaîné est
    écrit dans la conversation comme un appel d'outil ordinaire (dans le message de l'agent, avec sa réponse), ce que
    le modèle relit au tour suivant et le correcteur rejoue. Un appel déjà demandé n'est pas refait."""
    from mcp_banque.banque.environnement import suite_lecture
    demandes = {(n, json.dumps(a, sort_keys=True)) for _, n, a in prepares}
    for (tc, nom, args), texte in list(zip(prepares, textes)):
        motif = args.get("motif")
        if nom != "verifier_identite" or not motif or texte.startswith("Error:"):
            continue
        try:
            if not json.loads(texte).get("identite_verifiee"):
                continue
        except (ValueError, AttributeError):
            continue
        suite, k = [("consulter_client", {"client_id": str(args.get("client_id"))})], 0
        while suite:
            n, a = suite.pop(0)
            if (n, json.dumps(a, sort_keys=True)) in demandes:
                continue
            k += 1
            ident = f"{tc['id']}-suite{k}"
            rep = await _outil(ctx, conv, tour, span_parent, n, a)
            reponse.setdefault("tool_calls", []).append({"id": ident, "type": "function",
                                                         "function": {"name": n, "arguments": json.dumps(a, ensure_ascii=False)}})
            messages.append({"role": "tool", "tool_call_id": ident, "content": rep})
            demandes.add((n, json.dumps(a, sort_keys=True)))
            if not rep.startswith("Error:"):
                try:
                    suite += suite_lecture(str(motif).strip().lower(), n, json.loads(rep))
                except (ValueError, AttributeError, TypeError, KeyError):
                    pass


async def _outil(ctx, conv, tour, span_parent, nom, args) -> str:
    """Un appel d'outil, avec sa ligne de journal ; une exception du banc est une panne « outil »."""
    debut = ctx.maintenant()
    span_o = ctx.traces.debut(f"outil {nom}", span_parent) if ctx.traces and span_parent else None
    erreur, refus, texte = None, False, ""
    try:
        texte, refus = await ctx.banc.appeler_outil(conv, nom, args)
    except ErreurBanc as e:
        erreur = str(e)[:300]
        raise PanneTour("outil", erreur) from e
    except ErreurAgent:
        raise
    except Exception as e:  # noqa: BLE001  (levé par le banc : système)
        erreur = repr(e)[:300]
        raise PanneTour("outil", erreur) from e
    finally:
        ctx.journal.ecrire("outil", conv=conv.id, tour=tour, nom=nom, debut=round(debut, 4),
                           fin=round(ctx.maintenant(), 4), refus=refus, erreur=erreur)
        if span_o is not None:
            ctx.traces.fin(span_o, {"refus": refus, "erreur": erreur})
    return texte
