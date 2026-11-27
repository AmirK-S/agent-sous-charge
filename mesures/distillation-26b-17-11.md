# Distiller le 31B dans le 26B (H100, nuit du 16 au 17/11/2026)

> Écrit par l'orchestrateur à partir de `~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/`
> (resume.txt, seance.log, entrainement/). Page de dépense : `pod/page-depense-distillation-26b.md`. Méthode et
> sources : `banc/distillation-26b.md`. Rien d'officiel : tâches de développement seulement, agent « maxi ».

## 1. Le résultat
**Le 26B-A4B distillé passe la règle de qualité : 340/360, à −1,4 point du 31B joué sur la même machine (345/360).**

| Modèle, agent « maxi », même machine | Qualité au calme (dév. × 4) | Fraude W1 | Crédit W2 |
|---|---|---|---|
| 31B (le professeur) | 345/360 (95,8 %) | 55/60 | 60/60 |
| **26B distillé** | **340/360 (94,4 %)** | **55/60** | 51/60 |
| 26B d'origine (témoin) | 315/360 (87,5 %) | 40/60 | 52/60 |
| Rappel : 31B, agent d'origine (référence de la règle, 10/11) | 331/360 | | |

- **La distillation apporte +6,9 points** (315 → 340), dont +15 réussites sur la fraude ; 0 action grave, 1 panne de format.
- **Tâches jamais vues** (18 tâches réservées, hors entraînement) : **+1,4 point** contre le 31B ; tâches vues : −2,1. Le
  gain ne vient donc pas de tâches apprises par cœur.
- **Le point faible restant est le crédit (W2)** : 51/60 contre 60/60 pour le 31B.
- Acceptation du MTP du 26B distillé : 75 % (74 % avant), la tête MTP d'origine reste utilisable.

Prédictions (page de dépense) : 31B maxi 340–350 → **345** (juste) ; 26B d'origine maxi 315–328 → **315** (bas de la
fourchette) ; **26B distillé 330–345 → 340** (juste) ; acceptation du MTP 55–72 % → **75 %** (mieux que prévu).

## 2. La recette
- Données : le 31B (agent maxi) joue 3 400 conversations de développement à graine neuve (7300101), 64 à la fois :
  3 252 réussies ; 2 584 gardées (réussies, sans action grave, hors des 18 tâches réservées), soit 14 023 réponses du
  31B à imiter, 17,7 M tokens dont 0,97 M de cibles.
- Entraînement : LoRA BF16 de rang 32 sur l'attention et la partie dense (205 modules, 37 M paramètres), ni routeur ni
  experts ; 2 époques, 314 pas, 175 min, 3 430 tokens/s, 55,7 Gio ; perte de validation 0,437 → 0,091 → 0,084.
- Fusion dans des copies des poids d'origine : retouches de 0,3 % en médiane (1,1 % au plus). Adaptateur de 149 Mo
  gardé (`entrainement/adaptateur.safetensors`) pour refondre les mêmes poids sur les machines de campagne.

## 3. Les essais ratés avant celui-ci (tous publiés)
1. 16/11, 22 h 23 : export à 75 conversations sur 3 400. Le masque des clés d'API masquait aussi les identifiants
   d'appels de vLLM et un nom de champ long ; corrigé (f0c50fe).
2. 17/11, 0 h 33 : entraînement arrêté au premier contrôle. Le contrôle des logits recalculés (écart ≤ 0,05) était
   trop strict pour le BF16 (0,121 vu) ; corrigé (écart ≤ 0,5 et même token choisi, 1193480).

## 4. Coût
- Séance réussie : 4 h 04 à 1,70 $/h, soit **≈ 6,9 $ de carte** ; robots ≈ 2 $ (≈ 4 500 conversations).
- Essais ratés : ≈ 1,6 $ + ≈ 1,7 $ de carte, ≈ 1,5 $ de robots.
- Distillation en tout : ≈ 14 $. Le crédit Vast baisse plus que cela : une instance d'Amir partage le compte.

## 5. Ce que ça ouvre
Le 26B en deux instances servait au moins 22 200 clients/h en rejeu. Avec ces poids et l'agent maxi, il entre dans la
règle : c'est la finale de la v9. Suite : la mise au point (genou en rejeu de son trafic réel → `L_FINALE`, gabarit
corrigé), puis le gel de la v9 et la mesure officielle sur deux machines.
