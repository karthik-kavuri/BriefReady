"""Small in-process rate limiter.

Documented limitation: it is per-process, so a multi-worker deployment needs a
shared store. The current deployment runs a single uvicorn worker.
"""
from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from app.config import settings

_lock = threading.Lock()
_hits: dict[str, deque[float]] = {}
WINDOW = 60.0


def limit(request: Request, bucket: str = "default", cost: int = 1) -> None:
    ident = request.client.host if request.client else "unknown"
    key = f"{bucket}:{ident}"
    now = time.time()
    with _lock:
        q = _hits.setdefault(key, deque())
        while q and now - q[0] > WINDOW:
            q.popleft()
        if len(q) + cost > settings.rate_limit_per_minute:
            retry = int(WINDOW - (now - q[0])) + 1 if q else 60
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests. Try again in {retry}s.",
                headers={"Retry-After": str(retry)},
            )
        q.extend([now] * cost)
