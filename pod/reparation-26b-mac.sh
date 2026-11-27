#!/usr/bin/env bash
# La séance de réparation du 26B distillé côté Mac (page : pod/page-depense-reparation-26b.md ; machine : pod/x30-26b.sh
# puis pod/atelier/reparation-26b.sh par le pilote automatique). Un lanceur mince sur pod/x30-26b-mac.sh (la protection de
# l'atelier inchangée : échéance absolue, fin par la machine, copie continue, preuve liée, garde du Mac, récupération) :
#   1. le jeu de réparation vérifié AVANT tout lancement : sa porte PASSÉE (porte.json, « passée ») sur ce même fichier
#      (donnees_sha256 de la porte = sha256 du fichier = celui du manifeste), sinon refus (code 3) ; jamais un fichier du Bureau ;
#   2. compressé par lzma de Python (aucun binaire hors de l'image : la machine le décompresse avec le même module), la
#      décompression revérifiée ici, puis envoyé sous /workspace/reparation/donnees.jsonl.xz (ENVOIS_EN_PLUS) ; la machine
#      le revérifie (REPARATION_SHA256) avant d'entraîner ;
#   3. les réglages de la séance (VARS_EN_PLUS ; ceux qu'on passe en plus viennent APRÈS et gagnent : à sec seulement).
#   bash pod/reparation-26b-mac.sh --nom reparation-26b-<date> --cle ~/.ssh/runpod_ed25519 --location <fichier de louer_vast.py>
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
refus() { echo "$(date +%H:%M:%S) reparation-26b : REFUS : $*" >&2; exit 3; }
# (23/11) la recette : v1 par défaut (la séance du 23/11, inchangée) ; v2 (banc/reparation-26b-v2-23-11.md, lanceur
# pod/reparation-26b-v2-mac.sh) : son jeu, sans bras consigne, ses réglages de continuation et la mesure de dérive (C6)
RECETTE="${REPARATION_RECETTE:-v1}"
case "$RECETTE" in
  v1) J_DEFAUT="$HOME/.cache/agent-sous-charge/reparation-26b/22-11"
      VARS_RECETTE="REPARATION_CONSIGNE=1" ;;
  v2) J_DEFAUT="$HOME/.cache/agent-sous-charge/reparation-26b/23-11-v2"
      # 1 époque sur 763 lignes (5,64 M jetons, ≈ 27,5 min mesurées à 3 316 jetons/s) : borne 42 min, refus d'avance sous
      # 33 min ; après l'entraînement : fusion 5, réparé 30 (trois mesures), marge 5
      VARS_RECETTE="REPARATION_CONSIGNE=0 REPARATION_DERIVE=1 REPARATION_EPOQUES=1 REPARATION_LR=5e-5 REPARATION_CHAUFFE=0.15 REPARATION_DUREE_MIN=42 REPARATION_BORNE_MIN_MIN=33 REPARATION_APRES_MIN=40" ;;
  *) refus "REPARATION_RECETTE=$RECETTE inconnue (v1 ou v2)" ;;
esac
J="${JEU_REPARATION:-$J_DEFAUT}"
case "$J" in "$HOME/Desktop"*) refus "le jeu est sur le Bureau (iCloud) : $J" ;; esac
D="$J/donnees.jsonl"; [ -s "$D" ] || refus "jeu absent : $D"
h=$(shasum -a 256 "$D" | cut -c1-64)
python3 - "$J/porte.json" "$J/manifeste.json" "$h" "$RECETTE" <<'EOF' || refus "porte du jeu non passée, ou faite sur un autre fichier ($J/porte.json)"
import json, sys
p, m, h = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]
ok = p.get("porte") == "passée" and p.get("donnees_sha256") == h == m.get("donnees_sha256") \
     and all(v["ecarts"] == 0 and v["vus"] > 0 for v in p["controles"].values())
sys.exit(0 if ok else 1)
EOF
# (relecture de Sol du 23/11, bloquant) la v2 exige en plus une porte LANÇABLE : recette v2, exactement les 57 contrôles
# obligatoires (les 33 de la v1 sur les conversations et les 24 de la v2), aucun écart, et les comptes attendus
if [ "$RECETTE" = v2 ]; then
  pl_=$(cd "$DEPOT" && PYTHONPATH="$DEPOT" python3 -m outils.reparation_26b_v2 porte-lancable --sortie "$J" 2>&1) \
    || refus "porte du jeu v2 non lançable ($J/porte.json) : $(printf '%s' "$pl_" | tail -1)"
fi
Z="${JEU_REPARATION_XZ:-$D.xz}"
case "$Z" in "$HOME/Desktop"*) refus "l'archive du jeu irait sur le Bureau : $Z" ;; esac
relu() { python3 -c "import hashlib, lzma, sys; print(hashlib.sha256(lzma.open(sys.argv[1]).read()).hexdigest())" "$1" 2>/dev/null; }
if [ ! -s "$Z" ] || [ "$(relu "$Z")" != "$h" ]; then
  python3 -c "import lzma, shutil, sys; shutil.copyfileobj(open(sys.argv[1], 'rb'), lzma.open(sys.argv[2], 'wb', preset=9))" "$D" "$Z" || refus "compression du jeu en échec"
fi
[ "$(relu "$Z")" = "$h" ] || refus "le jeu compressé ne redonne pas le jeu certifié"
echo "$(date +%H:%M:%S) reparation-26b : jeu certifié ($h), compressé en $(du -h "$Z" | cut -f1) : $Z"
export ENVOIS_EN_PLUS="$Z=reparation/donnees.jsonl.xz${ENVOIS_EN_PLUS:+ $ENVOIS_EN_PLUS}"
LOC=""; A_SEC_=0; VERIFIER=0; prec_=""
for a_ in "$@"; do [ "$prec_" = --location ] && LOC="$a_"; [ "$a_" = --a-sec ] && A_SEC_=1; [ "$a_" = --verifier ] && VERIFIER=1; prec_="$a_"; done
# (relecture du 22/11) les réglages en plus (VARS_EN_PLUS : ils viennent après ceux de la page et gagnent) ne sont permis qu'à
# sec : un reste de répétition (ROBOTS_PLAFOND_USD, X30_LIBRE_GO_FORCE) lèverait le plafond des robots ou forcerait la place disque
[ "$A_SEC_" = 1 ] || [ -z "${VARS_EN_PLUS:-}" ] || refus "VARS_EN_PLUS posé hors de l'à sec (\"${VARS_EN_PLUS:0:60}\") : une vraie séance joue les réglages de la page de dépense"
# les réglages de la page § 5 : ni candidat, ni SGLang, ni llm-compressor, ni A/B/B/A ; les poids d'origine GARDÉS (la
# continuation part d'eux) ; le serveur MCP et l'agent en variante maxi (la distillation du 17/11) ; le plafond des robots
# de la séance 0,80 $ ; le script de la séance lancé par le pilote automatique 1 min après l'ouverture
export VARS_EN_PLUS="SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 GARDER_ORIGINE=1 BANQUE_VARIANTE=maxi ROBOTS_PLAFOND_USD=0.80 REPARATION_SHA256=$h $VARS_RECETTE AUTO_SCRIPT=pod/atelier/reparation-26b.sh AUTO_APRES_MIN=1${VARS_EN_PLUS:+ $VARS_EN_PLUS}"
# le test de chaleur sur une vraie machine, AVANT le lancement (pod/chaleur-avant-lancement.sh, qui appelle
# pod/sft-lfm2-chaleur.sh) : non saine, ou test impossible deux fois, elle est détruite (vérifié par l'API), jamais laissée
# allumée à vide jusqu'à son échéance
# (contre-relecture du 22/11) une vraie machine reçoit `git archive HEAD` (pod/essai-h100-mac.sh) : tout ce que la séance
# exécute doit être COMMIS, sinon le pilote automatique lancerait un script absent ou ancien (la répétition à sec, elle,
# copie le dossier de travail et ne le verrait pas)
if [ "$A_SEC_" = 0 ]; then
  sale=$(git -C "$DEPOT" status --porcelain -- pod charge outils mcp_banque banc/passages-reparation-26b-22-11.json banc/passages-reparation-26b-v2-derive-23-11.json 2>&1) || refus "git status illisible ($sale)"
  [ -z "$sale" ] || refus "fichiers non commis dans ce que la machine exécute : $(printf '%s' "$sale" | head -5 | tr '\n' ' ') : commit, puis relancer"
  git -C "$DEPOT" cat-file -e HEAD:pod/atelier/reparation-26b.sh 2>/dev/null || refus "pod/atelier/reparation-26b.sh absent de HEAD"
fi
# (contre-relecture du 22/11) --verifier : tous les refus ci-dessus joués AVANT de louer (une machine louée puis refusée ici
# brûlerait jusqu'à son échéance) ; rien n'est lancé
if [ "$VERIFIER" = 1 ]; then
  echo "$(date +%H:%M:%S) reparation-26b : VÉRIFIÉ avant location (recette $RECETTE) : jeu certifié ($h), porte passée, archive relue, dépôt commis (HEAD $(git -C "$DEPOT" rev-parse --short HEAD))"
  exit 0
fi
if [ "$A_SEC_" = 0 ] && [ -n "$LOC" ]; then
  # (relecture du 22/11) jamais une machine laissée allumée à vide. (troisième passe de Sol du 23/11, suite) les codes de
  # pod/chaleur-avant-lancement.sh : 0 saine ; 4 non saine, détruite et vérifiée ; 5 destruction non vérifiée ; tout autre
  # code (tué par un signal, mort en route) est une fin ANORMALE : la machine est vérifiée puis détruite ici, ALERTE sinon.
  rc_=0; bash "$ICI/chaleur-avant-lancement.sh" "$LOC" reparation-26b || rc_=$?
  if [ "$rc_" != 0 ]; then
    [ "$rc_" = 4 ] && exit 4
    echo "$(date +%H:%M:%S) reparation-26b : ALERTE : test de chaleur fini en code $rc_ (machine ni prouvée détruite ni saine) : vérification puis destruction" >&2
    if bash "$ICI/detruire-machine-verifiee.sh" "$LOC" reparation-26b; then exit 4; fi
    echo "$(date +%H:%M:%S) reparation-26b : ALERTE : MACHINE PEUT-ÊTRE ENCORE LOUÉE : destruction non vérifiée (python3 pod/loueur_outils.py detruire vast <id>)" >&2
    exit 5
  fi
fi
exec bash "$ICI/x30-26b-mac.sh" "$@"
