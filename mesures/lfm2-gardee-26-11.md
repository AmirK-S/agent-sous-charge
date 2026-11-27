# LFM2 gardé (époque 5 et les deux contrôles de l'agent) contre le 26B distillé (26/11) : inconcluant, le 26B reste

Séance `lfm2-gardee-20261126-2226` : instance 62755826, machine 158166 (Washington, prix fixe 1,809 $/h), louée à 22 h 26,
détruite d'elle-même à 22 h 52 après la preuve de copie (vérifié : aucune instance au compte). **0,70 $ facturés par Vast**
(carte 0,644, disque 0,009, trafic 0,047 : `pod/depense_reelle_vast.py`), **0,31 $ de robots**, soit ≈ 1,01 $. Page
`pod/page-depense-lfm2-gardee.md` § 11, règle `banc/regle-lecture-lfm2-gardee-23-11.md`, écrite et relue par Sol avant tout
résultat. Verdict `mesures/lfm2-gardee-26-11.json` (`charge.lfm2_gardee juger`, code 1). Relecture : workflow
`outils/relecture_lfm2_gardee_workflow.js`, exécution `wf_8e2a7df7-93f` (24 agents, aucun en erreur : lecteur Sonnet, contradicteur
Opus), fautes `~/.cache/agent-sous-charge/etiquetage-modeles/fautes-confirmees-lfm2-gardee.json`. Archive
`~/.cache/agent-sous-charge/seances/lfm2-gardee-20261126-2226.finale/`.

## Conclusion

- **Inconcluant, rangé avec « inférieur » par la règle : le 26B distillé reste le candidat.** Réussies au correcteur et sans
  faute confirmée, sur les mêmes 360 passages appariés : **LFM2 gardé 298, 26B distillé 316**. Différence −5,0 points ; borne
  basse unilatérale à 95 % **−8,75**, sous la marge de −5 ; borne haute −1,25. Il fallait 311 propres.
- **Les contrôles ne rendent pas LFM2 meilleur.** Sans contrôle (location 3, autre jour) : 306 propres ; avec : 298. L'écart,
  −2,2 points (borne basse −5,45, haute +1,01), est dans le bruit de deux calmes du même modèle (≈ 11 conversations).
- **Pourquoi** : le contrôle des actions a arrêté 21 écritures dans 18 conversations, et **les 21 ont fini en phrase sûre** :
  aucune correction n'a réussi. Il empêche la mauvaise action, mais la tâche échoue quand même (7 réussies sur les 18
  touchées). Le contrôle avant envoi s'est déclenché 4 fois (phrase sûre les 4 fois). Aucune erreur interne.
- **Les fautes restent des décisions** : 60 conversations fautives (53 le 22/11) ; 20 des 53 fautives du 22/11 deviennent
  propres, d'autres apparaissent. Fautes confirmées : décision fausse 37, procédure manquée 27, fait inventé 22, chiffre faux 6,
  capacité inventée 4, autre 4. Ce que LFM2 ne sait pas décider, un contrôle après coup ne le lui apprend pas.

## Les chiffres

| | LFM2 sans contrôle (22/11) | LFM2 gardé (26/11) | Envoi seul (26/11, descriptif) | 26B distillé (17/11) |
|---|---|---|---|---|
| Réussies au correcteur | 324 | 319 | 320 | 340 |
| Conversations avec faute confirmée | 53 | 60 | 58 | 40 |
| **Réussies et sans faute** | **306** | **298** | **301** (relecture marquée incomplète, voir plus bas) | **316** |
| Contrôle par règles, réussies sans signal grave | 317 | 314 | 315 | 327 |
| Tour p95 | | 2,56 s | 2,59 s | |

Le calme envoi seul (contrôle avant envoi, sans contrôle des actions) est descriptif (règle § 5) ; sa relecture
(`wf_95fbfc69-ed2`, `mesures/lfm2-envoi-seul-26-11.json`) a 2 jugements dont la conversation ou le message diffère de la faute
soumise, donc `juger` la dit « invalide » : ses 301 propres sont indicatifs (±2). Gardé moins envoi seul : −3 conversations,
dans le bruit : **le contrôle des actions n'a pas d'effet mesurable** ; envoi seul moins LFM2 sans contrôle : −5, dans le bruit
aussi. Fautes du calme envoi seul : décision fausse 43, fait inventé 24, procédure manquée 20, chiffre faux 6, capacité
inventée 2.

Paires contre le 26B : LFM2 gardé propre seul 25, 26B propre seul 43, aucune tombée. Par scénario (correcteur, sur 60) :
gardé S1 51, S2 54, S3 58, W1 53, W2 54, W3 49 ; envoi seul S1 51, S2 58, S3 52, W1 51, W2 54, W3 54.

Contrôle des actions, règles déclenchées : hausse de plafond interdite 5, fraude vue comme litige 4, vulnérabilité puis plan 4,
bien non reçu sans date de livraison 2, fraude sans la question des codes 2, et une fois chacune : contestation avant
livraison, plafond hors limites, contestation hors règle, déblocage après blocage définitif.

## La location

- Washington, hors des filtres habituels (588 Mbit/s, fiabilité 0,96), assouplis pour cette location seule
  (`--reseau-min-mbit 550 --fiabilite-min 0.95 --machine 158166`, relu par Sol). Le réseau n'a rien coûté : l'image a été
  prête en 5 min, LFM2 brut en 4 min, la séance entière en 26 min (ouverture 10 min, chaque calme 3 min 40).
- Échauffement sain (60 °C au plus, 698 W médians).

## Limites

- Un lecteur et un contradicteur par conversation ; fautes réfutées ou incertaines non comptées (même biais pour les deux).
- La référence du 26B date du 17/11 ; mêmes passages et même graine, pile et robots pas strictement identiques.
- Approximation normale sur les différences appariées (360 paires).

## Ce que ça change (écrit avant, règle § 6)

Le 26B reste le candidat. Le DAgger ciblé de LFM2 (plafonds, fraude, vulnérabilité) se propose à part, chiffré : ce sont
toujours les décisions qui manquent, et c'est ce que le DAgger corrige.
