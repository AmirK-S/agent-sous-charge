#!/usr/bin/env bash
# Les marches sur H100 (banc/kernel-plan.md §2.6, « La séance, dans l'ordre, pour E2 »), côté machine louée.
# Lancé et suivi depuis le Mac par pod/marches-h100-mac.sh. Répétition à sec : pod/marches-h100-a-sec.sh.
#
# 0. Étapes communes (pod/seance-commune.sh) : installation, manifeste, minuterie (4 h), serveur MCP, poids de Gemma ;
#    puis la place de l'hôte : `df -B1 /dev/shm` et la limite mémoire du conteneur (cgroup), et le choix écrit d'avance :
#    mémoire < 260 Gio → marches « hôte » sautées ; /dev/shm < 420 Gio → VLLM_USE_SIMPLE_KV_OFFLOAD=1 (le connecteur
#    natif met sa mémoire dans /dev/shm, le simple l'épingle ailleurs) ; sinon le connecteur natif.
# Partout : servir-gemma.sh (arguments épinglés) + --enable-prompt-tokens-details + le réglage retenu au balayage du
# 09/11 (--max-num-batched-tokens 4096 --max-num-seqs 32), robot IA, paliers enchaînés, analyse de la section 7 par
# palier, débit interpolé où le tour p95 atteint 10 s. Arrêt dans une marche : si une fenêtre dépasse 30 s au tour p95
# ou dérive, le moteur saute les paliers plus hauts de cette marche (charge.moteur --arret-p95-s).
# 1. Référence : santé (3 min de vllm bench serve, comme l'essai), 20 conversations au calme, paliers 24 et 28/min.
# 2. Cache sur l'hôte : + --kv-offloading-size 400 --kv-offloading-backend native : paliers 41, 53, 66/min.
# 3. Gabarit (servir-gemma-outils-figes.sh), sans l'hôte : contrôle du préfixe par /tokenize, 20 conversations au
#    calme (réussite comparée à la référence : c'est l'astérisque de cette marche), paliers 41, 49, 60/min.
# 4. Les deux : paliers 66, 75, 90/min.
# 5. resume.json et resume.txt, FIN ; la machine attend la copie finale du Mac (COPIE_OK).
# Reprise : chaque étape faite laisse une marque ; relancer saute ce qui est fait.
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
NOM_SEANCE="${NOM_SEANCE:-marches}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-240}"
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM=8000
PORT_MCP=8765
CARTE="${CARTE:-nvidia-smi}"
MBT="${MBT:-4096}"; MNS="${MNS:-32}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"
HOTE_GIO="${HOTE_GIO:-400}"            # --kv-offloading-size, en Gio
SHM_MIN_GIO="${SHM_MIN_GIO:-420}"      # en dessous : VLLM_USE_SIMPLE_KV_OFFLOAD=1
MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-260}"  # en dessous : marches « hôte » sautées
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}" # préfixe partagé du gabarit, en tokens (5 578 arrondis au bloc de 16)
DEBITS_REFERENCE="${DEBITS_REFERENCE:-24,28}"
DEBITS_HOTE="${DEBITS_HOTE:-41,53,66}"
DEBITS_GABARIT="${DEBITS_GABARIT:-41,49,60}"
DEBITS_CUMUL="${DEBITS_CUMUL:-66,75,90}"
ARRET_P95_S="${ARRET_P95_S:-30}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-240}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-600}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
BENCH_S="${BENCH_S:-180}"; N_CALME="${N_CALME:-20}"; CONCURRENCE="${CONCURRENCE:-2}"
# Réglages persistants : écrits dans la séance au premier lancement, relus à la reprise (pod/reglages-seance.sh)
REGLAGES_NOMS="DUREE_MAX_MIN MBT MNS HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT ARRET_P95_S CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ROBOT ROBOTS_IA BENCH_S N_CALME CONCURRENCE CARTE DEBITS_REFERENCE DEBITS_HOTE DEBITS_GABARIT DEBITS_CUMUL"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
REGLAGE=(--max-num-batched-tokens "$MBT" --max-num-seqs "$MNS")
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"

# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"

# ------------------------------------------------------------------------------------------- 1 à 4. les marches
marche 1 reference gemma       0 "$DEBITS_REFERENCE" sante prefixe calme
marche 2 hote      gemma       1 "$DEBITS_HOTE"
marche 3 gabarit   gemma-figes 0 "$DEBITS_GABARIT" prefixe calme
marche 4 cumul     gemma-figes 1 "$DEBITS_CUMUL" prefixe

# ------------------------------------------------------------------------------------------- 5. fin
py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU"
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-600)"
terminer_seance "résumé dans $SEANCE/resume.txt"
