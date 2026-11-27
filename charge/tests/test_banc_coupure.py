"""Le client MCP qui tombe ne tue plus le moteur (plantage du 09/11, marche 4) : la portée d'annulation anyio de la
session vit dans sa propre tâche (BancE1._tenir), qui la rouvre.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_banc_coupure
"""
import asyncio
import concurrent.futures
import unittest

import anyio

from charge.banc_e1 import BancE1


class FauxClient:
    """Comme la session « streamable HTTP » : un groupe de tâches anyio ; si `meurt`, une de ses tâches lève au bout de
    0,2 s, ce qui annule la tâche qui a ouvert le groupe (« Cancelled via cancel scope »)."""
    def __init__(self, meurt):
        self.meurt = meurt

    async def __aenter__(self):
        self.tg = anyio.create_task_group()
        await self.tg.__aenter__()
        if self.meurt:
            self.tg.start_soon(self._coupure)
        return self

    async def _coupure(self):
        await anyio.sleep(0.2)
        raise OSError("ReadError simulé")

    async def __aexit__(self, *e):
        self.tg.cancel_scope.cancel()
        return await self.tg.__aexit__(*e)

    async def call_tool(self, nom, arguments, meta=None):
        class R:
            content = [type("T", (), {"text": "ok"})()]
            is_error = False
        return R()


class RienHttp:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *e):
        return False


class TestCoupureMCP(unittest.TestCase):
    def test_la_tache_principale_survit_et_le_client_se_rouvre(self):
        b = BancE1.__new__(BancE1)
        b.url, b.calcul = "faux", concurrent.futures.ThreadPoolExecutor(1)
        clients = [FauxClient(True), FauxClient(False)]
        b._nouveau_client = lambda: (clients.pop(0) if clients else FauxClient(False), RienHttp())

        async def principal():
            await b.demarrer()
            await asyncio.sleep(1.0)          # la coupure arrive pendant ce sommeil, dans la tâche du client
            texte, err = await b._appel("outil", {}, {})
            await b.arreter()
            return texte, err, b.reconnexions

        texte, err, n = asyncio.run(principal())
        self.assertEqual((texte, err, n), ("ok", False, 1))


if __name__ == "__main__":
    unittest.main()
