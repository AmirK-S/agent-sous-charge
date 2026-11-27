# Campagne officielle v8 du 16/11/2026 (deux H100 SXM, Japon, 1/8 d'hôte)

> Écrit par l'orchestrateur le 16/11 au soir, à partir des journaux bruts de
> `~/.cache/agent-sous-charge/seances/campagne-h100-20261116-1350-*` (archive légère dans `archives/seances/`,
> archive complète vérifiée dans `~/agent-sous-charge-archives/`). Protocole v8 gelé (commit 841fc3b, sha256
> `d5f681f9…`). Graine officielle d'empreinte `13407253…` (commit 33ecbac), révélée après la séance dans
> `banc/graine-officielle.json`. Page de dépense : `pod/page-depense-campagne-h100.md`. Résultat brut :
> `campagne-h100-20261116-1350-resultat.json`.

## 1. Le chiffre

**Gemma 4 31B sur une H100 : 10 495 clients/h servis dans les critères du banc, soit ×7,6 sur la référence (1 382/h).**
C'est le plus bas des deux machines, comme le veut le § 7 ; le gain est le plus bas des gains par machine.

| Machine | Finale (clients/h) | Référence (clients/h) | ×N/N₀ | Qualité finale | Qualité référence |
|---|---|---|---|---|---|
| B2 (154060) | **10 495** | **1 382** | **×7,60** | 327/360 | 333/360 |
| A4 (154041) | 10 775 | 1 385 | ×7,78 | 331/360 | 332/360 |
| Écart entre machines | 2,7 % | 0,2 % | | | |

- Finale : franchissement du premier token p99 à 2 s, interpolé entre le palier validé de 174/min (10 440/h) et le
  palier rejeté de 185/min (11 100/h). Le dernier palier validé directement est 10 440/h ; l'interpolation ne prouve pas
  les autres conditions entre les deux paliers (Codex) : l'écart est de 0,5 %.
- Référence : franchissement du tour p95 à 10 s entre 22/min (validé) et 25/min (rejeté de peu : 11,1 et 11,4 s).
- Qualité : la finale perd 6 points sur B2 et 1 sur A4 (−1,67 et −0,28 point) ; la règle des 3 points passe sur les
  deux machines. Ce n'est pas une preuve statistique d'une perte inférieure à 3 points : l'intervalle apparié naïf vaut
  environ [−4,2 ; +0,9] points sur B2 (Codex, `banc/revue-codex-16-11.md`).

## 2. Les paliers

**Finale** (grille v8, départ au centre, descente jusqu'au premier validé)

| Débit | B2 : verdict, tour p95 | A4 : verdict, tour p95 | Ce qui rate |
|---|---|---|---|
| 205/min | rejeté, ∞ (1 311 raccrochés) | rejeté, ∞ | tour, 1er token, pannes, file |
| 195/min | rejeté, ∞ (923 raccrochés) | rejeté, ∞ | tour, 1er token, pannes, file |
| 185/min | rejeté, 26,7 s | rejeté, **9,57 s** | B2 : tout ; A4 : 1er token et stabilité seulement |
| 174/min | **validé, 6,28 s** | **validé, 5,97 s** | — |

**Référence** (22, 25, 28/min ; départ à 28)

| Débit | B2 | A4 |
|---|---|---|
| 28/min | rejeté, 18,4 s | rejeté, 16,0 s |
| 25/min | rejeté, 11,1 s | rejeté, 11,4 s |
| 22/min | **validé, 9,44 s** | **validé, 9,24 s** |

Moteur de la finale : MTP à 81 % d'acceptation, 3,43 tokens par pas ; cache de préfixe touché à 96-97 % ; à 174/min,
19-20 requêtes servies en moyenne, file de 2,6 à 3,5, cache de la carte à 35-37 %. Au-delà du genou, la file monte à
110-120 requêtes : c'est le **préremplissage** qui limite (5 000 à 5 900 tokens neufs/s).

## 3. Les machines : six locations pour une paire saine

Toutes les tentatives sont publiées (§ 6). Aucune mesure n'a été jetée : aucune machine abandonnée n'avait joué un
palier pour une raison autre que celles du tableau.

| Nom | Machine | Instance | De → à | Sort | Cause |
|---|---|---|---|---|---|
| A | 155838 | 60925875 | 13 h 51 → 15 h 25 | abandonnée | téléchargement Xet bloqué (fichier de 38,3 Go immobile depuis 14 h 15) |
| B | 154066 | 60925967 | 14 h 00 → 15 h 00 | détruite sans lancement | délai d'attente du verdict de capacité (60 min) expiré pendant le téléchargement de A |
| B2 | 154060 | 60932859 | 15 h 03 → 19 h 27 | **mesure** | — |
| A2 | 154066 | 60935436 | 15 h 29 → 16 h 21 | détruite par sa séance | même blocage Xet ; reprise en HTTP réussie (17 min), mais séance relancée 10 s avant que l'étape soit marquée faite (mon erreur) |
| A3 | 154066 | 60941953 | 16 h 35 → 17 h 56 | abandonnée | carte en ralentissement thermique (*SW thermal slowdown* actif, 84 à 91 °C, 28 jours cumulés au compteur) : référence à 28/min effondrée, « carte saine » NON |
| A4 | 154041 | 60949983 | 17 h 52 → 22 h 22 | **mesure** | carte contrôlée avant lancement : 29 °C, 2,5 s de ralentissement thermique cumulé |

Les deux machines de mesure ont joué le même commit pour le code et le protocole (33ecbac ; A4 a reçu 047d545,
qui n'en diffère que par `HISTORIQUE.md`, vérifié par la chaîne), la même graine et les mêmes robots. B2 a été lancée
avant le verdict de capacité (journal : `CAPACITE_JUGEE=machine_a:verdict_lu_apres_lancement_de_b2`) ; le verdict a
été rendu deux fois ensuite, sur A3 et sur A4.

**Leçons, à porter dans les outils :**
1. le téléchargement par défaut de Hugging Face (Xet) peut se bloquer sans erreur : HTTP simple (`HF_HUB_DISABLE_XET=1`)
   et une garde qui relance après quelques minutes sans croissance ;
2. la carte se contrôle avant tout lancement (température au repos, compteur de ralentissement thermique) ;
3. le délai d'attente du verdict de capacité doit couvrir le téléchargement, ou B part sans l'attendre ;
4. on marque l'étape faite avant de relancer un processus suspendu.

## 4. La capacité des robots
Suffisante, mesurée sur A3 puis A4 : 30 appels/s tenus (latence 1,67 s, p99 4,3 s) pour 25,1 nécessaires (1,3 × 269/min).
Analyse a posteriori (`banc/analyses-16-11/`) : 4,66 appels de robot par conversation, donc l'instrument tient environ
23 200 clients/h à 30 appels/s.

## 5. Prédictions contre résultats

| Prédiction (page de dépense) | Résultat | Lecture |
|---|---|---|
| Finale 195 à 215/min par machine (205 le plus probable) | **174,9 et 179,6/min** | **raté** : 10 à 15 % sous la fourchette |
| Référence 25 à 30/min | 23,0 et 23,1/min | raté de peu |
| Rapport ×6,8 à ×8,0 (×7,4) | **×7,60 et ×7,78** | **juste** : les deux configurations baissent ensemble |
| Qualité de la finale 88 à 93 % | 90,8 % et 91,9 % | juste |
| Écart de qualité contre la référence dans ± 3 points | −1,67 et −0,28 point | juste |
| Écart entre machines < 10 % | 2,7 % (finale), 0,2 % (référence) | juste |

Pourquoi les débits absolus sont plus bas que le repérage :
- les appels demandent plus de calcul sur les tâches de test : 241 tokens neufs par appel en moyenne contre 216 (+12 %) ;
- le repérage limite512 (197/min) jouait le robot scripté, sur des paliers plus courts, et dérivait déjà (« régime
  non stable ») : sur un palier officiel de 25 min, la file continue de monter ;
- ce n'est pas une panne : les arguments du moteur sont vérifiés dans `vllm.log`, et les robots tiennent la charge.

## 6. Coût
- **Cartes (Vast) : 25,28 $** (crédit de 38,69 à 13,41 $), dont environ 5,8 $ pour les quatre machines abandonnées
  (A, B, A2, A3).
- **Robots (OpenRouter) : environ 22,4 $** (clé de la campagne : 39,54 → 66,40 $, dont environ 4,5 $ pour les
  séries de qualité par API du soir, comptées à part).
- **Campagne : environ 47,7 $**, sous son plafond de 60 $. **Projet : environ 195 $** sur 215 $.

## 7. Ce qui vient ensuite
La pile du 31B plafonne vers 12 000 à 16 000/h selon trois revues indépendantes (Codex, Fable, Sol). Le saut vient d'un
modèle plus léger qui applique bien le règlement : le Gemma 4 26B-A4B (au moins 22 200/h en rejeu), avec l'agent
« maxi » (27 % d'appels en moins) et une distillation du 31B (`pod/page-depense-distillation-26b.md`), puis une mesure
officielle sous un protocole v9 gelé, sur les tâches de test jouées une seule fois.
