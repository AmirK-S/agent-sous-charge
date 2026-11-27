#!/usr/bin/env bash
# arctic-inference==0.1.1 (le proposeur « suffix » de vLLM 0.32) dans le venv de vLLM, pour la campagne v10
# (pod/atelier/campagne-v10.sh, seulement si SUFFIX_K_V10 > 0). Copie conforme de `installer_suffix` de
# pod/atelier/sft-lfm2.sh (laissé tel quel : la location 1 tournait quand ce fichier a été écrit, 22/11) : installation
# bornée, sans dépendances, greffon de vLLM neutralisé, venv vérifié inchangé (greffons, versions de vllm, torch,
# transformers), import et construction du cache vérifiés ; suffix.fait ou suffix.incompatible (la raison).
#   bash pod/atelier/suffix.sh
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
SUFFIX_MAX_S="${SUFFIX_MAX_S:-900}"; UV="${UV:-/opt/uv/bin/uv}"
fait suffix && { journal "suffix : déjà installé"; exit 0; }
[ -f "$ETAPES/suffix.incompatible" ] && { journal "suffix : déjà refusé ($(cat "$ETAPES/suffix.incompatible"))"; exit 1; }
ko_s() { echo "$1" > "$ETAPES/suffix.incompatible"; journal "SUFFIX INDISPONIBLE : $1"; exit 1; }
if [ "$A_SEC" = 1 ]; then
  [ "${FAUX_SUFFIX_ECHEC:-0}" = 1 ] && ko_s "installation simulée en échec (FAUX_SUFFIX_ECHEC=1)"
  journal "suffix : arctic-inference simulé (à sec)"; marquer suffix; exit 0
fi
etat_venv() {
  "$W/venv/bin/python" -c "import json, importlib.metadata as m; print(json.dumps({'greffons': sorted(e.name for e in m.entry_points(group='vllm.general_plugins')), 'versions': {p: m.version(p) for p in ('vllm', 'torch', 'transformers')}}, sort_keys=True))"
}
avant=$(etat_venv 2>&1) || ko_s "état du venv de vLLM illisible avant l'installation"
if ! timeout -k 10 "$SUFFIX_MAX_S" env VIRTUAL_ENV="$W/venv" UV_CACHE_DIR="$W/uv-cache-suffix" "$UV" pip install -q --no-deps "arctic-inference==0.1.1"; then
  rm -rf "$W/uv-cache-suffix"; ko_s "installation en échec ou au-delà de $SUFFIX_MAX_S s"
fi
rm -rf "$W/uv-cache-suffix"
"$W/venv/bin/python" -c "import importlib.metadata as m; d = m.distribution('arctic-inference'); print('\n'.join(str(d.locate_file(f)) for f in (d.files or []) if str(f).endswith('entry_points.txt')))" 2>/dev/null \
  | while IFS= read -r f_; do [ -n "$f_" ] && rm -f "$f_" && echo "point d'entrée retiré : $f_"; done
apres=$(etat_venv 2>&1) || ko_s "état du venv de vLLM illisible après l'installation"
[ "$avant" = "$apres" ] || ko_s "le venv de vLLM a changé (avant $avant ; après $apres)"
"$W/venv/bin/python" -c "from arctic_inference.suffix_decoding import SuffixDecodingCache; SuffixDecodingCache(max_tree_depth=24, max_cached_requests=16)" \
  || ko_s "arctic_inference.suffix_decoding illisible (import ou construction)"
"$W/venv/bin/python" -c "from vllm.utils.import_utils import has_arctic_inference; import sys; sys.exit(0 if has_arctic_inference() else 1)" \
  || ko_s "vLLM ne voit pas arctic_inference (has_arctic_inference)"
journal "suffix : arctic-inference 0.1.1 installé, greffon neutralisé, venv inchangé ($apres)"; marquer suffix
