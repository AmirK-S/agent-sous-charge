# Moonshot : un élève MoE minuscule (19/11/2026)

> Recherche documentaire, rien loué, rien lancé. Mesuré = vient de nos fichiers ou d'une page citée. Hypothèse = raisonnement, marquée comme telle. « Non vérifié » = je n'ai pas trouvé de source.

## 1. Élèves candidats (non chinois)
| Modèle | Actifs / totaux | Licence | Outils | vLLM / SGLang | Contexte | Score agentique publié |
|---|---|---|---|---|---|---|
| [Granite 4.0 H-Tiny](https://huggingface.co/ibm-granite/granite-4.0-h-tiny) (MoE hybride Mamba) | 1B / 7B | Apache 2.0 | oui | vLLM oui ; SGLang non vérifié | 128K | BFCL v3 : 57,65 ; τ non publié |
| [Granite 4.0 H-Small](https://huggingface.co/ibm-granite/granite-4.0-h-small) (hors cible, repère) | 9B / 32B | Apache 2.0 | oui | idem | 128K | BFCL v3 : 64,69 |
| [LFM2-8B-A1B](https://huggingface.co/LiquidAI/LFM2-8B-A1B) | 1,5B / 8,3B | LFM Open License v1.0 (à faire relire) | oui | vLLM oui, SGLang oui | 32 768 | aucun ; IFEval 77,6 |
| [OLMoE-1B-7B Instruct](https://huggingface.co/allenai/OLMoE-1B-7B-0125-Instruct) | 1B / 7B (actifs déduits du nom) | Apache 2.0 (données Gemma) | non documenté | non vérifié | non indiqué | aucun ; IFEval 66,4 |
| [Gemma 4 E2B / E4B](https://huggingface.co/blog/gemma4) (denses, « effectifs ») | 2,3B / 5,1B ; 4,5B / 8B | Apache 2.0 | oui | déjà servi par nous ; SGLang : [recette](https://github.com/sgl-project/sglang/blob/main/docs/cookbook/autoregressive/Google/Gemma4.mdx) | 128K | **τ² : 24,5 % (E2B), 42,2 % (E4B)**, contre 68,2 % (26B-A4B) et 76,9 % (31B) |
| [Ministral 3 3B](https://huggingface.co/mistralai/Ministral-3-3B-Instruct-2512) (dense) | 3,4B + 0,4B vision | Apache 2.0 | oui | vLLM ≥ 0.12 | 256K | aucun agentique |
| [SmolLM3-3B](https://huggingface.co/HuggingFaceTB/SmolLM3-3B) (dense) | 3B | Apache 2.0 | oui | vLLM oui, SGLang oui | 64K, 128K par YARN | BFCL 92,3 annoncé (chiffre de la fiche, à prendre avec prudence) |
| [Llama 3.2 1B / 3B](https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct) (denses) | 1B ; 3B | licence Llama 3.2 (non libre) | oui | non vérifié | 128K | BFCL v2 : 25,7 (1B) ; 67,0 (3B) |

Lecture : les seuls vrais MoE à ≈ 1B actif sont Granite 4 H-Tiny, LFM2-8B-A1B et OLMoE. Aucun n'a de score τ ni τ² publié. Le seul repère τ² de petits modèles est Gemma 4 : E2B et E4B perdent 26 à 44 points contre notre 26B, avant toute distillation. Phi : non examiné.

## 2. Ce que d'autres ont mesuré (distillation sur traces avec outils)
- [Tiny Aya 3,35B, LoRA](https://github.com/Sno3mahn/agentic-distillation-tau2-retail) : 370 trajectoires réussies d'un professeur API (59 tâches), τ² retail, 40 tâches de test × 3 essais : pass^1 **2,5 % → 40,0 %** (professeur 89,2 %), mais pass^3 10 % contre 72,5 %. Le fiabilité est l'écart principal. Une seule page de hackathon, à prendre comme un indice.
- [Qwen3-4B SFT](https://huggingface.co/Jarrodbarnes/Qwen3-4B-tau2-sft1) (chinois, donc seulement un ordre de grandeur) : 0,40 de pass@1 sur 100 tâches τ² (airline 0,20, retail 0,60, telecom 0,30), fiche à un seul essai.
- Je n'ai trouvé aucun article revu qui distille sous 4B sur τ-bench avec un chiffre propre.
- **Notre mesure** ([distillation 17/11](../mesures/distillation-26b-17-11.md)) : 2 584 conversations gardées (14 023 réponses, 17,7 M tokens), LoRA, ≈ 14 $ : 26B 315/360 → 340/360 (31B : 345). Mais l'écart de départ était de 30 points, pas 60.

## 3. Gain de capacité attendu (hypothèses, sauf mention)
- Mesuré : le 26B FP8 plafonne à 535-615/min, limité par le calcul ([atelier 19/11](../mesures/atelier-xn-19-11.md)) ; les réglages vLLM sont presque à bout.
- Calcul par jeton ∝ paramètres actifs : 4B → 1B donne jusqu'à ×4 sur les multiplications de poids. Mais l'attention et le cache KV (prompts longs de base de connaissances), le routage, le préremplissage et le coût CPU du moteur ne baissent pas à ce rythme. Hypothèse : **×1,5 à ×3 de capacité** pour un 1B actif, centre ≈ ×2 ; ×10 n'est pas crédible sur une seule carte sans changer d'autres goulots.
- 4 bits : il réduit les octets lus, pas le calcul ; sur une carte limitée par le calcul, gain attendu faible (+0 à +20 %, hypothèse de Sol, non mesurée).
- Brouillonneur entraîné : +0 à +15 % à trois propositions (acceptation actuelle 73,5 %).
- Gemma E4B (4,5B effectif, dense) ne baisse presque pas le calcul : à écarter comme levier de capacité.

## 4. Plan chiffré (H100 ≈ 1,75 $/h ; hypothèses à recalibrer)
| Étape | Bas | Haut |
|---|---|---|
| **Go / no go** : LoRA de Granite 4 H-Tiny et LFM2 sur nos 2 584 conversations existantes (≈ 1,5 h chacun), débit rejoué sur le trafic existant (1 h), qualité sur les 18 tâches réservées et le crédit W2 (robots ≈ 2 $) | 8 $ | 14 $ |
| Tâches neuves (nos 116 255 conversations = 90 tâches répétées) : 500 à 2 000 tâches synthétiques, validées | 5 $ | 20 $ |
| Traces du 31B (3 400 conversations ≈ 1 h de carte + 2 $ de robots au 17/11) : 10 000 à 30 000 conversations | 10 $ | 30 $ |
| Entraînement (40 à 150 M tokens, 8 à 15 k tok/s supposés, reprises comprises) | 12 $ | 40 $ |
| Brouillonneur sur notre trafic | 5 $ | 15 $ |
| Contrôle qualité (3 passes dév. × 4) et mesure de plafond | 12 $ | 30 $ |
| **Total** | **≈ 52 $** | **≈ 150 $** |

**Porte go / no go (≤ 14 $)** : continuer seulement si, avec les seules traces existantes, un candidat atteint au moins 310/360 (cible finale ≥ 331, règle de qualité) et au moins ×1,8 de débit au rejeu. Sinon on s'arrête, pour ≈ 10 $. L'estimation de Sol (84 à 252 $) était plus prudente ; je retiens 52 à 150 $ seulement si la porte passe.

## 5. Risque principal et élimination rapide
**La qualité ne tient pas** : un élève à 1B actif perd la lecture fine de la politique et de la base de connaissances (le crédit W2 est déjà notre point faible, 51/60), et la fiabilité chute (Tiny Aya : pass^3 10 %). Un élève rapide mais hors règle ne vaut rien.
Élimination : la porte ci-dessus, en jouant d'abord W2 et W1 et les tâches jamais vues. Deuxième risque, le gain réel inférieur au ×1,8 : le mesurer au rejeu avant tout entraînement long (poids d'origine, qualité sans importance pour cette mesure).
