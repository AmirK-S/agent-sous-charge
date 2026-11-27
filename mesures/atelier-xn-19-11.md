# Atelier ×N du 19/11/2026 : criblage des leviers, combinaison, A/B/B/A

> **Exploratoire** : rejeu sans robots du trafic de développement ; le rejeu ne valide jamais la qualité. Protocole d'atelier
> v10 (`banc/protocole-atelier-v10.md`), page de dépense `pod/page-depense-atelier-xn.md`, grilles
> `pod/atelier/grilles/atelier-xn-*.yaml`. Données : `~/.cache/agent-sous-charge/seances/atelier-xn-20261119-0545/`.

## 1. Deux machines
- **61371830 (machine Vast 154066)** : 41 °C au repos, 87 °C sous charge, SW Thermal Slowdown permanent, SM à 465 MHz,
  1 054 pannes au témoin d'ouverture. Vue au premier essai par la garde thermique v10, fermée, détruite et vérifiée :
  1,37 $.
- **61378385 (machine 154041)** : testée 200 s en produit matriciel avant toute installation (700 W, palier à 71 °C, seule
  raison SW Power Cap). Toute la suite vient d'elle.

## 2. Le criblage : chaque levier contre la référence, 535/min, même trafic
Référence : deux FP8 sous MPS, ancien runner, MTP 3, MNS 64, MBT 4096. Chauffe fixe de 240 s : les essais rejouent les
mêmes 1 347 conversations dans leur fenêtre (vérifié sur les manifestes ; MTP 4 et MBT 2048 diffèrent d'une seule
conversation au bord). « jetons/ms » : jetons émis par milliseconde de calcul des moteurs (protocole v10, § 3).

| Levier | État | jetons/ms | écart | tour p95 | 1er token p99 |
|---|---|---:|---:|---:|---:|
| Témoin d'ouverture (référence, graine du témoin) | tenu | 107,0 | — | 4,77 s | 0,44 s |
| **Référence** | tenu | 103,0 | — | 4,75 s | 0,46 s |
| MTP 2 | **saturé** | — | — | 6,86 s | 2,72 s |
| MTP 4 | tenu (rejoué) | 72,5 (87,7 au 1er passage) | −15 à −30 % | 4,45 s | 0,49 s |
| MTP 5 | tenu | 80,1 | −22 % | 4,43 s | 0,50 s |
| Préremplissage par morceaux de 1024 | tenu | 109,5 | +6 % | 5,10 s | 1,16 s |
| MBT 2048 | tenu | 112,7 | +9 % | 4,74 s | 0,43 s |
| **MBT 8192** | tenu | **127,6** | **+24 %** | 4,83 s | 0,75 s |
| MBT 16384 | **saturé** | 116,8 | — | 5,73 s | 2,61 s (2 s permis) |
| Cache FP8 | refusé au démarrage (rétention 32, blocs de 128), puis **planté** en essai avec rétention 128 | — | — | — | — |
| Deux serveurs d'API | tenu | non mesuré | — | 4,71 s | 0,47 s |
| MPS à 75 % des SM | **saturé** (1 163 pannes) | — | — | — | — |
| Témoin de clôture | tenu | 107,4 | **+0,3 %** contre l'ouverture | 4,87 s | 0,50 s |

## 3. Ce que ça dit
- **MTP 3 est l'optimum** : à 2, trop de pas (saturé) ; à 4 et 5, chaque pas coûte plus de calcul qu'il ne rapporte.
- **Le budget de jetons par pas (MBT) a un optimum à 8192** : +24 % de jetons par ms de calcul ; 16384 casse le premier
  token. Les préremplissages groupés en moins de pas coûtent moins de calcul.
- Cache FP8, MPS borné, deux serveurs d'API : rien à gagner ici.
- **La séance n'a pas dérivé** : témoin de clôture à 0,3 % de l'ouverture sur les jetons par ms, même trafic.
- Bruit d'un essai unique : MTP 4 a donné 87,7 puis 72,5 jetons/ms ; un gain de criblage n'est qu'un tri. Le plafond et
  l'A/B/B/A tranchent.

## 4. Incidents et corrections en séance
- Garde de stabilité : 2 °C en 60 s rejetait un essai sans aucun effet sur les fréquences ; portée à 5 °C (la fréquence SM
  à 3 % reste la vraie garde ; `charge/x30.py`, 35c307a). L'identité du code a changé en séance (règle de classement
  seulement, rien du service) : l'alerte « identité différente » du témoin de clôture vient de là.
- Copie continue de `seance.log` figée vers 07 h 41 UTC (le reste copié) ; lecture directe sur la machine en attendant.
- Synchronisation du dépôt en échec une fois (tar), la grille envoyée seule.
- `sur-machine.sh --lire` rend au plus 64 Kio d'un fichier, pris au DÉBUT : sur un `seance.log` long, il montre une coupe
  ancienne. Lire la fin par une commande (`tail`), mais **chaque commande remet à zéro l'inactivité** de l'atelier : une
  surveillance par commandes empêche la fermeture automatique (vu, arrêtée ; fermeture demandée à la main).
- **Copie finale coupée** : l'archive (333 Mo) descendait à ≈ 255 Ko/s ; la garde du Mac a jugé le suivi immobile après
  305 s et l'a arrêté (code 143) à 81 Mo. Sans preuve, la machine s'est ARRÊTÉE d'elle-même (pas détruite), archive gardée ;
  récupération par `pod/recuperer-cloture.sh`. À corriger : la garde doit compter les octets de la copie en cours, et
  l'archive descendre en plusieurs flux (8 flux : 325 Mo en 6 min, contre 81 Mo en 5 min pour un seul).

## 5. Combinaison : MBT 8192 ne relève pas le plafond
| Essai (xn-mbt8192 sauf mention) | Débit | État | tour p95 | 1er token p99 |
|---|---:|---|---:|---:|
| plafond, graine par défaut | 615 | tenu | 6,02 s | 1,23 s |
| plafond | 707 | saturé (deux fois) | — | — |
| plafond, même service juste après | 659 | saturé (deux fois ; contamination possible) | 26,9 s | — |
| **A/B/B/A**, paire 1 (graine 7306214) : A référence | 615 | saturé | 6,39 s | 1,29 s |
| paire 1 : B MBT 8192 | 615 | saturé | 21,9 s | 10,3 s |
| paire 2 (graine 7306215) : B MBT 8192 | 615 | saturé | 5,79 s | 1,18 s |
| paire 2 : A référence | 615 | saturé | 20,2 s | 9,96 s |
| Témoin de clôture n° 2 (référence) | 535 | tenu, 110,3 jetons/ms (+3 % contre l'ouverture) | 4,82 s | 0,47 s |

**Verdict de l'A/B/B/A : infirmé.** À 615/min les deux configurations saturent ; la différence entre elles est sous le bruit.
Le second essai de chaque paire sature beaucoup plus fort que le premier, quelle que soit la configuration : un effet
d'ordre (services neufs pourtant), exactement ce que l'ordre A/B/B/A sert à neutraliser. À étudier avant la mesure officielle.

## 6. Conclusions
- **Plafond inchangé : entre 535 et 615/min (×23,2 à ×26,6)**, la référence et MBT 8192 confondus.
- **Les jetons par ms de calcul à débit tenu ne prédisent pas le plafond** : +24 % pour MBT 8192 à 535, aucun gain à 615.
  L'indicateur 2 du protocole v10 trie mal ; seul le plafond (et l'A/B/B/A) tranche.
- **Les réglages de vLLM sont presque à bout** sur ce montage : MTP 3, MBT 4096 à 8192, pas de cache FP8, pas de MPS borné,
  un serveur d'API. La carte est limitée par le calcul (700 W, chaque jeton proposé en plus coûte). Les leviers suivants
  doivent réduire le calcul par jeton : brouillonneur entraîné (acceptation 73,5 % aujourd'hui), 4 bits, élève plus maigre.
- Coût : voir § 7.

## 7. Coût
Crédit Vast 29,90 $ avant, 12,65 $ après : **17,25 $** pour l'atelier, dans l'enveloppe de 20 $ (1re machine 1,37 $ ; 2e
≈ 15,9 $, dont ≈ 1,5 $ de récupération de l'archive). Robots : 0 $. Projet ≈ 339 $ (au plus : une instance d'Amir partage
le compte). Machines détruites et vérifiées par l'API (61371830 à 05 h 45, 61378385 à 14 h 51).
