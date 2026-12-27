import logging
import time
from contextlib import contextmanager

log = logging.getLogger("documind.intelligence")


@contextmanager
def observe(name, cfg):
    """Metadata-only traces; no document text or query text is exported."""
    start = time.perf_counter()
    span = None
    cm = None
    if cfg.tracing:
        try:
            from .config import remote_allowed
            remote_allowed()
            from langfuse import get_client
            cm = get_client().start_as_current_observation(name=name, as_type="span")
            span = cm.__enter__()
        except Exception:
            log.warning("Optional tracing unavailable")
            cm = None
    info = {}
    try:
        yield info
    finally:
        info["duration_ms"] = round((time.perf_counter() - start)*1000, 2)
        log.info("%s %s", name, info)
        if span is not None:
            try:
                span.update(metadata=info)
            except Exception:
                log.warning("Trace update failed")
        if cm is not None:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                log.warning("Trace close failed")
