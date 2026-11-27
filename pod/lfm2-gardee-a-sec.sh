#!/usr/bin/env bash
# La répétition à sec de la séance « LFM2 gardé » du 23/11 (page : pod/page-depense-lfm2-gardee.md) : la répétition de
# l'atelier (pod/x30-26b-a-sec.sh : refus du Mac, tests de l'atelier, faux outils) avec sa partie
# pod/atelier/a-sec-lfm2-gardee.sh.
#   /bin/bash pod/lfm2-gardee-a-sec.sh       # code 0 = tout passe ; une seule répétition à la fois (verrou)
X30_A_SEC_LFM2_GARDEE=1 exec /bin/bash "$(cd "$(dirname "$0")" && pwd)/x30-26b-a-sec.sh" "$@"
