"""Faux `vllm.v1.engine.output_processor` (répétition à sec) : la même surface que vLLM 0.32 pour le crochet des traces
(charge/crochets_vllm.py) — `OutputProcessor.__init__`, `tracing_enabled`, `do_tracing(engine_core_output, req_state,
iteration_stats)` appelé à la fin d'une requête, `req_state.stats` (RequestStateStats) et `external_req_id`."""
import time
from types import SimpleNamespace


class OutputProcessor:
    def __init__(self, tracing_enabled: bool = False):
        self.tracing_enabled = tracing_enabled

    def do_tracing(self, engine_core_output, req_state, iteration_stats) -> None:
        pass   # vLLM : un span OpenTelemetry

    def terminer(self, externe, arrivee_mur, file_mono, planifiee_mono, premier_mono, dernier_mono, prompt, generes):
        """Appelé par le faux agent à la fin d'une requête, comme output_processor.py:826."""
        if not self.tracing_enabled:
            return
        stats = SimpleNamespace(arrival_time=arrivee_mur, queued_ts=file_mono, scheduled_ts=planifiee_mono,
                                first_token_ts=premier_mono, last_token_ts=dernier_mono, num_generation_tokens=generes,
                                num_preemptions=0)
        req_state = SimpleNamespace(stats=stats, external_req_id=externe, prompt_token_ids=[0] * prompt)
        self.do_tracing(None, req_state, SimpleNamespace(iteration_timestamp=time.time()))
