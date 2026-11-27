#!/usr/bin/env bash
# La répétition à sec de la campagne officielle v10 (brouillon : banc/protocole-v10-brouillon.md) : la répétition de
# l'atelier (pod/x30-26b-a-sec.sh : refus du Mac, tests de l'atelier, faux outils) avec sa partie
# pod/atelier/a-sec-campagne-v10.sh (le 26B en forme 2 sur deux machines, puis LFM2 entraîné avec suffix en forme 3).
#   /bin/bash pod/campagne-v10-a-sec.sh       # code 0 = tout passe ; une seule répétition à la fois (verrou)
X30_A_SEC_V10=1 exec /bin/bash "$(cd "$(dirname "$0")" && pwd)/x30-26b-a-sec.sh" "$@"
