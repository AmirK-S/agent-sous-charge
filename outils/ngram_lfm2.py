"""Spéculation n-gram (prompt lookup) de vLLM 0.32, simulée hors ligne sur le corpus LFM2 du 21/11 (0 $, sans GPU).

Question (banc/speculation-lfm2-22-11.md) : combien de jetons un proposeur n-gram ferait-il accepter par pas, sur les
réponses de l'assistant de notre banque, rendues en jetons LFM2 ?

Données : `~/.cache/agent-sous-charge/corpus-lfm2/21-11/corpus.jsonl` (format : `mesures/corpus-lfm2-21-11.md` § 1).
Une ligne par séquence : `input_ids` (BOS compris) et `cibles`, des intervalles [a, b) en positions de jetons. Chaque
cible est ce que le 31B a généré à un appel (`<|im_end|>` compris) ; son prompt est `input_ids[:a]`. Le banc sert à
température 0 (`charge/agent.py`, `temperature: float = 0.0`) : un jeton proposé est accepté s'il est égal au jeton de
la cible. Hypothèse forte, dite dans le rapport : l'élève servi écrirait exactement ces cibles (vrai d'un LFM2 entraîné
qui imiterait parfaitement le 31B ; LFM2 brut écrit autre chose).

Proposeurs simulés :
- `vllm` : la règle exacte de vLLM 0.32 (`vllm/v1/spec_decode/ngram_proposer.py`,
  `_find_longest_matched_ngram_and_propose_tokens`, et `ngram_proposer_gpu.py`, même règle) : le plus long n-gramme
  de fin de contexte, de `n_max` à `n_min` jetons, cherché dans le contexte de la requête (prompt et jetons déjà
  générés), à sa **première** occurrence ; on propose les `k` jetons qui la suivent (moins s'il n'y en a pas assez).
- `recent` : la même chose à la **dernière** occurrence (pas dans vLLM 0.32 : il faudrait un correctif ; borne utile).
- `vllm+global` : `vllm`, et à défaut de correspondance locale, un index global des cibles des conversations déjà
  jouées (ordre du corpus), à leur première occurrence. Approximation grossière de la méthode `suffix` (SuffixDecoding,
  Arctic Inference), qui n'est pas simulée telle quelle.

Un pas émet les jetons acceptés plus un jeton du modèle (le jeton « bonus » de la vérification), sans dépasser la fin
de la cible. « Jetons par pas » = jetons de cible / pas ; c'est le chiffre à comparer au « 1,00 » de LFM2 brut et aux
4 jetons (3,21 acceptés + 1) du 26B avec MTP 3.

  python3 outils/ngram_lfm2.py                    # grille complète, résultats en JSON hors dépôt
  python3 outils/ngram_lfm2.py --limite 300       # essai rapide sur 300 séquences
  python3 -m unittest outils/test_ngram_lfm2.py -v
Bibliothèque standard seulement.
"""
from __future__ import annotations

import argparse
import array
import json
import os
import sys
import time

CORPUS = os.path.expanduser("~/.cache/agent-sous-charge/corpus-lfm2/21-11/corpus.jsonl")
SORTIE = os.path.expanduser("~/.cache/agent-sous-charge/analyses/ngram-lfm2-22-11.json")
PREFIXE = 7000                       # préfixe commun à toutes les séquences (construction.json, `prefixe_commun`)
APPEL = 10                           # jeton <|tool_call_start|> du tokenizer LFM2 épinglé (révision 7ed1404)


class IndexNgram:
    """n-grammes de `n_min` à `n_max` jetons -> position du jeton qui suit (première ou dernière occurrence)."""

    def __init__(self, n_min: int, n_max: int, recent: bool = False):
        self.n_min, self.n_max, self.recent = n_min, n_max, recent
        self.d = {n: {} for n in range(n_min, n_max + 1)}

    def copie(self) -> "IndexNgram":
        c = IndexNgram.__new__(IndexNgram)
        c.n_min, c.n_max, c.recent = self.n_min, self.n_max, self.recent
        c.d = {n: dict(t) for n, t in self.d.items()}
        return c

    def ajouter(self, seq, j: int, bas: int = 0) -> None:
        """Le jeton seq[j] vient d'être ajouté : les n-grammes qui finissent en j - 1 ont désormais un suivant (j).
        `bas` : aucun n-gramme ne commence avant cette position (index global : pas de n-gramme à cheval)."""
        for n in range(self.n_min, self.n_max + 1):
            if j - n < bas:
                break
            cle = tuple(seq[j - n:j])
            if self.recent:
                self.d[n][cle] = j
            else:
                self.d[n].setdefault(cle, j)

    def proposer(self, seq, longueur: int, k: int, borne: int | None = None):
        """Les k jetons qui suivent le plus long n-gramme de fin de seq[:longueur] (vide si aucun)."""
        borne = longueur if borne is None else borne
        for n in range(self.n_max, self.n_min - 1, -1):
            if longueur < n:
                continue
            s = self.d[n].get(tuple(seq[longueur - n:longueur]))
            if s is not None:
                return seq[s:min(s + k, borne)]
        return []


def charger(chemin: str, limite: int | None):
    seqs = []
    with open(chemin) as f:
        for ligne in f:
            d = json.loads(ligne)
            seqs.append((d["scenario"], array.array("i", d["input_ids"]), d["cibles"], d["id"], d["k"]))
            if limite and len(seqs) >= limite:
                break
    return seqs


def nouveau_compte():
    return {"cibles": 0, "jetons": 0, "pas": 0, "acceptes": 0, "proposes": 0, "pas_avec_proposition": 0}


def ajouter_compte(c, jetons, pas, acc, prop, avec):
    c["cibles"] += 1
    c["jetons"] += jetons
    c["pas"] += pas
    c["acceptes"] += acc
    c["proposes"] += prop
    c["pas_avec_proposition"] += avec


def resume(c):
    pas = c["pas"] or 1
    return {**c,
            "jetons_par_pas": round(c["jetons"] / pas, 4),
            "acceptes_par_pas": round(c["acceptes"] / pas, 4),
            "verifies_par_pas": round(1 + c["proposes"] / pas, 4),
            "taux_acceptation": round(c["acceptes"] / c["proposes"], 4) if c["proposes"] else None,
            "part_pas_avec_proposition": round(c["pas_avec_proposition"] / pas, 4)}


def simuler(seqs, k: int, n_min: int, n_max: int, mode: str):
    """Rejoue chaque cible pas à pas avec le proposeur `mode` ; renvoie les comptes par scénario et par type."""
    recent = mode == "recent"
    base, prefixe = None, None
    glob, gseq = (IndexNgram(n_min, n_max) if mode == "vllm+global" else None), array.array("i")
    comptes = {}

    def compte(cle):
        return comptes.setdefault(cle, nouveau_compte())

    for scenario, ids, cibles, *_ in seqs:
        # Index du préfixe commun, construit une fois puis copié (même résultat que de le reconstruire).
        if base is None:
            prefixe = ids[:PREFIXE]
            base = IndexNgram(n_min, n_max, recent)
            for j in range(1, PREFIXE):
                base.ajouter(prefixe, j)
        if ids[:PREFIXE] == prefixe:
            idx, j0 = base.copie(), PREFIXE
        else:
            idx, j0 = IndexNgram(n_min, n_max, recent), 1
        pos = j0                                  # jetons déjà indexés : ids[:pos]
        for a, b in cibles:
            assert a >= pos, (scenario, a, pos)   # jamais de jeton futur dans l'index
            while pos < a:                        # contexte de l'appel (résultats d'outils, client, en-tête)
                idx.ajouter(ids, pos)
                pos += 1
            t, pas, acc_tot, prop_tot, avec = a, 0, 0, 0, 0
            while t < b:
                d = idx.proposer(ids, t, k)
                if not d and glob is not None:
                    d = _proposer_global(glob, ids, t, k, gseq)
                acc = 0
                while acc < len(d) and t + acc < b and d[acc] == ids[t + acc]:
                    acc += 1
                emis = min(acc + 1, b - t)
                for j in range(t, t + emis):      # les jetons émis entrent dans le contexte
                    idx.ajouter(ids, j)
                t += emis
                pos = t
                pas += 1
                acc_tot += min(acc, emis)
                prop_tot += len(d)
                avec += 1 if d else 0
            if glob is not None:                  # la cible entre dans l'index global une fois finie
                debut = len(gseq)
                gseq.extend(ids[a:b])
                for j in range(debut + 1, len(gseq)):
                    glob.ajouter(gseq, j, bas=debut)
            type_ = "appel" if APPEL in ids[a:b] else "texte"
            for cle in ("total", scenario, type_):
                ajouter_compte(compte(cle), b - a, pas, acc_tot, prop_tot, avec)
    return {cle: resume(c) for cle, c in sorted(comptes.items())}


def _proposer_global(glob: IndexNgram, ids, t: int, k: int, gseq):
    """Le n-gramme de fin du contexte local, cherché dans l'index global ; jetons suivants pris dans `gseq`."""
    for n in range(glob.n_max, glob.n_min - 1, -1):
        if t < n:
            continue
        s = glob.d[n].get(tuple(ids[t - n:t]))
        if s is not None:
            return gseq[s:s + k]
    return []


def simuler_suffixes(seqs, k_max: int):
    """Le proposeur par suffixes de la piste b1 (`outils/speculation_hybride.py`, index local et global, compte des
    suivants, seuil 50 %, contextes de 3 à 12 jetons), rejoué tel quel sur les jetons LFM2. Plus proche de la méthode
    `suffix` de vLLM (SuffixDecoding) que `vllm+global`, sans en être une copie. Le prompt passé est la fin du prompt
    après le préfixe commun, avec les 12 jetons qui la précèdent (même index local que le prompt entier)."""
    import speculation_hybride as sh
    appels = []
    for scenario, ids, cibles, conv, kseq in seqs:
        for i, (a, b) in enumerate(cibles):
            appels.append({"conv": conv, "appel": (kseq, i), "prompt_token_ids": ids[PREFIXE - 12:a],
                           "token_ids": ids[a:b]})
    ancien = sh.PREFIXE
    sh.PREFIXE = 12
    try:
        return sh.simuler(appels, "suffixes", k_max=k_max)
    finally:
        sh.PREFIXE = ancien


GRILLE_K = (3, 5, 8)
GRILLE_N = ((5, 5), (3, 5), (2, 4))     # (5, 5) : défaut de vLLM 0.32 sans réglage (config/speculative.py l. 1197-1200)
MODES = ("vllm", "recent", "vllm+global")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--corpus", default=CORPUS)
    p.add_argument("--sortie", default=SORTIE)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--k", type=int, nargs="*", default=list(GRILLE_K))
    p.add_argument("--modes", nargs="*", default=list(MODES))
    p.add_argument("--suffixes", type=int, nargs="*", default=[3, 5, 8, 16],
                   help="k_max du proposeur par suffixes de la piste b1 (vide : sauté)")
    a = p.parse_args(argv)
    t0 = time.time()
    seqs = charger(a.corpus, a.limite)
    print(f"{len(seqs)} séquences chargées en {time.time() - t0:.0f} s", file=sys.stderr)
    resultats = []
    for mode in a.modes:
        for n_min, n_max in GRILLE_N:
            for k in a.k:
                t1 = time.time()
                r = simuler(seqs, k, n_min, n_max, mode)
                resultats.append({"mode": mode, "k": k, "n_min": n_min, "n_max": n_max, "resultats": r})
                tot = r["total"]
                print(f"{mode:12s} n=[{n_min},{n_max}] k={k}  jetons/pas {tot['jetons_par_pas']:.3f}  "
                      f"acceptés/pas {tot['acceptes_par_pas']:.3f}  vérifiés/pas {tot['verifies_par_pas']:.2f}  "
                      f"acceptation {tot['taux_acceptation']}  appel {r.get('appel', {}).get('jetons_par_pas')}  "
                      f"texte {r.get('texte', {}).get('jetons_par_pas')}  ({time.time() - t1:.0f} s)",
                      file=sys.stderr, flush=True)
    for k_max in a.suffixes:
        t1 = time.time()
        r = simuler_suffixes(seqs, k_max)
        resultats.append({"mode": "suffixes-b1", "k": k_max, "resultats": {"total": r}})
        print(f"suffixes-b1  k_max={k_max}  jetons/pas {r['tokens_par_pas']:.3f}  brouillon moyen {r['brouillon_moyen']}"
              f"  cpu {r.get('cpu_us_par_proposition')} µs  ({time.time() - t1:.0f} s)", file=sys.stderr, flush=True)
    os.makedirs(os.path.dirname(a.sortie), exist_ok=True)
    with open(a.sortie, "w") as f:
        json.dump({"corpus": a.corpus, "sequences": len(seqs), "prefixe": PREFIXE, "resultats": resultats}, f,
                  ensure_ascii=False, indent=1)
    print(f"écrit : {a.sortie}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
