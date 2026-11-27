# Page de dépense : distiller le 31B dans le 26B (une H100, 16-17/11/2026)

> Écrite par l'orchestrateur en mode automatique. Amir, le 16/11 au soir : « je voulais entraîner un modèle 26B sur
> les conversations du 31B » ; « le truc qui m'intéresse, c'est d'être en hyper-optimisation » ; « un seul objectif,
> c'est avoir le maximum d'utilisateurs fonctionnels et que ça me coûte le moins cher possible ». Plafond écrit : 215 $.

## 1. Pourquoi
Le Gemma 4 26B-A4B (4 milliards de paramètres actifs) sert au moins 22 200 clients/h en rejeu (×13 à ×17), mais sa
qualité est hors règle : 297/360 contre 331/360 (−9,4 points). Par API, sur le développement × 2 (180 conversations) :

| | Agent d'origine | Agent « maxi » (allégé + rigueur + lectures enchaînées) |
|---|---|---|
| 26B | 143/180 (79,4 %) | environ 162/180 (90,0 %), fraude W1 23/30 |
| 31B | 168/180 (93,3 %) | environ 173/180 (96,1 %) |

L'agent « maxi » fait 27 % d'appels et 23 % de tokens en moins. Il reste environ −3,3 points au 26B contre la
référence (31B, agent d'origine), presque tout sur la fraude (W1). La distillation vise à combler ce reste avec une
vraie marge (viser −1 point au plus). Méthode et sources : `banc/distillation-26b.md`.

## 2. Ce qu'on achète
Une H100 SXM chez Vast, carte contrôlée avant lancement (température, ralentissement thermique cumulé), `pod/distiller-26b.sh` :
1. le 31B (agent maxi) : qualité de référence sur cette machine (360) et 3 400 conversations de développement à
   graines neuves, textes complets ;
2. export des réussites sans action grave (18 tâches réservées hors entraînement), vérification du gabarit ;
3. LoRA BF16 sur l'attention et la partie dense du 26B (ni routeur ni experts), 2 époques, borne de 200 min ;
4. fusion, service du 26B distillé comme le 26B d'origine (FP8 à la volée, MTP 3) ;
5. qualité au calme du distillé (360) ; témoin : le 26B d'origine sur la même machine ; en BF16 si la règle est ratée.

Rien d'officiel : développement seulement. Le test se jouera une seule fois, plus tard, sous un protocole gelé.

## 3. Prédictions, écrites avant
- 31B agent maxi sur H100 : 340 à 350/360.
- 26B d'origine, agent maxi, sur H100 : 315 à 328/360.
- **26B distillé, agent maxi : 330 à 345/360**, soit −2 à +1 point contre le 31B maxi de la même machine, et au-dessus de
  la référence 331/360 de l'agent d'origine. Sur les 18 tâches jamais vues : un gain plus faible, bruité à ±5 points.
- Acceptation du MTP après réglage : 55 à 72 % (74 % avant).

## 4. Le coût
Durée 3 h à 4 h 45, minuterie à 7 h. Carte 5,70 à 9 $ (13,30 $ au pire), robots 1,35 à 2 $. **Plafond de la séance : 15 $.**
Dépensé avant : environ 190 $ à la fin de la campagne v8 (relevé exact au lancement). Après : environ 199 $, **205 $ au
pire**, sous le plafond de 215 $. Le crédit Vast (≈ 15 $ à la fin d'A4) couvre le pire.

## 5. Conditions avant de louer
- [x] Répétition à sec 29/29 (`pod/distiller-26b-a-sec.sh`), tests verts (distillation, variante).
- [x] Agent du déploiement (`VARIANTE=maxi`) imposé du 31B jusqu'au 26B, export qui l'exige.
- [ ] Campagne v8 finie, A4 détruite et vérifiée, crédits relevés (lancement après).
- [ ] Carte saine contrôlée sur la machine louée.
