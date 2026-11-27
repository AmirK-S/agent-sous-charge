#!/usr/bin/env bash
# (porte 0 du moonshot, 20/11/2026) Les candidats bruts SUR LA MACHINE, l'un après l'autre (lancé en fond par
# installer.sh après la fusion du 26B, quand CANDIDATS est posé ; relançable : chaque candidat marqué) :
#   1. le dépôt à sa révision épinglée (charge.x30 CANDIDATS), téléchargé dans $HF_HOME (HF_HUB_DISABLE_XET=1, borné à
#      CANDIDAT_MAX_MIN, disque contrôlé avant : SEUIL_CANDIDAT_GO) ; vérifiés : l'architecture de config.json, l'empreinte
#      de chat_template.jinja (celle des tests du convertisseur), la taille des safetensors ;
#   2. le rejeu de Gemma ($W/rejeu) converti pour lui (charge/convertir_rejeu.py : gabarit et tokenizer du candidat, bloc
#      de session en second message système, aller-retour du texte sur un échantillon, sel) dans $W/rejeu-<nom> ;
#   3. le recoupement par le VRAI apply_chat_template de transformers (pod/atelier/recouper_gabarit.py, venv de vLLM) ;
#   4. le contrôle BLOQUANT (python -m charge.x30 controle_conversion) : candidat-<nom>.fait, sinon
#      candidat-<nom>.incompatible (la raison) : ses configurations sont refusées, la séance continue.
# Le manifeste de la conversion, le recoupement et le contrôle sont gardés dans la séance ($SEANCE/atelier/candidats/<nom>/,
# archivée). Chaque candidat finit TOUJOURS marqué (fait ou incompatible) ; le job écrit son pid dans
# $ETAPES/candidats.pid (un job mort sans marque : prerequis le dit, les configurations sont refusées).
#   CANDIDATS="granite-4.0-h-tiny lfm2-8b-a1b" bash pod/atelier/candidats.sh
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1
LISTE="${CANDIDATS//,/ }"
CANDIDAT_MAX_MIN="${CANDIDAT_MAX_MIN:-20}"; SEUIL_CANDIDAT_GO="${SEUIL_CANDIDAT_GO:-24}"; N_RECOUPEMENT="${N_RECOUPEMENT:-40}"
FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"
PY_CONV="${PY_CONV:-$W/venv/bin/python}"; [ "$A_SEC" = 1 ] && PY_CONV="$VTAU/bin/python"
D_CAND="$AT/candidats"; mkdir -p "$D_CAND"
[ -n "$LISTE" ] || { journal "candidats : aucun (CANDIDATS vide)"; exit 0; }
printf '%s\n' "$LISTE" > "$ETAPES/candidats.liste"; rm -f "$ETAPES/candidats.fini"; echo $$ > "$ETAPES/candidats.pid"
libre_go() { [ -n "${X30_LIBRE_GO_FORCE:-}" ] && { echo "$X30_LIBRE_GO_FORCE"; return; }; df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'; }
# le tokenizer de Gemma (la source de la conversion) : celui de la fusion (copié tel quel de l'instantané), sinon
# GEMMA_TOKENIZER (à sec : le tokenizer local du Mac)
SRC="${GEMMA_TOKENIZER:-$FUSION}"
for n in $LISTE; do
  fait "candidat-$n" && continue
  [ -f "$ETAPES/candidat-$n.incompatible" ] && continue
  dc="$D_CAND/$n"; mkdir -p "$dc"
  ko() { echo "$1" > "$ETAPES/candidat-$n.incompatible"; journal "CANDIDAT $n INDISPONIBLE : $1 ; ses configurations seront refusées, la séance continue"; }
  depot=$(py -m charge.x30 candidat "$n" depot 2>"$dc/err") || { ko "inconnu de charge.x30 CANDIDATS ($(tail -1 "$dc/err"))"; continue; }
  rev=$(py -m charge.x30 candidat "$n" revision); snap=$(py -m charge.x30 candidat "$n" snapshot --hf-home "$HF_HOME")
  l=$(libre_go); case "$l" in ''|*[!0-9]*) l=0 ;; esac
  [ "$l" -ge "$SEUIL_CANDIDAT_GO" ] || { ko "disque : $l Gio libres, $SEUIL_CANDIDAT_GO exigés"; continue; }
  journal "candidat $n : téléchargement de $depot @ $rev"
  t0=$SECONDS; actif
  if [ "$A_SEC" = 1 ]; then
    # à sec : le faux `hf` ne télécharge rien ; un faux dépôt au format du candidat (tokenizer d'octets, gabarit RÉEL)
    "$W/venv/bin/hf" download "$depot" --revision "$rev" > "$dc/hf.log" 2>&1
    FAUX_CORPUS="$W/rejeu/conversations.jsonl" "$VTAU/bin/python" "$DEPOT/pod/a-sec-h100/faux_candidat.py" "$n" "$snap" >> "$dc/hf.log" 2>&1 || { ko "faux dépôt non écrit"; continue; }
  elif ! timeout -k 30 $(( CANDIDAT_MAX_MIN * 60 )) "$W/venv/bin/hf" download "$depot" --revision "$rev" > "$dc/hf.log" 2>&1; then
    ko "téléchargement en échec ou au-delà de $CANDIDAT_MAX_MIN min ($(tail -1 "$dc/hf.log" | cut -c1-160))"; continue
  fi
  # les fichiers du dépôt contre ce qu'en dit l'API (révision épinglée) : architecture, gabarit, taille des poids
  if ! py - "$n" "$snap" "$A_SEC" > "$dc/depot.json" 2> "$dc/depot.err" <<'EOF'
import glob, hashlib, json, os, sys
from charge.x30 import CANDIDATS
n, snap, a_sec = sys.argv[1:4]
d = CANDIDATS[n]
cfg = json.load(open(os.path.join(snap, "config.json")))
g = open(os.path.join(snap, "chat_template.jinja"), "rb").read()
octets = sum(os.path.getsize(f) for f in glob.glob(os.path.join(snap, "*.safetensors")))
r = {"architectures": cfg.get("architectures"), "gabarit_sha256": hashlib.sha256(g).hexdigest(), "octets_poids": octets,
     "tokenizer_json": os.path.exists(os.path.join(snap, "tokenizer.json"))}
raisons = []
if d["architecture"] not in (cfg.get("architectures") or []):
    raisons.append(f"architecture {cfg.get('architectures')} au lieu de {d['architecture']}")
if r["gabarit_sha256"] != d["gabarit_sha256"]:
    raisons.append("chat_template.jinja d'une autre empreinte que celui des tests du convertisseur")
if a_sec != "1" and octets != d["octets_poids"]:
    raisons.append(f"{octets} octets de poids au lieu de {d['octets_poids']}")
if not r["tokenizer_json"]:
    raisons.append("tokenizer.json absent")
r["raisons"] = raisons
print(json.dumps(r, ensure_ascii=False))
sys.exit(1 if raisons else 0)
EOF
  then ko "dépôt non conforme : $(py -c "import json, sys; print('; '.join(json.load(open(sys.argv[1])).get('raisons') or ['illisible']))" "$dc/depot.json" 2>/dev/null || tail -1 "$dc/depot.err")"; continue; fi
  journal "candidat $n : dépôt conforme ($((SECONDS - t0)) s : $(cut -c1-200 < "$dc/depot.json"))"
  # la conversion du rejeu (le rejeu de Gemma de la séance, vérifié par son empreinte au lancement)
  rm -rf "$W/rejeu-$n"
  if ! PYTHONPATH="$DEPOT" timeout -k 10 $(( ${CONVERSION_MAX_MIN:-10} * 60 )) "$PY_CONV" -m charge.convertir_rejeu "$W/rejeu" "$W/rejeu-$n" --cible "$snap" --source-tokenizer "$SRC" \
       --nom "$n" --session-a-part --echantillon-texte 200 --repli-sel > "$dc/conversion.log" 2>&1; then
    ko "conversion en échec : $(grep -v '^ ' "$dc/conversion.log" | tail -1 | cut -c1-200)"; continue
  fi
  cp "$W/rejeu-$n/manifeste-conversion.json" "$dc/"
  # le recoupement par transformers (sur la machine seulement : le Mac n'a pas transformers)
  rc_=(--recoupement "$dc/recoupement.json")
  if [ "$A_SEC" = 1 ]; then
    rc_=(--sans-recoupement); echo '{"echantillon": 0, "raison": "à sec : pas de transformers (recoupement fait sur la machine)"}' > "$dc/recoupement.json"
  else
    PYTHONPATH="$DEPOT" HF_HUB_OFFLINE=1 timeout -k 10 600 "$W/venv/bin/python" "$ATELIER_ICI/recouper_gabarit.py" "$W/rejeu" "$W/rejeu-$n" \
      --cible "$snap" --source-tokenizer "$SRC" --session-a-part --n "$N_RECOUPEMENT" --resultat "$dc/recoupement.json" > "$dc/recoupement.log" 2>&1
  fi
  if py -m charge.x30 controle_conversion "$dc/manifeste-conversion.json" ${rc_[@]+"${rc_[@]}"} > "$dc/controle.json" 2>&1; then
    marquer "candidat-$n"
    journal "candidat $n : PRÊT ($((SECONDS - t0)) s) : rejeu converti contrôlé ($(py -c "import json, sys; m = json.load(open(sys.argv[1])); c = json.load(open(sys.argv[2]))['constats']; print(f\"{m['appels']} appels, préfixe {m['prefixe_commun']} jetons (Gemma {m['prefixe_commun_gemma']}), réponses × {m['rapport_jetons_reponse']}, prompts × {m['rapport_jetons_prompt']}, recoupement {c['recoupement']}\")" "$dc/manifeste-conversion.json" "$dc/controle.json" 2>/dev/null))"
  else
    ko "contrôle de la conversion : $(py -c "import json, sys; print('; '.join(json.load(open(sys.argv[1]))['raisons'])[:300])" "$dc/controle.json" 2>/dev/null || tail -1 "$dc/controle.json")"
  fi
done
touch "$ETAPES/candidats.fini"; rm -f "$ETAPES/candidats.pid"
journal "candidats : $(for n in $LISTE; do printf '%s ' "$n:$(fait "candidat-$n" && echo prêt || echo indisponible)"; done)"
