# Mise au point de la v9 (H100, 17/11/2026 au matin)

> Écrit par l'orchestrateur à partir de `~/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/`
> (seance.log, mise-au-point.json, résumé). Page de dépense : `pod/page-depense-mise-au-point-26b.md`. Rien d'officiel :
> tâches de développement, rejeu sans robots. Instance 61014000 (machine 154060), 1,77 $/h, de 5 h 04 à 7 h 28.

## 1. Les deux décisions (règles écrites avant la séance)
| | Mesure | Décision |
|---|---|---|
| Genou du 26B distillé ×2 + agent maxi, en rejeu de son trafic réel | **300 clients/min validé** (tour p95 5,15 s, 1er token p99 sous 1 s) ; 315 et 360 rejetés | **`L_FINALE = 285`** (300 × 0,95) ; grille v9 : 242, 257, 271, **285**, 299, 314, 328/min |
| Gabarit corrigé (bloc de réflexion vide réécrit) | genou 315/min (+5 %) ; qualité **non mesurée proprement** : jouée avec un serveur MCP sans variante (`mcp.log` de 6 h 17, 180 erreurs « motif » sur 180), le −10 points (158/180) n'est pas un effet du gabarit (`mesures/audit-calmes-variante-22-11.md`) | **écarté sur une mesure faussée** : `GABARIT_26 = actuel` ; à refaire si on veut ce +5 % |

**300 clients/min, c'est 18 000 clients/h, environ ×13 la référence officielle (1 382/h)**, en rejeu. La mesure
officielle (robots en direct, tâches de test, deux machines) dira le vrai chiffre.

## 2. Le trafic enregistré
400 conversations de développement (graine 7301117), robots en direct, 32 à la fois : 384/400 réussies (96 %),
2 609 appels (6,5 par conversation), tour p95 4,9 s. Cache au rejeu : 94 % des tokens servis par la carte ; l'hôte
sert 60 % de ce qu'on lui demande.

## 3. Pourquoi 315/min est rejeté
Seulement sur la **stabilité du régime** (la deuxième moitié de la fenêtre un peu plus lente) ; le tour p95 reste à
5,3 s. À 360/min, le **générateur** de charge prend aussi du retard : l'instrument commence à plafonner vers 350/min.

## 4. Deux incidents, corrigés pendant la séance
1. **Vidage de 120 s** : les trois premiers paliers (300, 286, 272/min) étaient rejetés pour des « pannes » qui
   étaient des conversations saines coupées en fin de palier (tour p95 5,1 à 5,3 s, 1er token p99 0,69 s). Séance
   arrêtée et reprise avec un vidage de 900 s ; paliers faussés gardés dans `seance/temoin-vidage120/`. Défaut corrigé
   dans le dépôt (cf4913f).
2. **Ports tenus par des orphelins** : à la reprise, le routeur et le serveur MCP de la première exécution, lancés en
   détaché, ont survécu et tenaient les ports 8000 et 8765 ; le service du gabarit corrigé n'a pas pu démarrer. Suivi
   du Mac coupé avant la destruction, orphelins arrêtés, qualité du gabarit corrigé rejouée. Leçon : pour reprendre une
   séance, arrêter aussi les services détachés qu'elle a lancés.

## 5. Coût
Carte : 2 h 24 à 1,77 $/h ≈ 4,3 $ ; robots ≈ 0,3 $ (580 conversations). **≈ 4,6 $.**
