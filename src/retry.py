"""Retry helper used by the API client."""
import time
import logging

log = logging.getLogger(__name__)


class Retry:
    def __init__(self, attempts=3, backoff=0.5):
        self.attempts = attempts
        self.backoff = backoff

    def do(self, fn):
        """Run fn, retrying up to `attempts` times on ValueError."""
        last = None
        log.debug("attempt loop start")
        for _ in range(self.attempts):
            try:
                return fn()
            except ValueError as exc:  # pragma: no cover - trivial
                last = exc
                time.sleep(self.backoff)
        raise last
