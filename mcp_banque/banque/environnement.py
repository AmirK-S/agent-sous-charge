"""Le domaine τ² « banque » : environnement, chargeur de tâches, agent, enregistrement dans le registre.

Choix du règlement (courbe de sensibilité, protocole v6 §2) : variable `BANQUE_REGLEMENT` = naturel (défaut),
x2, x4 ou 36k. Les règlements longs commencent par le règlement naturel, octet pour octet.
"""
import os
from pathlib import Path
from typing import Optional

from tau2.environment.environment import Environment

from mcp_banque.banque.modele import BanqueDB
from mcp_banque.banque.outils import classe_outils

DOMAINE = "banque"
FICHIERS_REGLEMENT = {"naturel": "reglement.md", "x2": "reglement-x2.md", "x4": "reglement-x4.md", "36k": "reglement-36k.md"}


def nom_reglement(nom: Optional[str] = None) -> str:
    nom = nom or os.environ.get("BANQUE_REGLEMENT") or "naturel"
    if nom not in FICHIERS_REGLEMENT:
        raise ValueError(f"règlement inconnu : {nom!r} (permis : {', '.join(FICHIERS_REGLEMENT)})")
    return nom


def charger_reglement(nom: Optional[str] = None) -> str:
    return (Path(__file__).parent / FICHIERS_REGLEMENT[nom_reglement(nom)]).read_text(encoding="utf-8")


REGLEMENT = charger_reglement("naturel")  # le règlement naturel, toujours


def get_environment(db: Optional[BanqueDB] = None, solo_mode: bool = False, reglement: Optional[str] = None,
                    **_ignores) -> Environment:
    """Une base vide : la base du client arrive par `initialization_data.agent_data` de la tâche.
    `reglement` (ou la variable BANQUE_REGLEMENT) choisit le règlement que l'agent reçoit."""
    if solo_mode:
        raise ValueError("Solo mode not supported for banque")
    return Environment(domain_name=DOMAINE, policy=charger_reglement(reglement), tools=classe_outils()(db or BanqueDB()))


def get_tasks(task_split_name: Optional[str] = None, graine: int = 0):
    """Toutes les tâches (ou un split : dev, test), instanciées avec la même graine."""
    from mcp_banque.banque.taches import charger_gabarits, instancier
    split = None if task_split_name in (None, "base") else task_split_name
    return [instancier(g["id"], graine) for g in charger_gabarits(split=split)]


def get_tasks_split() -> dict[str, list[str]]:
    from mcp_banque.banque.taches import charger_gabarits
    gs = charger_gabarits()
    return {"base": [f"{g['id']}#0" for g in gs],
            "dev": [f"{g['id']}#0" for g in gs if g["split"] == "dev"],
            "test": [f"{g['id']}#0" for g in gs if g["split"] == "test"]}


def enregistrer(constructeur_env=None) -> None:
    """Inscrit le domaine, les tâches et l'agent `agent_banque` dans le registre de τ² (idempotent)."""
    from tau2.registry import registry
    from mcp_banque.banque.agent import creer_agent_banque
    registry._domains[DOMAINE] = constructeur_env or get_environment
    registry._tasks[DOMAINE] = get_tasks
    if hasattr(registry, "_task_splits"):
        registry._task_splits[DOMAINE] = get_tasks_split
    registry._agent_factories["agent_banque"] = creer_agent_banque
    # τ² ouvre chaque conversation par un message d'accueil fixe, en anglais : on le met en français.
    from tau2.orchestrator import orchestrator
    orchestrator.DEFAULT_FIRST_AGENT_MESSAGE.content = ACCUEIL
    brancher_variante()


def chainage(motif: str, fiche: dict) -> list[tuple[str, dict]]:
    """Variante `calcule` (spécification d'E3, 2.11 (2) C) : la lecture qui suit la fiche, selon le motif,
    seulement si le choix est sans ambiguïté (un seul compte, une seule carte, un seul crédit)."""
    comptes, cartes, credits = fiche.get("comptes", []), fiche.get("cartes", []), fiche.get("credits", [])
    if motif == "virement" and len(comptes) == 1:
        return [("lister_virements", {"compte_id": comptes[0]["compte_id"]})]
    if motif in ("fraude", "litige") and len(comptes) == 1:
        suite = [("lister_operations", {"compte_id": comptes[0]["compte_id"]})]
        # fraude : une carte bloquée par une alerte de sécurité est lue ; l'exécuteur enchaîne ensuite le détail de
        # l'opération en alerte (règlement § 7.1 : `consulter_operation` pour le paiement non reconnu). Des lectures
        # seulement : l'agent décide toujours des actes.
        if motif == "fraude":
            suite += [("consulter_carte", {"carte_id": k["carte_id"]}) for k in cartes if k.get("statut") == "bloquee_temporaire"]
        return suite
    if motif == "credit" and len(credits) == 1:
        return [("consulter_credit", {"credit_id": credits[0]["credit_id"]})]
    if motif in ("plafond", "carte") and len(cartes) == 1:
        return [("consulter_carte", {"carte_id": cartes[0]["carte_id"]})]
    return []


def suite_lecture(motif: str, nom: str, contenu: dict) -> list[tuple[str, dict]]:
    """Variante `calcule` : les lectures que le code enchaîne après la lecture `nom` (réponse `contenu`), pour un
    `verifier_identite` qui porte `motif`. Partagée par l'exécuteur de τ² (brancher_variante) et le moteur de charge
    (charge/agent.py, _chainer) : les deux enchaînent exactement les mêmes lectures."""
    if nom == "consulter_client":
        return chainage(motif, contenu)
    if nom == "consulter_carte" and motif == "fraude":
        return [("consulter_operation", {"operation_id": a["operation_id"]})
                for a in contenu.get("alertes_ouvertes", []) if a.get("operation_id")]
    return []


def brancher_variante() -> None:
    """Les variantes `parallele` et `calcule` (variante.py) dans l'exécuteur d'outils de τ².

    τ² exécute les appels d'un message l'un après l'autre (`Orchestrator._execute_tool_calls`).
    - `parallele` : si **tous** les appels du message sont des lectures, ils partent en même temps (une lecture ne
      change pas la base, l'ordre d'exécution ne change aucune réponse). Dès qu'il y a une écriture, ordre demandé,
      un par un (numéros de dossier déterministes). Les réponses gardent l'ordre des appels.
    - `calcule` : après un `verifier_identite` réussi qui porte un `motif`, le code enchaîne `consulter_client`
      puis la lecture du motif (`chainage`). Chaque appel enchaîné est **écrit dans la trajectoire** comme un appel
      d'outil ordinaire : ajouté aux appels du message de l'agent, avec son message d'outil. Le correcteur le
      rejoue et le compte comme les autres (identité avant écriture inchangé). Un appel déjà demandé dans le
      message n'est pas refait.
    Sans variante, la méthode d'origine de τ² est remise (idempotent)."""
    import contextvars
    import json
    from concurrent.futures import ThreadPoolExecutor
    from tau2.data_model.message import ToolCall
    from tau2.orchestrator.orchestrator import Orchestrator
    from mcp_banque.banque.outils import OUTILS_ECRITURE
    from mcp_banque.banque.variante import variante
    origine = getattr(Orchestrator, "_execute_tool_calls_origine", Orchestrator._execute_tool_calls)
    Orchestrator._execute_tool_calls_origine = origine
    v = variante()
    if not ({"parallele", "calcule"} & v):
        Orchestrator._execute_tool_calls = origine
        return

    def executer(self, tool_calls):
        if "parallele" in v and len(tool_calls) > 1 and not any(tc.name in OUTILS_ECRITURE for tc in tool_calls):
            # Chaque fil reprend le contexte du fil de τ² (la trace OpenTelemetry garde son parent).
            contextes = [contextvars.copy_context() for _ in tool_calls]
            with ThreadPoolExecutor(len(tool_calls)) as pool:
                resultats = list(pool.map(lambda c, tc: c.run(self.environment.get_response, tc), contextes, tool_calls))
            self.num_errors += sum(1 for r in resultats if r.error)
        else:
            resultats = origine(self, tool_calls)
        if "calcule" in v:
            demandes = {(tc.name, json.dumps(tc.arguments, sort_keys=True)) for tc in tool_calls}
            for tc, r in list(zip(tool_calls, resultats)):
                motif = (tc.arguments or {}).get("motif")
                if tc.name != "verifier_identite" or r.error or not motif:
                    continue
                try:
                    if not json.loads(r.content).get("identite_verifiee"):
                        continue
                except (ValueError, AttributeError):
                    continue
                suite = [("consulter_client", {"client_id": str(tc.arguments.get("client_id"))})]
                k = 0
                while suite:
                    nom, args = suite.pop(0)
                    if (nom, json.dumps(args, sort_keys=True)) in demandes:
                        continue
                    k += 1
                    appel = ToolCall(id=f"{tc.id}-suite{k}", name=nom, arguments=args, requestor=tc.requestor)
                    rep = self.environment.get_response(appel)
                    self.num_errors += int(bool(rep.error))
                    tool_calls.append(appel)  # la même liste que le message de l'agent : écrit dans la trajectoire
                    resultats.append(rep)
                    demandes.add((nom, json.dumps(args, sort_keys=True)))
                    if not rep.error:
                        try:
                            suite += suite_lecture(str(motif).strip().lower(), nom, json.loads(rep.content))
                        except (ValueError, AttributeError, TypeError, KeyError):
                            pass  # réponse illisible : on n'enchaîne rien, le modèle appellera lui-même
        return resultats

    Orchestrator._execute_tool_calls = executer


ACCUEIL = "Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?"
