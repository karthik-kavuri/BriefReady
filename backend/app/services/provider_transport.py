"""Bound concurrent inference and retry transient provider pressure without changing models."""
from threading import BoundedSemaphore
from time import sleep
from app.services.runtime_metrics import trace

_slots = BoundedSemaphore(2)


def post(client, url, *, headers, json):
    for attempt in range(4):
        with _slots:
            response = client.post(url, headers=headers, json=json)
        if response.status_code not in {429, 502, 503, 504} or attempt == 3:
            return response
        # A permanent quota problem must not repeatedly consume the retry budget.
        if response.status_code == 429:
            try:
                error = str(response.json().get("error", "")).lower()
            except ValueError:
                error = ""
            if any(code in error for code in ("insufficient_quota", "insufficient_balance", "credits_exhausted")):
                return response
        try:
            delay = max(0, min(30, float(response.headers.get("retry-after", 2 ** (attempt + 1)))))
        except ValueError:
            delay = 2 ** (attempt + 1)
        active = trace.get()
        if active is not None:
            active.setdefault("provider_retries", []).append({"status": response.status_code,
                "attempt": attempt + 1, "delay_seconds": delay})
        sleep(delay)
    return response
