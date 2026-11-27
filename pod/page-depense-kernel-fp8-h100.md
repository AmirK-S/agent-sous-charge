# Page de dépense : la voie du kernel « FP8 réparé » (Gemma 4 31B, H100)

> Écrite le 10/11/2026 par E3 (v18), à sec. Enveloppe : les 60 $ réservés aux kernels (`CLAUDE.md`), **rien encore dépensé sur elle**. À relire et à signer par l'orchestrateur avant de louer. Script : `pod/kernel-fp8-h100.sh` ; lanceur du Mac et répétition à sec : à écrire par E2.

## 1. Ce qu'on achète (`banc/kernel-plan.md` §2.16)

| Étape | Quoi | Durée |
|---|---|---|
| K0 | copie des noyaux CuTe de FA4 installés, corrigée (`kernel/fa4_fp8_pages/patcher.py`) | 5 min, plus 15 min d'installation |
| K1 | banc de l'attention (FA4 BF16, Triton FP8, FA4 FP8, FA3 FP8) et banc de vitesse du service, BF16 contre Triton FP8 ; **décision n°1** | 45 min |
| K2 | si la voie est « noyau » : les sorties du noyau corrigé (pages de 32) contre l'original (pages de 64), au bit près, invariance au lot, vitesse ; **décision n°2** | 30 min |
| K3 | service FP8 réparé : granularité de 32 au journal ; rejeu forcé des 200 conversations contre le FP8 d'origine ; **décision n°3** | 60 min |
| K4 | configuration finale, puis finale + FP8 réparé : 3 à 4 paliers chacune (protocole v7, § 6) et 4 passages au calme ; **décision n°4** | 2 h 50 |

## 2. Les prédictions, écrites avant (E3 v18)

- **FP8 réparé sur la configuration finale : ×1,08**, de ×1,04 (si la granularité reste à 64) à ×1,11 (si le préremplissage FA3 des têtes de 256 ne coûte rien).
- **Seuil écrit d'avance** : le FP8 n'entre dans le chiffre que si le gain mesuré dépasse **5 %** et si la perte cumulée au calme reste sous 3 points. Sinon il reste écarté (−13 % aujourd'hui).
- **Point d'arrêt n°1** : si Triton FP8 suit FA4 BF16 à 10 % près au décodage du MTP et au préremplissage, on prend la voie Triton, sans kernel.

## 3. Le coût, plafonné

- **Carte** : Vast, H100 SXM conforme au protocole v7 (≥ 500 Gio de mémoire de conteneur), plafond de 2,80 $/h. Environ 5 h 25 ; **minuterie à 6 h**. Environ 12,50 $ prévus, 16,80 $ au plus.
- **Robots** : environ 17 000 conversations à K4, plus 360 au calme : environ 6,50 $.
- **Plafond de la séance : 23 $**, pris sur l'enveloppe kernel (reste ensuite au moins 37 $).
- **Arrêt** : un échec à K2 ou K3 arrête la séance. On ne débogue pas sur une carte louée ; on corrige sur le Mac.

## 4. Conditions avant de louer

- [ ] Tests à sec verts (`python3 -m unittest outils/test_kernel_fp8.py outils/test_rejeu_force.py`).
- [ ] Le correctif s'applique aux noyaux de l'image : même commit de flash-attention (`9cd61de`). Le contrôle se fait au K0 ; s'il échoue, rien d'autre ne tourne.
- [ ] Répétition à sec du script par E2 (faux `vllm`, banc en « a-sec »).
- [ ] La configuration finale et sa limite mesurée au repérage d'avant gel, écrites dans `reglages.env` (`SPEC_FINALE`, `VARIANTE_FINALE`, `LIMITE_FINALE_H`).
- [ ] Capacité des robots à 1,3 × le plus haut palier de K4 (environ 255/min).
- [ ] L'enregistrement des 200 conversations (09/11) envoyé avec la séance (`rejeu/conversations.jsonl`).
