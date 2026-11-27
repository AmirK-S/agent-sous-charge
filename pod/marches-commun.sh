#!/usr/bin/env bash
# Outils communs des séances de marches (pod/marches-h100.sh, pod/marches2-h100.sh), chargés par « source » après
# les variables de la séance : étapes communes (seance-commune.sh), place de l'hôte et choix du connecteur, puis les
# fonctions servir, paliers, calme, prefixe et marche.
# shellcheck source=seance-commune.sh
source "$ICI/seance-commune.sh"
journal "réglages $REGLAGES_ORIGINE : $REGLAGES_RESUME"
[ -n "$REGLAGES_NOTES" ] && journal "ATTENTION : à la reprise, l'environnement diffère de la séance (valeurs de la séance gardées) :$REGLAGES_NOTES"
# les poids du premier modèle de la séance (MODELES : gemma, ou gemma26 pour la séance « folie »)
# (location 2 du 22/11) MODELES vide (pod/x30-26b.sh, SFT_SANS_26B=1) : aucun poids de séance à attendre
[ -z "${MODELES// /}" ] || fait "poids-${MODELES%% *}" || { echouer marches "poids de ${MODELES%% *} absents"; terminer_seance "poids absents"; exit 1; }
MAXT=$(py -c "from mcp_banque.banque.agent import MAX_TOKENS; print(MAX_TOKENS)")
ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = scripte ] && ARGS_ROBOT+=(--robots-ia "$ROBOTS_IA")
GIO=1073741824

# ------------------------------------------------------------------------------------------- 0. place de l'hôte
# SHM_LIBRE_OCTETS et MEMOIRE_OCTETS remplacent la lecture (répétition à sec sur le Mac, qui n'a ni l'un ni l'autre).
shm=${SHM_LIBRE_OCTETS:-$(df -B1 /dev/shm 2>/dev/null | awk 'NR==2 {print $4}')}
mem=${MEMOIRE_OCTETS:-}
if [ -z "$mem" ]; then
  for f in /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory/memory.limit_in_bytes; do
    [ -r "$f" ] && { mem=$(cat "$f"); break; }
  done
  # « max » ou une limite absurde (pas de limite) : la mémoire de la machine
  if [ -z "$mem" ] || [ "$mem" = max ] || [ "$mem" -gt $((1 << 50)) ] 2>/dev/null; then
    mem=$(awk '/MemTotal/ {print $2 * 1024}' /proc/meminfo 2>/dev/null)
  fi
fi
shm=${shm:-0}; mem=${mem:-0}
if [ "$mem" -lt $((MEMOIRE_MIN_GIO * GIO)) ]; then
  HOTE_MODE=saute; HOTE_RAISON="mémoire du conteneur $((mem / GIO)) Gio < $MEMOIRE_MIN_GIO Gio : marches « hôte » sautées"
elif [ "${HOTE_CONNECTEUR:-}" = simple ]; then   # campagne : le connecteur mesuré, quelle que soit la machine (Fable B3)
  HOTE_MODE=simple; HOTE_RAISON="connecteur simple imposé (HOTE_CONNECTEUR=simple ; /dev/shm $((shm / GIO)) Gio libres) : VLLM_USE_SIMPLE_KV_OFFLOAD=1"
elif [ "${AGENT_OFFLOAD_PRIVE:-0}" = 1 ]; then
  HOTE_MODE=natif; HOTE_RAISON="natif privé : /dev/shm non requis (une carte)"
elif [ "$shm" -lt $((SHM_MIN_GIO * GIO)) ]; then
  HOTE_MODE=simple; HOTE_RAISON="/dev/shm $((shm / GIO)) Gio libres < $SHM_MIN_GIO Gio : VLLM_USE_SIMPLE_KV_OFFLOAD=1 (connecteur simple, mémoire épinglée hors de /dev/shm)"
else
  HOTE_MODE=natif; HOTE_RAISON="/dev/shm $((shm / GIO)) Gio libres ≥ $SHM_MIN_GIO Gio : connecteur natif"
fi
printf '{"shm_libre_octets": %s, "memoire_octets": %s, "mode": "%s", "raison": "%s", "hote_gio": %s}\n' \
  "$shm" "$mem" "$HOTE_MODE" "$HOTE_RAISON" "$HOTE_GIO" > "$SEANCE/hote.json"
journal "place de l'hôte : /dev/shm $((shm / GIO)) Gio libres, mémoire du conteneur $((mem / GIO)) Gio ; choix : $HOTE_RAISON"
ARGS_HOTE=(--kv-offloading-size "$HOTE_GIO" --kv-offloading-backend native)

# ------------------------------------------------------------------------------------------- outils des marches
# servir <dossier> <script : gemma ou gemma-figes> <hôte : 0 ou 1> : démarre le service de la marche (code 1 sinon).
servir() {
  local d="$1" s="$2" h="$3" r
  local args=("${REGLAGE[@]}" ${ARGS_EN_PLUS[@]+"${ARGS_EN_PLUS[@]}"})
  [ "$h" = 1 ] && args+=("${ARGS_HOTE[@]}")
  [ "$PORT_VLLM" != 8000 ] && args+=(--port "$PORT_VLLM")   # deux machines à sec sur un même Mac (le dernier --port l'emporte)
  [ "$h" = 1 ] && [ "$HOTE_MODE" = simple ] && export VLLM_USE_SIMPLE_KV_OFFLOAD=1
  servir_demarrer "$s" "$d" "${args[@]}"; r=$?
  unset VLLM_USE_SIMPLE_KV_OFFLOAD
  if [ "$h" = 1 ]; then
    grep -iE "offload|kv_connector|KVConnector|kv_transfer|cpu_bytes" "$d/vllm.log" | head -20 > "$d/connecteur.txt"
    journal "$(basename "$(dirname "$d")") : connecteur : $(head -1 "$d/connecteur.txt" | cut -c1-200)"
  fi
  return $r
}
# paliers_grille <dossier> <d1,…,dn> [arguments en plus] (5 à 9 débits croissants) : la règle d'arrêt du protocole v8
# (§ 6), la même partout : on joue le débit du centre (d3 sur 5, d4 sur 7) ; s'il est validé, on monte jusqu'au premier
# palier rejeté ; s'il est rejeté, on descend jusqu'au premier palier validé. Les deux bornes du chiffre (le plus haut
# validé, le rejeté juste au-dessus) sont donc toujours deux débits voisins de la grille. (v7 : départ à d2, et d1 seul
# après un refus ; changé le 16/11 parce que le genou du 31B est net et que le pas de la grille fait la précision.) Un palier rejeté seulement pour l'instrument n'arrête pas la montée et se rejoue en fin de
# marche (§ 12.4, REJOUER_INSTRUMENT fois au plus). Chaque palier est un passage à part (p<débit>/), avec sa chauffe ;
# le rapport de la marche les réunit (charge.marches_outils fusion_grille), et la limite part du plus haut validé.
paliers_grille() {
  local d="$1" g="$2" r=0 deb etat sous k; shift 2
  local liste; IFS=, read -r -a liste <<< "$g"
  local n="${#liste[@]}" c
  [ "$n" -ge 5 ] && [ "$n" -le 9 ] || { journal "$(basename "$d") : grille de $n débits (5 à 9 attendus : $g)"; return 1; }
  c=$(( (n - 1) / 2 ))
  mkdir -p "$d"; : > "$d/grille.txt"
  joue() {   # joue <débit> <sous-dossier> : un palier ; écrit « débit état » dans grille.txt ; état : valide, instrument, rejete
    local deb="$1" sous="$2"; shift 2
    actif
    moteur "$d/$sous" "$deb" "$@" || journal "$(basename "$d") : palier à $deb/min : charge.moteur en erreur"
    [ -f "$d/$sous/journal.jsonl" ] && py -m charge.analyse "$d/$sous/journal.jsonl" > "$d/$sous/analyse.txt" 2>&1
    etat=$(py -m charge.marches_outils palier_etat "$d/$sous" 2>/dev/null || echo rejete)
    echo "$deb $sous $etat" >> "$d/grille.txt"
    journal "$(basename "$d") : palier à $deb/min : $etat ($(py -m charge.marches_outils palier_ligne "$d/$sous" 2>/dev/null))"
  }
  joue "${liste[$c]}" "p${liste[$c]}" "$@"
  if [ "$etat" != rejete ]; then
    for ((k = c + 1; k < n; k++)); do
      # campagne v9 : PLAFOND_INSTRUMENT, le plus haut débit que la capacité mesurée des robots tient avec sa marge ; au-
      # dessus rien n'est joué, et le chiffre publié devient « au moins …, limité par l'instrument » (plafond-instrument.txt)
      if [ -n "${PLAFOND_INSTRUMENT:-}" ] && [ "${liste[$k]}" -gt "$PLAFOND_INSTRUMENT" ]; then
        journal "$(basename "$d") : palier à ${liste[$k]}/min NON JOUÉ : au-dessus de ce que tient l'instrument ($PLAFOND_INSTRUMENT/min, capacité des robots)"
        echo "${liste[$k]} $PLAFOND_INSTRUMENT" > "$d/plafond-instrument.txt"; break
      fi
      joue "${liste[$k]}" "p${liste[$k]}" "$@"; [ "$etat" = rejete ] && break
    done
  else
    for ((k = c - 1; k >= 0; k--)); do joue "${liste[$k]}" "p${liste[$k]}" "$@"; [ "$etat" = rejete ] || break; done
  fi
  # les paliers tombés pour l'instrument, rejoués en fin de marche
  for k in $(seq "${REJOUER_INSTRUMENT:-2}"); do
    for deb in $(awk '$3 == "instrument" {print $1}' "$d/grille.txt" | sort -u); do
      awk -v x="$deb" '$1 == x {e = $3} END {exit e == "instrument" ? 0 : 1}' "$d/grille.txt" || continue
      journal "$(basename "$d") : palier à $deb/min tombé pour l'instrument : rejoué en fin de marche ($k/${REJOUER_INSTRUMENT:-2})"
      joue "$deb" "p$deb-r$k" "$@"
    done
  done
  journal "$(basename "$d") : $(py -m charge.marches_outils fusion_grille "$d")"
  journal "$(basename "$d") : $(py -m charge.reperage_outils limite "$d" 2>&1 | tail -1)"
  return $r
}
# moteur <dossier> <débits> [arguments en plus] : un passage de charge.moteur (paliers enchaînés) dans <dossier>
moteur() {
  local d="$1" debits="$2"; shift 2
  mkdir -p "$d"
  local pids="{\"modele\": $SERVICE}"; [ -n "${PIDS_JSON:-}" ] && pids="$PIDS_JSON"   # PIDS_JSON : plusieurs instances (v9)
  BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp" py -m charge.moteur --banc e1 --url "http://127.0.0.1:$PORT_VLLM" \
    --modele "$ID" --partie "${PARTIE:-dev}" --graine "${GRAINE:-2026}" --paliers "$debits" "${ARGS_ROBOT[@]}" ${ROBOT_IA_JSON:+--robot-ia "$ROBOT_IA_JSON"} --max-tokens "$MAXT" --carte "$CARTE" \
    --chauffe-min-s "$CHAUFFE_MIN_S" --chauffe-max-s "$CHAUFFE_MAX_S" --stabilite-s "$STABILITE_S" \
    --fenetre-s "$FENETRE_S" --vidage-max-s "$VIDAGE_MAX_S" --facteur-reflexion "$FACTEUR_REFLEXION" \
    --arret-p95-s "$ARRET_P95_S" ${TEXTES:+--textes "$TEXTES"} "$@" --traces fichier --pids "$pids" --sortie "$d" > "$d/moteur.log" 2>&1
}
# paliers <dossier> <débits> [arguments de charge.moteur en plus] : escalier de la marche, puis analyse (rapport.json,
# analyse.txt, limite.json). Un palier rejeté pour panne de l'instrument (robot, générateur : protocole, point 4) est
# rejoué seul, REJOUER_INSTRUMENT fois au plus (2 par défaut, 0 : jamais) ; la tentative rejetée reste publiée
# (rapport-initial.json, rejeu-<débit>-<n>/) et le rapport de la marche prend la dernière tentative.
paliers() {
  local d="$1" debits="$2" r=0 essai deb a_rejouer; shift 2
  moteur "$d" "$debits" "$@" || r=1
  [ -f "$d/journal.jsonl" ] || return $r
  py -m charge.analyse "$d/journal.jsonl" > "$d/analyse.txt" 2>&1
  grep -q '"arret_anticipe"' "$d/journal.jsonl" && journal "$(basename "$d") : $(py -m charge.marches_outils arret "$d")"
  essai=1
  while [ "$essai" -le "${REJOUER_INSTRUMENT:-2}" ]; do
    a_rejouer=$(py -m charge.marches_outils a_rejouer "$d")
    [ -n "$a_rejouer" ] || break
    for deb in $a_rejouer; do
      journal "$(basename "$d") : palier à $deb/min rejeté pour panne de l'instrument : rejoué seul ($essai/${REJOUER_INSTRUMENT:-2})"
      actif
      moteur "$d/rejeu-$deb-$essai" "$deb" "$@" || journal "$(basename "$d") : rejeu du palier à $deb/min : charge.moteur en erreur"
      [ -f "$d/rejeu-$deb-$essai/journal.jsonl" ] && py -m charge.analyse "$d/rejeu-$deb-$essai/journal.jsonl" > "$d/rejeu-$deb-$essai/analyse.txt" 2>&1
    done
    journal "$(basename "$d") : $(py -m charge.marches_outils fusionner "$d")"
    essai=$((essai + 1))
  done
  journal "$(basename "$d") : $(py -m charge.reperage_outils limite "$d" 2>&1 | tail -1)"
  return $r
}
# calme <dossier> [n] [concurrence] [arguments en plus] : conversations de développement au calme (palier zéro, réussite)
calme() {
  local d="$1" n="${2:-$N_CALME}" k="${3:-$CONCURRENCE}"; shift; [ $# -gt 0 ] && shift; [ $# -gt 0 ] && shift
  BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp" py -m charge.calme --banc e1 --url "http://127.0.0.1:$PORT_VLLM" \
    --modele "$ID" --n "$n" --concurrence "$k" --partie "${PARTIE:-dev}" --graine "${GRAINE:-2026}" "${ARGS_ROBOT[@]}" ${ROBOT_IA_JSON:+--robot-ia "$ROBOT_IA_JSON"} --max-tokens "$MAXT" \
    --carte "$CARTE" --traces non ${TEXTES:+--textes "$TEXTES"} "$@" --sortie "$d" > "$d.log" 2>&1
}
# prefixe <dossier> : préfixe partagé et caches gardés, par le /tokenize du serveur (pod/verifier_gabarit.py --url)
prefixe() {
  local d="$1"
  "$VTAU/bin/python" -I "$ICI/verifier_gabarit.py" "$ICI/marches-conversations-controle.json" --url "http://127.0.0.1:$PORT_VLLM" \
    --modele "$ID" --etiquette serveur --sortie "$d/prefixe.json" > "$d/prefixe.log" 2>&1
  journal "$(basename "$d") : préfixe : $(py -m charge.marches_outils prefixe "$d/prefixe.json" "$PREFIXE_ATTENDU")"
  py -c "import sys; from charge.marches_outils import prefixe; sys.exit(0 if prefixe('$d/prefixe.json', $PREFIXE_ATTENDU)['tenu'] else 1)"
}

# marche <n°> <nom> <script> <hôte> <débits> [actions…] : actions sante, prefixe, calme, ou toute fonction
# action_<nom> définie par le script de la séance (appelée avec le dossier de la marche, avant les paliers ;
# « -paliers » saute les paliers). PALIERS_EN_PLUS : arguments de charge.moteur en plus pour cette marche.
marche() {
  local n="$1" nom="$2" s="$3" h="$4" debits="$5"; shift 5
  local D="$SEANCE/m$n-$nom" x
  fait "m$n" && { journal "marche $n ($nom) : déjà faite"; return; }
  if [ "$h" = 1 ] && [ "$HOTE_MODE" = saute ]; then
    journal "marche $n ($nom) : sautée ($HOTE_RAISON)"; echo "$HOTE_RAISON" > "$ETAPES/m$n.saute"; marquer "m$n"; return
  fi
  mkdir -p "$D"
  journal "marche $n ($nom) : service, débits $debits clients/min"
  if ! servir "$D/service" "$s" "$h"; then
    echouer "m$n" "le service ne démarre pas (voir $D/service/vllm.log)"; servir_arreter; return 1
  fi
  journal "marche $n ($nom) : servi sous le nom $ID ; moteur d'attention : $(head -1 "$D/service/attention.txt" | cut -c1-150)"
  for x in "$@"; do
    case "$x" in
      sante)
        fait "m$n-sante" && continue; actif
        if timeout $((BENCH_S + 300)) "$W/venv/bin/vllm" bench serve --backend openai-chat \
             --base-url "http://127.0.0.1:$PORT_VLLM" --endpoint /v1/chat/completions --model "$ID" \
             --dataset-name random --random-input-len 3000 --random-output-len 200 \
             --request-rate 2 --num-prompts $((BENCH_S * 2)) --seed 0 \
             --save-result --result-dir "$D" --result-filename sante.json > "$D/sante.log" 2>&1; then
          marquer "m$n-sante"; journal "marche $n : santé : $(py -m charge.reperage_outils ligne-bench "$D/sante.json")"
        else
          echouer "m$n-sante" "vllm bench serve (voir sante.log) ; la séance continue"
        fi ;;
      prefixe)
        # Avec le gabarit figé, le préfixe partagé doit atteindre PREFIXE_ATTENDU : sinon le gabarit n'agit pas (09/11 :
        # 3 545 tokens, format de contenu « openai ») et la marche mesurerait autre chose qu'elle-même : elle s'arrête
        # (PREFIXE_BLOQUANT=0 pour continuer quand même). Sans le gabarit, le contrôle est seulement relevé.
        fait "m$n-prefixe" && continue; actif
        if prefixe "$D" || case "$s" in *-figes) false ;; *) true ;; esac; then marquer "m$n-prefixe"
        elif [ "${PREFIXE_BLOQUANT:-1}" = 1 ]; then
          echouer "m$n" "GABARIT INACTIF : préfixe partagé sous $PREFIXE_ATTENDU tokens (voir $D/prefixe.json) ; marche arrêtée, aucun palier joué"
          echo "gabarit inactif" > "$ETAPES/m$n-prefixe.echec"
          servir_arreter; return 1
        else
          journal "ATTENTION : gabarit inactif à la marche $n, mesurée quand même (PREFIXE_BLOQUANT=0)"; marquer "m$n-prefixe"
        fi ;;
      calme)
        fait "m$n-calme" && continue; actif
        if calme "$D/calme"; then marquer "m$n-calme"; journal "marche $n : calme : $(py -m charge.marches_outils calme "$D/calme")"
        else echouer "m$n-calme" "charge.calme (voir calme.log)"; fi ;;
      -paliers) ;;
      *)
        fait "m$n-$x" && continue; actif
        if "action_$x" "$D"; then marquer "m$n-$x"; else echouer "m$n-$x" "action $x (voir $D)"; fi ;;
    esac
  done
  actif
  case " $* " in
    *" -paliers "*) marquer "m$n" ;;
    *) case "$debits" in grille:*) f=paliers_grille ;; *) f=paliers ;; esac
       if "$f" "$D" "${debits#grille:}" ${PALIERS_EN_PLUS[@]+"${PALIERS_EN_PLUS[@]}"}; then marquer "m$n"
       else echouer "m$n" "charge.moteur (voir $D/moteur.log)"; fi ;;
  esac
  declare -F "apres_$nom" > /dev/null && "apres_$nom" "$D"
  servir_arreter || {
    rm -f "$ETAPES/m$n.fait"
    echouer "m$n" "arrêt incomplet, démarrage suivant interdit"
    return 1
  }
  return 0
}

