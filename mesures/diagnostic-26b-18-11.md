# Séance de diagnostic du 18/11/2026 : où va le temps du 26B distillé ×2 (exploratoire, rejeu sans robots)

> Écrit par l'orchestrateur à partir de `~/.cache/agent-sous-charge/seances/cloture-26b-20261118-0125/` et de l'archive
> finale vérifiée (`…-archive/seance-finale.tar.zst`, sha256 `ffeaef49…`, 127 Mo, 342 Mo décompressés).
> Instance Vast 61151711 (Japon, 1,77 $/h), louée à 00:25 UTC, détruite vers 02:01 UTC (destruction vérifiée par l'API).
> Code : `pod/cloture-26b.sh` au commit 4c92b80, plus le correctif bash 3.2 de `pod/cloture-26b-mac.sh`.
> **Rien d'officiel.** Montage : la finale v9 à l'identique (26B distillé ×2, agent maxi, MTP 3, hôte 400 Gio).

## 1. Résultats
| Mesure | Valeur | Statut |
|---|---|---|
| 328/min sans profilage | **validé** (tour p95 5,31 s, 1er token p99 0,41 s, 1 panne sur 1 607) | mesuré |
| 328/min profilé | rejeté : 445 conversations « non finies » à la coupure | **artefact de vidage**, pas un défaut serveur (corrigé dans l'atelier) |
| 378/min | rejeté « régime non stable » : file 1,41→1,93, cache 28→35 %, tour p95 5,48→5,74 s (limite 10 s), 1er token p99 0,45 s | **ambigu** : saturation lente ou chauffe insuffisante (l'atelier distingue les deux) |
| Genou en rejeu | **entre 328 et 378/min**, soit ×14,2 à ×16,4 | mesuré, borne |
| Coût de l'instrumentation | nul (temps par token 0 %, tour p50 −3 %) | mesuré |
| Générateur | sain (retard p99 1,6 à 2,5 ms) | mesuré : le correctif tient |

## 2. Où va le temps (la mesure qui manquait)
- **Durée d'un pas de calcul**, par instance, à 328/min (profilé) : médiane **17,4 ms** et 17,8 ms ; **période entre deux
  pas : 35,1 ms et 34,7 ms**. Chaque instance attend donc environ la moitié du temps.
- **Les pas des deux instances se recouvrent 16 % du temps**, et un seul moteur est actif 47 % du temps : elles se
  passent la carte plutôt que de calculer ensemble.
- **Instance seule** (même charge par instance) : pas 2,13 fois plus court et période 1,78 fois plus courte. **Le partage
  double la durée du pas.**
- Le pas est presque entièrement fixe : environ 15 ms, contre 0,001 à 0,002 ms par token, sur les tailles de lot
  observées.
- nvidia-smi : carte « occupée » 100 % du temps, 468 W, 50 à 55 °C, aucun ralentissement. Pas de MPS de l'hôte
  (processus de type « C »).
- **Conclusion :** le goulot est le partage de la carte entre les deux instances, sans MPS. Le suspect numéro un de
  l'analyse gratuite est confirmé par la mesure. Cela ne dit pas encore si MPS le lève : il faut l'essai.

## 3. Ce qui n'a pas marché, et pourquoi
- **Bras MPS non joué.** Le garde-fou « profils inexploitables » l'a sauté. Les deux captures nsys sont pleines
  (1,6 et 1,7 million de noyaux), mais l'analyse n'a pas aligné leurs horloges (`horloge_commune: false`) : c'est un
  défaut d'analyse. Dans l'atelier, plus aucun essai n'est conditionné à un profil, et MPS est le premier essai.
- **py-spy refusé.** Le conteneur Vast n'a pas ptrace (« Permission denied »). L'atelier essaie `SYS_PTRACE`, puis py-spy
  en processus parent.
- **dcgmi absent** de l'image.
- **Copie finale de l'archive coupée à 8 Mo sur 127.** Le délai était calculé sur 20 Mo/s supposés (26 s). Le lien depuis
  le Japon était plus lent. L'orchestrateur a copié l'archive à la main par scp, vérifié l'empreinte, puis déposé la
  preuve : la machine s'est détruite seule. Le délai sera calculé sur le débit mesuré (atelier).
- **Lancement :**
  - l'offre a été prise entre la recherche et la location (rien créé) ;
  - le script Mac a d'abord refusé à cause du bash 3.2 de macOS (document en ligne dans `$( )`), corrigé en 2 min ;
  - cette branche n'était jamais jouée en répétition à sec.

## 4. Coût
- Crédit Vast de 35,75 $ à 32,92 $ : **≈ 2,83 $**, sur 8 $ autorisés. Robots : aucun.
- **Projet ≈ 293,8 $** (plafond écrit ≈ 299 $ ; atelier conditionnel ≤ 20 $, soit ≈ 319 $ au plus).
