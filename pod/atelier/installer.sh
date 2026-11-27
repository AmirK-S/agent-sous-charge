#!/usr/bin/env bash
# L'installation de l'atelier ×30, reprenable (chaque étape marquée dans $SEANCE/etapes ; relancer saute ce qui est fait).
# Lancée par la séance pod/x30-26b.sh après les étapes communes (image, manifeste, MCP, poids du 26B téléchargés avec
# HF_HUB_DISABLE_XET=1, contrôle thermique) ; relançable depuis la file de l'atelier (pod/atelier/sur-machine.sh) :
#   1. la tête MTP du 26B (révision épinglée) ;
#   2. la fusion de l'adaptateur distillé (empreinte vérifiée par la séance, fusion comparée à celle de la distillation),
#      puis l'instantané d'origine supprimé (le disque : il ne sert qu'à la fusion) ;
#   3. les outils : correctif de l'hôte, xxhash, py-spy, uvloop, PyYAML, la machine (topologie, NUMA, quota), la carte
#      avant tout (nvidia-smi -q : mode de calcul, MPS de l'hôte), DCGM, les crochets des instances ;
#   4. la quantification 4 bits SUR LA MACHINE (pod/atelier/quantifier.py, venv à part $W/venv-lc, llm-compressor épinglé),
#      calibrée sur le DÉVELOPPEMENT seulement (charge.x30 calibration) ; bornée à QUANTIF_MAX_MIN ; un échec n'arrête pas
#      l'atelier : les configurations w4a16 sont alors refusées par servir.sh (« 4 bits indisponible »), le FP8 reste.
#   bash pod/atelier/installer.sh [--sans-quantification]
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
SANS_Q=0; [ "${1:-}" = --sans-quantification ] && SANS_Q=1
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1
LC_VERSION="${LC_VERSION:-0.13.0}"; LC_TRANSFORMERS="${LC_TRANSFORMERS:->=5.9.0,<5.15}"
QUANTIF_MAX_MIN="${QUANTIF_MAX_MIN:-120}"; N_CALIB="${N_CALIB:-256}"; LONGUEUR_CALIB="${LONGUEUR_CALIB:-2048}"
FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"; QUANT="${QUANT:-$FUSION-w4a16}"
ENREG="${ENREG:-$W/rejeu/conversations.jsonl}"
ADAPTATEUR_SHA256="${ADAPTATEUR_SHA256:?ADAPTATEUR_SHA256 manquant (donné par le Mac)}"
UV="${UV:-/opt/uv/bin/uv}"
I="$AT/installation"; mkdir -p "$I"
journal "installation : début (fusion $FUSION, 4 bits $QUANT, llm-compressor $LC_VERSION)"


# --------------------------------------------------------------------- le disque (relecture de Sol de l'atelier SGLang et 4 bits, P1)
# l'espace LIBRE de $W contrôlé avant chaque étape qui écrit gros (fusion, quantification, venv de llm-compressor et de
# SGLang ; l'archive : charge/pod/fin_machine.sh) ; sous le seuil, l'étape est sautée et dite, jamais tentée ; un échec est
# nettoyé (venv partiel, cache d'installation, point de contrôle partiel). Seuils en Gio (X30_LIBRE_GO_FORCE : à sec)
SEUIL_FUSION_GO="${SEUIL_FUSION_GO:-58}"; SEUIL_QUANT_GO="${SEUIL_QUANT_GO:-24}"; SEUIL_VENV_LC_GO="${SEUIL_VENV_LC_GO:-12}"
SEUIL_SGLANG_GO="${SEUIL_SGLANG_GO:-24}"
# les deux venv en fond PENDANT la fusion seulement si la place tient pour les trois ; sinon après la fusion (l'origine effacée)
SEUIL_PARALLELE_GO="${SEUIL_PARALLELE_GO:-$(( SEUIL_FUSION_GO + SEUIL_VENV_LC_GO + SEUIL_SGLANG_GO ))}"
libre_go() { [ -n "${X30_LIBRE_GO_FORCE:-}" ] && { echo "$X30_LIBRE_GO_FORCE"; return; }; df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'; }
assez_de_place() {   # assez_de_place <Gio> <étape> : le libre de $W au moins à ce seuil, sinon dit
  local l; l=$(libre_go); case "$l" in ''|*[!0-9]*) l=0 ;; esac
  [ "$l" -ge "$1" ] && return 0
  journal "DISQUE : $2 SAUTÉE : $l Gio libres dans $W, $1 Gio exigés"; return 1
}

# --------------------------------------------------------------------- 0. le venv de llm-compressor, en fond
# (lancé dès la première installation, même --sans-quantification : il s'installe pendant que le FP8 se mesure ; il
# marque lui-même venv-lc.fait ; son pid dans $W/venv-lc.pid, que la quantification attend ; un échec efface le venv)
lancer_venv_lc() {
  [ "$A_SEC" != 1 ] && [ "${SANS_VENV_LC:-0}" != 1 ] && ! fait venv-lc || return 0
  { p=$(cat "$W/venv-lc.pid" 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null; } && return 0
  assez_de_place "$SEUIL_VENV_LC_GO" "l'installation de llm-compressor" || return 0
  ( if nice -n 10 "$UV" venv -q --python 3.12 "$W/venv-lc" && VIRTUAL_ENV="$W/venv-lc" nice -n 10 "$UV" pip install -q "llmcompressor==$LC_VERSION" \
        "transformers$LC_TRANSFORMERS" datasets accelerate \
      && "$W/venv-lc/bin/python" -c "import llmcompressor, compressed_tensors, transformers; print('llmcompressor', llmcompressor.__version__, 'compressed-tensors', compressed_tensors.__version__, 'transformers', transformers.__version__)"; then
      date -u +%Y-%m-%dT%H:%M:%SZ > "$ETAPES/venv-lc.fait"
    else rm -rf "$W/venv-lc"; echo "venv de llm-compressor en échec : effacé"; fi ) > "$I/venv-lc.log" 2>&1 < /dev/null &
  echo $! > "$W/venv-lc.pid"
}

# --------------------------------------------------------------------- 0 bis. le venv de SGLang, en fond (atelier SGLang)
# (sources lues : pod/page-depense-sglang-w4.md § 2) SGLang épinglé (SGLANG_VERSION, roues manylinux de PyPI ; torch,
# transformers et noyaux épinglés par son pyproject), dans un venv à part ($W/venv-sglang : rien de commun avec vLLM 0.32).
# (relecture de Sol, P1) la borne SGLANG_MAX_MIN couvre l'installation ET la vérification (pod/atelier/verifier_sglang.py :
# version, modèles Gemma 4 et assistant MTP, options et valeurs du serveur, CUDA vue par torch) ; un échec ou un
# dépassement efface le venv partiel et le cache d'installation. Il écrit TOUJOURS venv-sglang.fait ou sglang.incompatible
# (la raison) : les configurations MOTEUR=sglang sont jouées ou refusées, jamais attendues sans fin. SANS_SGLANG=1 : sauté.
SGLANG_VERSION="${SGLANG_VERSION:-$(py -c "from charge.x30 import SGLANG_VERSION; print(SGLANG_VERSION)")}"; SGLANG_MAX_MIN="${SGLANG_MAX_MIN:-25}"
lancer_venv_sglang() {
  ! fait venv-sglang && [ ! -f "$ETAPES/sglang.incompatible" ] || return 0
  { p=$(cat "$W/venv-sglang.pid" 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null; } && return 0
  if [ "${SANS_SGLANG:-0}" = 1 ]; then echo "SANS_SGLANG=1 (installation non demandée)" > "$ETAPES/sglang.incompatible"; return 0; fi
  if ! assez_de_place "$SEUIL_SGLANG_GO" "l'installation de SGLang"; then
    echo "disque : moins de $SEUIL_SGLANG_GO Gio libres pour le venv de SGLang" > "$ETAPES/sglang.incompatible"; return 0
  fi
  if [ "$A_SEC" = 1 ]; then
    # à sec : un faux SGLang (pod/a-sec-h100/sglang-python : le faux serveur aux routes de SGLang) ; FAUX_SGLANG_ECHEC=1
    # simule une installation ratée (les configurations SGLang refusées, la séance continue)
    if [ "${FAUX_SGLANG_ECHEC:-0}" = 1 ]; then echo "installation simulée en échec (FAUX_SGLANG_ECHEC=1)" > "$ETAPES/sglang.incompatible"
    else mkdir -p "$W/venv-sglang/bin" && ln -sf "$DEPOT/pod/a-sec-h100/sglang-python" "$W/venv-sglang/bin/python" \
      && timeout -k 10 $(( SGLANG_MAX_MIN * 60 )) "$W/venv-sglang/bin/python" "$ATELIER_ICI/verifier_sglang.py" --version "$SGLANG_VERSION" > "$AT/sglang.json" 2> "$I/venv-sglang.log" \
      && marquer venv-sglang || echo "vérification simulée en échec : $(tail -1 "$I/venv-sglang.log" 2>/dev/null | cut -c1-200)" > "$ETAPES/sglang.incompatible"; fi
    return 0
  fi
  # (docs/docs/get-started/install.mdx de la v0.5.23) « uv pip install --prerelease=allow sglang » ; CUDA_HOME vers la
  # boîte à outils de l'image si elle existe (le dépannage « CUDA_HOME environment variable is not set » de la même page)
  ( export UV_CACHE_DIR="$W/uv-cache-sglang"
    if [ -z "${CUDA_HOME:-}" ] && [ -d /usr/local/cuda ]; then export CUDA_HOME=/usr/local/cuda; fi
    if timeout -k 30 $(( SGLANG_MAX_MIN * 60 )) bash -c '"$1" venv -q --python 3.12 "$2" && VIRTUAL_ENV="$2" nice -n 10 "$1" pip install -q --prerelease=allow "sglang==$3" && "$2/bin/python" "$4" --version "$3" > "$5"' \
         _ "$UV" "$W/venv-sglang" "$SGLANG_VERSION" "$ATELIER_ICI/verifier_sglang.py" "$AT/sglang.json"; then
      date -u +%Y-%m-%dT%H:%M:%SZ > "$ETAPES/venv-sglang.fait"; rm -rf "$UV_CACHE_DIR"
    else
      c_=$?
      rm -rf "$W/venv-sglang" "$UV_CACHE_DIR"
      echo "installation ou vérification en échec (code $c_$( [ "$c_" = 124 ] && echo " : au-delà de $SGLANG_MAX_MIN min")) ; venv et cache effacés : $(grep -v '^$' "$I/venv-sglang.log" 2>/dev/null | tail -1 | cut -c1-200)" > "$ETAPES/sglang.incompatible"
    fi ) > "$I/venv-sglang.log" 2>&1 < /dev/null &
  echo $! > "$W/venv-sglang.pid"
}
if assez_de_place "$SEUIL_PARALLELE_GO" "l'installation des venv pendant la fusion (reportée après elle)"; then
  lancer_venv_lc; lancer_venv_sglang
else
  journal "disque : les venv de llm-compressor et de SGLang attendent la fin de la fusion (l'instantané d'origine effacé)"
fi

# --------------------------------------------------------------------- 0 ter. (location 2 du 22/11) sans le 26B
# SFT_SANS_26B=1 (pod/x30-26b.sh : ses poids non téléchargés) : ni tête MTP ni fusion ; seuls les fichiers de Gemma SANS
# les poids (*.safetensors exclus) à la révision épinglée, dans $HF_HOME : ceux que la fusion recopiait tels quels, dont le
# tokenizer qui convertit le rejeu pour LFM2 (candidats.sh : GEMMA_TOKENIZER) ; sans eux, le candidat est déclaré
# indisponible par candidats.sh (la conversion échoue), jamais attendu. GEMMA_TOKENIZER déjà posé : rien n'est téléchargé.
SANS_26B="${SFT_SANS_26B:-0}"
SNAP26="$HF_HOME/hub/models--google--gemma-4-26B-A4B-it/snapshots/4d7ae4984b7db7de8f8457170b3f1a419ee76d52"
if [ "$SANS_26B" = 1 ]; then
  if [ -z "${GEMMA_TOKENIZER:-}" ]; then
    if ! fait tokenizer-gemma26; then
      journal "sans le 26B : fichiers de google/gemma-4-26B-A4B-it @ ${SNAP26##*/} sans les poids (le tokenizer du rejeu)"
      if timeout -k 10 "${TOKENIZER_MAX_S:-600}" "$W/venv/bin/hf" download google/gemma-4-26B-A4B-it --revision "${SNAP26##*/}" --exclude "*.safetensors" > "$I/hf-tokenizer-gemma26.log" 2>&1 \
         && [ -s "$SNAP26/tokenizer.json" ] && [ -s "$SNAP26/tokenizer_config.json" ] && ! ls "$SNAP26"/*.safetensors > /dev/null 2>&1; then
        marquer tokenizer-gemma26
        journal "sans le 26B : tokenizer de Gemma prêt ($(ls "$SNAP26" | tr '\n' ' ' | cut -c1-200) ; tokenizer.json $(sha "$SNAP26/tokenizer.json" | cut -c1-12))"
      else
        echouer tokenizer-gemma26 "téléchargement en échec, au-delà de ${TOKENIZER_MAX_S:-600} s ou incomplet (voir installation/hf-tokenizer-gemma26.log)"
        journal "sans le 26B : TOKENIZER DE GEMMA INDISPONIBLE ($(tail -1 "$I/hf-tokenizer-gemma26.log" 2>/dev/null | cut -c1-160)) : la conversion du rejeu échouera, le candidat sera déclaré indisponible"
      fi
    fi
    export GEMMA_TOKENIZER="$SNAP26"
  else journal "sans le 26B : tokenizer de Gemma fourni ($GEMMA_TOKENIZER)"; fi
fi

# --------------------------------------------------------------------- 1. la tête MTP
MTP_DEPOT=google/gemma-4-26B-A4B-it-assistant; MTP_REVISION=6e5aaaf4c42b98394530b8fda2e95cadd65c151c
if [ "$SANS_26B" = 1 ]; then journal "sans le 26B : tête MTP et fusion de l'adaptateur distillé SAUTÉES (SFT_SANS_26B=1)"
elif ! fait poids-mtp26; then
  journal "téléchargement de la tête MTP $MTP_DEPOT @ $MTP_REVISION"
  if "$W/venv/bin/hf" download "$MTP_DEPOT" --revision "$MTP_REVISION" > "$I/hf-mtp26.log" 2>&1; then marquer poids-mtp26
  else echouer poids-mtp26 "téléchargement (voir installation/hf-mtp26.log)"; exit 1; fi
fi

# --------------------------------------------------------------------- 2. la fusion de l'adaptateur distillé
if [ "$SANS_26B" != 1 ] && { ! fait fusion || [ ! -f "$FUSION/fusion.json" ]; }; then
  [ "$(sha "$W/adaptateur26/adaptateur.safetensors")" = "$ADAPTATEUR_SHA256" ] || { echouer fusion "adaptateur absent ou d'une autre empreinte"; exit 1; }
  PY_FUSION="$W/venv/bin/python"; SIMULER=(); [ "$A_SEC" = 1 ] && { PY_FUSION="$VTAU/bin/python"; SIMULER=(--simuler); }
  rm -rf "$FUSION"; actif
  assez_de_place "$SEUIL_FUSION_GO" "la fusion" || { echouer fusion "disque : moins de $SEUIL_FUSION_GO Gio libres"; exit 1; }
  journal "fusion de l'adaptateur distillé ($ADAPTATEUR_SHA256) dans $SNAP26 → $FUSION"
  ( HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_FUSION" "$ICI/distiller_26b.py" fusionner --modele "$SNAP26" --adaptateur "$W/adaptateur26" \
      --sortie "$FUSION" ${SIMULER[@]+"${SIMULER[@]}"} ) > "$I/fusion.log" 2>&1 &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
  wait "$p" || { rm -rf "$FUSION"; echouer fusion "voir installation/fusion.log (fusion partielle effacée)"; exit 1; }
  cp "$FUSION/fusion.json" "$I/fusion.json"
  if [ -f "$W/adaptateur26/fusion-reference.json" ]; then
    v=$(py - "$I/fusion.json" "$W/adaptateur26/fusion-reference.json" <<'EOF'
import json, sys
a, b = (json.load(open(x)) for x in sys.argv[1:])
cles = [k for k in ("modules", "poids_modifies", "delta_relatif", "adaptateur") if k in b]
diff = [k for k in cles if a.get(k) != b.get(k)]
print(("DIFFÉRENTE : " + ", ".join(diff)) if diff else "identique à la séance de distillation (" + ", ".join(cles) + ")")
sys.exit(1 if diff else 0)
EOF
) || { echouer fusion "fusion $v"; exit 1; }
    journal "fusion : $v"
  else
    echouer fusion "fusion de référence absente : la refonte ne peut pas être vérifiée"; exit 1
  fi
  marquer fusion
fi
# le disque : l'instantané d'origine (≈ 52 Go) ne sert qu'à la fusion ; la tête MTP et la fusion restent
if fait fusion && ! fait origine-supprimee && [ "${GARDER_ORIGINE:-0}" != 1 ]; then
  d="$HF_HOME/hub/models--google--gemma-4-26B-A4B-it"
  [ -d "$d" ] && { journal "disque : instantané d'origine supprimé après la fusion vérifiée ($(du -sh "$d" 2>/dev/null | cut -f1))"; rm -rf "$d"; }
  marquer origine-supprimee
fi
# (P1 disque) les venv reportés faute de place pendant la fusion : lancés maintenant (chacun contrôle encore son seuil)
lancer_venv_lc; lancer_venv_sglang
# (porte 0 du moonshot) les candidats bruts (CANDIDATS, séparés par des virgules ou des espaces), en fond APRÈS la fusion
# (l'instantané d'origine effacé : la place ; le tokenizer de Gemma lu dans la fusion) : téléchargement à la révision
# épinglée, conversion du rejeu, recoupement par transformers et contrôle bloquant (pod/atelier/candidats.sh) ; le
# balayage joue chaque candidat quand il est marqué fait, le refuse s'il est déclaré indisponible (charge.x30.prerequis)
if [ -n "${CANDIDATS:-}" ] && ! { p=$(cat "$ETAPES/candidats.pid" 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null; }; then
  a_faire=""; for n in ${CANDIDATS//,/ }; do fait "candidat-$n" || [ -f "$ETAPES/candidat-$n.incompatible" ] || a_faire="$a_faire $n"; done
  if [ -n "$a_faire" ]; then
    sans_verrou nohup env CANDIDATS="${a_faire# }" bash "$ATELIER_ICI/candidats.sh" > "$I/candidats.log" 2>&1 < /dev/null &
    echo $! > "$ETAPES/candidats.pid"
    journal "candidats bruts en fond (pod/atelier/candidats.sh, $!) :$a_faire"
  fi
fi

# --------------------------------------------------------------------- 3. les outils et l'état de la machine
if ! fait correctif-hote; then
  if [ "$A_SEC" = 1 ]; then journal "correctif de l'hôte : simulé (à sec)"; marquer correctif-hote
  else
    paquet=$("$W/venv/bin/python" -c 'import importlib.util; print(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))') \
      && "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/patcher.py" appliquer --vllm "$paquet" > "$I/patch-hote.log" 2>&1 \
      && { journal "correctif de l'hôte appliqué"; marquer correctif-hote; } \
      || { echouer correctif-hote "voir installation/patch-hote.log"; exit 1; }
  fi
fi
if [ "$A_SEC" != 1 ] && ! fait outils; then
  "$W/venv/bin/python" -c "import xxhash" 2>/dev/null || VIRTUAL_ENV="$W/venv" "$UV" pip install -q xxhash >> "$I/outils.log" 2>&1
  [ -x "$W/venv/bin/py-spy" ] || VIRTUAL_ENV="$W/venv" "$UV" pip install -q py-spy >> "$I/outils.log" 2>&1
  "$VTAU/bin/python" -c "import uvloop" 2>/dev/null || VIRTUAL_ENV="$VTAU" "$UV" pip install -q uvloop >> "$I/outils.log" 2>&1
  "$VTAU/bin/python" -c "import yaml" 2>/dev/null || VIRTUAL_ENV="$VTAU" "$UV" pip install -q pyyaml >> "$I/outils.log" 2>&1
  "$W/venv/bin/python" -c "import xxhash" 2>/dev/null || { echouer outils "xxhash absent"; exit 1; }
  "$VTAU/bin/python" -c "import yaml" 2>/dev/null || { echouer outils "PyYAML absent (les grilles)"; exit 1; }
  marquer outils
fi
# ptrace (18/11 : py-spy « Permission denied (os error 13) » sur le cœur moteur au diagnostic, Vast 61151711) : vérifié
# TOUT DE SUITE sur un processus de test, dans les deux modes de py-spy : (a) « étranger » (py-spy dump d'un processus
# Python qui n'est pas son enfant : ce que fait la collecte sur les cœurs moteurs) ; (b) « parent » (py-spy record -- python … :
# py-spy lance lui-même le processus ; sous Yama ptrace_scope = 1, un parent peut tracer ses descendants sans CAP_SYS_PTRACE).
# Le résultat (et ptrace_scope, CAP_SYS_PTRACE effective) dans atelier/ptrace.json ; le mode parent sert aux configurations
# PYSPY_PARENT=1 (servir.sh) si l'étranger est refusé.
if ! fait ptrace; then
  PS_="$W/venv/bin/py-spy"; PT="$AT/ptrace"; mkdir -p "$PT"
  if [ -x "$PS_" ]; then
    "$VTAU/bin/python" -c "import time; time.sleep(60)" > /dev/null 2>&1 < /dev/null & cible=$!
    sleep 1
    "$PS_" dump --pid "$cible" > "$PT/etranger.txt" 2>&1; e_etr=$?
    kill "$cible" 2>/dev/null; wait "$cible" 2>/dev/null
    timeout 60 "$PS_" record --rate 20 --duration 3 --format raw -o "$PT/parent.raw" -- "$VTAU/bin/python" -c "import time; [time.sleep(0.01) for _ in range(400)]" > "$PT/parent.txt" 2>&1; e_par=$?
    [ -s "$PT/parent.raw" ] || e_par=1   # un code 0 sans échantillon ne prouve rien
  else e_etr=127; e_par=127; fi
  scope=$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || echo inconnu)
  capeff=$(awk '/^CapEff/ {print $2}' /proc/self/status 2>/dev/null)
  py - "$e_etr" "$e_par" "$scope" "${capeff:-}" "$PT" > "$AT/ptrace.json" <<'EOF'
import json, sys
e, p, scope, cap, d = sys.argv[1:6]
sys_ptrace = None if not cap else bool(int(cap, 16) >> 19 & 1)
lire = lambda f: open(f, errors="replace").read()[-300:] if __import__("os").path.exists(f) else ""  # noqa: E731
print(json.dumps({"etranger": e == "0", "parent": p == "0", "ptrace_scope": scope, "cap_sys_ptrace": sys_ptrace,
                  "etranger_sortie": lire(d + "/etranger.txt"), "parent_sortie": lire(d + "/parent.txt")}, ensure_ascii=False))
EOF
  journal "PTRACE : $(py -c "import json, sys; p = json.load(open(sys.argv[1])); print(f\"py-spy sur un processus étranger : {'PERMIS' if p['etranger'] else 'REFUSÉ'} ; en parent (record -- python) : {'PERMIS' if p['parent'] else 'REFUSÉ'} ; ptrace_scope {p['ptrace_scope']}, CAP_SYS_PTRACE {p['cap_sys_ptrace']}\" + ('' if p['etranger'] else (' : les configurations PYSPY_PARENT=1 donnent les piles du moteur' if p['parent'] else ' : aucune pile Python (nsys et les pas de vLLM restent)')))" "$AT/ptrace.json")"
  marquer ptrace
fi
if ! fait machine; then
  { echo "== nvidia-smi topo -m"; nvidia-smi topo -m 2>&1; echo "== numactl -H"; numactl -H 2>&1; echo "== lscpu"; lscpu 2>&1
    echo "== cgroup cpu.max"; cat /sys/fs/cgroup/cpu.max 2>&1; echo "== nproc"; nproc 2>&1; echo "== df"; df -h "$W" 2>&1
    echo "== nsys"; command -v nsys 2>&1; echo "== dcgmi"; command -v dcgmi 2>&1; echo "== nvidia-cuda-mps-control"; command -v nvidia-cuda-mps-control 2>&1; } > "$AT/machine.txt" 2>&1
  marquer machine
fi
if ! fait carte-avant; then
  "${SMI_Q:-nvidia-smi}" -q > "$AT/carte-avant.txt" 2>&1
  { echo "== tubes MPS"; ls -d /tmp/nvidia-mps "${CUDA_MPS_PIPE_DIRECTORY:-/nonexistent}" 2>&1; } >> "$AT/carte-avant.txt"
  py -m charge.cloture etat_carte "$AT/carte-avant.txt" > "$AT/carte.json" 2>/dev/null
  journal "CARTE AVANT TOUT : $(cut -c1-300 < "$AT/carte.json")"
  grep -q '"mps_hote": true' "$AT/carte.json" && journal "ATTENTION : un MPS de l'hôte est visible : les configurations « sans MPS » n'en sont pas (noté)"
  marquer carte-avant
fi
if ! fait dcgm; then
  if command -v dcgmi > /dev/null 2>&1; then
    if ! dcgmi discovery -l > "$AT/dcgm.txt" 2>&1 && command -v nv-hostengine > /dev/null 2>&1; then
      sans_verrou nohup nv-hostengine -n > "$AT/nv-hostengine.log" 2>&1 < /dev/null & echo $! > "$W/nv-hostengine.pid"; sleep 3
      dcgmi discovery -l > "$AT/dcgm.txt" 2>&1
    fi
    journal "DCGM : $(grep -qi GPU "$AT/dcgm.txt" && echo disponible || echo "indisponible ($(tail -1 "$AT/dcgm.txt" | cut -c1-120))")"
  else journal "DCGM : dcgmi absent de l'image : nvidia-smi seul"; fi
  marquer dcgm
fi
py -m charge.crochets_vllm "$W/crochets" > /dev/null || journal "crochets : non posés (pas de durée de pas par instance)"

# --------------------------------------------------------------------- 4. la quantification 4 bits (développement seul)
if [ "$SANS_Q" = 0 ] && ! fait quantification && ! prendre_verrou quantification; then exit 3; fi
if [ "$SANS_Q" = 0 ] && ! fait quantification; then
  if [ -f "$ETAPES/quantification.incompatible" ]; then journal "4 bits : déjà déclaré indisponible ($(cat "$ETAPES/quantification.incompatible"))"
  else
    q_ko() { echo "$1" > "$ETAPES/quantification.incompatible"; journal "4 BITS INDISPONIBLE : $1 ; l'atelier continue en FP8 (configurations w4a16 refusées)"; }
    p=$(cat "$W/venv-lc.pid" 2>/dev/null); [ -n "$p" ] && while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
    PY_LC="$W/venv-lc/bin/python"; SIM=(); [ "$A_SEC" = 1 ] && { PY_LC="$VTAU/bin/python"; SIM=(--simuler); }
    if [ "$A_SEC" != 1 ] && ! fait venv-lc; then q_ko "venv de llm-compressor en échec ($(tail -1 "$I/venv-lc.log" 2>/dev/null | cut -c1-200))"
    elif ! assez_de_place "$SEUIL_QUANT_GO" "la quantification 4 bits"; then q_ko "disque : moins de $SEUIL_QUANT_GO Gio libres"
    elif ! py -m charge.x30 calibration "$ENREG" "$W/calibration.jsonl" --n "$N_CALIB" --longueur "$LONGUEUR_CALIB" > "$I/calibration.json" 2> "$I/calibration.err"; then
      q_ko "calibration refusée : $(tail -1 "$I/calibration.err" | cut -c1-200)"
    else
      journal "4 bits : $(head -1 "$I/venv-lc.log" 2>/dev/null | cut -c1-160) ; calibration $(cut -c1-200 < "$I/calibration.json")"
      # la carte libre pour la calibration : le service en cours arrêté d'abord (vérifié)
      if [ -s "$W/vllm.pid" ] || [ -s "$W/routeur.pid" ]; then bash "$ATELIER_ICI/servir.sh" arreter || { q_ko "la carte n'est pas libérée"; exit 1; }; fi
      actif
      ( timeout -k 30 $(( QUANTIF_MAX_MIN * 60 )) env HF_HUB_OFFLINE=1 "$PY_LC" "$ATELIER_ICI/quantifier.py" --modele "$FUSION" \
          --calibration "$W/calibration.jsonl" --sortie "$QUANT" --n "$N_CALIB" --longueur "$LONGUEUR_CALIB" ${SIM[@]+"${SIM[@]}"} ) > "$I/quantification.log" 2>&1 &
      p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
      if wait "$p" && grep -q '"etat": "fait"' "$(dirname "$QUANT")/quantification.json" 2>/dev/null; then
        cp "$(dirname "$QUANT")/quantification.json" "$I/quantification.json"
        journal "4 bits : point de contrôle écrit et contrôlé : $(py -c "import json, sys; q = json.load(open(sys.argv[1])); print(q['controle']['gio_poids'], 'Gio de poids,', q['duree_s'], 's')" "$I/quantification.json")"
        marquer quantification
      else
        cp "$(dirname "$QUANT")/quantification.json" "$I/quantification.json" 2>/dev/null
        rm -rf "$QUANT.tmp" "$QUANT"   # (P1 disque) le point de contrôle partiel effacé
        q_ko "quantification en échec ou au-delà de $QUANTIF_MAX_MIN min (voir installation/quantification.log : $(tail -1 "$I/quantification.log" | cut -c1-200))"
      fi
    fi
  fi
fi
# (atelier SGLang) l'installation finit avec SGLang tranché : son job attendu (borné par lui-même), et un job mort sans
# marque (séance relancée, processus tué) déclaré interrompu ; la grille joue ou refuse ses configurations, sans attendre
p=$(cat "$W/venv-sglang.pid" 2>/dev/null)
if [ -n "$p" ] && ! fait venv-sglang && [ ! -f "$ETAPES/sglang.incompatible" ]; then
  while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
  fait venv-sglang || [ -f "$ETAPES/sglang.incompatible" ] || echo "installation interrompue (job $p mort sans marque)" > "$ETAPES/sglang.incompatible"
fi
if fait venv-sglang; then journal "SGLang : prêt ($(cut -c1-300 < "$AT/sglang.json" 2>/dev/null))"
elif [ -f "$ETAPES/sglang.incompatible" ]; then journal "SGLANG INDISPONIBLE : $(cat "$ETAPES/sglang.incompatible") ; les configurations MOTEUR=sglang seront refusées, la séance continue"; fi
py - "$I" "$FUSION" "$QUANT" "$ETAPES" > "$AT/installation.json" <<'EOF'
import json, os, sys
i, fusion, quant, et = sys.argv[1:5]
j = lambda f: json.load(open(f)) if os.path.exists(f) else None  # noqa: E731
print(json.dumps({"fusion": fusion, "fusion_ok": os.path.exists(os.path.join(et, "fusion.fait")),
                  "w4a16": quant if os.path.exists(os.path.join(et, "quantification.fait")) else None,
                  "w4a16_indisponible": open(os.path.join(et, "quantification.incompatible")).read().strip() if os.path.exists(os.path.join(et, "quantification.incompatible")) else None,
                  "quantification": j(os.path.join(i, "quantification.json")), "calibration": j(os.path.join(i, "calibration.json"))}, ensure_ascii=False))
EOF
journal "installation : $(cut -c1-400 < "$AT/installation.json")"
marquer installation-atelier
