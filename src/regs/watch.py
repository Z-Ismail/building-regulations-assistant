"""Times each step and counts what goes wrong, so that a slow or failing search can be explained.

Nothing is sent anywhere unless Azure's connection string is set. Questions are never recorded,
because people sometimes type private things.
"""

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from functools import cache

from opentelemetry import metrics, trace


def start() -> None:
    if not os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
        return
    from azure.monitor.opentelemetry import configure_azure_monitor

    configure_azure_monitor(logger_name="regs")


@contextmanager
def step(name: str, trace_it: bool = True) -> Iterator[None]:
    """A trace can't cover a reply sent in pieces, because each piece may use another thread."""
    began = time.perf_counter()
    span = trace.get_tracer("regs").start_as_current_span(name) if trace_it else nullcontext()
    try:
        with span:
            yield
    finally:
        _seconds().record(time.perf_counter() - began, {"step": name})


def count(name: str, **labels: str) -> None:
    _counter(name).add(1, labels)


@cache
def _seconds() -> metrics.Histogram:
    return metrics.get_meter("regs").create_histogram("step.seconds", unit="s")


@cache
def _counter(name: str) -> metrics.Counter:
    return metrics.get_meter("regs").create_counter(name)
