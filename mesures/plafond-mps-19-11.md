# Séance plafond-mps du 19/11/2026 : le plafond de l'ancien runner sous MPS est entre 535 et 615/min (exploratoire)

> Écrit par l'orchestrateur à partir de l'archive vérifiée `~/.cache/agent-sous-charge/seances/plafond-mps-20261119-0106.finale/`
> (70 Mo, sha256 `6391521f…`, preuve déposée, machine détruite d'elle-même, absence vérifiée par l'API).
> Vast 61343238 (Japon, 1,763 $/h), louée à 01:07 (heure de Paris), téléchargement du modèle 18 min, atelier de 01:27 à
> 02:45, détruite à 02:47. Code : master ea4d7a6. Grille `pod/atelier/grilles/plafond-mps-v1.yaml`, puis `frais-615` ajoutée.
> **Rien d'officiel** : rejeu sans robots, qualité non mesurée.

## 1. Résultats (2 × FP8, MTP 3, hôte 400 Gio, MPS, `VLLM_USE_V2_MODEL_RUNNER=0`, un seul service sauf le dernier essai)
| Ordre | Palier | Verdict | Tour p95 | 1er token p99 | File (début → fin) | Cache KV |
|---|---|---|---|---|---|---|
| 1 | 707/min | **saturé** : 1 248 pannes, la file s'emballe | ∞ | ∞ | 67 → 221 | 82 % |
| 2 | 615/min | chauffe insuffisante (la file monte) | 5,73 s | 1,82 s | 2,1 → 4,1 | 45-50 % |
| 3 | 615/min, rejoué plus long | **saturé** de justesse | 6,31 s | **2,51 s** (limite 2 s) | 3,0 → 6,0 | 47-53 % |
| 4 | 535/min | **tenu**, devenu la référence | 4,83 s | 0,57 s | 1,6 → 1,9 | 36-39 % |
| 5 | 615/min, **service neuf** | coupé par l'échéance, sans verdict ni journal copié | — | — | — | — |

- **Plafond de cette configuration : entre 535 et 615/min, soit ×23,2 à ×26,6.** La veille, 615 avait tenu (1er token p99
  0,62 s) ; cette nuit il échoue deux fois. 615 est donc au bord, à la limite du bruit d'une séance à l'autre.
- **Le premier token des appels reste bas** sur les premières minutes à 615 (p99 0,45 à 0,54 s entre 60 et 300 s). C'est la
  file qui grossit lentement, en fin de fenêtre, qui fait franchir la limite des 2 s.
- **Contamination non tranchée :** les essais 2 et 3 suivaient la saturation à 707 sur le même service. Le test sur service
  neuf (essai 5) n'a pas eu le temps de conclure.
- **Endurance non jouée** (temps épuisé). La carte est restée saine : fréquence maximale, 61 °C, aucun bridage.

## 2. Leçons pour le protocole v10
- **Après une saturation, redémarrer le service** (ou vider le cache) avant tout autre palier.
- **Le départ haut a coûté** : 707 a saturé franchement et a peut-être pollué la suite. Pour un plafond, partir du dernier
  palier tenu plus une marge, et redémarrer après chaque saturation.
- **Le temps** : téléchargement de 18 min ce soir. Un disque conservé l'éviterait.
- **Le plafond est un nuage de ±5 à 10 %**, pas un point : il faut le témoin d'ouverture et de clôture, et des A/B/B/A sur
  le même trafic.

## 3. Coût
- Crédit Vast : 7,82 $ + 25 $ déposés par Amir − 29,90 $ = **≈ 2,92 $** (plafond 5 $). Robots : 0 $.
- **Projet ≈ 321,7 $** (plafond écrit ≈ 350 $ avec l'enveloppe de 25 $ du 19/11).
