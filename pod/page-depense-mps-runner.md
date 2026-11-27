# Page de dépense : la séance MPS-RUNNER (une H100, l'ancien runner de vLLM sous MPS, une grosse instance)

> Écrite le 18/11/2026 au soir par l'orchestrateur (mode automatique, CLAUDE.md). Accord d'Amir, écrit, à la proposition
> « une dernière séance courte, d'environ 4 $, le projet finirait vers 320 $ » : « Think about this deeply… ask codex for a
> plan… Et ensuite go ». Dépensé avant : ≈ 315,7 $ (`mesures/debug-mps-18-11.md` § 5). **Rien d'officiel** : rejeu sans
> robots, protocole gelé non touché. Rien n'est loué sans cette page et la répétition à sec verte sur le commit lancé.

## 1. La question
La relecture gratuite des journaux (`mesures/debug-mps-18-11.md` § 6) montre que, sous MPS, le tampon des jetons
échantillonnés contient des activations juste avant chaque plantage. Le jeton aberrant réinjecté fait l'accès illégal.
Hypothèse : une course interne à vLLM, que MPS révèle. Le suspect est le « V2 Model Runner » de 0.32 avec le MTP ;
#35288 et #53520 sont des analogues, mais sur l'ancien runner. L'essai tranche. Trois questions :
1. l'ancien runner (`VLLM_USE_V2_MODEL_RUNNER=0`) tient-il 15 min sous MPS à 465/min, et jusqu'où monte-t-il ?
2. s'il plante, est-ce que couper les graphes CUDA suffit ?
3. une seule grosse instance sans MPS (u 0,94) dépasse-t-elle le témoin v9 (465/min confirmé, 482 saturé) ?

## 2. Ce qu'on achète
La location de debug-mps à l'identique (`louer_vast.py --seance debug-mps` : plafond 5 $, ≤ 2,0 $/h, 160 Go ; fin de la
machine armée par onstart ; garde du Mac ; copie bornée ; destruction sur preuve, sinon arrêt ; ni robots ni
quantification). La grille `pod/atelier/grilles/mps-runner.yaml` est jouée par le pilote automatique :

| # | Configuration | Mode | Quand |
|---|---|---|---|
| 1 | `mps-v1` : 2 × FP8, MPS, MTP 3, `VLLM_USE_V2_MODEL_RUNNER=0` | endurance 15 min à 465/min | toujours |
| 2 | `mps-v1-moteur` : la même (même service) | moteur depuis 465, 3 essais | si 1 **tient** |
| 3 | `mps-graphes-none` : runner V2, `--compilation-config '{"cudagraph_mode":"NONE"}'` | endurance | toujours (même si 1 est refusé au démarrage) |
| 4 | `une-instance` : 1 × FP8, sans MPS, u 0,94, hôte 400 Gio, MTP 3 | moteur depuis 465, 3 essais | toujours |

## 3. Corrigé avant de louer (testé sur le Mac)
- **`charge/x30.py`** : tout argument JSON de `ARGS_EN_PLUS` doit survivre à `shlex.split`, sinon refus dès la
  validation. C'est la cause de l'essai sans graphes perdu à mps-marlin (`{cudagraph_mode:NONE}`, json_invalid).
- **`pod/atelier/banc_moteur.py`** (relevé par Sol) : une instance morte coupe aussi le générateur. Avant, chaque
  plantage laissait environ 15 min de charge contre un serveur mort (mps-marlin : plantage à 18:01, essai suivant à 18:18).
- Un test permanent pour la grille (`test_grille_mps_runner`) : aller-retour par le fichier `.env`, JSON valide.

## 4. Ce que ça coûte
| Poste | Montant |
|---|---|
| Réserve : disque arrêté 48 h + trafic au pire | ≈ 1,47 $ |
| Robots | 0 $ |
| Location jusqu'à l'échéance absolue | ≤ 3,5 $ ; arrêt dur à 4 $ |
| **Tout compris** | **≤ 5 $ ; attendu ≈ 3 à 3,5 $** (debug-mps 2,70 $, mps-marlin 2,91 $) ⇒ projet attendu ≈ 319 $, au pire ≈ 320,7 $ |

## 5. Lancer
```
python3 pod/louer_vast.py --seance debug-mps --nom mps-runner-$(date +%Y%m%d-%H%M)
VARS_EN_PLUS="AUTO_GRILLE=pod/atelier/grilles/mps-runner.yaml X30_ABAB_MAX=0" \
  bash pod/x30-26b-mac.sh --debug-mps --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier imprimé par la location> &
```
Surveillance : « service refusé », « toutes les grilles sont jouées », et toute carte sans essai en cours plus de 5 min
ramènent l'orchestrateur, qui ajoute une grille d'une ligne ou ferme l'atelier.

## 6. Ce qu'on décide après
- **1 tient :** contournement candidat (« tient 15 min », pas « stable ») ; le runner V2 fortement suspect. MPS devient utilisable avec l'ancien runner, et 2 donne son plafond. On
  le signale à vLLM, preuves à l'appui (jetons aberrants, journaux).
- **1 plante, 3 tient :** les graphes CUDA sont en cause, avec un coût de débit à mesurer.
- **1 et 3 plantent :** MPS est écarté pour vLLM 0.32. Restent le témoin v9, ou la grosse instance si 4 le bat.
