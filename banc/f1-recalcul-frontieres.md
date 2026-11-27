# Piste (f1) : les tokens recalculés aux frontières des blocs (10/11/2026, Mac, 0 $)

Source lue : vLLM v0.32.0 (tag git), dans `~/.cache/agent-sous-charge/src/vllm`. Données : les 1 482 appels de
`reperage-gel-h100-20261110-1306/rejeu/conversations.jsonl`, enregistrés par la marche 1 (moteur, sans MTP,
connecteur simple, gabarit des outils figés), avec le cache servi par appel (`tokens_cache`).

## La cause

**Les tokens générés par l'appel précédent ne sont jamais repris du cache.** Sur 97,6 % des appels, le cache servi
vaut exactement le prompt de l'appel précédent, arrondi au bloc de 32. C'est vrai même quand le nouveau prompt recopie
la réponse mot pour mot (738 appels sur 1 282), et même quand l'appel suit de 0,3 s (après un outil, cache plein).

- **Où** : `prefix_cache_retention_interval` vaut 0 par défaut (`vllm/config/cache.py`, l. 159). Les couches à
  fenêtre glissante ne gardent alors leur état qu'aux « bornes de rejeu » calculées sur la longueur du **prompt**
  (`replay_boundaries`, `vllm/v1/core/kv_cache_coordinator.py`, l. 65-87, appelé par `cache_blocks`, l. 364-377).
  Le masque est `SlidingWindowManager.reachable_block_mask`, `vllm/v1/core/single_type_kv_cache_manager.py`,
  l. 1092-1129.
- Les couches pleines mettent bien en cache les blocs des tokens générés (`request.py`, l. 283 ;
  `kv_cache_manager.py`, l. 612-616). Mais un hit doit valoir pour tous les groupes à la fois : sans l'état des
  couches glissantes, il retombe à la fin du prompt précédent.
- **Hypothèses écartées** :
  - le connecteur d'offload : il stocke ce que le GPU a mis en cache, et le cache plein ne sert pas plus ;
  - l'égalisation des pages : tous les hits sont des multiples de 32, une seule granularité ;
  - les tokens du MTP : l'enregistrement est sans MTP ;
  - le bloc partiel : c'est la deuxième cause, plus petite (ci-dessous).

## La part de chaque cause, par appel

Simulation par le **vrai gestionnaire de cache de vLLM 0.32.0**, sur CPU, sans modèle (`outils/rejouer_cache_vllm.py`).
Au réglage par défaut, elle retrouve **exactement** le cache mesuré sur la H100 pour les 1 282 appels qui suivent un
premier appel (1 282 sur 1 282).

| Par appel suivant (1 282) | Tokens préremplis |
|---|---|
| Mesuré sur la H100 (vLLM 0.32.0, réglage par défaut) | 189,0 |
| Idéal au token près (préfixe déjà calculé dans la conversation) | ≈ 141 |
| **Avec `--prefix-cache-retention-interval 32`** | **155,6 (−33,4)** |
| Même chose avec le MTP (dernier bloc lâché par EAGLE) : défaut → 32 | 220,1 → 187,6 (−32,5) |

Écart mesuré − idéal sur tous les appels (51,5 tokens ; E3 comptait 46) :
- **28,8 tokens : les tokens générés jamais repris.** Le réglage les récupère.
- **14,4 tokens : l'arrondi au bloc de 32.** Les hits plus fins que le bloc (`prefix_match_unit`) ne sont permis
  qu'aux modèles Mamba (`partial_hash_hits_enabled`) : pas de réglage pour Gemma.
- **8,2 tokens : le reste**, quelques appels qui ont perdu leur cache (éviction, hôte).
- Avec le MTP, s'y ajoute le bloc qu'EAGLE lâche à chaque hit (`find_longest_cache_hit`, l. 819-824), pour recalculer
  les états cachés du brouillon. Il est exigé par le MTP ; le réglage ne le change pas.

## Le correctif : un réglage, sans patch

`--prefix-cache-retention-interval 32` ajouté aux arguments de `vllm serve` (il passe par `"$@"` de
`pod/servir-gemma.sh`). 32 est le bloc de l'ordonnanceur ; 64 donne le même résultat sur nos appels.
- **Place** : les blocs glissants des tokens générés restent en cache plutôt que d'être rendus non joignables. Sur nos
  conversations, le bloc de queue de l'appel suivant (1 024 tokens) les aurait gardés de toute façon : le surcroît
  de place est faible. Il se lit au palier dans les évictions de l'hôte.
- **Gain**, par le modèle d'E3 (`debit_v14`, recalcul par appel diminué de 32,5) :
  - MTP au plafond de 64 : 10 781 → **11 567 clients/h (×1,07)** ;
  - MTP et agent allégé : 12 280 → **12 987 (×1,06)**.

  Les 46 tokens entiers vaudraient ×1,105 ; le reste demande un kernel ou le MTP sans bloc lâché.

## La preuve de justesse

- **Hors ligne, fait** : `outils/rejouer_cache_vllm.py --verifier` (avec et sans `--eagle`).
  - Au défaut, le rejeu égale le mesuré sur les 1 282 appels suivants.
  - À 32, aucun appel n'est servi par moins de cache qu'au défaut.
  - Le contenu d'un hit est garanti par la chaîne de hachage de vLLM (mêmes tokens, même position) : seuls changent
    les blocs pris dans le cache plutôt que recalculés.
- **Sur la carte, à faire** : le rejeu forcé en vagues, appel k après appel k−1, configuration `moteur-retention32`
  ajoutée à `outils/rejeu_force.py`, jugé contre `moteur` avec les trois bruits habituels. Puis un palier rejoué avec
  le réglage. Le seul écart possible est numérique : un bloc calculé au décodage plutôt qu'au préremplissage.
