# Analyses gratuites du 16/11 au soir (sur les journaux de la finale officielle de B2, p174)

> Sous-agent de l'orchestrateur, en lecture seule, sans API payante. Scripts dans ce dossier ; chacun prend le
> chemin du journal ou de la séance en argument.

## 1. Le cache « cassé » (idée B1 de Fable)
Sur 38 199 appels : 219 tokens non servis par le cache en moyenne par appel (6 335 en entrée) ; /metrics : 226.
Décomposition par appel :
- **vraiment neufs : 109** en moyenne (médiane 42 : le « 47 » était une médiane) ; 187 après un outil, 36 après un message du client ;
- **éviction entre deux tours du client : environ 63**. Le privé de la conversation est chassé, on retombe sur le préfixe partagé de 5 568. 3 à 4 % des appels à 174/min (aucun au calme), qui attendaient 64 s depuis l'appel précédent (médiane) contre 31 s. Le cache de la carte (333 k tokens) se renouvelle en ~55 s ; l'hôte de 400 Gio ne rattrape que la moitié (4,7 M tokens trouvés sur 9,2 M cherchés) ;
- **premier appel : 22,5** (166 par conversation) ;
- **défaut du gabarit : 14,1**. Après un résultat d'outil, le modèle écrit un bloc de réflexion vide `<|channel>thought\n<channel|>` (4 tokens) que le parseur retire et que le gabarit remplace par `\n` : le prompt suivant diffère dès le premier token généré. 505 cas sur 582 dans les identifiants enregistrés (10/11) ; dans le journal de B2, 84 % des appels après un outil ne réutilisent pas leurs tokens générés (0,2 % après un message du client) ;
- arrondi aux blocs de 32 tokens et jeton d'arrêt : environ 10.
Écartés par les données : ordre des clés JSON, guillemets, horodatage, bloc session. La rétention 32 fonctionne.

**Corrections :** (1) gabarit, branche `continues_into_next` : écrire `<|channel>thought\n<channel|>` au lieu de `'\n'` : 87 % des sorties après outil recopiées à l'identique au rejeu des identifiants ; −14 tokens par appel (≈ −5 % du calcul), gratuit, contrôle de qualité nécessaire (+3 tokens par tour d'outil dans les prompts suivants). (2) éviction : la vraie réserve, jusqu'à −63 tokens par appel (≈ −23 % du calcul) en charge ; pistes non vérifiées : cache KV FP8 pour doubler la place, et pourquoi l'hôte rate la moitié des recherches (SimpleCPUOffloadConnector, mode eager).

## 2. Appels évitables (idée A2)
À 174/min, 4 857 conversations finies : **7,56 appels par conversation** (7,38 avec les coupées).

| | Appels par conversation |
|---|---|
| (a) appel qui ne fait que lire la fiche client | 0,98 |
| (a') première lecture du motif (opérations, carte, crédit, virements), juste après la fiche | 0,79 |
| (b) appel qui ne fait qu'annoncer le résultat d'une écriture | 0,90 |

(a)+(b) : 7,56 → 5,68 (×1,33) ; (a)+(a')+(b) : → 4,90 (×1,54). W1 10,6 → 7,7 ; S2 6,5 → 3,8. Pour le 31B (limité au token), les tokens ne baissent que d'environ 9 % ; le ×1,3–1,5 vaut là où le coût est par appel (le 26B, limité par le Python). La variante `calcule` couvre déjà (a)+(a') au moment de la vérification d'identité.

## 3. Le test partage-t-il ses gabarits avec le développement ? Oui pour la moitié
Les 45 gabarits de test de la session e1 (entrées `test` de S1.json…W3.json) sont des frères du développement (43 sur 45 partagent une famille, même suite d'outils ; ex. S1-perte-02 / S1-perte-01, seule la gamme de carte change). Les 45 de `test-independant.json` (sous-agent séparé) sont des familles nouvelles. **Tout réglage ou distillation sur le développement se transfère à la moitié du test : le dire, et publier les deux moitiés séparément.**

## 4. Capacité des robots
4,66 appels de robot par conversation finie (médiane 4), latence 1,56 s (p99 5,3 s), 0,43 m$ par conversation. À 30 appels/s, l'instrument tient **environ 387 clients/min ≈ 23 200 clients/h**. À 600/min : 46,6 appels/s en moyenne, **≈ 61/s** avec 30 % de marge, ~82 en vol, ≈ 15,6 $/h de robots, soit ≈ 6,5 $ par palier de 25 min.
