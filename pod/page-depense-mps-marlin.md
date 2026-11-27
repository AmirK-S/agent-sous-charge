# Page de dépense : la séance MPS-MARLIN (une H100, Marlin FP8 sous MPS, 5 $ tout compris)

> Écrite le 18/11/2026 par une session de travail pour l'orchestrateur (mode automatique, CLAUDE.md). Accord : le oui
> d'Amir transmis par l'orchestrateur le 18/11 (≤ 5 $ tout compris, projet ≤ 319 $ ; dépensé avant ≈ 312,8 $,
> `mesures/debug-mps-18-11.md`). **Rien d'officiel** : développement seulement, rejeu sans robots, le protocole gelé n'est
> pas touché. Rien n'est loué sans cette page relue et la répétition à sec verte
> (`X30_A_SEC_DEBUG=1 /bin/bash pod/x30-26b-a-sec.sh`) sur le commit lancé.

## 1. La question
debug-mps a nommé l'opération fautive sous MPS : `_custom_ops.scaled_fp8_quant`, la quantification FP8 dynamique des
activations à l'entrée des experts (chemin `fused_moe/experts/triton_moe`, `mesures/debug-mps-18-11.md`). Sol
(`banc/contournement-mps-sol-18-11.md`) : **Marlin FP8** (W8A16 : poids FP8, activations 16 bits) supprime ce chemin.
Deux questions : (a) MPS tient-il 15 min à 465/min avec Marlin ? (b) combien Marlin coûte ou rapporte en débit, avec et
sans MPS, contre le témoin Triton sans MPS de l'atelier (465/min confirmé, 482 saturé) ?

## 2. Ce qu'on achète
Exactement la location de debug-mps (`louer_vast.py --seance debug-mps` : 5 $, ≤ 2,0 $/h, offre tenue 3 h, 160 Go, la
fin de la machine armée par onstart, garde du Mac, fin par la machine, copie bornée, destruction sur preuve liée sinon
arrêt ; ni robots ni quantification), l'atelier tel quel, et la grille `pod/atelier/grilles/mps-marlin.yaml` jouée par le
pilote automatique (2 min sans commande) :

| # | Configuration | Mode | Quand |
|---|---|---|---|
| 1 | `mps-marlin` : 2 × FP8, MPS, MTP 3, `--moe-backend marlin` | endurance 15 min à 465/min | toujours |
| 2 | `mps-fp8bloc` : `--quantization-config '{"moe":"fp8_per_block"}' --moe-backend triton` | endurance | si 1 **plante** |
| 3 | `mps-marlin-moteur` : la même que 1 (même service, pas de redémarrage) | moteur depuis 465 (535, 615… puis bissection), 4 essais | si 1 **tient** |
| 4 | `t-marlin-moteur` : sans MPS, `--moe-backend marlin` | moteur depuis 465, 3 essais | toujours (après) |

Contrôles écrits : `VLLM_MARLIN_INPUT_DTYPE` retirée de l'environnement de chaque instance (`servir.sh`, `env -u`) ; le
moteur MoE de chaque instance lu dans son `vllm.log` (« Using MARLIN Fp8 MoE backend ») et journalisé (`seance.log`,
`essai.json` champ `moe`). La clé POIDS fp8 de l'atelier pose `--quantization fp8`, que vLLM 0.32 résout en
`fp8_per_tensor` pour notre point de contrôle non quantifié (`weight_utils.py` l. 351-357), les champs de
`--quantization-config` l'emportant (`config/quantization.py` l. 275-283) : c'est la commande de Sol. `--quantization`
reste interdit dans `ARGS_EN_PLUS`. Défaut trouvé par la répétition et corrigé : le fichier `.env` d'une configuration
perdait la dernière apostrophe de `'{"moe":"fp8_per_block"}'` (le service ne démarrait pas : « No closing quotation ») ;
les valeurs sont maintenant écrites en chaîne JSON, et un test fait l'aller-retour de chaque configuration des grilles.

Si 1 ne plante pas mais **ne tient pas les critères** (Marlin plus lent à 465/min) : ni 2 ni 3 ne partent (les
conditions disent « plante » et « tient ») ; le pilote ajoute alors `mps-marlin-moteur` sans condition (une grille d'une
ligne, `LISEZMOI` § 6), ou laisse 4 mesurer Marlin sans MPS.

## 3. Ce que ça coûte (mesuré à debug-mps, 18/11)
Location à 1,74 $/h ; atelier ouvert 21 min après la location ; un service à deux instances prêt en 6 à 8 min.

| Poste | Montant |
|---|---|
| Réserve : disque arrêté 48 h (160 Go) + trafic au pire | ≈ 1,47 $ |
| Robots | 0 $ |
| Location jusqu'à l'échéance absolue | ≤ 3,5 $ (≈ 120 min à 1,74 $/h) ; arrêt dur à 4 $ |
| **Tout compris** | **≤ 5 $** ; attendu ≈ 2,7 à 3,5 $ (debug-mps : 2,70 $) ⇒ projet ≤ 317,8 $ |

Le temps (fin de l'atelier ≈ 105 min après la location) : ouverture ≈ 21 min ; 1 ≈ 8 + 22 = 30 min ; 3 ≈ 4 × 6 = 24 min
(service gardé) ; 4 ≈ 8 + 3 × 6 = 26 min : **1, 3 et 4 tiennent juste** ; si 1 plante : 1 (≈ 15 min) + 2 (≈ 30 min) +
4. Pas d'A/B/A/B (`X30_ABAB_MAX=0` au lancement) : le premier fini devient la référence initiale, les autres débits
restent « provisoires » ; la comparaison au témoin Triton de l'atelier est indicative (autre machine, autre jour).

## 4. Lancer
```
python3 pod/louer_vast.py --seance debug-mps --nom mps-marlin-$(date +%Y%m%d-%H%M)
VARS_EN_PLUS="AUTO_GRILLE=pod/atelier/grilles/mps-marlin.yaml X30_ABAB_MAX=0" \
  bash pod/x30-26b-mac.sh --debug-mps --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier imprimé par la location> &
```
(`VARS_EN_PLUS` passe après les réglages de `--debug-mps` et l'emporte : la grille mps-marlin remplace debug-mps.)

## 5. Ce qu'on décide après
- 1 tient 15 min : MPS + Marlin **renforcé** (pas prouvé) ; 3 dit son plafond sous MPS, 4 le coût de Marlin sans MPS.
  Si 3 dépasse nettement 465 et 4 : la piste ×30 passe par MPS + Marlin (puis le 4 bits Marlin W4A16, même famille de
  noyaux) ; sinon on reste sans MPS.
- 1 plante : Marlin ne suffit pas ; 2 dit si le FP8 par blocs suffit ; sinon MPS reste écarté (vLLM plus récent à voir).
