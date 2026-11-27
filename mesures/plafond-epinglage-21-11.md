# Séance du 21/11/2026 : le plafond de la base avec l'épinglage de la jonction (au bord à 659, pas de gain de capacité prouvé)

> Exploratoire : rejeu sans robots du trafic de développement, mode moteur ; la qualité n'est pas mesurée. Page de dépense
> `pod/page-depense-plafond-epinglage.md` (trois relectures de Sol, la dernière « louable »), grille
> `pod/atelier/grilles/plafond-epinglage.yaml`, règles écrites avant `charge/plafond_epinglage.py`.
> Archive : `~/.cache/agent-sous-charge/seances/plafond-epinglage-20261121-1448.finale/` (copie vérifiée, 96,7 Mo,
> SHA-256 04b13d96…), archivée dans `archives/seances/`. Heures de Paris.

## 1. En une ligne
**L'épinglage retire presque toute la chute du cache, mais ne monte pas le plafond au-dessus de 659.** 707 sature avec
l'épinglage ; 659 tient une fois épinglé puis sature la seconde (A/B/B/A **infirmé**). Sans épinglage, 659 sature avec
436 s de chute sur 300 s de fenêtre ; épinglé, 0 et 22 s. Le gain prouvé reste celui du 21/11 au matin : 615 stable (deux
passages sur deux). **3,57 $** (crédit 6,496 → 2,927 $), machine détruite d'elle-même après la preuve de copie, vérifiée
par l'API. Projet **≈ 358,6 $** (oui d'Amir : ≈ 4,3 $ attendus, 6,49 $ au plus).

## 2. La location
Vast 61808640, hôte 154060 (Japon, le même que le 21/11 au matin), 1,5933 $/h, du 21/11 14 h 48 à 17 h 03 (2 h 15).
Plafond mécanique 6,49 $ au lieu des 6,50 $ de la page : le crédit lu était 6,496 $ (`--credit-min 6.5` a refusé de louer,
à raison) ; 0,01 $ de moins ne retire que 0,4 min à la location (182 min au lieu de 182,3). Test de chaleur (200 s de
produit matriciel bf16) : 61 °C, 697 W, raison 0x4 seule : sain. Atelier ouvert en 24 min, pilote automatique 1 min après.

## 3. Les passages (2 instances FP8 sous MPS, MTP 3, MNS 64, MBT 4096, u 0,47 ; chauffe 360 s, fenêtre 300 s)
| Passage | Bras | Débit | Verdict | Chute du cache (fenêtre) | Tour p95 | 1er token p99 | Contrôles (jonction) |
|---|---|---|---|---|---|---|---|
| 1, recherche | E (épinglé) | 707 | saturé | 43,6 s | inf | inf | oui / oui |
| 2, recherche | E | 659 | **tenu** | 0 s | 6,06 s | 1,05 s | oui / oui |
| 3, A1 | T (compteurs seuls) | 659 | saturé | 436,2 s | inf | inf | oui / oui |
| 4, B1 | E | 659 | **saturé** | 22,0 s | inf | inf | oui / oui |

« inf » : des conversations ne finissent pas dans la fenêtre (saturation). Le premier passage a duré 29,4 min (premier
démarrage du service), les suivants 24 à 25 min, comme chiffré.

## 4. Lecture
- **Le verdict écrit avant** (`x30.decision_abab`) : un B saturé fait « infirmé » ; B2 n'a pas été joué (arrêt dès le
  verdict acquis). Le plafond épinglé est rendu comme l'intervalle [659, 707) au mieux, avec un 659 tenu une fois sur deux :
  659 est au bord, comme 615 l'était sans épinglage.
- **L'épinglage fait ce qu'il promet sur le cache** : à 659, 436 s de chute sans lui, 0 et 22 s avec. Mais le passage tenu
  à 659 a déjà un 1er token p99 de 1,05 s (0,5 s à 615 le matin) : au-dessus de 615, la limite n'est plus la chute du
  cache. Hypothèse, non vérifiée ici : le calcul de la carte (le matin, ≈ 620 à 630 W à 615 sur 700).
- **Ce que ça change** : l'épinglage entre dans la base comme levier de stabilité (615 tenu avec marge sur les passages
  épinglés du matin), pas comme levier de capacité au-dessus. La mesure officielle v10 partira de 615 épinglé, pas de 659.
  Pour aller nettement plus haut, il faut moins de calcul par client : la piste des hybrides (`banc/diagnostic-hybrides-21-11.md`,
  essai LFM2 à 3 ou 4 instances en préparation).
