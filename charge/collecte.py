"""La collecte continue d'une séance sur machine louée : tout ce que la séance fait tourner, relevé du début à la fin
(entre les paliers aussi), dans un processus à part du générateur de charge (sa boucle d'événements reste libre), pour
le diagnostic et un tableau de bord. Réutilisable par toute séance : `pod/cloture-26b.sh` la lance au début et lui
écrit ses cibles (`cibles.json`) à chaque mise en service.

Fichiers écrits dans --sortie (une ligne JSON par relevé ; `t` = heure murale, secondes Unix) :
- `processus.jsonl` (chaque seconde) : `procs`, chaque processus de vLLM découvert par l'arbre de chaque instance
  (frontal « api », cœur moteur « moteur », « lanceur »), le routeur, chaque générateur (`charge.moteur`), le serveur
  d'outils et la collecte elle-même : CPU en % d'un cœur, fils, fils actifs, CPU du fil le plus chargé ; `machine` :
  CPU de la machine (% de tous les cœurs), cœurs à plus de 90 %, quota du conteneur ;
- `instances.jsonl` (toutes les --metriques-s secondes) : par instance (`i` = 1, 2…), les jauges et compteurs de vLLM
  (requêtes en cours et en attente, cache occupé, tokens, cache de préfixe, préemptions, décodage spéculatif) et ses
  histogrammes (`h` : {nom: [somme, nombre, [cumuls par borne]]}, bornes dans `bornes.json`) : temps en file,
  préremplissage, décodage, inférence, premier token, inter-token, e2e ;
- `metrics-brut-i<k>.prom.gz` (toutes les --brut-s secondes, 5 par défaut) : le texte **brut** de /metrics de chaque
  instance, tel que vLLM le rend (toutes les séries, tous les seaux), précédé d'une ligne « # t=<heure> i=<k> » ;
  compressé (un membre gzip par relevé) ; `lire_brut` le relit ;
- `routeur.jsonl` : le rapport du routeur (requêtes et conversations par instance ; avec --mesures, ses temps) ;
- `gpu-smi.csv` : nvidia-smi toutes les --smi-ms (100 ms par défaut ; horodaté par nvidia-smi) ;
  `gpu-dcgm.jsonl` : dcgmi dmon (SM actifs, occupation, cœurs tenseurs, mémoire), s'il est là ;
- `pyspy/` : échantillons de py-spy (format « raw » : pile;pile… nombre), légers et périodiques (--pyspy-duree-s toutes
  les --pyspy-periode-s sur chaque cœur moteur) et à la demande (fichier `demande-pyspy.json` : {"duree_s": 60,
  "etiquette": "...", "cibles": ["moteur", "api"]}), avec leur résumé (`pyspy.jsonl` : fonctions les plus vues, part du
  temps de chaque fil hors attente) et un graphe en flammes SVG ; un `py-spy dump` par cible à la demande ;
- `cout.jsonl` (toutes les 10 s) : ce que coûte la collecte (CPU de son processus et de ses enfants : nvidia-smi,
  dcgmi, py-spy), pour vérifier qu'elle ne fausse pas la mesure.
Arrêt : le fichier --arret existe (ou SIGTERM).

  python -m charge.collecte --sortie SEANCE/collecte --cibles SEANCE/collecte/cibles.json --arret SEANCE/collecte/ARRET
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import urllib.request

from charge.sondes import ArbreProcessus, lire_prometheus

HISTOS = {"file": "vllm:request_queue_time_seconds", "preremplissage": "vllm:request_prefill_time_seconds",
          "decodage": "vllm:request_decode_time_seconds", "inference": "vllm:request_inference_time_seconds",
          "premier_token": "vllm:time_to_first_token_seconds", "inter_token": "vllm:inter_token_latency_seconds",
          "par_token": "vllm:request_time_per_output_token_seconds", "e2e": "vllm:e2e_request_latency_seconds",
          "lot_iteration": "vllm:iteration_tokens_total"}
JAUGES = {"en_cours": "vllm:num_requests_running", "en_attente": "vllm:num_requests_waiting",
          "kv": "vllm:kv_cache_usage_perc", "tokens_entree": "vllm:prompt_tokens_total",
          "tokens_generes": "vllm:generation_tokens_total", "prefixe_requetes": "vllm:prefix_cache_queries_total",
          "prefixe_trouves": "vllm:prefix_cache_hits_total", "hote_requetes": "vllm:external_prefix_cache_queries_total",
          "hote_trouves": "vllm:external_prefix_cache_hits_total", "preemptions": "vllm:num_preemptions_total",
          "succes": "vllm:request_success_total", "spec_brouillons": "vllm:spec_decode_num_drafts_total",
          "spec_proposes": "vllm:spec_decode_num_draft_tokens_total", "spec_acceptes": "vllm:spec_decode_num_accepted_tokens_total"}
CHAMPS_SMI = "timestamp,utilization.gpu,utilization.memory,power.draw,clocks.sm,memory.used,temperature.gpu"
# (protocole v10, § 4) en plus, APRÈS les colonnes d'avant (les lecteurs lisent par position) : la fréquence mémoire, la
# limite de puissance, la température mémoire et les raisons de ralentissement ; essayées une fois au lancement : un
# pilote qui en refuse une garde les colonnes d'avant (jamais de relevé perdu)
CHAMPS_SMI_V10 = CHAMPS_SMI + (",clocks.mem,power.limit,temperature.memory,clocks_event_reasons.active,clocks_event_reasons.sw_power_cap,"
                               "clocks_event_reasons.hw_slowdown,clocks_event_reasons.hw_thermal_slowdown,"
                               "clocks_event_reasons.hw_power_brake_slowdown,clocks_event_reasons.sw_thermal_slowdown")
_BORNE = re.compile(r'le="([^"]+)"')


def lire_histos(texte: str) -> tuple[dict, dict]:
    """Les histogrammes de HISTOS d'un /metrics, sommés sur les étiquettes : ({nom: [somme, nombre, [cumuls]]},
    {nom: [bornes]}) ; les bornes dans l'ordre croissant, +Inf compris (écrite « inf »)."""
    voulus = {v: k for k, v in HISTOS.items()}
    acc: dict[str, dict] = {}
    for l in texte.splitlines():
        if not l.startswith("vllm:") or " " not in l:
            continue
        nom, val = l.rsplit(" ", 1)
        base = nom.split("{")[0]
        for suf in ("_sum", "_count", "_bucket"):
            if base.endswith(suf) and base[: -len(suf)] in voulus:
                e = acc.setdefault(voulus[base[: -len(suf)]], {"sum": 0.0, "count": 0.0, "b": {}})
                try:
                    v = float(val)
                except ValueError:
                    break
                if suf == "_bucket":
                    m = _BORNE.search(nom)
                    if m:
                        b = float("inf") if m.group(1) == "+Inf" else float(m.group(1))
                        e["b"][b] = e["b"].get(b, 0.0) + v
                else:
                    e[suf[1:]] += v
                break
    h, bornes = {}, {}
    for k, e in acc.items():
        bs = sorted(e["b"])
        bornes[k] = [("inf" if b == float("inf") else b) for b in bs]
        h[k] = [round(e["sum"], 6), e["count"], [e["b"][b] for b in bs]]
    return h, bornes


def lire_jauges(texte: str) -> dict:
    v = lire_prometheus(texte)
    return {k: v[n] for k, n in JAUGES.items() if n in v}


def ecrire_brut(chemin: str, t: float, i: int, texte: str) -> None:
    import gzip
    with gzip.open(chemin, "at") as f:
        f.write(f"# t={t:.3f} i={i}\n{texte.rstrip()}\n")


def lire_brut(chemin: str):
    """Les relevés bruts d'un fichier metrics-brut-i<k>.prom.gz : (t, i, texte) dans l'ordre."""
    import gzip
    t = i = None
    lignes: list[str] = []
    with gzip.open(chemin, "rt") as f:
        for l in f:
            if l.startswith("# t="):
                if t is not None:
                    yield t, i, "".join(lignes)
                x = dict(m.split("=") for m in l[2:].split())
                t, i, lignes = float(x["t"]), int(x["i"]), []
            else:
                lignes.append(l)
    if t is not None:
        yield t, i, "".join(lignes)


def _get(url: str, timeout: float = 3.0) -> str:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode(errors="replace")


# ------------------------------------------------------------------------------------------- py-spy
def resume_raw(chemin: str, taux: float, duree: float, n: int = 25) -> dict:
    """Le résumé d'un échantillon py-spy au format « raw » (une pile par ligne : « cadre;cadre;… nombre », la plus
    profonde à droite ; avec --threads, le premier cadre est le fil) : les fonctions les plus vues en propre (dernier
    cadre) et en cumulé, et la part du temps de chaque fil hors attente (échantillons / (taux × durée) : py-spy sans
    --idle ne compte que les fils qui tournent)."""
    propre, cumul, fils = collections.Counter(), collections.Counter(), collections.Counter()
    total = feuille_native = 0
    for l in open(chemin, errors="replace"):
        l = l.rstrip("\n")
        if not l or " " not in l:
            continue
        pile, nb = l.rsplit(" ", 1)
        try:
            nb = int(nb)
        except ValueError:
            continue
        cadres = pile.split(";")
        total += nb
        while cadres and cadres[0].startswith("process "):
            cadres = cadres[1:]
        if cadres and cadres[0].startswith("thread "):
            fils[cadres[0]] += nb
            cadres = cadres[1:]
        if not cadres:
            continue
        propre[cadres[-1]] += nb
        if ".py:" not in cadres[-1]:   # py-spy --native : le cadre propre est du code natif (bibliothèque, pas un .py)
            feuille_native += nb
        for c in set(cadres):
            cumul[c] += nb
    attendu = taux * duree
    return {"echantillons": total, "attendus_par_fil": attendu, "feuille_native": feuille_native,
            "propre": [[c, x, round(x / total, 4)] for c, x in propre.most_common(n)] if total else [],
            "cumule": [[c, x, round(x / total, 4)] for c, x in cumul.most_common(n)] if total else [],
            "fils": {f: round(x / attendu, 3) for f, x in fils.most_common(12)} if attendu else {}}


def flammes_svg(chemin_raw: str, sortie: str, titre: str = "", largeur: int = 1400, haut_cadre: int = 16,
                min_part: float = 0.002) -> None:
    """Un graphe en flammes SVG (racine en bas) à partir d'un échantillon « raw » de py-spy, sans outil externe."""
    arbre: dict = {"n": 0, "e": {}}
    for l in open(chemin_raw, errors="replace"):
        l = l.rstrip("\n")
        if " " not in l:
            continue
        pile, nb = l.rsplit(" ", 1)
        try:
            nb = int(nb)
        except ValueError:
            continue
        noeud = arbre
        noeud["n"] += nb
        for c in pile.split(";"):
            noeud = noeud["e"].setdefault(c, {"n": 0, "e": {}})
            noeud["n"] += nb
    total = arbre["n"] or 1
    rects = []

    def profondeur(nd):
        return 1 + max((profondeur(x) for x in nd["e"].values()), default=0)

    prof = profondeur(arbre)
    hauteur = (prof + 2) * haut_cadre

    def poser(nd, x, niveau):
        for nom, enf in sorted(nd["e"].items()):
            w = enf["n"] / total * largeur
            if enf["n"] / total >= min_part:
                rects.append((x, hauteur - (niveau + 2) * haut_cadre, w, nom, enf["n"]))
                poser(enf, x, niveau + 1)
            x += w

    poser(arbre, 0.0, 0)

    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    with open(sortie, "w") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" font-family="monospace" font-size="11">\n')
        f.write(f'<text x="4" y="12">{esc(titre)} ({total} échantillons)</text>\n')
        for x, y, w, nom, n in rects:
            teinte = 20 + (hash(nom) % 40)
            f.write(f'<g><title>{esc(nom)} : {n} ({100 * n / total:.1f} %)</title><rect x="{x:.1f}" y="{y}" width="{max(w - 0.5, 0.1):.1f}" '
                    f'height="{haut_cadre - 1}" fill="hsl({teinte},80%,60%)"/>')
            if w > 40:
                f.write(f'<text x="{x + 2:.1f}" y="{y + haut_cadre - 4}">{esc(nom[: int(w / 7)])}</text>')
            f.write("</g>\n")
        f.write("</svg>\n")


class Collecte:
    def __init__(self, a):
        self.a = a
        self.s = a.sortie
        os.makedirs(os.path.join(self.s, "pyspy"), exist_ok=True)
        self.fichiers = {}
        self.cibles_mtime = None
        self.cibles: dict = {}
        self.arbre: ArbreProcessus | None = None
        self.autres: dict[str, int] = {}
        self.autres_vu = 0.0
        self.bornes_ecrites = set()
        self.brut_vu: dict[int, float] = {}
        self.arret = threading.Event()
        self.enfants: list[subprocess.Popen] = []
        self.verrou_pyspy = threading.Lock()
        self.pyspy_dernier = time.time()
        self.moi = None

    def ecrire(self, nom: str, d: dict) -> None:
        f = self.fichiers.get(nom)
        if f is None:
            f = self.fichiers[nom] = open(os.path.join(self.s, nom), "a", buffering=1)
        f.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")

    # ---------------------------------------------------------------- cibles (réécrites à chaque mise en service)
    def lire_cibles(self) -> None:
        c = self.a.cibles
        try:
            m = os.path.getmtime(c)
        except OSError:
            return
        if m == self.cibles_mtime:
            return
        try:
            self.cibles = json.load(open(c))
        except (OSError, ValueError):
            return
        self.cibles_mtime = m
        racines = {k: v for k, v in (self.cibles.get("racines") or {}).items() if v}
        self.arbre = ArbreProcessus(racines, fils=True, refaire_s=15)
        self.ecrire("evenements.jsonl", {"t": round(time.time(), 3), "evenement": "cibles", **self.cibles})

    def chercher_autres(self) -> None:
        """Les générateurs (charge.moteur, charge.calme), le serveur d'outils et la collecte : toutes les 10 s."""
        import psutil
        if time.monotonic() - self.autres_vu < 10:
            return
        self.autres_vu = time.monotonic()
        d = {"collecte": os.getpid()}
        k = collections.Counter()
        for p in psutil.process_iter(["pid", "cmdline"]):
            cmd = " ".join(p.info.get("cmdline") or [])
            for motif, nom in (("charge.moteur", "generateur"), ("charge.calme", "generateur"), ("mcp_banque.serveur", "outils")):
                if motif in cmd and "charge.collecte" not in cmd:
                    k[nom] += 1
                    d[nom + ("" if k[nom] == 1 else f"_{k[nom]}")] = p.info["pid"]
        if d != self.autres:
            self.autres = d
            self.arbre_autres = ArbreProcessus(d, fils=False, refaire_s=10)

    # ---------------------------------------------------------------- chaque seconde
    def releve_processus(self) -> None:
        import psutil
        t = time.time()
        procs = []
        for arbre in (self.arbre, getattr(self, "arbre_autres", None)):
            if arbre is not None:
                try:
                    procs += arbre.releve()
                except Exception as e:  # noqa: BLE001
                    procs.append({"erreur": repr(e)[:120]})
        par = psutil.cpu_percent(percpu=True)
        machine = {"cpu_pc": round(sum(par) / max(len(par), 1), 1), "coeurs": len(par),
                   "coeurs_sup_90": sum(1 for x in par if x > 90)}
        self.ecrire("processus.jsonl", {"t": round(t, 3), "etiquette": self.cibles.get("etiquette"), "procs": procs, "machine": machine})

    def releve_instances(self) -> None:
        t = time.time()
        for i, url in enumerate(self.cibles.get("instances") or [], 1):
            try:
                texte = _get(url.rstrip("/") + "/metrics")
            except Exception as e:  # noqa: BLE001
                self.ecrire("instances.jsonl", {"t": round(t, 3), "i": i, "erreur": repr(e)[:120]})
                continue
            if t - self.brut_vu.get(i, 0.0) >= self.a.brut_s and self.lourd_permis(4 * len(texte)):
                self.brut_vu[i] = t
                ecrire_brut(os.path.join(self.s, f"metrics-brut-i{i}.prom.gz"), t, i, texte)
            h, bornes = lire_histos(texte)
            neuves = {k: v for k, v in bornes.items() if k not in self.bornes_ecrites}
            if neuves:
                self.bornes_ecrites |= set(neuves)
                b = os.path.join(self.s, "bornes.json")
                tout = json.load(open(b)) if os.path.exists(b) else {}
                tout.update(neuves)
                json.dump(tout, open(b, "w"))
            self.ecrire("instances.jsonl", {"t": round(t, 3), "i": i, "etiquette": self.cibles.get("etiquette"),
                                            "g": lire_jauges(texte), "h": h})
        r = self.cibles.get("routeur")
        if r:
            try:
                self.ecrire("routeur.jsonl", {"t": round(t, 3), **json.loads(_get(r.rstrip("/") + "/routeur"))})
            except Exception:  # noqa: BLE001
                pass

    # ---------------------------------------------------------------- carte
    def lancer_carte(self) -> None:
        if self.a.carte != "nvidia-smi" or not shutil.which("nvidia-smi"):
            self.ecrire("evenements.jsonl", {"t": round(time.time(), 3), "evenement": "carte", "note": f"pas de relevé de la carte ({self.a.carte})"})
            return
        champs = CHAMPS_SMI
        try:
            if subprocess.run(["nvidia-smi", f"--query-gpu={CHAMPS_SMI_V10}", "--format=csv,noheader,nounits"], capture_output=True,
                              timeout=20).returncode == 0:
                champs = CHAMPS_SMI_V10
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.ecrire("evenements.jsonl", {"t": round(time.time(), 3), "evenement": "carte", "champs_smi": champs})
        f = open(os.path.join(self.s, "gpu-smi.csv"), "a")
        f.write("# " + champs + "\n")
        f.flush()
        self.enfants.append(subprocess.Popen(["nvidia-smi", f"--query-gpu={champs}", "--format=csv,noheader,nounits",
                                              f"-lms={self.a.smi_ms}"], stdout=f, stderr=subprocess.DEVNULL))
        if shutil.which("dcgmi"):
            p = subprocess.Popen(["dcgmi", "dmon", "-e", "1002,1003,1004,1005", "-d", str(self.a.smi_ms)],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            self.enfants.append(p)

            def lire():
                for ligne in p.stdout:
                    m = ligne.split()
                    if len(m) >= 6 and m[0].startswith("GPU"):
                        try:
                            sm, occ, tens, dram = (float(x) for x in m[-4:])
                        except ValueError:
                            continue
                        self.ecrire("gpu-dcgm.jsonl", {"t": round(time.time(), 3), "sm_actifs": sm, "occupation": occ,
                                                       "tenseurs": tens, "dram": dram})
            threading.Thread(target=lire, daemon=True).start()

    # ---------------------------------------------------------------- py-spy
    def cibles_pyspy(self, roles) -> list[tuple[str, int]]:
        if self.arbre is None:
            return []
        out = []
        for etiquette, q in self.arbre.suivis:
            if etiquette["role"] in roles:
                out.append((etiquette["nom"], q.pid))
        return out

    def pyspy(self, duree: float, etiquette: str, roles=("moteur",), dump: bool = False, natif=()) -> None:
        """natif : les rôles échantillonnés avec --native (piles natives : Python ou bibliothèque ?) ; py-spy doit alors
        suspendre le processus à chaque échantillon (pas de --nonblocking) : le taux est divisé par 2,5."""
        exe = self.a.pyspy
        if not exe or not (os.path.exists(exe) or shutil.which(exe)):
            return
        with self.verrou_pyspy:
            cibles = self.cibles_pyspy(roles)
            if not cibles:
                return
            t0 = time.time()
            base = os.path.join(self.s, "pyspy", f"{time.strftime('%H%M%S', time.gmtime(t0))}-{etiquette}")
            procs = []
            for nom, pid in cibles:
                role = next((e["role"] for e, q in self.arbre.suivis if q.pid == pid), "")
                if dump:
                    # la pile du frontal et du moteur avec --native (analyse v9 § 8 point 5) : un fil à 100 %, dans quoi ?
                    try:
                        out = subprocess.run([exe, "dump", "--pid", str(pid)] + (["--native"] if role in ("moteur", "api") else []),
                                             capture_output=True, text=True, timeout=30)
                        open(f"{base}-{nom}.dump.txt", "w").write(out.stdout + out.stderr)
                    except Exception as e:  # noqa: BLE001
                        open(f"{base}-{nom}.dump.txt", "w").write(repr(e))
                nat = role in natif
                taux = max(1, int(self.a.pyspy_taux / 2.5)) if nat else self.a.pyspy_taux
                args = [exe, "record", "--pid", str(pid), "--duration", str(int(duree)), "--rate", str(taux),
                        "--format", "raw", "--threads"] + (["--native"] if nat else ["--nonblocking"]) + ["-o", f"{base}-{nom}.raw"]
                procs.append((nom, pid, subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=open(f"{base}-{nom}.log", "w")), nat, taux))
            for nom, pid, p, nat, taux in procs:
                try:
                    p.wait(timeout=duree + 60)
                except subprocess.TimeoutExpired:
                    p.kill()
                raw = f"{base}-{nom}.raw"
                d = {"t0": round(t0, 3), "t1": round(time.time(), 3), "etiquette": etiquette, "cible": nom, "pid": pid,
                     "duree_s": duree, "taux": taux, "natif": nat, "code": p.returncode, "fichier": os.path.basename(raw)}
                if os.path.exists(raw) and os.path.getsize(raw) > 0:
                    try:
                        d["resume"] = resume_raw(raw, taux, duree)
                        flammes_svg(raw, raw[:-4] + ".svg", f"{nom} (pid {pid}) {etiquette}")
                    except Exception as e:  # noqa: BLE001
                        d["erreur"] = repr(e)[:200]
                else:
                    d["erreur"] = (open(f"{base}-{nom}.log").read()[-300:] or "échantillon vide")
                self.ecrire("pyspy.jsonl", d)
                self.a_copier([f"{base}-{nom}{x}" for x in (".raw", ".svg", ".dump.txt", ".log")])
            self.pyspy_dernier = time.time()

    def a_copier(self, chemins) -> None:
        """--file-copie : les artefacts lourds mis en file de copie dès qu'ils sont produits (le Mac les tire d'abord)."""
        if not self.a.file_copie:
            return
        import shutil
        racine = os.path.dirname(os.path.abspath(self.a.file_copie))
        with open(self.a.file_copie, "a") as f:
            for c in chemins:
                if os.path.exists(c):
                    r = os.path.relpath(os.path.abspath(c), racine)
                    fige = os.path.join(racine, "envoi", r)     # l'instantané figé (cinquième relecture de Sol)
                    os.makedirs(os.path.dirname(fige), exist_ok=True)
                    shutil.copy2(c, fige + ".tmp")
                    os.replace(fige + ".tmp", fige)
                    f.write(os.path.join("envoi", r) + "\n")

    def lourd_permis(self, octets: int) -> bool:
        """Le plafond du trafic montant (quatrième relecture de Sol) : compté (par le Mac) + séance (réservée pour l'archive)
        + 2 × cette écriture ≤ plafond ; la taille de la séance relue au plus une fois par minute."""
        if not self.a.plafond_octets or not self.a.seance_racine:
            return True
        t = time.time()
        if t - getattr(self, "_seance_vue", 0) > 60:
            self._seance_vue, tot = t, 0
            for d_, _, fs in os.walk(self.a.seance_racine):
                for f in fs:
                    try:
                        tot += os.path.getsize(os.path.join(d_, f))
                    except OSError:
                        pass
            self._seance_octets = tot
        try:
            compte = int(open(self.a.trafic_fichier).read().strip() or 0)
        except (OSError, ValueError):
            compte = 0
        ok = compte + self._seance_octets + 2 * octets <= self.a.plafond_octets
        if not ok and not getattr(self, "_refus_dit", False):
            self._refus_dit = True
            self.ecrire("evenements.jsonl", {"t": round(t, 3), "evenement": "plafond de trafic : écritures lourdes refusées",
                                              "compte": compte, "seance": self._seance_octets})
        return ok

    def boucle_pyspy(self) -> None:
        while not self.arret.is_set():
            dem = os.path.join(self.s, "demande-pyspy.json")
            if os.path.exists(dem):
                try:
                    d = json.load(open(dem))
                except ValueError:
                    d = {}
                os.remove(dem)
                if not self.lourd_permis(50 * 10 ** 6):
                    self.ecrire("evenements.jsonl", {"t": round(time.time(), 3), "evenement": "py-spy refusé (plafond de trafic)"})
                    continue
                self.pyspy(float(d.get("duree_s", 60)), d.get("etiquette", "demande"), tuple(d.get("cibles", ["moteur", "api"])), dump=True,
                           natif=tuple(d.get("natif", [])))
            elif self.a.pyspy_periode_s > 0 and time.time() - self.pyspy_dernier > self.a.pyspy_periode_s \
                    and self.lourd_permis(20 * 10 ** 6):
                self.pyspy(self.a.pyspy_duree_s, "periodique")
            self.arret.wait(1)

    # ---------------------------------------------------------------- ce que coûte la collecte
    def cout(self) -> None:
        import psutil
        if self.moi is None:
            self.moi = psutil.Process()
            self.moi_prec = None
        t = time.monotonic()
        try:
            c = self.moi.cpu_times()
            enfants = {}
            for q in self.moi.children(recursive=True):
                try:
                    ct = q.cpu_times()
                    enfants[q.name()] = enfants.get(q.name(), 0.0) + ct.user + ct.system
                except psutil.Error:
                    pass
            v = (t, c.user + c.system, enfants)
            if self.moi_prec:
                t0, v0, e0 = self.moi_prec
                dt = t - t0
                self.ecrire("cout.jsonl", {"t": round(time.time(), 3), "cpu_collecte_pc": round(100 * (v[1] - v0) / dt, 2),
                                           "cpu_enfants_pc": {k: round(100 * (x - e0.get(k, 0.0)) / dt, 2) for k, x in enfants.items()},
                                           "rss_mio": round(self.moi.memory_info().rss / 2**20, 1)})
            self.moi_prec = v
        except psutil.Error:
            pass
        # le quota CPU du conteneur et ses bridages (cgroup v2 : cpu.max, cpu.stat)
        d = {"t": round(time.time(), 3)}
        try:
            for l in open("/sys/fs/cgroup/cpu.stat"):
                k, x = l.split()
                if k in ("nr_periods", "nr_throttled", "throttled_usec", "usage_usec"):
                    d[k] = int(x)
            q, per = open("/sys/fs/cgroup/cpu.max").read().split()
            d["quota_coeurs"] = None if q == "max" else round(int(q) / int(per), 2)
            self.ecrire("cgroup.jsonl", d)
        except (OSError, ValueError):
            pass

    def tourner(self) -> None:
        self.lancer_carte()
        threading.Thread(target=self.boucle_pyspy, daemon=True).start()
        prochain, k = time.monotonic(), 0
        while not self.arret.is_set() and not (self.a.arret and os.path.exists(self.a.arret)):
            self.lire_cibles()
            self.chercher_autres()
            self.releve_processus()
            if k % max(1, int(self.a.metriques_s)) == 0:
                self.releve_instances()
            if k % 10 == 0:
                self.cout()
            k += 1
            prochain += 1.0
            self.arret.wait(max(0.0, prochain - time.monotonic()))
        self.arreter()

    def arreter(self, *_):
        self.arret.set()
        for p in self.enfants:
            if p.poll() is None:
                p.terminate()


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--sortie", required=True)
    a.add_argument("--cibles", required=True, help="cibles.json : {racines: {nom: pid}, instances: [url], routeur: url, etiquette}")
    a.add_argument("--arret", default="", help="fichier dont la présence arrête la collecte")
    a.add_argument("--carte", default="nvidia-smi", choices=["nvidia-smi", "simulee"])
    a.add_argument("--smi-ms", type=int, default=100)
    a.add_argument("--metriques-s", type=float, default=2)
    a.add_argument("--brut-s", type=float, default=5, help="le /metrics brut de chaque instance, compressé, toutes les N s")
    a.add_argument("--pyspy", default="", help="chemin de py-spy (vide : pas de py-spy)")
    a.add_argument("--pyspy-periode-s", type=float, default=300)
    a.add_argument("--pyspy-duree-s", type=float, default=20)
    a.add_argument("--pyspy-taux", type=int, default=50)
    a.add_argument("--trafic-fichier", default="", help="le compte du trafic montant écrit par le Mac (octets)")
    a.add_argument("--seance-racine", default="", help="le dossier de la séance (sa taille est réservée pour l'archive)")
    a.add_argument("--plafond-octets", type=int, default=0, help="le plafond du trafic montant ; 0 : sans plafond")
    a.add_argument("--file-copie", default="", help="la file de copie de la séance (une ligne par fichier, relative à son dossier)")
    x = a.parse_args()
    c = Collecte(x)
    signal.signal(signal.SIGTERM, lambda *_: c.arret.set())
    c.tourner()


if __name__ == "__main__":
    main()
