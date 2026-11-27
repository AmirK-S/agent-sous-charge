**La piste prioritaire reste l’interaction MTP, compilation et graphes CUDA sous MPS. Les journaux ne prouvent pas encore sa cause.** Pour 4 $, on peut viser un noyau fautif identifié et un contournement testé. On ne peut garantir ni la cause racine, ni la stabilité durable en deux heures.

Lecture seule respectée : aucun fichier modifié, aucune clé lue.

## 1. Ce que les journaux permettent déjà de conclure

### OOM : probablement des allocations exploratoires au démarrage

Dans le [journal MPS Marlin](~/.cache/agent-sous-charge/seances/mps-marlin-20261118-1827.finale/seance/atelier/essais/mps-marlin-01-465/mps-server.log:40) :

| Client | OOM | Première à dernière occurrence |
|---|---:|---|
| 3795 | 1 583 | 17:50:35 à 17:50:41, lignes 40 à 1622 |
| 5332 | 3 072 | 17:56:57 à 17:57:08, lignes 1666 à 4737 |

Le défaut fatal arrive à **18:01:02**, ligne 4770. Aucun OOM entre les dernières allocations de démarrage et le défaut.

**Établi :** ce n’est pas un épuisement progressif visible pendant la charge.  
**Probable :** essais d’allocation récupérables d’une bibliothèque ou de son allocateur. Leur origine exacte reste inconnue.  
**Recommandation :** ne pas consacrer un essai GPU à réduire la mémoire sur ce seul signal.

Attention : [le journal `mps-hote0`](~/.cache/agent-sous-charge/seances/debug-mps-20261118-1608.finale/seance/atelier/essais/mps-hote0-01-465/mps-server.log:2851) **contient aussi l’essai précédent**. Ses 5 376 OOM et 28 alertes de version sont cumulatifs. Pour hôte zéro seul : 648 + 2 030 OOM, et 14 alertes de version. Il faut filtrer par serveur, PID et intervalle.

### 13041/13040 : anomalie réelle, causalité faible

Marlin : lignes **1623 à 1636**, puis **4755 à 4768**, pendant l’initialisation. Le service démarre ensuite et fonctionne plusieurs minutes.

`cuGetProcAddress` cherche une version d’interface du pilote. Un refus de cette recherche peut être traité par la bibliothèque appelante ; ce message ne démontre donc pas une incompatibilité fatale de toute la pile. [Documentation NVIDIA](https://docs.nvidia.com/cuda/archive/13.0.0/cuda-driver-api/group__CUDA__DRIVER__ENTRY__POINT.html).

**Probable :** recherche d’interface avec repli.  
**Non établi :** bibliothèque responsable et repli effectivement utilisé.  
**À enregistrer gratuitement au démarrage :** versions et chemins des bibliothèques CUDA/MPS réellement chargées. Ne pas changer simultanément pilote, CUDA et vLLM pendant cette séance.

### Mémoire et lots : deux indices utiles

Dans les journaux vLLM Marlin :

- [Instance 1, ligne 2730](~/.cache/agent-sous-charge/seances/mps-marlin-20261118-1827.finale/seance/atelier/services/mps-marlin-20261118-174937/service-1/vllm.log:2730) : **15 requêtes, aucune attente, cache 26,7 %**.
- [Instance 2, ligne 4062](~/.cache/agent-sous-charge/seances/mps-marlin-20261118-1827.finale/seance/atelier/services/mps-marlin-20261118-174937/service-2/vllm.log:4062) : **14 requêtes, aucune attente, cache 17,9 %**.

**Le défaut survient largement avant la saturation du cache.**

Les configurations initiales, ligne **23** des deux fichiers, capturent notamment :

```text
1, 2, 4, 8, 16, 24, 32, …, 248, 256, 272, …, 512
```

Au défaut :

- Marlin : **60 et 245 tokens planifiés**, lignes 2729 et 4061.
- Sans asynchrone : **124 et 207**, lignes 9465 et 10382.
- Hôte zéro : **56 et 626**, lignes 3035 et 4241.

Cela ne démontre aucun dépassement : **56 est même une taille capturée**, et 626 peut comprendre du préremplissage exécuté par morceaux. Le nombre planifié ne donne pas, seul, le graphe effectivement rejoué ni ses dimensions rembourrées.

Autre observation : Marlin annonce **2,15 Gio d’activations pour la première instance contre 0,99 pour la seconde**, avec environ **0,52 Gio de cache supplémentaire par rapport au budget recalculé** : lignes [1823](~/.cache/agent-sous-charge/seances/mps-marlin-20261118-1827.finale/seance/atelier/services/mps-marlin-20261118-174937/service-1/vllm.log:1823) et [3158](~/.cache/agent-sous-charge/seances/mps-marlin-20261118-1827.finale/seance/atelier/services/mps-marlin-20261118-174937/service-2/vllm.log:3158). C’est une asymétrie à conserver dans le diagnostic, pas une preuve de corruption.

Enfin, **Marlin ne permet pas d’identifier un premier fautif certain** : le serveur marque les deux processus comme concernés, lignes 4773 et 4774. En revanche, les autres essais désignent des clients différents. Cela affaiblit l’hypothèse « la deuxième instance est intrinsèquement défectueuse ».

Les incidents publics rendent l’essai sans graphes pertinent, sans prouver une correspondance exacte : [vLLM #55406](https://github.com/vllm-project/vllm/issues/55406), [#32834](https://github.com/vllm-project/vllm/issues/32834), [SGLang #9481](https://github.com/sgl-project/sglang/issues/9481).

## 2. Le plan de séance recommandé

**Trois configurations au maximum, avec embranchements.** Tout tester dans cette séance sacrifierait les durées utiles et la récupération des preuves.

| Minutes depuis location | Travail |
|---|---|
| 0–30 | Installation, vérification cuda-gdb, espace disque, manifeste, préparation des dumps |
| 30–62 | **A : référence MPS instrumentée**, MTP3, graphes, deux instances |
| 62–90 | **B : même configuration sans graphes CUDA**, compilation conservée |
| 90–114 | **C adaptatif**, décrit ci-dessous |
| 114–120 | Arrêt, analyse finale, copie vérifiée, destruction |

Ce sont des **échéances maximales**, pas des attentes obligatoires. Chaque plantage avance immédiatement la suite, après écriture complète des dumps et arrêt vérifié.

L’endurance existante représente **jusqu’à 22 minutes**, avec chauffe et vidage, auxquelles s’ajoute le démarrage : [banc_moteur.py:46](<DEPOT>/pod/atelier/banc_moteur.py:46). A réserve 10 minutes de démarrage, B six. C ne démarre que si sa fenêtre complète tient dans le temps restant.

### Arbre de décision

```text
A plante et produit un dump exploitable
  → analyser le noyau ; jouer B.
A tient 15 min
  → défaut non reproduit ; répéter A avant tout verdict sur B.

B tient les critères à 465/min
  → C = répétition de B, autre graine, priorité absolue.
B ne plante pas mais sature
  → C = une instance sans MPS, u=0.94, 465/min.
B plante
  → C = --enforce-eager, deux instances MPS, MTP3.
```

Interprétations :

- **B tient deux fois :** contournement utilisable en exploratoire ; graphes ou timing associé fortement impliqués.
- **B plante, eager tient :** compilation suspecte, sans localisation certaine.
- **Eager plante :** le rejeu des graphes et `torch.compile` ne sont pas nécessaires à la reproduction.
- **Une instance sans MPS tient :** solution alternative pratique, indépendamment de la réparation MPS.
- **A ne reproduit pas :** aucune attribution causale fondée sur la comparaison suivante.

**Arrêts :** défaut CUDA immédiat, service refusé, carte non libérée, échéance du créneau. Deux échecs ferment la configuration ; ils n’obligent pas à acheter une deuxième reproduction si la première fournit déjà le dump et que le budget manque.

### Ce que j’élague

| Essai | Décision |
|---|---|
| **MTP1** | Réserve après eager, seulement si les plantages libèrent assez de temps. Change la profondeur et le régime de charge. |
| **Une instance sous MPS**, u=0,47, 232/min | Diagnostic secondaire : teste si le second client est nécessaire dans ce régime. Un succès ne prouve pas son implication. |
| **MPS à 50 %** | Dernier choix. Change ressources visibles et timing ; ce n’est pas une réparation ciblée. |
| Nouveau vLLM | Hors séance sans correctif concordant et image préparée avant location. |
| Marlin, autre attention, hôte zéro, asynchrone coupé | Ne pas répéter : déjà peu discriminants. |

`CUDA_MPS_ACTIVE_THREAD_PERCENTAGE=50` doit précéder l’initialisation des clients et les captures. Il limite les ressources accessibles, **sans réserver deux moitiés exclusives du GPU**. [NVIDIA](https://docs.nvidia.com/deploy/mps/latest/when-to-use-mps.html).

### Une grosse instance peut-elle dépasser 465/min ?

**Possible, pas prédit par le facteur 1,78.**

La mesure concerne la même charge **par instance**, donc environ la moitié du trafic total. Doubler le trafic change les lots, le préremplissage et les files. Le raccourcissement de période n’est pas un multiplicateur direct de capacité.

À u=0,94, une seule copie des poids laisse environ **47 Gio de cache**, contre environ 18 Gio cumulés avec deux copies. Cela peut aider. Mais MNS64, le calcul et les lancements CPU peuvent devenir limitants. Tester d’abord **465/min, MNS64 inchangé** ; aucune recherche du plafond dans cette séance.

## 3. Core dump : réglage et récupération

Dans un dossier propre à la configuration, sur le disque du pod :

```bash
mkdir -p "$D/cuda"
export CUDA_ENABLE_COREDUMP_ON_EXCEPTION=1
export CUDA_COREDUMP_SHOW_PROGRESS=1
export CUDA_COREDUMP_GENERATION_FLAGS=skip_nonrelocated_elf_images,skip_global_memory,skip_shared_memory,skip_local_memory,skip_abort
export CUDA_COREDUMP_FILE="$D/cuda/core.%h.%p.%t"
unset CUDA_LAUNCH_BLOCKING
ulimit -c 0
```

Le manuel CUDA 13.0 indique que `skip_global_memory` retire aussi la mémoire constbank ; je préfère donc cette liste documentée à l’ajout de `skip_constbank_memory`. `skip_abort` évite le dump CPU. [NVIDIA CUDA-GDB](https://docs.nvidia.com/cuda/archive/13.0.0/cuda-gdb/index.html).

**Sous MPS, plusieurs dumps sont attendus**, puisque les autres clients peuvent tomber à leur tour. Le dump peut identifier le noyau et le thread fautifs dans un graphe ; il ne démontre pas nécessairement l’origine d’un pointeur corrompu. [NVIDIA](https://docs.nvidia.com/cuda/archive/13.0.0/cuda-gdb/index.html), [exemple vLLM](https://vllm.ai/blog/2025-08-11-cuda-debugging).

**Taille : non déterminable avant reproduction.** Les mémoires lourdes sont exclues, mais les images de noyaux restent présentes. Prévoir plusieurs centaines de Mo possibles, avec **2 Gio de réserve opérationnelle**, sans en faire une borne garantie. Mesurer après le premier dump.

### cuda-gdb

**Attendu dans l’image devel via ses outils CUDA, mais sa présence dans votre image construite n’est pas vérifiée.** Le Dockerfile NVIDIA installe les métapaquets d’outils ; votre Dockerfile ne teste pas le binaire. [Dockerfile NVIDIA](https://gitlab.com/nvidia/container-images/cuda/-/raw/master/dist/13.0.3/ubuntu2404/devel/Dockerfile).

Une commande au début :

```bash
/usr/local/cuda/bin/cuda-gdb --version
```

Si absent, installer pendant les 30 minutes prévues :

```bash
apt-get update && apt-get install -y --no-install-recommends cuda-gdb-13-0
```

Ne pas lancer vLLM sous cuda-gdb : cela modifierait le fonctionnement MPS. Lire **le dump après le défaut**, sans attachement ni ptrace :

```bash
timeout 90s /usr/local/cuda/bin/cuda-gdb -nx -batch \
  -ex "target cudacore $CORE" \
  -ex "info cuda kernels" \
  -ex "info cuda threads" \
  -ex "bt" \
  -ex "x/12i \$pc" \
  > "$CORE.cuda-gdb.txt" 2>&1
```

Faire cela pour chaque dump. Conserver les bibliothèques et caches de compilation sur le pod jusqu’à l’analyse. Copier le texte immédiatement, puis les dumps dans l’archive vérifiée.

## 4. Changements minimaux avant location

1. **Variables :** ajouter les trois variables d’activation et de drapeaux. La liste de drapeaux dépasse aussi la limite actuelle de **64 caractères**, indépendamment du problème `/` : [x30.py:73](<DEPOT>/charge/x30.py:73).
2. **Chemin :** générer `CUDA_COREDUMP_FILE` dans `servir.sh`, à partir de `$D`. Éviter d’ouvrir arbitrairement les chemins dans `ENV_EN_PLUS`.
3. **Fin de défaut :** attendre la fin d’écriture du dump avant de tuer les producteurs. Délai borné, puis échec explicite si incomplet.
4. **Analyse et archive :** lancer cuda-gdb avant archivage ; dumps et textes sous `$SEANCE`, donc inclus dans l’archive existante. Adapter réserve de disque, trafic et délai de copie.
5. **Surveillance :** `service refusé`, `json_invalid`, grille terminée sans essai et absence de progression doivent terminer le créneau immédiatement.
6. **Répétition :** le mode endurance actuel joue **un seul essai par configuration**, même avec un `max_essais` supérieur : [balayer.py:398](<DEPOT>/pod/atelier/balayer.py:398). Prévoir explicitement les répétitions.
7. **Guetteur :** dans [banc_moteur.py:283](<DEPOT>/pod/atelier/banc_moteur.py:283), la branche « PID mort » renseigne `mort`, mais le SIGTERM du générateur est dans le `elif` suivant. À corriger pour interrompre aussi ce cas, en préservant l’écriture des dumps.

### Commandes vLLM sans ambiguïté de JSON

Utiliser un tableau Bash commun. `$MODELE` désigne le **distillé fusionné**, pas le dépôt assistant :

```bash
commun=(
  "$MODELE"
  --served-model-name gemma-4-26B-A4B-distille
  --quantization fp8
  --enable-auto-tool-choice --tool-call-parser gemma4
  --reasoning-parser gemma4
  --chat-template "$DEPOT/pod/tool_chat_template_gemma4_outils_figes.jinja"
  --chat-template-content-format string
  --max-model-len 32768
  --enable-prefix-caching
  --enable-prompt-tokens-details
  --limit-mm-per-prompt '{"image":0,"audio":0,"video":0}'
  --max-num-seqs 64 --max-num-batched-tokens 4096
  --prefix-cache-retention-interval 32
  --prefix-caching-hash-algo xxhash
  --stream-interval 4
  --enable-logging-iteration-details --cudagraph-metrics
)
spec3='{"method":"mtp","model":"google/gemma-4-26B-A4B-it-assistant","revision":"6e5aaaf4c42b98394530b8fda2e95cadd65c151c","num_speculative_tokens":3,"disable_eagle_block_drop":true}'
spec1="${spec3/\"num_speculative_tokens\":3/\"num_speculative_tokens\":1}"
```

Pour chaque instance, avec son port :

```bash
# A : référence, deux lancements, MPS actif
VLLM_USE_SIMPLE_KV_OFFLOAD=1 vllm serve "${commun[@]}" \
  --gpu-memory-utilization 0.47 \
  --kv-offloading-size 200 --kv-offloading-backend native \
  --speculative-config "$spec3" --port "$PORT"

# B : même commande A avec cet argument supplémentaire
--compilation-config '{"cudagraph_mode":"NONE"}'

# Eager : même commande A avec cet argument supplémentaire
--enforce-eager

# MTP1 : commande A, remplacer "$spec3" par "$spec1"

# Une instance sans MPS : commande A, remplacer 0.47 par 0.94
# et 200 par 400 ; démon MPS arrêté et variables MPS retirées.

# Une instance sous MPS : commande A inchangée, un seul lancement,
# charge totale 232/min.

# Ressources MPS limitées : commande A précédée de
CUDA_MPS_ACTIVE_THREAD_PERCENTAGE=50
```

Dans les fichiers de configuration de l’atelier :

```text
ARGS_EN_PLUS=--compilation-config '{"cudagraph_mode":"NONE"}'
```

Puis **générer les fichiers avec `ecrire_config`**, sans réécriture manuelle intermédiaire. `args_instance` utilise déjà `shlex.split` : [x30.py:251](<DEPOT>/charge/x30.py:251).

### Tests Mac à sec

À faire après ces changements, hors de cette relecture :

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest charge.tests.test_x30
X30_A_SEC_DEBUG=1 /bin/bash pod/x30-26b-a-sec.sh
```

Ajouter quatre contrôles ciblés :

- aller-retour grille → fichier `.env` → **argv réellement reçu par le faux vLLM** ; `json.loads` doit accepter chaque argument JSON ;
- environnement reçu par le faux moteur : activation, drapeaux complets, chemin propre à la configuration ;
- faux dump puis faux cuda-gdb : texte et dump présents dans l’archive ;
- service refusé, PID mort et dump lent : arrêt borné, aucune attente silencieuse.

Le Mac valide la transmission et l’orchestration. Il ne valide pas le comportement CUDA.

## 5. Les pièges décisifs

- **Budget réel :** 120 minutes à 1,80 $/h font **3,60 $ hors frais**. Une réserve de copie et stockage supérieure à 0,40 $ impose une durée moindre ou un plafond différent. L’ancienne séance `debug-mps` est chiffrée à 5 $, pas 4 $.
- **Un succès de 15 minutes ne certifie pas des heures de stabilité.** Écrire « tient deux passages », avec durée et charge.
- **Une saturation sans plantage n’innocente rien**, surtout pour eager ou MTP1.
- **Les deux décès MPS comptent comme un incident**, pas deux reproductions.
- **Le premier dump peut être celui d’une victime secondaire.** Analyser tous les dumps et les rapprocher des PID MPS.
- **Ne pas couper le dump avec le nettoyage automatique.**
- **Ne pas désactiver le cache hôte pour simplifier le diagnostic** : cela changerait encore le régime.
- **Le rejeu valide le moteur et les latences, pas la qualité bancaire.** Une nouvelle configuration reste exploratoire jusqu’à sa validation qualité.

**Choix recommandé : référence avec dump, puis sans graphes, puis répétition ou eager selon le résultat. Le repli utilisable demeure la v9 sans MPS ; la grosse instance est l’alternative à tester si le contournement sans graphes sature.**