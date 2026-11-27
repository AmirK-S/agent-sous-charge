# Protocole d'atelier v10 (brouillon du 19/11/2026, non gelé, à relire par Sol)

> But : monter le ×N séance après séance, vite et pour peu d'argent, sans fausser les comparaisons. Une location enchaîne
> plusieurs phases, puis la machine est **arrêtée** (disque conservé) au lieu d'être détruite.
> **Rien de publiable ici** : l'atelier trie et prépare. Le chiffre publié viendra d'une seule mesure officielle v10, sur
> la configuration figée, avec son propre protocole écrit avant les résultats.

## 1. Une location, des phases, chacune avec son budget et sa porte
| Phase | Contenu | Budget de temps | Porte d'arrêt |
|---|---|---|---|
| 0. Mise en route | Disque conservé si possible, sinon installation ; identité (empreintes du modèle, du code, de la config) ; contrôle du texte seul puis sous concurrence | 10 min (disque conservé) à 45 min | Texte faux, identité différente : rien ne part |
| 1. Témoin d'ouverture | Meilleure configuration connue, au dernier palier tenu | 1 essai moteur | Écart de plus de 5 % avec sa dernière mesure : enquête avant toute comparaison |
| 2. Criblage | Un essai par levier, **au même débit** que le témoin | 1 essai chacun | Plantage ou jetons corrompus : levier arrêté |
| 3. Combinaison | Les seuls gagnants réunis, puis recherche du plafond | ×1,15 puis bissection à 3 % ; départ selon la marge | — |
| 4. Confirmation | A/B/A/B du combiné contre le témoin | 4 essais | Gain sous le bruit (5 %) : garder le plus simple |
| 5. Qualité | Service neuf, même empreinte que le gagnant ; robots sur le développement | ≈ 25 min | Qualité sous la référence : gagnant refusé |
| 6. Endurance | Gagnant à son plafond moins 5 % | 45 à 60 min | Plantage, dérive de la file ou du cache |
| 7. Témoin de clôture | Témoin rejoué une fois | 1 essai | Écart de plus de 5 % avec l'ouverture : la séance a dérivé, comparaisons à reprendre |
| 8. Fin | Copie vérifiée de tout, puis arrêt avec disque conservé | réservé dès le départ | Pas de copie vérifiée : arrêt, jamais destruction |

Le temps des phases 5 à 8 est **réservé au départ** : le criblage ne peut pas le manger.

## 2. Règles anti-contamination (corrigées après la relecture de Sol, `banc/relecture-protocole-v10-sol-19-11.md`)
1. **Même trafic dans une comparaison :** les essais comparés rejouent le même trafic, les mêmes arrivées et les mêmes
   graines. Une tranche neuve se prend entre deux paires, jamais à l'intérieur. Un manifeste du trafic (empreinte de la
   liste exacte des conversations) est écrit pour chaque essai. Ordre alterné A/B puis B/A (A/B/B/A), pas A/B/A/B.
2. **Chaleur :** redémarrer vLLM ne refroidit pas la carte. Avant chaque mesure, la température et les fréquences doivent
   être stabilisées, avec la même chauffe. nvidia-smi (`-q -d PERFORMANCE,CLOCK,POWER,TEMPERATURE`) est échantillonné
   pendant l'essai :
   - un bridage thermique ou matériel rejette l'essai ;
   - un plafond électrique logiciel (`SW Power Cap`) identique des deux côtés est noté, pas rejeté ;
   - un champ indisponible est écrit comme tel.
3. **Cache :** service neuf à chaque changement de configuration. Entre deux essais d'un même service :
   - drainage ;
   - `POST /reset_prefix_cache?reset_external=true` sur chaque moteur (vLLM 0.32, sous `VLLM_SERVER_DEV_MODE=1`),
     succès attendu ;
   - puis la même chauffe du cache.
4. **Qualité sur service neuf**, même identité exacte que la configuration gagnante.
5. **Identité complète :** SHA-256 du contenu des poids, de l'adaptateur, de l'assistant MTP, du tokenizer, du gabarit, du
   trafic, des modifications locales, des dépendances et du pilote. Aujourd'hui `empreinte_modele()` ne lit que les noms et
   les tailles : deux fichiers différents peuvent partager la même identité. À corriger avant la v10.
6. **Qualité chiffrée :** marge de non-infériorité écrite avant, passages appariés, règle par scénario. La qualité au calme
   ne suffit pas pour le débit retenu : une mesure sous charge (10 % de robots notés) la complète.

## 3. Le criblage, plus rapide
- **Même débit pour tous les leviers**, celui du témoin. Indicateurs, dans cet ordre :
  1. les critères de latence (tour p95, 1er token p99), et aucune panne ;
  2. les **tokens émis par milliseconde** de calcul (pas le taux d'acceptation seul) ;
  3. la file et le cache en fin de fenêtre.
- Un levier passe au combiné s'il bat le témoin de plus de 5 % sur l'indicateur 2, ou s'il gagne nettement en latence ou
  en file sans perdre ailleurs (un levier de latence peut relever le plafond sans changer les tokens par milliseconde).
- Chaque levier part des défauts du témoin. **Aucun héritage implicite** entre configurations : le combiné reprend
  explicitement chaque valeur gagnante, `VLLM_USE_V2_MODEL_RUNNER=0` compris.

## 4. Observabilité (chaque essai, plus une capture profonde sur le témoin et le gagnant)
- Déjà là : métriques par instance, pas du moteur, routeur, CPU par fil, nvidia-smi, journaux MPS.
- À ajouter :
  - temps avant l'entrée du moteur (routeur, API, tokenisation) ;
  - acceptation MTP par position et tokens émis par pas ;
  - copies du cache hôte (octets, durée) ;
  - fréquence mémoire et raisons de ralentissement ;
  - `--kv-cache-metrics` et `--per-request-spec-decode-metrics summary`.
- Capture profonde, témoin et gagnant seulement : nsys CUDA court (deux moteurs, période commune) et profileur PyTorch du
  moteur (`--profiler-config`).
- Tout est gardé et copié, avec une copie continue et une copie finale vérifiée.
- Visuels prévus :
  - débit contre latence ;
  - frise puissance, fréquence, file et cache ;
  - les deux instances côte à côte ;
  - le travail par pas ;
  - le CPU par fil ;
  - le ×N au fil des séances.

## 4 bis. Budgets de temps réalistes (mesurés, Sol)
- Démarrage d'un service : 6 à 10 min. Essai moteur : 4 à 6 min. A/B/B/A : 40 à 64 min.
- Qualité, endurance, témoins et copies : environ 3 h hors criblage. Les séances de criblage et la validation finale peuvent
  donc être séparées, avec reprise de l'état d'une séance à l'autre.
- Toutes les échéances sont absolues et comprennent redémarrages, drainage, une reprise et la copie.

## 5. La machine conservée entre deux séances
- En fin de location : copie vérifiée, puis **arrêt** (disque conservé : poids, environnement, points de contrôle 4 bits
  ou du brouillonneur). Coût du disque arrêté noté chaque jour (≈ 0,13 $/Go/mois chez Vast).
- Arrêt par l'API Vast (`PUT /instances/{id}/`, `{"state":"stopped"}`), état réel vérifié ensuite.
- Le coût du disque arrêté se calcule au tarif réel de l'offre, sur les Go réservés. La machine est **détruite d'office**
  dès que ce coût cumulé dépasse celui d'une réinstallation (≈ 1 $), ou si aucune séance n'est prévue.
- Au redémarrage, la carte peut être prise. Repli : nouvelle location et réinstallation (comme aujourd'hui).
- Les données lourdes restent sur la machine, jamais sur le Bureau.

## 6. Ce qui va ailleurs qu'une H100
La quantification 4 bits et l'entraînement d'un brouillonneur (sur nos conversations enregistrées) se font sur une carte
moins chère. La H100 ne sert qu'à mesurer.

## 7. À outiller avant la première séance v10 (tout testé à sec sur le Mac)
- Vidage du cache des préfixes entre essais.
- Tranche de trafic par essai.
- Garde de bridage.
- Témoins d'ouverture et de clôture automatiques.
- Réserve de temps des phases 5 à 8.
- Fin par arrêt avec disque conservé (au lieu de la destruction).
- Ajouts d'observabilité du § 4.
