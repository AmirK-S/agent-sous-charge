"""Le calendrier des arrivées (protocole v5, §6) et la graine officielle (I13).

- **Arrivées ouvertes** : intervalles exponentiels de débit λ (loi de Poisson), tirés d'avance. Les clients
  arrivent que l'agent suive ou non.
- **Mélange par blocs de 6** : chaque bloc contient un client de chaque scénario, dans un ordre au hasard.
- **Tirages communs** : quatre flux de hasard séparés (arrivées, ordre des scénarios, tâche, graine de la
  conversation). Le k-ième client est donc le même (scénario, tâche, client unique) quel que soit le débit
  ou la configuration : seule son heure d'arrivée change. Deux marches se comparent sur les mêmes clients.
- **Graine de développement** connue (2026). **Graine officielle** tirée au dernier moment par
  `python -m charge.calendrier tirer`, gardée hors du dépôt jusqu'à la fin de la séance officielle ; seule son
  empreinte SHA-256 est commitée avant. `reveler` vérifie après coup que la graine jouée est bien celle-là.
"""
import argparse
import hashlib
import json
import os
import random
import secrets
from dataclasses import asdict, dataclass

GRAINE_DEV = 2026
SCENARIOS = ("S1", "S2", "S3", "W1", "W2", "W3")
# GRAINES_DIR : sur la machine louée, le dossier où le Mac a posé la graine officielle (hors du dépôt)
DOSSIER_GRAINES = os.environ.get("GRAINES_DIR") or os.path.expanduser("~/.cache/agent-sous-charge/graines")


@dataclass
class Arrivee:
    numero: int        # rang du client dans la séance (0, 1, 2…)
    palier: int
    prevu_s: float     # heure d'arrivée prévue, secondes depuis T0
    scenario: str
    tache: str
    graine: int        # graine de la conversation : client unique, robot, réflexion


class Tirages:
    """Les quatre flux de hasard d'une séance. Le k-ième client ne dépend que de la graine et de k."""

    def __init__(self, graine: int, taches_par_scenario: dict[str, list[str]]):
        self.r_arrivees = random.Random(f"{graine}/arrivees")
        self.r_ordre = random.Random(f"{graine}/ordre")
        self.r_tache = random.Random(f"{graine}/tache")
        self.r_conv = random.Random(f"{graine}/conversation")
        self.taches = {s: list(v) for s, v in taches_par_scenario.items() if v}
        self.scenarios = [s for s in SCENARIOS if s in self.taches] or sorted(self.taches)
        self._bloc: list[str] = []
        self._pile: dict[str, list[str]] = {s: [] for s in self.taches}
        self.k = 0

    def client_suivant(self) -> tuple[int, str, str, int]:
        if not self._bloc:
            self._bloc = list(self.scenarios)
            self.r_ordre.shuffle(self._bloc)
        s = self._bloc.pop()
        if not self._pile[s]:  # chaque tâche d'un scénario passe une fois avant qu'une autre ne repasse
            self._pile[s] = sorted(self.taches[s])
            self.r_tache.shuffle(self._pile[s])
        t = self._pile[s].pop()
        k, self.k = self.k, self.k + 1
        return k, s, t, self.r_conv.randrange(1 << 31)

    def intervalle(self, debit_par_min: float) -> float:
        return self.r_arrivees.expovariate(debit_par_min / 60.0)


class TiragesFixes(Tirages):
    """Des passages imposés, joués dans l'ordre donné : [[scénario, tâche, graine], ...] (outils/qualite_api.py :
    un sous-ensemble des passages qu'une graine aurait tirés, mêmes « tâche#graine », donc comparables un à un).
    Pas de répétition : un tirage de plus que la liste est une erreur."""

    def __init__(self, passages: list):
        self.passages = [(str(s), str(t), int(g)) for s, t, g in passages]
        if not self.passages:
            raise ValueError("aucun passage à jouer")
        self.r_arrivees = random.Random("passages-fixes/arrivees")
        self.taches: dict[str, list[str]] = {}
        for s, t, _ in self.passages:
            self.taches.setdefault(s, [])
            if t not in self.taches[s]:
                self.taches[s].append(t)
        self.scenarios = sorted(self.taches)
        self.k = 0

    def client_suivant(self) -> tuple[int, str, str, int]:
        if self.k >= len(self.passages):
            raise RuntimeError(f"plus que les {len(self.passages)} passages imposés")
        s, t, g = self.passages[self.k]
        k, self.k = self.k, self.k + 1
        return k, s, t, g


def calendrier(tirages: Tirages, paliers: list[tuple[float, float, float]]) -> list[Arrivee]:
    """paliers : liste de (débit en clients/min, début en s, fin en s), enchaînés. Arrivées dans [début, fin)."""
    sortie = []
    for i, (debit, debut, fin) in enumerate(paliers):
        t = debut
        while debit > 0:
            t += tirages.intervalle(debit)
            if t >= fin:
                break
            k, s, tache, g = tirages.client_suivant()
            sortie.append(Arrivee(k, i, round(t, 4), s, tache, g))
    return sortie


def empreinte(graine: int | str) -> str:
    return hashlib.sha256(str(graine).encode()).hexdigest()


def tirer(dossier: str = DOSSIER_GRAINES, nom: str = "officielle") -> tuple[int, str]:
    """Tire une graine du hasard du système, la garde hors du dépôt, renvoie (graine, empreinte)."""
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, f"{nom}.json")
    if os.path.exists(chemin):
        raise SystemExit(f"{chemin} existe déjà : une graine officielle ne se retire pas")
    graine = secrets.randbelow(1 << 31)
    e = empreinte(graine)
    with open(chemin, "w") as f:
        json.dump({"graine": graine, "empreinte": e}, f)
    os.chmod(chemin, 0o600)
    return graine, e


def lire_graine(nom: str, dossier: str = DOSSIER_GRAINES) -> int:
    with open(os.path.join(dossier, f"{nom}.json")) as f:
        return json.load(f)["graine"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("tirer", help="tirer la graine officielle (affiche seulement son empreinte)")
    t.add_argument("--nom", default="officielle")
    t.add_argument("--dossier", default=DOSSIER_GRAINES)
    r = sp.add_parser("reveler", help="vérifier qu'une graine correspond à l'empreinte commitée")
    r.add_argument("graine")
    r.add_argument("empreinte")
    a = p.parse_args()
    if a.cmd == "tirer":
        _, e = tirer(a.dossier, a.nom)
        print(f"empreinte à commiter avant la séance officielle : {e}")
        print(f"graine gardée dans {a.dossier}/{a.nom}.json (hors dépôt), révélée après la séance")
    else:
        ok = empreinte(a.graine) == a.empreinte
        print("graine conforme à l'empreinte" if ok else "ÉCART : la graine ne correspond pas")
        raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()


__all__ = ["Arrivee", "Tirages", "calendrier", "empreinte", "tirer", "asdict", "GRAINE_DEV", "SCENARIOS"]
