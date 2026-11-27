# Location commune du 21/11/2026 : porte 0 du moonshot (échec) et épinglage de la jonction (le mécanisme tient)

> Exploratoire : rejeu sans robots du trafic de développement, mode moteur ; la qualité n'est pas mesurée. Page de dépense
> `pod/page-depense-porte0-epinglage.md` (trois relectures de Sol, la dernière « louable »), grilles
> `pod/atelier/grilles/porte0-moonshot.yaml`, `porte0-granite-mns256.yaml` (ajoutée en séance) et `epinglage-jonction.yaml`.
> Archive : `~/.cache/agent-sous-charge/seances/porte0-epinglage-20261121-0237.finale/` (215 Mo, SHA-256 vérifié,
> `…-copie-verifiee.json`), archivée dans `archives/seances/`. Heures de Paris.

## 1. En une ligne
**Porte 0 : échec.** Granite 4.0 H-Tiny et LFM2-8B-A1B, servis bruts par vLLM 0.32, saturent dès 837/min, quand le 26B tient
535/min sur la même carte ; il fallait 963. **Épinglage : le mécanisme tient.** À 615/min, les trois passages témoins ont
118, 60 et 68 s de chute du cache, les deux passages épinglés 0 et 0, et tiennent (1er token p99 ≈ 0,5 s contre 0,72 à 2,17 s).
Deux paires sur deux : un criblage, pas une confirmation de capacité. **6,90 $** (crédit Vast 13,40 → 6,50 $), machine
détruite d'elle-même après la preuve de copie, vérifiée par l'API. Projet **≈ 355 $** (oui d'Amir : ≈ 355 $).

## 2. La location
Vast 61733524, hôte 154060 (Japon, 1 carte sur 8), 1,5933 $/h, du 21/11 2 h 37 à 6 h 58 (4 h 21). Test de chaleur avant
l'installation (200 s de produit matriciel bf16) : 63 °C, 700 W, raison 0x4 seule : sain. Atelier ouvert en 20 min, pilote
automatique 5 min après (`AUTO_SCRIPT=pod/atelier/porte0-epinglage.sh`), fermeture à l'échéance du budget (7 $ de location).

## 3. Porte 0
Conversion du rejeu sur la machine (contrôle bloquant, recoupement par transformers 40/40 sur le rendu, les jetons et les
réponses) : Granite préfixe commun 6 792 jetons (Gemma 6 123), réponses × 0,977 ; LFM2 préfixe 6 521, réponses × 0,819.

| Essai (2 instances sous MPS) | Débit | Verdict | Jetons émis par pas | Puissance moyenne | Hits du cache de préfixe |
|---|---|---|---|---|---|
| 26B, témoin d'ouverture (FP8, MTP 3) | 535 | tenu (tour p95 4,76 s, 1er token p99 0,435 s) | 78,4 | 584 W | 93,7 % |
| 26B, témoin de clôture | 535 | tenu (4,76 s, 0,411 s) | — | 588 W | — |
| Granite BF16, MNS 64 | 963 | saturé | 62,2 (plafonné par MNS 64) | 345 W | 92,6 % |
| Granite BF16, MNS 64 | 837 | saturé | 62,1 | 344 W | 92,6 % |
| Granite BF16, MNS 256, MBT 8192 (ajouté en séance) | 963 | saturé | 60,0 | 452 W | 91,6 % |
| LFM2 BF16, MNS 64 | 963 | saturé | 34,5 | 396 W | 97,7 % |
| LFM2 BF16, MNS 64 | 837 | saturé | 32,0 | 407 W | 97,6 % |

Lecture :
- **Verdict écrit avant** (`verdict_porte0`) : un saturé à 963 ou en dessous fait échouer ; le témoin du 26B a tenu à
  l'ouverture et à la clôture, l'échec est donc prononcé pour les deux candidats.
- **Ce n'est pas la carte qui limite les candidats** : saturés, ils tirent 345 à 450 W, contre ≈ 590 W pour le 26B qui tient.
  Le goulot est dans le service des hybrides par vLLM 0.32 sous MPS (peu de conversations par pas, pas lents pour Granite :
  67 ms à MNS 64), pas dans leur calcul. Le cache de préfixe marche (« align », blocs de 400 jetons pour Granite).
- L'alerte du témoin (jetons par ms + 9,8 % à l'ouverture, − 12 % à la clôture) dit que la machine n'est pas celle de la
  référence ; elle ne change pas l'échec (marge demandée ×1,8, candidats saturés en dessous de ×1,6).
- **Ce qui reste ouvert** (non joué, outillé) : une instance sans MPS, une version plus récente de vLLM. Le moonshot est mis en
  pause : le reprendre demanderait d'abord de comprendre le goulot du service, gratuitement sur l'archive (durée par pas,
  processeur par fil, file).

## 4. Épinglage de la jonction (615/min, graine 7310311, chauffe 360 s, fenêtre 300 s)
| Passage | Verdict | Chute du cache | Tour p95 | 1er token p99 | Contrôles (jonction, vidage) |
|---|---|---|---|---|---|
| 1 T (compteurs seuls) | saturé | 118 s | 6,242 s | 2,17 s | oui / oui |
| 2 E (épinglé) | **tenu** | **0 s** | 5,351 s | 0,532 s | oui / oui |
| 3 E | **tenu** | **0 s** | 5,296 s | 0,485 s | oui / oui |
| 4 T | tenu | 60 s | 5,433 s | 0,72 s | oui / oui |
| 5 T | tenu | 68 s | 5,366 s | 0,744 s | oui / oui |
| 6 E | non joué : 23 min restantes, il en faut 25 | | | | |

- Verdict de l'outil : 2 gains sur 2 paires, exploratoire (criblage du mécanisme, ni capacité ni qualité). Les critères
  écrits avant (`banc/epinglage-jonction-20-11.md` § 8) : épinglage effectif à chaque E, chute E ≤ 30 % de T (0 contre
  246 s), tour p95 E pas plus haut que T (5,30 à 5,35 contre 5,37 à 6,24 s) : tenus.
- Le simulateur prédisait 222 → 19 s ; mesuré 246 → 0 s sur les fenêtres jouées.
- Puissance identique (≈ 620 à 630 W) : l'épinglage ne coûte pas de calcul.

## 5. Ce que ça change
- Le levier de la jonction est le premier gain réel depuis le 19/11 : 615/min passe de « au bord » à « tenu avec marge »
  sur les passages épinglés. Prochaine étape : un plafond avec l'épinglage dans la base (615, puis au-dessus), A/B/B/A à la
  fin, puis l'intégrer à la mesure officielle v10.
- Le moonshot est en pause (porte 0 échouée tel que servi) ; ≈ 3 $ de la location lui reviennent.
