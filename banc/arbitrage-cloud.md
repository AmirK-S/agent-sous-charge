# Arbitrage cloud : où louer la H100 SXM et la carte de développement

Relevé du **08/11/2026 vers 18 h UTC**. Les prix bougent souvent, surtout sur les places de marché : les revérifier le jour de la location.
Étiquettes : **[S]** source primaire (page de tarifs, documentation ou API publique du fournisseur) ; **[T]** source tierce ; **[D]** déduit par nous (calcul, lecture du code, hypothèse). Aucun prix n'est inventé : une case sans source dit « non relevé ».

## Résumé

1. **A (carte officielle) : Runpod Community, H100 SXM à 2,69 $/h** [S] : variante garantie par le type de carte, 20 vCPU et 251 Go de RAM au relevé, stock « faible » [S], même compte que maintenant.
2. Le piège : **avec SkyPilot, Runpod ne loue qu'en Secure (3,99 $/h)**. Le catalogue de SkyPilot 0.14.1 ne contient que des machines « SECURE » [D, code et catalogue]. Community se loue donc avec `runpodctl` ou l'API, et la minuterie dans le pod (I10) remplace l'arrêt automatique de SkyPilot.
3. **B (kernels) : Runpod aussi.** La L4 Community à 0,44 $/h [S] sert à vérifier que le code Triton est juste. La H100 PCIe Community à 1,99 $/h [S] sert pour les instructions propres à Hopper (wgmma, TMA). Si la PCIe manque, il reste la H100 NVL à 2,59 $/h [S]. On écarte la GH200 : processeur ARM, et notre image n'existe qu'en amd64 [S, registre].
4. **Secours : Vast.ai**, H100 SXM entre 2,16 et 2,67 $/h pour les offres qui nous conviennent [S, API publique]. On peut lire avant de louer le pilote, la version CUDA, la limite de 700 W et le débit internet de chaque machine. En revanche, il n'y avait que trois offres d'une seule carte adaptées au relevé, et il faut ouvrir un compte (c'est Amir qui le fait).
5. **L'affirmation « Auto-stop is not supported for RunPod » est vraie mais trompeuse.** SkyPilot refuse de *mettre en pause* un pod Runpod, mais il sait le *supprimer* tout seul (`--down`), en Secure seulement [D, code de SkyPilot 0.14.1].
6. **Coût estimé de la campagne** (40 h de A, 20 h de B, stockage, chauffe et machines rejetées) : **environ 140 $ chez Runpod Community, de 115 à 148 $ chez Vast.ai, environ 212 $ chez Runpod Secure** [D]. Avec Secure, on dépasse le budget de 200 $.
7. Le coût caché qui pèse le plus, c'est la **chauffe** (temps facturé avant le premier vrai calcul) : environ 13 minutes mesurées le 22/10, soit 4 à 5 h facturées sur la campagne. Le stockage, lui, ne coûte presque rien. Et sur Runpod Community, impossible de garder les poids d'une séance à l'autre : le volume réseau n'existe qu'en Secure [S].
8. Fournisseurs écartés : Lambda (4,89 $/h à partir du 16/11), Nebius (4,50 $/h), Verda (4,94 $/h), Prime Intellect (3,50 $/h), Hyperstack (3,20 $/h) sont trop chers. Scaleway n'a pas de SXM à une seule carte. OVHcloud ne précise pas la variante et n'est pas dans SkyPilot. Seeweb (1,89 €/h, Italie) est prometteur mais sa disponibilité n'a pas pu être vérifiée.

## Les mots utilisés

- **H100 SXM, PCIe, NVL** : trois versions de la même puce. La SXM est la plus rapide (mémoire HBM3, jusqu'à 700 W). La PCIe et la NVL sont des cartes enfichables, moins alimentées. Dans `nvidia-smi`, elles s'appellent `NVIDIA H100 80GB HBM3` (SXM), `NVIDIA H100 PCIe` et `NVIDIA H100 NVL` [S, liste des types Runpod].
- **Hopper / Ada** : générations de cartes NVIDIA. La H100 et la GH200 sont des Hopper ; la L4 et la L40S sont des Ada. Les instructions **wgmma** (multiplication de matrices asynchrone) et **TMA** (copie de blocs de mémoire par un circuit dédié) n'existent que sur Hopper.
- **Community / Secure (Runpod)** : Community, ce sont des machines de particuliers ou de petits hébergeurs reliés à Runpod. Secure, ce sont des centres de données de niveau 3 ou 4, plus fiables [S].
- **Place de marché (Vast.ai, TensorDock)** : chaque hôte fixe son prix et ses conditions. Une machine est « vérifiée » quand Vast l'a testée.
- **Spot / préemptible / interruptible** : machine moins chère que le fournisseur peut reprendre à tout moment. C'est exclu pour un test de charge.
- **Volume réseau** : disque qui survit à la machine et peut se rebrancher sur la suivante, ce qui évite de retélécharger les poids du modèle.
- **Sortie réseau (egress)** : les données qui quittent le centre de données. Certains fournisseurs la facturent au Go.
- **Chauffe** : temps facturé entre la location et le premier calcul utile (tirer l'image, télécharger les poids, charger le modèle, compiler).
- **Arrêt automatique** : *autostop* met la machine en pause (le disque reste et peut être facturé) ; *autodown* la supprime complètement.
- **Facturation à la seconde, à la minute, par tranches de 10 minutes ou à l'heure** : la plus petite unité de temps payée. À l'heure, une séance de 1 h 05 compte pour 2 h.

## Tableau A : une H100 SXM, au moins 16 vCPU et 64 Go de RAM

| Fournisseur | Prix 1 × H100 SXM | Variante garantie ? | vCPU / RAM | Facturation | Stockage | Sortie réseau | SkyPilot | Arrêt automatique | Docker quelconque | Disponible au relevé | Europe |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Runpod Community** | **2,69 $/h** [S] | Oui, type `NVIDIA H100 80GB HBM3` [S]. La limite de puissance n'est pas garantie [D] | 20 / 251 Go au relevé [S, API] | À la seconde [S] | Disque du conteneur 0,10 $/Go/mois, effacé à l'arrêt ; **pas de volume réseau** [S] | Gratuite [S] | **Non** : le catalogue ne contient que des machines Secure [D] | Pas par SkyPilot. Minuterie dans le pod (I10) | Oui : le pod est l'image elle-même [D] | Stock « Low » [S, API] | Selon l'hôte |
| **Runpod Secure** | 3,99 $/h [S] | Oui (même type) [S] | Au moins 20 / 125 Go [S, API] | À la seconde [S] | Volume réseau 0,07 $/Go/mois, Secure seulement, lié à un centre [S] | Gratuite [S] | Oui (`H100-SXM`, car `H100` désigne la PCIe) [D, catalogue] | Suppression : oui (`--down`) ; pause : non [D, code] | Oui [D, code SkyPilot] | « Medium » ; en Europe : EU-FR-1, EUR-IS-3, EUR-NO-2 en « Low » [S, API] | Oui |
| **Vast.ai** | 2,16 à 2,67 $/h pour les offres adaptées (2,20 $ en Idaho, mais en CUDA 12.8 : écartée) [S, API] | Le nom de la carte figure dans l'offre, et l'on voit avant de louer : 700 W, pilote, CUDA [S, API] | De 16 à 28 / 92 à 251 Go selon l'hôte [S, API] | À la seconde [S] | Selon l'hôte, de 0,13 à 0,20 $/Go/mois, facturé **même machine arrêtée** [S] | Selon l'hôte, de 0 à 0,04 $/Go [S, API] | Oui, mais SkyPilot prend la première offre venue, **sans filtre sur CUDA, vCPU ni fiabilité**, et le nom `H100` recouvre SXM et NVL [D, code] | SkyPilot : pause et suppression [D, code] | Oui (natif) | 3 offres d'une seule carte adaptées, dont une hors d'Europe qui expire dans environ 6 h [S, API] | Allemagne (une offre) |
| Nebius | 4,50 $/h ; préemptible dès 0,79 $ [S] | Oui (`gpu-h100-sxm_1gpu-16vcpu-200gb`) [S, catalogue] | 16 / 200 Go [S] | À la seconde [S, doc] | Disque de 0,053 à 0,118 $/Gio/mois [S] | Gratuite [S] | Oui, complet [D, code] | Oui (machine virtuelle) | Oui (machine virtuelle) | Non relevé | Finlande |
| Lambda | 4,89 $/h **à partir du 16/11** ; avant, le prix n'est visible qu'une fois connecté [S] | Oui (`gpu_1x_h100_sxm5`) | 26 / 225 Gio [S] | À la minute, **à partir du moment où la machine passe les contrôles de santé** [S] | Système de fichiers : prix affiché à la création [S] | Gratuite [S] | Oui ; pas de pause [D, code] | Suppression : oui | Oui (machine virtuelle) | Non relevé | Oui (europe-central-1) |
| Verda (ex-DataCrunch) | 4,938 $/h ; spot 2,469 $ [S] | Oui (« H100 SXM5 ») [S] | 30 / 120 Go [S] | Prépayée par tranches de 10 min, le reste remboursé [S] | 0,20 $/Gio/mois [S] | Non indiquée | Oui, mais **ni pause ni suppression automatiques** [D, code] | Non par SkyPilot | Oui (machine virtuelle) | Non relevé | Finlande |
| Seeweb | 1,89 € de l'heure (par carte, déduit du catalogue SkyPilot) [S page, D unité] | Oui (« GPU SXM ») [S] | 16 / 256 Go [D, catalogue SkyPilot] | À l'heure [S] | Non relevé | Gratuite [S] | Oui, avec arrêt automatique [D, code] | Oui | Oui (`docker run --gpus all`) [D, code] | **Inconnue** : région vide dans le catalogue, peut-être en rupture [D] | Italie, Suisse, Bulgarie |
| Hyperstack | 3,20 $/h [S] | Oui (« H100 SXM ») [S] | Jusqu'à 24 pCPU / 240 Go [S] | À la minute [S] | 0,10 $/To/h environ [S] | Gratuite [S] | Seulement par Shadeform ou Prime Intellect | Selon l'intermédiaire | Oui (machine virtuelle) | Non relevé | Non indiquée |
| Prime Intellect (agrégateur) | 3,50 $/h affiché sur l'accueil [S] | Selon le fournisseur sous-jacent | Variable | À l'heure [S] | Non relevé | Non relevé | Oui, mais **ni pause ni suppression automatiques** [D, code] | Non par SkyPilot | Variable | Non relevé | Variable |
| Shadeform (agrégateur) | Page de tarifs introuvable (404). Selon des tiers : « même prix que le fournisseur » [T] | Selon le fournisseur | Variable | Non relevé | Non relevé | Non relevé | Oui ; pas de pause [D, code] | Suppression : oui [D] | Variable | Non relevé | Variable |
| Hyperbolic | Page de tarifs introuvable (404). Selon des tiers, 3,19 $/h en août 2026 [T] | Non relevé | Non relevé | Non relevé | Non relevé | Non relevé | Oui, mais ni pause ni suppression automatiques [D, code] | Non par SkyPilot | Non relevé | Non relevé | Non relevé |
| TensorDock (place de marché) | « À partir de 2,25 $/h » [S] | « H100 SXM5 » [S] | Selon l'hôte | Non indiquée | Non relevé | Non relevé | Non | Non | « Docker inclus » [S] | Non relevé | Selon l'hôte |
| OVHcloud | 2,99 $/h (`h100-380`) [S] | **Non indiquée.** Elle est notée « HBM2 », ce qui fait penser à une PCIe [D] | 30 / 380 Go [S] | Taux horaire [S] | Non relevé | Comprise, sauf en Asie [S] | Non | Non | Oui (machine virtuelle) | Non relevé | France |
| Scaleway | **Pas de SXM à une seule carte** : `H100-SXM-2-80G` au minimum [S, API] | 1 carte = `H100-PCIe` [S, API] | 24 / 240 Go (PCIe) [S, API] | Non relevé (page en 403) | Non relevé | Non relevé | Non | Non | Oui (machine virtuelle) | PCIe « scarce » (rare), SXM-2 « scarce » [S, API] | Paris |

Exclus d'office : Cudo (prix « sur devis »), Mithril (enchères de type spot), Paperspace et DigitalOcean (5,95 et 6,74 $/h dans le catalogue SkyPilot du 19/10).

## Tableau B : carte de développement de kernels

| Option | Prix | Hopper ? | Fournisseur | Remarque |
|---|---|---|---|---|
| **L4 Community** | **0,44 $/h** [S] | Non (Ada) : sert à vérifier que le Triton est juste, pas wgmma ni TMA | Runpod | Stock « Low » [S, API] ; en Secure 0,59 $/h, disponible par SkyPilot |
| **H100 PCIe Community** | **1,99 $/h** [S] | Oui | Runpod | **Aucun stock au relevé** [S, API] : à revérifier |
| H100 NVL Community | 2,59 $/h [S] | Oui | Runpod | Stock « Low » [S, API] |
| H100 SXM | 2,16 à 2,67 $/h [S] | Oui, et c'est la même carte que A | Vast.ai | Peut coûter moins cher qu'une PCIe chez Vast (2,47 à 2,85 $/h) [S, API] |
| L4 vérifiée | 0,21 à 0,47 $/h, en CUDA 13 [S, API] | Non | Vast.ai | 8 vCPU / 41 Go pour l'offre à 0,21 $ |
| GH200 | 2,59 $/h à partir du 16/11 [S] | Oui | Lambda | **Écartée** : processeur ARM, et notre image (8,66 Go compressée) n'existe qu'en amd64 [S, registre ghcr.io] ; il faudrait refaire tout l'environnement |
| L4 / L40S | 0,38 € / 0,85 € de l'heure [S] | Non | Seeweb | Disponibilité inconnue |

## L'arrêt automatique sur Runpod (I10)

Lu dans le code de SkyPilot 0.14.1 installé sur le Mac [D] :
- Pour Runpod, SkyPilot déclare **la pause (STOP) non prise en charge**. La **suppression automatique (AUTODOWN) n'est pas dans la liste des refus** (`sky/clouds/runpod.py`).
- Le message « Auto-stop is not supported for Kubernetes and RunPod clusters. Skipping. » (`cloud_vm_ray_backend.py`) n'apparaît que si l'on demande une pause (`down=False`), et seulement pour les contrôleurs de SkyPilot. Pour un cluster ordinaire, une demande de pause échoue avant même la location.
- C'est la machine elle-même qui décide de s'arrêter [S, documentation SkyPilot]. SkyPilot copie la clé Runpod dans le pod (`~/.runpod/config.toml`), ce qui permet au pod de se supprimer seul [D, code].
- **En pratique** : `sky launch --down -i 15` ou `sky autostop --down -i 15` devrait marcher en Runpod **Secure**. **Pas encore testé** : le test à blanc sur un pod CPU prévu en I10 reste nécessaire. Pour Community (hors SkyPilot), seule la minuterie dans le pod protège. Elle doit pouvoir supprimer le pod sans le Mac (`runpodctl remove pod $RUNPOD_POD_ID`) ; qu'une clé soit disponible dans le pod reste **à vérifier**.
- Une piste non testée [D] : SkyPilot lit le type « SECURE » ou « COMMUNITY » directement dans le nom de la machine (`provision/runpod/utils.py`). Ajouter des lignes `1x_H100-SXM_COMMUNITY` au catalogue local donnerait peut-être Community par SkyPilot. Mais c'est du bricolage : SkyPilot réécrit ce catalogue quand il le met à jour.

## Vérifier la variante au démarrage (I15)

- **Runpod** : on loue un type précis (`NVIDIA H100 80GB HBM3`), donc la SXM est garantie [S]. La limite de 700 W et la version du pilote ne le sont pas ; le manifeste de démarrage doit les contrôler. Un filtre de version CUDA à la création existe peut-être : **à vérifier**.
- **Vast.ai** : on voit tout **avant** de louer (`gpu_name`, `gpu_max_power` = 700, `driver_version`, `cuda_max_good`, `inet_down`, `reliability2`, `duration`) [S, API]. Filtre conseillé : `gpu_name="H100 SXM" num_gpus=1 cuda_max_good>=13 cpu_cores_effective>=16 cpu_ram>=64 inet_down>=1000 reliability2>=0.98 verified=true`. Louer avec `vastai` et ce filtre, plutôt que de laisser SkyPilot prendre la première offre.
- **Partout** : CUDA 13 demande un pilote de la branche 580 ou plus récente [D]. Au relevé, une offre Vast de l'Idaho était en CUDA 12.8 : elle aurait échoué.

## Coûts cachés

| Poste | Ordre de grandeur | Étiquette |
|---|---|---|
| Chauffe à chaque séance | Démarrage mesuré à 791 s (13 min) le 22/10 (Gemma, L40S, Nebius), auquel s'ajoutent 3 min de contrôle de santé (I15). Pour environ 15 séances de A, cela fait environ **4 h facturées** | [D, `mesures/P0-nuit-22-10.md`] |
| Machine rejetée par le contrôle de santé | Hypothèse : 1 séance sur 5, soit environ 20 min perdues à chaque fois, **environ 1 h** au total. Aucune donnée pour l'instant | [D, hypothèse] |
| Téléchargement des poids (25 à 35 Go) et de l'image (8,66 Go) | Gratuit chez Runpod [S]. Chez Vast, de 0 à 0,04 $/Go selon l'hôte : pour 15 séances et environ 660 Go, cela fait de 1,7 à 4,4 $ avec un hôte bon marché, jusqu'à **26 $** avec un hôte cher. Il faut filtrer. La durée dépend du débit de l'hôte : de 148 Mbit/s à plus de 5 Gbit/s au relevé, soit de 1 à 30 min pour 30 Go | [S, API ; D, calcul] |
| Volume réseau pour garder les poids | Runpod Secure : 50 Go × 0,07 $ = 3,50 $/mois [S]. Mais il attache la machine à un seul centre de données, ce qui réduit le stock disponible [S], et se lit à 200 à 400 Mo/s [S], soit 1 à 3 min pour 30 Go. **Impossible en Community** [S] | [S ; D] |
| Stockage pendant la pause | Runpod : 0,20 $/Go/mois pour un volume de pod arrêté [S]. Vast : facturé tant que l'instance existe [S]. Il faut donc **supprimer, pas mettre en pause** | [S] |
| TVA | Nebius et Lambda affichent leurs prix hors taxes [S]. Pour les autres, ce n'est pas précisé : la facture peut être plus haute de 20 % | [S ; D] |

## Coût total estimé de la campagne

Hypothèses [D] : 40 h de A ; 20 h de B, de deux façons : **mixte** (15 h de L4 et 5 h de Hopper) ou **tout Hopper** ; disque de 150 Go ; 5 h de chauffe et de rejets sur A, 1,5 h sur B ; environ 15 séances de A. Les robots OpenRouter (environ 14 $, I9) et les 10 $ déjà dépensés ne sont pas comptés.

| | Runpod Community (recommandé) | Vast.ai (secours) | Runpod Secure (par SkyPilot) |
|---|---|---|---|
| A : 40 h | 40 × 2,69 = 107,60 $ | 40 × 2,16 à 2,67 = 86,40 à 106,80 $ | 40 × 3,99 = 159,60 $ |
| B mixte : 15 h de L4 et 5 h de Hopper | 15 × 0,44 + 5 × 1,99 = 16,55 $ | 15 × 0,21 à 0,47 + 5 × 2,16 à 2,67 = 13,98 à 20,45 $ | 15 × 0,59 + 5 × 2,89 = 23,30 $ |
| Stockage | Disque du conteneur, environ 1,40 $ (pas de volume réseau possible) | Disque, de 1,80 à 2,70 $ | Volume réseau de 50 Go pendant 2 mois (7,00 $) et disque (1,40 $) : 8,40 $ |
| Sortie réseau | 0 $ | 1,70 à 4,40 $ (hôtes filtrés) | 0 $ |
| Chauffe et rejets | 5 × 2,69 + 1,5 × 0,44 = 14,10 $ | 11,10 à 14,10 $ | 5 × 3,99 + 1,5 × 0,59 = 20,80 $ |
| **Total, B mixte** | **environ 140 $** | **environ 115 à 148 $** | **environ 212 $** |
| Total, B tout Hopper (20 h) | environ 165 $ | environ 160 à 200 $ | environ 250 $ |

**Lecture** [D] :
- Runpod Community et Vast coûtent à peu près pareil.
- Runpod Community l'emporte sur trois points : la variante est garantie, le prix est stable et le compte existe déjà.
- Vast l'emporte sur deux points : on voit tout avant de louer, et SkyPilot peut l'arrêter seul.
- Runpod Secure ne tient dans les 200 $ que sans B.
- Pour respecter le plafond, B doit rester **mixte** : c'est l'enveloppe fixe pour le kernel proposée en I9.

## Ce qui n'a pas pu être vérifié

- Le **temps de démarrage** chez Runpod et Vast : aucun des deux ne le publie. À mesurer à la première séance.
- La facturation pendant le tirage de l'image chez Runpod (seul Lambda dit ne facturer qu'après les contrôles de santé [S]). On compte donc la chauffe comme facturée.
- Les tarifs officiels de **Scaleway** (page en 403), **Hyperbolic** et **Shadeform** (pages en 404) : seulement des chiffres de tiers, ou rien.
- La disponibilité réelle chez Nebius, Lambda, Verda, Seeweb et Hyperstack : il faut un compte pour la voir.
- Le comportement de `--down` sur Runpod avec notre image : lu dans le code, pas encore testé.
- Le stock Runpod Community vu par l'API : sans filtre, l'API renvoie « Low » à 2,69 $ ; avec le filtre `secureCloud:false`, elle ne renvoie rien. C'est contradictoire ; à confirmer dans la console au moment de louer.

## Sources (relevées le 08/11/2026)

- Runpod : [tarifs](https://www.runpod.io/pricing), [facturation des pods](https://docs.runpod.io/pods/pricing), [volumes réseau](https://docs.runpod.io/storage/network-volumes), [types de cartes](https://docs.runpod.io/references/gpu-types), [Secure et Community](https://docs.runpod.io/pods/overview) ; stock et prix par l'API publique `https://api.runpod.io/graphql` (requête `gpuTypes`, `lowestPrice`, `dataCenters`, sans clé).
- Vast.ai : [tarifs](https://vast.ai/pricing), [facturation](https://docs.vast.ai/documentation/instances/pricing) ; offres par l'API publique `https://console.vast.ai/api/v0/bundles/` (cela change d'une minute à l'autre : deux relevés à quelques minutes d'écart ont donné des offres différentes).
- Lambda : [tarifs](https://lambda.com/pricing) (« effectifs le 16/11/2026 »), [facturation](https://docs.lambda.com/public-cloud/billing/).
- Nebius : [tarifs](https://nebius.com/prices), [facturation à la seconde](https://docs.nebius.com/compute/resources/pricing).
- Verda : [tarifs](https://verda.com/pricing), [facturation](https://docs.verda.com/welcome-to-verda/pricing-and-billing/).
- Scaleway : API publique `https://api.scaleway.com/instance/v1/zones/fr-par-2/products/servers` (et `/availability`) ; [page de tarifs](https://www.scaleway.com/fr/tarifs/gpu/) inaccessible (403).
- OVHcloud : [tarifs Public Cloud](https://www.ovhcloud.com/en/public-cloud/prices/).
- Seeweb : [Cloud Server GPU](https://www.seeweb.it/en/products/cloud-server-gpu).
- Hyperstack : [tarifs](https://www.hyperstack.cloud/gpu-pricing).
- Prime Intellect : [accueil](https://www.primeintellect.ai/) ; TensorDock : [accueil](https://tensordock.com/).
- Tiers, pour Hyperbolic et Shadeform seulement : [Spheron, hausse Hyperbolic](https://www.spheron.network/blog/gpu-price-increase-2026-hyperbolic-h100/), [getdeploying, Shadeform](https://getdeploying.com/shadeform), [computeprices, Shadeform H100](https://computeprices.com/providers/shadeform/gpus/h100).
- SkyPilot 0.14.1 (installé sur le Mac) : `sky/clouds/{runpod,vast,lambda_cloud,nebius,verda,hyperbolic,primeintellect,shadeform,seeweb}.py`, `sky/backends/cloud_vm_ray_backend.py`, `sky/provision/runpod/utils.py`, `sky/provision/vast/utils.py` ; catalogues `~/.sky/catalogs/v8/*/vms.csv` (Runpod au 01/11, les autres au 19/10) ; [liste des clouds pris en charge](https://docs.skypilot.ai/en/latest/getting-started/installation.html), [arrêt automatique](https://docs.skypilot.ai/en/latest/reference/auto-stop.html).
- Image : manifeste public `ghcr.io/amirk-s/agent-sous-charge-gpu:vllm0.32.0-tau96a3ef92` (amd64 seulement, 8,66 Go compressée).
