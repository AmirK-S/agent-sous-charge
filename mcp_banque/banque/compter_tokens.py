"""Compte les tokens du règlement, des consignes et des schémas d'outils, en français et en anglais, avec les
tokenizers de Mistral Small 3.2 (tekken, via mistral_common, comme vLLM en mode mistral) et de Gemma 4 31B
(tokenizer.json et gabarit de chat du dépôt). Tokenizers seuls, jamais les poids.

Usage : ~/.cache/agent-sous-charge/venv-tokenizers/bin/python mcp_banque/banque/compter_tokens.py
(après `python -m mcp_banque.banque.schemas` dans le venv τ²). Écrit `banc/mesures-tokens/tokens.json`.
"""
import json
from datetime import date
from pathlib import Path

import jinja2
from mistral_common.protocol.instruct.messages import SystemMessage, UserMessage
from mistral_common.protocol.instruct.request import ChatCompletionRequest
from mistral_common.protocol.instruct.tool_calls import Function, Tool
from mistral_common.tokens.tokenizers.mistral import MistralTokenizer
from tokenizers import Tokenizer

CACHE = Path.home() / ".cache" / "agent-sous-charge" / "tokenizers"
DOSSIER = Path(__file__).resolve().parents[2] / "banc" / "mesures-tokens"


def mistral():
    tok = MistralTokenizer.from_file(str(CACHE / "mistral-small-3.2" / "tekken.json"))
    brut = tok.instruct_tokenizer.tokenizer

    def texte(s: str) -> int:
        return len(brut.encode(s, bos=False, eos=False))

    def conversation(systeme: str, outils: list, message: str) -> tuple[int, str]:
        req = ChatCompletionRequest(
            messages=[SystemMessage(content=systeme), UserMessage(content=message)],
            tools=[Tool(function=Function(name=o["function"]["name"], description=o["function"]["description"],
                                          parameters=o["function"]["parameters"])) for o in outils] or None)
        r = tok.encode_chat_completion(req)
        return len(r.tokens), r.text
    return texte, conversation


def gemma():
    tok = Tokenizer.from_file(str(CACHE / "gemma-4-31b" / "tokenizer.json"))
    gabarit = (CACHE / "gemma-4-31b" / "chat_template.jinja").read_text(encoding="utf-8")
    env = jinja2.Environment(trim_blocks=False, lstrip_blocks=False)
    env.globals["raise_exception"] = lambda m: (_ for _ in ()).throw(ValueError(m))
    env.globals["strftime_now"] = lambda f: date(2026, 11, 13).strftime(f)
    env.filters["tojson"] = lambda x, indent=None, ensure_ascii=False: json.dumps(x, indent=indent, ensure_ascii=ensure_ascii)
    t = env.from_string(gabarit)

    def texte(s: str) -> int:
        return len(tok.encode(s, add_special_tokens=False).ids)

    def conversation(systeme: str, outils: list, message: str) -> tuple[int, str]:
        rendu = t.render(messages=[{"role": "system", "content": systeme}, {"role": "user", "content": message}],
                         tools=outils or None, add_generation_prompt=True, bos_token="<bos>", enable_thinking=False)
        return len(tok.encode(rendu, add_special_tokens=False).ids), rendu
    return texte, conversation


def longs() -> None:
    """Tokens du règlement naturel et des règlements longs (fr), et du premier appel complet avec chacun."""
    ici = Path(__file__).parent
    e = json.loads((DOSSIER / "entree.json").read_text(encoding="utf-8"))["fr"]
    res = {}
    for nom, (texte, conv) in {"mistral-small-3.2": mistral(), "gemma-4-31b": gemma()}.items():
        res[nom] = {}
        for variante in ["naturel", "x2", "x4", "36k"]:
            f = ici / ("reglement.md" if variante == "naturel" else f"reglement-{variante}.md")
            if not f.exists():
                continue
            reg = f.read_text(encoding="utf-8").strip()
            systeme = e["systeme"].replace(e["reglement"], reg)
            total, _ = conv(systeme, e["outils"], e["premier_message"])
            res[nom][variante] = {"reglement": texte(reg), "premier_appel_total": total}
    (DOSSIER / "tokens-longs.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def main() -> None:
    import sys
    if "--longs" in sys.argv:
        return longs()
    e = json.loads((DOSSIER / "entree.json").read_text(encoding="utf-8"))
    res = {"max_tokens_agent": e["max_tokens"]}
    rendus = {}
    for nom, (texte, conv) in {"mistral-small-3.2": mistral(), "gemma-4-31b": gemma()}.items():
        res[nom] = {}
        for langue in ("fr", "en"):
            d = e[langue]
            outils_json = json.dumps(d["outils"], ensure_ascii=False)
            avec, rendu = conv(d["systeme"], d["outils"], d["premier_message"])
            sans, _ = conv(d["systeme"], [], d["premier_message"])
            res[nom][langue] = {
                "reglement": texte(d["reglement"]),
                "consignes": texte(d["consignes"]),
                "bloc_session": texte(d["session"]),
                "systeme_complet": texte(d["systeme"]),
                "schemas_outils_json": texte(outils_json),
                "schemas_outils_dans_le_gabarit": avec - sans,
                "premier_appel_total": avec,
            }
            rendus[f"{nom}-{langue}"] = rendu
        fr, en = res[nom]["fr"], res[nom]["en"]
        res[nom]["surcout_francais_reglement"] = round(fr["reglement"] / en["reglement"] - 1, 3)
        res[nom]["surcout_francais_premier_appel"] = round(fr["premier_appel_total"] / en["premier_appel_total"] - 1, 3)
    # où le gabarit de chat place-t-il les outils ? (le préfixe commun en dépend)
    for k, r in rendus.items():
        i_outils = max(r.find("[AVAILABLE_TOOLS]"), r.find("<|tool>"), r.find("declaration:"))
        i_sys = r.find("Règlement du service client") if "fr" in k else r.find("Aubépine Bank customer service policy")
        i_user = max(r.rfind("[INST]"), r.rfind("<|turn>user"))
        res.setdefault("placement_outils", {})[k] = ("avant le message système" if 0 <= i_outils < i_sys else
                                                   "entre le système et le dernier message client" if i_outils < i_user else
                                                   "dans le dernier message client" if i_outils > i_user else "inconnu")
    (DOSSIER / "tokens.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (DOSSIER / "rendu-mistral-fr.txt").write_text(rendus["mistral-small-3.2-fr"], encoding="utf-8")
    (DOSSIER / "rendu-gemma-fr.txt").write_text(rendus["gemma-4-31b-fr"], encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
