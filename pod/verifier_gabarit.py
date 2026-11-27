"""Preuve à sec de la marche E3 n°1, « le gabarit qui fige les outils dans le préfixe ».

Rend chaque requête de conversations enregistrées (sortie de `pod/exporter_conversations.py`) en tokens, avec les
vrais tokenizers, **avant** (gabarit officiel) et **après** (outils figés), et mesure :
  - le préfixe commun entre deux conversations (premier appel de chacune) : ce que le cache du préfixe partage ;
  - entre deux appels successifs d'une conversation, ce que le cache garde, et donc les tokens recalculés,
    séparés en « même tour » (après un résultat d'outil) et « tour suivant » (après un message du client).
Un appel j+1 réutilise le prompt de l'appel j s'il le prolonge, plus les tokens que le modèle a générés à l'appel
j (comptés par l'API à l'essai à sec) ; tout ce qui suit le premier écart est recalculé.

Rendus :
  - local (sur le Mac, venv des tokenizers) : Mistral par mistral_common (le chemin de vLLM en mode `mistral`),
    avec `pod/gabarit_outils` pour l'« après » ; Gemma par le gabarit Jinja (`pod/tool_chat_template_gemma4.jinja`
    puis `..._outils_figes.jinja`) et `tokenizer.json`. Les tokenizers viennent de ~/.cache/agent-sous-charge/tokenizers.
  - `--url` (sur le pod) : le point `/tokenize` du serveur vLLM lancé, avec les mêmes messages et outils ; c'est le
    vrai chemin du serveur (greffon compris). Un seul modèle et un seul gabarit à la fois.

  ~/.cache/agent-sous-charge/venv-tokenizers/bin/python -I pod/verifier_gabarit.py <conversations.json> [--sortie r.json]
  python pod/verifier_gabarit.py <conversations.json> --url http://127.0.0.1:8000 --modele <id> --etiquette apres
  ~/.cache/agent-sous-charge/venv-tokenizers/bin/python -I pod/verifier_gabarit.py --captures <requetes.jsonl>
    (requêtes réellement envoyées par l'agent, capturées par pod/proxy_capture.py pendant la répétition à sec)
Code de sortie : 0 si, après, le préfixe commun couvre consignes + règlement + outils et si plus rien n'est
recalculé entre deux tours au-delà du neuf (tolérance : `--tolerance` tokens, 8 par défaut).
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import pathlib
import statistics as st
import sys
import urllib.request
from datetime import date

ICI = pathlib.Path(__file__).resolve().parent
CACHE = pathlib.Path.home() / ".cache/agent-sous-charge/tokenizers"


def commun(a: list[int], b: list[int]) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


# ---------------------------------------------------------------- rendus
def rendu_mistral(apres: bool):
    from mistral_common.protocol.instruct.request import ChatCompletionRequest
    from mistral_common.tokens.tokenizers.mistral import MistralTokenizer
    if apres:
        sys.path.insert(0, str(ICI / "gabarit_outils"))
        import gabarit_outils
        gabarit_outils.activer(force=True)
    tok = MistralTokenizer.from_file(str(CACHE / "mistral-small-3.2" / "tekken.json"))

    def rendre(messages, outils):
        msgs = copy.deepcopy(messages)
        for m in msgs:   # comme vLLM (`truncate_tool_call_ids`, vllm/tokenizers/mistral.py) : 9 derniers caractères
            for tc in m.get("tool_calls") or []:
                tc["id"] = tc["id"][-9:]
            if m.get("role") == "tool" and m.get("tool_call_id"):
                m["tool_call_id"] = m["tool_call_id"][-9:]
        req = ChatCompletionRequest.from_openai(messages=msgs, tools=copy.deepcopy(outils))
        return tok.encode_chat_completion(req).tokens
    return rendre


def rendu_gemma(apres: bool):
    import jinja2.ext
    import jinja2.sandbox
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(CACHE / "gemma-4-31b" / "tokenizer.json"))
    nom = "tool_chat_template_gemma4_outils_figes.jinja" if apres else "tool_chat_template_gemma4.jinja"
    # Comme transformers (que vLLM appelle pour un gabarit Jinja) : bac à sable, trim_blocks, lstrip_blocks, loopcontrols.
    env = jinja2.sandbox.ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True,
                                                       extensions=[jinja2.ext.loopcontrols])
    env.globals["raise_exception"] = lambda m: (_ for _ in ()).throw(ValueError(m))
    env.globals["strftime_now"] = lambda f: date(2026, 11, 13).strftime(f)
    env.filters["tojson"] = lambda x, indent=None, ensure_ascii=False, **_: json.dumps(x, indent=indent, ensure_ascii=ensure_ascii)
    t = env.from_string((ICI / nom).read_text(encoding="utf-8"))

    def rendre(messages, outils):
        msgs = copy.deepcopy(messages)
        for m in msgs:                      # vLLM passe les arguments des appels en dictionnaire aux gabarits Jinja
            for tc in m.get("tool_calls") or []:
                if isinstance(tc["function"]["arguments"], str):
                    tc["function"]["arguments"] = json.loads(tc["function"]["arguments"])
        texte = t.render(messages=msgs, tools=outils, add_generation_prompt=True, bos_token="<bos>", enable_thinking=False)
        return tok.encode(texte, add_special_tokens=False).ids
    return rendre


def rendu_url(url: str, modele: str):
    def rendre(messages, outils):
        corps = json.dumps({"model": modele, "messages": messages, "tools": outils, "add_generation_prompt": True}).encode()
        req = urllib.request.Request(url.rstrip("/") + "/tokenize", data=corps, headers={"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(req, timeout=60))["tokens"]
    return rendre


# ---------------------------------------------------------------- mesure
def mesurer(conversations, outils, rendre) -> dict:
    premiers, paires = [], []
    for c in conversations:
        msgs = c["messages"]
        prompts = [rendre(msgs[:a["indice"]], outils) for a in c["appels"]]  # `indice` : place du message de l'agent
        premiers.append(prompts[0])
        for j in range(len(prompts) - 1):
            a, b = prompts[j], prompts[j + 1]
            g = c["appels"][j]["generes"]
            k = commun(a, b)
            garde = min(len(b), k + g) if k == len(a) else k
            entre = msgs[c["appels"][j]["indice"] + 1:c["appels"][j + 1]["indice"]]
            tour = "suivant" if any(m["role"] == "user" for m in entre) else "meme"
            neuf = max(0, len(b) - len(a) - g)
            paires.append({"conv": c["task_id"], "tour": tour, "garde": garde, "recalcule": len(b) - garde,
                           "neuf": neuf, "en_plus": len(b) - garde - neuf, "prompt": len(b)})
    croises = [commun(x, y) for x, y in itertools.combinations(premiers, 2)]
    r = {"conversations": len(conversations), "premier_appel_median": st.median(len(p) for p in premiers),
         "commun_entre_conversations": {"min": min(croises), "median": st.median(croises), "max": max(croises)}}
    for t in ("meme", "suivant"):
        ps = [p for p in paires if p["tour"] == t]
        r[f"tour_{t}"] = {"paires": len(ps), "recalcules_moyen": round(st.mean(p["recalcule"] for p in ps), 1),
                          "neufs_moyen": round(st.mean(p["neuf"] for p in ps), 1),
                          "en_plus_moyen": round(st.mean(p["en_plus"] for p in ps), 1),
                          "en_plus_max": max(p["en_plus"] for p in ps)}
    # Tokens à préremplir par conversation : la partie du 1er appel non partagée avec les autres + les recalculs.
    partage = r["commun_entre_conversations"]["min"]
    par_conv = {}
    for c, p in zip(conversations, premiers):
        par_conv[c["task_id"]] = len(p) - partage + sum(q["recalcule"] for q in paires if q["conv"] == c["task_id"])
    r["prefill_par_conversation_moyen"] = round(st.mean(par_conv.values()), 0)
    return r


def depuis_captures(chemin: str) -> dict:
    """Regroupe les requêtes capturées par conversation (même message système, qui porte le bloc client unique),
    dans l'ordre d'envoi ; chaque requête doit prolonger la précédente (sinon c'est l'agent qui a changé l'historique)."""
    reqs = [json.loads(l) for l in pathlib.Path(chemin).read_text().splitlines() if l.strip()]
    par_conv: dict[str, list] = {}
    for r in sorted(reqs, key=lambda r: r["t"]):
        par_conv.setdefault(r["messages"][0]["content"], []).append(r)
    convs = []
    for i, (_, rs) in enumerate(par_conv.items()):
        final = max((r["messages"] for r in rs), key=len)
        appels = []
        for r in rs:
            n = len(r["messages"])
            if r["messages"] != final[:n]:
                raise SystemExit(f"conversation {i} : une requête ne prolonge pas l'historique ; arrêt")
            appels.append({"indice": n, "generes": 0})
        # pour mesurer, il faut la liste complète jusqu'au dernier appel (l'appel j est rendu sur final[:indice])
        convs.append({"task_id": f"capture-{i}", "messages": final, "appels": appels})
    return {"outils": reqs[0]["tools"], "conversations": [c for c in convs if len(c["appels"]) >= 2]}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("conversations", nargs="?")
    p.add_argument("--captures")
    p.add_argument("--sortie")
    p.add_argument("--url")
    p.add_argument("--modele")
    p.add_argument("--etiquette", default="serveur")
    p.add_argument("--tolerance", type=int, default=8)
    a = p.parse_args()
    d = depuis_captures(a.captures) if a.captures else json.loads(pathlib.Path(a.conversations).read_text())
    convs, outils = d["conversations"], d["outils"]
    res = {}
    if a.url:
        res[a.etiquette] = mesurer(convs, outils, rendu_url(a.url, a.modele))
    else:
        res["mistral_avant"] = mesurer(convs, outils, rendu_mistral(False))
        res["gemma_avant"] = mesurer(convs, outils, rendu_gemma(False))
        res["gemma_apres"] = mesurer(convs, outils, rendu_gemma(True))
        res["mistral_apres"] = mesurer(convs, outils, rendu_mistral(True))   # en dernier : le greffon reste actif
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if a.sortie:
        pathlib.Path(a.sortie).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    ok = True
    for nom, r in res.items():
        if a.url or nom.endswith("apres"):
            for t in ("tour_meme", "tour_suivant"):
                if r[t]["en_plus_max"] > a.tolerance:
                    ok = False
                    print(f"ÉCHEC {nom} : {r[t]['en_plus_max']} tokens recalculés en plus du neuf ({t})")
    if not a.url:
        for m in ("mistral", "gemma"):
            gain = res[f"{m}_apres"]["commun_entre_conversations"]["min"] - res[f"{m}_avant"]["commun_entre_conversations"]["min"]
            if gain < 1500:
                ok = False
                print(f"ÉCHEC {m} : le préfixe partagé ne grandit que de {gain} tokens")
    print("RÉSULTAT :", "réussi" if ok else "ÉCHEC")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
