# Chargé après les fonctions folie2, avant tout service de mesure.
ETIQUETTE_ETAPES=ultime
COUPE=0; U_NUM=100; U_FAMILLE=31; U_K=3; U_API=1; U_MBT=4096; U_MOTEUR=vllm
U_MEILLEUR_MBT=4096; U_MEILLEUR_K=3; U_MEILLEUR_API=1; U_MEILLEUR_MOTEUR=vllm; U_COMBO_MBT=4096; U_COMBO_K=3; U_SCORE=1e99
export AGENT_OFFLOAD_PRIO=normale
unset AGENT_OFFLOAD_PRIVE AGENT_CASCADE_PREFIXE
export PATH="$W/venv/bin:$PATH"
[ "$A_SEC" = 1 ] || FENETRE_S=600
journal "ultime : fraction d'hôte louée=${FRACTION_HOTE:-inconnue} ; une H100 ; plafond 20 dollars"
[ "$HOTE_GIO" = 400 ] || { echouer ultime "400 Gio requis, comparaison refusée"; return 1; }
# Admission atomique des quatre passages : coupe toutes les étapes suivantes si la place manque.
u_etape() {
  local n="$1" minutes="$2"; shift 2
  local est; est=$(py -c "print(int($minutes * $R1R_ECHELLE * 60))")
  if [ "$COUPE" = 1 ] || [ "$(temps_restant_s)" -lt "$est" ]; then
    COUPE=1; echo "$n" >> "$SEANCE/sautees.txt"; return 0
  fi
  "$@" && marquer "ultime-$n" || { echouer "ultime-$n" "voir les journaux"; return 1; }
}
u_config() {
  local spec="$SPEC_FINALE"; [ "$U_FAMILLE" = 26 ] && spec="$SPEC_26"
  spec=$(py -c 'import json,sys; s=json.loads(sys.argv[1]); s["num_speculative_tokens"]=int(sys.argv[2]); print(json.dumps(s))' "$spec" "$U_K")
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$spec" --prefix-cache-retention-interval 32 --gpu-memory-utilization "$U_PLACE_FP8" --max-num-batched-tokens "$U_MBT" --api-server-count "$U_API")
  # vLLM 0.32 (moteur V1) n'a plus --max-num-partial-prefills ni --max-long-partial-prefills (15/11, séance arrêtée au
  # contrôle des options) : l'équivalent est le plafond d'un long préremplissage par pas, ici la moitié du budget.
  if [ "$U_MBT" != 4096 ]; then ARGS_EN_PLUS+=(--enable-chunked-prefill --long-prefill-token-threshold $((U_MBT / 2))); fi
  HOTE_MODE=simple
}
action_ultime_palier() {
  local d="$1" etat
  etat=$(rejouer_palier "$d/p$U_DEBIT" "$U_DEBIT" "$ENREG" "$ENREG_JOURNAL" | tail -1)
  echo "$U_DEBIT p$U_DEBIT $etat" > "$d/grille.txt"
  py -m charge.marches_outils fusion_grille "$d" >/dev/null
  [ "$etat" != instrument ]
}
u_passage() {
  U_NUM=$((U_NUM+1)); u_config
  py - "$U_D/$2-config.json" "$U_FAMILLE" "$U_MBT" "$U_K" "$U_API" "$U_MOTEUR" "$U_DEBIT" "$FENETRE_S" <<'PYCONFIG'
import json,sys
p,f,mbt,k,api,moteur,debit,fenetre=sys.argv[1:]
json.dump(dict(famille=f,mbt=int(mbt),mtp=int(k),api=int(api),moteur=moteur,debit=float(debit),fenetre_s=float(fenetre),graine=42,sel_base=271828),open(p,'w'),indent=2)
PYCONFIG
  SEL_BASE_ULTIME=271828; GRAINE=42
  local n="$U_NUM" nom="$1" source
  if [ "$U_FAMILLE" = 31 ]; then
    marche "$n" "$nom" gemma-figes 1 - prefixe ultime_palier -paliers || return 1
    source="$SEANCE/m$n-$nom/p$U_DEBIT/rapport.json"
    compgen -G "$ETAPES/m$n*.echec" >/dev/null && return 1
  else
    # Réutilise les deux services et le routeur ; chaque passage a ses propres marqueurs et dossiers.
    local SEANCE="$SEANCE/m$n-$nom" ETAPES="$ETAPES/u$n"
    mkdir -p "$SEANCE" "$ETAPES"
    ARGS_26=("${ARGS_EN_PLUS[@]}"); DEBIT_26_DEPART="$U_DEBIT"; MAX_PALIERS_26=1
    f2_deux_26 || return 1
    source="$SEANCE/m3-g26-deux/p$U_DEBIT/rapport.json"
  fi
  [ -s "$source" ] || return 1
  cp "$source" "$U_D/$2.json"
}
u_alternance() {
  local nom="$1" mbt="$2" k="$3" api="$4" moteur="${5:-vllm}" bras
  U_D="$SEANCE/alternances/$nom"; mkdir -p "$U_D"
  for bras in t1 l1 t2 l2; do
    U_MBT="${U_TEMOIN_MBT:-4096}"; U_K=3; U_API=1; U_MOTEUR=vllm
    case "$bras" in l*) U_MBT="$mbt"; U_K="$k"; U_API="$api"; U_MOTEUR="$moteur" ;; esac
    u_passage "$nom-$bras" "$bras" || return 1
  done
  py "$DEPOT/outils/ultime_statistiques.py" "$U_D" > "$U_D/difference.json" || return 1
  journal "$nom : différences et IC dans $U_D/difference.json"
  if py - "$U_D/difference.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1])); assert r['retenir']
PY
  then
    [ "$mbt" = 4096 ] || U_COMBO_MBT="$mbt"
    [ "$k" = 3 ] || U_COMBO_K="$k"
    local score; score=$(py -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["mesures"]["ttft_p99_s"]["levier_moyenne"])' "$U_D/difference.json")
    if py -c 'import sys; assert float(sys.argv[1]) < float(sys.argv[2])' "$score" "$U_SCORE"; then
      U_SCORE="$score"; U_MEILLEUR_MBT="$mbt"; U_MEILLEUR_K="$k"; U_MEILLEUR_API="$api"; U_MEILLEUR_MOTEUR="$moteur"
    fi
  fi
}
u_limite31() {
  U_MBT="$U_MEILLEUR_MBT"; U_K="$U_MEILLEUR_K"; U_API="$U_MEILLEUR_API"; u_config
  DEBITS_31_F2="${DEBITS_ULTIME_LIMITE:-197,220,240}"; N_QUALITE_FP8="${N_QUALITE_ULTIME:-90}"
  U_NUM=$((U_NUM+1))
  marche "$U_NUM" meilleure-combinaison gemma-figes 1 - prefixe spec_avant paliers_arret qualite_reglage -paliers || return 1
  ! compgen -G "$ETAPES/m$U_NUM*.echec" >/dev/null
}
u_bancs() {
  # Un plafond commun de 15 min pour vérification ET GEMM, pas 15 min chacun.
  DELAI_PAS_S=170 timeout 900 bash -c 'bash "$ICI/cumul-h100-pas.sh" verification && bash "$ICI/cumul-h100-pas.sh" fp8'
}
u_options() {
  if [ "$A_SEC" = 1 ]; then
    echo 'options simulées' > "$SEANCE/options-vllm.txt"
    return 0
  fi
  local paquet
  paquet=$("$W/venv/bin/python" -c 'import importlib.util; print(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))') || return 1
  if ! fait correctif-ultime; then
    "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/patcher.py" appliquer --vllm "$paquet" > "$SEANCE/patch-ultime.log" 2>&1 || return 1
    marquer correctif-ultime
  fi
  "$W/venv/bin/vllm" serve --help=all > "$SEANCE/options-vllm.txt" 2>&1 || return 1
  # Les réserves de tokens/cache des reprises ne sont pas exprimées par les options de concurrence des prefills.
  journal "réservation budget/cache des reprises : sautée, aucune option 0.32 validée ; aucun faux équivalent"
  if [ "$A_SEC" != 1 ]; then
    local o; for o in --enable-chunked-prefill --long-prefill-token-threshold --max-num-batched-tokens --api-server-count --speculative-config --prefix-cache-retention-interval --gpu-memory-utilization --stream-interval; do
      grep -q -- "$o" "$SEANCE/options-vllm.txt" || { journal "option absente de vLLM : $o"; return 1; }
    done
  fi
}
u_combinaison() { u_alternance combinaison "$U_COMBO_MBT" "$U_COMBO_K" 1; }
u_26() { U_FAMILLE=26; U_DEBIT="${DEBIT_ULTIME_26:-370}"; U_MEILLEUR_MBT=4096; U_MEILLEUR_K=3; U_MEILLEUR_API=1; U_MEILLEUR_MOTEUR=vllm; U_COMBO_MBT=4096; U_COMBO_K=3; U_SCORE=1e99; }
u_limite26() {
  U_K="$U_MEILLEUR_K"; U_API="$U_MEILLEUR_API"; U_MBT=4096; U_MOTEUR="$U_MEILLEUR_MOTEUR"; u_config
  ARGS_26=("${ARGS_EN_PLUS[@]}"); DEBIT_26_DEPART="${DEBIT_ULTIME_26:-370}"; PAS_26=1.125; MAX_PALIERS_26=4
  local SEANCE="$SEANCE/limite26" ETAPES="$ETAPES/limite26"
  mkdir -p "$SEANCE" "$ETAPES"; f2_deux_26
}
source "$ICI/ultime-h100-sglang.sh"
export ICI SEANCE ENREG W DEPOT A_SEC MBT SPEC_FINALE
u_etape options 5 u_options || return 1
# Plan « limite512 » (16/11, après mesures/ultime-h100-15-11.md) : le meilleur réglage du 31B (morceaux de 512) jusqu'au
# premier refus, sa qualité, puis le MTP 4 et les morceaux de 256 en alternance contre ce réglage (témoin 512, MTP 3).
if [ "${ULTIME_PLAN:-complet}" = limite512 ]; then
  journal "ultime : plan limite512 (témoin des alternances : morceaux de 512, MTP 3)"
  U_MEILLEUR_MBT=512; U_MEILLEUR_K=3; U_MEILLEUR_API=1
  DEBITS_ULTIME_LIMITE="${DEBITS_ULTIME_LIMITE:-197,220,240,260,280,300}"
  u_etape limite512 150 u_limite31 || return 1
  U_TEMOIN_MBT=512; U_DEBIT="${DEBIT_ULTIME_31:-240}"
  u_etape mtp4sur512 115 u_alternance mtp4sur512 512 4 1 || return 1
  u_etape prefill256 115 u_alternance prefill256 256 3 1 || return 1
  return 0
fi
U_DEBIT="${DEBIT_ULTIME_31:-197}"
u_etape prefill1024 65 u_alternance prefill1024 1024 3 1 || return 1
u_etape prefill512 65 u_alternance prefill512 512 3 1 || return 1
u_etape mtp2 65 u_alternance mtp2 4096 2 1 || return 1
u_etape mtp4 65 u_alternance mtp4 4096 4 1 || return 1
u_etape combinaison 65 u_combinaison || return 1
u_etape limite31 65 u_limite31 || return 1
u_etape bancs 15 u_bancs || return 1
u_26
u_etape sglang 70 u_sglang || return 1
u_etape mtp26 65 u_alternance mtp26 4096 4 1 || return 1
u_etape api26 65 u_alternance api26 4096 3 2 || return 1
u_etape limite26 65 u_limite26 || return 1
