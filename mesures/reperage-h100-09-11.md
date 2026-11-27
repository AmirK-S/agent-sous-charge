# Repérage de la référence de Gemma 4 31B sur H100, 09/11/2026

> Séance `reperage-h100-20261109-0759`, instance Vast 59851383 (Japon, H100 SXM, 2,367 $/h), de 08:07 à environ 11:07 (supprimée par sa minuterie à la durée maximale de 3 h). Coût : environ 5 $ de Vast et environ 0,7 $ de robots.
> **Données** : le journal de l'escalier a été copié sur le Mac jusqu'à 09:08 (`seance/escalier/journal.jsonl`, 6,6 Mo), avec les fenêtres **complètes** des paliers 33 et 41 (trouvé par E3 ; l'orchestrateur l'avait d'abord cru perdu, sur un inventaire tronqué). Ensuite, le Mac a perdu le réseau, et le palier 49 est perdu avec la machine. Les chiffres de la section 2 sont recomptés par l'orchestrateur sur ce journal, à la définition du protocole (§6 : tours des clients arrivés pendant la fenêtre) ; les colonnes de vLLM et de la carte viennent de son analyse en direct.

## 1. Le balayage (`vllm bench serve`, 320 requêtes, 32 à la fois, profil réel : préfixe commun de 5 750 tokens, 550 neufs, 57 générés)

| Réglage (tokens par lot, séquences) | Débit | Premier token p99 | Temps par token médian |
|---|---|---|---|
| 2 048 et 16, 32, 64 | **le service ne démarre pas** : vLLM exige au moins 2 496 tokens par lot tant que les images et la vidéo sont permises (`max_tokens_per_mm_item`) | | |
| 4 096 et 16 | 7,71 req/s | 3,77 s | 29,2 ms |
| **4 096 et 32 (retenu)** | **9,78 req/s** | 2,47 s | 38,0 ms |
| 4 096 et 64 | 8,62 req/s | 6,61 s | 38,5 ms |
| 8 192 et 16 | 7,63 req/s | 3,97 s | 22,7 ms |
| 8 192 et 32 | 9,68 req/s | 2,73 s | 37,0 ms |
| 8 192 et 64 | 9,67 req/s | 2,75 s | 38,5 ms |

Aucun réglage ne tient le premier token p99 sous 2 s dans ce banc (32 requêtes à la fois) : la règle a pris le meilleur débit. Contre la prédiction d'E3 : le nombre de séquences **compte** (de 7,7 à 9,8 req/s), le nombre de tokens par lot très peu (comme prévu).

## 2. L'escalier (robots IA, développement, réglage 4 096 et 32)

| Débit | Tours | Tour p95 | Tour p50 | Appel au modèle p50 / p95 | Requêtes en cours / en attente (moyennes) | Cache KV moyen / maximum | Cache de préfixe touché | Tokens d'entrée par s / générés par s | Calcul de la carte / puissance |
|---|---|---|---|---|---|---|---|---|---|
| **33 clients/min** (fenêtre complète, 299 clients) | 1 037 | **12,1 s** | 4,6 s | 2,1 s / 4,8 s | 8,5 / 0,02 | 25 % / 77 % | 77,6 % | 23 900 / 197 | 98 % / 575 W |
| **41 clients/min** (fenêtre complète, 405 clients) | 1 096 | **30,0 s** | 9,4 s | 5,9 s / 12,6 s | 24,5 / 3,8 | 69 % / 94 % | 62,4 % | 24 500 / 170 | 99 % / 660 W |

**Pannes et qualité sous charge** (corrigé le 09/11 après le relevé de l'agent du scénario : la première version comptait les tours, pas les conversations) : à 33/min, sur 299 clients de la fenêtre, **7 ont raccroché** (2,3 %, au-dessus du plafond de 1 % du §7.3), 4 actions graves, 266 dossiers bien traités (89 %) ; à 41/min, sur 405 clients, **163 ont raccroché**, 52 n'avaient pas fini à la coupure du journal, 5 actions graves, 180 bien traités (44 %). 4 appels au modèle par tour au p95, retards d'envoi nuls, aucune préemption.

## 3. Ce que ça dit
- **La référence de Gemma est sous 33 clients par minute** (moins de 1 980 clients/h) : le tour p95 y vaut déjà 12,1 s. La prédiction d'E3 (2 461 clients/h, de 2 277 à 3 024) était trop haute d'au moins 25 %.
- **La carte est saturée par le préremplissage** (calcul à 98-99 %, 24 000 tokens d'entrée par seconde pour moins de 200 générés), pas par le décodage. Le cache de préfixe baisse quand le débit monte (78 puis 62 %) : les conversations ouvertes pendant la réflexion des clients ne tiennent plus en mémoire, et leur contexte est recalculé.
- Premier poste à attaquer : le recalcul du contexte (cache gardé sur l'hôte, préfixe partagé plus long).

## 4. Le recalage d'E3 (v6)
Le cache ne survit presque jamais entre deux tours : vLLM réécrit ses blocs libres du plus ancien au plus récent, et à 33/min ses 31,8 Go libres partent en 5,5 s, contre 31,6 s d'écart médian entre deux tours d'un client. Référence recalée : **1 789 clients/h** (de 1 588 à 2 032), à vérifier à 24 et 28 clients/min. Marches prédites : cache sur l'hôte ×2,03, préfixe plus long (gabarit) ×1,91, les deux ×2,79 (`banc/kernel-plan.md`, section 2.6).

## 5. À refaire
Les paliers 24 et 28/min pour encadrer la référence, et le palier 49 si la saturation doit être montrée, avec un journal copié en continu.
