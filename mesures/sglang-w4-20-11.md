# Atelier SGLang et 4 bits (20/11/2026) : aucun des deux ne lève le plafond

> Exploratoire : rejeu sans robots du trafic de développement, mode moteur ; la qualité n'est pas mesurée. Page de dépense
> `pod/page-depense-sglang-w4.md`, grille `pod/atelier/grilles/atelier-sglang-w4.yaml` (+ grilles 003 et 004 ajoutées en
> séance). Archive : `~/.cache/agent-sous-charge/seances/sglang-w4-20261120-0008.finale/` (206 Mo, SHA-256 vérifié,
> `…-copie-verifiee.json`). Heures en UTC dans les journaux, heure de Paris ici.

## 1. En une ligne
Le plafond reste celui de vLLM FP8 à deux instances sous MPS : **535/min tenu (×23,2)**. SGLang 0.5.23 et le 4 bits (W4A16,
deux et trois instances) font moins bien à 535/min. **9,21 $** (crédit Vast 22,63 → 13,42 $), machine détruite d'elle-même
après la preuve, vérifiée par l'API. Projet **≈ 348 $** sur 354 $ accordés.

## 2. La location
Vast 61532213, hôte 154041 (Japon, 1 carte sur 8, 252 Go de mémoire), 1,7533 $/h, du 20/11 00 h 08 à 05 h 23 (5 h 15).
Test de chaleur avant l'installation (200 s de produit matriciel bf16) : 66 °C au plus, 700 W, raison 0x4 seule : sain.
Atelier ouvert en 20 min (SGLang compris).

## 3. Les essais (535/min, même trafic, même graine par paire)
| Essai | Instances | Tour p95 | 1er token p99 | Verdict |
|---|---|---|---|---|
| Témoin d'ouverture, vLLM FP8 (référence) | 2, MPS | 4,85 s | 0,518 s | tenu |
| Référence (base confirmée) | 2, MPS | 4,758 s | 0,452 s | tenu |
| SGLang FP8, sans MTP | 1 | inf | inf | saturé |
| SGLang FP8, MTP 3 (2e essai, `-b`) | 1 | inf (1 346 clients raccrochés sur 1 346, attente ≈ 18 s) | inf | saturé |
| SGLang FP8, 2 instances | 2, MPS | — | — | refusé par la place (FP8 en ligne : ≈ 49 Gio de BF16 au chargement) |
| vLLM 4 bits (arrondi direct, groupes de 32) | 2, MPS | 5,243 s | 0,52 s | tenu, plus lent que la référence |
| vLLM 4 bits | 3, MPS | 18,346 s | 8,255 s | saturé (6,58 Gio de cache par instance) |
| Témoin de clôture, référence | 2, MPS | 4,736 s | 0,417 s | tenu |

Lecture :
- **SGLang** : une seule instance porte toute la charge ; même avec un MTP qui marche (3,12 jetons acceptés par pas, taux
  0,71, contre 3,2 sous vLLM), elle n'absorbe pas 535/min. Deux instances ne tiennent pas en mémoire tant que SGLang charge
  le BF16 avant de convertir en FP8. Pari fermé pour ce modèle sur une H100.
- **4 bits** : la carte est limitée par le calcul (700 W) ; lire deux fois moins d'octets de poids ne fait pas gagner de
  temps, et le noyau 4 bits coûte un peu plus (tour +9 % à deux instances). À trois instances, la mémoire libérée ne suffit
  pas à donner à chacune assez de cache : effondrement. Confirme la prédiction de Sol (« +0 à +20 %, gain central faible »)
  par le bas.
- Le plafond du 4 bits à deux instances a été sauté par le pilote (plus lent à 535, comparaisons à 615 indécises) ; celui
  de SGLang et du 4 bits à trois instances sautés d'office (pas de marge).

## 4. L'effet d'ordre (paires A/A de la référence à 615/min)
- 1re tentative : paire 1 tenue deux fois (tour p95 6,18 puis 5,80 s : **égaux**, le second meilleur) ; paire 2 coupée
  avant la mesure par le contrôle de la mémoire de l'hôte.
- 2e tentative : paire 1 tenue (5,43 s) puis **saturée** (5,92 s, 1er token p99 1,90 s) ; paire 2 « chauffe
  insuffisante » (5,33 s) puis **saturée** (5,85 s). Les deux fois, le second passage est le pire.
- Verdict de l'outil : effet d'ordre **suspect**, paires incomplètes après deux tentatives : **toutes les comparaisons de la
  séance sont dites indécises**. 615/min reste au bord pour la référence, comme le 19/11 : l'écart entre deux passages
  identiques y est du même ordre que les effets cherchés. Les écarts du § 3 à 535/min, eux, sont nets (saturé contre tenu).

## 5. Les écarts de la séance (corrigés en séance, commités)
1. **SGLang + MTP ne démarrait pas** (59ff5c2) : hors ligne, SGLang 0.5.23 relit la configuration de l'assistant MTP sans
   sa révision (`hf_transformers/config.py`, `_try_load_longcat_config`) ; l'assistant est donné par son instantané épinglé.
2. **Le contrôle de la mémoire de l'hôte est faux sur un hôte partagé** : `/proc/meminfo` montre les 2 To de l'hôte entier,
   autres locataires compris (+8,3 puis +18,3 Gio entre deux repos, sans rien de notre côté ; `/dev/shm` 48 Ko, aucun
   segment SysV). Neutralisé pour la suite de la séance (`X30_HOTE_TOLERANCE_GIO=1000`). **À corriger** : mesurer la mémoire
   du conteneur (cgroup), pas celle de l'hôte.
3. **La quantification échouait** (4370e51) : `oneshot` de llm-compressor 0.13 exige un processeur avec un jeu de
   calibration et ne sait pas l'initialiser pour `Gemma4ForConditionalGeneration` ; le tokenizer est passé.
4. **GPTQ trop lent** : ≈ 0,7 s par matrice d'expert, soit 128 × 3 × 30 ≈ 11 500 matrices, plus de 2 h (au-delà des 120 min
   et du budget). Arrêté par son pid ; mode **arrondi direct** ajouté (`QUANT_METHODE=rtn`, même schéma W4A16, groupes de 32,
   même format compressé, même noyau) : 79 s, 15,29 Gio de poids contrôlés, texte exact 24/24 et 36/36. Suffit pour la
   vitesse ; la qualité d'un vrai GPTQ reste non mesurée (inutile tant que la vitesse ne gagne pas).
5. Le témoin de clôture signale une identité de service différente de l'ouverture : c'est le code modifié en séance (points 1
   à 4), pas une dérive du service ; ses chiffres sont dans la fourchette de l'ouverture.

## 6. Ce que ça change
Les réglages du moteur sont épuisés sur une H100 pour ce modèle : vLLM 0.32 (MTP 3, MBT 4096, MPS) reste le meilleur
moteur, le FP8 le meilleur format. Le seul levier restant qui réduit le calcul par jeton est un **modèle plus maigre**
(moonshot, `banc/plan-moonshot-19-11.md` : porte 0 ≈ 1 à 2 $, porte 1 ≈ 3 à 8 $), ou un brouillonneur mieux accepté
(+0 à +15 % au mieux). Le contrôle de l'hôte (point 2) est à réparer avant toute séance officielle.
