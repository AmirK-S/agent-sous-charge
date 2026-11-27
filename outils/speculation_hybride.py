"""Spéculation hybride (piste b1 de banc/plan-optimisation.md, § 6) : un index de suffixes en CPU, à côté du MTP.

Le proposeur (`ProposeurSuffixes`) garde deux index de contextes :
- un index **global** des séquences finies (requêtes passées), mis à jour à la fin de chaque requête, borné en nombre
  de séquences (les plus anciennes sortent) ;
- un index **local** de la requête en cours (son prompt et ce qu'elle a déjà généré).
Pour proposer, il cherche le plus long contexte connu (de `n_max` à `n_min` tokens, l'index local d'abord), prend
le token suivant le plus fréquent s'il a au moins `seuil` de probabilité, et recommence, jusqu'à `k_max` tokens. La
règle est celle de la simulation d'E3 (`e3-plan-innovation/specialise.py`), pour que les chiffres se comparent. Chaque
token proposé porte sa probabilité empirique : la **confiance** sert à choisir entre suffixes et MTP *avant* la
vérification, ce que peut faire un vrai serveur.

Politiques simulées (`simuler`) sur nos appels enregistrés, MTP tiré comme E3 (90,3 / 79,6 / 71,3 % d'acceptation
cumulée sur 3 tokens, indépendant des suffixes) :
- `mtp` : le MTP seul ;
- `suffixes` : l'index seul ;
- `oracle` : à chaque pas, le meilleur des deux **après coup** (la borne d'E3, irréalisable : on ne sait qu'après la
  vérification lequel l'emportait) ;
- `confiance` : les suffixes quand leur longueur acceptée attendue (somme des probabilités cumulées) dépasse celle du
  MTP (2,41), sinon le MTP ;
- `chaine` : le MTP, prolongé par les suffixes à partir de ses 3 tokens (une seule chaîne, vérifiée d'un coup) ;
- `confiance+chaine` : `confiance`, et la chaîne quand le MTP est choisi.

La justesse gloutonne ne dépend pas du proposeur : un brouillon vérifié par l'échantillonnage glouton n'est gardé que
jusqu'au premier token différent de l'argmax du modèle, puis le token du modèle est pris. `decoder_glouton_specule`
le vérifie sur un modèle jouet (mêmes tokens qu'au décodage glouton, quels que soient les brouillons).

  python3 outils/speculation_hybride.py                       # simulation sur l'enregistrement du repérage d'avant gel
  python3 -m unittest outils/test_speculation_hybride.py -v
Bibliothèque standard seulement.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import sys
import time
import tracemalloc

ENREGISTREMENT = os.path.expanduser(
    "~/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306/rejeu/conversations.jsonl")
PREFIXE = 5578                      # préfixe commun à tous les clients (règlement, outils) : hors de l'index local
ACC_MTP = (0.903, 0.796, 0.713)     # acceptation cumulée du MTP mesurée (E3), 3 tokens proposés
ATTENDU_MTP = sum(ACC_MTP)          # tokens acceptés attendus du MTP par pas (2,41)


class Index:
    """Contextes de `n_min` à `n_max` tokens -> compte des tokens suivants."""

    def __init__(self, n_min: int = 3, n_max: int = 12):
        self.n_min, self.n_max = n_min, n_max
        self.t: dict[tuple, collections.Counter] = {}

    def ajouter(self, seq, debut: int = 0, signe: int = 1) -> None:
        """Indexe chaque position j >= debut de `seq` (le token seq[j] après ses n prédécesseurs)."""
        for j in range(max(debut, self.n_min), len(seq)):
            self.ajouter_position(seq, j, signe)

    def ajouter_position(self, seq, j: int, signe: int = 1) -> None:
        for n in range(self.n_min, min(self.n_max, j) + 1):
            cle = tuple(seq[j - n:j])
            c = self.t.get(cle)
            if c is None:
                if signe < 0:
                    continue
                c = self.t[cle] = collections.Counter()
            c[seq[j]] += signe
            if c[seq[j]] <= 0:
                del c[seq[j]]
                if not c:
                    del self.t[cle]

    def chercher(self, ctx) -> collections.Counter | None:
        return None


class ProposeurSuffixes:
    def __init__(self, n_min: int = 3, n_max: int = 12, seuil: float = 0.5, max_sequences: int = 10_000):
        self.n_min, self.n_max, self.seuil = n_min, n_max, seuil
        self.glob = Index(n_min, n_max)
        self.sequences: collections.deque = collections.deque()
        self.max_sequences = max_sequences
        self.loc: Index | None = None

    # ------------------------------------------------------------------ cycle d'une requête
    def debut_requete(self, prompt, debut_local: int = 0) -> None:
        """Index local : le prompt propre de la requête (après le préfixe commun), puis sa sortie au fil de l'eau."""
        self.loc = Index(self.n_min, self.n_max)
        self.ctx = list(prompt)
        self.loc.ajouter(self.ctx, debut=max(debut_local, self.n_min))

    def accepter(self, toks) -> None:
        """Les tokens que le modèle a confirmés (acceptés et bonus) entrent dans le contexte et l'index local."""
        for t in toks:
            self.ctx.append(t)
            self.loc.ajouter_position(self.ctx, len(self.ctx) - 1)

    def fin_requete(self, sortie, contexte_avant) -> None:
        """La requête finie entre dans l'index global : sa sortie, avec les `n_max` tokens qui la précèdent."""
        seq = list(contexte_avant[-self.n_max:]) + list(sortie)
        self.glob.ajouter(seq, debut=min(self.n_max, len(contexte_avant)))
        self.sequences.append((seq, min(self.n_max, len(contexte_avant))))
        while len(self.sequences) > self.max_sequences:
            vieille, d = self.sequences.popleft()
            self.glob.ajouter(vieille, debut=d, signe=-1)
        self.loc = None

    # ------------------------------------------------------------------ proposition
    def proposer(self, k_max: int, ctx=None) -> list[tuple[int, float]]:
        """Jusqu'à `k_max` tokens (token, probabilité empirique), en suivant le plus long contexte connu."""
        c = list(self.ctx if ctx is None else ctx)
        prop = []
        while len(prop) < k_max:
            suivant = None
            for n in range(self.n_max, self.n_min - 1, -1):
                if len(c) < n:
                    continue
                cle = tuple(c[-n:])
                cnt = (self.loc.t.get(cle) if self.loc else None) or self.glob.t.get(cle)
                if cnt:
                    tok, f = cnt.most_common(1)[0]
                    p = f / sum(cnt.values())
                    if p >= self.seuil:
                        suivant = (tok, p)
                    break
            if suivant is None:
                break
            prop.append(suivant)
            c.append(suivant[0])
        return prop

    def entrees(self) -> int:
        return len(self.glob.t) + (len(self.loc.t) if self.loc else 0)


def attendu(prop) -> float:
    """Tokens acceptés attendus d'une proposition : somme des probabilités cumulées."""
    s, p = 0.0, 1.0
    for _, q in prop:
        p *= q
        s += p
    return s


def acceptes(prop_toks, vrai, i: int) -> int:
    a = 0
    while a < len(prop_toks) and i + a < len(vrai) and prop_toks[a] == vrai[i + a]:
        a += 1
    return a


def tirer_mtp(rng: random.Random) -> int:
    """Tokens du MTP acceptés à ce pas (0 à 3), tirés comme E3 : acceptations cumulées ACC_MTP."""
    m = 0
    for idx, pk in enumerate(ACC_MTP):
        if rng.random() < pk / (ACC_MTP[idx - 1] if idx else 1):
            m += 1
        else:
            break
    return m


POLITIQUES = ("mtp", "suffixes", "oracle", "confiance", "chaine", "confiance+chaine")


def simuler(appels, politique: str, k_max: int = 16, graine: int = 0, ordre=None, mesurer=False) -> dict:
    """Tokens par pas et longueur moyenne du brouillon vérifié, sur des appels {prompt_token_ids, token_ids, conv,
    appel}. Les conversations passent dans `ordre` ; dans chacune, les appels dans l'ordre. Le hasard du MTP est le
    même pour toutes les politiques (même graine, même position)."""
    assert politique in POLITIQUES
    par = collections.defaultdict(list)
    for a in appels:
        par[a["conv"]].append(a)
    convs = [sorted(v, key=lambda x: x["appel"]) for _, v in sorted(par.items())]
    ordre = ordre or list(range(len(convs)))
    prop = ProposeurSuffixes()
    pas = toks = verifies = choix_suffixes = 0
    temps, n_prop = 0.0, 0
    for ci in ordre:
        for l in convs[ci]:
            prompt, vrai = l["prompt_token_ids"], l["token_ids"]
            prop.debut_requete(prompt, debut_local=PREFIXE)
            rng = random.Random(f"{graine}:{l['conv']}:{l['appel']}")
            i = 0
            while i < len(vrai):
                m = tirer_mtp(rng)
                if politique == "mtp":
                    a, g = m, 3
                else:
                    t0 = time.perf_counter()
                    ps = prop.proposer(k_max)
                    temps += time.perf_counter() - t0
                    n_prop += 1
                    a_s = acceptes([t for t, _ in ps], vrai, i)
                    if politique == "suffixes":
                        a, g = a_s, len(ps)
                    elif politique == "oracle":
                        a, g = max(a_s, m), max(len(ps), 3)
                    else:
                        use_s = politique.startswith("confiance") and attendu(ps) > ATTENDU_MTP
                        if use_s:
                            a, g = a_s, len(ps)
                            choix_suffixes += 1
                        elif politique.endswith("chaine"):
                            # MTP, puis les suffixes à partir de ses 3 tokens (le contexte qu'ils supposent)
                            if m == 3 and i + 3 <= len(vrai):
                                suite = prop.proposer(k_max - 3, ctx=prop.ctx + list(vrai[i:i + 3]))
                                a2 = acceptes([t for t, _ in suite], vrai, i + 3)
                                a, g = 3 + a2, 3 + len(suite)
                            else:
                                a, g = m, 3
                        else:
                            a, g = m, 3
                av = min(a + 1, len(vrai) - i)  # acceptés, plus le token du modèle
                prop.accepter(vrai[i:i + av])
                i += av
                pas += 1
                verifies += g + 1
            toks += len(vrai)
            prop.fin_requete(vrai, prompt)
    r = {"politique": politique, "k_max": k_max, "tokens_par_pas": round(toks / pas, 3),
         "brouillon_moyen": round(verifies / pas - 1, 2), "pas": pas, "tokens": toks,
         "part_suffixes": round(choix_suffixes / pas, 3) if politique.startswith("confiance") else None}
    if n_prop:
        r["cpu_us_par_proposition"] = round(1e6 * temps / n_prop, 1)
    r["entrees_index"] = prop.entrees()
    return r


def memoire(appels) -> dict:
    """Mémoire de l'index global après tous les appels (tracemalloc), et nombre d'entrées."""
    tracemalloc.start()
    p = ProposeurSuffixes()
    for a in appels:
        p.fin_requete(a["token_ids"], a["prompt_token_ids"])
    cur, _ = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"sequences": len(appels), "entrees": len(p.glob.t), "octets": cur,
            "octets_par_token_genere": round(cur / sum(len(a["token_ids"]) for a in appels), 1)}


# --------------------------------------------------------------------------- justesse gloutonne (modèle jouet)
def decoder_glouton_specule(argmax, prompt, n, brouillon) -> tuple[list, int]:
    """Décodage spéculatif glouton : `brouillon(ctx)` propose des tokens ; le modèle (`argmax(ctx)` : le token suivant)
    vérifie chaque position, garde le brouillon jusqu'au premier écart et prend son propre token. Rend (sortie, pas)."""
    ctx, sortie, pas = list(prompt), [], 0
    while len(sortie) < n:
        prop = list(brouillon(ctx))
        pas += 1
        for t in prop:
            if len(sortie) >= n:
                break
            vrai = argmax(ctx)
            if t != vrai:
                break
            ctx.append(t)
            sortie.append(t)
        if len(sortie) < n:
            t = argmax(ctx)  # le token du modèle (bonus, ou correction du premier écart)
            ctx.append(t)
            sortie.append(t)
    return sortie, pas


def charger(chemin: str = ENREGISTREMENT, n: int | None = None) -> list:
    L = [json.loads(x) for x in open(chemin)][1:]
    return [l for l in L if l.get("type", "appel") == "appel"][:n] if n else L


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fichier", default=ENREGISTREMENT)
    ap.add_argument("--k-max", type=int, nargs="+", default=[8, 16])
    a = ap.parse_args(argv)
    appels = charger(a.fichier)
    convs = sorted({l["conv"] for l in appels})
    ordre = list(range(len(convs)))
    random.Random(7).shuffle(ordre)  # l'ordre d'E3, pour comparer
    sortie = {"appels": len(appels), "conversations": len(convs), "resultats": []}
    for k in a.k_max:
        for pol in POLITIQUES:
            if pol == "mtp" and k != a.k_max[0]:
                continue
            r = simuler(appels, pol, k_max=k, ordre=ordre)
            sortie["resultats"].append(r)
            print(json.dumps(r, ensure_ascii=False), flush=True)
    sortie["memoire"] = memoire(appels)
    print(json.dumps(sortie["memoire"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
