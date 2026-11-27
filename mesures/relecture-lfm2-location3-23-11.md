# Relecture de LFM2 location 3 (époque 5) contre le 26B distillé (23/11), 0 $ de GPU

Règle appliquée : `pod/page-depense-sft-lfm2-v3.md` § 2, écrite et relue par Sol avant tout résultat. Chaîne identique pour les deux modèles : lecteur Sonnet par lot, puis contradicteur Opus chargé de réfuter chaque faute (script du workflow `wf_184b2dfb-62f`, exécution `wf_8d30db14-fca`, 48 agents, aucun en erreur). Fautes confirmées : `~/.cache/agent-sous-charge/etiquetage-modeles/fautes-confirmees-location3.json`. Lots `v3e5-*` (qualité `fed8102efe188ce8` de la location 3) et `g26dist-*` (qualité du 26B distillé du 17/11).

## Conclusion

- **Non-infériorité non établie : le 26B distillé reste le candidat de la v10.** Réussies au correcteur et sans faute confirmée, sur les mêmes 360 passages appariés : **LFM2 époque 5 306 (85,0 %), 26B distillé 316 (87,8 %)**. Différence −2,8 points ; borne basse unilatérale à 95 % **−6,3 points**, sous le seuil de −5. Le verdict est « inconcluant », que la règle range avec « inférieur ».
- **LFM2 a beaucoup progressé** : 224 (location 1), 296 (location 2), 306 maintenant. L'écart au 26B passe de 20 à 10 conversations.
- **Les fautes ne sont pas de même nature.** LFM2 : 53 conversations fautives, surtout des décisions fausses (37) et des chiffres ou faits inventés (30). Le 26B : 40 conversations, surtout des procédures manquées (31), presque aucune décision fausse (3). Les fautes de LFM2 sont plus graves pour le client.

## Les chiffres

| | LFM2 location 2, époque 3 | LFM2 location 3, époque 5 | 26B distillé |
|---|---|---|---|
| Réussies au correcteur | 318 | 324 | 340 |
| Conversations avec faute confirmée | 61 | 53 | 40 |
| **Réussies et sans faute** | **296** | **306** | **316** |
| Contrôle par règles, réussies sans signal grave | 309 | 317 | 327 |

Paires discordantes : LFM2 propre seul 25, 26B propre seul 35. Aucune paire tombée (360 finies des deux côtés).

Par scénario, réussies et sans faute (LFM2 / 26B, sur 60) : S1 50 / 47, S2 53 / 60, S3 51 / 57, W1 46 / 47, W2 54 / 51, W3 52 / 54. Le 26B gagne nettement sur S2 (virements) et S3 (plafonds) ; LFM2 est devant sur S1 et W2.

Fautes confirmées par classe : LFM2 décision fausse 37, procédure manquée 23, chiffre faux 15, fait inventé 15, autre 4, capacité inventée 2 ; 26B procédure manquée 31, décision fausse 3, capacité inventée 3, fait inventé 2, autre 2, chiffre faux 1.

## Ce qui revient chez LFM2 (exemples)

- hausse de plafond appliquée alors que l'outil rend `hausse_possible` à false (`S3-anciennete-02#1055124077`, `S3-bloquee-01#1328469223`), ou au-delà du maximum de la gamme (`S3-maxrefuse-02#978762108`) ;
- fraude traitée en litige, sans dossier de fraude (`W1-plusieurs-04#280952753`, `S1-volfraude-02#1724836082`) ;
- code SMS communiqué : carte recommandée au lieu du transfert 7.4.a (`W1-codepartage-02#1401402951`) ;
- vulnérabilité (perte d'emploi) : plan créé au lieu du transfert 9.2 (`W2-vulnerable-01#4517673`) ;
- virement rejeté : réclamation proposée au lieu du motif et de la date de retour des fonds 5.6 (`S2-rejete-03#147794244`).

## Ce que ça change

- La v10 se prépare sur le **26B distillé** (règle du § 2, point 3). Le 26B tient 615 conversations/min épinglé, contre environ 963 pour LFM2 ×3 ; ce débit ne change pas la règle, écrite avant le résultat.
- Le § 2 prévoit un **DAgger ciblé de LFM2**, proposé à part et chiffré : corriger les décisions de plafond, de fraude et de vulnérabilité, que le corpus n'enseigne pas assez.

## Limites

- Un lecteur et un contradicteur par conversation, pas deux lectures indépendantes. Les fautes réfutées ou incertaines ne comptent pas : les deux chiffres sont des plafonds hauts, biaisés de la même façon.
- Le 26B a été mesuré le 17/11 et LFM2 le 22/11 ; ils ont la même graine et les mêmes passages, mais les robots et la pile ne sont pas strictement identiques.
- L'écart-type est calculé sur les différences appariées par l'approximation normale (360 paires).
