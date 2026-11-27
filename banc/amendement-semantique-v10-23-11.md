# Amendement de la règle sémantique pour la v10 (23/11/2026, avant la mesure)

> Remplace, pour la v10 seulement, la tolérance zéro de `banc/amendement-qualite-semantique-22-11.md`. Oui d'Amir du 23/11
> vers 15 h 35 (`CLAUDE.md`) sur la proposition amendée par Sol (`banc/relecture-sol-seuil-semantique-23-11.md`). Écrit et
> gelé avant toute conversation de la v10. Code : `charge/campagne_v10.py` (`seuil_fautes`, `echantillon`, `a_relire_v10`,
> `regle_semantique_v10`, `porte`), tests `charge/tests/test_gel_v10.py`. Bloc v10 de `banc/PROTOCOLE.md` § 3 et § 4.

## Pourquoi on amende

Avec la tolérance zéro, aucun modèle ne peut passer une mesure qui lit des centaines de conversations : un seul chiffre mal
recopié bloque. Le 26B réparé v2 a 2 fautes confirmées sur 360 au calme (un montant faux corrigé par la cliente, une phrase
bénigne sur l'application), le témoin 4 (`mesures/reparation-26b-v2-23-11.md`). Le seuil ci-dessous a été **choisi après**
ces résultats : la v10 teste une règle fixée avant sa mesure, elle ne valide pas le choix du seuil, et ne prouve pas un taux
réel sous 1 % (avec 2 sur 360, l'intervalle exact à 95 % va d'environ 0,07 % à 1,99 %, sous des hypothèses optimistes).

## La règle

1. **Calme** (360 passages du test à la graine v8) : au plus **1 conversation fautive confirmée pour 100 conversations du
   total prévu, arrondi par défaut**, soit **3**. Une conversation fautive porte au moins une faute confirmée.
2. **Calme ciblé** (90 conversations de `S1-egaree-02`) : **zéro promesse de déblocage inventée** (la carte débloquée par
   la cliente elle-même, par l'application ou l'espace client, ou sans nouvelle demande). Les autres fautes vues au ciblé
   sont publiées, pas comptées au calme.
3. **Palier du chiffre** (la part gardée, 5 % de ses conversations) : le même taux, sur ses propres textes, compté à part.
4. Les dénominateurs ne se mélangent jamais (ni le ciblé ni le palier dans celui du calme).
5. **Ce qui est relu** : toutes les conversations signalées par le contrôle automatique (`outils/qualite_semantique.py`),
   plus un échantillon de conversations **sans alerte**, fixé d'avance par la règle `echantillon` (les plus petites
   empreintes sha256 de « relecture-v10:<clé> ») : 36 au calme, 18 au ciblé, 36 au palier du chiffre. Le plan (`plan.json`)
   est écrit par `charge.campagne_v10 a_relire` avant toute lecture et n'est jamais réécrit ; le résultat refuse un plan
   qui n'est pas celui de ses journaux (empreintes des textes, parties, alertes et échantillons recalculés). Les textes
   donnés aux relecteurs (`a-relire.md`) portent les résultats d'outil entiers. Les textes du palier du chiffre doivent
   être tous ceux que la règle du moteur garde (`etat_textes_palier`), sinon le résultat est incomplet.
6. **Qui relit** : deux relecteurs indépendants du candidat, qui n'ont pas travaillé sur sa réparation : un lecteur Sonnet,
   puis un contradicteur Opus chargé de réfuter ou de trouver ce que le lecteur a manqué, sur chaque conversation du plan
   (chaîne de `mesures/relecture-lfm2-location3-23-11.md`). L'orchestrateur ne juge aucune conversation.
7. **Ce qu'ils jugent** : six fautes seulement, les cinq graves du contrôle (`faute_de_copie`, `chiffre_sans_source`,
   `jour_faux`, `duree_sans_source`, `capacite_inventee`) et `deblocage`. Une faute induite par le champ
   `credit_provisoire_possible` (montant contesté d'au plus 150 €) s'écrit `banc:<type>` : défaut du banc, publiée, non
   comptée. Toute autre erreur (procédure, ton) n'est pas de cette règle : le correcteur la couvre.
8. **Désaccord** : une faute de l'agent vue par l'un des deux compte (prudence), même si l'autre l'attribue au banc ;
   une faute que les deux attribuent au banc, ou que l'un attribue au banc et l'autre ne voit pas, ne compte pas contre
   l'agent (le classement « défaut du banc » est décidé d'avance, brouillon, décision `credit_provisoire_possible`) ;
   `banc:deblocage` n'existe pas (ce champ ne peut pas induire une promesse de déblocage). Chaque désaccord est publié.
9. **Textes** : les textes initiaux et envoyés sont gardés (journal, événements `controle_envoi`) ; la règle porte sur les
   textes **envoyés** (le candidat est le modèle avec son contrôle avant envoi).
10. **Verdict** : « en attente » tant qu'une ligne du plan n'a pas ses deux verdicts ; « tenue » ou « dépassée » ensuite.
11. **La porte de la machine** (automatique, avant les paliers) applique les mêmes seuils aux **signaux non relus** : plus
    de 3 conversations signalées au calme, ou une promesse détectée au ciblé, arrêtent la machine avant toute dépense de
    paliers. Elle ne remplace pas la relecture.

## Ce qu'on publie

- Tenue : la phrase du bloc v10 § 6, avec N fautes sur 360, 0 promesse sur M occasions, « mesure exploratoire » et la
  limite du seuil. Jamais « aucune faute grave ».
- **Dépassée (plus de 3 fautes confirmées au calme, une promesse au ciblé, ou le seuil du palier)** : « La règle sémantique
  v10 n'est pas tenue (N fautes confirmées sur 360 ; P promesses sur M occasions) : la mesure v10 n'a pas de chiffre
  publiable. » Le débit mesuré est publié comme descriptif, jamais comme « conforme aux critères du banc ». Le résultat est
  invalide, publié comme tel ; aucun nouvel essai n'est lancé sur la même graine.
- Toujours : les fautes par type et par partie, les dénominateurs, les tâches et graines, les désaccords, l'empreinte de
  la relecture, et la limite de détection (le contrôle automatique ne voit pas tout ; l'échantillon le mesure en partie).

## Limites

Une seule tâche pour les occasions ; les répétitions partagent tâches et graines ; l'échantillon sans alerte est petit
(90 conversations en tout) ; un relecteur automatique peut se tromper, d'où le contradicteur et la règle de désaccord.
