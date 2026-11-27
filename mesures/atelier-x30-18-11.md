# Atelier ×30 du 18/11/2026 : itération rapide sur le moteur seul (exploratoire, rejeu sans robots)

> Écrit par l'orchestrateur à partir de l'archive vérifiée
> `~/.cache/agent-sous-charge/seances/x30-26b-20261118-0440-archive/seance-finale.tar.zst` (sha256 `f0f5412d…`, 333 Mo) et
> du journal de séance.
> Instance Vast 61175174 (Japon, 1,83 $/h, machine 154066). Louée à 03:40 UTC, atelier ouvert à 04:00, fermé à
> l'échéance du budget à 12:30. Destruction vérifiée par l'API vers 12:33.
> Code : branche `worktree-agent-a746c470b88e641c4` (cb65e33, puis a686426 en séance).
> **Rien d'officiel** : mode « moteur » (rejeu du trafic de développement), qualité non mesurée, protocole gelé non touché.

## 1. Résultats (critères : tour p95 < 10 s, 1er token p99 < 2 s, aucune panne, générateur sain)

| Configuration | Tenu | Saturé | ×N (sur 1 385/h) | Remarque |
|---|---|---|---|---|
| **Témoin = finale v9** (2 × FP8, MTP 3, hôte 400 Gio) | **465/min** confirmé ; 499 tenu une fois en A/B | 482, 499 (1er token 2,1 à 2,7 s) | **×20,1** (jusqu'à ×21,6) | base confirmée ; coût carte ≈ 0,066 $ / 1 000 conversations |
| MTP 4 | 499/min | 508, 517, 535 | ×21,6 | A/B/A/B à 499 contre le témoin : **indécis**, gain non prouvé (0 à 7 %), latence un peu meilleure |
| MPS (MTP 3, hôte 400 Gio) | — | — | — | **plante** : `CUDA error: an illegal memory access`, au bout de 7 à 8 min, les deux instances |
| MPS, hôte 1 Gio | — | — | — | plante de même |
| MPS sans MTP | ne plante pas | **saturé dès 465** (cache carte 96 %, file 245) | — | sans le décodage spéculatif, environ 3 fois moins de tokens par pas |
| MPS + FlashInfer (MTP 3) | — | — | — | plante de même : **l'attention n'est pas en cause** |
| MPS sans graphes CUDA | non joué | | | budget épuisé |

- **Avant de planter**, MPS à 465/min donnait : tour p95 4,5 s, 1er token p99 0,27 s. Le témoin, au même débit : 6,5 s et
  1,05 s. Le levier est réel ; il faut le réparer.
- **Ce qui casse en premier** est toujours le 1er token p99, au-delà de 2 s. C'est la file d'attente et le préremplissage,
  pas la durée du tour.
- **Bruit près du plafond :** ≈ 5 %. Le témoin a saturé une fois à 499/min et tenu une fois au même débit. D'où la règle :
  pas de nouvelle base sans A/B/A/B.

## 2. Ce que ça dit, et la suite
- **Le vrai plafond du montage v9 est ≈ ×20 à ×21** sur le moteur seul. Le chiffre officiel (≥ ×14,2) était borné par
  l'instrument.
- **Le levier principal reste MPS** : le partage de la carte double la durée du pas (diagnostic du 18/11). Le plantage
  apparaît avec MPS et MTP ensemble. Sans MTP, il ne s'est pas produit, mais sous un régime de charge différent.
  Suspects suivants :
  - les graphes CUDA du MTP sous MPS ;
  - le connecteur de cache hôte, encore présent à 1 Gio ;
  - un défaut de vLLM 0.32.

  La suite :
  - chercher dans les issues de vLLM (gratuit) ;
  - un essai court de 1 à 2 $ avec `--enforce-eager`, puis un essai avec `CUDA_LAUNCH_BLOCKING=1` pour nommer le noyau
    fautif.
- **×30** passe par MPS réparé, puis par 3 instances en 4 bits sous MPS. La quantification n'a pas été lancée : sans MPS,
  3 instances se partageraient la carte encore plus.

## 3. Incidents (tous publiés)
- **Faux « tube fermé » du générateur multi-processus**, quand un travailleur avait fini. Trois essais invalidés à tort.
  Corrigé en séance (`charge/moteur_multi.py`, a686426).
- **« Service changé pendant l'essai » sur MPS.** C'étaient de vrais plantages des instances, pas un défaut de l'atelier.
  La règle « deux interruptions ⇒ configuration arrêtée » a fait passer à la suite. L'orchestrateur a repris la main.
- **Faute de l'orchestrateur : une grille insérée avec `HOTE_GIO_TOTAL: 0`, refusée.** Le balayage s'est arrêté. Carte
  inactive 18 min, ≈ 0,55 $.
- **Le banc plante sur une latence « inf »** (`TypeError` dans `charge/x30.py:358`). L'essai sans MTP a été rejoué en
  boucle. Arrêté à la main ; défaut à corriger.
- **Le balayage relancé n'a pas servi le test sans graphes CUDA** avant l'échéance. Carte inactive ≈ 24 min, ≈ 0,7 $.
  Cause à établir.
- **py-spy impossible sur Vast**, même en processus parent : 0 échantillon. **dcgmi absent.**
- **Copie finale refusée par notre propre plafond de trafic.** Le plafond pessimiste réservait 9 Go pour 10 Go. Archive
  copiée à la main par scp, empreinte vérifiée, preuve déposée à 12:32 : la machine s'est détruite seule.
- **Erreur de l'orchestrateur :** un `pgrep -f` a visé sa propre commande, sans conséquence. La règle reste : tuer par pid
  vérifié.

## 4. Coût
- Crédit Vast de 32,80 $ à 16,61 $ : **≈ 16,2 $** pour l'atelier, sur 25 $ autorisés. Robots : 0 $ (qualité non jouée).
- **Projet ≈ 310 $** (plafond écrit ≈ 319 $).
