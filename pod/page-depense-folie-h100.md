# Page de dépense : la séance « folie » (Gemma 4 26B-A4B, puis la pile mémoire du 31B, une H100)

> Écrite le 11/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). Demande d'Amir : « go try the insanity routine, I want to reach craziness ». Projet : environ 98 $ dépensés sur le plafond de 215 $ avant cette séance.

## 1. Ce qu'on achète (séance scriptée par E2, `banc/plan-optimisation.md` § 11)
Une seule machine, minuterie de 6 h ; si le temps manque, la séance coupe dans l'ordre inverse :
1. **Lien de l'hôte**, 5 min : `nvbandwidth`, copies épinglées en torch, `/dev/shm`, RAM.
2. **Gemma 4 26B-A4B** (MoE, 3,8 milliards de paramètres actifs, famille « agent modifié ») avec sa tête MTP, avec les réglages de la finale (gabarit, hôte, rétention 32, place maximale) et le FP8 du cache en variante. Au programme : qualité au calme sur 360 conversations, avec les mêmes tâches et graines que le 31B ; paliers en rejeu sans robots, de 190/min jusqu'à la limite ; acceptation du MTP par position. Si le serveur d'API sature, on rejoue avec 2 serveurs d'API.
3. **Gemma 4 31B, finale + 42,57 Gio de cache + FP8 du cache sous le MTP** : recalage court en rejeu, plus la qualité au calme sur 90 conversations.
4. f1 (rejeu forcé), puis `nsys` sur la meilleure configuration.

## 2. Les prédictions, écrites avant (E3 v29, plan § 11, commit c4d8643)
- Lien : 52 Go/s au `nvbandwidth` ; 9 Go/s vus par une requête avec le connecteur simple.
- 26B-A4B : **44 000 clients/h** avec MTP, en BF16, si le frontal suit (34 000 à 50 000) ; 18 000 à 30 000 si le serveur d'API sature ; acceptation de 76 % (3,30 tokens par pas) ; qualité de **305/360** (295 à 320), contre 331 pour le 31B.
- 31B : 11 600 avec 42,57 Gio de cache ; 11 400 avec le FP8 en plus.

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM conforme (au moins 500 Gio de RAM de conteneur), plafond de 2,80 $/h ; environ 5 h 40 : **13 à 14,60 $ prévus, 17 $ au plus** (minuterie de 6 h).
- Robots : qualités au calme seulement (environ 450 conversations), environ 0,20 $. Paliers en rejeu, sans robots.
- **Plafond de la séance : 17 $.** Crédits : Vast 21,11 $ (relevé par l'API), suffisant ; OpenRouter environ 55 $.

## 3 bis. Plan B, retenu le 11/11 vers 12 h
Aucune H100 de Vast à 500 Go de RAM pendant 2 h de surveillance (toutes les 5 min, de 10 h à 12 h). La séance part donc en **plan B** (`python pod/louer_vast.py --seance folie-252 --enchainer`) sur une machine d'environ 252 Go (Japon, 1/8 de l'hôte, environ 2,03 $/h). L'hôte du connecteur simple est réduit à **150 Gio**. Le 26B joue en premier ; l'hôte compte moins pour lui, car son cache par token est 4 fois plus petit. Le 31B est joué en **descriptif**, « hôte non comparable à la finale (400 Gio) ». Même minuterie : 17 $ au plus ; environ 12 $ prévus. Contrôle : 20 tests ciblés, plan B à sec 23/23.

## 4. Conditions avant de louer
- [x] Séance scriptée par E2 (`claude/folie`, dd53622), répétition à sec 27/27 deux fois de suite et tests verts chez E2.
- [x] Prédictions commitées avant la séance (E3 v29, fusionnées sur master, ba0e32e).
- [x] Agent vérifié avec le 26B-A4B (E1 : 20 conversations par API, aucun échec de format).
- [x] Tests et répétition relancés par l'orchestrateur : un premier échec (garde du suivi déclenchée à tort, corrigée par E2), puis 170 et 146 tests verts et 27/27 ; fusion sur master.
- [x] Réseau du Mac et crédit Vast vérifiés juste avant de louer (Vast 21,11 $ ; réseau OK ; batterie à 100 %).
