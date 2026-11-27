# Relecture 7 du SFT de LFM2 (22/11) : le retrait de suffix à la relance

Sol (codex) indisponible ce matin (limite d'usage atteinte jusqu'à 17 h 48) : relecture faite par une session Opus neuve,
non ancrée sur le travail, lecture seule, sur le diff de `SFT_SANS_SUFFIX` (grille `pod/atelier/grilles/sft-lfm2-vitesse-brut.yaml`,
`pod/atelier/sft-lfm2.sh`, `pod/sft-lfm2-mac.sh`, `pod/x30-26b.sh`, `pod/atelier/a-sec-sft-lfm2.sh`, tests, page § 0).

**Verdict : louable**, une fois la nouvelle grille commitée et présente sur master (le code part par `git archive HEAD` ;
sans elle, la phase 5 s'arrêterait sur « grille illisible »). Fait : la grille est dans le commit.

Vérifié : défauts inchangés à 0 ; la grille est la configuration sans suffix d'origine à l'identique (même empreinte) ;
aucune attente sur suffix (`charge.x30.prerequis` lit `suffix.incompatible` avant `suffix.fait`, la configuration est
refusée, jamais attendue) ; la variable arrive au script par le même chemin que `SFT_SANS_CONTROLE` ; les contrôles de la
répétition à sec ne passent ni n'échouent à tort ; chiffrage : 177 min, 5,16 $ à 1,75 $/h, 0,55 $ de moins, projet 367,9 $.

Non bloquants repris : l'« au pire » à 1,90 $/h dit dans la page ; le test compare la configuration entière et vérifie que
la grille par défaut existe. Laissés : la combinaison « phase 2 jouée sans suffix » n'est pas répétée (inutile à la
relance) ; `charge/sft_lfm2.py` l. 172 range le contrôle du service suffix4 sous `s5-lfm2-sft-x3` avec la grille d'origine
(sans effet ici).
