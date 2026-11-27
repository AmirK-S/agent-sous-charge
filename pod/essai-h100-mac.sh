#!/usr/bin/env bash
# Essai rapide sur H100, côté Mac : la seule commande à lancer une fois la machine louée.
#   bash pod/essai-h100-mac.sh --loueur vast --id <id instance> --hote root@<ip> --port-ssh <port> [--cle ~/.ssh/id_ed25519]
#
# 1. envoie le dépôt (commit courant) et la clé OpenRouter (jamais affichée) sur la machine ;
# 2. lance pod/essai-h100.sh sur la machine, détaché (il survit à la coupure du Mac ; la minuterie aussi) ;
# 3. toutes les 5 minutes : copie des données vers ~/.cache/agent-sous-charge/seances/<nom>/ et dernière ligne du journal ;
# 4. quand la machine écrit FIN : copie finale vérifiée (empreintes SHA-256 identiques des deux côtés) ;
# 5. seulement alors, destruction de la machine avec la clé d'Amir (Vast : DELETE /api/v0/instances/<id> ;
#    Runpod : DELETE /v1/pods/<id>), puis vérification par l'API qu'elle n'existe plus.
# Relancer la même commande reprend la séance là où elle s'est arrêtée (le script de la machine saute ce qui est fait).
#
# --a-sec DOSSIER : répétition à sec sur le Mac (pod/essai-h100-a-sec.sh) : « machine » = DOSSIER, pas de SSH,
# destruction simulée.
# --detruire-seulement : seulement l'étape 5 (finir une séance à la main) ; refusé tant que la copie finale vérifiée
# de cette séance (--nom) n'existe pas.
# --detruire-jamais-lancee : détruire une machine louée sur laquelle rien n'a été lancé (campagne : B, si A juge la
# capacité des robots insuffisante) ; refusé si la séance --nom a déjà été lancée ($DEST.commit existe).
# Clés lues par charge/cles.py (Vast : ~/.config/vastai/vast_api_key ; Runpod : ~/.runpod/config.toml, [default]
# api_key), vérifiées AVANT de lancer quoi que ce soit : sans clé lisible, la séance ne démarre pas.
# Toute erreur après la location affiche « LA MACHINE EXISTE PEUT-ÊTRE ENCORE ».
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
LOUEUR="" ID="" HOTE="" PORT=22 CLE="" DOSSIER_A_SEC="" NOM="essai-h100-$(date +%Y%m%d-%H%M)" PERIODE=300 SEULEMENT_DETRUIRE=0 JAMAIS_LANCEE=0
ENV_DISTANT="" IMPRIMER_LANCEMENT=0 LAISSER_MINUTERIE=0 SCRIPT=pod/essai-h100.sh SUIVRE_SEULEMENT=0 ENVOIS=()
ARGS_ORIGINE=("$@")
while [ $# -gt 0 ]; do
  case "$1" in
    --loueur) LOUEUR="$2"; shift ;; --id) ID="$2"; shift ;; --hote) HOTE="$2"; shift ;;
    --port-ssh) PORT="$2"; shift ;; --cle) CLE="$2"; shift ;; --nom) NOM="$2"; shift ;;
    --periode) PERIODE="$2"; shift ;; --a-sec) DOSSIER_A_SEC="$2"; shift ;;
    --detruire-seulement) SEULEMENT_DETRUIRE=1 ;;
    --detruire-jamais-lancee) SEULEMENT_DETRUIRE=1; JAMAIS_LANCEE=1 ;;
    --env) ENV_DISTANT="${ENV_DISTANT:+$ENV_DISTANT }$2"; shift ;;   # les --env se cumulent (le dernier gagne sur une même variable)
    --envoyer) ENVOIS+=("$2"); shift ;;        # LOCAL=CHEMIN : un fichier du Mac posé sous /workspace/CHEMIN avant le lancement          # variables pour le script de la machine, ex. "MODELE_TEST=… ARRET_APRES=poids"
    --imprimer-lancement) IMPRIMER_LANCEMENT=1 ;;
    --laisser-la-minuterie) LAISSER_MINUTERIE=1 ;;
    --script) SCRIPT="$2"; shift ;;            # script de la machine : pod/essai-h100.sh (défaut) ou pod/reperage-h100.sh
    --suivre-seulement) SUIVRE_SEULEMENT=1 ;;  # ne rien envoyer ni lancer : suivre une séance qui tourne déjà
    --flux) FLUX="$2"; shift ;;                # journaux suivis en continu (chemins sous /workspace), séparés par des espaces  # essai de la minuterie : pas de destruction par le Mac, suivi jusqu'à la disparition
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
PY="${PY_MAC:-python3}"
# (troisième passe de Sol du 23/11, P1) l'hôte de Vast vient de VAST_RACINE, comme pod/louer_vast.py et pod/loueur_outils.py
# (https://cloud.vast.ai quand console.vast.ai répond 403 à l'adresse du Mac) ; VAST_API explicite (les tests) garde la priorité
VAST_RACINE="${VAST_RACINE:-https://console.vast.ai}"; VAST_RACINE="${VAST_RACINE%/}"
VAST_API="${VAST_API:-$VAST_RACINE/api/v0}"
VAST_API_V1="${VAST_API_V1:-${VAST_API%/api/v0}/api/v1}"   # la liste des instances : GET /api/v1/instances/ (la v0 répond 410)
RUNPOD_REST="${RUNPOD_REST:-https://rest.runpod.io/v1}"
DEST="${DEST:-$HOME/.cache/agent-sous-charge/seances}/$NOM"
case "$DEST" in "$HOME/Desktop"*) echo "refus : pas de données sur le Bureau (iCloud)"; exit 2 ;; esac
mkdir -p "$DEST"
dire() { echo "$(date +%H:%M:%S) mac : $*" | tee -a "$DEST.log"; }
alerte() {  # toute erreur après la location : la machine est peut-être encore là, et facturée
  dire "LA MACHINE EXISTE PEUT-ÊTRE ENCORE ($LOUEUR, $ID) : $* ; elle se détruit seule à la fin de sa minuterie si celle-ci tourne (2 h, ou 15 min sans requête), sinon la supprimer à la main dans la console du loueur"
  exit 1
}

# La commande de lancement, sur la machine. Le 09/11, c'était « cd $W && ( … ) > seance.log … & » : le « & » met en fond
# toute la chaîne « cd && ( … ) », dont la sortie restait celle de SSH ; la session SSH attendait donc la fin du script
# (20 min), et « setsid … || nohup … » relançait le script une seconde fois s'il finissait en erreur. Ici : « ; » au lieu
# de « && », un seul lancement, toutes les sorties redirigées.
commande_lancement() {
  local w="$1" s="agent-sous-charge/$SCRIPT"
  # Si une séance tourne déjà (seance.pid vivant), on ne relance rien : on la suit (09/11).
  echo "cd $w || exit 1; if [ -f $w/seance.pid ] && kill -0 \$(cat $w/seance.pid) 2>/dev/null; then echo déjà-en-cours; exit 0; fi; ${ENV_DISTANT:+export $ENV_DISTANT; }if command -v setsid >/dev/null 2>&1; then setsid nohup bash $s > $w/seance.log 2>&1 < /dev/null & else nohup bash $s > $w/seance.log 2>&1 < /dev/null & fi; echo lancé"
}
if [ "$IMPRIMER_LANCEMENT" = 1 ]; then commande_lancement "${DOSSIER_A_SEC:-/workspace}"; exit 0; fi
reprise_active=0; reprise_borne=20; reprise_max=1
for v_ in $ENV_DISTANT; do
  case "$v_" in REPRISE_ENCHERE=*) reprise_active="${v_#*=}" ;; REPRISE_BORNE_MIN=*) reprise_borne="${v_#*=}" ;; REPRISE_MAX_RELANCES=*) reprise_max="${v_#*=}" ;; esac
done

if [ -n "$DOSSIER_A_SEC" ]; then
  W="$DOSSIER_A_SEC"
  export A_SEC=1 W   # le script de la machine le lit (sinon /workspace ; deux machines à sec ont chacune le leur)
  # Répétition à sec : COUPURE (fichier) simule une coupure SSH, LENTEUR_S une machine lente.
  arretee_a_sec() { { [ -f "$W/seance/minuterie-suppression" ] && grep -q "^arret" "$W/seance/minuterie-suppression"; } || grep -qs "^arret" "$W/fin/action"; }
  sur_machine() {
    if [ -n "${COUPURE:-}" ] && [ -f "$COUPURE" ]; then sleep 2; return 255; fi
    arretee_a_sec && { sleep 1; return 255; }
    [ -n "${LENTEUR_S:-}" ] && sleep "$LENTEUR_S"
    # (incident du 22/11) PATH_MACHINE_A_SEC : le PATH de la « machine », sans les binaires absents de l'image (zstd, xz…),
    # pour qu'un appel à l'un d'eux échoue ici comme sur la vraie machine
    if [ -n "${PATH_MACHINE_A_SEC:-}" ]; then PATH="$PATH_MACHINE_A_SEC" bash -c "$1"; else bash -c "$1"; fi
  }
  COPIE=(--local --source "$W/seance")
else
  [ -n "$LOUEUR" ] && [ -n "$ID" ] || { echo "il faut --loueur et --id"; exit 2; }
  [ "$SEULEMENT_DETRUIRE" = 1 ] || [ -n "$HOTE" ] || { echo "il faut --hote"; exit 2; }
  W=/workspace
  SSH=(ssh -p "$PORT" -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new
       -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
  [ -n "$CLE" ] && SSH+=(-i "$CLE")
  # Chaque appel a un délai de garde : un SSH qui ne rend pas la main ne bloque plus toute la séance.
  # Le 09/11 (marches, partage de connexion) : les connexions SSH ouvertes (flux) tenaient, les nouvelles échouaient
  # par moments (code 255, 5 à 6 s de poignée de main). Les appels courts et la copie réutilisent donc une connexion
  # maîtresse (ControlMaster, la même que charge/pod/copier.py) ; les flux gardent chacun la leur.
  SSH_MUX=(-o ControlMaster=auto -o "ControlPath=$HOME/.ssh/cm-asc-%C" -o ControlPersist=600)
  sur_machine() { timeout "${DELAI_SSH:-120}" "${SSH[0]}" "${SSH_MUX[@]}" "${SSH[@]:1}" "$HOTE" "$1"; }
  COPIE=(--hote "$HOTE" --port-ssh "$PORT" --source "$W/seance")
  [ -n "$CLE" ] && COPIE+=(--cle "$CLE")
fi

# État de la machine pour l'API du loueur : « absente », « presente » ou « illisible ». Vast : l'instance elle-même
# (GET /api/v0/instances/<id>/ vide, 404 ou 410) ET la liste GET /api/v1/instances/ (la v0 répond 410 depuis le 09/11).
# Runpod : GET /v1/pods/<id> (404 = absente). Premier mot : l'état ; la suite : le détail.
etat_api() {
  if [ -n "$DOSSIER_A_SEC" ]; then [ -f "$DEST.detruite" ] && echo absente || echo presente; return; fi
  local K etat liste code
  K=$("$PY" "$DEPOT/charge/cles.py" "$LOUEUR" --imprimer) && [ -n "$K" ] || { echo illisible; return; }
  case "$LOUEUR" in
    vast)
      # (troisième passe de Sol du 23/11, P0) l'instance vide, 404 ou 410 ne suffit pas (un 404 ou un 410 peut venir d'un
      # point d'API indisponible) : « absente » seulement si la liste v1 est lue (HTTP 200, « instances » une liste dont
      # chaque élément porte un identifiant entier ou une chaîne de chiffres) et ne contient pas l'identifiant ; sinon
      # « illisible », jamais « absente »
      etat=$(curl -s -m 30 -w '\n%{http_code}' -H "Authorization: Bearer $K" "$VAST_API/instances/$ID/" | "$PY" -c "
import json, sys
corps, _, code = sys.stdin.read().rpartition('\\n')
if code in ('404', '410'):
    print('vide:HTTP ' + code); sys.exit()
if code != '200':
    print('illisible'); sys.exit()
try:
    d = json.loads(corps or '{}')
except ValueError:
    print('illisible'); sys.exit()
i = d.get('instances', d) if isinstance(d, dict) else d
if isinstance(i, list):
    i = i[0] if i else None
print('vide:instance vide' if not i else 'presente')" 2>/dev/null || echo illisible)
      case "$etat" in vide:*) ;; *) echo "${etat:-illisible} (instance)"; return ;; esac
      etat="${etat#vide:}"
      liste=$(curl -s -m 30 -w '\n%{http_code}' -H "Authorization: Bearer $K" "$VAST_API_V1/instances/" | "$PY" -c "
import json, sys
corps, _, code = sys.stdin.read().rpartition('\\n')
if code != '200':
    print('illisible'); sys.exit()
try:
    d = json.loads(corps)
except ValueError:
    print('illisible'); sys.exit()
l = d.get('instances') if isinstance(d, dict) else None
bon = lambda x: isinstance(x, dict) and ((isinstance(x.get('id'), int) and not isinstance(x.get('id'), bool)) or (isinstance(x.get('id'), str) and x['id'].isdigit()))
if not isinstance(l, list) or not all(bon(x) for x in l):
    print('illisible'); sys.exit()
print('presente' if sys.argv[1] in [str(x['id']) for x in l] else 'absente')" "$ID" 2>/dev/null || echo illisible)
      case "$liste" in
        presente) echo "presente ($etat, mais encore dans la liste v1)" ;;
        absente) echo "absente ($etat, liste v1 : absente)" ;;
        *) echo "illisible ($etat, liste v1 illisible : absence non prouvée)" ;;
      esac ;;
    runpod)
      code=$(curl -s -o /dev/null -w '%{http_code}' -m 30 -H "Authorization: Bearer $K" "$RUNPOD_REST/pods/$ID")
      case "$code" in 404) echo "absente (404)" ;; 2*) echo "presente (HTTP $code)" ;; *) echo "illisible (HTTP $code)" ;; esac ;;
    *) echo illisible ;;
  esac
}

detruire() {  # 0 si la machine est détruite et que l'API le confirme ; sinon 1, avec la raison
  if [ -n "$DOSSIER_A_SEC" ]; then dire "destruction SIMULÉE de la machine (répétition à sec)"; echo simulee > "$DEST.detruite"; return 0; fi
  local K rep code etat
  K=$("$PY" "$DEPOT/charge/cles.py" "$LOUEUR" --imprimer) && [ -n "$K" ] || { RAISON="clé $LOUEUR illisible sur le Mac"; return 1; }
  case "$LOUEUR" in
    vast)
      rep=$(curl -s -m 30 -X DELETE -H "Authorization: Bearer $K" "$VAST_API/instances/$ID")
      dire "Vast, destruction : ${rep:0:200}"
      # Une destruction non confirmée n'arrête pas la vérification : la machine a pu disparaître autrement (minuterie).
      case "$rep" in *'"success": true'*|*'"success":true'*) ;; *) dire "Vast n'a pas confirmé la destruction (déjà détruite ?) : ${rep:0:200}" ;; esac ;;
    runpod)
      code=$(curl -s -o /dev/null -w '%{http_code}' -m 30 -X DELETE -H "Authorization: Bearer $K" "$RUNPOD_REST/pods/$ID")
      dire "Runpod, suppression : HTTP $code" ;;
    *) RAISON="loueur inconnu : $LOUEUR"; return 1 ;;
  esac
  sleep "${ATTENTE_VERIF_S:-10}"
  etat=$(etat_api)
  if [ "${etat%% *}" = "absente" ]; then
    dire "vérifié : la machine $ID n'existe plus ${etat#absente }"
    return 0
  fi
  RAISON="vérification de la destruction : instance $etat pour l'API"
  return 1
}

# ---------------------------------------------------------------- 0. les clés, avant tout
if [ -z "$DOSSIER_A_SEC" ]; then
  "$PY" "$DEPOT/charge/cles.py" "$LOUEUR" 2>> "$DEST.log" || alerte "clé du loueur illisible sur le Mac : la machine ne pourrait pas être détruite à la fin ; rien n'est lancé"
  [ "$SEULEMENT_DETRUIRE" = 1 ] || "$PY" "$DEPOT/charge/cles.py" openrouter 2>> "$DEST.log" || alerte "clé OpenRouter illisible ; rien n'est lancé"
fi
if [ "$SEULEMENT_DETRUIRE" = 1 ]; then
  if [ "$JAMAIS_LANCEE" = 1 ]; then
    [ ! -f "$DEST.commit" ] || alerte "la séance $NOM a été lancée ($DEST.commit) : destruction sans copie refusée"
    dire "destruction d'une machine sur laquelle rien n'a été lancé"
  else
    [ -f "$DEST-copie-verifiee.json" ] || alerte "pas de copie finale vérifiée pour la séance $NOM ($DEST-copie-verifiee.json) : destruction refusée"
  fi
  detruire || alerte "$RAISON"
  exit 0
fi

# ---------------------------------------------------------------- 1. dépôt et clé
dire "séance $NOM ($SCRIPT), données vers $DEST"
# Une séance tourne déjà sur la machine (seance.pid vivant) : on n'envoie rien (bash lit le script en cours au fil de
# l'exécution, le remplacer le casserait) et on ne relance rien ; on la suit.
if [ "$SUIVRE_SEULEMENT" != 1 ] && sur_machine "[ -f $W/seance.pid ] && kill -0 \$(cat $W/seance.pid) 2>/dev/null" 2>/dev/null; then
  dire "une séance tourne déjà sur la machine (seance.pid) : rien n'est envoyé ni relancé, suivi seulement"
  SUIVRE_SEULEMENT=1
fi
if [ "$SUIVRE_SEULEMENT" = 1 ]; then
  dire "suivi seulement : rien n'est envoyé ni lancé"
else
if [ -n "$DOSSIER_A_SEC" ]; then
  mkdir -p "$W/agent-sous-charge"
  (cd "$DEPOT" && git ls-files -z --cached --others --exclude-standard | xargs -0 tar -cf - | tar -xf - -C "$W/agent-sous-charge")
else
  (cd "$DEPOT" && git archive HEAD) | DELAI_SSH=900 sur_machine "mkdir -p $W/agent-sous-charge && tar -xf - -C $W/agent-sous-charge" \
    || alerte "envoi du dépôt impossible"
  sur_machine "umask 077; mkdir -p ~/.config/openrouter; cat > ~/.config/openrouter/env" < "$HOME/.config/openrouter/env" \
    || alerte "envoi de la clé OpenRouter impossible"
fi
# Fichiers en plus (--envoyer LOCAL=CHEMIN), vérifiés par empreinte : ex. l'enregistrement des conversations du 09/11
for e in ${ENVOIS[@]+"${ENVOIS[@]}"}; do
  loc="${e%%=*}"; rel="${e#*=}"
  [ -f "$loc" ] || alerte "fichier à envoyer absent : $loc"
  h=$(shasum -a 256 "$loc" | cut -c1-64)
  if [ -n "$DOSSIER_A_SEC" ]; then mkdir -p "$(dirname "$W/$rel")"; cp "$loc" "$W/$rel"
  else DELAI_SSH=1800 sur_machine "mkdir -p \$(dirname $W/$rel) && cat > $W/$rel" < "$loc" || alerte "envoi de $loc impossible"; fi
  h2=$(sur_machine "sha256sum $W/$rel 2>/dev/null || shasum -a 256 $W/$rel" | cut -c1-64)
  [ "$h" = "$h2" ] || alerte "envoi de $loc : empreinte différente sur la machine"
  dire "envoyé : $loc → $W/$rel ($(du -h "$loc" | cut -f1), empreinte vérifiée)"
done
git -C "$DEPOT" rev-parse HEAD > "$DEST.commit"
sur_machine "git -C $W/agent-sous-charge rev-parse HEAD > /dev/null 2>&1 || echo $(git -C "$DEPOT" rev-parse HEAD) > $W/agent-sous-charge/COMMIT"

# ---------------------------------------------------------------- 2. lancement détaché
t0=$(date +%s)
if [ "$reprise_active" = 1 ]; then
  commande_reprise=$(commande_lancement "$W" | sed "s|> $W/seance.log|>> $W/seance.log|g")
  regles_reprise=$(printf 'REPRISE_BORNE_MIN=%s\nREPRISE_MAX_RELANCES=%s' "$reprise_borne" "$reprise_max")
  printf '%s\n' "$commande_reprise" | sur_machine "mkdir -p $W/reprise && cat > $W/reprise/lancement.sh.tmp && mv -f $W/reprise/lancement.sh.tmp $W/reprise/lancement.sh" || alerte "écriture du lancement de reprise impossible"
  printf '%s\n' "$regles_reprise" | sur_machine "cat > $W/reprise/regles.env.tmp && mv -f $W/reprise/regles.env.tmp $W/reprise/regles.env" || alerte "écriture des règles de reprise impossible"
  relu=$(sur_machine "cat $W/reprise/lancement.sh" 2>/dev/null) || alerte "relecture du lancement de reprise impossible"
  [ "$relu" = "$commande_reprise" ] || alerte "lancement de reprise différent après relecture"
  relu=$(sur_machine "cat $W/reprise/regles.env" 2>/dev/null) || alerte "relecture des règles de reprise impossible"
  [ "$relu" = "$regles_reprise" ] || alerte "règles de reprise différentes après relecture"
fi
sortie=$(sur_machine "$(commande_lancement "$W")" 2>/dev/null) || alerte "lancement de la séance impossible ($sortie)"
case "$sortie" in
  *déjà-en-cours*) dire "une séance tourne déjà sur la machine (seance.pid) : rien n'est relancé, suivi seulement" ;;
  *) dire "séance lancée sur la machine ($(( $(date +%s) - t0 )) s)" ;;
esac
fi

# ---------------------------------------------------------------- 2 bis. veille du Mac, garde-fou, flux continus
# Le 09/11 (repérage), le Mac s'est endormi couvercle fermé sur batterie de 09:15 à 11:15 (pmset -g log : « Clamshell
# Sleep ») : plus aucun suivi, et la minuterie a supprimé la machine avec 2 h de journal. caffeinate empêche la veille
# d'inactivité, pas celle du couvercle fermé sur batterie : seul « sudo pmset -a disablesleep 1 » (Amir) l'empêche.
if [ -z "$DOSSIER_A_SEC" ]; then
  command -v caffeinate >/dev/null 2>&1 && { caffeinate -dims -w $$ & echo $! > "$DEST.caffeinate.pid"; }   # le Mac reste éveillé (pid noté)
  if ! pmset -g 2>/dev/null | grep -q "SleepDisabled[[:space:]]*1"; then
    dire "ATTENTION : le Mac peut s'endormir couvercle fermé (SleepDisabled n'est pas à 1) : garder le couvercle ouvert et le secteur branché, ou « sudo pmset -a disablesleep 1 » (Amir)"
  fi
fi
BATTEMENT="$DEST.battement"
# écrit d'un coup (fichier à côté, puis renommé) : la garde ne lit jamais un battement à moitié écrit (11/11)
battre() { date +%s > "$BATTEMENT.$$" && mv -f "$BATTEMENT.$$" "$BATTEMENT"; }
battre
# copier.py avec son délai de garde ; à sec, une coupure simulée la fait échouer comme une vraie coupure SSH.
copier_borne() { local d="$1"; shift; if [ -n "$DOSSIER_A_SEC" ] && [ -n "${COUPURE:-}" ] && [ -f "$COUPURE" ]; then sleep 2; return 255; fi
  timeout "$d" "$PY" "$DEPOT/charge/pod/copier.py" "$@"; }
avec_battement() {  # une commande longue (bornée par son propre délai) qui ne doit pas faire croire à un suivi figé
  "$@" & local p=$!
  while kill -0 "$p" 2>/dev/null; do battre; sleep 15; done
  wait "$p"
}
printf '%q ' "${ARGS_ORIGINE[@]}" > "$DEST.args"
arreter_flux() { local p; for p in ${FLUX_PIDS:-}; do pkill -P "$p" 2>/dev/null; kill "$p" 2>/dev/null; done; }
# Fin normale ou alerte : $DEST.termine (le garde-fou s'arrête). Arrêt par le garde-fou (TERM) : pas de « termine ».
trap 'TUE=1; exit 143' TERM
trap '[ -z "${TUE:-}" ] && touch "$DEST.termine"; arreter_flux' EXIT
rm -f "$DEST.termine"
if [ -z "${GARDE_RELAIS:-}" ] || [ "${GARDE_NIVEAU:-0}" -lt 3 ]; then
  nohup bash "$ICI/garde-mac.sh" "$DEST" $$ > /dev/null 2>&1 < /dev/null &
fi

# Flux continus : chaque journal est suivi par SSH (tail -c +N -F) et ajouté au fichier local, avec reprise à l'octet
# près après une coupure ; une machine qui disparaît n'emporte que ce qui n'a pas encore traversé le réseau (quelques
# secondes, une minute au plus le temps que SSH voie la coupure).
# (le script et les variables de la machine : les séances « folie » passent par pod/r1-h100.sh, ROLE=folie ou folie2)
case "$SCRIPT ${ENV_DISTANT:-}" in
  # le repérage : les journaux de chaque palier des grilles du § 16.4 bis (ceux qui ne sont pas joués n'apparaissent jamais)
  *reperage-gel*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/capacite-robots.log seance/m1-moteur/qualite/journal.jsonl seance/m4-cumul/w3-sans/journal.jsonl seance/m4-cumul/w3-avec/journal.jsonl seance/m5-qualite/avec-variante/journal.jsonl seance/m5-qualite/sans-variante/journal.jsonl seance/m2-mtp/grille.txt seance/m2-mtp/p137/journal.jsonl seance/m2-mtp/p154/journal.jsonl seance/m2-mtp/p171/journal.jsonl seance/m2-mtp/p188/journal.jsonl seance/m2-mtp/p205/journal.jsonl seance/m3-sansdrop/grille.txt seance/m3-sansdrop/p158/journal.jsonl seance/m3-sansdrop/p177/journal.jsonl seance/m3-sansdrop/p197/journal.jsonl seance/m3-sansdrop/p217/journal.jsonl seance/m3-sansdrop/p237/journal.jsonl seance/m4-cumul/grille.txt seance/m4-cumul/p156/journal.jsonl seance/m4-cumul/p175/journal.jsonl seance/m4-cumul/p194/journal.jsonl seance/m4-cumul/p214/journal.jsonl seance/m4-cumul/p233/journal.jsonl seance/m4-cumul/p174/journal.jsonl seance/m4-cumul/p196/journal.jsonl seance/m4-cumul/p218/journal.jsonl seance/m4-cumul/p240/journal.jsonl seance/m4-cumul/p262/journal.jsonl" ;;
  *reperage*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/escalier/journal.jsonl seance/escalier/moteur.log seance/nsys/charge/journal.jsonl" ;;
  *folie2*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/lien-hote.json seance/sautees.txt seance/nsys/charge/journal.jsonl seance/m3-g26-deux/grille.txt seance/m3-g26-deux/routeur.json"
    for _m in officiel-fp8-f1 officiel-bf16-f1; do
      FLUX_DEFAUT="$FLUX_DEFAUT seance/m1-$_m/grille.txt seance/m1-$_m/qualite/journal.jsonl"
      for _d in ${DEBITS_FLUX_31:-177 197 220}; do FLUX_DEFAUT="$FLUX_DEFAUT seance/m1-$_m/p$_d/journal.jsonl"; done
    done
    FLUX_DEFAUT="$FLUX_DEFAUT seance/m2-fp8-retention128/grille.txt seance/m2-fp8-retention128/qualite/journal.jsonl"
    for _d in ${DEBITS_FLUX_31:-177 197 220}; do FLUX_DEFAUT="$FLUX_DEFAUT seance/m2-fp8-retention128/p$_d/journal.jsonl"; done
    for _d in ${DEBITS_FLUX_26:-296 370 462 578 237}; do FLUX_DEFAUT="$FLUX_DEFAUT seance/m3-g26-deux/p$_d/journal.jsonl"; done ;;
  *folie*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/lien-hote.json seance/m1-g26/qualite/journal.jsonl seance/m4-finale-place-fp8/qualite/journal.jsonl seance/nsys/charge/journal.jsonl seance/sautees.txt seance/m2-g26-place/grille.txt"
    # les paliers du 26B (190 × 1,15ⁿ en montant, ÷ 1,15 en descendant), du 26B en FP8 et du 31B (177, 197)
    for _d in ${DEBITS_FLUX_26:-190 218 251 289 332 382 165 144 125}; do FLUX_DEFAUT="$FLUX_DEFAUT seance/m2-g26-place/p$_d/journal.jsonl seance/m3-g26-fp8/p$_d/journal.jsonl"; done
    for _d in 177 197; do FLUX_DEFAUT="$FLUX_DEFAUT seance/m4-finale-place-fp8/p$_d/journal.jsonl"; done ;;
  *r1-*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/nsys/charge/journal.jsonl seance/m2-cumul/enregistrement/journal.jsonl seance/m2-cumul/hors-scenario/journal.jsonl seance/lien-hote.json"
    # les paliers rejoués des quatre configurations (A : moteur, finale ; B : mtp, cumul)
    for _x in "m1-moteur:${DEBITS_MOTEUR:-95,104,114}" "m2-finale:${DEBITS_FINALE:-177,197}" "m1-mtp:${DEBITS_MTP:-154,171}" "m2-cumul:${DEBITS_CUMUL:-196,218}" "m3-retention:${DEBITS_FINALE:-177,197}" "m4-finale-kvmax:${DEBITS_COURT:-177,197}" "m5-finale-mns32:${DEBITS_COURT:-177,197}" "m4-finale-fp8:${DEBITS_COURT:-177,197}" "m5-finale-natif:${DEBITS_COURT:-177,197}" "m6-finale-api2:${DEBITS_COURT:-177,197}" "m1-finale:${DEBITS_FINALE:-177,197}" "m2-finale-kvmax:${DEBITS_COURT:-177,197}" "m3-finale-fp8:${DEBITS_COURT:-177,197}" "m7-finale-natif:${DEBITS_COURT:-177,197}"; do
      for _d in $(echo "${_x#*:}" | tr , ' '); do FLUX_DEFAUT="$FLUX_DEFAUT seance/${_x%%:*}/grille.txt seance/${_x%%:*}/p$_d/journal.jsonl"; done
    done ;;
  *kernel-fp8*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/k1/attention.json seance/k2/k2.json seance/rejeu/rejeu.log seance/m1-finale/grille.txt seance/m2-fp8/grille.txt seance/m2-fp8/calme/journal.jsonl"
    _L="${LIMITE_FINALE_H:-11021}"; for _g in $ENV_DISTANT; do case "$_g" in LIMITE_FINALE_H=*) _L="${_g#*=}" ;; esac; done
    for _x in "m1-finale:1" "m2-fp8:${GAIN_PREDIT_FP8:-1.08}"; do
      for _d in $(python3 -c "L=$_L*${_x#*:}/60; print(' '.join(str(round(L*f)) for f in (0.80, 0.90, 1.00, 1.10, 1.20)))"); do
        FLUX_DEFAUT="$FLUX_DEFAUT seance/${_x%%:*}/p$_d/journal.jsonl"; done; done ;;
  # la clôture de la v9 : le journal et les résumés de ses trois étapes (les paliers arrivent par la copie périodique)
  *cloture*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/instrument.json seance/temoin.json seance/diagnostic.txt seance/criblage.json seance/comparaison.json" ;;
  # la campagne v9 : la finale seule (deux instances du 26B), sa capacité des robots, son calme, les paliers de sa grille
  *campagne26*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/fusion.log seance/m2-finale/capacite-robots.log seance/m2-finale/grille.txt seance/m2-finale/calme/journal.jsonl"
    for _g in $ENV_DISTANT; do case "$_g" in DEBITS_FINALE=grille:*)
      for _d in $(echo "${_g#DEBITS_FINALE=grille:}" | tr , ' '); do FLUX_DEFAUT="$FLUX_DEFAUT seance/m2-finale/p$_d/journal.jsonl"; done ;; esac; done ;;
  *campagne*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/capacite-robots.log seance/m1-reference/grille.txt seance/m1-reference/calme/journal.jsonl seance/m1-reference/p22/journal.jsonl seance/m1-reference/p25/journal.jsonl seance/m1-reference/p28/journal.jsonl seance/m1-reference/p30/journal.jsonl seance/m1-reference/p33/journal.jsonl seance/m2-finale/grille.txt seance/m2-finale/calme/journal.jsonl"
    # les paliers de la finale : ceux de sa grille, passée à la machine (--env « DEBITS_FINALE=grille:… »)
    for _g in $ENV_DISTANT; do case "$_g" in DEBITS_FINALE=grille:*)
      for _d in $(echo "${_g#DEBITS_FINALE=grille:}" | tr , ' '); do FLUX_DEFAUT="$FLUX_DEFAUT seance/m2-finale/p$_d/journal.jsonl"; done ;; esac; done ;;
  *marches4*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/capacite-robots.log seance/m1-moteur/journal.jsonl seance/m1-moteur/calme/journal.jsonl seance/m2-mtp/journal.jsonl seance/m3-allege/journal.jsonl seance/m3-allege/calme/journal.jsonl seance/m4-cumul/journal.jsonl" ;;
  *marches2*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/capacite-robots.log seance/m1-base/journal.jsonl seance/m1-base/enregistrement/journal.jsonl seance/m2-moteur/journal.jsonl seance/m3-fp8/journal.jsonl seance/m3-fp8/calme/journal.jsonl seance/m4-mtp/journal.jsonl" ;;
  *marches*) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/m1-reference/journal.jsonl seance/m1-reference/calme/journal.jsonl seance/m2-hote/journal.jsonl seance/m3-gabarit/journal.jsonl seance/m3-gabarit/calme/journal.jsonl seance/m4-cumul/journal.jsonl" ;;
  *) FLUX_DEFAUT="seance/seance.log seance/minuterie.log seance/minuterie-raison.txt seance/mistral/calme/journal.jsonl seance/gemma/calme/journal.jsonl" ;;
esac
FLUX="${FLUX:-$FLUX_DEFAUT}"
FLUXDIR="$DEST.flux"
export FLUX_W="$W" FLUX_FIN="$DEST.termine" FLUX_ARRET="$W/seance/minuterie-suppression"
[ -n "$DOSSIER_A_SEC" ] && export FLUX_A_SEC=1
lancer_flux() {
  [ -z "$DOSSIER_A_SEC" ] && { FLUX_SSH=$(printf '%q ' "${SSH[@]}" "$HOTE"); export FLUX_SSH; }
  FLUX_PIDS=""
  for f in $FLUX; do bash "$ICI/flux-continu.sh" "$f" "$FLUXDIR/$f" & FLUX_PIDS="$FLUX_PIDS $!"; done
}
if [ "${FIN_PAR_MACHINE:-0}" = 1 ]; then
  dire "flux continus coupés (clôture : chaque envoi de la machine est borné et compté ; seance.log arrive par le suivi borné)"
else
  lancer_flux
  dire "flux continus : $FLUX → $FLUXDIR"
fi

# ---------------------------------------------------------------- 2 ter. machine arrêtée par sa minuterie
# Sans copie confirmée, la minuterie ARRÊTE la machine au lieu de la détruire (disque gardé, carte plus facturée).
# Au retour du réseau, le suivi la redémarre (sans relancer la séance), pose une minuterie de protection, fait la copie
# finale vérifiée, puis détruit. Arrêtée depuis plus de 48 h (PLAFOND_ARRET_H) : détruite quand même, sans copie.
PLAFOND_ARRET_H="${PLAFOND_ARRET_H:-48}"
[ -f "$DEST.lance" ] || date +%s > "$DEST.lance"
etat_machine() {  # marche, demarrage, arretee, absente ou illisible ; l'adresse SSH lue, dans $DEST.adresse (« hôte port »)
  : > "$DEST.adresse"
  if [ -n "$DOSSIER_A_SEC" ]; then
    if [ -n "${COUPURE:-}" ] && [ -f "$COUPURE" ]; then echo illisible   # Mac hors ligne : l'API ne répond pas non plus
    elif [ -f "$DEST.detruite" ]; then echo absente
    elif arretee_a_sec; then echo arretee
    elif [ -f "$W/seance/minuterie-suppression" ] || grep -qs "^destruction" "$W/fin/action"; then echo absente
    else echo marche; fi
    return
  fi
  local j; j=$("$PY" "$ICI/loueur_outils.py" etat "$LOUEUR" "$ID" 2>/dev/null) || { echo illisible; return; }
  printf '%s' "$j" | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(d.get('hote') or '', d.get('port') or '')" > "$DEST.adresse"
  printf '%s' "$j" | "$PY" -c "import json,sys; print(json.load(sys.stdin)['etat'])"
}
etat_reprise() {
  if [ -n "$DOSSIER_A_SEC" ]; then
    printf '%s - -\n' "$(etat_machine)"
    return
  fi
  local j
  j=$("$PY" "$ICI/loueur_outils.py" etat "$LOUEUR" "$ID" 2>/dev/null) || { echo 'illisible - -'; return; }
  printf '%s' "$j" | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(d.get('hote') or '', d.get('port') or '')" > "$DEST.adresse"
  printf '%s' "$j" | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(d.get('etat') or 'illisible', d.get('reel') or '-', d.get('voulu') or '-')" 2>/dev/null || echo 'illisible - -'
}
rafraichir_adresse() {
  [ -n "$DOSSIER_A_SEC" ] && return 0
  local h="" p=""
  read -r h p < "$DEST.adresse" 2>/dev/null || true
  [ -n "$h" ] && [ -n "$p" ] || return 0
  [ "root@$h" = "$HOTE" ] && [ "$p" = "$PORT" ] && return 0
  HOTE="root@$h"; PORT="$p"
  SSH=(ssh -p "$PORT" -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
  [ -n "$CLE" ] && SSH+=(-i "$CLE")
  COPIE=(--hote "$HOTE" --port-ssh "$PORT" --source "$W/seance"); [ -n "$CLE" ] && COPIE+=(--cle "$CLE")
  dire "adresse de la machine mise à jour : $HOTE:$PORT"
}
heure_arret_estimee() {  # d'après le dernier état connu de la minuterie (heure + temps restant), sinon le lancement
  "$PY" -c "
import json, sys
try:
    e = json.load(open(sys.argv[1])); print(int(e['t']) + max(0, int(e['reste_s'])) + 600)
except Exception:
    print(open(sys.argv[2]).read().strip())" "$DIRECT/minuterie.etat" "$DEST.lance" 2>/dev/null || cat "$DEST.lance"
}
reprendre_arretee() {
  local arret age e
  arret=$(heure_arret_estimee)
  # une heure illisible ne vaut jamais « arrêtée depuis toujours » (elle ferait détruire sans copie) : notée, âge 0
  case "$arret" in ''|*[!0-9]*) dire "heure d'arrêt illisible (« $arret ») : notée, comptée comme récente"; arret=$(date +%s) ;; esac
  age=$(( $(date +%s) - arret )); [ "$age" -lt 0 ] && age=0
  if [ "$age" -gt $(( PLAFOND_ARRET_H * 3600 )) ] && [ "${DETRUIRE_SANS_COPIE:-oui}" = jamais ]; then
    # la clôture (exigence d'Amir du 17/11) : rien n'est détruit sans copie vérifiée, même après 48 h ; alerte seulement
    alerte "machine arrêtée depuis plus de ${PLAFOND_ARRET_H} h sans copie vérifiée : rien n'est détruit sans Amir (redémarrer, copier, puis --detruire-seulement)"
  fi
  if [ "$age" -gt $(( PLAFOND_ARRET_H * 3600 )) ]; then
    dire "machine arrêtée depuis plus de ${PLAFOND_ARRET_H} h (environ $(( age / 3600 )) h) : DESTRUCTION SANS COPIE, les données restées sur son disque sont perdues"
    detruire || alerte "$RAISON"
    exit 1
  fi
  dire "machine arrêtée par sa minuterie (copie non confirmée), depuis environ $(( age / 60 )) min : redémarrage pour la copie, sans relancer la séance"
  if [ -n "$DOSSIER_A_SEC" ]; then
    mv "$W/seance/minuterie-suppression" "$W/seance/minuterie-suppression.reprise"
  else
    "$PY" "$ICI/loueur_outils.py" demarrer "$LOUEUR" "$ID" | tee -a "$DEST.log" > /dev/null
  fi
  local fin_attente=$(( $(date +%s) + ${REPRISE_MAX_S:-1800} ))
  while [ "$(date +%s)" -lt "$fin_attente" ]; do
    battre
    e=$(etat_machine)
    if [ "$e" = marche ]; then
      local HOTE_NOUVEAU="" PORT_NOUVEAU=""
      read -r HOTE_NOUVEAU PORT_NOUVEAU < "$DEST.adresse" 2>/dev/null || true
      if [ -n "$HOTE_NOUVEAU" ] && [ -z "$DOSSIER_A_SEC" ]; then
        HOTE="root@$HOTE_NOUVEAU"; PORT="$PORT_NOUVEAU"
        SSH=(ssh -p "$PORT" -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
        [ -n "$CLE" ] && SSH+=(-i "$CLE")
        COPIE=(--hote "$HOTE" --port-ssh "$PORT" --source "$W/seance"); [ -n "$CLE" ] && COPIE+=(--cle "$CLE")
      fi
      if sur_machine "true" 2>/dev/null; then
        dire "machine redémarrée ($HOTE:$PORT) : minuterie de protection (45 min), puis copie finale"
        sur_machine "cd $W && touch seance/FIN && rm -f seance/COPIE_OK && (\$(command -v setsid || true) nohup env DUREE_MAX_MIN=45 INACTIVITE_MIN=45 VLLM_URL=http://127.0.0.1:8000 FICHIER_ETAT=$W/minuterie.etat FICHIER_RAISON=$W/seance/minuterie-raison.txt FICHIER_PID=$W/minuterie.pid FICHIER_FIN=$W/seance/FIN FICHIER_COPIE_OK=$W/seance/COPIE_OK ${A_SEC:+SIMULATION=1 FICHIER_SIMULATION=$W/seance/minuterie-suppression} bash agent-sous-charge/charge/pod/minuterie.sh >> $W/seance/minuterie.log 2>&1 < /dev/null &)" 2>/dev/null
        arreter_flux; lancer_flux
        return 0
      fi
    fi
    sleep 20
  done
  dire "la machine ne redémarre pas après ${REPRISE_MAX_S:-1800} s (carte reprise par un autre locataire ?) : nouvel essai plus tard"
  return 1
}

# ---------------------------------------------------------------- 3. suivi en direct et copies
# Chaque minute : seance.log, minuterie.log, la raison écrite par la minuterie avant une suppression, et l'état de la
# minuterie, recopiés dans $DEST.direct/ : une machine qui disparaît laisse toujours sa dernière minute de journal.
# Toutes les $PERIODE s : la copie complète (rsync, avec délai de garde).
DIRECT="$DEST.direct"; mkdir -p "$DIRECT"
[ -n "${COPIE_PLAFOND_OCTETS:-}" ] && [ "${ARCHIVE_RESERVE_OCTETS:-0}" -gt 0 ] \
  && dire "trafic montant : copies continues sous $(( COPIE_PLAFOND_OCTETS - ARCHIVE_RESERVE_OCTETS )) octets (plafond $COPIE_PLAFOND_OCTETS moins $ARCHIVE_RESERVE_OCTETS réservés dès le début à l'archive finale)"
PERIODE_JOURNAL="${PERIODE_JOURNAL:-$(( PERIODE < 60 ? PERIODE : 60 ))}"
ECHECS_MAX="${ECHECS_MAX:-15}"
suivre_journaux() {
  local tmp; tmp=$(mktemp -d)
  local quoi="tar -cf - seance/seance.log seance/minuterie.log seance/minuterie-raison.txt minuterie.etat seance/FIN 2>/dev/null; true"
  if [ "${FIN_PAR_MACHINE:-0}" = 1 ]; then
    # borné : la fin de seance.log (16 Ko) et FIN, au travers du transport plafonné ; 32 Ko comptés à chaque appel
    [ -n "${COPIE_PLAFOND_OCTETS:-}" ] && "$PY" -c "import sys; sys.path.insert(0, sys.argv[3]); import copier; copier.ajouter_compteur(sys.argv[1], int(sys.argv[2]))" "$DEST-trafic.json" 32768 "$DEPOT/charge/pod"
    quoi="rm -rf .suivi && mkdir -p .suivi/seance && tail -c 16384 seance/seance.log > .suivi/seance/seance.log 2>/dev/null; cp seance/FIN .suivi/seance/ 2>/dev/null; tar -C .suivi -cf - seance | head -c 32768; true"
  fi
  if DELAI_SSH="${DELAI_SSH_JOURNAL:-90}" sur_machine "cd $W && $quoi" \
       2>/dev/null | tar -xf - -C "$tmp" 2>/dev/null && [ -n "$(ls -A "$tmp" 2>/dev/null)" ]; then
    if [ -f "$tmp/seance/minuterie-raison.txt" ] && ! cmp -s "$tmp/seance/minuterie-raison.txt" "$DIRECT/minuterie-raison.txt"; then
      dire "MINUTERIE : $(tail -1 "$tmp/seance/minuterie-raison.txt")"
    fi
    for f in "$tmp"/seance/* "$tmp"/minuterie.etat; do [ -f "$f" ] && cp "$f" "$DIRECT/"; done
    rm -rf "$tmp"; return 0
  fi
  rm -rf "$tmp"; return 1
}
echecs=0; derniere_pause=0; derniere_copie=$(date +%s)
while true; do
  battre
  [ -n "${BLOCAGE_TEST_S:-}" ] && [ -f "${BLOCAGE_TEST_FICHIER:-/nonexistent}" ] && sleep "$BLOCAGE_TEST_S"   # tests du garde-fou
  sleep "$PERIODE_JOURNAL"
  if suivre_journaux; then
    echecs=0
    if [ "${reprise_active:-0}" = 1 ]; then etat=$(etat_machine); [ "$etat" = marche ] && rafraichir_adresse; fi
  else
    echecs=$((echecs + 1)); dire "machine injoignable ($echecs/$ECHECS_MAX)"
    if [ "$reprise_active" = 1 ]; then
      read -r etat reel voulu <<EOF_ETAT
$(etat_reprise)
EOF_ETAT
      [ "$etat" = marche ] && rafraichir_adresse
      maintenant=$(date +%s)
      fin_enchere=$("$PY" -c 'import json,math,sys; f=float(json.load(open(sys.argv[1]))["fin_absolue"]); print(int(f) if math.isfinite(f) else 0)' "${ENCHERE_LOCATION:-/dev/null}" 2>/dev/null || echo 0)
      arret_par_nous=0
      "$PY" -c 'import json,sys; e=json.load(open(sys.argv[1])); sys.exit(0 if not e.get("garde_erreur") and (e.get("arret_apres_pause") or e.get("arretee_sans_recuperation") or e.get("garde_finie")) else 1)' "${ENCHERE_ETAT:-/dev/null}" 2>/dev/null && arret_par_nous=1
      garde_erreur=0
      "$PY" -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("garde_erreur") else 1)' "${ENCHERE_ETAT:-/dev/null}" 2>/dev/null && garde_erreur=1
      if [ "$arret_par_nous" = 0 ] && { [ "$garde_erreur" = 1 ] || [ "$maintenant" -lt $((fin_enchere + 600)) ]; }; then
        case "$etat" in
          arretee|demarrage|illisible)
            if [ $((maintenant - derniere_pause)) -ge 60 ]; then dire "état incertain (API : $reel/$voulu) : le suivi attend"; derniere_pause=$maintenant; fi
            echecs=0 ;;
        esac
      fi
    fi
  fi
  if [ $(( $(date +%s) - derniere_copie )) -ge "$PERIODE" ] || [ -f "$DIRECT/FIN" ]; then
    avec_battement copier_borne 300 "${COPIE[@]}" --dest "$DEST" --tours 1 ${COPIE_RAPIDE:+--rapide} ${COPIE_PRIORITAIRES:+--prioritaires "$COPIE_PRIORITAIRES"} \
      ${COPIE_PLAFOND_OCTETS:+--compteur "$DEST-trafic.json" --plafond-octets "$(( COPIE_PLAFOND_OCTETS - ${ARCHIVE_RESERVE_OCTETS:-0} ))"} > /dev/null 2>&1 \
      || dire "copie périodique : erreur de rsync ou délai de garde dépassé (les fichiers qui grossissent ne comptent pas)"
    derniere_copie=$(date +%s)
    if [ "${FIN_PAR_MACHINE:-0}" = 1 ]; then
      trafic=$("$PY" -c "import json, sys; print(json.load(open(sys.argv[1]))['octets'])" "$DEST-trafic.json" 2>/dev/null || echo 0)
      # le débit montant mesuré (médiane des copies) : la machine en dimensionne sa fenêtre d'attente de la preuve
      debit_m=$("$PY" -c "import sys; sys.path.insert(0, sys.argv[2]); import copie_archive as c; d = c.debit_mesure(sys.argv[1]); print(int(d) if d else '')" "$DEST-copies.jsonl" "$DEPOT/charge/pod" 2>/dev/null)
      sur_machine "mkdir -p $W/fin && echo $trafic > $W/fin/trafic-montant${debit_m:+ && echo $debit_m > $W/fin/debit-montant}" 2>/dev/null || true
    fi
  fi
  dire "$(tail -1 "$DIRECT/seance.log" 2>/dev/null | cut -c1-160)"
  [ -f "$DIRECT/FIN" ] && break
  # On ne lâche jamais sur des SSH ratés seuls (09/11 : 3 échecs pendant le chargement de Gemma, machine en bonne santé) :
  # après ECHECS_MAX échecs de suite, on demande à l'API ; on ne s'arrête que si elle confirme que la machine a disparu.
  if [ "$echecs" -ge "$ECHECS_MAX" ]; then
    [ "$reprise_active" = 1 ] || etat=$(etat_machine)
    case "$etat" in
      absente) alerte "la machine a disparu ; dernier journal dans $DIRECT ; raison de la minuterie : $(tail -1 "$DIRECT/minuterie-raison.txt" 2>/dev/null || echo aucune)" ;;
      arretee) if [ "${FIN_PAR_MACHINE:-0}" = 1 ]; then
                 alerte "la machine s'est ARRÊTÉE d'elle-même (archive sur son disque) : récupération à la main : bash pod/recuperer-cloture.sh"
               fi
               reprendre_arretee && echecs=0 && continue ;;
      *) dire "machine injoignable $echecs fois de suite mais toujours là pour l'API ($etat) : le suivi continue" ;;
    esac
    echecs=0
  fi
done

# ---------------------------------------------------------------- 4 (clôture). la machine finit seule : le Mac copie et prouve
# (troisième relecture de Sol) : un dernier tour de copie ; puis l'archive publiée par la machine ($W/fin/archive.json :
# instance, exécution, empreinte), copiée et vérifiée ici ; puis la PREUVE liée (instance, exécution, empreinte) déposée
# sur la machine, qui se détruit d'elle-même ; le Mac ne détruit rien, il constate. Sans archive à temps : rien de plus
# (la machine s'arrête seule, la récupération est manuelle).
if [ "${FIN_PAR_MACHINE:-0}" = 1 ]; then
  battre
  avec_battement copier_borne 600 "${COPIE[@]}" --dest "$DEST" --tours 1 ${COPIE_RAPIDE:+--rapide} \
    ${COPIE_PLAFOND_OCTETS:+--compteur "$DEST-trafic.json" --plafond-octets "$(( COPIE_PLAFOND_OCTETS - ${ARCHIVE_RESERVE_OCTETS:-0} ))"} >> "$DEST.log" 2>&1 || dire "dernier tour de copie en erreur (l'archive suit)"
  fin_att=$(( $(date +%s) + ${ATTENTE_ARCHIVE_S:-1500} )); aj=""
  while [ "$(date +%s)" -lt "$fin_att" ]; do
    battre
    aj=$(sur_machine "cat $W/fin/archive.json 2>/dev/null" 2>/dev/null)
    [ -n "$aj" ] && break
    sleep 10
  done
  [ -n "$aj" ] || alerte "pas d'archive publiée par la machine à temps : elle s'arrêtera seule ; récupération à la main (pod/recuperer-cloture.sh)"
  read -r inst_a exec_a sha_a <<< "$(printf '%s' "$aj" | "$PY" -c "import json, sys; a = json.load(sys.stdin); print(a['instance'], a['execution'], a['empreinte'])")"
  [ -n "$DOSSIER_A_SEC" ] || [ "$inst_a" = "$ID" ] || alerte "archive d'une autre instance ($inst_a, attendu $ID) : aucune preuve déposée"
  ARCH="$DEST-archive-$exec_a.tar.zst"
  # l'archive comptée AVANT sa copie ; au-delà du plafond, elle reste sur la machine (pas de preuve : la machine s'arrête)
  # (cinquième relecture de Sol) une seule tentative bornée : débit B_ARCHIVE, durée T = taille / B + 20 s imposée, au
  # travers du transport plafonné ; B × T réservé AVANT, débité en entier ; au-delà du plafond : rien ne part, l'archive
  # reste sur la machine, qui s'arrêtera sans preuve
  oct_a=$(printf '%s' "$aj" | "$PY" -c "import json, sys; print(json.load(sys.stdin)['octets'])")
  # (atelier ×N, 19/11 : 333 Mo à ≈ 255 Ko/s sur un seul flux, coupée à 81 Mo par la garde) charge/pod/archive_flux.py :
  # par plages d'octets, FLUX_ARCHIVE connexions SSH en parallèle (6 par défaut, 6 au plus ; chacune la sienne, jamais la
  # connexion maîtresse), chaque morceau repris à l'octet près ; la réservation au compteur est la taille RÉELLE de ce qui
  # manque (plus B × T), chaque reprise réservée à son tour ; avant la fin de la fenêtre de preuve publiée par la machine
  # (archive.json : preuve_jusqu_a), 30 s gardées ; ses octets reçus ($DEST.progres-copie) comptent comme un progrès pour
  # la garde du Mac (pod/garde-mac.sh)
  lim_a=$(printf '%s' "$aj" | "$PY" -c "import json, sys, time; a = json.load(sys.stdin); print(int(a.get('preuve_jusqu_a') or time.time() + 570) - 30)")
  rm -f "$ARCH" "$DEST.progres-copie"
  if [ -n "$DOSSIER_A_SEC" ]; then SRC_A=(bash -c "tail -c +{debut1} '$W/seance-finale.tar.zst' | head -c {longueur}")
  else SRC_A=("${SSH[@]}" "$HOTE" "tail -c +{debut1} $W/seance-finale.tar.zst | head -c {longueur}"); fi
  battre
  ca=$("$PY" "$DEPOT/charge/pod/archive_flux.py" --dest "$ARCH" --octets "$oct_a" --empreinte "$sha_a" --flux "${FLUX_ARCHIVE:-6}" \
        --progres "$DEST.progres-copie" ${LIEN_LENT_A_SEC:+--debit-flux "$LIEN_LENT_A_SEC"} ${MORCEAU_ARCHIVE_OCTETS:+--morceau-octets "$MORCEAU_ARCHIVE_OCTETS"} \
        ${COPIE_PLAFOND_OCTETS:+--compteur "$DEST-trafic.json" --plafond-octets "$COPIE_PLAFOND_OCTETS"} --limite-epoch "$lim_a" -- "${SRC_A[@]}")
  battre
  dire "copie de l'archive : $(printf '%s' "$ca" | cut -c1-600)"
  printf '%s' "$ca" | grep -q '"ok": true' || alerte "copie de l'archive incomplète ou hors fenêtre ($ca) : aucune preuve déposée ; elle reste sur la machine, qui s'arrêtera sans preuve"
  sha_l=$(shasum -a 256 "$ARCH" | cut -c1-64)
  [ "$sha_l" = "$sha_a" ] || alerte "archive copiée d'empreinte différente ($sha_l, publiée $sha_a) : aucune preuve déposée"
  mkdir -p "$DEST.finale" && tar -xf "$ARCH" -C "$DEST.finale" || alerte "archive illisible : aucune preuve déposée"
  printf '%s' "$aj" | grep -q '"destructible": true' || dire "ATTENTION : la machine dit que des producteurs ont survécu : elle s'arrêtera après la preuve, sans se détruire"
  printf '{"instance": "%s", "execution": "%s", "empreinte": "%s", "octets": %s, "verifiee": "%s"}\n' "$inst_a" "$exec_a" "$sha_a" \
    "$(wc -c < "$ARCH" | tr -d ' ')" "$(date +%Y-%m-%dT%H:%M:%S)" > "$DEST-preuve-$exec_a.json"
  cp "$DEST-preuve-$exec_a.json" "$DEST-copie-verifiee.json"
  dire "archive copiée et vérifiée ($sha_a, exécution $exec_a), extraite dans $DEST.finale : dépôt de la preuve liée"
  sur_machine "printf '%s\n' '$inst_a $exec_a $sha_a' > $W/fin/preuve.txt.tmp && mv -f $W/fin/preuve.txt.tmp $W/fin/preuve.txt" \
    || alerte "dépôt de la preuve impossible : la machine s'arrêtera seule (archive sur son disque)"
  [ -f "$DEST/resume.txt" ] && tee -a "$DEST.log" < "$DEST/resume.txt"
  for _ in $(seq 90); do
    battre
    case "$(etat_machine)" in
      absente) dire "la machine s'est détruite d'elle-même après la preuve (vérifié)"; exit 0 ;;
      # (protocole v10, § 5) FIN_ARRET_CONSERVE=1 : l'arrêt avec disque conservé est la fin VOULUE après la preuve ; l'heure
      # notée ($DEST.conservee) : le coût du disque arrêté se compte depuis elle (pod/x30-26b-mac.sh, charge.x30 cout_disque)
      arretee) if [ "${FIN_ARRET_CONSERVE:-0}" = 1 ]; then
                 date +%s > "$DEST.conservee"
                 dire "la machine s'est ARRÊTÉE avec son disque conservé après la preuve (vérifié : état réel arrêté ; FIN_ARRET_CONSERVE=1)"; exit 0
               fi
               alerte "la machine s'est arrêtée au lieu de se détruire (preuve refusée ?) : voir $W/fin/fin.log ; récupération à la main" ;;
    esac
    sleep 10
  done
  alerte "la machine ne s'est pas détruite 15 min après la preuve : la garde du Mac l'arrêtera après l'échéance"
fi

# ---------------------------------------------------------------- 4. copie finale vérifiée, puis destruction
battre
if avec_battement copier_borne 900 "${COPIE[@]}" --dest "$DEST" --final >> "$DEST.log" 2>&1; then
  dire "copie finale vérifiée : $DEST"
  sur_machine "touch $W/seance/COPIE_OK" 2>/dev/null || dire "COPIE_OK non posé sur la machine (sans effet : elle va être détruite)"
  if [ "$LAISSER_MINUTERIE" = 1 ]; then
    dire "essai de la minuterie : pas de destruction par le Mac ; suivi des journaux jusqu'à la disparition de la machine"
    perdus=0
    while true; do
      battre
      sleep "$PERIODE_JOURNAL"
      if suivre_journaux; then perdus=0; else perdus=$((perdus + 1)); fi
      [ "$perdus" -ge 3 ] && [ "$(etat_api | cut -d' ' -f1)" = absente ] && break
    done
    dire "machine injoignable ; dernière raison de la minuterie : $(tail -1 "$DIRECT/minuterie-raison.txt" 2>/dev/null || echo aucune)"
    detruire || alerte "$RAISON"   # vérifie par l'API qu'elle n'existe plus (et la détruit si ce n'est pas le cas)
    exit 0
  fi
  [ -f "$DEST/resume.txt" ] && tee -a "$DEST.log" < "$DEST/resume.txt"
  [ -f "$DEST/resume.json" ] && "$PY" -c "import json; r=json.load(open('$DEST/resume.json')); print(json.dumps({m: (v or {}).get('calme', {}) and {'palier_zero': v['calme']['palier_zero'], 'reussite': v['calme']['reussite'], 'robots': v['calme']['robots_ia']} for m, v in r.items() if m != 'manifeste' and isinstance(v, dict) and 'calme' in v}, ensure_ascii=False, indent=1))" 2>/dev/null | tee -a "$DEST.log"
  detruire || alerte "$RAISON"
else
  alerte "copie finale NON vérifiée, donc pas de destruction ; relancer cette commande pour reprendre"
fi
