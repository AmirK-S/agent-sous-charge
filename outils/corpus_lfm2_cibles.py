"""Les deux fonctions du corpus certifié de LFM2 (outils/corpus_lfm2.py) avec, en plus, `debut_cibles` (DAgger de LFM2,
24/11 ; banc/dagger-lfm2-24-11.md § 2.5) : seuls les messages de l'assistant d'indice ≥ debut_cibles (dans les messages préparés
pour LFM2) sont des cibles ; ceux d'avant (le préfixe de l'élève) restent du contexte, hors perte.

Copiées ici au lieu de modifier outils/corpus_lfm2.py, qui doit rester identique à master pendant la v10
(charge/tests/test_campagne_v10.py, test_rien_ne_change_dans_la_v9_ni_le_routeur). Avec debut_cibles=None, elles rendent
exactement ce que rendent celles du v1 (test : charge/tests/test_corpus_lfm2_dagger.py, test_rendu_reel). Tout le reste
(Outillage, contrôles, rendus, analyseur) vient du v1 tel quel.
"""
from __future__ import annotations

import ast  # noqa: F401  (utilisé par construire_conversation)

from outils.corpus_lfm2 import (DEBUT_APPEL, FIN, FIN_APPEL, LONGUEUR_MAX, RESIDUS_GEMMA, SPECIAUX, SPECIAUX_CIBLE,  # noqa: F401
                                Constats, Outillage, appels_source, blocs, comparer_appels, controler_structure,
                                corps_attendu, messages_lfm2, sans_enchaines, sha)


def sequences(messages: list[dict], org: list[list[bool]], debut_cibles: int | None = None) -> list[dict]:
    """Découpe en séquences d'entraînement : [{"cibles": [i…], "messages": […]}]. Une séquence s'arrête après une
    cible suivie d'appels enchaînés ; son dernier message est réduit à la part générée."""
    premier = next(i for i, m in enumerate(messages) if m["role"] == "user")
    cibles = [i for i, m in enumerate(messages) if m["role"] == "assistant" and i > premier and (debut_cibles is None or i >= debut_cibles)]
    out, cour = [], []
    for i in cibles:
        cour.append(i)
        if not all(org[i]) or i == cibles[-1]:
            msgs = messages[:i] + [sans_enchaines(messages[i], org[i])]
            out.append({"cibles": cour, "messages": msgs})
            cour = []
    return out


def construire_conversation(rec: dict, org: list[list[bool]], o: Outillage, c: Constats,
                            longueur_max: int = LONGUEUR_MAX, flux: bool = True, n_appels_journal: int | None = None,
                            debut_cibles: int | None = None) -> tuple[list[dict], dict]:
    """Les séquences d'une conversation (jetons, cibles en positions de jetons) et ses messages relus (ce que le client
    du banc reconstruirait des sorties du modèle, appels enchaînés par le code ajoutés tels quels), en vérifiant tout."""
    ident = rec["id"]
    msgs, org, n_norm = messages_lfm2(rec["messages"], org)
    from charge.lfm2 import preparer
    c.verifier("preparation_client", preparer(rec["messages"]) == msgs, f"{ident} : charge.lfm2.preparer diffère du corpus")
    controler_structure(msgs, c, ident)
    # les cibles attendues, établies sans le découpage : tous les messages de l'assistant après le premier message du
    # client (l'accueil fixe exclu), autant que d'appels au modèle dans le journal
    premier = next(i for i, m in enumerate(msgs) if m["role"] == "user")
    attendues = [i for i, m in enumerate(msgs) if m["role"] == "assistant" and i > premier and (debut_cibles is None or i >= debut_cibles)]
    if n_appels_journal is not None:
        c.verifier("cibles_journal", len(attendues) == n_appels_journal, f"{ident} : {len(attendues)} / {n_appels_journal}")
    relus, couverts, debut_seq = {}, [], 0
    sortie = []
    decoupage = sequences(msgs, org, debut_cibles)
    for k, s in enumerate(decoupage):
        ms = s["messages"]
        texte_n = o.servi(ms, False)
        c.verifier("deux_rendus", texte_n == o.nous(ms, False), f"{ident} séquence {k}")
        if not c.verifier("fin_de_sequence", texte_n.endswith(FIN + "\n"), f"{ident} séquence {k}"):
            continue
        texte = texte_n[:-1]                                   # le « \n » d'après la dernière fin n'est jamais généré
        ids, offs = o.encoder(texte)
        # BOS une seule fois, au début ; les jetons du service = les nôtres (puis le « \n » final)
        c.verifier("bos_unique", ids[:1] == [o.bos] and ids.count(o.bos) == 1, f"{ident} séquence {k} : {ids.count(o.bos)} BOS")
        sid = o.servi_ids(ms, False)
        c.verifier("jetons_service", sid[:len(ids)] == ids and o.decoder(sid[len(ids):]) == "\n", f"{ident} séquence {k}")
        for sp in SPECIAUX:
            c.verifier("speciaux_atomiques", texte.count(sp) == ids.count(o.ids[sp]), f"{ident} séquence {k} : {sp}")
        c.verifier("longueur", len(ids) <= longueur_max, f"{ident} séquence {k} : {len(ids)} jetons")
        # dé-rendu : chaque bloc = la source
        bl = blocs(texte)
        c.verifier("derendu_roles", [b[0] for b in bl] == [m["role"] for m in ms], f"{ident} séquence {k}")
        for j, (b, m) in enumerate(zip(bl, ms)):
            attendu = corps_attendu(m, o.outils, j == 0)
            corps = b[1]
            if m["role"] == "assistant" and m.get("tool_calls"):
                corps = corps.split(DEBUT_APPEL)[0]
                c.verifier("derendu_appel_present", DEBUT_APPEL in b[1] and b[1].endswith(FIN_APPEL), f"{ident} message {j}")
            c.verifier("derendu_contenus", corps == attendu, f"{ident} message {j} ({m['role']}) : {corps[:60]!r} / {str(attendu)[:60]!r}")
        # les cibles : prompt servi, préfixes, positions
        debuts = {a: t for t, (a, _) in enumerate(offs)}
        fins = {b: t for t, (_, b) in enumerate(offs)}
        cibles, pieces, pos = [], [], 0
        for i in s["cibles"]:
            p = o.servi(ms[:i], True)
            c.verifier("deux_rendus", p == o.nous(ms[:i], True), f"{ident} message {i} (prompt)")
            r = texte_n if i == len(ms) - 1 else o.servi(ms[:i + 1], False)
            ok = c.verifier("prefixes", texte_n.startswith(p) and texte_n.startswith(r) and r.endswith(FIN + "\n")
                            and len(r) > len(p) and p.endswith("<|im_start|>assistant\n") and len(p) >= pos,
                            f"{ident} message {i}")
            if not ok:
                continue
            ca, cb = len(p), len(r) - 1
            ta, tb = debuts.get(ca), fins.get(cb)
            if not c.verifier("frontieres", ta is not None and tb is not None, f"{ident} message {i} : jeton à cheval"):
                continue
            tb += 1
            # pas d'information future : le contexte d'entraînement de la cible = le prompt servi, jeton pour jeton
            c.verifier("contexte_servi", o.servi_ids(ms[:i], True) == ids[:ta], f"{ident} message {i}")
            t = texte[ca:cb]
            ti, _ = o.encoder(t)
            c.verifier("additivite", ids[ta:tb] == ti, f"{ident} message {i}")
            c.verifier("eos_cible", t.endswith(FIN) and ids[tb - 1] == o.eos and ids[ta:tb].count(o.eos) == 1, f"{ident} message {i}")
            for sp in SPECIAUX:
                if sp not in SPECIAUX_CIBLE:
                    c.verifier("speciaux_cible", sp not in t, f"{ident} message {i} : {sp}")
            for rg in RESIDUS_GEMMA:
                c.verifier("residus_gemma", rg not in t, f"{ident} message {i} : {rg}")
            corps = t[:-len(FIN)]
            c.verifier("contenu_null", corps.strip() not in ("", "null", "None"), f"{ident} message {i} : {corps[:40]!r}")
            if texte[pos:ca]:
                pieces.append((texte[pos:ca], False))
            pieces.append((t, True))
            pos = cb
            cibles.append([ta, tb])
            couverts.append(i)
            # l'analyseur de vLLM 0.32 sur la sortie (le texte de la cible sans le jeton d'arrêt, que vLLM retire)
            m = ms[i]
            attendus = appels_source(m)
            appele, lus, contenu = o.analyser(corps)
            c.verifier("analyseur_appel_detecte", appele == bool(attendus), f"{ident} message {i} : {corps[:80]!r}")
            comparer_appels(attendus, lus, c, "analyseur_appels", f"{ident} message {i}")
            src_c = m.get("content")
            if attendus:
                c.verifier("analyseur_contenu", (contenu or "") == (src_c or ""), f"{ident} message {i} : {contenu!r} / {src_c!r}")
                bloc = corps.split(DEBUT_APPEL, 1)[1].split(FIN_APPEL, 1)[0].strip()
                try:
                    ast.parse(bloc)
                    c.vu("analyseur_sans_reecriture")
                except (SyntaxError, ValueError):
                    c.ko("analyseur_sans_reecriture", f"{ident} message {i} : {bloc[:120]}")
                c.verifier("pas_de_json", not bloc.startswith("[{"), f"{ident} message {i}")
            else:
                c.verifier("analyseur_contenu", contenu == src_c == corps, f"{ident} message {i}")
            if flux:
                for pas in (1, 4):
                    fa, fl, fc = o.analyser_flux(ids[ta:tb - 1], pas)
                    c.verifier("flux_appel_detecte", fa == bool(attendus), f"{ident} message {i} pas {pas}")
                    comparer_appels(attendus, fl, c, "flux_appels", f"{ident} message {i} pas {pas}")
                    c.verifier("flux_contenu", (fc or "") == (src_c or ""), f"{ident} message {i} pas {pas} : {fc!r}")
            # le message relu, tel que le client du banc le reconstruit (appels enchaînés par le code en plus)
            enchaines = [tc for tc, g in zip(msgs[i].get("tool_calls") or [], org[i]) if not g]
            relus[i] = {"role": "assistant", "content": contenu if attendus else corps,
                        "tool_calls": [{"id": f"relu_{i}_{q}", "type": "function", "function": {"name": n, "arguments": a}}
                                       for q, (n, a) in enumerate(lus)] + enchaines}
        if pos < len(texte):
            pieces.append((texte[pos:], False))
        # tokenisation additive de tous les morceaux ; masque exact
        tout = []
        for t, _ in pieces:
            tout += o.encoder(t)[0]
        c.verifier("additivite", tout == ids, f"{ident} séquence {k} (morceaux)")
        sup = [False] * len(ids)
        for a, b in cibles:
            for q in range(a, b):
                sup[q] = True
        interdits = {o.bos, o.ids["<|im_start|>"], o.ids["<|tool_response_start|>"], o.ids["<|tool_response_end|>"],
                     o.ids["<|tool_list_start|>"], o.ids["<|tool_list_end|>"], o.ids["<|pad|>"]}
        c.verifier("masque_jetons", not any(sup[q] and ids[q] in interdits for q in range(len(ids))), f"{ident} séquence {k}")
        c.verifier("masque_fins", sum(1 for q in range(len(ids)) if sup[q] and ids[q] == o.eos) == len(cibles),
                   f"{ident} séquence {k}")
        # rôle de chaque caractère supervisé : dans un bloc assistant cible, du début du corps à la fin de <|im_end|>
        # les blocs à superviser sont établis depuis le dé-rendu, sans s["cibles"] : tous les blocs de l'assistant
        # après le premier client et après la dernière cible de la séquence précédente
        cibles_bloc = {(b[2], b[3]) for j, b in enumerate(bl) if b[0] == "assistant" and j > premier and j >= debut_seq and (debut_cibles is None or j >= debut_cibles)}
        car = {(offs[a][0], offs[b - 1][1]) for a, b in cibles}
        c.verifier("masque_roles", car == cibles_bloc and len(cibles) == len(cibles_bloc), f"{ident} séquence {k}")
        debut_seq = len(ms)
        sortie.append({"id": ident, "k": k, "tache": rec["tache"], "scenario": rec["scenario"], "graine": rec["graine"],
                       "input_ids": ids, "cibles": cibles, "messages_cibles": list(s["cibles"]), "n": len(ids),
                       "n_cibles": sum(b - a for a, b in cibles), "sha256": sha(ids)})
    # messages relus de toute la conversation (source, avec les messages de l'assistant remplacés)
    # chaque cible attendue supervisée exactement une fois ; aucun repli sur le message d'origine
    c.verifier("cibles_exactement_une_fois", couverts == attendues, f"{ident} : couvertes {couverts}, attendues {attendues}")
    ok = c.verifier("relus_complets", sorted(relus) == attendues, ident)
    rel = [relus[i] if i in relus else m for i, m in enumerate(msgs)] if ok else None
    return sortie, {"id": ident, "tache": rec["tache"], "graine": rec["graine"], "scenario": rec["scenario"],
                    "normalises": n_norm, "messages": rel}
