"""Le banc des pas : la fidélité basse de la recherche conjointe (E3 v25, banc/plan-optimisation.md, § 3.2).

En 10 minutes de carte par combinaison (service compris), il mesure :
  - le pas de décodage en fonction du lot (de 1 à 96 séquences, contexte d'environ 6 300 tokens, longueur de sortie
    imposée), et les tokens produits par pas avec la spéculation ;
  - le débit du préremplissage, à contexte réel (des morceaux de 128 à 4 096 tokens neufs derrière un préfixe en cache).
Puis il cale le modèle de capacité sur ces mesures (`caler`) et en tire une limite prédite pour la combinaison
(`modele_capacite.debit_v15`), à toutes les valeurs des leviers de l'ordonnanceur à la fois.

Les prompts sont ceux de l'enregistrement (`rejeu/conversations.jsonl`). Chaque séquence du banc reçoit 5 chiffres
propres juste après le préfixe commun, comme un client du rejeu (§ 1.2) : le préfixe partagé reste celui des vrais
clients, et deux séquences ne partagent rien d'autre.

Utilisation :
  sur la machine (venv de vLLM, service HTTP arrêté) :
    python outils/banc_des_pas.py mesurer --conversations rejeu/conversations.jsonl --config config.json --sortie pas.json
  partout (bibliothèque standard) :
    python outils/banc_des_pas.py caler --entree pas.json [--f1]
    python outils/banc_des_pas.py a-sec          # moteur simulé : vérifie la mesure et le calage
`config.json` : les arguments de `vllm.LLM` de la combinaison (mêmes clés que `outils/rejeu_force.py`).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
import time

ICI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))

LOTS = (1, 2, 4, 8, 16, 24, 32, 48, 64, 96)
NEUFS = (128, 256, 512, 1024, 2048, 4096)
SORTIE = 128                 # tokens générés par séquence au banc du décodage
PREFIXE_COMMUN = 5_578       # tokens communs à tous les premiers appels de l'enregistrement (v23)
CHIFFRES = None              # identifiants des tokens « 0 » à « 9 », lus dans l'enregistrement (voir `chiffres`)
REPETITIONS = 3


# ------------------------------------------------------------------ prompts
def lire_prompts(chemin, n=96, longueur_min=6_000):
    """Les prompts les plus longs de l'enregistrement, au moins `longueur_min` tokens (contexte réel du décodage)."""
    appels = [json.loads(x) for x in open(chemin) if x.strip()]
    appels = [a for a in appels if a.get("type") == "appel" and len(a["prompt_token_ids"]) >= longueur_min]
    appels.sort(key=lambda a: (a["conv"], a["appel"]))
    vus, res = set(), []
    for a in appels:                      # un appel par conversation, pour varier les contenus
        if a["conv"] in vus:
            continue
        vus.add(a["conv"]); res.append(list(a["prompt_token_ids"]))
        if len(res) == n:
            break
    if not res:
        raise SystemExit(f"aucun prompt de {longueur_min} tokens ou plus dans {chemin}")
    while len(res) < n:
        res.append(list(res[len(res) % len(res)]))
    return res


def saler(prompt, numero, chiffres, position=PREFIXE_COMMUN):
    """Insère 5 chiffres propres à `numero` à `position` : unique au-delà du préfixe commun."""
    sel = [chiffres[int(c)] for c in f"{numero % 100_000:05d}"]
    return prompt[:position] + sel + prompt[position:]


def remplacer_queue(prompt, numero, chiffres, n_neufs):
    """Le même prompt, dont les `n_neufs` derniers tokens deviennent neufs : 5 chiffres propres à `numero` placés
    juste avant eux (tout ce qui précède reste servi par le cache)."""
    p = len(prompt) - n_neufs
    sel = [chiffres[int(c)] for c in f"{numero % 100_000:05d}"]
    return prompt[:p] + sel + prompt[p:]


# ------------------------------------------------------------------ mesure
class MoteurVllm:
    """Adaptateur minimal autour de `vllm.LLM` (sur la machine seulement)."""

    def __init__(self, config):
        from vllm import LLM, SamplingParams  # noqa: import local, absent du Mac
        self.SamplingParams = SamplingParams
        self.llm = LLM(**config)

    def generer(self, prompts, n_sortie):
        sp = self.SamplingParams(temperature=0.0, max_tokens=n_sortie, min_tokens=n_sortie, ignore_eos=True)
        t = time.perf_counter()
        self.llm.generate([{"prompt_token_ids": p} for p in prompts], sp, use_tqdm=False)
        return time.perf_counter() - t

    def compteurs_spec(self):
        """(tokens acceptés, brouillons) cumulés, ou None sans décodage spéculatif."""
        try:
            m = {x.name: x for x in self.llm.get_metrics()}
        except Exception:  # noqa: BLE001
            return None
        acc, dr = m.get("vllm:spec_decode_num_accepted_tokens"), m.get("vllm:spec_decode_num_drafts")
        if acc is None or dr is None:
            return None
        return float(getattr(acc, "value", 0.0)), float(getattr(dr, "value", 0.0))


def chiffres(appels_chemin=None, vocab=None):
    """Les identifiants des tokens « 0 » à « 9 » de Gemma 4 : lus dans le vocabulaire, ou ceux de l'enregistrement."""
    if vocab is not None:
        return [vocab[str(i)] for i in range(10)]
    if CHIFFRES is not None:
        return list(CHIFFRES)
    raise SystemExit("identifiants des chiffres inconnus : passer --vocab tokenizer.json")


def tau_entre(avant, apres):
    if avant is None or apres is None:
        return 1.0
    acc, dr = apres[0] - avant[0], apres[1] - avant[1]
    return 1.0 + acc / dr if dr > 0 else 1.0


def mesurer(moteur, prompts, ch, lots=LOTS, neufs=NEUFS, sortie=SORTIE, reps=REPETITIONS):
    res = {"decodage": [], "preremplissage": [], "sortie": sortie}
    # 1. tout le monde en cache : la base des prompts et leurs versions salées
    moteur.generer(prompts, 1)
    sales = [saler(p, i, ch) for i, p in enumerate(prompts)]
    moteur.generer(sales, 1)
    # 2. le pas de décodage
    for b in lots:
        b = min(b, len(sales))
        t1 = statistics.median(moteur.generer(sales[:b], 1) for _ in range(reps))
        ts, taus = [], []
        for _ in range(reps):
            avant = moteur.compteurs_spec()
            ts.append(moteur.generer(sales[:b], sortie))
            taus.append(tau_entre(avant, moteur.compteurs_spec()))
        t, tau = statistics.median(ts), statistics.median(taus)
        pas = (t - t1) / max(1.0, (sortie - 1) / tau)
        res["decodage"].append({"lot": b, "pas_s": pas, "tau": tau, "t_s": t, "t1_s": t1})
    # 3. le préremplissage : des morceaux de n tokens neufs derrière un préfixe en cache
    numero = 10_000
    for n in neufs:
        b = max(1, 4096 // n)
        ts = []
        for _ in range(reps):
            lot = [remplacer_queue(prompts[i % len(prompts)], numero + i, ch, n) for i in range(b)]
            numero += b
            ts.append(moteur.generer(lot, 1))
        ctx = statistics.mean(len(prompts[i % len(prompts)]) + 5 for i in range(b))
        res["preremplissage"].append({"neufs": n, "lot": b, "t_s": statistics.median(ts), "contexte": ctx})
    return res


# ------------------------------------------------------------------ calage
def moindres_carres(xs, ys):
    n = len(xs); mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return my - b * mx, b


def caler(mesures, lot_max_cale=64):
    """(ordonnée, pente) du pas, tau moyen, et k_pre (temps mesuré / temps idéal du modèle)."""
    import modele_capacite as mc
    d = [x for x in mesures["decodage"] if x["lot"] <= lot_max_cale]
    a, b = moindres_carres([x["lot"] for x in d], [x["pas_s"] for x in d])
    tau = statistics.mean(x["tau"] for x in d)
    g = mc.ARCHIS["gemma"]
    ks = []
    for x in mesures["preremplissage"]:
        fin = int(x["contexte"]); debut = fin - x["neufs"]
        ideal = x["lot"] * mc.secondes_prefill(g, "H100", debut, fin, 1.0)
        ks.append(x["t_s"] / ideal)
    # le banc service dans des lots proches de --max-num-batched-tokens : on retient les gros morceaux
    k_pre = statistics.median(ks[-3:]) if len(ks) >= 3 else statistics.median(ks)
    return {"pas": (a, b), "tau": tau, "k_pre": k_pre, "k_pre_par_morceau": ks}


def predire(cal, f1=False, allege=False, plafond=64):
    import modele_capacite as mc
    return mc.debit_v15(allege=allege, f1=f1, plafond=plafond, tau=cal["tau"], pas=cal["pas"], k_pre=cal["k_pre"]).clients_h


# ------------------------------------------------------------------ moteur simulé, pour le Mac
class MoteurSimule:
    """Une carte jouet : pas = a + b × lot, tau tokens par pas, préremplissage à k_pre fois l'idéal du modèle."""

    def __init__(self, a=0.015, b=0.0008, tau=3.41, k_pre=2.55, frais_s=0.004):
        import modele_capacite as mc
        self.a, self.b, self.tau, self.k_pre, self.frais = a, b, tau, k_pre, frais_s
        self.mc, self.cache = mc, set()
        self.acc = self.dr = 0.0

    def _prefill(self, prompts):
        t = 0.0
        for p in prompts:
            k = 0
            while k + 32 <= len(p) and tuple(p[:k + 32]) in self.cache:
                k += 32
            t += self.mc.secondes_prefill(self.mc.ARCHIS["gemma"], "H100", k, len(p), self.k_pre)
            for j in range(32, len(p) + 1, 32):
                self.cache.add(tuple(p[:j]))
        return t

    def generer(self, prompts, n_sortie):
        t = self.frais + self._prefill(prompts)
        if n_sortie > 1:
            pas = (n_sortie - 1) / self.tau
            t += pas * (self.a + self.b * len(prompts))
            self.acc += pas * len(prompts) * (self.tau - 1); self.dr += pas * len(prompts)
        return t

    def compteurs_spec(self):
        return self.acc, self.dr


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("mesurer"); m.add_argument("--conversations", required=True); m.add_argument("--config", required=True)
    m.add_argument("--vocab", help="tokenizer.json de Gemma 4 (pour les chiffres du sel)"); m.add_argument("--sortie", required=True)
    m.add_argument("--court", action="store_true", help="lots 1, 32, 64, une répétition, pour le banc de santé")
    c = sp.add_parser("caler"); c.add_argument("--entree", required=True); c.add_argument("--f1", action="store_true")
    c.add_argument("--allege", action="store_true"); c.add_argument("--plafond", type=int, default=64)
    sp.add_parser("a-sec")
    a = ap.parse_args(argv)
    if a.cmd == "mesurer":
        vocab = None
        if a.vocab:
            tok = json.load(open(a.vocab)); v = tok["model"]["vocab"]
            vocab = v if isinstance(v, dict) else {p[0]: i for i, p in enumerate(v)}
        res = mesurer(MoteurVllm(json.load(open(a.config))), lire_prompts(a.conversations), chiffres(vocab=vocab),
                      **({"lots": (1, 32, 64), "neufs": (128, 1024), "reps": 1} if a.court else {}))
        res["config"] = json.load(open(a.config))
        json.dump(res, open(a.sortie, "w"), indent=1)
        print(json.dumps(caler(res), indent=1))
        return 0
    if a.cmd == "caler":
        cal = caler(json.load(open(a.entree)))
        print(json.dumps({**cal, "clients_h": predire(cal, a.f1, a.allege, a.plafond)}, indent=1))
        return 0
    # à sec : une carte jouet aux paramètres de la v14 doit être retrouvée
    base = [list(range(1000, 1000 + PREFIXE_COMMUN)) + [7_000 + i] * 700 for i in range(96)]
    res = mesurer(MoteurSimule(), base, list(range(10, 20)), reps=1)
    cal = caler(res)
    print(json.dumps({**cal, "clients_h": predire(cal)}, indent=1))
    ok = abs(cal["pas"][0] - 0.015) < 0.002 and abs(cal["pas"][1] - 0.0008) < 0.0001 and abs(cal["tau"] - 3.41) < 0.05
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
