# Brainstorm de Fable (Claude Fable 5.2, sous-agent en lecture seule, recherche web permise), 16/11/2026 au soir

> Demandé par Amir (« demande à Fable et à Sol en parallèle… »). Brief commun : `banc/brainstorm-brief-16-11.md`.
> Texte rendu tel quel par l'orchestrateur.

Tous les gains ci-dessous sont des estimations calculées sur vos chiffres, pas des mesures ; ils ne se multiplient pas tous entre eux.

## 1. Ce que les chiffres disent avant toute idée

- **Le 31B est limité par le calcul de la carte.** Une conversation coûte 6,6 × 241 ≈ 1 590 tokens neufs à lire et 6,6 × 51 ≈ 337 à écrire. À 174/min, cela fait environ 4 600 tokens lus/s et 980 écrits/s. À environ 62 GFLOP par token, la carte tourne déjà vers 350 TFLOPS utiles.
- **Conséquence pour le 31B :** seuls trois leviers comptent : moins de tokens par conversation, moins de calcul par token, ou un modèle plus petit. Les noyaux et l'ordonnanceur donnent +10 à +30 %, pas un ×2 ; je rejoins Codex.
- **Le 26B est limité par le Python du moteur**, pas par la carte : 9 ms + 0,9 ms par séquence et par pas (`mesures/folie-h100-11-11.md`). Pour lui, il faut moins de pas, moins d'appels, un moteur plus léger.
- **L'instrument casse avant le modèle.** Les robots tiennent 30 appels/s, soit environ 418 clients/min ≈ 25 000/h. Au-delà, on mesurerait les robots.
- **Les robots deviennent le premier poste de dépense.** Un palier de 25 min à 600/min, c'est 15 000 conversations ≈ 4,50 $ de robots, contre 0,75 $ de GPU.

## 2. Les idées, classées

### A. Celles qui changent l'ordre de grandeur

| # | Idée et mécanisme | Gain plausible | Risque qualité | Coût | Faisable | Légitime ? |
|---|---|---|---|---|---|---|
| A1 | **Distiller le 31B dans le 26B.** Le 31B joue 2 000 à 3 000 conversations de développement (nouvelles graines), on garde celles que le correcteur valide, QLoRA sur le 26B, poids fusionnés. | Qualité 297 → 320–332 (estimation) ; débloque les 22 000–28 000/h en officiel. | Moyen : sur-apprentissage des gabarits de développement. | 9–12 $ (données 1,5 $, entraînement 3–4 h, qualité 1 $). | Oui si fusionné ; l'adaptateur LoRA sur ce MoE charge mal dans vLLM (fil NVIDIA). | Oui, c'est ce que ferait une banque. Test jamais vu, et le dire. |
| A2 | **Moins d'appels par conversation (6,6 → 4,5–5).** (a) À l'ouverture, le code lit la fiche client (le numéro est dans la session) et la met dans le bloc session. (b) Avec ses écritures, le modèle prépare le message au client ; le code l'envoie si l'outil réussit. | (a) −0,7 à −1 appel, (b) −1 à −1,5 : ×1,3 à ×1,45, pour la carte comme pour le moteur. | (a) faible. (b) moyen : message écrit avant le résultat. | 0 $ de code, puis 1–2 $ de qualité. | Oui, dans `agent.py` et l'orchestrateur. | Oui, architecture d'agent ; astérisque « agent modifié ». |
| A3 | **Moteur plus léger pour le 26B.** SGLang, ou vLLM avec 2 serveurs d'API par instance ; MTP 4–5 pour moins de pas. | 25 000 → 30 000–36 000 (prédiction de `banc/plan-26b.md`, jamais jouée). | Nul (mêmes réponses, à vérifier). | 5–8 $. | SGLang : compatibilité Gemma 4 + MTP à vérifier d'abord, 25 min. | Oui. |
| A4 | **Router la fraude (W1) vers le 31B**, le reste au 26B. Un 31B et un 26B tiennent sur la carte (32 + 27 Go). W1 fait 19 des 34 points perdus. | Qualité ≈ 316 avant consignes. Débit ≈ 1/(1/6 ÷ 10 500 + 5/6 ÷ 30 000) ≈ 23 000/h. | Faible. | 4–6 $. | Oui : routeur déjà écrit, un appel de tri en plus. | Oui (« la fraude va au senior »). C'est le repli si A1 échoue. |

Le repli actuel (le 31B vérifie les écritures) me paraît moins bon que A4. Le 31B ne partage aucun cache avec le 26B : il relit 700 à 1 500 tokens par vérification, soit 60 à 80 % du travail d'un agent 31B complet. Et il ne rattrape pas les lectures sautées.

### B. Gains moyens (10 à 30 %)

| # | Idée | Gain | Risque | Coût | Légitime ? |
|---|---|---|---|---|---|
| B1 | **Renvoyer les tokens exacts déjà générés.** L'analyse de file donne environ 47 tokens vraiment neufs en médiane, contre 119–131 non cachés. Hypothèse à vérifier : le gabarit réécrit l'appel d'outil autrement que le modèle ne l'a écrit, ce qui casse le cache. | Jusqu'à −50 à −80 tokens sur 241 : +15 à +25 % sur le 31B, moins sur le 26B. | Nul. | 0 $ d'analyse, 1 $ de vérification. | Oui. |
| B2 | **Règlement par scénario.** Un premier appel trie, puis un préfixe de 2 500 tokens (règles et outils du cas) au lieu de 5 578. Six préfixes partagés au lieu d'un. | Débit +5 à +10 % (Gemma lit surtout par fenêtre glissante). Le vrai gain est en qualité pour le 26B : moins de règles hors sujet. | Moyen : erreur de tri. | 2 $. | Oui. |
| B3 | **Sorties plus courtes.** Consigne « deux phrases au plus », noms d'arguments courts. | −20 à −30 % de tokens écrits, donc de pas : +10 à +15 % sur le 26B. | Faible à moyen (informations dues oubliées). | 1 $. | Oui. |
| B4 | **Garde-fous dans les outils d'écriture.** L'outil refuse si la lecture obligatoire manque et dit laquelle. | Rattrape les « lectures sautées » et une part des interdits. | Aucun. | 1 $. | Astérisque fort : seulement si la référence a les mêmes outils. Sinon c'est déplacer l'examen. |
| B5 | **Réflexion seulement avant une écriture**, après avoir réparé le raisonnement perdu entre appels (`charge/modele.py:126`). | Qualité +2 à +5 points (incertain) ; coût +100 à +200 tokens par écriture, soit −15 à −30 % de débit sur le 26B. | — | 2 $. | Oui. |
| B6 | Noyaux FP8 adaptés, spéculation hybride, ordonnanceur (liste Codex). | +5 à +30 % au total, sur le 31B seulement. | Faible. | 5–10 $. | Oui. Inutile si le 26B passe. |

### C. Ésotérique ou recherche (à citer, pas à lancer avec 25–45 $)

- **Trois ou quatre moteurs 26B qui partagent les mêmes poids** (tenseurs CUDA partagés entre processus). Cela lèverait le plafond Python sans payer 27 Go par copie. Gain possible ×1,5 ; c'est un correctif maison de vLLM, plusieurs jours.
- **Poids 4 bits (INT4, noyau Marlin) pour loger 4 instances.** La carte a de la marge sur le 26B, donc un noyau plus lent serait tolérable. Mais le modèle est déjà limite en qualité : à ne tenter qu'après A1.
- **Distiller plus petit (Gemma 4 E4B).** Même calcul actif que le 26B (≈ 4 B), 8 Go de poids, donc 6 à 8 instances. Mais 42 % au Tau2 de Google contre 68 % : pari de recherche. Le 12B (69 %) ne sert à rien : trois fois le calcul du 26B pour la même qualité.
- **Cuire le règlement dans les poids** et l'ôter du prompt. Gain faible (le préfixe partagé est presque gratuit), et la banque ne peut plus changer une règle sans réentraîner. Je déconseille.
- **Noyaux MoE qui regroupent les tokens par expert.** À regarder seulement si un profil montre la carte limitante sur le 26B.

### D. Ce qui serait de la triche

- Précharger pendant que « le client tape », ou répondre de mémoire à des conversations déjà vues.
- Régler consignes ou distillation sur les tâches de test, ou choisir la variante sur le test.
- Faire décider les actes par le code (B4 poussé à bout) en gardant une référence sans garde-fous.
- Annoncer « ×20 » sans dire que le modèle a changé. Il faut deux lignes : « même modèle ×7,6 » et « modèle spécialisé ×N ».

## 3. Les failles de méthode qui fausseraient le chiffre

1. **Les 22 200/h du 26B rejouent des trajectoires du 31B.** Le vrai 26B fait plus de tours (5 contre 4 sur plusieurs pertes), et la rigueur ou la réflexion ajoutent des tokens. Il faut enregistrer puis rejouer son trafic naturel.
2. **Robots saturés vers 25 000/h** (§ 1). Mesurer leur capacité à 60–70 appels/s avant tout palier, ou valider la limite en rejeu naturel avec un seul palier robots de confirmation.
3. **Le test a déjà servi (v8).** Une v9 jugée sur les mêmes 90 tâches après lecture de 327/333 est une fuite légère. Choisir sur développement avec marge (viser −1 point, pas −3), puis jouer le test une seule fois.
4. **La règle des 3 points est bruitée.** Écart type apparié d'environ 1,7 point : un candidat à −3 vrai passe une fois sur deux, et choisir le meilleur de plusieurs variantes gonfle le score.
5. **Les textes et arguments d'outils n'ont pas été conservés.** Les pertes du 26B ne sont qu'à moitié expliquées, et sans eux on ne peut pas distiller. À garder dès la prochaine séance.
6. **Qualité au calme à 16 à la fois sur une instance, contre deux instances et un routeur en charge.** La concordance finale du § 8 devient obligatoire.
7. **Écart de ±15 % entre machines, cartes en ralentissement thermique.** Témoin et candidat sur la même machine, toujours.
8. **Distillation et gabarits.** Si le test reprend les gabarits de développement avec d'autres graines, A1 apprend les gabarits. Publier les deux moitiés du test à part, comme le protocole le prévoit.

## 4. Le montage « plafond » que je viserais

**Montage :** 26B-A4B distillé du 31B et fusionné (A1), deux instances, moteur allégé (A3), MTP 4. Agent : fiche client préchargée, message préparé, lectures parallèles, sorties courtes, calculs par les outils, bloc rigueur, tokens exacts renvoyés (A2, B1, B3). Repli de qualité : W1 routé vers le 31B (A4).

**Chiffre estimé :** 25 000 × 1,2 (moteur) × 1,3 (appels) × 1,05 (MTP 4, sorties) ≈ 39 000. Je compte 15 à 25 % de perte pour le trafic naturel du 26B, plus long que le rejeu.
- **Centre : 32 000 clients/h (×23)**, fourchette 24 000 à 42 000.
- Avec le repli A4 seul : 20 000 à 23 000 (×15).
- Plancher si tout échoue : les 10 495 officiels.
- Aller au-delà de 45 000 demande les poids partagés ou un modèle encore plus petit : hors budget.

**Les trois premières expériences :**
1. **Mac, 0 $.** Mesurer sur les journaux l'écart « 47 neufs contre 131 non cachés » et sa cause (B1). Compter les appels que A2 supprimerait, et coder A2 derrière `BANQUE_VARIANTE`. Vérifier si le test partage ses gabarits avec le développement. Calculer la capacité de robots nécessaire à 600/min.
2. **Une séance GPU, 3 h, environ 7 $.** Qualité au calme du 26B sur développement × 4 (nu, rigueur, maxi, maxi + A2), traces complètes gardées. Pendant ce temps, le 31B produit 2 500 trajectoires validées pour A1. Puis profil du 26B × 2 au genou (carte ou Python ?) et enregistrement de son trafic naturel.
3. **Distillation, 4 h, environ 9 $.** QLoRA fusionné, qualité sur développement × 4. Règle écrite d'avance : si la perte est ≤ 1 point, chercher la limite en rejeu naturel, vLLM contre SGLang sur la même machine ; sinon basculer sur A4.

La campagne officielle demande ensuite 15 à 20 $, dont la moitié en robots. Le total fait 31 à 36 $ : cela tient dans les 25–45 $ restants seulement sans reprise ratée.

Sources web :
- [Carte du modèle Gemma 4 (scores Tau2)](https://ai.google.dev/gemma/docs/core/model_card_4?hl=en)
- [Fil NVIDIA : LoRA sur MoE et vLLM](https://forums.developer.nvidia.com/t/anyone-have-a-solution-for-lora-training-of-recent-moe-models-like-qwen3-5-35b-a3b-or-gemma-4-26b-a4b-and-successfully-running-in-vllm/366223)
- [Recette vLLM du 26B-A4B](https://recipes.vllm.ai/Google/gemma-4-26B-A4B-it)
- [Cascadia, ICLR 2026](https://mlanthology.org/iclr/2026/jiang2026iclr-cascadia/)
- [« Is Escalation Worth It? », arXiv 2605.06350](https://arxiv.org/abs/2605.06350)
