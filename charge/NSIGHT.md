# Profiler au palier de rupture : Nsight Systems et Nsight Compute

> Procédure **écrite, pas encore jouée** (E2, 08/11). Elle sert l'étape (1) de la boucle d'optimisation (protocole v5 §10) : voir où part le temps, à la microseconde, avant de choisir la marche suivante. Les options marquées **[à vérifier]** sont à confirmer sur l'image épinglée (vLLM 0.32.0, CUDA 13) dans les premières minutes de la première séance, avant toute capture.

## Quand
- À chaque marche, **après** la mesure du palier, jamais pendant : le profileur ralentit la carte, donc il fausserait le chiffre.
- Au **débit de rupture** de la marche (celui où le tour p95 atteint 10 s, interpolé par `analyse.interpoler_limite`), relancé pour environ 5 minutes : 3 minutes pour retrouver le régime, puis une capture courte.
- Coût : environ 10 minutes de H100 par marche, soit 0,45 $ à 2,69 $/h.

## Nsight Systems : la chronologie de la carte et du CPU
Question à laquelle il répond : la carte attend-elle (trous entre deux pas, ordonnanceur CPU trop lent, copies) ou calcule-t-elle tout le temps, et dans quels kernels ?

1. Vérifier que l'outil est là : `nsys --version`. S'il manque, il faut l'ajouter à l'image (paquet `cuda-nsight-systems`), ce qui change son empreinte : à prévoir avant la séance (proposition de ticket dans E2).
2. Lancer le serveur **sous nsys**, capture déclenchée à la demande :
   ```bash
   VLLM_TORCH_CUDA_PROFILE=1 nsys profile -o /workspace/seance/nsys/marche-N \
     --trace=cuda,nvtx,osrt,cublas --cuda-graph-trace=node --trace-fork-before-exec=true \
     --capture-range=cudaProfilerApi --capture-range-end=repeat:2 \
     vllm serve <arguments épinglés de la marche>
   ```
   **[à vérifier]** : dans les versions récentes de vLLM, le réglage du profileur passe par `--profiler-config` (par exemple `{"profiler": "cuda"}`) plutôt que par la variable `VLLM_TORCH_CUDA_PROFILE` ; lire `vllm serve --help=all | grep -i profil`. Le principe ne change pas : les points d'entrée `POST /start_profile` et `POST /stop_profile` appellent `cudaProfilerStart` et `cudaProfilerStop`.
3. Lancer la charge au débit de rupture : `python -m charge.moteur --paliers <débit> --chauffe-max-s 180 --fenetre-s 60 …`.
4. Après 3 minutes : `curl -X POST localhost:8000/start_profile`, attendre **15 s**, `curl -X POST localhost:8000/stop_profile`. Quinze secondes suffisent (des centaines de pas) et gardent le fichier sous 1 à 2 Go.
5. Lire, sur le pod ou après la copie :
   ```bash
   nsys stats --report cuda_gpu_kern_sum,cuda_api_sum,nvtx_sum,cuda_gpu_mem_time_sum marche-N.nsys-rep
   ```
   Ce qu'on note dans le ticket de la marche : part du temps où la carte est occupée (et la longueur des trous entre deux pas), les cinq kernels qui prennent le plus de temps (attention, multiplications de matrices, normalisations), la durée d'un pas de décodage au lot de rupture, le temps CPU de l'ordonnanceur par pas (plages NVTX de vLLM), et si les graphes CUDA sont bien utilisés.

## Nsight Compute : chaque kernel face à sa limite
Question à laquelle il répond : un kernel est-il limité par la mémoire ou par le calcul, et à quelle distance de la limite de la carte (3,35 To/s, 989 TFLOPS en BF16) est-il ? C'est l'outil du kernel maison.

1. Il sérialise les kernels et ralentit chacun de 10 à 100 fois : **jamais sur le serveur en charge**. On rejoue un pas : un petit script hors ligne (`LLM` de vLLM, ou le kernel seul) avec le lot et les longueurs de contexte relevés au palier de rupture (le journal donne les tokens d'entrée de chaque appel).
2. Capture ciblée :
   ```bash
   ncu --target-processes all --kernel-name regex:"attn|flash|gemm|cutlass" \
       --launch-skip 200 --launch-count 20 --set full --import-source yes \
       -o /workspace/seance/ncu/marche-N python rejouer_pas.py --lot <n> --contexte <tokens>
   ```
3. Lire : `ncu --import marche-N.ncu-rep --page details --section SpeedOfLight --section MemoryWorkloadAnalysis`. On retient, pour chaque kernel : la part de la bande passante mémoire et la part du calcul atteintes (le « speed of light »), et sa place sur le graphique de la limite (roofline).
4. **Permissions** **[à vérifier]** : dans un conteneur, Nsight Compute a besoin des compteurs de performance de la carte. Si l'hôte les réserve à l'administrateur, on lit `ERR_NVGPUCTRPERM`. À tester dans la première minute de la première séance (`ncu --query-metrics` puis une capture d'un kernel de test). Si c'est bloqué chez Runpod, repli : Nsight Systems seul, plus le profileur PyTorch, et le calcul de la limite à la main (octets lus ÷ durée du kernel).

## Ce qu'on garde
Les fichiers `.nsys-rep` et `.ncu-rep` partent avec la copie toutes les 5 minutes (`charge/pod/copier.py`), vers `~/.cache/agent-sous-charge/seances/<séance>/`, jamais sur le Bureau. Le ticket de la marche cite la ligne de `nsys stats` qui justifie le choix de la marche suivante.
