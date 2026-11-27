"""Faux agent : un serveur compatible OpenAI (`/v1/chat/completions` en flux, `/metrics` comme vLLM), à vitesse
réglable, pour les répétitions à sec sans GPU (protocole v5 §12.6).

Il imite la physique d'un serveur à lots continus, assez pour que la charge y produise ce qu'elle produit sur une
vraie carte : des lots qui grossissent, un pas de décodage qui ralentit avec le lot et le contexte, une file
d'attente quand le lot est plein (`--max-seqs`) ou le cache KV saturé, un cache de préfixe (le règlement est
servi par le cache ; un client unique ne l'est pas), et l'arrêt de la génération quand le client coupe la
connexion. Avec `--orphelines`, il **n'arrête pas** les générations coupées : c'est le défaut que la sonde
des orphelines doit attraper.

Durée d'un pas (en ms, divisée par `--vitesse`) :
  base + par_seq × (requêtes qui décodent) + ctx × (milliers de tokens de contexte du lot) + prefill × (milliers de tokens neufs du pas)
Le comportement de l'« agent » est tiré de la conversation (empreinte des messages) : 0 à 2 outils par tour,
une réponse de 30 à 120 tokens ; `--boucle` fait de temps en temps un tour à 12 outils (plafond de 8 dépassé).

`/v1/completions` en flux avec un prompt en tokens (rejeu sans robots, charge/rejeu.py) : la même file et le même
lot ; le cache de préfixe par blocs de 16 tokens ; `max_tokens` tokens générés (`min_tokens`, `ignore_eos`) ;
`--politique priority` sert la file par `priority` croissante (comme `--scheduling-policy priority` de vLLM) ;
`--journal-requetes` écrit chaque requête reçue en tokens (tests du rejeu).

Usage : python -m charge.faux_agent --port 8100 [--vitesse 1] [--max-seqs 32] [--orphelines]
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import hashlib
import json
import os
import random
import time

MOTS = ("je", "vous", "votre", "carte", "compte", "bien", "noté", "dossier", "virement", "nous", "allons", "vérifier",
        "le", "la", "de", "pour", "est", "bloquée", "nouvelle", "jours", "ouvrés", "merci", "identité", "montant",
        "remboursement", "plafond", "opération", "contestation", "report", "mensualité")
BORNES_TTFT = (0.001, 0.005, 0.01, 0.02, 0.04, 0.06, 0.08, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0, 20.0,
               40.0, 80.0, 160.0, 640.0, 2560.0)  # bornes de vLLM 0.32 (B3 : pas de borne à 2 s)
BLOC = 16
# les autres histogrammes de vLLM (clôture : décomposition du temps d'un appel), mêmes bornes pour simplifier
HISTOS_EN_PLUS = {"file": "vllm:request_queue_time_seconds", "preremplissage": "vllm:request_prefill_time_seconds",
                  "decodage": "vllm:request_decode_time_seconds", "e2e": "vllm:e2e_request_latency_seconds",
                  "inter_token": "vllm:inter_token_latency_seconds"}


def _h(*parts) -> str:
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()


def canon(msg: dict) -> str:
    appels = [(tc["function"]["name"], tc["function"].get("arguments") or "") for tc in (msg.get("tool_calls") or [])]
    return json.dumps([msg.get("role"), msg.get("content") or "", appels], ensure_ascii=False)


def tokens_de(texte: str) -> int:
    return max(1, len(texte) // 4)


class Requete:
    def __init__(self, rid, prompt_tokens, cached, plan, chaine, t):
        self.id = rid
        self.prompt = prompt_tokens
        self.cached = cached
        self.prefill_restant = prompt_tokens - cached
        self.plan = plan            # liste de morceaux à émettre (un par pas)
        self.emis = 0
        self.file: asyncio.Queue = asyncio.Queue()
        self.chaine = chaine        # [(empreinte, tokens cumulés)] des préfixes du prompt
        self.arrivee = t
        self.entree = None          # entrée dans le lot (fin de l'attente en file)
        self.dernier = None
        self.premier = None
        self.coupee = False
        self.finie = False
        self.message_genere = None
        self.externe = None         # X-Request-Id reçu (le routeur le pose avec --traces), comme vLLM


class FausseJonction:
    """(répétitions à sec du plafond épinglé, 21/11) les compteurs du crochet de la jonction (charge/crochets_vllm.py,
    Jonction.instantane), imités sans gestionnaire de cache : AGENT_JONCTION=<L> (compteurs seuls) ou
    AGENT_EPINGLER_PREFIXE=<L> (épinglage), écrits dans $CHARGE_CROCHETS/jonction-<pid>.json comme le vrai. Le préfixe est
    identifié à la 2e requête distincte qui le porte (AGENT_JONCTION_VUS), son empreinte est celle des L premiers jetons
    (crochets_vllm.empreinte_jetons) ; en épinglage, « acquis » aussitôt (511 blocs 64 × 5 + 191) ; le vidage du cache rend
    les références et réarme à l'admission suivante, comme le vrai (état « vide »). Aucune perte de jonction n'est simulée."""

    PAR_GROUPE = {"0": 64, "1": 64, "2": 64, "3": 64, "4": 64, "5": 191}

    def __init__(self, dossier: str, longueur: int, epingler: bool, vus_min: int = 2):
        self.dossier, self.L, self.epingler, self.vus_min = dossier, int(longueur), bool(epingler), max(1, int(vus_min))
        self.etat = "arme" if self.epingler else "compte"
        self.prefixe, self.prefixe_sha, self.candidats, self.acquise_par = None, None, {}, None
        self.c = {"acquisitions": 0, "liberations": 0, "refus_acquisition": 0, "blocs_epingles": 0, "blocs_par_groupe": {},
                  "requetes_prefixe": 0, "hits_jonction": 0, "pertes_jonction": 0, "episodes_perte": 0, "secondes_en_perte": 0,
                  "vidages": 0, "rearmements": 0, "vidages_echoues": 0, "erreurs": 0, "restitutions_sur_exception": 0}
        self._ecrit = 0.0

    @classmethod
    def depuis_env(cls):
        d = os.environ.get("CHARGE_CROCHETS")
        for nom, ep in (("AGENT_EPINGLER_PREFIXE", True), ("AGENT_JONCTION", False)):
            v = os.environ.get(nom)
            if v and d:
                return cls(d, int(v), ep, int(os.environ.get("AGENT_JONCTION_VUS", "2") or 2))
        return None

    def admission(self, ids, rid) -> None:
        if self.etat == "vide":
            self.etat, self.c["rearmements"] = ("arme" if self.epingler else "compte"), self.c["rearmements"] + 1
        if not isinstance(ids, list) or len(ids) <= self.L:
            return
        cle = tuple(ids[:self.L])
        if self.prefixe is None:
            vus = self.candidats.setdefault(cle, set())
            vus.add(rid)
            if len(vus) < self.vus_min:
                return
            from charge.crochets_vllm import empreinte_jetons
            self.prefixe, self.candidats, self.prefixe_sha = cle, {}, empreinte_jetons(list(cle))
        if cle != self.prefixe:
            return
        if self.etat == "arme":
            self.acquise_par = {"requete": rid, "calcules": len(ids), "en_vol": 0, "t": round(time.time(), 3)}
            self.etat = "epingle"
            self.c.update(acquisitions=self.c["acquisitions"] + 1, blocs_epingles=sum(self.PAR_GROUPE.values()),
                          blocs_par_groupe=dict(self.PAR_GROUPE))
            self.ecrire(force=True)
        self.c["requetes_prefixe"] += 1
        self.c["hits_jonction"] += 1
        self.ecrire()

    def vidage(self, externe: bool) -> None:
        if self.c["blocs_epingles"]:
            self.c["liberations"] += 1
        self.c.update(blocs_epingles=0, vidages=self.c["vidages"] + 1)
        self.prefixe, self.candidats, self.prefixe_sha = None, {}, None
        self.etat = "vide" if externe else "panne_vidage"
        if not externe:
            self.c["vidages_echoues"] += 1
        self.ecrire(force=True)

    def ecrire(self, force: bool = False) -> None:
        t = time.monotonic()
        if not force and t - self._ecrit < 1.0:
            return
        self._ecrit = t
        d = {"t": round(time.time(), 3), "pid": os.getpid(), "longueur": self.L, "epingler": self.epingler, "etat": self.etat,
             "prefixe_identifie": self.prefixe is not None, "prefixe_sha": self.prefixe_sha, "raison_panne": None,
             "derniere_erreur": None, "acquise_par": self.acquise_par, **self.c}
        base = os.path.join(self.dossier, f"jonction-{os.getpid()}")
        with open(base + ".json.tmp", "w") as f:
            json.dump(d, f)
        os.replace(base + ".json.tmp", base + ".json")
        with open(base + ".jsonl", "a") as f:
            f.write(json.dumps(d, separators=(",", ":")) + "\n")


class Moteur:
    def __init__(self, a):
        self.a = a
        self.jonction = FausseJonction.depuis_env()
        self.attente: collections.deque[Requete] = collections.deque()
        self.lot: list[Requete] = []
        self.cache: collections.OrderedDict[str, int] = collections.OrderedDict()
        self.reveil = asyncio.Event()
        self.c = collections.Counter()
        self.histo = [0] * (len(BORNES_TTFT) + 1)
        self.somme_ttft = 0.0
        self.h = {k: [[0] * (len(BORNES_TTFT) + 1), 0.0] for k in HISTOS_EN_PLUS}
        # comme vLLM 0.32 avec --enable-logging-iteration-details : une ligne « Iteration(n) » par pas (logger
        # vllm.v1.metrics.loggers, mêmes arguments) ; et la fin de chaque requête passée à OutputProcessor.do_tracing
        # (faux paquet pod/a-sec-h100/faux-paquets) : les crochets de charge/crochets_vllm.py s'y exercent
        self.journal_pas = None
        if getattr(a, "iterations", False):
            import logging
            self.journal_pas = logging.getLogger("vllm.v1.metrics.loggers")
            self.journal_pas.setLevel(logging.INFO)
        try:
            from vllm.v1.engine.output_processor import OutputProcessor
            self.sortie = OutputProcessor()
        except ImportError:
            self.sortie = None

    def observer(self, nom: str, x: float) -> None:
        e = self.h[nom]
        e[0][next((i for i, b in enumerate(BORNES_TTFT) if x <= b), len(BORNES_TTFT))] += 1
        e[1] += x

    # ---------------------------------------------------------------- comportement de l'« agent »
    def plan(self, messages: list[dict], outils: list[dict], max_tokens: int, rng_req: str):
        dernier = messages[-1] if messages else {"role": "user", "content": ""}
        i_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=0)
        cle_tour = _h(canon(messages[i_user]) if messages else "", len(messages[:i_user]))
        r = random.Random(cle_tour)
        n_outils = r.choice((0, 1, 1, 2))
        if self.a.boucle and r.random() < self.a.boucle:
            n_outils = 12
        faits = sum(1 for m in messages[i_user + 1:] if m.get("role") == "tool")
        r2 = random.Random(_h(cle_tour, faits))
        if outils and faits < n_outils and dernier.get("role") in ("user", "tool"):
            o = outils[r2.randrange(len(outils))]["function"]
            args = {}
            for nom, sch in (o.get("parameters", {}).get("properties") or {}).items():
                t = sch.get("type")
                args[nom] = sch["enum"][0] if "enum" in sch else (1 if t == "integer" else 100.0 if t == "number" else "Camille Martin" if "nom" in nom else "01/01/1990" if "date" in nom else "exemple")
            texte_args = json.dumps(args, ensure_ascii=False)
            n = max(2, min(max_tokens, tokens_de(texte_args) + 4))
            parts = [texte_args[k * len(texte_args) // (n - 1):(k + 1) * len(texte_args) // (n - 1)] for k in range(n - 1)]
            idt = "appel_" + _h(rng_req)[:12]
            plan = [{"tool_calls": [{"index": 0, "id": idt, "type": "function", "function": {"name": o["name"], "arguments": ""}}]}]
            plan += [{"tool_calls": [{"index": 0, "function": {"arguments": p}}]} for p in parts]
            genere = {"role": "assistant", "content": None, "tool_calls": [{"id": idt, "type": "function",
                                                                          "function": {"name": o["name"], "arguments": texte_args}}]}
            return plan, genere, "tool_calls"
        n = min(max_tokens, r2.randint(30, 120))
        mots = [(" " if k else "") + r2.choice(MOTS) for k in range(n)]
        return [{"content": m} for m in mots], {"role": "assistant", "content": "".join(mots)}, ("length" if n == max_tokens else "stop")

    def chaine(self, messages, outils, modele):
        h = _h("prefixe", modele, json.dumps(outils, sort_keys=True))
        cumul = tokens_de(json.dumps(outils)) if outils else 0
        sortie = []
        for m in messages:
            h = _h(h, canon(m))
            cumul += tokens_de(m.get("content") or "") + 4 + sum(tokens_de(tc["function"].get("arguments") or "") for tc in (m.get("tool_calls") or []))
            sortie.append((h, cumul))
        return sortie

    def soumettre(self, corps: dict) -> Requete:
        messages, outils = corps.get("messages") or [], corps.get("tools") or []
        chaine = self.chaine(messages, outils, corps.get("model"))
        prompt = chaine[-1][1] if chaine else 1
        cached = 0
        if self.a.cache_prefixe:
            for h, cumul in chaine:
                if h in self.cache:
                    cached = cumul
                    self.cache.move_to_end(h)
        cached = min(prompt - 1, cached // BLOC * BLOC)
        rid = _h(time.monotonic(), id(corps))
        plan, genere, raison = self.plan(messages, outils, int(corps.get("max_tokens") or 512), rid)
        q = Requete(rid, prompt, max(0, cached), plan, chaine, time.monotonic())
        q.message_genere, q.raison = genere, raison
        self.c["requetes"] += 1
        self.c["tokens_entree"] += prompt
        self.c["prefix_requetes"] += prompt
        self.c["prefix_trouves"] += q.cached
        self.attente.append(q)
        self.reveil.set()
        return q

    def chaine_tokens(self, ids: list, modele) -> list:
        """Les préfixes du prompt par blocs entiers de 16 tokens (le cache de préfixe de vLLM)."""
        h, sortie = _h("tokens", modele), []
        for k in range(0, len(ids) - len(ids) % BLOC, BLOC):
            h = _h(h, ",".join(map(str, ids[k:k + BLOC])))
            sortie.append((h, k + BLOC))
        return sortie

    def soumettre_tokens(self, corps: dict) -> Requete:
        ids = list(corps.get("prompt") or [])
        if self.jonction is not None:
            self.jonction.admission(ids, _h(time.monotonic(), id(corps)))
        chaine = self.chaine_tokens(ids, corps.get("model"))
        prompt = max(1, len(ids))
        cached = 0
        if self.a.cache_prefixe:
            for h, cumul in chaine:
                if h not in self.cache:
                    break
                cached = cumul
                self.cache.move_to_end(h)
        cached = min(prompt - 1, cached // BLOC * BLOC)
        n = max(1, int(corps.get("max_tokens") or 16))
        rid = _h(time.monotonic(), id(corps))
        r = random.Random(rid)
        plan = [{"text": (" " if k else "") + r.choice(MOTS)} for k in range(n)]
        q = Requete(rid, prompt, max(0, cached), plan, chaine, time.monotonic())
        q.message_genere, q.raison, q.priorite = None, "length", corps.get("priority") or 0
        self.c["requetes"] += 1
        self.c["tokens_entree"] += prompt
        self.c["prefix_requetes"] += prompt
        self.c["prefix_trouves"] += q.cached
        if self.a.politique == "priority":   # la file par priorité croissante, puis par arrivée
            i = next((i for i, x in enumerate(self.attente) if (getattr(x, "priorite", 0) or 0) > q.priorite), len(self.attente))
            self.attente.insert(i, q)
        else:
            self.attente.append(q)
        self.reveil.set()
        return q

    def couper(self, q: Requete):
        q.coupee = True
        if self.a.orphelines:
            return  # défaut volontaire : la génération continue pour rien
        if q in self.lot:
            self.lot.remove(q)
        elif q in self.attente:
            self.attente.remove(q)
        self.c["coupees"] += 1

    def kv_utilise(self) -> int:
        return sum(q.prompt + q.emis for q in self.lot)

    # ---------------------------------------------------------------- la boucle des pas
    async def boucle(self):
        a = self.a
        while True:
            if not self.lot and not self.attente:
                self.reveil.clear()
                await self.reveil.wait()
            kv = self.kv_utilise()
            while self.attente and len(self.lot) < a.max_seqs and kv + self.attente[0].prompt + len(self.attente[0].plan) <= a.kv_tokens:
                q = self.attente.popleft()
                kv += q.prompt + len(q.plan)
                q.entree = time.monotonic()
                self.observer("file", q.entree - q.arrivee)
                self.lot.append(q)
            if not self.lot:
                await asyncio.sleep(0.005)
                continue
            budget, prefill = a.budget_tokens, 0
            for q in self.lot:
                if q.prefill_restant > 0 and budget > 0:
                    pris = min(q.prefill_restant, budget)
                    q.prefill_restant -= pris
                    budget -= pris
                    prefill += pris
            decode = [q for q in self.lot if q.prefill_restant == 0]
            ctx = sum(q.prompt + q.emis for q in decode)
            pas_ms = (a.base_ms + a.par_seq_ms * len(decode) + a.ctx_ms * ctx / 1000 + a.prefill_ms * prefill / 1000) / a.vitesse
            await asyncio.sleep(pas_ms / 1000)
            self.c["pas"] += 1
            maintenant = time.monotonic()
            if self.journal_pas is not None:
                self.journal_pas.info("%sIteration(%d): %d context requests, %d context tokens, %d generation requests, "
                                      "%d generation tokens, iteration elapsed time: %.2f ms%s, %s KV cache usage: %.1f%%%s",
                                      "", self.c["pas"], len(self.lot) - len(decode), prefill, len(decode), len(decode),
                                      pas_ms, "", "GPU", 100 * kv / max(a.kv_tokens, 1), "")
            for q in decode:
                if q not in self.lot:
                    continue
                morceau = q.plan[q.emis]
                q.emis += 1
                self.c["tokens_generes"] += 1
                if getattr(self.a, "mtp", 0):   # décodage spéculatif simulé : k propositions, une part acceptée
                    self.c["spec_brouillons"] += 1
                    self.c["spec_proposes"] += getattr(self.a, "mtp", 0)
                    for k in range(getattr(self.a, "mtp", 0)):
                        if (self.c["pas"] + k + len(q.plan)) % (k + 2):
                            self.c["spec_acceptes"] += 1
                            self.c[f"spec_pos_{k}"] += 1
                if q.dernier is not None:
                    self.observer("inter_token", maintenant - q.dernier)
                q.dernier = maintenant
                if q.premier is None:
                    q.premier = maintenant
                    self.observer("preremplissage", maintenant - (q.entree or q.arrivee))
                    ttft = maintenant - q.arrivee
                    self.somme_ttft += ttft
                    self.histo[next((i for i, b in enumerate(BORNES_TTFT) if ttft <= b), len(BORNES_TTFT))] += 1
                q.file.put_nowait(morceau)
                if q.emis >= len(q.plan):
                    self.observer("decodage", maintenant - q.premier)
                    self.observer("e2e", maintenant - q.arrivee)
                    q.finie = True
                    self.lot.remove(q)
                    self.c["succes"] += 1
                    if self.sortie is not None:
                        self.sortie.terminer(q.externe or q.id, time.time() - (maintenant - q.arrivee), q.arrivee,
                                             q.entree or q.arrivee, q.premier, maintenant, q.prompt, q.emis)
                    if self.a.cache_prefixe:
                        for h, cumul in q.chaine:
                            self.cache[h] = cumul
                            self.cache.move_to_end(h)
                        h_suite = _h(q.chaine[-1][0], canon(q.message_genere)) if q.chaine and q.message_genere is not None else None
                        if h_suite:
                            self.cache[h_suite] = q.chaine[-1][1] + q.emis
                        while len(self.cache) > a.cache_entrees:
                            self.cache.popitem(last=False)
                    q.file.put_nowait(None)

    def metriques_sglang(self) -> str:
        """(atelier SGLang) les métriques sous les noms de SGLang v0.5.23 (observability/metrics_collector.py), seules."""
        e = 'model_name="faux",tp_rank="0"'
        acc = (1 + self.c["spec_acceptes"] / self.c["spec_brouillons"]) if self.c.get("spec_brouillons") else 0.0
        return "\n".join([
            f"sglang:num_running_reqs{{{e}}} {len(self.lot)}",
            f"sglang:num_queue_reqs{{{e}}} {len(self.attente)}",
            f"sglang:token_usage{{{e}}} {self.kv_utilise() / self.a.kv_tokens:.6f}",
            f"sglang:prompt_tokens_total{{{e}}} {self.c['tokens_entree']}",
            f"sglang:generation_tokens_total{{{e}}} {self.c['tokens_generes']}",
            f"sglang:spec_accept_length{{{e}}} {acc:.4f}",
            f"sglang:spec_accept_rate{{{e}}} {(acc - 1) / max(1, getattr(self.a, 'mtp', 0)):.4f}",
            f"faux:flush_cache_total {self.c['resets']}"]) + "\n"

    def metriques(self) -> str:
        if getattr(self.a, "saveur", "vllm") == "sglang":
            return self.metriques_sglang()
        e = 'engine="0",model_name="faux"'
        lignes = [
            f"vllm:num_requests_running{{{e}}} {len(self.lot)}",
            f"vllm:num_requests_waiting{{{e}}} {len(self.attente)}",
            f"vllm:kv_cache_usage_perc{{{e}}} {self.kv_utilise() / self.a.kv_tokens:.6f}",
            f"vllm:num_preemptions_total{{{e}}} 0",
            f"vllm:prefix_cache_queries_total{{{e}}} {self.c['prefix_requetes']}",
            f"vllm:prefix_cache_hits_total{{{e}}} {self.c['prefix_trouves']}",
            f"vllm:prompt_tokens_total{{{e}}} {self.c['tokens_entree']}",
            f"vllm:generation_tokens_total{{{e}}} {self.c['tokens_generes']}",
            f"vllm:request_success_total{{{e},finished_reason=\"stop\"}} {self.c['succes']}",
            f"faux:requetes_coupees_total {self.c['coupees']}",
            f"faux:reset_prefix_cache_total {self.c['resets']}",
            f"faux:reset_prefix_cache_externe_total {self.c['resets_externes']}",
            f"vllm:simple_kv_offload_load_blocks_total{{{e}}} {self.c['prefix_trouves'] // 16}",
            f'vllm:simple_kv_offload_info{{backend="cpu",capacity_blocks="163840",{e}}} 1.0',
            f"vllm:external_prefix_cache_queries_total{{{e}}} {self.c['prefix_requetes']}",
            f"vllm:external_prefix_cache_hits_total{{{e}}} {self.c['prefix_trouves']}",
        ]
        cumul = 0
        for b, n in zip(BORNES_TTFT, self.histo):
            cumul += n
            lignes.append(f'vllm:time_to_first_token_seconds_bucket{{{e},le="{b}"}} {cumul}')
        cumul += self.histo[-1]
        lignes.append(f'vllm:time_to_first_token_seconds_bucket{{{e},le="+Inf"}} {cumul}')
        lignes.append(f"vllm:time_to_first_token_seconds_count{{{e}}} {cumul}")
        lignes.append(f"vllm:time_to_first_token_seconds_sum{{{e}}} {self.somme_ttft:.6f}")
        for k, nom in HISTOS_EN_PLUS.items():
            seaux, somme = self.h[k]
            cumul = 0
            for b, n in zip(BORNES_TTFT, seaux):
                cumul += n
                lignes.append(f'{nom}_bucket{{{e},le="{b}"}} {cumul}')
            cumul += seaux[-1]
            lignes += [f'{nom}_bucket{{{e},le="+Inf"}} {cumul}', f"{nom}_count{{{e}}} {cumul}", f"{nom}_sum{{{e}}} {somme:.6f}"]
        if getattr(self.a, "mtp", 0):
            lignes += [f"vllm:spec_decode_num_drafts_total{{{e}}} {self.c['spec_brouillons']}",
                       f"vllm:spec_decode_num_draft_tokens_total{{{e}}} {self.c['spec_proposes']}",
                       f"vllm:spec_decode_num_accepted_tokens_total{{{e}}} {self.c['spec_acceptes']}"]
            lignes += [f'vllm:spec_decode_num_accepted_tokens_per_pos_total{{{e},position="{k}"}} {self.c[f"spec_pos_{k}"]}'
                       for k in range(getattr(self.a, "mtp", 0))]
        return "\n".join(lignes) + "\n"


def application(a):
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, PlainTextResponse, StreamingResponse
    from starlette.routing import Route

    moteur = Moteur(a)
    rng = random.Random(a.graine)

    async def demarrage():
        asyncio.get_running_loop().create_task(moteur.boucle())

    async def completions(requete):
        corps = await requete.json()
        if a.erreurs and rng.random() < a.erreurs:
            return JSONResponse({"error": {"message": "erreur injectée", "type": "server_error"}}, status_code=500)
        q = moteur.soumettre(corps)
        cid = "chatcmpl-" + q.id[:16]

        ids = bool(corps.get("return_token_ids"))
        compteur = [0]

        def morceau(delta=None, fin=None, usage=None, prompt_ids=None):
            d = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": corps.get("model"),
                 "choices": [] if usage else [{"index": 0, "delta": delta or {}, "finish_reason": fin}]}
            if ids and delta and not usage:   # comme vLLM avec return_token_ids : les tokens du morceau
                compteur[0] += 1
                d["choices"][0]["token_ids"] = [1000 + compteur[0]]
            if prompt_ids is not None:
                d["prompt_token_ids"] = prompt_ids
            if usage:
                d["usage"] = usage
            return f"data: {json.dumps(d, ensure_ascii=False)}\n\n"

        if not corps.get("stream"):
            while (x := await q.file.get()) is not None:
                pass
            return JSONResponse({"id": cid, "object": "chat.completion", "choices": [
                {"index": 0, "message": q.message_genere, "finish_reason": q.raison}],
                "usage": {"prompt_tokens": q.prompt, "completion_tokens": q.emis,
                          "prompt_tokens_details": {"cached_tokens": q.cached}}})

        async def flux():
            try:
                # morceau d'ouverture, sans token (comme vLLM) ; avec return_token_ids, le prompt en tokens
                ouverture = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": corps.get("model"),
                             "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]}
                if ids:
                    ouverture["prompt_token_ids"] = list(range(q.prompt))
                yield f"data: {json.dumps(ouverture, ensure_ascii=False)}\n\n"
                while True:
                    x = await q.file.get()
                    if x is None:
                        break
                    yield morceau(x)
                yield morceau({}, q.raison)
                if (corps.get("stream_options") or {}).get("include_usage"):
                    yield morceau(usage={"prompt_tokens": q.prompt, "completion_tokens": q.emis,
                                         "total_tokens": q.prompt + q.emis,
                                         "prompt_tokens_details": {"cached_tokens": q.cached}})
                yield "data: [DONE]\n\n"
            finally:
                if not q.finie:
                    moteur.couper(q)

        return StreamingResponse(flux(), media_type="text/event-stream")

    async def completions_flux(corps, externe=None):
        """/v1/completions en flux, prompt en tokens (rejeu sans robots) : la file, le lot et le cache de la fausse carte."""
        if a.journal_requetes:
            with open(a.journal_requetes, "a") as f:
                f.write(json.dumps({k: corps.get(k) for k in ("model", "prompt", "max_tokens", "min_tokens", "ignore_eos",
                                                              "temperature", "priority", "stream")}) + "\n")
        if corps.get("priority") and a.politique != "priority":   # comme vLLM : priorité sans la politique
            return JSONResponse({"error": {"message": "Got priority but priority scheduling is not enabled."}}, status_code=400)
        q = moteur.soumettre_tokens(corps)
        cid = "cmpl-" + q.id[:16]
        if externe:
            q.externe = "cmpl-" + externe

        def morceau(texte, fin=None):
            return "data: " + json.dumps({"id": cid, "object": "text_completion", "created": int(time.time()),
                                          "model": corps.get("model"),
                                          "choices": [{"index": 0, "text": texte, "finish_reason": fin}]}) + "\n\n"

        async def flux():
            try:
                while True:
                    x = await q.file.get()
                    if x is None:
                        break
                    yield morceau(x["text"])
                yield morceau("", q.raison)
                if (corps.get("stream_options") or {}).get("include_usage"):
                    yield "data: " + json.dumps({"id": cid, "object": "text_completion", "choices": [],
                                                 "usage": {"prompt_tokens": q.prompt, "completion_tokens": q.emis,
                                                           "total_tokens": q.prompt + q.emis,
                                                           "prompt_tokens_details": {"cached_tokens": q.cached}}}) + "\n\n"
                yield "data: [DONE]\n\n"
            finally:
                if not q.finie:
                    moteur.couper(q)

        return StreamingResponse(flux(), media_type="text/event-stream")

    async def completions_bruts(requete):
        """/v1/completions avec un prompt en identifiants (accord glouton) : réponse déterministe, sans file ; en flux,
        le rejeu sans robots (completions_flux)."""
        corps = await requete.json()
        if corps.get("stream"):
            return await completions_flux(corps, requete.headers.get("x-request-id"))
        p = corps.get("prompt") or []
        n = int(corps.get("max_tokens") or 1)
        if moteur.jonction is not None:   # la chauffe connue (charge/jonction_essai.py) passe par ici
            moteur.jonction.admission(list(p) if isinstance(p, list) else p, _h(time.monotonic(), id(corps)))
        await asyncio.sleep(0.01 * n / max(a.vitesse, 0.1))
        ids = [(len(p) + k) % 50000 for k in range(n)]
        return JSONResponse({"id": "cmpl-faux", "object": "text_completion", "model": corps.get("model"),
                             "choices": [{"index": 0, "text": "", "token_ids": ids, "finish_reason": "length"}],
                             "usage": {"prompt_tokens": len(p), "completion_tokens": n}})

    async def tokenize(requete):
        """Comme le /tokenize de vLLM : le prompt rendu en tokens. Faux gabarit : « avant », le message système puis les
        schémas d'outils ; « après » (--outils-figes), les outils d'abord, comme le gabarit qui les fige dans le préfixe.
        Un token = 4 caractères du rendu."""
        corps = await requete.json()
        if "prompt" in corps and not corps.get("messages"):   # un texte : un token par caractère (le sel du rejeu)
            jetons = ([2] if corps.get("add_special_tokens", True) else []) + [100 + ord(c) for c in corps["prompt"]]
            return JSONResponse({"count": len(jetons), "max_model_len": 131072, "tokens": jetons})
        msgs = corps.get("messages") or []
        outils = json.dumps(corps.get("tools") or [], ensure_ascii=False, sort_keys=True)
        rendu = [json.dumps(m, ensure_ascii=False, sort_keys=True) for m in msgs]
        texte = outils + "".join(rendu) if a.outils_figes else "".join(rendu[:1]) + outils + "".join(rendu[1:])
        texte += "<generation>" if corps.get("add_generation_prompt", True) else ""
        b = texte.encode()
        jetons = [int.from_bytes(b[i:i + 4], "big") for i in range(0, len(b), 4)]
        return JSONResponse({"count": len(jetons), "max_model_len": 131072, "tokens": jetons})

    async def metriques(_):
        return PlainTextResponse(moteur.metriques())

    async def vider_cache(requete):
        """Comme vLLM 0.32 (entrypoints/serve/dev/cache/api_router.py) : la route n'existe que sous VLLM_SERVER_DEV_MODE=1 ;
        {"success": false} tant que des requêtes tiennent des blocs (sauf reset_running_requests) ; sinon le cache vidé."""
        if os.environ.get("VLLM_SERVER_DEV_MODE") != "1":
            return PlainTextResponse("Not Found", status_code=404)
        q = requete.query_params
        if (moteur.lot or moteur.attente) and q.get("reset_running_requests", "false").lower() != "true":
            return JSONResponse({"success": False})
        moteur.cache.clear()
        moteur.c["resets"] += 1
        if q.get("reset_external", "false").lower() == "true":
            moteur.c["resets_externes"] += 1
        if moteur.jonction is not None:
            moteur.jonction.vidage(q.get("reset_external", "false").lower() == "true")
        return JSONResponse({"success": True})

    async def sante(_):
        return PlainTextResponse("ok")

    async def modeles(_):
        return JSONResponse({"object": "list", "data": [{"id": a.nom, "object": "model", "owned_by": "e2"}]})

    async def flush_cache(_):
        """(atelier SGLang) comme SGLang v0.5.23 (http_server.py, scheduler.py flush_cache) : vidé seulement au repos (aucune
        requête en cours ni en attente), sinon HTTP 400 ; les métriques remises à zéro avec lui."""
        if moteur.lot or moteur.attente:
            return PlainTextResponse("Cache not flushed. Please check backend logs for more details. (When there are running "
                                     "or waiting requests, the operation will not be performed.)\n", status_code=400)
        moteur.cache.clear()
        moteur.c["resets"] += 1
        return PlainTextResponse("Cache flushed.\nPlease check backend logs for more details. (When there are running or "
                                 "waiting requests, the operation will not be performed.)\n")

    async def server_info(_):
        acc = (1 + moteur.c["spec_acceptes"] / moteur.c["spec_brouillons"]) if moteur.c.get("spec_brouillons") else None
        return JSONResponse({"version": "0.5.23-faux", "speculative_eagle_topk": 1 if getattr(a, "mtp", 0) else None,
                             "internal_states": [{"avg_spec_accept_length": acc}]})

    routes = [Route("/v1/chat/completions", completions, methods=["POST"]), Route("/metrics", metriques),
              Route("/health", sante), Route("/v1/models", modeles),
              Route("/tokenize", tokenize, methods=["POST"]),
              Route("/v1/completions", completions_bruts, methods=["POST"])]
    if getattr(a, "saveur", "vllm") == "sglang":   # les routes de SGLang à la place de celles de vLLM (/reset_prefix_cache absente : 404)
        routes += [Route("/flush_cache", flush_cache, methods=["GET", "POST"]), Route("/server_info", server_info)]
    else:
        routes += [Route("/reset_prefix_cache", vider_cache, methods=["POST"])]
    return Starlette(routes=routes, on_startup=[demarrage])


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--hote", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8100)
    p.add_argument("--vitesse", type=float, default=1.0, help="multiplie la vitesse de la fausse carte")
    p.add_argument("--max-seqs", type=int, default=32)
    p.add_argument("--kv-tokens", type=int, default=400_000)
    p.add_argument("--budget-tokens", type=int, default=8192, help="tokens neufs par pas (découpage du préremplissage)")
    p.add_argument("--base-ms", type=float, default=12.0)
    p.add_argument("--par-seq-ms", type=float, default=0.25)
    p.add_argument("--ctx-ms", type=float, default=0.5, help="ms par millier de tokens de contexte du lot")
    p.add_argument("--prefill-ms", type=float, default=60.0, help="ms par millier de tokens neufs")
    p.add_argument("--cache-prefixe", type=int, default=1)
    p.add_argument("--cache-entrees", type=int, default=50_000)
    p.add_argument("--boucle", type=float, default=0.0, help="part des tours où l'agent demande 12 outils")
    p.add_argument("--erreurs", type=float, default=0.0, help="part des requêtes refusées (HTTP 500)")
    p.add_argument("--orphelines", action="store_true", help="défaut volontaire : ne pas arrêter les générations coupées")
    p.add_argument("--graine", type=int, default=1)
    p.add_argument("--nom", default="faux", help="nom du modèle servi (/v1/models)")
    p.add_argument("--outils-figes", action="store_true", help="/tokenize : outils rendus avant le message système")
    p.add_argument("--politique", default="fcfs", choices=["fcfs", "priority"], help="file : arrivée, ou priority croissante")
    p.add_argument("--journal-requetes", default="", help="fichier : chaque requête /v1/completions en flux reçue")
    p.add_argument("--titre", default="", help="sans effet : la ligne de commande de vLLM (« vllm serve »), pour la découverte des processus")
    p.add_argument("--iterations", action="store_true", help="comme --enable-logging-iteration-details de vLLM")
    p.add_argument("--mtp", type=int, default=0, help="décodage spéculatif simulé : k tokens proposés par pas (compteurs de /metrics)")
    p.add_argument("--saveur", default="vllm", choices=["vllm", "sglang"],
                   help="les routes et métriques de ce moteur (sglang : /flush_cache, /server_info, noms sglang:)")
    p.add_argument("--keep-alive-s", type=float, default=120.0,
                   help="durée de vie d'une connexion inactive (vLLM : 5 s, VLLM_HTTP_TIMEOUT_KEEP_ALIVE ; 120 par défaut)")
    return p


def main():
    import uvicorn
    a = parser().parse_args()
    uvicorn.run(application(a), host=a.hote, port=a.port, log_level="warning", access_log=False,
                timeout_keep_alive=a.keep_alive_s, backlog=4096)


if __name__ == "__main__":
    main()
