#!/usr/bin/env bash
# La fin de la machine (clôture v9) : le SEUL propriétaire des actions de fin (troisième relecture de Sol, 17/11).
# Armée par le script onstart de la création (pod/louer_vast.py), donc dès le démarrage de l'instance, avant tout SSH ;
# relancée sans effet par pod/cloture-26b.sh si elle tourne déjà. À l'échéance absolue moins sa marge, à la demande de
# fin ($W/fin/demande-fin, fin normale), ou 5 min après la mort de la séance :
#   1. elle arrête tous les producteurs (séance, générateur, vLLM, collecte, routeur, processus de la carte) et vérifie
#      qu'ils sont morts ;
#   2. elle écrit l'archive dans un fichier temporaire, contrôle chaque code de retour, calcule l'empreinte, puis publie
#      archive, empreinte et $W/fin/archive.json (instance, exécution, empreinte) par des renommages atomiques ;
#   3. si le Mac dépose $W/fin/preuve.txt égal à « <instance> <exécution> <empreinte de CETTE archive> » : destruction ;
#      sinon (pas de preuve, preuve d'une autre exécution ou d'une autre archive) : ARRÊT, jamais la destruction.
# Une instance arrêtée puis redémarrée (récupération manuelle, pod/recuperer-cloture.sh) : l'archive publiée est
# gardée telle quelle, une fenêtre de RECUP_S secondes attend la preuve, puis destruction ou nouvel arrêt.
# (protocole v10, § 5) FIN_ARRET_CONSERVE=1 (variable, ou « 1 » dans $W/fin/arret-conserve, écrit par la séance) : après la
# copie vérifiée et la preuve liée, ARRÊT avec le disque conservé (poids, environnement) au lieu de la destruction, l'état
# réel vérifié ($W/fin/conservee). Sans preuve : l'arrêt de toujours. Sans l'option : la destruction de toujours.
# Redémarrée après un arrêt conservé : l'ancienne preuve est mise de côté (jamais de destruction sur elle), puis comme
# une récupération.
#   FIN_ABSOLUE_EPOCH=… [W=/workspace] [SIMULATION=1] bash fin_machine.sh
# (pas de « set -u » : une variable vide ne doit jamais tuer le seul propriétaire de la fin)
W="${W:-/workspace}"; D="$W/fin"; A="$W/seance-finale.tar.zst"; mkdir -p "$D"
journal() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) fin : $*" >> "$D/fin.log"; }
for v in CONTAINER_ID CONTAINER_API_KEY; do
  if [ -z "${!v:-}" ] && [ -r /proc/1/environ ]; then val=$(tr '\0' '\n' < /proc/1/environ | sed -n "s/^$v=//p" | head -1); [ -n "$val" ] && export "$v=$val"; fi
done
ID="${CONTAINER_ID:-${ID_INSTANCE:-inconnue}}"; API="${VAST_API:-https://console.vast.ai/api/v0}"
# déjà en marche ? l'identité du processus est vérifiée (sa ligne de commande), pas seulement kill -0 : après un
# redémarrage, un ancien pid peut appartenir à un autre processus
cmd_de() { { tr '\0' ' ' < "/proc/$1/cmdline"; } 2>/dev/null || ps -o command= -p "$1" 2>/dev/null; }
ancien=$(cat "$D/pid" 2>/dev/null)
if [ -n "$ancien" ] && [ "$ancien" != "$$" ] && kill -0 "$ancien" 2>/dev/null && cmd_de "$ancien" | grep -q fin_machine; then exit 0; fi
echo $$ > "$D/pid"
[ -s "$D/echeance" ] || echo "${FIN_ABSOLUE_EPOCH:?FIN_ABSOLUE_EPOCH manquant}" > "$D/echeance"
FIN=$(cat "$D/echeance")   # la première échéance reçue est gardée (une reprise ne la repousse pas)
ATTENTE_PREUVE_S="${ATTENTE_PREUVE_S:-600}"; MARGE_S="${MARGE_S:-$(( ATTENTE_PREUVE_S + 300 ))}"
RECUPERATION=0
if [ -f "$D/conservee" ]; then   # (v10) redémarrée après un arrêt avec disque conservé
  mv -f "$D/preuve.txt" "$D/preuve-avant-conservation-$(date +%s).txt" 2>/dev/null
  mv -f "$D/conservee" "$D/conservee-precedente"; touch "$D/arretee"
  journal "redémarrée après un arrêt avec disque conservé : l'ancienne preuve est mise de côté"
fi
if [ -f "$D/arretee" ]; then
  FIN=$(( $(date +%s) + ${RECUP_S:-2700} )); MARGE_S="${RECUP_S:-2700}"; RECUPERATION=1; rm -f "$D/arretee"
  journal "relancée après un arrêt (récupération manuelle) : preuve attendue jusqu'à $FIN, puis destruction ou nouvel arrêt"
else
  journal "armée : instance $ID, échéance $FIN, fin commencée au plus tard à $(( FIN - MARGE_S ))"
fi

api() {   # api <méthode> <corps JSON ou vide> : 0 si Vast répond « success »
  [ -n "${CONTAINER_API_KEY:-}" ] || return 1
  local r; r=$(curl -s -m 30 -X "$1" -H "Authorization: Bearer $CONTAINER_API_KEY" -H 'Content-Type: application/json' \
               ${2:+-d "$2"} "$API/instances/$ID/")
  case "$r" in *'"success": true'*|*'"success":true'*) return 0 ;; esac
  journal "API de Vast : ${r:0:160}"; return 1
}
# (troisième relecture de Sol du 18/11, P0-1) un « success » de l'API ne termine rien : l'état RÉEL est relu après
# chaque demande ; arrêtée seulement si actual_status vaut stopped ou exited, détruite seulement si l'instance a disparu
# (ETAT_REEL_TEST : un état imposé, pour les tests)
etat_reel() {   # « arretee », « absente », « marche » ou « illisible »
  [ -n "${ETAT_REEL_TEST:-}" ] && { cat "$ETAT_REEL_TEST" 2>/dev/null || echo illisible; return; }
  [ -n "${CONTAINER_API_KEY:-}" ] || { echo illisible; return; }
  local r code
  r=$(curl -s -m 30 -w '\n%{http_code}' -H "Authorization: Bearer $CONTAINER_API_KEY" "$API/instances/$ID/" 2>/dev/null)
  code=$(printf '%s' "$r" | tail -1); r=$(printf '%s' "$r" | sed '$d')
  case "$code" in 404|410) echo absente; return ;; esac
  case "$r" in *'"instances": null'*|*'"instances":null'*|*'"instances": {}'*|*'"instances":{}'*|*'"instances": []'*|*'"instances":[]'*) echo absente; return ;; esac
  case "$r" in *'"actual_status": "stopped"'*|*'"actual_status":"stopped"'*|*'"actual_status": "exited"'*|*'"actual_status":"exited"'*) echo arretee; return ;; esac
  [ -n "$r" ] && echo marche || echo illisible
}
arbre() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do arbre "$p"; done; echo "$1"; }
# (essai LFM2, huitième relecture de Sol, B3) nvidia-smi borné : un pilote bloqué ne retarde plus l'archive ni la demande
# d'arrêt de la machine (rien d'autre ne change : même ordre, même logique)
pids_carte() { command -v nvidia-smi > /dev/null 2>&1 || { [ "${SIMULATION:-0}" = 1 ] && return 0; return 2; }; local o; o=$(timeout -k 5 "${SMI_TIMEOUT_S:-20}" nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null) || return 2; printf '%s\n' "$o" | tr -d ' '; }   # code 2 : carte illisible (échec ou délai), jamais lu comme « aucun producteur » (relecture 9 de Sol, B3 bis)
arreter_producteurs() {   # code 1 si un producteur survit
  local tous="" p f
  # à sec seulement : un producteur qui survit (un processus qui ne meurt pas ne se fabrique pas sur le Mac)
  if [ "${SIMULATION:-0}" = 1 ] && [ -n "${PRODUCTEUR_IMMORTEL_TEST:-}" ]; then journal "producteur encore vivant : ${PRODUCTEUR_IMMORTEL_TEST} (simulé)"; return 1; fi
  # (porte 0, relecture de Sol du 20/11, P0) l'installation des candidats en fond (pod/atelier/candidats.sh : téléchargement,
  # conversion) écrit dans la séance : arrêtée et vérifiée avant l'archive, comme les autres producteurs
  for f in seance.pid collecte.pid routeur.pid vllm.pid mcp.pid seance/etapes/candidats.pid; do
    p=$(cat "$W/$f" 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null && tous="$tous $(arbre "$p")"
  done
  local pc; pc=$(pids_carte) || { journal "carte illisible (nvidia-smi en échec ou hors délai) : producteurs de la carte non vérifiables"; return 1; }
  tous="$tous $pc"
  [ -n "${tous// /}" ] || return 0
  journal "arrêt des producteurs :$tous"
  kill -TERM $tous 2>/dev/null
  for _ in $(seq 30); do
    local vivant=0; for p in $tous; do kill -0 "$p" 2>/dev/null && vivant=1; done
    [ "$vivant" = 0 ] && return 0; sleep 1
  done
  kill -KILL $tous 2>/dev/null; sleep 2
  for p in $tous; do kill -0 "$p" 2>/dev/null && { journal "producteur encore vivant : $p"; return 1; }; done
  return 0
}
archiver() {   # l'archive : écrite à côté, chaque retour contrôlé, publiée par renommage, l'empreinte après, archive.json en dernier
  # (relecture de Sol du 18/11, debug-mps, P0-2) les journaux du démon MPS (hors de la séance : $MPS_DIR/mps-log), COMPLETS,
  # dans la séance avant l'archive : la destruction après la preuve ne les emporte plus
  local m_="${MPS_DIR:-/tmp}/mps-log"
  if [ -d "$m_" ] && [ -d "$W/seance" ]; then
    mkdir -p "$W/seance/mps-log-fin" && cp -p "$m_/"* "$W/seance/mps-log-fin/" 2>/dev/null
    journal "journaux MPS complets copiés dans la séance avant l'archive ($(du -sk "$W/seance/mps-log-fin" 2>/dev/null | cut -f1) Kio)"
  fi
  [ -d "$W/seance" ] || { journal "pas de dossier de séance : rien à archiver"; return 1; }
  # (relecture de Sol de l'atelier SGLang et 4 bits, P1) la place de l'archive contrôlée avant de l'écrire : au plus la taille
  # de la séance plus 1 Gio ; sinon les fichiers lourds REPRODUCTIBLES (poids fusionnés et quantifiés, venv de SGLang et de
  # llm-compressor, caches) sont effacés d'abord (la séance est finie) ; toujours court : pas d'archive (donc pas de preuve :
  # l'arrêt), dit
  local besoin_ libre_
  besoin_=$(( $(du -sk "$W/seance" 2>/dev/null | cut -f1) + 1048576 )); libre_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {print $4}')
  if [ -n "$libre_" ] && [ "$libre_" -lt "$besoin_" ]; then
    journal "archive : $((libre_ / 1048576)) Gio libres pour $((besoin_ / 1048576)) Gio : poids et venv reproductibles effacés d'abord"
    rm -rf "$W"/gemma-4-26B-A4B-distille* "$W/venv-sglang" "$W/venv-lc" "$W/uv-cache-sglang" "$W/hf/hub/models--google--gemma-4-26B-A4B-it" \
      "$W/hf/hub/models--google--gemma-4-31B-it" "$W/hf/hub/models--google--gemma-4-31B-it-assistant" 2>/dev/null
    libre_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {print $4}')
    [ "$libre_" -ge "$besoin_" ] || { journal "archive : DISQUE INSUFFISANT ($((libre_ / 1048576)) Gio libres, $((besoin_ / 1048576)) exigés) : pas d'archive"; return 1; }
  fi
  local ex sha octets
  rm -f "$A.tmp" "$A.sha256.tmp" "$D/archive.json.tmp"
  if command -v zstd > /dev/null 2>&1; then
    tar -C "$W" --exclude=seance/envoi -cf - seance | zstd -T0 -3 -q -f -o "$A.tmp"
    local codes=("${PIPESTATUS[@]}")
    [ "${codes[0]}" = 0 ] && [ "${codes[1]}" = 0 ] || { journal "archive : tar ou zstd en échec (${codes[*]})"; return 1; }
  else
    tar -C "$W" --exclude=seance/envoi -czf "$A.tmp" seance || { journal "archive : tar en échec"; return 1; }
  fi
  sha=$( { sha256sum "$A.tmp" 2>/dev/null || shasum -a 256 "$A.tmp"; } | cut -c1-64)
  [ ${#sha} = 64 ] || { journal "archive : empreinte illisible"; return 1; }
  octets=$(wc -c < "$A.tmp" | tr -d ' ')
  ex=$(cat "$W/seance/execution" 2>/dev/null || echo aucune)
  # (18/11) la fenêtre d'attente de la preuve dimensionnée sur la taille de l'archive et le débit montant mesuré par le Mac
  # ($D/debit-montant, écrit par le Mac à chaque copie ; sans mesure, ATTENTE_PREUVE_S comme avant) : 3 tentatives de
  # 3 × taille / débit + 60 s, + 120 s ; au moins ATTENTE_PREUVE_S ; jamais au-delà de l'échéance absolue (au-delà, la
  # machine s'arrête : le budget d'abord)
  local deb att reste
  deb=$(cat "$D/debit-montant" 2>/dev/null | tr -cd '0-9')
  if [ -n "$deb" ] && [ "$deb" -gt 0 ]; then att=$(( 3 * (3 * octets / deb + 60) + 120 )); else att=$ATTENTE_PREUVE_S; fi
  [ "$att" -lt "$ATTENTE_PREUVE_S" ] && att=$ATTENTE_PREUVE_S
  reste=$(( FIN - $(date +%s) )); [ "$RECUPERATION" = 0 ] && [ "$att" -gt "$reste" ] && [ "$reste" -gt "$ATTENTE_PREUVE_S" ] && att=$reste
  [ "$RECUPERATION" = 0 ] && [ "$att" -gt "$reste" ] && att=$ATTENTE_PREUVE_S
  LIMITE_PREUVE=$(( $(date +%s) + att ))
  echo "$sha  seance-finale.tar.zst" > "$A.sha256.tmp" || return 1
  mv -f "$A.tmp" "$A" && mv -f "$A.sha256.tmp" "$A.sha256" || { journal "archive : publication en échec"; return 1; }
  printf '{"instance": "%s", "execution": "%s", "empreinte": "%s", "octets": %s, "t": %s, "destructible": %s, "preuve_jusqu_a": %s}\n' "$ID" "$ex" "$sha" "$octets" "$(date +%s)" "$IMMOBILE" "$LIMITE_PREUVE" > "$D/archive.json.tmp" \
    && mv -f "$D/archive.json.tmp" "$D/archive.json" || return 1
  journal "ARCHIVE publiée : $A ($octets octets), exécution $ex, empreinte $sha, destruction $( [ "$IMMOBILE" = true ] && echo permise || echo INTERDITE)"
}
conserve_demande() { [ "${FIN_ARRET_CONSERVE:-0}" = 1 ] || [ "$(cat "$D/arret-conserve" 2>/dev/null)" = 1 ]; }
arreter_machine() {   # jamais la destruction : la carte n'est plus facturée, le disque garde l'archive
  # arreter_machine conserve : (v10) l'arrêt VOULU après la copie vérifiée et la preuve (FIN_ARRET_CONSERVE=1)
  if [ "${1:-}" = conserve ]; then
    touch "$D/conservee"
    journal "ARRÊT AVEC DISQUE CONSERVÉ de l'instance $ID (copie vérifiée et preuve liée reçues ; FIN_ARRET_CONSERVE=1)"
    if [ "${SIMULATION:-0}" = 1 ]; then echo "arret-conserve" > "$D/action"; exit 0; fi
  else
    touch "$D/arretee"
    journal "ARRÊT de l'instance $ID (pas de preuve de copie liée à cette archive)"
    if [ "${SIMULATION:-0}" = 1 ]; then echo "arret" > "$D/action"; exit 0; fi
  fi
  for k in $(seq 20); do
    api PUT '{"state": "stopped"}'; sleep "${ATTENTE_ETAT_S:-20}"
    e=$(etat_reel); if [ "$e" = arretee ] || [ "$e" = absente ]; then journal "arrêtée (état réel : $e)"; exit 0; fi
    journal "arrêt demandé, état réel encore « $e » (essai $k) : on continue"; sleep "${ATTENTE_ETAT_S:-10}"
  done
  # (deuxième relecture de Sol du 18/11, P0-1, tranché par l'orchestrateur) JAMAIS d'abandon : les essais continuent à
  # intervalle croissant borné (1, 2, 5, puis 10 min), une alerte écrite à chaque échec ($D/ALERTE-arret-impossible
  # porte le dernier) ; la garde du Mac fait de même de son côté
  k=0
  while true; do
    k=$((k + 1)); case "$k" in 1) p=60 ;; 2) p=120 ;; 3) p=300 ;; *) p=600 ;; esac
    journal "ALERTE : l'arrêt échoue (essai lent $k) ; nouvel essai dans $((p / 60)) min"
    date -u +%Y-%m-%dT%H:%M:%SZ > "$D/ALERTE-arret-impossible"
    sleep "$p"
    api PUT '{"state": "stopped"}'; sleep "${ATTENTE_ETAT_S:-20}"
    e=$(etat_reel); if [ "$e" = arretee ] || [ "$e" = absente ]; then journal "arrêtée (essai lent $k, état réel : $e)"; rm -f "$D/ALERTE-arret-impossible"; exit 0; fi
  done
}
detruire_machine() {
  journal "DESTRUCTION de l'instance $ID (preuve de copie liée à cette archive reçue)"
  if [ "${SIMULATION:-0}" = 1 ]; then echo "destruction" > "$D/action"; exit 0; fi
  for k in $(seq 10); do
    api DELETE ""; sleep "${ATTENTE_ETAT_S:-15}"
    [ "$(etat_reel)" = absente ] && { journal "détruite (vérifié : instance absente)"; exit 0; }
    sleep "${ATTENTE_ETAT_S:-15}"
  done
  journal "destruction impossible après 10 essais : arrêt à la place"; arreter_machine
}

# ---------------------------------------------------------------- attente
mort=""
while [ "$(date +%s)" -lt $(( FIN - MARGE_S )) ] && [ ! -f "$D/demande-fin" ]; do
  p=$(cat "$W/seance.pid" 2>/dev/null)
  if [ "$RECUPERATION" = 0 ] && [ -n "$p" ] && ! kill -0 "$p" 2>/dev/null; then
    mort="${mort:-$(date +%s)}"
    [ $(( $(date +%s) - mort )) -ge "${GRACE_S:-300}" ] && { journal "la séance est morte sans demande de fin depuis ${GRACE_S:-300} s"; break; }
  else mort=""; fi
  sleep "${PERIODE_S:-15}"
done
# ---------------------------------------------------------------- fin
# (quatrième relecture de Sol, P0-1) : une archive n'autorise la destruction que si TOUS les producteurs ont été
# immobilisés et vérifiés morts avant elle ; sinon elle est faite quand même (elle sert à la copie), et la clôture finit
# par l'ARRÊT, même avec une preuve de copie
IMMOBILE=false
if [ "$RECUPERATION" = 1 ] && [ -f "$A" ] && grep -qs '"destructible": true' "$D/archive.json"; then
  journal "récupération : l'archive publiée est gardée telle quelle"; IMMOBILE=true
else
  journal "fin : $( [ -f "$D/demande-fin" ] && echo "demandée par la séance" || echo "échéance, séance morte ou récupération")"
  if arreter_producteurs; then IMMOBILE=true
  else journal "ATTENTION : des producteurs ont survécu : archive faite quand même, DESTRUCTION INTERDITE pour cette clôture"; fi
  rm -f "$D/archive.json"
  archiver || { journal "pas d'archive publiée : aucune preuve ne peut être acceptée"; arreter_machine; }
fi
attendu="$(sed -n 's/.*"instance": "\([^"]*\)", "execution": "\([^"]*\)", "empreinte": "\([0-9a-f]*\)".*/\1 \2 \3/p' "$D/archive.json")"
limite=${LIMITE_PREUVE:-$(( $(date +%s) + ATTENTE_PREUVE_S ))}; [ "$RECUPERATION" = 1 ] && limite=$FIN
journal "preuve attendue : « $attendu » jusqu'à $limite"
while [ "$(date +%s)" -lt "$limite" ]; do
  if [ -f "$D/preuve.txt" ]; then
    if [ "$(cat "$D/preuve.txt")" = "$attendu" ]; then
      journal "preuve reconnue"
      [ "$IMMOBILE" = true ] && conserve_demande && arreter_machine conserve
      [ "$IMMOBILE" = true ] && detruire_machine
      journal "copie prouvée, mais destruction interdite (producteurs non immobilisés) : ARRÊT"; arreter_machine
    fi
    journal "preuve REFUSÉE (« $(head -c 200 "$D/preuve.txt") ») : d'une autre instance, exécution ou archive"; mv -f "$D/preuve.txt" "$D/preuve-refusee.txt"
  fi
  sleep "${PERIODE_PREUVE_S:-5}"
done
arreter_machine
