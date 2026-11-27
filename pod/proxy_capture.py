"""Proxy de capture pour la répétition à sec de la marche E3 n°1 : relaie `/v1/*` vers le serveur du modèle (le
faux agent à sec, vLLM sur le pod) et écrit chaque requête de chat (messages, outils) dans un fichier JSONL, pour
que `pod/verifier_gabarit.py --captures` la rende avec les vrais tokenizers. Les réponses en flux passent telles
quelles. Tourne dans le venv de τ² (starlette, uvicorn, httpx).

  python pod/proxy_capture.py --port 8102 --cible http://127.0.0.1:8101 --sortie requetes.jsonl
"""
from __future__ import annotations

import argparse
import json
import time

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route


def application(cible: str, sortie: str) -> Starlette:
    client = httpx.AsyncClient(base_url=cible, timeout=None)
    f = open(sortie, "a", encoding="utf-8")

    async def relayer(req: Request):
        corps = await req.body()
        if req.url.path.endswith("/chat/completions"):
            try:
                d = json.loads(corps)
                f.write(json.dumps({"t": time.time(), "messages": d.get("messages"), "tools": d.get("tools")},
                                   ensure_ascii=False) + "\n")
                f.flush()
            except json.JSONDecodeError:
                pass
        entetes = {k: v for k, v in req.headers.items() if k.lower() not in ("host", "content-length")}
        r = client.build_request(req.method, req.url.path + (("?" + req.url.query) if req.url.query else ""),
                                 headers=entetes, content=corps)
        rep = await client.send(r, stream=True)
        types = rep.headers.get("content-type", "")
        if "text/event-stream" in types:
            async def flux():
                try:
                    async for morceau in rep.aiter_raw():
                        yield morceau
                finally:
                    await rep.aclose()
            return StreamingResponse(flux(), status_code=rep.status_code, media_type=types)
        contenu = await rep.aread()
        await rep.aclose()
        return Response(contenu, status_code=rep.status_code, media_type=types or None)

    return Starlette(routes=[Route("/{chemin:path}", relayer, methods=["GET", "POST"])])


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8102)
    p.add_argument("--cible", default="http://127.0.0.1:8101")
    p.add_argument("--sortie", required=True)
    a = p.parse_args()
    uvicorn.run(application(a.cible, a.sortie), host="127.0.0.1", port=a.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
