# Brainstorm « au-delà » — Agent sous charge, 16/11/2026 au soir

Dépôt : <DEPOT> (lecture seule pour toi). À lire en priorité :
CLAUDE.md, HISTORIQUE.md (§ 4 : l'escalier des réglages, tout ce qui a été mesuré), mesures/campagne-h100-16-11.md,
banc/revue-codex-16-11.md (une première revue critique), banc/analyse-26b/ (pertes de qualité du 26B),
mcp_banque/banque/variante.py, mcp_banque/banque/agent.py, banc/PROTOCOLE.md (règles de mesure), pod/servir-gemma.sh,
pod/servir-gemma26.sh. Tu ne loues rien, ne modifies rien, ne pousses rien.

## La question
Combien de clients/h un agent bancaire (Gemma 4, 17 outils MCP, 6 scénarios : sécurité de carte, plafonds,
contestations, fraude, crédit) sert sur UNE H100 SXM 80 Go louée, en restant dans la règle de qualité du banc (au plus
3 points de réussite perdus contre la référence) et dans les délais (tour p95 < 10 s, 1er token p99 < 2 s), avec des
clients simulés par IA qui raccrochent après 30 s. Cible : une vidéo pour CTO. Amir veut le maximum absolu, « homerun ».

## Ce qui est mesuré (officiel, tâches de test, robots en direct)
- Référence (vLLM 0.32 bien réglé, 31B BF16, 4 096 × 32) : 1 382 et 1 385 clients/h sur deux machines.
- Meilleure pile 31B : 10 495 clients/h (×7,6). Pile : poids FP8, cache BF16, gabarit des outils figés en tête du
  prompt (préfixe partagé de 5 578 tokens), cache KV sur l'hôte 400 Gio (connecteur simple, correctif de priorité),
  rétention du préfixe 32, MTP 3 tokens (acceptation ~81 %, 3,4 tokens/pas), 64 séquences, morceaux de
  préremplissage de 512, seuil long 256, place GPU 0,97. Qualité 327/360 contre 333/360 pour la référence.
- Ce qui limite la finale : le préremplissage. Par appel : ~6 278 tokens d'entrée dont ~241 neufs, ~51 générés ;
  ~6,6 appels par conversation ; ~5 000–5 700 tokens neufs/s ; 22–41 requêtes en cours sur 64, 80–150 en attente
  au-delà du genou ; cache KV de la carte 37–65 %, pas de préemption.
- Rejeu (non officiel) : Gemma 4 26B-A4B (MoE, 4 B actifs), deux instances sur la même H100 : au moins 22 200
  clients/h (×13 à ×17), mais qualité 297/360 contre 331/360 (−9,4 points, hors règle). Pertes : règles mal
  appliquées (refus d'outil sans nouvel essai, lectures obligatoires sautées, cas de refus/transfert ignorés, fraude W1
  surtout), pas de panne de format.
- Rejeté ou neutre : FP8 du cache KV (−13 %), agent allégé seul sur 31B (+11–16 % de débit, qualité non mesurée
  sur 4 passages), cascade d'attention (retirée de vLLM 0.32), MTP 4 et morceaux de 256 (non tranchés, essais saturés).

## Le plan actuel (« homerun »)
26B-A4B ×2 instances + agent allégé (sorties d'outils compactes, lectures parallèles, calculs déterministes faits par
les outils) + bloc de consignes « rigueur » tiré des pertes (réessayer après refus d'outil, lectures obligatoires
avant écriture, cas de refus/transfert vérifiés, attendre la réponse du client quand le règlement le demande),
testé d'abord par API sur les tâches de développement ; repli : le 31B vérifie seulement les écritures risquées.
Revue Codex : 31B plafonné vers 12 000–16 000/h ; pistes GEMM FP8 adaptés (+5–15 %), spéculation hybride
suffixe+MTP (0–9 %), ordonnanceur (0–5 %), FP8 KV réparé (0–10 %).

## Ce qu'on te demande
Réfléchis librement et à fond, y compris aux méthodes ésotériques ou de recherche, pour aller PLUS LOIN que ce plan,
toujours sur UNE H100 et dans la règle de qualité. Pense au système entier : modèle(s), moteur, noyaux, ordonnancement,
cache, prompt, outils, architecture de l'agent, nombre d'appels, sorties, routage, spéculation, quantification,
distillation ou réglage fin (même coûteux), compilation, mémoire hôte, et aussi les failles de méthode qui fausseraient
le chiffre. Pour chaque idée : le mécanisme en deux phrases, le gain plausible chiffré et pourquoi (avec un calcul
d'ordre de grandeur sur nos chiffres quand c'est possible), le risque qualité, le coût de mesure (GPU ~1,8 $/h ; robots
~0,3 $ pour 1 000 conversations ; budget restant ~25–45 $), si c'est faisable dans vLLM 0.32 / SGLang / autre, et si
c'est « légitime » (un CTO l'accepterait-il, ou est-ce de la triche ?). Classe tout. Termine par : le montage
« plafond théorique » que tu viserais, son chiffre estimé en clients/h, et les 3 premières expériences à lancer.
Réponds en français simple, 120 lignes au plus.
