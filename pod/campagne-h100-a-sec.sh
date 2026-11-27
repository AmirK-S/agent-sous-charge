#!/usr/bin/env bash
# Répétition à sec de la campagne officielle (protocole v8, § 16.5) : les deux machines simulées sur le Mac, **en même
# temps et décalées** (A : référence puis finale, ports 8000 et 8765 ; B : finale puis référence, ports 8100 et 8865 ; B
# part quand A a jugé la capacité des robots pour la somme des deux), les commandes exactes (pod/campagne-h100-mac.sh →
# deux pod/essai-h100-mac.sh → pod/campagne-h100.sh), la configuration finale v8 (morceaux de 512, seuil long 256,
# rétention 32, place 0,97, correctif de l'hôte, MTP avec disable_eagle_block_drop, sans agent allégé), une graine « officielle » tirée pour l'occasion dans un dossier de la répétition, les tâches de
# test, les robots répartis figés, le faux vLLM, le vrai banc d'E1, un faux point d'API pour la capacité des robots
# (bloquante). La référence monte sa grille, la finale la descend. Avant, sept refus : sans graine, avec une mauvaise
# empreinte, avec une graine trop vieille, sans grille de la finale (Mac, puis machine), une machine de 300 Gio de
# mémoire (B3), et une capacité des robots insuffisante sur A (B jamais lancée).
#   bash pod/campagne-h100-a-sec.sh          # environ 40 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec campagne-h100-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-campagne/$(date +%Y%m%d-%H%M%S)"
machine() {   # machine <dossier> : une machine simulée (faux vllm, hf, nsys)
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
WA="$BASE/machine-a"; WB="$BASE/machine-b"
for W in "$WA" "$WB"; do machine "$W"; done
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=5 PY_MAC=python3 ATTENTE_PAS_S=5
export FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache"
export DEST_RACINE="$BASE/mac" SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
# les grilles et la règle d'arrêt v8 (§ 6, départ au centre) : la référence (5 débits) part de 40, qui tient, et monte
# à 240, qui sature ; la finale (7 débits) part de 250, sature, et descend (240 sature encore, 40 tient)
REFERENCE="grille:30,35,40,240,250"; FINALE="grille:30,40,240,250,260,270,280"
export DEBITS_REFERENCE="$REFERENCE" N_CALME=6 CONCURRENCE=3
# chauffe de 45 à 60 s : le cache du faux agent se remplit encore après 30 s (régime stable rejeté de justesse le 10/11)
export CHAUFFE_MIN_S=45 CHAUFFE_MAX_S=60 STABILITE_S=20 FENETRE_S=90 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.12
export PORTS_B="PORT_VLLM=8100 PORT_MCP=8865"
# la somme des plus hauts paliers des deux machines (250 + 280/min) demande 1,3 × 530/60 × 4,31 = 49,5 appels de robot par seconde
export CAPACITE_PALIERS="10:10,60:10"
export CAPACITE_URL="http://127.0.0.1:8399/v1/chat/completions"
(cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.faux_agent --port 8399 --vitesse 20 --max-seqs 512 \
  --nom faux-robot) > "$BASE.faux-robot.log" 2>&1 &
faux_robot=$!
mkdir -p "$DEST_RACINE"
echo "Répétition à sec de la campagne officielle · sortie $BASE"
campagne() { bash "$DEPOT/pod/campagne-h100-mac.sh" "$@"; }

echo "== refus sans graine"
GRAINES_DIR="$BASE/graines-vide" EMPREINTE_ATTENDUE=x campagne --a-sec "$WA" "$WB" --nom refus-1 --finale "$FINALE" > "$BASE/refus-1.log" 2>&1
echo "code $?" >> "$BASE/refus-1.log"
echo "== tirage de la graine officielle (dossier de la répétition)"
(cd "$DEPOT" && python3 -m charge.calendrier tirer --dossier "$BASE/graines") > "$BASE/tirage.log" 2>&1
E=$(sed -n 's/.*: \([0-9a-f]*\)$/\1/p' "$BASE/tirage.log")
echo "== refus d'une mauvaise empreinte"
GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE=0000 campagne --a-sec "$WA" "$WB" --nom refus-2 --finale "$FINALE" > "$BASE/refus-2.log" 2>&1
echo "code $?" >> "$BASE/refus-2.log"
echo "== refus d'une graine tirée il y a trois jours"
mkdir -p "$BASE/graines-vieille"; cp -p "$BASE/graines/officielle.json" "$BASE/graines-vieille/"
touch -t "$(date -v-3d +%Y%m%d%H%M)" "$BASE/graines-vieille/officielle.json"
GRAINES_DIR="$BASE/graines-vieille" EMPREINTE_ATTENDUE="$E" campagne --a-sec "$WA" "$WB" --nom refus-5 --finale "$FINALE" > "$BASE/refus-5.log" 2>&1
echo "code $?" >> "$BASE/refus-5.log"
echo "== la grille de la finale lue dans le protocole (§ 16.4 bis), puis refus d'un protocole sans elle"
GRAINES_DIR="$BASE/graines-vide" EMPREINTE_ATTENDUE=x campagne --a-sec "$WA" "$WB" --nom lecture > "$BASE/lecture.log" 2>&1
grep -v "^| Campagne | finale" "$DEPOT/banc/PROTOCOLE.md" > "$BASE/protocole-sans-finale.md"
PROTOCOLE="$BASE/protocole-sans-finale.md" GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE="$E" campagne --a-sec "$WA" "$WB" --nom refus-6 > "$BASE/refus-6.log" 2>&1
echo "code $?" >> "$BASE/refus-6.log"
echo "== refus d'une machine de 300 Gio de mémoire de conteneur (B3)"
WC="$BASE/machine-c"; machine "$WC"
GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE="$E" MEMOIRE_OCTETS=$((300 * GIO)) \
  bash "$DEPOT/pod/essai-h100-mac.sh" --script pod/campagne-h100.sh --a-sec "$WC" --nom refus-3 --periode 5 \
  --envoyer "$BASE/graines/officielle.json=graines/officielle.json" --env "DEBITS_FINALE=$FINALE" > "$BASE/refus-3.log" 2>&1
echo "== refus sans grille de la finale, côté machine"
WD="$BASE/machine-d"; machine "$WD"
GRAINES_DIR="$BASE/graines" \
  bash "$DEPOT/pod/essai-h100-mac.sh" --script pod/campagne-h100.sh --a-sec "$WD" --nom refus-4 --periode 5 \
  --envoyer "$BASE/graines/officielle.json=graines/officielle.json" --env "DEBITS_FINALE=A_CALCULER" > "$BASE/refus-4.log" 2>&1
echo "== capacité des robots insuffisante sur A : B n'est jamais lancée"
WE="$BASE/machine-e"; WF="$BASE/machine-f"; machine "$WE"; machine "$WF"
GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE="$E" CAPACITE_PALIERS="5:10" \
  campagne --a-sec "$WE" "$WF" --nom refus-7 --finale "$FINALE" --periode 5 > "$BASE/refus-7.log" 2>&1
echo "code $?" >> "$BASE/refus-7.log"
echo "== la campagne, deux machines en même temps, décalées"
GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE="$E" campagne --a-sec "$WA" "$WB" --nom campagne --finale "$FINALE" --periode 5
code=$?
kill "$faux_robot" 2>/dev/null
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for W in "$WA" "$WB" "$WC" "$WD" "$WE" "$WF"; do for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer_arbre_a_sec "$(cat "$W/$f")"; done; done

python3 - "$BASE" "$E" "$code" "$REFERENCE" "$FINALE" <<'CONTROLE'
import json, os, re, sys
base, E, code, REF, FIN = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read()
args = lire(base, "faux-args.log")
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
def refus(n, motif): t = lire(base, f"refus-{n}.log"); return motif in t and "code 3" in t
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA CAMPAGNE OFFICIELLE")
c(refus(1, "REFUS : pas de graine officielle"), "refus sans graine officielle")
c(refus(2, "REFUS : la graine ("), "refus d'une graine dont l'empreinte n'est pas celle commitée")
c(refus(5, "REFUS : la graine a été tirée il y a"), "refus d'une graine tirée il y a trois jours (au dernier moment : 48 h au plus)")
c("grille de la finale lue dans le protocole (§ 16.4 bis) : grille:174,185,195,205,215,226,236" in lire(base, "lecture.log"),
  "la grille v8 de la finale est lue dans le protocole : 174, 185, 195, 205, 215, 226, 236/min")
c(refus(6, "REFUS : pas de grille de la finale") and not os.path.exists(os.path.join(M, "refus-6-a")),
  "refus d'un protocole sans grille de la finale (et sans --finale), avant toute machine")
c(len(E) >= 12, f"graine tirée dans le dossier de la répétition (jamais celui du Mac), empreinte {E[:16]}…")
c("ARRÊT : machine non conforme pour la campagne" in lire(base, "machine-c", "seance", "seance.log")
  and not os.path.exists(os.path.join(base, "machine-c", "seance", "m1-reference")), "refus d'une machine de 300 Gio de mémoire de conteneur, avant toute marche (B3)")
c("ARRÊT : la grille de la finale n'est pas écrite (DEBITS_FINALE=A_CALCULER" in lire(base, "machine-d", "seance", "seance.log")
  and not os.path.exists(os.path.join(base, "machine-d", "seance", "m1-reference")), "refus sans grille de la finale côté machine, avant tout service")
je = lire(base, "machine-e", "seance", "seance.log")
c("ARRÊT : capacité des robots (somme des deux machines, 530/min) INSUFFISANTE" in je
  and "machine b NON LANCÉE" in lire(M, "refus-7.log") and not os.path.exists(os.path.join(base, "machine-f", "seance"))
  and not os.path.exists(os.path.join(base, "machine-e", "seance", "m1-reference", "p40")),
  "capacité insuffisante sur A : A s'arrête avant tout palier, B n'est jamais lancée")
c(code == 0, f"la campagne finit (code {code})")
def regle(S, m, grille):
    g = [int(x) for x in grille.split(":")[1].split(",")]
    o = [(int(a), e) for a, _, e in (l.split() for l in open(os.path.join(S, m, "grille.txt")) if l.strip())]
    premiers, i = [], 0
    while i < len(o) and (not premiers or o[i][0] not in [x for x, _ in premiers]):
        premiers.append(o[i]); i += 1
    e = dict(premiers); k = (len(g) - 1) // 2; attendu = [g[k]]   # v8 : départ au centre
    if e.get(g[k]) == "rejete":
        sens = "descend"
        for d in reversed(g[:k]):
            attendu.append(d)
            if e.get(d) != "rejete":
                break
    else:
        sens = "monte"
        for d in g[k + 1:]:
            attendu.append(d)
            if e.get(d) == "rejete":
                break
    return [x for x, _ in premiers] == attendu and all(e.get(x) == "instrument" for x, _ in o[i:]), sens, o
cl = lire(M, "campagne.log")
ja, jb = (lire(base, f"machine-{x}", "seance", "seance.log") for x in "ab")
c("capacité des robots jugée suffisante par A" in cl and cl.index("capacité des robots jugée suffisante par A") < cl.index("machine a terminée"),
  "les deux machines en même temps : B lancée sur le verdict de capacité de A, avant la fin de A (§ 6)")
fin_a = os.path.getmtime(os.path.join(base, "machine-a", "seance", "FIN"))
debut_b = min(os.path.getmtime(os.path.join(base, "machine-b", "seance", f)) for f in os.listdir(os.path.join(base, "machine-b", "seance")))
c(debut_b < fin_a, f"recouvrement : B commence {int(fin_a - debut_b)} s avant la fin de A")
c(ja.index("marche 1 (reference)") < ja.index("marche 2 (finale)") and jb.index("marche 2 (finale)") < jb.index("marche 1 (reference)"),
  "décalées : A joue la référence puis la finale, B la finale puis la référence")
def tete(p):
    for l in open(p):
        d = json.loads(l)
        if d.get("type") == "seance":
            return d
sens_ref = {}
for x in ("a", "b"):
    W = os.path.join(base, f"machine-{x}"); S = os.path.join(W, "seance"); j = lire(S, "seance.log")
    c(f"graine officielle « officielle » lue dans {W}/graines, empreinte {E}" in j, f"machine {x} : graine officielle reçue, empreinte vérifiée")
    if x == "a":
        c("capacité des robots (somme des deux machines, 530/min) : suffisante" in j, "machine a : capacité des robots jugée contre 1,3 × (dernier débit de la référence + de la finale), bloquante")
    else:
        c("capacité des robots : mesurée sur l'autre machine, pour la somme des deux (machine_a:suffisante)" in j
          and not os.path.exists(os.path.join(S, "capacite-robots.log")), "machine b : capacité non remesurée (celle de A, pour la somme)")
    c("hôte figé à 400 Gio, connecteur simple" in j and "connecteur simple imposé" in j, f"machine {x} : hôte figé à 400 Gio, connecteur simple imposé (B3)")
    for cle in ("m1-reference", "m2-finale"):
        for sous in sorted(f"{q}/journal.jsonl" for q in os.listdir(os.path.join(S, cle)) if re.fullmatch(r"p\d+(-r\d+)?", q))[:1] + ["calme/journal.jsonl"]:
            t = tete(os.path.join(S, cle, sous))
            cf = t["config"]
            c(t.get("graine") == "officielle" and t.get("empreinte") == E and cf["partie"] == "test"
              and (cf["robot_ia"] or {}).get("fournisseur") == "openai,azure,amazon-bedrock" and t["banc"]["variante"] == [],
              f"machine {x}, {cle}/{sous} : graine officielle, tâches de test, robots répartis, sans agent allégé")
    sv = [l for l in args.splitlines() if l.startswith("vllm serve google/gemma-4-31B-it ") and f"/machine-{x}/" in l]
    ref = [l for l in sv if "--max-num-seqs 32" in l]; fin = [l for l in sv if "--max-num-seqs 64" in l]
    c(len(ref) == 1 and all("tool_chat_template_gemma4.jinja" in l and "kv-offloading" not in l and "speculative" not in l for l in ref),
      f"machine {x} : référence = la recette (gabarit d'origine, 4096 × 32, sans hôte ni MTP)")
    c(len(fin) == 1 and all("outils_figes" in l and "--kv-offloading-size 400" in l and '"video":0' in l and '"method":"mtp"' in l
                             and '"disable_eagle_block_drop":true}' in l and "\\" not in l and "kv-cache-dtype" not in l
                             and "--max-num-batched-tokens 512" in l and "--max-num-batched-tokens 4096" not in l
                             and "--enable-chunked-prefill" in l and "--long-prefill-token-threshold 256" in l
                             and "--prefix-cache-retention-interval 32" in l and "--gpu-memory-utilization 0.97" in l
                             and json.loads(l.split("--speculative-config ")[1].split(" --")[0]).get("disable_eagle_block_drop") is True for l in fin),
      f"machine {x} : finale v8 = gabarit, hôte 400 Gio, 512 × 64, seuil long 256, rétention 32, place 0,97, « video » 0, MTP avec disable_eagle_block_drop, cache BF16")
    c("correctif de l'hôte : simulé" in j, f"machine {x} : correctif de l'hôte appliqué avant la finale (simulé à sec)")
    for cle in ("m1-reference", "m2-finale"):
        q = json.load(open(os.path.join(S, cle, "calme", "rapport-calme.json")))
        c(q["conversations"] == 6, f"machine {x}, {cle} : qualité au calme ({q['conversations']} conversations, N_CALME ; 360 en vrai)")
    for cle in ("m1-reference", "m2-finale"):
        for q in sorted(x for x in os.listdir(os.path.join(S, cle)) if re.fullmatch(r"p\d+(-r\d+)?", x)):
            pr = json.load(open(os.path.join(S, cle, q, "rapport.json")))["paliers"][0]
            c({"robots_a_l_heure", "carte_saine"} <= set(pr["conditions"]) and "ralentissements" in pr["carte"],
              f"machine {x}, {cle}/{q} : conditions du § 7.5 corrigé et du § 7.10 jugées (carte {pr['carte']['bridage_vu']}, robots {pr['conditions']['robots_a_l_heure']})")
            break
    lim = json.load(open(os.path.join(S, "m2-finale", "limite.json")))["limite_tour_p95_10s"]
    c("franchissements" in lim or lim.get("methode", "").startswith(("borne basse", "au moins", "aucun")),
      f"machine {x} : chiffre de la finale par la règle du § 6 : {lim.get('limite')} ({lim.get('methode')})")
    qf = json.load(open(os.path.join(S, "qualite-finale.json")))
    c("par_scenario_finale" in qf and "qualité au calme, finale contre référence" in j,
      f"machine {x} : qualité appariée de la finale contre la référence : {qf.get('ecart_points')} points")
    jr, sr, orr = regle(S, "m1-reference", REF)
    jf, sf, of = regle(S, "m2-finale", FIN)
    sens_ref[x] = sr
    # la finale descend toujours (240/min sature le faux agent) ; la référence monte en général, mais le faux agent est
    # bruité sur des fenêtres de 90 s (régime stable) : la montée est exigée sur l'une au moins des deux machines (plus bas)
    c(jr and jf and sf == "descend", f"machine {x} : règle d'arrêt suivie, référence {sr} {orr}, finale {sf} {of}")
    flux = os.path.join(M, f"campagne-{x}.flux", "seance", "m2-finale")
    joues = sorted({d for d, _ in of})
    c(all(os.path.exists(os.path.join(flux, f"p{d}", "journal.jsonl")) for d in joues),
      f"machine {x} : flux continus des paliers de la finale ({', '.join(f'p{d}' for d in joues)})")
    c(os.path.exists(os.path.join(M, f"campagne-{x}-copie-verifiee.json")) and "destruction SIMULÉE" in lire(M, f"campagne-{x}.log"),
      f"machine {x} : copie finale vérifiée, puis destruction")
c(args.count("AGENT_OFFLOAD_PRIO=normale") == 2, f"priorité normale de l'hôte posée pour les deux finales seulement ({args.count('AGENT_OFFLOAD_PRIO=normale')} services)")
c("monte" in sens_ref.values(), f"une grille de la référence monte au moins (machines : {sens_ref}) ; la finale descend sur les deux")
res = json.load(open(os.path.join(M, "campagne-resultat.json")))
c(set(res["machines"]) == {"a", "b"} and all(res["machines"][x] for x in ("a", "b")) and "retenu_plus_bas_des_deux" in res,
  f"chiffre retenu : le plus bas des deux machines {json.dumps(res['retenu_plus_bas_des_deux'], ensure_ascii=False)}")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
