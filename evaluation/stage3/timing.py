"""PostgreSQL timings and session-local bounds for the evaluation writer."""
from contextlib import contextmanager
from time import perf_counter
import psycopg


OPTIONS = "-c lock_timeout=3000 -c statement_timeout=4500 -c transaction_timeout=5000 -c synchronous_commit=on"


class TimedConnection(psycopg.Connection):
    """Client-observed transaction latency includes BEGIN, checkpoint work and COMMIT."""
    transaction_ms = 0
    commit_ms = 0

    @contextmanager
    def transaction(self, *args, **kwargs):
        began = perf_counter()
        try:
            with super().transaction(*args, **kwargs) as tx:
                yield tx
                before_commit = perf_counter()
            self.commit_ms = (perf_counter() - before_commit) * 1000
        finally:
            self.transaction_ms = (perf_counter() - began) * 1000
