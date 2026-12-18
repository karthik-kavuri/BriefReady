"""Private timings only: never retain prompts, answers, keys, or exception messages."""
from contextvars import ContextVar
from functools import wraps
from time import monotonic
from sqlalchemy import event

trace: ContextVar[dict | None] = ContextVar("briefready_runtime_trace", default=None)


def traced_job(call):
    @wraps(call)
    def measured(*args, **kwargs):
        token = trace.set({"provider_stages": [], "write_windows_ms": []})
        try:
            return call(*args, **kwargs)
        finally:
            trace.reset(token)
    return measured


def timed_provider(call):
    @wraps(call)
    def measured(system_prompt, user_prompt, schema_name, schema, *args, **kwargs):
        started = monotonic()
        outcome = "completed"
        try:
            return call(system_prompt, user_prompt, schema_name, schema, *args, **kwargs)
        except Exception as exc:
            outcome = type(exc).__name__
            raise
        finally:
            active = trace.get()
            if active is not None:
                active["provider_stages"].append({"stage": schema_name, "outcome": outcome,
                    "model": kwargs.get("model", ""), "duration_ms": round((monotonic() - started) * 1000)})
    return measured


def install(engine):
    @event.listens_for(engine, "before_cursor_execute")
    def writing(connection, cursor, statement, parameters, context, executemany):
        active = trace.get()
        if active is not None and statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "BEGIN IMMEDIATE")):
            connection.info.setdefault("metric_write_start", (monotonic(), active))

    def finished(connection):
        started = connection.info.pop("metric_write_start", None)
        if started:
            started[1]["write_windows_ms"].append(round((monotonic() - started[0]) * 1000))
    event.listen(engine, "commit", finished)
    event.listen(engine, "rollback", finished)
