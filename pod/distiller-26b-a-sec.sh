#!/usr/bin/env bash
# Répétition à sec de la distillation (pod/distiller-26b.sh) sur le Mac : faux vLLM (le faux agent), faux hf, vrai banc
# d'E1, robot scripté (aucune API payante), vrais export et contrôles des graines ; entraînement et fusion simulés
# (pod/distiller_26b.py --simuler : vraies données lues et découpées, sorties de même forme). Trois passages :
#   1. refus : GRAINE_DONNEES=2026 arrête la séance avant toute installation et tout service ;
#   2. la séance jusqu'à un échec simulé de l'entraînement (le 31B, sa qualité, les données, l'export sont faits) ;
#   3. la même séance relancée par la commande du Mac (pod/essai-h100-mac.sh --script pod/distiller-26b.sh) : (a) et (b)
#      sautés, puis entraînement, fusion, 26B distillé, témoin, distillé en BF16 (SEUIL_POINTS=200 force ce chemin),
#      résumé, copie finale vérifiée, destruction simulée.
#   bash pod/distiller-26b-a-sec.sh          # quelques minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec distiller-26b-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-distillation/$(date +%Y%m%d-%H%M%S)"
machine() {
  mkdir -p "$1/venv/bin"
  for o in vllm hf ninja; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=0 CARTE=simulee PY_MAC=python3 FAUX_DEPOT="$DEPOT"
export FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache" DEST="$BASE/mac"
export SHM_LIBRE_OCTETS=$((125 * GIO)) MEMOIRE_OCTETS=$((684 * GIO)) DISQUE_LIBRE_GO=300 PERIODE_ACTIF_S=1
export N_DONNEES=18 CONCURRENCE_DONNEES=6 N_QUALITE=12 CONCURRENCE_QUALITE=4 MIN_DONNEES=1 RESERVER=1
export EPOQUES=2 ACCUMULATION=2 SEUIL_POINTS=200 DUREE_MAX_MIN=90 ATTENTE_COPIE_MIN=0
mkdir -p "$DEST"
python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); s.close()' || { echo "Répétition impossible : écoute locale interdite par le bac à sable"; exit 3; }
echo "Répétition à sec de la distillation · sortie $BASE"
nettoyer() { local W="$1" f; for f in minuterie.pid mcp.pid vllm.pid; do [ -f "$W/$f" ] && kill "$(cat "$W/$f")" 2>/dev/null; done; return 0; }

echo "== 1. refus de la graine des qualités"
WR="$BASE/machine-refus"; machine "$WR"
W="$WR" GRAINE_DONNEES=2026 bash "$DEPOT/pod/distiller-26b.sh" > "$BASE/refus.log" 2>&1; echo "code $?" >> "$BASE/refus.log"
nettoyer "$WR"

echo "== 2. la séance, jusqu'à l'échec simulé de l'entraînement"
WA="$BASE/machine-a"; machine "$WA"; touch "$WA/faux-echec-entrainement"
W="$WA" bash "$DEPOT/pod/distiller-26b.sh" > "$BASE/passage-1.log" 2>&1; echo "code $?" >> "$BASE/passage-1.log"
nettoyer "$WA"
mkdir -p "$BASE/apres-passage-1"; cp -R "$WA/seance/etapes" "$BASE/apres-passage-1/"

echo "== 3. relance par la commande du Mac : reprise, puis la fin de la séance"
ATTENTE_COPIE_MIN=2 bash "$DEPOT/pod/essai-h100-mac.sh" --script pod/distiller-26b.sh --a-sec "$WA" --nom distillation --periode 5 \
  > "$BASE/passage-2.log" 2>&1
code=$?
nettoyer "$WA"

python3 - "$BASE" "$code" <<'CONTROLE'
import json, os, sys
base, code = sys.argv[1], int(sys.argv[2])
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
lire = lambda *p: open(os.path.join(base, *p), errors="replace").read()
J = lambda *p: json.load(open(os.path.join(base, *p)))
existe = lambda *p: os.path.exists(os.path.join(base, *p))
lignes = lambda *p: [json.loads(x) for x in open(os.path.join(base, *p)) if x.strip()]
S = os.path.join("machine-a", "seance")
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA DISTILLATION")
r = lire("machine-refus", "seance", "seance.log")
c("ARRÊT : graine des données = 2026" in r and existe("machine-refus", "seance", "FIN")
  and not existe("machine-refus", "seance", "m1-g31") and not existe("machine-refus", "seance", "manifeste.json"),
  "graine des données 2026 refusée avant installation, manifeste et service ; FIN posé")
e1 = set(os.listdir(os.path.join(base, "apres-passage-1", "etapes")))
c("entrainement.echec" in e1 and "m1.fait" in e1 and "m1-export.fait" in e1 and "m1-qualite.fait" in e1
  and "m1-donnees.fait" in e1 and "fusion.fait" not in e1, "passage 1 : (a) et (b) faits, entraînement en échec, rien après")
c(not existe(S, "m2-g26-distille", "service") or "déjà faite" in lire(S, "seance.log"), "passage 1 : aucun 26B servi avant l'entraînement")
j = lire(S, "seance.log")
c("marche 1 (g31) : déjà faite" in j, "passage 2 : la marche du 31B est reprise sans être rejouée")
c(code == 0, f"la commande du Mac finit (code {code})")
etapes = set(os.listdir(os.path.join(base, S, "etapes")))
for e in ("entrainement", "fusion", "m2", "m2-qualite", "m2-prefixe", "m3", "m3-qualite", "m4", "m4-qualite"):
    c(f"{e}.fait" in etapes, f"étape {e} faite")
c(not [x for x in etapes if x.endswith(".echec")], f"aucune étape en échec à la fin ({[x for x in etapes if x.endswith('.echec')]})")
# (a) les deux calmes du 31B : qualité (graine 2026) puis données (graine nouvelle), développement, textes complets
hq = next(x for x in lignes(S, "m1-g31", "qualite", "journal.jsonl") if x["type"] == "seance")
hd = next(x for x in lignes(S, "m1-g31", "donnees", "journal.jsonl") if x["type"] == "seance")
c(hq["graine"] == 2026 and hd["graine"] == 7300101 and hq["config"]["partie"] == hd["config"]["partie"] == "dev"
  and hd["config"]["part_textes"] == 1.0, "31B : qualité graine 2026, données graine 7300101, développement, textes complets")
nd = sum(1 for x in lignes(S, "m1-g31", "donnees", "journal.jsonl") if x["type"] == "conversation")
c(nd == 18 and len(lignes(S, "m1-g31", "donnees", "textes.jsonl")) >= 1, f"31B : {nd} conversations de données jouées, textes écrits")
# (b) l'export
m = J(S, "donnees", "manifeste.json")
res = set(m["taches_reservees"])
d = lignes(S, "donnees", "donnees.jsonl")
c(m["graine_seance"] == 7300101 and len(res) == 6 and m["gardees"] == len(d) >= 1 and not (res & {x["tache"] for x in d}),
  f"export : {m['gardees']} gardées, 6 tâches réservées absentes des données, refus {m['refus']}")
c(all(x["messages"][0]["role"] == "system" and any(p for _, p in x["morceaux"]) for x in d), "export : système reconstruit, au moins une cible par conversation")
# (c), (d)
a = J(S, "entrainement", "adaptateur.json")
c(a.get("simule") and a["pas"] >= 1 and existe(S, "fusion.json"), f"entraînement ({a['pas']} pas) et fusion simulés, fusion.json copié")
# (e), (f) : les services
args = lire("faux-args.log")
serves = [l for l in args.splitlines() if l.startswith("vllm serve ")]
s31 = [l for l in serves if "gemma-4-31B-it " in l]
sd = [l for l in serves if "gemma-4-26B-A4B-distille" in l and "--served-model-name" in l]
sb = [l for l in serves if l.startswith("vllm serve google/gemma-4-26B-A4B-it ")]
c(len(s31) == 1 and "gemma-4-31B-it-assistant" in s31[0] and "--max-num-seqs 64" in s31[0] and "outils_figes" in s31[0]
  and "--kv-offloading-size" not in s31[0], "31B servi une fois : gabarit figé, MTP du 31B, 64 séquences, sans l'hôte")
c(len(sd) == 2 and all("gemma-4-26B-A4B-it-assistant" in l and "--prefix-cache-retention-interval 32" in l and "outils_figes" in l for l in sd)
  and sum("--quantization fp8" in l for l in sd) == 1, "26B distillé servi en FP8 puis en BF16 : son dossier, MTP du 26B, rétention 32, gabarit figé")
c(len(sb) == 1 and "--revision 4d7ae4984b7db7de8f8457170b3f1a419ee76d52" in sb[0], "témoin : le 26B d'origine, révision épinglée")
for k in ("m2-g26-distille", "m3-g26-base", "m4-g26-distille-bf16"):
    q = J(S, k, "qualite", "rapport-calme.json")
    h = next(x for x in lignes(S, k, "qualite", "journal.jsonl") if x["type"] == "seance")
    c(q["conversations"] == 12 and h["graine"] == 2026 and h["config"]["partie"] == "dev"
      and len(lignes(S, k, "qualite", "textes.jsonl")) >= 1, f"{k} : 12 conversations de qualité, graine 2026, textes complets")
hf = [l for l in args.splitlines() if l.startswith("hf download")]
c(any("gemma-4-26B-A4B-it --revision 4d7ae498" in l for l in hf) and any("26B-A4B-it-assistant --revision 6e5aaaf4" in l for l in hf)
  and any("31B-it-assistant --revision 627c5ec1" in l for l in hf), "téléchargements : 26B et ses têtes MTP aux révisions épinglées")
# (g)
r = J(S, "resume.json")
c("verdict" in r and r["distille_26b"].get("conversations") == 12 and r["reference_31b"].get("conversations") == 12
  and r["temoin_26b"] and r["distille_26b_bf16"] and r["ecart_distille_moins_31b"]["taches_reservees"] is not None,
  f"résumé : {r['verdict']}")
c(existe(S, "FIN") and existe("mac", "distillation-copie-verifiee.json"), "FIN, copie finale vérifiée par le Mac, destruction simulée")
print(f"\n{sum(ok)}/{len(ok)} contrôles passent · {base}")
sys.exit(0 if all(ok) else 1)
CONTROLE
