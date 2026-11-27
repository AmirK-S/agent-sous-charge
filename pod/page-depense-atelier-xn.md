# Page de dépense : l'ATELIER ×N (une H100, criblage des leviers puis combinaison, ≤ 20 $)

> Écrite le 19/11/2026 par l'orchestrateur. Accord d'Amir, écrit : « perfect » à « Tu valides ces 25 $, atelier compris ? »
> (atelier ×N sur H100 ≤ 20 $ + carte bon marché pour le 4 bits ≤ 5 $ ; dépôt d'environ 25 $ chez Vast). Dépensé avant :
> ≈ 321,7 $ ; crédit Vast 29,90 $. **Rien d'officiel** : rejeu sans robots, qualité non mesurée ; protocole d'atelier v10
> (`banc/protocole-atelier-v10.md`), outillé et fusionné (be934e6).

## 1. Ce qu'on achète
La location de l'atelier ×30 (`louer_vast.py --seance x30` : 20 $ tout compris, arrêt dur à 19 $ de location, prix ≤ 2 $/h,
fin armée par onstart, garde du Mac, copie bornée), avec trois changements :
- **`pod/atelier/grilles/atelier-xn-criblage.yaml`** : témoin d'ouverture (hf-reference à 535/min, graine du témoin), puis
  un essai moteur par levier au même débit et au même trafic : référence, MTP 4, MTP 5, morceaux de préremplissage 1024,
  MBT 2048, MBT 8192, cache FP8, deux serveurs d'API, MPS à 75 %. Témoin de clôture en fin de grille.
- **Ensuite, piloté en direct** : les gagnants (plus de 5 % de tokens émis par ms de calcul, ou un gain net de latence)
  réunis dans une grille de combinaison, recherche de son plafond (départ selon la marge), A/B/B/A contre la référence si
  le temps le permet, puis un dernier témoin de clôture.
- **Fin par arrêt avec disque conservé** (`FIN_ARRET_CONSERVE=1`) après la copie vérifiée : poids et environnement
  gardés pour la séance suivante. Le coût du disque est relu chaque jour ; la machine est détruite dès qu'il dépasse une
  réinstallation (≈ 1 $) ou si aucune séance n'est prévue sous 48 h.

Ni qualité, ni robots, ni quantification dans cette séance (`AUTO_QUALITE=0 SANS_VENV_LC=1 ROBOTS_PLAFOND_USD=0`).

## 2. Ce que ça coûte
| Poste | Montant |
|---|---|
| Réserve (disque arrêté 48 h + trafic au pire, comptée par le lanceur) | ≈ 1,5 $ |
| Location : installation ≈ 45 min, criblage ≈ 10 services × 13 min, combinaison ≈ 1 h, copie | attendu ≈ 8 à 10 $, ≤ 18,5 $ |
| Robots | 0 $ |
| **Tout compris** | **≤ 20 $**, attendu ≈ 10 $ ⇒ projet ≈ 332 $, au pire ≈ 341,7 $ (dans les ≈ 350 $ dits) |

## 3. Garde-fous (dont les corrections de la relecture de Sol, `banc/relecture-atelier-xn-sol-19-11.md`)
- **Même trafic pour tous les leviers :** chauffe FIXE de 240 s (`X30_MOTEUR_CHAUFFE_S=240 X30_MOTEUR_CHAUFFE_MAX_S=240`) :
  la fenêtre commence au même instant de la même suite d'arrivées (même graine par défaut), donc mêmes conversations
  mesurées ; vérifié après coup sur les manifestes (`charge.x30.meme_trafic`, fenêtre identique exigée pour classer un gain).
- **Contrôle du texte sur chaque instance** (`charge.x30.controle_texte`) : trois calculs et un contexte long, une à une
  puis sous concurrence ; un calcul faux arrête le service ; le contexte long faux partout est dit (refus du modèle),
  incohérent entre instances ou phases, il arrête aussi. Le cache FP8 reste expérimental jusqu'à sa mesure de qualité.
- **Témoin consultatif, par décision** : la séance est exploratoire et pilotée en direct ; une alerte du témoin (plus de
  5 %) est lue par l'orchestrateur, qui suspend les comparaisons à la main. Sa référence d'ouverture vient d'un autre code
  et d'une autre graine : l'ouverture et la clôture de CETTE séance font foi.
- MNS 96 et graphes 1024 reportés, pas écartés : décidés en combinaison sur les requêtes actives et les tailles de lots
  mesurées au plafond, avec MTP 4 ou 5 si l'un d'eux gagne.
- Les 9 configurations repartent des défauts de la référence ; aucune n'hérite d'une autre.
- Chaque essai : vidage du cache des préfixes, carte stable avant mesure, garde de bridage thermique, manifeste du trafic,
  identité sur le contenu ; refus de mesurer sinon.
- Plantage d'un levier (cache FP8, MTP 5) : levier arrêté, la grille continue.
- Mac hors ligne : le pilote automatique joue la grille et la clôture seul ; la machine copie et s'arrête seule.

## 4. Lancer
```
python3 pod/louer_vast.py --seance x30 --nom atelier-xn-$(date +%Y%m%d-%H%M)
FIN_ARRET_CONSERVE=1 VARS_EN_PLUS="AUTO_GRILLE=pod/atelier/grilles/atelier-xn-criblage.yaml AUTO_QUALITE=0 SANS_VENV_LC=1 ROBOTS_PLAFOND_USD=0 AUTO_APRES_MIN=2 INACTIF_MIN=30 X30_MOTEUR_CHAUFFE_S=240 X30_MOTEUR_CHAUFFE_MAX_S=240 X30_ABAB_MAX=0" \
  bash pod/x30-26b-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
```

## 5. Première location abandonnée (19/11, 05 h 45)
Instance 61371830 (machine Vast 154066, Japon) : 41 °C au repos, mais **87 °C sous charge, mémoire à 90 °C, SW Thermal
Slowdown sur toute la fenêtre, SM à 465 MHz au lieu de ≈ 1 980, 1 054 pannes** au témoin d'ouverture : refroidissement de
l'hôte insuffisant. La garde thermique du protocole v10 l'a vu au premier essai. Fermée à la main, fin remise en
destruction (pas de disque à conserver sur un hôte défaillant). Coût ≈ 1,4 $. Relocation avec `--exclure-machines 154066`,
même plafond (20 $) : projet au pire 321,7 + 1,4 + 20 + 5 (4 bits) ≈ 348 $, dans les ≈ 350 $ dits.
Deuxième location : instance 61378385 (machine 154041, Japon, 1,753 $/h), testée d'abord 200 s en produit matriciel
pleine charge : 700 W tenus, palier à 71 °C (mémoire 64 °C), seule raison active SW Power Cap. Saine : atelier lancé à 05 h 52.
