# Relecture de la location 2 (SFT de LFM2 sur le corpus v2) par un contradicteur Opus, 22/11/2026

Codex sans quota avant 17 h 48 : relecture par un sous-agent Opus indépendant, en lecture seule, sans le raisonnement de la
session qui prépare. Objet : le diff `43fe845..HEAD` et `pod/page-depense-sft-lfm2-v2.md`.

## Première passe (sur `a54cc7d`) : « louable », aucun bloquant
Remarques, et ce qui en a été fait :
1. Page § 4 : le chemin le plus lent (10 + 5 + 30 + 25 = 70 min avant le SFT) ne laissait que 88 min de borne à 245 min de
   location, sous les 108,7 projetées : le plan aurait été réduit à ≈ 2,4 époques. **Corrigé** : `--plafond-seance 11.3`,
   `--budget-min-min 270`, `--credit-min 9.8` ; à 272 min, la borne vaut 115 min au chemin le plus lent, 150 au chemin attendu.
2. L'époque 2 jouée avant l'époque 3, qui porte la porte : risque de refus faute de temps. **Corrigé** : fusions et qualités
   la dernière époque d'abord (`EPOQUES_DESC`).
3. Plan réduit pile à la fin d'une époque : le même modèle mesuré deux fois. **Corrigé** : `charge.sft_lfm2.adaptateur_pour_epoque`,
   testé (plan entier, réduit à 2,4, réduit pile à 2, sous 2).
4. Tests : la répétition à sec ne posait pas `SFT_QUALITE_RESERVE_MIN=20`. **Corrigé** (répétition 24/24 avec les réglages exacts).
   Restent des tests par chaînes de caractères pour les défauts des scripts, dits comme tels.
5. Reprise : `reglages.env` ne gardait que `SFT_SANS_26B`. **Corrigé** : `SFT_CORPUS`, `SFT_EPOQUES`, `SFT_QUALITE_EPOQUES`,
   `SFT_QUALITE_BRUT` ajoutés à `REGLAGES_NOMS`.
6. Page § 9 vide. **Rempli** en fin de préparation.

Vérifié par lui : transmission du Mac à la machine (époques en virgules, `export $ENV_DISTANT`), défauts de la location 1
(commande d'entraînement identique, 65 min gardées, 24 Gio, mêmes noms), adaptateurs par époque, clés de qualité distinctes,
ouverture sans le 26B (le convertisseur et le recoupement ne lisent que `tokenizer.json` et `tokenizer_config.json`), chiffres de
la page retrouvés dans les journaux de la location 1.

## Seconde passe (sur `5ce9ffb` et la page) : « louable », aucun bloquant
Vérifié : la reprise des autres séances (réglages vides relus vides, chaque lecteur prend son défaut ; simulé sous bash 3.2) ;
l'ordre 3 puis 2 ; `q-lfm2-sft-e2` distinct de `q-lfm2-sft` ; aucun cas faux dans le choix de l'adaptateur ; les chiffres de la
page cohérents avec `pod/louer_vast.py` et le code. Retouche de forme : la ligne des fusions du § 1 (corrigée).

## Troisième passe (sur `32c8d9a`, refonte en dossier unique) : « louable », aucun bloquant
Pourquoi la refonte : la suite complète échouait sur `test_campagne_v10.Scripts.test_rien_ne_change_dans_la_v9_ni_le_routeur`
(`charge/x30.py` ne doit pas différer de master). `charge/x30.py` rendu à master : plus de candidats par époque ; tout se
fusionne dans `$W/lfm2-8b-a1b-sft`, l'époque 2 refusionnée pour sa qualité, la 3 remise avant la phase 5.
Vérifié par lui : (a) la clé de qualité suit les poids servis (`cle_qualite` calcule `identite_complete` sur le dossier après la
refusion ; fichiers réécrits à date neuve, liens durs de contenu identique) : aucune mesure sautée à tort ; (b) reprise au
milieu (époque déjà mesurée sautée, époque servie retrouvée par `fusion-courante`, sinon refusion depuis
`adaptateur-e<n>.txt`) ; (c) refusion en échec : dossier effacé, « aucune » époque servie, la phase 5 refusionne ou se saute
(jamais un dossier absent servi) ; (d) le chemin d'une seule époque garde les mêmes effets que la location 1 (deux petits
fichiers en plus : `fusion-courante`, `adaptateur-e1.txt`). Remarque sans enjeu : un contrôle de disque raté avant
l'effacement dit « aucune » alors que l'époque 3 est encore là (une refusion de 10 s pour rien).

Non vérifié par lui : tests torch, répétition à sec, suite complète (lancés par la session qui prépare, page § 9).
