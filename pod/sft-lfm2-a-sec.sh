#!/usr/bin/env bash
# La répétition à sec de la location 1 du plan du 22/11 (SFT de LFM2 ; page : pod/page-depense-sft-lfm2.md) : la répétition
# de l'atelier (pod/x30-26b-a-sec.sh : refus du Mac, tests de l'atelier, faux outils) avec sa partie pod/atelier/a-sec-sft-lfm2.sh.
#   /bin/bash pod/sft-lfm2-a-sec.sh       # ≈ 25 min ; code 0 = tout passe ; une seule répétition à la fois (verrou)
X30_A_SEC_SFT=1 exec /bin/bash "$(cd "$(dirname "$0")" && pwd)/x30-26b-a-sec.sh" "$@"
