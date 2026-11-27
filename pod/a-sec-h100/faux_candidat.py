"""À sec (porte 0 du moonshot) : un faux dépôt de candidat, au format de son dépôt Hugging Face, là où `hf download` l'aurait
mis (le faux `hf` ne télécharge rien) : config.json (l'architecture de charge.x30 CANDIDATS), chat_template.jinja (le gabarit
RÉEL, celui des tests : charge/tests/donnees/), tokenizer_config.json (bos et eos de l'API), un tokenizer.json BPE entraîné
ici sur le texte du rejeu de la répétition (décodé par le tokenizer de Gemma du Mac : FAUX_CORPUS, GEMMA_TOKENIZER), avec les
jetons spéciaux du format ; ainsi les rapports de jetons restent plausibles et le contrôle bloquant de la conversion joue
pour de vrai. Aucun poids (un safetensors vide).

  python pod/a-sec-h100/faux_candidat.py <candidat> <dossier de l'instantané>
"""
from __future__ import annotations

import json
import os
import sys

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, DEPOT)
from charge import x30  # noqa: E402

SPECIAUX = {"granite-4.0-h-tiny": ["<|start_of_role|>", "<|end_of_role|>", "<|end_of_text|>", "<|unk|>", "<|pad|>"],
            "lfm2-8b-a1b": ["<|startoftext|>", "<|im_start|>", "<|im_end|>", "<|pad|>", "<|tool_call_start|>", "<|tool_call_end|>",
                            "<|tool_list_start|>", "<|tool_list_end|>", "<|tool_response_start|>", "<|tool_response_end|>"]}
BOS_EOS = {"granite-4.0-h-tiny": ("<|end_of_text|>", "<|end_of_text|>"), "lfm2-8b-a1b": ("<|startoftext|>", "<|im_end|>")}


def corpus(n_appels: int = 300) -> list[str]:
    """Le texte des premiers appels du rejeu de la répétition (prompts et réponses), décodé par le tokenizer de Gemma."""
    from tokenizers import Tokenizer
    src = os.environ.get("FAUX_CORPUS", "")
    tg = os.environ.get("GEMMA_TOKENIZER", "")
    if not (src and tg and os.path.exists(src) and os.path.exists(os.path.join(tg, "tokenizer.json"))):
        return ["Consignes communes de la banque. Bonjour, quel est mon solde ?"] * 10
    tk = Tokenizer.from_file(os.path.join(tg, "tokenizer.json"))
    out, vus = [], set()
    with open(src) as f:
        f.readline()
        for k, l in enumerate(f):
            if k >= n_appels:
                break
            a = json.loads(l)
            for ids in (a["prompt_token_ids"][-3000:], a["token_ids"]):
                t = tk.decode(ids, skip_special_tokens=False)
                if t not in vus:
                    vus.add(t)
                    out.append(t)
    return out


def main(nom: str, snap: str) -> int:
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    d = x30.CANDIDATS[nom]
    os.makedirs(snap, exist_ok=True)
    json.dump({"architectures": [d["architecture"]], "model_type": d["model_type"], "faux": "répétition à sec"},
              open(os.path.join(snap, "config.json"), "w"))
    g = os.path.join(DEPOT, "charge", "tests", "donnees", f"gabarit-{nom}.jinja")
    open(os.path.join(snap, "chat_template.jinja"), "wb").write(open(g, "rb").read())
    bos, eos = BOS_EOS[nom]
    json.dump({"bos_token": bos, "eos_token": eos}, open(os.path.join(snap, "tokenizer_config.json"), "w"))
    tk = Tokenizer(models.BPE())
    tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tk.decoder = decoders.ByteLevel()
    # les chiffres et les lettres d'un jeton chacun (le sel du rejeu)
    tr = trainers.BpeTrainer(vocab_size=24000, special_tokens=SPECIAUX[nom], initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
                             show_progress=False)
    tk.train_from_iterator(corpus(), tr)
    tk.save(os.path.join(snap, "tokenizer.json"))
    open(os.path.join(snap, "model.safetensors"), "wb").close()
    print(f"faux dépôt {nom} : {snap} ({tk.get_vocab_size()} jetons)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
