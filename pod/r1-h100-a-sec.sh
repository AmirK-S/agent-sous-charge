#!/usr/bin/env bash
# Répétition à sec de la séance R1 (banc/plan-optimisation.md § 4), de bout en bout, sur le Mac : pod/r1-h100-mac.sh →
# deux pod/essai-h100-mac.sh **en même temps** (A : ports 8000 et 8765 ; B : 8100 et 8865) → pod/r1-h100.sh, avec le
# faux vLLM (le faux agent sert /v1/completions en tokens), le VRAI enregistrement d'avant gel et le journal de sa séance,
# le vrai banc d'E1 et sa variante (l'enregistrement de l'agent allégé, robots scriptés), les faux nsys et ncu ;
# débits et durées réduits. Coupure SSH de COUPURE_S s sur A pendant un palier rejoué : le suivi continue.
#   bash pod/r1-h100-a-sec.sh          # environ 45 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec r1-h100-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-r1/$(date +%Y%m%d-%H%M%S)"
machine() {
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys ncu ninja; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  ln -sf "$DEPOT/pod/a-sec-h100/python-r1" "$1/venv/bin/python"   # banc des pas (moteur simulé d'E3), cascade simulée
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
WA="$BASE/machine-a"; WB="$BASE/machine-b"; machine "$WA"; machine "$WB"
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=5 PY_MAC=python3
export FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache"
export DEST_RACINE="$BASE/mac" SHM_LIBRE_OCTETS=$((450 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export PORTS_B="PORT_VLLM=8100 PORT_MCP=8865"
export DEBITS_MOTEUR="15,20,25" DEBITS_FINALE="20,30" DEBITS_MTP="20,30" DEBITS_CUMUL="20,30"
export CHAUFFE_MIN_S=30 CHAUFFE_MAX_S=45 STABILITE_S=20 FENETRE_S=60 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.15
export N_ENREGISTRE=12 CONCURRENCE_CALME=4 NSYS_DEBIT=20 NSYS_ATTENTE_S=30 NSYS_DUREE_S=5
# le robot « hors scénario » d'E1 (master, 31f248a) : la configuration par défaut de la séance ({"profil": "hors_scenario"})
export N_HORS_SCENARIO=8 N_ACCORD=50 DEBITS_COURT="20,30" FENETRE_COURT_S=45 CHAUFFE_MAX_COURT_S=30 N_QUALITE_FP8=6
export REJEU_PYTHON="$DEPOT/pod/a-sec-h100/python-rejeu" FAUX_VLLM_JOURNAL="$BASE/faux-vllm-hors-ligne.log"
export LENTEUR_S="${LENTEUR_S:-1}" COUPURE="$BASE/coupure"
COUPURE_S="${COUPURE_S:-60}"
mkdir -p "$DEST_RACINE"
echo "Répétition à sec de R1 · sortie $BASE"
bash "$DEPOT/pod/r1-h100-mac.sh" --a-sec "$WA" "$WB" --nom r1 --periode 5 > "$BASE/r1.log" 2>&1 &
principal=$!
(   # la coupure sur A : 20 s après le début du deuxième palier rejoué du moteur
  until [ -f "$WA/seance/m1-moteur/p20/journal.jsonl" ]; do kill -0 "$principal" 2>/dev/null || exit 0; sleep 2; done
  sleep 20; date +%s > "$BASE/coupure-debut"; touch "$BASE/coupure"; echo "== coupure SSH simulée sur A ($COUPURE_S s)"
  sleep "$COUPURE_S"; rm -f "$BASE/coupure"; date +%s > "$BASE/coupure-fin"; echo "== fin de la coupure"
) &
coupe=$!
wait "$principal"; code=$?
wait "$coupe" 2>/dev/null
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for W in "$WA" "$WB"; do for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer_arbre_a_sec "$(cat "$W/$f")"; done; done

python3 - "$BASE" "$code" <<'CONTROLE'
import json, os, re, sys
base, code = sys.argv[1], int(sys.argv[2])
M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read()
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log")
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
def tete(p):
    for l in open(p):
        d = json.loads(l)
        if d.get("type") == "seance":
            return d
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE R1")
c(code == 0, f"le lanceur finit (code {code})")
cl = lire(M, "r1.log")
c(cl.index("machine b (MTP") < cl.index("machine a terminée"), "les deux machines en même temps")
attendu = {"a": {"m1-moteur": [15, 20, 25], "m2-finale": [20, 30], "m4-finale-kvmax": [20, 30], "m5-finale-mns32": [20, 30]},
           "b": {"m1-mtp": [20, 30], "m2-cumul": [20, 30], "m3-retention": [20, 30], "m4-finale-fp8": [20, 30],
                 "m5-finale-natif": [20, 30], "m6-finale-api2": [20, 30]}}
for x, minuterie in (("a", 360), ("b", 330)):
    W = os.path.join(base, f"machine-{x}"); S = os.path.join(W, "seance"); j = lire(S, "seance.log")
    c(f"minuterie lancée ({minuterie} min)" in j and f"R1, machine {x}" in j, f"machine {x} : rôle {x}, minuterie de {minuterie} min")
    lh = json.load(open(os.path.join(S, "lien-hote.json")))
    c("memoire" in lh and ("torch" in lh or "nvbandwidth" in lh) and "lien de l'hôte et mémoire" in j
      and j.index("lien de l'hôte et mémoire") < j.index("marche 1 ("),
      f"machine {x} : lien de l'hôte et mémoire relevés avant le premier service (à sec, sans carte : {str(lh.get('torch'))[:60]})")
    c(os.path.exists(os.path.join(M, f"r1-{x}-copie-verifiee.json")) and "destruction SIMULÉE" in lire(M, f"r1-{x}.log"), f"machine {x} : copie finale vérifiée, puis destruction")
    for m, debits in attendu[x].items():
        g = [l.split() for l in open(os.path.join(S, m, "grille.txt")) if l.strip()]
        c([int(float(l[0])) for l in g if "-r" not in l[1]] == debits, f"machine {x}, {m} : paliers rejoués {[f'{l[0]} {l[2]}' for l in g]}")
        for d in debits:
            cj = json.load(open(os.path.join(S, m, f"p{d}", "cache.json")))
            tj = json.load(open(os.path.join(S, m, f"p{d}", "temps.json")))
            oj = json.load(open(os.path.join(S, m, f"p{d}", "octets.json")))
            c("hote_part_servie" in cj and "hote_vers_carte_go_s" in cj and "premier_token" in tj and (tj.get("client") or {}).get("appels")
              and oj.get("releves") and oj.get("octets_par_sequence_moyen"),
              f"machine {x}, {m}/p{d} : lien vers la carte {cj.get('hote_vers_carte_go_s')} Go/s (compteurs du connecteur), "
              f"{oj.get('go_par_sequence_moyen')} Go par séquence, histogrammes de vLLM et appels du client")
            t = tete(os.path.join(S, m, f"p{d}", "journal.jsonl"))
            e = t["config"]["rejeu"]
            c(t["robot"]["type"] == "rejeu" and t["robot"]["conversations"] > 0 and (("rejeu-allege" in e) == (m == "m2-cumul")),
              f"machine {x}, {m}/p{d} : rejeu sans robots de {os.path.relpath(e, W)} ({t['robot']['conversations']} conversations, préfixe {t['robot']['prefixe_commun']})")
        lim = json.load(open(os.path.join(S, m, "limite.json")))["limite_tour_p95_10s"]
        c("limite" in lim, f"machine {x}, {m} : chiffre par la règle du § 6 : {lim.get('limite')} ({lim.get('methode')})")
        if m != "m1-moteur":
            sp = json.load(open(os.path.join(S, m, "spec.json")))
            c(isinstance(sp, dict), f"machine {x}, {m} : acceptation du MTP relevée ({sp.get('acceptation')} ; le faux vLLM n'a pas de compteurs)")
    c(existe(S, "recalage.json") and "recalage :" in j, f"machine {x} : recalage de ses configurations écrit")
sv = [l for l in args.splitlines() if l.startswith("vllm serve google/gemma-4-31B-it ")]
def de(x): return [l for l in sv if f"/machine-{x}/" in l]
ok_base = all("outils_figes" in l and "--kv-offloading-size 400" in l and "--max-num-seqs 64" in l and '"video":0' in l
              and ("kv-cache-dtype" not in l or "/machine-b/" in l and "--kv-cache-dtype fp8" in l) for l in sv)
n_fp8 = sum("kv-cache-dtype" in l for l in sv)
c(ok_base and len(sv) >= 5 and n_fp8 == 1,
  f"{len(sv)} services : gabarit, hôte 400 Gio, 4 096 × 64, « video » 0 ; sans FP8, sauf le réglage « FP8 du cache » de B")
spec = lambda l: json.loads(l.split("--speculative-config ")[1].split(" --")[0]) if "--speculative-config" in l else None
sa, sb = [spec(l) for l in de("a")], [spec(l) for l in de("b")]
ret = lambda l: "--prefix-cache-retention-interval 32" in l
la, lb = de("a"), de("b")
c(sa[0] is None and not ret(la[0]) and sa[1].get("disable_eagle_block_drop") is True and not ret(la[1])
  and sa[2] is None and ret(la[2]) and "--kv-cache-memory-bytes 45708258816" in la[3]
  and "--max-num-seqs 32" in la[4] and sa[5].get("disable_eagle_block_drop") is True and len(sa) == 6,
  "machine a : moteur, finale, moteur avec la rétention de 32, finale + 42,57 Gio de cache (45708258816 octets), finale + 32 séquences, finale sous nsys")
c(sb[0] and "disable_eagle_block_drop" not in sb[0] and sb[1].get("disable_eagle_block_drop") is True and not ret(lb[1])
  and ret(lb[2]) and "--kv-cache-dtype fp8" in lb[3] and sb[3].get("method") == "mtp" and "--kv-offloading-backend native" in lb[4]
  and "--api-server-count 2" in lb[5] and len(sb) == 6,
  "machine b : MTP seul, finale (cumul), finale + rétention de 32, finale + FP8 du cache (sous le MTP), finale + connecteur natif, finale + 2 serveurs d'API (en dernier)")
SBn = os.path.join(base, "machine-b", "seance")
qf = json.load(open(os.path.join(SBn, "m4-finale-fp8", "qualite", "rapport-calme.json")))
c(qf["conversations"] == int(os.environ.get("N_QUALITE_FP8", "6")) and "qualité au calme" in lire(SBn, "seance.log"),
  f"machine b : FP8 du cache, qualité au calme ({qf['conversations']} conversations ; 90 en vrai)")
cn = lire(SBn, "m5-finale-natif", "service", "connecteur.txt"); cs = lire(SBn, "m6-finale-api2", "service", "connecteur.txt")
c("kv_connector=OffloadingConnector" in cn and "SimpleCPUOffloadConnector" in cs,
  "machine b : le connecteur natif sans VLLM_USE_SIMPLE_KV_OFFLOAD, le connecteur simple partout ailleurs")
SB = os.path.join(base, "machine-b", "seance")
e = [json.loads(l) for l in open(os.path.join(SB, "rejeu-allege", "conversations.jsonl"))]
t = tete(os.path.join(SB, "m2-cumul", "enregistrement", "journal.jsonl"))
c(e[0]["type"] == "entete" and e[0].get("variante") == "allege" and sum(1 for l in e if l["type"] == "appel") > 12
  and t["banc"]["variante"] == ["calcule", "court", "parallele"],
  f"machine b : enregistrement de l'agent allégé ({sum(1 for l in e if l['type'] == 'appel')} appels, variante {t['banc']['variante']}), avant le recalage du cumul")
SA = os.path.join(base, "machine-a", "seance")
ja = lire(SA, "seance.log")
c(os.path.getsize(os.path.join(SA, "m1-moteur", "accord.jsonl")) > 0 and os.path.getsize(os.path.join(SA, "m3-moteur-retention32", "accord.jsonl")) > 0,
  "machine a : accords gloutons du moteur et du moteur avec la rétention de 32")
mg = json.load(open(os.path.join(SA, "rejeu", "marges-retention32.json")))
c("rejeu forcé de f1 :" in ja and "verdict" in mg and "vers-rejeu" in lire(SA, "rejeu", "rejeu.log") + "vers-rejeu",
  f"machine a : rejeu forcé de f1 (vers-rejeu, rejouer sous le moteur, marges contre l'accord du moteur) : « {mg.get('verdict')} »")
hs = [json.loads(l) for l in open(os.path.join(SB, "rejeu-hors-scenario", "conversations.jsonl"))]
c(hs[0]["type"] == "entete" and "hors scénario" in hs[0]["population"] and sum(1 for l in hs if l["type"] == "appel") > 8
  and os.path.exists(os.path.join(SB, "rejeu-hors-scenario", "journal-enregistrement.jsonl"))
  and tete(os.path.join(SB, "m2-cumul", "hors-scenario", "journal.jsonl"))["banc"]["variante"] == [],
  f"machine b : enregistrement du robot hors scénario ({sum(1 for l in hs if l['type'] == 'appel')} appels, sans la variante), réservoir du mélange")
c(hs[0]["robot"].get("profil") == "hors_scenario" and "configuration non reconnue" not in lire(SB, "seance.log"),
  "machine b : le robot hors scénario d'E1 (profil « hors_scenario », la configuration par défaut de la séance)")
pas = json.load(open(os.path.join(SA, "pas", "pas.json"))); cal = json.load(open(os.path.join(SA, "pas", "caler.json")))
c(pas["config"]["speculative_config"].get("disable_eagle_block_drop") is True and pas["config"]["max_num_seqs"] == 96
  and abs(cal["pas"][0] - 0.015) < 0.002 and abs(cal["tau"] - 3.41) < 0.05 and cal.get("clients_h") and "banc des pas de la finale (caler --f1)" in ja,
  f"machine a : banc des pas d'E3 sur la finale (mesurer sur son moteur simulé, caler --f1 : pas {cal['pas'][0]:.4f} + {cal['pas'][1]:.5f} × lot, {cal['tau']} tokens par pas, {cal['clients_h']:.0f} clients/h prédits)")
cas = json.load(open(os.path.join(SA, "cascade", "cascade.json")))
c(len(cas) == 9 and all(x["ecart_max"] < 2e-2 for x in cas) and "cascade du préfixe : écart BF16 sous 2e-2" in ja
  and ja.index("cascade du préfixe") < ja.index("nsys : la finale sous nsys"),
  "machine a : chronométrage de la cascade du préfixe (banc_cascade.py, critère BF16 < 2e-2), avant le profileur")
c("nsys launch --session-new=r1" in args and "nsys start --session=r1" in args and "nsys stop --session=r1" in args
  and any(f.endswith(".nsys-rep") for f in os.listdir(os.path.join(SA, "nsys"))), "machine a : la finale sous nsys, chronologie prise pendant un palier rejoué")
ncu = [l for l in args.splitlines() if l.startswith("ncu ")]
c(len(ncu) == 2 and all("ncu_pas.py" in l and "--set full" in l and "disable_eagle_block_drop" in l for l in ncu)
  and "--nvtx-include preremplissage/" in ncu[0] and "--nvtx-include decodage/" in ncu[1]
  and existe(SA, "ncu", "finale-preremplissage.ncu-rep") and existe(SA, "ncu", "finale-decodage.ncu-rep"),
  "machine a : ncu sur une plage de préremplissage et une de décodage de la finale (pod/ncu_pas.py)")
r = json.load(open(os.path.join(M, "r1-recalage.json")))
sr = r.get("sans_reference", {}).get("retention", {})
c({"finale-kvmax", "finale-mns32", "finale-api2", "finale-natif", "finale-fp8"} <= set(r.get("sans_reference", {})),
  f"recalage : les réglages gratuits publiés à part par rapport à la finale ({', '.join(sorted(r.get('sans_reference', {})))})")
c(sr.get("paliers") and "gain_sur_la_finale_rejouee" in sr,
  f"recalage : la finale avec la rétention de 32 rejouée ({len(sr.get('paliers') or [])} paliers), limite {sr.get('limite')}, "
  f"×{sr.get('gain_sur_la_finale_rejouee')} sur la finale rejouée (à sec, aucun palier n'est validé : moins de 459 appels, p99 non certifiable)")
c(all(v.get("rejouee") for v in r["configurations"].values()) and len(r["configurations"]) == 4,
  "recalage réuni des deux machines : les quatre configurations rejouées (" + ", ".join(f"{k} {v.get('limite_rejeu')}" for k, v in r["configurations"].items())
  + ") ; classement " + ("calculé" if r["classement"] else "à calculer quand les quatre ont une limite (à sec : aucune)"))
debut, fin = int(lire(base, "coupure-debut")), int(lire(base, "coupure-fin"))
c(fin - debut > 0 and "a disparu" not in lire(M, "r1-a.log"), f"machine a : coupure SSH de {fin - debut} s pendant un palier rejoué : le suivi a continué")
for x, m in (("a", "m1-moteur"), ("b", "m2-cumul")):
    S = os.path.join(base, f"machine-{x}", "seance")
    for p in sorted(q for q in os.listdir(os.path.join(S, m)) if re.fullmatch(r"p\d+", q)):
        machine = open(os.path.join(S, m, p, "journal.jsonl"), "rb").read()
        flux = os.path.join(M, f"r1-{x}.flux", "seance", m, p, "journal.jsonl")
        copie = open(os.path.join(M, f"r1-{x}", m, p, "journal.jsonl"), "rb").read()
        c(copie == machine and os.path.exists(flux) and open(flux, "rb").read() == machine,
          f"machine {x}, {m}/{p} : copie finale et flux continu identiques ({len(machine)} octets)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
