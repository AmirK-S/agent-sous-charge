# Séance mps-runner du 18-19/11/2026 : MPS tient avec l'ancien runner de vLLM, au moins ×26,6 (exploratoire)

> Écrit par l'orchestrateur à partir de l'archive vérifiée
> `~/.cache/agent-sous-charge/seances/mps-runner-20261118-2313.finale/` (58 Mo, sha256 `c3fccb1c…`, preuve déposée,
> machine détruite d'elle-même, absence vérifiée par l'API).
> Vast 61329220 (Japon, 1,763 $/h), louée à 23:13 (heure de Paris), atelier de 23:33 à 00:51, détruite à 00:53.
> Code : master a6c7518. Grille : `pod/atelier/grilles/mps-runner.yaml`, puis `mps-v1-plafond` ajoutée en séance.
> **Rien d'officiel** : mode moteur (rejeu du trafic de développement), qualité non mesurée, protocole gelé non touché.

## 1. Résultats (deux instances FP8, MTP 3, hôte 400 Gio, MPS, `VLLM_USE_V2_MODEL_RUNNER=0`)
Critères : tour p95 < 10 s, 1er token p99 < 2 s, aucune panne, générateur sain.

| Palier | Verdict | Tour p95 | 1er token p99 | Période du pas (p50) | ×N (sur 1 385/h) |
|---|---|---|---|---|---|
| 465/min, endurance 22 min | 0 plantage ; « interrompu » : 1 conversation sur 6 974 non finie au vidage | 4,31 s | 0,36 s | 26,7 ms | ×20,1 |
| 535/min (moteur) | **tenu** | 4,64 s | 0,42 s | 29,2 ms | ×23,2 |
| 615/min (moteur) | **tenu** | 5,31 s | 0,62 s | 32,3 ms | **×26,6** |
| 707/min (moteur) | coupé à 4,5 min par l'échéance du budget, sans plantage | — | — | — | — |

- **Comparaison au témoin v9 sans MPS** (atelier du 18/11, autre machine) : 465/min confirmé, 482 saturé.
  - À 465/min, le témoin mettait 6,5 s au tour p95 et 1,05 s au 1er token p99.
  - MPS avec l'ancien runner fait 4,31 s et 0,36 s, et tient encore à 615/min avec une marge large.
- **Stabilité :** environ 50 min de charge sous MPS sur deux services, **aucun accès illégal et aucun jeton aberrant**.
  Avec le runner V2, MPS plantait en 1,5 à 8 min. Ce n'est pas une preuve de stabilité sur des heures.
- **MTP :** acceptation 73,6 %, identique au runner V2. Le changement de runner ne dégrade pas le spéculatif.

## 2. Ce que ça établit
- **Contournement candidat :** l'ancien runner évite le défaut. La relecture des journaux (`mesures/debug-mps-18-11.md`
  § 6) avait vu le tampon des jetons corrompu avant chaque plantage. Le runner V2 de vLLM 0.32 sous MPS est donc
  fortement suspect, mais la ligne exacte n'est pas identifiée.
- **Le plafond n'est pas atteint :** au moins ×26,6 en rejeu, ×30 (≈ 693/min) plausible mais pas mesuré.
- **Non joués :**
  - sans graphes avec le runner V2 : essai arrêté par l'orchestrateur, sans résultat, pour donner le temps au plafond ;
  - une grosse instance sans MPS : fermée faute de temps.

## 3. Incidents et leçons
- **Recherche du plafond sautée :** la condition « si tient » ne couvrait pas « interrompu » (1 conversation sur 6 974).
  L'orchestrateur a fermé deux essais et ajouté la grille du plafond.
  - Coût : un redémarrage de 6 min, et l'essai sans graphes déjà lancé 14 s avant la fermeture.
  - Son générateur a été arrêté par pid vérifié.
- **Départ trop bas** (remarque d'Amir) : avec une telle marge à 465, partir de 615 aurait gagné un palier. Règle : le
  départ suit la marge observée.
- **Échéance :** le palier à 707 a été coupé. L'atelier dure environ 80 min sur une location de 2 h, et le démarrage de
  deux instances sous MPS prend 6 à 10 min.

## 4. Coût
- Crédit Vast de 10,90 $ à 7,82 $ : **3,08 $** (plafond 5 $). Robots : 0 $.
- **Projet ≈ 318,8 $** (plafond écrit ≈ 320,7 $ au pire pour cette séance).

## 5. Suite possible (sur nouveau oui d'Amir)
1. Le plafond exact (707, 814…) avec l'ancien runner sous MPS, départ à 615, et une endurance plus longue (≥ 1 h).
2. La qualité au calme avec robots sur cette configuration, puis la confirmation officielle : le chiffre ×26,6 n'est
   publiable qu'après.
3. Signaler le défaut à vLLM (jetons aberrants, journaux MPS, contournement), sans rien publier sans le oui d'Amir.
