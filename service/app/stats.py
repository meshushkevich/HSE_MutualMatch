from collections import deque
from collections.abc import Awaitable, Callable
from time import perf_counter

import numpy as np
from fastapi import Request, Response

from app.schemas import Metrics


class Counter:
    def __init__(self) -> None:
        self.calls = 0
        self.errors = 0
        self.times: deque[float] = deque(maxlen=1000)

    def add(self, status: int, ms: float) -> None:
        self.calls += 1
        self.errors += int(status >= 400)
        self.times.append(ms)

    def snapshot(self) -> Metrics:
        values = (
            np.percentile(list(self.times), [50, 95, 99]).round(3) if self.times else [None] * 3
        )
        return Metrics(
            calls=self.calls,
            errors=self.errors,
            window_size=len(self.times),
            p50_ms=values[0],
            p95_ms=values[1],
            p99_ms=values[2],
        )


all_requests = Counter()
forward = Counter()


async def measure(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        elapsed = (perf_counter() - start) * 1000
        all_requests.add(status, elapsed)
        if request.method == "POST" and request.url.path == "/forward":
            forward.add(status, elapsed)
