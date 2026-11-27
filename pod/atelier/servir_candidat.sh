#!/usr/bin/env bash
# (porte 0 du moonshot) Une instance vLLM d'un candidat BRUT (MODELE de charge/x30.py CANDIDATS), lancée par servir.sh à la
# place de pod/servir-gemma26-outils-figes.sh :
#   bash pod/atelier/servir_candidat.sh <arguments de charge.x30 args_instance> --host 127.0.0.1 --port <p>
# Le dépôt à sa révision épinglée, hors ligne, par son chemin d'instantané ($MODELE_CANDIDAT, servi sous $NOM_SERVI) ; son
# PROPRE gabarit (chat_template.jinja du dépôt, celui du rejeu converti) ; le cache de préfixe (pour ces hybrides, vLLM 0.32
# passe le cache de Mamba en « align » : page-depense-porte0-epinglage.md § 2) ; 32 768 jetons ; BF16 (les poids du dépôt)
# ou FP8 en ligne (« --quantization fp8_per_tensor » dans les arguments, POIDS=fp8). Ni MTP, ni analyseurs d'outils : le
# rejeu passe par /v1/completions en jetons, le contrôle du texte par /v1/chat/completions sans outils.
# Le journal : $VLLM_LOG (servir.sh, place_reelle et extrait_plantage le relisent).
set -euo pipefail
W="${W:-/workspace}"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_OFFLINE=1
source "$W/venv/bin/activate"
: "${MODELE_CANDIDAT:?MODELE_CANDIDAT manquant (servir.sh)}" "${NOM_SERVI:?NOM_SERVI manquant (servir.sh)}"
[ -f "$MODELE_CANDIDAT/config.json" ] || { echo "servir_candidat : $MODELE_CANDIDAT/config.json absent" | tee -a "${VLLM_LOG:-$W/vllm-candidat.log}"; exit 2; }
vllm serve "$MODELE_CANDIDAT" --served-model-name "$NOM_SERVI" \
  --max-model-len 32768 \
  --enable-prefix-caching \
  "$@" \
  2>&1 | tee "${VLLM_LOG:-$W/vllm-candidat.log}"
