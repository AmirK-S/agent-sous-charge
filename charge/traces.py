"""Traces OpenTelemetry complètes pour 5 % des conversations, tirées au hasard (protocole v5 §13).

Une conversation tracée donne l'arbre : conversation → tour → appel modèle / outil. L'en-tête W3C
`traceparent` part avec chaque appel au modèle : vLLM, lancé avec `--otlp-traces-endpoint`, rattache ses
propres spans à l'arbre. Les 95 % restants ne vont que dans le journal léger : l'observation n'étouffe pas
la mesure (relecture de Fable, §7 point 11).

Sorties : `phoenix` (OTLP HTTP vers PHOENIX_URL, comme `mcp_banque/traces.py`) ou `fichier` (une ligne JSON
par span, pour les répétitions à sec sans Phoenix). OpenTelemetry est facultatif : sans lui, pas de traces.
"""
from __future__ import annotations

import hashlib
import json
import os


def tiree(graine: int, part: float) -> bool:
    """Tirage stable : une conversation est tracée ou non selon sa graine, pas selon l'ordre d'exécution."""
    h = int(hashlib.sha256(f"trace/{graine}".encode()).hexdigest()[:8], 16)
    return h / 0xFFFFFFFF < part


class _ExportFichier:
    def __init__(self, chemin: str):
        self.f = open(chemin, "w", encoding="utf-8")

    def export(self, spans):
        from opentelemetry.sdk.trace.export import SpanExportResult
        for s in spans:
            self.f.write(json.dumps({
                "nom": s.name, "trace": f"{s.context.trace_id:032x}", "span": f"{s.context.span_id:016x}",
                "parent": f"{s.parent.span_id:016x}" if s.parent else None,
                "debut_ns": s.start_time, "fin_ns": s.end_time, "attributs": dict(s.attributes or {})},
                ensure_ascii=False, default=str) + "\n")
        self.f.flush()
        return SpanExportResult.SUCCESS

    def shutdown(self):
        self.f.close()

    def force_flush(self, timeout_millis: int = 30000):
        return True


class Traceur:
    def __init__(self, sortie: str, chemin: str | None = None, part: float = 0.05, service: str = "charge-e2"):
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        from mcp_banque.traces import IdentifiantsSystème  # identifiants tirés du hasard du système (déjà éprouvé)

        self.part = part
        self.fournisseur = TracerProvider(id_generator=IdentifiantsSystème(), resource=Resource.create({
            "service.name": service, "openinference.project.name": os.environ.get("TRACES_PROJET", "agent-sous-charge")}))
        if sortie == "phoenix":
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            url = os.environ.get("PHOENIX_URL", "http://127.0.0.1:6006").rstrip("/")
            exp = OTLPSpanExporter(endpoint=f"{url}/v1/traces")
        else:
            exp = _ExportFichier(chemin or "traces.jsonl")
        self.fournisseur.add_span_processor(BatchSpanProcessor(exp))
        self.traceur = self.fournisseur.get_tracer("charge")
        self._trace = trace

    def debut(self, nom: str, parent=None, entetes: dict | None = None, attributs: dict | None = None):
        ctx = self._trace.set_span_in_context(parent) if parent is not None else None
        span = self.traceur.start_span(nom, context=ctx, attributes=attributs or {})
        if entetes is not None:
            from opentelemetry.propagate import inject
            inject(entetes, context=self._trace.set_span_in_context(span))
        return span

    def fin(self, span, attributs: dict | None = None):
        for k, v in (attributs or {}).items():
            if v is not None:
                span.set_attribute(k, v)
        span.end()

    def fermer(self):
        self.fournisseur.shutdown()


def creer(sortie: str, chemin: str | None, part: float):
    if sortie in (None, "", "non"):
        return None
    try:
        return Traceur(sortie, chemin, part)
    except ImportError:
        return None
