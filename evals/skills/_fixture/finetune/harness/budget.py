"""Budget guard (BP-R6): stop a run that passes its token, money or wall-time limit.

Prices are per million tokens and passed in by you, because they change. Cache writes are
billed at 1.25x input and cache reads at 0.1x.
"""
import time
from dataclasses import dataclass, field


class BudgetExceeded(Exception):
    pass


@dataclass
class Budget:
    max_tokens: int | None = None
    max_usd: float | None = None
    max_seconds: float | None = None
    usd_per_mtok_in: float = 0.0
    usd_per_mtok_out: float = 0.0
    tokens: int = 0
    usd: float = 0.0
    started: float = field(default_factory=time.monotonic)

    def add(self, usage: dict):
        fresh = usage.get("input_tokens") or 0
        written = usage.get("cache_creation_input_tokens") or 0
        read = usage.get("cache_read_input_tokens") or 0
        out = usage.get("output_tokens") or 0
        self.tokens += fresh + written + read + out
        self.usd += (fresh + 1.25 * written + 0.1 * read) * self.usd_per_mtok_in / 1e6 + out * self.usd_per_mtok_out / 1e6

    def check(self):
        if self.max_tokens is not None and self.tokens > self.max_tokens:
            raise BudgetExceeded(f"tokens {self.tokens} > {self.max_tokens}")
        if self.max_usd is not None and self.usd > self.max_usd:
            raise BudgetExceeded(f"cost ${self.usd:.2f} > ${self.max_usd:.2f}")
        if self.max_seconds is not None and time.monotonic() - self.started > self.max_seconds:
            raise BudgetExceeded(f"wall time > {self.max_seconds}s")


if __name__ == "__main__":
    b = Budget(max_usd=1.0, usd_per_mtok_in=4, usd_per_mtok_out=20)
    b.add({"input_tokens": 100_000, "cache_read_input_tokens": 1_000_000, "output_tokens": 10_000})
    assert abs(b.usd - (0.4 + 0.4 + 0.2)) < 1e-9 and b.tokens == 1_110_000
    b.check()  # exactly at the limit is fine
    b.add({"output_tokens": 1})
    try:
        b.check()
        raise AssertionError("should exceed")
    except BudgetExceeded:
        pass
    try:
        Budget(max_seconds=0, started=time.monotonic() - 1).check()
        raise AssertionError("should time out")
    except BudgetExceeded:
        pass
    print("budget ok")
