#!/usr/bin/env bash
# Le pilotage de l'atelier ×30 depuis le Mac (l'orchestrateur), pendant que pod/x30-26b-mac.sh suit la séance :
#   bash pod/atelier/sur-machine.sh --location F [--attendre S] -- <commande>   # une commande dans la file de l'atelier
#   bash pod/atelier/sur-machine.sh --location F --envoyer LOCAL=CHEMIN          # un petit fichier posé sous /workspace/CHEMIN
#   bash pod/atelier/sur-machine.sh --location F --lire CHEMIN                   # un petit fichier lu (64 Kio au plus)
#   bash pod/atelier/sur-machine.sh --location F --fin CHEMIN [--kio N]          # la FIN d'un fichier (16 Kio, 64 au plus)
#   bash pod/atelier/sur-machine.sh --location F --synchroniser                  # le dépôt (commit courant) renvoyé
#   bash pod/atelier/sur-machine.sh --location F --fermer [raison]               # la fermeture de l'atelier
# (--a-sec W à la place de --location : la machine est le dossier W.) La commande tourne sur la machine dans le dépôt
# (/workspace/agent-sous-charge), ENFANT de la séance (la fin de la machine l'arrête avec elle) ; sa sortie et son code
# dans seance/atelier/commandes/<id>.{log,code}. Tout ce qui remonte est borné (64 Kio par appel) et compté dans le
# compteur de trafic montant de la séance (le même que la copie continue : <dest>/<nom>-trafic.json).
# --lire et --fin sont des LECTURES directes, jamais des commandes de la file : elles ne remettent pas à zéro
# l'inactivité de l'atelier (atelier ×N, 19/11 : surveiller seance.log par des commandes « tail » empêchait la fermeture
# automatique ; --lire rendait le DÉBUT d'un long journal, une coupe ancienne).
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/../.." && pwd)"
LOCATION="" A_SEC_W="" ATTENDRE=0 ENVOI="" LIRE="" FIN_F="" KIO=16 SYNC=0 FERMER=0 RAISON="orchestrateur"
while [ $# -gt 0 ]; do
  case "$1" in
    --location) LOCATION="$2"; shift ;; --a-sec) A_SEC_W="$2"; shift ;; --attendre) ATTENDRE="$2"; shift ;;
    --envoyer) ENVOI="$2"; shift ;; --lire) LIRE="$2"; shift ;; --synchroniser) SYNC=1 ;;
    --fin) FIN_F="$2"; shift ;; --kio) KIO="$2"; shift ;;
    --fermer) FERMER=1; [ $# -gt 1 ] && [ "${2#--}" = "$2" ] && { RAISON="$2"; shift; } ;;
    --) shift; break ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
COMMANDE="$*"
if [ -n "$A_SEC_W" ]; then
  W="$A_SEC_W"; COMPTEUR="${COMPTEUR:-}"
  sur() { bash -c "$1"; }
else
  [ -f "$LOCATION" ] || { echo "il faut --location <fichier de pod/louer_vast.py --seance x30>"; exit 2; }
  W=/workspace
  read -r HOTE PORT CLE NOM_LOC < <(python3 -c "import json, os, sys; m = json.load(open(sys.argv[1])); print(m['hote'], m['port_ssh'], m.get('cle_ssh') or '-', os.path.basename(sys.argv[1])[:-len('-machine.json')])" "$LOCATION")
  COMPTEUR="${COMPTEUR:-$(dirname "$LOCATION")/$NOM_LOC-trafic.json}"
  SSH=(ssh -p "$PORT" -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=15
       -o ServerAliveCountMax=4 -o ControlMaster=auto -o "ControlPath=$HOME/.ssh/cm-asc-%C" -o ControlPersist=600)
  [ "$CLE" != - ] && SSH+=(-i "$CLE")
  sur() { timeout "${DELAI_SSH:-120}" "${SSH[@]}" "$HOTE" "$1"; }
fi
AT="$W/seance/atelier"
compter() { [ -n "$COMPTEUR" ] && python3 -c "import sys; sys.path.insert(0, sys.argv[3]); import copier; copier.ajouter_compteur(sys.argv[1], int(sys.argv[2]))" "$COMPTEUR" "$1" "$DEPOT/charge/pod"; return 0; }
borne() { compter 65536; head -c 65536; }

if [ "$FERMER" = 1 ]; then
  R=$(printf '%s' "$RAISON" | LC_ALL=C tr -d "\"'\\\\\`\$;&|<>()" | cut -c1-200)   # sans guillemets ni caractères du shell (les accents restent)
  sur "printf '%s\n' '$R' > $AT/FERMER.tmp && mv -f $AT/FERMER.tmp $AT/FERMER && echo fermeture demandée"; exit $?
fi
if [ -n "$LIRE" ]; then
  case "$LIRE" in /*|*..*) echo "chemin relatif à /workspace, sans « .. »"; exit 2 ;; esac
  sur "head -c 65536 $W/$LIRE" | borne; exit "${PIPESTATUS[0]}"
fi
if [ -n "$FIN_F" ]; then
  case "$FIN_F" in /*|*..*) echo "chemin relatif à /workspace, sans « .. »"; exit 2 ;; esac
  case "$KIO" in ''|*[!0-9]*) echo "--kio : un entier de 1 à 64"; exit 2 ;; esac
  [ "$KIO" -ge 1 ] && [ "$KIO" -le 64 ] || { echo "--kio : un entier de 1 à 64"; exit 2; }
  n_=$(( KIO * 1024 ))
  compter "$n_"
  sur "tail -c $n_ $W/$FIN_F" | head -c "$n_"; exit "${PIPESTATUS[0]}"
fi
if [ -n "$ENVOI" ]; then
  loc="${ENVOI%%=*}"; rel="${ENVOI#*=}"
  case "$rel" in /*|*..*) echo "chemin relatif à /workspace, sans « .. »"; exit 2 ;; esac
  [ -f "$loc" ] && [ "$(wc -c < "$loc")" -le 5242880 ] || { echo "fichier absent ou de plus de 5 Mio : $loc"; exit 2; }
  h=$(shasum -a 256 "$loc" | cut -c1-64)
  sur "mkdir -p \$(dirname $W/$rel) && cat > $W/$rel.tmp && mv -f $W/$rel.tmp $W/$rel" < "$loc" || exit 1
  h2=$(sur "sha256sum $W/$rel 2>/dev/null || shasum -a 256 $W/$rel" | cut -c1-64)
  [ "$h" = "$h2" ] && echo "envoyé : $loc → $W/$rel (empreinte vérifiée)" || { echo "empreinte différente sur la machine"; exit 1; }
  exit 0
fi
if [ "$SYNC" = 1 ]; then
  # le script de la séance en cours n'est jamais remplacé (bash le lit au fil de l'exécution)
  if [ -n "$A_SEC_W" ]; then (cd "$DEPOT" && git ls-files -z --cached --others --exclude-standard | xargs -0 tar -cf -) | tar -xf - -C "$W/agent-sous-charge" --exclude=pod/x30-26b.sh
  else (cd "$DEPOT" && git archive HEAD) | DELAI_SSH=600 sur "tar -xf - -C $W/agent-sous-charge --exclude=pod/x30-26b.sh"; fi || exit 1
  sur "echo $(git -C "$DEPOT" rev-parse HEAD) > $W/agent-sous-charge/COMMIT-ATELIER"
  echo "dépôt synchronisé ($(git -C "$DEPOT" rev-parse --short HEAD)), pod/x30-26b.sh gardé"; exit 0
fi
[ -n "$COMMANDE" ] || { echo "rien à faire (voir l'en-tête)"; exit 2; }
id="$(date +%Y%m%d-%H%M%S)-$$"
printf '%s\n' "$COMMANDE" > "${TMPDIR:-/tmp}/x30-cmd-$id"
sur "[ -f $AT/PRET ] || { echo 'atelier pas encore ouvert'; exit 3; }; [ -f $AT/FERMER ] && { echo 'atelier fermé'; exit 3; }; cat > $AT/file/$id.tmp && mv -f $AT/file/$id.tmp $AT/file/$id.cmd && echo $id" < "${TMPDIR:-/tmp}/x30-cmd-$id"
r=$?; rm -f "${TMPDIR:-/tmp}/x30-cmd-$id"
[ "$r" = 0 ] || exit "$r"
[ "$ATTENDRE" = 0 ] && exit 0
fin=$(( $(date +%s) + ATTENDRE ))
while [ "$(date +%s)" -lt "$fin" ]; do
  c=$(sur "cat $AT/commandes/$id.code 2>/dev/null")
  if [ -n "$c" ]; then sur "tail -c 65536 $AT/commandes/$id.log" | borne; exit "$c"; fi
  sleep 5
done
echo "commande $id toujours en cours après $ATTENDRE s (sortie : --lire seance/atelier/commandes/$id.log)"; exit 124
