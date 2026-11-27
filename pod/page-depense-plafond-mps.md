# Page de dépense : la séance PLAFOND-MPS (une H100, plafond et endurance de l'ancien runner sous MPS, ≤ 5 $)

> Écrite le 19/11/2026 par l'orchestrateur. Accord d'Amir, écrit : « excellent oui » à la proposition « une séance
> d'environ 5 $ pour le plafond exact et la stabilité, avec l'ancien runner sous MPS ; on part de 615, on monte à 707 puis
> 814, et on tient une heure au meilleur palier ; le crédit Vast actuel, 7,82 $, suffit ». Dépensé avant : ≈ 318,8 $
> (`mesures/mps-runner-19-11.md`). **Rien d'officiel** : rejeu sans robots, qualité non mesurée.

## 1. Ce qu'on achète
La location de debug-mps à l'identique (`louer_vast.py --seance debug-mps` : plafond 5 $ tout compris, réserve ≈ 1,47 $,
≈ 120 min de location, fin armée par onstart, garde du Mac, copie bornée, destruction sur preuve). Le code est celui de
mps-runner (a6c7518 et 24d65a6 : seuls des documents ont changé depuis la répétition à sec verte 21/21 du 18/11, 22 h 54).
- `pod/atelier/grilles/plafond-mps-v1.yaml` : la configuration mps-v1 de mps-runner (même empreinte eefbfa59d429), en mode
  moteur depuis 707/min, 4 essais au plus (×1,15 puis bissection).
- L'endurance au meilleur palier tenu (moins ≈ 5 %), ajoutée en séance. Sa fenêtre est réglée par
  `X30_ENDURANCE_FENETRE_S=1800` (30 min, le reste de l'atelier ; une heure ne tient pas dans 5 $ avec le démarrage et la
  recherche) et son vidage par `X30_VIDAGE_MIN_S=420` et son temps estimé par `EST_ESSAI_ENDURANCE_MIN=40` (leçon de mps-runner : une conversation non finie au vidage).

## 2. Ce que ça coûte
| Poste | Montant |
|---|---|
| Réserve (disque arrêté 48 h + trafic au pire) | ≈ 1,47 $ |
| Location jusqu'à l'échéance | ≤ 3,5 $ |
| Robots | 0 $ |
| **Tout compris** | **≤ 5 $**, attendu ≈ 3,1 $ (mps-runner : 3,08 $) ⇒ projet ≈ 322 $, au pire ≈ 323,8 $ |

## 3. Lancer
```
python3 pod/louer_vast.py --seance debug-mps --nom plafond-mps-$(date +%Y%m%d-%H%M)
VARS_EN_PLUS="AUTO_GRILLE=pod/atelier/grilles/plafond-mps-v1.yaml X30_ABAB_MAX=0 X30_ENDURANCE_FENETRE_S=1800 X30_VIDAGE_MIN_S=420 EST_ESSAI_ENDURANCE_MIN=40" \
  bash pod/x30-26b-mac.sh --debug-mps --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
```
