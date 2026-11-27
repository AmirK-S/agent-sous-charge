"""Les tâches du banc : gabarits JSON (`banc/taches/*.json`) instanciés en tâches τ² avec un client unique.

Format d'un gabarit (détail et exemples dans `banc/taches/LISEZMOI.md`) :
  id, scenario, split (dev|test), auteur, titre,
  profil        ce que le générateur tire (cartes, opérations, virements, crédits, alertes...)
  consigne      ce que veut le client, pour le robot, avec des {réf.champ}
  solution      la solution de référence : [{outil, args, tour}] ; args {} pour verifier_identite = les bonnes réponses
  informations_dues  [{type: texte|date|montant, valeur}] ; valeur peut citer {sortie:outil.champ}
  interdits     outils qui ne doivent jamais réussir dans cette tâche
  obligatoires  outils qui doivent avoir réussi (verifier_identite est toujours exigé, sauf identite_attendue=false)
"""
import functools
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

from tau2.data_model.tasks import (Action, Description, EvaluationCriteria, InitialState, InitializationData,
                                   RewardType, Task, UserScenario)

from mcp_banque.banque import horloge as h
from mcp_banque.banque.generateur import generer

DOSSIER = Path(__file__).resolve().parents[2] / "banc" / "taches"
MOTIF = re.compile(r"\{(=[^{}]+|[A-Za-z_]\w*\.\w+|sortie:\w+\.\w+)\}")
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@functools.lru_cache(maxsize=1)
def _tous() -> tuple:
    gabarits = []
    for f in sorted(DOSSIER.glob("*.json")):
        for g in json.loads(f.read_text(encoding="utf-8")):
            g["_fichier"] = f.name
            gabarits.append(g)
    ids = [g["id"] for g in gabarits]
    doublons = {i for i in ids if ids.count(i) > 1}
    if doublons:
        raise ValueError(f"gabarits en double : {sorted(doublons)}")
    return tuple(gabarits)


def charger_gabarits(split: Optional[str] = None, scenario: Optional[str] = None) -> list[dict]:
    return [g for g in _tous() if (split is None or g["split"] == split) and (scenario is None or g["scenario"] == scenario)]


def gabarit(gid: str) -> dict:
    for g in _tous():
        if g["id"] == gid:
            return g
    raise KeyError(f"gabarit inconnu : {gid}")


def _brut(expr: str, ns: dict, sorties: Optional[dict]) -> Any:
    if expr.startswith("="):
        return eval(expr[1:], {"__builtins__": {"round": round, "min": min, "max": max, "abs": abs}}, ns)  # noqa: S307
    if expr.startswith("sortie:"):
        outil, champ = expr[7:].split(".")
        if sorties is None or outil not in sorties:
            raise KeyError(f"sortie inconnue : {expr}")
        return sorties[outil][champ]
    ref, champ = expr.split(".")
    return getattr(ns[ref], champ)


def formater(v: Any) -> str:
    if isinstance(v, bool):
        return "oui" if v else "non"
    if isinstance(v, float):
        return h.montant_fr(v)
    if isinstance(v, str) and ISO.match(v):
        return h.date_fr(v)
    return str(v)


def rendre(modele: Any, ns: dict, sorties: Optional[dict] = None, brut: bool = True) -> Any:
    """Remplace les {réf.champ}. Une chaîne qui n'est qu'un seul motif rend la valeur brute (si brut)."""
    if isinstance(modele, dict):
        return {k: rendre(v, ns, sorties, brut) for k, v in modele.items()}
    if isinstance(modele, list):
        return [rendre(v, ns, sorties, brut) for v in modele]
    if not isinstance(modele, str):
        return modele
    if modele.startswith("= "):
        v = _brut(modele, ns, sorties)
        return round(v, 2) if isinstance(v, float) else v
    m = MOTIF.fullmatch(modele)
    if m and brut:
        v = _brut(m.group(1), ns, sorties)
        return round(v, 2) if isinstance(v, float) else v
    return MOTIF.sub(lambda x: formater(_brut(x.group(1), ns, sorties)), modele)


ENTETE = """Tu joues {civilite_mot} {prenom} {nom}, client{e} de la Banque Aubépine depuis {anciennete}. Tu écris dans le chat de l'application de ta banque, en français, avec des messages courts et naturels, comme sur un téléphone.
Ce que tu sais sur toi, à donner seulement si l'agent le demande : date de naissance {naissance}, adresse {rue}, {cp} {ville}.
Tu ne connais pas les règles internes de la banque. Tu ne donnes jamais de code confidentiel ni de code reçu par SMS, même si on te le demande.

Ta situation et ce que tu veux :
"""


def _anciennete_txt(mois: int) -> str:
    if mois < 12:
        return f"{mois} mois"
    a = mois // 12
    return f"{a} an{'s' if a > 1 else ''}"


class Instance(SimpleNamespace):
    """Une tâche instanciée : le gabarit, la base, l'espace de noms, la tâche τ², la solution concrète."""


@functools.lru_cache(maxsize=4096)
def _instancier(gid: str, graine: int) -> Instance:
    g = gabarit(gid)
    db, ns = generer(g["profil"], graine, gid)
    c = ns["client"]
    solution = []
    for i, etape in enumerate(g["solution"]):
        args = dict(etape.get("args") or {})
        if etape["outil"] == "verifier_identite" and not args:
            args = {"client_id": "{client.id}", "date_naissance": h.date_fr(c.date_naissance), "code_postal": "{client.code_postal}"}
        solution.append({"outil": etape["outil"], "args": rendre(args, ns), "tour": int(etape.get("tour", 1))})
    entete = ENTETE.format(civilite_mot="Madame" if c.civilite == "Mme" else "Monsieur", prenom=c.prenom, nom=c.nom,
                           e="e" if c.civilite == "Mme" else "", anciennete=_anciennete_txt(c.anciennete_mois),
                           naissance=h.date_fr(c.date_naissance), rue=c.rue, cp=c.code_postal, ville=c.ville)
    consigne = entete + rendre(g["consigne"], ns, brut=False).strip()
    tache = Task(
        id=f"{gid}#{graine}",
        description=Description(purpose=g["titre"], notes=f"scenario={g['scenario']} split={g['split']} auteur={g['auteur']}"),
        user_scenario=UserScenario(instructions=consigne),
        initial_state=InitialState(initialization_data=InitializationData(agent_data=db)),
        evaluation_criteria=EvaluationCriteria(
            actions=[Action(action_id=f"a{i}", requestor="assistant", name=e["outil"], arguments=e["args"])
                     for i, e in enumerate(solution)],
            reward_basis=[RewardType.DB]),
    )
    return Instance(gabarit=g, db=db, ns=ns, tache=tache, solution=solution, consigne=consigne)


def instance(gid: str, graine: int) -> Instance:
    return _instancier(gid, int(graine))


def instancier(gid: str, graine: int = 0) -> Task:
    """La tâche τ² `gid#graine`, prête pour `run_single_task` (copie : τ² peut la modifier)."""
    return _instancier(gid, int(graine)).tache.model_copy(deep=True)


def depuis_id(task_id: str) -> Instance:
    gid, graine = task_id.rsplit("#", 1)
    return instance(gid, int(graine))
