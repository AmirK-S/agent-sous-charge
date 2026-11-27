# Chargé par r1-h100.sh après les fonctions de folie2. Aucun service n'est encore lancé.
# Priorités strictes : dès qu'une étape ne tient plus, toutes les suivantes sont sautées.
ETIQUETTE_ETAPES=cumul
[ "$HOTE_GIO" = 400 ] || journal "NON COMPARABLE : hôte réduit à $HOTE_GIO Gio selon la mémoire réelle ; cible prévue avec 400 Gio"
# La reprise mémorise aussi l'origine de la comparaison et les variantes actives.
etape() {
  local p="$1" nom="$2" est r; est=$(py -c "print(int($3 * $R1R_ECHELLE * 60))"); shift 3
  r=$(temps_restant_s)
  # Les bancs d'ouverture sont relus/rejoués à la reprise pour recalculer les portes de justesse.
  if [ "$p" != 0 ] && fait "etape-$p"; then journal "cumul : $p déjà fait"; return 0; fi
  if [ "$COUPE" = 1 ] || [ "$r" -lt "$est" ]; then
    COUPE=1; echo "$p $nom" >> "$SEANCE/sautees.txt"; journal "cumul : $p SAUTÉE faute de temps"; return 0
  fi
  journal "cumul : $p $nom"
  if "$@"; then marquer "etape-$p"; else echouer "etape-$p" "$nom : voir les journaux"; return 1; fi
}
DEBITS_31_F2="${DEBITS_31_CUMUL:-197,220,240}"
DEBIT_26_DEPART="${DEBIT_26_CUMUL:-370}"; PAS_26=1.25
N_QUALITE_FP8="${N_QUALITE_CUMUL:-90}"
CUMUL_CASCADE=0; CUMUL_NATIF=0
# Le chemin du greffon ne concerne que le Python GPU ; py() du client garde son propre chemin.
export PYTHONPATH="$DEPOT/kernel/cascade_prefixe/greffon:$DEPOT"
unset AGENT_CASCADE_PREFIXE AGENT_OFFLOAD_PRIVE AGENT_OFFLOAD_PRIO VLLM_USE_SIMPLE_KV_OFFLOAD
c_micro() {
  local d="$SEANCE/micro" debut restant paquet
  mkdir -p "$d"; debut=$(date +%s)
  timeout 450 "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/banc_copie.py" --sortie "$d/copie.json" > "$d/copie.log" 2>&1 \
    || { echouer micro-copie "voir micro/copie.log"; return 1; }
  restant=$((900 - $(date +%s) + debut))
  if [ "$restant" -gt 0 ] && timeout "$restant" "$W/venv/bin/python" "$DEPOT/kernel/cascade_prefixe/banc_cascade.py" --sortie "$d/cascade.json" > "$d/cascade.log" 2>&1 \
      && py - "$d/cascade.json" <<'PY'
import json, sys, math
r = json.load(open(sys.argv[1]))
cibles = [x for x in r if x['lot'] >= 48]
assert {x['lot'] for x in cibles} == {48, 64}
assert all(math.isfinite(x['ecart_max']) and x['ecart_max'] < 2e-2 and x['plan_blocs'] == 174 for x in cibles)
PY
  then CUMUL_CASCADE=1; journal "cascade juste : écart BF16 < 2e-2 ; activable"
  else journal "cascade refusée : banc absent, faux ou hors délai"; fi
  # Le correctif est idempotent au niveau de la séance ; le patcher refuse lui-même une double application.
  if [ "$A_SEC" = 1 ]; then
    CUMUL_NATIF=1; echo simule > "$d/patch.log"
  else
    paquet=$("$W/venv/bin/python" -c 'import importlib.util; print(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))')
    if [ -f "$ETAPES/correctif-natif.fait" ]; then CUMUL_NATIF=1
    elif "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/patcher.py" appliquer --vllm "$paquet" > "$d/patch.log" 2>&1; then
      marquer correctif-natif; CUMUL_NATIF=1
    else journal "correctif natif refusé : voir micro/patch.log"; fi
  fi
}
c_pile() {
  # c_pile numéro nom cascade natif priorité_normale qualité
  local n="$1" nom="$2" cas="$3" nat="$4" prio="$5" qual="$6" actions=(prefixe spec_avant paliers_arret)
  unset AGENT_CASCADE_PREFIXE AGENT_OFFLOAD_PRIVE AGENT_OFFLOAD_PRIO
  HOTE_MODE=simple
  [ "$cas" = 1 ] && export AGENT_CASCADE_PREFIXE=1
  [ "$prio" = 1 ] && export AGENT_OFFLOAD_PRIO=normale
  if [ "$nat" = 1 ]; then
    # Une carte, tenseur privé épinglé : aucun contrôle de /dev/shm ici.
    export AGENT_OFFLOAD_PRIVE=1; HOTE_MODE=natif
  fi
  [ "$qual" = 1 ] && actions+=(qualite_reglage)
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" --prefix-cache-retention-interval 32 --gpu-memory-utilization 0.97)
  vider_cache_compilation "$nom"
  eval "apres_$nom() { spec_apres \"\$1\"; }"
  marche "$n" "$nom" gemma-figes 1 "-" "${actions[@]}" -paliers || return 1
  fait "m$n" && ! compgen -G "$ETAPES/m$n*.echec" > /dev/null
}
c_base() { c_pile 10 base-folie2 0 0 0 0; }
c_cascade() {
  if [ "$CUMUL_CASCADE" = 1 ]; then c_pile 11 cascade-seule 1 0 0 0; else journal "cascade seule sautée : banc non juste"; fi
}
c_natif() {
  if [ "$CUMUL_NATIF" = 1 ]; then c_pile 12 natif-seul 0 1 0 0; else journal "natif seul sauté : correctif absent"; fi
}
c_prio() {
  if [ "$CUMUL_NATIF" = 1 ]; then c_pile 13 priorite-seule 0 0 1 0; else journal "priorité seule sautée : correctif absent"; fi
}
c_cumul() {
  [ "$CUMUL_NATIF" = 1 ] || { echouer cumul "correctif absent : cumul non joué"; return 1; }
  c_pile 14 cumul "$CUMUL_CASCADE" 1 1 1 || return 1
  [ "$CUMUL_CASCADE" = 1 ] || journal "cumul PARTIEL : cascade exclue par son banc"
}
c_pas() { bash "$ICI/cumul-h100-pas.sh" verification; }
c_fp8() { bash "$ICI/cumul-h100-pas.sh" fp8; }
c_deux() {
  [ "$CUMUL_NATIF" = 1 ] || { echouer m3 "correctif absent"; return 1; }
  unset AGENT_CASCADE_PREFIXE
  export AGENT_OFFLOAD_PRIVE=1 AGENT_OFFLOAD_PRIO=normale
  HOTE_MODE=natif
  [ "$HOTE_GIO" = 400 ] || { echouer m3 "26B : 400 Gio au total requis"; return 1; }
  f2_deux_26
}
export SEANCE ENREG W DEPOT A_SEC MBT SPEC_FINALE
[ "${CUMUL_FONCTIONS_SEULES:-0}" = 1 ] && return 0
etape 0 "micro-banc copie et cascade, 15 min au plus" 15 c_micro
etape 1a "31B témoin folie2, BF16, f1, place mesurée" 65 c_base
etape 1b "31B cascade seule" 65 c_cascade
etape 1c "31B natif privé seul" 65 c_natif
etape 1d "31B priorité normale seule" 65 c_prio
etape 1e "31B cumul et qualité au calme (90)" 80 c_cumul
etape 2 "vérification 3 puis 8 tokens, 15 min au plus" 15 c_pas
etape 3 "GEMM FP8 CUTLASS puis Triton puis torch ; tête documentée" 60 c_fp8
etape 4 "26B deux instances, natif privé, xxhash, flux 4, dès 370/min" 110 c_deux
unset AGENT_CASCADE_PREFIXE AGENT_OFFLOAD_PRIVE AGENT_OFFLOAD_PRIO
