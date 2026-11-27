"""La devinette par suffixes de vLLM 0.32 (`method: suffix`), simulée avec UN CACHE PAR MOTEUR (0 $, sans GPU).

Question (banc/plan-22-11.md, étape 3 ; banc/relecture-plan-sol-22-11.md, § 4) : l'ancienne simulation
(`outils/ngram_lfm2.py`, `suffixes-b1`) prenait un seul index global de toutes les réponses. Le vrai vLLM crée un
`SuffixDecodingProposer` par moteur (`vllm/v1/worker/gpu_model_runner.py` l. 641-642), donc un cache par instance :
avec 2 instances (26B) ou 3 (LFM2), les réponses servies se partagent entre les caches. On reproduit ici :

- l'arbre de suffixes d'Arctic Inference 0.1.1 (`csrc/suffix_decoding/suffix_tree.cc`, sans la compression de chemin,
  qui ne change aucun compte) : chaque nœud est une chaîne de 1 à `profondeur` (24) jetons, son compte est son nombre
  d'occurrences ; les enfants sont rangés par compte décroissant, égalités départagées comme `_increment_count` et
  `_decrement_count` ; la proposition suit l'enfant de tête tant que la probabilité cumulée reste ≥ 0,1 ; pour chaque
  longueur de correspondance m de 1 à 23, au plus min(k, m) jetons ; on garde le meilleur score (somme des
  probabilités), à égalité la correspondance la plus longue (`>=`) ;
- le cache `SuffixDecodingCache` (`arctic_inference/suffix_decoding/cache.py`) : un arbre local par requête (TOUT son
  prompt, puis sa réponse au fil de l'eau), un arbre global des RÉPONSES seulement (celles en cours comprises, mises à
  jour à chaque pas), borné à 10 000 requêtes, éviction FIFO ; l'arbre local gagne à égalité de score ;
- le proposeur de vLLM (`vllm/v1/spec_decode/suffix_decoding.py`) : contexte = les 24 derniers jetons (prompt et
  sortie), après l'ajout des jetons émis au pas ; rien au pas de préremplissage partiel ; une requête qui n'est plus
  dans le lot est arrêtée ;
- l'acceptation à température 0 (le banc sert en glouton, `charge/agent.py`) : un jeton proposé est gardé s'il est
  égal au jeton de la réponse enregistrée ; chaque pas émet les acceptés plus un jeton du modèle ;
- la répartition de notre routeur (`charge/routeur.py`, `instance_de`) : affinité par conversation, empreinte blake2b
  de l'en-tête `X-Conversation` modulo le nombre d'instances ;
- l'arrivée : `places` clients simultanés en boucle fermée, conversations tirées dans un ordre mélangé (graine), appels
  séparés d'un délai (outil : quelques pas ; tour du client : plus long), tous les moteurs avancent d'un pas par
  tic ; cache vide au départ.

Mesures rendues (par requête, puis agrégées) : jetons acceptés par pas de décodage (le premier jeton vient du
préremplissage et n'est pas compté), jetons par pas (= 1 + acceptés), jetons vérifiés par pas, et la « Mean
acceptance length » telle que vLLM l'affiche (1 + acceptés / pas AVEC brouillon : `v1/spec_decode/metrics.py` l. 114 ;
le planificateur ne compte pas les pas sans brouillon, `v1/core/sched/scheduler.py` l. 2969).

  python3 outils/suffix_par_moteur.py lfm2 --moteurs 1 3 --k 3 4 6
  python3 outils/suffix_par_moteur.py 26b --moteurs 1 2 --k 3 4 6
  python3 -m unittest outils/test_suffix_par_moteur.py -v
Bibliothèque standard seulement.
"""
from __future__ import annotations

import argparse
import array
import collections
import hashlib
import json
import os
import random
import sys
import time

CACHE = os.path.expanduser("~/.cache/agent-sous-charge")
CORPUS_LFM2 = os.path.join(CACHE, "corpus-lfm2/21-11/corpus.jsonl")
REJEU_26B = os.path.join(CACHE, "seances/mise-au-point-26b-20261117-0503/rejeu/conversations.jsonl")
SORTIE = os.path.join(CACHE, "analyses")
APPEL_LFM2 = 10                      # <|tool_call_start|> du tokenizer LFM2 épinglé (outils/ngram_lfm2.py)

# Réglages par défaut de vLLM 0.32 (vllm/config/speculative.py l. 505-523)
PROFONDEUR = 24                      # suffix_decoding_max_tree_depth
MAX_REQUETES = 10_000                # suffix_decoding_max_cached_requests
FACTEUR = 1.0                        # suffix_decoding_max_spec_factor
PROBA_MIN = 0.1                      # suffix_decoding_min_token_prob

DECALAGE = 20                        # clé d'enfant : (nœud << 20) | jeton (vocabulaires LFM2 65 536, Gemma 262 144)


# ═════════════════════════════════════════════════════════════════════ l'arbre de suffixes (suffix_tree.cc)
class ArbreSuffixes:
    """Arbre de suffixes borné en profondeur, comptes et ordre des enfants d'Arctic Inference 0.1.1.

    `base` : un arbre figé dont celui-ci est la suite (arbre local : le préfixe commun indexé une fois). Les nœuds de
    la base gardent leurs numéros ; leurs comptes ajoutés et leurs listes d'enfants modifiées vivent ici (copie à
    l'écriture). Le retrait (éviction) n'est permis que sans base."""

    def __init__(self, profondeur: int = PROFONDEUR, base: "ArbreSuffixes | None" = None):
        self.D = profondeur
        self.base = base
        if base is None:
            self.n0 = 0
            self.cnt, self.tok, self.par = [0], [-1], [-1]        # nœud 0 = racine
        else:
            assert base.D == profondeur
            assert base.base is None, "une seule couche de base"
            self.n0 = len(base.cnt)
            self.cnt, self.tok, self.par = [], [], []
        self.dcnt: dict[int, int] = {}                             # comptes ajoutés aux nœuds de la base
        self.enf: dict[int, int] = {}                              # (nœud << 20 | jeton) -> enfant
        self.ordre: dict[int, list[int]] = {}                      # nœud -> enfants, compte décroissant
        self.seqs: dict[int, array.array] = {}
        self.actifs: dict[int, list[int]] = {}

    # -- accès (base ou couche propre)
    def compte(self, i: int) -> int:
        if i < self.n0:
            return self.base.cnt[i] + self.dcnt.get(i, 0)
        return self.cnt[i - self.n0]

    def _ajouter_compte(self, i: int, d: int) -> None:
        if i < self.n0:
            self.dcnt[i] = self.dcnt.get(i, 0) + d
        else:
            self.cnt[i - self.n0] += d

    def jeton(self, i: int) -> int:
        return self.base.tok[i] if i < self.n0 else self.tok[i - self.n0]

    def enfant(self, i: int, t: int):
        c = self.enf.get((i << DECALAGE) | t)
        if c is None and i < self.n0:
            c = self.base.enf.get((i << DECALAGE) | t)
        return c

    def enfants(self, i: int):
        l = self.ordre.get(i)
        if l is None and i < self.n0:
            l = self.base.ordre.get(i)
        return l or ()

    def _liste(self, i: int) -> list[int]:
        l = self.ordre.get(i)
        if l is None:
            l = list(self.base.ordre.get(i, ())) if (i < self.n0) else []
            self.ordre[i] = l
        return l

    def tete(self, i: int):
        l = self.enfants(i)
        return l[0] if l else None

    # -- comptes et ordre des frères (suffix_tree.cc, _increment_count et _decrement_count)
    def _incrementer(self, p: int, c: int) -> None:
        l = self._liste(p)
        cc = self.compte(c)
        i = l.index(c)
        if i > 0:
            v = self.compte(l[i - 1])
            if v <= cc + 1:          # le précédent a cc ou cc + 1 : on passe en tête de son groupe
                h = i - 1
                while h > 0 and self.compte(l[h - 1]) == v:
                    h -= 1
                l.pop(i)
                l.insert(h, c)
        self._ajouter_compte(c, 1)

    def _decrementer(self, p: int, c: int) -> bool:
        """Rend True si le nœud tombe à 0 (il est alors retiré de son parent)."""
        l = self._liste(p)
        cc = self.compte(c)
        i = l.index(c)
        if cc == 1:
            l.pop(i)
            if not l:
                del self.ordre[p]
            self._ajouter_compte(c, -1)
            return True
        if i + 1 < len(l) and self.compte(l[i + 1]) == cc:   # on passe en tête du groupe suivant
            j = i + 1
            while j + 1 < len(l) and self.compte(l[j + 1]) == cc:
                j += 1
            l.pop(i)
            l.insert(j, c)
        self._ajouter_compte(c, -1)
        return False

    def _nouveau(self, p: int, t: int) -> int:
        n = self.n0 + len(self.cnt)
        self.cnt.append(1)
        self.tok.append(t)
        self.par.append(p)
        self.enf[(p << DECALAGE) | t] = n
        self._liste(p).append(n)                                   # inséré après le dernier enfant, compte 1
        return n

    # -- insertion (SuffixTree::append / extend)
    def ajouter(self, s: int, jetons, actifs_depart: list[int] | None = None) -> None:
        act = self.actifs.get(s)
        if act is None:
            act = self.actifs[s] = list(actifs_depart) if actifs_depart is not None else []
            self.seqs[s] = array.array("i")
        seq = self.seqs[s]
        D = self.D
        for t in jetons:
            act.append(0)
            self._ajouter_compte(0, 1)
            if len(act) > D:
                act.pop(0)
            for idx in range(len(act)):
                p = act[idx]
                c = self.enfant(p, t)
                if c is None:
                    c = self._nouveau(p, t)
                else:
                    self._incrementer(p, c)
                act[idx] = c
            seq.append(t)

    # -- retrait d'une séquence (SuffixTree::remove)
    def retirer(self, s: int) -> None:
        assert self.base is None
        seq = self.seqs.pop(s)
        self.actifs.pop(s, None)
        D, n = self.D, len(seq)
        self.cnt[0] -= n
        for debut in range(n):
            p = 0
            for j in range(debut, min(debut + D, n)):
                c = self.enfant(p, seq[j])
                if self._decrementer(p, c):
                    self._supprimer(p, c)
                    break
                p = c

    def _supprimer(self, p: int, c: int) -> None:
        """Le nœud c (compte 0) et son sous-arbre (que des comptes de cette occurrence) disparaissent."""
        pile = [(p, c)]
        while pile:
            pp, cc = pile.pop()
            del self.enf[(pp << DECALAGE) | self.tok[cc]]
            for e in self.ordre.pop(cc, ()):
                pile.append((cc, e))
            self.cnt[cc] = 0

    # -- proposition (SuffixTree::speculate, _match_context, _speculate_path)
    def correspondre(self, motif) -> int | None:
        n = 0
        for t in motif:
            n = self.enfant(n, t)
            if n is None:
                return None
        return n

    def chemin(self, n: int, max_jetons: int, proba_min: float):
        toks, probas, score, p = [], [], 0.0, 1.0
        while len(toks) < max_jetons:
            l = self.enfants(n)
            if not l:
                break
            c = l[0]
            p *= self.compte(c) / self.compte(n)
            if p < proba_min:
                break
            toks.append(self.jeton(c))
            probas.append(p)
            score += p
            n = c
        return toks, probas, score

    def deviner(self, contexte, max_spec: int, facteur: float = FACTEUR, decalage: float = 0.0,
                proba_min: float = PROBA_MIN):
        """Rend (jetons, score, longueur de correspondance)."""
        meilleur = ([], 0.0, 0)
        L = len(contexte)
        for m in range(1, L):
            n = self.correspondre(contexte[L - m:])
            if n is None:
                break
            mx = max(min(max_spec, int(m * facteur + decalage + 1e-6)), 0)
            toks, _, score = self.chemin(n, mx, proba_min)
            if score >= meilleur[1]:
                meilleur = (toks, score, m)
        return meilleur

    def noeuds(self) -> int:
        return sum(1 for x in self.cnt if x > 0)


# ═════════════════════════════════════════════════════════════════════ le cache (cache.py) et le proposeur de vLLM
class CacheSuffixes:
    """SuffixDecodingCache : arbres locaux par requête, arbre global des réponses, éviction FIFO."""

    def __init__(self, profondeur: int = PROFONDEUR, max_requetes: int = MAX_REQUETES):
        self.D, self.max_requetes = profondeur, max_requetes
        self.glob = ArbreSuffixes(profondeur)
        self.locaux: dict = {}
        self.req_seq: dict = {}                                   # ordre d'insertion = FIFO
        self.seq_req: dict = {}
        self.prochain = 0

    def demarrer(self, req, local: ArbreSuffixes) -> None:
        """start_request : `local` est l'arbre du prompt déjà construit (même contenu que extend(0, prompt))."""
        if req in self.locaux:
            raise ValueError(f"requête {req} déjà active")
        self.locaux[req] = local
        if self.max_requetes != 0:
            if req in self.req_seq:
                self.evincer(req)
            s = self.prochain
            self.prochain += 1
            self.req_seq[req], self.seq_req[s] = s, req
            if self.max_requetes > 0:
                while len(self.req_seq) > self.max_requetes:
                    for r, q in self.req_seq.items():
                        if q != s:
                            self.evincer(r)
                            break

    def arreter(self, req) -> None:
        del self.locaux[req]

    def ajouter_reponse(self, req, jetons) -> None:
        self.locaux[req].ajouter(0, jetons)
        s = self.req_seq.get(req)
        if s is not None:
            self.glob.ajouter(s, jetons)

    def evincer(self, req) -> None:
        s = self.req_seq.pop(req)
        del self.seq_req[s]
        if s in self.glob.seqs:
            self.glob.retirer(s)

    def deviner(self, req, contexte, max_spec: int, facteur=FACTEUR, proba_min=PROBA_MIN):
        if len(contexte) > self.D:
            contexte = contexte[-self.D:]
        a = self.locaux[req].deviner(contexte, max_spec, facteur, 0.0, proba_min)
        b = self.glob.deviner(contexte, max_spec, facteur, 0.0, proba_min)
        return (a, "local") if a[1] >= b[1] else (b, "global")


# ═════════════════════════════════════════════════════════════════════ routeur
def instance_de(conv: str, n: int) -> int:
    """Même règle que charge/routeur.py, `instance_de`, avec l'en-tête X-Conversation (rejeu sans robots)."""
    return int.from_bytes(hashlib.blake2b(conv.encode(), digest_size=8).digest(), "big") % n


# ═════════════════════════════════════════════════════════════════════ données
def prefixe_commun(prompts) -> int:
    a = prompts[0]
    n = min(len(p) for p in prompts)
    for p in prompts[1:]:
        i = 0
        while i < n and p[i] == a[i]:
            i += 1
        n = i
    return n


def charger_lfm2(chemin: str = CORPUS_LFM2, limite: int | None = None):
    """Corpus SFT de LFM2 (réponses du 31B rendues en jetons LFM2 par outils/corpus_lfm2.py). Une conversation =
    ses séquences dans l'ordre ; un appel = (prompt, réponse, outil?) avec prompt = input_ids[:a]."""
    convs = collections.OrderedDict()
    with open(chemin) as f:
        for ligne in f:
            d = json.loads(ligne)
            ids = array.array("i", d["input_ids"])
            for a, b in d["cibles"]:
                convs.setdefault(d["id"], []).append((d["k"], a, ids, b))
            if limite and len(convs) > limite:
                convs.popitem()
                break
    out = []
    for cid, L in convs.items():
        L.sort(key=lambda x: (x[0], x[1]))
        appels = [(ids[:a], ids[a:b], APPEL_LFM2 in ids[a:b]) for _, a, ids, b in L]
        out.append((cid, appels))
    return out


def charger_26b(chemin: str = REJEU_26B, limite: int | None = None):
    """Rejeu de la mise au point v9 du 26B distillé (17/11) : jetons Gemma exacts du service (prompt et réponse)."""
    par = collections.OrderedDict()
    with open(chemin) as f:
        for ligne in f:
            d = json.loads(ligne)
            if d.get("type") != "appel":
                continue
            par.setdefault(d["conv"], []).append(d)
    out = []
    for cid, L in par.items():
        L.sort(key=lambda x: x["appel"])
        appels = []
        for i, d in enumerate(L):
            suivant_meme_tour = i + 1 < len(L) and L[i + 1]["tour"] == d["tour"]
            appels.append((array.array("i", d["prompt_token_ids"]), array.array("i", d["token_ids"]), suivant_meme_tour))
        out.append((cid, appels))
        if limite and len(out) >= limite:
            break
    return out


# ═════════════════════════════════════════════════════════════════════ simulation
class Requete:
    __slots__ = ("cid", "rang", "rid", "prompt", "rep", "pos", "brouillon", "moteur", "places_cache",
                 "pas", "acceptes", "proposes", "pas_brouillon", "local", "global_", "debut", "ordre")


def simuler(convs, moteurs: int, k: int, places: int = 64, graine: int = 0, delai_outil: int = 2,
            delai_client: int = 30, profondeur: int = PROFONDEUR, max_requetes: int = MAX_REQUETES,
            proba_min: float = PROBA_MIN, facteur: float = FACTEUR, routage=instance_de, journal=None):
    """Rend la liste des requêtes finies (dictionnaires), dans l'ordre de fin."""
    P = prefixe_commun([c[1][0][0] for c in convs])
    base = ArbreSuffixes(profondeur)
    base.ajouter(0, convs[0][1][0][0][:P])
    actifs_base = list(base.actifs[0])
    del base.actifs[0]

    caches = [CacheSuffixes(profondeur, max_requetes) for _ in range(moteurs)]
    lots = [[] for _ in range(moteurs)]                              # requêtes en cours, ordre d'admission
    ordre = list(range(len(convs)))
    random.Random(graine).shuffle(ordre)
    file = collections.deque(ordre)
    places_etat = []                                                 # [conv index, appel suivant, tic de départ]
    for _ in range(min(places, len(convs))):
        places_etat.append([file.popleft(), 0, 0])
    locaux_conv: dict[int, ArbreSuffixes] = {}                       # arbre local réutilisé si le prompt prolonge
    finies, tic, n_req = [], 0, 0

    def arbre_local(ci: int, prompt) -> ArbreSuffixes:
        a = locaux_conv.get(ci)
        if a is not None:
            s = a.seqs[0]
            if len(prompt) >= len(s) and prompt[:len(s)] == s:
                a.ajouter(0, prompt[len(s):])
                return a
        a = ArbreSuffixes(profondeur, base)
        a.seqs[0] = array.array("i", prompt[:P])
        a.actifs[0] = list(actifs_base)
        a.ajouter(0, prompt[P:])
        locaux_conv[ci] = a
        return a

    while places_etat or any(lots):
        # arrivées : les appels dont le délai est écoulé entrent dans le lot de leur moteur
        for pl in places_etat:
            ci, j, t0 = pl
            if j >= 0 and t0 <= tic:
                cid, appels = convs[ci]
                prompt, rep, _ = appels[j]
                r = Requete()
                r.cid, r.rang, r.rid, r.prompt, r.rep = cid, j, f"{cid}/{j}", prompt, rep
                r.pos, r.brouillon, r.moteur = 0, None, routage(cid, moteurs)
                r.pas = r.acceptes = r.proposes = r.pas_brouillon = r.local = r.global_ = 0
                r.debut, r.ordre = tic, n_req
                r.places_cache = len(caches[r.moteur].req_seq)
                n_req += 1
                lots[r.moteur].append(r)
                pl[1] = -1 - j                                       # en cours
        # un pas sur chaque moteur
        for e in range(moteurs):
            cache, lot, restants = caches[e], lots[e], []
            for r in lot:
                rep = r.rep
                if r.brouillon is None:                              # préremplissage : le premier jeton
                    cache.demarrer(r.rid, arbre_local(_index(convs, r, locaux_conv), r.prompt))
                    emis = rep[:1]
                else:
                    d = r.brouillon
                    reste = len(rep) - r.pos
                    a = 0
                    while a < len(d) and a < reste and d[a] == rep[r.pos + a]:
                        a += 1
                    emis = rep[r.pos:r.pos + min(a + 1, reste)]
                    r.pas += 1
                    r.acceptes += a
                    r.proposes += len(d)
                    r.pas_brouillon += 1 if d else 0
                r.pos += len(emis)
                cache.ajouter_reponse(r.rid, emis)
                if r.pos >= len(rep):
                    cache.arreter(r.rid)
                    finies.append(_resume(r, tic))
                    ci = _ci(convs, r)
                    for pl in places_etat:
                        if pl[0] == ci and pl[1] == -1 - r.rang:
                            j = r.rang + 1
                            if j < len(convs[ci][1]):
                                outil = convs[ci][1][r.rang][2]
                                pl[1], pl[2] = j, tic + 1 + (delai_outil if outil else delai_client)
                            else:
                                locaux_conv.pop(ci, None)            # conversation finie : son arbre local part
                                if file:
                                    pl[0], pl[1], pl[2] = file.popleft(), 0, tic + 1
                                else:
                                    places_etat.remove(pl)
                            break
                    continue
                ctx = (r.prompt[-profondeur:] + rep[:r.pos])[-profondeur:] if r.pos < profondeur else rep[r.pos - profondeur:r.pos]
                (toks, score, m), src = cache.deviner(r.rid, ctx, k, facteur, proba_min)
                r.brouillon = toks
                if toks:
                    if src == "local":
                        r.local += 1
                    else:
                        r.global_ += 1
                restants.append(r)
            lots[e] = restants
        tic += 1
        if journal and tic % 2000 == 0:
            print(f"  tic {tic} : {len(finies)} requêtes finies", file=journal, flush=True)
    return finies, {"tics": tic, "prefixe_commun": P, "noeuds_global": [c.glob.noeuds() for c in caches],
                    "requetes_cachees": [len(c.req_seq) for c in caches]}


_IDX: dict = {}


def _ci(convs, r) -> int:
    i = _IDX.get(id(convs))
    if i is None:
        i = _IDX[id(convs)] = {c[0]: n for n, c in enumerate(convs)}
    return i[r.cid]


def _index(convs, r, _):
    return _ci(convs, r)


def _resume(r: Requete, tic: int) -> dict:
    return {"conv": r.cid, "rang": r.rang, "moteur": r.moteur, "ordre": r.ordre, "debut": r.debut, "fin": tic,
            "cache_au_debut": r.places_cache, "jetons": len(r.rep), "pas": r.pas, "acceptes": r.acceptes,
            "proposes": r.proposes, "pas_brouillon": r.pas_brouillon, "local": r.local, "global": r.global_}


def agreger(reqs) -> dict:
    pas = sum(r["pas"] for r in reqs) or 1
    acc = sum(r["acceptes"] for r in reqs)
    pb = sum(r["pas_brouillon"] for r in reqs)
    prop = sum(r["proposes"] for r in reqs)
    src = sum(r["local"] for r in reqs) + sum(r["global"] for r in reqs)
    return {"requetes": len(reqs), "jetons": sum(r["jetons"] for r in reqs), "pas": pas,
            "acceptes_par_pas": round(acc / pas, 4), "jetons_par_pas": round(1 + acc / pas, 4),
            "verifies_par_pas": round(1 + prop / pas, 4),
            "longueur_acceptation_vllm": round(1 + acc / pb, 4) if pb else None,
            "part_pas_avec_brouillon": round(pb / pas, 4),
            "taux_acceptation": round(acc / prop, 4) if prop else None,
            "part_brouillons_locaux": round(sum(r["local"] for r in reqs) / src, 4) if src else None}


def rapport(finies, meta, tranches: int = 10) -> dict:
    par_ordre = sorted(finies, key=lambda r: r["ordre"])
    n = len(par_ordre)
    tr = []
    for q in range(tranches):
        sl = par_ordre[q * n // tranches:(q + 1) * n // tranches]
        a = agreger(sl)
        a["cache_moyen_au_debut"] = round(sum(r["cache_au_debut"] for r in sl) / max(len(sl), 1), 1)
        tr.append(a)
    return {"total": agreger(par_ordre), "chaud_dernier_tiers": agreger(par_ordre[2 * n // 3:]),
            "premiers_500": agreger(par_ordre[:500]), "tranches": tr,
            "par_moteur": {str(e): agreger([r for r in finies if r["moteur"] == e])
                           for e in sorted({r["moteur"] for r in finies})},
            **meta}


def _tache(args):
    nom, moteurs, k, places, graine, limite = args
    convs = charger_lfm2(limite=limite) if nom == "lfm2" else charger_26b(limite=limite)
    t0 = time.time()
    finies, meta = simuler(convs, moteurs, k, places=places, graine=graine)
    r = rapport(finies, meta)
    r.update({"corpus": nom, "moteurs": moteurs, "k": k, "places": places, "graine": graine,
              "secondes": round(time.time() - t0, 1)})
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("corpus", choices=("lfm2", "26b"))
    ap.add_argument("--moteurs", type=int, nargs="+", default=[1])
    ap.add_argument("--k", type=int, nargs="+", default=[3, 4, 6])
    ap.add_argument("--places", type=int, nargs="+", default=[64])
    ap.add_argument("--graines", type=int, nargs="+", default=[0])
    ap.add_argument("--limite", type=int, default=None, help="nombre de conversations (essai)")
    ap.add_argument("--processus", type=int, default=6)
    ap.add_argument("--sortie", default=None)
    a = ap.parse_args(argv)
    taches = [(a.corpus, m, k, p, g, a.limite) for m in a.moteurs for k in a.k for p in a.places for g in a.graines]
    import multiprocessing as mp
    with mp.get_context("fork").Pool(min(a.processus, len(taches))) as pool:
        res = []
        for r in pool.imap_unordered(_tache, taches):
            t, c = r["total"], r["chaud_dernier_tiers"]
            print(f"{r['corpus']} N={r['moteurs']} k={r['k']} places={r['places']} graine={r['graine']} : "
                  f"acceptés/pas {t['acceptes_par_pas']:.3f} (chaud {c['acceptes_par_pas']:.3f}), vLLM "
                  f"{t['longueur_acceptation_vllm']}, vérifiés/pas {t['verifies_par_pas']:.2f}, "
                  f"{r['secondes']} s", flush=True)
            res.append(r)
    sortie = a.sortie or os.path.join(SORTIE, f"suffix-par-moteur-{a.corpus}-22-11.json")
    os.makedirs(os.path.dirname(sortie), exist_ok=True)
    with open(sortie, "w") as f:
        json.dump(sorted(res, key=lambda r: (r["moteurs"], r["k"], r["places"], r["graine"])), f, ensure_ascii=False,
                  indent=1)
    print(f"écrit : {sortie}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
