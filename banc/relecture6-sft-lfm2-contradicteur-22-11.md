# Relecture 6 bis du SFT de LFM2 (22/11) : le contradicteur sur le correctif complet de la relance

Codex (Sol) à court de quota jusqu'à 17 h 48 : à la demande de l'orchestrateur, un contradicteur indépendant (session Opus
neuve, lecture seule, sans le raisonnement de l'auteur) relit `git diff master` : corpus en xz par lzma, `SFT_SANS_CONTROLE`,
`SFT_SANS_SUFFIX`, serveur MCP dédié « maxi » de la qualité au calme et sa sonde (`charge/sonde_mcp.py`), répétition à sec
sans binaires hors image. La première relecture de Sol (`banc/relecture6-sft-lfm2-sol-22-11.md`, « louable ») portait sur
le xz et `SFT_SANS_CONTROLE` ; la relecture 7 (`banc/relecture7-sft-lfm2-22-11.md`, Opus, « louable ») sur `SFT_SANS_SUFFIX`.

## Premier passage : « non louable », deux bloquants
1. **Le code non commité ne partirait pas** : le lancement envoie `git archive HEAD` (`pod/essai-h100-mac.sh` l. 201), la
   répétition à sec l'arbre de travail ; `charge/sonde_mcp.py` n'était pas suivi. Sans lui, la sonde refuse et la qualité
   n'est jamais mesurée. **Corrigé** : tout est commité avant la répétition à sec finale, l'arbre est propre.
2. **L'arrêt du serveur dédié n'était pas borné** (`wait` sans limite) et le serveur héritait du descripteur 9, celui du
   verrou de la carte. **Corrigé** (`pod/atelier/qualite_calme.sh`) : un garde tue le serveur au bout de 15 s, `wait` ne
   dépasse donc jamais 15 s ; le serveur est lancé sans le descripteur 9 (`exec 9>&-`, comme l'installation de suffix).

Non bloquants repris : la répétition à sec vérifie que « serveur MCP dédié arrêté » est écrit avant la phase 5 ; `curl -m 5`
partout. Laissés et dits : la sonde ne lit que « rigueur » (les autres morceaux viennent du même `fixer("maxi")`, dans le
même processus) ; la qualité automatique du 26B (`pod/x30-26b.sh` l. 191) passe aussi au serveur dédié, ses futures mesures
ne se comparent donc plus aux calmes d'atelier faits contre le serveur sans variante ; sans phase 2, la vitesse du LFM2
entraîné se compare à un témoin pris sur la machine 154060 (préférer cette machine, sinon le dire au bilan).

Vérifié juste par le contradicteur : la décompression (fichier temporaire, sha256 avant le renommage, repli python3), le
`trap` (aucun autre dans `commun.sh`), le serveur dédié (domaine, variante, délai d'outil comme `pod/campagne-h100.sh`,
port 8775 libre, prêt en 3 à 4 s à la location 1), l'attente bornée de LFM2 brut, et tous les chiffres du § 0 de la page.

## Second passage (sur 64a18fd) : « louable »
Les deux correctifs tiennent. Deux remarques non bloquantes sur le garde : son `sleep` orphelin héritait du descripteur 9
et tenait le verrou de la carte 15 s. **Corrigé** : le garde est lancé `( exec 9>&-; sleep 15; kill -KILL … )`. Essayé à
part (`bash`, faux serveur) : un serveur qui meurt au signal rend la main en 0 s ; un serveur qui ignore SIGTERM est tué
au bout de 15 s. `charge.tests.test_sft_lfm2` et `test_atelier_v10` verts (80 tests). Répétition à sec complète du commit
64a18fd : 19/19 (`~/.cache/agent-sous-charge/a-sec-x30/20261122-063021`) ; seul le garde a changé depuis, pas de nouvelle
répétition (décision de l'orchestrateur).
