# Page de dépense : la séance DEBUG-MPS (une H100, endurance sous MPS, 5 $ tout compris)

> Écrite le 18/11/2026 par une session de travail pour l'orchestrateur (mode automatique, CLAUDE.md). Accord : le oui
> d'Amir transmis par l'orchestrateur le 18/11 (5 $ tout compris pour cette séance). **Rien d'officiel** : développement
> seulement, le protocole gelé n'est pas touché. Rien n'est loué sans cette page relue et la répétition à sec verte
> (`X30_A_SEC_DEBUG=1 /bin/bash pod/x30-26b-a-sec.sh`) sur le commit lancé.

## 1. La question
Dans l'atelier ×30 (`mesures/atelier-x30-18-11.md`), deux instances FP8 **sous MPS** avec le MTP 3 plantent en 7 à 8 min
(« CUDA error: an illegal memory access », dans `AsyncOutput.get_output → copy_event.synchronize`, les deux clients à la
même seconde : `banc/traces-mps-18-11/`). Sans MPS, le témoin tient 465/min (×20,1). Laquelle des pistes de Sol
(`banc/analyse-mps-sol-18-11.md`) fait tenir MPS ? Course entre étapes asynchrones 40 % ; MTP, compilation ou graphes 30 % ;
connecteur de déchargement 20 % ; pilote, MPS ou noyau 10 % (probabilités subjectives de Sol).

## 2. Ce qu'on achète
**Une** H100 SXM chez Vast (les filtres de l'atelier : ≥ 245 Go annoncés, le champ ne disant pas la limite réelle du
conteneur, mesurée au démarrage ; ≤ 2,0 $/h, offre tenue 3 h, 160 Go de disque au lieu de 180 : ni 4 bits ni venv) pour
**l'atelier ×30 tel quel** (`pod/x30-26b.sh`, `pod/atelier/`) lancé par `pod/x30-26b-mac.sh --debug-mps` : même protection
(échéance absolue armée par onstart avant tout SSH, garde du Mac, fin par la machine, copie bornée, destruction sur preuve
liée sinon arrêt, contrôle thermique, `HF_HUB_DISABLE_XET=1`), même pilotage (`sur-machine.sh`). En moins : la
quantification, la qualité au calme (plafond des robots à **0 $** : refusée), le venv de llm-compressor.

La grille (`pod/atelier/grilles/debug-mps.yaml`), mode **endurance** (un essai par configuration, 465/min, chauffe 60 s,
stabilité 60 s, **fenêtre 15 min**, vidage ≤ 300 s ; une instance morte arrête l'essai), UN facteur changé à la fois depuis
la référence (MPS + MTP 3 + hôte 400 Gio, finale v9 pour le reste), dans l'ordre de Sol :

| # | Configuration | Changement | Si elle tient |
|---|---|---|---|
| 1 | `mps-async-non` | `--no-async-scheduling` (MTP 3 gardé) | chevauchement entre étapes fortement impliqué |
| 2 | `mps-hote0` | aucun connecteur (`HOTE_GIO_TOTAL 0` : ni `--kv-offloading-*`, ni `VLLM_USE_SIMPLE_KV_OFFLOAD` ; vérifié dans `vllm.log`) | connecteur impliqué |
| 3 | `mps-graphes-none` | `--compilation-config '{"cudagraph_mode":"NONE"}'` | capture ou rejeu des graphes impliqué |
| 4 | `mps-eager` | `--enforce-eager`, **seulement si 3 plante** (`si_plante`) | compilation suspecte |
| 5 | `mps-mtp1` | MTP 1 | profondeur spéculative impliquée |
| 6 | `mps1-mtp3` | une instance sous MPS (même part de carte, même hôte par instance, 232/min) | le second client est nécessaire au défaut |
| 7 | `mps-clb` | `CUDA_LAUNCH_BLOCKING=1` (en dernier : peut masquer une course) | l'erreur au vrai noyau fautif |
| 8 | `t-async-non` | témoin **sans MPS** avec le contournement 1, seulement si 1 tient (`si_tient`) | le coût du contournement |

Chaque essai garde : le verdict (« plante » à la minute m, noyau ou opération, erreur ; « tient 15 min (renforce la piste,
ne prouve pas la stabilité) » ; ou « ne plante pas mais ne tient pas les critères »), l'extrait du `vllm.log` de chaque
instance, les journaux du serveur MPS (`control.log`, `server.log`), `nvidia-smi -q` et les Xid de `dmesg` s'il est
lisible, la collecte continue. Après un plantage : service, **les deux clients et le démon MPS** arrêtés et vérifiés,
la suite repart de zéro.

## 3. Ce que ça coûte (la preuve avant la recommandation)
Mesuré dans l'atelier du 18/11 (`~/.cache/agent-sous-charge/seances/x30-26b-20261118-0440/`) : machine prête → installation
finie en **20 min** ; un service à deux instances prêt en **6,5 à 8 min** (cache de compilation chaud) ; prix 1,83 $/h ;
disque 0,1333 $/Go/mois ; trafic 0,05 $.

| Poste | Montant |
|---|---|
| Réserve : disque arrêté 48 h (160 Go × 0,1333 $/Go/mois × 48/720) | ≈ 1,42 $ |
| Réserve : trafic au pire (90 Go descendants, 30 montants, arrondis) | ≈ 0,05 à 0,40 $ (offre écartée au-delà de 0,40 $) |
| Robots | **0 $** (aucun) |
| Location jusqu'à l'échéance absolue (5 $ − réserve) | ≤ 3,5 $ ≈ 116 min à 1,83 $/h ; arrêt dur à 4 $ de location |
| **Tout compris** | **≤ 5 $** ; attendu ≈ 3,1 à 3,6 $ (la réserve du disque n'est pas dépensée si la machine est détruite) |

Le temps : location et envoi ≈ 5 min, installation ≈ 20 min, pilote automatique à + 2 min ; fin de l'atelier à l'échéance
moins 17 min (copie, destruction, incident) ≈ 99 min après la location. Une configuration qui tient ≈ 8 + 22 = **30 min** ;
une qui plante à 7–8 min ≈ **18 min**. D'où **2 essais sûrs, 3 ou 4 si la référence et ses voisines plantent tôt** ; l'ordre
met les pistes les plus probables d'abord ; le pilote saute ce qui ne sert plus (`balayer.py clore`) dès qu'une piste tient
(le témoin sans MPS ensuite). Sol estimait 1,5 h pour cinq essais à 3,33 $/h : la réserve du disque (protection identique à
l'atelier) en prend la place ; nous ne promettons pas d'attribution certaine.

## 4. Ce qu'on décide après
- Une piste tient 15 min : elle est **renforcée**, pas prouvée ; la suite (séance plus longue, autre charge) se décide
  sur ce résultat et son coût mesuré par le témoin sans MPS.
- Tout plante : la cause est hors de nos leviers de configuration (pilote, MPS, noyau) ; MPS reste écarté ; le chemin
  ×30 continue **sans MPS** (le témoin à 465/min).

## 5. La fin
Comme l'atelier : la fermeture (commande, échéance, inactivité), `seance/resume.{json,txt}` (partie « endurance »), puis
l'archive, sa place **réservée dès le début** (4 Go soustraits du plafond des copies continues), copiée et vérifiée par le
Mac, la preuve liée, la destruction par la machine ; sans preuve, l'arrêt (copie à la main : `pod/atelier/LISEZMOI.md` § 5).

## Relevé avant location (orchestrateur, 18/11/2026 16:08)
- Dépensé avant : **≈ 310 $** ; cette séance 5 $ tout compris (oui d'Amir : « tu pourras utiliser le budget, je te donne le feu vert ») ⇒ projet ≈ 315 $ au plus (plafond 319 $).
- Crédit Vast 16,51 $ ; aucune de nos instances. Offre : 59816223 (Japon, 1,74 $/h, machine 154060), 122 min au plus. Commit b4fa2a7 (répétition 20/20, relecture de Sol : 3 P0 corrigés).
