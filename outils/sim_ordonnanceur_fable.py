"""Simulateur à événements discrets de l'ordonnanceur de vLLM pour notre trafic (Fable, 10/11/2026, Mac, 0 $).

But : calculer un tour p95 et un premier token p99, ce que le modèle de capacité (régime moyen, loi de Little)
ne sait pas faire. Les conversations rejouées sont celles du journal brut d'un palier (structure exacte : tours,
appels, tokens préremplis, tokens générés, délais d'outil, écarts entre tours). Seules la loi des arrivées
(Poisson) et la politique de service sont simulées.

Service simulé (vLLM 0.32.0, préremplissage par morceaux, décodage spéculatif) :
  - pas de calcul : t = a + b * n_decode + c * tokens_prefill ;
  - admission FCFS (ou à échéance), plafond --max-num-seqs, budget de tokens par pas ;
  - cache de la carte : chaque conversation garde ses blocs propres (fenêtre glissante de Gemma 4 : 819 Ko par
    token pour les 1 024 derniers, 82 Ko par token pour les couches pleines), évincés LRU quand la place manque ;
    une conversation évincée recharge ses blocs depuis l'hôte par un lien partagé (FIFO) avant d'entrer dans la
    file ; les blocs d'une requête en cours ne sont jamais évincés ;
  - tokens produits par pas : chaîne d'acceptation du MTP mesurée (90,4 / 79,6 / 71,3 % par position) ;
  - coût fixe hors carte avant le premier token, délai d'outil mesuré, 40 ms entre deux appels d'un tour.

Usage : python3 outils/sim_ordonnanceur_fable.py JOURNAL.jsonl --debits 177,197 [--a 0.012 --c 0.00009 ...]
"""
import argparse
import heapq
import json
import random
import statistics as st
from collections import defaultdict

GIO = 2**30
OCTETS_FENETRE_BF16 = 50 * 2 * 16 * 256 * 2     # 819 200 o par token, couches glissantes (1 024 derniers tokens)
OCTETS_PLEIN_BF16 = 10 * 2 * 4 * 512 * 2        # 81 920 o par token, couches pleines
PREFIXE = 5568
CACHE_GIO = 37.32                               # « Available KV cache memory » (vllm.log de la finale)
CHAINE = (0.9035, 0.7963, 0.7131)               # acceptation par position, m3-sansdrop/spec.json


def couts_fixes(journal, gpu_s=0.09, plancher=0.08):
    """Distribution empirique du coût hors carte d'un appel : premier token mesuré à un palier peu chargé (154/min,
    file moyenne 1,06), moins la part de la carte (un pas et le préremplissage, ~90 ms)."""
    xs = []
    with open(journal) as f:
        for ligne in f:
            if '"appel"' not in ligne:
                continue
            d = json.loads(ligne)
            if d.get("type") == "appel" and d.get("premier") and d.get("statut") == "ok":
                xs.append(max(plancher, d["premier"] - d["envoi"] - gpu_s))
    return xs


def charger(journal):
    """Conversations du journal : liste de tours ; tour = (ecart_avant_s, [appels]) ; appel = (pre, gen, outil_s)."""
    tours, appels, outils = {}, defaultdict(list), defaultdict(list)
    with open(journal) as f:
        for ligne in f:
            d = json.loads(ligne)
            t = d.get("type")
            if t == "tour" and d.get("resultat") == "ok":
                tours[(d["conv"], d["tour"])] = d
            elif t == "appel" and d.get("statut") == "ok" and d.get("premier"):
                appels[(d["conv"], d["tour"])].append(d)
            elif t == "outil":
                outils[(d["conv"], d["tour"])].append(d)
    convs = defaultdict(list)
    for (conv, n), t in tours.items():
        convs[conv].append((n, t))
    sortie = []
    for conv, lst in convs.items():
        lst.sort()
        fin_prec, res = None, []
        for n, t in lst:
            A = sorted(appels[(conv, n)], key=lambda a: a["rang"])
            if not A:
                continue
            O = sorted(outils[(conv, n)], key=lambda o: o["debut"])
            ecart = (t["prevu"] - fin_prec) if fin_prec is not None else 0.0
            ap = []
            for i, a in enumerate(A):
                outil = (O[i]["fin"] - O[i]["debut"]) if i < len(O) and i < len(A) - 1 else 0.0
                ap.append((max(0, a["tokens_entree"] - a["tokens_cache"]), max(1, a["generes"]), outil))
            res.append((max(0.0, ecart), ap))
            fin_prec = t["fin"]
        if res:
            sortie.append(res)
    return sortie


class Sim:
    def __init__(self, convs, debit_min, duree_s, a, b, c, fixe_avant, fixe_apres, max_seqs, budget, edf,
                 tau_chaine, lien_go_s, graine, pool_octets, octets_fenetre, octets_plein, fenetre=1024,
                 spec_tokens=3, tau_fixe=None, entre_appels=0.04, recalcul=False):
        self.recalcul = recalcul
        self.convs, self.lam = convs, debit_min / 60.0
        self.duree = duree_s
        self.a, self.b, self.c = a, b, c
        self.fixe_avant, self.fixe_apres, self.entre_appels = fixe_avant, fixe_apres, entre_appels
        self.max_seqs, self.budget = max_seqs, budget
        self.edf, self.chaine, self.tau_fixe = edf, tau_chaine, tau_fixe
        self.spec = spec_tokens
        self.lien = lien_go_s * 1e9
        self.o_fen, self.o_plein, self.fenetre = octets_fenetre, octets_plein, fenetre
        self.rng = random.Random(graine)
        self.ev, self.n_ev, self.n_file = [], 0, 0
        self.attente = []      # (clé, ordre, requête)
        self.running = {}
        self.t = 0.0
        self.lien_libre = 0.0
        self.pool_libre = pool_octets
        self.caches = {}       # id(conversation) -> [octets, dernier usage, en cours]
        self.tours, self.ttft = [], []
        self.pas, self.lots, self.files = [], [], []
        self.recharges, self.octets_recharges, self.differes = 0, 0.0, 0

    # --- outils
    def pousser(self, t, typ, d):
        self.n_ev += 1
        heapq.heappush(self.ev, (t, self.n_ev, typ, d))

    def tokens_pas(self):
        if self.tau_fixe is not None:
            k, r = divmod(self.tau_fixe, 1)
            return int(k) + (1 if self.rng.random() < r else 0)
        u = self.rng.random()
        return 1 + sum(1 for p in self.chaine[: self.spec] if u < p)

    def octets_conv(self, propres):
        return min(propres, self.fenetre) * self.o_fen + propres * self.o_plein

    def reserver(self, octets):
        if octets <= 0:
            self.pool_libre -= octets
            return
        while self.pool_libre < octets:
            candidats = [(v[1], k) for k, v in self.caches.items() if not v[2]]
            if not candidats:
                self.differes += 1
                break   # rien à évincer : la vraie carte différerait la requête ; on compte le déficit
            _, k = min(candidats)
            self.pool_libre += self.caches.pop(k)[0]
        self.pool_libre -= octets

    def lancer(self):
        t = 0.0
        while t < self.duree:
            t += self.rng.expovariate(self.lam)
            self.pousser(t, "tour", dict(conv=self.rng.choice(self.convs), i=0, propres=0))
        self.pousser(0.0, "pas", None)
        fin = self.duree + 600
        while self.ev:
            t, _, typ, d = heapq.heappop(self.ev)
            if t > fin:
                break
            self.t = t
            getattr(self, "ev_" + typ)(d)

    # --- événements
    def ev_tour(self, d):
        d["prevu"], d["rang"] = self.t, 0
        self.ev_appel(d)

    def ev_appel(self, d):
        _, appels = d["conv"][d["i"]]
        pre, gen, outil = appels[d["rang"]]
        fixe = self.rng.choice(self.fixe_avant) if isinstance(self.fixe_avant, list) else self.fixe_avant
        arrivee = self.t + fixe                      # gabarit, tokens, HTTP, Python : avant la file
        besoin = self.octets_conv(d["propres"] + pre + gen)
        c = self.caches.get(id(d))
        if c is None:                                # blocs évincés (ou première fois) : place, puis rechargement
            recharge = self.octets_conv(d["propres"]) if d["propres"] > 0 else 0.0
            self.reserver(besoin)
            self.caches[id(d)] = [besoin, self.t, True]
            if recharge > 0:
                self.recharges += 1
                self.octets_recharges += recharge
                if self.recalcul:        # pas d'hôte : on recalcule la partie propre sur la carte
                    pre += d["propres"]
                else:
                    debut = max(arrivee, self.lien_libre)
                    self.lien_libre = debut + recharge / self.lien
                    arrivee = self.lien_libre
        else:
            self.reserver(besoin - c[0])
            c[0], c[1], c[2] = besoin, self.t, True
        d["propres"] += pre + gen
        req = dict(pre=pre, gen=gen, restant=gen, outil=outil, envoi=self.t, arrivee=arrivee, d=d,
                   prefill_fait=False, echeance=d["prevu"] + 10.0)
        self.pousser(arrivee, "arrivee", req)

    def ev_arrivee(self, req):
        self.n_file += 1
        heapq.heappush(self.attente, (req["echeance"] if self.edf else req["arrivee"], self.n_file, req))

    def ev_fin_appel(self, req):
        d = req["d"]
        c = self.caches.get(id(d))
        if c is not None:
            c[1], c[2] = self.t, False
        _, appels = d["conv"][d["i"]]
        if d["rang"] + 1 < len(appels):
            d["rang"] += 1
            self.pousser(self.t + req["outil"] + self.entre_appels, "appel", d)
        else:
            self.tours.append(dict(duree=self.t - d["prevu"], appels=len(appels), prevu=d["prevu"]))
            if d["i"] + 1 < len(d["conv"]):
                ecart, _ = d["conv"][d["i"] + 1]
                d["i"] += 1
                self.pousser(self.t + ecart, "tour", d)

    def ev_pas(self, _):
        budget = self.budget - (self.spec + 1) * len(self.running)
        admis = []
        while self.attente and len(self.running) < self.max_seqs:
            _, _, req = self.attente[0]
            if req["pre"] + 1 > budget:
                break
            heapq.heappop(self.attente)
            budget -= req["pre"] + 1
            admis.append(req)
            self.running[id(req)] = req
        if not self.running:
            self.pousser(self.t + 0.001, "pas", None)
            return
        n_dec = sum(1 for r in self.running.values() if r["prefill_fait"])
        P = sum(r["pre"] for r in admis)
        dt = self.a + self.b * n_dec + self.c * P
        self.pas.append(dt)
        self.lots.append(len(self.running))
        self.files.append(len(self.attente))
        fin = self.t + dt
        for r in list(self.running.values()):
            if not r["prefill_fait"]:
                r["prefill_fait"], r["premier"] = True, fin
                self.ttft.append(fin - r["envoi"])
                r["restant"] -= 1
            else:
                r["restant"] -= self.tokens_pas()
            if r["restant"] <= 0:
                del self.running[id(r)]
                self.pousser(fin + self.fixe_apres, "fin_appel", r)
        self.pousser(fin, "pas", None)

    def resultat(self, fenetre):
        f0, f1 = fenetre
        T = sorted(t["duree"] for t in self.tours if f0 <= t["prevu"] <= f1)
        A = sorted(self.ttft)
        q = lambda xs, p: xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else float("nan")
        return dict(tours=len(T), tour_p50=q(T, .5), tour_p95=q(T, .95), ttft_p50=q(A, .5), ttft_p99=q(A, .99),
                    pas_ms=1000 * st.mean(self.pas) if self.pas else 0, lot=st.mean(self.lots) if self.lots else 0,
                    file=st.mean(self.files) if self.files else 0, recharges=self.recharges, appels=len(A),
                    go_recharges=self.octets_recharges / 1e9, differes=self.differes)


DEFAUTS = dict(a=0.012, b=0.0008, c=0.00009, fixe_avant=0.10, fixe_apres=0.03, max_seqs=64, budget=4096, edf=False,
               tau_chaine=CHAINE, lien_go_s=10.0, pool_octets=CACHE_GIO * GIO - PREFIXE * OCTETS_PLEIN_BF16,
               octets_fenetre=OCTETS_FENETRE_BF16, octets_plein=OCTETS_PLEIN_BF16)


def simuler(convs, debit_min, duree_s=600, chauffe_s=360, graine=1, **kw):
    p = dict(DEFAUTS, graine=graine)
    p.update(kw)
    s = Sim(convs, debit_min, chauffe_s + duree_s, **p)
    s.lancer()
    return s.resultat((chauffe_s, chauffe_s + duree_s))


def limite(convs, debits, **kw):
    """Plus petit débit de franchissement (tour p95 à 10 s, premier token p99 à 2 s) par interpolation linéaire
    entre le dernier débit qui tient et le premier qui casse, comme la règle du § 6 du protocole."""
    prev = None
    for dm in debits:
        r = simuler(convs, dm, **kw)
        ok = r["tour_p95"] <= 10.0 and r["ttft_p99"] <= 2.0
        if not ok and prev is not None:
            d0, r0 = prev
            x = []
            for cle, seuil in (("tour_p95", 10.0), ("ttft_p99", 2.0)):
                if r[cle] > seuil:
                    x.append(d0 + (dm - d0) * (seuil - r0[cle]) / (r[cle] - r0[cle]))
            return min(x) * 60, (d0, dm)
        if not ok:
            return float("nan"), (None, dm)
        prev = (dm, r)
    return prev[0] * 60, (prev[0], None)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("journal")
    ap.add_argument("--debits", default="177,197")
    ap.add_argument("--a", type=float, default=DEFAUTS["a"])
    ap.add_argument("--b", type=float, default=DEFAUTS["b"])
    ap.add_argument("--c", type=float, default=DEFAUTS["c"])
    ap.add_argument("--fixe", type=float, default=DEFAUTS["fixe_avant"])
    ap.add_argument("--fixe-journal", default=None, help="journal d'un palier peu chargé : coûts fixes empiriques")
    ap.add_argument("--fixe-echelle", type=float, default=1.0, help="multiplie les coûts fixes empiriques")
    ap.add_argument("--lien", type=float, default=DEFAUTS["lien_go_s"])
    ap.add_argument("--kv", type=float, default=1.0, help="octets du cache relatifs au BF16 (0,5 : FP8)")
    ap.add_argument("--max-seqs", type=int, default=64)
    ap.add_argument("--edf", action="store_true")
    ap.add_argument("--tau", type=float, default=None)
    ap.add_argument("--graine", type=int, default=1)
    args = ap.parse_args()
    convs = charger(args.journal)
    fixe = args.fixe
    if args.fixe_journal:
        fixe = [x * args.fixe_echelle for x in couts_fixes(args.fixe_journal)]
        q = sorted(fixe)
        print(f"coûts fixes empiriques : {len(q)} appels, p50 {q[len(q) // 2]:.3f} p99 {q[int(.99 * len(q))]:.3f}")
    print(f"{len(convs)} conversations chargées")
    for dm in (float(x) for x in args.debits.split(",")):
        r = simuler(convs, dm, a=args.a, b=args.b, c=args.c, fixe_avant=fixe, lien_go_s=args.lien, edf=args.edf,
                    tau_fixe=args.tau, graine=args.graine, max_seqs=args.max_seqs,
                    octets_fenetre=args.kv * OCTETS_FENETRE_BF16, octets_plein=args.kv * OCTETS_PLEIN_BF16)
        print(f"{dm:6.0f}/min  tours {r['tours']:5d}  tour p50 {r['tour_p50']:5.2f} p95 {r['tour_p95']:6.2f}  "
              f"ttft p50 {r['ttft_p50']:5.2f} p99 {r['ttft_p99']:5.2f}  pas {r['pas_ms']:5.1f} ms  lot {r['lot']:5.1f}  "
              f"file {r['file']:5.1f}  recharges {r['recharges'] / max(1, r['appels']):.2f}/appel "
              f"{r['go_recharges'] / max(1, r['appels']):.2f} Go/appel  différés {r['differes']}")
